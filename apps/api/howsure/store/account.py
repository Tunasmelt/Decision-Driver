"""Queries for profiles, Sign-in Sessions, exports, deletion and the audit log."""

from uuid import UUID


def get_profile(user_id: UUID):
    raise NotImplementedError


def update_profile(user_id: UUID, changes: dict):
    raise NotImplementedError


def list_sign_in_sessions(user_id: UUID):
    raise NotImplementedError


def delete_sign_in_sessions(user_id: UUID):
    raise NotImplementedError


def export_rows(user_id: UUID):
    raise NotImplementedError


def delete_user(user_id: UUID):
    raise NotImplementedError
