---
title:  "Storage engines"
category: programming
date: 2026-11-25
---

<!-- DRAFT. The articles list is final; the opening is a first pass. -->

A storage engine is the part of a database that keeps data on one machine and finds it again. In [Carving a database at its joints](/programming/carving-a-database-at-its-joints.html), it is the middle of the stack: the access methods, the buffer pool, and the log. Above it, SQL plans queries. Below it, a disk stores pages.

Every engine makes the same promise in different ways. A hash table, a B+tree, and an LSM tree can all keep a map from keys to values. Which one an engine picks depends on two things: which questions it must answer fast, and what it costs to follow a pointer. In RAM, a pointer costs about 100 ns. On disk, it costs a page read: about 150 times more on an SSD, and far more on a spinning disk. So in-memory and on-disk engines build different structures for the same contract.

This series works from the top down. It starts with what a store promises, then the structures that keep the promise, then where those structures live, and ends with a whole engine. A last case study puts all of it under one extra duty: proving the state.

## The map

```
contract         what does the store promise?           Part 1
                 map, ordered map, log, queue
  → structure    which structure keeps the promise?     Part 2
                 hash tables, trees, and pairs of them
  → layout       what does following a pointer cost?    Part 3
                 virtual addresses in RAM, page numbers on disk
  → engine       what does a database drop in RAM?      Part 4
                 buffer pool, latches, locks, logging
  → case study   must the engine prove its state?       Part 5
                 a Merkle root after every block
```

## The articles

1. **[Stores as abstract types](/programming/stores-as-abstract-types.html)** — *the contract*. A store is an abstract data type whose state outlives its process. Separate what a store promises from the handle that reaches it and the transport that carries requests. A log and a queue differ in one operation: reading a log changes nothing, and dequeuing removes the item. Replay, fan-out, and even consensus numbers follow from that.
2. **[Combining data structures](/programming/combining-data-structures.html)** — *the structures*. Every structure is built from arrays and pointers. Each one answers some questions fast, so real systems pair two over the same data: a hash table and a list for an LRU cache, a table and its secondary indexes in a database.
3. **[Pointers all the way down](/programming/pointers-all-the-way-down.html)** — *the layout*. In RAM and on disk, a data structure is a graph of pointers. What changes is what a pointer is, and what it costs to follow one. That cost sets the size of a B-tree node, from a few cache lines to a whole page.
4. **[When the database fits in memory](/programming/in-memory-engines.html)** — *the engine*. A classic engine spends most of its time on four overheads: the buffer pool, latches, locks, and logging. An in-memory engine like Hekaton removes or shrinks each one. What is left is close to transactional memory, plus versions and a redo log.
5. **[Merkleized storage engines](/programming/merkleized-storage-engines.html)** — *a case study*. A blockchain node must produce a Merkle root of its whole state after every block. Geth went from hash keys to a flat snapshot to path keys; each step cuts the cost of following pointers, and the last trades content addressing for location addressing. Erigon, Reth, and QMDB go further.

## How it fits with the other series

The [Databases](/programming/db-series-intro.html) series owns two topics inside one engine: concurrency control, in [Versions and conflicts](/programming/versions-and-conflicts.html), and recovery, in [What survives a crash](/programming/what-survives-a-crash.html). This series links to them instead of covering them again. [Agreement](/programming/agreement-series-intro.html) owns the theory: progress conditions and consensus numbers. [BFT consensus](/blockchain/bft-series-intro.html) owns why a blockchain network agrees on a state root; Part 5 here owns how one node stores the tree behind it.
