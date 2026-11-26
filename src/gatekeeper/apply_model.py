"""Easy Apply field model and step classifier (SPEC §4.5), content-based, not page-number-based.

Built from saved LinkedIn Easy Apply pages. Different jobs present different forms, so every
decision reads what is on screen: the field's question text, its control type, and the
buttons. Nothing here depends on step order or on generated element ids.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

SUBMIT_RE = re.compile(r"submit application|^submit$", re.IGNORECASE)
ADVANCE_RE = re.compile(r"^(next|review|continue)$", re.IGNORECASE)
UPLOAD_RE = re.compile(r"upload resume|upload", re.IGNORECASE)
ADD_RE = re.compile(r"^add ", re.IGNORECASE)  # "Add work experience", "Add education": repeatable sections

# Control kinds the driver knows how to fill. Anything else is a stop, never a guess.
KIND_TEXT, KIND_SELECT, KIND_RADIO, KIND_CHECKBOX, KIND_UNKNOWN = "text", "select", "radio", "checkbox", "unknown"


@dataclass
class Field:
    kind: str
    question: str            # visible label, else aria-label; the key for the answer bank
    required: bool
    options: list[str] = field(default_factory=list)  # select options or radio labels


@dataclass
class Step:
    fields: list[Field]
    buttons: list[str]
    decision: str = ""       # submit | advance | unknown


class _FormScan(HTMLParser):
    """Collects controls with their question text, from <label for> or aria-label."""

    def __init__(self) -> None:
        super().__init__()
        self.controls: list[dict] = []
        self.labels: dict[str, str] = {}
        self.buttons: list[str] = []
        self._label_for: str | None = None
        self._label_text: list[str] = []
        self._in_button = False
        self._button_text: list[str] = []
        self._select: dict | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "label":
            self._label_for, self._label_text = a.get("for"), []
        elif tag in ("input", "textarea"):
            self.controls.append({"tag": tag, "type": (a.get("type") or "text").lower(),
                                  "id": a.get("id"), "aria": a.get("aria-label") or "",
                                  "required": "required" in a or a.get("aria-required") == "true",
                                  "options": []})
        elif tag == "select":
            self._select = {"tag": tag, "type": "select", "id": a.get("id"),
                            "aria": a.get("aria-label") or "",
                            "required": "required" in a or a.get("aria-required") == "true",
                            "options": []}
            self.controls.append(self._select)
        elif tag == "option" and self._select is not None:
            self._select["_opt"] = True
        elif tag == "button":
            self._in_button, self._button_text = True, []

    def handle_endtag(self, tag):
        if tag == "label":
            text = " ".join(" ".join(self._label_text).split())
            if self._label_for:
                self.labels[self._label_for] = text
            self._label_for = None
        elif tag == "select":
            self._select = None
        elif tag == "button" and self._in_button:
            text = " ".join(" ".join(self._button_text).split())
            if text:
                self.buttons.append(text)
            self._in_button = False

    def handle_data(self, data):
        if self._label_for is not None:
            self._label_text.append(data)
        if self._in_button:
            self._button_text.append(data)
        if self._select is not None and self._select.get("_opt") is not None:
            text = data.strip()
            if text and text.lower() not in ("select an option", "select"):
                self._select["options"].append(text)
            self._select.pop("_opt", None)


def _kind(control: dict) -> str:
    if control["tag"] == "select" or control["type"] == "select":
        return KIND_SELECT
    if control["type"] == "radio":
        return KIND_RADIO
    if control["type"] == "checkbox":
        return KIND_CHECKBOX
    if control["type"] in ("text", "tel", "email", "number", "url", "textarea"):
        return KIND_TEXT
    return KIND_UNKNOWN  # file pickers, dates, anything new: the driver stops, never guesses


def scan_html(html: str) -> Step:
    """Parse one saved step page into the fields and buttons the driver would act on."""
    p = _FormScan()
    p.feed(html)
    fields: list[Field] = []
    for c in p.controls:
        if c["type"] == "hidden" or c.get("id") in (None, ""):
            continue
        question = p.labels.get(c["id"]) or c["aria"]
        if c["type"] == "checkbox" and not c["required"]:
            continue  # optional opt-ins like "follow company" or "set alert": never ticked
        fields.append(Field(kind=_kind(c), question=question, required=c["required"],
                            options=c["options"]))
    step = Step(fields=fields, buttons=p.buttons)
    step.decision = decide(step)
    return step


def decide(step: Step) -> str:
    """'submit' wins: a step offering Submit is never advanced past (the safety rule)."""
    if any(SUBMIT_RE.search(b) for b in step.buttons):
        return "submit"
    if any(ADVANCE_RE.match(b) for b in step.buttons):
        return "advance"
    return "unknown"


def unknown_required(step: Step) -> list[Field]:
    """Required fields the driver cannot fill from the bank or the facts file: stop on these."""
    return [f for f in step.fields if f.required and f.kind == KIND_UNKNOWN]
