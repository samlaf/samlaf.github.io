---
title:  "Many proposers"
series: "BFT consensus, Part 3"
series_url: "/blockchain/bft-series-intro.html"
category: blockchain
date:   2026-11-20
---

> This is Part 3 of a four-part [series on BFT consensus](/blockchain/bft-series-intro.html).
>
> 1. **[Equivocation in space and time](/blockchain/equivocation-in-space-and-time.html)** — *the fault*: why Byzantine thresholds sit at one third and four fifths, and how votes, disks, signatures, and trusted counters stop a node from telling two stories.
> 2. **[How a new leader takes over](/blockchain/how-a-new-leader-takes-over.html)** — *the leader*: how a new leader learns what the old one may have decided, by finding the lock (PBFT, Tendermint) or by proving that nothing was decided (Simplex).
> 3. **Many proposers** — *the data*: letting every node propose at once, by covering slots (MCP, BigDipper) or by picking anchors in a DAG (Bullshark, Mysticeti).
> 4. **[Ordering without executing](/blockchain/ordering-without-executing.html)** — *the state*: whether replicas agree on the transactions or on the state they produce, and why blockchains sign a state root.

<!-- STUB. Outline and notes only; prose to come. Notes come from the hackmd draft "Blockchain MCP vs DAGs". -->

Working title.

**Thesis:** with one leader per slot, that leader carries all the data and decides what gets in, so it is both a bottleneck and a censor. Letting every node propose at once separates two jobs: spreading the transactions, and ordering them. A protocol with many proposers then needs a rule for what gets committed. There are two kinds of rule, and two shapes of proposal, so the protocols fall into a 2×2 grid.

**Model:** to show the leader is the bottleneck, use the Pipes model ([Lewis-Pye, Nayak, and Shrestha](https://eprint.iacr.org/2025/1116), IEEE S&P 2026). Its inputs are each processor's bandwidth S, the transaction arrival rate D, and network delays. It derives each protocol's throughput bottleneck and good-case latency, including DispersedSimplex, Sailfish, Tendermint, and HotStuff, and checks DispersedSimplex and Sailfish against measurements. One paragraph here; the general models (bottleneck analysis, queueing, USL) live in [Five models of performance](/programming/performance-models.html).

**Scope:** Part 2 owns leader handover; this post assumes some consensus core runs underneath. Part 4 owns the next split, ordering from execution.

## 1. The grid

MCP here means multiple concurrent proposers.

```
Commit rule
                          coverage-based         anchor-selection
                          ─────────────────────────────────────────
  Slotted (per-slot       MCP, Constellation,    PBFT (baseline:
   discrete proposals)    BigDipper              one proposer)

  Continuous (DAG of      —                      Tusk, Bullshark,
   referencing blocks)                           Shoal, Sailfish,
                                                 Mysticeti
```

- **Coverage-based:** a block is valid only if it includes the batches of enough proposers, each backed by attestations that the data is available. The leader orders, but can't pick and choose: the block carries every honest batch, or there is no block.
- **Anchor-selection:** the protocol decides one or more leader blocks (anchors) per round, and commits everything an anchor references along with it. Censorship resistance comes from the DAG: an honest block is referenced by later blocks, so some later anchor picks it up.
- PBFT stays in the top-right cell as the baseline: one leader per slot, whose proposal is the anchor and the only block.
- The bottom-left cell is empty. A DAG already applies coverage to each block, since a block must reference 2f + 1 blocks of the previous round, but commit still goes through anchors.
- Mysticeti decides several anchors per round, each by its own support. It needs a leader timeout for liveness, and the authors credit reviewers with finding that it must be 3Δ.

## 2. MCP

From [Multiple Concurrent Proposers: Why and How](https://arxiv.org/abs/2509.23984) (Garimidi et al., 2025). Each proposer erasure-codes its batch (HECC) into shreds and sends one shred to each relay. Relays attest that they hold their shred without learning what's in the batch. The leader's block must carry enough relay attestations, and relays release their shreds only after commit, so the leader can't censor by content. Anza's [Constellation](https://constellation.anza.xyz/) (2026) applies the same idea to Solana: attesters hold the leader to including the proposers' blocks on time.

```
client    proposer    relay     leader    validator
           |          |          |          |          |
  tx       |--------->|          |          |          |
           |          |          |          |          |
           |      [batch +       |          |          |
           |       HECC encode]  |          |          |
           |          |          |          |          |
  shred +  |          |--------->|          |          |
  opening  |          |          |          |          |
           |          |       [verify       |          |
           |          |        opening,     |          |
           |          |        store shred] |          |
           |          |          |          |          |
  attest   |          |          |--------->|          |
           |          |          |          |          |
  block    |          |          |          |--------->|
  propose  |          |          |          |          |
           |          |          |          |          |
  BFT      |          |          |          |<-------->|
  vote +   |          |          |          | (standard|
  commit   |          |          |          |   BFT)   |
           |          |          |          |          |
  reveal   |          |          |---- release shreds ->
                                       (post-commit)
```

## 3. BigDipper

Replicas batch transactions into mini-blocks and send them, with attestations, to the leader. The leader must include them, erasure-coding the whole block layout (2D Reed–Solomon) so that replicas can check their chunks before approving.

```
client       replica          leader
           |             |               |
  tx       |------------>|               |
           |             |               |
           |        [batch into          |
           |         mini-block]         |
           |             |               |
  miniblk+ |             |-------------->|
  attest   |             |               |
           |             |          [verify attests,
           |             |           2D-RS encode
           |             |           whole layout]
           |             |               |
  chunks   |             |<--------------|
           |             |               |
           |        [verify chunks       |
           |         vs commitments]     |
           |             |               |
  approve  |             |-------------->|
           |             |               |
           |             |          [aggregate
           |             |           n-f signatures]
           |             |               |
  agree +  |             |<--------------|
  propose  |             |               |
           |             |               |
  vote     |             |-------------->|
           |             |               |
  commit   |             |<--------------|
```

## 4. DAGs

- Narwhal (Danezis et al., EuroSys 2022) splits spreading data from ordering it. Every node broadcasts a block each round, and a block is certified once 2f + 1 nodes acknowledge it. Each block references 2f + 1 certified blocks of the previous round, so the blocks form a DAG.
- Tusk, in the same paper, orders the DAG without timing assumptions: a shared coin picks an anchor after the fact, and the anchor commits once f + 1 blocks of the next round reference it.
- Bullshark (Spiegelman et al., CCS 2022) adds a partially synchronous path with a known anchor every two rounds.
- Shoal (2023) pipelines Bullshark, so every round has an anchor, and adds leader reputation to skip slow anchors.
- Sailfish (2024) also puts an anchor in every round, and commits it with fewer message delays.
- Mysticeti (Babel et al., NDSS 2025) drops the certificates: blocks reference each other directly, an anchor commits after three message delays, and several anchors can be decided per round.
