---
title:  "Merkleized storage engines"
series: "Storage engines, Part 5"
series_url: "/programming/storage-engines-series-intro.html"
category: programming
date:   2026-11-29
---

> This is Part 5 of a five-part [series on storage engines](/programming/storage-engines-series-intro.html).
>
> 1. **[Stores as abstract types](/programming/stores-as-abstract-types.html)** — *the contract*: what a store promises, separate from how it is reached and how it is built, and why a log and a queue differ in one operation.
> 2. **[Combining data structures](/programming/combining-data-structures.html)** — *the structures*: everything built from arrays and pointers, and why real systems pair two structures to answer two kinds of question.
> 3. **[Pointers all the way down](/programming/pointers-all-the-way-down.html)** — *the layout*: what following a pointer costs in RAM and on disk, and how that cost sets the size of a node.
> 4. **[When the database fits in memory](/programming/in-memory-engines.html)** — *the engine*: what is left of a database once the disk stops being the bottleneck, and how close that comes to transactional memory.
> 5. **Merkleized storage engines** — *a case study*: an engine that must produce a Merkle root of its state after every block, and how Ethereum clients went from hash keys to path keys to trie-native databases.

<!-- STUB. Outline and notes only; prose to come. Notes come from the second half of the hackmd draft "Merkleized Databases". -->

Working title.

**Thesis:** a blockchain node runs a storage engine with one extra duty: after every block, it must produce a Merkle root of the whole state. That duty fights the engine. Ethereum's Merkle Patricia Trie (MPT) is a tree of pointers, and geth first stored it inside another tree of pointers, LevelDB's LSM. Each step in geth's history (hash keys, then a flat snapshot, then path keys) cuts the cost of following those pointers. The last step drops content addressing for location addressing, and a persistent structure for one updated in place.

**Scope:** this is a case study for the series. [Pointers all the way down](/programming/pointers-all-the-way-down.html) owns what a pointer is and what following one costs; hash keys vs path keys is that question again. [Versions and conflicts](/programming/versions-and-conflicts.html) owns versions; path-based storage with reverse diffs is undo-log versioning. Why the network agrees on the root at all belongs to [Ordering without executing](/blockchain/ordering-without-executing.html), in the BFT consensus series.

## 0. Hook (from the hackmd intro)

