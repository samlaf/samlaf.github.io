---
title:  "When the database fits in memory"
series: "Storage engines, Part 4"
series_url: "/programming/storage-engines-series-intro.html"
category: programming
date:   2026-11-29
---

> This is Part 4 of a five-part [series on storage engines](/programming/storage-engines-series-intro.html).
>
> 1. **[Stores as abstract types](/programming/stores-as-abstract-types.html)** — *the contract*: what a store promises, separate from how it is reached and how it is built, and why a log and a queue differ in one operation.
> 2. **[Combining data structures](/programming/combining-data-structures.html)** — *the structures*: everything built from arrays and pointers, and why real systems pair two structures to answer two kinds of question.
> 3. **[Pointers all the way down](/programming/pointers-all-the-way-down.html)** — *the layout*: what following a pointer costs in RAM and on disk, and how that cost sets the size of a node.
> 4. **When the database fits in memory** — *the engine*: what is left of a database once the disk stops being the bottleneck, and how close that comes to transactional memory.
> 5. **[Merkleized storage engines](/programming/merkleized-storage-engines.html)** — *a case study*: an engine that must produce a Merkle root of its state after every block, and how Ethereum clients went from hash keys to path keys to trie-native databases.

<!-- STUB. Outline and notes only; prose to come. -->

Working title.

**Thesis:** Harizopoulos et al. measured where a classic engine spends its time on a transaction, and found four overheads: the buffer pool, latching, locking, and logging. With all four stripped out, the same transactions ran on about 1/15 of the instructions, at about 20 times the throughput. An in-memory engine removes or shrinks each one. What is left looks a lot like software transactional memory, plus versions and a redo log.

**Scope:** this post assembles; it doesn't re-explain. Each overhead links to the post that owns its on-disk version:

