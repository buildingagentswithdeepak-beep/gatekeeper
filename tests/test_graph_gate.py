"""Graph + gate integration tests (SPEC §14): real LangGraph with SqliteSaver, no network.

Covers: interrupt parks the thread; skip never reaches submit; approve-apply reaches the
submitter; package never touches EasyApply/cap; double tap is a no-op; reconciler resumes a
stalled APPROVED thread exactly once; restart survives via the same checkpoint DB.
"""

import sqlite3
from datetime import timedelta

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver

from gatekeeper.callbacks import Tap
from gatekeeper.gate import ALREADY_HANDLED, GateService
from gatekeeper.graph import GATE_NODE, build_graph, thread_config
from gatekeeper.ledger import Ledger
from gatekeeper.submitter import FakePackagePreparer, LedgerEasyApply

OWNER = 42


class Spy:
    def __init__(self):
        self.apply_runs: list[int] = []
        self.package_runs: list[int] = []


def _build(ledger, clock, checkpointer, spy, *, step=None):
    def card(job_id):
        return {"job_id": job_id, "text": f"card {job_id}"}

    def fake_step(job_id, mark_final):
        spy.apply_runs.append(job_id)

    class SpyPackager(FakePackagePreparer):
        def prepare(self, job_id):
            spy.package_runs.append(job_id)
            return super().prepare(job_id)

    submitter = LedgerEasyApply(ledger, step or fake_step)
    packager = SpyPackager("/tmp/pkg")
    graph = build_graph(
        ledger=ledger,
        submitter=submitter,
        packager=packager,
        card_for=card,
        checkpointer=checkpointer,
    )
    gate = GateService(
        ledger=ledger,
        graph=graph,
        clock=clock,
        owner_chat_id=OWNER,
        ttl=timedelta(hours=48),
        stuck_after=timedelta(minutes=15),
        submitter=submitter,
    )
    return gate, graph


@pytest.fixture
def env(ledger, clock, checkpointer, make_raw, good_fit):
    spy = Spy()
    gate, graph = _build(ledger, clock, checkpointer, spy)

    def new_job(job_id="J1"):
        jid = ledger.insert_discovered(make_raw(job_id))
        ledger.record_score(jid, good_fit, shortlisted=True)
        gate.notify(jid)
        return jid

    return gate, graph, ledger, spy, new_job, clock, checkpointer


def test_notify_parks_thread_at_approval_gate(env):
    _gate, graph, ledger, spy, new_job, _, _ = env
    jid = new_job()
    snap = graph.get_state(thread_config(jid))
    assert snap.next == (GATE_NODE,)
    assert ledger.get_job(jid)["state"] == "NOTIFIED"
    assert spy.apply_runs == []


def test_approve_apply_reaches_submitter_exactly_once(env):
    gate, _graph, ledger, spy, new_job, _, _ = env
    jid = new_job()
    res = gate.handle_tap(Tap("approve_apply", jid), OWNER)
    assert res.accepted
    assert spy.apply_runs == [jid]
    assert ledger.get_job(jid)["state"] == "APPLIED"
    assert ledger.submissions_today() == 1


def test_skip_ends_graph_and_never_reaches_submit(env):
    gate, graph, ledger, spy, new_job, _, _ = env
    jid = new_job()
    assert gate.handle_tap(Tap("skip", jid), OWNER).accepted
    assert spy.apply_runs == [] and spy.package_runs == []
    assert graph.get_state(thread_config(jid)).next == ()
    assert ledger.get_job(jid)["state"] == "SKIPPED"
    assert ledger.submissions_today() == 0


def test_package_approval_routes_only_to_packager_and_skips_cap(env):
    gate, _graph, ledger, spy, new_job, _, _ = env
    jid = new_job()
    assert gate.handle_tap(Tap("approve_package", jid), OWNER).accepted
    assert spy.package_runs == [jid]
    assert spy.apply_runs == []
    assert ledger.submissions_today() == 0
    assert ledger.get_job(jid)["state"] == "PREPARED"


def test_double_tap_is_noop_and_submits_once(env):
    gate, _graph, ledger, spy, new_job, _, _ = env
    jid = new_job()
    first = gate.handle_tap(Tap("approve_apply", jid), OWNER)
    second = gate.handle_tap(Tap("approve_apply", jid), OWNER)
    assert first.accepted and not second.accepted
    assert second.message == ALREADY_HANDLED
    assert spy.apply_runs == [jid]
    assert ledger.submissions_today() == 1


