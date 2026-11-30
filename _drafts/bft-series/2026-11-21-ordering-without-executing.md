---
title:  "Ordering without executing"
series: "BFT consensus, Part 4"
series_url: "/blockchain/bft-series-intro.html"
category: blockchain
date:   2026-11-21
---

> This is Part 4 of a four-part [series on BFT consensus](/blockchain/bft-series-intro.html).
>
> 1. **[Equivocation in space and time](/blockchain/equivocation-in-space-and-time.html)** — *the fault*: why Byzantine thresholds sit at one third and four fifths, and how votes, disks, signatures, and trusted counters stop a node from telling two stories.
> 2. **[How a new leader takes over](/blockchain/how-a-new-leader-takes-over.html)** — *the leader*: how a new leader learns what the old one may have decided, by finding the lock (PBFT, Tendermint) or by proving that nothing was decided (Simplex).
> 3. **[Many proposers](/blockchain/many-proposers.html)** — *the data*: letting every node propose at once, by covering slots (MCP, BigDipper) or by picking anchors in a DAG (Bullshark, Mysticeti).
> 4. **Ordering without executing** — *the state*: whether replicas agree on the transactions or on the state they produce, and why blockchains sign a state root.

<!-- STUB. Outline and notes only; prose to come. Notes come from the first half of the hackmd draft "Merkleized Databases". -->

Working title.

**Thesis:** a replicated database agrees only on the order of transactions; each replica executes them on its own. Most blockchains also agree on the result: every block carries the state root, signed by two thirds of validators. Deferred execution splits the two again: agree on the order first, and on the state later. The state root is still worth agreeing on, because people outside the network need it.

**Scope:** Part 3 owns the first split, spreading data from ordering it. [Merkleized storage engines](/programming/merkleized-storage-engines.html) owns how a node stores the tree behind the root. SMR itself is defined in [Why isolation needs consensus](/programming/why-isolation-needs-consensus.html).

## 1. Separating ordering from state updates

Blockchains are best seen as [state machine replication](https://decentralizedthoughts.github.io/2019-10-15-consensus-for-state-machine-replication/).

An Ethereum block carries a lot, all of it signed by two thirds of the validator set:

![An Ethereum block header pointing to the roots of the state, receipts, and transactions tries](/assets/ordering-without-executing/ethereum-block-tries.png)

The transaction trie, the state trie, and the receipt trie are all in the block, so all three go through consensus. A replicated database agrees only on the transactions; each replica executes them on its own.

The split is coming back:

- [LazyLedger](https://arxiv.org/abs/1905.09274) (now Celestia), and Astria's [lazy sequencer](https://www.astria.org/blog/astria-the-shared-sequencer-network). Astria halted its network in December 2025.
- Pushed to the limit: asynchronous execution. Agree on the order first, and on the state after execution later.
  - Monad's [deferred execution](https://docs.monad.xyz/technical-discussion/consensus/deferred-execution) has run in production since its mainnet launched in November 2025.
  - Solana's [async execution](https://x.com/aeyakovenko/status/1804937522998591577) became a formal proposal, SIMD-0301, in 2025. Alpenglow (SIMD-0326) leaves it to that separate SIMD.
  - The HyperSDK's [Vryx](https://hackmd.io/@patrickogrady/rys8mdl5p).

## 2. Why agree on a Merkle root at all?

- Bitcoin keeps its [UTXO set](https://wiki.bitcoinsv.io/index.php/UTXO) at every node but never signs its hash.
- Eventually consistent stores that follow [Dynamo](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) build a Merkle tree of their data and use anti-entropy gossip to repair replicas, much like Ethereum's state sync. They never run a quorum over the root.
- So why sign the state root? [Gakonst's answer](https://x.com/gakonst/status/1777306306598089094):
  1. light clients
  2. fault proofs against the state
  3. storage proofs
- All three serve someone outside the replica set. Replicas only need agreement on the order; outsiders need a signed statement of the result.

## 3. Solana: no state root

- A [Solana block](https://explorer.solana.com/block/260699069) has no state root. It shows a count of successful transactions, which signals the transactions ran (execution is still synchronous).
- No transaction root either. The [blockhash](https://solana.com/docs/terminology#blockhash) is the hash of the last Proof of History entry. Each entry mixes a Merkle root of its own transactions into the PoH chain, so the blockhash does commit to every transaction in the block, but only through the chain: proving one transaction takes every entry hash after it.
- So a Solana light client can't cheaply be convinced that "this transaction is in block N". An [accepted proposal](https://docs.anza.xyz/proposals/simple-payment-and-state-verification) adds transaction inclusion and state proofs.
- Inclusion: the proposal keeps the blockhash. It adds a Block-Merkle over the entries' Merkle roots, so a proof is a Merkle path from the transaction to its entry, then to the block, then into the bank hash that validators vote on. The proposal notes the Block-Merkle isn't implemented yet.
- State: Solana [won't Merkleize its state](https://x.com/larry0x/status/1739853256455582170). A light client sends a read transaction (paying cheap gas), then asks for an inclusion proof of it, and maybe its receipt. Example: Sovereign Labs' [solana-proofs](https://github.com/Sovereign-Labs/solana-proofs).
- SIMD-0215 (proposed December 2024, accepted) mixes a lattice hash of all account state into every block's bank hash. That commits to the whole state, but a lattice hash has no paths, so it gives no per-account proofs. The read-transaction approach is still the way to prove state.
