---
title:  "Agreeing while machines fail"
series: "Agreement, Part 4"
series_url: "/programming/agreement-series-intro.html"
category: programming
date:   2026-11-17
---

> This is Part 4 of a four-part [series on agreement](/programming/agreement-series-intro.html).
>
> 1. **[Progress conditions](/programming/progress-conditions.html)** — *liveness*: how much an operation depends on the scheduler, why a crash is a thread that never runs again, and why Paxos is only obstruction-free.
> 2. **[Isolation and consistency](/programming/isolation-and-consistency.html)** — *safety*: two separate axes, the anomalies each one rules out, one grid for both, and how isolation came to be defined by what clients see.
> 3. **[Why isolation needs consensus](/programming/why-isolation-needs-consensus.html)** — *the price of safety*: how much liveness each rung gives up, why preventing a lost update forces consensus, and how state machine replication follows.
> 4. **Agreeing while machines fail** — *both*: Miller's spectrum as a two-by-two grid, quorum rules that keep each cell safe, and leaders, timeouts, and hybrids that keep it live.

The first three parts of this series took correctness apart. [Progress conditions](/programming/progress-conditions.html) covered liveness: whether an operation finishes. [Isolation and consistency](/programming/isolation-and-consistency.html) covered safety: what an operation may return. [Why isolation needs consensus](/programming/why-isolation-needs-consensus.html) covered what safety costs, and ended on state machine replication: a log of consensus slots that every replica applies in order. This post asks how a replica group keeps agreeing on that log while its machines fail. It needs safety and liveness at once, and gets them from different places. Quorum intersection keeps every path safe, whatever fails.[^independent] Masking failures, electing a leader, or using randomness keeps the group live.

[^independent]: Whatever fails within the failure model: at most f of n replicas, each failing on its own. Every f-of-n bound assumes that faults are independent. A bug that runs on every replica, or a config pushed to all of them, fails them together, and replication copies the mistake instead of masking it. [Who fails?](/programming/who-fails.html) covers the defenses those faults need, in time and in space.

Alex Miller has a complaint: every discussion of replication is about Raft. In [Data Replication Design Spectrum][miller-spectrum], he places replication algorithms on one axis, by how they handle a failure. At one end, quorums *mask* it: the survivors carry on. At the other end, reconfiguration *detects* it: the group stops, swaps out the failed node, and resumes. Raft sits in between. Its followers mask failures, but its leader's failure must be detected. So his axis measures liveness: a design that masks a failure keeps answering, and one that detects it stalls until a timeout fires.

I agree with most of his argument. This post redraws his axis as a two-by-two grid. The grid shows why his spectrum has exactly three points, where consensus hides in each design, and how the best recent protocols move between cells: a fast path for the common case, and a fallback that is always correct.

This post looks inside one replica group. [Carving a database at its joints](/programming/carving-a-database-at-its-joints.html) treats each group as one decider, and asks which group settles each conflict. Here the question is how that group keeps working when its machines fail. Every replica group answers four questions:

1. **What crosses to the replicas?** Pages, rows, or whole transactions. Carving calls this the replication joint.[^joint]
2. **Who orders the writes?** One leader, or none. Without a leader, each write runs its own consensus, or carries a timestamp.
3. **How many copies must hold a write before it commits?** Out of N copies, primary included, that number is the *write quorum*, which Flexible Paxos calls Q2.[^hold]
4. **Which failures stall the group until someone detects them?** This one isn't a choice. It follows from the two before it.