def test_conflicting_tap_after_skip_is_rejected(env):
    gate, _graph, _ledger, spy, new_job, _, _ = env
    jid = new_job()
    gate.handle_tap(Tap("skip", jid), OWNER)
    res = gate.handle_tap(Tap("approve_apply", jid), OWNER)
    assert not res.accepted and spy.apply_runs == []


def test_unauthorized_chat_is_ignored(env):
    gate, _graph, ledger, spy, new_job, _, _ = env
    jid = new_job()
    res = gate.handle_tap(Tap("approve_apply", jid), chat_id=999)
    assert not res.accepted
    assert ledger.get_job(jid)["state"] == "NOTIFIED"
    assert spy.apply_runs == []


def test_expired_tap_is_rejected_and_sweeper_expires(env):
    gate, _graph, ledger, spy, new_job, clock, _ = env
    jid = new_job()
    clock.advance(timedelta(hours=49))
    assert not gate.handle_tap(Tap("approve_apply", jid), OWNER).accepted
    out = gate.sweep()
    assert out["expired"] == [jid]
    assert ledger.get_job(jid)["state"] == "EXPIRED"
    assert spy.apply_runs == []


def test_cap_reached_defers_job_and_sweeper_retries_next_day(ledger, clock, checkpointer, make_raw, good_fit):
    spy = Spy()
    ledger_cap = Ledger(ledger._conn.execute("PRAGMA database_list").fetchone()["file"], clock, daily_cap=1)
    gate, graph = _build(ledger_cap, clock, checkpointer, spy)

    def new_job(name):
        jid = ledger_cap.insert_discovered(make_raw(name))
        ledger_cap.record_score(jid, good_fit, shortlisted=True)
        gate.notify(jid)
        return jid

    a, b = new_job("A"), new_job("B")
    gate.handle_tap(Tap("approve_apply", a), OWNER)
    gate.handle_tap(Tap("approve_apply", b), OWNER)
    assert spy.apply_runs == [a]
    assert ledger_cap.get_job(b)["state"] == "APPROVED"
    assert graph.get_state(thread_config(b)).next == ()  # thread ended; cap deferred

    clock.advance(timedelta(days=1))
    out = gate.sweep()
    assert out["cap_retried"] == [b]
    assert ledger_cap.get_job(b)["state"] == "APPLIED"
    ledger_cap.close()


def test_reconciler_resumes_approved_thread_stalled_before_resume(env):
    """SPEC §5/§14: ledger committed APPROVED but resume never delivered (crash window)."""
    gate, graph, ledger, spy, new_job, _, _ = env
    jid = new_job("STALL")
    assert ledger.approve(jid, __import__("gatekeeper.state_machine", fromlist=["SubmitMode"]).SubmitMode.APPLY)
    assert graph.get_state(thread_config(jid)).next == (GATE_NODE,)

    out = gate.sweep()
    assert out["reconciled"] == [jid]
    assert spy.apply_runs == [jid]
    assert ledger.get_job(jid)["state"] == "APPLIED"
    assert any(e["event_type"] == "RESUME_RECONCILED" for e in ledger.events_for(jid))


def test_reconciler_is_noop_for_completed_threads(env):
    gate, _graph, _ledger, spy, new_job, _, _ = env
    jid = new_job("DONE")
    gate.handle_tap(Tap("approve_apply", jid), OWNER)
    out = gate.sweep()
    assert out["reconciled"] == []
    assert spy.apply_runs == [jid]  # submit not re-executed


def test_duplicate_resume_against_completed_thread_is_harmless(env):
    gate, graph, _ledger, spy, new_job, _, _ = env
    jid = new_job("DUP")
    gate.handle_tap(Tap("approve_apply", jid), OWNER)
    gate._resume(jid, {"decision": "approve", "mode": "apply"})
    assert spy.apply_runs == [jid]
    assert graph.get_state(thread_config(jid)).next == ()


