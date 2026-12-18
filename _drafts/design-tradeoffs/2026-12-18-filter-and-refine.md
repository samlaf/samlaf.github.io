---
title:  "Filter and refine"
series: design-tradeoffs
category: programming
---

<!-- OUTLINE. Headings and notes only; prose to come. -->

You can answer a query exactly by checking every candidate. Or you can first run a cheap test that throws out most of them, then run the exact check on the few that survive. The cheap test may let false candidates through, since the exact check catches them. It must rarely, or never, throw out a true one, since nothing brings it back. Bloom filters, spatial databases, grep, vector search and recommender cascades all work this way.

The cheap test is cheap for one reason: it splits. Each side, the query and the candidate, can be reduced to a key on its own, and the candidate's key can be computed ahead and put in an index. The exact check needs both sides at once, so no index can help it. That is the tradeoff: a test that splits can be indexed but is approximate, and a test that can't split is exact but must run once per candidate.

- [The pattern](#the-pattern)
- [Why the filter must split](#why-the-filter-must-split)
- [Instances](#instances)
- [Where to draw the line](#where-to-draw-the-line)
- [Reading list](#reading-list)

## The pattern

- Filter: cheap, approximate, with one-sided error. It may pass false positives; it should not drop true ones.
- Refine: exact and costly, run only on the survivors.
- Correctness lives in the refine step; speed lives in the filter. Tune the filter for recall and the refine step for precision.
- Name: "filter and refine" comes from spatial databases. Orenstein (SIGMOD '86) proposed the idea for spatial queries, Brinkhoff, Kriegel et al. ('94) extended it to several steps, and Park et al. ('99) stated it as a general principle for spatial query optimization. Wikipedia files it as the "filter and refine principle" and names no coiner.

## Why the filter must split

An index precomputes something for each candidate. It can only help a test of the form "compare h(candidate) with a key from the query".

- The comparison decides the index: equality (hash table), order (B-tree), overlap (R-tree), distance (ANN index).
- SQL makes this visible. `WHERE col = x` can use an index on `col`; `WHERE f(col) = x` can't. A functional index fixes that by precomputing f(col) per row, which restores the split. System R called predicates an index can serve "sargable".
- Joins too. An equi-join hashes each side on its own, then matches buckets. A join on an arbitrary predicate has no per-side key, so it falls back to a nested loop. Band and similarity joins filter with a bound that does split, then check the real predicate.
- Learned similarity is the same story. A two-tower model scores with a dot product of two vectors computed apart, so one side goes in an ANN index. A cross-encoder reads both sides at once: more accurate, and no index can help it. See {% include xref.html url="/programming/energy-map.html#search-a-factored-energy" text="An energy map of deep learning" %}.

## Instances

| Field | Filter (splits, approximate) | Refine (exact, costly) | Filter's error |
| --- | --- | --- | --- |
| LSM trees | Bloom filter per file | Read the file | False positives only |
| Spatial databases | R-tree over bounding boxes | Exact geometry test | False positives only |
| String search | Rolling hash (Rabin–Karp), or a literal from the regex found with `memchr` (ripgrep) | Compare bytes, or run the full regex | False positives only |
| Hash joins, hash tables | Same bucket | Compare the keys | Collisions |
| Vector search | Compressed codes (PQ, RaBitQ) | Exact distance on full vectors | Both, bounded |
| Text search | Inverted index, BM25 | Learned reranker | Both |
| Recommenders | Two-tower ANN retrieval | Ranker with cross features | Both |
| Face detection | Early stages of a boosted cascade, a few Haar features each (Viola–Jones) | Later stages, many features each | Both, tuned for few false negatives |
| Game search | Policy network keeps the promising moves (AlphaZero) | Tree search evaluates them | Both |

- The last two rows don't fit the splitting argument: there the filter is cheap because it looks at little, not because it uses an index. Decide whether the post covers both kinds of cheap, or treats these as a side note.
- The first rows are exact overall: the filter never drops a true answer. The last rows are lossy: the filter's recall caps the whole system's.
- Content-addressed storage skips the refine step. Git trusts that equal hashes mean equal content and never compares the bytes.
- Lampson's hints are a cousin: a stored value that may be wrong and is cheap to check before use. Filter and refine turns that around: the cheap part may be wrong, and the costly check makes it right.

## Where to draw the line

- A loose filter lets too much through, and the refine step drowns. A tight filter costs more to build and store, and if it is lossy it drops true answers.
- More than two stages: a cascade (retrieve, pre-rank, rank, rerank). Each stage is a costlier test on fewer candidates.
- Skip the filter when there are few candidates: brute force over 10^4 items beats any index.
- Skip the refine step when the filter is good enough, or an approximate answer will do: git's hashes, ANN without a rerank.
- The knob at request time: widen the filter (more probes, a bigger candidate set) when quality matters, and narrow it under load.

## Reading list

- [Filter and refine, Wikipedia](https://en.wikipedia.org/wiki/Filter_and_refine)
- Spatial Query Processing in an Object-Oriented Database System, Orenstein (SIGMOD '86). TODO: add a link.
- [Early Separation of Filter and Refinement Steps in Spatial Query Optimization, Park et al. (DASFAA '99)](https://doi.org/10.1109/DASFAA.1999.765748)
- [Rapid Object Detection Using a Boosted Cascade of Simple Features, Viola & Jones (CVPR '01)](https://doi.org/10.1109/CVPR.2001.990517)
- [Space/Time Trade-offs in Hash Coding with Allowable Errors, Bloom (CACM, 1970)](https://doi.org/10.1145/362686.362692)
- [Access Path Selection in a Relational Database Management System, Selinger et al. (SIGMOD '79)](https://doi.org/10.1145/582095.582099)
- [Efficient Randomized Pattern-Matching Algorithms, Karp & Rabin (IBM J. Res. Dev., 1987)](https://doi.org/10.1147/rd.312.0249)
- [Multi-Step Processing of Spatial Joins, Brinkhoff, Kriegel, Schneider & Seeger (SIGMOD '94)](https://doi.org/10.1145/191839.191880)
- [ripgrep is faster than {grep, ag, git grep, ucg, pt, sift}, Gallant (2016)](https://blog.burntsushi.net/ripgrep/)
- [Hints for Computer System Design, Lampson (SOSP '83)](https://doi.org/10.1145/800217.806614)
- [RaBitQ: quantizing high-dimensional vectors with a theoretical error bound (SIGMOD '24)](https://arxiv.org/abs/2405.12497)
