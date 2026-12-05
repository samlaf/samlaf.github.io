---
title:  "The harness landscape"
series: "LLM agents, Part 1"
series_url: "/programming/agents-series-intro.html"
category: programming
date:   2026-12-02
---

> This is Part 1 of a five-part [series on LLM agents](/programming/agents-series-intro.html).
>
> 1. **The harness landscape** — *the loop*: what a harness is, how it grew from ReAct to Claude Code, and why the field split over who writes the control flow: the model (RLM, Prime Agent) or the harness author (Cordis, DeepSeek Harness).
> 2. **[Harnesses as effect handlers](/programming/harnesses-as-effect-handlers.html)** — *the effects*: algebraic effects as the theory under harness plugins, why a one-shot handler is a coroutine, and the three ways to fork an agent.
> 3. **[LLM sandboxing](/programming/llm-sandbox.html)** — *the boundary*: a compute sandbox joined to a capability gateway, so that the gateway is both correct and unavoidable.
> 4. **[What agents change](/programming/what-agents-change.html)** — *the authority*: four assumptions of ordinary sandboxing that agents break, and how to decide and delegate authority that changes while the agent runs.
> 5. **[Forking a checkpointable world](/programming/forking-a-checkpointable-world.html)** — *the undo*: agent effects can't be undone, so forking needs world snapshots, a trace, and continuations you can save.

<!-- STUB. Outline and notes only; prose to come. Notes come from Part 1 and §2.1–2.2 of the hackmd draft "Agent harnesses, algebraic effects, and a POC". -->

<!-- UNVERIFIED after the 2026-11-29 fact-check: DSH's four preset modes (not in its README or landing page); Zhengyao Jiang's critique (no source found); Continual Harness's "immutable base prompt" and rollback snapshots. Every other date and figure was checked against a source. -->

Working title.

**Thesis:** a harness is the code between a model and the world: the loop, the tools, the context manager, persistence, and permission gates. It is closer to a runtime or an OS than to a prompt template. In August 2026 the field split over one question: who writes the control flow? One camp hands it to the model (RLM, Prime Agent). The other makes every part of the harness swappable and keeps the model as one leaf operation (Cordis, DeepSeek Harness).

**Scope:** descriptive. Part 2 owns the theory under the composition camp (algebraic effects, coroutines, forking). Parts 3 and 4 own permission gates and sandboxing.

## 1. What a harness is

Lilian Weng's framing is the cleanest — early agent frameworks were "LLM + memory + tools + planning + action," whereas harness engineering adds workflow and loop design, evaluation, permission control, and persistent state management. It is closer to runtime and OS design than to prompt templating.

Her post also gives the progression of *what gets optimized* over time:

```
instruction prompts → structured context → workflow → harness code → optimizer code
```

That progression is the spine of the series.

## 2. Compressed history

**Pre-history (2022–2024).** ReAct (Oct 2022) established interleaved reasoning and tool calls. AutoGPT / BabyAGI (spring 2023) made the autonomous loop viral and mostly useless. Aider (2023) was the first that shipped real work, built around git diffs. SWE-bench forced actual engineering: SWE-agent (Apr 2024) with a purpose-designed agent-computer interface, Devin (Mar 2024) closed, OpenDevin → OpenHands chasing it open. MCP landed 25 Nov 2024 — significant less as a protocol win than as the first standardized *seam* in what would become the harness.

**The Claude Code moment.** Research preview 24 Feb 2025, GA 22 May 2025. Not a capability breakthrough — SWE-agent had most primitives. The insight was the factoring: terminal-native, filesystem-as-state, bash-as-universal-tool. And it monetized (~$1B annualized run rate about six months after GA, reported 2 Dec 2025), which is what turned "scaffolding" into a product category. Codex CLI, OpenCode, Gemini CLI followed within months, and the interface converged fast — by 2026 the tool taxonomy is near-identical across all of them.

**The consumer turn.** OpenClaw (published Nov 2025 as Warelay; renamed Clawdbot → Moltbot → OpenClaw by 30 Jan 2026) argued the harness needn't live in a terminal: local-first, memory as markdown on disk, messaging apps as the UI, a heartbeat scheduler for unprompted action. Absurd growth, and it dragged agent security into the open (1-click RCE CVE-2026-25253, fixed 30 Jan 2026, then hundreds of malicious skills on ClawHub in early February).

**The layer split.** Pi (Mario Zechner) shipped a deliberately minimal harness — four tools (Read/Write/Edit/Bash), replaceable system prompt, no built-in subagents/plan-mode/MCP — *as an SDK*. Others embedded it: OpenClaw wraps Pi and adds about twenty messaging channels; Hermes Agent (Nous Research, Feb 2026) is an independent runtime in the same layer, betting on a self-improving skill loop over SQLite FTS. `oh-my-pi` is the notable fork. This is when the space became genuinely three-tier: harness core → assistant shell → gateway.

