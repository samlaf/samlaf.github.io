---
title:  "Isolation, consistency, and consensus"
series: "Agreement, Part 2"
series_url: "/programming/agreement-series-intro.html"
category: programming
date:   2026-11-16
---

> This is Part 2 of a three-part [series on agreement](/programming/agreement-series-intro.html).
>
> 1. **[Progress conditions](/programming/progress-conditions.html)** — *liveness*: how much an operation depends on the scheduler, why a crash is a thread that never runs again, and why Paxos is only obstruction-free.
> 2. **Isolation, consistency, and consensus** — *safety*: two separate axes, how much liveness each rung gives up, why isolation needs consensus, and how state machine replication follows.
> 3. **[Replication in four cells](/programming/replication-in-four-cells.html)** — *both*: Miller's spectrum as a two-by-two grid, quorum rules that keep each cell safe, and leaders, timeouts, and hybrids that keep it live.

Working title. Part 4 keeps "You could have invented SMR" as its heading.

**Thesis:** consistency needs overlap. Isolation needs agreement.

Agreement is overlap plus a promise. The overlap (every leader-change quorum meets every write quorum) lets a new leader learn every past decision. The promise (ignore older leaders) stops two leaders from deciding at once. A register needs only the overlap, because two concurrent writes don't have to exclude each other.

This post is about safety: which results an operation may return. Part 1 covered liveness. Isolation and consistency are separate axes, and every system answers both. Safety alone is free, so each rung's price is the liveness it gives up. A read that overlaps every write quorum sees the latest write, so even a linearizable register needs only a quorum. A read-modify-write needs consensus, on one object (compare-and-swap) or on many (any isolation level that prevents lost update). Real-time order costs a quorum round or a clock bound. Atomic read-modify-write is what forces agreement. Once you have consensus, you can build any object, and the construction is state machine replication (SMR).

