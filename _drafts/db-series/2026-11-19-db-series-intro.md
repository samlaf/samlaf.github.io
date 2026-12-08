---
title:  "Databases"
category: programming
date: 2026-11-19
---

A database keeps many copies of the same data. The log holds every change. The data files hold the current state. The buffer pool holds hot pages in RAM. Replicas hold the whole database on other machines. Caches hold whatever was read recently, and views hold results computed from the rest. Each copy buys something: durability, speed, or scale. And each one can disagree with the others. A replica lags behind its primary, a cache entry goes stale, and a page in RAM runs ahead of the disk.

This series asks two questions of every copy. Where does it live? And what keeps it in step with the rest?

{% include xref.html url="/programming/agreement-series-intro.html" text="Agreement" %} is the theory behind those questions: which promises force machines to coordinate, and how much. This series is the practice: how real systems place their copies, and what each choice costs. It uses the terms Agreement defines, and recaps them where a post needs them.

## The map

![One engine: the buffer pool and the log side by side above the disk, with what crosses each interface](/assets/db-cuts/01-engine-stack.svg)

Part 1 builds this stack: SQL, then access methods, then the buffer pool and the log side by side, then disk. Each interface in it is a place to cut the engine apart, to ship a copy to another machine, or to put a cache. Caches and crash recovery come back to the same stack.

## The articles

The series moves in three steps. It starts inside one database, moves out to copies that live beside it, and ends with what happens when things fail.

**Inside the database**

1. **{% include xref.html url="/programming/carving-a-database-at-its-joints.html" text="Carving a database at its joints" %}** — *where the copies go*. Every distributed database, from sharded Postgres to Spanner, Aurora, and Calvin, is the same engine cut in different places. Each design picks where it splits the data, where it replicates it, and who decides what commits.
2. **{% include xref.html url="/programming/versions-and-conflicts.html" text="Versions and conflicts" %}** — *copies in time*. Inside one engine, concurrency control answers three questions: what it keeps of the past, what it checks for conflicts, and how it checks. MVCC is one answer to the first question, and it doesn't stop phantoms on its own.
3. **{% include xref.html url="/programming/making-reads-go-brr.html" text="Making reads go brrrr" %}** — *which copy a read may use*. What each rung of consistency costs a read, the three ways a replica can know it has caught up, and when a read must leave a trace for writers to find.

**Beyond the database**

4. **{% include xref.html url="/programming/db-caches.html" text="Database caches" %}** — *copies filled on demand*. A cache can lack an entry, hold a stale one, or hold a write its source doesn't have yet. Each case needs its own mechanism, and someone pays for each.
5. **{% include xref.html url="/programming/derived-data.html" text="Derived data" %}** — *copies computed from changes*. A view kept current by computing each change's effect directly, since database changes can be added and subtracted, and by knowing when its inputs are complete.

**When things fail**

6. **{% include xref.html url="/programming/what-survives-a-crash.html" text="What survives a crash" %}** — *one machine fails*. The buffer pool is a write-back cache. Steal, force, and where a changed page goes decide what the log must hold.
7. **{% include xref.html url="/programming/who-fails.html" text="Who fails?" %}** — *every copy fails at once*. Replication masks faults that strike one copy at a time, and copies every other fault faithfully. The defenses work in time and in space instead.
