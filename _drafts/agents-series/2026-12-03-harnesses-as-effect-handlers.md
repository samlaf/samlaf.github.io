---
title:  "Harnesses as effect handlers"
series: "LLM agents, Part 2"
series_url: "/programming/agents-series-intro.html"
category: programming
date:   2026-12-03
---

> This is Part 2 of a five-part [series on LLM agents](/programming/agents-series-intro.html).
>
> 1. **[The harness landscape](/programming/the-harness-landscape.html)** — *the loop*: what a harness is, how it grew from ReAct to Claude Code, and why the field split over who writes the control flow: the model (RLM, Prime Agent) or the harness author (Cordis, DeepSeek Harness).
> 2. **Harnesses as effect handlers** — *the effects*: algebraic effects as the theory under harness plugins, why a one-shot handler is a coroutine, and the three ways to fork an agent.
> 3. **[LLM sandboxing](/programming/llm-sandbox.html)** — *the boundary*: a compute sandbox joined to a capability gateway, so that the gateway is both correct and unavoidable.
> 4. **[What agents change](/programming/what-agents-change.html)** — *the authority*: four assumptions of ordinary sandboxing that agents break, and how to decide and delegate authority that changes while the agent runs.
> 5. **[Forking a checkpointable world](/programming/forking-a-checkpointable-world.html)** — *the undo*: agent effects can't be undone, so forking needs world snapshots, a trace, and continuations you can save.

<!-- STUB. Outline and notes only; prose to come. Notes come from §2.3–2.5 of the hackmd draft "Agent harnesses, algebraic effects, and a POC". -->

Working title.

**Thesis:** Cordis reinvents, well, things with forty years of theory behind them. It is roughly a DI container plus one-shot algebraic effect handlers plus explicit reversibility. A handler that resumes exactly once is a coroutine resume. That one fact decides how an agent can fork. You can clone the continuation (tier 1), save it (tier 2), or throw it away and replay the log (tier 3). Almost every shipping system sits in tier 3. Tier 2 is empty.

**Bridge to Part 3:** a handler that checks permission before it discharges an operation is a policy enforcement point. Part 3 asks what it takes to make that handler unavoidable.

**Scope:** Part 1 owns the description of Cordis, DSH, RLM, and Prime Agent. Part 3 owns the sandbox boundary, and Part 4 owns deciding and delegating authority. Part 5 owns building the fork: world snapshots, trace and replay, and the experiments.

## 1. Algebraic effects and handlers

Plotkin & Power (2001) gave the algebraic theory of computational effects; Plotkin & Pretnar (2009) introduced *handlers*; Kammar, Lindley & Oury (2013, "Handlers in Action") made them practical. The model: treat effectful functions as *abstract operations* (interfaces decoupled from implementation), and let *handlers* discharge them. Handlers compose. A runtime keeps a stack and dispatches each operation to the topmost handler that can discharge it; anything not discharged forwards further down.

`ctx.waterfall`'s delegate-or-short-circuit split *is* the OpForward/OpHandle rule pair. Cordis' capability seams (`fs/*`, `tools/*`, `telemetry/*`) are operation namespaces. Cooperative listeners that mutate a shared request then delegate are the classic discharge-and-reinvoke pattern.

But only half of Cordis is effect handlers. Service-lookup-by-key is a **service locator with DI** — closer to a reader monad or an OSGi registry than to algebraic effects. So:

> Cordis ≈ DI container + one-shot effect handlers + explicit reversibility.

## 2. Coroutines: the mechanism underneath

