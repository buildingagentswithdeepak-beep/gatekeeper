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

    def __init__(self, token: str, owner_chat_id: int, gate: GateService) -> None:
        from telegram.ext import Application, CallbackQueryHandler

        self._owner = owner_chat_id
        self._gate = gate
        self._app = Application.builder().token(token).build()
        self._app.add_handler(CallbackQueryHandler(self._on_tap))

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
