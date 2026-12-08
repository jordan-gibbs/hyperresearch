"""WebRouter-backed web search and page extraction."""

from __future__ import annotations

import time

from web_router import WebRouter, WebRouterError

from hyperresearch.core.config import FetchSettings
from hyperresearch.web.base import WebResult
from hyperresearch.web.safe_http import SafeHTTPError, check_url


class WebRouterProvider:
    name = "webrouter"

    def __init__(self, settings: FetchSettings | None = None) -> None:
        self._settings = settings or FetchSettings()

    def search(self, query: str, max_results: int = 5) -> list[WebResult]:
        if max_results <= 0:
            return []
        with WebRouter(use_environment=False) as router:
            response = router.search(query, max_results=max_results, data_apis=False, timeout=30)
        results = []
        for item in response.results[:max_results]:
            content = item.content.strip() or item.description.strip()
            if item.url.strip() and content:
                results.append(
                    WebResult(
                        url=item.url,
                        title=item.title,
                        content=content,
                        metadata={"search_backend": response.provider},
                    )
                )
        return results

    def fetch(self, url: str) -> WebResult:
        with WebRouter(use_environment=False) as router:
            result: WebResult | None = None
            try:
                result = self._extract(router, url)
                problem = result.looks_like_junk()
            except (WebRouterError, RuntimeError) as exc:
                problem = str(exc)
            if result is not None and problem is None:
                return result
            # Remote readers cannot reach every page, and some pages only
            # render their text with scripts. Read those in a local headless
            # browser before giving up.
            try:
                return self._read_in_browser(router, url)
            except (WebRouterError, SafeHTTPError, RuntimeError) as exc:
                if result is not None:
                    return result
                raise RuntimeError(f"WebRouter could not read {url}: {problem}; browser: {exc}") from exc

    @staticmethod
    def _extract(router: WebRouter, url: str) -> WebResult:
        response = router.extract(url, data_apis=False, timeout=30)
        for doc in response.documents:
            if doc.content.strip() and (doc.status_code is None or doc.status_code < 400):
                return WebResult(
                    url=doc.url or url,
                    title=doc.title or "",
                    content=doc.content,
                    metadata={"extract_backend": response.provider},
                )
        raise RuntimeError(f"WebRouter returned no page text for {url}")

    def _read_in_browser(self, router: WebRouter, url: str) -> WebResult:
        # The browser runs on this machine, so it gets the same SSRF gate as
        # the crawl4ai browser lane: before navigating and on the final URL.
        settings = self._settings
        page_timeout = settings.page_timeout_ms / 1000
        check_url(url, settings.allow_private_hosts)
        with router.open_browser("local", headless=True, timeout=page_timeout + 60) as browser:
            page = browser.goto(url, wait_until="domcontentloaded", timeout=page_timeout)
            if page.status_code is not None and page.status_code >= 400:
                raise RuntimeError(f"HTTP {page.status_code} for {url} in the browser")
            if page.url and page.url != url:
                check_url(page.url, settings.allow_private_hosts)
            # Give scripts the same head start the crawl4ai lane gives them.
            time.sleep(settings.wait_initial_ms / 1000)
            text = browser.read(format="text")
            html = browser.read(format="html")
        if not text.content.strip():
            raise RuntimeError(f"The browser found no page text for {url}")
        return WebResult(
            url=page.url or url,
            title=text.title or page.title or "",
            content=text.content,
            raw_html=html.content,
            metadata={"extract_backend": "browser"},
        )
