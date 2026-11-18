"""Scheduler tests (offline, deterministic RNG). Covers spacing, jitter bounds, and next-due."""

import random
from datetime import UTC, datetime, timedelta

import pytest

from gatekeeper.clock import FixedClock
from gatekeeper.scheduler import (
    JITTER_MINUTES,
    WAKING_END,
    WAKING_START,
    Scheduler,
    jittered_run_times,
    next_due,
)

DAY = datetime(2026, 11, 18, 0, 0, tzinfo=UTC)


def test_three_runs_per_day_inside_waking_hours_with_jitter_bounds():
    times = jittered_run_times(DAY, 3, random.Random(7))
    assert len(times) == 3
    for t in times:
        assert WAKING_START.hour - 1 <= t.hour <= WAKING_END.hour + 1
    anchors_span = (
        DAY.replace(hour=WAKING_END.hour) - DAY.replace(hour=WAKING_START.hour)
    ) / 3
    for i, t in enumerate(times):
        anchor = DAY.replace(hour=WAKING_START.hour) + anchors_span * (i + 0.5)
        assert abs((t - anchor).total_seconds()) <= JITTER_MINUTES * 60


def test_same_seed_gives_same_schedule_different_seed_differs():
    a = jittered_run_times(DAY, 3, random.Random(1))
    b = jittered_run_times(DAY, 3, random.Random(1))
    c = jittered_run_times(DAY, 3, random.Random(2))
    assert a == b and a != c


def test_rejects_non_positive_run_count():
    with pytest.raises(ValueError):
        jittered_run_times(DAY, 0, random.Random(0))


def test_next_due_returns_earliest_future_run_or_none():
    schedule = [DAY + timedelta(hours=h) for h in (9, 13, 17)]
    assert next_due(DAY + timedelta(hours=10), schedule) == DAY + timedelta(hours=13)
    assert next_due(DAY + timedelta(hours=18), schedule) is None


def test_scheduler_plans_configured_run_count():
    clock = FixedClock(DAY)
    s = Scheduler(clock=clock, run_search=lambda: None, sweep=lambda: None,
                  runs_per_day=4, rng=random.Random(3))
    assert len(s.plan_day(DAY)) == 4


def test_build_registers_hourly_sweep_and_search_jobs():
    clock = FixedClock(DAY)
    calls = {"search": 0, "sweep": 0}
    s = Scheduler(clock=clock, run_search=lambda: calls.__setitem__("search", 1),
                  sweep=lambda: calls.__setitem__("sweep", 1), rng=random.Random(5))
    sched = s.build()
    ids = {j.id for j in sched.get_jobs()}
    assert "sweep" in ids
    assert {"search-0", "search-1", "search-2"} <= ids
    sweep_job = next(j for j in sched.get_jobs() if j.id == "sweep")
    assert sweep_job.trigger.interval == timedelta(hours=1)
