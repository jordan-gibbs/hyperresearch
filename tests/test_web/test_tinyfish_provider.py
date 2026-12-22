"""Tests for the TinyFish web provider: offline via the httpx transport seam."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from hyperresearch.web.tinyfish_provider import TinyFishProvider

SEARCH_HOST = "api.search.tinyfish.ai"
FETCH_HOST = "api.fetch.tinyfish.ai"
LONG_TEXT = "# Example Article\n\n" + "Full page text about the topic. " * 20


def _row(position: int, url: Any, **overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "position": position,
        "site_name": "Example",
        "title": f"Result {position}",
        "url": url,
        "snippet": f"Snippet {position}.",
    }
    row.update(overrides)
    return row


SEARCH_ROWS: list[Any] = [
    _row(1, "https://example.com/a", date="2026-12-01"),
    _row(2, "javascript:alert(1)"),
    "not a row",
    _row(3, "https://example.com/b", title=5, snippet=None, site_name=None),
    _row(4, "https://example.com/a"),
    _row(5, "https://example.com/c"),
]


def _transport(
    seen: list[httpx.Request],
    rows: list[Any] | None = None,
    fetch: dict[str, Any] | None = None,
    fetch_status: int = 200,
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == SEARCH_HOST:
            return httpx.Response(200, json={"query": "q", "results": rows or [], "page": 0})
        if request.url.host == FETCH_HOST:
            return httpx.Response(fetch_status, json=fetch or {"results": [], "errors": []})
        raise AssertionError(f"unexpected request: {request.url}")

    return httpx.MockTransport(handler)


def test_provider_registered_via_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TINYFISH_API_KEY", "tf-test")

    from hyperresearch.web.base import get_provider

    prov = get_provider("tinyfish")
    assert prov.name == "tinyfish"


def test_missing_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TINYFISH_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="TINYFISH_API_KEY"):
        TinyFishProvider()


def test_search_maps_results_and_reads_pages_in_one_call() -> None:
    seen: list[httpx.Request] = []
    fetch = {
        "results": [
            {
                "url": "https://example.com/a",
                "final_url": "https://example.com/a",
                "title": "A",
                "text": LONG_TEXT,
            },
        ],
        "errors": [{"url": "https://example.com/b", "error": "timeout"}],
    }
    prov = TinyFishProvider(api_key="tf-test", transport=_transport(seen, SEARCH_ROWS, fetch))

    results = prov.search("q" * 2500, max_results=3)

    assert [r.url for r in results] == [
        "https://example.com/a",
        "https://example.com/b",
        "https://example.com/c",
    ]
    assert results[0].title == "Result 1"
    assert results[0].content == LONG_TEXT.strip()
    assert results[0].metadata == {"published_date": "2026-12-01", "site_name": "Example"}
    assert (results[1].title, results[1].content, results[1].metadata) == ("", "", {})
    assert results[2].content == "Snippet 5."

    search_req, fetch_req = seen
    assert search_req.url.params["query"] == "q" * 2000
    assert search_req.headers["X-API-Key"] == "tf-test"
    assert search_req.headers["X-TF-Client-Name"] == "hyperresearch"
    assert json.loads(fetch_req.content) == {
        "urls": ["https://example.com/a", "https://example.com/b", "https://example.com/c"],
        "format": "markdown",
        "per_url_timeout_ms": 45000,
    }
    assert fetch_req.headers["X-API-Key"] == "tf-test"


def test_search_falls_back_to_snippet_when_fetch_fails() -> None:
    seen: list[httpx.Request] = []
    prov = TinyFishProvider(api_key="k", transport=_transport(seen, SEARCH_ROWS, fetch_status=500))

    results = prov.search("q", max_results=1)

    assert results[0].content == "Snippet 1."


def test_search_falls_back_to_snippet_when_page_is_a_bot_wall() -> None:
    seen: list[httpx.Request] = []
    fetch = {
        "results": [
            {
                "url": "https://example.com/a",
                "title": "Just a moment...",
                "text": "Checking your browser before accessing. " * 10,
            }
        ]
    }
    prov = TinyFishProvider(api_key="k", transport=_transport(seen, SEARCH_ROWS, fetch))

    assert prov.search("q", max_results=1)[0].content == "Snippet 1."


def test_search_without_fetch_content_makes_one_request() -> None:
    seen: list[httpx.Request] = []
    prov = TinyFishProvider(
        api_key="k", fetch_content=False, transport=_transport(seen, SEARCH_ROWS)
    )

    results = prov.search("q", max_results=10)

    assert len(seen) == 1
    assert len(results) == 3


def test_search_with_no_results_list_returns_nothing() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"detail": "not a search body"})

    prov = TinyFishProvider(api_key="k", transport=httpx.MockTransport(handler))

    assert prov.search("q") == []
    assert len(seen) == 1


def test_search_raises_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid key"})

    prov = TinyFishProvider(api_key="k", transport=httpx.MockTransport(handler))

    with pytest.raises(httpx.HTTPStatusError):
        prov.search("q")


def test_search_does_not_follow_redirects() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(302, headers={"location": "https://elsewhere.example/"})

    prov = TinyFishProvider(api_key="k", transport=httpx.MockTransport(handler))

    with pytest.raises(httpx.HTTPStatusError):
        prov.search("q")
    assert [r.url.host for r in seen] == [SEARCH_HOST]


def test_fetch_returns_markdown_clipped_and_final_url() -> None:
    seen: list[httpx.Request] = []
    fetch = {
        "results": [
            {
                "url": "https://example.com/p",
                "final_url": "https://example.com/p/",
                "title": "Page",
                "text": "  " + LONG_TEXT + "  ",
            }
        ]
    }
    prov = TinyFishProvider(api_key="k", max_characters=20, transport=_transport(seen, fetch=fetch))

    result = prov.fetch("https://example.com/p")

    assert result.url == "https://example.com/p/"
    assert result.title == "Page"
    assert result.content == LONG_TEXT.strip()[:20]


def test_fetch_reports_the_fetch_error() -> None:
    seen: list[httpx.Request] = []
    fetch = {"results": [], "errors": [{"url": "https://example.com/p", "error": "Page timed out"}]}
    prov = TinyFishProvider(api_key="k", transport=_transport(seen, fetch=fetch))

    with pytest.raises(RuntimeError, match="Page timed out"):
        prov.fetch("https://example.com/p")


def test_fetch_without_text_raises() -> None:
    seen: list[httpx.Request] = []
    fetch = {"results": [{"url": "https://example.com/p", "title": "Empty", "text": "   "}]}
    prov = TinyFishProvider(api_key="k", transport=_transport(seen, fetch=fetch))

    with pytest.raises(RuntimeError, match="no content"):
        prov.fetch("https://example.com/p")


def test_search_matches_pages_by_final_url_and_batches_by_ten() -> None:
    seen: list[httpx.Request] = []
    rows = [_row(i, f"https://example.com/{i}") for i in range(1, 13)]

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == SEARCH_HOST:
            return httpx.Response(200, json={"results": rows})
        urls = json.loads(request.content)["urls"]
        # The service echoes a normalised url; final_url still names the page asked for.
        results = [{"url": u + "/", "final_url": u, "title": "T", "text": LONG_TEXT} for u in urls]
        return httpx.Response(200, json={"results": results, "errors": []})

    prov = TinyFishProvider(api_key="k", transport=httpx.MockTransport(handler))

    results = prov.search("q", max_results=12)

    assert len(results) == 12
    assert all(r.content == LONG_TEXT.strip() for r in results)
    assert [len(json.loads(r.content)["urls"]) for r in seen[1:]] == [10, 2]


def test_search_with_negative_max_results_returns_nothing() -> None:
    seen: list[httpx.Request] = []
    prov = TinyFishProvider(api_key="k", transport=_transport(seen, SEARCH_ROWS))

    assert prov.search("q", max_results=-1) == []
    assert len(seen) == 1


def test_search_with_non_json_body_raises_runtime_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>proxy page</html>")

    prov = TinyFishProvider(api_key="k", transport=httpx.MockTransport(handler))

    with pytest.raises(RuntimeError, match="not JSON"):
        prov.search("q")


def test_fetch_takes_the_lone_result_when_its_url_was_normalised() -> None:
    seen: list[httpx.Request] = []
    fetch = {"results": [{"url": "https://Example.com/p", "title": "P", "text": LONG_TEXT}]}
    prov = TinyFishProvider(api_key="k", transport=_transport(seen, fetch=fetch))

    result = prov.fetch("https://example.com/p")

    assert result.url == "https://example.com/p"
    assert result.content == LONG_TEXT.strip()


@pytest.mark.parametrize("key", ["tf-SECRET\rKEY", "tf-SECRET\nKEY", "tf-SECRÉTKEY", 12345])
def test_malformed_key_is_rejected_without_echoing_it(key: Any) -> None:
    with pytest.raises(RuntimeError, match="malformed") as excinfo:
        TinyFishProvider(api_key=key)
    assert "SECRET" not in str(excinfo.value) and "12345" not in str(excinfo.value)


def test_key_from_env_is_stripped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TINYFISH_API_KEY", " tf-test\n")
    seen: list[httpx.Request] = []
    TinyFishProvider(fetch_content=False, transport=_transport(seen, SEARCH_ROWS)).search("q")
    assert seen[0].headers["X-API-Key"] == "tf-test"


@pytest.mark.parametrize("status", [401, 402, 403])
def test_search_raises_when_page_reads_are_refused_for_key_or_credit(status: int) -> None:
    seen: list[httpx.Request] = []
    prov = TinyFishProvider(
        api_key="k", transport=_transport(seen, SEARCH_ROWS, fetch_status=status)
    )
    with pytest.raises(httpx.HTTPStatusError):
        prov.search("q")
