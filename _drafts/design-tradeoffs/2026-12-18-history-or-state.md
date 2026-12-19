---
title:  "History or state"
series: design-tradeoffs
category: programming
---

<!-- OUTLINE. Headings and notes only; prose to come. -->

You can answer a question by keeping the full history of everything that happened and reading it again each time. Or you can fold that history into a compact state—a snapshot, a sufficient statistic, a finite-state machine, or the weights of a neural network—and throw the history away. Keeping history preserves every detail and makes new facts cheap to append, but reading grows with the past. Folding into state makes reads fast and bounded, but loses everything the fold did not anticipate.

Across databases, probability, and machine learning, this is the same opposition under different names—and in machine learning it gains a twist. In a database, folding history into state is purely an optimization for speed and memory. In machine learning, discarding irrelevant detail is how the model generalizes to inputs it has never seen.

- [The opposition](#the-opposition)
- [Instances across fields](#instances-across-fields)
- [When the Markov property breaks: partial observability](#when-the-markov-property-breaks-partial-observability)
- [The triangle: RUM, compression, and generalization](#the-triangle-rum-compression-and-generalization)
- [Splitting the triangle: why real systems keep both](#splitting-the-triangle-why-real-systems-keep-both)
- [Reading list](#reading-list)

## The opposition

Nathan Marz writes every data system as one equation: `query = f(all data)`—a function over the complete, append-only history $H$ (see {% include xref.html url="/programming/who-fails.html" text="Who fails" %} and {% include xref.html url="/programming/derived-data.html" text="Derived data" %}).

- **Keep the history ($H$):** lossless, trivially fresh (just append), and lets you answer new queries you had not thought of when the events arrived—or fix a bug in the fold and recompute. The price is read cost and storage that grow without bound.
- **Fold into state ($S = \text{compress}(H)$):** bounded memory and constant-time reads. The price is **irreversibility** (once a log is folded into a running sum, you can never ask for the median) and **update cost** whenever the schema, query, or label set changes.
- **The ML twist:** a database only answers queries about events that actually happened in $H$, so folding $H \to S$ is purely a speed and storage optimization. Machine learning must answer queries about *unseen* inputs. Compressing $H$ into parametric weights $\theta$ forces the model to drop noise and keep structure—lossy compression *is* generalization.

## Instances across fields

| Field | Keep the history | Fold into state | What folding loses |
| --- | --- | --- | --- |
| **Backends & databases** | Append-only event log, `query = f(H)` | Materialized view, snapshot, state machine | Retroactive queries, recovery from a buggy fold |
| **Storage engines** | Write-ahead log, append-only segments | B-tree pages, compacted LSM levels | Write simplicity (pays compaction/update cost) |
| **Probability & control** | Full past trajectory $s_0, \dots, s_t$ | **Markov state** $s_t$ ($P(s_{t+1} \mid s_t) = P(s_{t+1} \mid H)$) | Non-Markovian memory of how you got here |
| **Statistics** | Raw sample $x_1, \dots, x_n$ | **Sufficient statistic** $S(x)$ (e.g., sum and count) | Any statistic not determined by $S(x)$ |
| **Machine learning (training)** | Non-parametric store (KNN, RAG corpus) | Parametric weights $\theta = \text{train}(H)$ | Memorizing open sets, instant updates without retraining |
| **Sequence models (context)** | Transformer KV cache (attends to every past token) | RNN / SSM hidden state $h_t$ (fixed-size vector) | Exact recall of arbitrary earlier tokens |

- Notice how the **Markov property** and **sufficient statistics** (Fisher–Neyman) are the exact formal statements of *lossless folding*: a state $S$ that throws away nothing needed for a *specific* future prediction or parameter estimate. The catch is always "for a specific question"—change the question, and the folded state is no longer sufficient.

## When the Markov property breaks: partial observability

Folding history into state is easy when the world hands you a Markov state for free. In practice, it rarely does.

- When the state is **fully observable** (a Markov Chain or MDP), the current observation $s_t$ already screens off the past; keeping history adds nothing.
- When the state is **partially observable** (an HMM or POMDP—a user's hidden taste in a recommender, a patient's true condition behind noisy lab tests, an agent's view of a codebase through tool calls), a single observation $o_t$ is *not* Markovian.
- Partial observability pushes you right back onto the history-vs-state tradeoff:
  - **Keep the observation history:** attend over the raw sequence of clicks, messages, or observations (Transformer KV cache, session log).
  - **Fold into a belief state:** compress the history into a learned or inferred summary $b_t = P(s_t \mid o_{1:t}, a_{1:t-1})$ (Kalman filter, HMM forward filter, RNN hidden state, sequence-encoded user embedding).
- Link to {% include xref.html url="/programming/ml-map.html#from-backends-to-ml-rules-control-and-observability" text="A map of machine learning" %} for the full rules × read (observability) × write (acting) cube.

## The triangle: RUM, compression, and generalization

In data structures, the **RUM Conjecture** (Athanassoulis et al., EDBT 2016) states that an access method can optimize at most two of **Read overhead**, **Update overhead**, and **Memory overhead**—improving two worsens the third.

When folding history into state extends from exact data systems to ML, the same three-corner tension reappears, with information theory naming the compression axis:

- **Minimum Description Length (MDL, Rissanen 1978)** and Solomonoff induction formalize that *compression is generalization*: the model that compresses the data plus its own parameters into the shortest description generalizes best.
- **The Information Bottleneck (Tishby et al., 1999)** states the compression–fidelity tradeoff directly: $\min I(X; Z) - \beta I(Z; Y)$—discard as many bits of the input $X$ as possible (invariance, generalization) while preserving mutual information with the target $Y$.

![The history-or-state triangle extending the RUM Conjecture: three corners — Compression & Generalization (fast reads, small state), Fidelity & Memorization (exact recall, query flexibility), and Freshness (low update cost) — with event logs, B-trees, parametric weights, RNNs, and hybrid systems placed by which corners they trade off](/assets/history-or-state/rum-and-compression.svg)

*Three corners you cannot optimize at once: compact, generalizing state; exact, flexible memory; and cheap, instant updates. Real architectures pick an edge or split the work across two stores.*

- **Top corner — Compression & Generalization (fast reads, small state):** parametric weights $\theta$, finite state machines, sufficient statistics, RNN/SSM hidden states. Fast constant-time reads and strong generalization, but lossy and rigid when the query or label set shifts.
- **Bottom-left corner — Fidelity, Memorization & Query Flexibility:** event logs, raw KNN, Transformer KV cache, RAG stores. Exact recall of rare long-tail items and arbitrary retroactive queries, at the cost of memory and read work (and no inductive generalization on raw features).
- **Bottom-right corner — Freshness / Low Update Cost:** append-only logs, LSM memtables, insert-on-write vector indexes. Absorb writes in $O(1)$ without rebuilding the state or retraining the model.

## Splitting the triangle: why real systems keep both

Because no single representation wins all three corners, production systems almost always split state across two (or three) tiers—each sitting on a different corner of the triangle:

- **Lambda architecture & event sourcing:** an immutable append-only log (fresh + faithful) paired with materialized views (fast reads; recomputable when code changes).
- **LSM trees:** a fresh in-memory buffer + WAL for writes, compacted into sorted runs for reads (and Bloom filters via {% include xref.html url="/programming/filter-and-refine.html" text="Filter and refine" %}).
- **Semi-parametric ML (Encoder + ANN index, RAG):** parametric weights $\theta$ handle compression and generalization, while a non-parametric vector index handles open-set memorization and instant insert-on-write freshness. See {% include xref.html url="/programming/ml-map.html#axis-3-parametric-vs-non-parametric-where-the-knowledge-lives" text="A map of machine learning" %} and {% include xref.html url="/programming/rec-sys.html" text="Recommender systems: from matrices to generative models" %}.
- **Hybrid sequence models:** a sliding-window KV cache (exact recent history) paired with a recurrent or SSM hidden state (compressed long-range summary).
- **Who chooses the split:** even when ML learns *what* goes inside the state, a human still chooses the **state factoring**—which facts live in slow-moving weights, which live in a mutable index, and which stay raw in request-time context.

## Reading list

Data systems and the RUM Conjecture:

- N. Marz & J. Warren, *Big Data: Principles and best practices of scalable real-time data systems* (2015), and N. Marz, [Human Fault-tolerance (Strata 2013)](https://www.youtube.com/watch?v=Ipjrhue5bXs)
- M. Athanassoulis, M. S. Kester, L. M. Maas, R. Stoica, S. Idreos, A. Ailamaki & M. Callaghan, [Designing Access Methods: The RUM Conjecture (EDBT 2016)](https://doi.org/10.5441/002/edbt.2016.42)
- B. Lampson, [*Hints and Principles for Computer System Design*](https://arxiv.org/abs/2011.02455) (2020)

Sufficient statistics, partial observability, and compression as generalization:

- R. A. Fisher, *On the Mathematical Foundations of Theoretical Statistics* (Phil. Trans. R. Soc. A, 1922)
- J. Rissanen, [Modeling by shortest data description (Automatica, 1978)](https://doi.org/10.1016/0005-1098(78)90005-5)
- N. Tishby, F. C. Pereira & W. Bialek, [The information bottleneck method (Allerton '99)](https://arxiv.org/abs/physics/0004057)
- L. P. Kaelbling, M. L. Littman & A. R. Cassandra, [Planning and acting in partially observable stochastic domains (Artificial Intelligence, 1998)](https://doi.org/10.1016/S0004-3702(98)00023-X)
