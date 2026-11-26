"""Discovery -> scoring batch stage (SPEC §6 steps 3-4). Searcher/Telegram are out of scope here.

Per-listing failures are isolated: a scoring error leaves the job DISCOVERED so the next
run retries it (SPEC §13 LLM endpoint down). Nothing is silently dropped: below-threshold
jobs are recorded as SCORED_OUT.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from gatekeeper import log as gklog
from gatekeeper.ledger import Ledger
from gatekeeper.models import CandidateProfile, RawJob
from gatekeeper.scorer import FitScorer, is_shortlisted

LOG = gklog.get("pipeline")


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
                LOG.debug("skip duplicate %s", raw.linkedin_job_id)
                continue
        else:
            report.new_jobs += 1
        LOG.info("score %s: %s @ %s", raw.linkedin_job_id, raw.title[:50], raw.company[:30])
        try:
            assessment = scorer.score(raw, profile)
        except Exception as exc:  # noqa: BLE001 - isolate LLM failure; job stays DISCOVERED
            report.errors.append(f"{raw.linkedin_job_id}: {exc!r}")
            LOG.error("score failed %s: %r (will retry next run)", raw.linkedin_job_id, exc)
            continue
        ok = is_shortlisted(assessment, threshold)
        ledger.record_score(job_id, assessment, shortlisted=ok)
        verdict = "SHORTLIST" if ok else "scored out"
        LOG.info("  -> %d/10 %s (%s)", assessment.fit_score, verdict,
                 assessment.hard_blockers[0] if assessment.hard_blockers else "no blockers")
        (report.shortlisted if ok else report.scored_out).append(job_id)
    return report
