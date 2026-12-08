"""Offline checks for the optional routed web provider using a stub SDK."""

import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from hyperresearch.web.base import get_provider
from hyperresearch.web.safe_http import check_url

URL = "https://example.org/guide"
PAGE = "A long article body. " * 20
WALL = "Just a moment... Checking your browser"


class SDKError(Exception):
    pass


@pytest.fixture
def factory():
    sdk = ModuleType("web_router")
    sdk.WebRouter = MagicMock()  # type: ignore[attr-defined]
    sdk.WebRouterError = SDKError  # type: ignore[attr-defined]
    # The URL gate resolves hostnames; keep these tests off the network.
    with (
        patch.dict(sys.modules, {"web_router": sdk}),
        patch("hyperresearch.web.safe_http.check_url") as gate,
        patch("time.sleep") as sleep,
    ):
        # Bind the provider to this test's stub even if the real SDK is installed.
        sys.modules.pop("hyperresearch.web.webrouter_provider", None)
        sdk.WebRouter.gate = gate
        sdk.WebRouter.sleep = sleep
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
            document(URL + "/final", PAGE, title="Guide"),
        ],
    )
    result = get_provider("webrouter").fetch(URL)
    assert (result.url, result.title, result.content) == (URL + "/final", "Guide", PAGE)
    assert result.metadata == {"extract_backend": "jina"}
    router.extract.assert_called_once_with(URL, data_apis=False, timeout=30)
    router.open_browser.assert_not_called()


@pytest.mark.parametrize("docs", [[], [document(URL, "  ")]])
def test_fetch_rejects_empty_pages(router, docs):
    router.extract.return_value = SimpleNamespace(provider="jina", documents=docs)
    router.open_browser.side_effect = SDKError("no local browser found")
    with pytest.raises(RuntimeError, match=r"no page text.*no local browser found"):
        get_provider("webrouter").fetch(URL)


def browser_page(router, *, status_code=200, text=PAGE):
    browser = router.open_browser.return_value.__enter__.return_value
    browser.goto.return_value = SimpleNamespace(url=URL + "/final", title="Guide", status_code=status_code)
    browser.read.side_effect = lambda format: SimpleNamespace(
        title="", content=text if format == "text" else "<html>doi:10.1000/xyz</html>"
    )
    return browser


def assert_read_in_browser(router, browser):
    router.open_browser.assert_called_once_with("local", headless=True, timeout=90.0)
    browser.goto.assert_called_once_with(URL, wait_until="domcontentloaded", timeout=30.0)
    router.open_browser.return_value.__exit__.assert_called_once()


@pytest.mark.parametrize(
    "extracted",
    [
        SDKError("every backend returned HTTP 403"),
        SimpleNamespace(provider="jina", documents=[document(URL, WALL)]),
    ],
)
def test_fetch_reads_blocked_pages_in_a_local_browser(factory, router, extracted):
    if isinstance(extracted, Exception):
        router.extract.side_effect = extracted
    else:
        router.extract.return_value = extracted
    browser = browser_page(router)
    result = get_provider("webrouter").fetch(URL)
    assert (result.url, result.title, result.content) == (URL + "/final", "Guide", PAGE)
    assert result.raw_html == "<html>doi:10.1000/xyz</html>"
    assert result.metadata == {"extract_backend": "browser"}
    assert_read_in_browser(router, browser)
    # Scripts get the configured head start before the page is read.
    factory.sleep.assert_called_once_with(2.0)


def test_fetch_keeps_the_extracted_page_when_the_browser_is_refused(router):
    router.extract.return_value = SimpleNamespace(provider="jina", documents=[document(URL, WALL)])
    browser = browser_page(router, status_code=403)
    result = get_provider("webrouter").fetch(URL)
    # The host's junk gate still sees the challenge page and skips it.
    assert result.content == WALL
    assert result.looks_like_junk() is not None
    assert_read_in_browser(router, browser)


def test_fetch_rejects_an_empty_browser_page(router):
    router.extract.side_effect = SDKError("every backend returned HTTP 403")
    browser = browser_page(router, text="   ")
    with pytest.raises(RuntimeError, match=r"HTTP 403.*no page text"):
        get_provider("webrouter").fetch(URL)
    assert_read_in_browser(router, browser)


def test_browser_navigation_passes_the_url_gate(factory, router):
    router.extract.side_effect = SDKError("every backend returned HTTP 403")
    browser = browser_page(router)
    get_provider("webrouter").fetch(URL)
    # Entry URL before launching, and the redirected final URL after loading.
    assert factory.gate.call_args_list == [((URL, ()),), ((URL + "/final", ()),)]
    assert_read_in_browser(router, browser)


def test_private_addresses_never_reach_the_browser(factory, router):
    factory.gate.side_effect = check_url
    router.extract.side_effect = SDKError("every backend failed")
    with pytest.raises(RuntimeError, match="every backend failed"):
        get_provider("webrouter").fetch("http://169.254.169.254/latest/meta-data/")
    router.open_browser.assert_not_called()
