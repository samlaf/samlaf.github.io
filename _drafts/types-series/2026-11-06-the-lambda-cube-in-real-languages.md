---
title:  "The lambda cube in real languages"
series: types
category: programming
date:   2026-11-06
---

<!-- STUB. Outline and notes only; prose to come. -->

Working title.

**Thesis:** Three axes add power to a type system: terms that depend on types, types that depend on types, and types that depend on terms. Real languages sit at points inside that cube, and each point explains a feature fight. Haskell's inference stops at let-polymorphism. Rust needed GATs for full type operators. OCaml reaches through modules what others reach through higher kinds. Cardelli's classification maps what real languages mix.

**Scope:** {% include xref.html url="/programming/types-you-already-use.html" text="Types you already use" %} owns STLC and ADTs. {% include xref.html url="/programming/effect-systems.html" text="Effect systems" %} reuses polymorphism for effects. {% include xref.html url="/programming/beyond-types.html" text="Beyond types" %} picks up where dependent types meet proof assistants.

- [1. Three axes of power](#1-three-axes-of-power)
  - [Let polymorphism](#let-polymorphism)
  - [Associated types and GATs](#associated-types-and-gats)
  - [Dependent types](#dependent-types)
- [2. Cardelli's classification](#2-cardellis-classification)
  - [Polymorphism](#polymorphism)
- [3. Real-world languages](#3-real-world-languages)
  - [GADTs](#gadts)
  - [Subtype polymorphism vs inheritance](#subtype-polymorphism-vs-inheritance)
  - [Typeclasses](#typeclasses)
  - [OCaml modules](#ocaml-modules)
  - [Dispatch](#dispatch)
  - [TypeScript's oddities](#typescripts-oddities)
- [Open questions](#open-questions)
- [References](#references)

## 1. Three axes of power

![The lambda cube, annotated. From the simply typed lambda calculus at the origin, one axis adds polymorphism (System F), one adds type operators, and one adds dependent types (lambda-P). The far corner is the calculus of constructions. Notes place ML-style let polymorphism, Haskell near System F-omega, and GADTs on the dependent-types axis](/assets/types-series/lambda-cube-annotated.png)

- Up: terms that depend on types. This is **polymorphism**.
- Back: types that depend on types. These are (binding) **type operators**.
- Right: types that depend on terms. These are **dependent types**.

### Let polymorphism

- Hindley–Milner infers every type in the program globally, polymorphic functions included. So you never annotate a polymorphic function with a type parameter, as you must in Rust or Go.
- To keep inference decidable, HM (the base of ML and Haskell) can't use all of System F. It uses a subset, let-polymorphism, with one key limit: it generalizes only at `let` bindings, never at lambdas.
- See ["Let polymorphism"](https://genericlanguage.wordpress.com/2010/08/30/let%C2%A0polymorphism/).

### Associated types and GATs

Rust's basic associated types fit within λω_:

- They express relationships between types.
- They are type-level functions, from an implementing type to its associated type.
- They don't need full higher-order polymorphism.

Generic associated types (GATs) need full System Fω:

- They allow type constructors as associated types.
- They let associated types take parameters.
- They involve higher-kinded types.

```rust
// Associated type (λω_)
trait Container {
    type Item;
}

// GAT (full System Fω)
trait AdvancedContainer {
    type Container<T>;
}
```

### Dependent types

> In a programming language without dependent types (and if you don't know what they are then it's not too important), that number is relatively small and is a finite-state machine. The types express properties of FSMs, and so the properties we can prove are not the result of a Turing-complete program, but of a FSM, hence there is no contradiction with Rice's theorem.
>
> If you need further convincing that non-dependent type systems only encode FSM properties, if you are a Haskell developer you can do the following exercise to convince yourself: try to replace every function body (including library functions, of course) with one that is clearly an FSM by using recursion of constant depth or unbounded depth (depth 0 or 1 should suffice to obtain a type inhabitant in most cases). You'll find that you can always succeed in replacing a Haskell program with a FSM program that – while completely different from your original program and likely completely wrong – would type-check without requiring any change to any signatures.
> — Ron Pressler, ["Correctness and complexity"](https://pron.github.io/posts/correctness-and-complexity#types)

- Idea, not checked: a ladder of logics by expressive power, with languages at each rung. From weakest: SQL and relational algebra, CUE, Datalog, stratified Datalog, Prolog, then Agda, Coq and Idris with dependent types. Each rung adds power, and with it complexity and the risk of undecidability. See Open questions before using any of it.
- Datalog and monotonic logic, which ties to Hellerstein's CALM: ["Monotonic and non-monotonic reasoning"](https://arshovon.com/blog/monotonic-nonmonotonic-reasoning/).

## 2. Cardelli's classification

Real languages often sit somewhere inside the lambda cube. It is hard to see why without looking inside the abstractions at how they are built. Luca Cardelli and Peter Wegner's [On Understanding Types, Data Abstraction, and Polymorphism](http://lucacardelli.name/papers/onunderstanding.a4.pdf) does exactly that.

![Cardelli's classification of type systems, a lattice. At the bottom, first order: records, variants, procedures. Above it, higher order (monomorphism) and simple subtypes (single inheritance). Then simple universal (ML polymorphism) and subtypes (multiple inheritance). Then universal (parametric polymorphism), functional subtypes (inclusion polymorphism) and existential (abstract types). Then bounded universal, quantifiers (modules) and bounded existential. At the top, bounded quantifiers: flexible interfaces](/assets/types-series/cardelli-classification.png)

### Polymorphism

![Varieties of polymorphism. Universal polymorphism splits into parametric and inclusion. Ad-hoc polymorphism splits into overloading and coercion](/assets/types-series/cardelli-polymorphism.png)

## 3. Real-world languages

- TODO: this section covers languages with fairly advanced features. Should a "simple type systems in real languages" section come first?

### GADTs

- GADTs provide existential quantification, in Cardelli's terms. See ["GADT vs existentially quantified types"](https://stackoverflow.com/questions/25103835/gadt-vs-existentially-quantified-types-forall) and the [OCaml GADTs tutorial](https://ocaml.org/manual/5.3/gadts-tutorial.html).
- They are also a [special case of dependent types](https://discuss.ocaml.org/t/dependent-types-in-the-purest-form/10547).

### Subtype polymorphism vs inheritance

- See [Counterexamples: subtyping vs inheritance](https://counterexamples.org/subtyping-vs-inheritance.html).
- OOP languages have inheritance. Some typed languages have subtype polymorphism, and many don't.
- Haskell and Rust have no subtype polymorphism. TypeScript and Go do. See [this thread](https://news.ycombinator.com/item?id=21495981).
- Rust does have subtyping, but only for lifetimes.

### Typeclasses

- Rust traits are like Haskell typeclasses. Both give ad-hoc polymorphism.
- TODO: how do typeclasses relate to ADTs and the lambda cube?

### OCaml modules

OCaml modules are strange and powerful. See ["What's in a module?"](https://thunderseethe.dev/posts/whats-in-a-module/) for how they reach further than any other language's module system.

- **vs typeclasses.** The FAQ at the end of ["Modules matter most for the masses"](https://www.pathsensitive.com/2023/03/modules-matter-most-for-masses.html) compares OCaml modules with Haskell typeclasses.
- **vs higher-kinded types.** OCaml has no higher-kinded types. But module functors [work as heavyweight higher-kinded polymorphism](https://discuss.ocaml.org/t/higher-kinded-polymorphism/2192/2).
- **vs objects.** Oddly, OCaml modules are closer to objects than to higher-order parametric functions, because they can hold state as well as behavior:

> Parametric polymorphism with higher-order functions and parametric data types is often the more idiomatic way to design polymorphism in OCaml. Consequently, most programs tend to favour the data-side of the expression problem (with an enumeration of a finite number of possible data constructors, rather than an enumeration of a finite number of possible behaviors).
>
> To cover the behavior-side of the expression problem in order to have an open-ended number of implementations of a finite set of behavior, you can use, in order of complexity and expressiveness:
> - record of closures
> - record of closures inside a GADT (for people familiar with GADTs, otherwise same complexity as first-class module)
> - objects
> - first-class modules
> - functors
>
> — [OCaml Discuss](https://discuss.ocaml.org/t/polymorphism-in-ocaml/14940/3)

### Dispatch

- A type says nothing about how its methods are dispatched.
- **Statically:** if the type is known at compile time, it can be erased.
- **Dynamically:** if the type is unknown at compile time, the value is boxed with a method table.
- See ["Abstraction without overhead: traits in Rust"](https://blog.rust-lang.org/2015/05/11/traits.html).

### TypeScript's oddities

TypeScript's type system has constructs no other mainstream language has. Are they good design, or a side effect of compiling to untyped JavaScript?

| Language   | Union                | Intersection | Conditional |
| ---------- | -------------------- | ------------ | ----------- |
| TypeScript | yes                  | yes          | yes         |
| Rust       | yes                  | no           | no          |
| Go         | no                   | no           | no          |
| OCaml      | polymorphic variants | no           | no          |

## Open questions

- The logic ladder in §1 came from a chat answer and needs checking. Two claims look wrong. Relational algebra is as expressive as first-order logic (Codd's theorem), not "restricted propositional logic". CUE is not usually described as propositional logic. Keep the ladder only if a source supports it.
- The TypeScript table says Rust has unions, but the Part 1 quote says Rust has sums and no union types. Does "yes" mean Rust's `union` keyword (untagged, unsafe)?
- Go has interfaces, which give structural subtyping. Is that what "Go has subtype polymorphism" means?
- Where did the base lambda cube figure come from? The annotations are mine. Credit the original.
- Check that both Cardelli figures come from the same paper. The second figure's caption reads "Classification of typ systems".

## References

- Luca Cardelli and Peter Wegner, ["On Understanding Types, Data Abstraction, and Polymorphism"](http://lucacardelli.name/papers/onunderstanding.a4.pdf), 1985
- Ron Pressler, ["Correctness and complexity"](https://pron.github.io/posts/correctness-and-complexity)
- Erik Meijer, Maarten Fokkinga and Ross Paterson, ["Functional Programming with Bananas, Lenses, Envelopes and Barbed Wire"](https://maartenfokkinga.github.io/utwente/mmf91m.pdf), FPCA 1991
- John De Goes, ["Principled typeclasses"](https://degoes.net/articles/principled-typeclasses)
- [Counterexamples in Type Systems](https://counterexamples.org/intro.html)
