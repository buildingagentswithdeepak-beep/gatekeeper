"""Live Easy Apply dry run (SPEC §4.5 stage 2). Opens one job, fills from the answer bank, stops
before Submit. Never writes to the ledger and never clicks Submit."""

from __future__ import annotations

import re
from pathlib import Path

from gatekeeper.apply_dryrun import run_dry
from gatekeeper.linkedin_source import SessionChallenge
from gatekeeper.searcher import build_search_url

CARD = '[componentkey^="job-card-component-ref-"]'
EASY_APPLY = re.compile(r"^easy apply", re.IGNORECASE)
MAX_CARDS = 10


CDP_URL = "http://127.0.0.1:9222"


def dryrun(state_path: str | Path, keywords: str, answer_for, out_dir: str | Path,
           *, headless: bool = False, asker=None, attach: bool = False) -> dict:
    """Headful by default. attach=True connects to a Chrome you started with
    --remote-debugging-port=9222 and drives that window; it is left open afterwards.
    The Submit guard is unaffected by either mode."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        if attach:
            browser = p.chromium.connect_over_cdp(CDP_URL)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
        else:
            browser = p.chromium.launch(headless=headless)
            context = browser.new_context(storage_state=str(state_path))
        try:
            page = context.new_page()
            page.goto(build_search_url(keywords), wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4000)
            if any(s in page.url for s in ("/login", "checkpoint", "authwall")):
                raise SessionChallenge(f"session invalid or challenge at {page.url}")
            if not _open_easy_apply(page):
                return {"status": "no_easy_apply_found", "steps": []}
            return run_dry(page, answer_for, out_dir, asker=asker)
        finally:
            if not attach:
                browser.close()  # never close the owner's own Chrome window


def _open_easy_apply(page) -> bool:
    cards = page.locator(CARD)
    for i in range(min(cards.count(), MAX_CARDS)):
        cards.nth(i).click()
        page.wait_for_timeout(3000)
        button = page.get_by_role("button", name=EASY_APPLY)
        if button.count():
            button.first.click()
            page.wait_for_timeout(3000)
            return True
    return False
