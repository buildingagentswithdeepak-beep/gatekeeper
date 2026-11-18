"""Scoring-stage tests (SPEC §6 steps 3-4, §13 LLM failure isolation)."""

from gatekeeper.models import CandidateProfile
from gatekeeper.pipeline import discover_and_score
from gatekeeper.scorer import FakeScorer

PROFILE = CandidateProfile(resume_summary="AI architect, LangGraph, K8s", rate_floor="$80/hr")


def test_pipeline_dedupes_shortlists_and_scores_out(ledger, make_raw, good_fit):
    low = good_fit.model_copy(update={"fit_score": 4})
    scorer = FakeScorer(scores={"A": good_fit, "B": low}, default=low)
    listings = [make_raw("A"), make_raw("B"), make_raw("A")]
    report = discover_and_score(
        ledger=ledger, scorer=scorer, profile=PROFILE, threshold=7, listings=listings
    )
    assert report.new_jobs == 2
    assert report.duplicates == 1
    assert len(report.shortlisted) == 1 and len(report.scored_out) == 1
    assert scorer.calls == ["A", "B"]  # duplicate never re-scored (no repeat LLM cost)


def test_scoring_error_leaves_job_discovered_for_next_run(ledger, make_raw, good_fit):
    def boom(job):
        raise TimeoutError("llm down")

    scorer = FakeScorer(factory=lambda job: (_ for _ in ()).throw(TimeoutError("llm down")))
    report = discover_and_score(
        ledger=ledger, scorer=scorer, profile=PROFILE, threshold=7, listings=[make_raw("X")]
    )
    assert report.errors and "llm down" in report.errors[0]
    job = ledger.list_by_state(__import__("gatekeeper.state_machine", fromlist=["JobState"]).JobState.DISCOVERED)
    assert [j["linkedin_job_id"] for j in job] == ["X"]
    assert report.shortlisted == [] and report.scored_out == []


def test_blocker_prevents_shortlist_even_with_high_score(ledger, make_raw, good_fit):
    blocked = good_fit.model_copy(update={"hard_blockers": ["requires on-site Dallas"]})
    report = discover_and_score(
        ledger=ledger,
        scorer=FakeScorer(default=blocked),
        profile=PROFILE,
        threshold=7,
        listings=[make_raw("BLK")],
    )
    assert report.scored_out and not report.shortlisted


def test_failed_scoring_is_retried_on_next_run(ledger, make_raw, good_fit):
    """SPEC §13: a scoring error leaves the job DISCOVERED; the next run must score it."""
    attempts = {"n": 0}

    def flaky(job):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise TimeoutError("llm down")
        return good_fit

    listing = [make_raw("RETRY")]
    first = discover_and_score(ledger=ledger, scorer=FakeScorer(factory=flaky), profile=PROFILE,
                               threshold=7, listings=listing)
    assert first.errors and not first.shortlisted
    second = discover_and_score(ledger=ledger, scorer=FakeScorer(factory=flaky), profile=PROFILE,
                                threshold=7, listings=listing)
    assert second.duplicates == 0 and len(second.shortlisted) == 1
    assert attempts["n"] == 2
