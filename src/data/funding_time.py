"""Parse and format next funding times for exchanges."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


def parse_timestamp(value: object | None) -> datetime | None:
    """Parse exchange timestamp (ms int/str or ISO string)."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.isdigit():
                ts = int(stripped)
                if ts > 1_000_000_000_000:
                    ts //= 1000
                return datetime.fromtimestamp(ts, tz=timezone.utc)
            return datetime.fromisoformat(stripped.replace("Z", "+00:00"))
        if isinstance(value, (int, float)):
            ts = int(value)
            if ts > 1_000_000_000_000:
                ts //= 1000
            return datetime.fromtimestamp(ts, tz=timezone.utc)
    except (ValueError, TypeError, OSError):
        return None
    return None


def estimate_next_funding_time(
    interval_minutes: int = 480,
    *,
    now: datetime | None = None,
) -> datetime:
    """Estimate next funding boundary from interval (default 8h UTC slots)."""
    reference = now or datetime.now(timezone.utc)
    interval = max(int(interval_minutes), 1)
    interval_hours = interval / 60.0

    if interval_hours >= 1:
        hours = int(interval_hours)
        if 24 % hours == 0:
            slot_start = reference.replace(minute=0, second=0, microsecond=0)
            while True:
                if slot_start > reference and slot_start.hour % hours == 0:
                    return slot_start
                slot_start += timedelta(hours=1)
                if slot_start.day != reference.day and slot_start.hour == 0:
                    break

    interval_seconds = interval * 60
    ts = int(reference.timestamp())
    next_ts = ((ts // interval_seconds) + 1) * interval_seconds
    return datetime.fromtimestamp(next_ts, tz=timezone.utc)


def resolve_next_funding_time(
    explicit: datetime | None,
    interval_minutes: int = 480,
    *,
    now: datetime | None = None,
) -> datetime:
    """Use API time when present, otherwise estimate from funding interval."""
    if explicit is not None:
        return explicit
    return estimate_next_funding_time(interval_minutes, now=now)


def format_time_to_funding(dt: datetime | None, *, now: datetime | None = None) -> str:
    """Human-readable countdown to funding (e.g. '7h 44m')."""
    if dt is None:
        return "—"
    reference = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    diff = (dt - reference).total_seconds()
    if diff < 0:
        return "now"
    hours = int(diff // 3600)
    minutes = int((diff % 3600) // 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    if minutes > 0:
        return f"{minutes}m"
    return "now"
