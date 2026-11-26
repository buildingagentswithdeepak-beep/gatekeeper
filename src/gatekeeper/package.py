"""PackagePreparer (SPEC §4.6): manual-apply kit for a Package-only approval.

Writes artifacts/<job_id>/package.md with the job link, fit rationale and a short cover
note drafted from the listing and the candidate profile. Never submits anything.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from gatekeeper.models import CandidateProfile

JOB_URL = "https://www.linkedin.com/jobs/view/{job_id}/"
COVER_SYSTEM = (
    "Draft a short cover note (about 150 words) for the candidate applying to the listing. "
    "Use ONLY facts stated in the listing or the candidate profile. Do not invent employers, "
    "numbers, dates or skills. Plain text, no greeting placeholders like [Name]."
)


class CoverNoteWriter(Protocol):
    def draft(self, listing_text: str, profile: CandidateProfile) -> str: ...


def render_package(job: dict, cover_note: str) -> str:
    """Markdown package: link, score and rationale first (what you decide on), cover note last."""
    rationale = (job.get("rationale") or "").replace("\n", " ")
    return (
        f"# {job['title']} — {job['company']}\n\n"
        f"Apply here: {JOB_URL.format(job_id=job['linkedin_job_id'])}\n\n"
        f"Fit: {job['fit_score']}/10\n\n"
        f"Why: {rationale}\n\n"
        f"## Cover note (draft, edit before sending)\n\n{cover_note.strip()}\n"
    )


def prepare(
    *,
    job: dict,
    description: str,
    profile: CandidateProfile,
    writer: CoverNoteWriter,
    artifacts_dir: str | Path,
) -> Path:
    """Write the package for one job and return its file path."""
    cover = writer.draft(description, profile)
    out_dir = Path(artifacts_dir) / str(job["id"])
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "package.md"
    path.write_text(render_package(job, cover), encoding="utf-8")
    return path


class LlmCoverNoteWriter:
    """Cover note via the configured OpenAI-compatible client (key from env, never stored)."""

    def __init__(self, client, model: str) -> None:
        self._client = client
        self._model = model

    def draft(self, listing_text: str, profile: CandidateProfile) -> str:
        from gatekeeper.llm_scorer import render_job_prompt
        from gatekeeper.models import RawJob

        prompt = render_job_prompt(
            RawJob(linkedin_job_id="x", title="listing", company="listing", description=listing_text),
            profile,
        )
        reply = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": COVER_SYSTEM},
                {"role": "user", "content": prompt},
            ],
        )
        return reply.choices[0].message.content or ""
