"""Operator CLI (SPEC §8.2): `gatekeeper doctor | status | serve`.

`serve` starts Telegram polling. It assembles the same composition root the demo uses,
so the production path and the verified offline path are one code path.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sqlite3
import sys
import time
from datetime import timedelta
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from gatekeeper.clock import SystemClock
from gatekeeper.config import Settings
from gatekeeper.gate import GateService
from gatekeeper.graph import build_graph
from gatekeeper.ledger import Ledger
from gatekeeper.state_machine import JobState
from gatekeeper.submitter import FakePackagePreparer, LedgerEasyApply


def _no_live_driver(job_id: int, mark_final_clicked) -> None:
    """Placeholder until the Playwright Easy Apply driver exists: fails closed."""
    raise LedgerEasyApply.StepAborted("easy apply driver not implemented; use package mode")


def compose(settings: Settings) -> tuple[GateService, Ledger, sqlite3.Connection]:
    """Composition root. Returns the gate plus handles the caller must close."""
    data = Path(settings.data_dir)
    data.mkdir(parents=True, exist_ok=True)
    clock = SystemClock()
    ledger = Ledger(settings.ledger_path, clock, settings.daily_cap)
    conn = sqlite3.connect(settings.checkpoint_path, check_same_thread=False)
    saver = SqliteSaver(conn)
    saver.setup()
    graph = build_graph(
        ledger=ledger,
        submitter=LedgerEasyApply(ledger, _no_live_driver),
        packager=FakePackagePreparer(str(data / "artifacts")),
        card_for=lambda job_id: {"job_id": job_id},
        checkpointer=saver,
    )
    gate = GateService(
        ledger=ledger,
        graph=graph,
        clock=clock,
        owner_chat_id=settings.owner_chat_id or 0,
        ttl=timedelta(hours=settings.approval_ttl_hours),
        stuck_after=timedelta(minutes=settings.stuck_submitting_minutes),
    )
    return gate, ledger, conn


def cmd_doctor(settings: Settings) -> int:
    problems: list[str] = []
    if settings.owner_chat_id is None:
        problems.append("GATEKEEPER_OWNER_CHAT_ID is not set")
    if not os.environ.get("GATEKEEPER_TELEGRAM_TOKEN"):
        problems.append("GATEKEEPER_TELEGRAM_TOKEN is not set")
    for problem in problems:
        print(f"FAIL  {problem}")
    if not problems:
        print("OK    settings load")
    return 1 if problems else 0


def cmd_status(settings: Settings) -> int:
    _gate, ledger, conn = compose(settings)
    try:
        for state in JobState:
            n = len(ledger.list_by_state(state))
            if n:
                print(f"{state.value:<12} {n}")
        print(f"submissions_today {ledger.submissions_today()}/{settings.daily_cap}")
    finally:
        conn.close()
        ledger.close()
    return 0


def cmd_seed(settings: Settings) -> int:
    """Send one synthetic shortlisted card to the owner for an end-to-end button test."""
    token = os.environ.get("GATEKEEPER_TELEGRAM_TOKEN")
    if not settings.owner_chat_id or not token:
        print("set GATEKEEPER_OWNER_CHAT_ID and GATEKEEPER_TELEGRAM_TOKEN", file=sys.stderr)
        return 2
    from gatekeeper.models import FitAssessment, RawJob
    from gatekeeper.telegram_transport import TelegramTransport

    gate, ledger, conn = compose(settings)
    raw = RawJob(
        linkedin_job_id=f"SEED-{int(time.time())}",
        title="AI Architect (Contract)",
        company="Seed Test Co",
        location="Remote (US)",
        description="Synthetic listing for button testing. Not a real job.",
        is_easy_apply=True,
    )
    fit = FitAssessment(
        fit_score=9,
        rationale_lines=["Synthetic test card, not a real listing.", "Verifies Approve/Skip/Package."],
        extracted_rate="$95/hr",
        extracted_stack=["LangGraph"],
        hard_blockers=[],
        is_contract_confirmed=True,
    )
    job_id = ledger.insert_discovered(raw)
    ledger.record_score(job_id, fit, shortlisted=True)
    gate.notify(job_id)
    card = {
        "score": fit.fit_score,
        "title": raw.title,
        "company": raw.company,
        "rate": fit.extracted_rate,
        "location": raw.location,
        "rationale": " ".join(fit.rationale_lines),
    }
    transport = TelegramTransport(token, settings.owner_chat_id, gate)

    async def send() -> None:
        await transport.application.initialize()
        try:
            await transport.send_card(job_id, card)
        finally:
            await transport.application.shutdown()

    try:
        asyncio.run(send())
        print(f"sent card for job {job_id} ({raw.linkedin_job_id})")
    finally:
        conn.close()
        ledger.close()
    return 0


def cmd_llm_doctor(settings: Settings) -> int:
    """SPEC §4.3 gate: live structured-output round-trip. Key is read from env, never printed."""
    from gatekeeper.llm_scorer import doctor_round_trip

    if not (settings.llm_base_url and settings.llm_model):
        print("FAIL  set GATEKEEPER_LLM_BASE_URL and GATEKEEPER_LLM_MODEL", file=sys.stderr)
        return 2
    if not os.environ.get("GATEKEEPER_LLM_API_KEY"):
        print("FAIL  GATEKEEPER_LLM_API_KEY is not set in this terminal", file=sys.stderr)
        return 2
    from openai import OpenAI

    client = OpenAI(
        api_key=os.environ["GATEKEEPER_LLM_API_KEY"],
        base_url=settings.llm_base_url,
        timeout=30,
        max_retries=0,
    )
    passed, detail = doctor_round_trip(client, settings.llm_model)
    print(("PASS  " if passed else "FAIL  ") + f"{settings.llm_model} @ {settings.llm_base_url}: {detail}")
    return 0 if passed else 1


def cmd_serve(settings: Settings) -> int:
    if not settings.owner_chat_id:
        print("set GATEKEEPER_OWNER_CHAT_ID", file=sys.stderr)
        return 2
    import os

    token = os.environ.get("GATEKEEPER_TELEGRAM_TOKEN")
    if not token:
        print("set GATEKEEPER_TELEGRAM_TOKEN", file=sys.stderr)
        return 2
    from gatekeeper.telegram_transport import TelegramTransport

    gate, ledger, conn = compose(settings)
    transport = TelegramTransport(token, settings.owner_chat_id, gate)
    try:
        transport.application.run_polling(allowed_updates=["callback_query"])
    finally:
        conn.close()
        ledger.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gatekeeper")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    sub.add_parser("status")
    sub.add_parser("serve")
    sub.add_parser("seed")
    sub.add_parser("llm-doctor")
    args = parser.parse_args(argv)
    settings = Settings()
    handlers = {
        "doctor": cmd_doctor,
        "status": cmd_status,
        "serve": cmd_serve,
        "seed": cmd_seed,
        "llm-doctor": cmd_llm_doctor,
    }
    return handlers[args.cmd](settings)


if __name__ == "__main__":
    raise SystemExit(main())
