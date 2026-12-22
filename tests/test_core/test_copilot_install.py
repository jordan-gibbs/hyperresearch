"""Copilot CLI install plumbing: agent frontmatter translation and the .github/ install tree."""

from __future__ import annotations

import json

import yaml

from hyperresearch.core import copilot
from hyperresearch.core.agent_docs import inject_agent_docs
from hyperresearch.core.codex import split_frontmatter
from hyperresearch.core.hooks import install_global_hooks, install_hooks, installed_platforms
from hyperresearch.core.platforms import PLATFORMS, resolve_targets

EXPECTED_COPILOT_AGENTS = {
    "hyperresearch-fetcher.agent.md",
    "hyperresearch-loci-analyst.agent.md",
    "hyperresearch-depth-investigator.agent.md",
    "hyperresearch-source-analyst.agent.md",
    "hyperresearch-corpus-critic.agent.md",
    "hyperresearch-dialectic-critic.agent.md",
    "hyperresearch-depth-critic.agent.md",
    "hyperresearch-width-critic.agent.md",
    "hyperresearch-instruction-critic.agent.md",
    "hyperresearch-patcher.agent.md",
    "hyperresearch-polish-auditor.agent.md",
    "hyperresearch-readability-recommender.agent.md",
    "hyperresearch-draft-orchestrator.agent.md",
    "hyperresearch-synthesizer.agent.md",
    "hyperresearch-cite-checker.agent.md",
}

COPILOT_TOOL_NAMES = {"shell", "read", "edit", "web", "agent"}


def test_copilot_tools_translate_and_dedupe():
    assert copilot.copilot_tools(["Bash", "Read", "Write", "Edit", "WebSearch", "WebFetch"]) == [
        "shell",
        "read",
        "edit",
        "web",
    ]
    assert copilot.copilot_tools(["Task", "ToolSearch", "mcp__x__y"]) == ["agent"]


def test_target_all_excludes_copilot():
    assert "copilot" in PLATFORMS
    assert resolve_targets("all") == ["claude", "codex"]
    assert resolve_targets("copilot") == ["copilot"]


def test_install_writes_github_tree(tmp_path):
    install_hooks(tmp_path, platform="copilot")

    agents = {p.name for p in (tmp_path / ".github" / "agents").glob("*.agent.md")}
    assert agents == EXPECTED_COPILOT_AGENTS
    assert (tmp_path / ".github" / "skills" / "hyperresearch" / "SKILL.md").is_file()
    steps = list((tmp_path / ".github" / "skills").glob("hyperresearch-*/SKILL.md"))
    assert len(steps) >= 16
    # Nothing leaks into the Claude or Codex locations.
    assert not (tmp_path / ".claude").exists()
    assert not (tmp_path / ".codex").exists()
    assert installed_platforms(tmp_path) == ["copilot"]


def test_agents_get_copilot_tools(tmp_path):
    install_hooks(tmp_path, platform="copilot")
    for path in (tmp_path / ".github" / "agents").glob("*.agent.md"):
        meta, _ = split_frontmatter(path.read_text(encoding="utf-8"))
        assert meta["name"] == path.name.removesuffix(".agent.md")
        assert meta["description"]
        assert "model" not in meta
        tools = set(meta["tools"])
        assert tools and tools <= COPILOT_TOOL_NAMES, (path.name, tools)

    fetcher, _ = split_frontmatter(
        (tmp_path / ".github" / "agents" / "hyperresearch-fetcher.agent.md").read_text("utf-8")
    )
    assert {"shell", "web"} <= set(fetcher["tools"])


def test_edit_only_role_gets_discipline_note(tmp_path):
    install_hooks(tmp_path, platform="copilot")
    text = (tmp_path / ".github" / "agents" / "hyperresearch-patcher.agent.md").read_text("utf-8")
    assert "Tool discipline" in text
    # Frontmatter stays valid YAML after the preamble is added.
    yaml.safe_load(text.split("---")[1])


def test_templates_render_claude_style_not_codex(tmp_path):
    install_hooks(tmp_path, platform="copilot")
    entry = (tmp_path / ".github" / "skills" / "hyperresearch" / "SKILL.md").read_text("utf-8")
    assert ".hyperresearch/codex/steps" not in entry


