"""Login-wall detection must match whole words, not fragments of ordinary words.

Substring matching flagged real papers as login walls: "auth" in "author",
"sso" in "processor" or "lasso", and the "/auth" path in "/authors/...".
"Register" and "auth" are ordinary title words ("Federal Register"), so they
count only in short page content and in the URL path.
"""

from __future__ import annotations

import pytest

from hyperresearch.core.config import JunkGates
from hyperresearch.web.base import WebResult

BODY = "Abstract. " + "We study the problem in depth and report results. " * 40


@pytest.mark.parametrize(
    ("url", "title"),
    [
        ("https://arxiv.org/abs/2401.00001", "[2401.00001] Authorship Attribution with LLMs"),
        ("https://arxiv.org/abs/2401.00002", "[2401.00002] Sparse Regression Beyond the Lasso"),
        ("https://arxiv.org/abs/2401.00003", "[2401.00003] A RISC-V Vector Processor for Inference"),
        ("https://example.com/authors/jane-doe", "Jane Doe - Author Page"),
        ("https://example.com/registered-agents", "Unregistered Agents and Association Rules"),
        ("https://www.federalregister.gov/documents/2026/10/01/x", "Federal Register :: Rule on X"),
        ("https://datatracker.ietf.org/doc/draft-x-auth/02/", "draft-x-auth-02 - Agent Authentication"),
        ("https://example.com/article", "Authentication required for distributed systems"),
    ],
)
def test_real_pages_are_not_login_walls(url: str, title: str) -> None:
    assert WebResult(url=url, title=title, content=BODY).looks_like_login_wall(url) is False


def test_short_abstract_mentioning_authors_is_not_a_wall() -> None:
    url = "https://arxiv.org/abs/2401.00004"
    content = "Authors: A. Smith, B. Jones. Abstract: we propose an associative processor."
    assert WebResult(url=url, title="[2401.00004] Paper", content=content).looks_like_login_wall(url) is False


@pytest.mark.parametrize(
    ("url", "title"),
    [
        ("https://example.com/a", "Sign in - Example"),
        ("https://example.com/a", "Login | Example"),
        ("https://example.com/a", "Example SSO"),
        ("https://example.com/login?next=/a", "Example"),
        ("https://example.com/auth/callback", "Example"),
        ("https://example.com/sso", "Example"),
        ("https://example.com/user/register.php", "Example"),
        ("https://example.com/authwall?trk=x", "Example"),
        ("https://example.com/oauth/authorize", "Example"),
        ("https://example.com/authenticate", "Example"),
        ("https://example.com/loginform", "Example"),
    ],
)
def test_real_login_walls_are_still_caught(url: str, title: str) -> None:
    assert WebResult(url=url, title=title, content=BODY).looks_like_login_wall(url) is True


@pytest.mark.parametrize(
    "content",
    [
        "Please log into your account to keep reading.",
        "Authentication required",
        "401 Unauthorized. You must authenticate to view this page.",
        "Sign in to continue",
    ],
)
def test_short_wall_content_is_caught(content: str) -> None:
    url = "https://example.com/a"
    assert WebResult(url=url, title="Example", content=content).looks_like_login_wall(url) is True


@pytest.mark.parametrize(
    ("signal", "content"),
    [("登录", "请登录后查看全文"), ("anmeld", "Bitte anmelden, um weiterzulesen")],
)
def test_extra_login_signals_still_match_inside_words(signal: str, content: str) -> None:
    url = "https://example.com/a"
    gates = JunkGates(extra_login_signals=(signal,))
    assert WebResult(url=url, title="Example", content=content).looks_like_login_wall(url, gates) is True
    assert WebResult(url=url, title=content, content=BODY).looks_like_login_wall(url, gates) is True


@pytest.mark.parametrize(
    "title",
    [
        "Authentication required",
        "Authorization Required | Example",
        "Example - Authentication required",
        "401 Unauthorized",
        "Unauthorized",
    ],
)
@pytest.mark.parametrize("content", ["Access denied.", BODY])
def test_title_that_is_only_a_wall_message_is_caught(title: str, content: str) -> None:
    url = "https://example.com/article"
    assert WebResult(url=url, title=title, content=content).looks_like_login_wall(url) is True
