"""TinyFish web provider: TinySearch results and TinyFetch page reads.

TinySearch (https://docs.tinyfish.ai/tinysearch) returns one page of ranked
results per call, with title, URL, snippet and, when known, a date. No location
or language is sent, so results use TinyFish's US/English default. TinyFetch
reads up to ten URLs per call as Markdown. `search` reads the results of one
TinySearch call and, by default, their pages in one TinyFetch call, falling
back to the snippet for a page that cannot be read.

Configuration:
    export TINYFISH_API_KEY="your-api-key"   # https://agent.tinyfish.ai/api-keys

    # in .hyperresearch/config.toml
    [web]
    provider = "tinyfish"

No extra install: uses the httpx dependency the core already carries.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any

import httpx

from hyperresearch.web.base import WebResult

_SEARCH_URL = "https://api.search.tinyfish.ai"
_FETCH_URL = "https://api.fetch.tinyfish.ai"
_TIMEOUT = 60.0
_MAX_QUERY_CHARS = 2000  # TinySearch rejects longer queries
_FETCH_BATCH = 10  # TinyFetch reads at most 10 URLs per call
# Below _TIMEOUT, so a slow page fails alone instead of timing out the batch.
_PER_URL_TIMEOUT_MS = 45000


class TinyFishProvider:
    """Web provider backed by TinySearch and TinyFetch.

    Supports both `search` (ranked results) and `fetch` (URL to Markdown).
    """

    name = "tinyfish"

    def __init__(
        self,
        api_key: str | None = None,
        fetch_content: bool = True,
        max_characters: int = 20000,
        transport: httpx.BaseTransport | None = None,
    ):
        key = api_key or os.environ.get("TINYFISH_API_KEY", "")
        key = key.strip() if isinstance(key, str) else key
        if not key:
            raise RuntimeError(
                "TINYFISH_API_KEY is not set. Get a key at "
                "https://agent.tinyfish.ai/api-keys and export it."
            )
        # httpx echoes a malformed header value, key included, in its error.
        if not isinstance(key, str) or not all("!" <= c <= "~" for c in key):
            raise RuntimeError(
                "TINYFISH_API_KEY is malformed (expected printable ASCII, no spaces)."
            )

        # httpx does not follow redirects, so the key never reaches another host.
        self._client = httpx.Client(
            headers={
                "X-API-Key": key,
                "User-Agent": "hyperresearch",
                "X-TF-Client-Name": "hyperresearch",
            },
            timeout=_TIMEOUT,
            transport=transport,
        )
        self._fetch_content = fetch_content
        self._max_characters = max_characters

    def search(self, query: str, max_results: int = 5) -> list[WebResult]:
        """Search the web via TinySearch and return ranked results with content."""
        resp = self._client.get(_SEARCH_URL, params={"query": query[:_MAX_QUERY_CHARS]})
        resp.raise_for_status()
        try:
            payload = resp.json()
        except ValueError as exc:
            raise RuntimeError("TinyFish returned a search response that is not JSON") from exc
        items = payload.get("results") if isinstance(payload, dict) else None

        results = _results_from_search(items if isinstance(items, list) else [])
        results = results[: max(max_results, 0)]
        if self._fetch_content and results:
            pages = self._read([r.url for r in results])
            for result in results:
                item = pages.get(result.url)
                if item is None:
                    continue
                fetched = _page_to_web_result(item, result.url, self._max_characters)
                if fetched is not None and fetched.looks_like_junk() is None:
                    result.content = fetched.content
        return results

    def fetch(self, url: str) -> WebResult:
        """Fetch a single URL via TinyFetch and return it as Markdown."""
        resp = self._client.post(_FETCH_URL, json=_fetch_body([url]))
        resp.raise_for_status()
        payload = resp.json()
        item = _pages_by_url(payload, [url]).get(url)
        if item is None:
            # One URL sent: a lone result is that page, even if its URL was normalised.
            items = payload.get("results") if isinstance(payload, dict) else None
            if isinstance(items, list) and len(items) == 1 and isinstance(items[0], dict):
                item = items[0]
        if item is None:
            raise RuntimeError(f"TinyFish could not fetch {url}: {_error_for(payload, url)}")
        result = _page_to_web_result(item, url, self._max_characters)
        if result is None:
            raise RuntimeError(f"TinyFish returned no content for {url}")
        return result

    def _read(self, urls: list[str]) -> dict[str, dict[str, Any]]:
        """Read pages through TinyFetch; map each requested URL to its result."""
        pages: dict[str, dict[str, Any]] = {}
        for start in range(0, len(urls), _FETCH_BATCH):
            batch = urls[start : start + _FETCH_BATCH]
            try:
                resp = self._client.post(_FETCH_URL, json=_fetch_body(batch))
                resp.raise_for_status()
                payload = resp.json()
            except httpx.HTTPStatusError as exc:
                # A bad key or an empty wallet must not pass as "snippets only".
                if exc.response.status_code in (401, 402):
                    raise
                continue
            except (httpx.HTTPError, ValueError):
                continue
            pages.update(_pages_by_url(payload, batch))
        return pages


def _fetch_body(urls: list[str]) -> dict[str, Any]:
    return {"urls": urls, "format": "markdown", "per_url_timeout_ms": _PER_URL_TIMEOUT_MS}


def _is_http_url(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _results_from_search(items: list[Any]) -> list[WebResult]:
    """Turn TinySearch results into WebResults, skipping rows without a web URL."""
    results: list[WebResult] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict) or not _is_http_url(item.get("url")):
            continue
        url = item["url"]
        if url in seen:
            continue
        seen.add(url)
        metadata: dict[str, Any] = {}
        if _text(item.get("date")):
            metadata["published_date"] = item["date"]
        if _text(item.get("site_name")):
            metadata["site_name"] = item["site_name"]
        results.append(
            WebResult(
                url=url,
                title=_text(item.get("title")),
                content=_text(item.get("snippet")),
                fetched_at=datetime.now(UTC),
                metadata=metadata,
            )
        )
    return results


def _pages_by_url(payload: Any, requested: list[str]) -> dict[str, dict[str, Any]]:
    """Match TinyFetch results to the URLs sent: every `url` match first, then `final_url`."""
    items = payload.get("results") if isinstance(payload, dict) else None
    dicts = [item for item in (items if isinstance(items, list) else []) if isinstance(item, dict)]
    pages: dict[str, dict[str, Any]] = {}
    wanted = set(requested)
    used: set[int] = set()
    for key in ("url", "final_url"):
        for index, item in enumerate(dicts):
            url = item.get(key)
            if index in used or not isinstance(url, str) or url not in wanted or url in pages:
                continue
            pages[url] = item
            used.add(index)
    return pages


def _error_for(payload: Any, url: str) -> str:
    errors = payload.get("errors") if isinstance(payload, dict) else None
    for error in errors if isinstance(errors, list) else []:
        if isinstance(error, dict) and error.get("url") == url and _text(error.get("error")):
            return str(error["error"])
    return "no result returned"


def _page_to_web_result(
    item: dict[str, Any], requested_url: str, max_characters: int
) -> WebResult | None:
    """Convert a TinyFetch result into a WebResult, or None when the page gave no text."""
    text = _text(item.get("text")).strip()
    if not text:
        return None
    final_url = _text(item.get("final_url"))
    return WebResult(
        url=final_url if _is_http_url(final_url) else requested_url,
        title=_text(item.get("title")),
        content=text[:max_characters],
        fetched_at=datetime.now(UTC),
    )
