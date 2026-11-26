"""Approval gate service (SPEC §4.4, §5, §13): tap handling, reconciler and sweeper.

Ordering contract for a tap (SPEC §4.4.2):
  1. Owner allow-list check at the transport edge (here: chat_id argument).
  2. Ledger conditional UPDATE (NOTIFIED -> APPROVED/SKIPPED) = idempotency mutex.
  3. Only the race winner issues graph Command(resume=...).
The reconciler re-issues the resume for APPROVED jobs whose thread is still parked at the
gate (crash between ledger commit and resume). Duplicate resumes are harmless (SPEC §5).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from langgraph.types import Command

from gatekeeper.callbacks import Tap
from gatekeeper.clock import Clock
from gatekeeper.graph import GATE_NODE, thread_config
from gatekeeper.ledger import Ledger
from gatekeeper.state_machine import JobState, SubmitMode
from gatekeeper.submitter import EasyApplyDriver

ALREADY_HANDLED = "Already handled"


@dataclass(frozen=True)
class TapResult:
    accepted: bool
    message: str


class GateService:
    def __init__(
        self,
        *,
        ledger: Ledger,
        graph: Any,
        clock: Clock,
        owner_chat_id: int,
        ttl: timedelta,
        stuck_after: timedelta,
        submitter: EasyApplyDriver | None = None,
    ) -> None:
        self._ledger = ledger
        self._graph = graph
        self._clock = clock
        self._owner = owner_chat_id
        self._ttl = ttl
        self._stuck_after = stuck_after
        self._submitter = submitter

    # ---- notify --------------------------------------------------------------
    def notify(self, job_id: int) -> datetime:
        """SCORED -> NOTIFIED, then park the graph thread at approval_gate (SPEC §6 step 5)."""
        expires = self._clock.now() + self._ttl
        if not self._ledger.mark_notified(job_id, expires):
            raise RuntimeError(f"job {job_id} is not SCORED")
        self._graph.invoke({"job_id": job_id}, config=thread_config(job_id))
        return expires

    # ---- taps ----------------------------------------------------------------
    def events_for(self, job_id: int) -> list[dict]:
        """Audit trail for one job (read-only; the transport uses it to find the package path)."""
        return self._ledger.events_for(job_id)

    def handle_tap(self, tap: Tap, chat_id: int) -> TapResult:
        if chat_id != self._owner:
            return TapResult(False, "unauthorized chat")  # SPEC §4.4 allow-list
        if tap.action == "skip":
            if not self._ledger.skip(tap.job_id):
                return TapResult(False, ALREADY_HANDLED)
            self._resume(tap.job_id, {"decision": "skip"})
            return TapResult(True, "skipped")

        mode = SubmitMode.APPLY if tap.action == "approve_apply" else SubmitMode.PACKAGE
        if not self._ledger.approve(tap.job_id, mode):
            return TapResult(False, ALREADY_HANDLED)
        self._ledger.record_event(tap.job_id, "TAP", {"action": tap.action})
        self._resume(tap.job_id, {"decision": "approve", "mode": mode.value})
        return TapResult(True, "approved")

    def _resume(self, job_id: int, value: dict[str, str]) -> None:
        self._graph.invoke(Command(resume=value), config=thread_config(job_id))

    # ---- sweeper (SPEC §6 step 9, §13) ---------------------------------------
    def sweep(self) -> dict[str, list[int]]:
        expired = self._ledger.expire_stale()
        stuck = self._ledger.fail_stuck_submitting(self._stuck_after)
        reparked = self._repark_unparked()
        reconciled = self._reconcile_unresumed()
        retried = self._retry_cap_deferred()
        return {
            "expired": expired,
            "stuck_failed": stuck,
            "reparked": reparked,
            "reconciled": reconciled,
            "cap_retried": retried,
        }

    def _repark_unparked(self) -> list[int]:
        """NOTIFIED with no parked thread (crash/failed invoke after ledger commit) -> re-park.

        Re-invoking the graph on a fresh thread runs approval_gate once and pauses at
        interrupt(); no submit node is reached, so this is safe to repeat.
        """
        fixed: list[int] = []
        for job in self._ledger.list_by_state(JobState.NOTIFIED):
            job_id = int(job["id"])
            if self._graph.get_state(thread_config(job_id)).next == (GATE_NODE,):
                continue
            self._graph.invoke({"job_id": job_id}, config=thread_config(job_id))
            self._ledger.record_event(job_id, "RESUME_RECONCILED", {"repark": True})
            fixed.append(job_id)
        return fixed

    def _retry_cap_deferred(self) -> list[int]:
        """Cap-deferred jobs stay APPROVED[apply] with a completed thread (SPEC §4.4.5, §6.9).

        Each retry passes through the same cap transaction; no bypass.
        """
        if self._submitter is None:
            return []
        retried: list[int] = []
        for job in self._ledger.list_by_state(JobState.APPROVED):
            if job["submit_mode"] != SubmitMode.APPLY.value:
                continue
            job_id = int(job["id"])
            snapshot = self._graph.get_state(thread_config(job_id))
            if snapshot.next:  # still parked somewhere; reconciler owns it
                continue
            if self._ledger.begin_submission(job_id):
                self._submitter.run(job_id)
                retried.append(job_id)
        return retried

    def _reconcile_unresumed(self) -> list[int]:
        """APPROVED jobs whose thread is still parked at the gate get a re-issued resume."""
        fixed: list[int] = []
        for job in self._ledger.list_by_state(JobState.APPROVED):
            job_id = int(job["id"])
            snapshot = self._graph.get_state(thread_config(job_id))
            if tuple(snapshot.next) != (GATE_NODE,):
                continue
            self._resume(job_id, {"decision": "approve", "mode": job["submit_mode"]})
            self._ledger.record_event(job_id, "RESUME_RECONCILED", {"mode": job["submit_mode"]})
            fixed.append(job_id)
        return fixed
