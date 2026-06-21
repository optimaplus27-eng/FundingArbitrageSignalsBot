"""Tests for funding time parsing and formatting."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from src.data.funding_time import (
    estimate_next_funding_time,
    format_time_to_funding,
    parse_timestamp,
    resolve_next_funding_time,
)


def test_parse_timestamp_milliseconds() -> None:
    dt = parse_timestamp(1_700_000_000_000)
    assert dt is not None
    assert dt.tzinfo == timezone.utc


def test_format_time_to_funding_hours_minutes() -> None:
    now = datetime(2026, 6, 21, 12, 0, tzinfo=timezone.utc)
    target = now + timedelta(hours=7, minutes=44)
    assert format_time_to_funding(target, now=now) == "7h 44m"


def test_resolve_next_funding_uses_explicit_time() -> None:
    explicit = datetime(2026, 6, 21, 16, 0, tzinfo=timezone.utc)
    resolved = resolve_next_funding_time(explicit, 480)
    assert resolved == explicit


def test_resolve_next_funding_estimates_when_missing() -> None:
    now = datetime(2026, 6, 21, 10, 30, tzinfo=timezone.utc)
    resolved = resolve_next_funding_time(None, 480, now=now)
    assert resolved > now


def test_estimate_next_funding_8h_slots() -> None:
    now = datetime(2026, 6, 21, 7, 30, tzinfo=timezone.utc)
    nxt = estimate_next_funding_time(480, now=now)
    assert nxt.hour == 8
    assert nxt > now
