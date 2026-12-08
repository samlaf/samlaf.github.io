---
title:  "Carving a database at its joints"
series: "Databases, Part 1"
series_url: "/programming/db-series-intro.html"
category: programming
date:   2026-11-20
---

> This is Part 1 of a seven-part [series on databases](/programming/db-series-intro.html).
>
> 1. **Carving a database at its joints** — *where the copies go*: every distributed database as one engine, cut where it splits, where it replicates, and where it decides what commits.
> 2. **[Versions and conflicts](/programming/versions-and-conflicts.html)** — *copies in time*: what one engine keeps of the past, what it checks for conflicts, and how.
> 3. **[Making reads go brrrr](/programming/making-reads-go-brr.html)** — *which copy a read may use*: what each rung of consistency costs a read, and when a read must leave a trace for writers.
> 4. **[Database caches](/programming/db-caches.html)** — *copies filled on demand*: what a cache does when an entry is missing, stale, or ahead of its source.
> 5. **[Derived data](/programming/derived-data.html)** — *copies computed from changes*: keeping a view current by computing each change's effect, and knowing when its inputs are complete.
> 6. **[What survives a crash](/programming/what-survives-a-crash.html)** — *one machine fails*: steal, force, and where a changed page goes decide what the log must hold.
> 7. **[Who fails?](/programming/who-fails.html)** — *every copy fails at once*: replication masks faults that strike one copy at a time, and copies the rest.

> [The second principle is] that of dividing things again by classes, where the natural joints are, and not trying to break any part, after the manner of a bad carver.
> -- Plato, *Phaedrus* 265e