Vitalik is trying very hard to make state tree research [sexy again](https://x.com/VitalikButerin/status/1817391697254371344),

![Distracted-boyfriend meme: Ajtai hash function drawing attention away from Verkle, Poseidon, and Binius SHA256 provers](/assets/merkleized-storage-engines/state-tree-meme.png)

and it's kind of working. Crypto and research are sexy; hard engineering and optimization typically aren't. This post is about the latter: the current ways to make the Merkle Patricia Trie that Vitalik wants to [get rid of](https://x.com/VitalikButerin/status/1239359499963695106) fast. The fun stuff is in [Future](#3-future).

Gakonst's [summary](https://x.com/gakonst/status/1777306306598089094) of how Reth speeds up transaction processing prompted the longer form.

Topics to cover: async I/O, SSDs, async execution, MPT key schemes, Turbo-geth's breakthrough.

## 1. Geth

![Gakonst on geth: LevelDB plus trie keys gives log-squared overhead](/assets/merkleized-storage-engines/gakonst-geth-triedb.png)

History of geth's database:

1. original hash-key storage
2. snapshot flat DB, [added in 2020](https://blog.ethereum.org/2020/07/17/ask-about-geth-snapshot-acceleration) for snap sync and better reorg handling
3. path-based storage, [added in 2023](https://blog.ethereum.org/2023/09/12/geth-v1-13-0)

### 1.1 Hash-key storage

The trie (left) and the LevelDB key-value store (right):

![Slide: each Patricia trie node stored in the database under the hash of its RLP encoding](/assets/merkleized-storage-engines/hash-keys-leveldb-records.png)

Storing an EOA with a balance of 1 ETH and a nonce of 3:

![Sketch: looking up an account through the trie, one LevelDB get per node, keyed by hash](/assets/merkleized-storage-engines/hash-keys-eoa-lookup.png)

See the [spec](https://ethereum.org/en/developers/docs/data-structures-and-encoding/patricia-merkle-trie/) and this [tutorial](https://github.com/gabrocheleau/merkle-patricia-trees-examples) for the MPT's structure.

### 1.2 Snapshot flat DB

> A while back Geth introduced its snapshot acceleration structure (not enabled by default). A snapshot is a complete view of the Ethereum state at a given block. Abstract implementation wise, it is a dump of all accounts and storage slots, represented by a flat key-value store.
>
> Whenever we wish to access an account or storage slot, we only pay 1 LevelDB lookup instead of 7-8 as per the trie. Updating the snapshot is also simple in theory, after processing a block we do 1 extra LevelDB write per updated slot.
>
> The snapshot essentially reduces reads from O(log n) to O(1) (times LevelDB overhead) at the cost of increasing writes from O(log n) to O(1 + log n) (times LevelDB overhead) and increasing disk storage from O(n log n) to O(n + n log n).
>
> — <https://blog.ethereum.org/2020/07/17/ask-about-geth-snapshot-acceleration>

![Geth state model: state DB caches over snapshot diff and disk layers](/assets/merkleized-storage-engines/geth-snapshot-layers.png)

- Ties to [Combining data structures](/programming/combining-data-structures.html): two structures over the same data, one for each question (the trie for the root, the flat map for reads).

### 1.3 Path-based storage

Path-based storage keeps only the latest trie on disk and rebuilds recent past states from reverse diffs. That's closer to undo-log versioning (InnoDB-style) than to pure copy-on-write.

From geth's [v1.13.0 post](https://blog.ethereum.org/2023/09/12/geth-v1-13-0), on why pruning was hard and what changed:

With hash keys, the MPT was not a tree but a DAG. For example, all EOAs with the same nonce and balance pointed to the same LevelDB node.

![Sketch: two state roots sharing unchanged nodes, so the trie is a DAG](/assets/merkleized-storage-engines/hash-keys-shared-nodes.jpg)

Geth's MPT was a [persistent data structure](https://en.wikipedia.org/wiki/Persistent_data_structure). Functional programmers praise those, but here sharing made pruning very hard. Path-based keys duplicate every shared node and give each one a key that depends only on its position, not on the tree's content, so it never changes. Geth gave up the functional structure for one updated in place, and gained a lot.

![Sketch: with path keys, the next state updates the root and leaf in place](/assets/merkleized-storage-engines/path-keys-in-place-update.jpg)

Preston Evans names a gain beyond pruning:

> the on-disk storage location where we keep a node should not depend on the specific contents of the merkle tree! That way, we can fetch all of the data at once, instead of reading one node at a time.
>
> — <https://sovereign.mirror.xyz/jfx_cJ_15saejG9ZuQWjnGnG-NfahbazQH98i1J3NN8>

The Nethermind team, building something similar:

> The benefits of this approach are:
> - shorter data access time as reading leaf nodes of MPT does not require traversing the trie — affecting block processing and JSON-RPC handling
> - no pruning requirement because old data is naturally overwritten when changes happen
> - opens the possibility for an efficient snap server implementation, making it fast and easy to fetch ranges of data from the database.
>
> — <https://medium.com/nethermind-eth/nethermind-client-3-experimental-approaches-to-state-database-change-8498e3d89771#3583>

### 1.4 How geth uses these databases

Top-level functions (from [this talk](https://youtu.be/aEAfgdXh0zc?si=q5pPxEafkTZged9H&t=1510)):

- Insert Block (with block number)
    - [Process](https://github.com/ethereum/go-ethereum/blob/de6d5976794a9ed3b626d4eba57bf7f0806fb970/core/blockchain.go#L1927)
        - [Apply Txs](https://github.com/ethereum/go-ethereum/blob/de6d5976794a9ed3b626d4eba57bf7f0806fb970/core/state_processor.go#L89) (with tx hash)
        - [Finalize](https://github.com/ethereum/go-ethereum/blob/de6d5976794a9ed3b626d4eba57bf7f0806fb970/core/state_processor.go#L102)
            - Intermediate Root (with prefetcher stats)
                - Flush Storage Trie
                - Flush Accounts Trie
    - [Validate State](https://github.com/ethereum/go-ethereum/blob/de6d5976794a9ed3b626d4eba57bf7f0806fb970/core/blockchain.go#L1935)
    - [Write Block](https://github.com/ethereum/go-ethereum/blob/de6d5976794a9ed3b626d4eba57bf7f0806fb970/core/blockchain.go#L1971)

The snapshot is updated when the block is written. In current geth, Write Block calls `StateDB.Commit`, which reaches [`MPTDatabase.Commit`](https://github.com/ethereum/go-ethereum/blob/master/core/state/database_mpt.go). There, `snap.Update` adds the block's changes as a new in-memory diff layer, and `snap.Cap(root, 128)` keeps 128 diff layers, flattening older ones into the disk layer. With path-based storage, geth skips the separate snapshot: it is built into the path database.

## 2. Two ways to do better

Gakonst names two ways to beat geth's log²(n). Both cut overhead and add parallelism:

1. Make the trie the index ([§2.1](#21-the-trie-as-the-index)).
2. Separate execution from the state commitment, as Erigon and Reth do ([§2.2](#22-turbo-geth-erigon-reth)).

### 2.1 The trie as the index

![Gakonst: replace the LSM with the MPT as the database index, as MonadDB and Firewood do](/assets/merkleized-storage-engines/gakonst-mpt-native-db.png)

Path keys make reads fast: a key reaches a leaf directly, so a read pays only the LSM lookup, about log₂(n). Writes still need about log²(n) disk accesses, because every inner node on the path must be updated.

One fix: a custom database that replaces the LSM or B-tree index with the MPT itself. The trie is no longer embedded in another index, so reads and writes cost about log₁₆(n).

### 2.2 Turbo-geth, Erigon, Reth

![Gakonst: why geth has the state root ready faster than Reth and Erigon](/assets/merkleized-storage-engines/gakonst-erigon-reth-intro.png)

![Gakonst: Erigon separates execution from state commitment](/assets/merkleized-storage-engines/gakonst-erigon-separation.png)

![Gakonst: separate execution plus state root is slower today than geth integrated](/assets/merkleized-storage-engines/gakonst-separation-cost.png)

## 3. Future

![Gakonst: where Reth goes next for state root performance](/assets/merkleized-storage-engines/gakonst-future-work.png)

### 3.1 Binary trees

> The R in RAM stands for “random”, which is another problem for disk-based data because random access is much slower than sequential access, even on SSDs. So data structures like binary trees are not viable while B-trees and LSM-trees are OK. Concurrent access to data structures is also a topic.
>
> — <https://build-your-own.org/database/00a_overview>

Surprisingly, that doesn't hold for MPTs with path keys: the disk format can be separated from the tree's arity, as [Preston Evans describes](https://sovereign.mirror.xyz/jfx_cJ_15saejG9ZuQWjnGnG-NfahbazQH98i1J3NN8). Ties to [Pointers all the way down](/programming/pointers-all-the-way-down.html) §5: node size follows what a dereference costs, not the logical arity.

So the custom MPT databases in [§2.1](#21-the-trie-as-the-index) aren't optimal; they stay 16-ary to remain EVM compatible.

### 3.2 Sparse Merkle trees

<https://github.com/ethereum/consensus-specs/issues/1472>

### 3.3 QMDB

- <https://arxiv.org/abs/2501.05262>
- <https://commonware.xyz/blogs/qmdb>

## References

- <https://www.youtube.com/watch?v=rq4EghqoIZk>
