"""Easy Apply CAPTURE (SPEC §4.5, capture stage only). Never submits.

Opens one Easy Apply modal from the saved session, saves each step's HTML and screenshot,
and stops at the step that offers Submit. It never clicks a button classified as submit.
The ledger is not touched. Output is for selector work and manual review.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from gatekeeper import log as gklog
from gatekeeper.linkedin_source import SessionChallenge
from gatekeeper.searcher import build_search_url

LOG = gklog.get("capture")
CARD_SELECTOR = '[componentkey^="job-card-component-ref-"]'
SUBMIT_RE = re.compile(r"submit", re.IGNORECASE)
ADVANCE_RE = re.compile(r"^(next|review|continue)$", re.IGNORECASE)
EASY_APPLY_RE = re.compile(r"^easy apply", re.IGNORECASE)
MAX_CARDS = 10
MAX_STEPS = 8


def classify_step(button_texts: list[str]) -> str:
    """'submit' wins over everything: a step offering Submit is never advanced past."""
    texts = [t.strip() for t in button_texts if t and t.strip()]
    if any(SUBMIT_RE.search(t) for t in texts):
        return "submit"
    if any(ADVANCE_RE.match(t) for t in texts):
        return "advance"
    return "unknown"


def _advance_button(texts: list[str]) -> str | None:
    return next((t for t in texts if ADVANCE_RE.match(t.strip())), None)


def capture(state_path: str | Path, keywords: str, out_dir: str | Path,
            location: str | None = None) -> dict:
    from playwright.sync_api import sync_playwright

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary = {"status": "not_started", "steps": [], "url": None}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_context(storage_state=str(state_path)).new_page()
            page.goto(build_search_url(keywords, location), wait_until="domcontentloaded",
                      timeout=30000)
            page.wait_for_timeout(4000)
            if any(s in page.url for s in ("/login", "checkpoint", "authwall")):
                raise SessionChallenge(f"session invalid or challenge at {page.url}")
            if not _open_easy_apply(page, summary):
                return _finish(summary, out)
            _walk_modal(page, out, summary)
        finally:
            browser.close()
    return _finish(summary, out)


def _open_easy_apply(page, summary: dict) -> bool:
    """Click cards until one shows an Easy Apply button; click that button to open the modal."""
    cards = page.locator(CARD_SELECTOR)
    for i in range(min(cards.count(), MAX_CARDS)):
        cards.nth(i).click()
        page.wait_for_timeout(3000)
        button = page.get_by_role("button", name=EASY_APPLY_RE)
        if button.count() == 0:
            LOG.info("card %d: no Easy Apply, next", i + 1)
            continue
        summary["url"] = page.url.split("?")[0]
        LOG.info("card %d: Easy Apply found, opening modal", i + 1)
        button.first.click()
        page.wait_for_timeout(3000)
        return True
    summary["status"] = "no_easy_apply_found"
    LOG.warning("no Easy Apply in first %d cards", MAX_CARDS)
    return False


def _walk_modal(page, out: Path, summary: dict) -> None:
    dialog = page.locator('[role="dialog"]').last
    for n in range(1, MAX_STEPS + 1):
        texts = dialog.get_by_role("button").all_inner_texts()
        step = {"n": n, "buttons": [t.strip() for t in texts if t.strip()]}
        (out / f"step_{n}.html").write_text(dialog.inner_html(), encoding="utf-8")
        dialog.screenshot(path=str(out / f"step_{n}.png"))
        kind = classify_step(texts)
        step["decision"] = kind
        summary["steps"].append(step)
        LOG.info("step %d: buttons=%s -> %s", n, step["buttons"], kind)
        if kind == "submit":
            summary["status"] = "stopped_before_submit"
            return
        if kind != "advance":
            summary["status"] = "unknown_step"
            return
        label = _advance_button(texts)
        dialog.get_by_role("button", name=label, exact=True).first.click()
        page.wait_for_timeout(2500)
    summary["status"] = "max_steps_reached"


def _finish(summary: dict, out: Path) -> dict:
    (out / "index.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    LOG.info("capture finished: %s (%d steps) -> %s", summary["status"], len(summary["steps"]), out)
    return summary