def test_restart_resumes_persisted_paused_thread(tmp_path, clock, make_raw, good_fit):
    """SPEC §14(c): rebuild app on the same checkpoint DB and resume the parked thread."""
    db = str(tmp_path / "restart.sqlite3")
    ledger_path = str(tmp_path / "restart_ledger.sqlite3")
    ledger = Ledger(ledger_path, clock, daily_cap=5)
    conn = sqlite3.connect(db, check_same_thread=False)
    saver = SqliteSaver(conn)
    saver.setup()
    spy = Spy()
    gate, _graph = _build(ledger, clock, saver, spy)
    jid = ledger.insert_discovered(make_raw("R"))
    ledger.record_score(jid, good_fit, shortlisted=True)
    gate.notify(jid)
    conn.close()
    ledger.close()

    # "process restart": fresh connections, fresh graph, same files
    ledger2 = Ledger(ledger_path, clock, daily_cap=5)
    conn2 = sqlite3.connect(db, check_same_thread=False)
    saver2 = SqliteSaver(conn2)
    gate2, graph2 = _build(ledger2, clock, saver2, spy)
    assert graph2.get_state(thread_config(jid)).next == (GATE_NODE,)
    assert gate2.handle_tap(Tap("approve_apply", jid), OWNER).accepted
    assert spy.apply_runs == [jid]
    conn2.close()
    ledger2.close()


def test_crash_mid_submission_is_not_auto_resumed(env):
    """SPEC §13: a SUBMITTING job is never replayed by the reconciler; only swept to FAILED."""
    gate, _graph, ledger, spy, new_job, clock, _ = env
    jid = new_job("CRASH")
    ledger.approve(jid, __import__("gatekeeper.state_machine", fromlist=["SubmitMode"]).SubmitMode.APPLY)
    assert ledger.begin_submission(jid)
    clock.advance(timedelta(minutes=20))
    out = gate.sweep()
    assert out["reconciled"] == []
    assert out["stuck_failed"] == [jid]
    assert spy.apply_runs == []
    assert ledger.get_job(jid)["state"] == "FAILED"
    assert ledger.submissions_today() == 1  # no refund


def test_easy_apply_failure_before_final_click_refunds_and_fails(env):
    _gate, _graph, ledger, _spy, _new_job, clock, checkpointer = env

    def aborting_step(job_id, mark_final):
        from gatekeeper.submitter import LedgerEasyApply as L

        raise L.StepAborted("unknown step classification")

    gate2, _graph2 = _build(ledger, clock, checkpointer, Spy(), step=aborting_step)
    jid = ledger.insert_discovered(__import__("gatekeeper.models", fromlist=["RawJob"]).RawJob(
        linkedin_job_id="ABORT", title="t", company="c", description="d"))
    from gatekeeper.models import FitAssessment

    ledger.record_score(jid, FitAssessment(fit_score=9, rationale_lines=["a", "b"], extracted_rate=None,
                                           extracted_stack=[], hard_blockers=[], is_contract_confirmed=True),
                        shortlisted=True)
    gate2.notify(jid)
    gate2.handle_tap(Tap("approve_apply", jid), OWNER)
    assert ledger.get_job(jid)["state"] == "FAILED"
    assert ledger.submissions_today() == 0  # pre-submit abort refunds


def test_sweeper_reparks_notified_job_whose_thread_never_parked(env):
    """Crash after ledger NOTIFIED but before graph park: sweep must re-park, then tap works."""
    gate, graph, ledger, spy, _new_job, clock, _ = env
    jid = ledger.insert_discovered(
        __import__("gatekeeper.models", fromlist=["RawJob"]).RawJob(
            linkedin_job_id="NOPARK", title="t", company="c", description="d"))
    from gatekeeper.models import FitAssessment

    ledger.record_score(jid, FitAssessment(fit_score=9, rationale_lines=["a", "b"],
                                           extracted_rate=None, extracted_stack=[],
                                           hard_blockers=[], is_contract_confirmed=True),
                        shortlisted=True)
    ledger.mark_notified(jid, clock.now() + timedelta(hours=48))  # simulated crash here
    assert graph.get_state(thread_config(jid)).next == ()

    out = gate.sweep()
    assert out["reparked"] == [jid]
    assert graph.get_state(thread_config(jid)).next == (GATE_NODE,)
    assert gate.handle_tap(Tap("approve_apply", jid), OWNER).accepted
    assert spy.apply_runs == [jid]
