"""LinkedIn results-list extractor (SPEC §4.2). Selectors verified against a live render (Nov 2026).

Card wrappers carry componentkey="job-card-component-ref-<jobId>". The same card appears
twice in the DOM (wrapper + nested copy), so results are de-duplicated by job id.
Selectors live here, with a version tag, because they are unverified beyond this render.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SELECTOR_VERSION = "2026-11-18-componentkey-v1"
CARD_SELECTOR = '[componentkey^="job-card-component-ref-"]'
JOB_ID_RE = re.compile(r"job-card-component-ref-(\d+)$")
# Lines that carry status, not identity; never used as title/company/location.
NOISE_RE = re.compile(r"^(Selected,|Posted |Easy Apply|Verified job|\d+ (hour|day|minute)s? ago|\d+ company alumni|\d+ connections?)", re.IGNORECASE)
RATE_RE = re.compile(r"(INR|USD|\$|€|£|/yr|/hr|per (hour|year))", re.IGNORECASE)


@dataclass(frozen=True)
class ListedJob:
    linkedin_job_id: str
    title: str
    company: str
    location: str | None
    rate: str | None
    posted_text: str | None


def parse_card(componentkey: str, lines: list[str]) -> ListedJob | None:
    """Pure parser: one card's key + visible lines -> ListedJob. None if not a job card."""
    m = JOB_ID_RE.search(componentkey)
    if not m:
        return None
    cleaned = [re.sub(r"^Selected,\s*", "", s).strip() for s in lines]
    cleaned = [re.sub(r"\s*\(Verified job\)$", "", s) for s in cleaned]
    cleaned = [s for s in cleaned if s and not NOISE_RE.match(s) and s != "Verified job"]
    if len(cleaned) < 2:
        return None
    title, company = cleaned[0], cleaned[1]
    if title == company and len(cleaned) > 2:  # title repeated as its own line
        company = cleaned[2]
    rest = cleaned[2:]
    rate = next((s for s in rest if RATE_RE.search(s)), None)
    location = next((s for s in rest if s != company and not RATE_RE.search(s)), None)
    posted = next((s for s in lines if re.match(r"^(Posted |\d+ (hour|day|minute)s? ago)", s)), None)
    return ListedJob(m.group(1), title, company, location, rate, posted)


def dedupe(jobs: list[ListedJob]) -> list[ListedJob]:
    """One entry per job id, keeping the first occurrence (DOM order)."""
    seen: set[str] = set()
    out: list[ListedJob] = []
    for job in jobs:
        if job.linkedin_job_id not in seen:
            seen.add(job.linkedin_job_id)
            out.append(job)
    return out
