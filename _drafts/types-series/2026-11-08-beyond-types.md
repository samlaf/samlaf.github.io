---
title:  "Beyond types"
series: types
category: programming
date:   2026-11-08
---

<!-- STUB. Outline and notes only; prose to come. -->

Working title.

**Thesis:** Types aren't always enough, and stronger tools trade automation for strength. A static analyzer runs on a million lines without help but proves little. A proof assistant can prove anything provable but needs you to write the proof. Model checkers and deductive provers sit between. Each family lines up with a kind of type: simple types with static analysis, refinement types with deductive provers, dependent types with proof assistants.

**Scope:** {% include xref.html url="/programming/the-lambda-cube-in-real-languages.html#dependent-types" text="The lambda cube in real languages" %} owns dependent types as a language feature. This post owns tools that check programs from outside the language.

- [1. The tradeoff](#1-the-tradeoff)
- [2. Static analyzers](#2-static-analyzers)
- [3. Model checkers](#3-model-checkers)
- [4. Deductive program provers](#4-deductive-program-provers)
  - [TLA+ vs Hoare logic](#tla-vs-hoare-logic)
- [5. Proof assistants](#5-proof-assistants)
- [6. How the four families relate to types](#6-how-the-four-families-relate-to-types)
- [7. Functional correctness](#7-functional-correctness)
- [Open questions](#open-questions)
- [References](#references)

## 1. The tradeoff

![Verification tools on a curve. Static analyzers are automatic, scale to a million lines, and give basic safety. Model checkers and deductive program provers follow down the curve. Proof assistants are interactive, scale to about a hundred lines, and give full correctness](/assets/types-series/verification-tools-tradeoff.png)

- The most powerful tools turn out to be close relatives of type theory.

## 2. Static analyzers

- Examples: ESLint, Pylint, Coverity, Clang Static Analyzer.
- What they do: pattern matching, data-flow analysis, abstract interpretation.
- No semantics: they don't prove correctness. They find suspicious patterns.

## 3. Model checkers

- Examples: SPIN, NuSMV, TLA+'s TLC, CBMC.
- What they do: explore the state space, all of it or up to a bound.
- What they check: temporal properties, reachability, deadlocks.
- Not proof-based: they enumerate states.
- Ron Pressler, ["TLA+ in practice and theory"](https://pron.github.io/posts/tlaplus_part1).

## 4. Deductive program provers

- Examples: Dafny, F\*, Why3, SPARK Ada, Solidity's SMTChecker.
- What they do: generate verification conditions and hand them to an SMT solver.
- Design by contract: requires, ensures and invariants become verification conditions, which Z3 discharges.
- Mostly automatic: the SMT solver does the heavy lifting.
- Based on Hoare logic?
- AdaCore, ["Proof of functional correctness"](https://learn.adacore.com/courses/intro-to-spark/chapters/05_Proof_Of_Functional_Correctness.html).

### TLA+ vs Hoare logic

- TLA+ uses the Temporal Logic of Actions. It focuses on how a system behaves over time: properties of sequences of states. It suits concurrent and distributed systems.
- Hoare logic states pre- and postconditions of single operations. It suits sequential programs and focuses on program correctness.
- **State vs time.** Hoare logic describes state changes. TLA+ describes sequences of states over time.
- **Focus.** Hoare logic verifies programs. TLA+ specifies systems.

## 5. Proof assistants

- Examples: Coq (now Rocq), Agda, Lean, Isabelle/HOL.
- What they do: interactive theorem proving. You write the tactics and proofs by hand.
- Most expressive: they can prove anything provable.
- Rough order by type system complexity, from less to more:
  - Isabelle/HOL: simple types, polymorphism and typeclasses, about Haskell's level.
  - Coq: dependent types, through the Calculus of Inductive Constructions (CIC).
  - Agda: dependent types, with more features than Coq?
- Idris and Lean also belong here. See ["Agda vs. Coq vs. Idris"](https://whatisrt.github.io/dependent-types/2020/02/18/agda-vs-coq-vs-idris.html).
- Altenkirch, McBride and McKinna, ["Why Dependent Types Matter"](https://people.cs.nott.ac.uk/psztxa/publ/ydtm.pdf).

## 6. How the four families relate to types

```
Simple types        Refinement types       Dependent types
     ↓                     ↓                      ↓
Static analyzer     Deductive prover       Proof assistant
```

- Where do model checkers fit in this picture?

## 7. Functional correctness

- TODO: where does this section belong? Keep it as the closing section?
- Even Haskell's type system seems too weak to prove functional correctness:

> That's not to say that type systems cannot be hugely valuable, and sometimes even necessary. For Rust, the type system is what ensures undefined-behavior-safety. In other languages it has many other advantages as well. Some type systems are even intended for correctness. But Rust's type system, and certainly Haskell's are not. Both are interesting though expressively "weak" type systems, of the kind that has not been found to be correlated with higher correctness. So focusing on that as the point of comparison completely misses the mark.
> — [Hacker News](https://news.ycombinator.com/item?id=21492880)

## Open questions

- Is TLA+ a simpler logic than Hoare logic? My first guess was yes, but that seems wrong. They answer different questions, and TLA can state a Hoare triple as a property of a behavior. Settle this before writing §4.
- Is Agda's type system really more complex than Coq's? Where does Lean go?
- Where does the tradeoff figure in §1 come from? Credit it.
- Are deductive provers "based on Hoare logic", or on weakest preconditions, which come from it?

## References

- Vijay D'Silva, Daniel Kroening and Georg Weissenbacher, ["A Survey of Automated Techniques for Formal Software Verification"](https://www.kroening.com/papers/tcad-sw-2008.pdf), IEEE TCAD 2008
- Ron Pressler, ["TLA+ in practice and theory"](https://pron.github.io/posts/tlaplus_part1)
- Thorsten Altenkirch, Conor McBride and James McKinna, ["Why Dependent Types Matter"](https://people.cs.nott.ac.uk/psztxa/publ/ydtm.pdf), 2005
