"""Easy Apply capture: offline tests for the submit guard (the safety-critical part)."""

import pytest

from gatekeeper.easy_apply_capture import classify_step


@pytest.mark.parametrize("buttons", [
    ["Submit application"],
    ["Back", "Submit application"],
    ["Review", "Submit application"],
    ["submit"],
])
def test_any_submit_button_stops_the_walk(buttons):
    assert classify_step(buttons) == "submit"


@pytest.mark.parametrize("buttons", [["Next"], ["Back", "Review"], ["Continue"], ["next "]])
def test_advance_buttons_move_forward_only_without_submit(buttons):
    assert classify_step(buttons) == "advance"


def test_unrecognised_step_is_unknown_never_advanced():
    assert classify_step(["Dismiss", "Save"]) == "unknown"
    assert classify_step([]) == "unknown"


def test_submit_wins_over_next_when_both_present():
    assert classify_step(["Next", "Submit application"]) == "submit"
