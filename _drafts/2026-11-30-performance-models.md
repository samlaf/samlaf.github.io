---
title:  "Five models of performance"
category: programming
date: 2026-11-30
---

<!-- OUTLINE. Headings and notes only; prose to come. Working title. Notes come from the hackmd draft "Queueing Theory". -->

> A companion to the {% include xref.html url="/programming/agreement-series-intro.html" text="series on agreement" %}. Agreement asks which promises force machines to coordinate. This post asks what coordination costs, as load rises and as you add machines.

- [1. Bottleneck analysis](#1-bottleneck-analysis)
  - [The roofline: bottleneck analysis as a picture](#the-roofline-bottleneck-analysis-as-a-picture)
- [2. Little's Law](#2-littles-law)
- [3. The M/M/1 queue](#3-the-mm1-queue)
  - [Networks of queues: concurrency control as a worked example](#networks-of-queues-concurrency-control-as-a-worked-example)
- [4. Amdahl's Law](#4-amdahls-law)
- [5. The Universal Scalability Law](#5-the-universal-scalability-law)
- [Where the models show up](#where-the-models-show-up)

**Thesis:** a few back-of-the-envelope models explain most of the curves you see in benchmarks. Two curves matter. Latency against load bends up into a hockey stick, and queueing explains it. Throughput against node count flattens, then falls, and the USL explains it. The USL's two terms line up with Agreement's coordination ladder: contention is waiting on one shared thing, and coherence is every node talking to every other.

**Spine:** [Hill][hill] (2019) argues that systems researchers should reach past Amdahl's Law for three other simple models: bottleneck analysis, Little's Law, and the M/M/1 queue. This post takes his four and adds Gunther's USL as the fifth.

**Scope:** this post owns the models, not their uses. Each use lives in the post that owns its subject and links here (see [the last section](#where-the-models-show-up)).

**Opening:** the hockey stick, as the question the first models answer. Plot throughput on x and latency on y ([Kokoris-Kogias][kokoris-throughput], Paradigm, 2022). Latency stays flat, then shoots up near a ceiling. It is not a model. It takes two to explain it: bottleneck analysis says where the wall is ([section 1](#1-bottleneck-analysis)), and queueing says why latency rises before you reach it ([section 3](#3-the-mm1-queue)).

<!-- TODO: hackmd images (need a HackMD API token to download into assets/performance-models/):
  hockey stick from the Paradigm post: https://hackmd.io/_uploads/B1jqCoGRge.png
-->

## 1. Bottleneck analysis

- Throughput can never exceed what the busiest resource can serve: X ≤ 1 / D<sub>max</sub>, where D<sub>max</sub> is the largest service demand per request on any one resource.
- So the ceiling in the hockey stick is the bottleneck's capacity. Find the resource with the biggest demand before modeling anything else.
- Alone, it predicts a sharp corner: latency equals the bare service time all the way up to the ceiling, then is unbounded. Real curves bend well before the ceiling. [Section 3](#3-the-mm1-queue) explains why.
- Distributed example: a Raft leader's outgoing link. Every write leaves the leader N − 1 times, so the leader's bandwidth caps throughput (see {% include xref.html url="/programming/agreeing-while-machines-fail.html#four-cells" text="Agreeing while machines fail" %}, footnote on topology).

### The roofline: bottleneck analysis as a picture

- [Williams, Waterman, and Patterson][roofline] (CACM 2009): attainable FLOP/s = min(peak FLOP/s, operational intensity × peak memory bandwidth). Operational intensity is FLOPs per byte moved from DRAM.
- It is bottleneck analysis with two resources, drawn on log-log axes. The slanted roof is memory, the flat roof is compute, and the *ridge point* where they meet says how much work per byte a kernel needs before compute becomes the bottleneck.
- [Gables][gables] (Hill and Reddi, HPCA 2019) gives each IP block on a mobile SoC its own roofline, with all blocks sharing one memory bandwidth, and bounds a whole usecase across them.
- Idea to check: the same picture fits a replica. Swap FLOPs for transactions and DRAM bandwidth for NIC bandwidth, and "bytes sent per transaction" plays the role of operational intensity. Erasure coding and DAG dissemination move a protocol along that axis. Compare with how Pipes sets up its bandwidth bound before writing this.

## 2. Little's Law

- L = λW: the average number of requests in the system equals the arrival rate times the average time each spends inside.
- Holds for any stable system, whatever the arrival or service distributions.
- Use: given throughput and latency, it tells you how much concurrency you need (in-flight requests, threads, connections). Or how deep a queue gets.
- [Math StackExchange answer][mse-usl] tying Little's Law, queueing, and the USL together.

## 3. The M/M/1 queue

- One server, Poisson arrivals at rate λ, exponential service at rate μ. Response time: R = 1 / (μ − λ). With utilization ρ = λ/μ and service time S = 1/μ, that is R = S / (1 − ρ).
- As λ approaches μ, latency goes to infinity. That's the hockey stick: at 50% load, R = 2S; at 90%, 10S; at 99%, 100S.
- Lesson: run below saturation on purpose. The last few percent of capacity cost the most latency.
- Why the curve bends before the ceiling: variability. Kingman's formula (1961) for one server with any distributions, under heavy load: waiting time ≈ ρ/(1 − ρ) × (c<sub>a</sub>² + c<sub>s</sub>²)/2 × S, where c<sub>a</sub> and c<sub>s</sub> are the coefficients of variation of arrival gaps and service times. The first factor is the wall; the second is how early you feel it. Perfectly regular arrivals and service (c = 0) give no wait at all below the ceiling: bottleneck analysis's sharp corner. M/M/1 is the case c<sub>a</sub> = c<sub>s</sub> = 1.
- So there are two levers on latency: lower utilization, or lower variability (smoother arrivals, more uniform request sizes).

<!-- TODO: hackmd image of the M/M/1 curve: https://hackmd.io/_uploads/HyaIJhMRxe.png -->

### Networks of queues: concurrency control as a worked example

- Real systems are many queues wired together. [Agrawal, Carey, and Livny][agrawal] (TODS 1987) model a database as a *closed* queueing network: a fixed set of terminals, each thinking, then sending a transaction. A transaction passes through a ready queue, a concurrency-control server, object (CPU and disk) queues, and either commits, blocks, or restarts after a delay. (Their Fig. 1 is a good figure to redraw.)
- Result: as the multiprogramming level rises, throughput first rises, then falls. Blocking thrashes on lock waits and deadlocks; restarts thrash on wasted work. Their advice is to cap the multiprogramming level, not to add more transactions.
- The lesson for this post: earlier studies disagreed because they assumed *infinite resources*. With unlimited CPUs and disks, a restart costs nothing, so optimistic schemes win. With limited resources, a restart redoes work on the bottleneck, so locking wins. The model's assumptions decided the answer.
- Closed vs open: a closed system has a fixed population, so a slow server slows the arrivals too. An open system's arrivals don't wait for anyone. [Schroeder, Wierman, and Harchol-Balter][open-closed] (NSDI 2006) show that the two behave very differently under load. This matters for benchmarks. [Kokoris-Kogias][kokoris-throughput] asks for open-loop load (Poisson arrivals) with a warm-up, and for comparing systems at a fixed latency target, not at peak throughput. Past saturation, the latency you measure grows with the queue, so it partly reflects how long the experiment ran.
- The rise-then-fall curve has the same shape as the USL's ([section 5](#5-the-universal-scalability-law)). Possible link: restarts and lock waits as a κ-like term that grows with the number of concurrent transactions.

## 4. Amdahl's Law

- If a fraction σ of the work is serial, N processors give a speedup of at most N / (1 + σ(N − 1)), which tends to 1/σ.
- The curve rises and flattens. It never falls.
- [Hill and Marty][hill-marty] (IEEE Computer 2008) apply Amdahl's Law to chip design. A chip has a fixed budget of resources, to spend on many small cores, one big core, or cores that can combine. The serial fraction decides which design wins, so sequential speed still matters in the multicore era.
- [Gunther][gunther-amdahl] (2002) gives Amdahl's Law a queueing reading: processors waiting in a queue for one shared bus. That reading leads straight to the USL.

<!-- TODO: hackmd image, from the talk at https://youtu.be/cuieNj3NrZ8?t=1494 : https://hackmd.io/_uploads/ByQHuozRxx.png -->

## 5. The Universal Scalability Law

- [Gunther's USL][usl]: X(N) = λN / (1 + σ(N − 1) + κN(N − 1)).
- Two terms, two causes:
  1. **Contention (σ):** waiting for a shared resource, such as RAM, PCIe, I/O, a lock, or a critical section. This is Amdahl's term. It flattens the curve.
  2. **Coherence (κ):** keeping copies in agreement. Each pair of nodes pays, so the cost grows with N². On a multicore this is cache lines bouncing between cores (MESI). In a cluster it is synchronization or coordination messages. It bends the curve back down.
- With κ > 0, throughput peaks at N* = √((1 − σ) / κ) and falls after that. Adding nodes past N* makes the system slower.
- Contention comes from many places ([talk][contention-talk]): too little parallelism (Amdahl), scheduling overhead (too many goroutines), not enough memory bandwidth, and lock contention.
- Locks and shared cache lines land in different terms. A lock is one shared thing everyone queues for: σ. A shared cache line is a copy that every core must keep in agreement: κ. This is worth its own short paragraph.
- Bridge to Agreement: the coordination ladder (none < overlap < agreement) says *which* promises need coordination. κ says what that coordination costs as N grows. {% include xref.html url="/programming/multiprocessors-are-distributed-systems.html" text="What makes a system distributed" %} already links the USL for coherence costs.

<!-- TODO: hackmd images, from the talk at https://youtu.be/cuieNj3NrZ8 :
  USL curve (t=781): https://hackmd.io/_uploads/rJDyenMAee.png
  throughput scaling in practice (t=2283): https://hackmd.io/_uploads/ryFEe3f0xl.png and https://hackmd.io/_uploads/B1pjmnf0ex.png
-->

## Where the models show up

One line each, linking to the post that owns the subject:

- **Concurrency control.** The model is [worked through above](#networks-of-queues-concurrency-control-as-a-worked-example). Its conclusion, locking vs restarts, lives in {% include xref.html url="/programming/versions-and-conflicts.html#how-does-the-engine-check" text="Versions and conflicts" %}.
- **Consensus throughput.** The Pipes model ([Lewis-Pye, Nayak, and Shrestha][pipes], IEEE S&P 2026) is bottleneck analysis for SMR: it takes each processor's bandwidth and the transaction arrival rate as inputs, and derives each protocol's throughput bottleneck and latency. A single leader is the bottleneck that motivates {% include xref.html url="/blockchain/many-proposers.html" text="Many proposers" %}.
- **Replication topology.** Star, chain, and tree change who sends how much, so they move the bottleneck without changing the quorum ({% include xref.html url="/programming/agreeing-while-machines-fail.html#four-cells" text="Agreeing while machines fail" %}, footnote on topology).

## References <!-- omit in toc -->

1. [Three Other Models of Computer System Performance][hill] — Hill, 2019; bottleneck analysis, Little's Law, and M/M/1, beside Amdahl's Law
2. [A New Interpretation of Amdahl's Law and Geometric Scalability][gunther-amdahl] — Gunther, 2002; Amdahl's Law as queueing for a shared bus
3. [How to Quantify Scalability][usl] — Gunther, Performance Dynamics; the Universal Scalability Law
4. [Understanding Blockchain Latency and Throughput][kokoris-throughput] — Kokoris-Kogias, Paradigm, 2022; the hockey stick, and benchmarking at a latency target
5. [Concurrency Control Performance Modeling: Alternatives and Implications][agrawal] — Agrawal, Carey, Livny, TODS 1987; blocking vs restarts under limited and unlimited resources
6. [The Pipes Model for Latency and Throughput Analysis][pipes] — Lewis-Pye, Nayak, Shrestha, IEEE S&P 2026; bandwidth bottlenecks in SMR protocols
7. [Little's law, queueing theory and the Universal Scalability Law][mse-usl] — Math StackExchange
8. [Roofline: An Insightful Visual Performance Model for Multicore Architectures][roofline] — Williams, Waterman, Patterson, CACM 2009
9. [Gables: A Roofline Model for Mobile SoCs][gables] — Hill, Reddi, HPCA 2019; one roofline per IP block, sharing memory bandwidth
10. [Amdahl's Law in the Multicore Era][hill-marty] — Hill, Marty, IEEE Computer 2008; symmetric, asymmetric, and dynamic chips under a fixed budget
11. [Open Versus Closed: A Cautionary Tale][open-closed] — Schroeder, Wierman, Harchol-Balter, NSDI 2006

<!-- TODO: name the talk behind https://youtu.be/cuieNj3NrZ8 and https://youtu.be/xwE568oVQ1Y before citing them. -->

[hill]: https://arxiv.org/abs/1901.02926 "Three Other Models of Computer System Performance"
[gunther-amdahl]: https://arxiv.org/abs/cs/0210017 "A New Interpretation of Amdahl's Law and Geometric Scalability"
[usl]: http://www.perfdynamics.com/Manifesto/USLscalability.html "How to Quantify Scalability"
[kokoris-throughput]: https://www.paradigm.xyz/2022/07/consensus-throughput "Understanding Blockchain Latency and Throughput"
[agrawal]: https://sfu-db.github.io/dbsystems/Papers/p609-agrawal.pdf "Concurrency Control Performance Modeling: Alternatives and Implications"
[pipes]: https://eprint.iacr.org/2025/1116 "The Pipes Model for Latency and Throughput Analysis"
[mse-usl]: https://math.stackexchange.com/questions/1979655/littles-law-queueing-theory-and-the-universal-scalability-law "Little's law, queueing theory and the Universal Scalability Law"
[roofline]: https://escholarship.org/content/qt78h8v7mr/qt78h8v7mr.pdf "Roofline: An Insightful Visual Performance Model for Multicore Architectures"
[gables]: https://research.cs.wisc.edu/multifacet/papers/hpca19_gables.pdf "Gables: A Roofline Model for Mobile SoCs"
[hill-marty]: https://research.cs.wisc.edu/multifacet/papers/ieeecomputer08_amdahl_multicore.pdf "Amdahl's Law in the Multicore Era"
[open-closed]: https://www.usenix.org/conference/nsdi-06/open-versus-closed-cautionary-tale "Open Versus Closed: A Cautionary Tale"
[contention-talk]: https://youtu.be/xwE568oVQ1Y?t=3501 "Talk on sources of contention"
