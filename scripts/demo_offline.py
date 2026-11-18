"""Offline end-to-end demo (SPEC §6 flow, no network, no LLM, no LinkedIn).

Runs: discover -> score -> notify (interrupt) -> tap approve -> submit via fake driver,
plus a skip and a package path, against a real SQLite ledger and LangGraph checkpointer.
"""

import sqlite3
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from gatekeeper.callbacks import Tap
from gatekeeper.clock import FixedClock
from gatekeeper.gate import GateService
from gatekeeper.graph import build_graph
from gatekeeper.ledger import Ledger
from gatekeeper.models import CandidateProfile, FitAssessment, RawJob
from gatekeeper.pipeline import discover_and_score
from gatekeeper.scorer import FakeScorer
from gatekeeper.submitter import FakePackagePreparer, LedgerEasyApply

OWNER = 42


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="gatekeeper-demo-"))
    clock = FixedClock(datetime(2026, 11, 18, 9, 0, tzinfo=UTC))
    ledger = Ledger(str(work / "ledger.sqlite3"), clock, daily_cap=5)
    conn = sqlite3.connect(str(work / "checkpoints.sqlite3"), check_same_thread=False)
    saver = SqliteSaver(conn)
    saver.setup()

    def fake_apply(job_id, mark_final_clicked):
        mark_final_clicked()  # point of no return, then "click"

    graph = build_graph(
        ledger=ledger,
        submitter=LedgerEasyApply(ledger, fake_apply),
        packager=FakePackagePreparer(str(work / "artifacts")),
        card_for=lambda jid: {"job_id": jid},
        checkpointer=saver,
    )
    gate = GateService(
        ledger=ledger,
        graph=graph,
        clock=clock,
        owner_chat_id=OWNER,
        ttl=timedelta(hours=48),
        stuck_after=timedelta(minutes=15),
    )

    fit = FitAssessment(
        fit_score=9,
        rationale_lines=["Direct match on LangGraph + K8s.", "Rate above floor."],
        extracted_rate="$95/hr",
        extracted_stack=["LangGraph"],
        hard_blockers=[],
        is_contract_confirmed=True,
    )
    listings = [
        RawJob(linkedin_job_id=f"JOB-{i}", title="AI Architect (Contract)", company="Acme AI",
               description="LangGraph platform work", is_easy_apply=True)
        for i in (1, 2, 3)
    ]
    scorer = FakeScorer(default=fit)
    profile = CandidateProfile(resume_summary="AI architect, LangGraph, Kubernetes")
    report = discover_and_score(
        ledger=ledger, scorer=scorer, profile=profile, threshold=7, listings=listings
    )
    print(f"discovered={report.new_jobs} shortlisted={report.shortlisted}")

    apply_id, skip_id, package_id = report.shortlisted
    for jid in report.shortlisted:
        gate.notify(jid)
        snap = graph.get_state({"configurable": {"thread_id": f"job-{jid}"}})
        print(f"job {jid} parked at gate: next={snap.next}")

    print("tap approve_apply ->", gate.handle_tap(Tap("approve_apply", apply_id), OWNER))
    print("tap approve_apply again ->", gate.handle_tap(Tap("approve_apply", apply_id), OWNER))
    print("tap skip ->", gate.handle_tap(Tap("skip", skip_id), OWNER))
    print("tap approve_package ->", gate.handle_tap(Tap("approve_package", package_id), OWNER))

    for jid in report.shortlisted:
        print(f"final state job {jid}: {ledger.get_job(jid)['state']}")
    print(f"submissions_today={ledger.submissions_today()}")
    print("audit trail for apply job:")
    for ev in ledger.events_for(apply_id):
        if ev["event_type"] in ("STATE_CHANGE", "TAP"):
            print(f"  {ev['event_type']:<12} {ev['from_state']} -> {ev['to_state']} {ev['payload'] or ''}")

    conn.close()
    ledger.close()
    print(f"ledger at {work / 'ledger.sqlite3'}")


if __name__ == "__main__":
    main()
