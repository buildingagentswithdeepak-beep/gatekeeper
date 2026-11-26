"""Operator CLI (SPEC §8.2): `gatekeeper doctor | status | serve`.

`serve` starts Telegram polling. It assembles the same composition root the demo uses,
so the production path and the verified offline path are one code path.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sqlite3
import sys
import time
from datetime import timedelta
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from gatekeeper import log as gklog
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


def card_payload(ledger: Ledger, job_id: int) -> dict:
    """SPEC §4.4 card fields, read from the ledger (the DB is the source of truth)."""
    row = ledger.get_job(job_id)
    return {
        "score": row["fit_score"],
        "title": row["title"],
        "company": row["company"],
        "location": row["location"],
        "rate": row["rate_extracted"],
        "rationale": (row["rationale"] or "").replace(chr(10), " "),
        "job_id": job_id,
    }


def compose(settings: Settings, make_packager=None) -> tuple[GateService, Ledger, sqlite3.Connection]:
    """Composition root. Returns the gate plus handles the caller must close.

    `make_packager(ledger)` builds the package step once the ledger exists; the default is a
    path-only fake, and `serve` passes the live builder.
    """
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
        packager=(make_packager(ledger) if make_packager else FakePackagePreparer(str(data / "artifacts"))),
        card_for=lambda job_id: card_payload(ledger, job_id),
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


def deliver_cards(settings: Settings, token: str, ledger: Ledger, gate: GateService,
                  job_ids: list[int]) -> None:
    """Send each NOTIFIED card; record TG_SENT only after Telegram confirms (no false audit)."""
    from gatekeeper.telegram_transport import TelegramTransport

    if not job_ids:
        return
    transport = TelegramTransport(token, settings.owner_chat_id, gate)

    async def send_all() -> None:
        await transport.application.initialize()
        try:
            for job_id in job_ids:
                try:
                    msg_id = await transport.send_card(job_id, card_payload(ledger, job_id))
                except Exception as exc:  # noqa: BLE001 - per-card isolation; job stays NOTIFIED
                    print(f"ERROR telegram send job {job_id}: {exc!r}")
                    continue
                ledger.record_event(job_id, "TG_SENT", {"telegram_message_id": msg_id})
        finally:
            await transport.application.shutdown()

    asyncio.run(send_all())


def cmd_run(settings: Settings, listings: str | None, profile_path: str,
            keywords: str | None = None, location: str | None = None) -> int:
    """One search→score→notify cycle. Source: a listings file, or the live LinkedIn session."""
    from gatekeeper.llm_scorer import OpenAIScorer
    from gatekeeper.models import CandidateProfile
    from gatekeeper.run_cycle import file_listing_source, run_cycle

    run_log = gklog.get("run")
    run_log.info("run start: source=%s profile=%s", keywords or listings, profile_path)
    token = os.environ.get("GATEKEEPER_TELEGRAM_TOKEN")
    if not (settings.owner_chat_id and token and settings.llm_base_url and settings.llm_model):
        print("set owner chat, Telegram token, LLM base URL and model", file=sys.stderr)
        return 2
    if bool(listings) == bool(keywords):
        print("choose exactly one source: --listings FILE or --keywords TEXT", file=sys.stderr)
        return 2
    if keywords:
        from gatekeeper.linkedin_source import SessionChallenge, fetch_listings

        state = Path(settings.data_dir) / "storage_state.json"
        if not state.exists():
            print("no session: run `gatekeeper login --i-understand-tos-risk` first", file=sys.stderr)
            return 2
        try:
            listings_live = fetch_listings(state, keywords, location)  # one live fetch per run
        except SessionChallenge as exc:
            print(f"STOP  {exc}", file=sys.stderr)
            return 3
        source = lambda: listings_live
    else:
        source = file_listing_source(listings)
    profile = CandidateProfile.model_validate_json(Path(profile_path).read_text(encoding="utf-8"))
    scorer = OpenAIScorer.from_env(base_url=settings.llm_base_url, model=settings.llm_model)
    gate, ledger, conn = compose(settings)
    try:
        report = run_cycle(
            ledger=ledger, gate=gate, scorer=scorer, profile=profile,
            threshold=settings.shortlist_threshold, source=source,
        )

        print(f"new={report.new_jobs} dup={report.duplicates} shortlisted={report.shortlisted} "
              f"scored_out={report.scored_out} errors={len(report.errors)}")
        for error in report.errors:
            print(f"ERROR {error}")
        deliver_cards(settings, token, ledger, gate, report.shortlisted)
    finally:
        conn.close()
        ledger.close()
    return 0


def cmd_login(settings: Settings, accept_tos: bool) -> int:
    """SPEC §8.2: headful manual LinkedIn login; saves storage_state. Agent never types creds."""
    from gatekeeper.searcher import require_tos_acknowledgement

    try:
        require_tos_acknowledgement(accept_tos)
    except PermissionError as exc:
        print(f"REFUSED {exc}", file=sys.stderr)
        return 2
    from playwright.sync_api import sync_playwright

    state_path = Path(settings.data_dir) / "storage_state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto("https://www.linkedin.com/login")
        input("Sign in in the browser window (complete any checkpoint), then press Enter here... ")
        context.storage_state(path=str(state_path))
        browser.close()
    print(f"saved session to {state_path}")
    return 0


def cmd_capture(settings: Settings, keywords: str, location: str | None) -> int:
    """One search page load with the saved session; saves HTML for selector work (SPEC §4.2).

    Stops at a login wall or checkpoint (§13): never retries, never solves a challenge.
    """
    from playwright.sync_api import sync_playwright

    from gatekeeper.searcher import build_search_url

    state = Path(settings.data_dir) / "storage_state.json"
    if not state.exists():
        print("no session: run `gatekeeper login --i-understand-tos-risk` first", file=sys.stderr)
        return 2
    url = build_search_url(keywords, location)
    out_dir = Path(settings.data_dir) / "captures"
    out_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=str(state))
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)
        final_url = page.url
        if "login" in final_url or "checkpoint" in final_url or "authwall" in final_url:
            browser.close()
            print(f"STOP  session not valid or challenge shown ({final_url}); run login again")
            return 3
        html_path = out_dir / "search.html"
        html_path.write_text(page.content(), encoding="utf-8")
        page.screenshot(path=str(out_dir / "search.png"), full_page=False)
        browser.close()
    print(f"captured {final_url}")
    print(f"  html: {html_path}")
    print(f"  screenshot: {out_dir / 'search.png'}")
    return 0


def live_packager(settings: Settings, ledger: Ledger):
    """Live package builder for Package-only taps: LLM cover note + package.md (SPEC §4.6)."""
    from openai import OpenAI

    from gatekeeper.models import CandidateProfile
    from gatekeeper.package import LlmCoverNoteWriter
    from gatekeeper.packager import LedgerPackager

    key = os.environ.get("GATEKEEPER_LLM_API_KEY")
    if not (settings.llm_base_url and settings.llm_model and key):
        raise SystemExit("set GATEKEEPER_LLM_BASE_URL, GATEKEEPER_LLM_MODEL and GATEKEEPER_LLM_API_KEY")
    client = OpenAI(api_key=key, base_url=settings.llm_base_url, timeout=30, max_retries=0)
    profile = CandidateProfile.model_validate_json(
        Path("data", "sample_profile.json").read_text(encoding="utf-8"))
    return LedgerPackager(ledger=ledger, writer=LlmCoverNoteWriter(client, settings.llm_model),
                          profile=profile, artifacts_dir=Path(settings.data_dir) / "artifacts")


def cmd_easy_capture(settings: Settings) -> int:
    """Capture stage only: one Easy Apply modal, steps saved, stops before Submit. No submission."""
    from gatekeeper.easy_apply_capture import capture
    from gatekeeper.linkedin_source import SessionChallenge

    state = Path(settings.data_dir) / "storage_state.json"
    if not state.exists():
        print("no session: run `gatekeeper login --i-understand-tos-risk` first", file=sys.stderr)
        return 2
    out = Path(settings.data_dir) / "captures" / "easy_apply"
    try:
        result = capture(state, "AI Engineer", out)
    except SessionChallenge as exc:
        print(f"STOP  {exc}", file=sys.stderr)
        return 3
    print(f"status={result['status']} steps={len(result['steps'])} output={out}")
    return 0


def cmd_answers(settings: Settings, args) -> int:
    """Owner-entered screening answers. Entries are yours; nothing is guessed or auto-filled."""
    from gatekeeper.answer_store import AnswerBank

    _gate, ledger, conn = compose(settings)
    bank = AnswerBank(ledger, SystemClock())
    try:
        if args.answers_cmd == "list":
            for a in bank.list_all():
                print(f"{a.question_raw!r} -> {a.answer!r} [{a.source}, used {a.times_used}x]")
            if not bank.list_all():
                print("(answer bank is empty)")
        elif args.answers_cmd == "add":
            bank.add(args.question, args.answer)
            print(f"saved: {args.question!r}")
        else:
            print("removed" if bank.forget(args.question) else "not found")
    finally:
        conn.close()
        ledger.close()
    return 0


def _answer_fn(bank):
    """Question -> answer string, or None. One lookup per question, so usage counts stay honest."""
    def answer_for(question: str) -> str | None:
        found = bank.lookup(question)
        return found.answer if found else None
    return answer_for


def _telegram_sender(settings: Settings):
    """Plain sender for one-off messages (no polling): posts to the owner's chat via the bot API."""
    import httpx

    token = os.environ.get("GATEKEEPER_TELEGRAM_TOKEN")
    if not (token and settings.owner_chat_id):
        raise SystemExit("set GATEKEEPER_OWNER_CHAT_ID and GATEKEEPER_TELEGRAM_TOKEN")

    def send(text: str) -> None:
        r = httpx.post(f"https://api.telegram.org/bot{token}/sendMessage",
                       json={"chat_id": settings.owner_chat_id, "text": text}, timeout=15)
        r.raise_for_status()

    return send


