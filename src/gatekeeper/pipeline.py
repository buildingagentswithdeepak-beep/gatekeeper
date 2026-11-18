"""Discovery -> scoring batch stage (SPEC §6 steps 3-4). Searcher/Telegram are out of scope here.

Per-listing failures are isolated: a scoring error leaves the job DISCOVERED so the next
run retries it (SPEC §13 LLM endpoint down). Nothing is silently dropped: below-threshold
jobs are recorded as SCORED_OUT.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from gatekeeper.ledger import Ledger
from gatekeeper.models import CandidateProfile, RawJob
from gatekeeper.scorer import FitScorer, is_shortlisted


@dataclass
class ScoringReport:
    new_jobs: int = 0
    duplicates: int = 0
    shortlisted: list[int] = field(default_factory=list)
    scored_out: list[int] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def discover_and_score(
    *,
    ledger: Ledger,
    scorer: FitScorer,
    profile: CandidateProfile,
    threshold: int,
    listings: Iterable[RawJob],
) -> ScoringReport:
    report = ScoringReport()
    for raw in listings:
        job_id = ledger.insert_discovered(raw)
        if job_id is None:
            job_id = ledger.pending_discovered_id(raw.linkedin_job_id)
            if job_id is None:
                report.duplicates += 1
                continue
        else:
            report.new_jobs += 1
        try:
            assessment = scorer.score(raw, profile)
        except Exception as exc:  # noqa: BLE001 - isolate LLM failure; job stays DISCOVERED
            report.errors.append(f"{raw.linkedin_job_id}: {exc!r}")
            continue
        ok = is_shortlisted(assessment, threshold)
        ledger.record_score(job_id, assessment, shortlisted=ok)
        (report.shortlisted if ok else report.scored_out).append(job_id)
    return report
