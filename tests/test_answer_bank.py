"""Answer bank tests (offline, real SQLite). Covers normalisation, exact lookup, usage counts,
source validation, overwrite-on-same-question, and that a miss returns None (never a guess)."""

import pytest

from gatekeeper.answer_bank import normalize_question
from gatekeeper.answer_store import AnswerBank


@pytest.fixture
def bank(ledger, clock):
    return AnswerBank(ledger, clock)


def test_normalisation_ignores_case_punctuation_star_and_spacing():
    a = normalize_question("Please enter your current CTC in INR*")
    b = normalize_question("  please   enter your current ctc in inr ")
    assert a == b == "please enter your current ctc in inr"


def test_add_then_lookup_returns_the_saved_answer(bank):
    bank.add("Notice period in days?", "30", control_type="text")
    got = bank.lookup("notice period in days")
    assert got.answer == "30" and got.source == "user_manual"


def test_lookup_miss_returns_none_never_a_guess(bank):
    assert bank.lookup("Do you have a visa?") is None


def test_each_lookup_increments_times_used(bank):
    bank.add("Years of Python?", "7")
    bank.lookup("years of python?")
    assert bank.lookup("Years of Python?").times_used == 2


def test_same_question_overwrites_instead_of_duplicating(bank):
    bank.add("Expected CTC?", "1000000")
    bank.add("expected ctc", "1200000")
    rows = bank.list_all()
    assert len(rows) == 1 and rows[0].answer == "1200000"


def test_forget_removes_and_reports(bank):
    bank.add("Portfolio URL?", "https://example.com")
    assert bank.forget("portfolio url") is True
    assert bank.lookup("Portfolio URL?") is None
    assert bank.forget("portfolio url") is False


def test_llm_source_is_recorded_for_later_review(bank):
    bank.add("Work authorisation?", "Yes", source="user_approved_llm")
    assert bank.lookup("work authorisation").source == "user_approved_llm"


def test_unknown_source_is_rejected(bank):
    with pytest.raises(ValueError):
        bank.add("Q?", "A", source="guess")


@pytest.mark.parametrize("q", ["", "***"])
def test_empty_or_symbol_only_question_is_rejected(bank, q):
    with pytest.raises(ValueError):
        bank.add(q, "A")


def test_empty_answer_is_rejected(bank):
    with pytest.raises(ValueError):
        bank.add("Q?", "   ")
