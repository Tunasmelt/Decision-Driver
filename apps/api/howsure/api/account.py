"""Routes for the profile, Sign-in Sessions, export and account deletion."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, time
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, field_validator

from howsure.api.auth import SignedIn, not_signed_in, signed_in
from howsure.flows import account

Weekday = Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
User = Annotated[SignedIn, Depends(signed_in)]


class Problem(BaseModel):
    """`detail` is a sentence for the user, or a list of fields that have the wrong type."""

    detail: str | list[Any]


class Profile(BaseModel):
    name: str
    time_zone: str | None
    language: Literal["en"]
    week_start_day: Weekday
    work_start: str
    work_end: str

    @field_validator("work_start", "work_end", mode="before")
    @classmethod
    def hours_and_minutes(cls, value: time) -> str:
        return f"{value:%H:%M}"


class ProfileChanges(BaseModel):
    """Send only the fields to change."""

    name: str | None = None
    time_zone: str | None = None
    language: Literal["en"] | None = None
    week_start_day: Weekday | None = None
    work_start: str | None = None
    work_end: str | None = None


class SignInSession(BaseModel):
    id: UUID
    device: str | None
    signed_in_at: datetime
    current: bool


class DeletionRequest(BaseModel):
    confirm_email: str


router = APIRouter(tags=["account"], responses={401: {"model": Problem}, 503: {"model": Problem}})


@contextmanager
def _refusals_as_answers() -> Iterator[None]:
    try:
        yield
    except account.AccountRuleError as error:
        raise HTTPException(422, str(error)) from error
    except account.AccountGoneError as error:
        raise not_signed_in() from error


@router.get("/profile", operation_id="get_profile")
def get_profile(user: User) -> Profile:
    with _refusals_as_answers():
        return Profile(**account.get_profile(user.user_id))


@router.patch("/profile", operation_id="update_profile", responses={422: {"model": Problem}})
def update_profile(changes: ProfileChanges, user: User) -> Profile:
    with _refusals_as_answers():
        return Profile(**account.update_profile(user.user_id, changes.model_dump(exclude_unset=True)))


@router.get("/sign-in-sessions", operation_id="list_sign_in_sessions")
def list_sign_in_sessions(user: User) -> list[SignInSession]:
    return [
        SignInSession(**session, current=session["id"] == user.session_id)
        for session in account.list_sign_in_sessions(user.user_id)
    ]


@router.delete("/sign-in-sessions", operation_id="sign_out_everywhere", status_code=204)
def sign_out_everywhere(user: User) -> None:
    account.sign_out_everywhere(user.user_id)


@router.get(
    "/export",
    operation_id="export_data",
    response_model=dict[str, list[dict[str, Any]]],
    responses={200: {"content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}},
)
def export_data(format: Literal["json", "csv"], user: User, response: Response) -> Any:
    """`json` is one object with a list of rows per table. `csv` is a zip with one file per table."""
    tables = account.export_data(user.user_id)
    if format == "csv":
        return Response(
            account.csv_zip(tables),
            media_type="application/zip",
            headers={"content-disposition": 'attachment; filename="howsure-export.zip"'},
        )
    response.headers["content-disposition"] = 'attachment; filename="howsure-export.json"'
    return {table: rows for table, (_, rows) in tables.items()}


@router.post(
    "/account/deletion", operation_id="delete_account", status_code=204, responses={422: {"model": Problem}}
)
def delete_account(request: DeletionRequest, user: User) -> None:
    with _refusals_as_answers():
        account.delete_account(user.user_id, request.confirm_email)
