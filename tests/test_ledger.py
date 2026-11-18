"""Ledger tests: dedupe, shortlist routing, approval mutex, TTL, cap race, conditional refund."""

import threading
from datetime import timedelta

import pytest

from gatekeeper.clock import FixedClock
from gatekeeper.ledger import Ledger, LedgerError
from gatekeeper.state_machine import JobState, SubmitMode

S = JobState


def _notified_job(ledger, clock, raw, fit, *, mode=None):
    job_id = ledger.insert_discovered(raw)
    ledger.record_score(job_id, fit, shortlisted=True)
    ledger.mark_notified(job_id, clock.now() + timedelta(hours=48))
    if mode is not None:
        assert ledger.approve(job_id, mode)
    return job_id


def test_duplicate_linkedin_job_id_is_deduped(ledger, make_raw):
    assert ledger.insert_discovered(make_raw("1")) is not None
    assert ledger.insert_discovered(make_raw("1")) is None


def test_shortlisted_job_reaches_scored_and_below_threshold_is_scored_out(
    ledger, make_raw, good_fit
):
    a = ledger.insert_discovered(make_raw("a"))
    ledger.record_score(a, good_fit, shortlisted=True)
    b = ledger.insert_discovered(make_raw("b"))
    ledger.record_score(b, good_fit, shortlisted=False)
    assert ledger.get_job(a)["state"] == "SCORED"
    assert ledger.get_job(b)["state"] == "SCORED_OUT"
    assert ledger.get_job(b)["rationale"] == "Direct match on LangGraph + K8s.\nRate above floor."


def test_record_score_rejects_job_not_discovered(ledger, make_raw, good_fit):
    jid = ledger.insert_discovered(make_raw("x"))
    ledger.record_score(jid, good_fit, shortlisted=True)
    with pytest.raises(LedgerError):
        ledger.record_score(jid, good_fit, shortlisted=True)


def test_approve_is_mutex_second_tap_loses(ledger, clock, make_raw, good_fit):
    jid = _notified_job(ledger, clock, make_raw("m"), good_fit)
    assert ledger.approve(jid, SubmitMode.APPLY) is True
    assert ledger.approve(jid, SubmitMode.APPLY) is False
    assert ledger.approve(jid, SubmitMode.PACKAGE) is False
    job = ledger.get_job(jid)
    assert job["state"] == "APPROVED" and job["submit_mode"] == "apply"


def test_expired_approval_cannot_be_approved(ledger, clock, make_raw, good_fit):
    jid = _notified_job(ledger, clock, make_raw("e"), good_fit)
    clock.advance(timedelta(hours=49))
    assert ledger.approve(jid, SubmitMode.APPLY) is False
    assert ledger.expire_stale() == [jid]
    assert ledger.get_job(jid)["state"] == "EXPIRED"


def test_revive_rearms_expired_job(ledger, clock, make_raw, good_fit):
    jid = _notified_job(ledger, clock, make_raw("r"), good_fit)
    clock.advance(timedelta(hours=49))
    ledger.expire_stale()
    assert ledger.revive(jid, clock.now() + timedelta(hours=48))
    assert ledger.get_job(jid)["state"] == "NOTIFIED"
    assert ledger.approve(jid, SubmitMode.APPLY)


def test_skip_is_terminal(ledger, clock, make_raw, good_fit):
    jid = _notified_job(ledger, clock, make_raw("s"), good_fit)
    assert ledger.skip(jid)
    assert not ledger.approve(jid, SubmitMode.APPLY)
    assert ledger.get_job(jid)["state"] == "SKIPPED"


def test_begin_submission_admits_up_to_cap_and_rejects_beyond(clock, tmp_path, make_raw, good_fit):
    lg = Ledger(str(tmp_path / "cap.sqlite3"), clock, daily_cap=2)
    ids = [_notified_job(lg, clock, make_raw(str(i)), good_fit, mode=SubmitMode.APPLY) for i in range(3)]
    assert lg.begin_submission(ids[0]) is True
    assert lg.begin_submission(ids[1]) is True
    assert lg.begin_submission(ids[2]) is False
    assert lg.submissions_today() == 2
    assert lg.get_job(ids[2])["state"] == "APPROVED"
    lg.close()


def test_cap_rejection_leaves_no_counter_increment_or_state_change(clock, tmp_path, make_raw, good_fit):
    lg = Ledger(str(tmp_path / "cap2.sqlite3"), clock, daily_cap=1)
    a = _notified_job(lg, clock, make_raw("a"), good_fit, mode=SubmitMode.APPLY)
    b = _notified_job(lg, clock, make_raw("b"), good_fit, mode=SubmitMode.APPLY)
    assert lg.begin_submission(a)
    assert not lg.begin_submission(b)
    assert lg.submissions_today() == 1
    assert lg.get_job(b)["state"] == "APPROVED"
    lg.close()


