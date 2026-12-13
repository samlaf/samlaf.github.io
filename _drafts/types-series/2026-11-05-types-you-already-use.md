---
title:  "Types you already use"
series: types
category: programming
date:   2026-11-05
---

<!-- STUB. Outline and notes only; prose to come. -->

Working title.

**Thesis:** A type is a claim about a program that the compiler checks before it runs. The everyday kit is small: functions, products and sums. That kit already rules out whole classes of bugs. Its gaps explain much daily pain: C unions with no tag, TypeScript unions with no sum, and Go with no enums at all.

**Scope:** {% include xref.html url="/programming/the-lambda-cube-in-real-languages.html" text="The lambda cube in real languages" %} owns polymorphism and everything past STLC. {% include xref.html url="/programming/effect-systems.html" text="Effect systems" %} owns what a function does beyond returning. {% include xref.html url="/programming/beyond-types.html" text="Beyond types" %} owns what types can't prove.

- [1. What can types prove?](#1-what-can-types-prove)
- [2. The lambda calculus](#2-the-lambda-calculus)
  - [Simply typed lambda calculus](#simply-typed-lambda-calculus)
  - [STLC is too simple](#stlc-is-too-simple)
- [3. User-defined types: ADTs](#3-user-defined-types-adts)
  - [Sum vs union types](#sum-vs-union-types)
  - [Go's missing enums](#gos-missing-enums)
- [Open questions](#open-questions)
- [References](#references)

## 1. What can types prove?

- TODO: start with the question the series keeps asking. What can types prove about our programs?
- Preview the journey, from simple safety to full correctness.
- Basic types: give examples across languages. Candidates: C, Go.

## 2. The lambda calculus

- TODO: introduce the untyped lambda calculus.

### Simply typed lambda calculus

- Unlike the untyped lambda calculus, the simply typed lambda calculus (STLC) is not Turing complete. Every STLC program halts.
- The untyped lambda calculus has programs that never halt. No general procedure decides whether a program halts.

### STLC is too simple

STLC has only function types. Useful extensions:

- Products (A × B): pairs, tuples, records.
- Coproducts (A + B): sum types, tagged unions.
- Natural numbers, with primitive recursion. System T is STLC plus both.
- PCF adds full recursion, which makes it Turing complete.

## 3. User-defined types: ADTs

With products (structs) and coproducts (sums, or enums), users can define most of the types programmers use every day.

### Sum vs union types

A sum is a tagged union.

> Rust has sum types but not union types, while TypeScript has union types but not sum types.
> — [Hacker News](https://news.ycombinator.com/item?id=24328591)

> Enums in C carry tags, but no data. Unions in C carry data, but no tags. Rust ADTs carry both (or one, or neither).
> — [Hacker News](https://news.ycombinator.com/item?id=9527918)

### Go's missing enums

> strict enums are usually over-strict and eventually you back yourself into a corner in terms of being able to roll out new enum values.
> Yes, they are poison for the evolution of a public API.
> — [Hacker News](https://news.ycombinator.com/item?id=30205232)

- The proposal for sum types: [golang/go#19412](https://github.com/golang/go/issues/19412).
- Enums as a sigma type (a dependent sum): [golang/go#54685](https://github.com/golang/go/issues/54685).

## Open questions

- Does TypeScript's discriminated union count as a sum type? The first quote says no. Decide where to draw the line.
- Which basic-types examples open the post: C and Go, or a wider spread?

## References

- Luca Cardelli and Peter Wegner, ["On Understanding Types, Data Abstraction, and Polymorphism"](http://lucacardelli.name/papers/onunderstanding.a4.pdf), 1985
- [Counterexamples in Type Systems](https://counterexamples.org/intro.html)
