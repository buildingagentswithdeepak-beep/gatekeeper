"""Live LinkedIn listing source (SPEC §4.2): saved session -> search -> cards -> RawJob.

Stops (never retries, never solves) on a login wall or checkpoint (SPEC §13). Pacing is
jittered (2-6 s) and capped at max_listings (default 25) per run.
Known limit: the description is the card's visible text. The full detail-pane description
needs a per-job click and is not captured yet, so scores are based on card content.
"""

from __future__ import annotations

import random
from pathlib import Path

from gatekeeper import log as gklog
from gatekeeper.extractor import JOB_ID_RE, dedupe, parse_card
from gatekeeper.models import RawJob
from gatekeeper.searcher import build_search_url

LOG = gklog.get("linkedin")
CARD_JS = (Path(__file__).parent / "card_extract.js").read_text(encoding="utf-8")
DETAIL_JS = (Path(__file__).parent / "detail_extract.js").read_text(encoding="utf-8")
DETAIL_CHAR_LIMIT = 3000  # SPEC §15: scorer reads the first ~3k chars
SCROLL_ROUNDS = 8
MAX_LISTINGS_DEFAULT = 25


class SessionChallenge(RuntimeError):
    """Login wall or checkpoint: the run must stop, not retry (SPEC §13)."""


def to_raw_job(card: dict, job, detail: str | None = None) -> RawJob:
    """Description = the 'About the job' body when read, else the card's visible text."""
    text = detail or card["text"]
    return RawJob(
        linkedin_job_id=job.linkedin_job_id,
        title=job.title,
        company=job.company,
        location=job.location,
        description=text[:DETAIL_CHAR_LIMIT],
        is_easy_apply="Easy Apply" in card["text"],
        external_url=None,
        posted_at=job.posted_text,
    )


def fetch_listings(state_path: str | Path, keywords: str, location: str | None = None,
                   *, max_listings: int = MAX_LISTINGS_DEFAULT,
                   rng: random.Random | None = None) -> list[RawJob]:
    from playwright.sync_api import sync_playwright

    rng = rng or random.Random()
    url = build_search_url(keywords, location)
    LOG.info("search: %s", url)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_context(storage_state=str(state_path)).new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(rng.uniform(2000, 6000))
            if any(s in page.url for s in ("/login", "checkpoint", "authwall")):
                raise SessionChallenge(f"session invalid or challenge at {page.url}")
            for i in range(SCROLL_ROUNDS):
                page.mouse.wheel(0, 2000)
                page.wait_for_timeout(rng.uniform(2000, 6000))
                LOG.debug("scroll %d/%d", i + 1, SCROLL_ROUNDS)
            cards = page.evaluate(CARD_JS)
            LOG.info("page rendered: %d card elements", len(cards))
            detail_by_id = {}
            for card in cards[: max_listings * 2]:
                m = JOB_ID_RE.search(card["ck"] or "")
                if not m or m.group(1) in detail_by_id:
                    continue
                LOG.info("detail %d: reading job %s", len(detail_by_id) + 1, m.group(1))
                detail_by_id[m.group(1)] = read_detail(page, card["ck"], rng)
        finally:
            browser.close()
    listed = []
    raw_by_id: dict[str, dict] = {}
    for card in cards:
        job = parse_card(card["ck"], card["lines"])
        if job:
            listed.append(job)
            raw_by_id.setdefault(job.linkedin_job_id, card)
    unique = dedupe(listed)[:max_listings]
    missing = sum(1 for j in unique if not detail_by_id.get(j.linkedin_job_id))
    LOG.info("listings: %d unique, %d without detail (card text used)", len(unique), missing)
    return [
        to_raw_job(raw_by_id[j.linkedin_job_id], j, detail_by_id.get(j.linkedin_job_id))
        for j in unique
    ]


def read_detail(page, componentkey: str, rng: random.Random) -> str | None:
    """Click one card, read the 'About the job' body. None on any failure (fall back to card)."""
    try:
        page.locator(f'[componentkey="{componentkey}"]').first.click(timeout=5000)
        page.wait_for_timeout(rng.uniform(2000, 6000))
        body = page.evaluate(DETAIL_JS)
        return body.strip()[:DETAIL_CHAR_LIMIT] if body else None
    except Exception as exc:  # noqa: BLE001 - one bad detail must not drop the listing
        LOG.warning("detail read failed for %s: %r (card text used)", componentkey[-12:], exc)
        return None
