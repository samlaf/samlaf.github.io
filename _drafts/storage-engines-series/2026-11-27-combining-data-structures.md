---
title:  "Combining data structures"
series: "Storage engines, Part 2"
series_url: "/programming/storage-engines-series-intro.html"
category: programming
date:   2026-11-27
---

> This is Part 2 of a five-part [series on storage engines](/programming/storage-engines-series-intro.html).
>
> 1. **[Stores as abstract types](/programming/stores-as-abstract-types.html)** — *the contract*: what a store promises, separate from how it is reached and how it is built, and why a log and a queue differ in one operation.
> 2. **Combining data structures** — *the structures*: everything built from arrays and pointers, and why real systems pair two structures to answer two kinds of question.
> 3. **[Pointers all the way down](/programming/pointers-all-the-way-down.html)** — *the layout*: what following a pointer costs in RAM and on disk, and how that cost sets the size of a node.
> 4. **[When the database fits in memory](/programming/in-memory-engines.html)** — *the engine*: what is left of a database once the disk stops being the bottleneck, and how close that comes to transactional memory.
> 5. **[Merkleized storage engines](/programming/merkleized-storage-engines.html)** — *a case study*: an engine that must produce a Merkle root of its state after every block, and how Ethereum clients went from hash keys to path keys to trie-native databases.

<!-- STUB. Outline and notes only; prose to come. Notes come from the hackmd draft "Datastructures". -->

Working title.

**Thesis:** every data structure is built from two things: arrays, which are contiguous memory, and pointers, which reach memory somewhere else. Each structure answers some questions fast and others slowly. Real systems pair two structures over the same data, so each question gets a structure that answers it fast.

**Scope:** Part 1 owns abstract data types and contracts. Part 3 owns what a pointer costs and how that sets node size. Lock-free structures stay in [Progress conditions](/programming/progress-conditions.html) as examples. Single-engine concurrency control and recovery live in the Databases series.

## 1. Arrays and pointers

- Every structure is built from arrays (contiguous memory) and pointers (a reference to memory elsewhere).
- From those two: array, vector or slice, linked list (singly or doubly), tree, DAG.
- A hash table isn't a third primitive. It combines a hash function, an array, and a linked list per bucket (unless it uses open addressing).

  ![std::unordered_set as one linked list of nodes, each holding a hash and a value, with an array of buckets pointing into the list](/assets/storage-engines-series/unordered-set-layout.png)

  *`std::unordered_set`: an array of buckets pointing into one linked list of nodes. TODO: credit the source talk (likely Matt Kulukundis, CppCon 2017).*


## 2. Which structure for which question

- Hash table: point lookups, when order doesn't matter.
- Linked list: ordered range queries, when inserts and removes happen only at the ends (FIFO, LIFO, LRU). In memory, a vector almost always beats it ([HN thread](https://news.ycombinator.com/item?id=13263709)).
- Tree: an ordered collection with inserts and lookups anywhere.
- Zoos to mine for examples: [data structure zoo](https://g1thubhub.github.io/data-structure-zoo.html), [ordered set zoo](https://igoro.com/archive/data-structure-zoo-ordered-set/).

## 3. Pairs of structures

Pair a structure with fast random access (an array or a hash table) with one that has fast ordered or sequential access (a list or a tree). Each answers its own question over the same data. This shows up everywhere:

- Database indexes: a B+tree beside a hash index.
- Filesystems: an inode table beside a directory tree.
- Memory allocators: free lists beside trees indexed by size.

### Array plus list: the hash table itself

```go
type HashTable struct {
    buckets []*Node // the array finds the bucket in O(1)
}

type Node struct {
    key, value any
    next       *Node // the list holds the keys that collide
}
```

- Why the pair works: the array gives fast random access by key. The list gives fast sequential operations: insert and delete at a known position, and iteration.

### Tree plus hash index

```go
type IndexedTree struct {
    tree  *TreeNode          // ordered operations
    index map[Key]*TreeNode  // O(1) point lookups
}
```

- Both kinds of query get fast, at the cost of memory and of keeping both in step on every write.
- [Griffin](https://arxiv.org/html/2407.13294v1) does this in a database: a hash table for point operations, a B+tree for ranges, synchronized periodically, with precision locking to avoid phantoms.

  ![Griffin: transactions go to a hash table for O(1) point operations and a B+tree for O(log N) range operations, with periodic synchronization from the hash table to the B+tree and precision locking for phantom avoidance](/assets/storage-engines-series/griffin-architecture.png)

  *Griffin's design, from [the paper](https://arxiv.org/html/2407.13294v1).*


### Two indexes for two questions: the LRU cache

```go
type LRUCache struct {
    items      map[Key]*Node // which entry has key X?
    head, tail *Node         // doubly linked, in order of last use: what do I evict?
}

func (c *LRUCache) Get(key Key) Value {
    node := c.items[key] // O(1) lookup
    c.moveToFront(node)  // O(1) reorder
    return node.value
}
```

- The primary index serves the main access pattern. The secondary index serves something else: order, eviction.
- The hash table answers "does key X exist?" The list answers "what do I evict?"

## 4. Persistent structures (in the functional sense)

- Old versions stay readable after an update, because an update copies only the path it changes.
- HAMT: [ezyang, The case of the hash array mapped trie](https://blog.ezyang.com/2010/03/the-case-of-the-hash-array-mapped-trie/). Anything by Phil Bagwell.
- Link [Progress conditions §6](/programming/progress-conditions.html#6-readers-that-never-wait): persistent structures are the technique that makes lock-free updates easy.

## 5. Durable structures (in the database sense)

- Bitcask: a hash table in memory over a log on disk. [Bitcask hash table merge](https://building-systems.xyz/bitcask-hash-table-merge/).
- Griffin again: https://arxiv.org/html/2407.13294v1
- [Evan Jones, ordered vs unordered indexes](https://www.evanjones.ca/ordered-vs-unordered-indexes.html). Part 3 already uses it; decide which post owns it.
- [TUM, blob paper](https://www.cs.cit.tum.de/fileadmin/w00cfj/dis/papers/blob.pdf): how ext4 and common databases store large objects.

  ![Table comparing large object storage in ext4, PostgreSQL, SQLite, SQL Server, MySQL/InnoDB, and the paper's design: physical format, maximum size, read cost, prefix indexing limit, and duplicated copies](/assets/storage-engines-series/blob-implementations-table.png)

  *Table I from [the TUM blob paper](https://www.cs.cit.tum.de/fileadmin/w00cfj/dis/papers/blob.pdf). TODO: add the paper's title and authors.*

- ext4's [HTree](https://en.wikipedia.org/wiki/HTree): a hashed B-tree for directories.

## 6. Database indexes

- B+tree, LSM tree, hash index (Bitcask), Bw-tree.
- Secondary indexes are the pairs of section 3, applied to a table.

## Open questions

- Should database indexes (B+tree vs LSM vs hash) end this post or Part 3? Part 3 explains node size, which is what separates B+trees from LSMs.
- The crash post in the Databases series already covers LSM trees, LMDB's copy-on-write B+tree, and the Bw-tree from the durability side. Link it, and don't repeat it.
- Local vs global secondary indexes in a sharded database: here, or in Carving?
