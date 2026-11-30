---
title:  "Why isolation needs consensus"
series: "Agreement, Part 3"
series_url: "/programming/agreement-series-intro.html"
category: programming
date:   2026-11-16
---

> This is Part 3 of a four-part [series on agreement](/programming/agreement-series-intro.html).
>
> 1. **[Progress conditions](/programming/progress-conditions.html)** — *liveness*: how much an operation depends on the scheduler, why a crash is a thread that never runs again, and why Paxos is only obstruction-free.
> 2. **[Isolation and consistency](/programming/isolation-and-consistency.html)** — *safety*: two separate axes, the anomalies each one rules out, one grid for both, and how isolation came to be defined by what clients see.
> 3. **Why isolation needs consensus** — *the price of safety*: how much liveness each rung gives up, why preventing a lost update forces consensus, and how state machine replication follows.
> 4. **[Agreeing while machines fail](/programming/agreeing-while-machines-fail.html)** — *both*: Miller's spectrum as a two-by-two grid, quorum rules that keep each cell safe, and leaders, timeouts, and hybrids that keep it live.

Two slogans sum up this post. Consistency needs overlap. Isolation needs agreement.

[Isolation and consistency](/programming/isolation-and-consistency.html) defined both axes by what a client can observe. This post crosses to the server's side and asks what each rung costs. Safety alone is free: a system that never answers never answers wrongly. So the price of a rung is the liveness it gives up, measured on the ladder from [Progress conditions](/programming/progress-conditions.html).

Coordination comes in three amounts: none, overlap, and agreement. *Overlap* means every read quorum meets every write quorum. A read that overlaps every write quorum sees the latest write, so even a linearizable register needs only a quorum. *Agreement* is overlap plus a promise. The overlap, every leader-change quorum meeting every write quorum, lets a new leader learn every past decision. The promise, to ignore older leaders, stops two leaders from deciding at once. A register needs only the overlap, because two concurrent writes don't have to exclude each other. A read-modify-write needs the promise too. That holds on one object, which is compare-and-swap, and on many, which is any isolation level that prevents lost update. Reading, then writing based on what you read, is what forces agreement. Real-time order is a separate cost, paid with a quorum round or a clock bound.

Once you have consensus, you can build any object, and the construction is state machine replication (SMR). The post ends there.

