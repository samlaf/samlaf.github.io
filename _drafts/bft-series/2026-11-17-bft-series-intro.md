---
title:  "BFT consensus"
category: blockchain
date: 2026-11-17
---

<!-- DRAFT. The articles list is final; the opening is a first pass. -->

The [Agreement](/programming/agreement-series-intro.html) series assumes machines fail by stopping. A blockchain can't assume that. Its validators are run by strangers, some of whom gain from lying. BFT consensus is agreement when some nodes lie.

Lying adds one problem, and the rest of a BFT protocol is engineering around it. A lying node can tell different nodes different things. Stopping that costs extra replicas and an extra vote round. It also makes the hardest step of any leader-based protocol harder: handing over from one leader to the next. Once that core works, the remaining work is throughput. Modern protocols get it by pulling jobs out of the core: first spreading the transactions, then executing them.

This series follows that path. It starts with the fault, then the core protocol, then each job pulled out of it.

[BFT Broadcast](/blockchain/bft-broadcast.html) is the background: it covers broadcast, the primitive that consensus builds on.

## The map

```
fault      what can a lying node do?                     Part 1
           equivocate: tell two nodes two stories
  → leader how does a new leader take over safely?       Part 2
           find the lock, or prove nothing was decided
  → data   who spreads the transactions?                 Part 3
           every node at once, ordered by one rule
  → state  what do replicas agree on?                    Part 4
           the order alone, or the state it produces
```

## The articles

1. **[Equivocation in space and time](/blockchain/equivocation-in-space-and-time.html)** — *the fault*. Only one Byzantine power matters for agreement: telling different nodes different things. A vote round stops it across space; a disk stops it across time. The one-third and four-fifths thresholds both follow from that.
2. **[How a new leader takes over](/blockchain/how-a-new-leader-takes-over.html)** — *the leader*. A new leader must not undo what the old one may have decided. PBFT and Tendermint make it find the lock. Simplex lets it skip the search: enough timeout votes prove that nothing was decided.
3. **[Many proposers](/blockchain/many-proposers.html)** — *the data*. One leader is a bottleneck and a censor. Letting every node propose at once needs a rule for what gets committed: cover every slot (MCP, BigDipper), or pick an anchor in a DAG and commit what it references (Bullshark, Mysticeti).
4. **[Ordering without executing](/blockchain/ordering-without-executing.html)** — *the state*. A database replicates transactions, and each replica executes them on its own. Most blockchains also agree on the state that results, as a Merkle root. Deferred execution splits the two again, and light clients explain why the root is still worth signing.

## How it fits with the other series

[Agreement](/programming/agreement-series-intro.html) owns the crash-tolerant theory: progress, quorum intersection, and the leader and quorum axes in [Agreeing while machines fail](/programming/agreeing-while-machines-fail.html). Raft, Paxos, and Flexible Paxos live there; this series links to them. [Merkleized storage engines](/programming/merkleized-storage-engines.html), in the Storage engines series, owns how a node stores a Merkle tree on disk. Part 4 here owns why the network agrees on its root.
