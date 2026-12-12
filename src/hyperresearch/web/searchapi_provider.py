"""SearchApi web provider: Google search results as JSON, pages read directly.

SearchApi (https://www.searchapi.io) returns Google organic results as
structured JSON behind one key (the same key also covers Google News, Scholar,
Images, Bing, YouTube and 100+ other engines; this provider uses the Google
engine). It has no page-fetch endpoint, so `search` reads each result's page
through the builtin HTTP fetcher and falls back to the SERP snippet when a page
cannot be fetched or comes back as a bot wall. `fetch` is the builtin fetch.

Configuration:
    export SEARCHAPI_API_KEY="your-api-key"   # https://www.searchapi.io

    # in .hyperresearch/config.toml
    [web]
    provider = "searchapi"

No extra install: uses the httpx dependency the core already carries.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import httpx

from hyperresearch.web.base import WebProvider, WebResult

if TYPE_CHECKING:
    from hyperresearch.core.config import FetchSettings

_SEARCH_URL = "https://www.searchapi.io/api/v1/search"
_TIMEOUT = 30.0
_MAX_RESULTS = 10  # Google returns at most 10 organic results per page


class SearchApiProvider:
    """Web provider backed by the SearchApi Google engine (https://www.searchapi.io/docs/google).

    Supports `search` (Google organic results, pages read through the builtin fetcher)
    and `fetch` (delegated to the builtin fetcher, since SearchApi has no fetch endpoint).
    """

    name = "searchapi"

    def __init__(
        self,
        api_key: str | None = None,
        fetch_content: bool = True,
        max_characters: int = 8000,
        settings: FetchSettings | None = None,
        transport: httpx.BaseTransport | None = None,
        fetcher: WebProvider | None = None,
    ):
        key = api_key or os.environ.get("SEARCHAPI_API_KEY", "").strip()
        if not key:
            raise RuntimeError(
                "SEARCHAPI_API_KEY is not set. Get a key at https://www.searchapi.io and export it."
            )

        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {key}", "User-Agent": "hyperresearch"},
            timeout=_TIMEOUT,
            transport=transport,
        )
        self._fetch_content = fetch_content
        self._max_characters = max_characters
        if fetcher is None:
            from hyperresearch.web.builtin import BuiltinProvider

            fetcher = BuiltinProvider(settings=settings)  # type: ignore[no-untyped-call]
        self._fetcher = fetcher

    def search(self, query: str, max_results: int = 5) -> list[WebResult]:
        """Search Google via SearchApi and return ranked results with page text."""
        num = min(max(max_results, 1), _MAX_RESULTS)
        resp = self._client.get(_SEARCH_URL, params={"engine": "google", "q": query, "num": num})
        data = _payload(resp)
        # An empty Google page is a 200 with an `error` message and no organic results.
        items = (data.get("organic_results") or [])[: max(0, max_results)]

        results: list[WebResult] = []
        for item in items:
            result = _to_web_result(item)
            if not result.url:
                continue
            if self._fetch_content:
                try:
                    fetched = self._fetcher.fetch(result.url)
                except Exception:
                    fetched = None
                if fetched is not None and fetched.looks_like_junk() is None:
                    content = fetched.content.strip()[: self._max_characters]
                    if content:
                        result.content = content
                        # Google sometimes hands out `google.com/goto?url=...` redirect
                        # links; after a fetch, the final URL is the page itself.
                        if fetched.url:
                            result.url = fetched.url
            results.append(result)
        return results

    def fetch(self, url: str) -> WebResult:
        """Fetch a single URL through the builtin fetcher (SearchApi has no fetch endpoint)."""
        return self._fetcher.fetch(url)


def _payload(resp: httpx.Response) -> dict[str, Any]:
    """Decode a SearchApi response, surfacing the API's own error message on failure."""
    if resp.status_code >= 400:
        try:
            message = resp.json().get("error") or resp.text
        except ValueError:
            message = resp.text
        raise RuntimeError(f"SearchApi returned HTTP {resp.status_code}: {message}")
    body = resp.json()
    return body if isinstance(body, dict) else {}


def _to_web_result(item: dict[str, Any]) -> WebResult:
    """Convert a SearchApi organic result dict into a hyperresearch WebResult."""
    metadata: dict[str, Any] = {}
    position = item.get("position")
    if position is not None:
        metadata["position"] = position
    for key in ("date", "source"):
        if item.get(key):
            metadata[key] = item[key]

    return WebResult(
        url=item.get("link", "") or "",
        title=item.get("title", "") or "",
        content=item.get("snippet", "") or "",
        fetched_at=datetime.now(UTC),
        metadata=metadata,
    )