- [What each rung costs](#what-each-rung-costs)
  - [Cost doesn't follow the grid](#cost-doesnt-follow-the-grid)
- [Which objects let processes agree?](#which-objects-let-processes-agree)
- [Linearizable is not consensus](#linearizable-is-not-consensus)
- [Isolation forces consensus](#isolation-forces-consensus)
- [Conflicts are pairs that don't commute](#conflicts-are-pairs-that-dont-commute)
- [When the application needs less](#when-the-application-needs-less)
- [CAS is universal, but doesn't compose](#cas-is-universal-but-doesnt-compose)
- [You could have invented SMR](#you-could-have-invented-smr)

## What each rung costs

Every level falls into one of three tiers. Each tier keeps less liveness than the one above it:

| Tier | Needs | Liveness it keeps | Levels |
| --- | --- | --- | --- |
| No coordination | nothing | every live node answers, under any partition (total availability) | read uncommitted, read committed, monotonic atomic view, monotonic reads, monotonic writes, writes follow reads; with sticky sessions: causal, PRAM, read your writes |
| Quorum, no consensus | a majority | wait-free while a majority is alive, even in a fully asynchronous network | sequential and linearizable registers (ABD) |
| Consensus | a majority plus partial synchrony or randomness | terminates under partial synchrony, or with probability 1 using randomness; in a fully asynchronous network, obstruction-free at best | cursor stability,[^cursor] repeatable read, snapshot isolation, serializable, strict serializable; any read-modify-write object |

[^cursor]: Cursor stability prevents a lost update only for writes made through a cursor, which [Berenson et al.][berenson-critique] call P4C. A general lost update is still sometimes possible. That is enough to put it in this tier: a write through a cursor is a compare-and-swap on the cursor's row.

The [series intro](/programming/agreement-series-intro.html#the-map) draws the levels on the left of its map, colored by Jepsen's availability classes:

![Left: isolation and consistency levels, colored by availability. Right: when consensus is possible, by failure model and network timing](/assets/agreement-series/data-systems-vs-consensus.png)

Blue is totally available. Orange is sticky available: a client must keep talking to the same server. Pink is unavailable. The tiers split pink in two. Linearizable and sequential registers need only a quorum. Every pink isolation level prevents lost update, so it needs consensus.

**No coordination.** Every node answers on its own. This tier has a ceiling. Mahajan, Alvisi, and Dahlin ([Consistency, Availability, and Convergence][cac], 2011) proved that no model stronger than *real-time causal* can be provided when every read and write must complete "regardless of which messages are lost," and replicas must converge whenever they can hear from each other. Their model runs each client's operations at one node, one at a time, so its sessions are sticky by construction. So causal tops this tier, for clients that stay with one server. This tier is also where CALM and invariant confluence live ([below](#when-the-application-needs-less)), and where [carving's](/programming/carving-a-database-at-its-joints.html) no-decider designs sit.

**Why read your writes needs a sticky session.** Three of the four [session guarantees](/programming/isolation-and-consistency.html#session-guarantees) need no stickiness. [Bailis et al.][hat] give them one mechanism: a server holds back each new write "until each write's respective dependencies are visible on all replicas." Every server then shows at least what any client has already seen, so a client that switches servers never sees time go backwards. A server can always answer with what it has, so no client waits. That trick fails for a client's own writes. During a partition, a write may never reach every replica, so it would stay hidden from its own writer. If the client then reaches a server on the other side, that server must stall or answer without the write. Staying with the server that took the write avoids the problem. The client can also be that server. Bailis et al. note that a client "may choose to become sticky available by acting as a server itself," for example by caching its own reads and writes. The session tokens in [Database caches](/programming/db-caches.html#fresh-enough-for-this-client) go halfway. The client carries a log position, not the data, so any server can tell whether it has the client's writes. A server that doesn't must still wait, or send the client elsewhere. PRAM and causal include read your writes, so they need stickiness too.

**Quorum, no consensus.** [ABD][abd] (Attiya, Bar-Noy, and Dolev) builds a linearizable register from messages, as long as a majority of nodes is alive. Each operation talks to a majority, and any two majorities overlap. The reverse holds too: registers can carry messages. So message passing with a majority alive has exactly the power of [shared registers][shared-register]. Sequential consistency needs no consensus either, but under a partition it still needs a quorum.

**Consensus.** The [FLP result][flp] says no deterministic protocol can always reach consensus in an asynchronous network if even one node may crash. So this tier can't be wait-free. To terminate, it needs a leader with partial synchrony, or randomness. Without either, the best it can promise is obstruction-freedom: an operation that runs alone for long enough finishes. Single-decree Paxos is exactly that, as [Progress conditions](/programming/progress-conditions.html#5-consensus-is-obstruction-free-a-leader-buys-the-rest) explains.

CAP and FLP split these tiers by failure model. CAP allows a partition of any size, so every live node must answer on its own. FLP allows a minority of crashes. ABD sits between them: impossible under CAP's model, fine under FLP's. Both ask for liveness, just different amounts of it. [Brooker][brooker-availability] makes the same distinction between availability and liveness.

### Cost doesn't follow the grid

Color [the grid](/programming/isolation-and-consistency.html#one-grid-instead-of-the-jepsen-chart) by tier, and the colors cut across its rows and columns:

- A linearizable register and a linearizable compare-and-swap share a cell. The register needs a quorum, and the compare-and-swap needs consensus.
- Cursor stability and read committed sit one column apart. Only cursor stability prevents a lost update, so only it needs consensus.
- Rows don't cost the same in every column. Real time on top of one total order costs a quorum round, but real-time causal stays totally available.

What predicts the tier is a third parameter: the kind of operation. Is it a blind write and a read, or a read-modify-write? Every consistency model is a model of some object type, and the Jepsen chart assumes read/write registers. The rest of this post shows why this third parameter decides the cost.

## Which objects let processes agree?

A shared object is a data structure that concurrent processes use to communicate. The question this section asks is the same in shared memory and in message passing: which objects let processes agree?

![image](/assets/agreement-series/shared-mem-vs-ipc.png)

Shared memory is itself a spectrum. At one end is one machine with coherent caches. Next comes NUMA, where locks still work but cost more across nodes. Then come domains without coherence, where locks stop working and you need messages. At the far end is distributed memory, with no shared address space at all.

A hardware compare-and-swap (CAS) feels like magic from the far end. It is wait-free for threads, because the cache-coherence protocol underneath is synchronous: it never waits on a thread that might crash. [Progress conditions](/programming/progress-conditions.html#4-wait-free-for-whom) makes the same point about ZooKeeper. Message passing has no such layer, so it has to build one. ABD and consensus are how.

![image](/assets/agreement-series/consensus-number.png)

[Herlihy][herlihy-waitfree] (1991) ranked objects by their *consensus number*: the largest number of processes that can reach consensus with the object, wait-free. Read/write registers have consensus number 1. Test-and-set, fetch-and-add, swap, queues, and stacks have 2. CAS has ∞. An object with a higher number can't be built wait-free from objects with lower ones.

The count is of *wait-free* solutions, and that matters. A mutex solves consensus easily, but not wait-free: if the holder crashes, everyone else waits forever. So a lock adds nothing to the registers it is built from.

FLP is the message-passing face of a shared-memory result. Loui and Abu-Amara (1987) proved that registers can't solve consensus, even if only one process may crash. Message passing with a majority alive is as strong as registers, as the [quorum tier](#what-each-rung-costs) showed. So the two results are one theorem in two models.

Does message passing have a consensus number? Effectively 1, with a majority alive. To go higher, you add power: a failure detector, such as Ω, which eventually names a leader that stays up, or timing assumptions. [Progress conditions](/programming/progress-conditions.html#5-consensus-is-obstruction-free-a-leader-buys-the-rest) covers Ω. When people say "consensus" loosely, they mean consensus number ∞.

## Linearizable is not consensus

Linearizability is a correctness condition, not an object. It says each operation seems to take effect at one instant between its call and its return. The object type decides whether you need consensus. A linearizable register needs none. A linearizable CAS does.

[Bailis][bailis-lin-ser] sorts the two classic conditions by how many objects and operations they cover: linearizability is one operation on one object, and serializability is many operations on many objects. But those counts depend on the level you look at. A write to a 100 MiB file is one operation on one file, or thousands of writes to thousands of pages. The split that decides consensus is a different one: does an operation's answer depend on the order of concurrent operations?

| | One object | Many objects |
| --- | --- | --- |
| Blind writes and reads | linearizable register: a quorum, no consensus ([ABD][abd]) | read atomic: no coordination at all ([RAMP][ramp]) |
| Read-modify-write | compare-and-swap: consensus | snapshot isolation, serializable: consensus |

Atomic writes to many objects need no consensus. RAMP makes a write to many partitions visible all at once, without coordination. What forces consensus is reading, then writing based on what you read. So serializability is CAS generalized to many objects. A transaction is a read-modify-write on the whole database, and a CAS is a transaction on one object.

The two rows can share one object. [Gryff][gryff] runs reads and writes as an ABD register, and read-modify-writes through consensus. [Agreeing while machines fail](/programming/agreeing-while-machines-fail.html#operation-axis-pay-for-order-only-when-needed) covers how.

Some designs seem to dodge consensus, but only move it. [Chain replication][chain] sends every update through the head, which orders them. That is SMR, so it can do CAS. The consensus sits in the master that decides who is in the chain. The paper's prototype replicates that master with Paxos. Murat Demirbas asks the same question of several designs in ["Is this consensus?"][murat-consensus].

## Isolation forces consensus

Preventing a lost update makes an increment atomic. That is fetch-and-add, with consensus number 2. A conditional write, "set x only if it still holds what I read," is CAS, with consensus number ∞. Every isolation level from cursor stability up prevents lost update, so each one can host a CAS.

Here is the reduction. Give each of n processes one transaction: if cell X is empty, write my value into X; then read X. Run them under any level that prevents lost update. The first transaction to commit writes its value. Every later one finds X full and reads that value. So every process decides the same value, and someone proposed it. That is consensus.

Two conditions make it work. Every transaction must commit, and it must commit without waiting on processes that may have crashed. So a fault-tolerant system that commits every read-modify-write transaction wait-free has solved wait-free consensus. Registers can't do that, and neither can an asynchronous network.

The only escape is to abort. If two transactions both find X empty, the system may abort one, and it may keep aborting under contention. That gives up exactly the liveness that consensus can't have. Herlihy, Luchangco, and Moir ([2003][hlm-obstruction]) show how little is left once you give it up:

> One can solve obstruction-free consensus using only read/write registers by derandomizing randomized wait-free consensus algorithms.

So "isolation needs consensus" has a precise meaning. A system that prevents lost update can't commit transactions wait-free. It can commit a transaction that runs alone, from registers or a quorum. To commit under contention, it needs what consensus needs: a leader with partial synchrony, or randomness.

People still ask for strict serializability without consensus. Each candidate hides consensus somewhere:

- **Primary-backup** hides it in failover and membership. Someone must agree on who the new primary is.
- **Leases** hide it in clocks plus an election.
- **Quorum replication** gives only registers, as ABD shows.
- **Timestamp ordering** gives each item one owner that checks every conflict on it. Replicating that owner needs consensus.

Strictness, real-time order on top of serializability, is a separate cost. A system pays for it with clocks and a commit wait, as Spanner does, with a timestamp oracle, or with a leader. [Making reads go brrrr](/programming/making-reads-go-brr.html#both-axes-at-once) covers how real systems pay. [Abadi][abadi-newsql] (2018) covers clock-based systems that fall short of strict.

## Conflicts are pairs that don't commute

Two operations conflict only if they touch the same object and their order changes the result. "Readers xor writer" is this rule for the simplest pair of operations:

| | Read | Write |
| --- | --- | --- |
| **Read** | commute | conflict |
| **Write** | conflict | conflict |

The size of "the same object" is a choice. A database locks a row, a page, a table, or a predicate. Predicate locks are how it stops phantoms. Intention locks (IS, IX, SIX) let one lock table work at several sizes at once. So "many writers at once" usually means writers to different keys.[^rust]

[^rust]: Rust's borrow checker enforces the same table at compile time, for each *place*. A function can mutably borrow two fields of one struct at once, or split a slice with `split_at_mut`, because those are separate places. An `RwLock<T>` makes the whole `T` one object, checked at run time.

Versions avoid the read-write conflict. They don't break the rule. MVCC hands a reader an older version, so the reader and the writer no longer touch the same object. RCU and LMDB do the same, as [Progress conditions](/programming/progress-conditions.html#6-readers-that-never-wait) shows. Two writes to one key still exclude each other. Two-phase locking makes the second writer wait, and snapshot isolation's first-committer-wins aborts it. They differ only in when they enforce the rule.

Weihl ([Commutativity-Based Concurrency Control for Abstract Data Types][weihl-commute], 1988) widens the table to any data type. Two operations may run concurrently if they commute:

- Increments commute with each other, but not with reads. So an increment lock is compatible with other increment locks.
- Inserts into a set commute.
- Commutativity can depend on the result. Two withdrawals commute if both succeed with money to spare. They don't if one might be refused for lack of funds. A lock table that sees only "write versus write" misses this. Escrow puts the idea to work, as [Agreeing while machines fail](/programming/agreeing-while-machines-fail.html#operation-axis-pay-for-order-only-when-needed) shows.

Weihl also showed that recovery limits the table. A conflict relation that is correct when updates are deferred to commit, with intentions lists, may be wrong when updates happen in place, with undo logs. The reverse holds too, and neither set of constraints contains the other. So how a system undoes an abort changes how much concurrency it may allow. [What survives a crash](/programming/what-survives-a-crash.html#undo-log-or-old-versions-in-place) covers the two ways to undo.

Adya's dependency graph makes each isolation level a choice of which non-commuting pairs may race. Its edges are write-write, write-read, and read-write (anti-dependencies). Serializable forbids every cycle. Snapshot isolation checks write-write conflicts and lets some cycles of read-write edges through. Write skew is a cycle of two read-write edges: each doctor read the row the other wrote. Read committed forbids only cycles of write-write and write-read edges, and reads of data that is uncommitted or later aborted. [Isolation and consistency](/programming/isolation-and-consistency.html#three-families-of-definitions) lists the cycles each level forbids.

So the third parameter, the kind of operation, is a conflict relation. The table in [Linearizable is not consensus](#linearizable-is-not-consensus) asks the same question at a coarser grain: does an operation's answer depend on the order of concurrent operations? If every pair commutes, replicas can apply operations in any order and still converge. That is what CRDTs do, with no coordination. If some answer depends on the order, someone must fix that order.

## When the application needs less

An isolation level stands in for what the application needs. Serializability coordinates on every conflict, whether or not any rule of the application depends on it.

CALM ([Hellerstein and Alvaro][calm], CACM 2020) says a program has a consistent implementation without coordination exactly when it is *monotonic*: new input never takes back an earlier output. Adding to a set is monotonic. "This name is free" is not, because a later write can make it false.

CALM's promise is *confluence*,[^confluence] and it differs from the convergence that CRDTs promise. [Helland][helland-con] (2021), following Alvaro, separates the two. Convergence is about state: replicas that have seen the same updates hold the same value. Confluence is about outputs: a program gives the same outputs for every order of its inputs. A converged store can still feed a program whose output depends on order. Two replicas of a counter agree once every increment arrives. But a reader that asks "is it below 10?" before then can get yes from one replica and no from the other. "Is it at least 10?" is safe: once true, it stays true.

[^confluence]: A confluence is where two rivers flow together. The term comes from term rewriting, where it is also called the Church–Rosser property: when a term can be rewritten in two different ways, both paths can always be continued until they meet at a common term. Alvaro's diverging paths are the different orders in which inputs arrive, and they must flow back to the same outputs. Bailis's invariant confluence uses the same picture: two copies diverge, and merging them always gives back a state where the invariants hold.

A non-monotonic question can still be answered once its input is *sealed*: no more inputs will arrive.[^seal] Once every writer has promised to add no more names, "this name is free" stays true. Sealing doesn't remove coordination. It batches it: the writers agree once that a set is complete, and every question about the set afterward is free.

[^seal]: Stream processors use the same idea. A *punctuation* is a producer's promise to send no more messages for some part of a stream, and [Blazes][blazes] (Alvaro et al., 2013) uses seals of this kind to avoid global coordination in Storm and Bloom programs. A *watermark* in [the Dataflow model][dataflow] (Akidau et al., VLDB 2015) seals event time: no more events before time t will arrive, so a window that ends before t can emit its final count. A perfect watermark is a true seal, and waiting for it costs latency. A heuristic watermark is a guess. When late data proves it wrong, the window fires again and can retract what it emitted, which is exactly what a monotonic program never has to do.

Invariant confluence ([Bailis et al.][iconfluence], VLDB 2015) asks the same question of a database's transactions. They need coordination only if running them on separate copies and then merging could break one of the application's invariants. "Each order points to an existing customer" needs none, as long as customers are only added, never deleted. Bailis et al. found that most of TPC-C's invariants need none.

Whether unique IDs need coordination depends on who picks them. "Give this user the ID 5" does: two replicas can each give 5 to a different user. "Give this user some unique ID" doesn't, if each replica picks from its own part of the ID space, such as its replica ID followed by a local counter. Random UUIDs keep the same promise with high probability. Twitter's [Snowflake][snowflake] keeps it with machine numbers handed out in advance.[^ids] IDs with no gaps need coordination again, because two replicas can't both take the next number. [Brooker][brooker-nosql] counts sequences and auto-increment among the features that are "inherently scalability killers."[^brooker-skew] TPC-C's order numbers must have no gaps, which makes them one of the two TPC-C invariants that need coordination. Bailis et al. confine it to one server. Each new order works under a temporary unique ID, and takes the next number with one atomic increment just before commit.

[^ids]: A Snowflake ID is a time in milliseconds, then a machine number, then a counter. [Lamport's total order][lamport-clocks] (1978) has the same shape: a clock value, then the process number to break ties. Snowflake uses a physical clock instead of a logical one, so its IDs sort roughly by time, not by cause. Clocks drift, so its README promises the order only to within about a second. A later event can get a smaller ID, so these IDs can't serve as commit timestamps unless the drift is bounded, as Spanner does by waiting out its clock uncertainty before it commits. Time-ordered UUIDs (version 7) work the same way, and random ones (version 4) don't sort at all. Postgres sequences sit in between. One counter hands out increasing numbers, but a rollback never returns its number, so gaps appear and inserts don't wait for each other.

[^brooker-skew]: Brooker uses "write skew" in that post for load that piles onto one shard, not for the anomaly.

Escrow sits between needing coordination and not. "A balance stays at or above zero" isn't confluent in general: two concurrent debits can overdraw it. But it is while the balance is far from zero. Split the slack among the replicas, and each one debits its share alone. [Agreeing while machines fail](/programming/agreeing-while-machines-fail.html#operation-axis-pay-for-order-only-when-needed) covers escrow and its relatives.

So the slogan has a footnote of its own. Isolation needs agreement, but the application may need less than isolation. Coordination follows the invariants, not the isolation level.

## CAS is universal, but doesn't compose

Herlihy's *universal construction* shows that one CAS cell can host any object, including a whole transactional database. But then every transaction goes through that one cell.

Real systems split the data, and then CAS stops composing. Cassandra 2.0's lightweight transactions give a CAS on each partition, through Paxos. FoundationDB's response was blunt: ["Those are not transactions"][fdb-not-transactions]. A CAS on one partition can't make a change to two partitions atomic. A transaction across partitions needs an atomic commit across many consensus groups. That is the owner-decider commit protocol in [Carving a database at its joints](/programming/carving-a-database-at-its-joints.html).

The contrast with linearizability is sharp. Linearizability is *local*: if each object is linearizable, so is the whole system (Herlihy and Wing). Atomicity across objects is not local. Two linearizable CAS cells don't make a two-cell CAS.

## You could have invented SMR

Start from the universal construction. To apply an operation, a process reads the current state, computes the new state, and installs it with one CAS. If another process got there first, the CAS fails, and the process retries on the new state. Message passing has no CAS cell, but consensus can play its part. Each round of consensus picks one proposal, so it can pick which operation goes next.

One consensus instance decides one value, once. An object needs a sequence of decisions. So use a sequence of instances, a log of *slots*, where slot i decides the i-th operation. Agree on operations, not on states. Every replica starts in the same state and applies the decided operations in slot order. If each operation is deterministic, every replica passes through the same states. That is state machine replication. [Lamport][lamport-clocks] sketched it in 1978, and [Schneider][schneider-smr] (1990) wrote the standard tutorial.

Three problems in this neighborhood often get mixed up. [BFT Broadcast](/blockchain/bft-broadcast.html) covers the first two, and why they are equivalent when fewer than half the nodes fail:

| Problem | Safety | Liveness | Who takes part |
| --- | --- | --- | --- |
| Broadcast | every correct node delivers the same message; if the sender is correct, it is the sender's message | every correct node delivers | a fixed set of n nodes, one sender |
| Consensus | every correct node decides the same value, and someone proposed it | every correct node decides | a fixed set of n nodes, all propose |
| SMR | every correct replica runs the same operations in the same order | every client's operation eventually runs | replicas, plus clients that come and go |

Consensus decides one value among the nodes. SMR decides a log, slot after slot, and answers clients outside the group. [Decentralized Thoughts][dt-smr] states SMR's properties from the client's side, and consensus's from the server's side. *Atomic broadcast*, which delivers every message to every node in the same order, is SMR's log under another name. Chandra and Toueg (1996) proved it equivalent to consensus.

Clients add one problem of their own. A client that times out sends its operation again, and the log may now hold it twice. So each client numbers its operations, and replicas skip a number they have already applied. With that, every operation takes effect exactly once, and a linearizable object appears.[^beyond]

[^beyond]: Linearizability treats each operation as taking effect at one instant, alone, and some objects can't be specified that way. Castañeda, Rajsbaum, and Raynal ([CACM 2022][cacm-hierarchy], [JACM 2018][jacm-interval]) relax that rule in two steps. *Set-linearizability* lets a set of concurrent operations take effect at the same instant, so each one sees the others. An exchanger is the classic example: two concurrent swaps trade values, which no one-at-a-time order can describe. *Interval-linearizability* lets one operation take effect over an interval, overlapping several others and seeing states along the way, which can specify any distributed task. Each level strictly contains the one before. Consistency models weaken *which state* an operation sees, and this hierarchy weakens *atomicity* instead. That relaxation lets some objects run [wait-free on plain read/write registers][relaxed-queues], where their linearizable versions can't. It matters for SMR too. Hauck and Heß ([2024][hauck-hess]) argue that linearizability is too strict to judge SMR by, because it can't describe conditional waits, data flowing both ways between concurrent calls, or nested calls. They propose interval-linearizability instead. The [NETYS 2022 talk][netys-talk] introduces the hierarchy through snapshot objects.

Consensus is the building block for the other agreement problems too. Guerraoui and Schiper's [Generic Consensus Service][generic-consensus] (FTCS 1996; IEEE TSE 2001) builds atomic commitment, group membership, view synchrony, and total order as clients of one consensus service.

A full round of consensus for every slot is slow. A stable leader makes most slots one round, and that, plus what happens when the leader fails, is where [Agreeing while machines fail](/programming/agreeing-while-machines-fail.html) picks up. Murat Demirbas surveys how far SMR scales in ["Scalable state machine replication"][murat-scalable].

## References <!-- omit in toc -->

1. [Wait-Free Synchronization][herlihy-waitfree] — Herlihy, TOPLAS 1991; consensus numbers and the universal construction
2. [Impossibility of Distributed Consensus with One Faulty Process][flp] — Fischer, Lynch, Paterson, JACM 1985; no deterministic consensus in an asynchronous network with one crash
3. [Sharing Memory Robustly in Message-Passing Systems][abd] — Attiya, Bar-Noy, Dolev, JACM 1995; a register from messages, with a majority alive
4. [Highly Available Transactions][hat] — Bailis et al., VLDB 2014; which levels stay available under partition
5. [Consistency, Availability, and Convergence][cac] — Mahajan, Alvisi, Dahlin, 2011; real-time causal is the strongest always-available model
6. [Obstruction-Free Synchronization][hlm-obstruction] — Herlihy, Luchangco, Moir, ICDCS 2003; obstruction-free consensus from registers alone
7. [Commutativity-Based Concurrency Control for Abstract Data Types][weihl-commute] — Weihl, IEEE ToC 1988; conflicts as operations that don't commute
8. [Keeping CALM][calm] — Hellerstein, Alvaro, CACM 2020; monotonic programs need no coordination
9. [Coordination Avoidance in Database Systems][iconfluence] — Bailis et al., VLDB 2015; invariant confluence
10. [Implementing Fault-Tolerant Services Using the State Machine Approach][schneider-smr] — Schneider, ACM Computing Surveys 1990; the SMR tutorial
11. [Don't Get Stuck in the "Con" Game (V2)][helland-con] — Helland, 2021; consistency, convergence, confluence, and sealing
12. [Blazes: Coordination Analysis for Distributed Programs][blazes] — Alvaro, Conway, Hellerstein, Maier, 2013; seals as punctuations that replace global coordination
13. [The Dataflow Model][dataflow] — Akidau et al., VLDB 2015; windows, watermarks, triggers, and retractions

[berenson-critique]: https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/tr-95-51.pdf "A Critique of ANSI SQL Isolation Levels"
[cac]: https://www.cs.utexas.edu/~dahlin/papers/cac-tr.pdf "Consistency, Availability, and Convergence"
[hat]: https://www.vldb.org/pvldb/vol7/p181-bailis.pdf "Highly Available Transactions: Virtues and Limitations"
[abd]: https://dl.acm.org/doi/10.1145/200836.200869 "Sharing Memory Robustly in Message-Passing Systems"
[shared-register]: https://en.wikipedia.org/wiki/Shared_register "Shared register"
[flp]: https://doi.org/10.1145/3149.214121 "Impossibility of Distributed Consensus with One Faulty Process"
[brooker-availability]: https://brooker.co.za/blog/2018/02/25/availability-liveness.html "Availability and availability"
[herlihy-waitfree]: https://doi.org/10.1145/114005.102808 "Wait-Free Synchronization"
[bailis-lin-ser]: http://www.bailis.org/blog/linearizability-versus-serializability/ "Linearizability versus Serializability"
[ramp]: https://dl.acm.org/doi/10.1145/2588555.2588562 "Scalable Atomic Visibility with RAMP Transactions"
[gryff]: https://www.usenix.org/conference/nsdi20/presentation/burke "Gryff: Unifying Consensus and Shared Registers"
[chain]: https://www.usenix.org/legacy/event/osdi04/tech/full_papers/renesse/renesse.pdf "Chain Replication for Supporting High Throughput and Availability"
[murat-consensus]: https://muratbuffalo.blogspot.com/2019/06/is-this-consensus.html "Is this consensus?"
[hlm-obstruction]: https://cs.brown.edu/people/mph/HerlihyLM03/main.pdf "Obstruction-Free Synchronization: Double-Ended Queues as an Example"
[abadi-newsql]: https://dbmsmusings.blogspot.com/2018/09/newsql-database-systems-are-failing-to.html "NewSQL database systems are failing to guarantee consistency, and I blame Spanner"
[weihl-commute]: https://doi.org/10.1109/12.9728 "Commutativity-Based Concurrency Control for Abstract Data Types"
[calm]: https://arxiv.org/abs/1901.01930 "Keeping CALM: When Distributed Consistency Is Easy"
[iconfluence]: https://www.vldb.org/pvldb/vol8/p185-bailis.pdf "Coordination Avoidance in Database Systems"
[helland-con]: https://pathelland.substack.com/p/dont-get-stuck-in-the-con-game-v2 "Don't Get Stuck in the \"Con\" Game (V2)"
[blazes]: https://arxiv.org/abs/1309.3324 "Blazes: Coordination Analysis for Distributed Programs"
[dataflow]: https://www.vldb.org/pvldb/vol8/p1792-Akidau.pdf "The Dataflow Model: A Practical Approach to Balancing Correctness, Latency, and Cost in Massive-Scale, Unbounded, Out-of-Order Data Processing"
[snowflake]: https://github.com/twitter-archive/snowflake/tree/snowflake-2010 "Snowflake: a network service for generating unique ID numbers"
[lamport-clocks]: https://lamport.azurewebsites.net/pubs/time-clocks.pdf "Time, Clocks, and the Ordering of Events in a Distributed System"
[brooker-nosql]: https://brooker.co.za/blog/2023/01/30/nosql.html "NoSQL: The Baby and the Bathwater"
[fdb-not-transactions]: https://web.archive.org/web/20130914220625/http://blog.foundationdb.com/post/60455516312/those-are-not-transactions-cassandra-2-0 "Those are not transactions (Cassandra 2.0)"
[schneider-smr]: https://www.cs.cornell.edu/fbs/publications/SMSurvey.pdf "Implementing Fault-Tolerant Services Using the State Machine Approach: A Tutorial"
[dt-smr]: https://decentralizedthoughts.github.io/2019-10-15-consensus-for-state-machine-replication/ "Consensus for State Machine Replication"
[cacm-hierarchy]: https://cacm.acm.org/research/a-linearizability-based-hierarchy-for-concurrent-specifications/ "A Linearizability-based Hierarchy for Concurrent Specifications"
[jacm-interval]: https://dl.acm.org/doi/10.1145/3266457 "Unifying Concurrent Objects and Distributed Tasks: Interval-Linearizability"
[relaxed-queues]: https://arxiv.org/abs/2005.05427 "Relaxed Queues and Stacks from Read/Write Operations"
[hauck-hess]: https://arxiv.org/abs/2407.01720 "Linearizability and State-Machine Replication: Is it a match?"
[netys-talk]: https://www.youtube.com/watch?v=MbHOu5EHgsE "A Snapshot-Based Introduction to the Linearizability Hierarchy"
[generic-consensus]: https://gsd.di.uminho.pt/teaching/DC/2009/papers/GS98.pdf "The Generic Consensus Service"
[murat-scalable]: https://muratbuffalo.blogspot.com/2020/10/scalable-state-machine-replication.html "Scalable state machine replication"

## Footnotes <!-- omit in toc -->
