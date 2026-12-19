---
title:  "The edges of ACID"
category: programming
date: 2026-11-26
description: "Atomicity, isolation and durability are taught one letter at a time. Each pair of letters shares a rule: aborts must not leak, crashes must be repaired, and what was seen must survive."
---

> A companion to the {% include xref.html url="/programming/db-series-intro.html" text="series on databases" %}. It reads best after {% include xref.html url="/programming/isolation-and-consistency.html" text="Isolation and consistency" %} and {% include xref.html url="/programming/what-survives-a-crash.html" text="What survives a crash" %}.

- [Two meanings of atomic](#two-meanings-of-atomic)
- [Atomicity and isolation: aborts must not leak](#atomicity-and-isolation-aborts-must-not-leak)
- [Atomicity and durability: a crash is a mass abort](#atomicity-and-durability-a-crash-is-a-mass-abort)
- [Isolation and durability: what was seen survives, in order](#isolation-and-durability-what-was-seen-survives-in-order)
  - [What was seen must survive](#what-was-seen-must-survive)
  - [Recovery keeps a prefix of the serial order](#recovery-keeps-a-prefix-of-the-serial-order)
- [The triangle](#the-triangle)

ACID is taught one letter at a time. Atomicity gets the log. Isolation gets locks or versions. Durability gets `fsync`. Each letter has its own chapter and its own machinery.

But each pair of letters shares a rule, and those shared rules are where designs go wrong. Let a reader see a write that later aborts, and isolation has broken atomicity. Lose a commit that another transaction already read, and durability has broken isolation. This post draws ACID as a triangle, with one corner for each letter and one rule on each edge.

C is left out. It means the application's invariants hold, and that is more the application's job than the database's.[^c] [Härder and Reuter][harder-reuter] coined the acronym in 1983, in the same paper that named steal and force.

## Two meanings of atomic

Facebook's TAO is a graph store with eventual consistency. [Cheng et al.][ramp-tao] (2021) describe two steps in adding transactions to it. First, TAO added failure-atomic write transactions. They use two-phase commit across shards, with two-phase locking, so a write to many shards lands everywhere or nowhere. Second came RAMP-TAO, which gives reads *atomic visibility*: "the guarantee that reads observe either all or none of a transaction's operations."

Both steps are called atomicity, but they are different properties. Write transactions alone left an anomaly in place. Each shard replicates to TAO's caches on its own schedule, so a batch of reads could see one half of a committed write and miss the other. This is a *fractured read*. Cheng et al. measured it in production: 1 in every 1,500 read batches had one.

The first property is ACID's A. It is about the state the database keeps. The second is an isolation property. It is about what other transactions see. [Bailis et al.][ramp], who defined it as *Read Atomic* isolation, say so in a footnote: their "atomic" means "the ACID isolation effects of ACID atomicity."

Each property has two halves: one for a transaction that aborts, and one for a transaction that commits. Together they make a grid.

![A two-by-two grid. Rows: aborted, committed. Left column, what the database keeps: rolled back by the undo log or a 2PC abort; applied everywhere by the redo log or a 2PC commit. This is failure atomicity, ACID's A. Right column, what other transactions see: never seen, which is recoverability; seen whole or not at all, which rules out fractured reads. This is atomic visibility, Read Atomic.](/assets/the-edges-of-acid/two-atomicities.svg)

- **The left column is failure atomicity.** An aborted transaction is rolled back, by an undo log or by never writing in place. A committed transaction is applied in full, by a redo log, and across machines by 2PC. This column must hold even when the machine crashes, so it faces durability.
- **The right column is what readers see.** No one may see an aborted transaction. A committed one must be seen whole or not at all. This column faces isolation.

Read Atomic rules out both cells of the right column. Bailis et al. define it as no fractured reads, and no reads of "uncommitted, aborted, or intermediate data." Serializability rules them out too. So in a serializable database the right column never comes up as a separate concern. It shows up in systems like TAO, which offer weaker isolation and have to add it back.

So atomicity is not a property that stands alone. It is a corner, and two edges start from it.

## Atomicity and isolation: aborts must not leak

Take the top right cell first. T1 writes x. T2 reads x and commits. Then T1 aborts. T2 has committed a decision based on a value that never existed, and the database can't take T2's commit back. Atomicity promised that T1 would leave no trace, and T2 is a trace.

Schedule theory gives three answers, each stricter than the last ([Bernstein, Hadzilacos and Goodman][bhg], 1987):

| Property | Rule | What an abort costs other transactions |
| --- | --- | --- |
| Recoverable | T2 commits only after every transaction it read from has committed. | T2 may have to abort with T1. Aborts can cascade. |
| Cascadeless | T2 reads only committed data. | Nothing for readers. |
| Strict | No one reads or overwrites data that an uncommitted transaction wrote. | Nothing, and undo can simply restore the old value. |

Recoverable is the minimum. Without it, an abort leaks into a committed transaction, and nothing can repair that. Cascadeless stops an abort from spreading at all. Strict adds a rule for writes. When T1 aborts, recovery puts back the value x had before T1. If T2 had overwritten x in the meantime, that would erase T2's write. Strictness forbids the overwrite, so undoing by restoring old values is always safe. That last rule already reaches toward the disk: strictness is what makes before-image undo records correct.

[Adya][adya]'s definitions keep only part of this. They judge committed transactions only, so the rule they keep is G1a: a committed transaction must not read an aborted write. Recoverable and cascadeless are rules for the engine, which can't yet tell whether a writer will commit. {% include xref.html url="/programming/isolation-and-consistency.html#where-isolations-definitions-came-from" text="Isolation and consistency" %} explains why they stay off the isolation ladder.

The bottom right cell is the same rule for a transaction that commits. A reader must see all of T1's writes or none. A serializable engine gets this for free, because every reader falls wholly before T1 or wholly after it. A weaker engine has to work for it. RAMP's trick is to store, with each write, the list of keys its transaction wrote. A reader that sees one of T1's writes then knows which other versions it must fetch. Atomic visibility itself needs no coordination across transactions. {% include xref.html url="/programming/why-isolation-needs-consensus.html#linearizable-is-not-consensus" text="Why isolation needs consensus" %} explains why: Read Atomic covers blind writes and reads, with no read-modify-write.

The safe choice on this edge is to keep uncommitted data out of sight and give each transaction one consistent view. Strict two-phase locking holds write locks until commit, and its two-phase read locks stop a reader from crossing a commit mid-transaction. Snapshot MVCC reads from a single committed snapshot. Either way, no one sees an abort, and no one sees half a commit.

## Atomicity and durability: a crash is a mass abort

The left column of the grid must survive a crash. A crash is the worst abort there is. It kills every transaction in flight, all at once, at an arbitrary point. Recovery must then finish what committed and erase what didn't.

{% include xref.html url="/programming/what-survives-a-crash.html#steal-and-force" text="What survives a crash" %} covers the machinery. In short, two rules for the buffer pool decide what the log must hold:

- **Steal** lets an uncommitted page reach disk. A crash can then leave a loser's changes on disk, so undo records must be durable too.
- **No-force** lets a commit return before its pages reach disk. A crash can then lose a winner's changes, so recovery needs redo.

Across machines, the same job falls to two-phase commit. 2PC is atomic commit: every participant commits, or every participant aborts. It doesn't provide durability. It depends on it. A participant must log its "prepared" vote before it replies, because after that vote it can no longer abort on its own. The coordinator must log its decision before it tells anyone.

The safe choice on this edge is no-steal and force with out-of-place writes, as in shadow paging. Uncommitted data never overwrites anything on disk, so a crash leaves nothing to undo, and a commit flips one root pointer atomically instead of risking a half-flushed update. No-steal mirrors strictness on the first edge. Strictness keeps an uncommitted write away from other transactions. No-steal keeps it away from the disk. The two edges ask the same question of different audiences. Recoverability treats an abort as an event among transactions. Steal and force treat a crash as an event on disk.

## Isolation and durability: what was seen survives, in order

This edge is rarely taught, because a textbook engine never exposes it. If a commit becomes visible only after its log record is on disk, then everything a reader can see is already durable. The edge appears when a database shows a commit before it's safe. Databases do this all the time, for speed. The rule has two parts.

### What was seen must survive

T1 commits. T2 reads T1's write and tells a user. Then a crash loses T1. The world has seen something that, as far as the database knows, never happened. This is the top right cell of the grid again, caused by a crash instead of an abort: the crash turned T1's commit into an abort after T2 saw it.

Postgres lets you take this risk. With `synchronous_commit = off`, a commit returns before its WAL record reaches disk. [The docs][pg-async] bound the risk: a crash can lose the commits of the last three `wal_writer_delay` periods. Other sessions see the commit right away, before the flush.[^pg-visible] So a crash can erase a write that other clients have already read. The docs call it "data loss, not data corruption," and for the database that's true, since it restarts in a consistent state. But a client that read the lost commit may have acted on it.

Early lock release is the careful version. [DeWitt et al.][dewitt] (1984) noticed that a transaction can release its locks before its commit record is on disk. Others then stop waiting on the flush. But the rule above now applies, and [Johnson et al.][aether] (2010) spell it out. A transaction that read from a pre-committed one "must not be allowed to return results to the user until both their own and their predecessor's log records have reached the disk." A synchronous writer gets this for free from a single log, as long as it doesn't return results before committing: its commit record lands after T1's, so waiting for its own flush guarantees T1's is on disk too. A read-only transaction may write no commit record at all, so nothing orders it after T1, and it must wait for the flush on purpose.

Early lock release also needs the first edge's rule. If a pre-committed transaction aborts, every transaction that read from it must abort too. That is recoverability again. In practice it rarely matters. Once a transaction has written its commit record to the log buffer, only a crash can abort it, and then all its readers roll back with it.

Replicated databases have the same rule, with copies in place of the disk. A [Raft][raft] leader applies an entry, and so lets clients read it, only after a majority stores it. An entry that only the leader holds can vanish with the leader, so no one may see it before then.

### Recovery keeps a prefix of the serial order

Say T2 read T1's write. After a crash, the disk may hold T1 alone, or both, or neither. It must not hold T2 without T1, because T2's writes were computed from T1's. The authors of [Silo][silo] put this in one line: "Durability is a transitive property: a transaction is durable if all its modifications are recorded on durable storage and all transactions serialized before it are durable."

A single log gives this for free. Log order is commit order, which respects every read-from dependency, and the disk always holds a prefix of the log. The Postgres docs say the same about asynchronous commit: "Because the transactions are replayed in commit order, no inconsistency can be introduced."

Several logs have to work for it. Silo (Tu et al., 2013) writes its log in parallel, one logger thread per disk, so no single log orders everything. Instead it groups commits into short *epochs*, and its serial order respects epoch boundaries. Every transaction in an epoch comes after every transaction in the epochs before it. So a run of whole epochs is a prefix of the serial order. After a crash, Silo finds the last epoch that every logger finished, and it recovers up to that epoch and no further. It can't keep part of an epoch, because "the serial order within an epoch is not recoverable from the information we log." It also tells a client that its transaction committed only once the transaction's epoch is durable, which covers the first rule too. The price is latency: every commit waits for its epoch to end.

The safe choice on this edge is to make a commit visible only once it's durable: synchronous commit, with locks held through the flush. It's the textbook default, and the slowest.

## The triangle

![ACID as a triangle. Atomicity at the top, isolation at the lower left, durability at the lower right. Between atomicity and isolation: recoverability, aborts are never seen, and Read Atomic, commits are seen whole. Between atomicity and durability: steal and force, with undo, redo and 2PC. Between isolation and durability: durable order, what was seen survives, in order.](/assets/the-edges-of-acid/triangle.svg)

Each edge has a rule, and a safe choice that keeps the rule without any extra work.

| Edge | Rule | It breaks when | The safe choice | Fast designs relax it, then pay |
| --- | --- | --- | --- | --- |
| Atomicity and isolation | An abort is never seen, and a commit is seen whole | a reader sees an aborted write, or half a commit | strict two-phase locking, or snapshot MVCC | TAO's fractured reads, fixed by RAMP-TAO's key lists |
| Atomicity and durability | Recovery finishes every commit and erases every abort | a loser's change stays on disk, or a winner's is lost | no-steal and force with out-of-place writes (shadow paging) | almost every engine writes in place, steals, and doesn't force, so it logs undo and redo |
| Isolation and durability | What was seen survives, in serial order | a commit someone read is lost, or a later commit outlives an earlier one | a commit becomes visible only once it's durable | early lock release makes readers wait; Silo's parallel logs need epochs |

All three edges are about the same kind of event: an abort, a half-finished commit, or a crash that acts like one. The rule on each edge says whom that event must not reach. On the first edge, it must not reach other transactions. On the second, it must not reach the disk. On the third, it must not reach anyone who already saw the commit a crash undid.

The safe choices are safe and slow, and fast engines give up all three. They then pay on the edges. An engine that steals needs durable undo. An engine that releases locks early makes dependent readers wait. An engine that logs in parallel needs epochs. When a design relaxes one letter, look along both of that letter's edges for the rule it now has to keep by hand.

## References <!-- omit in toc -->

1. [Principles of Transaction-Oriented Database Recovery][harder-reuter] — Härder and Reuter, ACM Computing Surveys 1983; ACID, steal and force
2. [Concurrency Control and Recovery in Database Systems][bhg] — Bernstein, Hadzilacos and Goodman, 1987; recoverable, cascadeless and strict schedules
3. [Weak Consistency: A Generalized Theory and Optimistic Implementations for Distributed Transactions][adya] — Adya, MIT PhD thesis 1999; G1a
4. [Scalable Atomic Visibility with RAMP Transactions][ramp] — Bailis et al., SIGMOD 2014; Read Atomic isolation
5. [RAMP-TAO: Layering Atomic Transactions on Facebook's Online TAO Data Store][ramp-tao] — Cheng et al., VLDB 2021; fractured reads in production
6. [Implementation Techniques for Main Memory Database Systems][dewitt] — DeWitt et al., SIGMOD 1984; early lock release
7. [Aether: A Scalable Approach to Logging][aether] — Johnson et al., VLDB 2010; the conditions for early lock release, and flush pipelining
8. [Speedy Transactions in Multicore In-Memory Databases][silo] — Tu et al., SOSP 2013; epochs as the unit of durability
9. [Asynchronous Commit][pg-async] — PostgreSQL documentation
10. [In Search of an Understandable Consensus Algorithm][raft] — Ongaro and Ousterhout, USENIX ATC 2014; Raft

[harder-reuter]: https://dl.acm.org/doi/10.1145/289.291 "Principles of Transaction-Oriented Database Recovery"
[bhg]: https://www.microsoft.com/en-us/research/people/philbe/book/ "Concurrency Control and Recovery in Database Systems"
[adya]: https://pmg.csail.mit.edu/papers/adya-phd.pdf "Weak Consistency: A Generalized Theory and Optimistic Implementations for Distributed Transactions"
[ramp]: https://dl.acm.org/doi/10.1145/2588555.2588562 "Scalable Atomic Visibility with RAMP Transactions"
[ramp-tao]: https://www.vldb.org/pvldb/vol14/p3014-cheng.pdf "RAMP-TAO: Layering Atomic Transactions on Facebook's Online TAO Data Store"
[dewitt]: https://doi.org/10.1145/602259.602261 "Implementation Techniques for Main Memory Database Systems"
[aether]: https://infoscience.epfl.ch/record/149436 "Aether: A Scalable Approach to Logging"
[silo]: https://people.csail.mit.edu/stephentu/papers/silo.pdf "Speedy Transactions in Multicore In-Memory Databases"
[pg-async]: https://www.postgresql.org/docs/current/wal-async-commit.html "PostgreSQL: Asynchronous Commit"
[pg-csn]: https://www.postgresql.org/message-id/5388CFAC.8020700%40vmware.com "Re: Proposal for CSN based snapshots"
[raft]: https://raft.github.io/raft.pdf "In Search of an Understandable Consensus Algorithm"

## Footnotes <!-- omit in toc -->

[^c]: "Consistent" has several meanings in this field. {% include xref.html url="/programming/isolation-and-consistency.html" text="Isolation and consistency" %} sorts them out.

[^pg-visible]: The docs don't say this outright. Heikki Linnakangas, a Postgres committer, states it on the [hackers list][pg-csn] (2014): "When a transaction is committed asynchronously, it becomes visible to other backends before the commit WAL record is flushed."
