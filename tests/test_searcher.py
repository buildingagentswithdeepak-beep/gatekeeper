"""Searcher tests (offline). No LinkedIn traffic. Covers URL construction and the ToS gate."""

from urllib.parse import parse_qs, urlparse

import pytest

from gatekeeper.searcher import (
    CONTRACT,
    POSTED_LAST_24H,
    REMOTE,
    build_search_url,
    require_tos_acknowledgement,
)


def _params(url: str) -> dict[str, list[str]]:
    return parse_qs(urlparse(url).query)


def test_default_search_includes_full_time_and_no_contract_filter():
    p = _params(build_search_url("AI Engineer"))
    assert "f_JT" not in p
    assert p["f_TPR"] == [POSTED_LAST_24H] and p["f_WT"] == [REMOTE]


def test_contract_only_filter_is_opt_in():
    p = _params(build_search_url("AI Engineer", contract_only=True))
    assert p["f_JT"] == [CONTRACT]


def test_keywords_and_location_are_url_encoded_not_concatenated():
    url = build_search_url("AI Architect & LangGraph", "New York, NY")
    assert "&LangGraph" not in url.split("?", 1)[1].replace("%26", "")
    p = _params(url)
    assert p["keywords"] == ["AI Architect & LangGraph"]
    assert p["location"] == ["New York, NY"]


def test_remote_filter_can_be_disabled():
    assert "f_WT" not in _params(build_search_url("AI Engineer", remote=False))


@pytest.mark.parametrize("bad", ["", "   "])
def test_empty_keywords_rejected(bad):
    with pytest.raises(ValueError):
        build_search_url(bad)


def test_login_refused_without_tos_acknowledgement():
    with pytest.raises(PermissionError, match="i-understand-tos-risk"):
        require_tos_acknowledgement(False)


def test_login_allowed_with_acknowledgement():
    require_tos_acknowledgement(True)
