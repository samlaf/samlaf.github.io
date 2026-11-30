---
title:  "Versions and conflicts"
series: "Databases, Part 2"
series_url: "/programming/db-series-intro.html"
category: programming
date:   2026-11-20
---

> This is Part 2 of a seven-part [series on databases](/programming/db-series-intro.html).
>
> 1. **[Carving a database at its joints](/programming/carving-a-database-at-its-joints.html)** — *where the copies go*: every distributed database as one engine, cut where it splits, where it replicates, and where it decides what commits.
> 2. **Versions and conflicts** — *copies in time*: what one engine keeps of the past, what it checks for conflicts, and how.
> 3. **[Making reads go brrrr](/programming/making-reads-go-brr.html)** — *which copy a read may use*: what each rung of consistency costs a read, and when a read must leave a trace for writers.
> 4. **[Database caches](/programming/db-caches.html)** — *copies filled on demand*: what a cache does when an entry is missing, stale, or ahead of its source.
> 5. **[Derived data](/programming/derived-data.html)** — *copies computed from changes*: keeping a view current by computing each change's effect, and knowing when its inputs are complete.
> 6. **[What survives a crash](/programming/what-survives-a-crash.html)** — *one machine fails*: steal, force, and where a changed page goes decide what the log must hold.
> 7. **[Who fails?](/programming/who-fails.html)** — *every copy fails at once*: replication masks faults that strike one copy at a time, and copies the rest.

Two transactions touch the same data at the same time. What stops them from stepping on each other? Every engine answers three questions:

1. **What does it keep of the past?** Nothing, or old versions of rows, pages, or the whole database.
2. **What does it check?** The unit it watches for conflicts: a row, a page, a table, or a range that covers rows that don't exist yet.
3. **How does it check?** With locks, timestamps, validation at commit, or a graph of dependencies.

MVCC (multiversion concurrency control) is an answer to the first question only. That is why it doesn't stop phantoms on its own, and why "we use MVCC" says little about which anomalies an engine allows.

The "version" in MVCC is one of three things the word means in databases:

| Meaning | What it tells you | Examples |
| --- | --- | --- |
| A kept copy | what the data was | a Postgres row version, an InnoDB undo record, an LMDB page |
| A change counter | that the data changed since you looked, but not how | Silo's index leaf counter, an HTTP ETag |
| A timestamp | which write it is, and where it sits among the others | Hekaton's and CockroachDB's commit timestamps; a version vector, across replicas |

One field often plays two roles. Each Postgres row version is a kept copy, stamped with the ID of the transaction that wrote it, and a snapshot uses that ID to decide whether it can see the copy. Silo stamps each record with a transaction ID that serves as both counter and timestamp: validation checks it for changes, and conflicting transactions get IDs in their serial order. This post says "version" only for a kept copy. It calls the others counters and timestamps.

The questions are old. Gray, Lorie, Putzolu, and Traiger ([1976][gray-granularity]) asked what unit to lock. Eswaran, Gray, Lorie, and Traiger ([1976][eswaran-predicate]) showed why a range needs a lock of its own. Bernstein and Goodman's [survey][bernstein-goodman-81] (1981) sorted the ways to check, for distributed databases, and their [textbook][bhg] with Hadzilacos (1987) collected the theory. [Wu et al.][wu-mvcc] (VLDB 2017) broke multiversion storage into its design choices. This post puts the answers side by side, for one engine on one machine. [Carving a database at its joints](/programming/carving-a-database-at-its-joints.html) covers where they sit across machines. [Isolation and consistency](/programming/isolation-and-consistency.html) defines the isolation levels and anomalies used here.

