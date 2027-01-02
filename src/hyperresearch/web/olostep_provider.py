"""Olostep web provider: web search with page content plus page scrape behind one key.

Olostep (https://www.olostep.com) is a web data API for AI agents. Search can
scrape every result in the same request, so `search` returns page Markdown
without a call per hit. Scrape renders JavaScript and returns Markdown.

Configuration:
    export OLOSTEP_API_KEY="your-api-key"   # https://www.olostep.com/dashboard/api-keys

    # in .hyperresearch/config.toml
    [web]
    provider = "olostep"

No extra install: uses the httpx dependency the core already carries.
"""

from __future__ import annotations

import html
import os
import re
from datetime import UTC, datetime
from typing import Any

import httpx

from hyperresearch.core.config import FetchSettings
from hyperresearch.web.base import WebResult
from hyperresearch.web.pdf import PDF_FAILURE_KEY, failure_reason, fetch_pdf, is_pdf_url

_SEARCH_URL = "https://api.olostep.com/v1/searches"
_SCRAPE_URL = "https://api.olostep.com/v1/scrapes"
_TIMEOUT = 60.0
_MAX_LIMIT = 25
# Seconds the API may spend scraping the hits of one search. Pages that are not
# done by then come back without content, so this stays well under _TIMEOUT.
_SEARCH_SCRAPE_TIMEOUT = 25
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


class OlostepProvider:
    """Web provider backed by the Olostep API (https://docs.olostep.com).

    Supports both `search` (results with page content) and `fetch` (URL to Markdown).
    """

    name = "olostep"

    def __init__(
        self,
        api_key: str | None = None,
        fetch_content: bool = True,
        settings: FetchSettings | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        key = api_key or os.environ.get("OLOSTEP_API_KEY", "").strip()
        if not key:
            raise RuntimeError(
                "OLOSTEP_API_KEY is not set. Get a key at "
                "https://www.olostep.com/dashboard/api-keys and export it."
            )

        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {key}", "User-Agent": "hyperresearch"},
            timeout=_TIMEOUT,
            transport=transport,
        )
        self._fetch_content = fetch_content
        self._settings = settings or FetchSettings()

    def search(self, query: str, max_results: int = 5) -> list[WebResult]:
        """Search the web via Olostep and return ranked results with page content."""
        body: dict[str, Any] = {"query": query, "limit": max(1, min(max_results, _MAX_LIMIT))}
        if self._fetch_content:
            body["scrape_options"] = {
                "formats": ["markdown"],
                "timeout": _SEARCH_SCRAPE_TIMEOUT,
            }
        resp = self._client.post(_SEARCH_URL, json=body)
        resp.raise_for_status()
        links = (resp.json().get("result") or {}).get("links") or []
        return [r for r in (_to_web_result(link) for link in links[:max_results]) if r.url]

    def fetch(self, url: str) -> WebResult:
        """Scrape a single URL via Olostep and return it as Markdown.

        PDFs go through the shared PDF lane first, which keeps the original file
        and turns an arXiv abstract link into the paper.
        """
        pdf_failure: str | None = None
        if is_pdf_url(url):
            pdf = fetch_pdf(url, self._settings)
            if pdf is not None:
                return pdf
            pdf_failure = failure_reason(url)

        resp = self._client.post(
            _SCRAPE_URL, json={"url_to_scrape": url, "formats": ["markdown", "html"]}
        )
        resp.raise_for_status()
        page = resp.json().get("result") or {}

        status = (page.get("page_metadata") or {}).get("status_code")
        if isinstance(status, int) and status >= 400:
            raise RuntimeError(f"Olostep fetched {url} with HTTP status {status}")

        content = (page.get("markdown_content") or "").strip()
        if not content:
            raise RuntimeError(f"Olostep returned no content for {url}")

        # A PDF behind a URL that does not look like one (download?id=...).
        if content.startswith("%PDF-") and pdf_failure is None:
            pdf = fetch_pdf(url, self._settings)
            if pdf is not None:
                return pdf
            pdf_failure = failure_reason(url)

        raw_html = page.get("html_content") or None
        result = WebResult(
            url=url,
            title=_html_title(raw_html),
            content=content,
            raw_html=raw_html,
            fetched_at=datetime.now(UTC),
            metadata={"status_code": status} if status is not None else {},
        )
        if pdf_failure:
            result.metadata[PDF_FAILURE_KEY] = pdf_failure
        return result


def _html_title(raw_html: str | None) -> str:
    match = _TITLE_RE.search(raw_html or "")
    return " ".join(html.unescape(match.group(1)).split()) if match else ""


def _to_web_result(link: dict[str, Any]) -> WebResult:
    """Convert an Olostep search link into a hyperresearch WebResult.

    `description` holds excerpts of the page. It is the content when the page
    was not scraped, or came back as a bot wall or undecoded PDF bytes. With no
    description either, the content is left empty so the caller skips the result.
    """
    description = link.get("description") or ""
    metadata: dict[str, Any] = {}
    if link.get("published_at"):
        metadata["published_date"] = link["published_at"]

    result = WebResult(
        url=link.get("url") or "",
        title=link.get("title") or "",
        content=(link.get("markdown_content") or "").strip(),
        fetched_at=datetime.now(UTC),
        metadata=metadata,
    )
    if result.looks_like_junk() is not None:
        result.content = description
    return result
