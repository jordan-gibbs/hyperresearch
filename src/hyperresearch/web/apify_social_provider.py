"""Social web provider: public LinkedIn, X, Instagram and TikTok pages without a login profile.

LinkedIn, X, Instagram and TikTok are listed in `visible_browser_domains`, and
reading them relies on a crawl4ai login profile created with `hyperresearch setup`.
Without that profile those pages usually come back as a login wall. This optional
provider reads the public page through Apify Actors instead, so no browser login
is needed. Every other URL is passed to the builtin provider unchanged.

Configuration:
    export APIFY_TOKEN="your-api-token"   # https://console.apify.com/settings/integrations

    # in .hyperresearch/config.toml
    [web]
    provider = "apify-social"

Or per fetch: `hyperresearch fetch URL --provider apify-social`.

No extra install: uses the httpx dependency the core already carries.
"""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx

from hyperresearch.web.base import WebResult

_API = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"
# Actor runs are synchronous and can take longer than a plain page fetch.
_TIMEOUT = 180.0
# Posts read from a profile or company page. Keeps one fetch small and bounded.
_PROFILE_POSTS = 10

_LINKEDIN_POSTS = "khadinakbar~linkedin-posts-scraper"
_LINKEDIN_PROFILE_POSTS = "khadinakbar~linkedin-profile-posts-scraper"
_LINKEDIN_COMPANY_POSTS = "khadinakbar~linkedin-company-posts-scraper"
_X_SEARCH = "khadinakbar~x-twitter-search-scraper"
_INSTAGRAM_POSTS = "khadinakbar~instagram-posts-scraper"
_TIKTOK_VIDEOS = "khadinakbar~tiktok-video-scraper"
_TIKTOK_PROFILE_POSTS = "khadinakbar~tiktok-profile-posts-scraper"

_X_RESERVED = {
    "home",
    "explore",
    "search",
    "i",
    "settings",
    "notifications",
    "messages",
    "compose",
    "intent",
    "hashtag",
    "login",
    "signup",
}
_IG_RESERVED = {"explore", "accounts", "direct", "stories", "about", "developer", "legal"}


class ApifySocialProvider:
    """Fetch public social pages through Apify Actors; other pages through builtin."""

    name = "apify-social"

    def __init__(
        self,
        api_token: str | None = None,
        settings: Any = None,
        transport: httpx.BaseTransport | None = None,
        profile_posts: int = _PROFILE_POSTS,
    ):
        token = api_token or os.environ.get("APIFY_TOKEN", "").strip()
        if not token:
            raise RuntimeError(
                "APIFY_TOKEN is not set. Create a token at "
                "https://console.apify.com/settings/integrations and export it."
            )
        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {token}", "User-Agent": "hyperresearch"},
            timeout=_TIMEOUT,
            transport=transport,
        )
        self._settings = settings
        self._profile_posts = max(1, profile_posts)

    def search(self, query: str, max_results: int = 5) -> list[WebResult]:
        raise NotImplementedError(
            "apify-social does not support web search. "
            "Use your agent's built-in search, then pipe URLs into 'hyperresearch fetch'."
        )

    def fetch(self, url: str) -> WebResult:
        """Fetch one URL. Social URLs go to an Actor; everything else to builtin."""
        route = _route(url, self._profile_posts)
        if route is None:
            from hyperresearch.web.builtin import BuiltinProvider

            return BuiltinProvider(settings=self._settings).fetch(url)  # type: ignore[no-untyped-call]

        actor, payload, kind = route
        items = self._run(actor, payload, url)
        posts = [
            item
            for item in items
            if isinstance(item, dict)
            and item.get("recordType") != "PROFILE_STATS"
            and _post_text(item)
        ]
        if not posts:
            raise RuntimeError(
                f"No public post data returned for {url}. The page may be private, "
                "removed, or not supported."
            )
        return _render(url, posts, kind, actor)

    def _run(self, actor: str, payload: dict[str, Any], url: str) -> list[Any]:
        try:
            resp = self._client.post(_API.format(actor=actor), json=payload)
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Social fetch failed for {url}: {exc}") from exc
        if resp.status_code >= 400:
            raise RuntimeError(
                f"Social fetch failed for {url}: HTTP {resp.status_code} from the data source"
            )
        try:
            data = resp.json()
        except ValueError as exc:
            raise RuntimeError(f"Social fetch returned invalid JSON for {url}") from exc
        if not isinstance(data, list):
            raise RuntimeError(f"Social fetch returned an unexpected response for {url}")
        return data


def _host(url: str) -> str:
    host = urlparse(url).netloc.lower().split("@")[-1].split(":")[0]
    for prefix in ("www.", "m.", "mobile."):
        if host.startswith(prefix):
            host = host[len(prefix) :]
    return host


