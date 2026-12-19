---
title:  "Derived data"
series: db
category: programming
date:   2026-11-23
---

- [Redo only what changed](#redo-only-what-changed)
- [Changes you can add up](#changes-you-can-add-up)
- [Full state or partial state](#full-state-or-partial-state)
- [The work moves to the write path](#the-work-moves-to-the-write-path)
- [Glitches](#glitches)
- [Knowing the inputs are complete](#knowing-the-inputs-are-complete)
- [The systems side by side](#the-systems-side-by-side)
- [References](#references)

## Redo only what changed

{% include xref.html url="/programming/db-caches.html" text="Database caches" %} ended on a mapping problem. A write changes rows, but a cache holds keys, and a key may be built from many rows. Something has to know which keys a row feeds. In the [Hacker News discussion][hn-meta-cache] of Meta's cache-invalidation post, commenters called this the hard part. Lu Pan, the post's author, replied that the problem is really "materialization/denormalization", and is "not even unique to cache": it shows up "even if it's a table on the same database".

Keeping a derived result current by redoing only the work a change affects is incremental computation. Make does it for files, a spreadsheet for cells, a UI framework for the screen. {% include xref.html url="/programming/incremental-computation.html" text="Incremental computation" %} covers the general problem: push or pull, static or dynamic dependency graphs, and glitches. This post is about what changes when the inputs are database tables:

1. Changes can be added and subtracted, so a view computes its output change directly.
2. A view can keep its whole result, or only the keys that were read.
3. The work moves from reads to writes.
4. A reader must see every view as of one moment.
5. A view must know when its inputs are complete.

## Changes you can add up

General incremental systems detect change by comparing whole values. Jane Street's [Incremental][js-incremental], by default, treats a node as changed "if its new value is not `phys_equal` to the previous value", and lets you set a custom cutoff. To skip work, the system recomputes a value and compares it with the old one.

View maintenance does better, because a database change has algebra. [DBSP][dbsp] (Budiu et al., VLDB 2023) makes this precise. Tables are Z-sets: each row carries an integer weight, positive for an insert and negative for a delete. Z-sets form a group, so changes can be added and subtracted. A stream of changes then has two operators:

- **Integrate (I)** sums a stream of changes into a stream of full tables.
- **Differentiate (D)** turns a stream of full tables back into a stream of changes.

The incremental version of a streaming query Q is Q<sup>Δ</sup> = D ∘ Q ∘ I: integrate the changes, run the query, and differentiate the result. Two theorems make this cheap:

- **Linear operators are their own incremental versions** (Q<sup>Δ</sup> = Q). Filter, projection, and union fall here. A change to the input maps straight to a change to the output.
- **Joins are bilinear,** and their change has three terms: Δ(a ⋈ b) = Δa ⋈ Δb + a ⋈ Δb + Δa ⋈ b, where a and b are the tables before the change.

`distinct` is the notable exception, and it needs its own rule. A SQL view's dataflow graph is fixed when you create the view, but recursion needs more. DBSP uses nested streams, where each value of the outer stream is itself a stream over loop iterations. Differential Dataflow uses nested timestamps for the same purpose, and that is how Materialize can maintain [`WITH MUTUALLY RECURSIVE`][materialize-recursive] queries.

This is why database view maintenance can be far cheaper than general memoization. For one input change, it never recomputes and compares the output. It computes the output change directly. [Cai et al.'s change structures][ilc] (PLDI 2014) carry the same idea to higher-order languages. [Alvarez-Picallo et al.][fixing-ic] (ESOP 2019) ask less of a change: a monoid instead of a group, so a change need not be undoable. They also give the derivative of a recursive definition, which recovers semi-naive evaluation for Datalog. DBSP recovers it too, through its nested streams. The DBSP paper names the trade-off: a group keeps the math and the algorithm simple, but you must find one, as Z-sets are for sets. In both theories, recomputing and comparing also counts as a derivative. It is just the one that saves no work. {% include xref.html url="/programming/the-derivative-of-a-program.html" text="The derivative of a program" %} follows this idea into automatic differentiation. DBSP's authors went on to build [Feldera][feldera].

## Full state or partial state

The two database engines also differ in how much of each result they keep.

- **Materialize keeps full state.** An index on a view holds the result for every key in memory, shared by every query in the cluster that uses it.
- **Noria keeps partial state.** A view keyed by `user_id` holds only the keys that have been read. A miss sends an upquery up the graph to compute that key. From then on, pushed changes keep it current, and it can be evicted later. Memory scales with the working set, not the whole result.

Partial state brings back the problems of a cache. Upqueries and pushed updates can race, and the Noria paper notes that "ordinary updates and upqueries can race," so correctness "requires careful attention to invariants." That race is the {% include xref.html url="/programming/db-caches.html#the-fill-race" text="fill race" %} inside a dataflow engine.

## The work moves to the write path

Incremental maintenance doesn't remove work. It moves work from reads to writes. A view over a join must, on every write, find each result the write affects: a join on the write path. In the [HN thread][hn-meta-cache], Pan pointed out that this fanout depends on the data, not the schema, so nothing bounds it. On an update-heavy workload, "you will spend more power on processing invalidation than serving user queries." Meta's TAO takes the other side of the trade, and {% include xref.html url="/programming/db-caches.html#which-keys-a-write-touches" text="joins on the read path" %} instead.

The same thread named two conditions for any engine that maintains derived results:

- **It must know the query.** A commenter put the appeal of Materialize and Readyset this way: "the invalidation pipeline is automatically derived from the query structure." Pan had made the same point earlier in the thread: if "anyone can cache anything without the invalidation pipeline knowing", the problem can't be solved.
- **It must compute against a snapshot.** An asynchronous pipeline that reads the database while it changes computes against "a moving data source". Each update must be computed as of the write's commit. Pan's example was Spanner's commit timestamps. Differential Dataflow's timestamps do the same job, and they are also what makes its reads [glitch-free](#glitches).

## Glitches

A view can show a state that no committed transaction ever produced. Take a view that sums every account's balance. A transfer moves $10 from one account to another in one transaction, so the sum never changes. But the transaction reaches the view as two row changes, a debit and a credit. If the view applies the debit, then answers a read, then applies the credit, the reader sees the total $10 short. That transient value is a glitch. General incremental systems avoid glitches by ordering the work inside one process ({% include xref.html url="/programming/incremental-computation.html#glitches" text="Incremental computation" %}). A database engine spreads the work across operators and machines, so it needs a way to know when a moment is complete.

- **Timestamps and frontiers.** Differential Dataflow labels every update with a logical time, and tracks the frontier: the times for which no more input can arrive. Both halves of the transfer carry the commit's time. A reader can wait for the frontier to pass time *t*, and then see every view as of *t*. [Materialize][materialize-isolation] builds strict serializability on this. At database scale, that is glitch freedom.
- **No guarantee.** Noria chose the other way. Its paper says an update "may appear in different views at different times," and calls eventual consistency "attractive for performance and scalability". Readyset inherits that choice.

## Knowing the inputs are complete

<!-- OUTLINE. Notes only; prose to come after reading the Dataflow paper itself. -->

- A frontier is a seal: a promise that no more input will arrive for some times. {% include xref.html url="/programming/why-isolation-needs-consensus.html#when-the-application-needs-less" text="Why isolation needs consensus" %} explains sealing as the way a non-monotonic question gets answered without coordinating on every operation.
- Streaming has the same problem with a different clock. The [Dataflow model][dataflow] (Akidau et al., VLDB 2015) separates *event time*, when something happened, from *processing time*, when the system sees it. Data arrives out of order and late.
- A window's count is a non-monotonic question: it is final only once the window is complete. A *watermark* seals event time: no more events before *t*.
- Two ways out, the ones CALM predicts. Wait for a perfect watermark, a true seal, and pay in latency. Or emit on a heuristic watermark, a guess, and correct later: a trigger fires again on late data, and accumulating-and-retracting mode takes back the earlier output.
- Compare with frontiers: a frontier is exact because the system assigns the timestamps itself. A watermark has to guess, because event times come from outside.
- Out of scope: windowing mechanics, engine comparisons (Flink, Kafka Streams), exactly-once delivery.

## The systems side by side

| System | Push or pull | Graph | How it avoids glitches | How it detects a change |
| --- | --- | --- | --- | --- |
| Noria, Readyset | Push writes, pull misses | Static per query | Doesn't: eventual consistency | Row deltas |
| Materialize | Push | Static, with loops for recursion | Timestamps and frontiers | Weighted deltas |
| DBSP, Feldera | Push | Static, nested streams for recursion | One step per input change | Z-set deltas |

{% include xref.html url="/programming/incremental-computation.html#the-systems-side-by-side" text="Incremental computation" %} has the same table for Make, Shake, Adapton, Incremental, and Signals. Noria's mix, which pushes writes and pulls misses, is a pattern {% include xref.html url="/programming/control-data-or-demand.html#two-hybrid-patterns" text="Control, data or demand" %} finds across many fields.

## References

1. [Hacker News discussion of "Cache made consistent"][hn-meta-cache] — 2022; materialization as the hard part, joins on the write path, and computing against a snapshot
2. [Incremental][js-incremental] — Jane Street; cutoffs, `phys_equal` by default
3. [DBSP: Automatic Incremental View Maintenance for Rich Query Languages][dbsp] — Budiu, Chajed, McSherry, Ryzhyk, Tannen, VLDB 2023; Z-sets, integration, differentiation
4. [A Theory of Changes for Higher-Order Languages][ilc] — Cai, Giarrusso, Rendel, Ostermann, PLDI 2014; change structures
5. [Fixing Incremental Computation: Derivatives of Fixpoints, and the Recursive Semantics of Datalog][fixing-ic] — Alvarez-Picallo, Eyers-Taylor, Peyton Jones, Ong, ESOP 2019; change actions and the derivative of a fixpoint
6. [Noria: dynamic, partially-stateful data-flow for high-performance web applications][noria] — Gjengset et al., OSDI 2018; partial state, upqueries, eventual consistency
7. [Isolation levels][materialize-isolation] and [Recursive CTEs][materialize-recursive] — Materialize docs
8. [Feldera][feldera] — an incremental query engine from the creators of DBSP
9. [The Dataflow Model][dataflow] — Akidau et al., VLDB 2015; event time, windows, watermarks, triggers, and retractions

[hn-meta-cache]: https://news.ycombinator.com/item?id=31671252 "Hacker News: Cache made consistent"
[js-incremental]: https://github.com/janestreet/incremental "Incremental"
[dbsp]: https://www.vldb.org/pvldb/vol16/p1601-budiu.pdf "DBSP: Automatic Incremental View Maintenance for Rich Query Languages"
[ilc]: https://dl.acm.org/doi/10.1145/2594291.2594304 "A Theory of Changes for Higher-Order Languages"
[fixing-ic]: https://arxiv.org/abs/1811.06069 "Fixing Incremental Computation: Derivatives of Fixpoints, and the Recursive Semantics of Datalog"
[noria]: https://www.usenix.org/conference/osdi18/presentation/gjengset "Noria: dynamic, partially-stateful data-flow for high-performance web applications"
[materialize-isolation]: https://materialize.com/docs/get-started/isolation-level/ "Materialize: Isolation levels"
[materialize-recursive]: https://materialize.com/docs/sql/select/recursive-ctes/ "Materialize: Recursive CTEs"
[feldera]: https://www.feldera.com/ "Feldera"
[dataflow]: https://www.vldb.org/pvldb/vol8/p1792-Akidau.pdf "The Dataflow Model: A Practical Approach to Balancing Correctness, Latency, and Cost in Massive-Scale, Unbounded, Out-of-Order Data Processing"
