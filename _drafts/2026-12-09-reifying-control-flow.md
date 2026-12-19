---
title:  "Reifying control flow: coroutines, continuations and handlers"
category: programming
date:   2026-12-09
---

<!-- STUB. Outline and notes only; prose to come. -->

Working title.

**Thesis:** Generators, async functions, coroutines, effect handlers and continuations all let code pause and resume later. They are control flow you can hold. Three questions sort them. Can you hold the paused code as a value? Can it pause from any depth of the stack? Can you resume the same point twice? A fourth question says where a pause goes: to the caller, or to a handler further up. Concurrency is one use of all this. Iteration, parsing, backtracking, exceptions and effect handlers are others.

**Scope:** {% include xref.html url="/programming/code-that-waits.html" text="Code that waits" %} applies this post to concurrency: promises, futures, tasks and their schedulers. {% include xref.html url="/programming/effect-systems.html" text="Effect systems" %} owns effect types: what a signature says a function does. {% include xref.html url="/programming/harnesses-as-effect-handlers.html" text="Harnesses as effect handlers" %} applies handlers to agents.

- [1. Three questions about coroutines](#1-three-questions-about-coroutines)
  - [First-class or constrained](#first-class-or-constrained)
  - [Stackless or stackful](#stackless-or-stackful)
  - [Symmetric or asymmetric](#symmetric-or-asymmetric)
  - [Full coroutines and semicoroutines](#full-coroutines-and-semicoroutines)
- [2. Continuations](#2-continuations)
  - [Coroutine or continuation](#coroutine-or-continuation)
- [3. Where a pause goes](#3-where-a-pause-goes)
  - [Algebraic effects and handlers](#algebraic-effects-and-handlers)
  - [A one-shot handler is a coroutine](#a-one-shot-handler-is-a-coroutine)
- [4. Not only for concurrency](#4-not-only-for-concurrency)
- [Open questions](#open-questions)
- [References](#references)

## 1. Three questions about coroutines

![A grid of coroutine designs. Columns: stackless, which yields only from its own frame, and stackful, which yields from any depth. Rows: first-class, a value you hold and resume, and constrained, tied to one construct. First-class and stackless: semicoroutines, such as generators, async/await, Kotlin suspend functions, C++20 coroutines and Effect.gen. First-class and stackful: full coroutines, as powerful as one-shot continuations, such as Lua, Ruby fibers, OCaml 5 effect handlers, Go's iter.Pull, greenlet, Simula and Modula-2. Constrained and stackless: CLU and Sather iterators. Constrained and stackful: goroutines and Java virtual threads, which the scheduler resumes. Copying a full coroutine's stack gives multi-shot continuations: Scheme call/cc, Koka, Unison, OCaml multicont. Tags mark each entry as asymmetric or symmetric, which doesn't change its power](/assets/reifying-control-flow/coroutine-axes.svg)

- Moura and Ierusalimschy (2009) sort coroutines with three questions. The grid shows the two that change what a design can do. The tags show the third.
- The bottom-right cell is a stretch. Goroutines and virtual threads are threads, not coroutines: you never hold one or resume it. They sit there because they are stackful, and because only the scheduler can resume them.

### First-class or constrained

- **First-class:** Lua coroutines, generator objects, futures. You can store them, pass them, and resume them from anywhere.
- **Constrained:** CLU's iterators run only inside a `for` loop. That constraint is why CLU could keep them on the program stack.

### Stackless or stackful

Which frames can pause?

- **Stackless:** only the top frame. Every caller on the way up must itself be a coroutine. Generators, and async/await in JS, Python, Rust, C# and Kotlin. Compilers turn each one into a state machine. A Rust future has an exact size, known at compile time. Recursion needs a box.
- **Stackful:** any frame, at any depth. The whole stack is set aside. Lua, goroutines, Java virtual threads, greenlet, OCaml 5 fibers. They need a stack that can grow or be copied, and C frames on that stack complicate it.
- Function colour (Nystrom, 2015) is what stackless costs: `async` spreads up the call graph. Go and Java's virtual threads have no colours. {% include xref.html url="/programming/effect-systems.html#why-colouring-happens" text="Effect systems" %} covers the type-level side.
- Cox makes the same point about generators: "only the top-most frame" can yield. A recursive Python generator loses values unless every level re-yields them with `yield from`.
- Boats would pick a stackful design if not for Rust's constraints, so coroutines could recurse.

### Symmetric or asymmetric

- **Asymmetric:** a yield returns to whoever resumed you. Lua, Python, Rust.
- **Symmetric:** a coroutine transfers control to any other coroutine it names. Simula, Modula-2, greenlet.
- Moura and Ierusalimschy show the two have equal power. Asymmetric is easier to follow, so most languages choose it.
- Cox's design is asymmetric but bends: the resume function is a value, so "any coroutine C can call another coroutine D's next function and become the coroutine that D yields to."

### Full coroutines and semicoroutines

- A *full* coroutine is first-class and stackful: Lua, greenlet, OCaml 5 fibers. Whether it is symmetric doesn't change its power. A full coroutine is as expressive as a one-shot continuation (§2).
- Anything less is a *semicoroutine*. A generator is the usual one: stackless, so it yields only from its own frame, and only to its caller.

## 2. Continuations

- A continuation is the rest of the computation from some point on. Every design in §1 is a choice about what you may do with one.
- **Continuation-passing style (CPS)** makes it an explicit function. A callback is a continuation. A promise is CPS with a queue in front.
- **Undelimited** continuations (Scheme's `call/cc`) capture the whole rest of the program. They are hard to implement and hard to reason about. Kiselyov's "An argument against call/cc" makes the case.
- **Delimited** continuations capture only up to a marker: Felleisen's prompts (1988), and Danvy and Filinski's `shift`/`reset` (1990). Every construct in this post is delimited. A generator captures up to its caller. An effect handler captures up to the handler.
- **One-shot or multi-shot.** A one-shot continuation can be resumed once. Bruggeman, Waddell and Dybvig (1996) show it needs no copying, which makes it much cheaper. Generators, Python coroutines and OCaml 5's continuations are one-shot. Multi-shot needs a copy of the captured stack: Scheme's `call/cc`, Koka, OCaml's `multicont` library.
- Restarting is the cheap stand-in for multi-shot. Instead of resuming one pause twice, run from the start again. Replaying a trace of recorded choices up to the pause gives the same result. Probabilistic programming and durable execution both do this.
- **Nothing can `fork()` a coroutine** in most runtimes, which is why multi-shot is rare. CPython frames can't be cloned, with their locals, cell variables and exception state. A greenlet also holds a real C stack. OCaml 5 implements effects as fibers, which are stack segments. A fiber is consumed on resume, so continuations are one-shot by default. Hillerström's `multicont` copies the fiber, and that copy is the primitive Python lacks. Erlang can't clone a process either, which is why OTP restarts from state instead of resuming.

### Coroutine or continuation

- **The difference is mutation.** Resuming a coroutine changes it: the next resume starts from wherever it yielded next. A continuation is a fixed value. Calling a one-shot continuation twice is an error. Calling a multi-shot one twice returns to the same point twice.
- So a coroutine is a mutable cell holding its latest one-shot continuation. Each resume uses up that continuation and stores the next one. Rusky and naasking put it this way in the [Hacker News thread](https://news.ycombinator.com/item?id=40109363) on Boats' post.
- This settles a common mix-up. You can resume a coroutine many times, but each time at a new point. Multi-shot means returning to the *same* point more than once, which backtracking search needs. A coroutine can only fake that by restarting and replaying.

## 3. Where a pause goes

- **To the caller (lexical):** a coroutine yields to whoever resumed it. The call site shows it: `.await`, `?`.
- **To a handler (dynamic):** an exception or an effect goes to the nearest handler up the stack, which may be far away.
- Boats' table crosses this with typing:

  | | Exceptions | I/O |
  | --- | --- | --- |
  | Dynamically typed, dynamically scoped | panics | blocking calls |
  | Statically typed, dynamically scoped | checked exceptions | an IO effect (Koka, Effekt) |
  | Statically typed, lexically scoped | `Result` and `?` | async/await |

- Boats' thesis: coroutines and effect handlers are "in some ways isomorphic." The difference that matters to users is scope, and lexical scope keeps control flow visible. That is why Rust chose `Result` and `?` over checked exceptions.
- Python and JS async seem to fill the fourth cell, dynamically typed and lexically scoped. You must write `await` to get the result, but leaving it out isn't an error until the program runs.
- Effect-TS sits in two cells at once. Each `yield*` is lexical. But `R` is a typed, dynamically scoped lookup: a service comes from whichever `provide` encloses the run.

### Algebraic effects and handlers

![Two roads lead to effect handlers. The monad road runs from Moggi's monads through algebraic effects, such as State, Reader, Writer, Exceptions, Nondeterminism and Probability, to free monads and Effect-TS. The continuation road runs from continuations through delimited continuations. The roads meet at effect handlers, which Unison and Koka implement as multi-shot and OCaml 5 as one-shot. callCC, catch and local are not algebraic](/assets/reifying-control-flow/effects-map.svg)

- Two roads lead to handlers. This post follows the continuation road on the right. Effect-TS sits on the monad road on the left: one monad that fuses reader, error and async. Unison's ["Abilities for the monadically inclined"](https://www.unison-lang.org/docs/fundamentals/abilities/for-monadically-inclined/) translates between the two roads. {% include xref.html url="/programming/effect-systems.html" text="Effect systems" %} tours both.
- Plotkin and Power (2001) gave the algebraic theory of computational effects. Plotkin and Pretnar (2009) introduced *handlers*. Kammar, Lindley and Oury (2013, "Handlers in Action") made them practical. Bauer and Pretnar (2015) is the tutorial.
- The model: an effectful function calls *abstract operations*, interfaces with no implementation. *Handlers* discharge them. The runtime keeps a stack of handlers and sends each operation to the nearest one that can discharge it. An operation it can't discharge goes further down. Handlers compose.
- A handler receives the continuation of the operation. It may resume it once, many times, or never. An exception handler never resumes.

### A one-shot handler is a coroutine

- **A handler that resumes exactly once is a coroutine resume.** Kawahara and Kameyama (2020), *One-shot Algebraic Effects as Coroutines*. Moura and Ierusalimschy (2009) show the same from the other side: full asymmetric coroutines have the power of one-shot delimited continuations.
- So a one-shot handler stack needs no special language support. A Python generator is a one-shot delimited continuation. `yield` suspends and `.send()` resumes, once. Write the program as a generator that yields operations, and the driver holds the continuation as the generator object.
- Effect-TS ships this pattern: `Effect.gen` yields Effects to a runtime that resumes the generator. {% include xref.html url="/programming/effect-systems.html#where-effect-ts-fits" text="Effect systems" %} explains why JavaScript forces it.
- Stackless versus stackful matters here too. An operation often fires deep inside library code, where no `yield from` chain reaches it. greenlet is the stackful version, and lets any frame suspend.
- Wasm is gaining the same machinery. The WasmFX proposal, now being standardized as stack switching, adds three instructions: create, suspend and resume a continuation. It is a mechanism, not a scheduler. See {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %}.

## 4. Not only for concurrency

- **Compilers.** Conway coined the word "coroutine" in 1963 for a compiler: each pass ran as a coroutine over the previous one's output.
- **Iteration.** Generators and CLU iterators. Go's push iterator `func(yield func(V) bool)` becomes a pull iterator `func() (V, bool)` only through a coroutine: `iter.Pull`. {% include xref.html url="/programming/control-data-or-demand.html#who-owns-the-loop" text="Control, data or demand" %} explains why: whichever side doesn't own the loop must keep its state by hand, and a coroutine gives both sides a stack.
- **Backtracking and search.** Multi-shot continuations, or restart and replay.
- **Exceptions.** A handler that never resumes.
- **Effects.** Dependency injection, state, logging: handlers that resume at once. See {% include xref.html url="/programming/effect-systems.html" text="Effect systems" %}.
- **Agents.** A harness is a handler for the model's tool calls. See {% include xref.html url="/programming/harnesses-as-effect-handlers.html" text="Harnesses as effect handlers" %}.
- **Concurrency.** Waiting on I/O without blocking a thread. See {% include xref.html url="/programming/code-that-waits.html" text="Code that waits" %}.

## Open questions

- Boats' table has three rows. Check whether the post places Python and JS async in the fourth cell, or whether that reading is mine.
- Check the exact statement of Moura and Ierusalimschy's equivalence: one-shot continuations, or one-shot subcontinuations? Wikipedia's summary says full coroutines match "one-shot continuations and delimited continuations". Read literally, the second half would make them multi-shot, which contradicts the mutation point in §2.
- Check the cost claim in Bruggeman, Waddell and Dybvig (1996).
- Check that Conway's 1963 paper describes passes as coroutines in the way §4 says.
- Does this post seed a series on control flow later? Candidates: exceptions and unwinding, iterators, structured control flow.

## References

- De Moura and Ierusalimschy, ["Revisiting Coroutines"](https://dl.acm.org/doi/pdf/10.1145/1462166.1462167), TOPLAS 2009
- Conway, ["Design of a Separable Transition-Diagram Compiler"](https://dl.acm.org/doi/pdf/10.1145/366663.366704), CACM 1963
- Liskov et al., ["Abstraction Mechanisms in CLU"](https://dl.acm.org/doi/10.1145/359763.359789), CACM 1977
- Russ Cox, ["Coroutines for Go"](https://research.swtch.com/coro), 2023
- without.boats, ["Coroutines and effects"](https://without.boats/blog/coroutines-and-effects/), 2024
- Bob Nystrom, ["What Color is Your Function?"](https://journal.stuffwithstuff.com/2015/02/01/what-color-is-your-function/), 2015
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
- Unison, ["Abilities for the monadically inclined"](https://www.unison-lang.org/docs/fundamentals/abilities/for-monadically-inclined/)
- Phipps-Costin et al., ["Continuing WebAssembly with Effect Handlers"](https://arxiv.org/pdf/2308.08347), OOPSLA 2023
