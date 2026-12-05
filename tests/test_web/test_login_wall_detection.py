"""Login-wall detection must match whole words, not fragments of ordinary words.

Substring matching flagged real papers as login walls: "auth" in "author",
"sso" in "processor" or "lasso", and the "/auth" path in "/authors/...".
"Register" and "auth" are ordinary title words ("Federal Register"), so they
count only in short page content and in the URL path.
"""

from __future__ import annotations

import pytest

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
    ],
)
def test_real_login_walls_are_still_caught(url: str, title: str) -> None:
    assert WebResult(url=url, title=title, content=BODY).looks_like_login_wall(url) is True
