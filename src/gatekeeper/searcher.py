"""LinkedIn Searcher (SPEC §4.2). Pure URL construction + login gate + page extraction seam.

Nothing here types credentials. `login` opens a headful browser for the owner to sign in
manually, then saves cookies. Selectors live only in selectors.py with a version tag,
because they are unverified until a live capture (SPEC §4.2, Appendix A).
"""

from __future__ import annotations

from urllib.parse import urlencode

SEARCH_BASE = "https://www.linkedin.com/jobs/search/"

# Observed filter conventions (SPEC §4.2, Appendix A: NOT a contracted API).
CONTRACT = "C"
POSTED_LAST_24H = "r86400"
REMOTE = "2"


def build_search_url(keywords: str, location: str | None = None, *, remote: bool = True,
                     contract_only: bool = False) -> str:
    """Posted-in-24h search URL. Contract filter is opt-in: full-time is searched by default.

    Keyword/location are URL-encoded, never concatenated.
    """
    if not keywords.strip():
        raise ValueError("keywords must be non-empty")
    params = {"keywords": keywords.strip(), "f_TPR": POSTED_LAST_24H}
    if contract_only:
        params["f_JT"] = CONTRACT
    if remote:
        params["f_WT"] = REMOTE
    if location:
        params["location"] = location.strip()
    return f"{SEARCH_BASE}?{urlencode(params)}"


def require_tos_acknowledgement(flag: bool) -> None:
    """SPEC §11: login refuses to run without explicit acknowledgement of LinkedIn ToS risk."""
    if not flag:
        raise PermissionError(
            "gatekeeper login requires --i-understand-tos-risk (LinkedIn's User Agreement "
            "prohibits automated access; the residual risk is yours to accept)"
        )
