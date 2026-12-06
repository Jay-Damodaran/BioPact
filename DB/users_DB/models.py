"""Users, consent records and login credentials. Written by login_consent (Reyan); read by pact_services.

`User.id` is our own ID and is the only user ID that may appear in URLs, API
responses or the browser. `sensorbio_user_id` stays on the server: data_sync uses
it to map SensorBio data to our users.
"""
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel

from DB.common import utc_now


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    display_name: str
    sensorbio_user_id: Optional[str] = Field(default=None, unique=True, index=True)
    created_at: datetime = Field(default_factory=utc_now)


class Consent(SQLModel, table=True):
    """One row per consent version a user accepted. Latest row wins."""

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    terms_version: str
    share_progress: bool = True  # progress vs own baseline, shown to pact members
    share_raw_values: bool = False  # raw numbers (never HRV/stress) shown to members
    accepted_at: datetime = Field(default_factory=utc_now)


class Credential(SQLModel, table=True):
    """Email and password hash for logging in. One per user.

    The password itself is never stored: only a salted scrypt hash (login_consent/passwords.py).
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", unique=True, index=True)
    email: str = Field(unique=True, index=True)  # lowercased
    password_hash: str
    created_at: datetime = Field(default_factory=utc_now)
