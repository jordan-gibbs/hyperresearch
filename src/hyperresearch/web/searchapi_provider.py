"""SearchApi web provider: Google search results as JSON, pages read directly.

SearchApi (https://www.searchapi.io) returns Google organic results as
structured JSON. This provider calls the search endpoint only, so `search`
reads each result's page through the builtin HTTP fetcher and falls back to
the SERP snippet when a page cannot be fetched or comes back as a bot wall.
`fetch` is the builtin fetch.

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
from urllib.parse import urlsplit

import httpx

from hyperresearch.web.base import WebProvider, WebResult
from hyperresearch.web.safe_http import DEFAULT_USER_AGENT, SafeHTTPError, check_url

if TYPE_CHECKING:
    from hyperresearch.core.config import FetchSettings

_SEARCH_URL = "https://www.searchapi.io/api/v1/search"
_TIMEOUT = 30.0
_PAGE_SIZE = 10  # one Google results page
_NO_RESULTS = "didn't return any results"  # SearchApi's message for an empty Google page
_ERROR_CHARS = 200
_GOOGLE_HOSTS = frozenset({"www.google.com", "google.com"})


class SearchApiProvider:
    """Web provider backed by the SearchApi Google engine (https://www.searchapi.io/docs/google).

    Supports `search` (Google organic results, pages read through the builtin fetcher)
    and `fetch` (delegated to the builtin fetcher).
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
        # Google redirect links are followed with a client that never carries the key.
        self._redirects = httpx.Client(
            headers={"User-Agent": DEFAULT_USER_AGENT},
            timeout=_TIMEOUT,
            transport=transport,
        )
        self._allow_private_hosts = settings.allow_private_hosts if settings is not None else ()
        self._fetch_content = fetch_content
        self._max_characters = max_characters
        if fetcher is None:
            from hyperresearch.web.builtin import BuiltinProvider

            fetcher = BuiltinProvider(settings=settings)  # type: ignore[no-untyped-call]
        self._fetcher = fetcher

    def search(self, query: str, max_results: int = 5) -> list[WebResult]:
        """Search Google via SearchApi and return ranked results with page text."""
        if max_results <= 0:
            return []
        resp = self._client.get(_SEARCH_URL, params={"engine": "google", "q": query})
        items = _organic_results(resp)[:max_results]

        results: list[WebResult] = []
        for item in items:
            result = _to_web_result(item)
            if not result.url:
                continue
            if self._fetch_content:
                if _is_google_redirect(result.url):
                    result.url = self._redirect_target(result.url)
                try:
                    fetched = self._fetcher.fetch(result.url)
                except Exception:
                    fetched = None
                if (
                    fetched is not None
                    and not _is_google_redirect(fetched.url or result.url)
                    and fetched.looks_like_junk() is None
                ):
                    content = fetched.content.strip()[: self._max_characters]
                    if content:
                        result.content = content
                        if fetched.url:
                            result.url = fetched.url
            results.append(result)
        return results

    def fetch(self, url: str) -> WebResult:
        """Fetch a single URL through the builtin fetcher."""
        return self._fetcher.fetch(url)

    def _redirect_target(self, url: str) -> str:
        """Return where a `google.com/goto` link points, or the link when Google does not say."""
        try:
            check_url(url, self._allow_private_hosts)
            resp = self._redirects.get(url)
        except (SafeHTTPError, httpx.HTTPError):
            return url
        location = resp.headers.get("location")
        if resp.is_redirect and location:
            return str(httpx.URL(url).join(location))
        return url


def _is_google_redirect(url: str) -> bool:
    parts = urlsplit(url)
    return (parts.hostname or "").lower() in _GOOGLE_HOSTS and parts.path == "/goto"


def _organic_results(resp: httpx.Response) -> list[dict[str, Any]]:
    """Decode a SearchApi response into its organic results, raising on any failure."""
    try:
        body = resp.json()
    except ValueError:
        body = None
    error = body.get("error") if isinstance(body, dict) else None
    if not resp.is_success:
        detail = error if isinstance(error, str) and error else resp.reason_phrase
        raise RuntimeError(f"SearchApi returned HTTP {resp.status_code}: {detail[:_ERROR_CHARS]}")
    if not isinstance(body, dict):
        raise RuntimeError("SearchApi returned a response that is not a JSON object")
    items = body.get("organic_results")
    if items is None or items == []:
        # An empty Google page is a 200 with this message and no organic results.
        # Any other `error` is a search that failed, not a search with no hits.
        if error and _NO_RESULTS not in str(error):
            raise RuntimeError(f"SearchApi search failed: {str(error)[:_ERROR_CHARS]}")
        return []
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise RuntimeError("SearchApi returned malformed organic results")
    return items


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
