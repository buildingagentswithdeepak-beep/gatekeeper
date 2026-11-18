"""Scheduler (SPEC §4.1): jittered search runs in waking hours + hourly sweeper (SPEC §6.9).

Jitter is injected via a Random so tests are deterministic. APScheduler owns the trigger
loop; the schedule computation is pure and unit-tested.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import datetime, time, timedelta

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from gatekeeper.clock import Clock

JITTER_MINUTES = 20  # SPEC §4.1: ±20 min
WAKING_START = time(8, 0)
WAKING_END = time(22, 0)


def jittered_run_times(
    day: datetime, runs_per_day: int, rng: random.Random
) -> list[datetime]:
    """Evenly spaced anchors across waking hours, each offset by ±JITTER_MINUTES."""
    if runs_per_day < 1:
        raise ValueError("runs_per_day must be >= 1")
    start = day.replace(hour=WAKING_START.hour, minute=0, second=0, microsecond=0)
    end = day.replace(hour=WAKING_END.hour, minute=0, second=0, microsecond=0)
    span = (end - start) / runs_per_day
    times = []
    for i in range(runs_per_day):
        anchor = start + span * (i + 0.5)
        offset = timedelta(minutes=rng.uniform(-JITTER_MINUTES, JITTER_MINUTES))
        times.append(anchor + offset)
    return times


def next_due(now: datetime, schedule: list[datetime]) -> datetime | None:
    """Earliest scheduled time strictly after `now`, or None when today's runs are done."""
    future = [t for t in schedule if t > now]
    return min(future) if future else None


class Scheduler:
    """Owns the run loop. `run_search` and `sweep` are injected callables (no LinkedIn here)."""

    def __init__(
        self,
        *,
        clock: Clock,
        run_search: Callable[[], None],
        sweep: Callable[[], None],
        runs_per_day: int = 3,
        rng: random.Random | None = None,
    ) -> None:
        self._clock = clock
        self._run_search = run_search
        self._sweep = sweep
        self._runs_per_day = runs_per_day
        self._rng = rng or random.Random()

    def plan_day(self, day: datetime) -> list[datetime]:
        return jittered_run_times(day, self._runs_per_day, self._rng)

    def build(self) -> BlockingScheduler:
        sched = BlockingScheduler(timezone="UTC")
        sched.add_job(self._sweep, IntervalTrigger(hours=1), id="sweep", replace_existing=True)
        for i, when in enumerate(self.plan_day(self._clock.now())):
            sched.add_job(self._run_search, "date", run_date=when, id=f"search-{i}")
        return sched
