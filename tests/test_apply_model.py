"""Easy Apply field model tests (offline). Uses the six saved pages as ground truth, plus
synthetic variants to prove the decision does not depend on page order or element ids."""

from pathlib import Path

import pytest

from gatekeeper.apply_model import (
    KIND_SELECT,
    KIND_TEXT,
    Step,
    decide,
    scan_html,
    unknown_required,
)

SAVED = Path(__file__).parent.parent / "data" / "captures" / "easy_apply"


def _page(n: int):
    path = SAVED / f"page_{n}.html"
    if not path.exists():
        pytest.skip("saved Easy Apply pages not present on this machine")
    return scan_html(path.read_text(encoding="utf-8", errors="ignore"))


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5])
def test_intermediate_pages_advance(n):
    assert _page(n).decision == "advance"


def test_final_review_page_is_submit_and_stops():
    assert _page(6).decision == "submit"


def test_page_one_contact_fields_are_required_text_and_select():
    s = _page(1)
    required = [f for f in s.fields if f.required]
    assert any(f.kind == KIND_TEXT and "First name" in f.question for f in required)
    assert any(f.kind == KIND_SELECT and "Phone country code" in f.question for f in required)


def test_screening_questions_read_from_aria_label_when_no_visible_label():
    s = _page(4)
    questions = [f.question for f in s.fields if f.required]
    assert any("notice period" in q for q in questions)
    assert any("expected ctc" in q.lower() for q in questions)


def test_optional_checkboxes_are_never_part_of_the_fill_plan():
    for n in (1, 2, 4, 6):
        assert all(f.kind != "checkbox" for f in _page(n).fields)


def test_submit_wins_even_when_next_is_also_present():
    assert decide(Step(fields=[], buttons=["Next", "Submit application"])) == "submit"


def test_unknown_step_is_never_advanced():
    assert decide(Step(fields=[], buttons=["Dismiss"])) == "unknown"


def test_required_unknown_control_is_reported_for_a_stop():
    html = (
        '<div role="dialog"><label for="d1">Start date*</label>'
        '<input type="date" id="d1" required><button>Next</button></div>'
    )
    s = scan_html(html)
    stops = unknown_required(s)
    assert [f.question for f in stops] == ["Start date*"]


def test_synthetic_form_with_different_order_still_classifies():
    html = (
        '<div role="dialog"><button>Back</button><button>Submit application</button>'
        '<label for="t">Years of Python*</label><input type="text" id="t" required></div>'
    )
    s = scan_html(html)
    assert s.decision == "submit"
    assert [f.question for f in s.fields if f.required] == ["Years of Python*"]
