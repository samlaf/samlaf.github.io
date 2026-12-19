---
title:  "Code that waits"
series: concurrency
category: programming
date:   2026-12-10
---

<!-- STUB. Outline and notes only; prose to come. -->

Working title.

**Thesis:** Promises, futures, tasks, goroutines and Effect programs are all ways to write code that waits. The names hide how alike they are. Each design answers five questions, one per section: what you hold, how it pauses, who runs it, how it ends, and what it costs. The answers explain most surprises in async code: a promise that started before you asked, a future that never ran, a task nobody can cancel, a goroutine that outlived its caller.

**Scope:** {% include xref.html url="/programming/reifying-control-flow.html" text="Reifying control flow" %} owns the machinery underneath: coroutines, continuations and handlers. {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %} answers §3. {% include xref.html url="/programming/sharing-state.html" text="Sharing state" %} covers what happens when tasks touch the same memory. {% include xref.html url="/programming/effect-systems.html" text="Effect systems" %} owns effect types: what a signature says a function does.

- [1. What you hold](#1-what-you-hold)
  - [The handle](#the-handle)
  - [When it starts](#when-it-starts)
  - [Running it again](#running-it-again)
  - [Push or pull](#push-or-pull)
- [2. How it pauses](#2-how-it-pauses)
- [3. Who runs it](#3-who-runs-it)
- [4. How it ends](#4-how-it-ends)
  - [Cancelling](#cancelling)
  - [Outliving the caller](#outliving-the-caller)
  - [Errors](#errors)
- [5. What it costs](#5-what-it-costs)
- [6. The map](#6-the-map)
- [Open questions](#open-questions)
- [References](#references)

## 1. What you hold

### The handle

What does the value in your hand stand for?

- **A running computation.** JS `Promise`, C# `Task`, Tokio's `JoinHandle`. It's a receipt for work already in progress.
- **A paused computation, usable once.** A Rust `Future`, a Python coroutine object, a JS generator object. Running it uses it up.
- **A program.** Effect, ZIO, Haskell `IO`. It's a recipe, and each run makes a fresh computation.
- **Nothing.** Go's `go f()` returns no handle. You reach a goroutine only through the channels you gave it.
- A thunk, `() => Promise`, is the do-it-yourself program. Retry libraries take exactly this: `p-retry` in JS, `tokio-retry` and `backoff` in Rust. A future can't be retried, so they ask for a closure that makes a new one.

### When it starts

- **Eager:** at creation. `Promise`, C# `Task`, `go f()`.
- **Lazy:** at the first poll or resume. Rust futures, Lua coroutines, Python coroutines (until awaited or wrapped in a task). Cox's `coro.New`: "If resume has not been called, then f does not run at all."
- **When run:** Effect and `IO` start only when a runtime runs them, and again on every run.
- Each default has its own trap. Eager makes fire-and-forget the default, so leaks are easy. Lazy makes a forgotten `await` a no-op. Rust and Python both warn about it: `unused_must_use`, and "coroutine was never awaited."

### Running it again

- Only programs can. A promise caches its result. A future or a coroutine is used up.
- Running again means *restarting*, not resuming the same pause twice. Resuming twice needs a multi-shot continuation, which almost no runtime offers. See {% include xref.html url="/programming/reifying-control-flow.html#2-continuations" text="Reifying control flow" %}. Effect gets re-runs cheaply: `Effect.gen` stores your generator *function*, and calls it again on every run to get a fresh generator.
- This is what makes retry, repeat, timeout and race plain functions from programs to programs.
- STM depends on it: a transaction that loses a conflict must run again. See {% include xref.html url="/programming/sharing-state.html" text="Sharing state" %}.

### Push or pull

Who drives it?

- **Push (completion).** The producer calls you back: `.then`, callbacks, C# task continuations.
- **Pull (polling).** The executor asks "ready yet?" and the future leaves a waker to call when it might be. Rust's `Future::poll` works this way.
- The kernel splits the same way: readiness (`epoll`, `kqueue`) versus completion (`io_uring`, IOCP). See {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %}.
- Rust mixes the two: the executor pulls with `poll`, and the waker pushes "try again". {% include xref.html url="/programming/control-data-or-demand.html" text="Control, data or demand" %} covers the split beyond futures.

## 2. How it pauses

- **Stackless:** only the top frame can pause, so every caller on the way up must be async too. Promises and futures in JS, Python, Rust, C# and Kotlin.
- **Stackful:** any frame can pause, and the whole stack is set aside. Goroutines, Java virtual threads, Lua, OCaml 5.
- Function colour (Nystrom, 2015) is what stackless costs: `async` spreads up the call graph. Go and Java's virtual threads have no colours.
- {% include xref.html url="/programming/reifying-control-flow.html#1-three-questions-about-coroutines" text="Reifying control flow" %} maps every design on this axis and two others, and explains what lies underneath: continuations and handlers.

## 3. Who runs it

These are listed here and answered in {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %}.

- **Who owns the scheduler?** The language runtime (Go, the BEAM, the JS event loop), a library you choose (Tokio, smol, Rayon), the caller (a plain coroutine: `resume` *is* the scheduler), the kernel (threads), or the host (WASI 0.3).
- **Cooperative or preemptive?** Explicit yield points, or a scheduler that can stop you anywhere.
- **Concurrency only, or parallelism too?** Cox: coroutines give "concurrency without parallelism"; goroutines give both.
- **Can schedulers nest?** Who blocks on the operating system, and does every other layer yield to it?

## 4. How it ends

### Cancelling

- **No way:** a JS `Promise`.
- **A token you pass by hand:** Go's `context.Context`, C#'s `CancellationToken`, JS's `AbortSignal`.
- **Drop it:** Rust. Every `.await` is a place the future may stop forever, so each future must say whether it is *cancel-safe*. Tokio's `select!` docs list which ones are.
- **An exception at the pause point:** Python's `CancelledError`, Kotlin's `CancellationException`. In Cox's design, `cancel` makes the blocked `yield` panic with `ErrCanceled`.
- **Interruption by the runtime:** Effect and ZIO interrupt a fiber and run its finalizers.

### Outliving the caller

- **Structured:** a task can't outlive its caller. Children end before the scope that started them. Trio's nurseries, Kotlin's `coroutineScope`, Swift's task groups, Java's `StructuredTaskScope`, Effect's fiber scopes. Cox's prime sieve gets the same result from deferred `cancel` calls.
- **Unstructured:** it can. `go f()`, `tokio::spawn`, a promise nobody awaits.
- N. J. Smith (2018), "Notes on structured concurrency, or: Go statement considered harmful."

### Errors

- **To whoever resumes it.** In Cox's design, a panic inside the coroutine re-panics in the goroutine waiting in `resume`. A Tokio `JoinHandle` returns an error if the task panicked.
- **Into the type:** Effect's `E`, Rust's `Result`. See {% include xref.html url="/programming/effect-systems.html" text="Effect systems" %}.
- **To the whole process:** a goroutine's unrecovered panic kills the program. So does an unhandled promise rejection in Node, by default.

## 5. What it costs

- **Memory per paused task.**
  - A Rust future: exactly its state machine. It needs no heap at all unless you spawn it.
  - A goroutine: a 2 KiB stack to start, which grows by copying.
  - An OS thread: a large virtual stack reserved up front (8 MiB by default with glibc on Linux), committed page by page.
  - An Effect fiber: heap objects, plus the runtime's own stack of continuations.
- **Time per switch.** Cox's figures, on a 2019 MacBook Pro:
  - A direct coroutine switch in the runtime: about 20 ns.
  - A coroutine built from goroutines and channels: about 190 ns per switch.
  - A goroutine switch: "a few hundred nanoseconds." A thread switch: "a few microseconds."
- **Moving it across threads.** Rust's `Send`: a multi-threaded executor needs `Send` futures. Holding a non-`Send` value across an `.await` pins the future to one thread.
- **Saving it to disk, or moving it to another machine.** A stack holds raw pointers, so almost no runtime can serialize a paused task. Durable execution (Temporal, Restate, DBOS) replays a log of recorded effects instead. {% include xref.html url="/programming/harnesses-as-effect-handlers.html#5-the-three-fork-tiers" text="Harnesses as effect handlers" %} sorts the options into three tiers.

## 6. The map

| | Holds | Starts | Run again? | Stack | Scheduler | Cancel |
| --- | --- | --- | --- | --- | --- | --- |
| JS `Promise` | a running computation | at creation | no | stackless | the event loop | `AbortSignal`, by hand |
| Rust `Future` | a paused computation | first poll | no | stackless | a library (Tokio, smol) | drop it |
| Python coroutine | a paused computation | when awaited or wrapped in a task | no | stackless | a library (asyncio, Trio) | `CancelledError` |
| Kotlin coroutine | a `Job` or `Deferred` | at launch, by default | no | stackless | a library dispatcher | at suspension points |
| Go goroutine | nothing | at `go` | no | stackful | the runtime, preemptive | `context.Context` |
| Java virtual thread | a `Thread` | at `start()` | no | stackful | the JVM | `interrupt()` |
| Lua coroutine | a paused coroutine | first `resume` | no | stackful | the caller | `coroutine.close` |
| Effect, ZIO | a program | when run | yes | generators, run on fibers | the library's runtime | interruption |

## Open questions

- Is "nothing" (Go) a real answer to "what you hold", or a sign that the question assumes a handle?
- Should push and pull move to §3, next to readiness and completion I/O?
- Should the map open the post instead of closing it? Readers could then read each section as one column of the table.

## References

- Russ Cox, ["Coroutines for Go"](https://research.swtch.com/coro), 2023
- without.boats, ["Coroutines and effects"](https://without.boats/blog/coroutines-and-effects/), 2024
- Russell Johnston, ["Rust effect lowering"](https://www.abubalay.com/blog/2024/01/14/rust-effect-lowering), 2024
- Bob Nystrom, ["What Color is Your Function?"](https://journal.stuffwithstuff.com/2015/02/01/what-color-is-your-function/), 2015
- Nathaniel J. Smith, ["Notes on structured concurrency, or: Go statement considered harmful"](https://vorpus.org/blog/notes-on-structured-concurrency-or-go-statement-considered-harmful/), 2018
