"""Timestamps are stored in UTC without a timezone, on SQLite and Postgres alike."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def zone_named(name: str | None) -> ZoneInfo | None:
    """The timezone with this IANA name, None if there is no such thing."""
    try:
        return ZoneInfo(name) if name else None
    except (KeyError, ValueError, OSError):
        return None
