---
title:  "Design Tradeoffs"
category: programming
date: 2026-12-18
hidden: true
description: "A collection of standalone posts. Each one takes a single design tradeoff and follows it across many systems."
---

Some choices show up in every corner of computing. A database, a network, a compiler and a UI framework each face the same choice under a different name, and each field tends to work out its answer alone. This collection gathers those choices. Each post takes one tradeoff and follows it across as many systems as I could find.

The posts don't build on each other. Read them in any order, and skip the ones that don't interest you. Several of them are compendiums that grow as I find new examples.

## Oppositions, not answers

The model for this collection is Butler Lampson's [*Hints and Principles for Computer System Design*](https://arxiv.org/abs/2011.02455) (2020). It opens with a table of *oppositions*: simple ↔ rich, lazy ↔ eager, immutable ↔ mutable, and about twenty more. Lampson says what they are:

> These are not irreconcilable alternatives, but the endpoints of a range of possibilities.
> -- Butler Lampson

That is the stance here too. Neither end of a tradeoff is right. Each post names the two ends, shows where real systems sit between them, and asks what pushed each design one way or the other.

Lampson gives each opposition a few slogans and a page of discussion. These posts turn that around: one opposition, many examples. Some of them take an opposition straight from his table, and the list below says which. Others aren't in it.

## The posts

- **{% include xref.html url="/programming/unbeknownst-pervasiveness-of-immutability.html" text="The Unbeknownst Pervasiveness of Immutability" %}** — *immutable ↔ mutable*. You use immutability every day, often under another name: copy-on-write, persistent, append-only, content-addressed. The post finds it in nearly every layer of a modern system, from LSM trees and ZFS to git, Nix, Docker and React. Lampson lists it as *immutable ↔ append-only ↔ mutable*.
- **{% include xref.html url="/programming/powers-vs-properties-examples.html" text="Powers vs Properties" %}** — *power ↔ properties*. Ted Kaminski's observation: each power a language gains costs a property you could once prove about its programs. The post collects examples, from the normed division algebras to compilers' intermediate representations. It is closest to Lampson's *general ↔ specialized*, where "Don't hide power" pulls against "Keep it simple".
- **{% include xref.html url="/programming/anti-modularity.html" text="Anti-Modularity in Software Systems" %}** — *local ↔ global*. Few programmers argue against modularity. This post lists the places where designers give it up on purpose, from manual memory management and typeclasses to protocol design, and accept reasoning about the whole program in return. Lampson names "Design with independent modules" as one of his most important hints. This post is the other side of it.
- **{% include xref.html url="/programming/worse-is-better-examples.html" text="Worse is Better and Narrow Waists" %}** — *simple interface ↔ simple implementation*. Richard Gabriel's observation: the simpler, less complete system often wins. Unix, JavaScript, TCP/IP, OAuth and LSP each beat a cleaner rival. The post argues that a narrow waist is the same idea. Lampson lists it as *perfect ↔ adequate*, with the slogan "Worse is better".
- **{% include xref.html url="/programming/navigate-or-declare.html" text="Navigate or declare" %}** — *navigate ↔ declare*. Does the caller walk the system's structure, or say what it wants and let the system find the way? Bachman and Codd fought over this for databases. Networks, filesystems and memory managers had the same fight. The post splits that into two of Lampson's oppositions, *imperative ↔ declarative* ("Say what you want") and *indirect ↔ inline*, and puts real systems on a two-by-two grid.
- **{% include xref.html url="/programming/what-a-name-binds-to.html" text="What a name binds to" %}** — *location ↔ value ↔ meaning*. A name can point at a place, at a thing that changes, at one exact value, or at a meaning. Joe Armstrong asked for a web of each of the first three, and embeddings built the fourth. Each step lets a name survive more change and costs something new. Lampson lists the first three as *immutable ↔ append-only ↔ mutable*; the fourth crosses into his *precise ↔ approximate*.
- **{% include xref.html url="/programming/incremental-computation.html" text="Incremental computation" %}** — *recompute ↔ adjust*. When one input changes, redo only the work that depends on it. Make, spreadsheets, UI frameworks and materialized views all do this, and the post compares how. Lampson lists it under the same name.
- **{% include xref.html url="/programming/control-data-or-demand.html" text="Control, data or demand" %}** — *control ↔ data ↔ demand*. What makes a step run: a program counter or timer, the arrival of its inputs, or a need for its output? Two questions sit beside it: does the producer push or the consumer pull, and does a ready step wait for a shared clock? The answers come in natural pairs, which is why they blur. Bitcoin's mempool, clocked FPGA pipelines and out-of-order cores pull them apart. It is closest to Lampson's *lazy ↔ eager ↔ speculative*.
- **{% include xref.html url="/programming/filter-and-refine.html" text="Filter and refine" %}** — *cheap and approximate ↔ exact and costly*. Run a cheap test that throws out most candidates, then an exact check on the few that survive. Bloom filters, spatial indexes, grep, vector search and recommender cascades all do this. An index can only speed up a test that splits into one part per side, so the filter is the part that splits, and the exact check is the part that can't. It is closest to Lampson's *precise ↔ approximate*.
- **{% include xref.html url="/programming/history-or-state.html" text="History or state" %}** — *keep the history ↔ fold into state*. Keep the raw log and recompute on read, or compress it into a compact state—a materialized view, a Markov state, a sufficient statistic, or neural weights—and throw the history away. In databases folding buys speed and memory; in machine learning it buys generalization. Extends the RUM conjecture to compression, memorization and freshness.