- [What does the engine keep?](#what-does-the-engine-keep)
  - [Where versions live](#where-versions-live)
  - [How row versions are stored](#how-row-versions-are-stored)
  - [What versions cost](#what-versions-cost)
- [What does the engine check?](#what-does-the-engine-check)
  - [Items that exist](#items-that-exist)
  - [Items that don't exist yet](#items-that-dont-exist-yet)
- [How does the engine check?](#how-does-the-engine-check)
- [One trade-off, three prices](#one-trade-off-three-prices)
- [Isolation levels, built two ways](#isolation-levels-built-two-ways)
- [The whole picture](#the-whole-picture)

## What does the engine keep?

An engine that keeps no old versions has one copy of each row. A reader and a writer of the same row must then take turns, or the reader sees a write that may still roll back. Classic two-phase locking (2PL) makes them take turns: a reader holds a shared lock, and a writer waits for it.

Some engines avoid taking turns by never running two transactions at once. [H-Store][hstore] and its successor VoltDB split the data into partitions and run each partition's transactions one at a time, on one thread. Redis does the same for the whole store. With no concurrent transactions, there is nothing to check. For short transactions this is very fast. A long one stalls everything behind it.

Keeping old versions lets a reader and a writer touch the same row at once. The writer makes a new version, and the reader keeps reading the old one. Readers never block writers, and writers never block readers. Two writers of the same row still conflict, and versions do nothing about that.

### Where versions live

Versions can live at any layer of the engine, and the layer sets the unit that gets copied:

| Layer | Unit | How a reader finds its version | Examples |
| --- | --- | --- | --- |
| Access methods | a row, a key, a cell, or a fact | checks the transaction or timestamp stored with each version | Postgres, InnoDB, RocksDB snapshots, Bigtable cells, Datomic |
| Buffer pool | a page, or a path of pages up to the root | keeps a copy of the page as it was, or keeps the root it started from | SQL Server database snapshots, LMDB |
| Below the buffer pool | a page as of a log position | asks storage for the page as of its LSN | Aurora, Neon |
| Operating system | a memory page | each process keeps its own page table after `fork` | Redis snapshots, early HyPer |
| Disk | a block or an extent | mounts the snapshot as its own volume | ZFS and btrfs snapshots, EBS snapshots |

The lower the layer, the coarser the unit, and the less it knows about transactions. A row version records which transaction wrote it, so the engine can give every transaction its own snapshot. A memory page or a disk block knows nothing of transactions. Copying it gives one consistent instant of everything, which suits a backup or one long read. [HyPer][hyper-fork] (2011) ran analytical queries in a forked child process, so the query read a frozen copy of memory while transactions went on in the parent. But a fork gives one snapshot, not one per transaction, and it can't detect write conflicts at all.

The layer sets a lower limit on the unit, not the unit itself. Rows, keys, cells, and facts all live at the access methods. There the data model picks the unit: Bigtable versions each cell, Postgres each row, and Datomic each fact, which it never overwrites, so every past state stays readable.

### How row versions are stored

Most engines keep row versions. [Wu et al.][wu-mvcc] split the design of row versions into three choices, plus the protocol that checks conflicts, which comes [later](#how-does-the-engine-check):

- **Version storage.** *Append-only* writes each new version as a whole row in the same table, and links the versions in a chain, oldest to newest or newest to oldest. *Time-travel* keeps the newest version in the table and moves older ones to a separate table. *Delta* updates the row in place, and keeps only the changed values of older versions in an undo area.
- **Garbage collection.** *Tuple-level* collection examines versions one by one. Background threads can scan for dead versions, which the paper calls vacuuming. Or transactions can clean up the dead versions they pass on a chain, which Hekaton calls cooperative cleaning. *Transaction-level* collection frees all the versions of a transaction at once, when no running transaction can still see any of them.
- **Index management.** With *physical pointers*, an index entry points to one version, so every new version needs a new entry in every index. With *logical pointers*, an index entry holds a fixed ID for the row, and a lookup goes through one more step to find the chain.

Real systems mix the choices freely. From the paper's Table 1:

| System | Version storage | Garbage collection | Index pointers |
| --- | --- | --- | --- |
| Postgres | append-only, oldest to newest | tuple-level, vacuuming | physical |
| MySQL InnoDB | delta | tuple-level, vacuuming | logical (primary key) |
| Oracle | delta | tuple-level, vacuuming | logical (tuple ID) |
| Hekaton | append-only, oldest to newest | tuple-level, cooperative | physical |
| HyPer | delta | transaction-level | logical (tuple ID) |

The paper's main finding goes against the field's habits: "the version storage scheme is one of the most important components to scaling an in-memory MVCC DBMS in a multicore environment." Research had mostly tuned the protocol. [What survives a crash](/programming/what-survives-a-crash.html#undo-log-or-old-versions-in-place) covers what the same storage choice means for recovery: a delta engine needs an undo log, and an append-only one leaves dead versions behind.

### What versions cost

Versions help most workloads, which is why nearly every major engine keeps them. But each design choice above has a price:

- **Space.** Every update leaves an old version behind, until no running transaction could still need it.
- **Cleanup.** Something must remove dead versions: `VACUUM` in Postgres, purge threads in InnoDB. One long-running transaction keeps alive every version written since it started. In Postgres that means bloated tables. In InnoDB the undo log grows, and in Oracle a long query can fail with "snapshot too old" once the undo it needs is overwritten. LMDB has the same problem one layer down: a reader that holds an old root keeps every page freed since then from being reused, so the file grows.
- **Extra writes.** Postgres uses physical pointers, so an update writes a new row and a new entry in every index on the table. A [heap-only tuple][pg-hot] (HOT) update avoids the index entries, when no indexed column changes and the new version fits on the same page.
- **Slower reads.** A reader may walk back through a chain of versions to find the one its snapshot can see. Wu et al. found delta storage slowest for table scans, because each old version must be rebuilt from its deltas.
- **Taking snapshots.** A Postgres snapshot isn't one number. Postgres numbers transactions when they start, but they commit in another order, so a snapshot also lists every transaction still running. Building that list was a bottleneck with thousands of connections, until Postgres 14 made it much cheaper.

Some engines skip versions, or make them optional:

- **SQL Server** runs `READ COMMITTED` with locks by default: readers take short shared locks. [Row versioning][sqlserver-versioning] is opt-in, partly because by default the old versions live in `tempdb` and add load there.
- **SQLite** in its default [rollback-journal mode][sqlite-locking] locks the whole database file: a writer waits for readers to finish before it commits. Its [WAL mode][sqlite-wal] gives each reader a snapshot as of its start, while one writer appends to the log.
- **H-Store, VoltDB, and Redis** run transactions one at a time, as above.

Versions pay off when long reads overlap writes. A workload of short writes and few long reads gains little from them, and still pays for the cleanup.

## What does the engine check?

A conflict is two accesses to the same item, where at least one is a write. The engine must pick what "the same item" means. That choice has two parts, because a transaction can read an item that exists, or search for items that don't exist yet.

### Items that exist

For items that exist, the unit can be a row or key, a page, a table, or the whole database. Gray et al. (1976) showed how one lock table can serve several units at once. A transaction that locks a row first takes an *intention* lock on its table (IS or IX), so a transaction that wants the whole table sees that someone is working inside it. MVCC engines still lock tables. InnoDB takes IS and IX locks on them. Postgres takes a light lock on each table a query touches, so `ALTER TABLE`, which needs the whole table to itself, waits until the query finishes.

### Items that don't exist yet

A transaction that searches for rows can miss a row that a concurrent transaction inserts. That new row is a *phantom*. No unit for existing items can catch it, because a lock or a version on a row that doesn't exist yet can't be taken. The unit must cover rows before they exist:

- **A container:** a page, an index leaf, or a table that a new row would land in.
- **A key range:** InnoDB's *next-key locks* cover an index entry and the gap before it, so an insert into the gap must wait.
- **A predicate:** the search condition itself, as in Eswaran et al.'s predicate locks. Real engines rarely check predicates directly, because deciding whether two predicates overlap is expensive.

Versions don't help here. Wu et al. leave ranges out of their study for this reason: "multi-versioning does not bring any benefits to phantom prevention." A snapshot does keep a transaction's own search results stable, because rows inserted later aren't in its snapshot. But that protects reads, not conflicts. Two transactions can still each search, find nothing, and insert rows that the other's search should have found.

[Silo][silo] (2013) shows that the two questions are independent. It keeps no old versions for read-write transactions, yet it is serializable, phantoms included. Each leaf of its index carries a counter that goes up whenever the leaf changes. A transaction records the counters of the leaves it scanned, and at commit, it aborts if any of them changed. That counter is a change counter, not a kept copy: it says that something changed, but it can't return the old contents. Wu et al.'s design does the reverse. It keeps row versions, checks no ranges, and so doesn't address phantoms.

## How does the engine check?

Once the engine knows what to watch, it needs a way to catch a conflict. There are four, plus a way to avoid checking at all. Each works whether or not the engine keeps versions:

| Mechanism | When the order is fixed | How it catches a conflict | Examples: keeps nothing | Examples: keeps versions |
| --- | --- | --- | --- | --- |
| Locks (2PL) | as transactions take their locks | the second access waits, and a deadlock aborts someone | System R, SQL Server by default | InnoDB `SERIALIZABLE`; Postgres's write locks |
| Timestamps (TO) | at the start, by timestamp | a write aborts if a transaction with a later timestamp already read the item | basic TO, in textbooks | MVTO in Wu et al.; CockroachDB's timestamp cache, in a distributed form |
| Validation (OCC) | at commit | at commit, the transaction checks that nothing it read has changed | Silo | Hekaton, RocksDB optimistic transactions |
| Dependency graph | never written down: it only ensures that some order exists | it tracks read-write edges between concurrent transactions, and aborts when they could form a cycle | graph testing, in textbooks | Postgres `SERIALIZABLE` (SSI) |
| One writer at a time\* | by arrival | nothing to catch: writes never overlap | H-Store, VoltDB, Redis | LMDB |

\* One writer at a time isn't a way to check for conflicts. It makes checking unnecessary: two writes can't conflict if they never overlap. H-Store and Redis run one transaction at a time. LMDB lets readers run beside its one writer, on the old pages.

Whether waiting or aborting is cheaper depends on the hardware. [Agrawal, Carey, and Livny][agrawal-cc-perf] (1987) traced the contradictory results of earlier studies to their assumptions about resources. When the CPUs and disks are busy, locking wins: every restart redoes work on the resource that is already the bottleneck. Optimistic validation wins only when resources sit mostly idle, so wasted work costs nothing and the extra concurrency pays off. [Five models of performance](/programming/performance-models.html) covers the bottleneck reasoning.

[Making reads go brrrr](/programming/making-reads-go-brr.html#serializable-yes) follows the same four, plus Calvin's deterministic order, through distributed systems, and asks what each one costs a read.

The mechanism is mostly independent of the other two answers. Every mechanism appears in both example columns, at least in textbooks. InnoDB and Silo both protect ranges, one with gap locks, the other with leaf counters, but one locks and the other validates. The independence has limits, though:

- **Some mechanisms gain from versions, and SSI needs them.** A timestamp protocol over versions lets a late reader read an older version instead of aborting. The dependency graph of serializable snapshot isolation (SSI) runs on top of snapshots, so it needs them.
- **A single writer collapses all three.** LMDB versions pages, but it lets only one write transaction run at a time. Its unit is the whole database, and its mechanism is one mutex.

## One trade-off, three prices

Each of the three answers has a granularity, and every granularity trades bookkeeping against precision. A coarse unit is cheap to track but imprecise, and each answer pays for imprecision in a different way:

| | Fine unit | Coarse unit | The price of a coarse unit |
| --- | --- | --- | --- |
| Locks | many locks, a big lock table | few locks, cheap to manage | **blocking:** a transaction waits on a row it never touches, because it shares a page with one that is locked |
| Versions | many small versions, much metadata to clean up | little metadata | **copying:** changing one row copies the whole page, or the whole path of pages up to the root |
| Conflict checks | many read markers | few read markers | **false aborts:** a transaction aborts over a conflict that didn't happen |

For reads, MVCC turns the first price into the second. Readers no longer block, so the version unit only decides what gets copied. Who conflicts with whom moves to a separate choice, the conflict unit, and the two can differ:

| Engine | Version unit | Conflict unit |
| --- | --- | --- |
| Postgres | row | row |
| RocksDB optimistic transactions | key | key, checked at commit |
| LMDB | page, and its path to the root | the whole database: one writer |
| A `fork` snapshot | memory page | none: the snapshot is read-only |

Postgres's SSI shows the third price at work. To catch write skew, it records what each transaction read with *SIREAD* locks. They start at the row. When there are too many, Postgres trades them up for one lock on the page, then on the whole table ([Ports and Grittner][ports-grittner]). This is Gray's lock escalation from 1976, almost unchanged, and it costs the same thing: a coarser record of reads means more transactions abort over conflicts that didn't happen.

## Isolation levels, built two ways

An isolation level is a promise about which anomalies can't happen. Locks and versions are two ways to keep it. The SQL standard defines its levels by the anomalies they forbid, with lock-based engines in mind, and says nothing about how to forbid them. [Berenson et al.][berenson-critique] (1995) showed what that leaves out. Each level can be built either way:

| Level | With locks | With versions |
| --- | --- | --- |
| `READ UNCOMMITTED` | reads take no locks, so they can see uncommitted writes | pointless, since a snapshot never holds uncommitted writes; [Postgres][pg-iso] treats it as `READ COMMITTED` |
| `READ COMMITTED` | short read locks, released after each read | a new snapshot for each statement |
| `REPEATABLE READ` | read locks on rows, held until commit | one snapshot for the whole transaction: snapshot isolation |
| `SERIALIZABLE` | read locks held until commit, plus locks on ranges or predicates | versions alone can't do it; add SSI (Postgres), or go back to locks (InnoDB) |

The names don't always match the table. InnoDB's `REPEATABLE READ` reads from one snapshot, but its updates and locking reads see the newest committed version instead, so it isn't quite snapshot isolation.

Versions make the lower levels almost free: reads take no locks and never block. The level that versions give naturally is snapshot isolation, and it doesn't fit the standard's ladder. It prevents phantoms that lock-based `REPEATABLE READ` allows, because rows inserted later aren't in the snapshot. And it allows write skew, which lock-based `REPEATABLE READ` prevents: there, each transaction's read locks block the other's write, so the two deadlock and one aborts. The [doctors example](/programming/isolation-and-consistency.html#the-anomalies-each-axis-rules-out) shows the anomaly.

So at `SERIALIZABLE`, the two big open-source engines part ways. Postgres keeps its snapshots and adds SSI, which catches the read-write edges that make write skew. InnoDB keeps snapshots for its lower levels, but under `SERIALIZABLE` it turns plain reads into locking reads. Its next-key locks then cover the ranges that the reads searched.

## The whole picture

Every engine above answers the three questions. Put side by side:

| Engine | What it keeps | Unit for items that exist | Unit for items that don't exist yet | Mechanism | Serializable? |
| --- | --- | --- | --- | --- | --- |
| Postgres, `REPEATABLE READ` | row versions | row, writes only | none | first updater wins | no: write skew |
| Postgres, `SERIALIZABLE` | row versions | row | SIREAD locks, from row up to page and table | dependency graph (SSI) | yes |
| InnoDB, `SERIALIZABLE` | row versions, through its undo log | row | next-key locks on the index | locks | yes |
| Hekaton, serializable | row versions | row | repeats each scan at commit | validation | yes |
| Silo | nothing, for read-write transactions | record | a counter on each index leaf | validation | yes |
| LMDB | pages, copied up to the root | the whole database | the whole database | one writer | yes, trivially |
| System R | nothing | row or page, with intention locks | predicate or index locks | locks | yes |
| H-Store, VoltDB | nothing | the whole partition | the whole partition | one thread per partition | yes, trivially |

Read down a column, and the engines vary along that question alone. Keeping versions buys readers that never block. The unit for items that don't exist yet decides phantoms. The mechanism decides whether a conflict waits or aborts, and when. "We use MVCC" answers only the first column.

## References <!-- omit in toc -->

1. [Granularity of Locks and Degrees of Consistency in a Shared Data Base][gray-granularity] — Gray, Lorie, Putzolu, Traiger, 1976; lock units, intention locks, and the degrees of consistency
2. [The Notions of Consistency and Predicate Locks in a Database System][eswaran-predicate] — Eswaran, Gray, Lorie, Traiger, CACM 1976; phantoms and predicate locks
3. [Concurrency Control and Recovery in Database Systems][bhg] — Bernstein, Hadzilacos, Goodman, 1987; locking, timestamp ordering, certifiers, and multiversion protocols
4. [Multiversion Concurrency Control—Theory and Algorithms][bernstein-goodman] — Bernstein, Goodman, TODS 1983; serializability theory for multiversion databases
5. [An Empirical Evaluation of In-Memory Multi-Version Concurrency Control][wu-mvcc] — Wu, Arulraj, Lin, Xian, Pavlo, VLDB 2017; version storage, garbage collection, index management, and protocol as separate choices
6. [A Critique of ANSI SQL Isolation Levels][berenson-critique] — Berenson et al., SIGMOD 1995; the levels built with locks, and snapshot isolation
7. [Speedy Transactions in Multicore In-Memory Databases][silo] — Tu, Zheng, Kohler, Liskov, Madden, SOSP 2013; Silo, with optimistic validation and index leaf counters for phantoms
8. [High-Performance Concurrency Control Mechanisms for Main-Memory Databases][larson-hekaton] — Larson et al., PVLDB 2011; Hekaton's optimistic and pessimistic multiversion protocols, with scans repeated at commit
9. [Serializable Snapshot Isolation in PostgreSQL][ports-grittner] — Ports, Grittner, VLDB 2012; SIREAD locks and their escalation
10. [HyPer: A Hybrid OLTP&OLAP Main Memory Database System Based on Virtual Memory Snapshots][hyper-fork] — Kemper, Neumann, ICDE 2011; analytical queries in forked snapshots
11. [The End of an Architectural Era][hstore] — Stonebraker et al., VLDB 2007; H-Store, with single-threaded partitions
12. [Transaction Isolation][pg-iso] — PostgreSQL docs; each level, and first-updater-wins under `REPEATABLE READ`
13. [Heap-Only Tuples][pg-hot] — PostgreSQL docs; updates that skip the indexes
14. [Transaction Locking and Row Versioning Guide][sqlserver-versioning] — SQL Server docs; locking `READ COMMITTED`, and the version store in `tempdb`
15. [File Locking and Concurrency in SQLite Version 3][sqlite-locking] — SQLite docs; the rollback journal's database locks
16. [Write-Ahead Logging][sqlite-wal] — SQLite docs; snapshots for readers in WAL mode
17. [Concurrency Control in Distributed Database Systems][bernstein-goodman-81] — Bernstein, Goodman, ACM Computing Surveys 1981; 48 methods, each a read-write technique paired with a write-write one
18. [Concurrency Control Performance Modeling: Alternatives and Implications][agrawal-cc-perf] — Agrawal, Carey, Livny, TODS 1987; locking beats restarts when resources are limited

[gray-granularity]: https://jimgray.azurewebsites.net/papers/granularity%20of%20locks%20and%20degrees%20of%20consistency%20rj%201654.pdf "Granularity of Locks and Degrees of Consistency in a Shared Data Base"
[eswaran-predicate]: https://dl.acm.org/doi/10.1145/360363.360369 "The Notions of Consistency and Predicate Locks in a Database System"
[bhg]: https://www.microsoft.com/en-us/research/people/philbe/book/ "Concurrency Control and Recovery in Database Systems"
[bernstein-goodman]: https://dl.acm.org/doi/10.1145/319996.319998 "Multiversion Concurrency Control—Theory and Algorithms"
[bernstein-goodman-81]: https://dl.acm.org/doi/10.1145/356842.356846 "Concurrency Control in Distributed Database Systems"
[agrawal-cc-perf]: https://sfu-db.github.io/dbsystems/Papers/p609-agrawal.pdf "Concurrency Control Performance Modeling: Alternatives and Implications"
[wu-mvcc]: https://www.vldb.org/pvldb/vol10/p781-Wu.pdf "An Empirical Evaluation of In-Memory Multi-Version Concurrency Control"
[berenson-critique]: https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/tr-95-51.pdf "A Critique of ANSI SQL Isolation Levels"
[silo]: https://dl.acm.org/doi/10.1145/2517349.2522713 "Speedy Transactions in Multicore In-Memory Databases"
[larson-hekaton]: http://vldb.org/pvldb/vol5/p298_per-akelarson_vldb2012.pdf "High-Performance Concurrency Control Mechanisms for Main-Memory Databases"
[ports-grittner]: https://vldb.org/pvldb/vol5/p1850_danrkports_vldb2012.pdf "Serializable Snapshot Isolation in PostgreSQL"
[hyper-fork]: https://doi.org/10.1109/ICDE.2011.5767867 "HyPer: A Hybrid OLTP&OLAP Main Memory Database System Based on Virtual Memory Snapshots"
[hstore]: https://www.vldb.org/conf/2007/papers/industrial/p1150-stonebraker.pdf "The End of an Architectural Era (It's Time for a Complete Rewrite)"
[pg-iso]: https://www.postgresql.org/docs/current/transaction-iso.html "PostgreSQL: Transaction Isolation"
[pg-hot]: https://www.postgresql.org/docs/current/storage-hot.html "PostgreSQL: Heap-Only Tuples (HOT)"
[sqlserver-versioning]: https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide "SQL Server: Transaction Locking and Row Versioning Guide"
[sqlite-locking]: https://www.sqlite.org/lockingv3.html "SQLite: File Locking and Concurrency"
[sqlite-wal]: https://www.sqlite.org/wal.html "SQLite: Write-Ahead Logging"
