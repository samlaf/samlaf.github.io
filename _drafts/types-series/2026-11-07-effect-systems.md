---
title:  "Effect systems"
series: types
category: programming
date:   2026-11-07
---

<!-- STUB. Outline and notes only; prose to come. -->

Working title.

**Thesis:** A type says what a function returns. An effect says what else it does on the way: wait, fail, yield, need a service, never return. Two questions sort every design. Does the effect live in the result type (`getUser : Id -> IO User`) or outside it, on the arrow (`getUser : Id ->{Http} User`)? And is the code plumbed by hand, or does it look like normal code? Unison's three families, monads, direct style and abilities, fill two of the four cells. The other two hold what most programmers write every day: `async`/`await` and callbacks. In power, the cells are about equal. Where the effect lives decides how effects compose, whether code can be generic over them, and what the program costs at run time.

**Scope:** {% include xref.html url="/programming/the-lambda-cube-in-real-languages.html" text="The lambda cube in real languages" %} owns polymorphism, which effect polymorphism reuses. {% include xref.html url="/programming/reifying-control-flow.html" text="Reifying control flow" %} owns continuations: how a handler pauses code and resumes it. {% include xref.html url="/programming/harnesses-as-effect-handlers.html" text="Harnesses as effect handlers" %} applies handlers to agents.

