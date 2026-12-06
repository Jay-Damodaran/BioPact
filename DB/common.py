"""Small helpers shared by every table module."""
from datetime import datetime, timezone


def utc_now() -> datetime:
    """Timezone-aware 'now' for created_at style columns."""
    return datetime.now(timezone.utc)
