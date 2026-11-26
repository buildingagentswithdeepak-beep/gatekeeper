"""Live-scorer tests, offline. A fake client stands in for the OpenAI SDK; no network, no key."""

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from gatekeeper.llm_scorer import (
    DESCRIPTION_CHAR_LIMIT,
    OpenAIScorer,
    _FitWire,
    doctor_round_trip,
    render_job_prompt,
)
from gatekeeper.models import CandidateProfile

PROFILE = CandidateProfile(resume_summary="AI architect", must_have_stack=["LangGraph"])


class FakeClient:
    def __init__(self, parsed=None, error=None, refusal=None):
        self.calls = []
        self._parsed, self._error, self._refusal = parsed, error, refusal
        self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self._parse))

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        msg = SimpleNamespace(parsed=self._parsed, refusal=self._refusal)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def test_score_returns_parsed_assessment_and_sends_schema(make_raw, good_fit):
    client = FakeClient(parsed=good_fit)
    scorer = OpenAIScorer(client, model="m1")
    assert scorer.score(make_raw("L1"), PROFILE) == good_fit
    call = client.calls[0]
    assert call["model"] == "m1"
    assert call["response_format"] is _FitWire  # unbounded wire schema (see llm_scorer)
    assert "temperature" not in call  # deprecated for claude-sonnet-5-5 (live HTTP 400)


def test_score_raises_on_refusal_instead_of_guessing(make_raw):
    scorer = OpenAIScorer(FakeClient(parsed=None, refusal="policy"), model="m")
    with pytest.raises(ValueError, match="refused"):
        scorer.score(make_raw("L2"), PROFILE)


def test_prompt_truncates_description_to_spec_limit(make_raw):
    job = make_raw("L3").model_copy(update={"description": "x" * (DESCRIPTION_CHAR_LIMIT + 500)})
    prompt = render_job_prompt(job, PROFILE)
    assert "x" * DESCRIPTION_CHAR_LIMIT in prompt
    assert "x" * (DESCRIPTION_CHAR_LIMIT + 1) not in prompt


def test_prompt_carries_profile_stack_and_placeholders(make_raw):
    job = make_raw("L4").model_copy(update={"location": None})
    prompt = render_job_prompt(job, PROFILE)
    assert "Must-have stack: LangGraph" in prompt
    assert "Must-not: none stated" in prompt
    assert "Location: n/a" in prompt


def test_from_env_requires_key(monkeypatch):
    monkeypatch.delenv("GATEKEEPER_LLM_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GATEKEEPER_LLM_API_KEY"):
        OpenAIScorer.from_env(base_url="https://example.invalid/v1", model="m")


def test_doctor_passes_when_structured_output_parses():
    class Probe:
        ok, echo, count = True, "gatekeeper", 3

    passed, detail = doctor_round_trip(FakeClient(parsed=Probe()), "m")
    assert passed and "echo=gatekeeper" in detail


def test_doctor_fails_when_endpoint_ignores_response_format():
    passed, detail = doctor_round_trip(FakeClient(parsed=None), "m")
    assert not passed and "not honoured" in detail


def test_doctor_fails_on_endpoint_error():
    passed, detail = doctor_round_trip(FakeClient(error=RuntimeError("401")), "m")
    assert not passed and "401" in detail


def test_local_bounds_reject_out_of_range_reply_from_endpoint(make_raw):
    """Wire schema is unbounded; FitAssessment must still reject a score of 11 locally."""
    bad = _FitWire(fit_score=11, rationale_lines=["a", "b"], extracted_rate=None,
                   extracted_stack=[], hard_blockers=[], is_contract_confirmed=True)
    with pytest.raises(ValidationError):
        OpenAIScorer(FakeClient(parsed=bad), model="m").score(make_raw("B1"), PROFILE)


def test_wire_schema_has_no_numeric_or_length_bounds():
    """Structural check: constraint keywords must not appear as schema keys (not in docs)."""
    banned = {"maximum", "minimum", "maxItems", "minItems"}

    def keys(node):
        if isinstance(node, dict):
            yield from node
            for v in node.values():
                yield from keys(v)
        elif isinstance(node, list):
            for v in node:
                yield from keys(v)

    assert banned.isdisjoint(set(keys(_FitWire.model_json_schema())))


def test_system_prompt_pins_fit_score_range_to_one_to_ten():
    """Live run returned fit_score=95 (a percentage); the prompt must state the 1-10 scale."""
    from gatekeeper.llm_scorer import SCORER_SYSTEM

    assert "integer from 1 to 10" in SCORER_SYSTEM


def test_prompt_does_not_make_employment_type_a_blocker():
    """Regression: full-time was flagged as a hard blocker, so it never reached Telegram."""
    from gatekeeper.llm_scorer import SCORER_SYSTEM

    assert "NOT a blocker" in SCORER_SYSTEM
    assert "must_not" in SCORER_SYSTEM
