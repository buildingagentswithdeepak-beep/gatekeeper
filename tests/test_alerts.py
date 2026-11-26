"""Job alert loop tests (offline, injected clock and sleep). Covers: runs fire at planned times,
a failed cycle does not stop later cycles, a new day replans, and sleeps are never negative."""

import random
from datetime import UTC, datetime, timedelta

from gatekeeper.alerts import plan, run_loop


class FakeClock:
    def __init__(self, start):
        self.t = start
        self.slept = []

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.t = self.t + timedelta(seconds=seconds)


def test_plan_gives_sorted_jittered_times_inside_waking_hours():
    times = plan(datetime(2026, 11, 20, tzinfo=UTC), 3, random.Random(1))
    assert times == sorted(times) and len(times) == 3
    assert all(8 <= t.hour < 22 for t in times)


def test_each_planned_run_executes_once():
    clock = FakeClock(datetime(2026, 11, 20, 7, 0, tzinfo=UTC))
    calls = []
    done = run_loop(now=clock.now, sleep=clock.sleep, run_cycle=lambda: calls.append(clock.t),
                    runs_per_day=3, rng=random.Random(2), max_cycles=3)
    assert done == 3 and len(calls) == 3


def test_failed_cycle_does_not_stop_later_cycles():
    clock = FakeClock(datetime(2026, 11, 20, 7, 0, tzinfo=UTC))
    state = {"n": 0}

    def flaky():
        state["n"] += 1
        if state["n"] == 1:
            raise RuntimeError("LinkedIn timeout")

    done = run_loop(now=clock.now, sleep=clock.sleep, run_cycle=flaky,
                    runs_per_day=2, rng=random.Random(3), max_cycles=2)
    assert done == 2 and state["n"] == 2


def test_loop_replans_for_the_next_day():
    clock = FakeClock(datetime(2026, 11, 20, 21, 30, tzinfo=UTC))
    calls = []
    run_loop(now=clock.now, sleep=clock.sleep, run_cycle=lambda: calls.append(clock.t),
             runs_per_day=2, rng=random.Random(4), max_cycles=3)
    assert len({c.date() for c in calls}) == 2


def test_sleeps_are_never_negative():
    clock = FakeClock(datetime(2026, 11, 20, 9, 0, tzinfo=UTC))
    run_loop(now=clock.now, sleep=clock.sleep, run_cycle=lambda: None,
             runs_per_day=3, rng=random.Random(5), max_cycles=3)
    assert clock.slept and all(s >= 0 for s in clock.slept)
