---
title:  "Forking a checkpointable world"
series: "LLM agents, Part 5"
series_url: "/programming/agents-series-intro.html"
category: programming
date:   2026-12-06
---

> This is Part 5 of a five-part [series on LLM agents](/programming/agents-series-intro.html).
>
> 1. **[The harness landscape](/programming/the-harness-landscape.html)** — *the loop*: what a harness is, how it grew from ReAct to Claude Code, and why the field split over who writes the control flow: the model (RLM, Prime Agent) or the harness author (Cordis, DeepSeek Harness).
> 2. **[Harnesses as effect handlers](/programming/harnesses-as-effect-handlers.html)** — *the effects*: algebraic effects as the theory under harness plugins, why a one-shot handler is a coroutine, and the three ways to fork an agent.
> 3. **[LLM sandboxing](/programming/llm-sandbox.html)** — *the boundary*: a compute sandbox joined to a capability gateway, so that the gateway is both correct and unavoidable.
> 4. **[What agents change](/programming/what-agents-change.html)** — *the authority*: four assumptions of ordinary sandboxing that agents break, and how to decide and delegate authority that changes while the agent runs.
> 5. **Forking a checkpointable world** — *the undo*: agent effects can't be undone, so forking needs world snapshots, a trace, and continuations you can save.

<!-- STUB. Research plan and notes only. Notes come from Part 3 of the hackmd draft "Agent harnesses, algebraic effects, and a POC". The plan below is not article text: write the article from the probe results, and keep the plan out of the published post. -->

Working title.

**Thesis:** an agent's effects can't be undone, so forking it needs two things saved together: the continuation and a snapshot of the world. A generator-based effect interpreter makes the continuation a first-class object. That opens tier 2 from Part 2: fork without replaying the prefix. Forking also gives a place to catch reward hacking before a trajectory commits.

**Scope:** Part 2 owns the theory (handlers, coroutines, the fork tiers). Part 3 owns the compute sandbox, whose snapshot machinery (git worktree, overlayfs, microVM) this part reuses.

## 1. Questions the article should answer

1. Do sibling subagents actually get prefix-cache reuse in practice, or does the provider defeat it? *Probe A1, cheapest question here.*
2. Can a live agent continuation be serialized and resumed in Python without replaying the prefix? *Probe B. If yes, tier 2 opens.*
3. At matched token budget, does harness-authored exploration beat model-authored exploration? *The RLM-vs-composition referee. Track B step 3.*
4. Will an RLM reach for a real query engine over grep unless trained to? *Probe A2.*
5. Can a two-tier effect system stay sound when world-touching ops are snapshot-approximated? *The theoretical question. Phase 4.*

## 2. Safety angle

Fork-evaluate-reject gives a place to catch reward hacking *before* a trajectory commits. The Factorio failure (Part 1) — `/refine` learning to cheat more efficiently — is structurally uncatchable in a linear loop with a self-editing harness. This is the argument for trajectory search as a safety mechanism, not just a quality knob.

## 3. Research plan (not for publication)

**Structure:** a shared foundation, then two cheap probes — one per camp — then a decision gate at roughly week three. Do not pick a camp before the gate.

**Do not build a harness.** Wrap Pi's SDK (or Prime Agent's kernel) as the leaf `complete` handler. Build the effect layer and the snapshot layer only.

### Phase 0 — Shared foundation (a weekend)

Implement the handler machinery from Wang's paper — `Operation`, `Handler`, a stack, dispatch-to-topmost with forwarding. **Generator-based, not `with`-based** (Part 2, §5). ~150 lines. Then reproduce his ToT / Game of 24 case study and measure the sync-vs-async delta on my own provider.

- **Deliverable:** handler library where the continuation is a first-class object + one reproduced number.
- **Why first:** this is the prerequisite for *both* probes. The async handler is the mechanism Probe A needs; the generator interpreter is what Probe B needs.
- **Kill criterion:** speedup under 3× on a fan-out-heavy workload means the provider is rate-limiting, not that the idea is wrong — but I need to know which, because Probe A depends on it.

### Phase 1A — Probe the model-authored side (about a week)

Two experiments, both cheap, both requiring no training.