- [1. What is an effect?](#1-what-is-an-effect)
- [2. Four ways to carry an effect](#2-four-ways-to-carry-an-effect)
  - [In the result or on the arrow](#in-the-result-or-on-the-arrow)
  - [Syntax doesn't move the effect](#syntax-doesnt-move-the-effect)
  - [Why colouring happens](#why-colouring-happens)
  - [Where Effect-TS fits](#where-effect-ts-fits)
- [3. What the arrow changes](#3-what-the-arrow-changes)
  - [Unison's scorecard](#unisons-scorecard)
  - [Composition](#composition)
  - [Interface and implementation](#interface-and-implementation)
  - [Effect polymorphism and function colouring](#effect-polymorphism-and-function-colouring)
  - [Run time](#run-time)
  - [What the arrow gives up](#what-the-arrow-gives-up)
- [4. Who handles it](#4-who-handles-it)
- [5. A tour](#5-a-tour)
  - [Effect-TS](#effect-ts)
  - [Unison abilities](#unison-abilities)
- [6. What you get in practice](#6-what-you-get-in-practice)
- [7. The map](#7-the-map)
- [Open questions](#open-questions)
- [References](#references)

## 1. What is an effect?

- Niko Matsakis (2012): an effect system is "basically just a fancy name for tagging functions with some extra information." Java's checked exceptions are one: the effect is the list of exceptions a method throws.
- Niko again: "Currently, Rust has an effect system but refuses to admit it." Rust in 2012 had pure, impure (the default) and `unsafe`.
- Yosh Wuyts (2026): effects are "three distinct features in a trench coat":
  - **Implicit arguments**: capabilities, dependency injection, contexts. Example: `impl Meow with Tuna for Cat` holds only when a `Tuna` is in scope.
  - **Typed coroutines**: `try`, `yield`, `throw`, `async`/`.await`. A coroutine is an "inverted function" that steps out to its caller.
  - **Language primitives**: `Sized`, panicking, non-termination. Non-termination can't be desugared to a coroutine. A termination checker has to back it up.
- Yosh argues that the case for effects is not power, since a strong enough trait system could encode the same things. The case is packaging: three features behind one interface.
- TODO: a table of everyday effects and how a few languages spell them: async, errors, iteration, I/O, state, dependency lookup, nondeterminism, panics, divergence.

## 2. Four ways to carry an effect

Two questions sort the designs. Where does the effect live in the type? And how does the code look?

| | Plumbed by hand | Looks like normal code |
| --- | --- | --- |
| **In the result** | **Monads**: `>>=`, `.then`, `Effect.flatMap` | **Sugared monads**: do-notation, `async`/`await`, Rust's `?`, `Effect.gen` |
| **Not in the result** | **Passed by hand**: callbacks, Go's `ctx`, Zig's `Allocator` | **Direct style**: built into the language. **Abilities**: user-defined and typed |

- The bottom-right cell splits on a third question: who defines the effects, and does the type checker track them? Exceptions in Java and JS are built in. Java tracks checked exceptions on the arrow (`throws`). JS tracks nothing. Kotlin tracks `suspend` on the arrow. OCaml 5 lets users define effects but doesn't track them. Unison, Koka and Effekt track user-defined effects on the arrow.
- Unison's ["Abilities for the monadically inclined"](https://www.unison-lang.org/docs/fundamentals/abilities/for-monadically-inclined/) compares three families: monads, direct style and abilities. They fill the top-left and bottom-right cells. The other two cells are where most code lives.
- *Passed by hand* and *abilities* are one idea at two levels of convenience. A capability passed by hand is an explicit argument. An ability, or a Scala 3 context function (`Console ?=> A`), is that argument made implicit. This is Yosh's first feature, implicit arguments.
- A callback is a hand-written continuation: `getUser(id, (err, user) => ...)` returns nothing, and the effect lives in the argument.

### In the result or on the arrow

- **Monad: the effect is in the result.** `getUser : Id -> IO User` returns a value that *describes* a computation. You must sequence it with `bind` (`flatMap`) to get at the `User`.
- **Effect: the effect is on the arrow.** `getUser : Id ->{Http} User` returns a plain `User`. `{Http}` is a requirement for making the call, like "may throw".
- A good mental model: effects are typed, resumable try/catch.
- Power is not the difference. Algebraic effects correspond to free monads. Filinski (1994) showed that delimited continuations can express any monad. Goldstein (2021) walks through both sides from first principles. Welsh: "direct-style effects and monad effects can be seen as just two different syntaxes for writing the same thing."
- But the difference is not only syntax either, because the type changes. Welsh's Scala 3 version shows it plainly: `Print[A]` is `Console ?=> A`, a context function. The requirement sits in the argument, not in a wrapper around the result.

### Syntax doesn't move the effect

- Sugared monads make code look direct, but the effect stays in the result: `Promise<User>`, `Result<User, E>`, `Effect<User, E, R>`.
- Rust sits here: Boats' coroutines are effects in the result, with keywords for syntax.
- So syntax alone doesn't remove function colouring. An `async` function still can't be passed where a plain one is expected.

### Why colouring happens

- {% include xref.html url="/programming/reifying-control-flow.html#stackless-or-stackful" text="Reifying control flow" %} gives the run-time answer: colour is what stackless costs. A stackless coroutine suspends only its own frame. Every frame between the pause and its handler must cooperate and pass the pause up.
- This post adds the type-level answer. Something must mark each of those frames, and the mark is the colour. JS marks the result (`Promise<T>`), and so does Rust (`impl Future`). Kotlin marks the arrow (`suspend fun getUser(): User`). So putting the effect on the arrow does not remove colour by itself.
- There are two ways out:
  - **A stackful runtime** suspends the whole chain at once, so frames need no mark: Go, Java's virtual threads, OCaml 5.
  - **Effect polymorphism** keeps the mark but lets `map` and friends pass it through: Koka, Unison. See [Effect polymorphism and function colouring](#effect-polymorphism-and-function-colouring).
- Exceptions and implicit arguments never had the problem. Unwinding never resumes, and looking up a service never pauses.
- Haskell is the exception the other way. Its monads come from purity and laziness, not from the runtime.

### Where Effect-TS fits

- Effect-TS is a sugared monad, in the same cell as `async`/`await`. In yceffort's words: "Effect-TS does not implement algebraic effects." An `Effect<A, E, R>` is a lazy value, an "execution plan" that Effect's runtime runs later.
- Why a monad? JavaScript offers only single-frame continuations: generators and async functions. "Generators are only single-frame continuations — they can't capture the entire call stack." So Effect does what JS allows. It makes the program a value and drives it with a generator. Each `yield*` hands an Effect to the runtime, which runs it and resumes the generator with `next(value)`. That is the one-shot handler pattern from {% include xref.html url="/programming/reifying-control-flow.html#a-one-shot-handler-is-a-coroutine" text="Reifying control flow" %}.
- The cell gives it the monad's strengths. Computations are values, so retry, timeout, interruption and structured concurrency are ordinary functions on values. In Unison's terms, it manipulates the call stack "via data structures".
- It also gives the costs. Every function in the chain must return an Effect, which is colouring. And continuations are one-shot: "JavaScript Generators can only be traversed once."
- Which effects can users define? `R` holds user-defined services, which Layers provide. That covers effects that resume at once: config, logging, a database client. It does not cover effects that capture the continuation, such as resuming twice for nondeterminism. `E` and async are fixed channels. So Effect-TS offers user-defined services, but only a fixed set of control effects.

## 3. What the arrow changes

### Unison's scorecard

Unison's comparison, condensed:

| | Monads | Direct style | Abilities |
| --- | --- | --- | --- |
| User-defined effects | yes | no | yes |
| Syntax | unified, with plumbing | custom syntax per feature | unified |
| Teachability, familiarity | poor | good | good |
| Typed effects | typed | not typed | typed |
| Mixing effects | poor | good | good |
| Function colouring | some (`map` vs `traverse`) | some, depends | none |
| Referential transparency | yes | no | partly |
| Call-stack manipulation | via data structures | the compiler's job | via delimited continuations |
| Maturity | limits known | limits known | new, some unknowns |
| Static control flow | yes | no | no |

The sections below take its rows in turn.

### Composition

- A monad is one concrete type. Combining effects means a transformer stack such as `StateT s (ExceptT e IO)`. The order is fixed in the type, `lift` appears everywhere, and library authors write n² instances.
- Effects on the arrow are an open set, `{State s, Exception, IO}`. You choose the order only where the handlers run.
- **Layered or unlayered** (Boats). Monads stack in order: `IO<Result<T, E>>` is not `Result<IO<T>, E>`. Coroutines and handlers don't care about order.
- Effect-TS escapes the stack another way: one fused monad, whose `E` and `R` are open unions. It solves composition, but the effect is still in the result. See [Effect-TS](#effect-ts).

### Interface and implementation

- `State s` is usually *defined* as `s -> (a, s)`. The type is the implementation.
- An effect is only a list of operations. A handler supplies the implementation later.
- Welsh names the monad's problem: `IO` is a type "where the same type indicates the need for effects and provides the implementation of those effects."
- Haskell's mtl (`MonadState s m =>`) is the halfway point. It exists because people wanted this split.

### Effect polymorphism and function colouring

- With the effect on the arrow, `map : (a ->{e} b) -> [a] ->{e} [b]` works for any effect `e`, with no extra code.
- With monads, `map` and `traverse`/`mapM` are different functions. Every higher-order function needs a monadic twin. That is a type-system difference (row polymorphism), not sugar.
- Bob Nystrom, ["What color is your function?"](https://journal.stuffwithstuff.com/2015/02/01/what-color-is-your-function/) (2015). An effect that code can't be generic over splits the library in two: sync and async, `map` and `try_map`, `Iterator` and `AsyncIterator`. Welsh: direct style "avoids the 'colored function' problem with monads."
- Niko's 2012 proposal is a small case of effect polymorphism: "a pure function is only as pure as its arguments are." `pure fn all<T>(v: [T], f: fn(T) -> bool) -> bool` is pure exactly when `f` is. It followed "Lightweight Polymorphic Effects" (Rytz, Odersky and Haller, ECOOP 2012).
- Koka infers effect rows and lets functions be polymorphic in them.
- Rust's effects initiative, also called keyword generics, works on the same problem from inside a language whose effects are in the result.

### Run time

- Monads build the program as closures or data, one allocation per `bind`. Stack traces show the interpreter, not your code.
- Effects capture the real stack only when an operation needs it. That helps both speed and debugging.
- Welsh: continuations "can be implemented as a program transform, but for performance we ideally want runtime support" (Scala Native, Project Loom). {% include xref.html url="/programming/code-that-waits.html#5-what-it-costs" text="Code that waits" %} covers what each approach costs.

### What the arrow gives up

- A monadic computation is a value. You can pass it, store it, and run it twice. Unison's `retry3Times(foo)` takes the computation itself.
- **Referential transparency.** Unison's example: move `IO.ref "empty"` out into a shared `emptyRef`, and the result changes from `"full|empty"` to `"full|full"`, because both uses now share one ref. The fix is to suspend it: `emptyRef = do IO.ref "empty"`. With abilities, refactoring "might require more brain activity than with monads."
- **Static control flow.** An applicative can be inspected before it runs: applicative parsers, and build systems that know their dependencies up front (see {% include xref.html url="/programming/incremental-computation.html" text="Incremental computation" %}). Abilities can't do this, because "there is no way not to evaluate effects or undo an effect."
- Welsh's Scala example shows another cost: a closure that captures an `Error` capability and calls `raise` after its handler has gone fails at run time. Scala's experimental capture checking exists to rule this out.

## 4. Who handles it

- Boats, "Coroutines and effects" (2024): coroutines and effect handlers are "in some ways isomorphic." A coroutine yields to its caller. An effectful expression yields to its handler.
- Boats' design space puts each mechanism on two axes, typing and scoping:

  | | Dynamically scoped | Lexically scoped |
  | --- | --- | --- |
  | Dynamically typed | panics, blocking | |
  | Statically typed | checked exceptions, an IO effect | `Result`, `async`/`.await` |

- "Effect handlers are a generalization of checked exceptions." That makes Java's `throws` the first effect system most programmers met, and its reputation the thing to explain.
- Boats' verdict on Rust's choices: "They are statically typed, lexically scoped, and unlayered."
- The same function, spelled both ways. With coroutines, every call site marks the effect: `fn get_blog() -> HttpResponse yields (Pending | Exception)`, called with `.await?`. With handlers, no call site does: `fn get_blog() -> HttpResponse effect (IO | Exception)`.
- Yosh's main downside: most designs make effects a separate "type and effect system", so a language ends up with two systems instead of one. He suggests resolving effects with Rust's trait resolver.

## 5. A tour

TODO: verify every cell before publishing.

| | Family | Where the effect lives | Who handles it | Resume |
| --- | --- | --- | --- | --- |
| Java | direct style | on the arrow (`throws`), checked exceptions only | `catch` | never |
| JS | direct style for exceptions, sugared monad for async | nowhere, or in the result (`Promise`) | `catch`, the event loop | never |
| Rust | sugared monads | in the result (`Result`, `impl Future`) | the caller | once, through coroutines |
| Haskell | monads, sugared by do-notation | in the result: a transformer stack (mtl) or an effect row inside one monad (polysemy, effectful) | interpreters | varies |
| Effect-TS | sugared monad | in the result: `Effect<A, E, R>` | `catch*` for `E`, layers for `R`, the runtime for async | once, on fibers |
| Go, Zig | passed by hand | in the arguments (`ctx`, `Allocator`) | the caller picks the value | n/a |
| Kotlin | direct style | on the arrow (`suspend`) | the coroutine library | once |
| OCaml 5 | direct style | not in the type | handlers | once by default |
| Koka | abilities | on the arrow, as inferred rows | handlers | many times |
| Unison | abilities | on the arrow: `{IO, Exception} Nat` | handlers | many times |
| Effekt, Scala 3 | abilities | on the arrow, as capabilities | handlers | varies |

### Effect-TS

- §2 places it. This subsection is the hands-on part.
- One type with three parameters: what it returns (`A`), how it fails (`E`), what it needs (`R`).
- `E` and `R` are open unions, so one fused monad does the job of a transformer stack.
- `Effect.gen` with `yield*` plays the role of Haskell's do-notation.
- Layers build the services that `R` asks for. Tests swap the layers.
- Its own runtime runs effects on fibers, with structured concurrency: when one effect in `Effect.all` fails, the rest are interrupted.

### Unison abilities

- Unison's ["Abilities for the monadically inclined"](https://www.unison-lang.org/docs/fundamentals/abilities/for-monadically-inclined/) translates monad patterns into abilities. It is the best bridge for a reader coming from Effect-TS or Haskell.

## 6. What you get in practice

- **Testing.** Swap a handler or a layer, not a mock framework.
- **Dependency injection** without a container: the requirement sits in the type, and a handler provides it.
- **Errors in the signature**, without Java's pain, when the effect is polymorphic.
- **Costs.** Two systems instead of one (Yosh). Error messages. In TypeScript, the run-time cost of encoding everything as one monad.

## 7. The map

![Two roads lead to effect handlers. The monad road runs from Moggi's monads through algebraic effects, such as State, Reader, Writer, Exceptions, Nondeterminism and Probability, to free monads and Effect-TS. The continuation road runs from continuations through delimited continuations. The roads meet at effect handlers, which Unison and Koka implement as multi-shot and OCaml 5 as one-shot. callCC, catch and local are not algebraic](/assets/reifying-control-flow/effects-map.svg)

- The figure's two roads are the two ends of §2. The monad road keeps the effect in the result, as Effect-TS and free monads do. The continuation road puts it on the arrow, as Koka and Unison do. OCaml 5 takes the continuation road without tracking effects in the type. {% include xref.html url="/programming/reifying-control-flow.html#algebraic-effects-and-handlers" text="Reifying control flow" %} follows the continuation road in depth.

## Open questions

- Check Zig's new `Io` interface (2025). If it is passed by hand like `Allocator`, it is the best current example for that cell.
- Is Kotlin's `suspend` really "on the arrow"? `suspend fun f(): User` returns `User` in source, but the compiled function takes a continuation and may return a marker.
- Check the state of Rust's effects initiative (keyword generics).
- Verify the tour table, row by row.
- Does Effect-TS's run-time cost belong in this post, or in a benchmark aside?
- What single example opens the post? `getUser` written once per cell of the 2×2 is a candidate.

## References

- Yoshua Wuyts, ["Why effects?"](https://blog.yoshuawuyts.com/why-effects), 2026
- without.boats, ["Coroutines and effects"](https://without.boats/blog/coroutines-and-effects/), 2024
- Noel Welsh, ["Direct-style effects explained"](https://www.inner-product.com/posts/direct-style-effects/), 2024
- Niko Matsakis, ["A simple effect system"](https://smallcultfollowing.com/babysteps/blog/2012/05/29/simple-effect-system/), 2012
- Bob Nystrom, ["What color is your function?"](https://journal.stuffwithstuff.com/2015/02/01/what-color-is-your-function/), 2015
- Harrison Goldstein, ["Delimited Continuations and Monads: Exploring Abstractions from First Principles"](https://harrisongoldste.in/papers/drafts/wpe-ii.pdf), WPE-II report, University of Pennsylvania, 2021
- Andrzej Filinski, "Representing Monads," POPL 1994
- Lukas Rytz, Martin Odersky and Philipp Haller, "Lightweight Polymorphic Effects," ECOOP 2012
- yceffort, ["Effect-TS deep dive"](https://yceffort.kr/en/2026/02/effect-ts-deep-dive), 2026
- Unison, ["Abilities for the monadically inclined"](https://www.unison-lang.org/docs/fundamentals/abilities/for-monadically-inclined/)
- [Effect documentation](https://effect.website/docs/)
- [Koka documentation](https://koka-lang.github.io/koka/doc/book.html)
