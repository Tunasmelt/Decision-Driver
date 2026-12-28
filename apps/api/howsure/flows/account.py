"""Use cases for a user's own account."""

from uuid import UUID


def get_profile(user_id: UUID):
    raise NotImplementedError


def update_profile(user_id: UUID, changes: dict):
    raise NotImplementedError


def export_data(user_id: UUID):
    raise NotImplementedError


def delete_account(user_id: UUID, confirm_email: str):
    raise NotImplementedError


def retry_google_revocations():
    raise NotImplementedError
