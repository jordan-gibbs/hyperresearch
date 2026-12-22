"""GitHub Copilot CLI translation layer — agent frontmatter and tool names.

Copilot CLI uses the Claude Code layout: skills are folders with a SKILL.md that
the `skill` tool loads, and custom agents are markdown files with YAML
frontmatter spawned by the `task` tool. Only the agent frontmatter differs.

Copilot reads the `tools:` list in Copilot's own vocabulary (`read`, `edit`,
`shell`, `web`, `agent`, ...). Claude Code names it does not know (`Bash`,
`WebSearch`, ...) are silently dropped, which left every subagent without a
shell. This module rewrites the frontmatter of a rendered Claude agent so the
`tools:` line means the same thing on Copilot, and drops fields Copilot does
not read (it warns about them).

What stays weaker than on Claude Code: Copilot has no separate Write and Edit
tools, only `edit` (create + modify). The patcher and polish auditor are held
to modifying existing files by a preToolUse hook (see `guard_decision`); the
synthesizer and recommender lock is only the instruction below, as on Codex.
"""

from __future__ import annotations

import yaml

from hyperresearch.core.codex import parse_tools, split_frontmatter

# Claude Code tool name (lowercased) -> Copilot tool alias. Anything missing
# (ToolSearch, browser tools) has no Copilot equivalent and is dropped.
COPILOT_TOOL_ALIASES: dict[str, str] = {
    "bash": "shell",
    "read": "read",
    "write": "edit",
    "edit": "edit",
    "task": "agent",
    "websearch": "web",
    "webfetch": "web",
}

# Frontmatter keys Copilot reads that we carry over. `model` is dropped on
# purpose: Claude model nicknames (sonnet, opus) are not Copilot model ids, so
# subagents inherit the session model instead.
_KEPT_FIELDS = ("name", "description")


def copilot_tools(claude_tools: list[str]) -> list[str]:
    """Claude `tools:` names -> de-duplicated Copilot aliases, in order."""
    out: list[str] = []
    for tool in claude_tools:
        alias = COPILOT_TOOL_ALIASES.get(tool.strip().lower())
        if alias and alias not in out:
            out.append(alias)
    return out


def copilot_tool_discipline(claude_tools: list[str]) -> str:
    """Instruction-level rules standing in for the Read/Write/Edit split.

    Copilot's `edit` tool both creates and modifies files, so a role the
    Claude install locks to Edit-only (patcher, polish auditor) or Write-only
    (synthesizer, recommender) is held to that by instruction.
    """
    have = {t.strip().lower() for t in claude_tools}
    if "edit" in have and "write" not in have:
        return (
            "**Tool discipline.** You may only make surgical edits to the files "
            "your task names (the report and its pre-stubbed log). Never create, "
            "delete, rename, or wholesale rewrite a file — replacing a whole file "
            "is regeneration, which this role forbids.\n\n"
        )
    if "write" in have and "edit" not in have:
        return (
            "**Tool discipline.** You may create or overwrite only the output "
            "files your task names. Never hand-edit a file another stage owns — in "
            "particular, never patch a report or draft you were given as input.\n\n"
        )
    return ""


def agent_markdown_to_copilot(rendered: str) -> str:
    """Rewrite one rendered Claude markdown agent as a Copilot `.agent.md`.

    `rendered` is the agent prompt after template rendering, provenance header
    included. Returns frontmatter (name, description, translated tools) plus the
    unchanged body, with the tool-discipline note prepended where it applies.
    """
    meta, body = split_frontmatter(rendered)
    name = str(meta.get("name", "")).strip()
    if not name:
        raise ValueError("agent frontmatter has no name")
    claude_tools = parse_tools(meta.get("tools"))

    front: dict[str, object] = {k: meta[k] for k in _KEPT_FIELDS if k in meta}
    front["description"] = " ".join(str(front.get("description", "")).split())
    front["tools"] = copilot_tools(claude_tools)

    dumped = yaml.safe_dump(front, sort_keys=False, width=10_000, allow_unicode=True)
    return f"---\n{dumped}---\n{copilot_tool_discipline(claude_tools)}{body.lstrip(chr(10))}"


