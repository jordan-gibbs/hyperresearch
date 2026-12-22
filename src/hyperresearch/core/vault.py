"""Vault discovery, initialization, and management."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from hyperresearch.core.config import VaultConfig
from hyperresearch.core.db import get_connection, init_schema

HYPERRESEARCH_DIR = ".hyperresearch"
CONFIG_FILE = "config.toml"
DB_FILE = "hyperresearch.db"


class VaultError(Exception):
    pass


class InvalidRunTagError(VaultError):
    """A run tag that is not a plain slug (path separators, `..`, absolute paths)."""


# A run tag is a slug: what `hpr vault-tag` mints, plus underscore and dot so
# hand-written tags survive. No separators, so it can only ever name a child
# of research/runs/; the leading character rule rejects `.` and `..`.
RUN_TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")


def validate_run_tag(vault_tag: str) -> str:
    """Return the tag unchanged, or raise InvalidRunTagError.

    Every run command joins the tag onto research/runs/, and pathlib replaces
    the base on an absolute segment, so without this `run init ../../x` or
    `run init C:/anything` scaffolds a workspace outside the vault and every
    later subcommand follows it there (#116).
    """
    if not isinstance(vault_tag, str) or not RUN_TAG_RE.fullmatch(vault_tag):
        raise InvalidRunTagError(
            f"invalid run tag {vault_tag!r}: a tag is a slug of letters, digits, "
            "'-', '_' and '.', starting with a letter or digit (mint one with "
            "`hyperresearch vault-tag <slug>`)"
        )
    return vault_tag


class Vault:
    """Represents a hyperresearch research base vault."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.hyperresearch_dir = self.root / HYPERRESEARCH_DIR
        self.config_path = self.hyperresearch_dir / CONFIG_FILE
        self.db_path = self.hyperresearch_dir / DB_FILE
        self._conn: sqlite3.Connection | None = None
        self._config: VaultConfig | None = None

    @property
    def config(self) -> VaultConfig:
        if self._config is None:
            self._config = VaultConfig.load(self.config_path)
        return self._config

    @property
    def db(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = get_connection(self.db_path)
            # Ensure schema is up to date — init_schema is idempotent and runs
            # any pending migrations. This fires on every vault open, which is
            # cheap when there's nothing to migrate.
            init_schema(self._conn)
        return self._conn

    @property
    def is_initialized(self) -> bool:
        return self.hyperresearch_dir.is_dir() and self.db_path.exists()

    # --- Path properties: single source of truth for directory layout ---

    @property
    def research_dir(self) -> Path:
        """The one visible directory at repo root (default: research/)."""
        return self.root / self.config.research_dir

    @property
    def notes_dir(self) -> Path:
        return self.research_dir / "notes"

    @property
    def index_dir(self) -> Path:
        return self.research_dir / "index"

    @property
    def temp_dir(self) -> Path:
        """Sidelined notes (link-auto-resolution stubs, agent-drift artifacts).

        Sibling of `notes_dir` and `index_dir`. Files here ARE still synced into
        the DB (so wiki-link targets resolve), but they're kept out of `notes/`
        so that directory listings of research content stay clean.
        """
        return self.research_dir / "temp"

    @property
    def runs_dir(self) -> Path:
        """Per-run workspaces (research/runs/<vault_tag>/).

        All run-scoped pipeline artifacts (scaffold, decomposition, loci,
        critic findings, logs, temp scratch) live under one directory per
        run, so concurrent and sequential runs never collide. Vault notes
        stay global (research/notes/). NOT synced as notes.
        """
        return self.research_dir / "runs"

    def run_dir(self, vault_tag: str) -> Path:
        return self.runs_dir / validate_run_tag(vault_tag)

    @property
    def templates_dir(self) -> Path:
        """Templates live inside .hyperresearch/ (hidden)."""
        return self.hyperresearch_dir / "templates"

    @property
    def exports_dir(self) -> Path:
        """Exports live inside .hyperresearch/ (hidden)."""
        return self.hyperresearch_dir / "exports"

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> Vault:
        return self

    def __exit__(self, *args) -> None:
        self.close()

    @staticmethod
    def init(
        root: Path,
        name: str = "Research Base",
        research_dir: str = "research",
        platforms: tuple[str, ...] = ("claude",),
    ) -> Vault:
        """Initialize a new vault at the given path.

        `platforms` are the agent runtimes whose docs file gets the
        hyperresearch blurb (claude -> CLAUDE.md, codex -> AGENTS.md, copilot ->
        .github/copilot-instructions.md); a Codex-only install passes ("codex",)
        so no CLAUDE.md appears.
        """
        root = root.resolve()
        hyperresearch_dir = root / HYPERRESEARCH_DIR

        if hyperresearch_dir.exists():
            raise VaultError(f"Vault already initialized at {root}")

        # Create .hyperresearch/ structure (hidden)
        hyperresearch_dir.mkdir(parents=True)
        (hyperresearch_dir / "templates").mkdir()
        (hyperresearch_dir / "exports").mkdir()

        # Create the one visible directory
        kb_dir = root / research_dir
        (kb_dir / "notes").mkdir(parents=True, exist_ok=True)
        (kb_dir / "index").mkdir(exist_ok=True)
        (kb_dir / "temp").mkdir(exist_ok=True)

        # Write config
        config = VaultConfig(name=name, research_dir=research_dir)
        config.save(hyperresearch_dir / CONFIG_FILE)

        # Initialize database
        vault = Vault(root)
        init_schema(vault.db)

        # Write default note template
        template_path = hyperresearch_dir / "templates" / "note.md"
        template_path.write_text(
            "---\n"
            "title: \"{{ title }}\"\n"
            "id: \"{{ id }}\"\n"
            "tags: []\n"
            "status: draft\n"
            "type: note\n"
            "created: {{ created }}\n"
            "---\n\n"
            "# {{ title }}\n\n"
        )

        # Inject the agent docs (CLAUDE.md by default) at vault root
        from hyperresearch.core.agent_docs import inject_agent_docs
        for platform in platforms:
            inject_agent_docs(root, platform=platform)

        return vault

    @staticmethod
    def discover(start: Path | None = None) -> Vault:
        """Walk up from start (default: cwd) to find a vault root."""
        current = (start or Path.cwd()).resolve()
        while True:
            if (current / HYPERRESEARCH_DIR).is_dir():
                return Vault(current)
            parent = current.parent
            if parent == current:
                break
            current = parent
        raise VaultError(
            "No hyperresearch vault found. Run 'hyperresearch init' to create one."
        )

    def auto_sync(self) -> None:
        """Run an incremental sync if auto_sync is enabled."""
        if not self.config.auto_sync:
            return
        from hyperresearch.core.sync import compute_sync_plan, execute_sync

        plan = compute_sync_plan(self)
        if plan.to_add or plan.to_update or plan.to_delete:
            execute_sync(self, plan)
