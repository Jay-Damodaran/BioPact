"""Login credentials. Written only by login_consent.service.

Kept in Reyan's folder (not DB/users_DB) so login needs no change to Jay's models.
The password itself is never stored: only a salted scrypt hash (see passwords.py).
"""
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel

from DB.common import utc_now


class Credential(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", unique=True, index=True)
    email: str = Field(unique=True, index=True)  # lowercased
    password_hash: str
    created_at: datetime = Field(default_factory=utc_now)
