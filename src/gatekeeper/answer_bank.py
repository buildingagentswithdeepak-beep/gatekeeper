"""Answer bank key normalisation (SPEC §4.5, §7). Pure function, shared by the ledger and tests.

Two questions match when they differ only in case, punctuation, a trailing '*', or spacing:
'Please enter your current CTC in INR*' == 'please enter your current ctc in inr'.
"""

from __future__ import annotations

import re

_NON_WORD = re.compile(r"[^a-z0-9]+")

SOURCES = frozenset({"user_manual", "user_approved_llm"})


def normalize_question(text: str) -> str:
    return _NON_WORD.sub(" ", text.lower()).strip()
