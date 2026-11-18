"""Shared test fixtures: in-tmp ledger, fixed clock, real LangGraph with SqliteSaver."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver

from gatekeeper.clock import FixedClock
from gatekeeper.ledger import Ledger
from gatekeeper.models import FitAssessment, RawJob


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(datetime(2026, 11, 18, 9, 0, tzinfo=UTC))


@pytest.fixture
def ledger(tmp_path, clock):
    lg = Ledger(str(tmp_path / "ledger.sqlite3"), clock, daily_cap=5)
    yield lg
    lg.close()


@pytest.fixture
def make_raw():
    def _make(job_id: str = "100", title: str = "AI Architect (Contract)") -> RawJob:
        return RawJob(
            linkedin_job_id=job_id,
            title=title,
            company="Acme AI",
            location="Remote (US)",
            description="LangGraph + Kubernetes platform work. Contract 6 months.",
            is_easy_apply=True,
            external_url=f"https://example.com/{job_id}",
        )

    return _make


@pytest.fixture
def good_fit() -> FitAssessment:
    return FitAssessment(
        fit_score=9,
        rationale_lines=["Direct match on LangGraph + K8s.", "Rate above floor."],
        extracted_rate="$95/hr",
        extracted_stack=["LangGraph", "Kubernetes"],
        hard_blockers=[],
        is_contract_confirmed=True,
    )


@pytest.fixture
def checkpointer(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "ckpt.sqlite3"), check_same_thread=False)
    saver = SqliteSaver(conn)
    saver.setup()
    yield saver
    conn.close()