def test_package_mode_never_consumes_cap(ledger, clock, make_raw, good_fit):
    jid = _notified_job(ledger, clock, make_raw("p"), good_fit, mode=SubmitMode.PACKAGE)
    assert ledger.begin_submission(jid) is False  # structurally cannot enter SUBMITTING
    assert ledger.submissions_today() == 0
    assert ledger.mark_prepared_from_approved(jid, "/tmp/pkg")
    assert ledger.get_job(jid)["state"] == "PREPARED"


def test_cap_day_rolls_over_with_clock(clock, tmp_path, make_raw, good_fit):
    lg = Ledger(str(tmp_path / "roll.sqlite3"), clock, daily_cap=1)
    a = _notified_job(lg, clock, make_raw("a"), good_fit, mode=SubmitMode.APPLY)
    assert lg.begin_submission(a)
    lg.complete_submission(a)
    b = _notified_job(lg, clock, make_raw("b"), good_fit, mode=SubmitMode.APPLY)
    assert not lg.begin_submission(b)
    clock.advance(timedelta(days=1))
    assert lg.begin_submission(b)
    assert lg.submissions_today() == 1
    lg.close()


def test_concurrent_cap_race_admits_exactly_one(tmp_path, clock, make_raw, good_fit):
    """SPEC §14 cap-race test: daily_cap=1, two concurrent attempts, one SUBMITTING."""
    lg = Ledger(str(tmp_path / "race.sqlite3"), clock, daily_cap=1)
    a = _notified_job(lg, clock, make_raw("a"), good_fit, mode=SubmitMode.APPLY)
    b = _notified_job(lg, clock, make_raw("b"), good_fit, mode=SubmitMode.APPLY)
    results: dict[int, bool] = {}
    barrier = threading.Barrier(2)

    def attempt(jid: int) -> None:
        barrier.wait()
        results[jid] = lg.begin_submission(jid)

    threads = [threading.Thread(target=attempt, args=(j,)) for j in (a, b)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results.values()) == [False, True]
    assert lg.submissions_today() == 1
    states = sorted([lg.get_job(a)["state"], lg.get_job(b)["state"]])
    assert states == ["APPROVED", "SUBMITTING"]
    lg.close()


def _submitting_job(ledger, clock, make_raw, good_fit, name="j"):
    jid = _notified_job(ledger, clock, make_raw(name), good_fit, mode=SubmitMode.APPLY)
    assert ledger.begin_submission(jid)
    return jid


def test_refund_on_pre_submit_abort(ledger, clock, make_raw, good_fit):
    jid = _submitting_job(ledger, clock, make_raw, good_fit, "pre")
    assert ledger.submissions_today() == 1
    refunded = ledger.fail_submission(jid, reason="selector timeout")
    assert refunded is True
    assert ledger.submissions_today() == 0
    assert ledger.get_job(jid)["state"] == "FAILED"


def test_no_refund_after_final_submit_clicked(ledger, clock, make_raw, good_fit):
    jid = _submitting_job(ledger, clock, make_raw, good_fit, "post")
    ledger.mark_final_submit_clicked(jid)
    refunded = ledger.fail_submission(jid, reason="confirmation not seen")
    assert refunded is False
    assert ledger.submissions_today() == 1


def test_no_refund_when_swept_from_stuck_submitting(ledger, clock, make_raw, good_fit):
    jid = _submitting_job(ledger, clock, make_raw, good_fit, "stuck")
    clock.advance(timedelta(minutes=16))
    assert ledger.fail_stuck_submitting(timedelta(minutes=15)) == [jid]
    assert ledger.get_job(jid)["state"] == "FAILED"
    assert ledger.submissions_today() == 1  # slot stays spent: real outcome unknown


def test_fresh_submitting_is_not_swept(ledger, clock, make_raw, good_fit):
    _submitting_job(ledger, clock, make_raw, good_fit, "fresh")
    clock.advance(timedelta(minutes=5))
    assert ledger.fail_stuck_submitting(timedelta(minutes=15)) == []


def test_failed_job_can_fall_back_to_prepared(ledger, clock, make_raw, good_fit):
    jid = _submitting_job(ledger, clock, make_raw, good_fit, "fb")
    ledger.fail_submission(jid, reason="captcha")
    assert ledger.mark_prepared_from_failed(jid, "/tmp/pkg")
    assert ledger.get_job(jid)["state"] == "PREPARED"


def test_every_transition_writes_an_audit_event(ledger, clock, make_raw, good_fit):
    jid = _notified_job(ledger, clock, make_raw("audit"), good_fit, mode=SubmitMode.APPLY)
    types = [(e["from_state"], e["to_state"]) for e in ledger.events_for(jid) if e["event_type"] == "STATE_CHANGE"]
    assert (None, "DISCOVERED") in types
    assert ("DISCOVERED", "SCORED") in types
    assert ("SCORED", "NOTIFIED") in types
    assert ("NOTIFIED", "APPROVED") in types


def test_list_by_state_and_clock_is_injected(ledger, clock, make_raw, good_fit):
    jid = _notified_job(ledger, clock, make_raw("q"), good_fit)
    assert [j["id"] for j in ledger.list_by_state(S.NOTIFIED)] == [jid]
    assert isinstance(clock, FixedClock)
