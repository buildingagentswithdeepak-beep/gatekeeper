"""Packager adapter: the graph's PackagePreparer seam (SPEC §4.6) backed by the real package.

Reads the job row from the ledger, drafts the cover note via the LLM, writes package.md and
returns its path. Needs an LLM client; nothing here submits to LinkedIn.
"""

from __future__ import annotations

from pathlib import Path

from gatekeeper.ledger import Ledger
from gatekeeper.models import CandidateProfile
from gatekeeper.package import LlmCoverNoteWriter, prepare


class LedgerPackager:
    def __init__(self, *, ledger: Ledger, writer: LlmCoverNoteWriter, profile: CandidateProfile,
                 artifacts_dir: str | Path) -> None:
        self._ledger = ledger
        self._writer = writer
        self._profile = profile
        self._artifacts = Path(artifacts_dir)

    def prepare(self, job_id: int) -> str:
        job = self._ledger.get_job(job_id)
        path = prepare(job=job, description=job["description"] or "", profile=self._profile,
                       writer=self._writer, artifacts_dir=self._artifacts)
        return str(path)
