"""FEAT-001: Account and access. One test per acceptance line and edge case. Interface: docs/interfaces/FEAT-001.md."""

import csv
import io
import re
import time
import zipfile
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import httpx
import psycopg
import pytest
from playwright.sync_api import Page, expect

EXPORTED_TABLES = {"tasks", "daily_plans", "decisions", "options", "criteria", "scores", "check_ins"}
NAVIGATION = ["Today", "Tasks", "Decisions", "Ledger", "Settings"]


def wait_until(is_true: Callable[[], bool], what: str, seconds: float = 10) -> None:
    deadline = time.monotonic() + seconds
    while not is_true():
        assert time.monotonic() < deadline, f"still not true after {seconds} s: {what}"
        time.sleep(0.1)


# API


def profile_status(api: httpx.Client, headers: dict[str, str]) -> int:
    return api.get("/v1/profile", headers=headers).status_code


def export_json(api: httpx.Client, user) -> dict[str, list[dict]]:
    response = api.get("/v1/export", params={"format": "json"}, headers=user.headers)
    assert response.status_code == 200, response.text
    return response.json()


def export_csv(api: httpx.Client, user) -> dict[str, list[dict]]:
    response = api.get("/v1/export", params={"format": "csv"}, headers=user.headers)
    assert response.status_code == 200, response.text
    with zipfile.ZipFile(io.BytesIO(response.content)) as files:
        return {
            name.removesuffix(".csv"): list(csv.DictReader(io.StringIO(files.read(name).decode("utf-8-sig"))))
            for name in files.namelist()
        }


def request_deletion(api: httpx.Client, user, confirm_email: str) -> httpx.Response:
    return api.post("/v1/account/deletion", json={"confirm_email": confirm_email}, headers=user.headers)


# Database


def add_rows(database, user) -> dict[str, list[dict[str, str]]]:
    """Gives the user two rows in each basic table, and returns what an export should show for them."""
    added: dict[str, list[dict[str, str]]] = {}

    def add(table: str, **values: object) -> object:
        columns = ", ".join(["user_id", *values])
        slots = ", ".join(["%s"] * (len(values) + 1))
        sql = f"insert into {table} ({columns}) values ({slots}) returning id"
        row_id = database.rows(sql, [user.id, *values.values()])[0]["id"]
        added.setdefault(table, []).append({k: str(v) for k, v in {"id": row_id, **values}.items()})
        return row_id

    for n in (1, 2):
        add("tasks", title=f"{user.name} task {n}")
        add("daily_plans", plan_date=f"2027-01-0{n}")
        decision = add("decisions", objective=f"{user.name} decision {n}")
        option = add("options", decision_id=decision, name=f"{user.name} option {n}")
        criterion = add("criteria", decision_id=decision, name=f"{user.name} criterion {n}", weight=n + 2)
        add("scores", option_id=option, criterion_id=criterion, score=n + 1)
        add("check_ins", decision_id=decision, due_on=f"2027-02-0{n}")
    return added


def connect_google(database, user, encrypted_token: bytes) -> None:
    database.rows(
        "insert into google_connections (user_id, refresh_token_encrypted) values (%s, %s)",
        [user.id, encrypted_token],
    )


def encrypt_token(token: str, api_env: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> bytes:
    from howsure.integrations.google_oauth import encrypt_refresh_token

    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", api_env["TOKEN_ENCRYPTION_KEY"])
    return encrypt_refresh_token(token)


def rows_holding(database, user_id: str) -> dict[str, list[str]]:
    """Every row, in any table of any schema, that has the user's id anywhere in it."""
    tables = database.rows(
        "select format('%I.%I', n.nspname, c.relname) as name"
        " from pg_class c join pg_namespace n on n.oid = c.relnamespace"
        " where c.relkind = 'r' and n.nspname <> 'information_schema' and n.nspname not like 'pg\\_%'"
    )
    found = {}
    for table in (t["name"] for t in tables):
        sql = f"select to_jsonb(t)::text as row from {table} t where strpos(to_jsonb(t)::text, %s) > 0"
        if rows := database.rows(sql, [user_id]):
            found[table] = sorted(r["row"] for r in rows)
    return found


def row_counts(database, user_id: str) -> dict[str, int]:
    return {table: len(rows) for table, rows in rows_holding(database, user_id).items()}


# Web


def open_page(page: Page, path: str) -> None:
    # Waits until the page's scripts have settled, so that typing and clicking reach a working form.
    page.goto(path, wait_until="networkidle")


def register_on_web(page: Page, name: str, email: str, password: str) -> None:
    open_page(page, "/auth/sign-up")
    page.get_by_label("Name", exact=True).fill(name)
    page.get_by_label("Email", exact=True).fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Create account", exact=True).click()
    expect(page.get_by_text("Check your email").first).to_be_visible(timeout=10_000)


def sign_in_on_web(page: Page, email: str, password: str) -> None:
    open_page(page, "/auth/sign-in")
    page.get_by_label("Email", exact=True).fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page).to_have_url(re.compile(r"/today(\?|$)"), timeout=10_000)


