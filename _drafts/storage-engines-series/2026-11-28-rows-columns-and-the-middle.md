---
title:  "Rows, columns, and the middle"
series: storage-engines
category: programming
date:   2026-11-28
---

<!-- STUB. Outline and notes only; prose to come. Sources not yet checked against the papers are marked TODO. -->

Working title.

**Thesis:** a table is two-dimensional, but a page or a file is one-dimensional, so an engine must choose which values sit next to each other. Row layout keeps a record together. Column layout keeps an attribute together. PAX does both at two scales: rows go together into a block, and inside the block each column is stored on its own. Parquet has the same shape, with a block of hundreds of megabytes. The size changes what a reader fetches. A PAX reader fetches the whole page. A Parquet reader fetches one column chunk at a time, so the row group must be big enough that each chunk is worth a request to object storage. That is {% include xref.html url="/programming/pointers-all-the-way-down.html#5-one-structure-sized-to-what-a-dereference-costs" text="Pointers all the way down" %} again: the cost of a read sets the size of the unit.

**Scope:** this post owns how records are placed inside a page or a file, and the file formats built on that choice. Part 3 owns what a read costs and how that sets node size; this post reuses that argument instead of repeating it. Snapshots and deletes on top of immutable files (Iceberg, Delta) belong to {% include xref.html url="/programming/versions-and-conflicts.html" text="Versions and conflicts" %}; here they get a paragraph and a link. Query execution over columns (vectorized vs compiled) is out of scope; point to Kersten et al. (VLDB 2018) and DDIA 2e, chapter 4.

