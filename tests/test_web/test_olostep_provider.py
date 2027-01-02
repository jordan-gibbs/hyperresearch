"""Tests for the Olostep web provider: offline via the httpx transport seam."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from hyperresearch.web import olostep_provider
from hyperresearch.web.base import WebResult
from hyperresearch.web.olostep_provider import OlostepProvider
from hyperresearch.web.pdf import PDF_FAILURE_KEY

SEARCH_PATH = "/v1/searches"
SCRAPE_PATH = "/v1/scrapes"
PAGE = "# Full page\n\n" + "Body text. " * 40
EXCERPT = "Excerpts of the article body."
PDF_BYTES_AS_TEXT = "%PDF-1.5 %\ufffd 137 0 obj << /Filter /FlateDecode >> stream"


def _link(**overrides: Any) -> dict[str, Any]:
    link: dict[str, Any] = {
        "url": "https://example.com/article",
        "title": "Example Article",
        "description": EXCERPT,
        "published_at": "2026-12-18",
        "markdown_content": PAGE,
    }
    link.update(overrides)
    return link


def _scrape(
    markdown: str | None, status_code: int = 200, html: str | None = None
) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "object": "scrape",
            "result": {
                "markdown_content": markdown,
                "html_content": html,
                "page_metadata": {"status_code": status_code},
            },
        },
    )


def _provider(
    links: list[dict[str, Any]] | None = None,
    scrape: httpx.Response | None = None,
    seen: list[httpx.Request] | None = None,
    **kwargs: Any,
) -> OlostepProvider:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if request.url.path == SEARCH_PATH:
            return httpx.Response(200, json={"object": "search", "result": {"links": links}})
        if request.url.path == SCRAPE_PATH and scrape is not None:
            return scrape
        raise AssertionError(f"unexpected request: {request.url}")

    return OlostepProvider(api_key="olostep-test", transport=httpx.MockTransport(handler), **kwargs)


def _pdf_lane(
    monkeypatch: pytest.MonkeyPatch, result: WebResult | None, reason: str | None = None
) -> list[str]:
    """Stub the shared PDF lane and record the URLs it is asked for."""
    asked: list[str] = []

    def fake(url: str, settings: object = None) -> WebResult | None:
        asked.append(url)
        return result

    monkeypatch.setattr(olostep_provider, "fetch_pdf", fake)
    monkeypatch.setattr(olostep_provider, "failure_reason", lambda url: reason)
    return asked


def test_provider_registered_via_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OLOSTEP_API_KEY", "olostep-test")

    from hyperresearch.web.base import get_provider

    assert get_provider("olostep").name == "olostep"


def test_missing_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OLOSTEP_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="OLOSTEP_API_KEY"):
        OlostepProvider()


def test_search_returns_page_content_in_one_request() -> None:
    seen: list[httpx.Request] = []

    results = _provider([_link(), _link(url="")], seen=seen).search("q", max_results=3)

    assert len(results) == 1
    r = results[0]
    assert r.url == "https://example.com/article"
    assert r.title == "Example Article"
    assert r.content == PAGE.strip()
    assert r.metadata == {"published_date": "2026-12-18"}

    (request,) = seen
    assert request.headers["Authorization"] == "Bearer olostep-test"
    assert json.loads(request.content) == {
        "query": "q",
        "limit": 3,
        "scrape_options": {"formats": ["markdown"], "timeout": 25},
    }


@pytest.mark.parametrize(("asked", "sent"), [(50, 25), (0, 1)])
def test_search_clamps_limit_to_api_range(asked: int, sent: int) -> None:
    seen: list[httpx.Request] = []

    _provider([], seen=seen).search("q", max_results=asked)

    assert json.loads(seen[0].content)["limit"] == sent


@pytest.mark.parametrize(
    "markdown",
    [
        None,
        "Just a moment... Enable JavaScript and cookies to continue",
        PDF_BYTES_AS_TEXT,
    ],
    ids=["not-scraped", "bot-wall", "pdf-bytes"],
)
def test_search_falls_back_to_excerpts(markdown: str | None) -> None:
    results = _provider([_link(markdown_content=markdown)]).search("q")

    assert results[0].content == EXCERPT


@pytest.mark.parametrize(
    "markdown",
    ["Just a moment... Enable JavaScript and cookies to continue", PDF_BYTES_AS_TEXT],
    ids=["bot-wall", "pdf-bytes"],
)
def test_search_drops_junk_when_there_are_no_excerpts(markdown: str) -> None:
    results = _provider([_link(markdown_content=markdown, description="")]).search("q")

    assert results[0].content == ""


def test_search_without_fetch_content_does_not_ask_for_pages() -> None:
    seen: list[httpx.Request] = []
    link = _link()
    del link["markdown_content"]

    results = _provider([link], seen=seen, fetch_content=False).search("q")

    assert "scrape_options" not in json.loads(seen[0].content)
    assert results[0].content == EXCERPT


def test_search_with_no_links_returns_empty() -> None:
    assert _provider(None).search("q") == []


def test_fetch_returns_markdown_title_and_html() -> None:
    seen: list[httpx.Request] = []
    html = "<html><head><title>\n Cats &amp;\n Dogs </title></head><body>x</body></html>"

    r = _provider(scrape=_scrape(PAGE, html=html), seen=seen).fetch("https://example.com/p")

    assert r.url == "https://example.com/p"
    assert r.title == "Cats & Dogs"
    assert r.content == PAGE.strip()
    assert r.raw_html == html
    assert r.metadata == {"status_code": 200}
    assert json.loads(seen[0].content) == {
        "url_to_scrape": "https://example.com/p",
        "formats": ["markdown", "html"],
    }


def test_fetch_pdf_url_uses_the_shared_pdf_lane(monkeypatch: pytest.MonkeyPatch) -> None:
    paper = WebResult(url="https://example.com/a.pdf", title="Paper", content="Paper text")
    asked = _pdf_lane(monkeypatch, paper)
    seen: list[httpx.Request] = []

    assert _provider(seen=seen).fetch("https://example.com/a.pdf") is paper
    assert asked == ["https://example.com/a.pdf"]
    assert seen == []


def test_fetch_pdf_url_falls_back_to_scrape(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = _pdf_lane(monkeypatch, None, "HTTP 403")

    r = _provider(scrape=_scrape(PAGE)).fetch("https://example.com/a.pdf")

    assert r.content == PAGE.strip()
    assert r.metadata[PDF_FAILURE_KEY] == "HTTP 403"
    assert len(asked) == 1


def test_fetch_detects_pdf_behind_a_plain_url(monkeypatch: pytest.MonkeyPatch) -> None:
    paper = WebResult(url="https://example.com/download?id=1", title="Paper", content="Text")
    _pdf_lane(monkeypatch, paper)

    r = _provider(scrape=_scrape(PDF_BYTES_AS_TEXT)).fetch("https://example.com/download?id=1")

    assert r is paper


@pytest.mark.parametrize("markdown", [None, "  \n"])
def test_fetch_no_content_raises(markdown: str | None) -> None:
    with pytest.raises(RuntimeError, match="no content"):
        _provider(scrape=_scrape(markdown)).fetch("https://example.com/p")


def test_fetch_error_page_status_raises() -> None:
    with pytest.raises(RuntimeError, match="403"):
        _provider(scrape=_scrape("# Forbidden", status_code=403)).fetch("https://example.com/p")


def test_fetch_api_error_raises() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        _provider(scrape=httpx.Response(401, json={"title": "Invalid or missing API key"})).fetch(
            "https://example.com/p"
        )