def navigation_link(page: Page, name: str):
    return page.get_by_role("navigation").get_by_role("link", name=name, exact=True)


# REQ-001


def test_REQ_001_a_new_person_registers_verifies_signs_in_and_reaches_today(page, new_email, outbox):
    email, password = new_email(), "a-long-enough-password"
    register_on_web(page, "Robin Vale", email, password)

    assert httpx.get(outbox(email, "verify")).status_code in (200, 302)

    sign_in_on_web(page, email, password)
    expect(navigation_link(page, "Today")).to_be_visible()


def test_REQ_001_b_api_refuses_the_next_request_after_signing_out(api, make_user, page):
    user = make_user()
    assert profile_status(api, user.headers) == 200
    sign_in_on_web(page, user.email, user.password)
    listed = api.get("/v1/sign-in-sessions", headers=user.headers).json()
    [web_session] = [s["id"] for s in listed if s["id"] != user.sessions[0].id]
    # The token names only the user, so with the web app's Sign-in Session it stands for that browser.
    browser_headers = user.headers | {"x-sign-in-session": web_session}
    assert profile_status(api, browser_headers) == 200

    open_page(page, "/settings")
    page.get_by_role("button", name="Sign out", exact=True).click()

    wait_until(lambda: profile_status(api, browser_headers) == 401, "the signed-out browser is refused")
    assert profile_status(api, user.headers) == 200, "signing out ends only this Sign-in Session"


def test_REQ_001_c_after_password_reset_new_password_signs_in_and_old_is_refused(make_user, page, outbox):
    user = make_user()
    open_page(page, "/auth/forgot-password")
    page.get_by_label("Email", exact=True).fill(user.email)
    page.get_by_role("button", name="Send reset link", exact=True).click()
    expect(page.get_by_text("Check your email").first).to_be_visible(timeout=10_000)

    open_page(page, outbox(user.email, "reset"))
    page.get_by_label("New password", exact=True).fill("a-brand-new-password")
    page.get_by_role("button", name="Set new password", exact=True).click()
    expect(page).to_have_url(re.compile(r"/auth/sign-in(\?|$)"), timeout=10_000)

    with pytest.raises(httpx.HTTPStatusError) as refused:
        user.sign_in()
    assert refused.value.response.status_code == 401
    sign_in_on_web(page, user.email, "a-brand-new-password")


# REQ-002


