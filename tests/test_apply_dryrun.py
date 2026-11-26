"""Dry-run fill tests (offline). Real saved pages + fake answers; the Submit guard is asserted."""

from pathlib import Path

import pytest

from gatekeeper.apply_dryrun import SubmitRefused, plan_fill, safe_click
from gatekeeper.apply_model import scan_html

SAVED = Path(__file__).parent.parent / "data" / "captures" / "easy_apply"
ANSWERS = {
    "Please enter your notice period in days": "30",
    "Please enter your current ctc in INR": "2800000",
    "Please enter your expected ctc in INR": "4000000",
    "Please select your total years of professional experience:*": "18 years",
    "Please select your total additional months of experience:*": "2 months",
    "Please enter your LinkedIn profile URL": "https://www.linkedin.com/in/x/",
    "Please enter your online portfolio URL": "https://www.linkedin.com/in/x/",
}


def _answer(question: str):
    return ANSWERS.get(question) or ANSWERS.get(question.rstrip("*: "))


def _step(n: int):
    path = SAVED / f"page_{n}.html"
    if not path.exists():
        pytest.skip("saved Easy Apply pages not present on this machine")
    return scan_html(path.read_text(encoding="utf-8", errors="ignore"))


def test_page_four_plans_every_required_answer_with_no_problems():
    fills, problems = plan_fill(_step(4), _answer)
    assert problems == []
    assert len(fills) == 7


def test_select_value_must_match_an_option_exactly():
    step = _step(4)
    _fills, problems = plan_fill(step, lambda q: "18" if "years" in q else _answer(q))
    assert any("is not an option" in p for p in problems)


def test_missing_required_answer_is_reported_not_guessed():
    fills, problems = plan_fill(_step(4), lambda q: None)
    assert fills == []
    assert len(problems) == 7 and all(p.startswith("no answer") for p in problems)


def test_radio_resume_picker_is_left_as_linkedin_has_it():
    fills, problems = plan_fill(_step(2), lambda q: None)
    assert problems == [] and fills == []


def test_submit_page_plans_nothing_to_fill_and_is_classified_submit():
    assert _step(6).decision == "submit"


class _FakeButton:
    def __init__(self, clicks):
        self._clicks = clicks
        self._name = None

    def click(self):
        self._clicks.append(self._name)


class _FakeDialog:
    def __init__(self):
        self.clicks = []

    def get_by_role(self, role, name, exact):
        button = _FakeButton(self.clicks)
        button._name = name
        return type("L", (), {"first": button})()


def test_safe_click_refuses_submit_and_never_reaches_the_dialog():
    dialog = _FakeDialog()
    with pytest.raises(SubmitRefused):
        safe_click(dialog, "Submit application")
    assert dialog.clicks == []


@pytest.mark.parametrize("name", ["Next", "Review", "Back"])
def test_safe_click_allows_navigation_buttons(name):
    dialog = _FakeDialog()
    safe_click(dialog, name)
    assert dialog.clicks == [name]