# ---------------------------------------------------------------------------
# Hooks (`.github/hooks/hyperresearch.json`)
# ---------------------------------------------------------------------------

HOOKS_FILE = ".github/hooks/hyperresearch.json"
GUARD_SUBCOMMAND = "run copilot-guard"
STOP_GATE_COMMAND = "run stop-gate --target copilot"

# Roles the Claude install tool-locks to Read+Edit (no Write): they may modify
# existing files but never create one. Copilot's `edit` tool also creates, so
# the lock is enforced by denying the `create` tool for these agents.
EDIT_ONLY_AGENTS = frozenset({"hyperresearch-patcher", "hyperresearch-polish-auditor"})


def _hook_command(hpr_path: str, subcommand: str) -> str:
    exe = hpr_path.replace("\\", "/")
    if any(ch.isspace() for ch in exe):
        exe = f'"{exe}"'
    return f"{exe} {subcommand}"


def build_hooks_config(hpr_path: str) -> dict:
    """The hook file the installer owns: stop gate plus the subagent tool lock.

    Each entry carries both shells: Copilot picks `powershell` on Windows and
    `bash` elsewhere. A failing preToolUse hook denies the tool call, and the
    file is usually committed, so a checkout without hyperresearch on the
    path must not lose every tool: both commands swallow launch failures.
    """

    def entry(subcommand: str) -> dict:
        cmd = _hook_command(hpr_path, subcommand)
        return {
            "type": "command",
            "bash": f"{cmd} || true",
            "powershell": f"try {{ & {cmd} }} catch {{ }}; exit 0",
        }

    guard = f"{GUARD_SUBCOMMAND} --hpr {_hook_command(hpr_path, '').strip()}"
    return {
        "version": 1,
        "hooks": {
            "agentStop": [entry(STOP_GATE_COMMAND)],
            "preToolUse": [entry(guard)],
        },
    }


WEB_TOOLS = frozenset({"web_fetch", "web_search", "webfetch", "websearch"})


def vault_reminder(hpr_path: str) -> str:
    """The Claude Code hook's reminder: check the vault before going to the web."""
    return "\n".join([
        "HYPERRESEARCH: A research knowledge base exists in this project.",
        "",
        "BEFORE searching the web, check existing research:",
        f'  {hpr_path} search "<your query>" -j',
        "",
        "DO NOT use web_fetch for source pages. Use hyperresearch fetch instead:",
        f'  {hpr_path} fetch "<url>" --tag <topic> -j',
        "It runs a real headless browser, saves full content + screenshot, and "
        "indexes for future sessions.",
        "",
        "After fetching, READ the content and FOLLOW LINKS to primary sources. Keep "
        "fetching until you have the real sources, not just summaries.",
        "",
        "For multiple URLs, use subagents to fetch in parallel.",
    ])


def guard_decision(payload: dict, hpr_path: str = "hyperresearch", has_vault: bool = False) -> dict | None:
    """PreToolUse output: deny file creation by the edit-only roles, remind on web tools.

    Works on both field spellings Copilot sends (`toolName`/`agentType` and the
    Claude-style `tool_name`/`agent_type`). The main agent has no agent type
    and is never restricted. The vault reminder mirrors the Claude Code hook
    and is sent only when the project has a vault.
    """
    agent = payload.get("agentType") or payload.get("agent_type")
    tool = str(payload.get("toolName") or payload.get("tool_name") or "").lower()
    if agent in EDIT_ONLY_AGENTS and tool in ("create", "write"):
        return {
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                f"{agent} may only make surgical edits to existing files; it may not "
                "create files. Edit the file your task names instead."
            ),
        }
    if has_vault and tool in WEB_TOOLS:
        return {"additionalContext": vault_reminder(hpr_path)}
    return None
