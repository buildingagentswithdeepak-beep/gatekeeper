"""Injectable UTC clock (SPEC §7 timestamps, §4.4 TTL, §13 SUBMITTING age).

All time-dependent logic reads time through this seam so TTL, cap-day rollover and
stuck-submission sweeps are deterministic under test.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock:
    def __init__(self, start: datetime) -> None:
        if start.tzinfo is None:
            raise ValueError("FixedClock requires a timezone-aware datetime")
        self._now = start.astimezone(UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now = self._now + delta


def iso(dt: datetime) -> str:
    """Fixed-width UTC ISO-8601 string; lexicographic order == chronological order."""
    if dt.tzinfo is None:
        raise ValueError("naive datetime is not allowed in the ledger")
    return dt.astimezone(UTC).isoformat(timespec="microseconds")
