"""Tests for the SearchApi web provider: offline via the httpx transport seam."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from hyperresearch.web.base import WebResult
from hyperresearch.web.searchapi_provider import SearchApiProvider

SEARCH_PATH = "/api/v1/search"


def _search_item(**overrides: Any) -> dict[str, Any]:
    item: dict[str, Any] = {
        "position": 1,
        "title": "Example Article",
        "link": "https://example.com/article",
        "source": "Example",
        "domain": "example.com",
        "displayed_link": "https://example.com > article",
        "snippet": "Snippet of the article body.",
        "snippet_highlighted_words": ["article"],
        "date": "May 15, 2025",
    }
    item.update(overrides)
    return item


def _transport(
    body: dict[str, Any],
    seen: list[httpx.Request],
    status: int = 200,
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == SEARCH_PATH:
            return httpx.Response(status, json=body)
        raise AssertionError(f"unexpected request: {request.url}")

    return httpx.MockTransport(handler)


class _FakeFetcher:
    """Stands in for the builtin fetcher: returns a canned page or raises."""

    name = "fake"

    def __init__(
        self,
        content: str | None = None,
        error: Exception | None = None,
        final_url: str | None = None,
    ):
        self._content = content
        self._error = error
        self._final_url = final_url
        self.urls: list[str] = []

    def fetch(self, url: str) -> WebResult:
        self.urls.append(url)
        if self._error is not None:
            raise self._error
        return WebResult(
            url=self._final_url or url,
            title="Fetched",
            content=self._content or "",
            fetched_at=datetime.now(UTC),
        )

    def search(self, query: str, max_results: int = 5) -> list[WebResult]:
        raise NotImplementedError


def test_provider_registered_via_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEARCHAPI_API_KEY", "searchapi-test")

    from hyperresearch.web.base import get_provider

    prov = get_provider("searchapi")
    assert prov.name == "searchapi"


def test_missing_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SEARCHAPI_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="SEARCHAPI_API_KEY"):
        SearchApiProvider()


def test_search_maps_results_and_fetches_content() -> None:
    seen: list[httpx.Request] = []
    page = "# Full page\n\n" + "Body text. " * 40
    fetcher = _FakeFetcher(content=page)
    transport = _transport({"organic_results": [_search_item()]}, seen)

    results = SearchApiProvider(
        api_key="searchapi-test", transport=transport, fetcher=fetcher
    ).search("q", max_results=3)

    assert len(results) == 1
    r = results[0]
    assert r.url == "https://example.com/article"
    assert r.title == "Example Article"
    assert r.content == page.strip()
    assert r.metadata == {"position": 1, "date": "May 15, 2025", "source": "Example"}
    assert fetcher.urls == ["https://example.com/article"]

    (search,) = seen
    assert search.method == "GET"
    assert search.headers["Authorization"] == "Bearer searchapi-test"
    assert search.headers["User-Agent"] == "hyperresearch"
    assert search.url.params["engine"] == "google"
    assert search.url.params["q"] == "q"
    assert search.url.params["num"] == "3"


def test_search_clamps_num_to_google_page_size_and_cuts_locally() -> None:
    seen: list[httpx.Request] = []
    items = [_search_item(position=i, link=f"https://example.com/{i}") for i in range(1, 13)]
    transport = _transport({"organic_results": items}, seen)

    results = SearchApiProvider(
        api_key="searchapi-test", fetch_content=False, transport=transport
    ).search("q", max_results=11)

    assert seen[0].url.params["num"] == "10"
    assert len(results) == 11

    results = SearchApiProvider(
        api_key="searchapi-test", fetch_content=False, transport=transport
    ).search("q", max_results=0)

    assert seen[1].url.params["num"] == "1"
    assert results == []


def test_search_falls_back_to_snippet_when_fetch_fails() -> None:
    fetcher = _FakeFetcher(error=RuntimeError("HTTP 500 fetching https://example.com/article"))
    transport = _transport({"organic_results": [_search_item()]}, [])

    results = SearchApiProvider(
        api_key="searchapi-test", transport=transport, fetcher=fetcher
    ).search("q")

    assert results[0].content == "Snippet of the article body."


def test_search_falls_back_to_snippet_when_fetch_is_a_bot_wall() -> None:
    fetcher = _FakeFetcher(content="Just a moment... Enable JavaScript and cookies to continue")
    transport = _transport({"organic_results": [_search_item()]}, [])

    results = SearchApiProvider(
        api_key="searchapi-test", transport=transport, fetcher=fetcher
    ).search("q")

    assert results[0].content == "Snippet of the article body."


def test_search_falls_back_to_snippet_when_fetch_is_empty() -> None:
    fetcher = _FakeFetcher(content="  \n")
    transport = _transport({"organic_results": [_search_item()]}, [])

    results = SearchApiProvider(
        api_key="searchapi-test", transport=transport, fetcher=fetcher
    ).search("q")

    assert results[0].content == "Snippet of the article body."


def test_search_clips_fetched_content_to_max_characters() -> None:
    page = "Body text. " * 40
    fetcher = _FakeFetcher(content=page)
    transport = _transport({"organic_results": [_search_item()]}, [])

    results = SearchApiProvider(
        api_key="searchapi-test", max_characters=20, transport=transport, fetcher=fetcher
    ).search("q")

    assert results[0].content == page.strip()[:20]


def test_search_without_fetch_content_makes_one_request() -> None:
    seen: list[httpx.Request] = []
    fetcher = _FakeFetcher(content="should not be used")
    items = [_search_item(), _search_item(position=2, link="")]
    transport = _transport({"organic_results": items}, seen)

    results = SearchApiProvider(
        api_key="searchapi-test", fetch_content=False, transport=transport, fetcher=fetcher
    ).search("q")

    assert [r.content for r in results] == ["Snippet of the article body."]
    assert len(seen) == 1
    assert fetcher.urls == []


def test_search_follows_google_redirect_links_to_the_fetched_page() -> None:
    goto = "https://www.google.com/goto?url=CAESgwEBxCJF18uj"
    final = "https://example.com/the-article"
    fetcher = _FakeFetcher(content="Body text. " * 40, final_url=final)
    transport = _transport({"organic_results": [_search_item(link=goto, link_token="t")]}, [])

    results = SearchApiProvider(
        api_key="searchapi-test", transport=transport, fetcher=fetcher
    ).search("q")

    assert fetcher.urls == [goto]
    assert results[0].url == final
    assert results[0].content == ("Body text. " * 40).strip()


def test_search_keeps_google_redirect_links_when_the_fetch_fails() -> None:
    goto = "https://www.google.com/goto?url=CAESgwEBxCJF18uj"
    fetcher = _FakeFetcher(error=RuntimeError("refused"))
    transport = _transport({"organic_results": [_search_item(link=goto, link_token="t")]}, [])

    results = SearchApiProvider(
        api_key="searchapi-test", transport=transport, fetcher=fetcher
    ).search("q")

    assert results[0].url == goto
    assert results[0].content == "Snippet of the article body."


def test_search_no_results_is_a_200_with_error_text() -> None:
    body = {"error": "Google didn't return any results.", "search_metadata": {"status": "Success"}}
    transport = _transport(body, [])

    results = SearchApiProvider(api_key="searchapi-test", transport=transport).search("q")

    assert results == []


def test_search_error_status_raises_with_api_message() -> None:
    transport = _transport({"error": "Invalid API key."}, [], status=401)

    with pytest.raises(RuntimeError, match=r"HTTP 401: Invalid API key\."):
        SearchApiProvider(api_key="searchapi-test", transport=transport).search("q")


def test_search_omits_missing_metadata() -> None:
    item = _search_item()
    del item["date"]
    del item["source"]
    transport = _transport({"organic_results": [item]}, [])

    results = SearchApiProvider(
        api_key="searchapi-test", fetch_content=False, transport=transport
    ).search("q")

    assert results[0].metadata == {"position": 1}


def test_fetch_delegates_to_the_builtin_fetcher() -> None:
    fetcher = _FakeFetcher(content="page body")
    transport = _transport({}, [])

    r = SearchApiProvider(api_key="searchapi-test", transport=transport, fetcher=fetcher).fetch(
        "https://example.com/p"
    )

    assert r.content == "page body"
    assert fetcher.urls == ["https://example.com/p"]
