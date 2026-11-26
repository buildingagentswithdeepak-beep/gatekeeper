"""SQLite audit ledger and correctness layer (SPEC §4.4, §4.4.5, §7).

Concurrency model: a single writer process. Every mutating method runs inside
BEGIN IMMEDIATE, so SQLite serializes writers across connections. Conditional UPDATEs
(WHERE state = expected) are the idempotency mutex: a zero-row result means the
transition lost a race and must not be acted upon.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any

from gatekeeper.clock import Clock, iso
from gatekeeper.models import FitAssessment, RawJob
from gatekeeper.state_machine import JobState, SubmitMode, assert_legal

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id               INTEGER PRIMARY KEY,
  linkedin_job_id  TEXT NOT NULL UNIQUE,
  title            TEXT NOT NULL,
  company          TEXT NOT NULL,
  location         TEXT,
  workplace_type   TEXT,
  is_easy_apply    INTEGER NOT NULL DEFAULT 0,
  external_url     TEXT,
  posted_at        TEXT,
  description      TEXT,
  rate_extracted   TEXT,
  fit_score        INTEGER,
  rationale        TEXT,
  hard_blockers    TEXT,
  stack            TEXT,
  state            TEXT NOT NULL DEFAULT 'DISCOVERED'
                   CHECK (state IN ('DISCOVERED','SCORED','SCORED_OUT','NOTIFIED',
                                    'APPROVED','SKIPPED','EXPIRED','SUBMITTING',
                                    'APPLIED','FAILED','PREPARED')),
  approval_expires_at TEXT,
  submit_mode      TEXT CHECK (submit_mode IN ('apply','package')),
  final_submit_clicked INTEGER NOT NULL DEFAULT 0,
  telegram_message_id INTEGER,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_state ON jobs(state);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at);

CREATE TABLE IF NOT EXISTS events (
  id         INTEGER PRIMARY KEY,
  job_id     INTEGER REFERENCES jobs(id),
  event_type TEXT NOT NULL,
  from_state TEXT,
  to_state   TEXT,
  payload    TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS submissions_daily (
  day   TEXT PRIMARY KEY,
  count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS answer_bank (
  id            INTEGER PRIMARY KEY,
  question_norm TEXT NOT NULL UNIQUE,
  question_raw  TEXT NOT NULL,
  answer        TEXT NOT NULL,
  control_type  TEXT,
  source        TEXT NOT NULL CHECK (source IN ('user_manual','user_approved_llm')),
  times_used    INTEGER NOT NULL DEFAULT 0,
  created_at    TEXT NOT NULL
);
"""

S = JobState


class LedgerError(RuntimeError):
    pass


class _CapRollback(Exception):
    """Internal: aborts the cap transaction so the speculative increment is undone."""


