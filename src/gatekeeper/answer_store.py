"""Answer bank store (SPEC §4.5, §7). The only learned memory; entries are user-owned.

Lookups are exact on the normalised question. The driver calls `lookup` for every required
field; a miss means stop, never guess. Writes come from the owner (CLI), never from the LLM
without an explicit approval step (§4.5 first-use gate, not built yet).
"""

from __future__ import annotations

from dataclasses import dataclass

from gatekeeper.answer_bank import SOURCES, normalize_question
from gatekeeper.clock import Clock, iso
from gatekeeper.ledger import Ledger


@dataclass(frozen=True)
class Answer:
    question_raw: str
    answer: str
    control_type: str | None
    source: str
    times_used: int


class AnswerBank:
    def __init__(self, ledger: Ledger, clock: Clock) -> None:
        self._ledger = ledger
        self._clock = clock

    def add(self, question: str, answer: str, *, source: str = "user_manual",
            control_type: str | None = None) -> None:
        if source not in SOURCES:
            raise ValueError(f"source must be one of {sorted(SOURCES)}")
        if not answer.strip():
            raise ValueError("answer must be non-empty")
        key = normalize_question(question)
        if not key:
            raise ValueError("question must contain letters or digits")
        with self._ledger._tx() as c:
            c.execute(
                "INSERT INTO answer_bank(question_norm,question_raw,answer,control_type,source,"
                "created_at) VALUES (?,?,?,?,?,?) ON CONFLICT(question_norm) DO UPDATE SET "
                "question_raw=excluded.question_raw, answer=excluded.answer, "
                "control_type=excluded.control_type, source=excluded.source",
                (key, question.strip(), answer.strip(), control_type, source,
                 iso(self._clock.now())),
            )

    def lookup(self, question: str) -> Answer | None:
        key = normalize_question(question)
        row = self._ledger._conn.execute(
            "SELECT question_raw, answer, control_type, source, times_used "
            "FROM answer_bank WHERE question_norm=?",
            (key,),
        ).fetchone()
        if row is None:
            return None
        with self._ledger._tx() as c:
            c.execute("UPDATE answer_bank SET times_used = times_used + 1 WHERE question_norm=?",
                      (key,))
        return Answer(row["question_raw"], row["answer"], row["control_type"], row["source"],
                      row["times_used"] + 1)

    def list_all(self) -> list[Answer]:
        rows = self._ledger._conn.execute(
            "SELECT question_raw, answer, control_type, source, times_used "
            "FROM answer_bank ORDER BY question_norm"
        ).fetchall()
        return [Answer(r["question_raw"], r["answer"], r["control_type"], r["source"],
                       r["times_used"]) for r in rows]

    def forget(self, question: str) -> bool:
        key = normalize_question(question)
        with self._ledger._tx() as c:
            cur = c.execute("DELETE FROM answer_bank WHERE question_norm=?", (key,))
            return cur.rowcount > 0