def test_reinstall_is_idempotent_and_prunes_only_ours(tmp_path):
    install_hooks(tmp_path, platform="copilot")
    agents_dir = tmp_path / ".github" / "agents"
    stale = agents_dir / "hyperresearch-retired.agent.md"
    stale.write_text("---\nname: x\n---\n<!-- rendered from profile full -->\n", "utf-8")
    mine = agents_dir / "hyperresearch-mine.agent.md"
    mine.write_text("---\nname: mine\n---\nhand-written\n", "utf-8")

    actions = install_hooks(tmp_path, platform="copilot")

    assert not stale.exists()
    assert mine.exists()
    assert [a for a in actions if "pruned" not in a] == []


def test_global_install_skips_step_skills(tmp_path):
    install_global_hooks(tmp_path, platform="copilot")
    assert (tmp_path / ".github" / "skills" / "hyperresearch" / "SKILL.md").is_file()
    assert not list((tmp_path / ".github" / "skills").glob("hyperresearch-*"))
    assert len(list((tmp_path / ".github" / "agents").glob("*.agent.md"))) == 15


def test_docs_go_to_copilot_instructions(tmp_path):
    inject_agent_docs(tmp_path, platform="copilot")
    text = (tmp_path / ".github" / "copilot-instructions.md").read_text("utf-8")
    assert ".github/agents/hyperresearch-*.agent.md" in text
    assert not (tmp_path / "CLAUDE.md").exists()


def test_install_writes_hooks_file_idempotently(tmp_path):
    install_hooks(tmp_path, hpr_path="/opt/hpr", platform="copilot")
    hooks_path = tmp_path / ".github" / "hooks" / "hyperresearch.json"
    config = json.loads(hooks_path.read_text("utf-8"))
    assert config["version"] == 1
    stop = config["hooks"]["agentStop"][0]
    guard = config["hooks"]["preToolUse"][0]
    assert "/opt/hpr run stop-gate --target copilot" in stop["bash"]
    assert "/opt/hpr run copilot-guard" in guard["bash"]
    # A failing preToolUse hook denies the call, so launch failures are swallowed.
    assert guard["bash"].endswith("|| true")
    assert guard["powershell"].endswith("exit 0")

    actions = install_hooks(tmp_path, hpr_path="/opt/hpr", platform="copilot")
    assert not [a for a in actions if "hooks" in a]


def test_install_leaves_foreign_hooks_file_alone(tmp_path):
    hooks_path = tmp_path / ".github" / "hooks" / "hyperresearch.json"
    hooks_path.parent.mkdir(parents=True)
    hooks_path.write_text('{"version": 1, "hooks": {}}', "utf-8")

    actions = install_hooks(tmp_path, platform="copilot")

    assert hooks_path.read_text("utf-8") == '{"version": 1, "hooks": {}}'
    assert any("NOT installed" in a for a in actions)


def test_guard_denies_create_for_edit_only_roles():
    deny = copilot.guard_decision(
        {"toolName": "create", "agentType": "hyperresearch-patcher", "toolArgs": {}}
    )
    assert deny and deny["permissionDecision"] == "deny"
    # Claude-style field names are accepted too.
    assert copilot.guard_decision(
        {"tool_name": "create", "agent_type": "hyperresearch-polish-auditor"}
    )
    # Edits, other roles and the main agent are untouched.
    assert copilot.guard_decision({"toolName": "edit", "agentType": "hyperresearch-patcher"}) is None
    assert copilot.guard_decision({"toolName": "create", "agentType": "hyperresearch-synthesizer"}) is None
    assert copilot.guard_decision({"toolName": "create"}) is None


def test_guard_reminds_about_vault_before_web_tools():
    web = {"toolName": "web_fetch", "agentType": "hyperresearch-fetcher"}
    out = copilot.guard_decision(web, hpr_path="/opt/hpr", has_vault=True)
    assert out and "/opt/hpr search" in out["additionalContext"]
    assert copilot.guard_decision(web, has_vault=False) is None
    assert copilot.guard_decision({"toolName": "shell"}, has_vault=True) is None


def test_stop_gate_points_copilot_at_skill_file(tmp_vault):
    from hyperresearch.core.codex import stop_gate_decision
    from hyperresearch.core.runs import init_run, set_step

    init_run(tmp_vault, "gate-run")
    set_step(tmp_vault, "gate-run", "1", "done")
    decision = stop_gate_decision(tmp_vault, platform="copilot")
    assert decision and decision["decision"] == "block"
    assert ".github/skills/hyperresearch-2-width-sweep/SKILL.md" in decision["reason"]
