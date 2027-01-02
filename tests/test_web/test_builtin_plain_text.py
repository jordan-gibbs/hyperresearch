"""The builtin provider must not parse plain-text/markdown responses as HTML.

A markdown file served as text/plain (e.g. raw.githubusercontent.com) can
mention `<pre>` and `<code>` in backticks; the HTML parser treats the
`<pre>` as an unclosed element and swallows everything after it into one
fenced code block, dropping the words themselves (#219). The rest of the
file then cannot be quoted verbatim, so `run finish` rejects real quotes.
These tests pin the plain-text lane in BOTH content-type and .md-URL form.
"""

from __future__ import annotations

import pytest

from hyperresearch.web.builtin import BuiltinProvider
from hyperresearch.web.safe_http import SafeResponse

# Shaped like the real defect: a CHANGELOG whose #129 entry mentions <pre>
# and <code> in backticks, with real prose after it that must survive.
CHANGELOG_SHAPED = """# Changelog

## 0.13.2

Prose before the problematic entry, kept for the quote check.

## 0.13.1

The extractor now treats `<pre>` and `<code>` as code, not prose.

Later prose that the HTML parser used to swallow: the quick brown fox
jumps over the lazy dog near the end of the changelog.
"""


def _resp(url: str, body: bytes, content_type: str, status: int = 200) -> SafeResponse:
    return SafeResponse(
        url=url, status_code=status, headers={"content-type": content_type}, content=body
    )


@pytest.fixture
def fake_get(monkeypatch):
    """Route safe_get through a URL -> SafeResponse table."""

    def _install(table: dict[str, SafeResponse]):
        def fake_safe_get(
            url, *, max_bytes, timeout=None, headers=None, verify=True, allow_private_hosts=()
        ):
            return table[url]

        monkeypatch.setattr("hyperresearch.web.safe_http.safe_get", fake_safe_get)
        monkeypatch.setattr("hyperresearch.web.safe_http.check_url", lambda url, allow=(): None)

    return _install


def test_text_plain_markdown_saved_as_text(fake_get):
    fake_get(
        {
            "https://raw.githubusercontent.com/jordan-gibbs/hyperresearch/main/CHANGELOG.md": _resp(
                "https://raw.githubusercontent.com/jordan-gibbs/hyperresearch/main/CHANGELOG.md",
                CHANGELOG_SHAPED.encode(),
                "text/plain; charset=utf-8",
            )
        }
    )
    result = BuiltinProvider().fetch(
        "https://raw.githubusercontent.com/jordan-gibbs/hyperresearch/main/CHANGELOG.md"
    )
    assert result.title == "Changelog"
    assert result.content == CHANGELOG_SHAPED.strip()
    # The words themselves survive, and so does the prose after them.
    assert "<pre>" in result.content
    assert "<code>" in result.content
    assert "the quick brown fox" in result.content
    # Nothing was swallowed into a giant fenced code block.
    assert result.content.count("```") == 0


def test_md_url_plain_text_even_when_served_as_html(fake_get):
    fake_get(
        {
            "https://example.com/notes.md": _resp(
                "https://example.com/notes.md",
                CHANGELOG_SHAPED.encode(),
                "text/html; charset=utf-8",
            )
        }
    )
    result = BuiltinProvider().fetch("https://example.com/notes.md")
    assert result.content == CHANGELOG_SHAPED.strip()
    assert "the quick brown fox" in result.content


def test_text_markdown_content_type_saved_as_text(fake_get):
    fake_get(
        {
            "https://example.com/doc": _resp(
                "https://example.com/doc",
                b"# Doc\n\nSome `inline code` here.\n",
                "text/markdown",
            )
        }
    )
    result = BuiltinProvider().fetch("https://example.com/doc")
    assert result.title == "Doc"
    assert result.content == "# Doc\n\nSome `inline code` here."


def test_html_still_goes_through_html_extraction(fake_get):
    fake_get(
        {
            "https://example.com/page": _resp(
                "https://example.com/page",
                b"<html><head><title>Hi</title></head><body><p>Hello <b>world</b></p></body></html>",
                "text/html; charset=utf-8",
            )
        }
    )
    result = BuiltinProvider().fetch("https://example.com/page")
    assert result.title == "Hi"
    assert "Hello" in result.content
    assert "world" in result.content
    # No raw tags leak into the extracted text.
    assert "<p>" not in result.content
    assert "<b>" not in result.content


@pytest.mark.parametrize("prefix", ["", "\n\n", "<!-- cached -->\n"])
def test_md_url_that_serves_an_html_page_is_extracted(fake_get, prefix):
    """A GitHub blob URL ends in .md but serves the whole site page as HTML."""
    url = "https://github.com/jordan-gibbs/hyperresearch/blob/main/README.md"
    page = (
        prefix + "<!DOCTYPE html>\n<html><head><title>README</title></head>"
        "<body><p>Hello <b>world</b></p></body></html>"
    )
    fake_get({url: _resp(url, page.encode(), "text/html; charset=utf-8")})
    result = BuiltinProvider().fetch(url)
    assert result.title == "README"
    assert "Hello" in result.content
    assert "<p>" not in result.content
