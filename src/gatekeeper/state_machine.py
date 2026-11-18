"""Authoritative job state machine (SPEC §6). Every transition not listed is illegal."""

from __future__ import annotations

from enum import StrEnum


class JobState(StrEnum):
    DISCOVERED = "DISCOVERED"
    SCORED = "SCORED"
    SCORED_OUT = "SCORED_OUT"
    NOTIFIED = "NOTIFIED"
    APPROVED = "APPROVED"
    SKIPPED = "SKIPPED"
    EXPIRED = "EXPIRED"
    SUBMITTING = "SUBMITTING"
    APPLIED = "APPLIED"
    FAILED = "FAILED"
    PREPARED = "PREPARED"


class SubmitMode(StrEnum):
    APPLY = "apply"
    PACKAGE = "package"


S = JobState

# Edges drawn in SPEC §6. APPROVED self-loop for cap deferral is NOT a state transition
# (job simply remains APPROVED), so it is intentionally absent.
TRANSITIONS: dict[JobState, frozenset[JobState]] = {
    S.DISCOVERED: frozenset({S.SCORED}),
    S.SCORED: frozenset({S.NOTIFIED, S.SCORED_OUT}),
    S.NOTIFIED: frozenset({S.APPROVED, S.SKIPPED, S.EXPIRED}),
    S.APPROVED: frozenset({S.SUBMITTING, S.PREPARED}),
    S.SUBMITTING: frozenset({S.APPLIED, S.FAILED}),
    S.FAILED: frozenset({S.PREPARED}),
    S.EXPIRED: frozenset({S.NOTIFIED}),
    S.SCORED_OUT: frozenset(),
    S.SKIPPED: frozenset(),
    S.APPLIED: frozenset(),
    S.PREPARED: frozenset(),
}

TERMINAL_STATES: frozenset[JobState] = frozenset(
    {S.APPLIED, S.SKIPPED, S.SCORED_OUT, S.PREPARED}
)


class IllegalTransition(Exception):
    """Raised when code requests a transition SPEC §6 does not draw."""


def is_legal(src: JobState, dst: JobState) -> bool:
    return dst in TRANSITIONS[src]


def assert_legal(src: JobState, dst: JobState) -> None:
    if not is_legal(src, dst):
        raise IllegalTransition(f"illegal transition {src} -> {dst}")