- [1. A table has two dimensions, a file has one](#1-a-table-has-two-dimensions-a-file-has-one)
- [2. Rows: NSM](#2-rows-nsm)
- [3. Columns: DSM](#3-columns-dsm)
- [4. The middle: PAX](#4-the-middle-pax)
- [5. Parquet is PAX at the size of a file](#5-parquet-is-pax-at-the-size-of-a-file)
  - [Row groups, column chunks, pages](#row-groups-column-chunks-pages)
  - [Encodings, then compression](#encodings-then-compression)
  - [The footer, and skipping what you don't read](#the-footer-and-skipping-what-you-dont-read)
  - [Nested data: repetition and definition levels](#nested-data-repetition-and-definition-levels)
  - [Write once](#write-once)
- [6. One idea, sized to what a read costs](#6-one-idea-sized-to-what-a-read-costs)
- [7. What the newer formats resize](#7-what-the-newer-formats-resize)
- [8. Two layouts for two workloads](#8-two-layouts-for-two-workloads)
- [Open questions](#open-questions)
- [References](#references)

## 1. A table has two dimensions, a file has one

- Open with arrays of structs vs structs of arrays (AoS vs SoA), from games and SIMD code. Most programmers have met it. It's the same choice as row-major vs column-major arrays (C vs Fortran). The slotted page comes later and belongs to Part 3.
- Storage is a line of bytes. A table is a grid. Any layout flattens the grid: row by row, column by column, or in tiles.
- What decides it: which values a query reads together. An OLTP query reads every field of a few rows. An analytical query reads a few fields of every row.

## 2. Rows: NSM

- N-ary storage model: the slotted page. A page header, a slot array growing from the front, records growing from the back. Copeland and Khoshafian coined both names, NSM and DSM, in the 1985 paper.
- Fast: insert, update, and read one whole record. One page read gets every field.
- Slow: a scan of one column still reads every byte of every row. Ailamaki et al. show the cost lands in the CPU cache too, not only on disk: each cache line brings in fields the query doesn't use.
- Link Part 3, section 2 (pages and line pointers) instead of redrawing the page.

## 3. Columns: DSM

- Copeland and Khoshafian, decomposition storage model (SIGMOD 1985): one binary relation per attribute, (surrogate, value).
- Fast: a scan reads only the columns it needs. Values of one type sit together, so they compress well and suit SIMD.
- Slow: rebuilding a row means one read per column ("tuple reconstruction"). Inserts touch every column.
- Column stores: MonetDB, C-Store (VLDB 2005), Vertica.
- Abadi, Madden, Hachem (SIGMOD 2008) ask whether a row store can fake it. A DBA tuned a commercial row store ("System X") on the Star Schema Benchmark: vertical partitioning, an index on every column, materialized views. C-Store averaged about 4 s per query. The column-like row-store designs took 80 to 220 s. Even materialized views built for the exact queries took 10.2 s.
- Then they removed C-Store's optimizations one at a time. Late materialization: almost 3x, across the board. Compression: almost 2x on average, and 10x on sorted columns, where run-length encoding works and predicates run on the runs. Invisible join: 50 to 75%. Block iteration: 5 to 50%. With all four removed, C-Store behaves like a row store. Their conclusion: layout alone isn't enough; the executor must change too.
- Late materialization: work on column positions as long as possible, and build rows only at the end. The more selective the filter, the more it saves.

## 4. The middle: PAX

- Ailamaki, DeWitt, Hill, Skounakis, "Weaving Relations for Cache Performance" (VLDB 2001). Partition attributes across.
- A page holds the same records as an NSM page. Inside it, each attribute gets its own minipage.
- Disk I/O is unchanged from NSM: the unit of I/O is still the whole page, so reconstruction never leaves the page, and a scan of one column still reads every column from disk. Cache behavior is like DSM: a scan of one attribute touches only its minipage. TODO: pull the headline numbers (cache misses, speedup); the VLDB PDF refused a direct fetch.
- The key point for the rest of the post: PAX is a two-level layout. Rows are grouped first (horizontal partition), then columns within the group (vertical partition). Every hybrid below is this, with a different group size.
- In-memory descendants say so themselves. HyPer's Data Blocks (Lang et al., SIGMOD 2016): "Since Data Blocks store data in a columnar layout, but can store all attributes of a tuple in the same block, they resemble the PAX storage format." The paper credits IBM DB2 BLU with the same idea. Data Blocks hold up to 2^16 records each, compress only cold, frozen chunks, and keep hot data uncompressed. An update to a frozen record becomes a delete plus an insert into the hot region.

## 5. Parquet is PAX at the size of a file

History: Twitter and Cloudera, 1.0 in July 2013, for Hadoop. The nested-data encoding comes from Google's Dremel paper (VLDB 2010). ORC (Hortonworks, for Hive, 2013) is the sibling with the same shape: stripes instead of row groups, a row index every 10,000 rows instead of a page index. Zeng et al. benchmark the two and find "no clear winner". One sentence on ORC is enough.

The one difference from PAX that matters: at this size, a reader no longer fetches the whole group. It fetches column chunks one by one. So Parquet is PAX in layout, but DSM in I/O.

### Row groups, column chunks, pages

```
"PAR1"
row group 0
  column chunk a   [dictionary page] [data page] [data page] ...
  column chunk b   [data page] ...
row group 1
  ...
footer (FileMetaData): schema, and per row group, per column chunk:
                       offset, size, encoding, codec, statistics
footer length (4 bytes, little-endian)
"PAR1"
```

- Row group = the PAX block. Column chunk = the minipage. Page = the unit of encoding and compression inside a chunk.
- The size that matters is the column chunk's, not the row group's. A 128 MB row group with 50 columns gives column chunks of about 2.5 MB on average. That is about the range AWS suggests for one ranged GET (8 to 16 MB). The row group is sized so that its pieces are each worth a request.
- Writers disagree on the default, and even on the unit:
  - parquet-java: 128 MB row group (`parquet.block.size`), 1 MB page, at most 20,000 rows per page.
  - Arrow C++ and PyArrow: 1,048,576 rows per row group, 1 MB page, at most 20,000 rows per page.
  - DuckDB: 122,880 rows per row group, the same as its own storage.
  - The Parquet docs recommend 512 MB to 1 GB, sized to fit one HDFS block, and say "No single page size fits all workloads."
- History, from Le Dem (Parquet's co-creator, now PMC chair): "we sized row groups based on the HDFS block size." On object storage each extra row group costs an extra request, so it is now "often common to have one big row group per file." The title becomes literal: the PAX block is the whole file.
- Two units, not one. The column chunk is the unit a reader *fetches*. The page is the unit it *decodes*: compression and most encodings run over the whole page. Scans care about the first unit. Random access (section 7) runs into the second.
- The footer is at the end because a writer streams rows and only knows the offsets once it's done ("written after the data to allow for single pass writing"). So a reader starts with two reads: the last 8 bytes, then the footer.

### Encodings, then compression

- Encoding uses the type and the values: dictionary (`RLE_DICTIONARY`), the run-length and bit-packing hybrid, delta (`DELTA_BINARY_PACKED`, `DELTA_LENGTH_BYTE_ARRAY`, `DELTA_BYTE_ARRAY`), and `BYTE_STREAM_SPLIT`, which splits each float into its bytes so a compressor finds the patterns. It doesn't shrink anything by itself.
- Compression then runs on the encoded page as bytes: Snappy, zstd, gzip, LZ4, Brotli. Which one is the default depends on the writer, not the format: parquet-java and Arrow C++ write uncompressed; Spark, PyArrow, and DuckDB write Snappy.
- Why both: encoding uses what a general compressor can't see (a column of small integers, a column with 10 distinct strings). This only works because a column chunk holds values of one type.
- Dictionary is on by default. One dictionary page per column chunk, 1 MB by default in parquet-java and Arrow. When the dictionary outgrows it, the writer falls back to plain for the rest of the chunk.
- The critique, in two papers:
  - Zeng et al. (PVLDB 17(2), 2023, with Pavlo and McKinney): Parquet and ORC were built "for the Hadoop ecosystem" in the early 2010s. What works today: dictionary encoding by default (most real columns have few distinct values), integer encodings that favor decoding speed over ratio, block compression made optional, and finer-grained indexes.
  - BtrBlocks (Kuschewski, Sauerwein, Alhomssi, Leis, SIGMOD 2023): with cheap 100 Gbit networking, the bottleneck moves from the network to decompression. Snappy and zstd make scans CPU-bound. BtrBlocks picks a cascade of lightweight encodings per block (RLE, then bit-packing, for example) by trying them on a 1% sample. On the five largest Public BI Benchmark datasets, scans from S3 are 2.2x faster and 1.8x cheaper than Parquet.
  - The format is moving: Parquet added `BYTE_STREAM_SPLIT` in 2.8.0 and extended it to integers in 2.11.0. ALP (from the CWI floating-point work) is now a preview encoding. FSST for strings and FastLanes-style PFOR for integers are under discussion (Le Dem, 2025).
  - Keep this to one paragraph. It sets up section 7.

### The footer, and skipping what you don't read

- Projection: the footer gives each column chunk's offset and size, so a reader fetches only the columns it needs.
- Predicate pushdown: min, max, and null count per column chunk act as a zone map. A query for `date = '2026-11-28'` skips every row group whose range excludes it.
- Finer skipping: the page index (ColumnIndex and OffsetIndex, format 2.4.0) gives stats and offsets per page. Bloom filters per chunk came in 2.7.0 (2019). Both are optional, and PyArrow doesn't write the page index by default.
- Skipping works only if the data is sorted or clustered on the column. Abadi et al. show the same effect for compression: their sorted date column had an average run of almost 25,000 values. That's why writers sort, and why table formats offer Z-ordering. TODO: one sentence on Z-order and Hilbert curves, or leave it out.

### Nested data: repetition and definition levels

- Dremel's trick: store nested and repeated fields as flat columns, with two small integers per value. The definition level says how many optional or repeated fields on the path are present. The repetition level says at which repeated field on the path the value starts a new entry (0 means a new record).
- Worked example. Small on purpose: Dremel's Figure 2 (Document, Links, Name.Language) is the full version.

  ```
  message Post {
    required int64 id;
    optional group author { optional string name; }
    repeated string tags;
  }
  ```

  Three records:

  ```
  { id: 1, author: { name: "ann" }, tags: ["db", "io"] }
  { id: 2, author: { },             tags: [] }
  { id: 3,                          tags: ["io"] }
  ```

  Column `author.name` (max definition 2, max repetition 0):

  | value | r | d | why |
  | --- | --- | --- | --- |
  | ann | 0 | 2 | author and name both present |
  | null | 0 | 1 | author present, name missing |
  | null | 0 | 0 | author missing |

  Column `tags` (max definition 1, max repetition 1):

  | value | r | d | why |
  | --- | --- | --- | --- |
  | db | 0 | 1 | first tag of record 1 |
  | io | 1 | 1 | the list repeats |
  | null | 0 | 0 | record 2 has no tags |
  | io | 0 | 1 | first tag of record 3 |

- A null isn't stored as a value. Its definition level says where the path stopped. A required column with no repeated parent needs no levels at all (`id` here).
- Arrow solves the same problem differently: an offsets array per list (`[0, 2, 2, 3]` for `tags`) and a validity bitmap per nullable field. Levels suit a stream of encoded values; offsets suit random access in memory.
- Sources: Le Dem, "Dremel made simple with Parquet" (Twitter, September 2013), and Kearney, "Understanding Record Shredding" (2016), which DDIA 2e cites. TODO: check the example against one of them.

### Write once

- A Parquet file can't be changed in place. Updates and deletes rewrite files, or add delete files beside them.
- Iceberg, Delta Lake, and Hudi add a table on top: a log or tree of manifests that lists which files make up each snapshot. Copy-on-write vs merge-on-read is the same choice as versions in place vs versions elsewhere. Data Blocks and PDX make the same choice inside one engine. One paragraph, then link Versions and conflicts.

## 6. One idea, sized to what a read costs

The table that ties the post to Part 3:

| Layout | Group of rows | Column piece | What sets the size |
| --- | --- | --- | --- |
| PAX | one disk page, 8–16 KiB | minipage | the page read; cache lines inside it |
| Data Blocks (HyPer) | up to 2^16 records | column with its own compression and min/max | compression and skipping of cold data in RAM |
| DuckDB | row group of 122,880 rows | column segment | parallelism and zone maps |
| ClickHouse MergeTree | part; granule of 8,192 rows | one file per column, one mark per granule | the sparse index: one entry per granule |
| Parquet, ORC | 128 MB–1 GB | column chunk, MBs | one object-store GET or HDFS read per chunk |
| Arrow record batch | thousands to a million rows | array | no read; it's an in-memory format |

- The top and bottom rows on disk follow the thesis cleanly: the unit grows with the cost of a read, from a disk page to a GET.
- The in-memory rows show the other side. With no read to amortize, other costs set the size: how much a min/max can skip, how work splits across threads, what fits in cache.
- Same lesson as a B-tree node sized from a cache line to a disk page.

## 7. What the newer formats resize

Each newer format targets one workload where Parquet's sizes are wrong. Keep it to these three bullets. Each one changes the unit, which is the post's thesis.

- **Wide tables: Nimble** (Meta). A table with 10,000 columns in a 128 MB row group gives column chunks of about 13 KB, too small to be worth a request. The footer lists every chunk of every row group in Thrift, which must be parsed whole. Nimble targets "tables with thousands of columns (or streams)," common in ML feature tables, with FlatBuffers metadata a reader can index into, and cascading encodings. Its README warns of no stability guarantees yet.
- **Random access: Lance** (LanceDB). Parquet's smallest unit a reader can decode is a page of up to 1 MB or 20,000 rows, so reading one row decodes one page per column. Le Dem names the cause as data dependencies. Delta encoding needs a running sum from the start of the page, and zstd must decompress everything before the value. His fix for Parquet is "removing all data dependencies," which also helps SIMD and GPU decoding. Lance drops row groups ("a Lance file can be thought of as always having a single row group"), which is where Parquet on object storage already ends up, and aims for one read per value for fixed-width columns and two for variable-width ones. The unit is sized to an NVMe random read, not an S3 GET. Its paper also finds that Parquet, "when configured correctly," gets over 60x better random access than its defaults. TODO: check the mini-block size (4–8 KiB?) in section 4 of the paper.
- **Decoding speed: Vortex** (Spiral, now an LF AI & Data project). BtrBlocks' argument turned into a format: cascading, pluggable encodings (FastLanes, FSST, ALP) and compute on compressed data. Row groups become a choice of layout, not part of the format. Its footer is FlatBuffers, built so a reader needs at most two round trips.
- Vendor caveat: the speedups each project claims come from its own authors. Cite the papers, not the READMEs, for numbers.
- The shape survives. Le Dem's point: the newcomers still follow PAX, with row groups (or one per file), pages, and the same skip metadata. What they change is the sizes, the encodings, and the footer. That supports the thesis better than anything else in the post. He is biased, and says so.
- And Parquet absorbs them. A FlatBuffers footer, which Nimble and Vortex already have, is proposed as a backward-compatible addition to Parquet. ALP is in, and FSST is proposed. His argument for doing it inside Parquet: "Creating six new formats is not going to help with interoperability." This could be the post's closing note: the layout question is settled, and only the sizes keep moving.
- Leave out F3 and AnyBlox, which ship their decoders inside the file as WebAssembly. They are about portability, not placement. TODO: confirm that, if they get even a footnote.
- PDX (Kuffo, Krippner, Boncz, SIGMOD 2025) goes in a footnote. It applies PAX to vectors: "similar to PAX, stores multiple vectors in one block, using a vertical layout for the dimensions." Distance kernels then run dimension by dimension over many vectors at once.

## 8. Two layouts for two workloads

- HTAP: keep a row copy for transactions and a column copy for scans. Fractured mirrors (Ramamurthy, DeWitt, Su, VLDB 2002), SQL Server columnstore indexes, TiDB's TiFlash, SingleStore. Data Blocks does it inside one table: hot rows uncompressed, cold rows frozen into blocks.
- This is Part 2's pairing argument: two structures over the same data, each answering one kind of question fast.
- Keeping the column copy current is a derived-data problem; link {% include xref.html url="/programming/derived-data.html" text="Derived data" %}.

## Open questions

- Title. "Rows, columns, and the middle" keeps PAX as the hinge, which is the post's point. Leaning toward keeping it.
- Section 7 is new. Does it earn its place, or does it become a footnote on section 6?
- DDIA 2e, chapter 4 ("Storage and Retrieval"), covers column storage, compression, and compiled vs vectorized execution, and cites Dremel, Zeng et al., Lance, Nimble, and Arrow. Say in one line what this post adds: the PAX lens and the sizing argument. TODO: read the chapter itself; only its summary and references are public.

## References

- Copeland, Khoshafian, "A Decomposition Storage Model," SIGMOD 1985
- Ailamaki, DeWitt, Hill, Skounakis, "Weaving Relations for Cache Performance," VLDB 2001
- Ramamurthy, DeWitt, Su, "A Case for Fractured Mirrors," VLDB 2002
- Stonebraker et al., "C-Store: A Column-oriented DBMS," VLDB 2005
- Abadi, Madden, Hachem, "Column-Stores vs. Row-Stores: How Different Are They Really?," SIGMOD 2008
- Melnik et al., "Dremel: Interactive Analysis of Web-Scale Datasets," VLDB 2010
- Abadi, Boncz, Harizopoulos, Idreos, Madden, "The Design and Implementation of Modern Column-Oriented Database Systems," Foundations and Trends in Databases, 2013
- Lang, Mühlbauer, Funke, Boncz, Neumann, Kemper, "Data Blocks: Hybrid OLTP and OLAP on Compressed Storage using both Vectorization and Compilation," SIGMOD 2016
- Kersten, Leis, Kemper, Neumann, Pavlo, Boncz, "Everything You Always Wanted to Know About Compiled and Vectorized Queries But Were Afraid to Ask," PVLDB 11(13), 2018
- Zeng, Hui, Shen, Pavlo, McKinney, Zhang, "An Empirical Evaluation of Columnar Storage Formats," PVLDB 17(2), 2023
- Kuschewski, Sauerwein, Alhomssi, Leis, "BtrBlocks: Efficient Columnar Compression for Data Lakes," SIGMOD 2023
- Kuffo, Krippner, Boncz, "PDX: A Data Layout for Vector Similarity Search," SIGMOD 2025
- Pace et al., "Lance: Efficient Random Access in Columnar Storage through Adaptive Structural Encodings," [arXiv:2504.15247](https://arxiv.org/abs/2504.15247), 2025. TODO: confirm the author list.
- Kleppmann, Riccomini, *Designing Data-Intensive Applications*, 2nd ed., O'Reilly, 2026, chapter 4
- [Apache Parquet format specification](https://github.com/apache/parquet-format), and the [format versions table](https://parquet.apache.org/docs/file-format/versions/)
- [ORC v1 specification](https://orc.apache.org/specification/ORCv1/)
- [Nimble](https://github.com/facebookincubator/nimble), [Vortex](https://github.com/vortex-data/vortex)
- Le Dem, "Dremel made simple with Parquet," Twitter Engineering, September 2013
- Le Dem, "[Column Storage for the AI Era](https://sympathetic.ink/2025/12/11/Column-Storage-for-the-AI-era.html)," December 2025: Parquet's history, its gripes, and the plan to absorb the new encodings, from its PMC chair
- Kearney, "Understanding Record Shredding: storing nested data in columns," 2016
- Brown, "[Columnar storage formats](https://clickhouse.com/resources/engineering/columnar-storage-formats)," ClickHouse, 2026: a vendor overview of Parquet, ORC, and Arrow
