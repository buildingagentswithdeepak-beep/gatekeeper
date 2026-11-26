"""Alert schedule tests (offline). Covers fixed local times (exact, no jitter), parsing and
rejection of bad times, and that fixed times replan each day."""

import random
from datetime import UTC, datetime, timedelta

import pytest

from gatekeeper.alerts import parse_times, plan, run_loop


class FakeClock:
    def __init__(self, start):
        self.t = start
        self.slept = []

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.t = self.t + timedelta(seconds=seconds)


def test_parse_times_sorts_and_accepts_a_list():
    assert [t.strftime("%H:%M") for t in parse_times("18:30, 14:00")] == ["14:00", "18:30"]


@pytest.mark.parametrize("bad", ["2pm", "25:00", "", "14"])
def test_parse_times_rejects_anything_that_is_not_hh_mm(bad):
    with pytest.raises(ValueError):
        parse_times(bad)


def test_fixed_time_plans_exactly_that_local_time_without_jitter():
    day = datetime(2026, 11, 22, 9, 0)
    times = plan(day, 3, random.Random(1), fixed=parse_times("14:00"))
    assert [t.strftime("%H:%M") for t in times] == ["14:00"]


def test_fixed_time_fires_at_two_pm_exactly():
    clock = FakeClock(datetime(2026, 11, 22, 13, 0))
    calls = []
    run_loop(now=clock.now, sleep=clock.sleep, run_cycle=lambda: calls.append(clock.t),
             runs_per_day=3, rng=random.Random(2), fixed=parse_times("14:00"), max_cycles=1)
    assert calls and calls[0].strftime("%H:%M") == "14:00"


def test_fixed_times_replan_each_day():
    clock = FakeClock(datetime(2026, 11, 22, 15, 0))
    calls = []
    run_loop(now=clock.now, sleep=clock.sleep, run_cycle=lambda: calls.append(clock.t),
             runs_per_day=3, rng=random.Random(3), fixed=parse_times("14:00"), max_cycles=2)
    assert [c.strftime("%d %H:%M") for c in calls] == ["23 14:00", "24 14:00"]


def test_no_fixed_times_keeps_the_jittered_default():
    times = plan(datetime(2026, 11, 22, tzinfo=UTC), 3, random.Random(4))
    assert len(times) == 3 and all(8 <= t.hour < 22 for t in times)
