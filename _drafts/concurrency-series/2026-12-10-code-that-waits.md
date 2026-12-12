---
title:  "Code that waits"
series: concurrency
category: programming
date:   2026-12-10
---

<!-- STUB. Outline and notes only; prose to come. -->

Working title.

**Thesis:** Promises, futures, coroutines, generators, goroutines and effects are all ways to write code that waits. The names hide how alike they are. Each design answers the same short list of questions, in five groups: what you hold, how it pauses, who runs it, how it ends, and what it costs. Underneath every answer sits one idea, the continuation: the rest of the computation from some point on. Each design is a choice about what you may do with it. You may call it once or many times, save it, or hand it to the caller or to a handler further up the stack.

**Scope:** this post owns the questions and the continuation theory. {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %} answers the questions in §3. {% include xref.html url="/programming/sharing-state.html" text="Sharing state" %} covers what happens when tasks touch the same memory. {% include xref.html url="/programming/harnesses-as-effect-handlers.html" text="Harnesses as effect handlers" %} applies §6 to agents: how to fork one, and why replay is what ships.

- [1. What you hold](#1-what-you-hold)
- [2. How it pauses](#2-how-it-pauses)
- [3. Who runs it](#3-who-runs-it)
- [4. How it ends](#4-how-it-ends)
- [5. What it costs](#5-what-it-costs)
- [6. Continuations underneath](#6-continuations-underneath)
  - [Algebraic effects and handlers](#algebraic-effects-and-handlers)
  - [Coroutines are one-shot continuations](#coroutines-are-one-shot-continuations)
- [7. The map](#7-the-map)
- [Open questions](#open-questions)
- [References](#references)

## 1. What you hold

**Q1. What does the value in your hand stand for?**

- **A running computation.** JS `Promise`, C# `Task`, Tokio's `JoinHandle`. It's a receipt for work already in progress.
- **A paused computation, usable once.** A Rust `Future`, a Python coroutine object, a JS generator object. Running it uses it up.
- **A program.** Effect, ZIO, Haskell `IO`. It's a recipe, and each run makes a fresh computation.
- **Nothing.** Go's `go f()` returns no handle. You reach a goroutine only through the channels you gave it.
- A thunk, `() => Promise`, is the do-it-yourself program. Retry libraries take exactly this: `p-retry` in JS, `tokio-retry` and `backoff` in Rust. A future can't be retried, so they ask for a closure that makes a new one.

**Q2. Eager or lazy?** When does the work start?

- **Eager:** at creation. `Promise`, C# `Task`, `go f()`.
- **Lazy:** at the first poll or resume. Rust futures, Lua coroutines, Python coroutines (until awaited or wrapped in a task). Cox's `coro.New`: "If resume has not been called, then f does not run at all."
- **When run:** Effect and `IO` start only when a runtime runs them, and again on every run.
- Each default has its own trap. Eager makes fire-and-forget the default, so leaks are easy. Lazy makes a forgotten `await` a no-op. Rust and Python both warn about it: `unused_must_use`, and "coroutine was never awaited."

**Q3. Can you run it again?**

- Only programs can. A promise caches its result. A future or a coroutine is used up.
- Running again means *restarting*, not resuming the same pause twice. That second power is multi-shot, in §6. Effect gets re-runs cheaply: `Effect.gen` stores your generator *function*, and calls it again on every run to get a fresh generator.
- This is what makes retry, repeat, timeout and race plain functions from programs to programs.
- STM depends on it: a transaction that loses a conflict must run again. See {% include xref.html url="/programming/sharing-state.html" text="Sharing state" %}.

**Q4. Is it a value?** Moura and Ierusalimschy's *first-class* versus *constrained*.

- First-class: Lua coroutines, generator objects, futures. You can store them, pass them, and resume them from anywhere.
- Constrained: CLU's iterators run only inside a `for` loop. That constraint is why CLU could keep them on the program stack.

**Q5. Who drives it: push or pull?**

- **Push (completion).** The producer calls you back: `.then`, callbacks, C# task continuations.
- **Pull (polling).** The executor asks "ready yet?" and the future leaves a waker to call when it might be. Rust's `Future::poll` works this way.
- Iterators split the same way. Go's push iterator is `func(yield func(V) bool)` and its pull iterator is `func() (V, bool)`. Converting push into pull needs a coroutine: that is Cox's `coro.Pull`.
- The kernel splits the same way: readiness (`epoll`, `kqueue`) versus completion (`io_uring`, IOCP). See {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %}.

## 2. How it pauses

**Q6. Stackful or stackless?** Which frames can suspend?

- **Stackless:** only the top frame. Every caller on the way up must itself be a coroutine. Generators, and async/await in JS, Python, Rust, C# and Kotlin. Compilers turn each one into a state machine. A Rust future has an exact size, known at compile time. Recursion needs a box.
- **Stackful:** any frame, at any depth. The whole stack is set aside. Lua, goroutines, Java virtual threads, greenlet, OCaml 5 fibers. They need a stack that can grow or be copied, and C frames on that stack complicate it.
- Function color (Nystrom, 2015) is what stackless costs: `async` spreads up the call graph. Go and Java's virtual threads have no colors.
- Cox makes the same point about generators: "only the top-most frame" can yield. A recursive Python generator loses values unless every level re-yields them with `yield from`.
- Boats would pick a stackful design if not for Rust's constraints, so coroutines could recurse.

**Q7. Symmetric or asymmetric?**

- **Asymmetric:** a yield returns to whoever resumed you. Lua, Python, Rust.
- **Symmetric:** a coroutine transfers control to any other coroutine it names. Simula, Modula-2.
- Moura and Ierusalimschy show the two have equal power. Asymmetric is easier to follow, so most languages choose it.
- Cox's design is asymmetric but bends: the resume function is a value, so "any coroutine C can call another coroutine D's next function and become the coroutine that D yields to."

**Q8. Where does a yield go: to the caller, or to a handler?**

- **Lexical:** a coroutine yields to its caller. The call site shows it: `.await`, `?`.
- **Dynamic:** an exception or an effect goes to the nearest handler up the stack, which may be far away.
- Boats' table crosses this with typing:

  | | Exceptions | I/O |
  | --- | --- | --- |
  | Dynamically typed, dynamically scoped | panics | blocking calls |
  | Statically typed, dynamically scoped | checked exceptions | an IO effect (Koka, Effekt) |
  | Statically typed, lexically scoped | `Result` and `?` | async/await |

- Boats' thesis: coroutines and effect handlers are "in some ways isomorphic." The difference that matters to users is scope, and lexical scope keeps control flow visible. That is why Rust chose `Result` and `?` over checked exceptions.
- Python and JS async seem to fill the fourth cell, dynamically typed and lexically scoped. You must write `await` to get the result, but leaving it out isn't an error until the program runs.
- Effect sits in two cells at once. Each `yield*` is lexical. But `R` is a typed, dynamically scoped lookup: a service comes from whichever `provide` encloses the run.

**Q9. Are the effects in the type?**

- Does the signature say whether it can pause, fail or need something? `Effect<A, E, R>` says all three. A Rust `async fn` returning `Result<T, E>` says the first two. `Promise<A>` says only what success returns.
- *Layered* or *unlayered* (Boats). Monads stack in order: `IO<Result<T, E>>` is not `Result<IO<T>, E>`. Coroutines and handlers don't care about order. A single coroutine can yield both items and `Pending`, which is Boats' case for `poll_next` over `async fn next`.

## 3. Who runs it

These are listed here and answered in {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %}.

- **Q10. Who owns the scheduler?** The language runtime (Go, the BEAM, the JS event loop), a library you choose (Tokio, smol, Rayon), the caller (a plain coroutine: `resume` *is* the scheduler), the kernel (threads), or the host (WASI 0.3).
- **Q11. Cooperative or preemptive?** Explicit yield points, or a scheduler that can stop you anywhere.
- **Q12. Concurrency only, or parallelism too?** Cox: coroutines give "concurrency without parallelism"; goroutines give both.
- **Q13. Can schedulers nest?** Who blocks on the operating system, and does every other layer yield to it?

## 4. How it ends

**Q14. How do you cancel it?**

- **No way:** a JS `Promise`.
- **A token you pass by hand:** Go's `context.Context`, C#'s `CancellationToken`, JS's `AbortSignal`.
- **Drop it:** Rust. Every `.await` is a place the future may stop forever, so each future must say whether it is *cancel-safe*. Tokio's `select!` docs list which ones are.
- **An exception at the pause point:** Python's `CancelledError`, Kotlin's `CancellationException`. In Cox's design, `cancel` makes the blocked `yield` panic with `ErrCanceled`.
- **Interruption by the runtime:** Effect and ZIO interrupt a fiber and run its finalizers.

**Q15. Can a task outlive the code that started it?**

- **Structured:** no. Children end before the scope that started them. Trio's nurseries, Kotlin's `coroutineScope`, Swift's task groups, Java's `StructuredTaskScope`, Effect's fiber scopes. Cox's prime sieve gets the same result from deferred `cancel` calls.
- **Unstructured:** yes. `go f()`, `tokio::spawn`, a promise nobody awaits.
- N. J. Smith (2018), "Notes on structured concurrency, or: Go statement considered harmful."

**Q16. Where do errors go?**

- **To whoever resumes it.** In Cox's design, a panic inside the coroutine re-panics in the goroutine waiting in `resume`. A Tokio `JoinHandle` returns an error if the task panicked.
- **Into the type:** Effect's `E`, Rust's `Result`.
- **To the whole process:** a goroutine's unrecovered panic kills the program. So does an unhandled promise rejection in Node, by default.

## 5. What it costs

**Q17. How much memory does one paused task take?**

- A Rust future: exactly its state machine. It needs no heap at all unless you spawn it.
- A goroutine: a 2 KiB stack to start, which grows by copying.
- An OS thread: a large virtual stack reserved up front (8 MiB by default with glibc on Linux), committed page by page.
- An Effect fiber: heap objects, plus the runtime's own stack of continuations.

**Q18. How long does a switch take?** Cox's figures, on a 2019 MacBook Pro:

- A direct coroutine switch in the runtime: about 20 ns.
- A coroutine built from goroutines and channels: about 190 ns per switch.
- A goroutine switch: "a few hundred nanoseconds." A thread switch: "a few microseconds."

**Q19. Can you move it, or save it?**

- **Across threads.** Rust's `Send`: a multi-threaded executor needs `Send` futures. Holding a non-`Send` value across an `.await` pins the future to one thread.
- **To disk, or to another machine.** A stack holds raw pointers, so almost no runtime can serialize a paused task. Durable execution (Temporal, Restate, DBOS) replays a log of recorded effects instead. {% include xref.html url="/programming/harnesses-as-effect-handlers.html#5-the-three-fork-tiers" text="Harnesses as effect handlers" %} sorts the options into three tiers.

## 6. Continuations underneath

- A continuation is the rest of the computation from some point on. Every answer above is a choice about what you may do with one.
- **Continuation-passing style (CPS)** makes it an explicit function. A callback is a continuation. A promise is CPS with a queue in front.
- **Undelimited** continuations (Scheme's `call/cc`) capture the whole rest of the program. They are hard to implement and hard to reason about. Kiselyov's "An argument against call/cc" makes the case.
- **Delimited** continuations capture only up to a marker: Felleisen's prompts (1988), and Danvy and Filinski's `shift`/`reset` (1990). Every construct in this post is delimited. A generator captures up to its caller. An effect handler captures up to the handler.
- **One-shot or multi-shot.** A one-shot continuation can be resumed once. Bruggeman, Waddell and Dybvig (1996) show it needs no copying, which makes it much cheaper. Generators, Python coroutines and OCaml 5's continuations are one-shot. Multi-shot needs a copy of the captured stack: Scheme's `call/cc`, Koka, OCaml's `multicont` library.
- Restarting a program (Q3) is the cheap stand-in for multi-shot. Instead of resuming one pause twice, run from the start again. Replaying a trace of recorded choices up to the pause gives the same result. Probabilistic programming and durable execution both do this.

### Algebraic effects and handlers

- Plotkin and Power (2001) gave the algebraic theory of computational effects. Plotkin and Pretnar (2009) introduced *handlers*. Kammar, Lindley and Oury (2013, "Handlers in Action") made them practical. Bauer and Pretnar (2015) is the tutorial.
- The model: an effectful function calls *abstract operations*, interfaces with no implementation. *Handlers* discharge them. The runtime keeps a stack of handlers and sends each operation to the nearest one that can discharge it. An operation it can't discharge goes further down. Handlers compose.
- A handler receives the continuation of the operation. It may resume it once, many times, or never. An exception handler never resumes.

### Coroutines are one-shot continuations

- **A handler that resumes exactly once is a coroutine resume.** Kawahara and Kameyama (2020), *One-shot Algebraic Effects as Coroutines*. Moura and Ierusalimschy (2009) show the same from the other side: full asymmetric coroutines have the power of one-shot delimited continuations.
- So a one-shot handler stack needs no special language support. A Python generator is a one-shot delimited continuation. `yield` suspends and `.send()` resumes, once. Write the program as a generator that yields operations, and the driver holds the continuation as the generator object.
- Stackless versus stackful matters here too. An operation often fires deep inside library code, where no `yield from` chain reaches it. greenlet is the stackful version, and lets any frame suspend.
- **Nothing can `fork()` a coroutine** in most runtimes, which is why multi-shot is rare. CPython frames can't be cloned, with their locals, cell variables and exception state. A greenlet also holds a real C stack. OCaml 5 implements effects as fibers, which are stack segments. A fiber is consumed on resume, so continuations are one-shot by default. Hillerström's `multicont` copies the fiber, and that copy is the primitive Python lacks. Erlang can't clone a process either, which is why OTP restarts from state instead of resuming.
- Wasm is gaining the same machinery. The WasmFX proposal, now being standardized as stack switching, adds three instructions: create, suspend and resume a continuation. It is a mechanism, not a scheduler. See {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %}.

## 7. The map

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

- Boats' table has three rows. Check whether the post places Python and JS async in the fourth cell, or whether that reading is mine.
- Check the exact statement of Moura and Ierusalimschy's equivalence: one-shot continuations, or one-shot subcontinuations?
- Check the cost claim in Bruggeman, Waddell and Dybvig (1996).
- Is "nothing" (Go) a real answer to Q1, or a sign that Q1 assumes a handle?
- Should Q5's push and pull split move to §3, next to readiness and completion I/O?

## References

- Russ Cox, ["Coroutines for Go"](https://research.swtch.com/coro), 2023
- without.boats, ["Coroutines and effects"](https://without.boats/blog/coroutines-and-effects/), 2024
- Russell Johnston, ["Rust effect lowering"](https://www.abubalay.com/blog/2024/01/14/rust-effect-lowering), 2024
- De Moura and Ierusalimschy, ["Revisiting Coroutines"](https://dl.acm.org/doi/pdf/10.1145/1462166.1462167), TOPLAS 2009
- Conway, ["Design of a Separable Transition-Diagram Compiler"](https://dl.acm.org/doi/pdf/10.1145/366663.366704), CACM 1963
- Liskov et al., ["Abstraction Mechanisms in CLU"](https://dl.acm.org/doi/10.1145/359763.359789), CACM 1977
- Bob Nystrom, ["What Color is Your Function?"](https://journal.stuffwithstuff.com/2015/02/01/what-color-is-your-function/), 2015
- Nathaniel J. Smith, ["Notes on structured concurrency, or: Go statement considered harmful"](https://vorpus.org/blog/notes-on-structured-concurrency-or-go-statement-considered-harmful/), 2018
- Felleisen, "The Theory and Practice of First-Class Prompts," POPL 1988
- Danvy and Filinski, "Abstracting Control," LFP 1990
- Bruggeman, Waddell and Dybvig, "Representing Control in the Presence of One-Shot Continuations," PLDI 1996
- Kiselyov, ["An argument against call/cc"](https://okmij.org/ftp/continuations/against-callcc.html)
- Plotkin and Power, "Adequacy for Algebraic Effects," FoSSaCS 2001
- Plotkin and Pretnar, "Handlers of Algebraic Effects," ESOP 2009
- Kammar, Lindley and Oury, "Handlers in Action," ICFP 2013
- Bauer and Pretnar, "Programming with Algebraic Effects and Handlers," 2015
- Kawahara and Kameyama, "One-shot Algebraic Effects as Coroutines," TFP 2020
- Hillerström, `multicont` for OCaml 5
- Brachthäuser, Schuster and Ostermann, ["Effects as Capabilities"](https://ps.informatik.uni-tuebingen.de/publications/brachthaeuser20effects/), OOPSLA 2020
- Phipps-Costin et al., ["Continuing WebAssembly with Effect Handlers"](https://arxiv.org/pdf/2308.08347), OOPSLA 2023