- Concurrency control (Hekaton's and Silo's validation, H-Store's partitions) is owned by [Versions and conflicts](/programming/versions-and-conflicts.html).
- Recovery (steal, force, undo and redo) is owned by [What survives a crash](/programming/what-survives-a-crash.html).
- Lock-free and latch-free progress is owned by [Progress conditions](/programming/progress-conditions.html).
- Consensus numbers and "serializability is CAS on many objects" are owned by [Why isolation needs consensus](/programming/why-isolation-needs-consensus.html).

## 1. Where the time goes

- Harizopoulos, Abadi, Madden, Stonebraker, ["OLTP Through the Looking Glass, and What We Found There"](https://dl.acm.org/doi/10.1145/1376616.1376713) (SIGMOD 2008). They stripped Shore down one component at a time.
- They stripped Shore's logging, locking, latching, and buffer manager. The remaining kernel used about 1/15 of the original instructions, and throughput rose about 20 times, from roughly 640 to 12,700 TPC-C New Order transactions per second (per Murat Demirbas's summary; check the paper's own figure).
- A search snippet says each subsystem alone accounts for about 10–35% of runtime. TODO: confirm from the paper's breakdown figure.
- Follow-up: Zhou, Leis, Yu, Stonebraker, ["OLTP Through the Looking Glass 16 Years Later"](https://www.vldb.org/cidrdb/papers/2025/p17-zhou.pdf) (CIDR 2025): most CPU time still goes to those services, and communication is the new bottleneck.
- Stonebraker et al., "The End of an Architectural Era" (VLDB 2007): H-Store's argument from the same group.

## 2. The four overheads, and what in-memory engines do

| Overhead | What in-memory engines do | Owned by |
| --- | --- | --- |
| Buffer pool | real pointers instead of page numbers; or pointer swizzling (LeanStore, Umbra) when data can still spill to disk | Part 3, section 5 |
| Latches | latch-free indexes: Bw-tree, lock-free hash tables; or no sharing at all (one thread per partition) | Progress conditions |
| Locks | optimistic validation, versions, or one thread per partition | Versions and conflicts |
| Logging | redo only, no undo; indexes rebuilt on recovery instead of logged | What survives a crash |

### Buffer pool

- Without a disk, a page ID needs no translation. A record pointer is a virtual address.
- The bridge back to disk: pointer swizzling (LeanStore, Umbra), and anti-caching (DeBrabant et al., VLDB 2013), which evicts cold rows instead of caching hot pages.

### Latches

- Hekaton's indexes: a lock-free hash table for point lookups and a Bw-tree for ranges. Both update by CAS.
- Bw-tree: a mapping table from logical page IDs to addresses, with delta records installed by one CAS.
- H-Store and VoltDB need no latches: one thread owns each partition.

### Locks

- Hekaton: optimistic MVCC, validation at commit (Larson et al., PVLDB 2011).
- Silo: optimistic validation with no old versions for read-write transactions (Tu et al., SOSP 2013).
- HyPer: fork() for analytical snapshots.
- All covered in Versions and conflicts. Here, one paragraph each, and the link.

### Logging

- No dirty pages to steal, so no undo. Log only committed changes.
- Hekaton logs only committed transactions, as redo, with no undo. Memory-optimized tables don't use write-ahead logging, and dirty data never reaches disk (SQLCAT blog).
- Hekaton doesn't log index operations. Recovery rebuilds every table and index from the latest checkpoint and the log tail. Recovery pays for the cheap commit path.
- Group commit and command logging (VoltDB logs the transaction's inputs, not its effects).

## 3. Transactional memory asks the same three questions

Versions and conflicts asks: what does the engine keep, what does it check, and how does it check? Transactional memory (TM) answers the same questions, with three differences:

- **No durability.** Without a disk, there is no log.
- **Finer granularity.** TM tracks words or cache lines, not rows.
- **No declared reads.** TM runs arbitrary code, so it can't know the read set in advance. Hardware TM tracks reads in the cache, so a large transaction aborts when it overflows the cache.

- Hekaton ≈ software TM + versions + a redo log.
- Software TM is obstruction-free (Progress conditions' table lists it).
- The theory side, one sentence: serializability is CAS on many objects, and TM is exactly a multi-word CAS.
- The bridge: Wang, Qian, Li, Chen, "Using Restricted Transactional Memory to Build a Scalable In-Memory Database" (EuroSys 2014). DBX is a transactional key-value store with two layers, a transaction layer over a shared-memory store, each synchronized with its own RTM regions.
- Also: Leis, Kemper, Neumann, "Exploiting Hardware Transactional Memory in Main-Memory Databases" (ICDE 2014).
- STM as a database: Huang et al., ["Opportunities for Optimism in Contended Main-Memory Multicore Transactions"](https://www.vldb.org/pvldb/vol13/p629-huang.pdf) (VLDB 2020) build STOv2, a main-memory database on the STO software-TM framework, and compare OCC, TicToc, and MVCC on it. They find much of OCC's reported collapse under contention came from implementation choices unrelated to concurrency control.
- Theory: Gramoli, Kuznetsov, Ravi, ["Optimistic Transactions vs. Pessimistic Locks"](https://arxiv.org/abs/1203.4751): each can allow strictly more concurrency than the other, depending on the application.
- Intel turned TSX off by microcode on Skylake through Coffee Lake in June 2021, as a mitigation for TSX Asynchronous Abort. The CPUs still report RTM, but every transaction aborts; a new CPUID bit, `RTM_ALWAYS_ABORT`, tells software. Some newer parts ship without TSX. So HTM-based engines like DBX lost their hardware on most client CPUs. TODO: check which current server CPUs still have it.

## Open questions

- Confirm the per-subsystem breakdown and the 1/15 and 20× figures from the Looking Glass paper itself, not summaries.
- Which current server CPUs still ship working TSX?
- Is "When the database fits in memory" the right title, given LeanStore and anti-caching are about when it doesn't?

Verified 2026-11-29 (from secondary sources: Yi Zhang's paper notes, the SQLCAT blog, search summaries of the paper):

- Hekaton: redo log for committed transactions only, no undo; index operations not logged; indexes rebuilt from checkpoint and log at recovery; lock-free hash index plus Bw-tree.
- DBX: Wang, Qian, Li, Chen, EuroSys 2014, DOI 10.1145/2592798.2592815.
- No paper compares STM and database OCC head to head. Huang et al. VLDB 2020 (STO) is the closest, and Gramoli et al. the theoretical one.

## References

- Harizopoulos, Abadi, Madden, Stonebraker, ["OLTP Through the Looking Glass, and What We Found There"](https://dl.acm.org/doi/10.1145/1376616.1376713), SIGMOD 2008
- Diaconu et al., "Hekaton: SQL Server's Memory-Optimized OLTP Engine," SIGMOD 2013
- Larson et al., ["High-Performance Concurrency Control Mechanisms for Main-Memory Databases"](http://vldb.org/pvldb/vol5/p298_per-akelarson_vldb2012.pdf), PVLDB 2011
- Levandoski, Lomet, Sengupta, ["The Bw-Tree: A B-tree for New Hardware Platforms"](https://doi.org/10.1109/ICDE.2013.6544834), ICDE 2013
- Tu, Zheng, Kohler, Liskov, Madden, ["Speedy Transactions in Multicore In-Memory Databases"](https://dl.acm.org/doi/10.1145/2517349.2522713), SOSP 2013
- Stonebraker et al., "The End of an Architectural Era," VLDB 2007
- DeBrabant et al., "Anti-Caching: A New Approach to Database Management System Architecture," VLDB 2013
- Wang, Qian, Li, Chen, ["Using Restricted Transactional Memory to Build a Scalable In-Memory Database"](https://doi.org/10.1145/2592798.2592815), EuroSys 2014
- Leis, Kemper, Neumann, "Exploiting Hardware Transactional Memory in Main-Memory Databases," ICDE 2014
- Huang et al., ["Opportunities for Optimism in Contended Main-Memory Multicore Transactions"](https://www.vldb.org/pvldb/vol13/p629-huang.pdf), VLDB 2020
- Gramoli, Kuznetsov, Ravi, ["Optimistic Transactions vs. Pessimistic Locks"](https://arxiv.org/abs/1203.4751)
- Zhou, Leis, Yu, Stonebraker, ["OLTP Through the Looking Glass 16 Years Later"](https://www.vldb.org/cidrdb/papers/2025/p17-zhou.pdf), CIDR 2025
- [Logging and checkpoint process for memory-optimized tables](https://learn.microsoft.com/en-us/archive/blogs/sqlcat/logging-and-checkpoint-process-for-memory-optimized-tables-2), SQLCAT blog
