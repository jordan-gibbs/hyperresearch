"""Context provider contract through real local HTTP requests."""

from __future__ import annotations

import gzip
import json
import threading
import traceback
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import httpx
import pytest

from hyperresearch.web.context_provider import ContextProvider


@pytest.fixture
def endpoint() -> Iterator[tuple[dict[str, Any], httpx.BaseTransport]]:
    state: dict[str, Any] = {"requests": [], "status": 200, "body": {"results": []}, "gzip": False}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            state["requests"].append(
                {
                    "path": self.path,
                    "authorization": self.headers.get("Authorization"),
                    "body": json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
                }
            )
            body = state["body"]
            payload = body if isinstance(body, bytes) else json.dumps(body).encode()
            if state["gzip"]:
                payload = gzip.compress(payload)
            self.send_response(state["status"])
            self.send_header("Content-Length", str(len(payload)))
            if state["gzip"]:
                self.send_header("Content-Encoding", "gzip")
            if state["status"] == 302:
                self.send_header(
                    "Location", f"http://127.0.0.1:{self.server.server_port}/redirected"
                )
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    class Transport(httpx.BaseTransport):
        def __init__(self) -> None:
            self.http = httpx.HTTPTransport()

        def handle_request(self, request: httpx.Request) -> httpx.Response:
            rewritten = httpx.Request(
                request.method,
                f"http://127.0.0.1:{server.server_port}{request.url.path}",
                headers=request.headers,
                content=request.content,
                extensions=request.extensions,
            )
            return self.http.handle_request(rewritten)

        def close(self) -> None:
            self.http.close()

    transport = Transport()
    try:
        yield state, transport
    finally:
        transport.close()
        server.shutdown()
        server.server_close()
        thread.join()


def _row(**overrides: Any) -> dict[str, Any]:
    return {
        "url": "https://example.com/article",
        "title": "Example",
        "description": "Search description",
        "highlights": {"code": "SUCCESS", "highlights": ["Relevant passage", " "]},
        **overrides,
    }


def test_factory_and_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    from hyperresearch.web.base import get_provider

    monkeypatch.setenv("CONTEXT_DEV_API_KEY", "synthetic-key")
    assert get_provider("context").name == "context"
    for key in ["", " ", "bad\nkey", "é", "YOUR_CONTEXT_API_KEY", "<your-api-key>"]:
        with pytest.raises(RuntimeError, match="CONTEXT_DEV_API_KEY"):
            ContextProvider(api_key=key)
    monkeypatch.delenv("CONTEXT_DEV_API_KEY")
    with pytest.raises(RuntimeError, match="CONTEXT_DEV_API_KEY"):
        ContextProvider()


def test_search_requests_highlights_and_preserves_sources(
    endpoint: tuple[dict[str, Any], httpx.BaseTransport],
) -> None:
    state, transport = endpoint
    state["body"] = {"results": [_row(), _row()]}
    result = ContextProvider(api_key="synthetic-key", transport=transport).search("c++ 中文", 1)
    assert len(result) == 1
    assert result[0].url == "https://example.com/article"
    assert result[0].title == "Example"
    assert result[0].content == "Search Highlights:\n\nRelevant passage"
    assert state["requests"] == [
        {
            "path": "/v1/web/search",
            "authorization": "Bearer synthetic-key",
            "body": {"query": "c++ 中文", "numResults": 1, "highlightsOptions": {"enabled": True}},
        }
    ]


def test_empty_and_unavailable_highlights_are_truthful(
    endpoint: tuple[dict[str, Any], httpx.BaseTransport],
) -> None:
    state, transport = endpoint
    provider = ContextProvider(api_key="synthetic-key", transport=transport)
    assert provider.search("query") == []
    for highlights in [
        None,
        {"code": "FAILED"},
        {"code": "FUTURE"},
        {"code": "SUCCESS", "highlights": [" "]},
    ]:
        state["body"] = {"results": [_row(highlights=highlights)]}
        assert provider.search("query")[0].content == "Search description: Search description"


def test_invalid_input_never_reaches_network(
    endpoint: tuple[dict[str, Any], httpx.BaseTransport],
) -> None:
    state, transport = endpoint
    provider = ContextProvider(api_key="synthetic-key", transport=transport)
    for query in [None, "", " ", "q" * 501]:
        with pytest.raises(ValueError):
            provider.search(query)  # type: ignore[arg-type]
    for count in [0, 101, True, "3"]:
        with pytest.raises(ValueError):
            provider.search("query", count)  # type: ignore[arg-type]
    for url in [
        "",
        "file:///secret",
        "https://u:p@example.com",
        "https://exa%20mple.com",
        "https://example.com:0",
        "https://example.com:65536",
        "https://example.com/a b",
        "https://example.com/\\x",
    ]:
        with pytest.raises(ValueError):
            provider.fetch(url)
    assert state["requests"] == []


