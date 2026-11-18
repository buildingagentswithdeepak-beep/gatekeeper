"""Search cycle (SPEC §6 steps 1-5): discover -> score -> notify shortlisted jobs.

The listing source is a seam: LinkedIn Searcher (step 5 of the plan) will implement it.
Until then, `gatekeeper run --listings <file.json>` feeds RawJob records from a file, which
is the honest dry-run input. Taps are still handled by `serve`.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from pathlib import Path

from gatekeeper.gate import GateService
from gatekeeper.ledger import Ledger
from gatekeeper.models import CandidateProfile, RawJob
from gatekeeper.pipeline import ScoringReport, discover_and_score
from gatekeeper.scorer import FitScorer

ListingSource = Callable[[], Iterable[RawJob]]


def file_listing_source(path: str | Path) -> ListingSource:
    def load() -> list[RawJob]:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return [RawJob.model_validate(item) for item in data]

    return load


def run_cycle(
    *,
    ledger: Ledger,
    gate: GateService,
    scorer: FitScorer,
    profile: CandidateProfile,
    threshold: int,
    source: ListingSource,
) -> ScoringReport:
    """One full cycle. Shortlisted jobs are notified; nothing is submitted here (SPEC §4.4)."""
    report = discover_and_score(
        ledger=ledger, scorer=scorer, profile=profile, threshold=threshold, listings=source()
    )
    for job_id in report.shortlisted:
        gate.notify(job_id)
    return report