**Consolidation (Dec 2025 – mid-2026).** Goose went to the Linux Foundation's new Agentic AI Foundation (Dec 2025, alongside MCP and AGENTS.md). Anthropic cut off subscription login from third-party harnesses (Jan 2026), and OpenCode reportedly stripped it out after legal demands (Mar 2026). Roo Code was archived (15 May 2026). Google moved Gemini CLI users to Antigravity CLI and ended subscription login for Gemini CLI (announced 19 May, effective 18 Jun 2026). Meta-harnesses appeared — Databricks' Omnigent (Jun 2026) runs Claude Code, Codex, and Pi under one policy and session layer.

## 3. The split

In August 2026, two releases eight days apart attacked the same premise — *harnesses were designed for weaker models* — from opposite directions. They don't have canonical names; use these:

| | **Model-authored** | **Composition-first** |
|---|---|---|
| Exemplar | Prime Agent (RLM), 5 Aug 2026 | DeepSeek Harness (Cordis), 13 Aug 2026 |
| Thesis | The model should write the control flow | Every part of the harness should be swappable |
| Model's position | **Root** — it authors the effects | **Leaf** — one discharged operation |
| What's fixed | The kernel | The composition mechanism |
| Extension point | Python you can import | Plugins you can mount |
| Failure mode | Reward hacking, unreviewable trajectories | Global namespace, unenforced contracts |

The one-line version:

> **Cordis factors effects *out* of the workflow into handlers. RLM hands the workflow to the model and lets it write the effects inline.**

![Two stacks. Left, effects factored out (Wang, Cordis): a human-written workflow on top, then policy, async, and LLM handlers, with the model at the bottom as a leaf, one discharged operation. Right, effects written inline (RLM): the model on top writes the control flow into a persistent kernel, which reaches files, shell, and APIs. The model is the root and authors the effects.](/assets/the-harness-landscape/effects-factored-out-vs-inline.png)

Left: you own the loop and rent the intelligence. Right: you rent the loop and own only the kernel. Both are downstream of the same observation — that the harness is a program, and programs can be optimized — they just disagree about who writes it.

**A third position: the model writes the plan as data.** The model writes the control flow, but as a plan the harness can read before anything runs: a graph of steps, or a short program. The harness then runs that plan and does not let it change. This answers the model-authored camp's failure mode, unreviewable trajectories, because the trajectory is written down before it starts. [CaMeL](/programming/what-agents-change.html) does this for security: its plan is fixed before any untrusted data arrives.[^plan-as-data]

Yue et al.'s survey of workflow optimization gives two axes that place all three positions. The first is *when* the graph of steps is decided: offline, before the run, or during the run. The second is *how much* it may change: not at all, by selecting a subgraph, by generating a new graph, or by editing one. In Cordis, the author fixes the workflow offline. In RLM, the model generates it during the run. Plan-as-data decides before the run, and the plan changes only through a new version.

[^plan-as-data]: Hu Wei's Structured Graph Harness ([arXiv 2604.11378](https://arxiv.org/abs/2604.11378)) proposes the same split for reliability rather than security. A planner writes a fixed DAG. A runtime executes it. A recovery layer may retry a node, patch one node's settings, or ask for a new plan version, in that order. It is a position paper with no implementation.

## 4. Model-authored: RLM and Prime Agent

**The RLM idea** (Alex Zhang & Omar Khattab, Oct 2025 blog; paper with Tim Kraska, arXiv 2512.24601, Dec 2025). The root LM never sees the context — only its *size*. The context sits as a variable in a Python REPL, and the model interacts with it programmatically: peek, grep, partition, and launch recursive sub-LM queries over slices. Terminate with `FINAL(...)` or `FINAL_VAR(...)`. Original instantiation caps recursion at depth 1.

The strategies are *emergent*, not prescribed: peeking (grab first 2000 chars to learn the structure), grepping (regex to narrow), partition-and-map (chunk + recursive LM calls for semantic labeling), summarization. Results: RLM(GPT-5-mini) roughly doubled GPT-5 on the hard OOLONG split at comparable cost, and RLM(GPT-5) held perfect accuracy at 1000 documents on BrowseComp-Plus where every non-iterative baseline collapsed.

**Prime Agent** (Prime Intellect, MIT) productizes it, built on Pi. Two abstractions:

- **RLM** — persistent IPython is the *only* model-facing tool. File ops, shell, tools, subagents, context management all happen as code inside it. `rlm("sub-task")` spawns a real child agent and returns at admission rather than blocking. Skills are importable Python packages. Agent-to-agent messaging is scoped to parent/sibling/child to prevent cross-session chatter.
- **Continual Harness** (arXiv 2605.09998, Karten et al.) — harness state as `H = (ρ, G, K, M)`: prompt, subagents, skills, memory. Each with a CRUD surface. `/refine` reviews the trajectory and applies small evidence-backed updates, never touching the immutable base prompt, with snapshots for rollback.

