---
title:  "Isolation and consistency"
series: "Agreement, Part 2"
series_url: "/programming/agreement-series-intro.html"
category: programming
date:   2026-11-16
---

> This is Part 2 of a four-part [series on agreement](/programming/agreement-series-intro.html).
>
> 1. **[Progress conditions](/programming/progress-conditions.html)** — *liveness*: how much an operation depends on the scheduler, why a crash is a thread that never runs again, and why Paxos is only obstruction-free.
> 2. **Isolation and consistency** — *safety*: two separate axes, the anomalies each one rules out, one grid for both, and how isolation came to be defined by what clients see.
> 3. **[Why isolation needs consensus](/programming/why-isolation-needs-consensus.html)** — *the price of safety*: how much liveness each rung gives up, why preventing a lost update forces consensus, and how state machine replication follows.
> 4. **[Agreeing while machines fail](/programming/agreeing-while-machines-fail.html)** — *both*: Miller's spectrum as a two-by-two grid, quorum rules that keep each cell safe, and leaders, timeouts, and hybrids that keep it live.

Ask what a database guarantees, and you usually get one word: serializable, snapshot isolation, linearizable. Each of those words answers only one of two questions. [Abadi][abadi-iso-cons] pulls the two apart. *Isolation* says how concurrent transactions may interleave. *Consistency* says what an operation must see of the operations that finished before it began.[^consistent] Every system answers both questions, whether its documentation says so or not.

This post is about safety: which results an operation may return. It defines both axes from the client's side, by what a client can observe, not by how an engine works. It builds each axis as a ladder, puts the two ladders at right angles, and shows that every named level is one cell of the resulting grid. It ends with how isolation got its definitions, from lock schedules to Adya's dependency graphs to Crooks et al.'s read states. [Why isolation needs consensus](/programming/why-isolation-needs-consensus.html) then asks what each cell costs.

[^consistent]: "Consistent" has at least four meanings in this field. The C in ACID means the application's invariants hold, which is the application's job more than the database's. A *consistency model*, the subject here, says which orders of operations a client may observe. CAP's C is one such model: linearizability. And a *consistent snapshot*, or consistent cut, holds one state per process and includes the cause of every event it includes ([Chandy and Lamport][chandy-lamport], 1985). A serializable read-only transaction reads a consistent cut of the database.

