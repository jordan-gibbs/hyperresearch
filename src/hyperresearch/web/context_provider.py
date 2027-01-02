"""Optional Context.dev Highlights search and Markdown page fetching.

Set CONTEXT_DEV_API_KEY and select [web] provider = "context". Uses the
existing httpx dependency; requests consume Context API credits.
"""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx

from hyperresearch.web.base import WebResult

_BASE_URL = "https://api.context.dev/v1/web"
_MAX_BYTES = 2 * 1024 * 1024
# Context gives a scrape up to 120 seconds by default, so wait longer than that
# for the response: a shorter read timeout fails pages the API would return.
_TIMEOUT = httpx.Timeout(130.0, connect=30.0)


def _valid_url(value: Any) -> bool:
    if not isinstance(value, str) or any(
        c.isspace() or ord(c) < 32 or ord(c) == 127 or c == "\\" for c in value
    ):
        return False
    try:
        parsed = urlsplit(value)
        host = unquote(parsed.hostname or "")
        return (
            parsed.scheme in {"http", "https"}
            and bool(host)
            and parsed.username is None
            and parsed.password is None
            and parsed.port != 0
            and not any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c in "/\\?#@" for c in host)
        )
    except ValueError:
        return False


class ContextProvider:
    """Web provider returning labelled search excerpts or a requested full page."""

    name = "context"

    def __init__(
        self,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        key = api_key if api_key is not None else os.environ.get("CONTEXT_DEV_API_KEY", "")
        if (
            not isinstance(key, str)
            or not key
            or any(not 33 <= ord(c) <= 126 for c in key)
            or key.upper() in {"YOUR_API_KEY", "YOUR_CONTEXT_API_KEY"}
            or key.startswith("<")
        ):
            del key, api_key
            raise RuntimeError(
                "Set a valid CONTEXT_DEV_API_KEY or api_key, replacing placeholders."
            )
        self._headers = {"Authorization": f"Bearer {key}", "User-Agent": "hyperresearch"}
        self._transport = transport

    def _request(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        message = "Context request failed, timed out or returned invalid data."
        body: bytearray | None = None
        data: Any = None
        chunk: bytes | None = None
        try:
            with (
                httpx.Client(
                    headers=self._headers, timeout=_TIMEOUT, transport=self._transport
                ) as client,
                client.stream(
                    "POST", f"{_BASE_URL}/{path}", json=payload, follow_redirects=False
                ) as response,
            ):
                status = response.status_code
                if status == 200:
                    body = bytearray()
                    for chunk in response.iter_bytes(65536):
                        body.extend(chunk)
                        if len(body) > _MAX_BYTES:
                            raise ValueError
                    data = json.loads(body)
                    if isinstance(data, dict) and data.get("partial", False) is False:
                        return data
                else:
                    guidance = {
                        401: "authentication failed; check your API key",
                        402: "credits exhausted; check your Context account",
                        403: "access denied; check your API key permissions",
                        429: "rate limit exceeded; try again later",
                    }.get(status, "request failed")
                    message = f"Context {guidance} (HTTP {status})."
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, RecursionError):
            pass
        body = data = chunk = None
        raise RuntimeError(message)

    def search(self, query: str, max_results: int = 5) -> list[WebResult]:
        """Search with Highlights enabled; descriptions remain explicitly labelled."""
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise ValueError("Context query must contain 1 to 500 characters.")
        if type(max_results) is not int or not 1 <= max_results <= 100:
            raise ValueError("Context max_results must be an integer from 1 to 100.")
        results = _search_results(
            self._request(
                "search",
                {"query": query, "numResults": max_results, "highlightsOptions": {"enabled": True}},
            ),
            max_results,
        )
        if results is None:
            raise RuntimeError("Context returned invalid search results.")
        return results

    def fetch(self, url: str) -> WebResult:
        """Read one public URL as Markdown; failed outputs are never treated as content."""
        if not _valid_url(url):
            raise ValueError("Context fetch requires an HTTP(S) URL without credentials.")
        result = _fetch_result(self._request("scrape", {"url": url, "formats": {"markdown": True}}))
        if result is None:
            raise RuntimeError("Context returned no valid Markdown content.")
        return result


def _search_results(data: dict[str, Any], max_results: int) -> list[WebResult] | None:
    rows = data.get("results")
    if not isinstance(rows, list):
        return None
    results = []
    for row in rows:
        if (
            not isinstance(row, dict)
            or not _valid_url(row.get("url"))
            or not isinstance(row.get("title"), str)
            or (row.get("description") is not None and not isinstance(row["description"], str))
        ):
            return None
        passages = []
        highlights = row.get("highlights")
        if highlights is not None:
            if not isinstance(highlights, dict) or not isinstance(highlights.get("code"), str):
                return None
            if highlights["code"] == "SUCCESS":
                values = highlights.get("highlights")
                if not isinstance(values, list) or any(not isinstance(p, str) for p in values):
                    return None
                passages = [p for p in values if p.strip()]
        description = (row.get("description") or "").strip()
        content = ""  # Nothing to save: the caller skips results with no content.
        if passages:
            content = "Search Highlights:\n\n" + "\n".join(passages)
        elif description:
            content = "Search description: " + description
        results.append(WebResult(url=row["url"], title=row["title"], content=content))
    return results[:max_results]


def _fetch_result(data: dict[str, Any]) -> WebResult | None:
    markdown = data.get("markdown")
    metadata = data.get("metadata")
    if metadata is None:
        metadata = {}
    if (
        not _valid_url(data.get("url"))
        or data.get("isPartial", False) is not False
        or not isinstance(markdown, dict)
        or markdown.get("requested") is not True
        or markdown.get("success") is not True
        or not isinstance(markdown.get("data"), str)
        or not markdown["data"].strip()
        or not isinstance(metadata, dict)
        or not isinstance(metadata.get("title", ""), str)
    ):
        return None
    return WebResult(
        url=data["url"], title=metadata.get("title", ""), content=markdown["data"].strip()
    )
