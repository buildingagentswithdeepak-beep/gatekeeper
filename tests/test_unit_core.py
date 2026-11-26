"""Unit tests: state machine (SPEC §6), callback codec (§4.4), shortlist rule (§4.3), config."""

import pytest
from pydantic import ValidationError

from gatekeeper.callbacks import CallbackParseError, format_callback, parse_callback
from gatekeeper.config import Settings
from gatekeeper.models import FitAssessment
from gatekeeper.scorer import is_shortlisted
from gatekeeper.state_machine import (
    TERMINAL_STATES,
    TRANSITIONS,
    IllegalTransition,
    JobState,
    assert_legal,
    is_legal,
)

S = JobState

LEGAL_EDGES = {
    (S.DISCOVERED, S.SCORED),
    (S.SCORED, S.NOTIFIED),
    (S.SCORED, S.SCORED_OUT),
    (S.NOTIFIED, S.APPROVED),
    (S.NOTIFIED, S.SKIPPED),
    (S.NOTIFIED, S.EXPIRED),
    (S.APPROVED, S.SUBMITTING),
    (S.APPROVED, S.PREPARED),
    (S.SUBMITTING, S.APPLIED),
    (S.SUBMITTING, S.FAILED),
    (S.FAILED, S.PREPARED),
    (S.EXPIRED, S.NOTIFIED),
}


@pytest.mark.parametrize(("src", "dst"), sorted(LEGAL_EDGES, key=lambda e: (e[0], e[1])))
def test_every_spec_edge_is_legal(src, dst):
    assert is_legal(src, dst)
    assert_legal(src, dst)


def test_transition_table_is_exhaustively_checked():
    """Every (src,dst) pair not in SPEC §6 is illegal. Guards against accidental edges."""
    for src in JobState:
        for dst in JobState:
            expected = (src, dst) in LEGAL_EDGES
            assert is_legal(src, dst) is expected, f"{src}->{dst}"


def test_illegal_transition_raises_with_clear_message():
    with pytest.raises(IllegalTransition, match="SUBMITTING -> APPROVED"):
        assert_legal(S.SUBMITTING, S.APPROVED)


def test_submitting_cannot_be_skipped_past_fail_or_apply():
    assert not is_legal(S.NOTIFIED, S.SUBMITTING)  # gate must pass through APPROVED
    assert not is_legal(S.PREPARED, S.APPROVED)


def test_terminal_states_have_no_outgoing_edges_except_failed_fallback():
    for state in TERMINAL_STATES:
        assert TRANSITIONS[state] == frozenset(), state


def test_callback_roundtrip_for_all_actions():
    for action, prefix in [("approve_apply", "ap"), ("approve_package", "pk"), ("skip", "sk")]:
        data = format_callback(action, 123)
        assert data == f"{prefix}:123"
        tap = parse_callback(data)
        assert tap.action == action and tap.job_id == 123


@pytest.mark.parametrize(
    "bad",
    ["", "ap", "ap:", "ap:abc", "ap:-1", "ap:0", "zz:5", "ap:1:2", "ap:٣", "x" * 70],
)
def test_callback_parse_rejects_malformed_payloads(bad):
    with pytest.raises(CallbackParseError):
        parse_callback(bad)


def test_callback_format_rejects_non_positive_ids():
    with pytest.raises(ValueError):
        format_callback("skip", 0)


def _assessment(**overrides) -> FitAssessment:
    base = {
        "fit_score": 8,
        "rationale_lines": ["a", "b"],
        "extracted_rate": None,
        "extracted_stack": [],
        "hard_blockers": [],
        "is_contract_confirmed": True,
    }
    base.update(overrides)
    return FitAssessment(**base)


def test_shortlist_requires_threshold_and_no_blockers_full_time_allowed():
    assert is_shortlisted(_assessment(fit_score=7), threshold=7)
    assert not is_shortlisted(_assessment(fit_score=6), threshold=7)
    assert not is_shortlisted(_assessment(hard_blockers=["W2 only"]), threshold=7)
    # Amended 2026-11-19: full-time (contract not confirmed) reaches Telegram.
    assert is_shortlisted(_assessment(is_contract_confirmed=False), threshold=7)


def test_fit_assessment_enforces_exactly_two_rationale_lines():
    with pytest.raises(ValidationError):
        _assessment(rationale_lines=["only one"])
    with pytest.raises(ValidationError):
        _assessment(rationale_lines=["a", "b", "c"])


def test_fit_assessment_score_bounds():
    with pytest.raises(ValidationError):
        _assessment(fit_score=0)
    with pytest.raises(ValidationError):
        _assessment(fit_score=11)


def test_settings_daily_cap_is_bounded_5_to_10(monkeypatch):
    monkeypatch.setenv("GATEKEEPER_DAILY_CAP", "4")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.setenv("GATEKEEPER_DAILY_CAP", "11")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.setenv("GATEKEEPER_DAILY_CAP", "7")
    assert Settings().daily_cap == 7


def test_settings_defaults_match_spec(monkeypatch):
    for key in ["DAILY_CAP", "SHORTLIST_THRESHOLD", "APPROVAL_TTL_HOURS", "STUCK_SUBMITTING_MINUTES"]:
        monkeypatch.delenv(f"GATEKEEPER_{key}", raising=False)
    s = Settings()
    assert (s.daily_cap, s.shortlist_threshold, s.approval_ttl_hours) == (5, 7, 48.0)
    assert s.stuck_submitting_minutes == 15
