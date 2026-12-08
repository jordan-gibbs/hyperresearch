"""Offline checks for the optional routed web provider using a stub SDK."""

import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from hyperresearch.web.base import get_provider

URL = "https://example.org/guide"


@pytest.fixture
def factory():
    sdk = ModuleType("web_router")
    sdk.WebRouter = MagicMock()  # type: ignore[attr-defined]
    with patch.dict(sys.modules, {"web_router": sdk}):
        # Bind the provider to this test's stub even if the real SDK is installed.
        sys.modules.pop("hyperresearch.web.webrouter_provider", None)
        yield sdk.WebRouter


@pytest.fixture
def router(factory):
    yield factory.return_value.__enter__.return_value
    factory.assert_called_once_with(use_environment=False)
    factory.return_value.__exit__.assert_called_once()


def search_result(url, title="", content="", description=""):
    return SimpleNamespace(url=url, title=title, content=content, description=description)


def document(url, content, title="", status_code=None):
    return SimpleNamespace(url=url, title=title, content=content, status_code=status_code)


def test_search_maps_ranked_results_without_creating_empty_notes(router):
    router.search.return_value = SimpleNamespace(
        provider="keenable",
        results=[
            search_result(URL, title="Guide", content="Page text", description="Summary"),
            search_result(URL + "/2", title="Details", description="Snippet"),
            search_result(URL + "/3", content="  "),
            search_result("", content="No source"),
            search_result(URL + "/5", content="Outside limit"),
        ],
    )
    results = get_provider("webrouter").search("guide", max_results=4)
    assert [(r.url, r.title, r.content) for r in results] == [
        (URL, "Guide", "Page text"),
        (URL + "/2", "Details", "Snippet"),
    ]
    assert results[0].metadata == {"search_backend": "keenable"}
    router.search.assert_called_once_with("guide", max_results=4, data_apis=False, timeout=30)


def test_zero_results_requested_skips_search(factory):
    assert get_provider("webrouter").search("guide", max_results=0) == []
    factory.assert_not_called()


def test_fetch_preserves_document_url_and_text(router):
    router.extract.return_value = SimpleNamespace(
        provider="jina",
        documents=[
            document(URL, "Missing", status_code=404),
            document(URL + "/final", "Page text", title="Guide"),
        ],
    )
    result = get_provider("webrouter").fetch(URL)
    assert (result.url, result.title, result.content) == (URL + "/final", "Guide", "Page text")
    assert result.metadata == {"extract_backend": "jina"}
    router.extract.assert_called_once_with(URL, data_apis=False, timeout=30)


@pytest.mark.parametrize("docs", [[], [document(URL, "  ")]])
def test_fetch_rejects_empty_pages(router, docs):
    router.extract.return_value = SimpleNamespace(provider="jina", documents=docs)
    with pytest.raises(RuntimeError, match="no page text"):
        get_provider("webrouter").fetch(URL)