- [Database engine and its interfaces](#database-engine-and-its-interfaces)
- [Three choices: replicate, split, validate](#three-choices-replicate-split-validate)
  - [Replication: where data is copied](#replication-where-data-is-copied)
  - [Splitting: where data divides](#splitting-where-data-divides)
  - [Validation: where accesses meet](#validation-where-accesses-meet)
    - [Ordering: a time but no place](#ordering-a-time-but-no-place)
    - [Versions: where a read can skip the decider](#versions-where-a-read-can-skip-the-decider)
- [How the three choices fit together](#how-the-three-choices-fit-together)
- [Four designs up close](#four-designs-up-close)
  - [Aurora: the log is the database](#aurora-the-log-is-the-database)
  - [CockroachDB: every range decides for itself](#cockroachdb-every-range-decides-for-itself)
  - [DSQL: every layer its own fleet](#dsql-every-layer-its-own-fleet)
  - [Calvin: the log comes first](#calvin-the-log-comes-first)
- [Conclusion: the whole picture](#conclusion-the-whole-picture)

## Database engine and its interfaces

If Plato were alive today and tasked with scaling a database engine, he would look for the natural joints at which to carve it.

This post does just that. It treats every distributed database it covers, from sharded Postgres to Spanner, Aurora, and Calvin, as the same engine cut in different places. Each design makes three choices: where it splits the data, where it replicates it, and where, if anywhere, it checks for conflicts. Two rules tie the choices together. Where a design makes them tells you how many nodes can write, how much work each replica repeats, and whether your schema has to know about shards.

These choices build on Alex Miller's [Decomposing Transactional Systems][miller-decomposing]: every transactional system executes, orders, validates, and persists. Miller lays these steps out in time. This post also places them in space, at the engine's joints. It narrows *persist* to *replicate*, where copies leave for other nodes, and adds one step, *split*. Three of the steps sit at a joint: split, replicate, and validate. Those are the three choices. Execution and ordering need no particular joint, so they have a time but no place.

![One engine: the buffer pool and the log side by side above the disk, with what crosses each interface](/assets/db-cuts/01-engine-stack.svg)

The joints are the interfaces that connect components, from SQL statements at the top to disk blocks at the bottom:[^hellerstein]

- **SQL:** parse, plan, and execute queries. The planner picks an access method for each table, such as an index or a full scan, and the executor asks it for rows.
- **Access methods:** tables and indexes, stored as heaps, B-trees, or LSM trees. They turn a request for a row or a key into reads and writes of pages. Each change to a page also produces a log record.
- **Buffer pool:** hot pages in RAM. Reads stop here, or go to the data files on a miss. Before it writes a dirty page back, the buffer pool flushes the log up to that page's log sequence number (LSN). That way, after a crash, recovery can undo any uncommitted changes the page carried to disk.
- **Log:** the recovery log, kept beside the buffer pool. A commit is durable once its records are on disk. After a crash, recovery rebuilds pages from the redo records in the log.[^log-truth]
- **Disk:** blocks that hold the data files and the log files.
- **Concurrency control:** it works at every layer, so it sits beside the stack, cut by the same joints. SQL commits each transaction and picks the snapshot it reads. The access methods take row and key locks, which last the whole transaction, and keep old row versions for MVCC. The buffer pool and the log take latches, which last only a moment: on a page while a thread changes it, and on the log buffer while a thread appends to it. The log latch also hands out each LSN, so it fixes the order of writes inside the engine. The disk takes no part, unless storage offers a conditional write.

[^hellerstein]: Hellerstein, Stonebraker, and Hamilton's [Architecture of a Database System][hellerstein-arch] (2007) draws the main components as blocks, not as a stack. Its Figure 1.1 puts the access methods, buffer manager, lock manager, and log manager side by side in one transactional storage manager, next to a process manager and shared utilities. This post puts the parts in a line for simplicity, so that each interface is one joint. Process management and the shared utilities don't change where a design splits or replicates, so the figure leaves them out.

[^log-truth]: Which copy is the source of truth depends on the design. Without `force`, a commit may reach only the log, so the log is the truth and the data files are a copy. The log then holds redo records, plus undo records if uncommitted changes can reach the data files, as in ARIES. With `force`, every commit is already in the data files, so they are the truth, and the log holds only undo records, as in SQLite's rollback journal.

## Three choices: replicate, split, validate

Past one machine, the engine runs on many nodes. Here a node is one machine that runs some adjacent layers of the stack: the whole engine, as in a classic shard, or only part of it, as when compute nodes run the top layers over a storage service. A design makes three choices: it replicates the data, splits it, and validates accesses to it. Replication and splitting each buy something, and each puts a promise to the application at risk. Validation keeps one of those promises:

![Two columns. Replicate copies the data. It buys durability, availability, and read scaling, and it puts consistency at risk, because a copy can be stale. Consistency is kept by read routes: ask the node that decides writes, or wait for the copy to catch up. Read routes sit at no joint, so they are outside this post. Split shards the data. It buys write scaling and data size, and a failure stays in one slice. It puts isolation at risk, because a transaction can span slices. Isolation is kept by validation, which checks each item's conflicts in one place, at the validation joint. Where that place sits decides whether splitting still scales writes](/assets/db-cuts/01b-three-choices.svg)

Each choice sits at one of the engine's joints. Sharding splits the data at the **split joint**: the interface where each request is routed to the node that owns its slice of the data. Above it, every node sees the whole database. Below it, each slice has one owner. Writes are replicated at the **replication joint**: the interface where a write leaves the node that decides it, for its replicas. Conflicts are checked at the **validation joint**: the interface where every access the isolation level cares about must pass.

Most people know the classic sharded database. A router above SQL sends each query to the shards that hold its rows. Each shard is an ordinary database: it validates its own writes and has its own replicas. Vitess (sharded MySQL) and Citus (sharded Postgres) both work this way.[^citus] The engines under them still differ in how they replicate. Postgres ships its write-ahead log (WAL), a log of page changes. MySQL ships its binlog, a log of row changes.

[^citus]: Citus is a Postgres extension, not a fork. Postgres lets an extension take over query planning, and Citus uses this to rewrite each query into SQL on the shard tables, which are ordinary Postgres tables on the workers. Commits that span shards use Postgres's own two-phase commit (`PREPARE TRANSACTION`). MySQL has no planner hook like Postgres's, and Vitess runs as a separate proxy in front of it.

Sharded designs like these split first, then validate and replicate within each slice. [Calvin](#calvin-the-log-comes-first) orders first, then replicates, then splits, and validates last, in each partition.

![Two trees. Left, Vitess splits, then replicates: a router branches by key into two shards, a to m and n to z; each shard decides what commits for its keys, and copies its changes to a stack of replicas. Right, Calvin orders, replicates, then splits: one sequencer decides the order for every key, and copies it to three replicas; each replica then branches by key into two partitions, so every replica runs every transaction](/assets/db-cuts/02-two-sequences.svg)

This figure shows only the sequence. Any joint can be a design's split joint or replication joint, and, as we'll see, its validation joint. The three choices are not fully independent, though. For example, a replica must never be left to choose between conflicting writes, so the replication joint never sits above the validation joint.

![One engine stack from the application down to disk. At each of the four joints, the left half of the line names the family that splits the data there, and the right half names what a design ships when it replicates there](/assets/db-cuts/03-joints-map.svg)

This post names each joint by its place: above SQL, below SQL, below the access methods, and below the buffer pool and log. All three choices are joints: places in the stack, not moments in time. Designs also differ in *when* they act: whether they replicate a write before or after it commits, and whether they decide what commits before, during, or after execution. [How the three choices fit together](#how-the-three-choices-fit-together) works out how the choices constrain each other, in place and in time.

### Replication: where data is copied

A replicated database ships each write from the node that decides it to its replicas, almost always as a log.[^not-a-log] Layers above the replication joint handle each write once, on the node that decides it. Layers below it handle each write on every replica: each one receives the stream and applies it. That is why replication never scales writes.

[^not-a-log]: Three exceptions. Leaderless systems, such as Dynamo and Cassandra, have no node that decides: a coordinator sends each write to a quorum of replicas, and replicas that miss one catch up by comparing state, not by replaying a log. State-based CRDTs ship their state, or a delta of it, and merge it. [Validation](#validation-where-accesses-meet) shows when a design can skip deciding this way. And a new replica first copies a snapshot of the data files, then switches to the log to keep up.

![One write runs down the primary's stack and leaves for the replicas at four heights: a physical log below the buffer pool, an object log below the access methods, a logical log below SQL, and a command log above SQL. Each replica runs every layer below the joint where the write left](/assets/db-cuts/04-replication-paths.svg)

A higher replication joint repeats more work on each replica, but it usually ties the replicas less tightly to the primary's internals:

1. **Physical log.** Postgres ships its WAL, so its replicas only rebuild pages. This is the cheapest way to replicate, but each replica must match the primary byte for byte: same version, same indexes, every table.
2. **Object log.** FaRM ships the new value of each object a transaction wrote, to that object's backups. Its indexes are objects too, so a backup only copies values into memory and never runs the access methods. But a backup holds a byte-for-byte copy of its primary's memory, so this is still physical replication, with objects in place of pages. It buys little over a physical log: FaRM keeps its data in memory and has no pages, so objects are what it logs.
3. **Logical log.** MySQL keeps a physical WAL for durability on each node, like Postgres, but ships its binlog to replicas. Its replicas run their own access methods, so they can run another version or storage engine, keep their own indexes, or replicate only some tables. Outside consumers can also read the binlog for change data capture.[^engine-log]
4. **Command log.** Calvin ships the inputs of each transaction, as blockchains do. The log is small, and no replica depends on another to run a transaction. But every replica runs every transaction on its own, and all of them must reach the same result. So execution must be deterministic.[^statement] That has [benefits][deterministic-overview], and one main cost: transactions can't race for locks, as they do in Postgres or MySQL, because each race could have a different winner on each replica. Instead, every replica takes its locks in the order the log fixes.

[^statement]: MySQL shows what happens without it. Its binlog can also log SQL statements instead of row changes, which makes it a command log. But a statement that calls `UUID()`, or an `UPDATE … LIMIT 10` without an `ORDER BY`, can change different rows on each replica. MySQL now logs row changes by default, and its mixed mode switches to rows for any statement it deems unsafe. MySQL 8.0.34 [deprecated][mysql-binlog-deprecation] the choice of format, so logging row changes will become the only option.

[^engine-log]: The engine sets the usual choice, not a hard limit. Postgres also offers logical replication, and Aurora MySQL ships physical redo to its storage instead of the binlog.

Replication also raises questions that cut across the copies rather than through the stack, such as how many copies must hold a write before it commits. They set durability and consistency, but they don't move any joint, so this post sets them aside.[^four-questions] One result matters here: a replica can lag the node that decides writes. So replicas scale only the reads that can tolerate some lag. A read that must see the latest write either asks that node, or waits until its replica has caught up.

[^four-questions]: Replication raises four questions, and only the first sits at a joint:

    1. **What crosses to the replicas?** Pages, objects, rows, or transactions. That is the replication joint.
    2. **Who orders the writes, if anyone?** One leader, a quorum, or nobody, when writes merge. In a design that decides, the decider fixes the order, as [rule 1](#how-the-three-choices-fit-together) requires.
    3. **How many copies must hold a write before it commits?** Out of N copies, primary included, that number is the *write quorum*, which Paxos calls Q2. With enough copies, a failover or a read is sure to find the write:
        - *Asynchronous (Q2 = 1):* the primary commits alone. This is the default in Postgres and MySQL, and a failover can lose the last few commits.
        - *Semi-synchronous (Q2 = 2):* the primary waits for one replica, as in MySQL's semi-sync or a Postgres primary with one synchronous standby.
        - *Quorum (Q2 = a majority, or any k of N):* CockroachDB waits for a Raft majority, and Aurora for four of six storage copies.
        - *All (Q2 = N):* chain replication commits a write once it reaches the tail of the chain, and Kafka with `acks=all` waits for every replica in a partition's in-sync set. One failed replica blocks every write until a separate service, such as Kafka's controller, removes it.

        What a replica acknowledges matters too: that it received the write, flushed it to disk, or applied it. Postgres lets you choose with `synchronous_commit` (`remote_write`, `on`, or `remote_apply`). Only an applied write is visible to a client that reads from the replica.
    4. **Which failures stall the group until someone detects them?** Under Raft, the leader's. When every write must reach every replica, any replica's. The survivors carry on through every other failure.

    Topology (star, chain, or tree; push or pull; stream or batch) is how a group carries out answers 3 and 4. It changes the cost and the lag, not the guarantees.

    Questions 2 to 4 play out inside each replica group, which this post treats as one decider. They set what a group costs, how it fails, and how fresh its reads are, but not where it sits in the stack.

### Splitting: where data divides

In the [classic picture](#three-choices-replicate-split-validate), sharding is a router above SQL. Each shard is a whole engine that owns a horizontal slice of the database, and the router knows which shard holds each row. People call this design shared nothing. The classic alternatives are shared disk, where every compute node sees the data as one uniform space of block addresses, and shared memory, which is one machine.

These names fit modern databases poorly, for two reasons:

1. They describe hardware: what the processors physically share. Cloud databases run their parts as services on separate machines, so by that measure almost all of them are shared nothing, and the label stops telling them apart. Spanner and CockroachDB, for example, are shared nothing, yet every SQL node reads and writes one shared key-value store.[^ziegler]
2. They suggest that only shared nothing splits the data. But storage splits a shared disk into segments too, by page address instead of by row. Aurora has no visible shards, yet its storage service is sharded underneath.

[^ziegler]: [Ziegler, Bernstein, Leis and Binnig][ziegler-cidr23] (CIDR 2023) make a similar point: shared nothing versus shared disk no longer predicts how a system scales.

Every design that grows past one machine splits its data into slices somewhere. What tells designs apart is the interface through which requests reach each slice's owner: SQL queries, key-value reads and writes, reads of records in remote memory, or pages and log records. That interface is the split joint.

So this post reads "shared X" as the name of a split joint, not of hardware. **Shared X: every node above X can reach all of X; behind X's interface, the data is split into slices, each with one owner.** Sharing means common access, not copies: the nodes above may cache what they read, but none holds its own durable copy. Above X, each node runs its own instance of every layer. Read this way, the three classic names grow into five families of "shared X": shared memory, shared nothing, shared key-value store, shared buffer pool, and shared disk.

Every family that spans machines has two designs, and they differ in the same way: whether the nodes that hold the data decide what commits, or other nodes do. This post calls them owner-decider and separate-decider. Two families add a third design. In shared disk, a single writer decides, over storage that spans many machines, as in Aurora, Azure SQL Hyperscale, PolarDB, AlloyDB, and Neon. In the shared key-value store, leaderless stores such as Cassandra and Riak let no one decide. Who decides, not the family, also sets whether the slices show: whether a transaction pays for a commit protocol to cross them. [Validation](#validation-where-accesses-meet) shows why the choice of decider shapes the rest of a design, and [the grid at the end](#conclusion-the-whole-picture) places every design by family and by who decides.

![Five columns, one per family, each a stack of SQL, access methods, buffer pool and log, and disk under the application. Shared memory is one machine that runs the whole stack. In the other four, a blue line marks the split joint: above it, three nodes each run the upper layers over the whole database; below it, three slices each have one owner that runs the lower layers, and arrows show any node reaching any slice. Shared nothing splits above SQL, and SQL queries cross the line. Shared key-value store splits below SQL, and key-value reads and writes cross. Shared buffer pool splits below the access methods, and remote memory reads cross. Shared disk splits below the buffer pool and log, and pages and log records cross. The lower the split joint, the more layers each node runs over the whole database. Two rows below name each family's designs by who decides. Owner-decider: Vitess and Citus, CockroachDB and Spanner, FaRM, and Aurora Multi-Master. Separate-decider: Calvin, DSQL and FoundationDB, NAM-DB, and Oracle RAC](/assets/db-cuts/05b-split-families.svg)

**Shared memory** is one machine. Its threads check conflicts in RAM, through one buffer pool and one lock table.[^per-core] Scaling it up means buying a bigger machine. **Read replicas** add machines for reads, but every write still goes through one primary.

[^per-core]: One machine need not share its memory. VoltDB runs one single-threaded partition per core, and ScyllaDB, built on the Seastar framework, gives each core its own slice of the data and its own memory. Cores talk by passing messages, so inside the box these designs are shared nothing. Across machines, ScyllaDB is leaderless, like Cassandra.

**Shared nothing** splits above SQL. The two designs differ in who decides: each shard, for its own rows, or one ordered log, before any shard runs.

- **Routed shards.** Each shard is an ordinary database with its own replication, and a router above SQL sends each query to the shards that hold its rows. Routers range from simple to smart, but they all split at the same joint. At the simple end, the application picks the shard itself, or a proxy such as [Figma's DBProxy][figma-dbproxy] forwards each statement, and cross-shard work is the application's problem. Vitess sits in between: it forwards most statements to one shard, but can also fan a query out and merge the results. At the smart end, the router is a query planner, as in Citus, Greenplum, and Teradata. A coordinator splits a query into fragments, sends them to the nodes that own the data, and merges the results. For `SELECT region, sum(amount) FROM orders WHERE status = 'paid' GROUP BY region`, each node sums its own rows and returns a small partial result. Joins on a key other than the shard key must first move rows to the nodes that own the new key, and multi-shard writes add a commit protocol such as two-phase commit (2PC).
- **Deterministic.** Partitions own the data, as with routed shards, but every replica runs every transaction from one ordered input log. Every partition sees the same order and runs deterministically, so no partition can veto a commit, and no transaction needs 2PC. To run a transaction that spans partitions, the partitions swap the rows they read. [Calvin](#calvin-the-log-comes-first) covers the details.

**Shared key-value store** splits below SQL. Every node runs SQL over the whole database and reads and writes rows through one key-value interface. Below the joint, keys are split into ranges, and each range has an owner. The two designs differ in who decides: each range's owner, while the transaction runs, or a separate service, at commit.

- **Range owners.** Each range's owner, its leaseholder, receives key-value reads and writes as a transaction runs, and enforces the locks for its range. Each owner runs its own access methods. Spanner, CockroachDB, TiDB, and YugabyteDB work this way.
- **Unbundled.**[^unbundled] No owner enforces locks while a transaction runs. Concurrency control becomes a service of its own. In DSQL, query processors ask storage for rows directly[^dsql-rows] and keep their writes until commit. Storage can also run the bottom of each query plan, such as filters and projections, next to the data. Then a commit check by the adjudicators, which own key ranges too, decides which writes win. [FoundationDB][foundationdb] has the same shape. [DSQL](#dsql-every-layer-its-own-fleet) covers the details.

[^unbundled]: The name comes from Lomet, Fekete, Weikum, and Zwilling's [Unbundling Transaction Services in the Cloud][lomet-unbundling] (CIDR 2009). It means something narrower than splitting compute from storage. They split the storage engine itself in two: a transactional component that runs concurrency control and recovery over logical records, and a data component that stores the records and knows nothing about transactions. The [FoundationDB paper][foundationdb] uses the word in the same sense. In Lomet's design, the transactional component still takes locks while a transaction runs. DSQL and FoundationDB check for conflicts only at commit.

[^dsql-rows]: DSQL can look as if it belongs one joint lower, below the access methods, in the [shared buffer pool](#splitting-where-data-divides) family, because its query processors keep no cache. But in [Brooker's words][dsql-reads], "the QP doesn't ask for pages, it asks for rows." The access methods moved to storage along with the cache, so storage walks the index, and a lookup costs one round trip.

**Shared buffer pool** splits below the access methods. Each node runs the access methods itself, and reads records or index nodes straight from other machines' memory. A B-tree lookup touches several nodes one after another, and across this joint each one can cost a round trip. So designs here need fast RDMA networks, where a read skips the remote CPU, and they still work hard to save round trips. The two designs differ in who decides: each object's primary, or the compute server that writes it.

- **Object owners.** Every machine holds part of the data and runs transactions over all of it. Each object has one primary, which locks it at commit, and other machines read it with one-sided RDMA. [FaRM][farm] works this way, and it is the main production example: it runs under [A1][a1], a graph database in Microsoft's Bing.
- **Disaggregated memory.** Compute servers hold no data. Memory servers hold the tables, the indexes, and the logs, and compute servers read and write them directly. In [NAM-DB][nam-db] (network-attached memory), a research system, any compute server may write: it locks a record by a compare-and-swap on the record's header in remote memory.[^nam-db-durability] Even NAM-DB avoids walking a B-tree across the joint. It sends B-tree lookups to the memory server as messages. [Sherman][sherman], a research B-tree, does walk the tree over RDMA, but caches the upper levels on each compute server.

[^nam-db-durability]: NAM-DB keeps its data in memory. On a power failure, a UPS lets each memory server write a snapshot to disk. Against hardware failure, each compute thread writes a log of the statements it ran, with their read timestamps, to two or more memory servers before it installs its writes. When a memory server fails, NAM-DB halts, restores the last checkpoint, and replays the merged logs. The authors state that high availability is not a design goal. So the log gives durability, but NAM-DB has no replicas.

**Shared disk** splits below the buffer pool and log: every node shares one disk, and storage splits it into slices that no node sees. The designs differ in who decides: storage itself, or the nodes above it. Plain storage cannot decide. It sees no transactions, and a block write has no condition: it always overwrites. So unless storage offers a conditional write, designs validate above it, where either one node decides, or many, which must share their locks and caches.

- **Page owners.** Storage can decide, once it offers a conditional write. Aurora Multi-Master, now retired, let several writers share one volume. Storage accepted the first write to each page, and the writer that lost aborted its transaction. Storage sees only pages, so two transactions that changed different rows on the same page still conflicted. Object stores now offer conditional writes too: since 2024, S3 can refuse a write if the object already exists or has changed. Table formats on object storage, such as Delta Lake, commit this way. Each commit tries to create the next numbered file in the table's log, and only one writer can. The loser checks whether the winning commit touched the same data, and if not, retries at the next number. Here the unit is a whole table, so every commit to a table races for the same file.
- **Log-based storage.** The log is the interface. The writer sends redo records to a storage service, and storage sends pages back on a miss. Aurora, Neon, Azure SQL Hyperscale, and AlloyDB work this way, each with one writer. [Aurora](#aurora-the-log-is-the-database) shows why.
- **Coherent caches.** The buffer pools also talk to each other. Every node runs SQL, access methods, a buffer pool, and its own log over the whole database, and all of them read and write one set of shared volumes. The hard part is keeping the buffer pools coherent and the locks global. This is data shipping: pages and lock messages cross between nodes. Oracle RAC (Cache Fusion) and Db2 pureScale are the long-lived examples. ScaleStore, a research system, keeps buffer pools coherent the same way, over RDMA and without shared disk.

### Validation: where accesses meet

The **validation joint** is where conflicting accesses meet. Concurrency control runs there.

Two of [Miller's][miller-decomposing] steps deal with conflicts. *Ordering* picks the commit version: "the time at which the database claims all reads and writes occurred atomically." *Validating* enforces concurrency control: it checks for conflicts, and makes a transaction wait or abort when it would break the isolation level. Only validation must look at the data. It names keys, objects, or pages, so it sits at the joint for that unit. Ordering need not look at the data, so it can be cheap and need no joint. It can come from clocks, as in [Spanner and CockroachDB](#cockroachdb-every-range-decides-for-itself), or from one process, as in FoundationDB's sequencer and TiDB's timestamp oracle. [Ordering](#ordering-a-time-but-no-place) shows when it happens.

In most designs, validation decides what commits. Calvin is the exception. It orders each transaction first, and that order alone decides. Its partitions still validate: each one locks its keys in log order. But that validation never rejects a transaction. It only makes every partition, on every replica, follow the order the log already fixed. So this post names designs by who *decides* what commits, not by who validates.

A conflict is two accesses to the same item, where at least one is a write. Snapshot isolation checks only write against write. Serializability also checks read against write, because a transaction that read a value must come before one that overwrote it.[^rw-ww]

[^rw-ww]: The split goes back to [Bernstein and Goodman][bernstein-goodman-81] (1981). They divided concurrency control into read-write and write-write synchronization, and built 48 distributed methods by picking one technique for each half. Snapshot isolation, named fourteen years later, keeps the write-write half and drops the read-write half.

Most of a design follows from one question: who decides what commits? The *decider* is the node that settles it. In most designs, it validates: it holds the state that conflicts are checked against, so it can turn a transaction down because of a conflict. In Calvin, it orders, and that order alone decides. A coordinator that only collects votes is not a decider. Three smaller questions sort the answers: must anyone decide, how many nodes may write, and, if many, which nodes decide. That leaves four answers: no-decider, single-decider, owner-decider, and separate-decider. Each one fixes where a design keeps its locks, cache, and log, where its validation joint sits, if it has one, and whether its shards show.[^ziegler-axes]

[^ziegler-axes]: [Ziegler et al.][ziegler-cidr23] sort designs by who may write each item. This post sorts them by who decides. In most designs, the same nodes do both:

    | Ziegler et al.: who writes | This post: who decides | Designs |
    | --- | --- | --- |
    | Single-Writer | single-decider | Aurora, read replicas |
    | Partitioned-Writer | owner-decider | CockroachDB, Spanner, FaRM |
    | Shared-Writer | separate-decider | DSQL, NAM-DB, Oracle RAC |

    The two disagree where writing and deciding happen on different nodes. Aurora Multi-Master is Shared-Writer but owner-decider: any node can write any page, but storage picks the winner. Calvin is Partitioned-Writer but separate-decider: each partition writes only its own rows, but the input log decides. Ziegler et al. also split Shared-Writer by whether caches are coherent. Here, that shows up only in how a design keeps its caches.

The figure draws each answer the way [Brooker][brooker-nosql] draws a sharded database.

![A decision tree with three questions and four answers, each drawn as a small picture with an access layer on top and the data below. First: must anyone decide? If not, no node decides (no-decider), as in Cassandra, Riak, and CRDTs: the access layer sends each write to every peer, no box decides, and the peers merge writes later, which is safe only if merging breaks no rule the data must keep. If so: how many nodes may write? With one writer (single-decider), as in Aurora and read replicas, the writer decides inside itself, at no joint, and storage splits below it into replicated slices; its locks, cache, and log stay private, and the slices stay hidden. With many writers, the locks, cache, and log must be split or kept coherent. Then: which nodes decide? If the data owners decide (owner-decider), as in Vitess, CockroachDB, and FaRM, the access layer branches by key to two owners, each decides for its keys at the split, and the access layer coordinates 2PC, which only collects their votes; the shards show to whoever coordinates commits. If something else decides (separate-decider), as in Calvin, DSQL, and Oracle RAC, the access layer sends commits to a separate decider, possibly sharded, which branches by key to data nodes that never veto a commit; the decider sits at the split on other nodes, or above it, and the data shards stay hidden](/assets/db-cuts/07-decision-tree.svg)

**No-decider.** Replicas copy each write first and merge later, so no node decides, and there is no validation joint. Each copy accepts writes on its own, so the copies are peers, not followers of one order. Leaderless stores such as Cassandra and Riak work this way, and so do CRDTs and local-first databases such as [cr-sqlite][cr-sqlite].[^leaders] Merging is safe only when new writes can never make an earlier answer wrong, which Hellerstein and Alvaro's [CALM theorem][calm] calls being monotonic. A uniqueness check fails this test, because a later write can turn an earlier "yes, that name is free" into a "no." Merging also needs to know what the data means, and pages and disk blocks don't carry that, so no design we know of merges below the access methods. The rest of this post covers designs that decide.

[^leaders]: Replication is often sorted by which replicas accept writes: single-leader, multi-leader, or leaderless, as in Kleppmann's [Designing Data-Intensive Applications][ddia]. That axis differs from who decides:

    | Replication | Who decides | Designs |
    | --- | --- | --- |
    | Single-leader | single-, owner-, or separate-decider | read replicas, a Raft leader per CockroachDB range, Calvin's sequencer |
    | Multi-leader, conflicts resolved later | no-decider | cr-sqlite, CouchDB |
    | Leaderless | no-decider | Dynamo, Cassandra, Riak |

    Every design that decides replicates from one agreed order, because of [rule 1](#how-the-three-choices-fit-together): replicas only replay, so something must fix the order before they apply it. Usually that is one leader. Leaderless consensus, such as EPaxos or Accord, fixes it by quorum instead.

**Single-decider.** One node, the writer, keeps the state that checks conflicts, its locks, cached pages, and log, private, over the whole database. Private state is safe only while one node writes. Two writers with private locks could lock the same row and never know it. Two writers with private caches could each update a stale copy of the same page. [Stonebraker][stonebraker-sn] named these three as the problems of shared disk in 1985. With one writer, nothing crosses between nodes to check conflicts, so there is no validation joint: the writer validates inside itself. Read replicas work this way. So does Aurora, which shares its storage but nothing above it: its storage splits each volume into 10 GB segments that no SQL node thinks about. [Aurora](#aurora-the-log-is-the-database) covers the details.

**Many writers split that state.** Splitting adds write capacity only when no single node checks every conflict. So every design with many writers splits its locks, so that each slice of them has one owner. Caches have more options: a design can split its cache, keep none, or keep one per node and make them coherent. Logs have the most options, because a log only makes the order durable and checks nothing. One log can serve every writer, or each node keeps its own, and recovery merges them.[^multi-leader] What remains is who owns each slice of the locks: the nodes that hold the data, or something else.

**Owner-decider.** Each item lives in one slice, so the slice's owner sees every conflict on its data, as long as the reads that matter pass through it too.[^reads-pass] The locks split with the data, for free. Two-phase commit doesn't change who decides: its coordinator checks no conflicts, it only collects each shard's vote, and any shard can veto. The coordinator checks no conflicts. In classic 2PC it writes the outcome down, but it may write commit only after every owner has said yes. [CockroachDB](#cockroachdb-every-range-decides-for-itself) goes further: the transaction commits at the moment every owner has said yes, much as a 2PL transaction serializes at the moment it holds all its locks.[^implicit] The gateway learns it afterward. Routed shards, range owners, and FaRM's object owners work this way, and so did Aurora Multi-Master, whose storage took the first write to each page.

[^reads-pass]: Reads pass through the owner in one of three ways. They take read locks, as in Spanner. They leave read timestamps, as in CockroachDB's timestamp cache. Or the transaction checks its reads again at commit, against the owner's current versions, as in FaRM. A separate decider sees only what is sent to it, which is why most of them give only snapshot isolation: DSQL, NAM-DB, and Oracle RAC, whose SERIALIZABLE level is snapshot isolation. FoundationDB sends its read sets to its resolvers along with its write sets, and gets serializability. Passing through isn't enough on its own. 2PC only makes a commit atomic. Isolation across shards comes from what each owner does while a transaction sits prepared: it keeps its locks until the decision arrives, and readers wait on them, or on its intents, as in CockroachDB. [Bernstein and Goodman][bernstein-goodman-81] (1981) describe the locking version: the first phase of commit takes each write lock, and the second releases it. Vitess's shards serve plain reads from MySQL snapshots, which take no locks. So a query that reads several shards during a commit can see it on one shard and not yet on another, which the [Vitess docs][vitess-2pc] call fractured reads. Vitess [documents][vitess-isolation] its transactions as `REPEATABLE READ` within one shard and `READ COMMITTED` across shards, and leaves it to the application to take explicit locks, with `SELECT … FOR UPDATE`, where it needs more.

[^implicit]: The 2PL lock point and CockroachDB's commit are both decided *implicitly*: true once a condition holds across nodes, before any node records it.

The price is that the shards show. A slice boundary must show to whoever coordinates commits across it, and here that coordinator is the layer just above the split. It pays for a commit protocol each time a transaction crosses the boundary.[^commit-cost]

- **Routed shards** show their shards to the schema. Each shard is a whole database, so a transaction that spans shards needs 2PC to be atomic. Someone must pick a shard key for each table, and that choice decides which queries are cheap.
- **Range owners** show their shards to the engine only. The engine runs the commit protocol across ranges, so the application writes ordinary SQL. It sees ranges only through speed: a transaction over many ranges is slower, and keys that only increase pile up on one range.

[^commit-cost]: [Brooker][brooker-commitment] puts a number on this price. If each transaction touches N keys spread evenly over s slices, it visits about k = s(1 − ((s − 1)/s)^N) of them, and total throughput grows only as s/k. With N = 10, a second slice adds about 0.1%, and ten slices add about 54%. It gets worse when each slice can run only so many transactions at once. Two transactions can each take the last place on one slice, then wait for the other's slice, and both fail. So splitting can even lower throughput. The same count applies to DSQL's adjudicators, which also split by key. This is why designs try to keep most transactions inside one slice.

This is also why designs below SQL split and move their data on their own. A range below SQL is small, and moving it changes only who serves it, never which queries are legal. A shard above SQL is a whole database. Citus and Vitess can move data between shards online, but an operator starts the move, and changing the shard key is a schema change.

**Separate-decider.** Here the deciders are not the nodes that hold the data: Calvin's input log, DSQL's adjudicators, NAM-DB's compute servers, and Oracle RAC's lock masters. The locks still split, so each slice has one owner: per partition in Calvin, per key range in DSQL, per record in NAM-DB's remote memory, and per resource in RAC, whose master node is chosen by hash. Most of these deciders meet the other writers at the split joint. Shared disk is the exception: plain storage can't decide, so RAC validates one joint higher, below the access methods, and keeps its caches coherent there. That is why a shared disk alone never gives you many writers.

Because the deciders coordinate commits, the data shards stay out of sight. Calvin's partitions and DSQL's storage are split by key, but a transaction pays no commit protocol to touch several of them. DSQL's adjudicators own key ranges, so the protocol runs among them instead.

Who decides is one part of validation. Two more parts shape what validation does: when ordering happens, and where old versions live.

[^multi-leader]: Many writers here does not mean multi-leader replication. Conflicts are still settled before writes commit, through shared locks or a check at commit.

#### Ordering: a time but no place

Ordering picks each transaction's commit version. It needs no joint, so [the grid at the end](#conclusion-the-whole-picture) draws it as a purple strip across every layer. Designs differ only in when it happens, relative to validation:[^miller-order]

- **Validate, then order.** Most designs work this way. Locks already settle the order of conflicting transactions, so any version picked while they are held agrees with it. A Postgres or MySQL primary, or [Aurora's](#aurora-the-log-is-the-database) writer, assigns the commit an LSN. In [CockroachDB](#cockroachdb-every-range-decides-for-itself), validation can move the version, and must then run again.
- **Order, then validate, and abort on a conflict.** [DSQL](#dsql-every-layer-its-own-fleet) and FoundationDB pick a commit version first, then check whether it is still valid.
- **Order, then validate, with nothing to reject.** [Calvin](#calvin-the-log-comes-first) fixes the order before anything runs, so the order decides.

[^miller-order]: In [Miller's][miller-decomposing] words: "When validation happens after ordering, it checks to see if the assigned order is valid. When validation happens before ordering, it provides a range of acceptable commit versions, and the ordering step chooses one of them." Spanner bounds its version the way CockroachDB does: its coordinator must pick a commit timestamp after every participant's prepare timestamp. Oracle RAC assigns each commit an SCN, as Postgres assigns an LSN.

Ordering never changes which joint a design picks. It changes what validation does: bound a version picked later, confirm a version picked in advance, or enforce it.

#### Versions: where a read can skip the decider

A design can keep some reads away from the decider by keeping old versions. Here a version is a kept copy of old data. The commit version that ordering picks is something else: a timestamp that says where a transaction sits in the order. Each kept copy is stamped with one. A read then names the time it wants, by timestamp or by LSN, and any layer that holds versions can answer it. Unlike ordering, versions have a place: the layer that keeps them. That place limits which reads can skip the decider:

- **A read can skip the decider only if versions live at or below the layer it reaches, and every interface in between carries the timestamp.** DSQL's storage keeps row versions and serves rows as of a timestamp, so reads never reach the adjudicators. CockroachDB keeps versions in its key-value layer, so any replica of a range can serve a read at a timestamp the leaseholder has closed. Aurora's storage returns a page as of an LSN, so its read replicas can share the writer's volume. Each replica reads pages as of the log position it has applied, and MVCC inside the engine then decides which rows in each page a transaction sees.
- **A plain disk keeps no versions.** A block read returns the latest write, just as a block write always overwrites. So plain shared storage can't serve an older state, just as it can't decide.
- **The lower the layer, the coarser the version, and the less it knows.** A row version records the transaction that wrote it, so the engine can give each transaction its own snapshot. A page as of an LSN is one state of the whole page, and the rows inside still need their own versions to tell transactions apart. A disk snapshot is one instant of everything, which is enough for a backup, but can't give each transaction its own snapshot.
- **Cleanup must reach every reader, past the replication joint too.** A Postgres standby replays the primary's WAL, including the removal of old row versions. If a query on the standby still needs those versions, the standby must delay replay, cancel the query, or ask the primary to keep them, with `hot_standby_feedback`.

Under snapshot isolation, every read can go to the versions, so no read needs to pass the validation joint. That is why DSQL stops at snapshot isolation. Under serializability, a read must still leave a trace at the decider, even when it reads an old version: a read lock, a read timestamp, or a check at commit.

## How the three choices fit together

> *This section works out the rules that tie the three choices together. To see what the choices mean for an application, skip to [the conclusion](#conclusion-the-whole-picture).*

Whether anyone must decide sets which rules apply. A no-decider design needs neither rule below, because its writes merge in any order. Every other design needs both.

**Rule 1: replicas don't decide.** If concurrent writes don't merge safely, replicas that apply them in different orders end in different states. So nothing a replica receives may leave it a choice. Either one node decides and ships the outcome, as a shard's primary or a leaseholder does, or every replica receives the same ordered input and decides deterministically, as Calvin's replicas do. No-decider designs avoid the rule only because their writes merge in any order.

**Rule 2: check each item in one place.** No slice may hide a conflict, so each item needs one place that sees every access the isolation level checks: every write, and under serializability, every read too. Below the split, that place is the slice owner. Above it, each node keeps private locks and caches over the whole database. So a design that validates above its split either has one writer, or splits its locks at that higher joint, as Oracle RAC does. [Validation](#validation-where-accesses-meet) shows why.

A write moves down the stack as it moves forward in time. That turns each choice of sequence into a constraint on place:

- **Replication sits at or below validation** (rule 1). Every layer below the replication joint runs again on each replica, and must only replay what was decided above it. So the later a design copies, the less each replica repeats: Aurora's storage only builds pages, but every Calvin replica runs every transaction.
- **Replication comes before the split only when the decision does** (rules 1 + 2). If the slice owners decide, a design splits, then validates and replicates each slice. Most designs work this way. Calvin decides first, by ordering, so it can replicate its input log above SQL, and each replica then splits the log among its partitions. Aurora decides in its one writer, so it can go either way: its storage splits each volume into segments and then replicates each one, and Aurora MySQL can also ship its binlog to another cluster before any split.
- **Ordering before execution puts the order above SQL.** A design that orders a transaction before running it must fix the order before the transaction enters the stack, above everything that executes. Calvin is the one design here that does.

Beyond that, the rules leave execution free. CockroachDB and DSQL both validate below SQL: CockroachDB while the transaction runs, DSQL after it, at commit.

Together, the rules leave four kinds of sequence, and the answer to [who decides](#validation-where-accesses-meet) picks among them. No-decider designs drop the validate step:

- **No-decider:** split, then replicate, and merge in any order (Cassandra, Dynamo, Riak), or replicate with no split (cr-sqlite).
- **Single-decider:** validate, split, replicate (Aurora), or validate, replicate, with no split (read replicas).
- **Owner-decider:** split, validate, replicate (Vitess, CockroachDB, FaRM).
- **Separate-decider:** order, replicate, split, validate (Calvin); validate, replicate, split (DSQL); or validate, split, replicate (Oracle RAC). NAM-DB validates and splits, but has no replicas.

[Four designs up close](#four-designs-up-close) draws each design's machines and numbers its steps, and [the grid at the end](#conclusion-the-whole-picture) places every design in space and time, grouped by who decides.

## Four designs up close

Four designs cover the three answers to [who decides](#validation-where-accesses-meet) that have a decider, and all three times a design can decide: before, during, or after the transaction runs. Together they also cover the three [ordering cases](#ordering-a-time-but-no-place).

| Design | Who decides | When it decides | When it orders | Isolation |
| --- | --- | --- | --- | --- |
| [Aurora](#aurora-the-log-is-the-database) | single-decider: the one writer | while the transaction runs | after it validates: the commit LSN | the engine's own: Postgres or MySQL |
| [CockroachDB](#cockroachdb-every-range-decides-for-itself) | owner-decider: each range's leaseholder | while the transaction runs | after it validates, and a push can move the version | serializable: each leaseholder records reads |
| [DSQL](#dsql-every-layer-its-own-fleet) | separate-decider: the adjudicators | after it runs, at commit | before it validates: the adjudicators check the commit time | snapshot isolation: reads skip the adjudicators |
| [Calvin](#calvin-the-log-comes-first) | separate-decider: the input log | before it runs | before anything runs: the input log | serializable: reads lock in log order |

### Aurora: the log is the database

Aurora keeps a single writer running the full SQL and transaction engine, but moves logging and page storage into a shared, quorum-replicated service. The writer sends storage only redo records, never pages. Azure SQL Hyperscale ([Socrates][socrates]), Google's AlloyDB, and Neon share this shape: one writer over shared, log-based storage. Socrates and Neon go one step further and separate the log service from the page servers.

![Aurora's machines and the order of its steps: the one writer, the decider, runs the transaction and assigns LSNs, then sends each redo record to its page's segment; storage splits one shared volume into 10 GB segments, and the transaction commits once 4 of a segment's 6 copies acknowledge. In the background, read replicas apply the same redo to their cached pages, and each storage copy builds pages. The writer and the replicas fetch pages from storage on a miss](/assets/db-cuts/09-aurora.svg)

In [Werner Vogels' description][aurora-ascendant] (2019), Aurora treated caching and logging as the layers ripe for reinvention. The storage service builds page images from the log on demand, so instances never flush dirty pages. Storage splits each volume into 10 GB segments, by page, and the writer sends each redo record only to the segment that holds its page. Every write goes to that segment's six copies, across three AZs, and succeeds once four acknowledge. Up to 15 read replicas share the same volume.

**Why the cache sits on the joint.** The buffer pool is RAM on each instance, so physically it belongs to compute. Its rules, though, are set by the storage contract:

- **Misses:** a miss is a request to storage for a page at a specific LSN.
- **Eviction:** a dirty page can be dropped once its redo is durable, because storage can always rebuild it. There is no flush.
- **Replicas:** a read replica gets no copy of the data, because it reads the writer's storage. The writer still streams its redo to each replica. Per the [Aurora paper][aurora-paper], the replica applies each record to a page it has cached and drops the rest. It applies a record only once storage has made it durable, so a replica never shows a change that a crash could lose. That stream keeps caches fresh: it is a cache-coherence protocol, not a durability one.

**Why there is still exactly one writer.** The lock manager and the buffer pool are in-memory structures inside one process, and the writer assigns every LSN. Storage persists the log and replays it, but never decides its order. Aurora offloaded the log's durability and page construction, not its authorship. A second writer would need global locks and coherent caches, which brings back [Stonebraker's three shared-disk problems](#validation-where-accesses-meet). Aurora sits in the shared-disk family but avoids all three, because it has one writer.

**Getting more writers.** AWS has tried three ways. Only sharding adds real write capacity:

| Approach | How it works | More write capacity? |
| --- | --- | --- |
| Multi-Master (MySQL 5.6 only, discontinued) | Several writers on one volume; conflicting writes abort at the storage layer | Not reliably |
| [Global Database write forwarding][aurora-write-forwarding] | Replicas in secondary regions accept writes and forward them to the one writer | No |
| [Aurora Limitless Database][aurora-limitless] (PostgreSQL) | Tables sharded behind a router; each shard is a single-writer Aurora | Yes |

Limitless splits above SQL, like [routed shards](#splitting-where-data-divides): there are more writers in total, but every key range still has exactly one owner.

### CockroachDB: every range decides for itself

[CockroachDB][cockroachdb] splits its keys into ranges of up to 512 MiB, and Raft replicates each range three times by default. One replica of each range, the leaseholder, serves all its writes and, by default, its reads. Every node runs SQL over the whole database. Spanner, TiDB, and YugabyteDB share this shape: SQL over ranges, each range with its own consensus log.

![CockroachDB's machines and the order of its steps: a gateway on any node runs the SQL; each range's leaseholder, the decider for its keys, checks locks and writes intents, which Raft replicates to its followers as they are written; the gateway fixes the commit timestamp; the transaction commits once a majority acknowledges its record; then intents become ordinary values in the background](/assets/db-cuts/10-cockroachdb.svg)

- **The gateway** is whichever node the client connects to. It runs the SQL, coordinates the transaction, and sends each key-value read and write to the leaseholder of the key's range.
- **Leaseholders** check conflicts while the transaction runs. A write leaves an *intent*: a provisional value that also locks its key. A transaction that meets another's intent usually waits for it to finish. Each leaseholder also keeps a *timestamp cache* of when each key was last read, and moves a later write past that time. So an intent is a write lock, but a read takes no lock: it only leaves a mark in the cache, which a later write moves past instead of waiting. Reads never block writers.
- **Raft** replicates each intent as soon as the leaseholder writes it. The transaction doesn't wait for each one, only for all of them at commit.
- **The commit** is one more write: the transaction's record, on the range of its first key. Once the commit is durable, the intents become ordinary values in the background.

**How it orders without a joint.** A hybrid logical clock, wall time plus a counter, gives each transaction a provisional timestamp, so no single node hands out timestamps. The clock only orders. The timestamp cache and the intents validate, at each range. But validation can move the order: a leaseholder pushes a write's timestamp past any later read of the same key. At commit, the gateway fixes the final timestamp. If a push moved it, the transaction did its own reads at an older timestamp, so it first checks them again at the new one, which CockroachDB calls a *read refresh*, and restarts if any of them changed. So ordering finishes after validation, and a moved version means validating again. Spanner bounds its version in a similar way: its coordinator must pick a commit timestamp after every participant's prepare timestamp.

**What a commit across ranges costs.** A transaction that writes to several ranges must commit on all of them or on none. This is the commit protocol that [owner-deciders pay for](#validation-where-accesses-meet). A plain two-phase commit takes two rounds of consensus: one to make the intents durable, and one to write the record. With [parallel commits][crdb-parallel-commits], CockroachDB writes the record as *staging*, alongside the last intents, in one round. The transaction is committed once all of them are durable, even before the gateway learns it, and any node that finds a staging record can check whether they are. None of this reaches the application.

### DSQL: every layer its own fleet

Aurora DSQL is AWS's fourth answer to [getting more writers](#aurora-the-log-is-the-database). It keeps Postgres's SQL engine but replaces everything beneath it with separately scaled services, to allow many writers without putting shards in the schema. Marc Brooker's walkthrough ([Reads and Compute][dsql-reads], [Transactions and Durability][dsql-writes]) describes each piece. FoundationDB shares this shape, as a key-value store without SQL on top.

![DSQL's machines and the order of its steps: stateless query processors run the transaction, reading rows straight from storage, and pick a commit time; adjudicators, the deciders, one per key range, check the write set; appending to the journal is the commit; storage replicas then apply the write sets in the background](/assets/db-cuts/11-dsql.svg)

- **Query processors** run a customized Postgres engine. They never talk to each other, and they cache no table data, only rarely-changing metadata such as table definitions.
- **Adjudicators** own key ranges and check each write set at commit. The commit time is picked first, so the check asks one question: did another transaction write these keys between this one's start time and its commit time? If so, the transaction aborts. Isolation is snapshot isolation, so write skew is possible.
- **The journal** persists committed transactions in commit order. Appending is the commit.
- **Storage** is sharded, and serves rows as of a timestamp rather than pages.

**How it gets many writers.** Aurora avoids Stonebraker's three shared-disk problems by having one writer. DSQL removes each one instead. Concurrency control lives in the adjudicators, so no query processor keeps a lock table. Query processors cache no data, so there are no buffer pools to keep coherent. And the journal is the log that many writers share, built as a service that scales. The price: contention becomes aborts, and every read and commit crosses the network.

**Why only snapshot isolation.** The adjudicators see only what a query processor sends them at commit: its write set. Reads go straight to storage, as of the transaction's start time, and never reach the adjudicators. So the adjudicators can check only write against write, which is snapshot isolation. Two transactions can each read a row the other writes, and both commit: that is write skew. A query can opt a read into the check with `SELECT … FOR UPDATE`, which adds the row to the write set. FoundationDB differs here: its clients send their read sets along with their write sets at commit. Its resolvers check both, so it offers serializability, at the price of bigger commit messages and more aborts. Where the reads go decides which conflicts the validation joint can see.

### Calvin: the log comes first

[Calvin][calvin] runs the steps in the opposite sequence from Aurora and DSQL. It agrees on the order of transactions first, makes that order durable, and only then runs them. It began as a research system. Fauna later built a commercial database on its design, and ran it until the company shut the service down in 2025. VoltDB shares Calvin's core idea: it too replicates transactions rather than their results.

![Calvin's machines and the order of its steps: the sequencer, the decider, batches requests into epochs and replicates each batch, which is the commit; every replica then splits the batch among its partitions, and each partition locks in log order and runs the transaction](/assets/db-cuts/12-calvin.svg)

- **Sequencers** collect transaction requests into 10 ms batches, called epochs, and replicate each batch by Paxos. Once the batch is replicated, the transaction will run: this is the commit. Calvin can also replicate batches asynchronously. That is faster, but a failed sequencer can then lose its last batches.
- **The idea is older than Calvin.** [Bernstein and Goodman's][bernstein-goodman-81] conservative timestamp ordering (1981) also runs operations in timestamp order and never rejects one, and they note that it "need not be tightly integrated" with 2PC for the same reason. Its weak spot was a scheduler that never hears from some site: it "will 'get stuck'." Their fix was null operations sent at regular intervals. Calvin's epochs do the same job: every sequencer sends every scheduler in its replica a message each epoch, so each scheduler knows when an epoch's order is complete.
- **Schedulers**, one per partition (Calvin's name for a shard of each replica), take the locks each transaction needs, in log order. Replicas that read the same log take the same locks in the same order. This is Calvin's validate step, but it never aborts a transaction: it only makes each one wait its turn.
- **Executors** run the transaction. When it spans partitions, each partition reads its own rows and sends them to the partitions that write. Each writing partition then has every input, and computes the same result.
- **Storage** can be any store that reads and writes by key.

**How it gets many writers without aborts.** Every partition, on every replica, sees the same order. Nothing that happens after the order is fixed can change the outcome, so no partition needs to vote: there is no two-phase commit. A crashed node recovers by replaying the input log. And because locks follow the log order, contention makes transactions wait, not abort.

**What it pays.** A transaction must be deterministic, and the scheduler must know which keys it will touch before it runs. When those keys depend on data, Calvin first runs a read-only query to find them, then restarts the transaction if that data has changed. This is the one case where contention costs a retry. And one slow transaction holds its locks while every later transaction that needs them waits.

## Conclusion: the whole picture

Every design in this post comes down to three choices: [where it splits](#splitting-where-data-divides), [where it replicates](#replication-where-data-is-copied), and [where it validates](#validation-where-accesses-meet). To place a design this post doesn't cover, ask three questions:

1. What interface reaches a slice of the data: SQL, keys, records, or pages? That is its split joint.
2. What interface reaches a replica: transactions, rows, objects, or pages? That is its replication joint.
3. Must anyone decide, and if so, where are conflicts checked? That is its validation joint, if it has one. If one node keeps the locks, cache, and log for the whole database, the design has one writer, however many machines it spans.

The answer to who decides predicts most of what an application sees:

| Who decides | Writers | Do writes scale with nodes? | Who sees the shards | What contention costs | Commit across slices |
| --- | --- | --- | --- | --- | --- |
| Single-decider | one | no | nobody | waits, inside one node | none needed |
| Owner-decider | one per slice | yes, if writes spread out | the schema (routed shards), or only the engine (ranges) | waits or aborts, in each slice | 2PC, or parallel commits |
| Separate-decider | many | yes, as far as the decider scales | nobody | aborts (DSQL, FoundationDB), or waits (Calvin) | hidden from the application: the deciders cover it |
| No-decider | any | yes | the schema, in Cassandra's partition keys | nothing, but concurrent updates can overwrite each other | none needed |

How much work each replica repeats depends on the replication joint instead. The higher it sits, the more each replica redoes: from rebuilding pages, below the buffer pool, to running every transaction again, above SQL.

The figure below places every design in space and time. Where all three choices fall on one joint, as in CockroachDB and DSQL, only the sequence tells the designs apart. Where two designs share a sequence, as Aurora and Oracle RAC do, only the joints do.

![Every design in space and time, one small grid per design, in four columns: owner-decider, separate-decider, single-decider, and no-decider. Rows are places, from in a node down to below the buffer pool; columns are four steps in sequence; a green band marks when the transaction executes, and a purple strip marks when the commit version is fixed. Among owner-deciders, every design splits, validates, and replicates at one joint, except Vitess, which replicates one joint lower: CockroachDB below SQL, FaRM below the access methods, Aurora Multi-Master below the buffer pool. Vitess splits before it executes, validates while it executes, and replicates after. CockroachDB and Aurora Multi-Master do all three while the transaction runs, and FaRM does them after. Owner-deciders fix the version after they validate, and in CockroachDB validation first narrows it. Among separate-deciders: Calvin orders, replicates, and splits above SQL, all before it executes, then validates above SQL as it executes; DSQL executes first, then orders, and then validates, replicates, and splits below SQL; NAM-DB has no replicas; Oracle RAC validates below the access methods while it executes, then splits and replicates below the buffer pool. Single-deciders validate in the one writer while it executes, then order: read replicas then replicate, and Aurora splits and replicates below the buffer pool. No-deciders never validate or order: Cassandra and Riak split and replicate below their query language after they execute, and cr-sqlite replicates below SQL with no split. The no-decider column is empty below the key-value store, because pages carry no meaning to merge by](/assets/db-cuts/13-space-time.svg)

Finally, follow one request: pick a design, and step a read-write or a read-only transaction through the joints.

{% include db-cuts/tracer.html %}

## References <!-- omit in toc -->

1. [Amazon Aurora ascendant][aurora-ascendant] — Vogels, 2019; why Aurora reinvented the caching and logging layers
2. [Amazon Aurora: Design Considerations for High Throughput Cloud-Native Relational Databases][aurora-paper] — Verbitski et al., SIGMOD 2017; the log is the database, and how replica caches follow it
3. [Aurora Global Database write forwarding][aurora-write-forwarding] — AWS docs; secondary regions forward writes to the one writer
4. [Aurora PostgreSQL Limitless Database][aurora-limitless] — AWS docs; single-writer shards behind a router
5. [DSQL Vignette: Reads and Compute][dsql-reads] — Brooker, 2024; query processors and timestamped reads
6. [DSQL Vignette: Transactions and Durability][dsql-writes] — Brooker, 2024; adjudicators, the journal, and optimistic commits
7. [Is Scalable OLTP in the Cloud a Solved Problem?][ziegler-cidr23] — Ziegler, Bernstein, Leis, Binnig, CIDR 2023; why shared nothing versus shared disk no longer predicts how a system scales
8. [FoundationDB: A Distributed Unbundled Transactional Key Value Store][foundationdb] — Zhou et al., SIGMOD 2021; proxies, resolvers, and logs
9. [How Figma's databases team lived to tell the scale][figma-dbproxy] — Figma, 2024; DBProxy, colos, and logical before physical sharding
10. [The Case for Shared Nothing][stonebraker-sn] — Stonebraker, HPTS 1985; shared memory, shared disk, and shared nothing, compared on twelve points
11. [Calvin: Fast Distributed Transactions for Partitioned Database Systems][calvin] — Thomson et al., SIGMOD 2012; deterministic ordering before execution
12. [Socrates: The New SQL Server in the Cloud][socrates] — Antonopoulos et al., SIGMOD 2019; Azure SQL Hyperscale, with the log service apart from the page servers
13. [Architecture of a Database System][hellerstein-arch] — Hellerstein, Stonebraker, Hamilton, Foundations and Trends in Databases, 2007; the components of a relational engine
14. [Decomposing Transactional Systems][miller-decomposing] — Miller, 2025; execute, order, validate, and persist, and the orders systems run them in
15. [Unbundling Transaction Services in the Cloud][lomet-unbundling] — Lomet, Fekete, Weikum, Zwilling, CIDR 2009; a transactional component apart from a data component
16. [An Overview of Deterministic Database Systems][deterministic-overview] — Abadi and Faleiro, CACM 2018; what deterministic execution buys and what it costs
17. [No compromises: distributed transactions with consistency, availability, and performance][farm] — Dragojević et al., SOSP 2015; FaRM's one-sided RDMA reads, commit-time locks at primaries, and primary-backup replication
18. [A1: A Distributed In-Memory Graph Database][a1] — Buragohain et al., SIGMOD 2020; Bing's graph database, built on FaRM and run in production
19. [The End of a Myth: Distributed Transactions Can Scale][nam-db] — Zamanian, Binnig, Kraska, Harris, PVLDB 2017; NAM-DB, snapshot isolation over remote memory
20. [Sherman: A Write-Optimized Distributed B+Tree Index on Disaggregated Memory][sherman] — Wang et al., SIGMOD 2022; a B-tree walked over RDMA, with upper levels cached on compute
21. [Keeping CALM: When Distributed Consistency Is Easy][calm] — Hellerstein, Alvaro, CACM 2020; which programs can run without coordination
22. [CockroachDB: The Resilient Geo-Distributed SQL Database][cockroachdb] — Taft et al., SIGMOD 2020; ranges, leaseholders, intents, hybrid logical clocks, and parallel commits
23. [Parallel Commits: An atomic commit protocol for globally distributed transactions][crdb-parallel-commits] — Cockroach Labs, 2019; a commit across ranges in one round of consensus
24. [cr-sqlite][cr-sqlite] — vlcn.io; SQLite tables that merge across devices, column by column
25. [Designing Data-Intensive Applications][ddia] — Kleppmann, O’Reilly; single-leader, multi-leader, and leaderless replication
26. [MySQL 8.0.34 release notes][mysql-binlog-deprecation] — Oracle, 2023; `binlog_format` deprecated, so the binlog will log only row changes
27. [NoSQL: The Baby and the Bathwater][brooker-nosql] — Brooker, 2023; sharding across, replication down, and coordination as the limit on both
28. [Atomic Commitment: The Unscalability Protocol][brooker-commitment] — Brooker, 2022; how many shards a transaction visits, and why 2PC can lower throughput
29. [Distributed Transactions][vitess-2pc] — Vitess docs; transaction modes, and 2PC that is atomic but allows fractured reads
30. [Atomic Distributed Transaction design][vitess-2pc-design] — Vitess; VTGate as the stateless coordinator, and one shard as the Metadata Manager
31. [MySQL Compatibility][vitess-isolation] — Vitess docs; `REPEATABLE READ` within a shard, `READ COMMITTED` across shards
32. [Concurrency Control in Distributed Database Systems][bernstein-goodman-81] — Bernstein, Goodman, ACM Computing Surveys 1981; read-write and write-write synchronization, 2PL tied to 2PC, and conservative timestamp ordering

[aurora-ascendant]: https://www.allthingsdistributed.com/2019/03/amazon-aurora-design-cloud-native-relational-database.html "Amazon Aurora ascendant: How we designed a cloud-native relational database"
[aurora-paper]: https://www.allthingsdistributed.com/files/p1041-verbitski.pdf "Amazon Aurora: Design Considerations for High Throughput Cloud-Native Relational Databases"
[aurora-write-forwarding]: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-global-database-write-forwarding.html "Aurora Global Database write forwarding"
[aurora-limitless]: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/limitless.html "Aurora PostgreSQL Limitless Database"
[dsql-reads]: https://brooker.co.za/blog/2024/12/04/inside-dsql.html "DSQL Vignette: Reads and Compute"
[dsql-writes]: https://brooker.co.za/blog/2024/12/05/inside-dsql-writes.html "DSQL Vignette: Transactions and Durability"
[ziegler-cidr23]: https://www.cidrdb.org/cidr2023/papers/p50-ziegler.pdf "Is Scalable OLTP in the Cloud a Solved Problem?"
[foundationdb]: https://www.foundationdb.org/files/fdb-paper.pdf "FoundationDB: A Distributed Unbundled Transactional Key Value Store"
[figma-dbproxy]: https://www.figma.com/blog/how-figmas-databases-team-lived-to-tell-the-scale/ "How Figma's databases team lived to tell the scale"
[stonebraker-sn]: https://dsf.berkeley.edu/papers/hpts85-nothing.pdf "The Case for Shared Nothing"
[calvin]: http://cs.yale.edu/homes/thomson/publications/calvin-sigmod12.pdf "Calvin: Fast Distributed Transactions for Partitioned Database Systems"
[socrates]: https://www.microsoft.com/en-us/research/wp-content/uploads/2019/05/socrates.pdf "Socrates: The New SQL Server in the Cloud"
[hellerstein-arch]: https://dsf.berkeley.edu/papers/fntdb07-architecture.pdf "Architecture of a Database System"
[miller-decomposing]: https://transactional.blog/blog/2025-decomposing-transactional-systems "Decomposing Transactional Systems"
[lomet-unbundling]: https://arxiv.org/abs/0909.1768 "Unbundling Transaction Services in the Cloud"
[deterministic-overview]: https://cacm.acm.org/research/an-overview-of-deterministic-database-systems/ "An Overview of Deterministic Database Systems"
[farm]: https://pdos.csail.mit.edu/6.824/papers/farm-2015.pdf "No compromises: distributed transactions with consistency, availability, and performance"
[a1]: https://arxiv.org/abs/2004.05712 "A1: A Distributed In-Memory Graph Database"
[nam-db]: https://www.vldb.org/pvldb/vol10/p685-zamanian.pdf "The End of a Myth: Distributed Transactions Can Scale"
[sherman]: https://arxiv.org/abs/2112.07320 "Sherman: A Write-Optimized Distributed B+Tree Index on Disaggregated Memory"
[calm]: https://arxiv.org/abs/1901.01930 "Keeping CALM: When Distributed Consistency Is Easy"
[cockroachdb]: https://dl.acm.org/doi/10.1145/3318464.3386134 "CockroachDB: The Resilient Geo-Distributed SQL Database"
[crdb-parallel-commits]: https://www.cockroachlabs.com/blog/parallel-commits/ "Parallel Commits: An atomic commit protocol for globally distributed transactions"
[cr-sqlite]: https://vlcn.io/docs/cr-sqlite/intro "cr-sqlite"
[ddia]: https://dataintensive.net/ "Designing Data-Intensive Applications"
[mysql-binlog-deprecation]: https://dev.mysql.com/doc/relnotes/mysql/8.0/en/news-8-0-34.html "MySQL 8.0.34 release notes"
[brooker-nosql]: https://brooker.co.za/blog/2023/01/30/nosql.html "NoSQL: The Baby and the Bathwater"
[brooker-commitment]: https://brooker.co.za/blog/2022/10/04/commitment.html "Atomic Commitment: The Unscalability Protocol"
[vitess-2pc]: https://vitess.io/docs/reference/features/distributed-transaction/ "Vitess: Distributed Transactions"
[vitess-2pc-design]: https://github.com/vitessio/vitess/blob/main/doc/design-docs/AtomicDistributedTransaction.md "Vitess: Atomic Distributed Transaction design"
[vitess-isolation]: https://vitess.io/docs/reference/compatibility/mysql-compatibility/ "Vitess: MySQL Compatibility"
[bernstein-goodman-81]: https://dl.acm.org/doi/10.1145/356842.356846 "Concurrency Control in Distributed Database Systems"

## Footnotes <!-- omit in toc -->
