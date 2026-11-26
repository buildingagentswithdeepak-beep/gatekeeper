"""Live OpenAI-compatible scorer (SPEC §4.3). Provider-agnostic via base_url; key from env only.

Scorer is a structured-output function, not a router. The doctor round-trip proves the
configured endpoint honours response_format before any listing is trusted (SPEC §4.3).
"""

from __future__ import annotations

import os
from typing import Any

from pydantic import BaseModel

from gatekeeper.models import CandidateProfile, FitAssessment, RawJob

SCORER_SYSTEM = (
    "You score a job listing for fit against a candidate profile. "
    "Set hard_blockers only for a real disqualifier from the profile's must_not list or a "
    "missing must_have stack. Employment type (full-time or contract) is NOT a blocker: "
    "report it in the rationale and set is_contract_confirmed accordingly, but never block on it. "
    "Return exactly two rationale_lines. "
    "fit_score is an integer from 1 to 10 (not a percentage)."
)
DESCRIPTION_CHAR_LIMIT = 3000  # SPEC §15: listings front-load requirements



class _Probe(BaseModel):
    """Three-field schema for the doctor round-trip (SPEC §4.3)."""

    ok: bool
    echo: str
    count: int


class _FitWire(BaseModel):
    """Wire schema sent to the endpoint: same fields, no numeric/length bounds.

    Claude's structured output rejects `minimum`/`maximum`/`minItems`/`maxItems` (HTTP 400).
    The strict FitAssessment bounds are re-applied locally on the parsed reply.
    """

    fit_score: int
    rationale_lines: list[str]
    extracted_rate: str | None
    extracted_stack: list[str]
    hard_blockers: list[str]
    is_contract_confirmed: bool


def render_job_prompt(job: RawJob, profile: CandidateProfile) -> str:
    must = ", ".join(profile.must_have_stack) or "none stated"
    never = ", ".join(profile.must_not) or "none stated"
    return (
        f"CANDIDATE\n{profile.resume_summary}\n"
        f"Rate floor: {profile.rate_floor or 'none'}\nMust-have stack: {must}\nMust-not: {never}\n\n"
        f"LISTING\nTitle: {job.title}\nCompany: {job.company}\nLocation: {job.location or 'n/a'}\n"
        f"Description:\n{job.description[:DESCRIPTION_CHAR_LIMIT]}"
    )


class OpenAIScorer:
    """FitScorer backed by chat.completions.parse. Build via `from_env` in production."""

    def __init__(self, client: Any, model: str) -> None:
        self._client = client
        self._model = model

    @classmethod
    def from_env(cls, *, base_url: str, model: str, api_key_env: str = "GATEKEEPER_LLM_API_KEY"):
        from openai import OpenAI

        key = os.environ.get(api_key_env)
        if not key:
            raise RuntimeError(f"set {api_key_env} (LLM key stays in the environment only)")
        return cls(OpenAI(api_key=key, base_url=base_url, timeout=30, max_retries=2), model)

    def score(self, job: RawJob, profile: CandidateProfile) -> FitAssessment:
        completion = self._client.chat.completions.parse(
            model=self._model,
            messages=[
                {"role": "system", "content": SCORER_SYSTEM},
                {"role": "user", "content": render_job_prompt(job, profile)},
            ],
            response_format=_FitWire,
        )
        message = completion.choices[0].message
        if message.parsed is None:
            raise ValueError(f"model refused or returned unparseable output: {message.refusal!r}")
        return FitAssessment.model_validate(message.parsed.model_dump())


def doctor_round_trip(client: Any, model: str) -> tuple[bool, str]:
    """Live structured-output check. Returns (passed, detail). Refuse scoring on failure."""
    try:
        completion = client.chat.completions.parse(
            model=model,
            messages=[{"role": "user", "content": "Reply with ok=true, echo='gatekeeper', count=3."}],
            response_format=_Probe,
        )
        parsed = completion.choices[0].message.parsed
    except Exception as exc:  # noqa: BLE001 - any endpoint failure means "not trusted"
        return False, f"round-trip error: {exc!r}"
    if parsed is None:
        return False, "no parsed output (response_format not honoured)"
    return True, f"ok={parsed.ok} echo={parsed.echo} count={parsed.count}"