Wang cites Kawahara & Kameyama, *One-shot Algebraic Effects as Coroutines* (TFP'20), precisely where he notes his handlers are all one-shot. The equivalence is load-bearing: **a handler that resumes the computation exactly once is a coroutine resume.** Python generators are one-shot delimited continuations — `yield` suspends, `.send()` resumes, once. So the whole handler stack can be built *without* `with` blocks: make the workflow a generator that yields `Op(...)` values, and have the driver hold the continuation explicitly as the generator object. `greenlet` gives the stackful version, which matters for agents because an op often fires deep inside library code where you cannot `yield from` all the way up.

This is also exactly why multi-shot fails in Python. **There is no `fork()` for a coroutine.** CPython frames are not clonable — locals, cell vars, exception state, and for greenlet an actual C stack. OCaml 5 implements effects as fibers (stack segments), one-shot by default because the fiber is *consumed* on resume; Hillerström's `multicont` works by copying the fiber, and that copy is the primitive Python lacks. Erlang has the same hole, which is why OTP restarts from state rather than resuming — supervision is the workaround for uncloneable green threads.

Note that DSH's `next()` is not a coroutine at all. It is CPS by convention — a callback you may or may not invoke. That is why it cannot suspend and why it is structurally one-shot.

## 3. Reversibility: Erlang/OTP and OSGi

Cordis' "temporal composability" is Erlang's hot code loading with extra steps: two versions of a module resident simultaneously, processes migrating on their next call, supervision trees restarting cleanly on failure. OSGi bundles are the JVM equivalent — dynamic mount/unmount with service registries, structurally what Cordis does. Smalltalk images and Common Lisp live redefinition are the older ancestors. None had a formal reversibility guarantee, which is Cordis' actual novelty claim.

The Erlang connection runs deeper than hot reload: "let it crash" plus supervisors is exactly Prime Agent's recovery story (crashed worker restores from session JSONL plus a kernel snapshot). Both branches independently rediscovered supervision.

**AOP — half right.** Around-advice ≈ waterfall; pointcuts ≈ capability seams; join points ≈ typed events. But AspectJ weaves statically and irreversibly, whereas Cordis mounts dynamically and unwinds. And the DI half is not AOP at all.

## 4. Probabilistic programming: the missing trick

Wang's own related work points here: Pyro and Edward are built on effect handlers, and Ścibior & Kammar structured inference algorithms as patterns over abstract operations. PPLs get *multi-shot semantics out of one-shot machinery* via `trace` + `replay`: record the choices, re-run replaying a prefix, diverge at the fork point. DSH's session fork is this trick, unnamed: resume, fork, search, and replay all operate on one event stream, under a runtime invariant that everything reaching a model request must be rebuildable from the log.

## 5. The three fork tiers

The tiers are orthogonal to the model-authored vs composition-first axis from Part 1. That axis asks *who authors the control flow*. The tiers ask *how you fork and resume*. Almost everything shipping today sits in the bottom tier regardless of camp.

| Tier | Mechanism | Cost to fork | Who is there |
|---|---|---|---|
| **1** | Cloneable continuation (fiber copy) | Cheapest; pure ops only | Wang proposed it, admits Python can't. OCaml 5 `multicont`, Koka. **No agent system.** |
| **2** | Serializable one-shot coroutine + world snapshot | No re-execution, but no cloning either | **Nobody.** This is the gap. |
| **3** | Full replay from log | Re-runs the entire prefix | DSH session fork, Prime Agent (JSONL + kernel snapshot), Pyro `replay` |

<!-- IMAGE LABELS. The figure places "POC Phase 4 — the gap" in tier 2 and "POC Phase 1–3" in tier 3. The plan in Part 5 differs: Phase 1B probes tier 2, and Phase 4 is tier 1. The POC labels also point at a plan that won't be published. Redraw before publishing. -->
![The three fork tiers against who authors the loop. Tier 1, cloneable continuation: Wang proposed it on the harness side, never built; the model side is unexplored. Tier 2, serializable coroutine plus world snapshot: the gap, unexplored on both sides. Tier 3, replay from log: DeepSeek Harness on the harness side, Prime Agent on the model side.](/assets/harnesses-as-effect-handlers/fork-tiers.png)

Why tier 2 is empty and interesting: Wang uses `with` blocks, so the continuation is implicit in the Python stack and can never be touched. DSH throws the continuation away and rebuilds from the event log. A generator-based interpreter makes the continuation a **first-class object** — so even without cloning it, you can serialize it and checkpoint without replaying. That is strictly better than replay for long trajectories, where re-executing a 200-step prefix to fork at step 201 is what makes trajectory search expensive.

Design consequence: build the interpreter generator-based, not `with`-based. Same ~150 lines, and it buys tier 2 instead of locking you into tier 3.

**Tier 3 already runs in production: durable execution.** Temporal, Restate and DBOS run a workflow as ordinary code and record the result of every side effect in an event history. After a crash, they rebuild the continuation by running the code again against that history. A recorded effect returns its saved result and does not run a second time. This is the PPL trace-and-replay trick from §4, built for operations. It is also why these engines demand deterministic workflow code: no wall-clock time, no unseeded random numbers, no map iteration in an unstable order. Agent frameworks already run on them. The OpenAI Agents SDK and Pydantic AI both ship Temporal integrations: the agent loop runs as a workflow, and model and tool calls run as activities.

So replaying the prefix is cheap when every effect in it was recorded. Nothing calls the model again. Replay re-runs only the workflow code. What replay cannot rebuild is the world. The history remembers that step 140 wrote a file. It does not put the file back the way it was at step 140, because the world has moved on to step 200. The cost of tier 3 is the world, not the computation.

<!-- TENSION: the paragraph above weakens the "Why tier 2 is empty" claim that re-executing a 200-step prefix is what makes trajectory search expensive. With recorded effects, replay costs CPU only. Tier 2's real advantage is pairing the continuation with a world snapshot. Revise that claim, or narrow it to replay that re-calls the model (no recorded results). -->

## 6. Why forking is hard at all

The reason is not the continuation — it is that **agent effects are not undoable.** A captured continuation cannot un-write a file, un-send an email, or un-spend $4 of tokens. Wang's backtracking is sound because *all* his effects are discharged by handlers. An agent's are not.

Workflow engines cope by sorting effects by what a second run would cost. A read can run again. A write carries an idempotency key, so a second run does nothing. An email can't be taken back, so it runs at most once and never speculatively.[^effect-profile] A saga pairs each step with a compensating step that runs if a later step fails. None of these undoes an effect. They make running again safe, which is what replay needs. Forking needs more: two branches can't both have sent the email.

[^effect-profile]: Hu Wei's Structured Graph Harness ([arXiv 2604.11378](https://arxiv.org/abs/2604.11378)) makes this its Principle 4: sort each step by its side effects, never dispatch high-effect steps speculatively, and give them smaller retry budgets.

So the missing piece is a **checkpointable world**. Part 5 builds it.

## References

- Wang, *Composable Effect Handling for LLM-integrated Scripts* — https://arxiv.org/pdf/2507.22048
- Plotkin & Pretnar, *Handlers of Algebraic Effects* (ESOP'09)
- Kammar, Lindley & Oury, *Handlers in Action* (ICFP'13)
- Kawahara & Kameyama, *One-shot Algebraic Effects as Coroutines* (TFP'20)
- Bauer & Pretnar, *Programming with Algebraic Effects and Handlers* (2015)
- Hillerström, `multicont` for OCaml 5 (tier 1)
- For reversibility: the OSGi service-registry model, and Erlang/OTP's `code_change` and supervision docs
- Garcia-Molina & Salem, *Sagas* (SIGMOD'87)
- Hu Wei, *From Agent Loops to Structured Graphs* (position paper) — https://arxiv.org/abs/2604.11378

**Durable execution (tier 3 in production)**
- Temporal, workflow determinism rules — https://docs.temporal.io/workflow-definition
- Temporal × OpenAI Agents SDK — https://docs.temporal.io/develop/python/integrations/openai-agents
- Pydantic AI × Temporal — https://pydantic.dev/docs/ai/integrations/durable_execution/temporal/
- Restate — https://restate.dev
- DBOS — https://www.dbos.dev
