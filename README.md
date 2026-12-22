<img width="1280" height="400" alt="hyperresearch: Research built on evidence. It searches the web, scholarly papers, SEC filings, clinical trials, economic data and more. It checks the citations and keeps every source, so each run builds on the last." src="https://raw.githubusercontent.com/jordan-gibbs/hyperresearch/main/assets/readme-hero.png" />

<h3 align="center">The Most Powerful Deep Research Harness: a deep research skill for Claude Code and OpenAI Codex</h3>

<p align="center">
  <a href="https://pypi.org/project/hyperresearch/"><img src="https://img.shields.io/pypi/v/hyperresearch" alt="PyPI version"></a>
  <a href="https://pypi.org/project/hyperresearch/"><img src="https://img.shields.io/pypi/pyversions/hyperresearch" alt="Python 3.11+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/jordan-gibbs/hyperresearch" alt="License: MIT"></a>
  <a href="https://github.com/jordan-gibbs/hyperresearch"><img src="https://img.shields.io/github/stars/jordan-gibbs/hyperresearch?style=social" alt="GitHub stars"></a>
</p>
<p align="center">
  <a href="#install"><img src="https://img.shields.io/badge/Claude%20Code-supported-D97757" alt="Works in Claude Code"></a>
  <a href="#codex"><img src="https://img.shields.io/badge/OpenAI%20Codex-supported-10A37F" alt="Works in OpenAI Codex"></a>
  <a href="https://hyperresearch.ai/?utm_source=github&utm_medium=readme"><img src="https://img.shields.io/badge/Hosted-hyperresearch.ai-4F46E5" alt="Hosted at hyperresearch.ai"></a>
</p>

---

**Hyperresearch turns Claude Code into a deep research agent, and it runs in OpenAI Codex too. Its hosted version, Hyperresearch Deep, is #1 on the DRACO deep research benchmark at 77.7 (10 tasks), ahead of Claude Research, ChatGPT, Gemini and Perplexity.** A tier-adaptive 16-step pipeline takes one prompt and produces an adversarially-audited report with full source provenance. Every source it reads lands in a persistent, searchable vault, so each session starts smarter than the last.

<p align="center">
  <img src="assets/how-it-works.gif" alt="hyperresearch in Claude Code: /hyperresearch splits the question, gathers 214 sources from web, OpenAlex, Crossref, SEC EDGAR, FRED and CORE into research/notes, cite-checks every claim and fixes the unsupported one, then writes the final cited report" width="780">
</p>

**Don't want to run it locally?** [Hyperresearch](https://hyperresearch.ai/?utm_source=github&utm_medium=readme) is the hosted version: the same pipeline, with no Claude Code or Codex install needed, plus a REST API, a remote MCP server and a citation-verification API.