def test_REQ_002_a_time_zone_changes_displayed_times_but_not_stored_utc(api, database, make_user, page):
    user = make_user()
    profile = api.get("/v1/profile", headers=user.headers)
    assert profile.status_code == 200, profile.text
    assert profile.json()["time_zone"] is None

    def saved_zone() -> str | None:
        return api.get("/v1/profile", headers=user.headers).json()["time_zone"]

    def stored() -> list[datetime]:
        sql = 'select "createdAt" as at from neon_auth."session" where "userId"::text = %s order by 1'
        return [row["at"].astimezone(UTC) for row in database.rows(sql, [user.id])]

    def displayed() -> list[tuple[datetime, str]]:
        found = page.locator("time[datetime]").evaluate_all(
            "all => all.map(t => [t.getAttribute('datetime'), t.innerText])"
        )
        return sorted((datetime.fromisoformat(utc).astimezone(UTC), text) for utc, text in found)

    def all_shown_in(zone: str) -> bool:
        times = displayed()
        return len(times) == len(stored()) and all(shows(text, utc, zone) for utc, text in times)

    def shows(text: str, utc: datetime, zone: str) -> bool:
        local = utc.astimezone(ZoneInfo(zone))
        clocks = f"{local:%H:%M}", f"{local.hour % 12 or 12}:{local:%M}"
        return any(re.search(rf"(?<!\d){clock}(?!\d)", text) for clock in clocks)

    # The test browser is in Berlin, and the web app detects that.
    sign_in_on_web(page, user.email, user.password)
    open_page(page, "/settings")
    wait_until(lambda: saved_zone() == "Europe/Berlin", "the browser's time zone is detected")
    open_page(page, "/settings")
    wait_until(lambda: all_shown_in("Europe/Berlin"), "every time is shown in Berlin time")
    stored_before = stored()
    utc_before = [utc for utc, _ in displayed()]
    assert len(stored_before) == 2
    assert [t.replace(microsecond=0) for t in utc_before] == [t.replace(microsecond=0) for t in stored_before]

    # India is 5:30 ahead of UTC, so the minutes change too and no 12-hour clock can hide the difference.
    page.get_by_label("Time zone", exact=True).select_option("Asia/Kolkata")
    page.get_by_role("button", name="Save", exact=True).click()
    wait_until(lambda: saved_zone() == "Asia/Kolkata", "the new time zone is saved")
    open_page(page, "/settings")

    wait_until(lambda: all_shown_in("Asia/Kolkata"), "every time is shown in Indian time")
    assert [utc for utc, _ in displayed()] == utc_before
    assert stored() == stored_before


def test_REQ_002_b_working_hours_must_end_after_they_start(api, make_user):
    user = make_user()

    def change(**fields: str) -> httpx.Response:
        return api.patch("/v1/profile", json=fields, headers=user.headers)

    assert change(work_start="09:00", work_end="17:00").status_code == 200

    for wrong in (
        {"work_start": "17:00", "work_end": "09:00"},
        {"work_start": "10:00", "work_end": "10:00"},
        {"work_end": "08:00"},
        {"work_start": "18:00"},
    ):
        response = change(**wrong)
        assert response.status_code == 422, f"{wrong} was accepted"
        message = response.json()["detail"]
        assert isinstance(message, str) and len(message.split()) > 2, f"not a readable message: {message!r}"

    profile = api.get("/v1/profile", headers=user.headers).json()
    assert (profile["work_start"], profile["work_end"]) == ("09:00", "17:00")


# REQ-003


def test_REQ_003_a_export_contains_everything_the_user_owns(api, database, make_user):
    user = make_user()
    owned = add_rows(database, user)
    assert set(owned) == EXPORTED_TABLES

    for export in (export_json(api, user), export_csv(api, user)):
        for table, expected in owned.items():
            exported = [{k: str(row.get(k)) for k in expected[0]} for row in export.get(table, [])]
            assert sorted(exported, key=lambda r: r["id"]) == sorted(expected, key=lambda r: r["id"]), table


def test_REQ_003_b_export_contains_no_row_of_another_user(api, database, make_user):
    alex, blake = make_user("Alex Stone"), make_user("Blake Moss")
    alex_rows, blake_rows = add_rows(database, alex), add_rows(database, blake)
    assert profile_status(api, blake.headers) == 200
    of_blake = [blake.id, blake.email, blake.name, blake.sessions[0].id]
    of_blake += [row["id"] for rows in blake_rows.values() for row in rows]

    for export in (export_json(api, alex), export_csv(api, alex)):
        for table, rows in alex_rows.items():
            assert {row["id"] for row in export.get(table, [])} == {row["id"] for row in rows}, table
        everything = str(export)
        assert [value for value in of_blake if value in everything] == []


# REQ-004


def test_REQ_004_a_deletion_waits_for_the_user_to_confirm(api, database, google, make_user, page):
    user = make_user()
    assert profile_status(api, user.headers) == 200
    add_rows(database, user)
    sign_in_on_web(page, user.email, user.password)
    open_page(page, "/settings")
    before = row_counts(database, user.id)

    assert request_deletion(api, user, "someone-else@example.com").status_code == 422
    assert request_deletion(api, user, "").status_code == 422
    assert api.post("/v1/account/deletion", json={}, headers=user.headers).status_code == 422
    assert row_counts(database, user.id) == before

    page.get_by_role("button", name="Delete account", exact=True).click()
    confirmation = page.get_by_label("Type your email to confirm", exact=True)
    expect(confirmation).to_be_visible()
    assert row_counts(database, user.id) == before
    assert profile_status(api, user.headers) == 200

    confirmation.fill(user.email)
    page.get_by_role("button", name="Delete my account", exact=True).click()
    wait_until(lambda: row_counts(database, user.id) == {}, "the confirmed deletion removed every row")


