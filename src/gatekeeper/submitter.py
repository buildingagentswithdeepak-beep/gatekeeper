"""Submitter seams (SPEC §4.5 EasyApplyDriver, §4.6 PackagePreparer). Offline fakes only.

The live Playwright driver is not implemented in this slice (see Validation gaps). The
Protocols fix the contract: the driver must call Ledger.mark_final_submit_clicked before
the final click and must report success/failure through the ledger.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from gatekeeper.ledger import Ledger


class EasyApplyDriver(Protocol):
    def run(self, job_id: int) -> None: ...


class PackagePreparer(Protocol):
    def prepare(self, job_id: int) -> str: ...


class LedgerEasyApply:
    """Orchestrates one Easy Apply attempt against the ledger; the browser step is injected.

    `step` performs the modal walk and returns True on a confirmed submit, or raises
    StepAborted before the final click. Only this class touches the ledger for the
    SUBMITTING lifecycle, which keeps the §4.4.5 cap rules in one place.
    """

    class StepAborted(Exception):
        def __init__(self, reason: str, *, after_final_click: bool = False) -> None:
            super().__init__(reason)
            self.reason = reason
            self.after_final_click = after_final_click

    def __init__(self, ledger: Ledger, step) -> None:
        self._ledger = ledger
        self._step = step

    def run(self, job_id: int) -> None:
        try:
            self._step(job_id, lambda: self._ledger.mark_final_submit_clicked(job_id))
        except self.StepAborted as exc:
            self._ledger.fail_submission(job_id, reason=exc.reason)
            return
        except Exception as exc:  # noqa: BLE001 - unknown error after dispatch; never refund
            self._ledger.fail_submission(job_id, reason=f"unexpected: {exc!r}")
            return
        self._ledger.complete_submission(job_id)


class FakePackagePreparer:
    def __init__(self, base_dir: str) -> None:
        self._base_dir = base_dir
        self.prepared: list[int] = []

    def prepare(self, job_id: int) -> str:
        self.prepared.append(job_id)
        return str(Path(self._base_dir) / str(job_id) / "package")