def test_malformed_and_partial_search_fail(
    endpoint: tuple[dict[str, Any], httpx.BaseTransport],
) -> None:
    state, transport = endpoint
    provider = ContextProvider(api_key="synthetic-key", transport=transport)
    bad = [
        None,
        [],
        {},
        {"results": None},
        {"results": [], "partial": True},
        {"results": [], "partial": None},
        {"results": [None]},
        {"results": [_row(title=1)]},
        {"results": [_row(description=1)]},
        {"results": [_row(url="https://user:pass@example.com")]},
        {"results": [_row(highlights=[])]},
        {"results": [_row(highlights={})]},
        {"results": [_row(highlights={"code": "SUCCESS", "highlights": [1]})]},
        b"not json",
        b'{"results":[]} trailing',
    ]
    for data in bad:
        state["body"] = data
        with pytest.raises(RuntimeError, match="Context"):
            provider.search("query")


def test_fetch_checks_markdown_output_status_and_metadata(
    endpoint: tuple[dict[str, Any], httpx.BaseTransport],
) -> None:
    state, transport = endpoint
    state["body"] = {
        "url": "https://example.com/final",
        "markdown": {"requested": True, "success": True, "data": "# Full page\n\nBody"},
        "metadata": {"title": "Final title"},
    }
    result = ContextProvider(api_key="synthetic-key", transport=transport).fetch(
        "https://example.com/start"
    )
    assert result.url == "https://example.com/final"
    assert result.title == "Final title"
    assert result.content == "# Full page\n\nBody"
    assert state["requests"][0]["body"] == {
        "url": "https://example.com/start",
        "formats": {"markdown": True},
    }


def test_unsuccessful_empty_or_partial_fetch_fails(
    endpoint: tuple[dict[str, Any], httpx.BaseTransport],
) -> None:
    state, transport = endpoint
    provider = ContextProvider(api_key="synthetic-key", transport=transport)
    for data in [
        {},
        {
            "url": "https://example.com/",
            "markdown": {"requested": True, "success": False, "data": ""},
        },
        {
            "url": "https://example.com/",
            "markdown": {"requested": True, "success": True, "data": " "},
        },
        {
            "url": "https://example.com/",
            "markdown": {"requested": True, "success": True, "data": 1},
        },
        {"url": "file:///secret", "markdown": {"requested": True, "success": True, "data": "body"}},
        {
            "url": "https://example.com/",
            "partial": True,
            "markdown": {"requested": True, "success": True, "data": "body"},
        },
    ]:
        state["body"] = data
        with pytest.raises(RuntimeError, match="Context"):
            provider.fetch("https://example.com/")


def test_status_failures_are_safe_and_redirects_not_followed(
    endpoint: tuple[dict[str, Any], httpx.BaseTransport],
) -> None:
    state, transport = endpoint
    key = 'synthetic-"\\-key'
    state["body"] = {"message": key}
    provider = ContextProvider(api_key=key, transport=transport)
    for status, guidance in [
        (302, "HTTP 302"),
        (401, "API key"),
        (402, "credits"),
        (403, "permissions"),
        (429, "try again"),
        (500, "HTTP 500"),
    ]:
        state["status"] = status
        before = len(state["requests"])
        with pytest.raises(RuntimeError, match=guidance) as caught:
            provider.search("query")
        assert len(state["requests"]) == before + 1
        output = "".join(traceback.format_exception(caught.value))
        assert key not in output and json.dumps(key)[1:-1] not in output
        assert caught.value.__context__ is None


def test_decoded_response_cap_rejects_valid_json_prefix(
    endpoint: tuple[dict[str, Any], httpx.BaseTransport],
) -> None:
    state, transport = endpoint
    state["body"] = b'{"results":[]}' + b" " * (2 * 1024 * 1024)
    provider = ContextProvider(api_key="synthetic-key", transport=transport)
    for compressed in [False, True]:
        state["gzip"] = compressed
        with pytest.raises(RuntimeError, match="Context"):
            provider.search("query")


@pytest.mark.parametrize("description", [None, "", "  "])
def test_row_without_highlights_or_description_has_no_content(
    endpoint: tuple[dict[str, Any], httpx.BaseTransport], description: str | None
) -> None:
    state, transport = endpoint
    state["body"] = {"results": [_row(highlights=None, description=description)]}
    results = ContextProvider(api_key="synthetic-key", transport=transport).search("query")
    assert results[0].content == ""
