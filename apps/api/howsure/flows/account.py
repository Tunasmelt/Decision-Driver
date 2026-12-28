"""Use cases for a user's own account."""

import csv
import io
import logging
import re
import zipfile
from datetime import time
from functools import cache
from typing import Any
from uuid import UUID
from zoneinfo import available_timezones

from howsure.integrations import google_oauth
from howsure.store import account as store
from howsure.store import db

logger = logging.getLogger(__name__)

CLOCK_TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")
PLAIN_NUMBER = re.compile(r"[+-]?[0-9]+(?:[.,][0-9]+)?")


class AccountRuleError(Exception):
    """The request breaks a rule. The message is a sentence for the user."""


class AccountGoneError(Exception):
    """The account was deleted while this request was on its way."""


# Sign-in Sessions


def recognise_sign_in_session(user_id: UUID, session_id: UUID) -> bool:
    """Whether this Sign-in Session is the user's and still active. The first time, it goes into the audit log."""
    with db.as_user(user_id) as conn:
        active = store.is_active_sign_in_session(conn, session_id)
        if active:
            store.record_sign_in(conn, user_id, session_id)
        return active


def list_sign_in_sessions(user_id: UUID) -> list[dict[str, Any]]:
    with db.as_user(user_id) as conn:
        return store.list_sign_in_sessions(conn)


def sign_out_everywhere(user_id: UUID) -> None:
    with db.as_user(user_id) as conn:
        store.delete_sign_in_sessions(conn)


# Profile


@cache
def _time_zones() -> set[str]:
    # The last two are files in the system's time zone folder, not places.
    return available_timezones() - {"Factory", "localtime"}


def _clock_time(value: str) -> time:
    if not CLOCK_TIME.fullmatch(value):
        raise AccountRuleError("Working hours must be times such as 09:00.")
    return time.fromisoformat(value)


def checked_changes(changes: dict[str, Any]) -> dict[str, Any]:
    checked = dict(changes)
    for field, value in changes.items():
        if value is None:
            raise AccountRuleError(f"The {field.replace('_', ' ')} can't be empty.")
        if field == "name":
            checked[field] = value.strip()
            if not checked[field] or "\x00" in value:
                raise AccountRuleError("Enter a name to show in HowSure.")
        elif field == "time_zone" and value not in _time_zones():
            raise AccountRuleError("That time zone is not known.")
        elif field in ("work_start", "work_end"):
            checked[field] = _clock_time(value)
    return checked


def check_working_hours(start: time, end: time) -> None:
    if end <= start:
        raise AccountRuleError("Working hours must end after they start.")


def _profile(conn: store.Conn, user_id: UUID, *, lock: bool = False) -> dict[str, Any]:
    profile = store.get_profile(conn, user_id, lock=lock)
    if profile is None:
        account = store.lock_sign_in_account(conn)
        if account is None:
            raise AccountGoneError
        store.add_profile(conn, user_id, account["name"])
        profile = store.get_profile(conn, user_id, lock=lock)
    return profile


def get_profile(user_id: UUID) -> dict[str, Any]:
    with db.as_user(user_id) as conn:
        return _profile(conn, user_id)


def update_profile(user_id: UUID, changes: dict[str, Any]) -> dict[str, Any]:
    checked = checked_changes(changes)
    with db.as_user(user_id) as conn:
        # Locked, so that two changes at once can't add up to working hours that neither of them checked.
        profile = _profile(conn, user_id, lock=True) | checked
        check_working_hours(profile["work_start"], profile["work_end"])
        if checked:
            store.update_profile(conn, user_id, checked)
        return profile


# Export


def export_data(user_id: UUID) -> dict[str, store.Rows]:
    with db.as_user(user_id) as conn:
        tables = store.export_rows(conn, user_id)
        store.record_event(conn, "export", user_id)
        return tables


def _safe_in_a_spreadsheet(value: Any) -> Any:
    """Text that a spreadsheet would run as a formula gets a leading apostrophe, which makes it plain text."""
    if isinstance(value, str) and value.startswith(FORMULA_STARTS) and not PLAIN_NUMBER.fullmatch(value):
        return "'" + value
    return value


def csv_zip(tables: dict[str, store.Rows]) -> bytes:
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w", zipfile.ZIP_DEFLATED) as files:
        for table, (columns, rows) in tables.items():
            text = io.StringIO(newline="")
            writer = csv.writer(text)
            writer.writerow(columns)
            writer.writerows([_safe_in_a_spreadsheet(row[column]) for column in columns] for row in rows)
            # The byte order mark tells Excel that this is UTF-8.
            files.writestr(f"{table}.csv", text.getvalue().encode("utf-8-sig"))
    return content.getvalue()


# Deletion


def same_email(typed: str, email: str) -> bool:
    return typed.strip().casefold() == email.strip().casefold()


def delete_account(user_id: UUID, confirm_email: str) -> None:
    with db.as_user(user_id) as conn:
        account = store.lock_sign_in_account(conn)
        if account is None:
            raise AccountGoneError
        if not same_email(confirm_email, account["email"]):
            raise AccountRuleError("Type the email of this account to delete it.")
        store.record_event(conn, "deletion_requested", user_id)
        revocations = store.delete_user(conn, user_id)
    for revocation_id in revocations:
        _try_to_revoke(revocation_id)


def retry_google_revocations() -> None:
    with db.as_nobody() as conn:
        waiting = store.list_revocations(conn)
    for revocation_id in waiting:
        _try_to_revoke(revocation_id)


def _try_to_revoke(revocation_id: UUID) -> None:
    """Revokes one queued token. After any failure it stays queued, and google_revoke tries it again."""
    try:
        with db.as_nobody() as conn:
            encrypted = store.lock_revocation(conn, revocation_id)
            if encrypted is None:
                return  # Another run has it, or has finished it.
            google_oauth.revoke(google_oauth.decrypt_refresh_token(encrypted))
            store.delete_revocation(conn, revocation_id)
    except Exception as error:  # noqa: BLE001 - the account is already gone, so nothing may fail the request.
        # Only the kind of error: its text could hold more than a log may.
        logger.warning(
            "Google revocation %s failed and stays queued: %s", revocation_id, type(error).__name__
        )