**Scope:** this post owns all the theory: the two axes, their definitions and anomalies, how named levels pair up, and what coordination each rung needs. What each rung costs a read in latency (Attiya and Welch's bounds) stays in the reads post. Other posts link here instead of re-deriving it:

| Post | What it keeps |
| --- | --- |
| Progress (Part 1) | the liveness terms (wait-free, lock-free, obstruction-free, termination); this post links there instead of defining them |
| Replication (Part 3) | how protocols survive failures; its operation axis cites part 3 of this post |
| Reads (standalone, ships first) | practice: a one-paragraph recap with the ladder table and short glosses of the rarer level names, Attiya and Welch's construction and bounds, a two-sentence doctors example, then what each axis costs a read in real systems; never links here, this post links to it |
| Carving (standalone) | where a design checks conflicts; ships first, so it links to nothing here |
| Caches (standalone) | freshness for copies; links here for consistency levels |

![image](/assets/agreement-series/data-systems-vs-consensus.png)

The image already draws the post: parts 1 and 2 are its left half, parts 3 and 4 its right half.

## Part 1: Two ladders

- [Abadi][abadi-iso-cons] (2019): isolation levels "only specify what happens for concurrent transactions." Consistency says what an operation must see of the operations that finished before it began.
- Two non-concurrent transactions are trivially isolated, so isolation alone can't make a later transaction see an earlier one. Abadi's "time travel" example: serializable, yet a later read sees an older value. Jepsen's empty-state database is the extreme case (quoted below).
- Consistency covers single operations, so it can't make a read and its write atomic. Abadi's lost-update example: two linearizable increments, and one is lost.

### The consistency ladder

Draft prose moved from the reads post. Consistency is a ladder, and each rung adds one rule. Distributed systems named the rungs for one operation on one object. Databases name them for transactions too, but a database name usually bundles a rung with an isolation level.

**Any prefix.** [Jepsen][jepsen-serializable] spells out how little serializability promises:

> However, it does not impose any real-time, or even per-process constraints. […] For instance, a serializable database can always return the empty state for any reads, by appearing to execute those reads at time 0.

For one object, [Terry][terry-baseball] calls this rule *consistent prefix*: a read sees the writes in order, from the first one up to some point. The result may be stale, but it is never scrambled.

**Your own order.** [Jepsen][jepsen-sequential] on sequential consistency:

> A process in a sequentially consistent system may be far ahead of, or behind, other processes. For instance, they may read arbitrarily stale state. However, once a process A has observed some operation from process B, it can never observe a state prior to B.

What you lose is real-time order across processes. Say A writes x = 1 and returns, then phones B. B reads its own cache and still sees x = 0. Sequential consistency allows that. Linearizability doesn't.

**Real time.**

![image](/assets/agreement-series/linearizable-shared-mem.png)
From [Russ Cox, Hardware Memory Models][swtch-hwmm].

Hardware papers use this picture to introduce sequential consistency. But one shared memory with atomic operations gives more than sequential consistency asks for. Each operation takes effect in real-time order, so the picture is linearizable. Sequential consistency is the spec, and this picture is one implementation that happens to be stronger. Inside one machine, the difference shows only if threads also talk through a side channel. Caches and store buffers are what let hardware give less.

[Bailis][bailis-lin-ser] quotes Herlihy and Wing:

> Linearizability can be viewed as a special case of strict serializability where transactions are restricted to consist of a single operation applied to a single object.

What each rung costs a read in latency (Attiya and Welch's sequencer, and their d, u/4, and u/2 bounds) stays in the reads post. Link it from here.

### The anomalies each axis rules out

| Axis | Anomalies |
| --- | --- |
| Isolation | dirty read, lost update, read skew, write skew |
| Consistency | stale read, non-monotonic read, causal reverse, time travel |

Write skew, moved from the reads post: the classic example is two doctors on call, where at least one must stay on call. Transactions T1 and T2 each read both rows, see two doctors on call, and each takes their own doctor off. T1 read the row T2 writes, and T2 read the row T1 writes. If no one notices those reads, both commit, and nobody is on call. Snapshot isolation ([Berenson et al. 1995][berenson-critique]) allows it: each transaction reads a snapshot as of its start, and a commit aborts only if a concurrent transaction wrote one of the same keys. The doctors write different rows, so both commit.

### One grid instead of the Jepsen chart

Put the two ladders at right angles. The rows are the consistency ladder: which ordering constraint the order respects. The columns measure how much of one total order you get at all. For transactions, the columns are the isolation ladder.

![A grid of consistency models. Rows: real time, session order, no constraint. Columns: one total order, writes ordered with reads floating, one order per object, one order per observer, no agreed order. Real time row: linearizable and strict serializable; regular register and strong SI; the per-object cell collapses into one total order; real-time causal. Session order row: sequential and strong session serializable; x86-TSO as a loose analogy and strong session SI; coherence; causal, PRAM, and PSI; the session guarantees. No constraint row: serializable and repeatable read; snapshot isolation; cursor stability, roughly; eventual consistency, monotonic atomic view, read committed, and read uncommitted.](/assets/agreement-series/consistency-grid.svg)

How to read it:

- **Rows are the ladder above.** Real time, your own order, any prefix. "Any prefix" is the row with no constraint.
- **The columns give up one total order in different ways.** Each column to the right keeps less of it. The *scope* shrinks to one order per object. *Agreement* splits into one order per observer, held together only by causality or program order. Last, the order disappears, and at most a transaction's writes become visible all at once (monotonic atomic view, [RAMP][ramp]).
- **The left side is "single operation," not "single object."** Sequential consistency spans many objects; each operation touches one. That's why linearizability's locality is a real result. With real time, the per-object orders tie together, so the per-object cell collapses into one total order. Without real time, they can disagree, so coherence is a separate, weaker model than sequential.
- **"Writes ordered, reads float" covers two cases.** In snapshot isolation, writes are ordered by commit, and reads float back to the snapshot at the start ([read points](#defined-from-the-clients-side)). That gap is what lets write skew through (Adya's G2, cycles of read-write edges). In a regular register ([Lamport 1986][lamport-ipc]), writes are ordered and respect real time, but each read may return the last finished write or any write it overlaps. So two reads in a row can see the new value, then the old one. ABD without the write-back gives a regular register. Real time does not force one order of reads. x86-TSO sits in the session row of this column, as a loose analogy.[^tso]
- **Serializable and sequential sit in different rows.** Plain serializability ignores session order: a client's second transaction can be serialized before its first, so a client can miss its own write. The transactional counterpart of sequential is strong session serializable.
- **Single-operation models get session order almost for free.** Causality includes program order by definition. So every single-operation model sits in the top two rows, except eventual consistency, which promises only convergence. Only transactional models drop session order altogether. That's why plain serializable feels oddly weak next to sequential.
- **Up and left is stronger, with exceptions.** Repeatable read sits left of snapshot isolation, but the two are incomparable: repeatable read allows phantoms, and snapshot isolation allows write skew. So the grid has no arrows.
- **The grid shows what clients observe, not what it costs.** Part 2 shows that cost needs a third parameter: the kind of operation.
- Sources: [Viotti and Vukolić][viotti-vukolic] (ACM Computing Surveys 2016) for the single-operation side. [Crooks et al.][crooks-seeing] for isolation from the client's side. Adya's thesis (1999) for the dependency cycles. Daudjee and Salem's lazy replication work (VLDB 2006) for strong SI and strong session SI. [CAC][cac] for real-time causal.

[^tso]: x86-TSO keeps program order, except that a later read may pass an earlier write through the store buffer. The store-buffering litmus test has the shape of write skew: each thread writes one variable and then reads the other's, and both read 0. The analogy is loose, because TSO has no transactions.

### Named levels are pairs

Each named level is one cell of the grid: a row from the consistency ladder, and a column from how much order it keeps. Abadi's serializable variants all sit in the first column and differ only in row. In his words: "The only difference between these so called isolation levels are their consistency guarantees."

| Name | Isolation | Consistency |
| --- | --- | --- |
| one-copy serializable | serializable | any prefix |
| strong session serializable | serializable | each session's own order |
| strong write serializable | serializable | linearizable for read-write transactions, sequential for read-only ones |
| strong partition serializable | serializable | linearizable within a partition (CockroachDB) |
| strict serializable | serializable | linearizable |

Strong write and strong partition serializable mix rows: they use one row for some transactions and another for the rest. Snapshot isolation has the same weak, strong, and strong session variants, one per row of the second column.

- The [Jepsen chart][jepsen-map] is the usual picture. It comes from Bailis et al.'s [Highly Available Transactions][hat] (VLDB 2014): a Hasse diagram of "implies," with availability as colors. Height there is mostly graph depth. Sequential sits low because a long chain sits under it (monotonic reads, PRAM, causal). In the grid, position carries meaning. Cockroach Labs point out that the chart names only one combination, strict serializable, though every system has both levels. In the grid, every cell is a combination. The Hasse diagram is still the right tool to check whether one model implies another:

  ![Implication diagram of consistency models in four bands: total order plus real time, total order plus session order, total order only, and no single agreed total order. Arrows point to the stronger model. Single operations on the left: linearizable above sequential, which is above causal; PRAM and writes-follow-reads point to causal, and monotonic reads, monotonic writes, and read-your-writes point to PRAM. Transactions on the right: strict serializable above strong session serializable above serializable. Linearizable points to strict serializable, and sequential to strong session serializable. Repeatable read and snapshot isolation point to serializable. Monotonic atomic view points to both; cursor stability points to repeatable read; read committed points to monotonic atomic view and cursor stability; read uncommitted points to read committed. Colors mark availability under partition.](/assets/agreement-series/consistency-hasse.svg)
- The names fight the grid. [etcd][etcd-guarantees] calls its local, possibly stale reads "serializable," which fits one key at any prefix. Abadi's lost-update example shows the other direction. Two linearizable increments can still lose one, because consistency covers single operations, and only isolation makes a read and its write atomic.
- History: [Cockroach Labs][crdb-iso-cons] add a point about history. A database on one node is linearizable without trying, so for decades serializable quietly meant strict serializable. What is new is serializable without strict.

### From schedules to read states

Isolation has been defined in three ways. Each view kept what the one before it got right.

| View | Defines a level by | Weak levels? |
| --- | --- | --- |
| Schedules (1976–1987) | the order of reads and writes in one interleaved history: serializable means its conflict graph has no cycle | no: a history is serializable or not |
| Dependency graphs (Adya, 1999) | the same graph, with each edge labeled write-write, write-read, or read-write | yes: each level forbids certain cycles |
| Read states (Crooks et al., 2017) | the states of the store each transaction could have read from | yes: each level is a test on those states |

- The schedule view came first. [Eswaran, Gray, Lorie, and Traiger][eswaran-predicate] (1976) called two operations a conflict when they touch the same item and at least one writes, and showed that two-phase locking keeps transactions serializable. The same year, Gray et al.'s [degrees of consistency][gray-granularity] did define weaker levels, in three ways at once: by locks, by dependency graphs, and by anomalies. Each way has heirs. Locks became how engines build the levels, the graphs became Adya's, and the anomalies became the SQL standard's phenomena. Schedule theory itself never took the weaker levels in. [Bernstein and Goodman][bernstein-goodman-81] (1981) split the conflicts into read-write and write-write, and built distributed methods by picking one technique for each half. Bernstein, Hadzilacos, and Goodman's [book][bhg] (1987) collected the theory, along with the recovery properties: recoverable, cascadeless, and strict.
- It judges every history against serializability alone, and it assumes one copy of each item. So when the SQL standard (1992) defined weaker levels by the phenomena they ban, so that engines without locks could meet them too, nothing in the theory said what those levels meant. [Berenson et al.][berenson-critique] (1995), whose authors include both Bernstein and Gray, tested the phenomena with the schedule toolkit. For single-version histories, they found the phenomena "are disguised versions of locking," and even extended, they "lack the power to characterize Snapshot isolation."
- Adya kept the graph and labeled its edges. A level is then the set of cycles it forbids, and that works for versions and optimistic engines too. [Conflicts are pairs that don't commute](#conflicts-are-pairs-that-dont-commute) lists the cycles for each level.
- Adya's phenomena are shapes in that graph. G0 is a cycle of write-write edges, G1c a cycle of write-write and write-read edges, and G2 a cycle with a read-write edge. The SQL standard's phenomena, P0 to P3, are patterns in the order of events instead, and so are Berenson et al.'s additions: lost update (P4), read skew (A5A), and write skew (A5B). [Jepsen's list of phenomena][jepsen-phenomena] gives both families, and notes that the event-order family is "less useful for distributed systems."
- Crooks et al. kept Adya's levels but dropped the graph, because its edges come from low-level reads and writes that clients never see. The next section shows their tests.

The table lines up the three heirs for each level. Read it down the columns, not across: each column defines a different set of histories, so cells in one row are not equal. Locks allow the fewest histories, because a lock scheduler also refuses some serializable ones, and the phenomena, read broadly, are "disguised versions of locking." Adya's definitions allow the most, by design, so that engines with versions or optimistic checks can meet them.

| Level | Locks ([Berenson et al.][berenson-critique], Table 2) | Adya forbids[^g1] | Event-order phenomena ruled out (Berenson et al., Table 4) |
| --- | --- | --- | --- |
| Read uncommitted | no read locks; long write locks | G0 | P0 |
| Read committed | short read locks; long write locks | G1 | P0, P1 |
| Cursor stability | a read lock on the cursor's current row; long write locks | G1, G-cursor | P0, P1, P4C |
| Repeatable read | long read locks on items, short ones on predicates; long write locks | G1, G2-item | all except phantoms (P3) |
| Snapshot isolation | none: versions, and the first committer wins | G1, G-SI | all except write skew (A5B), and some phantoms |
| Serializable | long read locks on items and predicates; long write locks | G1, G2 | all |

[^g1]: G1 includes G0: G1c, a cycle of write-write and write-read edges, covers G0's cycles of write-write edges alone. So every level from read committed up also forbids G0.

The picture puts the first two columns on one page. Each green band bans a pattern in the order of events, so it is what a lock scheduler lets through. Each purple box bans a kind of dependency cycle. Every band sits inside the box of the same level, and sticks out of the next stronger box. The gap between band and box is Adya's case: H1′ and H2′, from [Adya, Liskov, and O'Neil][adya-generalized] (ICDE 2000), are serializable, but the locking levels ban them.

![Two nested families of isolation levels. Adya's levels, drawn as purple boxes: PL-1 bans G0, PL-2 bans G1, PL-2.99 also bans G2-item, PL-3 also bans G2. Berenson et al.'s locking levels, drawn as green bands: no P0, then no P0 and P1, then no P0 to P2, then no P0 to P3. The second band is BHG's strict, the third is rigorous, and PL-3 is conflict serializable. Each band sits inside the Adya box of the same name and sticks out of the next stronger box. Dirty write lies outside both families. Aborted and intermediate reads lie in the first band, outside PL-2. Lost update, fuzzy read and read skew lie in the second band, outside PL-2.99 and outside snapshot isolation. Phantom lies in the third band, outside PL-3. Snapshot isolation, a dashed box, lies inside PL-2 and crosses PL-2.99 and PL-3: it contains write skew, the read-only anomaly, H2′ and the serial histories, but not fresh read. Inside PL-3 but outside the bands: H1′, outside the second band; H2′, outside the third; concurrent blind writes, outside every band.](/assets/agreement-series/isolation-families.svg)

Each history names the version it reads: `r1(x0)` reads the initial x, and `w2(x2)` writes T2's version.

| Dot | History | Why it sits there |
| --- | --- | --- |
| dirty write | `w1(x1) w2(x2) w2(y2) w1(y1) c1 c2` | the writes to x and y go in opposite orders, a write cycle (G0) |
| aborted read | `w1(x1) r2(x1) c2 a1` | T2 commits after reading a write that never commits (G1a). Adya's G1a is where recoverability lives. |
| intermediate read | `w1(x1.1) r2(x1.1) w1(x1.2) c1 c2` | T2 reads a version that T1 later overwrites (G1b) |
| lost update | `r1(x0) r2(x0) w2(x2) c2 w1(x1) c1` | T1 overwrites x without seeing T2's write |
| fuzzy read | `r1(x0) w2(x2) c2 r1(x2) c1` | T1 reads x twice and gets two values |
| read skew | `r1(x0) w2(x2) w2(y2) c2 r1(y2) c1` | T1 sees x from before T2, and y from after |
| phantom | `r1(P: x0, y0) w2(z2) w2(sum2) c2 r1(sum2) c1` | T2 inserts z, which matches T1's predicate P. Only the predicate edge closes the cycle, so it is G2 but not G2-item. |
| write skew | `r1(x0) r1(y0) r2(x0) r2(y0) w1(x1) w2(y2) c1 c2` | the doctors: two anti-dependencies, and no write-write conflict for snapshot isolation to catch |
| read-only anomaly | `r2(x0) r2(y0) r1(y0) w1(y1) c1 r3(x0) r3(y1) c3 w2(x2) c2` | T1 and T2 alone are serializable. The read-only T3 sees a state that no serial order produces (Fekete, O'Neil, and O'Neil, 2004). |
| H1′ | `r1(x0) w1(x1) r1(y0) w1(y1) r2(x1) r2(y1) c1 c2` | a dirty read, serializable as T1, T2 |
| H2′ | `r2(x0) r1(x0) w1(x1) r1(y0) r2(y0) w1(y1) c2 c1` | the fuzzy-read pattern, serializable as T2, T1 |
| concurrent blind writes | `r1(x0) r2(x0) w1(z1) w2(z2) c1 c2` | serializable, but two concurrent transactions write z, so first-committer-wins rejects one |
| fresh read | `r1(y0) w2(x2) c2 r1(x2) c1` | serializable as T2, T1, and every locking level allows it. But T1's snapshot starts before T2 commits, and T1 still reads x2 (G-SIa). |

- Snapshot isolation crosses PL-3 in both directions. Adya's thesis says so outright: snapshot isolation "is incomparable with PL-3." Write skew is snapshot isolation, but not serializable. Fresh read and concurrent blind writes are serializable, but not snapshot isolation.
- The second direction rests on one choice. Adya records each transaction's start point in the history, just as he records the version order. Fix the start point, and some serializable histories fail. Let it move freely, as Crooks et al.'s read states and Jepsen's generalized snapshot isolation do, and every serializable history passes. Snapshot isolation is then strictly weaker than serializable, which is what the Hasse diagram draws.
- Adya's snapshot isolation also lets a transaction read uncommitted data, as long as G1 holds and the start points fit. That is why its box leaves the locking read committed band.
- The bands judge the order of events in one copy of each object. The boxes take any version order. A single-version history is the case where only one version is visible at a time, so both families judge the same histories.
- Three of BHG's names land on lines already drawn. Strict is the "no P0, P1" band, rigorous is the "no P0–P2" band, and PL-3 is conflict serializability.
- Recoverable and cascadeless are left out on purpose. They say when a transaction may commit, not what a committed transaction saw. Adya judges only committed transactions, and keeps only the part that changes what they saw: G1a, a committed transaction that read a write that was aborted. Cascadeless means no P1, and Adya argues that an engine may let a transaction read uncommitted data, as long as it aborts the reader when the writer aborts. H1′ is such a history. Recoverable is what an engine does to avoid G1a when it can't yet tell whether a writer will commit: it holds the reader's commit until the writer commits. That is a duty of the implementation, not an isolation level. Both still matter for engines and for crash recovery. Link the recovery post, which doesn't cover them yet.
- View serializable and multiversion view serializable (MVSR) are left out too. MVSR asks whether *some* version order makes the history serializable ([Weikum and Vossen][weikum-vossen-mv], Theorem 5.4). Adya takes the version order that the system chose. So PL-3 is a little narrower than MVSR, and the difference shows only in edge cases with blind writes.

### Defined from the client's side

- [Vogels][vogels-ec] (2007) splits consistency in two. *Client-side* consistency is what an observer sees: strong, weak, or eventual, plus session guarantees such as read-your-writes, monotonic reads, and monotonic writes. *Server-side* consistency is how updates flow: N replicas, a write quorum W, a read quorum R, and strong consistency when W + R > N.
- [Crooks, Pu, Alvisi, and Clement][crooks-seeing] (PODC 2017) do the same for isolation. Adya defines each level by a history of low-level reads and writes, which clients never see. Crooks et al. define it by *read states*: the states of the store that a transaction could have read from. Each level becomes a test on those states, and they prove each test equivalent to Adya's definition.

**Each level is a rule about read points.** Picture one total order of commits. Each commit moves the store from one state to the next. Every read comes from some state on that timeline, its *read point*. The levels differ only in how many read points a transaction may have, and where they may sit relative to its commit:

![Four isolation levels as points on one timeline of commits S0 to S5. Each transaction commits between S3 and S4. Serializable reads at S3, just before its commit. Snapshot isolation reads at S1, with no conflicting commit between S1 and its commit. Read committed reads at S0, S2 and S3. Read uncommitted reads values between states, from writes that may never commit.](/assets/agreement-series/read-points.svg)

| Level | Points | Where reads may come from |
| --- | --- | --- |
| Serializable | 1 | the state just before the commit, called the *parent state* |
| Snapshot isolation | 2 | one earlier state, as long as no transaction that writes the same objects commits between it and the commit |
| Read committed | n + 1 | any committed state before the commit, possibly a different one for each read |
| Read uncommitted | unconstrained | anywhere, including writes that never commit |

- Serializable is snapshot isolation with the two points merged. Each transaction then seems to happen at one instant.
- Snapshot isolation's extra rule is first-committer-wins. Without it, two transactions could read the same state, write the same key, and both commit. One write would be lost.
- Write skew lives in the gap between the two points. Both doctors read the same state, both commit later, and neither sees the other's write. They write different rows, so the rule never fires.
- Snapshot isolation does have a total order: the order of commits. What it lacks is an order in which each transaction happens at one point. That is the order the Hasse diagram's "no single agreed total order" band means, and the grid's "writes ordered, reads float" column draws the same gap.
- Nothing ties the read point to a clock. Crooks et al. show that ANSI snapshot isolation and generalized snapshot isolation, which lets the read point lag behind, are the same level. To pin the read point to the transaction's start is a consistency rule: strong SI, one row up in the grid.
- Repeatable read and cursor stability fit the picture less neatly. They pin reads of particular items, not whole states. A predicate read can still pick up new rows, and those new rows are phantoms.

**The tests start from values.** Read points are the intuition, but a client never sees them. It sees only the values it read. So Crooks et al. build each test from values. Take one transaction T that reads x = 1, reads y = 0, and writes z = 1, while x and y change around it:

![A worked commit test. States S0 to S4; T reads x = 1, reads y = 0, writes z = 1, and creates S4. x = 1 holds in S1 and S2; y = 0 holds in S0 and S1; so S1 is the complete state. The parent state is S3. From S1 to S3 only x and y change. Serializable fails because S3 has x = 2. Snapshot isolation passes because T writes only z. Read committed passes because each read has a read state.](/assets/agreement-series/read-states.svg)

1. **Read states.** For each read, find every state that holds the value read. x = 1 holds in S1 and S2. y = 0 holds in S0 and S1.
2. **Complete state.** A state that holds every value T read could have served all its reads at once. Here that is S1, where the two sets overlap. If the sets didn't overlap, T saw a mix of states. Read committed allows that. Snapshot isolation doesn't.
3. **Parent state.** This is the state T's commit applies to, here S3.
4. **The tests** compare steps 2 and 3:
   - Serializable needs the parent state to be complete. S3 has x = 2, but T read x = 1, so the test fails.
   - Snapshot isolation needs some complete state where nothing T writes changes between it and the parent. From S1 to S3, only x and y change, and T writes only z. The test passes.
   - Read committed needs only that each read has some read state. The test passes.

Change T to write y instead of z, and snapshot isolation fails too. T would overwrite the y = 1 written after its snapshot, without ever seeing it. That is a lost update.

A level holds if *some* commit order passes every transaction's test. T fails serializable here only because the figure fixes where T commits. Move T's commit to just after S1, and its parent state is complete. Nobody else reads z, so every other test still passes. The doctors are different. Each doctor's read rules out every place the other could commit, so no order passes.

- The client's view also strips out implementation details. Several variants of snapshot isolation turn out to be the same level: parallel snapshot isolation equals Adya's PL-2+, and generalized snapshot isolation equals ANSI snapshot isolation. ANSI defines serializable as banning four phenomena, but that equivalence holds only for single-version, lock-based databases. That gap is why Oracle's SERIALIZABLE bans all four and still allows write skew.
- This post takes the client's side throughout. Part 1 defines every level by what a client can observe. Part 2 asks which server-side mechanism each level costs. This split is between definition and mechanism. It is not the split between CAP and FLP, which is about the failure model (Part 2).

## Part 2: What each rung costs

- Safety alone is free: a system that never answers never answers wrongly. So the price of a rung is the liveness it gives up, on Part 1's ladder. Each tier keeps less.

| Tier | Needs | Liveness it keeps | Levels |
| --- | --- | --- | --- |
| No coordination | nothing | every live node answers, under any partition (total availability) | read uncommitted, read committed, monotonic atomic view; with sticky sessions: causal, PRAM, read-your-writes |
| Quorum, no consensus | a majority | wait-free while a majority is alive, even in a fully asynchronous network | sequential and linearizable registers (ABD) |
| Consensus | a majority plus partial synchrony or randomness | terminates under partial synchrony, or with probability 1 using randomness; in a fully asynchronous network, obstruction-free at best (FLP) | cursor stability, repeatable read, snapshot isolation, serializable, strict serializable; any read-modify-write object |

- The chart's colors are Jepsen's availability classes: blue is totally available, orange is sticky available, pink is unavailable. The tiers split pink in two. Linearizable and sequential registers need only a quorum. Every pink isolation level prevents lost update, so it needs consensus.
- Cost doesn't follow [the grid](#one-grid-instead-of-the-jepsen-chart). Color it by tier, and the colors cut across rows and columns:
  - A linearizable register and a linearizable compare-and-swap share a cell. The register needs a quorum, and the compare-and-swap needs consensus.
  - Cursor stability and read committed sit one column apart. Only cursor stability prevents lost update, so only it needs consensus.
  - Rows don't cost the same in every column. Real time on top of a total order costs a quorum round, but real-time causal stays totally available.

  What predicts the tier is a third parameter: the kind of operation, blind writes and reads, or read-modify-write. Every model is a model of some object type, and the Jepsen chart assumes read/write registers. [Part 3's table](#linearizable--consensus) shows this axis: one or many objects, blind or read-modify-write.
- Tier 1 has a ceiling. Mahajan, Alvisi, and Dahlin ([Consistency, Availability, and Convergence][cac], 2011) proved that no level stronger than real-time causal is possible when every node must answer and replicas must converge. So causal tops tier 1. Sequential needs no consensus, but it does need a quorum.
- Why tier 2 needs no consensus: message passing with a majority alive has the power of registers. ABD builds a register from messages, and registers can carry messages. See the [shared register constructions](https://en.wikipedia.org/wiki/Shared_register). So tier 2 is exactly what registers can do.
- CAP vs FLP is about the failure model, not client vs server. CAP allows a partition of any size, so every live node must answer. FLP allows minority crashes. ABD sits between: impossible under CAP, fine under FLP. The progress post defines both liveness terms. See [Brooker, "Availability and availability"](https://brooker.co.za/blog/2018/02/25/availability-liveness.html).
- Tier 1 is where CALM and invariant confluence live: see [When the application needs less](#when-the-application-needs-less). It is also the carving post's no-decider.
- Sources: Bailis et al., Highly Available Transactions (VLDB 2014); Jepsen's consistency models map.

## Part 3: Why isolation needs consensus

### Shared objects

> A concurrent object, or shared object, is a data structure which helps concurrent processes communicate to reach an agreement.

![image](/assets/agreement-series/shared-mem-vs-ipc.png)

- Same question in shared memory and message passing: which objects let processes agree?
- Shared memory is a spectrum: one coherent machine; NUMA, where locks work but cost more across nodes; non-coherent domains, where locks stop working and you need messages; and distributed memory, with no shared address space at all.
- Why CAS feels magical: the process never hands control to the kernel or the network. Message passing has to emulate that, which is where ABD and consensus come in.

### Consensus numbers

![image](/assets/agreement-series/consensus-number.png)

- Herlihy (1991): registers 1, test-and-set and fetch-and-add 2, CAS ∞. See [consensus number](https://en.wikipedia.org/wiki/Consensus_(computer_science)#Consensus_number).
- Consensus numbers count *wait-free* solutions (defined in the progress post). That is why a mutex is 1: if the holder crashes, everyone else waits forever.
- FLP is the message-passing face of Loui and Abu-Amara (1987): registers can't solve consensus even with one crash. Message passing with a majority alive is as strong as registers (part 2), so the two results are one theorem in two models.
- Is there a consensus number for message passing? Effectively 1, with a majority alive. To go higher, add a failure detector (Ω, an eventual leader) or timing assumptions. The progress post covers Ω.
- "Consensus," said loosely, means consensus number ∞.

### Linearizable ≠ consensus

- Linearizability is a correctness condition. The object type decides whether you need consensus.
- A linearizable register needs no consensus. A linearizable CAS does.
- [Bailis][bailis-lin-ser] sorts the two conditions by object count and operation count: linearizability is one operation on one object, serializability is many operations on many objects. But those counts depend on the level you look at. A write to a 100 MiB file is one operation on one file, or thousands of writes to thousands of pages. Bailis says as much: linearizability is strict serializability where each transaction is one operation on one object. The split that decides consensus is a different one: does an operation's answer depend on the order of concurrent operations?

  | | One object | Many objects |
  | --- | --- | --- |
  | Blind writes and reads | linearizable register: a quorum, no consensus (ABD) | read atomic: no coordination at all ([RAMP][ramp]) |
  | Read-modify-write | compare-and-swap: consensus | snapshot isolation, serializable: consensus |

- Atomic writes to many objects need no consensus: RAMP makes a write to many partitions visible all at once, without coordination. What forces consensus is reading, then writing based on what you read. So serializability is CAS generalized to many objects. A transaction is a read-modify-write on the whole database, and a CAS is a transaction of one object.
- Gryff runs both paths in one object (link the replication post's operation axis).
- Chain replication: the head orders every update, so it is SMR and can do CAS. The consensus sits in the master. See [Murat, "Is this consensus?"](https://muratbuffalo.blogspot.com/2019/06/is-this-consensus.html).

### Isolation forces it

- Preventing a lost update makes increment atomic: fetch-and-add, consensus number 2. Conditional writes are CAS, consensus number ∞.
- Rule: a fault-tolerant system whose read-modify-write transactions must eventually commit has solved consensus. Aborting forever is the only escape.
- "Strict serializable without consensus?" Each candidate hides consensus somewhere:
  - primary-backup: in failover and membership
  - leases: in clocks plus an election
  - quorum replication: only gives registers
  - timestamp ordering: one owner per item; replicating the owner needs consensus
- Strictness (real-time order) is a separate cost: clocks with commit wait, a timestamp oracle, or a leader. Link the reads post. [Abadi 2018](https://dbmsmusings.blogspot.com/2018/09/newsql-database-systems-are-failing-to.html) covers clock-based systems that fail to be strict.

### Conflicts are pairs that don't commute

- Two operations conflict only if they touch the same object and their order changes the result. "Readers xor writer" is this rule for the simplest pair of operations:

  | | Read | Write |
  | --- | --- | --- |
  | **Read** | commute | conflict |
  | **Write** | conflict | conflict |

- The size of "the same object" is a choice. A database locks a row, a page, a table, or a predicate, which is how it stops phantoms. Intention locks (IS, IX, SIX) let one lock table work at several sizes at once. So "many writers at once" usually means writers to different keys.[^rust]
- Versions avoid the read-write conflict; they don't break the rule. MVCC hands a reader an older version, so the reader and the writer no longer touch the same object. RCU and LMDB do the same (link the progress post's readers that never wait). Two writes to one key still exclude each other. Two-phase locking makes the second writer wait, and snapshot isolation's first-committer-wins aborts it. They differ only in when they enforce it.
- Weihl ([Commutativity-Based Concurrency Control for Abstract Data Types][weihl-commute], 1988) widens the table to any data type. Two operations may run concurrently if they commute:
  - Increments commute with each other, but not with reads. So an increment lock is compatible with other increment locks.
  - Inserts into a set commute.
  - Commutativity can depend on the result. Two withdrawals commute if both succeed with money to spare. They don't if one might be refused for lack of funds. A lock table that sees only "write versus write" misses this. Escrow puts the idea to work: see the [replication post's operation axis](/programming/replication-in-four-cells.html#operation-axis-pay-for-order-only-when-needed).
- Weihl also showed that recovery limits the table. A conflict relation that is correct with intentions lists (deferred update, applied at commit) may be wrong with undo logs (update in place), and the reverse. Neither set of constraints contains the other. So how a system undoes an abort changes how much concurrency it may allow. Link the recovery post for the two methods.
- Adya's dependency graph makes each isolation level a choice of which non-commuting pairs may race. Its edges are write-write (ww), write-read (wr), and read-write anti-dependencies (rw):
  - Serializable forbids every cycle.
  - Snapshot isolation checks write-write conflicts and lets some cycles of rw edges through. Write skew is a cycle of two rw edges: each doctor read the row the other wrote.
  - Read committed forbids only cycles of ww edges, and reads of data that is uncommitted or later aborted.
- So the third parameter from Part 2, the kind of operation, is a conflict relation. Part 3's table asks the same question at a coarser grain: does an operation's answer depend on the order of concurrent operations? If every pair commutes, replicas can apply operations in any order and still converge, which is what CRDTs do, with no coordination. If some answer depends on the order, someone must fix that order.

[^rust]: Rust's borrow checker enforces the same table at compile time, for each *place*. A function can mutably borrow two fields of one struct at once, or split a slice with `split_at_mut`, because those are separate places. An `RwLock<T>` makes the whole `T` one object, checked at run time.

### When the application needs less

- An isolation level stands in for what the application needs. Serializability coordinates on every conflict, whether or not any rule of the application depends on it.
- CALM ([Hellerstein and Alvaro][calm], CACM 2020): a program has a consistent implementation without coordination exactly when it is monotonic, meaning new input never takes back an earlier output. Adding to a set is monotonic. "This name is free" is not: a later write can make it false.
- Invariant confluence ([Bailis et al.][iconfluence], VLDB 2015) asks the same question of a database's transactions. They need coordination only if running them on separate copies, then merging, could break one of the application's invariants. "Each order points to an existing customer" needs none, as long as customers are only added, never deleted. Bailis et al. found that most of TPC-C's invariants need none.
- Whether unique IDs need coordination depends on who picks them. "Give this user the ID 5" does: two replicas can each give 5 to a different user. "Give this user some unique ID" doesn't, if each replica picks from its own part of the ID space, such as its replica ID followed by a local counter. Random UUIDs keep the same promise with high probability. Twitter's [Snowflake][snowflake] keeps it with machine numbers handed out in advance.[^ids] IDs with no gaps need coordination again, because two replicas can't both take the next number. [Brooker][brooker-nosql] counts sequences and auto-increment among the features that are "inherently scalability killers." He uses "write skew" there for load that piles onto one shard, not for the anomaly. TPC-C's order numbers must have no gaps, which is one of the two TPC-C invariants that need coordination. Bailis et al. confine it to one server: each new order works under a temporary unique ID, and takes the next number with one atomic increment just before commit.
- Escrow sits between needing coordination and not. "A balance stays at or above zero" isn't confluent in general: two concurrent debits can overdraw it. But it is while the balance is far from zero. Split the slack among the replicas, and each one debits its share alone. The [replication post's operation axis](/programming/replication-in-four-cells.html#operation-axis-pay-for-order-only-when-needed) covers escrow and its relatives.
- So the slogan has a footnote of its own: isolation needs agreement, but the application may need less than isolation. Coordination follows the invariants, not the isolation level.

[^ids]: A Snowflake ID is a time in milliseconds, then a machine number, then a counter. [Lamport's total order][lamport-clocks] (1978) has the same shape: a clock value, then the process number to break ties. Snowflake uses a physical clock instead of a logical one, so its IDs sort roughly by time, not by cause. Clocks drift, so its README promises the order only to within about a second. A later event can get a smaller ID, so these IDs can't serve as commit timestamps unless the drift is bounded, as Spanner does by waiting out its clock uncertainty before it commits. Time-ordered UUIDs (version 7) work the same way, and random ones (version 4) don't sort at all. Postgres sequences sit in between: one counter hands out increasing numbers, but a rollback never returns its number, so gaps appear and inserts don't wait for each other.

### CAS is universal, but doesn't compose

- Herlihy's universal construction: one CAS cell can host any object, including a whole transactional database. But then every transaction goes through that one object.
- Cassandra 2.0's lightweight transactions give CAS per partition. [FoundationDB: "Those are not transactions"](https://web.archive.org/web/20130914220625/http://blog.foundationdb.com/post/60455516312/those-are-not-transactions-cassandra-2-0).
- A transaction across partitions needs atomic commit across many consensus groups. That is the carving post's owner-decider commit protocol.
- Linearizability is local: it composes across objects (Herlihy and Wing). Atomicity across objects doesn't.

## Part 4: You could have invented SMR

- The universal construction is a log of consensus slots: SMR.
- Three problems that people mix up. [BFT Broadcast](/blockchain/bft-broadcast.html) covers the first two, and why they are equivalent when fewer than half the nodes fail:

  | Problem | Safety | Liveness | Who takes part |
  | --- | --- | --- | --- |
  | Broadcast | every correct node delivers the same message; if the sender is correct, it is the sender's message | every correct node delivers | a fixed set of n nodes, one sender |
  | Consensus | every correct node decides the same value, and someone proposed it | every correct node decides | a fixed set of n nodes, all propose |
  | SMR | every correct replica runs the same operations in the same order | every client's operation eventually runs | replicas, plus clients that come and go |

- Consensus decides one value among the nodes. SMR decides a log, slot after slot, and answers clients outside the group. [Decentralized Thoughts](https://decentralizedthoughts.github.io/2019-10-15-consensus-for-state-machine-replication/) states SMR's properties from the client's side and consensus's from the server's side.
- Atomic broadcast is equivalent to consensus (Chandra and Toueg, 1996).
- Consensus is the building block for the other agreement problems too. Guerraoui and Schiper's [Generic Consensus Service][generic-consensus] (FTCS 1996; IEEE TSE 2001) builds atomic commitment, group membership, view synchrony, and total order as clients of one consensus service.
- [Murat on scalable SMR](https://muratbuffalo.blogspot.com/2020/10/scalable-state-machine-replication.html).

## Epilogue: Beyond linearizability

Moved from the reads post. Possibly a footnote instead, to keep the post focused.

Linearizability treats each operation as taking effect at one instant, alone. Some objects can't be specified that way. Castañeda, Rajsbaum, and Raynal ([CACM 2022][cacm-hierarchy], [JACM 2018][jacm-interval]) relax that rule in two steps:

- **Set-linearizability:** a set of concurrent operations may take effect at the same instant, so each one sees the others. An exchanger is the classic example: two concurrent swaps trade values, which no one-at-a-time order can describe.
- **Interval-linearizability:** one operation may take effect over an interval, overlapping several others and seeing states along the way. This can specify any distributed task, such as lattice agreement.

Each level strictly contains the one before: linearizability ⊂ set-linearizability ⊂ interval-linearizability. Consistency models weaken *which state* an operation sees. This hierarchy weakens *atomicity* instead: concurrent operations may see each other. That relaxation lets some objects run [wait-free on plain read/write registers][relaxed-queues], where their linearizable versions can't. The [NETYS 2022 talk][netys-talk] introduces the hierarchy through snapshot objects.

## Open questions

- Read [arXiv 2407.01720](https://arxiv.org/pdf/2407.01720).
- Verify that the chain replication paper replicates its master with Paxos.
- Verify the escape clause in part 3: which progress condition makes "serializable read-modify-write solves consensus" precise.
- Check Abadi's exact definitions of strong write and strong partition serializable before quoting the table.
- Check that cursor stability prevents lost update in Berenson et al.'s sense, as part 2 claims.
- Check the CAC paper's exact conditions for the tier 1 ceiling: whether it assumes clients stay with one server.
- Check the grid's placement of cursor stability (one order per object, roughly) and of PSI (one order per observer, with session order).
- Find a stable link for Daudjee and Salem, "Lazy Database Replication with Snapshot Isolation" (VLDB 2006), and for Adya's thesis.
- Weihl's recovery pairing: check whether *forward* commutativity goes with intentions lists and *backward* commutativity with undo logs, before naming them. Sources: the IEEE ToC paper and "The Impact of Recovery on Concurrency Control" (MIT/LCS). The DTIC copies sit behind a bot wall.
- Check whether Crooks et al. give commit tests for repeatable read or cursor stability, before saying they "fit less neatly."
- Check that Crooks et al.'s read committed test lets a later read come from an earlier state than a previous read. The read points figure draws them in increasing order.

[cacm-hierarchy]: https://cacm.acm.org/research/a-linearizability-based-hierarchy-for-concurrent-specifications/ "A Linearizability-based Hierarchy for Concurrent Specifications"
[jacm-interval]: https://dl.acm.org/doi/10.1145/3266457 "Unifying Concurrent Objects and Distributed Tasks: Interval-Linearizability"
[relaxed-queues]: https://arxiv.org/abs/2005.05427 "Relaxed Queues and Stacks from Read/Write Operations"
[netys-talk]: https://www.youtube.com/watch?v=MbHOu5EHgsE "A Snapshot-Based Introduction to the Linearizability Hierarchy"
[bailis-lin-ser]: http://www.bailis.org/blog/linearizability-versus-serializability/ "Linearizability versus Serializability"
[ramp]: https://dl.acm.org/doi/10.1145/2588555.2588562 "Scalable Atomic Visibility with RAMP Transactions"
[calm]: https://arxiv.org/abs/1901.01930 "Keeping CALM: When Distributed Consistency Is Easy"
[iconfluence]: https://www.vldb.org/pvldb/vol8/p185-bailis.pdf "Coordination Avoidance in Database Systems"
[brooker-nosql]: https://brooker.co.za/blog/2023/01/30/nosql.html "NoSQL: The Baby and the Bathwater"
[bernstein-goodman-81]: https://dl.acm.org/doi/10.1145/356842.356846 "Concurrency Control in Distributed Database Systems"
[eswaran-predicate]: https://dl.acm.org/doi/10.1145/360363.360369 "The Notions of Consistency and Predicate Locks in a Database System"
[bhg]: https://www.microsoft.com/en-us/research/people/philbe/book/ "Concurrency Control and Recovery in Database Systems"
[gray-granularity]: https://jimgray.azurewebsites.net/papers/granularity%20of%20locks%20and%20degrees%20of%20consistency%20rj%201654.pdf "Granularity of Locks and Degrees of Consistency in a Shared Data Base"
[snowflake]: https://github.com/twitter-archive/snowflake/tree/snowflake-2010 "Snowflake: a network service for generating unique ID numbers"
[lamport-clocks]: https://lamport.azurewebsites.net/pubs/time-clocks.pdf "Time, Clocks, and the Ordering of Events in a Distributed System"
[jepsen-serializable]: https://jepsen.io/consistency/models/serializable "Jepsen: Serializability"
[jepsen-sequential]: https://jepsen.io/consistency/models/sequential "Jepsen: Sequential Consistency"
[terry-baseball]: https://dl.acm.org/doi/10.1145/2500500 "Replicated Data Consistency Explained Through Baseball"
[swtch-hwmm]: https://research.swtch.com/hwmm "Hardware Memory Models"
[berenson-critique]: https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/tr-95-51.pdf "A Critique of ANSI SQL Isolation Levels"
[abadi-iso-cons]: https://dbmsmusings.blogspot.com/2019/08/an-explanation-of-difference-between.html "An explanation of the difference between Isolation levels vs. Consistency levels"
[crdb-iso-cons]: https://www.cockroachlabs.com/blog/db-consistency-isolation-terminology/ "How to talk about consistency and isolation in distributed DBs"
[etcd-guarantees]: https://etcd.io/docs/v3.5/learning/api_guarantees/ "etcd API guarantees"
[vogels-ec]: https://www.allthingsdistributed.com/2007/12/eventually_consistent.html "Eventually Consistent"
[crooks-seeing]: https://www.cs.cornell.edu/lorenzo/papers/Crooks17Seeing.pdf "Seeing is Believing: A Client-Centric Specification of Database Isolation"
[weikum-vossen-mv]: https://db.in.tum.de/teaching/ss19/transactions/pdf/chapter5.pdf "Transactional Information Systems, Chapter 5: Multiversion Concurrency Control (slides)"
[adya-generalized]: https://www.cs.cmu.edu/~15721-f24/papers/Generalized_Isolation_Levels_Definitions.pdf "Generalized Isolation Level Definitions"
[generic-consensus]: https://gsd.di.uminho.pt/teaching/DC/2009/papers/GS98.pdf "The Generic Consensus Service"
[cac]: https://www.cs.utexas.edu/~dahlin/papers/cac-tr.pdf "Consistency, Availability, and Convergence"
[viotti-vukolic]: https://dl.acm.org/doi/10.1145/2926965 "Consistency in Non-Transactional Distributed Storage Systems"
[lamport-ipc]: https://doi.org/10.1007/BF01786227 "On Interprocess Communication, Part I: Basic Formalism"
[jepsen-phenomena]: https://jepsen.io/consistency/phenomena "Jepsen: Phenomena"
[jepsen-map]: https://jepsen.io/consistency "Jepsen: Consistency Models"
[hat]: https://www.vldb.org/pvldb/vol7/p181-bailis.pdf "Highly Available Transactions: Virtues and Limitations"
[weihl-commute]: https://doi.org/10.1109/12.9728 "Commutativity-Based Concurrency Control for Abstract Data Types"