def test_REQ_004_b_after_deletion_no_live_row_holds_the_users_id(api, database, google, make_user):
    user = make_user()
    user.sign_in("Second device")
    add_rows(database, user)
    assert [profile_status(api, s.headers) for s in user.sessions] == [200, 200]
    export_json(api, user)
    before = rows_holding(database, user.id)
    assert {f"public.{t}" for t in EXPORTED_TABLES} | {'neon_auth."user"', "neon_auth.session"} <= set(before)

    response = request_deletion(api, user, user.email)

    assert response.status_code == 204, response.text
    assert rows_holding(database, user.id) == {}


def test_REQ_004_c_after_deletion_the_google_token_is_revoked(
    api, api_env, database, google, make_user, monkeypatch
):
    user = make_user()
    connect_google(database, user, encrypt_token("google-token-of-req-004", api_env, monkeypatch))
    assert google.revoked == []

    assert request_deletion(api, user, user.email).status_code == 204

    wait_until(lambda: google.revoked == ["google-token-of-req-004"], "Google was told to revoke the token")


# REQ-005


def test_REQ_005_a_user_cannot_read_change_or_delete_rows_of_another_through_the_api(
    api, database, google, make_user
):
    alex, blake = make_user("Alex Stone"), make_user("Blake Moss")
    alex_rows = add_rows(database, alex)
    add_rows(database, blake)
    assert profile_status(api, alex.headers) == 200
    before = rows_holding(database, alex.id)

    # Blake's own calls, which must touch only Blake's rows.
    renamed = api.patch("/v1/profile", json={"name": "Blake Reed"}, headers=blake.headers)
    assert renamed.status_code == 200, renamed.text
    assert api.get("/v1/profile", headers=blake.headers).json()["name"] == "Blake Reed"
    listed = api.get("/v1/sign-in-sessions", headers=blake.headers).json()
    assert [s["id"] for s in listed] == [blake.sessions[0].id]
    everything = str(export_json(api, blake)) + str(export_csv(api, blake))
    of_alex = [alex.id, alex.email, alex.name] + [row["id"] for rows in alex_rows.values() for row in rows]
    assert [value for value in of_alex if value in everything] == []

    # Blake's token with Alex's Sign-in Session.
    mixed = blake.headers | {"x-sign-in-session": alex.sessions[0].id}
    for method, path, body in (
        ("GET", "/v1/profile", None),
        ("PATCH", "/v1/profile", {"name": "Changed by Blake"}),
        ("GET", "/v1/sign-in-sessions", None),
        ("DELETE", "/v1/sign-in-sessions", None),
        ("GET", "/v1/export?format=json", None),
        ("POST", "/v1/account/deletion", {"confirm_email": alex.email}),
    ):
        assert api.request(method, path, json=body, headers=mixed).status_code == 401, f"{method} {path}"

    # Blake deletes everything Blake can.
    assert request_deletion(api, blake, alex.email).status_code == 422
    assert api.delete("/v1/sign-in-sessions", headers=blake.headers).status_code == 204
    again = blake.sign_in()
    deleted = api.post("/v1/account/deletion", json={"confirm_email": blake.email}, headers=again.headers)
    assert deleted.status_code == 204, deleted.text

    assert rows_holding(database, alex.id) == before
    assert profile_status(api, alex.headers) == 200


