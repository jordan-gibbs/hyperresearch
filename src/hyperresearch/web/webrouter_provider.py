"""WebRouter-backed web search and page extraction."""

from __future__ import annotations

from web_router import WebRouter

from hyperresearch.web.base import WebResult


class WebRouterProvider:
    name = "webrouter"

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
