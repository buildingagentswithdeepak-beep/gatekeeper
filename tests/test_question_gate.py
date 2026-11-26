"""Question gate tests (offline, real SQLite). The safety properties: one question at a time,
a reply saves only to the question that was asked, and nothing is saved with nothing pending."""


import pytest

from gatekeeper.answer_store import AnswerBank
from gatekeeper.question_gate import QuestionGate


@pytest.fixture
def gate(ledger, clock):
    return QuestionGate(ledger, AnswerBank(ledger, clock), clock)


def test_ask_marks_a_question_pending(gate):
    assert gate.ask("Notice period in days?") is True
    assert gate.pending().question == "Notice period in days?"


def test_second_question_waits_while_first_is_pending(gate):
    gate.ask("Notice period in days?")
    assert gate.ask("Expected CTC?") is False
    assert gate.pending().question == "Notice period in days?"


def test_reply_saves_to_the_pending_question_and_clears_it(gate, ledger):
    gate.ask("Notice period in days?")
    done = gate.answer("30")
    assert done.question == "Notice period in days?"
    assert gate.pending() is None
    assert AnswerBank(ledger, gate._bank._clock).lookup("notice period in days").answer == "30"


def test_reply_with_nothing_pending_saves_nothing(gate, ledger):
    assert gate.answer("stray message") is None
    assert AnswerBank(ledger, gate._bank._clock).list_all() == []


def test_empty_reply_is_rejected_and_question_stays_pending(gate):
    gate.ask("Expected CTC?")
    with pytest.raises(ValueError):
        gate.answer("   ")
    assert gate.pending() is not None


def test_same_question_can_be_reasked_without_error(gate):
    gate.ask("Expected CTC?")
    assert gate.ask("expected ctc?") is True  # same normalised question: still the one pending


def test_cancel_clears_the_pending_question(gate):
    gate.ask("Expected CTC?")
    assert gate.cancel() is True
    assert gate.pending() is None


def test_answer_is_recorded_as_user_manual(gate, ledger, clock):
    gate.ask("Visa sponsorship required?")
    gate.answer("No")
    assert AnswerBank(ledger, clock).lookup("visa sponsorship required").source == "user_manual"
