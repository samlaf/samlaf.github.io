---
title:  "Sharing state"
series: concurrency
category: programming
date:   2026-12-12
---

<!-- STUB. Outline and notes only; prose to come. -->

Working title.

**Thesis:** when tasks touch the same memory, two questions decide everything. What can one task see of another's writes? That is the memory model. And how much does each task depend on the scheduler to finish? That is the progress ladder, from wait-free down to deadlock-free. Locks, lock-free structures and transactional memory are three answers to the second question. Transactional memory works only if a transaction can run again, which ties it back to the programs of Part 1. Message passing avoids shared memory altogether, and Lauer and Needham showed it is the same design in another shape.

**Scope:** {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %} owns the scheduler itself. This post owns the progress terms: wait-free, lock-free, obstruction-free, starvation-free, deadlock-free. Links out:

- A crash is a thread the scheduler never runs again, so the same ladder measures fault tolerance. {% include xref.html url="/programming/progress-when-machines-crash.html" text="Progress when machines crash" %} takes the ladder to machines, transactions and consensus.
- Serializability as compare-and-swap (CAS) on many objects, and consensus numbers, live in {% include xref.html url="/programming/why-isolation-needs-consensus.html" text="Why isolation needs consensus" %}.
- Transactional memory next to database concurrency control lives in {% include xref.html url="/programming/in-memory-engines.html#3-transactional-memory-asks-the-same-three-questions" text="When the database fits in memory" %}.

