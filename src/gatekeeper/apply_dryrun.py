"""Easy Apply DRY RUN (SPEC §4.5 stage 2): fill every step from the answer bank, never submit.

Per step: classify by on-screen content (apply_model), plan the fills from the bank, fill,
screenshot, advance. A required question with no bank answer stops the run. A step offering
Submit stops the run. The ledger, the daily cap and LinkedIn's Submit button are never touched.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout

from gatekeeper import log as gklog
from gatekeeper.apply_model import (
    ADVANCE_RE,
    KIND_RADIO,
    KIND_SELECT,
    KIND_TEXT,
    SUBMIT_RE,
    Step,
    scan_html,
)

LOG = gklog.get("dryrun")
MAX_STEPS = 8
DIALOG = '[role="dialog"]'


class SubmitRefused(RuntimeError):
    """Raised if anything tries to click a Submit control. Dry run must never reach this."""


@dataclass(frozen=True)
class Fill:
    question: str
    kind: str
    value: str


def plan_fill(step: Step, answer_for) -> tuple[list[Fill], list[str]]:
    """Return (fills, problems). A required field with no usable answer is a problem, never a guess."""
    fills: list[Fill] = []
    problems: list[str] = []
    for f in step.fields:
        if not f.required:
            continue  # optional fields are left as LinkedIn has them
        if f.kind == KIND_RADIO:
            continue  # resume picker: LinkedIn's preselected resume is kept; flagged in the log
        answer = answer_for(f.question)
        if answer is None:
            problems.append(f"no answer: {f.question}")
            continue
        if f.kind == KIND_SELECT:
            match = next((o for o in f.options if o.lower() == answer.lower()), None)
            if match is None:
                problems.append(f"answer {answer!r} is not an option of: {f.question}")
                continue
            fills.append(Fill(f.question, KIND_SELECT, match))
        elif f.kind == KIND_TEXT:
            fills.append(Fill(f.question, KIND_TEXT, answer))
        else:
            problems.append(f"unsupported control for: {f.question}")
    return fills, problems


def _label_text(question: str) -> str:
    return re.sub(r"[*:\s]+$", "", question)


def safe_click(dialog, name: str) -> None:
    """The only click path in this module. Refuses anything that looks like Submit."""
    if SUBMIT_RE.search(name):
        raise SubmitRefused(f"refusing to click {name!r} in a dry run")
    dialog.get_by_role("button", name=name, exact=True).first.click()


def run_dry(page, answer_for, out_dir: str | Path, asker=None) -> dict:
    """`asker(question)` is called for an unanswered required question (e.g. Telegram). A run
    stops there with status awaiting_answer; the owner's reply lets the next run continue."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary = {"status": "not_started", "steps": []}
    for n in range(1, MAX_STEPS + 1):
        dialog = page.locator(DIALOG).last
        try:
            dialog.wait_for(timeout=15000)
        except PlaywrightTimeout:
            summary["status"] = "form_not_opened" if n == 1 else "form_lost"
            LOG.warning("apply dialog did not appear at step %d (%s)", n, page.url[:80])
            break
        step = scan_html(dialog.inner_html())
        fills, problems = plan_fill(step, answer_for)
        record = {"n": n, "decision": step.decision, "fills": [f.question for f in fills],
                  "problems": problems}
        summary["steps"].append(record)
        LOG.info("step %d: %s | fill %d | problems %s", n, step.decision, len(fills), problems or "none")
        if step.decision == "submit":
            dialog.screenshot(path=str(out / f"step_{n}_review.png"))
            summary["status"] = "stopped_before_submit"
            break
        if problems:
            dialog.screenshot(path=str(out / f"step_{n}_stopped.png"))
            asks = [p.removeprefix("no answer: ") for p in problems if p.startswith("no answer: ")]
            if asker and asks:
                asker(asks[0])
                summary["status"] = "awaiting_answer"
                summary["question"] = asks[0]
            else:
                summary["status"] = "missing_answers"
            summary["problems"] = problems
            break
        for f in fills:
            locator = dialog.get_by_label(_label_text(f.question)).first
            if f.kind == KIND_SELECT:
                locator.select_option(label=f.value)
            else:
                locator.fill(f.value)
        dialog.screenshot(path=str(out / f"step_{n}.png"))
        advance = next((b for b in step.buttons if ADVANCE_RE.match(b)), None)
        if advance is None:
            summary["status"] = "no_advance_button"
            break
        safe_click(dialog, advance)
        page.wait_for_timeout(2500)
    else:
        summary["status"] = "max_steps_reached"
    (out / "index.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    LOG.info("dry run finished: %s (%d steps)", summary["status"], len(summary["steps"]))
    return summary
