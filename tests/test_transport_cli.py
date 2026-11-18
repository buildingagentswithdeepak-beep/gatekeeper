"""Transport + CLI tests (offline). No Telegram network: keyboard/render are pure, and the
tap handler is exercised with a fake query object. The owner allow-list is enforced by
GateService, so a foreign-chat tap must be rejected end to end."""

from datetime import timedelta

import pytest

from gatekeeper import cli
from gatekeeper.callbacks import format_callback
from gatekeeper.config import Settings
from gatekeeper.gate import GateService
from gatekeeper.telegram_transport import build_keyboard, render_card


def test_keyboard_uses_spec_order_and_fits_callback_limit():
    row = build_keyboard(7)[0]
    assert [b["text"] for b in row] == ["✅ Approve", "⏭ Skip", "📦 Package only"]
    assert [b["callback_data"] for b in row] == ["ap:7", "sk:7", "pk:7"]
    assert all(len(b["callback_data"].encode()) <= 64 for b in row)


def test_render_card_matches_spec_layout():
    text = render_card({
        "score": 9, "title": "AI Architect (Contract)", "company": "Acme AI",
        "rate": "$95/hr", "location": "Remote (US)", "rationale": "Direct match.",
    })
    assert text.splitlines()[0] == "🎯 9/10 · AI Architect (Contract) — Acme AI"
    assert "💰 $95/hr · 🌍 Remote (US)" in text
    assert text.splitlines()[-1] == "Why: Direct match."


def test_render_card_tolerates_missing_optional_fields():
    text = render_card({"score": 8, "title": "t", "company": "c", "rationale": "r"})
    assert "rate n/a" in text and "location n/a" in text


def test_foreign_chat_tap_rejected_end_to_end(ledger, clock, make_raw, good_fit):
    """Owner allow-list must hold even through the transport path (SPEC §4.4, §11)."""
    from langgraph.checkpoint.memory import MemorySaver

    from gatekeeper.graph import build_graph
    from gatekeeper.submitter import FakePackagePreparer, LedgerEasyApply

    graph = build_graph(
        ledger=ledger,
        submitter=LedgerEasyApply(ledger, lambda jid, mark: None),
        packager=FakePackagePreparer("/tmp/x"),
        card_for=lambda jid: {"job_id": jid},
        checkpointer=MemorySaver(),
    )
    gate = GateService(ledger=ledger, graph=graph, clock=clock, owner_chat_id=42,
                       ttl=timedelta(hours=48), stuck_after=timedelta(minutes=15))
    jid = ledger.insert_discovered(make_raw("ALLOW"))
    ledger.record_score(jid, good_fit, shortlisted=True)
    gate.notify(jid)

    from gatekeeper.callbacks import parse_callback

    res = gate.handle_tap(parse_callback(format_callback("approve_apply", jid)), chat_id=999)
    assert not res.accepted
    assert ledger.get_job(jid)["state"] == "NOTIFIED"


def test_doctor_fails_without_owner_and_token(monkeypatch, capsys):
    monkeypatch.delenv("GATEKEEPER_TELEGRAM_TOKEN", raising=False)
    monkeypatch.delenv("GATEKEEPER_OWNER_CHAT_ID", raising=False)
    rc = cli.cmd_doctor(Settings(owner_chat_id=None))
    out = capsys.readouterr().out
    assert rc == 1
    assert "GATEKEEPER_OWNER_CHAT_ID" in out and "GATEKEEPER_TELEGRAM_TOKEN" in out


def test_doctor_passes_with_owner_and_token(monkeypatch, capsys):
    monkeypatch.setenv("GATEKEEPER_TELEGRAM_TOKEN", "t")
    assert cli.cmd_doctor(Settings(owner_chat_id=42)) == 0
    assert "settings load" in capsys.readouterr().out


def test_serve_refuses_without_owner(monkeypatch, capsys):
    monkeypatch.delenv("GATEKEEPER_TELEGRAM_TOKEN", raising=False)
    assert cli.cmd_serve(Settings(owner_chat_id=None)) == 2
    assert "GATEKEEPER_OWNER_CHAT_ID" in capsys.readouterr().err


def test_serve_refuses_without_token(monkeypatch, capsys):
    monkeypatch.delenv("GATEKEEPER_TELEGRAM_TOKEN", raising=False)
    assert cli.cmd_serve(Settings(owner_chat_id=42)) == 2
    assert "GATEKEEPER_TELEGRAM_TOKEN" in capsys.readouterr().err


def test_status_prints_counts_and_cap(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    settings = Settings(data_dir=str(tmp_path / "data"), owner_chat_id=42, daily_cap=5)
    assert cli.cmd_status(settings) == 0
    assert "submissions_today 0/5" in capsys.readouterr().out


def test_main_rejects_unknown_subcommand(monkeypatch):
    with pytest.raises(SystemExit):
        cli.main(["nope"])


def test_card_payload_carries_real_ledger_fields(ledger, make_raw, good_fit):
    """Regression: the card once sent only job_id, so the operator saw no title or score."""
    jid = ledger.insert_discovered(make_raw("CARD"))
    ledger.record_score(jid, good_fit, shortlisted=True)
    card = cli.card_payload(ledger, jid)
    assert card["score"] == 9
    assert card["title"] == "AI Architect (Contract)" and card["company"] == "Acme AI"
    assert card["rationale"] == "Direct match on LangGraph + K8s. Rate above floor."
    assert card["job_id"] == jid


def test_notify_does_not_claim_a_telegram_send(ledger, clock, make_raw, good_fit):
    """Regression: notify() once wrote TG_SENT even though nothing was delivered."""
    from langgraph.checkpoint.memory import MemorySaver

    from gatekeeper.graph import build_graph
    from gatekeeper.submitter import FakePackagePreparer, LedgerEasyApply

    graph = build_graph(ledger=ledger, submitter=LedgerEasyApply(ledger, lambda j, m: None),
                        packager=FakePackagePreparer("/tmp/x"),
                        card_for=lambda j: {"job_id": j}, checkpointer=MemorySaver())
    gate = GateService(ledger=ledger, graph=graph, clock=clock, owner_chat_id=OWNER_ID,
                       ttl=timedelta(hours=48), stuck_after=timedelta(minutes=15))
    jid = ledger.insert_discovered(make_raw("NOSEND"))
    ledger.record_score(jid, good_fit, shortlisted=True)
    gate.notify(jid)
    assert not any(e["event_type"] == "TG_SENT" for e in ledger.events_for(jid))


OWNER_ID = 42