- [1. What a task can see](#1-what-a-task-can-see)
- [2. The scheduler as adversary](#2-the-scheduler-as-adversary)
- [3. The table](#3-the-table)
  - [Spinlocks and ticket locks](#spinlocks-and-ticket-locks)
- [4. Readers that never wait](#4-readers-that-never-wait)
- [5. Transactional memory](#5-transactional-memory)
- [6. Messages instead of memory](#6-messages-instead-of-memory)
- [Open questions](#open-questions)
- [References](#references)

## 1. What a task can see

- A memory model says which writes a read may return. The key relation is *happens-before*: a write is visible to a read that happens after it.
- Programs without data races see sequential consistency (SC-DRF; Adve and Hill, 1990). C++11, Java and Go all promise this. A program with a race gets weaker guarantees, or none.
- Cox's three-part "Memory Models" series covers hardware, programming languages and Go's own model.
- A cooperative switch is a synchronization point. Cox: coroutine switches create happens-before edges, so coroutines that share data need no locks. Preemptive threads get no such edges for free.
- The same relation across machines is Lamport's. See {% include xref.html url="/programming/ipc-to-rpc.html" text="From IPC to RPC" %}.

## 2. The scheduler as adversary

Context: multicore shared memory, so the usual requirements are strong. Safety is usually linearizability. Liveness is the interesting part.

> Non-blocking means: other threads being suspended or delayed won't prevent eventual progress.

So non-blocking is about not depending on the scheduler:

- **Lock-based:** "I need the scheduler to eventually run thread A so it can release the lock."
- **Obstruction-free:** "I finish in a bounded number of steps, but only if the scheduler runs me alone for a while."
- **Lock-free:** "Whatever the scheduler does, someone succeeds, so the system as a whole progresses. I might not."
- **Wait-free:** "Whatever the scheduler does, I succeed in a bounded number of steps."

![image](/assets/concurrency-series/x-free-temporal-diagram.png)

## 3. The table

Herlihy and Shavit, "On the Nature of Progress" (OPODIS 2011):

|  | Doesn't depend on the scheduler | Depends on it, non-blocking | Depends on it, blocking |
| --- | --- | --- | --- |
| **Everyone progresses** | wait-free | obstruction-free | starvation-free |
| **Someone progresses** | lock-free | clash-free | deadlock-free |

Examples:

| Condition | Example |
| --- | --- |
| Wait-free | hardware fetch-and-add; CAS-based consensus; readers in RCU |
| Lock-free | a CAS retry loop (a failed CAS means another succeeded); lock-free stacks, queues, hash tables |
| Obstruction-free | single-decree Paxos; software transactional memory |
| Starvation-free | a fair (ticket) lock |
| Deadlock-free | a test-and-set spinlock |

- "Lock-free" doesn't mean "uses no locks." It means no thread's delay can stop the whole system. "Livelock-free" would be a better name.

![image](/assets/concurrency-series/x-free-venn-diagram.png)

- Weaker liveness notions, for contrast: termination (consensus protocols), guaranteed eventual entry to a critical section, fair access under contention.

### Spinlocks and ticket locks

- The two blocking cells differ in one thing: whether a waiter's priority improves while it waits. A test-and-set spinlock is deadlock-free. Someone always gets the lock, but an unlucky thread can lose every race. A ticket lock is starvation-free. A thread's ticket never changes, so every thread ahead of it eventually leaves, and its turn comes. Both still need the scheduler to run each holder until it releases, which is why they sit in the blocking column.
- Transactions hold many locks at once, which adds deadlock. {% include xref.html url="/programming/progress-when-machines-crash.html#from-deadlock-free-to-starvation-free" text="Progress when machines crash" %} covers how databases prevent or detect it, and why "abort the younger" is the ticket lock again.

## 4. Readers that never wait

- Copy the data, then publish it with one CAS on a root pointer. Readers are wait-free, because they read an immutable version. Writers are lock-free.
- RCU in the Linux kernel, persistent data structures, and MVCC snapshots all use this pattern. So does LMDB's root swap in the caches post.
- Persistent data structures aren't a subset of lock-free structures. They are the technique that makes lock-free updates easy.
- Link the reads post: snapshot reads go brrrr for the same reason.
- RCU and LMDB are the same pattern. LMDB adds persistence:

  | | RCU | LMDB |
  | --- | --- | --- |
  | Readers | read the current pointer, no locks | read the root from the meta page, no locks |
  | Writer | copies the node, edits the copy, swaps the pointer | copies every page on the path from leaf to root, writes a new root |
  | Publish point | one atomic pointer store | one of two meta pages, then fsync |
  | Writers | usually serialized by a lock | one at a time, under a global mutex |
  | Freeing old versions | after a grace period, once no reader that started before can still see them | once no reader's transaction is old enough to need the page, tracked in a reader table |
  | Failure mode | a long read-side section delays freeing, so memory grows | a long read transaction pins old pages, so the file grows |

- Only the readers are wait-free. With one CAS on the root, writers would be lock-free. RCU and LMDB serialize writers with a lock instead, so their writers are blocking.
- The waiting moves from readers to reclamation. An old version can be freed only once every reader that might see it has finished. One stalled reader therefore blocks freeing, and memory or the file grows without bound. Kernel RCU infers quiescent states, for example "every CPU has context-switched since then," so it needs no bookkeeping per reader. LMDB's reader table is closer to epoch-based reclamation: each reader records the version it started from. This is the same question as the open question on epoch-based reclamation below.
- The copy size differs. RCU copies the node it changes, often just one. A copy-on-write B+tree must copy the whole path to the root, because each parent stores its children's addresses. So an LMDB write costs pages in proportion to the tree's depth.
- Durability comes almost free in LMDB: the root flip is the commit, so it needs no log. Link the recovery post's shadow paging section.
- The same pattern shows up in copy-on-write file systems (btrfs, ZFS), Clojure's persistent maps, and Rust's `arc-swap` and `im` crates.

## 5. Transactional memory

- Run a block atomically. The runtime tracks what the block reads and writes, and if another block conflicts, it aborts one and runs it again. It is optimistic concurrency control, for memory.
- **Locks don't compose.** Two queues, each safe under its own lock, can't move an item from one to the other atomically without taking both locks, in an order every caller agrees on. Harris, Marlow, Peyton Jones and Herlihy, *Composable Memory Transactions* (PPoPP 2005), give transactions that compose: `atomically` runs one, `retry` blocks until something it read changes, and `orElse` tries an alternative.
- **A transaction must be able to run again.** So it can't launch a missile, or even print. Haskell's `STM` type allows only reads and writes of `TVar`s, so the type checker guarantees every transaction can be re-run. An `STM` transaction is a program in the sense of {% include xref.html url="/programming/code-that-waits.html#1-what-you-hold" text="Code that waits" %}, Q3. Clojure's refs rely on discipline instead, with the `io!` macro to flag code that must not run inside one.
- STM.NET tried to add transactions to C#, where any code can do I/O. Joe Duffy's 2010 retrospective covers why Microsoft gave up.
- **Progress.** The table lists software TM as obstruction-free: DSTM-style designs are. Many practical STMs take locks at commit (TL2, for one), which makes them blocking.
- **Hardware TM.** Intel turned TSX off by microcode on Skylake through Coffee Lake in June 2021, as a mitigation for TSX Asynchronous Abort. The CPUs still report RTM, but every transaction aborts; a new CPUID bit, `RTM_ALWAYS_ABORT`, tells software. Some newer parts ship without TSX. TODO: check which current server CPUs still have it.
- {% include xref.html url="/programming/in-memory-engines.html#3-transactional-memory-asks-the-same-three-questions" text="When the database fits in memory" %} compares TM with database concurrency control: Hekaton ≈ software TM + versions + a redo log.

## 6. Messages instead of memory

- **Actors** (Hewitt, 1973): each actor has an address and a mailbox, and handles one message at a time. Erlang processes, Akka, Orleans.
- **CSP** (Hoare, 1978): processes are anonymous and talk over named channels, at first only by rendezvous. occam, Go's channels.
- Go's proverb: "Don't communicate by sharing memory; share memory by communicating."
- **The duality.** Lauer and Needham, "On the Duality of Operating System Structures" (1979): a message-based system and a procedure-based one map onto each other, part for part, and the same program performs the same in either. So the choice depends on the machine and the team, not on the problem.
- A channel is a queue. Bounded channels give backpressure. See {% include xref.html url="/programming/schedulers-everywhere.html#6-active-queue-management" text="Schedulers everywhere" %}.
- Across machines, actors meet the network: {% include xref.html url="/programming/ipc-to-rpc.html" text="From IPC to RPC" %}.

## Open questions

- Verify the Herlihy–Shavit table, especially clash-free.
- Wait-free in practice: helping-based queues are rare because they are complex. Is wait-freedom mostly academic?
- Memory reclamation: the old notes listed epoch-based reclamation as lock-free. Check it: a stalled thread can block every epoch from advancing, so it may only be blocking, unlike hazard pointers.
- Narrow the table's "software transactional memory" to DSTM-style designs, or add TL2 under blocking?
- Check the details of Duffy's retrospective before citing specific reasons.
- Which current server CPUs still ship working TSX?

## References

- Herlihy and Shavit, ["On the Nature of Progress"](https://lrita.github.io/images/posts/datastructure/on-the-nature-of-progress.pdf), OPODIS 2011
- Adve and Hill, "Weak Ordering — A New Definition," ISCA 1990
- Russ Cox, ["Memory Models"](https://research.swtch.com/mm), 2021
- Russ Cox, ["Coroutines for Go"](https://research.swtch.com/coro), 2023
- Harris, Marlow, Peyton Jones and Herlihy, "Composable Memory Transactions," PPoPP 2005
- Joe Duffy, "A (brief) retrospective on transactional memory," 2010
- Herlihy, Luchangco, Moir and Scherer, "Software Transactional Memory for Dynamic-Sized Data Structures," PODC 2003
- Dice, Shalev and Shavit, "Transactional Locking II," DISC 2006
- Hewitt, Bishop and Steiger, "A Universal Modular ACTOR Formalism for Artificial Intelligence," IJCAI 1973
- Hoare, "Communicating Sequential Processes," CACM 1978
- Lauer and Needham, "On the Duality of Operating System Structures," Operating Systems Review 1979
- Go blog, ["Share Memory By Communicating"](https://go.dev/blog/codelab-share), 2010
