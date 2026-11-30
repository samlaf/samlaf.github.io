---
title:  "Stores as abstract types"
series: "Storage engines, Part 1"
series_url: "/programming/storage-engines-series-intro.html"
category: programming
date:   2026-11-26
---

> This is Part 1 of a five-part [series on storage engines](/programming/storage-engines-series-intro.html).
>
> 1. **Stores as abstract types** — *the contract*: what a store promises, separate from how it is reached and how it is built, and why a log and a queue differ in one operation.
> 2. **[Combining data structures](/programming/combining-data-structures.html)** — *the structures*: everything built from arrays and pointers, and why real systems pair two structures to answer two kinds of question.
> 3. **[Pointers all the way down](/programming/pointers-all-the-way-down.html)** — *the layout*: what following a pointer costs in RAM and on disk, and how that cost sets the size of a node.
> 4. **[When the database fits in memory](/programming/in-memory-engines.html)** — *the engine*: what is left of a database once the disk stops being the bottleneck, and how close that comes to transactional memory.
> 5. **[Merkleized storage engines](/programming/merkleized-storage-engines.html)** — *a case study*: an engine that must produce a Merkle root of its state after every block, and how Ethereum clients went from hash keys to path keys to trie-native databases.

Working title.

Ask what a store is, and you usually get an answer about how you reach it: a file, a socket, an HTTP endpoint, a client library. That answer tells you how a request travels. It doesn't tell you what the store promises to do with it.

This post separates the two. A store is an *abstract data type*: a set of operations and what they mean, with the representation hidden. The rest of the series opens the representation up. This post stays outside it and asks what each kind of store promises. Its main example is the log and the queue. People usually compare them by how systems use them. Here they differ in a single operation, and the rest follows from it.

