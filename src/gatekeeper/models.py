"""Domain DTOs shared across modules (SPEC §4.2 RawJob, §4.3 FitAssessment, §8.3 types)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RawJob(BaseModel):
    """A listing as extracted by the Searcher (SPEC §4.2 output)."""

    linkedin_job_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    company: str = Field(min_length=1)
    location: str | None = None
    description: str = ""
    is_easy_apply: bool = False
    external_url: str | None = None
    posted_at: str | None = None


class CandidateProfile(BaseModel):
    """Resume + preference profile input to the Scorer (SPEC §4.3 depends-on)."""

    resume_summary: str = Field(min_length=1)
    rate_floor: str | None = None
    must_have_stack: list[str] = Field(default_factory=list)
    must_not: list[str] = Field(default_factory=list)


class FitAssessment(BaseModel):
    """Structured LLM output for one listing (SPEC §4.3, verbatim field contract)."""

    fit_score: int = Field(ge=1, le=10)
    rationale_lines: list[str] = Field(min_length=2, max_length=2)
    extracted_rate: str | None
    extracted_stack: list[str]
    hard_blockers: list[str]
    is_contract_confirmed: bool
