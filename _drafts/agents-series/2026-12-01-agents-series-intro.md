---
title:  "LLM agents"
category: programming
date: 2026-12-01
---

<!-- DRAFT. The articles list and the opening are a first pass. -->

An LLM agent is a model in a loop. The model asks for things to happen: read a file, run a command, call an API. Something else makes them happen. That something is the *harness*. Most of what makes an agent useful, safe, or cheap lives there, not in the model.

This series reads the harness one way: **an agent is a program whose effects someone else handles.** The model asks for an effect. A handler decides whether to carry it out, how, and with what authority. Each part answers one question:

- Who writes the control flow: the model or the harness author?
- How does an effect reach the code that carries it out?
- How do you make sure no effect can skip the check?
- What authority may an effect use, when the agent finds out what it needs only while it runs?
- How do you undo an effect, so you can try again?

The {% include xref.html url="/programming/authorization-series-intro.html" text="Authorization" %} series is the background for Parts 3 and 4. It supplies the reference monitor, the PEP/PDP split, and capabilities.

## The map

```
loop       who writes the control flow?                  Part 1
           the model (RLM) or the harness author (Cordis)
  → effect how does an effect reach its handler?         Part 2
           a stack of one-shot handlers, i.e. coroutines
  → bound  how do you make the check unavoidable?        Part 3
           a sandbox with no route around the gateway
  → auth   what authority may the effect use?            Part 4
           decided at runtime, delegated as capabilities
  → undo   how do you fork and try again?                Part 5
           snapshot the world, save the continuation
```

## The articles

1. **{% include xref.html url="/programming/the-harness-landscape.html" text="The harness landscape" %}** — *the loop*: what a harness is, how it grew from ReAct to Claude Code, and why the field split over who writes the control flow: the model (RLM, Prime Agent) or the harness author (Cordis, DeepSeek Harness).
2. **{% include xref.html url="/programming/harnesses-as-effect-handlers.html" text="Harnesses as effect handlers" %}** — *the effects*: algebraic effects as the theory under harness plugins, why a one-shot handler is a coroutine, and the three ways to fork an agent.
3. **{% include xref.html url="/programming/llm-sandbox.html" text="LLM sandboxing" %}** — *the boundary*: a compute sandbox joined to a capability gateway, so that the gateway is both correct and unavoidable.
4. **{% include xref.html url="/programming/what-agents-change.html" text="What agents change" %}** — *the authority*: four assumptions of ordinary sandboxing that agents break, and how to decide and delegate authority that changes while the agent runs.
5. **{% include xref.html url="/programming/forking-a-checkpointable-world.html" text="Forking a checkpointable world" %}** — *the undo*: agent effects can't be undone, so forking needs world snapshots, a trace, and continuations you can save.