- [Handle, transport, contract](#handle-transport-contract)
- [Storage is not communication](#storage-is-not-communication)
- [Mechanism below, meaning above](#mechanism-below-meaning-above)
- [Stores are abstract data types](#stores-are-abstract-data-types)
- [The Boom hierarchy: laws decide what you can merge](#the-boom-hierarchy-laws-decide-what-you-can-merge)
- [Logs and queues differ in one operation](#logs-and-queues-differ-in-one-operation)
  - [Each one rebuilds the other](#each-one-rebuilds-the-other)
  - [Pub-sub sits between them](#pub-sub-sits-between-them)
- [What the rest of the series builds](#what-the-rest-of-the-series-builds)

## Handle, transport, contract

Three things hide behind the word "file," and it helps to pull them apart:

- A **handle** is how a process refers to the store: a file descriptor, a connection, a client object.
- A **transport** is how a request travels: a syscall, a shared-memory ring, PCIe, TCP.
- A **contract** is what the operations mean: which ones exist, what each returns, and what holds after a crash.

The handle and the transport carry a request. The contract gives it meaning. [Everything is a file](/programming/everything-is-a-file.html) covers handles, and the [Networking series](/programming/networking-series-intro.html) covers transports. This series is about contracts, and about the engines that keep them.

## Storage is not communication

Underneath, every store is reached by sending messages. An SSD is a small computer behind a port. It has firmware, queues, DMA, caches, and a scheduler. NVMe looks like message passing: the host puts commands on a queue, rings a doorbell, and waits for completions. [Interconnects are networks](/programming/interconnects-are-networks.html#the-data-plane-a-command-set-over-a-transport) takes that view all the way down.

So a disk is a remote service. But it is a remote service with a storage contract, and the contract asks questions that a transport can't answer:

```txt
Can I read the data later?
How is it addressed?
Is it durable once acknowledged?
Which writes stay in order?
Can a write tear?
Can I flush?
Can I take a snapshot?
Can I replay?
Can I query?
What holds after a crash?
```

The same holds in the other direction. NFS, S3, iSCSI, and NVMe over TCP all carry storage operations over a network. Riding on a network doesn't give them a chat message's contract. Storage is about state over time. Communication is about interaction over time. The two overlap, but they are not the same.

## Mechanism below, meaning above

A kernel is best at mechanism: isolation, scheduling, address spaces, descriptors, page mappings, and device queues. Meaning usually lives in a *resource manager* above it.

SQLite shows the split. To the kernel, a SQLite database is a regular file, used through `open`, `pread`, `pwrite`, `fsync`, and locks. To the application, it is tables, indexes, B-trees, transactions, constraints, and a write-ahead log. The kernel keeps a storage contract at the level of bytes. The library keeps a database contract on top of it.

Unix put one resource manager inside the kernel: the filesystem. Most others live above it: databases, logs, queues, object stores. A storage engine is the resource manager inside a database. It turns pages of bytes into the contract the database promises. That engine is what this series takes apart.

## Stores are abstract data types

[Liskov and Zilles][liskov-zilles] (1974) defined an abstract data type by its operations alone. A stack is `push`, `pop`, and the rule that `pop` returns the most recent `push`. A linked list or an array can implement it, and a caller can't tell which.

A store is an abstract data type whose state outlives the process that wrote it. Five contracts cover most stores:

| Contract | Operations | What it promises | Examples |
| --- | --- | --- | --- |
| Random access | `read_at(offset, n)`, `write_at(offset, bytes)`, `sync` | bytes stay at an address | files, block devices, object range reads, database pages |
| Map | `get(k)`, `put(k, v)`, `delete(k)` | the last value put under a key | Redis, DynamoDB, a hash index |
| Ordered map | a map, plus `scan(from, to)` | keys come back in order | B+trees, LSM trees, Bigtable |
| Log | `append(x) → offset`, `read(offset)` | records stay at the offset append returned | Kafka topics, write-ahead logs, journals |
| Queue | `enqueue(x)`, `dequeue() → x` | each item goes to one consumer, oldest first | SQS, RabbitMQ, job queues |

The contract decides what the structure underneath must support. A map needs only point lookups, so a hash table will do. An ordered map needs `scan`, so it needs a tree or a sorted run. [Part 3](/programming/pointers-all-the-way-down.html) shows why databases pick the ordered map even when most lookups are points.

## The Boom hierarchy: laws decide what you can merge

Contracts differ in which operations they have. They also differ in which laws those operations obey, and the laws matter as much. The *Boom hierarchy*, named after Hendrik Boom, shows this with four familiar types. ("Boom" is also Dutch for "tree," which is where the hierarchy starts.)

All four types have the same three operations:

- `empty`, the container with nothing in it.
- `single(x)`, the container with one element.
- `combine(a, b)`, which joins two containers into one.

Only the laws on `combine` tell the types apart. Each level adds one law:

| Type | Law added | In symbols | What stops mattering |
| --- | --- | --- | --- |
| Binary tree | `empty` is neutral | `combine(empty, a) = a = combine(a, empty)` | nothing: a tree remembers how it was built |
| List | associative | `combine(combine(a, b), c) = combine(a, combine(b, c))` | grouping |
| Bag | commutative | `combine(a, b) = combine(b, a)` | order |
| Set | idempotent | `combine(a, a) = a` | duplicates |

Each law throws away one kind of information. A tree keeps the shape of every combine. A list forgets the grouping and keeps only the order. A bag forgets the order and keeps the count of each element. A set forgets the count, and keeps only which elements are there.

Read the table as a list of things a store's writers must agree on. Combining a new record into a store is a `combine`. So the laws say what happens when records arrive late, out of order, or twice:

- **A log is a list.** Order matters, so every reader must see the records in one agreed order. Someone has to decide that order. The next section shows that this makes a log strong enough to solve consensus.
- **A counter or a multiset is a bag.** Order doesn't matter, so replicas can apply increments in any order and still agree. But a duplicate changes the count. So each increment must arrive exactly once.
- **A set is a set.** Duplicates don't matter either. A record that arrives twice changes nothing, so delivering it at least once is enough. Merging two replicas is a set union, and that works whatever was delivered where.

Each law the contract lacks is a thing the system must enforce instead: an agreed order for a list, exactly-once delivery for a bag. [Why isolation needs consensus](/programming/why-isolation-needs-consensus.html#conflicts-are-pairs-that-dont-commute) covers why operations that commute need no agreed order. State-based CRDTs go all the way down the table: their merge is associative, commutative, and idempotent, so replicas behave like sets.

## Logs and queues differ in one operation

A log and a queue look alike. Both hold a sequence of records, oldest first. Producers add to the end, and consumers take from the front. [Vanlightly][vanlightly] compares them by how systems use them: fan-out, replay, ordering, and competing consumers. The comparison is right, but it lists effects. One difference in the contract causes all of them:

**Reading a log changes nothing. Dequeuing from a queue removes the item.**

A log's `read(offset)` is an observer: it reports state and leaves it alone. A queue's `dequeue()` is an observer and a mutator at once. It reports the front item and removes it in one step. Everything else follows:

| | Log | Queue |
| --- | --- | --- |
| Does reading change the store? | no | yes |
| Who holds the read position? | each consumer | the store |
| Replay | free: read an old offset again | impossible: the item is gone |
| Several consumers | each sees every record (fan-out) | they compete, and each item goes to one |
| A consumer crashes | it restarts from its own offset | the item is lost, unless `dequeue` takes a lease and `ack` finishes it |
| Consensus number | ∞ | 2 |

The first rows are direct. A read that changes nothing can't use anything up. Many consumers can read the same record, and one consumer can read it twice. The position has to live with the consumer, because the store has no reason to track it. A destructive read is the opposite. The store must know what was taken, so it holds the position, and two consumers can't both get the same item.

The last row is the deepest. [Herlihy][herlihy-waitfree] (1991) ranked objects by their *consensus number*: how many processes can agree on a value using the object, wait-free. A FIFO queue has consensus number 2 (his Theorem 7). He then adds one operation: "*peek* returns but does not remove the first item in the queue." His Theorem 8 says this *augmented queue* has infinite consensus number. The protocol is two lines. Each process enqueues its input, then peeks, and the first enqueue wins. A log is an augmented queue: append, then read offset 0. That is why a shared log can carry a replicated state machine, as in Corfu or Kafka used as a commit log, and a queue can't. [Why isolation needs consensus](/programming/why-isolation-needs-consensus.html#which-objects-let-processes-agree) covers consensus numbers.

### Each one rebuilds the other

Real systems blur the line, and the contract view shows how. Each one adds the operation the other has.

A queue that loses items when a consumer crashes is rarely acceptable. So SQS makes `dequeue` a lease: the item becomes invisible for a timeout, and the consumer deletes it once done. If the consumer crashes, the lease expires and the item comes back. The destructive read has split into a read and a later write, which is a step toward the log. The price is duplicates. A slow consumer can lose its lease and still finish, so a second consumer processes the same item. SQS promises at-least-once delivery, and AWS tells consumers to make processing idempotent. In Boom terms, it asks the consumer to treat the queue as a set.

A log has no competing consumers. So Kafka adds consumer groups: it splits a topic into partitions and gives each partition to one consumer in the group. Each consumer commits its offset back into Kafka, to an internal compacted topic, `__consumer_offsets`. The store now tracks positions, and two consumers in a group never read the same record, which is a step toward the queue.

### Pub-sub sits between them

A publish-subscribe channel has `subscribe(filter)`, `publish(event)`, and delivery of matching events. inotify, database changefeeds, and message buses all have this contract. A subscriber sees only events published after it subscribed.

So pub-sub is a log with no old offsets: fan-out, but no replay. It is also a queue per subscriber, which is how Amazon SNS feeding SQS queues builds it. Either way, its key questions are the log's and the queue's: can an event be missed, are events ordered, and what happens when a subscriber falls behind?

## What the rest of the series builds

A contract says what a store promises. It says nothing about how the store keeps the promise. The rest of the series works down from the contract:

```
contract         Part 1: map, ordered map, log, queue
  → structure    Part 2: hash tables, trees, and pairs of them
  → layout       Part 3: pointers in RAM, page numbers on disk
  → engine       Part 4: what a database drops when it fits in memory
```

## Open questions <!-- omit in toc -->

- Is the five-row contract table the right set? Candidates to add: a register (a map with one key), a blob store.
- Decide whether `scan` on an ordered map deserves its own section, since Part 3 leans on it.
- Who introduced the Boom hierarchy in print? The name honors Hendrik Boom; Meertens's "Algorithmics" (1986) and Bunkenburg (1994) are the likely sources. Check before naming anyone else.

Verified 2026-11-29:

- Herlihy 1991: FIFO queues have consensus number 2 (Theorem 7). The "augmented queue" adds `peek`, which "returns but does not remove the first item," and has infinite consensus number (Theorem 8). The protocol is `enq(q, input); return peek(q)`.
- SQS: a received message stays in the queue, hidden for the visibility timeout (default 30 s, up to 12 h, extendable with `ChangeMessageVisibility`). The consumer must call `DeleteMessage`. Delivery is at least once, and AWS says processing should be idempotent.
- Kafka: within a consumer group, each partition goes to exactly one consumer at a time. The group coordinator appends offset commits to the compacted internal topic `__consumer_offsets`, keyed by group, topic, and partition.
- Boom hierarchy (Wikipedia, Disco docs): tree, list, bag, set share `null`, `single`, `append`; lists add associativity, bags commutativity, sets idempotence. Named after Hendrik Boom. Bunkenburg (DOI 10.1007/978-1-4471-3236-3_1, confirmed) extends it to 16 combinations of laws, including "mobiles"; [Colyer's summary](https://blog.acolyer.org/2014/11/06/the-boom-hierarchy/) is a readable entry point.

## References <!-- omit in toc -->

1. [Programming with Abstract Data Types][liskov-zilles] — Liskov, Zilles, SIGPLAN Notices 1974; an abstract data type is defined by its operations
2. [Wait-Free Synchronization][herlihy-waitfree] — Herlihy, TOPLAS 1991; consensus numbers, including queues and queues with `peek`
3. [Event-Driven Architectures: The Queue vs the Log][vanlightly] — Vanlightly, 2018; the comparison by use
4. [The Log: What every software engineer should know about real-time data's unifying abstraction][kreps-log] — Kreps, 2013
5. [The Boom Hierarchy][bunkenburg] — Bunkenburg, Functional Programming, Glasgow 1993 (1994)
6. [The Boom hierarchy][disco-boom] — Disco language docs; a short introduction, and the source for the name
7. [Abstract data type][wiki-adt] — Wikipedia; "an abstract stack can be implemented by a linked list or by an array"
8. [Queues are no longer the right abstraction][inngest-queues] — Inngest; TODO: read and decide whether it belongs

[liskov-zilles]: https://doi.org/10.1145/942572.807045 "Programming with Abstract Data Types"
[herlihy-waitfree]: https://doi.org/10.1145/114005.102808 "Wait-Free Synchronization"
[vanlightly]: https://jack-vanlightly.com/blog/2018/5/20/event-driven-architectures-the-queue-vs-the-log "Event-Driven Architectures: The Queue vs the Log"
[kreps-log]: https://engineering.linkedin.com/distributed-systems/log-what-every-software-engineer-should-know-about-real-time-datas-unifying "The Log"
[bunkenburg]: https://doi.org/10.1007/978-1-4471-3236-3_1 "The Boom Hierarchy"
[disco-boom]: https://disco-lang.readthedocs.io/en/latest/reference/boom.html "The Boom hierarchy"
[wiki-adt]: https://en.wikipedia.org/wiki/Abstract_data_type "Abstract data type"
[inngest-queues]: https://www.inngest.com/blog/queues-are-no-longer-the-right-abstraction "Queues are no longer the right abstraction"
