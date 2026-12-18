---
title:  "Push or pull"
series: design-tradeoffs
category: programming
---

<!-- OUTLINE. Headings and notes only; prose to come. -->

Data flows from a producer to a consumer, and one of them has to drive. In a pull design, the consumer runs the loop and asks for the next value. In a push design, the producer runs the loop and hands each value over. Iterators, query engines, parsers, interrupts, schedulers, gossip protocols and metrics systems all make this choice, and they keep making it again, often without noticing that another field already did.

The two are duals. Either one can express what the other does, so the choice is about cost, not power. The side that owns the loop keeps its state on its own stack. The other side must keep it by hand. And a rule of thumb runs through every field: push wins when events are sparse, pull wins when they are dense. The best designs do both. They push a small signal and pull the data.

**Scope:** {% include xref.html url="/programming/incremental-computation.html#push-and-pull" text="Incremental computation" %} applies the split to recomputing derived values. {% include xref.html url="/programming/code-that-waits.html#push-or-pull" text="Code that waits" %} applies it to futures. {% include xref.html url="/programming/reifying-control-flow.html" text="Reifying control flow" %} owns coroutines, which turn one style into the other. {% include xref.html url="/programming/derived-data.html" text="Derived data" %} applies it to materialized views.

- [Who owns the loop](#who-owns-the-loop)
- [The two are duals](#the-two-are-duals)
- [What each makes easy](#what-each-makes-easy)
  - [Combinators: zip and flatMap](#combinators-zip-and-flatmap)
  - [Who sets the pace](#who-sets-the-pace)
  - [Stopping early](#stopping-early)
  - [Who opens the connection](#who-opens-the-connection)
- [The same split elsewhere](#the-same-split-elsewhere)
  - [Iterators in languages](#iterators-in-languages)
  - [Query engines](#query-engines)
  - [Stream fusion](#stream-fusion)
  - [Parsers](#parsers)
  - [Logic and rules](#logic-and-rules)
  - [Interrupts and polling](#interrupts-and-polling)
  - [Schedulers](#schedulers)
  - [Graph processing](#graph-processing)
  - [Distributed systems and operations](#distributed-systems-and-operations)
- [Sparse events push, dense events pull](#sparse-events-push-dense-events-pull)
- [The third end: guess](#the-third-end-guess)
- [Hybrids: push the signal, pull the data](#hybrids-push-the-signal-pull-the-data)
- [Open questions](#open-questions)
- [References](#references)

## Who owns the loop

- Two signatures. Pull: `next() -> Option<T>`. Push: `for_each(f: fn(T))`. Kirov's test from {% include xref.html url="/programming/incremental-computation.html#push-and-pull" text="Incremental computation" %}: does the API return a `T`, or take a function of `T`?
- Gang of Four names: *external* iterator (pull) and *internal* iterator (push).
- The side that owns the loop writes straight-line code, with its state in local variables. The other side must reify its state:
  - A pull producer becomes a state machine: a struct with a cursor, and a `next` that resumes from it.
  - A push consumer becomes a callback: a closure that captures its state and returns after each value.
- Example to write out: walking a tree. As a push `for_each`, it is a three-line recursion. As a pull `next`, it needs an explicit stack.
- A coroutine gives both sides a stack. A generator is a producer that *looks* like push code but *runs* as pull. Go's `iter.Pull` converts a push iterator into a pull one by running it on a coroutine. Link to {% include xref.html url="/programming/reifying-control-flow.html#4-not-only-for-concurrency" text="Reifying control flow" %}.
- Nystrom's "Iteration inside and out" is the classic essay on this section.

## The two are duals

- Meijer: `IObservable` is `IEnumerable` with its arrows reversed. Every pull operator has a push twin.
- Push is pull in continuation-passing style: the callback is the rest of the consumer's program. {% include xref.html url="/programming/incremental-computation.html#push-is-pull-in-continuation-passing-style" text="Incremental computation" %} has this argument now. Decide which post owns it (see open questions).
- Same expressive power, different costs. Shaikhha, Dashti and Koch (2018) show that, with the right loop fusion, push and pull query engines run equally fast. The differences that remain are about ergonomics and operations.

## What each makes easy

| | Push makes easy | Pull makes easy |
| --- | --- | --- |
| Combinators | `filter`, `flatMap`, fan-out to many consumers | `zip`, `take`, merging, fan-in from many producers |
| Pace | low latency, no wasted polls | backpressure for free: the consumer sets the pace |
| Stopping early | needs a signal back to the producer | stop calling `next` |
| Operations | sources behind NAT, sources nobody knows the address of | knowing a source is down, central control of load |
| Natural fit | event sources: interrupts, clicks, writes | demand sinks: queries, `LIMIT`, builds |

### Combinators: zip and flatMap

- Kiselyov et al., "Stream fusion, to completeness" (2017): push handles `filter` and `flatMap` easily but not `zip`. Pull handles `zip` but makes `flatMap` and `filter` awkward. Their strymonas library supports both.
- Why `zip` breaks push: two producers each own a loop, and only one loop can run. One side must become pull, or a buffer.
- Why `flatMap` is awkward in pull: the inner loop's position has to live in the state machine.
- Why fan-out is easy in push and fan-in easy in pull: the owner of the loop decides who goes next.

### Who sets the pace

- Pull gives backpressure for free. A slow consumer simply asks less often.
- Push needs a separate path for demand. Reactive Streams adds `request(n)`. Unix pipes block the writer when the buffer is full.
- Kafka's design docs explain choosing pull for consumers for this reason. <!-- TODO: quote the "Push vs. pull" section -->
- Cost of pull: a consumer that asks when nothing is ready wastes work, or waits. Polling interval trades latency for load.

### Stopping early

- In pull, the consumer stops calling `next`. The producer must still be told to clean up: Rust `Drop`, Python `generator.close()`.
- In push, the callback must tell the producer to stop. Go's `yield` returns a `bool`. Rust's `try_fold` threads a `ControlFlow` back.

### Who opens the connection

- In networked systems, push and pull also decide who dials whom. That decides firewalls, discovery and who knows about failure.
- Prometheus's FAQ argues for pull: a failed scrape tells you the target is down, and you can scrape by hand from a laptop. Its Pushgateway exists for jobs that can't be scraped, like short batch jobs.
- Push works from behind NAT and for sources that come and go.

## The same split elsewhere

| Field | Pull | Push | Hybrid |
| --- | --- | --- | --- |
| Iterators | Python `__next__`, Rust `Iterator`, Java `Iterator` | Ruby `each`, Smalltalk `do:`, Go `iter.Seq` | generators; Go `iter.Pull` |
| Query engines | Volcano | HyPer, Umbra, DuckDB since 2021 | morsel-driven pipelines |
| Stream fusion | stream fusion (`unfoldr`) | `foldr/build`, Clojure transducers, Java Streams `Sink` | strymonas |
| Reactive streams | `IEnumerable` | `IObservable`, Rx | Reactive Streams `request(n)` |
| Futures | Rust `poll` | JS promises, C# continuations | Rust wakers |
| Incremental computation | Make, Adapton | Jane Street Incremental | signals |
| Parsers | StAX, a parser calling its lexer | SAX, Bison push parsers | |
| Logic | Prolog, backward chaining | Rete, bottom-up Datalog | magic sets |
| Devices | polling, DPDK | interrupts | Linux NAPI |
| Kernel I/O | readiness: `epoll`, `kqueue` | completion: `io_uring`, IOCP | |
| Schedulers | work stealing | work sharing | Linux RT `push_rt_task` and `pull_rt_task` |
| Graphs | gather (pull-based PageRank) | scatter (Pregel) | direction-optimizing BFS |
| Gossip | pull anti-entropy | push rumor-mongering | push-pull |
| Replication | Kafka followers fetch | Raft leader sends `AppendEntries` | |
| Messaging | Kafka consumers | RabbitMQ, webhooks | long polling |
| Metrics | Prometheus | StatsD, OpenTelemetry push | Pushgateway |
| Deploys | Puppet agents, GitOps (Argo CD, Flux) | Ansible, CI deploy jobs | |
| Web and mail | polling, IMAP, POP, origin-pull CDNs | SSE, WebSockets, SMTP, HTTP/2 server push | |
| Caches | DNS with TTLs | invalidation messages | lease plus invalidate |

Keep the sections below short. Each one names the choice, why the field made it, and where it switched.

### Iterators in languages

- Rust began with internal iterators and switched to external ones in 2013. Graydon Hoare, "The Rust I wanted had no future" (2023), looks back on it. <!-- TODO: check what exactly he says about "interior" iteration -->
- Go 1.23 chose push (`iter.Seq`, range-over-func). rsc's "Coroutines for Go" explains why `iter.Pull` needs a coroutine.
- Ruben van Nieuwpoort, "Notes on iterators". <!-- TODO: read and pick the point to cite -->

### Query engines

- Volcano (Graefe, 1994): each operator has `open`, `next`, `close`. One virtual call per row.
- Vectorized pull (MonetDB/X100, Vectorwise) cuts the call cost by passing batches.
- HyPer (Neumann, 2011): compile a pipeline into one push loop, so a row stays in registers.
- DuckDB moved from pull to push in 2021. <!-- TODO: cite Raasveldt's talk or the PR, and the stated reason (pipelines, parallelism) -->
- Jamie Brandon's OLAP and HTAP survey covers this.
- Shaikhha et al. (2018): the speed difference comes from fusion, not direction. `LIMIT` is easy in pull; push needs an early-stop signal.

### Stream fusion

- Haskell: `foldr/build` fusion is push. Stream fusion (Coutts, Leshchinskiy, Stewart, 2007) is pull, through `unfoldr`-style steppers. Each fails on the combinators the other handles.
- Clojure transducers: push, as functions from reducer to reducer.
- Java Streams: push internally through `Sink`; `Spliterator` is pull, for splitting work across threads.

### Parsers

- XML: SAX pushes events into handlers. StAX lets the program pull them.
- A recursive-descent parser pulls tokens from its lexer. Bison offers push parsers (`%define api.push-pull push`) for input that arrives in pieces, like a REPL or a network stream.

### Logic and rules

- Forward chaining (Rete, production systems, bottom-up Datalog) is push: a new fact triggers every rule it matches.
- Backward chaining (Prolog) is pull: a goal asks for the facts it needs.
- The magic-sets transform rewrites a goal-directed query to run bottom-up. It is Datalog's version of the continuation-passing rewrite.

### Interrupts and polling

- An interrupt pushes. Polling pulls.
- Linux NAPI: take one interrupt, turn interrupts off, then poll until the queue is empty. DPDK polls all the time.
- virtio and io_uring suppress kicks and notifications under load. Link to {% include xref.html url="/programming/ring-buffers.html" text="Ring buffers" %}.
- Treleaven, Brownbridge and Hopkins (1982), "Data-driven and demand-driven computer architecture": the same split, one level down, in hardware.

### Schedulers

- Work sharing pushes new tasks to other workers. Work stealing lets idle workers pull (Blumofe and Leiserson, 1999).
- Stealing puts the cost on idle workers, who have time to spare.
- Linux's real-time scheduler does both. Link to {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %}.

### Graph processing

- Push (scatter): each active vertex updates its neighbours. Needs atomics, but touches only active vertices.
- Pull (gather): each vertex reads its neighbours. No write conflicts, but touches every vertex.
- Beamer, Asanović and Patterson (2012), direction-optimizing BFS: push while the frontier is small, switch to pull once it is large.
- Same split in sparse matrix-vector products: column-wise (push) or row-wise (pull).

### Distributed systems and operations

- Gossip: Demers et al. (1987) compare push, pull and push-pull anti-entropy. Push spreads an update fast while few nodes have it. Pull finishes the job once most do.
- Replication: a Raft leader pushes. Kafka followers pull, the same fetch path consumers use.
- HTTP/2 server push: the server guessed what the client would need. Chrome removed it in 2022. A push that guesses wrong wastes bandwidth. <!-- TODO: cite Chrome's removal notice -->
- Deploys: GitOps pulls, so the cluster needs no inbound credentials. Push deploys need the CI to hold keys to production. Possible link to the authorization series.

## Sparse events push, dense events pull

- The pattern across the table: push when events are rare, pull when they are constant.
  - Interrupts for light traffic, polling for heavy traffic.
  - Push BFS for a small frontier, pull for a large one.
  - Push gossip while few nodes know, pull while most do.
  - Webhooks for rare events, scraping for constant metrics.
- Why: push costs one message per event. Pull costs one request per interval, events or not. The crossover sits where the event rate meets the polling rate.

## The third end: guess

- Lampson's table lists this opposition as *lazy ↔ eager ↔ speculative*. Pull is lazy: no work until someone asks. Push is eager: work happens as soon as data arrives. The third end does work *before* anyone asks, on a guess that someone will. His slogan for it: "Take a flyer."
- Speculation is a push the consumer never asked for:
  - CPU prefetchers and the page cache's readahead fetch the next lines or pages before the program reads them.
  - Branch prediction runs ahead on a guess, and throws the work away if the guess was wrong.
  - HTTP/2 server push sent resources before the browser asked (see [Distributed systems and operations](#distributed-systems-and-operations)).
- A wrong guess costs bandwidth, and it can evict data someone needed. Speculation pays when guesses are cheap and usually right: sequential reads, loops, and pages that always load the same CSS.
- HTTP/2 push was replaced by 103 Early Hints. The server now sends only a list of URLs, and the browser decides whether to fetch them. The guess stayed, and the data moved to pull. That is the next section's pattern. <!-- TODO: cite the Early Hints RFC 8297 and Chrome's note -->

## Hybrids: push the signal, pull the data

- Most mature designs push something small and pull something big:
  - Reactive Streams: pull demand (`request(n)`), push data.
  - Signals: push a dirty mark, pull the value on read.
  - Rust futures: the executor pulls with `poll`, the waker pushes "try again".
  - NAPI: push one interrupt, pull the queue.
  - Noria and Readyset: push writes through the graph, pull misses with upqueries.
  - Long polling: pull a request, then wait for the push.
  - Cache leases: pull the value, receive a pushed invalidation.
- The small signal is cheap to send and safe to lose or merge. The big data moves only when the consumer is ready.
- Close: the choice is not about power. It is about who holds the loop, who pays for idle time, and who knows when something fails.

## Open questions

- Move "Push is pull in continuation-passing style" from Incremental computation into this post, and leave a short summary and link there?
- Trim the push/pull section in Code that waits to a line and a link to this post?
- Is the Kirov signature test better introduced here, with Incremental computation linking back?
- Include cache coherence? Write-update pushes data; write-invalidate pushes a signal and lets readers pull the data.
- Include evaluation strategy? Lazy evaluation is demand-driven; strict evaluation is data-driven. It may belong in the types series instead.

## References

- B. Lampson, [*Hints and Principles for Computer System Design*](https://arxiv.org/abs/2011.02455), 2020. §5, "Lazy ↔ eager ↔ speculative".
- R. van Nieuwpoort, [Notes on iterators](https://rubenvannieuwpoort.nl/posts/notes-on-iterators).
- J. Brandon, [A shallow survey of OLAP and HTAP query engines](https://www.scattered-thoughts.net/writing/a-shallow-survey-of-olap-and-htap-query-engines/).
- B. Nystrom, [Iteration inside and out](https://journal.stuffwithstuff.com/2013/01/13/iteration-inside-and-out/), 2013.
- R. Cox, [Coroutines for Go](https://research.swtch.com/coro), 2023.
- Go blog, [Range over function types](https://go.dev/blog/range-functions), 2024.
- G. Hoare, [The Rust I wanted had no future](https://graydon2.dreamwidth.org/307291.html), 2023.
- E. Gamma, R. Helm, R. Johnson, J. Vlissides, *Design Patterns*, 1994. Iterator pattern: internal and external iterators.
- E. Meijer, *Your mouse is a database*, CACM, 2012.
- G. Graefe, *Volcano: an extensible and parallel query evaluation system*, IEEE TKDE, 1994.
- T. Neumann, *Efficiently compiling efficient query plans for modern hardware*, VLDB, 2011.
- A. Shaikhha, M. Dashti, C. Koch, *Push versus pull-based loop fusion in query engines*, Journal of Functional Programming, 2018.
- D. Coutts, R. Leshchinskiy, D. Stewart, *Stream fusion: from lists to streams to nothing at all*, ICFP, 2007.
- O. Kiselyov, A. Biboudis, N. Palladinos, Y. Smaragdakis, *Stream fusion, to completeness*, POPL, 2017.
- [Reactive Streams](https://www.reactive-streams.org/).
- Apache Kafka, [Design: push vs. pull](https://kafka.apache.org/documentation/#design_pull).
- Prometheus, [FAQ: why do you pull rather than push?](https://prometheus.io/docs/introduction/faq/#why-do-you-pull-rather-than-push)
- P. Treleaven, D. Brownbridge, R. Hopkins, *Data-driven and demand-driven computer architecture*, ACM Computing Surveys, 1982.
- R. Blumofe, C. Leiserson, *Scheduling multithreaded computations by work stealing*, JACM, 1999.
- S. Beamer, K. Asanović, D. Patterson, *Direction-optimizing breadth-first search*, SC, 2012.
- A. Demers et al., *Epidemic algorithms for replicated database maintenance*, PODC, 1987.
