"""Fit scoring (SPEC §4.3). Scorer is a Protocol; FakeScorer is the offline provider.

The live OpenAI-compatible provider and the `gatekeeper doctor` round-trip are NOT part
of this slice (see Validation gaps). Scorers must never be the router: they return a
FitAssessment and the deterministic shortlist rule decides.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from gatekeeper.models import CandidateProfile, FitAssessment, RawJob


class FitScorer(Protocol):
    def score(self, job: RawJob, profile: CandidateProfile) -> FitAssessment: ...


def is_shortlisted(assessment: FitAssessment, threshold: int) -> bool:
    """SPEC §4.3 shortlist rule: score >= threshold AND no blockers AND contract confirmed."""
    return (
        assessment.fit_score >= threshold
        and not assessment.hard_blockers
        and assessment.is_contract_confirmed
    )


class FakeScorer:
    """Deterministic scorer. Scores come from a fixed map or a callable; records calls."""

    def __init__(
        self,
        scores: dict[str, FitAssessment] | None = None,
        default: FitAssessment | None = None,
        factory: Callable[[RawJob], FitAssessment] | None = None,
    ) -> None:
        self._scores = scores or {}
        self._default = default
        self._factory = factory
        self.calls: list[str] = []

    def score(self, job: RawJob, profile: CandidateProfile) -> FitAssessment:
        self.calls.append(job.linkedin_job_id)
        if job.linkedin_job_id in self._scores:
            return self._scores[job.linkedin_job_id]
        if self._factory is not None:
            return self._factory(job)
        if self._default is not None:
            return self._default
        raise LookupError(f"FakeScorer has no assessment for {job.linkedin_job_id}")
