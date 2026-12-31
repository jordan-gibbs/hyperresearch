"""Tests for the apify-social web provider: offline via the httpx transport seam."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from hyperresearch.web.apify_social_provider import ApifySocialProvider, _route

LONG = "A public post body that is long enough to read as real content. " * 6


def _provider(handler: Any) -> tuple[ApifySocialProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return (
        ApifySocialProvider(api_token="apify-test", transport=httpx.MockTransport(wrapped)),
        seen,
    )


def _rows(rows: list[dict[str, Any]]) -> Any:
    return lambda request: httpx.Response(200, json=rows)


@pytest.mark.parametrize(
    ("url", "actor", "payload", "kind"),
    [
        (
            "https://www.linkedin.com/posts/example_activity-7354600338621906944",
            "khadinakbar~linkedin-posts-scraper",
            {
                "postUrls": ["https://www.linkedin.com/posts/example_activity-7354600338621906944"],
                "maxPosts": 1,
            },
            "post",
        ),
        (
            "https://www.linkedin.com/feed/update/urn:li:activity:7354600338621906944/",
            "khadinakbar~linkedin-posts-scraper",
            {
                "postUrls": [
                    "https://www.linkedin.com/feed/update/urn:li:activity:7354600338621906944/"
                ],
                "maxPosts": 1,
            },
            "post",
        ),
        (
            "https://www.linkedin.com/in/williamhgates/",
            "khadinakbar~linkedin-profile-posts-scraper",
            {
                "profileUrls": ["https://www.linkedin.com/in/williamhgates/"],
                "maxPostsPerProfile": 10,
            },
            "profile",
        ),
        (
            "https://www.linkedin.com/company/notion/",
            "khadinakbar~linkedin-company-posts-scraper",
            {"companyUrls": ["https://www.linkedin.com/company/notion/"], "maxPosts": 10},
            "profile",
        ),
        (
            "https://x.com/jack/status/20",
            "khadinakbar~x-twitter-search-scraper",
            {"tweetUrls": ["https://x.com/jack/status/20"], "maxResults": 1},
            "post",
        ),
        (
            "https://twitter.com/jack",
            "khadinakbar~x-twitter-search-scraper",
            {"queries": ["from:jack"], "maxResults": 10},
            "profile",
        ),
        (
            "https://www.instagram.com/p/Dg-_RCzlxNU/",
            "khadinakbar~instagram-posts-scraper",
            {
                "directPostUrls": ["https://www.instagram.com/p/Dg-_RCzlxNU/"],
                "maxPostsPerTarget": 1,
            },
            "post",
        ),
        (
            "https://www.instagram.com/reel/ABC123/",
            "khadinakbar~instagram-posts-scraper",
            {"directPostUrls": ["https://www.instagram.com/reel/ABC123/"], "maxPostsPerTarget": 1},
            "post",
        ),
        (
            "https://www.instagram.com/natgeo/",
            "khadinakbar~instagram-posts-scraper",
            {"instagramUsernames": ["natgeo"], "maxPostsPerTarget": 10},
            "profile",
        ),
        (
            "https://www.tiktok.com/@scout2015/video/6718335390845095173",
            "khadinakbar~tiktok-video-scraper",
            {"videoUrls": ["https://www.tiktok.com/@scout2015/video/6718335390845095173"]},
            "post",
        ),
        (
            "https://www.tiktok.com/@nasa",
            "khadinakbar~tiktok-profile-posts-scraper",
            {"profileHandles": ["nasa"], "maxPostsPerProfile": 10},
            "profile",
        ),
    ],
)
def test_social_urls_route_to_matching_actor(
    url: str, actor: str, payload: dict[str, Any], kind: str
) -> None:
    assert _route(url, 10) == (actor, payload, kind)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/article",
        "https://notlinkedin.com/in/someone",
        "https://x.com/home",
        "https://www.instagram.com/explore/",
        "https://www.tiktok.com/tag/science",
        "https://www.linkedin.com/jobs/view/123",
    ],
)
def test_other_urls_are_not_routed(url: str) -> None:
    assert _route(url, 10) is None


def test_provider_registered_via_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APIFY_TOKEN", "apify-test")

    from hyperresearch.web.base import get_provider

    prov = get_provider("apify-social")
    assert prov.name == "apify-social"


def test_missing_token_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APIFY_TOKEN", raising=False)

    with pytest.raises(RuntimeError, match="APIFY_TOKEN"):
        ApifySocialProvider()


def test_linkedin_post_is_rendered_with_facts() -> None:
    url = "https://www.linkedin.com/posts/notionhq_example"
    row = {
        "text": LONG,
        "authorName": "Notion",
        "publishedAt": "2026-12-01T17:04:55.444Z",
        "reactionCount": 73,
        "commentCount": 4,
        "shareCount": 7,
        "postUrl": url,
    }
    prov, seen = _provider(_rows([row]))

    result = prov.fetch(url)

    assert len(seen) == 1
    assert (
        seen[0].url.path == "/v2/acts/khadinakbar~linkedin-posts-scraper/run-sync-get-dataset-items"
    )
    assert seen[0].headers["Authorization"] == "Bearer apify-test"
    assert result.url == url
    assert LONG.strip() in result.content
    assert "- Posted by: Notion" in result.content
    assert "- Reactions: 73" in result.content
    assert result.metadata["author"] == "Notion"
    assert result.metadata["social_source"] == "khadinakbar/linkedin-posts-scraper"
    assert result.looks_like_junk() is None


def test_profile_page_lists_recent_posts_and_skips_stats_rows() -> None:
    url = "https://www.tiktok.com/@nasa"
    rows = [
        {"recordType": "PROFILE_STATS", "postingRate": 3},
        {"caption": "First caption " + LONG, "authorUsername": "nasa", "playCount": 10},
        {"caption": "Second caption " + LONG, "authorUsername": "nasa", "likeCount": 2},
    ]
    prov, _ = _provider(_rows(rows))

    result = prov.fetch(url)

    assert result.title == f"Recent public posts: {url}"
    assert "## Post 1" in result.content
    assert "## Post 2" in result.content
    assert "PROFILE_STATS" not in result.content
    assert "- Views: 10" in result.content
    assert result.metadata["post_count"] == 2


def test_x_post_without_scheme_in_link_gets_https() -> None:
    url = "https://x.com/jack/status/20"
    prov, _ = _provider(
        _rows([{"text": LONG, "authorUsername": "jack", "tweetUrl": "x.com/jack/status/20"}])
    )

    result = prov.fetch(url)

    assert "- Post: https://x.com/jack/status/20" in result.content
    assert "- Posted by: @jack" in result.content


def test_empty_dataset_raises() -> None:
    prov, _ = _provider(_rows([]))

    with pytest.raises(RuntimeError, match="No public post data"):
        prov.fetch("https://www.instagram.com/p/Dg-_RCzlxNU/")


def test_http_error_raises_clean_message() -> None:
    prov, _ = _provider(lambda request: httpx.Response(401, json={"error": "bad token"}))

    with pytest.raises(RuntimeError, match="HTTP 401"):
        prov.fetch("https://x.com/jack/status/20")


def test_unexpected_response_shape_raises() -> None:
    prov, _ = _provider(lambda request: httpx.Response(200, json={"data": []}))

    with pytest.raises(RuntimeError, match="unexpected response"):
        prov.fetch("https://x.com/jack/status/20")


def test_non_social_url_goes_to_builtin(monkeypatch: pytest.MonkeyPatch) -> None:
    from hyperresearch.web.base import WebResult
    from hyperresearch.web.builtin import BuiltinProvider

    calls: list[str] = []

    def fake_fetch(self: BuiltinProvider, url: str) -> WebResult:
        calls.append(url)
        return WebResult(url=url, title="Example", content="Example body")

    monkeypatch.setattr(BuiltinProvider, "fetch", fake_fetch)
    prov, seen = _provider(_rows([]))

    result = prov.fetch("https://example.com/article")

    assert calls == ["https://example.com/article"]
    assert seen == []
    assert result.title == "Example"


def test_search_is_not_supported() -> None:
    prov, _ = _provider(_rows([]))

    with pytest.raises(NotImplementedError, match="does not support web search"):
        prov.search("anything")
