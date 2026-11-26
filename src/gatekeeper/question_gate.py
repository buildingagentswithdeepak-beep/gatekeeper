"""Pending screening questions asked over Telegram (SPEC §4.5 first-use gate, owner-driven).

When the dry run meets a required question with no bank answer, it records the question here
and asks the owner in Telegram. The owner's next plain-text message from the owner chat is
the answer, saved to the answer bank as user_manual. Only one question is pending at a time,
so a reply can never land on the wrong question.
"""

from __future__ import annotations

from dataclasses import dataclass

from gatekeeper.answer_bank import normalize_question
from gatekeeper.answer_store import AnswerBank
from gatekeeper.clock import Clock, iso
from gatekeeper.ledger import Ledger

SCHEMA = """
CREATE TABLE IF NOT EXISTS pending_question (
  id          INTEGER PRIMARY KEY CHECK (id = 1),
  question    TEXT NOT NULL,
  question_norm TEXT NOT NULL,
  asked_at    TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Pending:
    question: str
    question_norm: str


class QuestionGate:
    def __init__(self, ledger: Ledger, bank: AnswerBank, clock: Clock) -> None:
        self._ledger = ledger
        self._bank = bank
        self._clock = clock
        self._ledger._conn.executescript(SCHEMA)

    def ask(self, question: str) -> bool:
        """Mark a question as pending. Returns False if another question is still waiting."""
        key = normalize_question(question)
        with self._ledger._tx() as c:
            row = c.execute("SELECT question_norm FROM pending_question WHERE id=1").fetchone()
            if row is not None:
                return row["question_norm"] == key
            c.execute("INSERT INTO pending_question(id,question,question_norm,asked_at) "
                      "VALUES (1,?,?,?)", (question.strip(), key, iso(self._clock.now())))
            return True

    def pending(self) -> Pending | None:
        row = self._ledger._conn.execute(
            "SELECT question, question_norm FROM pending_question WHERE id=1").fetchone()
        return Pending(row["question"], row["question_norm"]) if row else None

    def answer(self, text: str) -> Pending | None:
        """Save `text` as the answer to the pending question, then clear it. None if none pending."""
        pending = self.pending()
        if pending is None:
            return None
        if not text.strip():
            raise ValueError("answer must be non-empty")
        self._bank.add(pending.question, text.strip(), source="user_manual")
        with self._ledger._tx() as c:
            c.execute("DELETE FROM pending_question WHERE id=1")
        return pending

    def cancel(self) -> bool:
        with self._ledger._tx() as c:
            return c.execute("DELETE FROM pending_question WHERE id=1").rowcount > 0