> [!NOTE]
> **New: hyperresearch runs on OpenAI Codex.** One command installs the full pipeline for Codex: entry skill, step procedures, the subagent roster as Codex custom agents, and a Stop hook that keeps Codex from skipping steps. Same vault, same ship gate as on Claude Code.
>
> ```bash
> pip install hyperresearch && hyperresearch install . --target codex
> codex --sandbox workspace-write -c sandbox_workspace_write.network_access=true   # then: $hyperresearch <question>
> ```
>
> Codex support ships in the next PyPI release; until then install from GitHub with `pip install git+https://github.com/jordan-gibbs/hyperresearch`. Details and what differs on Codex: [Codex](#codex).

<p align="center">
  <a href="https://hyperresearch.ai/benchmarks/draco?utm_source=github&utm_medium=readme"><img src="assets/draco-board.svg" alt="DRACO deep research benchmark, 10 tasks, same judge: Hyperresearch Deep 77.7 is #1, ahead of Claude Research (Opus) 73.0, Parallel Ultra 61.5, You.com Research 60.1, Perplexity Deep Research 57.8, Valyu DeepResearch Heavy 57.2, ChatGPT Deep research 55.2 and Gemini Deep Research 54.7" width="780"></a>
</p>

## See a sample report

Read a full report before you install anything. These are unedited Deep runs from the hosted version, and you don't need to log in:

- [Toast vs Square vs Clover](https://hyperresearch.ai/samples/restaurant-pos-competitor-analysis?utm_source=github&utm_medium=readme): a restaurant POS competitor analysis, built mostly from SEC filings (241 sources)
- [Buying a $2M HVAC business](https://hyperresearch.ai/samples/buying-an-hvac-business?utm_source=github&utm_medium=readme): multiples, SBA loans and diligence (213 sources)
- [System 1 Decision Models](https://reports.hyperresearch.ai/s/ux3kUa7cm8SkK6Yui87k86Op9A0RQ_5g1Uoh2phjegc) (259 sources)
- [Snowflake vs Databricks](https://hyperresearch.ai/samples/snowflake-vs-databricks?utm_source=github&utm_medium=readme): a costed first year for a 2,000-person AWS buyer, from filings and both rate cards (259 sources)

These are the same kind of hosted Deep runs that put Hyperresearch at #1 on DRACO, at 77.7 (10 tasks). Our Finance, Academic and Law reports were produced by our current Deep writer from the research each task's run collected. Method and per-task scores are on the [benchmark page](https://hyperresearch.ai/benchmarks/draco?utm_source=github&utm_medium=readme).

## Why it wins

- **250+ sources in a single run.** The `premier` scale profile targets 100–130 in the width sweep alone; citation chasing and gap-fill fetches more than double what actually lands in the corpus.
- **Every citation is verified before the report ships.** A skeptical cite-checker audits whether each cited source actually supports its sentence. Hallucinated quotes and unacknowledged retractions are hard blocks at the gate.
- **Syndication doesn't count as consensus.** An independence audit clusters derivative copies, so five reprints of one press release argue with the weight of one source.
- **Adversarial by construction.** Four critics attack every draft in parallel, and a tool-locked patcher can only apply surgical edits. It physically cannot rewrite the report.
- **Eight scholarly sources, one query.** `hpr scholar search` hits OpenAlex, Crossref, CORE, DOAB, ClinicalTrials.gov, SEC EDGAR and FRED through one client layer and returns a single list deduplicated by DOI and title. Books, trials and filings come back alongside papers, each tagged so the pipeline knows which is which. The humanities and social sciences are covered on purpose, not as an afterthought.
- **Paywalled papers get read, not skimmed.** A closed paper normally enters a vault as a 1,500-character abstract that the report then cites as though it had been read. Hyperresearch asks Unpaywall, Europe PMC and CORE for a legal open-access copy and stores the full text instead, even when the publisher blocks the fetch outright. Every substitution is disclosed in the note, the frontmatter, and the CLI output.
- **Nothing is thrown away.** Every source lands in a searchable markdown-plus-SQLite vault that your next session reuses before it fetches anything new.
- **Crashed runs resume.** Each run keeps a manifest; `run resume` picks up at the exact step where it died.
- **Scales from 30 minutes to a dissertation.** Bounded queries auto-route to a 5-step fast path. Opt-in dissertation runs (experimental) write 25K–80K words across chapters, from 300–450 sources.

Browse the vault by DOI, venue, citation count, retraction status, or retrieved
manuscript version with [scholarly metadata filters](docs/source-search.md).

## Install

Works in **Claude Code**, **OpenAI Codex** and **GitHub Copilot CLI**: same pipeline, same vault.

```bash
cd your-project
pip install hyperresearch

hyperresearch install                    # Claude Code, then: /hyperresearch <anything>
hyperresearch install . --target codex   # OpenAI Codex, then: $hyperresearch <anything>
hyperresearch install . --target copilot # GitHub Copilot CLI, then: /hyperresearch <anything>
```

`--target all` installs Claude Code and Codex side by side (Copilot is opt-in). Codex sessions need write access and network, [see below](#codex); Copilot notes are in [GitHub Copilot CLI](#github-copilot-cli).

Prefer a plugin or a single skill? Each route below installs one bootstrap skill, `deep-research`, that sets the pipeline up in the current project on first use. It still needs `pip install hyperresearch`.

| | Claude Code | OpenAI Codex |
|---|---|---|
| **Plugin** | `/plugin marketplace add jordan-gibbs/hyperresearch`<br>`/plugin install hyperresearch@hyperresearch` | `codex plugin marketplace add jordan-gibbs/hyperresearch`<br>`codex plugin add hyperresearch@hyperresearch` |
| **Skill** ([skills.sh](https://skills.sh)) | `npx skills add jordan-gibbs/hyperresearch -a claude-code` | `npx skills add jordan-gibbs/hyperresearch -a codex` |
| **Invoke** | `/hyperresearch:deep-research <question>` (plugin)<br>`/deep-research <question>` (skill) | `$hyperresearch:deep-research <question>` (plugin)<br>`$deep-research <question>` (skill) |

Or just ask for deep research in plain words; the skill triggers on its description.

> Python 3.11–3.14.
>
> Power users: `hyperresearch install --global` makes `/hyperresearch` reachable from every Claude Code session anywhere, at the cost of ~15 lines in every session's system reminder. Per-project install (above) keeps unrelated CC sessions clean.

### The bootstrap skill

The repo is a Claude Code plugin marketplace, a Codex plugin marketplace, and a skills.sh source, and all three ship the same skill, `deep-research`. It checks for the `hyperresearch` CLI, runs `hyperresearch install` for the agent it is running in (`--target codex` under Codex), and hands off to the pipeline. The pipeline itself still comes from the Python package.

If Claude Code does not pick up the newly installed skills and subagents, restart it in the same directory and run `/hyperresearch <question>`. Codex discovers skills at session start, so on first use the bootstrap reads the freshly installed entry skill directly; later sessions can start with `$hyperresearch <question>`.

### Codex

The same pipeline runs on the [OpenAI Codex CLI](https://github.com/openai/codex).

```bash
cd your-project
pip install hyperresearch && hyperresearch install . --target codex
```

This installs the entry skill at `.agents/skills/hyperresearch/`, the step procedures under `.hyperresearch/codex/steps/`, the subagents as custom agents in `.codex/agents/`, a Stop hook in `.codex/hooks.json`, and a short block in `AGENTS.md`. `--target all` installs the Claude Code and Codex versions side by side. `--global --target codex` puts the entry skill in `~/.agents/skills/` and the agents in `~/.codex/agents/`.

Research needs to write files and reach the network, and Codex allows neither by default. Start the session with both enabled, then invoke the skill:

```bash
codex --sandbox workspace-write -c sandbox_workspace_write.network_access=true
# then, in the session:
$hyperresearch <anything>

# non-interactive:
codex exec --sandbox workspace-write -c sandbox_workspace_write.network_access=true \
  --dangerously-bypass-hook-trust "\$hyperresearch <anything>"
```

You pass these as flags; hyperresearch never edits your Codex config. `codex exec` cannot ask you to trust the project's hooks, so without `--dangerously-bypass-hook-trust` the Stop hook below does not run. Only pass it for hooks you have read (`.codex/hooks.json`).

Subagents inherit the session's model. To pin a model per role, add a `codex_models` override to a profile in `.hyperresearch/config.toml` and re-run `hyperresearch install . --target codex`:

```toml
[profile.full]
codex_models = { fetcher = "gpt-5.4-mini", critics = "gpt-5.5" }
```

What is different on Codex:

- **No browser lane.** Codex has no Claude-in-Chrome equivalent, so fetches blocked by a login wall or bot wall stay in the escalation queue, and the final message lists them for you.
- **Tool locks are instructions, not enforcement.** Codex custom agents have no per-agent tool allowlist. The patcher and polish auditor are told to make surgical edits only, but nothing stops them from doing more.
- **A Stop hook guards the pipeline.** `hyperresearch run stop-gate` blocks the session from ending while the newest run is mid-pipeline, so Codex cannot quietly answer inline and stop. Codex runs a project's hooks only after you trust them.

### GitHub Copilot CLI

The same pipeline runs on the [GitHub Copilot CLI](https://docs.github.com/copilot/concepts/agents/about-copilot-cli). Copilot uses the Claude Code layout under `.github/`, so the prompts are shared with Claude Code.

```bash
pip install hyperresearch && hyperresearch install . --target copilot
copilot          # then: /hyperresearch <question>
```

This installs the entry skill and the 18 step skills in `.github/skills/`, the subagents as `.github/agents/hyperresearch-*.agent.md`, a block in `.github/copilot-instructions.md`, and the hooks in `.github/hooks/hyperresearch.json`. Research needs the shell and the network; for `copilot -p` add `--trust-folder --allow-all-tools --allow-all-urls`.

What is different on Copilot CLI:

- **Agent tools are translated.** Copilot ignores Claude tool names such as `Bash` and `WebSearch`, which would leave every subagent without a shell. The installer rewrites each agent's `tools:` to Copilot's names (`shell`, `read`, `edit`, `web`, `agent`) and drops the `model:` field, so subagents run on the session's model.
- **No browser lane.** Same as Codex: blocked fetches stay in the escalation queue and are listed for you.
- **A Stop hook guards the pipeline**, as on Codex: `hyperresearch run stop-gate --target copilot` blocks the session from ending while the newest run is mid-pipeline. `HYPERRESEARCH_STOP_GATE=0` disables it. (Claude Code has no stop gate.)
- **The patcher and polish-auditor lock is enforced.** Claude Code gives them `Read, Edit` only. Copilot's single `edit` tool also creates files, so a `preToolUse` hook denies the `create` tool for those two agents. The synthesizer and recommender (`Read, Write` on Claude Code) are held to their role by instruction only, as on Codex.
- **The vault-check reminder is kept.** Claude Code's PreToolUse hook reminds agents to search the vault before the web; the same `preToolUse` hook sends that reminder (`additionalContext`) before `web_fetch`, for the main agent and for subagents.
- **Hooks need a trusted folder, and `--yolo` bypasses the lock.** Copilot loads repo hooks only from a trusted folder (accept the prompt, or pass `--trust-folder` for one `-p` session). `--yolo` and `COPILOT_ALLOW_ALL=true` skip hooks for subagent tool calls, so the lock is not enforced there. The hook never fails the tool call if `hyperresearch` is missing from the machine.
- **Not in `--target all`**, because it writes under `.github/`.

### Community ports

Other people maintain ports of the pipeline to other agent runtimes. They live in their own repositories, and their maintainers keep them in sync with upstream, so file issues about them there.

- **[Meta Muse](https://github.com/vanceingalls/hyperresearch-muse)** by [@vanceingalls](https://github.com/vanceingalls). A self-contained skill folder that runs server-side in Muse, so runs work from mobile. Muse skills cannot ship the CLI, SQLite vault or Stop hook, so it keeps state in a JSON manifest and a shared notes folder instead.

---

## The 16-step research pipeline

The entry skill is a thin router. It pins down the canonical research query, then invokes one step skill per phase via Claude Code's `Skill` tool (on Codex, it reads one step file per phase from `.hyperresearch/codex/steps/`). Each step's procedure loads into context only when that step actually runs. That's what stops a long pipeline from quietly dropping steps as its context rots.

| # | Step | What it does | Tiers |
|---|---|---|---|
| 1 | Decompose | Canonical query → atomic items + coverage matrix + tier classification | all |
| 1.5 | Chapter partition | Group atomic items into 4–10 chapters; steps 2–10 then loop per chapter | dissertation |
| 2 | Width sweep | Multi-perspective search plan + parallel fetcher waves | all |
| 3 | Contradiction graph | Pair contradictions across the corpus into ranked clusters | full |
| 4 | Loci analysis | Two parallel loci-analysts → scored loci with source budgets | full |
| 5 | Depth investigation | K parallel depth-investigators → interim notes with committed positions | full |
| 6 | Cross-locus reconcile | Reconcile committed positions → comparisons.md | full |
| 7 | Source tensions | Extract expert disagreements → source-tensions.json | full |
| 8 | Corpus critic | "What source would overturn this?" + targeted gap-fill fetch | full |
| 9 | Evidence digest | Top claims + verbatim quotes → evidence-digest.md | full |
| 10 | Triple draft | Per-angle source curation + 3 parallel draft sub-orchestrators (light: single draft) | all |
| 11 | Synthesize | Plan + outline + spawn synthesizer subagent → final_report.md | full |
| 12 | Critics | 4 adversarial critics in parallel → findings JSONs | full |
| 13 | Gap-fetch | Targeted fetch wave for critic-identified vault gaps | full |
| 14 | Patcher | Surgical Edit hunks applied to draft (tool-locked Read+Edit) | full |
| 14.5 | Cite-check | Verify citation-sentence bindings; skeptical LLM spot-check; second surgical patch pass | full |
| 15 | Polish | Hygiene + filler pass (tool-locked Read+Edit subagent) | all |
| 16 | Readability audit | Recommender writes JSON suggestions; orchestrator selectively applies | all |

### Tiers and gears: the two scale levers

**Tiers** route per query. Step 1 auto-classifies `light` vs `full`. `dissertation` is opt-in only; ask for it in your prompt. It is experimental: its length, read-budget and citation targets are configured but not yet wired in ([#103](https://github.com/jordan-gibbs/hyperresearch/issues/103)).

| Tier | What runs | Typical time |
|---|---|---|
| `light` | bounded factual queries, surveys, comparisons: 1 → 2 → 10 → 15 → 16 | ~30–40 min |
| `full` (default) | deep argumentative analysis with adversarial review: all 16 steps + cite-check | ~1.5–2.5 h at `full` gear |
| `dissertation` (experimental) | chaptered mega-runs: 300–450 sources across 4–10 chapters, 25K–80K words | ~4–8 hours |

**Gears** set the scale of the standard pipeline: the source targets, depth budgets, and word targets rendered into the step skills.

```bash
hyperresearch profile list           # all profiles + descriptions + current gear
hyperresearch profile use premier    # 100–130 sources, doubled depth budget (~3–5 h)
hyperresearch profile use full       # back to the 55–80-source baseline
```

The gear persists per project and survives reinstalls. Custom gears: define `[profile.<name>]` in `.hyperresearch/config.toml` (any knob: source targets, loci caps, draft counts, word targets, per-agent models) and `profile use <name>`.

### Run levers: what voice the report is written in

Tiers and gears set how much work happens. Levers set what kind of report comes out, and step 1 picks them from your prompt's verb shape. An explicit directive in your prompt always wins.

| Lever | Values | What changes |
|---|---|---|
| `register` | `teach` / `survey` / `analyze` / `advocate` | "Teach me X" gets a pedagogical explainer; "what's the landscape" gets a map of the field with no verdict; `analyze` (the default) gets the evaluative argument; `advocate` defends one named thesis |
| `domain_notes` | freeform | Sourcing strategy, evidence norms, recency window for the field in question |
| `inference_depth` | `surface` / `standard` / `deep` | The rabbithole dial. Step 4 can upgrade it after seeing what the corpus actually holds |

The levers render into role-scoped shim files that spawn templates paste verbatim into subagent prompts, so the critics move with the register instead of undoing it. In `survey` register the dialectic critic flags unfair representation rather than missing commitment, and the polish auditor stops striking hedges. In `advocate` all of them tighten instead.

The cite-checker and the ship gate receive no shim at all. Verification never softens by mode.

```bash
hyperresearch levers set <tag> inference_depth=deep --rerender   # go deeper mid-run
hyperresearch run status -j                                      # see what step 1 chose
```

### The two load-bearing principles

1. **Patch, never regenerate.** After step 11 produces the synthesized report (or step 10 for light tier), the only modifications are surgical Edit hunks. The patcher and polish auditor are tool-locked to `[Read, Edit]` at the Claude Code allowlist level so they physically cannot Write a new draft (on Codex this lock is an instruction, not enforcement). Per-hunk caps make "just rewrite it" mechanically impossible. Critic findings that don't fit a small hunk escalate as structural issues.

2. **Canonical research query is gospel.** The verbatim user prompt is persisted to `research/runs/<vault_tag>/query.md` once and re-read by every subsequent step and every spawned subagent. Wrapper requirements (save paths, citation format, terminal sections) are a separate contract.

### Subagent roster

Models are profile config, not hardcode. The table shows the shipped defaults, and you can override any of them in `.hyperresearch/config.toml`: `[profile.full]` with `models = { fetcher = "haiku" }` swaps every fetcher to Haiku on the next install or `profile use`.

| Agent | Default model | Role |
|---|---|---|
| `hyperresearch-fetcher` | Sonnet | URL fetching via crawl4ai; runs 8–12 in parallel per wave |
| `hyperresearch-source-analyst` | Sonnet | End-to-end digest of any single long source >5000 words |
| `hyperresearch-loci-analyst` | Sonnet | Reads the width corpus, returns 1–8 depth loci with rationale |
| `hyperresearch-depth-investigator` | Sonnet | Investigates one locus, writes one interim note with a committed position |
| `hyperresearch-corpus-critic` | Sonnet | "What source would overturn the current direction?" pre-draft gap analysis |
| `hyperresearch-draft-orchestrator` | Opus | One per draft angle; reads its curated source list and writes one draft |
| `hyperresearch-synthesizer` | Opus | Reads all 3 drafts, writes the final report (two-pass write, Read+Write locked) |
| `hyperresearch-dialectic-critic` | Opus | Counter-evidence the draft missed |
| `hyperresearch-depth-critic` | Opus | Shallow spots interim notes could fill |
| `hyperresearch-width-critic` | Opus | Topical corners the corpus supports but the draft ignores |
| `hyperresearch-instruction-critic` | Opus | Structural mismatches against the prompt's atomic items |
| `hyperresearch-patcher` | Opus | Tool-locked `[Read, Edit]`. Applies critic findings as surgical Edit hunks |
| `hyperresearch-cite-checker` | Sonnet | Skeptically verifies sampled citation-sentence bindings before ship |
| `hyperresearch-polish-auditor` | Opus | Tool-locked `[Read, Edit]`. Cuts filler, strips hygiene leaks |
| `hyperresearch-readability-recommender` | Opus | Writes JSON suggestions for paragraph rhythm and list/table conversion |
| `hyperresearch-browser-fetcher` | Sonnet | Drains the escalation queue by driving your real Chrome (Claude-in-Chrome) |

---

## The vault: persistent, searchable, compounding

Most deep research harnesses are one-shot: report out, everything else discarded. Hyperresearch keeps what it reads. Every fetched source lands in a SQLite-indexed vault that future sessions search before they fetch.

```bash
hyperresearch search "ion-trap gate fidelity" -j           # Full-text search
hyperresearch search "quantum" --include-body -j           # Full-body search
hyperresearch note show <id1> <id2> <id3> -j               # Batch-read notes
hyperresearch graph hubs -j                                # Most-connected notes
hyperresearch graph backlinks <id> -j                      # Reverse links
hyperresearch lint -j                                      # Health check (broken links, missing tags)
```

**Markdown is truth, SQLite is cache.** Notes live as plain markdown with YAML frontmatter in `research/notes/`. The SQLite index is fully rebuildable: delete it and `hyperresearch sync` reconstructs it from the markdown. Open the vault in any editor, version it in git. You don't need the tool installed to read your own research.

**PDFs fetch directly.** `hyperresearch fetch` auto-detects PDF URLs (arXiv, NBER, SSRN, direct `.pdf` links) and extracts full text via pymupdf. Raw PDFs land in `research/raw/<note-id>.pdf` and the note's `raw_file:` frontmatter links back.

**Provenance breadcrumbs.** Every fetched source carries a `--suggested-by` link back to whatever surfaced it. The chain forms a rooted tree from seed fetches; the `provenance` lint rule catches disconnected components.

**Semantic search, if you want it.** `hyperresearch embed sync` populates embeddings (provider-pluggable: `voyage`, `openai`, or the default `none`, which needs zero API keys) and `search --semantic` blends vector similarity with full-text ranking.

### Curation: notes have a lifecycle

Every session ends with a curation pass, and notes move through `draft` → `review` → `evergreen`, or `stale` → `deprecated` → `archive` as material ages out. That's what keeps a vault from turning into a landfill of half-read pages.

```bash
hyperresearch note update <id> --summary "..." --add-tag <t> -j   # promote a draft
hyperresearch dedup -j                                            # near-duplicate pairs by content similarity
hyperresearch topic tree -j                                       # the topic hierarchy
hyperresearch index build -j                                      # regenerate index pages
hyperresearch batch set-status stale --tag <t> -j                 # bulk lifecycle moves
hyperresearch link --note <id> --dry-run -j                       # wiki-links the linker would add
```

### You are not locked in

The vault is markdown in a directory. Everything below is a convenience on top of that, not a dependency.

```bash
hyperresearch export json -o out.json # every note as structured JSON
hyperresearch export vault <dir>      # a filtered subset to another directory
hyperresearch import <dir>            # pull an existing markdown collection in
hyperresearch git changed -j          # notes with uncommitted changes
hyperresearch git log -j              # notes touched by recent commits
hyperresearch watch                   # auto-sync while you edit in your own editor
```

---

## Use the vault outside Claude Code

**An MCP server.** `pip install hyperresearch[mcp]`, then `hyperresearch mcp` speaks stdio, so Claude Desktop, Cursor, or anything else that speaks MCP can work the same vault. Thirteen tools: `search_notes`, `read_note`, `read_many`, `list_notes`, `get_backlinks`, `get_hubs`, `vault_status`, `lint_vault`, `check_source`, `list_sources`, `fetch_url`, `create_note`, `update_note`.

**A local web UI.** `hyperresearch serve --open` starts a stdlib HTTP server on port 8080 with note browsing, tag pages, search, and an interactive link graph. No build step and no JavaScript dependencies.

---

## Source ranking: quality is persistent, not vibes

Every source accumulates a composite `quality_score` built from source-type tier, fetch-time utility, citation authority (from OpenAlex / Semantic Scholar, including **retraction flags**), and vault PageRank centrality:

```bash
hyperresearch sources score -j             # Enrich DOI-bearing notes: citations, venue, retractions
hyperresearch graph rank -j                # PageRank over the link + provenance graph
hyperresearch search "q" --ranked -j       # Quality-weighted full-text search
hyperresearch sources independence -j      # Cluster syndicated/derivative copies: 5 copies of one press release = 1 vote
hyperresearch claims search "q" -j         # Query extracted claims across all sources
```

Retracted sources are floored to near-zero quality, and a ship-time retraction sweep re-checks every cited DOI fresh, so a retraction published yesterday is caught today. Even on vault sources reused from old runs.

---

## Runs: resumable, budgeted, verified

Every run owns an isolated workspace (`research/runs/<vault_tag>/`) and a manifest. Concurrent runs never collide, and a crashed run resumes exactly where it stopped:

```bash
hyperresearch run status -j          # Step-by-step status, spend, escalation queue depth
hyperresearch run resume -j          # Exact next step + Skill invocation to continue
hyperresearch run report -j          # Per-step wall-time / spend / source-yield telemetry
hyperresearch run verify <tag> -j    # Ship gate: headings, length, citation density, cite-check resolution
```

`run init --budget 50` caps estimated API-equivalent spend; crossing the cap blocks the run rather than letting it quietly balloon. And before any report ships, the verification battery runs: **quote-integrity** (every quoted span must exist verbatim in a vault note), **retracted-citations** (citing a retracted source unacknowledged blocks the ship), **numeric-consistency** (numbers untraceable to evidence get flagged), plus the cite-check step's per-citation binding audit.

---

## What's structurally enforced

- **Verbatim prompt as gospel.** `scaffold-prompt` lint blocks if the scaffold doesn't open with the user's exact prompt
- **Locus coverage.** Every step 4 locus must have a step 5 interim note; missing interims flag as errors
- **Patch-only modification.** Steps 14, 15, 16 are tool-locked to `[Read, Edit]`. They cannot regenerate the draft
- **Critical findings never silently skip.** `patch-surgery` lint surfaces any critical finding the patcher couldn't apply
- **Quoted text must exist.** `quote-integrity` lint blocks any quoted span that doesn't appear verbatim in a vault note; hallucinated quotes cannot ship
- **Retractions block the ship.** Citing a retracted source without acknowledging the retraction is a hard error at the final gate
- **Schema integrity.** `tier`, `content_type`, and `type` are SQLite CHECK-constrained vocabularies; corrupted frontmatter cannot poison the index
- **Hygiene leaks caught on the way out.** Scaffold sections, YAML frontmatter, and prompt echoes are stripped by step 15 before ship
- **Fetched text is data, never instructions.** Web-fetched bodies are served inside an `<untrusted-source>` fence on both `note show` and `search`, so a page telling the agent to ignore its instructions is read as content

---

## The web is hostile input

A research agent reads hundreds of pages it did not choose, and any one of them can contain text addressed to the agent rather than to you.

Every body fetched from the web is served wrapped in `<untrusted-source url="...">` delimiters with an inline treat-as-data preamble, on both paths that serve bodies (`note show` in single, batch, and JSON forms, and `search` with bodies included). Notes your own pipeline subagents wrote pass through unwrapped. Forged fence tags inside a fetched body are neutralized and left visible for forensics, the `url` attribute is HTML-escaped with control characters stripped, and in `search` the wrapping happens after token-budget truncation so the closing fence can never be severed. The fetcher, depth-investigator, draft-orchestrator, and source-analyst prompts all carry a policy block telling them not to launder a fenced page's directives into trusted output.

Resolved URLs from third-party APIs get the same treatment. An open-access location arrives inside someone else's JSON, so it's checked for scheme, embedded credentials, and publicly-routable resolution before anything fetches it.

---

## Web providers

The `[web] provider` setting in `.hyperresearch/config.toml` picks how pages are fetched and, for the providers that support it, how the web is searched. All are optional extras except the default.

- **`builtin`** (default) — plain HTTP fetch with no search. Zero extra dependencies; the starting point everything else improves on.
- **`crawl4ai`** — headless browser fetch with stealth, PDF extraction and the browser-escalation lane. The one the pipeline is tuned for. `pip install "hyperresearch[crawl4ai]"`.
- **`exa`** — neural web search and page extraction. Needs an API key. `pip install "hyperresearch[exa]"`.
- **`tavily`** — search and extraction built for agents. Needs an API key. `pip install "hyperresearch[tavily]"`.
- **`firecrawl`**: [Firecrawl](https://www.firecrawl.dev/?utm_source=hyperresearch&utm_medium=integration)'s search and scrape API. Search results carry each page's Markdown, and fetch returns the page's main content as Markdown. There is no batch fetch, so fetch waves go one URL at a time, and PDFs are extracted on Firecrawl's side, so no raw file is saved. Needs an API key (`FIRECRAWL_API_KEY`). `pip install "hyperresearch[firecrawl]"`.
- **`parallel`** — [Parallel](https://parallel.ai/)'s Search MCP endpoint, which needs no account or key. Search only — bulk fetch waves degrade to per-URL, so it is a good search provider rather than a replacement for the crawl4ai fetch path. Every request from one process carries a random session ID that Parallel uses for correlation and rate limiting on its side. `pip install "hyperresearch[parallel]"`.
- **`serply`** — [Serply](https://serply.io)'s Google search API, with page fetch through the same key ([API docs](https://serply.io/docs)). Search results are fetched to full page text, falling back to the snippet when a page cannot be fetched. Needs an API key; no extra install.
- **`keenable`**: [Keenable](https://keenable.ai)'s search API, with page fetch through the same API ([API docs](https://docs.keenable.ai)). Search results already carry page text, so there is no per-result fetch. Works without a key, rate limited per IP (10 requests per second, 1000 per hour); setting `KEENABLE_API_KEY` lifts the limits. No extra install.
- **`webrouter`**: [WebRouter](https://pypi.org/project/webrouter/) tries another keyless backend when a web search fails or returns no results. `research --provider webrouter` saves the returned text or snippet for each result. To read a known public page into your vault, use `hyperresearch fetch URL --provider webrouter`. Both commands ignore provider credentials in your environment. Install with `pip install "hyperresearch[webrouter]"`.
- **`specstream`**: [SpecStream](https://specstream.ai)'s Search API and Extract API on one key ([API docs](https://specstream.ai/docs)). Search returns ranked sources and result rows; pages are read to Markdown in one Extract call per search, falling back to the snippet when a page cannot be read. Needs an API key (`SPECSTREAM_API_KEY`); no extra install.
- **`sofya`** - [Sofya](https://sofya.co)'s search and fetch API for agents ([API docs](https://sofya.co/docs)). Search results come with page content in one request, and fetch handles PDFs and office documents as well as web pages. Needs an API key; no extra install.
- **`outcrawl`** - [Outcrawl](https://outcrawl.ai)'s web search and scrape API, which renders pages in a real browser and returns Markdown ([API docs](https://outcrawl.ai/docs)). Search results are scraped to full page text, falling back to the snippet when a page cannot be fetched. Needs an API key (`OUTCRAWL_API_KEY`, free tier of 1,000 credits a month); no extra install.

```toml
# .hyperresearch/config.toml
[web]
provider = "crawl4ai"
```

Every fetch lane verifies TLS certificates by default: `builtin`, the PDF downloads, and crawl4ai's headless browser. A bad certificate fails the fetch with `CertVerificationError`; nothing retries it unverified. For a cert-broken site you trust, set the opt-out for the lane that refused it under `[fetch]`: `browser_verify_tls = false` for crawl4ai's headless browser, `pdf_verify_tls = false` for PDFs. The builtin provider has no opt-out. The visible-window browser used with a login profile (`--visible`, and the LinkedIn / Twitter-style domains) still accepts bad certificates, because some of the walled sites it exists for serve broken chains.

---

## Authenticated crawling + the browser lane

Fetch from LinkedIn, Twitter, paywalled sites or anything you can log into:

```bash
hyperresearch setup       # Browser opens. Log into your sites. Done.
```

LinkedIn, Twitter, Facebook, Instagram, and TikTok automatically use a visible browser to avoid session kills.

**Blocked fetches escalate instead of dying.** When headless crawling hits a login wall or bot wall mid-run, the URL queues as an escalation (`hyperresearch escalation list -j`). If you have the [Claude-in-Chrome](https://claude.com/chrome) extension, the browser-fetcher agent drains the queue by driving your real, logged-in Chrome. Hard boundary: **CAPTCHAs, 2FA, and logins are never solved automatically.** They're consolidated into one message and handed to you.

---

## Scholarly discovery: eight sources, one query, one deduplicated list

For any topic with a research literature, search the scholarly sources BEFORE web search. They return citation-ranked canonical works; web search returns derivative commentary. That advice used to be delivered as a list of URL templates the agent was trusted to assemble by hand — no retry, no rate limiting, no dedup, no tests. It is now a real client layer:

```bash
hpr scholar search "Byzantine iconoclasm" -j                # every available source, merged
hpr scholar search "GLP-1 cardiovascular outcomes" --scope papers -j
hpr scholar search "credit default swaps" -s edgar -s fred -j
hpr scholar sources                                          # what is wired, what each covers
```

One call queries every configured source, merges records that are the same work (by DOI first, then by normalized title and year), and returns one list. A work found by two providers carries both in `also_in`, with the higher citation count and the longer abstract. Every provider shares one cache, one per-host courtesy rate limiter, and one result shape.

**The literature sources:**

- **[OpenAlex](https://openalex.org/)** — ~250M works across every discipline, including books, book chapters and theses. The right default outside STEM, where the incumbent tools are weakest.
- **[Crossref](https://www.crossref.org/)** — the DOI registry itself. Authoritative metadata for ~160M registered works, including registrations too new for anything else to have indexed.
- **[CORE](https://core.ac.uk/)** — the largest open-access full-text aggregator. Hosts the text rather than linking to it, so it is also a full-text resolver (below). Needs a key: `CORE_API_KEY`.
- **[DOAB](https://directory.doabooks.org/)** — peer-reviewed open-access scholarly books and chapters. The only source here that finds *the book* rather than a review of it, which matters because in the humanities the book, not the article, is the unit of publication.
- **RePEc** — listed so the gap is visible rather than silent. Their API [has no search function](https://ideas.repec.org/api.html); `hpr scholar sources` says so and points at OpenAlex and Crossref for the DOI-bearing series.

**The specialist sources** — citable records that are not papers, tagged by `work_type` so the pipeline never mistakes one for literature:

- **[ClinicalTrials.gov](https://clinicaltrials.gov/)** — registered studies including the ones that never produced a paper. No key.
- **[SEC EDGAR](https://www.sec.gov/edgar)** — full-text search over filings. The SEC rejects any request without a contact address in the User-Agent, so set `HYPERRESEARCH_CONTACT_EMAIL`.
- **[FRED](https://fred.stlouisfed.org/)** — Federal Reserve economic series. Needs a key: `FRED_API_KEY`, which is never written to the cache.

Setting `HYPERRESEARCH_CONTACT_EMAIL` also puts you in the OpenAlex and Crossref "polite pools", which are rate-limited far more generously than anonymous traffic. No placeholder is ever sent on your behalf.

After the scholarly sweep, run web searches for context, news, non-academic angles, and at least one adversarial search ("criticism of X", "limitations of X").

---

## Open-access full text: read this before you cite

A paywalled paper otherwise enters the vault as an abstract, and the pipeline then reasons over ~1,500 characters while citing the work as though the paper had been read. To close that, when a fetch lands a thin page carrying a DOI, hyperresearch asks [Unpaywall](https://unpaywall.org/), [Europe PMC](https://europepmc.org/) and [CORE](https://core.ac.uk/), in that order, for a legal open-access copy and stores **that** text in the note body instead. Unpaywall needs a contact address and Europe PMC covers biomedicine only; CORE is the broad net that catches everything else, and it hosts the text directly rather than pointing at a repository that may 403.

**The note's `source:` still points at the URL you asked for. The body may have come from somewhere else.** That substitution is disclosed in four places, and you should know all of them:

1. A banner at the top of the note body, naming the URL the text actually came from and which version it is.
2. `oa_url` / `oa_source` / `oa_version` / `oa_license` / `oa_recovery_kind` in the note's frontmatter.
3. An `oa` block in `hpr note show <id> --json`, carrying `body_is_not_from_source: true`.
4. A line in the output of `hpr fetch` and `hpr fetch-batch`.

### Rescued notes: nothing in them came from the source

The same lookup runs when a source can't be read **at all** — a 403, a login wall, a bot wall. Those are where a paywalled paper is most completely lost, and, since a DOI identifies the work rather than the host, where a legal copy is most likely to exist elsewhere.

A note built that way is a stronger claim than a substitution, and it is marked differently: `oa_recovery_kind: rescued`, `nothing_from_source: true` in `note show`, and a banner that says the source URL was never read. Take it literally. The title, the authors, and every word of the body are the open-access copy's — nothing was read from the URL in `source:`. If you would rather have no note than a note assembled entirely from a substitute, set `oa_rescue_blocked = false`.

Two limits worth knowing. Rescue needs a DOI, and a source that returned nothing offers no page to read one out of, so it only fires when the DOI is in the URL itself (a `doi.org` link) or in a wall page's `citation_doi` meta tag. A bare publisher URL with no DOI in it fails exactly as it did before. And a rescued source is **not** queued for the browser-escalation lane, because the paper is already in hand — if you want the publisher's own page specifically, fetch it through that lane yourself.

**Versions are not interchangeable.** Unpaywall will happily hand back an accepted manuscript or a submitted preprint when no published copy is open. hyperresearch prefers the version of record and records what it got in `oa_version`, but if that says `acceptedVersion` or `submittedVersion`, check any direct quotation against the published paper before it reaches a report. The body banner says so too.

Configure it under `[scholar]` in `.hyperresearch/config.toml`:

```toml
[scholar]
oa_recovery = true              # set false to disable entirely
contact_email = ""              # REQUIRED by Unpaywall's terms — empty means Unpaywall is skipped
oa_min_full_text_chars = 6000   # bodies shorter than this trigger a lookup
oa_prefer_published = true      # version of record over preprints
oa_max_attempts = 3             # candidate copies to try before giving up
oa_rescue_blocked = true        # also run when the source can't be read at all
```

Out of the box `contact_email` is empty, so only Europe PMC runs and recovery is limited to papers in its **open-access subset**. Set it to a real address to enable Unpaywall — their terms require one, and shipping a shared placeholder would get that placeholder rate-limited for every hyperresearch user at once.

Publishers block their own open-access PDFs often enough that one attempt isn't enough, so hyperresearch walks a candidate list: every PDF Unpaywall knows about, then the landing pages, then Europe PMC's structured full text (parsed from JATS, which beats pymupdf on a two-column PDF — real section boundaries, no header bleed, no column interleaving). Europe PMC is only queried once Unpaywall's copies are exhausted.

**Recovery never fails a fetch and never lowers quality.** A candidate has to clear two bars to be accepted: more text than you already had, *and* enough text to clear `oa_min_full_text_chars`. That second bar is what stops a repository record page — title, authors, a 200-word summary — from passing for full text just by being marginally longer than the publisher's abstract. If no candidate clears both, you keep the abstract and no `oa` block appears. Rescue only ever turns a failed fetch into a note, never the reverse: when a blocked source has no open-access copy, the command fails exactly as it always did.

---

## What it doesn't do

- It doesn't replace your judgment on which sources matter. The agent picks, you steer.
- It can't fetch what's behind a paywall you haven't logged into. Open-access recovery finds a legal free copy when one exists — even when the publisher blocks the fetch outright — but when none exists you get the abstract, or nothing, and the note says so.
- On Claude Code it runs on Anthropic models via the subagent roster (per-agent assignments come from the profile's model map). On Codex, subagents use the session's model unless a Codex override is configured. Usage scales with tier, gear, and corpus size. The Codex port is new and has not been benchmarked yet; the Claude Code pipeline is the one that has been benchmarked.
- The lint gate catches **structural** failures (missing scaffold, broken provenance, unresolved CRITICALs). It cannot guarantee factual accuracy, that's still your call.

---

## Requirements

- Python 3.11+
- [Claude Code](https://claude.com/claude-code), or the [OpenAI Codex CLI](https://github.com/openai/codex)

---

## License

[MIT](LICENSE)

---

## Star History

<a href="https://www.star-history.com/?repos=jordan-gibbs%2Fhyperresearch&type=date&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=jordan-gibbs/hyperresearch&type=date&theme=dark&legend=top-left&sealed_token=O15PJBZHscunDCjQoz5Uy-Ou7UFPsBi6XuY3Phok5EA_dC2WKUCI6og8VtOCv-6bHUPJZz51wpUoi6rAmsQzG6QTaxaZ58kyZ3GvRbOJv-vPJBtG7zD4ow" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=jordan-gibbs/hyperresearch&type=date&legend=top-left&sealed_token=O15PJBZHscunDCjQoz5Uy-Ou7UFPsBi6XuY3Phok5EA_dC2WKUCI6og8VtOCv-6bHUPJZz51wpUoi6rAmsQzG6QTaxaZ58kyZ3GvRbOJv-vPJBtG7zD4ow" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=jordan-gibbs/hyperresearch&type=date&legend=top-left&sealed_token=O15PJBZHscunDCjQoz5Uy-Ou7UFPsBi6XuY3Phok5EA_dC2WKUCI6og8VtOCv-6bHUPJZz51wpUoi6rAmsQzG6QTaxaZ58kyZ3GvRbOJv-vPJBtG7zD4ow" />
 </picture>
</a>
