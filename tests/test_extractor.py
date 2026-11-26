"""Extractor tests, offline. Fixtures are the real card lines captured from the live render."""

import pytest

from gatekeeper.extractor import dedupe, parse_card

KEY = "job-card-component-ref-4491787820"


def test_parses_title_company_location_from_real_card_lines():
    lines = ["Selected, AI/ML Engineer - Production AI & LLM Systems (India) (Verified job)",
             "AI/ML Engineer - Production AI & LLM Systems (India)",
             "Volga Partners", "India (Remote)", "1.5M INR/yr - 2.2M INR/yr",
             "1 company alumni works here"]
    job = parse_card(KEY, lines)
    assert job is not None
    assert job.linkedin_job_id == "4491787820"
    assert job.title == "AI/ML Engineer - Production AI & LLM Systems (India)"
    assert job.company == "Volga Partners"
    assert job.location == "India (Remote)"
    assert job.rate == "1.5M INR/yr - 2.2M INR/yr"


def test_card_without_rate_has_none_rate_and_posted_text_kept():
    lines = ["AI Engineer III", "AI Engineer III", "Milliman India", "Gurgaon (Remote)",
             "Posted 1 hour ago", "1 hour ago"]
    job = parse_card("job-card-component-ref-4490894130", lines)
    assert job.company == "Milliman India"
    assert job.location == "Gurgaon (Remote)"
    assert job.rate is None
    assert job.posted_text == "Posted 1 hour ago"


def test_non_job_componentkey_is_rejected():
    assert parse_card("JobsSearchFilters", ["Jobs", "Past 24 hours"]) is None


def test_card_with_too_few_lines_is_rejected():
    assert parse_card(KEY, ["Only one line"]) is None


def test_dedupe_keeps_first_occurrence_per_job_id():
    a = parse_card(KEY, ["T", "T", "Co", "Remote"])
    b = parse_card(KEY, ["T", "T", "Co", "Remote"])
    c = parse_card("job-card-component-ref-1", ["U", "U", "Other", "Berlin"])
    out = dedupe([a, b, c])
    assert [j.linkedin_job_id for j in out] == ["4491787820", "1"]


@pytest.mark.parametrize("lines", [[], ["", ""]])
def test_empty_lines_yield_none(lines):
    assert parse_card(KEY, lines) is None