def cmd_easy_dryrun(settings: Settings, attach: bool = False) -> int:
    """Fill one Easy Apply from the answer bank and stop before Submit. Nothing is submitted."""
    from gatekeeper.answer_store import AnswerBank
    from gatekeeper.apply_live import dryrun
    from gatekeeper.linkedin_source import SessionChallenge
    from gatekeeper.question_flow import make_asker
    from gatekeeper.question_gate import QuestionGate

    state = Path(settings.data_dir) / "storage_state.json"
    if not attach and not state.exists():
        print("no session: run `gatekeeper login --i-understand-tos-risk` first", file=sys.stderr)
        return 2
    _gate, ledger, conn = compose(settings)
    bank = AnswerBank(ledger, SystemClock())
    out = Path(settings.data_dir) / "captures" / "easy_dryrun"
    try:
        gate_q = QuestionGate(ledger, bank, SystemClock())
        result = dryrun(state, "AI Engineer", _answer_fn(bank), out,
                        asker=make_asker(gate_q, _telegram_sender(settings)), attach=attach)
    except SessionChallenge as exc:
        print(f"STOP  {exc}", file=sys.stderr)
        return 3
    finally:
        conn.close()
        ledger.close()
    print(f"status={result['status']} steps={len(result['steps'])} output={out}")
    return 0


