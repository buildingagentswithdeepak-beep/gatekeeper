"""Question round-trip rules (SPEC §4.5 owner-driven first-use gate). Transport-free and testable.

asker: posts one unanswered question to the owner and marks it pending. Refuses to post a
second question while one is waiting, so a reply can only ever answer the question it followed.
reply: the owner's plain-text message from the owner chat is the answer. Anything else is ignored.
"""

from __future__ import annotations

from collections.abc import Callable

from gatekeeper.question_gate import QuestionGate

PROMPT = (
    "Application question needs your answer:\n\n{question}\n\n"
    "Reply with the answer as a plain message. It is saved and used for future applications."
)


def make_asker(gate: QuestionGate, send: Callable[[str], None]) -> Callable[[str], bool]:
    """Returns asker(question) -> bool. False means a different question is already waiting."""

    def ask(question: str) -> bool:
        if not gate.ask(question):
            return False
        send(PROMPT.format(question=question))
        return True

    return ask


def handle_reply(gate: QuestionGate, owner_chat_id: int, chat_id: int | None, text: str) -> str | None:
    """Reply text for the owner, or None when the message is ignored (not the owner's chat)."""
    if chat_id != owner_chat_id:
        return None  # SPEC §4.4 allow-list: other chats never write to the bank
    if not text or not text.strip():
        return None
    if gate.pending() is None:
        return "No application question is waiting. Nothing saved."
    saved = gate.answer(text)
    return f"Saved for: {saved.question}\nRe-run `easy-dryrun` to continue."
