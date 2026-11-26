"""Question round-trip tests (offline, real SQLite). Covers: a question is posted once, a reply
from the owner saves to the asked question, other chats are ignored, and nothing is saved
when no question is waiting."""

import pytest

from gatekeeper.answer_store import AnswerBank
from gatekeeper.question_flow import handle_reply, make_asker
from gatekeeper.question_gate import QuestionGate

OWNER = 9046187521


@pytest.fixture
def gate(ledger, clock):
    return QuestionGate(ledger, AnswerBank(ledger, clock), clock)


def test_asker_posts_the_question_once_and_marks_it_pending(gate):
    sent = []
    ask = make_asker(gate, sent.append)
    assert ask("Expected CTC in INR?") is True
    assert len(sent) == 1 and "Expected CTC in INR?" in sent[0]
    assert gate.pending().question == "Expected CTC in INR?"


def test_asker_refuses_a_second_question_and_sends_nothing(gate):
    sent = []
    ask = make_asker(gate, sent.append)
    ask("Expected CTC in INR?")
    assert ask("Notice period in days?") is False
    assert len(sent) == 1


def test_owner_reply_saves_the_answer_and_confirms(gate, ledger, clock):
    make_asker(gate, lambda _t: None)("Notice period in days?")
    reply = handle_reply(gate, OWNER, OWNER, "30")
    assert "Saved for: Notice period in days?" in reply
    assert AnswerBank(ledger, clock).lookup("notice period in days").answer == "30"
    assert gate.pending() is None


def test_reply_from_another_chat_is_ignored_and_saves_nothing(gate, ledger, clock):
    make_asker(gate, lambda _t: None)("Notice period in days?")
    assert handle_reply(gate, OWNER, 12345, "30") is None
    assert gate.pending() is not None
    assert AnswerBank(ledger, clock).list_all() == []


def test_reply_with_no_pending_question_saves_nothing(gate, ledger, clock):
    reply = handle_reply(gate, OWNER, OWNER, "stray text")
    assert "Nothing saved" in reply
    assert AnswerBank(ledger, clock).list_all() == []


def test_blank_reply_is_ignored_and_question_stays_pending(gate):
    make_asker(gate, lambda _t: None)("Expected CTC?")
    assert handle_reply(gate, OWNER, OWNER, "   ") is None
    assert gate.pending() is not None