def cmd_alerts(settings: Settings, args) -> int:
    """Jittered live searches in waking hours. Each cycle is the same path as `run --keywords`."""
    from gatekeeper.alerts import run_forever

    log = gklog.get("alerts")
    log.info("alerts start: keywords=%r runs/day=%d (Ctrl+C to stop)", args.keywords, args.runs_per_day)

    from gatekeeper.alerts import parse_times

    try:
        fixed = parse_times(args.at) if args.at else None
    except ValueError as exc:
        print(f"bad --at: {exc}", file=sys.stderr)
        return 2

    def cycle() -> None:
        cmd_run(settings, None, args.profile, args.keywords, args.location)

    try:
        run_forever(cycle, runs_per_day=args.runs_per_day, fixed=fixed)
    except KeyboardInterrupt:
        log.info("alerts stopped by owner")
    return 0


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

    gate, ledger, conn = compose(settings, make_packager=lambda l: live_packager(settings, l))
    from gatekeeper.answer_store import AnswerBank
    from gatekeeper.question_gate import QuestionGate

    questions = QuestionGate(ledger, AnswerBank(ledger, SystemClock()), SystemClock())
    transport = TelegramTransport(token, settings.owner_chat_id, gate, questions=questions)
    try:
        transport.application.run_polling(allowed_updates=["callback_query", "message"])
    finally:
        conn.close()
        ledger.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gatekeeper")
    parser.add_argument("--debug", action="store_true", help="verbose logs (scroll and scrape detail)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    sub.add_parser("status")
    sub.add_parser("serve")
    sub.add_parser("seed")
    sub.add_parser("llm-doctor")
    sub.add_parser("easy-capture", help="open one Easy Apply modal and save steps; never submits")
    dry = sub.add_parser("easy-dryrun", help="fill one Easy Apply from the answer bank; stops before Submit")
    dry.add_argument("--attach", action="store_true",
                     help="drive your own Chrome started with --remote-debugging-port=9222")
    ans = sub.add_parser("answers", help="manage the screening answer bank")
    ans_sub = ans.add_subparsers(dest="answers_cmd", required=True)
    ans_sub.add_parser("list")
    add = ans_sub.add_parser("add")
    add.add_argument("question")
    add.add_argument("answer")
    forget = ans_sub.add_parser("forget")
    forget.add_argument("question")
    cap = sub.add_parser("capture", help="one live search page capture for selector work")
    cap.add_argument("--keywords", default="AI Engineer")
    cap.add_argument("--location")
    login = sub.add_parser("login", help="manual LinkedIn sign-in; saves session")
    login.add_argument("--i-understand-tos-risk", action="store_true", dest="accept_tos")
    run = sub.add_parser("run", help="one search->score->notify cycle")
    run.add_argument("--listings", help="JSON list of RawJob records (dry run)")
    run.add_argument("--keywords", help="live LinkedIn search via the saved session")
    run.add_argument("--location")
    run.add_argument("--profile", required=True, help="CandidateProfile JSON")
    alerts = sub.add_parser("alerts", help="scheduled live searches to Telegram (run next to serve)")
    alerts.add_argument("--keywords", required=True)
    alerts.add_argument("--location")
    alerts.add_argument("--profile", required=True, help="CandidateProfile JSON")
    alerts.add_argument("--runs-per-day", type=int, default=3)
    alerts.add_argument("--at", help="fixed local times, e.g. 14:00 or 14:00,19:00 (no jitter)")
    args = parser.parse_args(argv)
    settings = Settings()
    gklog.configure(Path(settings.data_dir) / "logs", level=logging.DEBUG if args.debug else logging.INFO)
    handlers = {
        "doctor": cmd_doctor,
        "status": cmd_status,
        "serve": cmd_serve,
        "seed": cmd_seed,
        "llm-doctor": cmd_llm_doctor,
        "run": lambda s: cmd_run(s, args.listings, args.profile, args.keywords, args.location),
        "login": lambda s: cmd_login(s, args.accept_tos),
        "easy-capture": lambda s: cmd_easy_capture(s),
        "easy-dryrun": lambda s: cmd_easy_dryrun(s, args.attach),
        "alerts": lambda s: cmd_alerts(s, args),
        "answers": lambda s: cmd_answers(s, args),
        "capture": lambda s: cmd_capture(s, args.keywords, args.location),
    }
    return handlers[args.cmd](settings)


if __name__ == "__main__":
    raise SystemExit(main())
