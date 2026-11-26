"""Telegram transport (SPEC §4.4, §8.1). Renders cards, maps taps to GateService.handle_tap.

Thin adapter: no business rules here. The owner allow-list and idempotency mutex live in
GateService/Ledger; this module only moves bytes between Telegram and those.
"""

from __future__ import annotations

from typing import Any

from gatekeeper.callbacks import CallbackParseError, format_callback, parse_callback
from gatekeeper.gate import GateService


def build_keyboard(job_id: int) -> list[list[dict[str, str]]]:
    """Inline keyboard rows in the SPEC §4.4 order: Approve, Skip, Package only."""
    return [
        [
            {"text": "✅ Approve", "callback_data": format_callback("approve_apply", job_id)},
            {"text": "⏭ Skip", "callback_data": format_callback("skip", job_id)},
            {"text": "📦 Package only", "callback_data": format_callback("approve_package", job_id)},
        ]
    ]


def render_card(card: dict[str, Any]) -> str:
    """Card text from the interrupt payload (SPEC §4.4 card format)."""
    return (
        f"🎯 {card['score']}/10 · {card['title']} — {card['company']}\n"
        f"💰 {card.get('rate') or 'rate n/a'} · 🌍 {card.get('location') or 'location n/a'}\n"
        f"Why: {card['rationale']}"
    )


class TelegramTransport:
    """Owns the python-telegram-bot Application. Construct with a real token in production."""

    def __init__(self, token: str, owner_chat_id: int, gate: GateService,
                 questions=None) -> None:
        from telegram.ext import Application, CallbackQueryHandler, MessageHandler, filters

        self._owner = owner_chat_id
        self._gate = gate
        self._questions = questions  # QuestionGate | None: text replies answer pending questions
        self._app = Application.builder().token(token).build()
        self._app.add_handler(CallbackQueryHandler(self._on_tap))
        if questions is not None:
            self._app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._on_text))

    @property
    def application(self):
        return self._app

    async def send_card(self, job_id: int, card: dict[str, Any]) -> int:
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        markup = InlineKeyboardMarkup(
            [[InlineKeyboardButton(b["text"], callback_data=b["callback_data"]) for b in row]
             for row in build_keyboard(job_id)]
        )
        msg = await self._app.bot.send_message(
            chat_id=self._owner, text=render_card({**card, "job_id": job_id}), reply_markup=markup
        )
        return msg.message_id

    async def _on_tap(self, update, context) -> None:
        query = update.callback_query
        chat_id = query.message.chat_id if query.message else None
        try:
            tap = parse_callback(query.data)
        except CallbackParseError:
            await query.answer("Unknown action")
            return
        result = self._gate.handle_tap(tap, chat_id=chat_id)
        await query.answer(result.message)
        if result.accepted and tap.action == "approve_package":
            await self._send_package(tap.job_id)

    async def _on_text(self, update, context) -> None:
        """Plain-text reply: answers the pending application question (owner chat only)."""
        from gatekeeper.question_flow import handle_reply

        message = update.effective_message
        reply = handle_reply(self._questions, self._owner,
                             update.effective_chat.id if update.effective_chat else None,
                             message.text if message else "")
        if reply is not None:
            await message.reply_text(reply)

    async def _send_package(self, job_id: int) -> None:
        """After PREPARED, send the manual-apply kit so the owner can apply by hand (SPEC §4.6)."""
        import json
        from pathlib import Path

        events = self._gate.events_for(job_id)
        prepared = [e for e in events if e["to_state"] == "PREPARED" and e["payload"]]
        path = json.loads(prepared[-1]["payload"]).get("artifact_path") if prepared else None
        if not path or not Path(path).exists():
            await self._app.bot.send_message(self._owner, f"Package for job {job_id} not found on disk.")
            return
        text = Path(path).read_text(encoding="utf-8")
        for start in range(0, len(text), 4000):  # Telegram message limit
            await self._app.bot.send_message(chat_id=self._owner, text=text[start:start + 4000])