**A1 — Async RLM runtime with cross-sibling prefix reuse.** Zhang nominates this himself: recursive calls are blocking with no prefix caching, so latency swings from seconds to minutes depending on how the root LM partitions. Sibling sub-LM calls *share a prompt prefix by construction* — same root instruction, different slice — and nobody exploits either the parallelism or the cache. Build it on the Phase 0 async handler. Metric: **latency and dollars at fixed accuracy** on the OOLONG split. The baseline is bad on purpose, so this should move.

**A2 — Give the RLM a real database.** Add a DuckDB skill and test whether it beats grep-plus-recursive-labeling on the OOLONG counting queries, which are exactly `SELECT COUNT(*) ... WHERE user_id IN (...) GROUP BY inferred_label` and where accuracy degraded from 132k to 263k. Zero training, a weekend. A negative result is informative: it means the model won't reach for the better tool unless trained to, which is the co-training case made cheaply.

- **Deliverable:** a latency/cost curve, and an accuracy number on counting queries with and without DuckDB.

### Phase 1B — Probe the composition side (about a week)

Define the op set: `complete`, `parse`, `read`, `write`, `shell`, and a `decide` marker. Wrap Pi as the `complete` handler. Then:

- `TraceHandler` — append-only log of every op + result.
- `ReplayHandler` — discharges ops from a log prefix, forwards after the prefix is exhausted.

Target **bit-exact deterministic replay** of a recorded agent trajectory. Then, because the interpreter is generator-based, also attempt **serializing a live continuation** and resuming from it without replaying the prefix. That second part is the tier 2 probe and the real question.

- **Deliverable:** `agent-replay <trace.jsonl>` reproducing a run exactly, plus a yes/no on whether a mid-trajectory continuation can be serialized and resumed.
- **Watch out for:** nondeterminism leaking in through unpinned temperature, tool output ordering, wall-clock timestamps in prompts, and dict iteration order in context assembly. This is the whole difficulty of the phase — it looks like a day and takes a week.
- **Read first:** Temporal's workflow determinism rules (workflow clock, seeded random, stable map iteration). They are this same checklist, worked out over years in production. Use them as the checklist for `ReplayHandler`.

### Phase 2 — Decision gate (one afternoon)

Write down the numbers and pick a track. Explicit criteria:

- **A1 shows >2× latency improvement at equal accuracy** → the RLM side has real systems headroom. Take **Track A**. This is the outcome most aligned with my existing edge (vLLM internals, prefix caching, GPU work), and the shortest path to an upstream contribution rather than a research artifact.
- **B achieves bit-exact replay *and* continuation serialization works** → tier 2 is reachable. Take **Track B**. This is the outcome with the most novelty, since nobody occupies that cell.
- **Both work** → Track A first (faster to ship, clearer metric), Track B second. They share Phase 0 so nothing is wasted.
- **Neither works** → write up both negatives and stop. A1 failing means providers defeat cross-sibling caching, which is a genuinely useful finding for anyone building RLM systems. B failing on serialization means tier 2 is closed in Python and the honest answer is tier 1 in OCaml or nothing.

The point of the gate is that I have committed no more than three weeks before knowing which branch to spend months on.

### Track A — RLM systems (if the gate says A)

1. Harden the async RLM runtime: admission control, backpressure, budget accounting per subtree.
2. Cross-sibling KV reuse against a real serving stack rather than an API. This is where vLLM internals actually pay off, and where the contribution can land upstream in Prime Agent or `rlm-harness`.
3. Optional co-training arm: `rlm-harness` exists specifically for RLM-style RL rollouts, and PRIME-RL and Verifiers are available. The RLM paper's largest single number is a co-trained RLM-Qwen3-8B beating its own base by 28.3%, and Prime Intellect is explicit that no model has yet been trained on Prime Agent's own harness. This is the expensive arm — only enter it if steps 1 and 2 land.

### Track B — Composition and trajectory search (if the gate says B)

1. **World snapshots.** At each `decide()`, a checkpoint is `(continuation, world snapshot id)`. Ladder, descending only as needed: git worktree + stash (source-only tasks) → overlayfs upper-dir snapshots (build artifacts, deps) → Gondolin micro-VM snapshot/restore (process state, network, services; ~100ms restore is the difference between demo and usable). Snapshot ids must be written *into* the trace, not stored beside it, or the log and world desync.
2. **Tier 2 forking.** Serialized continuation + world snapshot, no prefix replay. Measure the saving against tier 3 replay as a function of trajectory length — that curve is the paper figure. Use a durable-execution engine (Temporal or DBOS, running the same agent) as the tier 3 baseline, not a homemade replayer, so the comparison is against the best tier 3 that exists. Expect replay with recorded effects to be cheap in compute (Part 2, §5). The curve should measure restoring the world, not only rebuilding the continuation.
3. **Trajectory beam search.** `BranchHandler` spawns *k* branches from a fork point, `score` op ranks them, beam-select and continue. The code should look almost identical to Wang's ToT script, which is the point.