The second and third questions make the grid in [Four cells](#four-cells), and the fourth falls out of it. [Three quorums, two rules](#three-quorums-two-rules) shows which write quorums are safe.

[^joint]: The choice is mostly separate from the protocol that ships it:

    | Design | Ships | Protocol |
    | --- | --- | --- |
    | Postgres | physical log (WAL) | primary-backup, asynchronous or synchronous |
    | Neon safekeepers | physical log (WAL) | Paxos |
    | Aurora | physical log (redo) | one writer, four of six copies |
    | CockroachDB | key-value writes | Raft |
    | MySQL Group Replication | logical log (binlog) | Paxos |
    | Calvin | transaction inputs | Paxos |

    The [operation axis](#operation-axis-pay-for-order-only-when-needed) is the one place where the two meet.

[^hold]: "Hold" has levels too. A replica can acknowledge a write once it has received it, flushed it to disk, or applied it. Postgres lets you choose with `synchronous_commit` (`remote_write`, `on`, or `remote_apply`). A write held only in memory is lost if every copy fails at once, as [Who fails?](/programming/who-fails.html) shows with Kafka. And only an applied write is visible to a read on that replica, which [Making reads go brrrr](/programming/making-reads-go-brr.html) uses for read-your-writes.

- [Miller's spectrum](#millers-spectrum)
- [Four cells](#four-cells)
- [Where consensus runs](#where-consensus-runs)
- [Three quorums, two rules](#three-quorums-two-rules)
- [The bottom-left cell: register or consensus](#the-bottom-left-cell-register-or-consensus)
- [Fast paths and fallbacks](#fast-paths-and-fallbacks)
  - [Operation axis: pay for order only when needed](#operation-axis-pay-for-order-only-when-needed)
  - [Leader axis: the leader as a hint](#leader-axis-the-leader-as-a-hint)
  - [Quorum axis: a bigger quorum for fewer rounds](#quorum-axis-a-bigger-quorum-for-fewer-rounds)
  - [The limits each hybrid works around](#the-limits-each-hybrid-works-around)
- [How a hybrid switches](#how-a-hybrid-switches)
- [Choosing a cell](#choosing-a-cell)

## Miller's spectrum

Miller sorts replication into three classes:

- **Quorums:** losing any member is tolerated, and replication carries on. Cassandra, ABD, and leaderless Paxos work this way.
- **Reconfiguration:** every write goes to every replica. On a failure, replication halts until the failed node is replaced. Chain replication, PacificA, Kafka, and FoundationDB work this way.
- **Leadered consensus:** Raft and Multi-Paxos. "The followers act like quorum replication, but having a leader bumps it one tick towards reconfiguration."

His follow-up talk, [Enough With All The Raft][miller-raft], makes two points I fully agree with.

**Leader election is reconfiguration.** When a Raft leader dies, request processing halts, a timeout fires, an election runs, and requests resume. When a replica dies under reconfiguration, the same thing happens. In Miller's words: "It's literally the same diagram. I just deleted some nodes." If one bothers you, so should the other.

**Availability is a latency target.** A request is unavailable when it takes longer than its deadline. If failover finishes inside the deadline, nothing went down. In his later talk, [Please Implement A Quorum Database][miller-quorum], he puts it more bluntly: "availability is just a latency SLO."

This is a different property from CAP's availability. CAP asks only that every request eventually gets an answer, however late. That is liveness: no finite wait refutes it. A deadline makes it safety: one slow request refutes it. Raft and leaderless Paxos tie on CAP's version, because both answer once an election or a retry finishes. They differ on the deadline version. Raft misses any deadline shorter than its election timeout, and a quorum that masks the failure doesn't. That is why CAP can't rank designs that all choose consistency, and Miller's axis can. [Brooker][brooker-availability] draws the same line between the two meanings of availability.

He ends with two rules:

> Use Quorums or Raft if you can't have any other supporting service to help with group membership.
> Use Reconfiguration or Raft if you must handle high, single-item contention.

I differ on two points, and the rest of the post builds on them.

1. **Raft's advantage is not on Miller's metrics.** He compares storage, bandwidth, round trips, and unavailability, and Raft never wins. But Raft gives each group one total order. Any replica can take a local snapshot, a lagging replica catches up on only what it missed, and read-modify-write is easy. His quorum talk lists exactly these as its wishlist for leaderless designs. Reconfiguration gets the same order from its primary, which is why his second rule pairs it with Raft.
2. **Reconfiguration doesn't avoid consensus; it moves it.** Its data path needs no consensus, but membership changes do. They go to a separate service. [Brooker][brooker-scaling] calls this *leveraged coordination*: one round of coordination pays for many requests, and coordination comes back only for failures, scaling, and moving data. [Where consensus runs](#where-consensus-runs) shows why.

## Four cells

Two of the four questions at the top sort every design: does one leader propose every operation, and how many replicas must each write reach?[^topology]

[^topology]: Neither question asks what path a write takes to reach those replicas. The path changes what a cell costs, but not which failures it masks. A PacificA primary sends each write to every backup, so its outgoing traffic grows with the group. Chain replication passes the write down a line: each node sends it once, but a commit takes N hops. A Raft leader's link caps throughput the same way. [PigPaxos][pigpaxos] (Charapko, Ailijiang, and Demirbas, SIGMOD 2021) has a few followers relay messages to the rest, and [Compartmentalization][compartmentalization] (Whittaker et al., VLDB 2021) moves the fan-out onto proxy leaders. Pulling instead of pushing, as Kafka's followers do, and shipping writes in batches change the cost too. None of these changes a quorum, so none moves a design to another cell.

```
              writes reach a quorum (Q2 < N)     writes reach all (Q2 = N)
             ┌──────────────────────────────────┬──────────────────────────────┐
 one leader  │ Raft, Multi-Paxos                │ PacificA, chain replication  │
             │ Miller: leadered consensus       │ Miller: reconfiguration      │
             ├──────────────────────────────────┼──────────────────────────────┤
 no leader   │ Paxos, EPaxos, Accord, ABD       │ Hermes                       │
             │ Miller: quorums                  │ Miller: reconfiguration      │
             └──────────────────────────────────┴──────────────────────────────┘
```

Miller's classes are regions of the grid. Reconfiguration takes the whole right column: he files Hermes there, though any Hermes replica can coordinate a write.

The grid also explains his unavailability numbers. A design must detect the failure of its leader, if it has one, and of every replica that each write must reach. Count those nodes:

| Cell | Must detect | Chance a random failure stalls writes (Miller, f = 2) | A stall lasts |
| --- | --- | --- | --- |
| One leader, quorum | the leader | 1 in 5: 20% | an election timeout, plus the election |
| No leader, quorum | nothing | 0% | no stall: each write waits for the next-fastest replica |
| Either row, all | every replica | 100% | a failure-detector timeout, plus a membership change |

Four cells give only three values. A leader adds one node to the set. Writing to every replica adds all of them, and the leader is already among them. So for failure handling, Miller's single axis is correct, and the grid shows where its three points come from.

The leader axis still matters for throughput. Any Hermes replica can take a write, so by Miller's count, Hermes gets 33% write bandwidth to PacificA's 16.7%.[^aurora][^many-leaders]

[^aurora]: The top-left shape also appears at other joints of an engine. Aurora has one writer, whose failure must be detected. Below it, storage persists each write to four of six copies with no leader per segment, so a failed copy is simply outvoted. Raft is the same pattern at the key-value joint.

[^many-leaders]: The leader row has a middle, too. [Mencius][mencius] (Mao, Junqueira, and Marzullo, OSDI 2008) rotates the leader role: each replica owns a share of the log's slots and proposes into them. Per-range leaders, as in CockroachDB, spread leadership across shards instead. Both share out the leader's load. But each slot or range still has one leader, and the others must detect its failure before they take over its share. So for failure handling, both stay in the top row.

## Where consensus runs

Every cell solves consensus somewhere. The cells differ in where, and how often:

|  | Writes reach a quorum | Writes reach all |
| --- | --- | --- |
| **One leader** | Consensus elects the leader, inside the group, once per term. The leader then orders every operation. | An outside service fixes membership and picks the primary. The primary orders every operation. |
| **No leader** | Either consensus runs per operation (Paxos, EPaxos, Accord), or none runs at all, because timestamps order the writes (ABD). | An outside service fixes membership. Timestamps order the writes (Hermes). |

The right column needs an outside service for a simple reason. Say a group of f + 1 replicas writes to all of them. After one failure, no write can finish until the dead node leaves the group. Agreeing on that change takes consensus, and consensus that tolerates f failures needs 2f + 1 nodes. The survivors are too few, so someone else must decide. Lamport, Malkhi, and Zhou formalize this as [Vertical Paxos][vertical-paxos]: a data path that writes to every replica, steered by a configuration master. Guerraoui and Schiper's [Generic Consensus Service][generic-consensus] (1996) argued for this shape in general: one consensus service, with group membership, atomic commitment, and total order built as its clients.

[Cheap Paxos][cheap-paxos] (Lamport and Massa, 2004) sits between the columns. It runs f + 1 main replicas plus f auxiliary nodes that join only to reconfigure. That is reconfiguration with the membership service moved inside the group.

This puts Miller's "40% cheaper" in context. Reconfiguration needs f + 1 data replicas, where Raft needs 2f + 1. But the count leaves out the membership service. That is fair when one service steers many groups, as in Kafka or FoundationDB, and less fair for a single group. Raft can also narrow the gap with auxiliary nodes that hold no data.

The left column runs consensus inside the group. A leader runs it once per term, to win the election, and then orders operations without it. A leaderless design pays per operation, unless its operations need no agreed order at all. [The bottom-left cell](#the-bottom-left-cell-register-or-consensus) covers that split.

## Three quorums, two rules

A replica group uses quorums in three roles, but only two rules constrain them, and both are about the write quorum:

| Quorum | Must intersect | Why |
| --- | --- | --- |
| Write (Q2) | nothing, if there is a leader | the leader already orders the writes |
| Leader change (Q1) | every write quorum | the new leader must learn any write the old one might have committed, and block the old one from finishing more |
| Read (R) | every write quorum | the read must see the latest committed write |

A leader change is a kind of read. Paxos's first phase reads the accepted values from Q1, and adds one step a plain read skips: each replica promises to ignore older leaders.[^amnesia] In the terms of Gifford's [weighted voting][gifford] (1979), Q1 and R are read quorums, and Q2 is the write quorum.

Song, van Renesse, Schneider, and Dolev ([The Building Blocks of Consensus][building-blocks], 2008) find the same two roles inside Paxos, Chandra–Toueg, and Ben-Or. Each protocol names one quorum system but uses two. One lets a new round find any value an earlier round may have decided. The other keeps a single round from accepting two values. In Paxos, that second system is the leader alone.[^roles]

[^roles]: Paxos names three roles. A *proposer* proposes a value. An *acceptor* accepts it, and promises to ignore older proposers. A *learner* learns which value was chosen. [Carving](/programming/carving-a-database-at-its-joints.html)'s decider is a proposer that validates before it proposes: it checks for conflicts, then proposes commit or abort. The acceptors make that choice stick, and Q1 and Q2 are sets of acceptors. Replicas that apply the outcome, and clients that read it, are learners. Note the two senses of "decide": consensus papers say a value is decided once a quorum of acceptors accepts it, so there the acceptors decide, not the proposer. Gray and Lamport's [Paxos Commit][paxos-commit] (2006) joins the two senses. Each shard proposes its own vote, prepared or aborted, in its own Paxos instance, and the transaction commits if every instance chooses prepared. A failed coordinator no longer blocks the shards, as it does in two-phase commit.

[^amnesia]: Intersection only helps if the shared node remembers. A replica whose disk loses or corrupts its state can answer a new leader as if it never accepted the write, or never made its promise. That is a crash fault that acts like a Byzantine one: the replica tells two leaders different things, at different times. Most crash-tolerant protocols assume the disk never lies. [Protocol-Aware Recovery][par] (Alagappan et al., FAST 2018) shows what breaks when it does.

[Flexible Paxos][flexible-paxos] (Howard, Malkhi, and Spiegelman, 2016) showed that the two must intersect only each other: Q1 + Q2 > N. Majorities for both is one choice among many:

- **Q2 = 1:** then Q1 = N, and a leader change must hear from every replica, the old leader included. Asynchronous replication in Postgres and MySQL is this case, but its failover promotes a survivor without hearing from the dead primary. The two quorums share no node, so the last few commits can be lost. Failover tools such as Patroni must also add the promise by hand: they fence the old primary so it can't accept more writes.
- **Q2 below a majority:** writes get cheaper, but a leader change needs more than a majority, so elections get fragile.
- **Q2 = majority:** classic Paxos and Raft.
- **Q2 = N:** then Q1 = 1, and a new leader can learn every committed write from any single replica. This is the right column of the grid. One failed replica blocks every write until membership changes. Clients can't read from just any replica, though. A replica may hold a write that the others don't have yet. One client reads the new value there, a second client then reads the old value at another replica, and the writes seem to run backward. Chain replication reads only at the tail, where every write has reached every replica. [CRAQ][craq] (Terrace and Freedman, USENIX ATC 2009) lets any node serve reads: a node holding a write that hasn't committed yet asks the tail which version has.

So Miller's two columns are two points on Flexible Paxos's axis. The grid splits them at Q2 < N, not at the majority, because that is where a follower's failure stops being masked.

**The rule that disappears.** Gifford also required write quorums to intersect each other, so that two writers would see each other's version numbers. Flexible Paxos drops that rule, because a leader orders the writes. Take the leader away and the rule comes back. In [Fast Paxos][fast-paxos], clients write straight to replicas, and any two fast quorums and one classic quorum must share a node. That three-way overlap is why a fast quorum is about three quarters of the replicas. A leader is what lets write quorums be small and disjoint.

**Reads have two routes.** A quorum read overlaps every write quorum (R + Q2 > N), as in ABD. Raft's ReadIndex instead asks the leader, who confirms it still leads by reaching enough nodes to overlap every *leader-change* quorum. A lease replaces that round with a promise about time. [Making reads go brrrr](/programming/making-reads-go-brr.html) covers both routes.

## The bottom-left cell: register or consensus

The leaderless, quorum cell holds two kinds of protocol, and [Gryff][gryff] (Burke, Cheng, and Lloyd, NSDI 2020) names the line between them: stable versus unstable order.

- **A register needs no final order.** Each write fully defines the new state. A replica can apply w4 before it hears of w3, and ignore w3 when it arrives late. That is why ABD finishes even in a fully asynchronous network.
- **A read-modify-write needs a final order.** Its result depends on the value before it, so its place in the order must be fixed before anyone trusts the result. The FLP result says no deterministic protocol can always fix it in an asynchronous network.

Operations fall on a range between the two:

```
 needs no order ◀──────────────────────────────────────────▶ needs a final order
 blind write        commutative       escrow             read-modify-write
 (ABD register)     (increments)      (commutes until    (compare-and-swap,
                                       near the limit)    debit with a check)
```

[Why isolation needs consensus](/programming/why-isolation-needs-consensus.html) explains why the line falls there: a register has consensus number 1, and compare-and-swap has consensus number ∞. This post only needs the consequence. A leaderless design pays for consensus on exactly the operations that need a final order.

## Fast paths and fallbacks

Butler Lampson's [Hints for Computer System Design][lampson-hints] (1983) has a rule that fits every protocol below:

> Handle normal and worst cases separately as a rule, because the requirements for the two are quite different: The normal case must be fast. The worst case must make some progress.

Each hybrid runs a fast path in one cell and falls back to another. Each axis of the grid has its own:

```
              writes reach a quorum (Q2 < N)                 writes reach all (Q2 = N)
             ◀─────────────────────────── quorum axis ───────────────────────────▶
                                  deploy time: Flexible Paxos
                                  runtime: Fast Paxos
             ┌──────────────────────────────────────────────┬────────────────────┐
 one leader  │ Raft, Multi-Paxos                            │ PacificA, chain    │
             │      ▲                                       │                    │
             │      │ leader axis                           │                    │
             │      │ QuePaxa                               │                    │
             ├──────┼───────────────────────────────────────┼────────────────────┤
 no leader   │      ▼                                       │ Hermes             │
             │ consensus ◀─── operation axis ────▶ register │                    │
             │                     Gryff                    │                    │
             │ EPaxos, Accord                           ABD │                    │
             └──────────────────────────────────────────────┴────────────────────┘
```

### Operation axis: pay for order only when needed

Gryff runs reads and writes as a multi-writer ABD register, and read-modify-writes through EPaxos. Its *carstamps* put both kinds in one order, so a write can't slip between a read-modify-write and the value it read. Reads and writes never wait on consensus.

Other designs move operations toward the cheap end of the range:[^meaning]

[^meaning]: Every move toward the cheap end needs operations that carry meaning. Two increments commute. Two writes to the same page don't, because page bytes don't say what changed. So this axis exists only where a group ships rows, keys, or transactions, not pages. [Carving](/programming/carving-a-database-at-its-joints.html) gives the same reason why no design merges writes below the access methods.

- **[CURP][curp]** (NSDI 2019) sends commutative operations to witnesses and returns in one round trip. Only conflicting operations wait for the leader to order them.
- **[EPaxos][epaxos]** and **[Accord][accord]** take one round when an operation conflicts with nothing in flight, and a second round when it does.
- **[Escrow][escrow]** (O'Neil, 1986) lets increments and decrements commute while no ordering could break the constraint. A balance far above zero can take concurrent debits without agreeing on their order.
- **Nil-externality** ([Skyros][skyros], SOSP 2021) defers ordering any operation that returns no state, until someone observes its effect.

Miller's quorum talk lands here too: its fictional bill-splitting database becomes feasible only once its transfers use escrow and its log appends are nil-external. [Helland][helland-uncoordinated] (2021) makes the same list into a general rule of design: partition the data, keep it immutable, and prefer operations that commute or merge in any order, because a round trip is the one cost hardware hasn't cut.

### Leader axis: the leader as a hint

[QuePaxa][quepaxa] (Tennage et al., SOSP 2023) keeps a leader, but only as a fast path. Normally, a designated leader commits in one round trip. If that fails, any proposer can decide. From the second round on, the protocol is leaderless and fully asynchronous, and each round succeeds with probability at least one half. Proposers attach random priorities, so concurrent proposers help each other instead of dueling, as Paxos proposers do.

QuePaxa replaces timeouts with *hedging delays*: other proposers join after a short delay. A false start costs only redundant work, never liveness, so the delay can be aggressive. A multi-armed bandit tunes the leader choice and the delays.

Raft has a fallback too, but its fallback is an election triggered by a timeout, which assumes the network is partly synchronous. QuePaxa's fallback assumes nothing about timing. In Miller's terms, QuePaxa removes Raft's one detection point. A slow leader costs a hedging delay instead of an election. Chandra, Hadzilacos, and Toueg showed that an eventual leader is the weakest extra power that solves consensus at all, and [Progress conditions](/programming/progress-conditions.html) covers why. QuePaxa gets the same power from randomness, and keeps the leader for speed: an asynchronous protocol costs O(n²) messages per decision, and the fast path keeps that at O(n).
### Quorum axis: a bigger quorum for fewer rounds

A protocol can decide in fewer rounds if more replicas answer. [Fast Paxos][fast-paxos] decides in one round with about three quarters of the replicas, and falls back to two rounds with a majority.[^one-step]

[^one-step]: In 1997, Guerraoui and Schiper conjectured that no consensus protocol decides in one communication step, even when nothing fails. Their argument: a node that receives the leader's value can't know whether the others received it too ([Consensus: the Big Misunderstanding][big-misunderstanding]). The way out skips the leader. Every node broadcasts its own value, and a node decides when enough of them match. Brasileiro et al. ("Consensus in One Communication Step," 2001) do this when every node proposes the same value, at the price of tolerating fewer than n/3 crashes.

The price follows a rule [Lamport proved][lamport-lower-bounds] in 2006. Say a protocol must stay live while f of n replicas fail, and must still decide in one round while e of them fail. Then it needs n > 2e + f. With e = f, that is n > 3f, as in Fast Paxos.

Byzantine protocols pay more for the same round: about five replicas per fault instead of three. [Equivocation in space and time](/blockchain/equivocation-in-space-and-time.html) derives that bound. It also shows how a blockchain pays it: it can't add stake, so it tolerates fewer faults instead.

Flexible Paxos sits on the same axis, but fixes its trade at deploy time instead of switching at runtime. Every write runs phase 2, so phase 2 gets the small quorum. Leader changes are rare, so phase 1 gets the big one.

### The limits each hybrid works around

| Axis | Fast path | Fallback | The limit | Examples |
| --- | --- | --- | --- | --- |
| Operation | no final order needed | consensus | Herlihy (1991): registers can't solve consensus | Gryff, CURP, EPaxos, Accord |
| Leader | a leader, in one round trip | leaderless, asynchronous, randomized | FLP (1985): no deterministic consensus in an asynchronous network with even one crash | QuePaxa |
| Quorum, at runtime | a bigger quorum, in one round | a majority, in more rounds | Lamport (2006): one round needs n > 2e + f | Fast Paxos |
| Quorum, at deploy time | a small write quorum | a big leader-change quorum | quorum intersection: Q1 + Q2 > N | Flexible Paxos |

The limits are not all the same kind. FLP and Herlihy's result are impossibility results, and a hybrid avoids them by taking the expensive path only when it must. Both forbid only a liveness guarantee, never safety: Paxos stays safe in a fully asynchronous network, and registers can solve consensus if obstruction-free is enough. The one-round bounds are prices: you can't avoid them, only choose the currency. Quorum intersection is a safety condition that people long read as stricter than it is.

## How a hybrid switches

The switch from fast path to fallback is where hybrids break, and Miller's axis applies to the switch itself. There are three ways to switch:

- **On a timeout.** Raft's election, or a PBFT view change. This is detection, so it inherits reconfiguration's problems: too short a timeout causes false switches, and too long a timeout stalls. [Guerraoui and Schiper][big-misunderstanding] made the same point in 1997, about a sequencer with a 30-second timeout. Its crash means 30 seconds of blackout, and a shorter timeout means more false suspicions. Once false suspicions are common, the network is effectively asynchronous, and FLP applies.
- **By aborting and handing off.** [Abstract][abstract] (Aublin et al., "The Next 700 BFT Protocols," 2015) builds protocols from instances that can abort and hand their state to the next.
- **By running both at once.** Solana's [Alpenglow][alpenglow], a Byzantine protocol, counts each vote toward a one-round path and a two-round path, and takes whichever finishes first. QuePaxa comes close with hedging. No one has to detect a failure, so this masks it.

Running both at once also helps with slow nodes. A bigger fast quorum waits on more replicas, so it is more exposed to stragglers. When both paths run at once, a straggler costs a fall to the slow path, not a stall.

## Choosing a cell

Miller's rules, restated on the grid:

- **No separate membership service?** Stay in the left column.
- **Heavy contention on single items?** Use the top row, where a leader orders operations, or shrink what needs an order along the operation axis.
- **Tight tail latency?** Use the bottom row, or a hybrid whose fallback masks failures. Leaderless consensus still takes a second round when operations conflict, so under contention its tail grows.
- **Bound by storage?** Use the right column, or Flexible Paxos and auxiliary nodes in the left one.

Raft is the top-left cell, with a timeout as its switch. Miller calls its one unique advantage "its unrelenting, unwavering mediocrity," and that is fair: it is never the best cell, and never a bad one. The protocols worth watching are the ones that don't pick a cell at all. They run fast in one and fall back to another, and switch without waiting on a timer.

## References <!-- omit in toc -->

1. [Data Replication Design Spectrum][miller-spectrum] — Miller, 2024; quorums, reconfiguration, and leaders, compared on storage, bandwidth, latency, and unavailability
2. [Enough With All The Raft][miller-raft] — Miller, 2025; leader election is reconfiguration, and Raft's "unwavering mediocrity"
3. [Please Implement A Quorum Database][miller-quorum] — Miller; leaderless consensus, commutativity, and escrow
4. [Vertical Paxos and Primary-Backup Replication][vertical-paxos] — Lamport, Malkhi, Zhou, PODC 2009; a write-all data path steered by a configuration master
5. [Cheap Paxos][cheap-paxos] — Lamport, Massa, DSN 2004; f + 1 main processors and f auxiliary ones
6. [Weighted Voting for Replicated Data][gifford] — Gifford, SOSP 1979; read and write quorums
7. [Flexible Paxos: Quorum Intersection Revisited][flexible-paxos] — Howard, Malkhi, Spiegelman, 2016; only phase-1 and phase-2 quorums must intersect
8. [Fast Paxos][fast-paxos] — Lamport, 2006; one-round decisions with larger quorums
9. [Gryff: Unifying Consensus and Shared Registers][gryff] — Burke, Cheng, Lloyd, NSDI 2020; registers for reads and writes, EPaxos for read-modify-writes
10. [Hints for Computer System Design][lampson-hints] — Lampson, 1983; handle normal and worst cases separately
11. [Exploiting Commutativity for Practical Fast Replication][curp] — Park, Ousterhout, NSDI 2019; CURP
12. [There Is More Consensus in Egalitarian Parliaments][epaxos] — Moraru, Andersen, Kaminsky, SOSP 2013; EPaxos
13. [CEP-15: General Purpose Transactions][accord] — Apache Cassandra; Accord
14. [The Escrow Transactional Method][escrow] — O'Neil, TODS 1986
15. [Exploiting Nil-Externality for Fast Replicated Storage][skyros] — Ganesan et al., SOSP 2021; Skyros
16. [QuePaxa: Escaping the Tyranny of Timeouts in Consensus][quepaxa] — Tennage et al., SOSP 2023; a leader fast path over a randomized asynchronous core
17. [Alpenglow: a new consensus for Solana][alpenglow] — Anza; one round at 80% of stake, or two at 60%
18. [Lower Bounds for Asynchronous Consensus][lamport-lower-bounds] — Lamport, 2006; fast learning needs n > 2e + f
19. [The Next 700 BFT Protocols][abstract] — Aublin et al., TOCS 2015; Abstract, composable protocol instances
20. [The Building Blocks of Consensus][building-blocks] — Song, van Renesse, Schneider, Dolev, ICDCN 2008; Paxos, Chandra–Toueg, and Ben-Or from one skeleton, each with two quorum systems
21. [The Generic Consensus Service][generic-consensus] — Guerraoui, Schiper, IEEE TSE 2001 (FTCS 1996); agreement protocols as clients of one consensus service
22. [Consensus: the Big Misunderstanding][big-misunderstanding] — Guerraoui, Schiper, FTDCS 1997; why timeouts don't escape FLP
23. [Protocol-Aware Recovery for Consensus-Based Storage][par] — Alagappan et al., FAST 2018; what breaks when a replica's disk forgets
24. [Consensus on Transaction Commit][paxos-commit] — Gray, Lamport, TODS 2006; Paxos Commit, two-phase commit with each vote run through Paxos
25. [I Am So Glad I'm Uncoordinated][helland-uncoordinated] — Helland, 2021; coordination as the one hard problem left, and ways to avoid it
26. [Mencius: Building Efficient Replicated State Machines for WANs][mencius] — Mao, Junqueira, Marzullo, OSDI 2008; each replica leads its own share of log slots
27. [Scaling Strongly Consistent Replication][pigpaxos] — Charapko, Ailijiang, Demirbas, SIGMOD 2021; PigPaxos, relay followers that fan out the leader's messages
28. [Scaling Replicated State Machines with Compartmentalization][compartmentalization] — Whittaker et al., VLDB 2021; proxy leaders and other roles scaled on their own
29. [Object Storage on CRAQ][craq] — Terrace, Freedman, USENIX ATC 2009; chain replication with reads at any node
30. [The Fundamental Mechanism of Scaling][brooker-scaling] — Brooker, 2021; a spectrum from coordinated to uncoordinated systems, with leveraged coordination in between

[miller-spectrum]: https://transactional.blog/blog/2024-data-replication-design-spectrum "Data Replication Design Spectrum"
[miller-raft]: https://transactional.blog/talk/enough-with-all-the-raft "Enough With All The Raft"
[miller-quorum]: https://transactional.blog/talk/please-implement-a-quorum-database "Please Implement A Quorum Database"
[vertical-paxos]: https://lamport.azurewebsites.net/pubs/vertical-paxos.pdf "Vertical Paxos and Primary-Backup Replication"
[cheap-paxos]: https://lamport.azurewebsites.net/pubs/web-dsn-submission.pdf "Cheap Paxos"
[gifford]: https://doi.org/10.1145/800215.806583 "Weighted Voting for Replicated Data"
[par]: https://www.usenix.org/conference/fast18/presentation/alagappan "Protocol-Aware Recovery for Consensus-Based Storage"
[flexible-paxos]: https://arxiv.org/abs/1608.06696 "Flexible Paxos: Quorum Intersection Revisited"
[fast-paxos]: https://www.microsoft.com/en-us/research/publication/fast-paxos/ "Fast Paxos"
[gryff]: https://www.usenix.org/conference/nsdi20/presentation/burke "Gryff: Unifying Consensus and Shared Registers"
[lampson-hints]: https://www.microsoft.com/en-us/research/publication/hints-for-computer-system-design/ "Hints for Computer System Design"
[curp]: https://www.usenix.org/conference/nsdi19/presentation/park "Exploiting Commutativity For Practical Fast Replication"
[epaxos]: https://doi.org/10.1145/2517349.2517350 "There Is More Consensus in Egalitarian Parliaments"
[accord]: https://cwiki.apache.org/confluence/display/CASSANDRA/CEP-15%3A+General+Purpose+Transactions "CEP-15: General Purpose Transactions"
[escrow]: https://doi.org/10.1145/7239.7265 "The Escrow Transactional Method"
[skyros]: https://doi.org/10.1145/3477132.3483543 "Exploiting Nil-Externality for Fast Replicated Storage"
[quepaxa]: https://bford.info/pub/os/quepaxa/quepaxa.pdf "QuePaxa: Escaping the Tyranny of Timeouts in Consensus"
[alpenglow]: https://anza.xyz/blog/alpenglow-a-new-consensus-for-solana "Alpenglow: a new consensus for Solana"
[lamport-lower-bounds]: https://lamport.azurewebsites.net/pubs/lower-bound.pdf "Lower Bounds for Asynchronous Consensus"
[abstract]: https://doi.org/10.1145/2658994 "The Next 700 BFT Protocols"
[building-blocks]: https://www.cs.cornell.edu/home/rvr/papers/icdcn08.pdf "The Building Blocks of Consensus"
[generic-consensus]: https://gsd.di.uminho.pt/teaching/DC/2009/papers/GS98.pdf "The Generic Consensus Service"
[big-misunderstanding]: https://doi.org/10.1109/FTDCS.1997.644722 "Consensus: the Big Misunderstanding"
[paxos-commit]: https://lamport.azurewebsites.net/pubs/paxos-commit.pdf "Consensus on Transaction Commit"
[helland-uncoordinated]: https://pathelland.substack.com/p/i-am-so-glad-im-uncoordinated "I Am So Glad I'm Uncoordinated"
[brooker-availability]: https://brooker.co.za/blog/2018/02/25/availability-liveness.html "Availability and availability"
[brooker-scaling]: https://brooker.co.za/blog/2021/01/22/cloud-scale.html "The Fundamental Mechanism of Scaling"
[mencius]: https://www.usenix.org/legacy/event/osdi08/tech/full_papers/mao/mao.pdf "Mencius: Building Efficient Replicated State Machines for WANs"
[pigpaxos]: https://arxiv.org/abs/2003.07760 "Scaling Strongly Consistent Replication"
[compartmentalization]: https://arxiv.org/abs/2012.15762 "Scaling Replicated State Machines with Compartmentalization"
[craq]: https://www.usenix.org/legacy/event/usenix09/tech/full_papers/terrace/terrace.pdf "Object Storage on CRAQ: High-throughput chain replication for read-mostly workloads"

## Footnotes <!-- omit in toc -->
