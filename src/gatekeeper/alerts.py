"""Job alert loop (SPEC §4.1, §6.9): live searches at jittered waking-hour times, or at fixed
local times you choose (`--at 14:00`). Replans each day.

Runs as its own process (`gatekeeper alerts`), next to `serve`. Each cycle is the same
search -> score -> notify path as `run --keywords`, so only new matches reach Telegram: the
ledger dedupes everything already seen. Nothing is submitted.
"""

from __future__ import annotations

import random
import time as _time
from collections.abc import Callable
from datetime import datetime, time, timedelta

from gatekeeper import log as gklog
from gatekeeper.scheduler import jittered_run_times, next_due

LOG = gklog.get("alerts")


def parse_times(spec: str) -> list[time]:
    """'14:00,18:30' -> [time(14,0), time(18,30)]. Rejects anything that isn't HH:MM."""
    out = []
    for part in spec.split(","):
        try:
            out.append(datetime.strptime(part.strip(), "%H:%M").time())
        except ValueError:
            raise ValueError(f"bad time {part.strip()!r}: use HH:MM, e.g. 14:00") from None
    if not out:
        raise ValueError("give at least one time, e.g. 14:00")
    return sorted(out)


def plan(day: datetime, runs_per_day: int, rng: random.Random,
         fixed: list[time] | None = None) -> list[datetime]:
    """Fixed local times when given (exact, no jitter), otherwise jittered waking-hour runs."""
    if fixed:
        return sorted(day.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
                      for t in fixed)
    return sorted(jittered_run_times(day, runs_per_day, rng))


def run_loop(
    *,
    now: Callable[[], datetime],
    sleep: Callable[[float], None],
    run_cycle: Callable[[], None],
    runs_per_day: int,
    rng: random.Random,
    fixed: list[time] | None = None,
    max_cycles: int | None = None,
) -> int:
    """Run cycles at planned times. Replans at each new day. Returns the number of cycles run."""
    done = 0
    day = now().date()
    schedule = plan(now(), runs_per_day, rng, fixed)
    LOG.info("planned today: %s", ", ".join(t.strftime("%H:%M") for t in schedule))
    while max_cycles is None or done < max_cycles:
        current = now()
        if current.date() != day:
            day = current.date()
            schedule = plan(current, runs_per_day, rng, fixed)
            LOG.info("planned today: %s", ", ".join(t.strftime("%H:%M") for t in schedule))
        due = next_due(current, schedule)
        if due is None:
            # today's runs are done: wait until tomorrow and replan
            tomorrow = (current + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            sleep(max(60.0, (tomorrow - current).total_seconds()))
            continue
        sleep(max(0.0, (due - current).total_seconds()))
        LOG.info("alert cycle %d at %s", done + 1, due.strftime("%H:%M"))
        try:
            run_cycle()
        except Exception as exc:  # noqa: BLE001 - one failed cycle must not stop the alerts
            LOG.error("alert cycle failed: %r (next cycle still scheduled)", exc)
        schedule = [t for t in schedule if t > due]
        done += 1
    return done


def _wall_clock() -> datetime:
    return datetime.now().astimezone()


def run_forever(run_cycle: Callable[[], None], runs_per_day: int = 3,
                fixed: list[time] | None = None) -> None:
    run_loop(now=_wall_clock, sleep=_time.sleep, run_cycle=run_cycle,
             runs_per_day=runs_per_day, rng=random.Random(), fixed=fixed)