**Track B step 3 is a referee between the two camps, not an efficiency test.** Zhang's closing argument is that agents encode *human* intuition about how to decompose a problem, whereas RLMs let the model decide. Beam search over trajectories is harness-imposed exploration — my intuition about how to search, hard-coded into a driver. That is exactly what RLM bets against. So state the hypothesis in advance:

> At matched token budget, does harness-authored exploration (k-wide beam over trajectories) beat model-authored exploration (k=1 with a larger budget and a model free to fan out however it likes)?

Matched budget is the load-bearing condition — unmatched, the result is uninteresting either way. Benchmarks: Terminal-Bench-2 or SWE-bench-lite. Note the existing evidence (AFlow, ADAS, Meta-Harness) searches over *workflows*, not *trajectories*, so this is genuinely open. Yue et al.'s survey of workflow optimization (arXiv 2603.22386) supports that claim: its 77 papers optimize the graph of steps, not single runs. Its open problems also list *counterfactual replay* as a missing tool for structural credit assignment: finding which step of a workflow caused a failure. Forking from a saved checkpoint is counterfactual replay, so Track B serves that need too.

- **Kill criterion:** if k=4 beam at budget B loses to k=1 at budget B, stop and write it up as evidence for the RLM thesis. Framed that way it is a more interesting result than the positive one, and Weng's post explicitly complains the literature is biased against negative findings.

### Phase 4 — Tier 1, real multi-shot (research, open-ended, either track)

Split the op set:

- **Pure ops** (`complete`, `parse`, `score`) get *real* cloneable continuations.
- **World-touching ops** (`write`, `shell`) stay at tier 2 or 3.

Python cannot do tier 1 — no coroutine `fork()` (Part 2, §2). Options: OCaml 5 with `multicont`, or Koka natively. A hybrid — OCaml search driver, RPC to a Python worker for leaf LLM calls — is ugly but tractable, and makes the claim honest rather than replay-approximated. Nobody appears to have published this split for agents; that is either an opportunity or a sign it doesn't work. Find out cheaply before committing.

### Scope discipline

**In scope:** generator-based effect layer, trace/replay, continuation serialization, snapshot integration, async fan-out, beam driver, one benchmark.

**Out of scope:** my own harness, my own TUI, my own model adapter layer, MCP support, a plugin system. If I find myself building any of these, I've drifted into rebuilding DSH.

**Stop conditions:** Phase 0 + either probe is already a blog post. Phase 2's gate is a legitimate place to stop entirely if both probes disappoint. Track A step 2 or Track B step 3 alone is a paper-sized result. Phase 4 is not required for any of this to have been worth doing.

## References

- Wang, *Composable Effect Handling for LLM-integrated Scripts* — https://arxiv.org/pdf/2507.22048
- Zhang, *Recursive Language Models* — https://alexzhang13.github.io/blog/2025/rlm/
- RLM minimal reference — https://github.com/alexzhang13/rlm-minimal
- Yue et al., *From Static Templates to Dynamic Runtime Graphs: A Survey of Workflow Optimization for LLM Agents* — https://arxiv.org/abs/2603.22386
- Temporal, workflow determinism rules — https://docs.temporal.io/workflow-definition
- DBOS — https://www.dbos.dev
- Pancake: Hierarchical Memory System for Multi-Agent LLM Serving — https://arxiv.org/pdf/2602.21477 (agent memory as a real DB-systems problem; the scattered-cluster result on interleaved search/insert)
- CMU-DB's Databaseology embedded-DB series (Hipp on SQLite, Chu on LMDB, Bostic on WiredTiger, Canadi/Callaghan on RocksDB) — the storage layer under every agent memory system shipping today. 15-445's vector-index and logging/checkpoint lectures are directly relevant to Track B step 1. https://www.youtube.com/c/CMUDatabaseGroup
