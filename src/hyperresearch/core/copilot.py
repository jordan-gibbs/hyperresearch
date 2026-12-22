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
tools, only `edit` (create + modify), so the patcher and polish auditor cannot
be tool-locked to modifying existing files. The preamble below turns that lock
into an instruction instead.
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
