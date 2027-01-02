"""`research` command robustness — driven offline with a fake provider, no network."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hyperresearch.cli import app
from hyperresearch.web.base import WebResult

runner = CliRunner()

_BODY = "A long enough article body about the research topic. " * 40


class _FakeProvider:
    name = "fake"

    def __init__(self, results):
        self._results = results

    def search(self, query, max_results=5):
        return self._results

    def fetch(self, url):
        raise RuntimeError("no fetch in tests")


@pytest.fixture
def vault_dir(tmp_path: Path) -> Path:
    result = runner.invoke(app, ["init", str(tmp_path / "kb"), "--name", "Research Test"])
    assert result.exit_code == 0
    return tmp_path / "kb"


def _use_provider(monkeypatch, results) -> list[dict]:
    calls: list[dict] = []

    def fake_get_provider(*args, **kwargs):
        calls.append(kwargs)
        return _FakeProvider(results)

    monkeypatch.setattr("hyperresearch.web.base.get_provider", fake_get_provider)
    return calls


@pytest.mark.parametrize("json_output", [False, True])
def test_research_without_search_shows_both_recovery_commands(vault_dir, monkeypatch, json_output):
    monkeypatch.chdir(vault_dir)
    args = ["research", "some topic"]
    if json_output:
        args.append("--json")

    result = runner.invoke(app, args)
    assert result.exit_code == 1
    if json_output:
        envelope = json.loads(result.output)
        assert envelope["error_code"] == "NO_SEARCH"
        message = envelope["error"]
    else:
        message = " ".join(result.output.split())
    assert "hyperresearch fetch URL" in message
    assert 'hyperresearch research "TOPIC" --provider NAME' in message
    assert "https://github.com/jordan-gibbs/hyperresearch#web-providers" in message


def test_research_all_results_skipped_does_not_crash(vault_dir: Path, monkeypatch):
    """Every search result filtered out (here: login walls) used to hit
    created_notes[-1] and raise IndexError in the human-readable summary."""
    os.chdir(vault_dir)
    _use_provider(
        monkeypatch,
        [WebResult(url="https://example.com/login", title="Sign in", content="Please log in")],
    )

    result = runner.invoke(app, ["research", "some topic"])
    assert result.exit_code == 0, result.output
    assert result.exception is None
    assert "No notes created" in result.output

    result = runner.invoke(app, ["research", "some topic", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["ok"] is True
    assert data["data"]["notes_created"] == []


def test_research_login_wall_honours_vault_junk_config(vault_dir: Path, monkeypatch):
    """A vault-specific [junk] extra_login_signals entry must make research skip
    the page, as fetch and fetch-batch already do."""
    os.chdir(vault_dir)
    cfg = vault_dir / ".hyperresearch" / "config.toml"
    existing = cfg.read_text(encoding="utf-8")
    assert "extra_login_signals = []" in existing
    cfg.write_text(
        existing.replace("extra_login_signals = []", 'extra_login_signals = ["mitgliedsbereich"]'),
        encoding="utf-8",
    )
    _use_provider(
        monkeypatch,
        [WebResult(url="https://example.de/artikel", title="Mitgliedsbereich", content=_BODY)],
    )

    result = runner.invoke(app, ["research", "some topic", "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["data"]["notes_created"] == []


def test_research_threads_fetch_settings_and_gates(vault_dir: Path, monkeypatch):
    """research must build its provider with the vault's [fetch] settings and
    [junk] gates (TLS verification, SSRF allowlist, ...), like fetch does."""
    os.chdir(vault_dir)
    calls = _use_provider(monkeypatch, [])

    result = runner.invoke(app, ["research", "some topic", "--json"])
    assert result.exit_code == 0, result.output

    from hyperresearch.core.vault import Vault

    vault = Vault.discover()
    assert len(calls) == 1
    assert calls[0]["settings"] == vault.config.fetch
    assert calls[0]["gates"] == vault.config.junk


def test_research_skips_blank_sources_without_preventing_a_retry(vault_dir: Path, monkeypatch):
    monkeypatch.chdir(vault_dir)
    retry_url = "https://example.com/retry"
    other_url = "https://example.com/other"
    results = [
        WebResult(url=retry_url, title="Retry", content=" \t\n"),
        WebResult(url=other_url, title="Other", content=_BODY),
    ]
    _use_provider(monkeypatch, results)

    first = runner.invoke(app, ["research", "some topic", "--json"])
    assert first.exit_code == 0, first.output
    first_notes = json.loads(first.output)["data"]["notes_created"]
    assert [note["url"] for note in first_notes if "url" in note] == [other_url]

    results[0] = WebResult(url=retry_url, title="Retry", content=_BODY)
    retry = runner.invoke(app, ["research", "some topic", "--json"])
    assert retry.exit_code == 0, retry.output
    retry_notes = json.loads(retry.output)["data"]["notes_created"]
    assert [note["url"] for note in retry_notes if "url" in note] == [retry_url]


def test_research_objective_reaches_only_the_keenable_provider(vault_dir: Path, monkeypatch):
    """--objective is passed to Keenable's search and never to another provider."""
    from hyperresearch.web.keenable_provider import KeenableProvider

    os.chdir(vault_dir)

    class _FakeKeenable(KeenableProvider):
        def __init__(self):
            self.kwargs: dict | None = None

        def search(self, query, max_results=5, **kwargs):
            self.kwargs = kwargs
            return []

    class _Other(_FakeProvider):
        def search(self, query, max_results=5):  # no objective parameter at all
            return []

    keenable = _FakeKeenable()
    monkeypatch.setattr("hyperresearch.web.base.get_provider", lambda *a, **k: keenable)
    args = ["research", "some topic", "--objective", "Public docs."]
    assert runner.invoke(app, args).exit_code == 0
    assert keenable.kwargs == {"objective": "Public docs."}

    assert runner.invoke(app, ["research", "some topic"]).exit_code == 0
    assert keenable.kwargs == {}

    monkeypatch.setattr("hyperresearch.web.base.get_provider", lambda *a, **k: _Other([]))
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