- [Two separate axes](#two-separate-axes)
  - [The anomalies each axis rules out](#the-anomalies-each-axis-rules-out)
- [The consistency ladder](#the-consistency-ladder)
- [The isolation ladder](#the-isolation-ladder)
- [One grid instead of the Jepsen chart](#one-grid-instead-of-the-jepsen-chart)
  - [Session guarantees](#session-guarantees)
- [Named levels are pairs](#named-levels-are-pairs)
- [Where isolation's definitions came from](#where-isolations-definitions-came-from)
  - [Three families of definitions](#three-families-of-definitions)
  - [Commit tests](#commit-tests)
- [The client's side and the server's side](#the-clients-side-and-the-servers-side)

## Two separate axes

In Abadi's words, isolation levels "only specify what happens for concurrent transactions." Two transactions that don't overlap in time are trivially isolated, because nothing interleaves. So isolation alone can't make a later transaction see an earlier one. Abadi calls the result *time travel*. T1 changes X from 4 to 5 and commits. Later, T3 starts and reads X = 4. The history is serializable: put T3 first. It is still wrong by any everyday standard. Jepsen's page on [serializability][jepsen-serializable] takes this to the extreme:

> However, it does not impose any real-time, or even per-process constraints. […] For instance, a serializable database can always return the empty state for any reads, by appearing to execute those reads at time 0.

The gap runs the other way too. Consistency covers single operations, so it can't make a read and the write that depends on it atomic. Abadi's example is a *lost update*. Two transactions each read X, add one, and write X back. Every read and every write is linearizable, and X still ends up only one higher.

So isolation constrains what overlaps, and consistency constrains what comes after. Neither one implies the other.

### The anomalies each axis rules out

Each axis has its own anomalies, the things a client can see go wrong:

| Axis | Anomaly | What a client sees |
| --- | --- | --- |
| Isolation | dirty read | a write that is not yet committed, and may never be |
| | lost update | two transactions read an item and write it back; one write overwrites the other without seeing it |
| | read skew | part of another transaction's writes: x from before it, y from after it |
| | write skew | two transactions each check a rule, write different items, and together break the rule |
| Consistency | stale read | a read misses a write that finished before the read began |
| | non-monotonic read | a client sees a value, then an older one |
| | causal reverse | two writes that happened in one real-time order appear in the opposite order |
| | time travel | a transaction is placed before one that finished before it started |

Write skew is the subtle one. The classic example is two doctors on call, where at least one must stay on call. Transactions T1 and T2 each read both rows, see two doctors on call, and each takes their own doctor off. T1 read the row T2 writes, and T2 read the row T1 writes. If no one notices those reads, both commit, and nobody is on call. Snapshot isolation ([Berenson et al. 1995][berenson-critique]) allows this. Each transaction reads a snapshot as of its start, and a commit aborts only if a concurrent transaction wrote one of the same keys. The doctors write different rows, so both commit.

## The consistency ladder

Consistency is a ladder, and each rung adds one rule. Distributed systems named the rungs for one operation on one object. Databases name them for transactions too, but a database's name usually bundles a rung with an isolation level. [Named levels are pairs](#named-levels-are-pairs) untangles those names.

**Any prefix.** The bottom rung asks only that a read see the writes in order, from the first one up to some point. For one object, [Terry][terry-baseball] calls this *consistent prefix*. The result may be stale, but it is never scrambled. Serializability alone sits on this rung, which is why Jepsen's empty state is allowed: the empty prefix is a prefix. Eventual consistency promises even less. It promises only that replicas converge once writes stop, and it says nothing about what a read sees before then.

**Your own order.** The next rung adds each client's own order. Jepsen on [sequential consistency][jepsen-sequential]:

> A process in a sequentially consistent system may be far ahead of, or behind, other processes. For instance, they may read arbitrarily stale state. However, once a process A has observed some operation from process B, it can never observe a state prior to B.

What you lose is real-time order across processes. Say A writes x = 1, gets an answer, then phones B. B reads its own cache and still sees x = 0. Sequential consistency allows that. Linearizability doesn't.

**Real time.** The top rung adds real-time order: once an operation finishes, every operation that starts later sees it.

![image](/assets/agreement-series/linearizable-shared-mem.png)
From [Russ Cox, Hardware Memory Models][swtch-hwmm].

Hardware papers use this picture to introduce sequential consistency. But one shared memory with atomic operations gives more than sequential consistency asks for. Each operation takes effect in real-time order, so the picture is linearizable. Sequential consistency is the spec, and this picture is one way to meet it that happens to be stronger. Inside one machine, the difference shows only if threads also talk through a side channel. Caches and store buffers are what let hardware give less.

Linearizability is the one-operation case of the strongest transactional level. [Bailis][bailis-lin-ser] quotes Herlihy and Wing:

> Linearizability can be viewed as a special case of strict serializability where transactions are restricted to consist of a single operation applied to a single object.

Each rung costs a read more time. Attiya and Welch's bounds for each rung are in [Making reads go brrrr](/programming/making-reads-go-brr.html), along with the ways real systems pay them.

## The isolation ladder

Isolation is a ladder too, and each rung rules out more of the anomalies above. Read uncommitted rules out only dirty writes, where two transactions overwrite each other's uncommitted data. Read committed adds dirty reads. Snapshot isolation adds lost updates and read skew. Serializable adds write skew, and phantoms, which come up [below](#three-families-of-definitions).

The easiest way to see the rungs is the one [Crooks, Pu, Alvisi, and Clement][crooks-seeing] (PODC 2017) use. Picture one total order of commits. Each commit moves the store from one state to the next. Every read comes from some state on that timeline, its *read point*. The levels differ only in how many read points a transaction may have, and where they may sit relative to its commit:

![Four isolation levels as points on one timeline of commits S0 to S5. Each transaction commits between S3 and S4. Serializable reads at S3, just before its commit. Snapshot isolation reads at S1, with no conflicting commit between S1 and its commit. Read committed reads at S0, S2 and S3. Read uncommitted reads values between states, from writes that may never commit.](/assets/agreement-series/read-points.svg)

| Level | Points | Where reads may come from |
| --- | --- | --- |
| Serializable | 1 | the state just before the commit, called the *parent state* |
| Snapshot isolation | 2 | one earlier state, as long as no transaction that writes the same objects commits between it and the commit |
| Read committed | n + 1 | any committed state before the commit, possibly a different one for each read |
| Read uncommitted | unconstrained | anywhere, including writes that never commit |

Serializable is snapshot isolation with its two points merged. Each transaction then seems to happen at one instant.

Snapshot isolation needs an extra rule, *first-committer-wins*. Without it, two transactions could read the same state, write the same key, and both commit, and one write would be lost. Write skew lives in the gap between the two points. Both doctors read the same state, and both commit later, so neither sees the other's write. They write different rows, so the rule never fires. Snapshot isolation does have a total order: the order of commits. What it lacks is an order in which each transaction happens at a single point.

Nothing ties the read point to a clock. Crooks et al. show that ANSI snapshot isolation and generalized snapshot isolation, which lets the read point lag behind, are the same level. Pinning the read point to the transaction's start is a consistency rule, not an isolation rule. It makes the level *strong snapshot isolation*, one rung up the other ladder.

Read committed lets each read pick its own state. The figure draws them in order, but Crooks et al.'s test doesn't require that: a later read may come from an earlier state than the read before it.

Two levels fit the picture less neatly. Repeatable read and cursor stability pin reads of particular items, not whole states, and Crooks et al. give no test for either. Repeatable read keeps every item you read from changing under you, but a query by predicate, such as "every doctor on call," can still pick up rows inserted since. Those new rows are *phantoms*. Cursor stability pins only the row under the cursor, which is enough to stop a lost update through that cursor.

## One grid instead of the Jepsen chart

Put the two ladders at right angles. The rows are the consistency ladder: which ordering constraint the order respects. The columns measure how much of one total order you get at all. For transactions, the columns are the isolation ladder.

![A grid of consistency models. Rows: real time, session order, no constraint. Columns: one total order, writes ordered with reads floating, one order per object, one order per observer, no agreed order. Real time row: linearizable and strict serializable; regular register and strong SI; the per-object cell collapses into one total order; real-time causal. Session order row: sequential and strong session serializable; x86-TSO as a loose analogy and strong session SI; coherence; causal, PRAM, and PSI; the session guarantees. No constraint row: serializable and repeatable read; snapshot isolation; cursor stability, roughly; eventual consistency, monotonic atomic view, read committed, and read uncommitted.](/assets/agreement-series/consistency-grid.svg)

**The rows are the consistency ladder.** Real time, your own order, any prefix. "Any prefix" is the row with no constraint.

**Each column to the right keeps less of one total order.** First the *scope* shrinks: one order per object, not one for everything. Then *agreement* splits: each observer gets its own order, held together only by causality or program order. Last, the order disappears. At most, a transaction's writes become visible all at once, which is *monotonic atomic view* ([RAMP][ramp]).

**The left side means "single operation," not "single object."** Sequential consistency spans many objects, and each operation touches one. That is why linearizability's *locality* is a real result: if each object is linearizable on its own, the whole system is. With real time, the per-object orders tie together, so the per-object cell collapses into one total order. Without real time, the per-object orders can disagree. So *coherence*, one order per memory location, is a separate model, weaker than sequential.

**"Writes ordered, reads float" covers two cases.** In snapshot isolation, commits order the writes, and each read floats back to the snapshot at the transaction's start. That gap is what lets write skew through. In a *regular register* ([Lamport 1986][lamport-ipc]), writes are ordered and respect real time, but a read may return the last finished write or any write it overlaps. So two reads in a row can see the new value, then the old one. [ABD][abd] without its write-back step gives a regular register. Real time alone doesn't force one order on the reads. x86-TSO sits in the session row of this column, as a loose analogy.[^tso]

[^tso]: x86-TSO keeps program order, except that a later read may pass an earlier write through the store buffer. The store-buffering litmus test has the shape of write skew: each thread writes one variable and then reads the other's, and both read 0. The analogy is loose, because TSO has no transactions.

**Serializable and sequential sit in different rows.** Plain serializability ignores session order. A client's second transaction can be serialized before its first, so a client can miss its own write. The transactional counterpart of sequential consistency is *strong session serializable*.

**Single-operation models get session order almost for free.** Causality includes program order by definition, so every single-operation model sits in the top two rows. The one exception is eventual consistency, which promises only convergence.[^eventual] Only transactional models drop session order altogether. That is why plain serializable feels oddly weak next to sequential.

[^eventual]: [Helland][helland-con] (2021) reports that Doug Terry, who used the term for Bayou, said he should have called it *eventual convergence*.

**Up and to the left is stronger, with exceptions.** Repeatable read sits left of snapshot isolation, but the two are incomparable. Repeatable read allows phantoms, and snapshot isolation allows write skew. So the grid draws no arrows.

The grid draws on [Viotti and Vukolić][viotti-vukolic] (ACM Computing Surveys 2016) for the single-operation side, and on [Crooks et al.][crooks-seeing] for isolation from the client's side. Adya's thesis (1999) supplies the dependency cycles, Daudjee and Salem ([ICDE 2004][daudjee-salem]; VLDB 2006) the strong session and strong snapshot levels, and [CAC][cac] real-time causal.

The usual picture is the [Jepsen chart][jepsen-map]. It comes from Bailis et al.'s [Highly Available Transactions][hat] (VLDB 2014): a Hasse diagram of which model implies which, with availability as colors. Height there mostly reflects how long a chain of implications sits underneath. Sequential sits low because monotonic reads, PRAM, and causal all sit under it. In the grid, position carries meaning. [Cockroach Labs][crdb-iso-cons] point out that the chart names only one combination of the two axes, strict serializable, though every system has a level on each axis. In the grid, every cell is a combination.

A Hasse diagram is still the right tool to check whether one model implies another:

![Implication diagram of consistency models in four bands: total order plus real time, total order plus session order, total order only, and no single agreed total order. Arrows point to the stronger model. Single operations on the left: linearizable above sequential, which is above causal; PRAM and writes-follow-reads point to causal, and monotonic reads, monotonic writes, and read-your-writes point to PRAM. Transactions on the right: strict serializable above strong session serializable above serializable. Linearizable points to strict serializable, and sequential to strong session serializable. Repeatable read and snapshot isolation point to serializable. Monotonic atomic view points to both; cursor stability points to repeatable read; read committed points to monotonic atomic view and cursor stability; read uncommitted points to read committed. Colors mark availability under partition.](/assets/agreement-series/consistency-hasse.svg)

### Session guarantees

The bottom of the diagram comes from [Terry et al.][terry-session] (PDIS 1994), who built Bayou. A *session* is one client's sequence of operations, such as everything a user does between logging in and logging out. Each guarantee rules out one way that a client moving between replicas can see time go wrong:

| Guarantee | Promise | What a client sees without it |
| --- | --- | --- |
| read your writes | a read sees the session's own earlier writes | you post a comment, reload, and it is gone |
| monotonic reads | a read never sees an older state than an earlier read in the session | a comment appears, then disappears on the next reload |
| monotonic writes | the session's writes take effect in the order it made them | a replica applies your edit to a post before the post exists |
| writes follow reads | a write made after reading X is ordered after X, for every session | others see your answer before the question it answers |

The first three are about one session. Writes follow reads reaches across sessions: it carries what you read into what others see. [Bailis et al.][hat] note that it "corresponds to Lamport's 'happens-before' relation," and Brzezinski et al. call it *session causality*.

The diagram's arrows into PRAM and causal are exact equalities. PRAM is read your writes plus monotonic reads plus monotonic writes: each session's operations seem to run in order, but sessions don't agree on each other's order. Add writes follow reads, and you get causal consistency ([Brzezinski, Sobaniec, and Wawrzyniak][brzezinski-causal], PDP 2004). So causal consistency is nothing more than all four session guarantees.

Their colors differ. Read your writes is sticky, and the other three are totally available. [Why isolation needs consensus](/programming/why-isolation-needs-consensus.html#what-each-rung-costs) explains why.

## Named levels are pairs

Each named level is one cell of the grid: a row from the consistency ladder, and a column from how much order it keeps. Abadi's variants of serializability all sit in the first column and differ only in their row. In [his words][abadi-iso-cons]: "The only difference between these so called isolation levels are their consistency guarantees."

| Name | Isolation | Consistency |
| --- | --- | --- |
| one-copy serializable | serializable | any prefix |
| strong session serializable | serializable | each session's own order |
| strong write serializable | serializable | linearizable for read-write transactions, sequential for read-only ones |
| strong partition serializable | serializable | linearizable within a partition, sequential across partitions (CockroachDB) |
| strict serializable | serializable | linearizable |

Strong write and strong partition serializable mix rows: they use one row for some transactions and another row for the rest. Snapshot isolation comes in the same variants, one for each row of the second column: plain, strong session, and strong. Crooks et al. show that strong session snapshot isolation equals an independently proposed level, prefix-consistent snapshot isolation.

The names often fight the grid. [etcd][etcd-guarantees] calls its local, possibly stale reads "serializable." For one key on the any-prefix row, that is accurate, but most readers will hear "isolation level." The history explains some of the confusion. As [Cockroach Labs][crdb-iso-cons] point out, a database on one node is linearizable without trying. So for decades, serializable quietly meant strict serializable. What is new is serializable without strict, and it arrived with replication.

## Where isolation's definitions came from

Consistency models were defined from the client's side from the start: Lamport and Herlihy and Wing defined them by what operations return. Isolation took three tries to get there. Each try kept what the one before it got right.

| View | Defines a level by | Weak levels? |
| --- | --- | --- |
| Schedules (1976–1987) | the order of reads and writes in one interleaved history: serializable means its conflict graph has no cycle | no: a history is serializable or not |
| Dependency graphs (Adya, 1999) | the same graph, with each edge labeled write-write, write-read, or read-write | yes: each level forbids certain cycles |
| Read states (Crooks et al., 2017) | the states of the store each transaction could have read from | yes: each level is a test on those states |

**Schedules.** [Eswaran, Gray, Lorie, and Traiger][eswaran-predicate] (1976) called two operations a *conflict* when they touch the same item and at least one writes. They showed that two-phase locking keeps transactions serializable. The same year, Gray et al.'s [degrees of consistency][gray-granularity] did define weaker levels, in three ways at once: by locks, by dependency graphs, and by anomalies. Each of those ways has heirs. Locks became how engines build the levels. The graphs became Adya's. The anomalies became the SQL standard's *phenomena*. But schedule theory itself never took the weaker levels in. [Bernstein and Goodman][bernstein-goodman-81] (1981) split conflicts into read-write and write-write, and built distributed methods by picking one technique for each half. Bernstein, Hadzilacos, and Goodman's [book][bhg] (1987) collected the theory.

Schedule theory judges every history against serializability alone, and it assumes one copy of each item. So when the SQL standard (1992) defined weaker levels by the phenomena they ban, nothing in the theory said what those levels meant. The standard used phenomena so that engines without locks could meet the levels too. [Berenson et al.][berenson-critique] (1995), whose authors include both Bernstein and Gray, tested the phenomena with the schedule toolkit. For single-version histories, they found the phenomena "are disguised versions of locking." Even extended, the phenomena "lack the power to characterize Snapshot isolation."

**Dependency graphs.** Adya kept the graph and labeled its edges. A level is then the set of cycles it forbids, and that definition works for engines with versions or optimistic checks too. Adya's phenomena are shapes in the graph. G0 is a cycle of write-write edges. G1c is a cycle of write-write and write-read edges. G2 is a cycle with at least one read-write edge, an *anti-dependency*: one transaction read a version that another overwrote. The SQL standard's phenomena, P0 to P3, are patterns in the order of events instead, and so are Berenson et al.'s additions: lost update (P4), read skew (A5A), and write skew (A5B). [Jepsen's list of phenomena][jepsen-phenomena] gives both families, and notes that the event-order family is "less useful for distributed systems."

**Read states.** Crooks et al. kept Adya's levels but dropped the graph. Its edges come from low-level reads and writes that clients never see. [Commit tests](#commit-tests) shows what they used instead.

### Three families of definitions

Each level now has three definitions, one from each heir of Gray's degrees. Read this table down its columns, not across. Each column defines a different set of histories, so the cells in one row are not equal. Locks allow the fewest histories, because a lock scheduler refuses some serializable histories too. The phenomena, read broadly, are disguised locking. Adya's definitions allow the most, by design, so that engines with versions or optimistic checks can meet them.

| Level | Locks ([Berenson et al.][berenson-critique], Table 2) | Adya forbids[^g1] | Event-order phenomena ruled out (Berenson et al., Table 4) |
| --- | --- | --- | --- |
| Read uncommitted | no read locks; long write locks | G0 | P0 |
| Read committed | short read locks; long write locks | G1 | P0, P1 |
| Cursor stability | a read lock on the cursor's current row; long write locks | G1, G-cursor | P0, P1, P4C |
| Repeatable read | long read locks on items, short ones on predicates; long write locks | G1, G2-item | all except phantoms (P3) |
| Snapshot isolation | none: versions, and the first committer wins | G1, G-SI | all except write skew (A5B), and some phantoms |
| Serializable | long read locks on items and predicates; long write locks | G1, G2 | all |

[^g1]: G1 includes G0. G1c, a cycle of write-write and write-read edges, covers G0's cycles of write-write edges alone. So every level from read committed up also forbids G0.

The picture puts the first two families on one page. Each green band bans a pattern in the order of events, so it is what a lock scheduler lets through. Each purple box bans a kind of dependency cycle. Every band sits inside the box of the same level, and sticks out of the next stronger box.[^bhg] The gap between band and box is Adya's case. H1′ and H2′, from [Adya, Liskov, and O'Neil][adya-generalized] (ICDE 2000), are serializable, but the locking levels ban them.

[^bhg]: Three of Bernstein, Hadzilacos, and Goodman's names land on lines already drawn. *Strict* is the "no P0, P1" band, *rigorous* is the "no P0 to P2" band, and PL-3 is *conflict serializability*.

![Two nested families of isolation levels. Adya's levels, drawn as purple boxes: PL-1 bans G0, PL-2 bans G1, PL-2.99 also bans G2-item, PL-3 also bans G2. Berenson et al.'s locking levels, drawn as green bands: no P0, then no P0 and P1, then no P0 to P2, then no P0 to P3. The second band is BHG's strict, the third is rigorous, and PL-3 is conflict serializable. Each band sits inside the Adya box of the same name and sticks out of the next stronger box. Dirty write lies outside both families. Aborted and intermediate reads lie in the first band, outside PL-2. Lost update, fuzzy read and read skew lie in the second band, outside PL-2.99 and outside snapshot isolation. Phantom lies in the third band, outside PL-3. Snapshot isolation, a dashed box, lies inside PL-2 and crosses PL-2.99 and PL-3: it contains write skew, the read-only anomaly, H2′ and the serial histories, but not fresh read. Inside PL-3 but outside the bands: H1′, outside the second band; H2′, outside the third; concurrent blind writes, outside every band.](/assets/agreement-series/isolation-families.svg)

Each dot is one history. Each history names the version it reads: `r1(x0)` reads the initial x, and `w2(x2)` writes T2's version of x.

| Dot | History | Why it sits there |
| --- | --- | --- |
| dirty write | `w1(x1) w2(x2) w2(y2) w1(y1) c1 c2` | the writes to x and y go in opposite orders, a cycle of write-write edges (G0) |
| aborted read | `w1(x1) r2(x1) c2 a1` | T2 commits after reading a write that never commits (G1a) |
| intermediate read | `w1(x1.1) r2(x1.1) w1(x1.2) c1 c2` | T2 reads a version that T1 later overwrites (G1b) |
| lost update | `r1(x0) r2(x0) w2(x2) c2 w1(x1) c1` | T1 overwrites x without seeing T2's write |
| fuzzy read | `r1(x0) w2(x2) c2 r1(x2) c1` | T1 reads x twice and gets two values |
| read skew | `r1(x0) w2(x2) w2(y2) c2 r1(y2) c1` | T1 sees x from before T2, and y from after |
| phantom | `r1(P: x0, y0) w2(z2) w2(sum2) c2 r1(sum2) c1` | T2 inserts z, which matches T1's predicate P. Only the predicate edge closes the cycle, so it is G2 but not G2-item. |
| write skew | `r1(x0) r1(y0) r2(x0) r2(y0) w1(x1) w2(y2) c1 c2` | the doctors: two anti-dependencies, and no write-write conflict for snapshot isolation to catch |
| read-only anomaly | `r2(x0) r2(y0) r1(y0) w1(y1) c1 r3(x0) r3(y1) c3 w2(x2) c2` | T1 and T2 alone are serializable. The read-only T3 sees a state that no serial order produces ([Fekete, O'Neil, and O'Neil][fekete-readonly], 2004). |
| H1′ | `r1(x0) w1(x1) r1(y0) w1(y1) r2(x1) r2(y1) c1 c2` | a dirty read, but serializable as T1, T2 |
| H2′ | `r2(x0) r1(x0) w1(x1) r1(y0) r2(y0) w1(y1) c2 c1` | the fuzzy-read pattern, but serializable as T2, T1 |
| concurrent blind writes | `r1(x0) r2(x0) w1(z1) w2(z2) c1 c2` | serializable, but two concurrent transactions write z, so first-committer-wins rejects one |
| fresh read | `r1(y0) w2(x2) c2 r1(x2) c1` | serializable as T2, T1, and every locking level allows it. But T1's snapshot starts before T2 commits, and T1 still reads x2 (G-SIa). |

Snapshot isolation crosses PL-3 in both directions. Adya's thesis calls the two incomparable. Write skew is snapshot isolation, but not serializable. Fresh read and concurrent blind writes are serializable, but not snapshot isolation.

The second direction rests on one choice. Adya records each transaction's start point in the history, just as he records the version order. Fix the start point, and some serializable histories fail. Let it move freely, as Crooks et al.'s read states and Jepsen's generalized snapshot isolation do, and every serializable history passes. Snapshot isolation is then strictly weaker than serializable, which is what the Hasse diagram draws.[^adya-si]

[^adya-si]: Two more details of the figure. Adya's snapshot isolation lets a transaction read uncommitted data, as long as G1 holds and the start points fit. That is why its box leaves the locking read committed band. And the bands judge the order of events in one copy of each object, while the boxes take any version order. A single-version history is one where only one version is visible at a time, so there both families judge the same histories.

The figure leaves out two classic families of definitions on purpose. The first is the recovery properties: recoverable, cascadeless, and strict schedules.[^recoverable] The second is view serializability and its multiversion form.[^mvsr]

[^recoverable]: *Recoverable* and *cascadeless* say when a transaction may commit, not what a committed transaction saw. Adya judges only committed transactions, and keeps only the part that changes what they saw: G1a, a committed transaction that read an aborted write. Cascadeless means no P1, no reads of uncommitted data. Adya argues that an engine may let a transaction read uncommitted data, as long as it aborts the reader when the writer aborts. H1′ is such a history. Recoverable is what an engine does to avoid G1a when it can't yet tell whether a writer will commit: it holds the reader's commit until the writer commits. That is a duty of the implementation, not an isolation level. Both properties still matter for engines and for crash recovery.

[^mvsr]: Multiversion view serializability (MVSR) asks whether *some* version order makes the history serializable ([Weikum and Vossen][weikum-vossen-mv], Theorem 5.4). Adya takes the version order the system actually chose. So PL-3 is a little narrower than MVSR, and the difference shows only in edge cases with blind writes.

### Commit tests

Read points are the intuition, but a client never sees them. It sees only the values it read. So Crooks et al. build each level's test from values. Take one transaction T that reads x = 1, reads y = 0, and writes z = 1, while x and y change around it:

![A worked commit test. States S0 to S4; T reads x = 1, reads y = 0, writes z = 1, and creates S4. x = 1 holds in S1 and S2; y = 0 holds in S0 and S1; so S1 is the complete state. The parent state is S3. From S1 to S3 only x and y change. Serializable fails because S3 has x = 2. Snapshot isolation passes because T writes only z. Read committed passes because each read has a read state.](/assets/agreement-series/read-states.svg)

1. **Read states.** For each read, find every state that holds the value read. x = 1 holds in S1 and S2. y = 0 holds in S0 and S1.
2. **Complete state.** A state that holds every value T read could have served all its reads at once. Here that is S1, where the two sets overlap. If the sets didn't overlap, T saw a mix of states. Read committed allows that. Snapshot isolation doesn't.
3. **Parent state.** This is the state T's commit applies to, here S3.
4. **The tests** compare steps 2 and 3:
   - Serializable needs the parent state to be complete. S3 has x = 2, but T read x = 1, so the test fails.
   - Snapshot isolation needs some complete state where nothing T writes changes between it and the parent. From S1 to S3, only x and y change, and T writes only z. The test passes.
   - Read committed needs only that each read has some read state before the commit. The test passes.

Change T to write y instead of z, and snapshot isolation fails too. T would overwrite the y = 1 written after its snapshot, without ever seeing it. That is a lost update.

A level holds if *some* commit order passes every transaction's test. T fails serializable here only because the figure fixes where T commits. Move T's commit to just after S1, and its parent state is complete. Nobody else reads z, so every other test still passes. The doctors are different. Each doctor's read rules out every place the other could commit, so no order passes.

Defining levels from the client's side also strips out implementation details. Several variants of snapshot isolation turn out to be the same level. Crooks et al. show that parallel snapshot isolation equals Adya's PL-2+, and that generalized snapshot isolation equals ANSI snapshot isolation. The SQL standard defines serializable as banning four phenomena, but that equivalence holds only for single-version, lock-based databases. That gap is how Oracle's SERIALIZABLE bans all four and still allows write skew.

## The client's side and the server's side

[Vogels][vogels-ec] (2007) splits consistency in two. *Client-side* consistency is what an observer sees: strong, weak, or eventual, plus session guarantees such as read-your-writes, monotonic reads, and monotonic writes. *Server-side* consistency is how updates flow: N replicas, a write quorum W, a read quorum R, and strong consistency when W + R > N. Crooks et al. made the same split for isolation, and this post has stayed on the client's side throughout.

On the server's side, the two axes come from the two ways a database grows past one machine:

![Two columns. Replicate buys durability, availability, and read scaling, and puts consistency at risk, because a copy can be stale. Fresh reads keep consistency: they overlap the copies a write reached. Split buys write scaling, data size, and contained failures, and puts isolation at risk, because no slice sees every conflict. Validation keeps isolation by checking each item's conflicts in one place, and where that place sits sets whether splitting still scales writes.](/assets/agreement-series/two-risks.svg)

Replication copies the data. It buys durability, availability, and read scaling. But a copy can lag behind the writes, so replication puts consistency at risk. A read stays fresh only if it overlaps the copies a write reached, or asks a node that knows which writes committed. [Making reads go brrrr](/programming/making-reads-go-brr.html) covers the ways to do it.

Splitting shards the data. It buys write scaling and room for more data, and a failure stays in one slice. But each slice sees only the accesses to its own data, so no slice sees every conflict, and splitting puts isolation at risk. Validation keeps it, by checking each item's conflicts in one place. [Carving a database at its joints](/programming/carving-a-database-at-its-joints.html) shows where that place can sit, and why its place decides whether splitting still scales writes.

The grid shows what clients observe, not what it costs. A linearizable register and a linearizable compare-and-swap share a cell. The register needs only a quorum, and the compare-and-swap needs consensus. Cost depends on a third parameter the grid leaves out: the kind of operation. [Why isolation needs consensus](/programming/why-isolation-needs-consensus.html) crosses to the server's side, and asks what each level costs.

## References <!-- omit in toc -->

1. [An explanation of the difference between Isolation levels vs. Consistency levels][abadi-iso-cons] — Abadi, 2019; the two axes, time travel, lost update, and serializable variants that differ only in consistency
2. [A Critique of ANSI SQL Isolation Levels][berenson-critique] — Berenson, Bernstein, Gray, Melton, O'Neil, O'Neil, SIGMOD 1995; snapshot isolation, cursor stability, and why the standard's phenomena are disguised locking
3. [Generalized Isolation Level Definitions][adya-generalized] — Adya, Liskov, O'Neil, ICDE 2000; isolation levels as forbidden cycles in a dependency graph
4. [Seeing is Believing][crooks-seeing] — Crooks, Pu, Alvisi, Clement, PODC 2017; isolation levels as tests on the states a client could have read
5. [Consistency in Non-Transactional Distributed Storage Systems][viotti-vukolic] — Viotti, Vukolić, ACM Computing Surveys 2016; a survey of single-operation consistency models
6. [Highly Available Transactions][hat] — Bailis et al., VLDB 2014; which levels stay available under partition, and the source of the Jepsen chart
7. [Linearizability versus Serializability][bailis-lin-ser] — Bailis, 2014; the two conditions, and strict serializability as both
8. [How to talk about consistency and isolation in distributed DBs][crdb-iso-cons] — Cockroach Labs; why every system has a level on each axis
9. [Jepsen: Consistency Models][jepsen-map] — the chart, with a page per model and per phenomenon

[abadi-iso-cons]: https://dbmsmusings.blogspot.com/2019/08/an-explanation-of-difference-between.html "An explanation of the difference between Isolation levels vs. Consistency levels"
[chandy-lamport]: https://lamport.azurewebsites.net/pubs/chandy.pdf "Distributed Snapshots: Determining Global States of Distributed Systems"
[jepsen-serializable]: https://jepsen.io/consistency/models/serializable "Jepsen: Serializability"
[jepsen-sequential]: https://jepsen.io/consistency/models/sequential "Jepsen: Sequential Consistency"
[jepsen-phenomena]: https://jepsen.io/consistency/phenomena "Jepsen: Phenomena"
[jepsen-map]: https://jepsen.io/consistency "Jepsen: Consistency Models"
[terry-baseball]: https://dl.acm.org/doi/10.1145/2500500 "Replicated Data Consistency Explained Through Baseball"
[swtch-hwmm]: https://research.swtch.com/hwmm "Hardware Memory Models"
[bailis-lin-ser]: http://www.bailis.org/blog/linearizability-versus-serializability/ "Linearizability versus Serializability"
[berenson-critique]: https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/tr-95-51.pdf "A Critique of ANSI SQL Isolation Levels"
[crooks-seeing]: https://www.cs.cornell.edu/lorenzo/papers/Crooks17Seeing.pdf "Seeing is Believing: A Client-Centric Specification of Database Isolation"
[ramp]: https://dl.acm.org/doi/10.1145/2588555.2588562 "Scalable Atomic Visibility with RAMP Transactions"
[lamport-ipc]: https://doi.org/10.1007/BF01786227 "On Interprocess Communication, Part I: Basic Formalism"
[abd]: https://dl.acm.org/doi/10.1145/200836.200869 "Sharing Memory Robustly in Message-Passing Systems"
[viotti-vukolic]: https://dl.acm.org/doi/10.1145/2926965 "Consistency in Non-Transactional Distributed Storage Systems"
[daudjee-salem]: https://doi.org/10.1109/ICDE.2004.1320016 "Lazy Database Replication with Ordering Guarantees"
[cac]: https://www.cs.utexas.edu/~dahlin/papers/cac-tr.pdf "Consistency, Availability, and Convergence"
[hat]: https://www.vldb.org/pvldb/vol7/p181-bailis.pdf "Highly Available Transactions: Virtues and Limitations"
[crdb-iso-cons]: https://www.cockroachlabs.com/blog/db-consistency-isolation-terminology/ "How to talk about consistency and isolation in distributed DBs"
[etcd-guarantees]: https://etcd.io/docs/v3.5/learning/api_guarantees/ "etcd API guarantees"
[eswaran-predicate]: https://dl.acm.org/doi/10.1145/360363.360369 "The Notions of Consistency and Predicate Locks in a Database System"
[gray-granularity]: https://jimgray.azurewebsites.net/papers/granularity%20of%20locks%20and%20degrees%20of%20consistency%20rj%201654.pdf "Granularity of Locks and Degrees of Consistency in a Shared Data Base"
[bernstein-goodman-81]: https://dl.acm.org/doi/10.1145/356842.356846 "Concurrency Control in Distributed Database Systems"
[bhg]: https://www.microsoft.com/en-us/research/people/philbe/book/ "Concurrency Control and Recovery in Database Systems"
[adya-generalized]: https://www.cs.cmu.edu/~15721-f24/papers/Generalized_Isolation_Levels_Definitions.pdf "Generalized Isolation Level Definitions"
[fekete-readonly]: https://dl.acm.org/doi/10.1145/1031570.1031573 "A Read-Only Transaction Anomaly Under Snapshot Isolation"
[weikum-vossen-mv]: https://db.in.tum.de/teaching/ss19/transactions/pdf/chapter5.pdf "Transactional Information Systems, Chapter 5: Multiversion Concurrency Control (slides)"
[vogels-ec]: https://www.allthingsdistributed.com/2007/12/eventually_consistent.html "Eventually Consistent"
[terry-session]: https://doi.org/10.1109/PDIS.1994.331722 "Session Guarantees for Weakly Consistent Replicated Data"
[brzezinski-causal]: https://ieeexplore.ieee.org/document/1271440 "From Session Causality to Causal Consistency"
[helland-con]: https://pathelland.substack.com/p/dont-get-stuck-in-the-con-game-v2 "Don't Get Stuck in the \"Con\" Game (V2)"

## Footnotes <!-- omit in toc -->