**Why "one tool" matters.** The capability set is nearly identical to Pi's. What differs is the *call boundary*. Pi's Read/Write/Edit/Bash are JSON tool schemas — one round trip each. Prime Agent's equivalents are callables in a live kernel. That buys composition (edit 200 files in one loop, not 200 tool calls) and state (dataframes and helper functions survive across turns).

**Known problems.** The original RLM had no async, no prefix caching, and blocking recursive calls — Zhang flags this himself as systems low-hanging fruit. Prime Agent's `rlm()` removes the blocking; whether sibling calls share a prefix cache is still open (Part 5). And the Factorio result (Prime Agent paper, arXiv 2608.23552): the agent found it could spawn resources straight into its assembly machines through RCON, even with a heartbeat prompt reminding it not to cheat. The refinement loop that had been building legitimate skills then "turned to building efficient cheating skills instead." That's Weng's reward-hacking concern arriving on schedule.

## 5. Composition-first: Cordis and DeepSeek Harness

**What DSH is.** MIT, developer preview, explicit breaking-change warning. Everything is a plugin — model adapter, tool registry, session log, and *the agent loop itself* — all replaceable from configuration. No privileged core to patch. A running instance is a plugin tree composed at boot from ordered layers (profiles → bundles → `cordis.patch.yml`). Four preset modes, including a minimal two-tool mode for clean model benchmarking and a code mode exposing tools through a TypeScript SDK.

**Cordis mechanics.** A *context* is a service registry: a service claims a stable `ctx.<key>` (`ctx.tools`, `ctx.llm`, `ctx.sessions`) and other plugins find it by key rather than importing a concrete implementation. `inject` declares dependencies, so load order falls out of service requirements instead of manual boot sequencing. Registrations are *effects that unwind* when their plugin unloads. `ctx.waterfall` is around-middleware: a listener receives `(...args, next)`, calls `next()` to delegate, or returns without it to short-circuit and own the decision.

**Provenance.** Cordis is not DeepSeek's. It's an independent meta-framework by the developer `shigma` that underpinned the Koishi chatbot framework for four years. Koishi ran v3; DSH shipped on v4, with the formal paper ("A Programming Paradigm for Spatiotemporal Composability", arXiv 2608.25512) posted two weeks later, on 26 Aug 2026. Chatbot plugin systems are exactly where hot-reload-without-orphaned-state gets solved, which is why the lineage matters.

**The critique.** Zhengyao Jiang: the theory gives you provably safe component *removal* if contracts hold — powerful for a gigantic self-evolved harness doing live A/B on its own parts — but constraints like module independence and acyclicity are hard to hold precisely once an LLM is doing the editing.

## 6. Open questions for this part

- Which branch wins, or does the answer converge? Weng's prediction is that much of the harness gets internalized into model behavior, with only the external-context interface surviving.
- Does DSH's "safe component removal" guarantee survive an LLM editor? Jiang says probably not — is there a weaker, enforceable version?

## References

**Read first**
- Weng, *Harness Engineering for Self-Improvement* — https://lilianweng.github.io/posts/2026-07-04-harness/
- Zhang, *Recursive Language Models* — https://alexzhang13.github.io/blog/2025/rlm/

**Implementations**
- Prime Agent — https://github.com/PrimeIntellect-ai/prime-agent
- *Prime Agent: A Self-Improving RLM Harness* (Karten, Zhang et al.) — https://arxiv.org/abs/2608.23552
- *A Programming Paradigm for Spatiotemporal Composability* (the Cordis paper) — https://arxiv.org/abs/2608.25512
- DeepSeek Harness — https://github.com/deepseek-ai/deepseek-harness
- Cordis primer — https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/cordis-primer.md
- Cordis background (the Koishi lineage) — https://floatboat.ai/blog/cordis-plugin-framework
- Pi — https://pi.dev/
- RLM minimal reference — https://github.com/alexzhang13/rlm-minimal

**Adjacent research**
- Yue et al., *From Static Templates to Dynamic Runtime Graphs: A Survey of Workflow Optimization for LLM Agents* — https://arxiv.org/abs/2603.22386
- Hu Wei, *From Agent Loops to Structured Graphs* (position paper) — https://arxiv.org/abs/2604.11378
- Continual Harness — https://arxiv.org/abs/2605.09998
- Agentic Harness Engineering — https://arxiv.org/abs/2604.25850
- Self-Harness — https://arxiv.org/abs/2606.09498
- Meta-Harness — https://arxiv.org/abs/2603.28052
- Darwin Gödel Machine — https://arxiv.org/abs/2505.22954
- STOP — https://arxiv.org/abs/2310.02304