class Ledger:
    def __init__(self, path: str, clock: Clock, daily_cap: int) -> None:
        if daily_cap < 1:
            raise ValueError("daily_cap must be >= 1")
        self._clock = clock
        self._daily_cap = daily_cap
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()

    # ---- transaction helpers -------------------------------------------------
    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            else:
                self._conn.execute("COMMIT")

    def _now(self) -> str:
        return iso(self._clock.now())

    def _today(self) -> str:
        return self._clock.now().date().isoformat()

    def _event(
        self,
        c: sqlite3.Connection,
        job_id: int | None,
        event_type: str,
        from_state: str | None,
        to_state: str | None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        c.execute(
            "INSERT INTO events(job_id,event_type,from_state,to_state,payload,created_at)"
            " VALUES (?,?,?,?,?,?)",
            (
                job_id,
                event_type,
                from_state,
                to_state,
                json.dumps(payload) if payload is not None else None,
                self._now(),
            ),
        )

    def _move(
        self,
        c: sqlite3.Connection,
        job_id: int,
        src: JobState,
        dst: JobState,
        *,
        sets: dict[str, Any] | None = None,
        where_extra: str = "",
        where_params: tuple[Any, ...] = (),
        payload: dict[str, Any] | None = None,
    ) -> bool:
        """Conditional state move. Returns False on zero rows (lost race / wrong state)."""
        assert_legal(src, dst)
        sets = dict(sets or {})
        columns = ["state=?", "updated_at=?", *[f"{k}=?" for k in sets]]
        values: list[Any] = [dst, self._now(), *sets.values()]
        sql = (
            f"UPDATE jobs SET {', '.join(columns)} "
            f"WHERE id=? AND state=? {where_extra}"
        )
        cur = c.execute(sql, [*values, job_id, src.value, *where_params])
        if cur.rowcount == 0:
            return False
        self._event(c, job_id, "STATE_CHANGE", src.value, dst.value, payload)
        return True

    # ---- reads ---------------------------------------------------------------
    def get_job(self, job_id: int) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(row) if row else None

    def pending_discovered_id(self, linkedin_job_id: str) -> int | None:
        """Id of an unscored (DISCOVERED) job, so a failed scoring attempt is retried (SPEC §13)."""
        row = self._conn.execute(
            "SELECT id FROM jobs WHERE linkedin_job_id=? AND state='DISCOVERED'",
            (linkedin_job_id,),
        ).fetchone()
        return int(row["id"]) if row else None

    def list_by_state(self, state: JobState) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM jobs WHERE state=? ORDER BY id", (state.value,)
        ).fetchall()
        return [dict(r) for r in rows]

    def events_for(self, job_id: int) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM events WHERE job_id=? ORDER BY id", (job_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def submissions_today(self) -> int:
        row = self._conn.execute(
            "SELECT count FROM submissions_daily WHERE day=?", (self._today(),)
        ).fetchone()
        return int(row["count"]) if row else 0

    def raw_job(self, job_id: int) -> RawJob:
        row = self.get_job(job_id)
        if row is None:
            raise LedgerError(f"unknown job {job_id}")
        return RawJob(
            linkedin_job_id=row["linkedin_job_id"],
            title=row["title"],
            company=row["company"],
            location=row["location"],
            description=row["description"] or "",
            is_easy_apply=bool(row["is_easy_apply"]),
            external_url=row["external_url"],
            posted_at=row["posted_at"],
        )

    # ---- discovery & scoring -------------------------------------------------
    def insert_discovered(self, raw: RawJob) -> int | None:
        """Dedupe by linkedin_job_id (SPEC §6 step 3). Returns None on a duplicate."""
        with self._tx() as c:
            now = self._now()
            cur = c.execute(
                "INSERT OR IGNORE INTO jobs(linkedin_job_id,title,company,location,"
                "is_easy_apply,external_url,posted_at,description,state,created_at,updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,'DISCOVERED',?,?)",
                (
                    raw.linkedin_job_id,
                    raw.title,
                    raw.company,
                    raw.location,
                    int(raw.is_easy_apply),
                    raw.external_url,
                    raw.posted_at,
                    raw.description,
                    now,
                    now,
                ),
            )
            if cur.rowcount == 0:
                return None
            job_id = int(cur.lastrowid or 0)
            self._event(c, job_id, "STATE_CHANGE", None, S.DISCOVERED.value)
            return job_id

    def record_score(self, job_id: int, assessment: FitAssessment, shortlisted: bool) -> None:
        """DISCOVERED->SCORED, then SCORED->SCORED_OUT when the shortlist rule fails."""
        fields: dict[str, Any] = {
            "fit_score": assessment.fit_score,
            "rationale": "\n".join(assessment.rationale_lines),
            "rate_extracted": assessment.extracted_rate,
            "hard_blockers": json.dumps(assessment.hard_blockers),
            "stack": json.dumps(assessment.extracted_stack),
        }
        payload = {"is_contract_confirmed": assessment.is_contract_confirmed}
        with self._tx() as c:
            if not self._move(
                c, job_id, S.DISCOVERED, S.SCORED, sets=fields, payload=payload
            ):
                raise LedgerError(f"job {job_id} is not DISCOVERED")
            if not shortlisted:
                self._move(c, job_id, S.SCORED, S.SCORED_OUT)

    # ---- approval gate mutex (SPEC §4.4.2) -----------------------------------
    def mark_notified(self, job_id: int, approval_expires_at: datetime) -> bool:
        with self._tx() as c:
            return self._move(
                c,
                job_id,
                S.SCORED,
                S.NOTIFIED,
                sets={"approval_expires_at": iso(approval_expires_at)},
            )

    def approve(self, job_id: int, mode: SubmitMode) -> bool:
        """Atomic NOTIFIED->APPROVED with submit_mode in one statement. Expiry-checked."""
        now = self._now()
        with self._tx() as c:
            return self._move(
                c,
                job_id,
                S.NOTIFIED,
                S.APPROVED,
                sets={"submit_mode": mode.value},
                where_extra="AND approval_expires_at > ?",
                where_params=(now,),
                payload={"submit_mode": mode.value},
            )

    def skip(self, job_id: int) -> bool:
        with self._tx() as c:
            return self._move(c, job_id, S.NOTIFIED, S.SKIPPED)

    def expire_stale(self) -> list[int]:
        """NOTIFIED past approval_expires_at -> EXPIRED (SPEC §4.4.3)."""
        now = self._now()
        with self._tx() as c:
            rows = c.execute(
                "SELECT id FROM jobs WHERE state='NOTIFIED' AND approval_expires_at <= ?"
                " ORDER BY id",
                (now,),
            ).fetchall()
            expired: list[int] = []
            for row in rows:
                if self._move(c, row["id"], S.NOTIFIED, S.EXPIRED):
                    expired.append(int(row["id"]))
            return expired

    def revive(self, job_id: int, approval_expires_at: datetime) -> bool:
        with self._tx() as c:
            return self._move(
                c,
                job_id,
                S.EXPIRED,
                S.NOTIFIED,
                sets={"approval_expires_at": iso(approval_expires_at)},
            )

    def record_event(
        self, job_id: int | None, event_type: str, payload: dict[str, Any] | None = None
    ) -> None:
        with self._tx() as c:
            self._event(c, job_id, event_type, None, None, payload)

    # ---- daily cap (SPEC §4.4.5) ---------------------------------------------
    def begin_submission(self, job_id: int) -> bool:
        """Atomic cap check + APPROVED[apply]->SUBMITTING.

        Returns False (and leaves no trace) when the cap is reached or the job is not an
        APPROVED apply job. The increment and the state flip share one transaction.
        """
        day = self._today()
        try:
            with self._tx() as c:
                cur = c.execute(
                    "INSERT INTO submissions_daily(day,count) VALUES (?,1)"
                    " ON CONFLICT(day) DO UPDATE SET count = count + 1"
                    " WHERE count < ?",
                    (day, self._daily_cap),
                )
                if cur.rowcount == 0:
                    raise _CapRollback("daily cap reached")
                moved = self._move(
                    c,
                    job_id,
                    S.APPROVED,
                    S.SUBMITTING,
                    where_extra="AND submit_mode='apply'",
                    payload={"cap_day": day},
                )
                if not moved:
                    raise _CapRollback("job not APPROVED[apply]")
                return True
        except _CapRollback:
            return False

    def mark_final_submit_clicked(self, job_id: int) -> None:
        """Point of no return (SPEC §4.4.5): set BEFORE the final-submit click."""
        with self._tx() as c:
            cur = c.execute(
                "UPDATE jobs SET final_submit_clicked=1, updated_at=? "
                "WHERE id=? AND state='SUBMITTING'",
                (self._now(), job_id),
            )
            if cur.rowcount == 0:
                raise LedgerError(f"job {job_id} is not SUBMITTING")
            self._event(c, job_id, "STATE_CHANGE", None, None, {"final_submit_clicked": 1})

    def complete_submission(self, job_id: int) -> None:
        with self._tx() as c:
            if not self._move(c, job_id, S.SUBMITTING, S.APPLIED):
                raise LedgerError(f"job {job_id} is not SUBMITTING")

    def fail_submission(self, job_id: int, *, reason: str, stuck: bool = False) -> bool:
        """SUBMITTING->FAILED. Refunds the cap slot ONLY if provably pre-submit (§4.4.5).

        Returns True when the slot was refunded. `stuck=True` (SUBMITTING-age sweep, §13)
        never refunds: the real-world outcome is unknown.
        """
        with self._tx() as c:
            row = c.execute(
                "SELECT final_submit_clicked FROM jobs WHERE id=? AND state='SUBMITTING'",
                (job_id,),
            ).fetchone()
            if row is None:
                raise LedgerError(f"job {job_id} is not SUBMITTING")
            day_row = c.execute(
                "SELECT payload FROM events WHERE job_id=? AND event_type='STATE_CHANGE'"
                " AND to_state='SUBMITTING' ORDER BY id DESC LIMIT 1",
                (job_id,),
            ).fetchone()
            cap_day = json.loads(day_row["payload"]).get("cap_day") if day_row else None

            refund = (not stuck) and int(row["final_submit_clicked"]) == 0 and cap_day is not None
            self._move(
                c,
                job_id,
                S.SUBMITTING,
                S.FAILED,
                payload={"reason": reason, "refunded": refund, "stuck": stuck},
            )
            if refund:
                c.execute(
                    "UPDATE submissions_daily SET count = count - 1 WHERE day=? AND count > 0",
                    (cap_day,),
                )
            return refund

    def fail_stuck_submitting(self, max_age: timedelta) -> list[int]:
        """SUBMITTING older than max_age -> FAILED with no refund (SPEC §13)."""
        cutoff = iso(self._clock.now() - max_age)
        with self._tx() as c:
            rows = c.execute(
                "SELECT id FROM jobs WHERE state='SUBMITTING' AND updated_at <= ? ORDER BY id",
                (cutoff,),
            ).fetchall()
        failed: list[int] = []
        for row in rows:
            job_id = int(row["id"])
            self.fail_submission(job_id, reason="stuck SUBMITTING; verify on LinkedIn", stuck=True)
            failed.append(job_id)
        return failed

    # ---- package path (SPEC §4.6) --------------------------------------------
    def mark_prepared_from_approved(self, job_id: int, artifact_path: str) -> bool:
        with self._tx() as c:
            return self._move(
                c,
                job_id,
                S.APPROVED,
                S.PREPARED,
                where_extra="AND submit_mode='package'",
                payload={"artifact_path": artifact_path},
            )

    def mark_prepared_from_failed(self, job_id: int, artifact_path: str) -> bool:
        with self._tx() as c:
            return self._move(
                c, job_id, S.FAILED, S.PREPARED, payload={"artifact_path": artifact_path}
            )
