"""Telegram callback_data codec (SPEC §4.4). Format: ap:{id} | sk:{id} | pk:{id}.

Telegram caps callback_data at 64 bytes, so only an opaque integer job id is carried;
the DB is the source of truth.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

_ASCII_DIGITS = re.compile(r"[0-9]+")

Action = Literal["approve_apply", "approve_package", "skip"]

_PREFIX_TO_ACTION: dict[str, Action] = {
    "ap": "approve_apply",
    "pk": "approve_package",
    "sk": "skip",
}
_ACTION_TO_PREFIX: dict[Action, str] = {v: k for k, v in _PREFIX_TO_ACTION.items()}
MAX_CALLBACK_BYTES = 64


class CallbackParseError(ValueError):
    pass


@dataclass(frozen=True)
class Tap:
    action: Action
    job_id: int


def format_callback(action: Action, job_id: int) -> str:
    if job_id <= 0:
        raise ValueError("job_id must be a positive integer")
    data = f"{_ACTION_TO_PREFIX[action]}:{job_id}"
    if len(data.encode("utf-8")) > MAX_CALLBACK_BYTES:  # pragma: no cover - defensive
        raise ValueError("callback_data exceeds Telegram 64-byte limit")
    return data


def parse_callback(data: str) -> Tap:
    if not isinstance(data, str):
        raise CallbackParseError("callback_data must be a string")
    if len(data.encode("utf-8")) > MAX_CALLBACK_BYTES:
        raise CallbackParseError("callback_data exceeds 64 bytes")
    parts = data.split(":")
    if len(parts) != 2:
        raise CallbackParseError(f"malformed callback_data: {data!r}")
    prefix, raw_id = parts
    action = _PREFIX_TO_ACTION.get(prefix)
    if action is None:
        raise CallbackParseError(f"unknown callback prefix: {prefix!r}")
    if not _ASCII_DIGITS.fullmatch(raw_id):
        raise CallbackParseError(f"job id is not a positive integer: {raw_id!r}")
    job_id = int(raw_id)
    if job_id <= 0:
        raise CallbackParseError("job id must be positive")
    return Tap(action=action, job_id=job_id)