def test_REQ_005_b_database_shows_a_user_no_row_of_another_in_any_user_table(api, database, make_user):
    alex, blake = make_user("Alex Stone"), make_user("Blake Moss")
    add_rows(database, alex)
    add_rows(database, blake)
    connect_google(database, alex, b"not a real token")
    assert profile_status(api, alex.headers) == 200

    user_tables = database.rows(
        "select c.relname as name, c.relrowsecurity as row_security"
        " from pg_class c join pg_attribute a on a.attrelid = c.oid and a.attname = 'user_id'"
        " where c.relnamespace = 'public'::regnamespace and c.relkind in ('r', 'p') and not a.attisdropped"
    )

    def visible_to(user, table: str) -> set[str]:
        """The owners of the rows a query sees when run as the API's role with this user's identity."""
        try:
            rows = database.rows_as_api(f'select user_id::text as owner from "{table}"', user_id=user.id)
        except psycopg.errors.InsufficientPrivilege:
            return set()  # The API's role may not read this table at all.
        return {row["owner"] for row in rows}

    filled = set()
    for table in user_tables:
        name = table["name"]
        if database.rows(f'select 1 from "{name}" where user_id::text = %s', [alex.id]):
            filled.add(name)
        assert table["row_security"], f"{name} has no row-level security"
        assert visible_to(blake, name) <= {blake.id}, name
    assert EXPORTED_TABLES | {"google_connections"} <= filled
    for name in EXPORTED_TABLES:
        assert visible_to(alex, name) == {alex.id}, name


# REQ-006


def test_REQ_006_a_list_shows_one_entry_for_each_signed_in_device(api, make_user, page):
    user = make_user(device="Laptop browser")
    phone = user.sign_in("Phone browser")
    tablet = user.sign_in("Tablet browser")

    def listed() -> list[dict]:
        response = api.get("/v1/sign-in-sessions", headers=user.headers)
        assert response.status_code == 200, response.text
        return response.json()

    entries = listed()
    assert [(e["id"], e["device"], e["current"]) for e in entries] == [
        (tablet.id, "Tablet browser", False),
        (phone.id, "Phone browser", False),
        (user.sessions[0].id, "Laptop browser", True),
    ]
    phone.sign_out()
    assert [e["device"] for e in listed()] == ["Tablet browser", "Laptop browser"]

    # The browser that opens Settings is the third device now signed in.
    sign_in_on_web(page, user.email, user.password)
    open_page(page, "/settings")
    shown = page.get_by_role("list", name="Sign-in Sessions", exact=True).get_by_role("listitem")
    expect(shown).to_have_count(3, timeout=10_000)


def test_REQ_006_b_after_sign_out_everywhere_every_earlier_session_is_refused(api, make_user, page):
    user = make_user()
    user.sign_in("Second device")
    assert [profile_status(api, s.headers) for s in user.sessions] == [200, 200]
    sign_in_on_web(page, user.email, user.password)
    earlier = [s["id"] for s in api.get("/v1/sign-in-sessions", headers=user.headers).json()]
    assert len(earlier) == 3

    def statuses() -> list[int]:
        return [profile_status(api, user.headers | {"x-sign-in-session": s}) for s in earlier]

    assert statuses() == [200, 200, 200]
    open_page(page, "/settings")
    page.get_by_role("button", name="Sign out everywhere", exact=True).click()

    wait_until(lambda: statuses() == [401, 401, 401], "every earlier Sign-in Session is refused")
    assert profile_status(api, user.sign_in("Signed in later").headers) == 200


# REQ-007


def test_REQ_007_a_sign_in_export_and_deletion_request_each_add_one_audit_row(
    api, database, google, make_user
):
    user = make_user()
    seen: dict[object, dict] = {r["id"]: r for r in database.rows("select * from audit_log")}
    refs = set()

    def new_events() -> list[str]:
        new = [r for r in database.rows("select * from audit_log order by at") if r["id"] not in seen]
        seen.update({r["id"]: r for r in new})
        refs.update(r["user_ref"] for r in new)
        return [r["event"] for r in new]

    assert profile_status(api, user.headers) == 200
    assert new_events() == ["sign_in"]
    assert profile_status(api, user.headers) == 200
    assert new_events() == [], "a sign-in is recorded once per Sign-in Session"
    assert profile_status(api, user.sign_in("Second device").headers) == 200
    assert new_events() == ["sign_in"]

    export_json(api, user)
    assert new_events() == ["export"]
    export_csv(api, user)
    assert new_events() == ["export"]

    assert request_deletion(api, user, user.email).status_code == 204
    assert new_events() == ["deletion_requested"]
    assert len(refs) == 1, "all of one user's rows carry the same reference"


