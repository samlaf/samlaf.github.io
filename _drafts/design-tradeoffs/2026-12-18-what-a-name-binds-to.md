---
title:  "What a name binds to"
series: design-tradeoffs
category: programming
---

<!-- OUTLINE. Headings and notes only; prose to come. -->

A name has to point at something. It can point at a place, at a thing whose content changes, at one exact value, or at a meaning. Joe Armstrong asked for a web of each of the first three. Embeddings and semantic IDs have since built the fourth. Each step along that line lets a name survive more change, and each one costs something different: a resolver, a hash function you can never replace, or a lookup that is no longer exact.

**Scope:** {% include xref.html url="/programming/navigate-or-declare.html" text="Navigate or declare" %} asks how a caller *reaches* an object: who takes the steps, and how much of the structure the name spells out. This post asks what the name ends up bound to. {% include xref.html url="/programming/naming-and-binding.html" text="Naming and binding" %} has Saltzer's vocabulary for both.

- [Four webs](#four-webs)
- [Between a thing and a value](#between-a-thing-and-a-value)
- [A mutable name over an immutable one](#a-mutable-name-over-an-immutable-one)
- [What the hash covers](#what-the-hash-covers)
- [Names by meaning](#names-by-meaning)
- [The costs](#the-costs)
- [References](#references)

## Four webs

Joe Armstrong asked for three webs. Embeddings add a fourth:

| Web | The name binds to | Can the binding change? | Lookup |
| --- | --- | --- | --- |
| names (`http://host/path`) | a location | yes, and it can break | exact |
| UUIDs | one thing whose content changes over time | the content changes, the name doesn't | exact |
| hashes (`sha1://…`) | one exact value | never | exact |
| embeddings, semantic IDs | a meaning: anything close enough | when the model changes | nearest neighbours |

- Lampson's table has two of these oppositions. The first three webs are *immutable ↔ append-only ↔ mutable* ("Make it stay put"). The fourth crosses into *precise ↔ approximate*.
- A hash name is the far end of location independence. It says nothing about where, so any copy will do. The client checks the data itself, so it doesn't need to trust the server.
- Link to {% include xref.html url="/programming/unbeknownst-pervasiveness-of-immutability.html" text="The Unbeknownst Pervasiveness of Immutability" %} rather than repeat its examples.

## Between a thing and a value

- A key plus a timestamp sits between a UUID and a hash. `users/42` as of time *t* binds to one version of one thing. Like a hash, it never changes once that version exists. Like a UUID, it still says which thing the version belongs to.
- Databases that keep old versions name data this way: Datomic's `as-of`, Bigtable's timestamped cells, any read at a snapshot.
- Unlike a hash, the name works only while the database keeps that version, and the client can't check the data against it.
- This is Lampson's middle point, *append-only*: "the length of the sequence determines the version."

## A mutable name over an immutable one

- Package managers use three kinds of name in one file:

```
package.json     "left-pad": "^1.3.0"           a name: mutable, resolved at install time
lockfile         resolved: https://…/1.3.0.tgz  a location
                 integrity: sha512-…            a hash: checked against the content
```

- Subresource Integrity puts the lockfile's last two lines into one reference: a location and a hash.
- A mutable name over an immutable one, every time: Docker tag and digest, Git ref and commit, IPNS name and IPFS CID, magnet link and BitTorrent infohash.
- NDN binds a hierarchical name to content with the producer's signature. The name keeps structure for routing (see {% include xref.html url="/programming/navigate-or-declare.html#structure-pays-the-swing-back" text="Navigate or declare" %}), and the signature makes the binding checkable.

## What the hash covers

- Armstrong's third web treats every hash name alike. They differ in what goes into the hash. The more detail goes in, the more changes give the thing a new name.

![Three levels of content addressing: Unison hashes the syntax tree, Nix hashes the build recipe, DDIs and UKIs hash the bytes](/assets/what-a-name-binds-to/what-the-hash-covers.png)

<!-- TODO: redraw as four levels. Add "Embedding: identity is meaning; a paraphrase lands nearby" above Unison, and relabel Unison's identity "syntax tree" instead of "code semantics". -->

- Each arrow is a lowering step. Code becomes a build recipe, and the recipe runs and writes bytes to disk. Each step commits to more incidental detail, so the hash gets pickier.
- **Syntax tree.** Unison hashes the syntax tree, with local variable names stripped out. `factorial` is a label that points at a hash. Two functions with the same structure get the same hash. A dependency is a hash too, so two versions of a library can't conflict, and nothing is built twice.
- **Recipe.** Classic Nix names a store path by hashing the derivation: sources, dependencies, builder and environment. It trusts the same recipe to produce the same bytes. That holds only when builds are reproducible, which takes deliberate work. Content-addressed derivations hash the output instead, which moves Nix down a level.
- **Bytes.** Git hashes a blob's contents (plus a short header), a tree's entries, and a commit's tree and parents. IPFS and Plan 9's Venti work the same way. dm-verity names a disk image by the root of a Merkle tree over its blocks, and the kernel checks each block as it reads it. A UKI is a PE file, named by a hash of its bytes and signed for Secure Boot. Rebuild either with one different timestamp and you get a new name.
- Most systems sit at the bottom. "Content-addressed" with no qualifier means bytes. Recipe hashing is rarer, and syntax-tree hashing is rare, because the language must be designed for it: a canonical syntax tree, and names kept in a separate layer.[^unison-retrofit]
- The section's tradeoff in small: the higher the level, the more change a name survives, and the more machinery the system needs to compute it (a canonical form, a reproducible build).

[^unison-retrofit]: Retrofitting this onto Python or Rust is close to impossible. Their semantics depend on textual identity in ways that would have to be unwound first.

## Names by meaning

- One rung above Unison's syntax tree: name a thing by what it means, not by how it is written. An embedding model maps text, an image or an item to a vector, and the vector is the name. A paraphrase gets nearly the same name.
- The price is precision. A hash lookup returns one value or nothing. An embedding lookup returns the nearest neighbours, and "near enough" is a threshold someone picks. Lampson's *precise ↔ approximate*: "Get it right" against "Good enough".
- **Semantic IDs** turn the vector back into a short name a model can generate. TIGER (Rajput et al., 2023) quantizes an item's embedding with an RQ-VAE into a few tokens. DSI (Tay et al., 2022) builds document IDs by hierarchical clustering. Link to {% include xref.html url="/programming/rec-sys.html" text="Recommender systems: from matrices to generative models" %} for how recommenders use them.
- Semantic IDs are hierarchical: similar items share a prefix. That is the same move as IP prefixes and NDN names in {% include xref.html url="/programming/navigate-or-declare.html#structure-pays-the-swing-back" text="Navigate or declare" %}. Structure comes back into the name, because something has to find its way through the name space one token at a time, here a decoder rather than a router.
- Where else meaning-names show up: RAG retrieval, semantic caches for LLM calls (a cache hit is a close-enough prompt), near-duplicate detection (SimHash, MinHash), perceptual hashes for images.

## The costs

- **Content can't change in place.** Every system above adds a mutable name on top. Identity Part 6 says it: "Self-certification does not remove the binding problem. It moves it to the layer above." Link to {% include xref.html url="/programming/binding-without-a-ca.html#self-certifying-names" text="Binding without a CA" %}.
- **Deletion is hard.** A hash still names its value after the bytes are gone, and copies may live anywhere. See {% include xref.html url="/programming/unbeknownst-pervasiveness-of-immutability.html#is-anything-truly-immutable" text="Is anything truly immutable?" %}.
- **You're stuck with your hash function.** Git has supported SHA-256 repositories since 2020, but interoperation with SHA-1 repositories is still unfinished. <!-- TODO: recheck Git 3.0 status before publishing -->
- **Meaning-names are worse.** Every new embedding model renames every item, so the whole index must be rebuilt. Semantic IDs go stale the same way. The recsys post calls this "the new index maintenance".

## References

- J. Armstrong, [The web of names, hashes and UUIDs](https://joearms.github.io/published/2015-03-12-The_web_of_names.html), 2015.
- B. Lampson, [*Hints and Principles for Computer System Design*](https://arxiv.org/abs/2011.02455), 2020. §5, "Immutable ↔ append-only ↔ mutable" and "Precise ↔ approximate software".
- S. Quinlan, S. Dorward, *Venti: a new approach to archival storage*, FAST, 2002.
- Unison, [The big idea](https://www.unison-lang.org/docs/the-big-idea/).
- [Unison talk](https://www.youtube.com/watch?v=hbIMBWJTx5s). <!-- TODO: add speaker, title and year -->
- E. Dolstra, [The Purely Functional Software Deployment Model](https://edolstra.github.io/pubs/phd-thesis.pdf), PhD thesis, 2006.
- L. Poettering, [Fitting everything together](https://0pointer.net/blog/fitting-everything-together.html), 2022.
- S. Rajput et al., [Recommender Systems with Generative Retrieval](https://arxiv.org/abs/2305.05065) (TIGER), NeurIPS, 2023.
- Y. Tay et al., [Transformer Memory as a Differentiable Search Index](https://arxiv.org/abs/2202.06991) (DSI), NeurIPS, 2022.