def _is(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def _route(url: str, limit: int) -> tuple[str, dict[str, Any], str] | None:
    """Pick the Actor and input for a social URL, or None for any other URL."""
    host = _host(url)
    parts = [p for p in urlparse(url).path.split("/") if p]

    if _is(host, "linkedin.com"):
        if not parts:
            return None
        head = parts[0].lower()
        if head in ("posts", "pulse") or (
            head == "feed" and len(parts) > 1 and parts[1] == "update"
        ):
            return _LINKEDIN_POSTS, {"postUrls": [url], "maxPosts": 1}, "post"
        if head == "in" and len(parts) > 1:
            return (
                _LINKEDIN_PROFILE_POSTS,
                {"profileUrls": [url], "maxPostsPerProfile": limit},
                "profile",
            )
        if head in ("company", "showcase") and len(parts) > 1:
            return (
                _LINKEDIN_COMPANY_POSTS,
                {"companyUrls": [url], "maxPosts": limit},
                "profile",
            )
        return None

    if _is(host, "x.com") or _is(host, "twitter.com"):
        if len(parts) >= 3 and parts[1].lower() == "status" and parts[2].isdigit():
            return _X_SEARCH, {"tweetUrls": [url], "maxResults": 1}, "post"
        if len(parts) == 1 and parts[0].lower() not in _X_RESERVED:
            handle = parts[0].lstrip("@")
            if re.fullmatch(r"[A-Za-z0-9_]{1,15}", handle):
                return _X_SEARCH, {"queries": [f"from:{handle}"], "maxResults": limit}, "profile"
        return None

    if _is(host, "instagram.com"):
        if len(parts) >= 2 and parts[0].lower() in ("p", "reel", "reels", "tv"):
            return _INSTAGRAM_POSTS, {"directPostUrls": [url], "maxPostsPerTarget": 1}, "post"
        if len(parts) == 1 and parts[0].lower() not in _IG_RESERVED:
            return (
                _INSTAGRAM_POSTS,
                {"instagramUsernames": [parts[0]], "maxPostsPerTarget": limit},
                "profile",
            )
        return None

    if _is(host, "tiktok.com"):
        if host in ("vm.tiktok.com", "vt.tiktok.com"):
            return _TIKTOK_VIDEOS, {"videoUrls": [url]}, "post"
        if len(parts) >= 3 and parts[0].startswith("@") and parts[1].lower() in ("video", "photo"):
            return _TIKTOK_VIDEOS, {"videoUrls": [url]}, "post"
        if len(parts) == 1 and parts[0].startswith("@") and len(parts[0]) > 1:
            return (
                _TIKTOK_PROFILE_POSTS,
                {"profileHandles": [parts[0][1:]], "maxPostsPerProfile": limit},
                "profile",
            )
        return None

    return None


def _first(item: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = item.get(key)
        if value not in (None, "", []):
            return value
    return None


def _post_text(item: dict[str, Any]) -> str:
    value = _first(item, "text", "full_text", "caption", "articleTitle", "title")
    return str(value).strip() if value is not None else ""


def _post_url(item: dict[str, Any]) -> str:
    value = _first(item, "postUrl", "tweetUrl", "videoUrl", "url", "source_url")
    if value is None:
        return ""
    text = str(value)
    return text if text.startswith("http") else f"https://{text}"


def _author(item: dict[str, Any]) -> str:
    name = _first(item, "authorName", "author_name", "owner_full_name", "authorNickname")
    handle = _first(item, "authorUsername", "author_handle", "owner_username", "profileHandle")
    if name and handle:
        return f"{name} (@{str(handle).lstrip('@')})"
    if name:
        return str(name)
    if handle:
        return f"@{str(handle).lstrip('@')}"
    return "unknown"


def _render(url: str, posts: list[dict[str, Any]], kind: str, actor: str) -> WebResult:
    blocks: list[str] = []
    for index, item in enumerate(posts, start=1):
        lines: list[str] = []
        if kind == "profile":
            lines.append(f"## Post {index}")
        lines.append(_post_text(item))
        facts = [f"Posted by: {_author(item)}"]
        published = _first(
            item, "publishedAt", "createdAt", "timestamp", "datePublished", "created_at"
        )
        facts.append(f"Published: {published if published is not None else 'unknown'}")
        for label, keys in (
            ("Reactions", ("reactionCount", "likeCount", "like_count")),
            ("Comments", ("commentCount", "replyCount", "comment_count")),
            ("Shares", ("shareCount", "retweetCount", "share_count")),
            ("Views", ("viewCount", "playCount", "video_view_count", "video_play_count")),
        ):
            value = _first(item, *keys)
            if value is not None:
                facts.append(f"{label}: {value}")
        link = _post_url(item)
        if link:
            facts.append(f"Post: {link}")
        hashtags = item.get("hashtags")
        if isinstance(hashtags, list) and hashtags:
            tags = [
                str(h.get("name", h) if isinstance(h, dict) else h).lstrip("#") for h in hashtags
            ]
            facts.append("Hashtags: " + ", ".join(f"#{t}" for t in tags if t))
        media = _first(item, "mediaUrls", "media_urls", "imageUrls", "image_urls")
        if isinstance(media, list) and media:
            links = [str(m.get("url", "") if isinstance(m, dict) else m) for m in media]
            facts.append("Media: " + ", ".join(m for m in links if m))
        lines.append("")
        lines.extend(f"- {fact}" for fact in facts)
        transcript = item.get("transcript")
        if isinstance(transcript, str) and transcript.strip():
            lines.extend(["", "Transcript:", "", transcript.strip()])
        blocks.append("\n".join(lines))

    if kind == "profile":
        title = f"Recent public posts: {url}"
    else:
        first_line = _post_text(posts[0]).splitlines()[0].strip()
        title = first_line[:80] if first_line else url

    return WebResult(
        url=url,
        title=title,
        content="\n\n".join(blocks),
        fetched_at=datetime.now(UTC),
        metadata={
            "author": _author(posts[0]),
            "social_source": actor.replace("~", "/"),
            "post_count": len(posts),
        },
    )