def test_REQ_007_b_api_role_cannot_update_or_delete_an_audit_row(api, database, make_user):
    user = make_user()
    known = {r["id"] for r in database.rows("select id from audit_log")}
    assert profile_status(api, user.headers) == 200
    [row] = [r for r in database.rows("select * from audit_log") if r["id"] not in known]

    for sql, params in (
        ("update audit_log set event = 'export' where id = %s", [row["id"]]),
        ("update audit_log set event = 'export'", None),
        ("delete from audit_log where id = %s", [row["id"]]),
        ("delete from audit_log", None),
        ("truncate audit_log", None),
    ):
        # Refusing with an error and touching nothing are both fine. What counts is that the row stays as it was.
        with suppress(psycopg.Error):
            database.rows_as_api(sql, params, user_id=user.id)
        assert database.rows("select * from audit_log where id = %s", [row["id"]]) == [row], sql


# REQ-008


def test_REQ_008_a_at_375px_navigation_is_reachable_and_no_page_scrolls_sideways(make_user, new_context):
    user = make_user()
    page = new_context(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True).new_page()

    def assert_fits() -> None:
        width = page.evaluate("document.documentElement.scrollWidth")
        assert width <= 375, f"{page.url} is {width}px wide"

    for path in ("sign-up", "sign-in", "forgot-password", "reset-password?token=any"):
        open_page(page, f"/auth/{path}")
        expect(page.get_by_role("button").first).to_be_visible()
        assert_fits()

    sign_in_on_web(page, user.email, user.password)
    for start in NAVIGATION:
        open_page(page, f"/{start.lower()}")
        assert_fits()
        for target in NAVIGATION:
            expect(navigation_link(page, target)).to_be_visible()
    for target in [*NAVIGATION[1:], NAVIGATION[0]]:
        navigation_link(page, target).click()
        expect(page).to_have_url(re.compile(rf"/{target.lower()}(\?|$)"), timeout=10_000)
    open_page(page, "/settings")
    expect(page.locator("time[datetime]").first).to_be_visible()
    assert_fits()


def test_REQ_008_b_browser_accepts_the_web_app_as_installable(page):
    open_page(page, "/")
    browser_tools = page.context.new_cdp_session(page)

    def problems() -> list[str]:
        errors = browser_tools.send("Page.getInstallabilityErrors")["installabilityErrors"]
        # Every Playwright context counts as incognito, which says nothing about the app.
        return [e["errorId"] for e in errors if e["errorId"] != "in-incognito"]

    deadline = time.monotonic() + 5
    while problems() and time.monotonic() < deadline:
        time.sleep(0.2)
    assert problems() == []


# Edge cases


def test_EC_1_revoked_sign_in_session_is_refused_while_its_token_is_still_valid(api, make_user):
    user = make_user()
    other = user.sign_in("Another device")
    assert [profile_status(api, s.headers) for s in user.sessions] == [200, 200]

    other.sign_out()

    assert profile_status(api, other.headers) == 401
    # The same token is still good: with a Sign-in Session that exists, it is accepted.
    still_valid = other.headers | {"x-sign-in-session": user.sessions[0].id}
    assert profile_status(api, still_valid) == 200


def test_EC_2_registering_a_taken_email_does_not_reveal_the_account(make_user, new_context, new_email):
    taken, free = make_user(), new_email()

    def register(email: str) -> tuple[str, str]:
        page = new_context().new_page()
        register_on_web(page, "Robin Vale", email, "a-long-enough-password")
        shown = page.locator("body").inner_text()
        return unquote(page.url).replace(email, "EMAIL"), shown.replace(email, "EMAIL")

    assert register(taken.email) == register(free)
    taken.sign_in()  # Raises if the second registration changed the account's password.


def test_EC_3_google_unreachable_during_deletion_rows_go_and_revoke_is_retried(
    api, api_env, database, google, make_user, monkeypatch, run_job
):
    user = make_user()
    add_rows(database, user)
    connect_google(database, user, encrypt_token("google-token-of-ec-3", api_env, monkeypatch))
    google.reachable = False

    assert request_deletion(api, user, user.email).status_code == 204
    assert rows_holding(database, user.id) == {}
    assert google.revoked == []

    google.reachable = True
    run_job("google_revoke")
    assert set(google.revoked) == {"google-token-of-ec-3"}
