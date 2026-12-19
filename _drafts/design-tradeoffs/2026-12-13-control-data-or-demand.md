---
title:  "Control, data or demand"
series: design-tradeoffs
category: programming
---

<!-- OUTLINE. Headings and notes only; prose to come. -->

A step in a system runs for one of three reasons. Something in charge reached it: a program counter, a workflow, a timer. Its inputs arrived. Or someone needs its output. Treleaven called these *control-driven*, *data-driven* and *demand-driven*. Two views sit over every system built from such steps. Looking at a **step** (a node), you ask what picks it and whether it runs on fixed timing or checks readiness. Looking at a **hand-off** (an edge), you ask what triggers the transfer and who drives it: does the producer *push*, or does the consumer *pull*?

One rule explains the hand-off grid: **the side that knows the trigger can drive without help.** The producer learns first when data arrives, so data pairs naturally with push. The consumer knows first when it needs a value, so demand pairs naturally with pull. Control—a timer or program order—lives on whichever side runs the loop, so it flips direction freely: Bitcoin and Ansible push under control, while Prometheus and `read()` pull under control. Off the diagonal, the trigger is known on the wrong side, so a small signal has to carry it across. That forces the two classic hybrid architectures: push a small signal so the consumer can pull the data, or pull a small credit so the producer can push the data.

Push and pull are duals. Either one can express what the other does, so the choice is about cost, not power: who owns the loop and keeps state on its stack, who sets the pace, who knows when a peer fails, and whether a design pays per event or per tick.

**Scope:** {% include xref.html url="/programming/why-pure-dataflow-lost.html" text="Why pure dataflow lost" %} covers processor dataflow history and static vs. dynamic schedules. {% include xref.html url="/programming/incremental-computation.html#push-and-pull" text="Incremental computation" %} applies the split to recomputing derived values, and owns static and dynamic graphs in software. {% include xref.html url="/programming/code-that-waits.html#push-or-pull" text="Code that waits" %} applies it to futures. {% include xref.html url="/programming/reifying-control-flow.html" text="Reifying control flow" %} owns coroutines, which turn one style into the other. {% include xref.html url="/programming/derived-data.html" text="Derived data" %} applies it to materialized views.

- [Two views: the step and the hand-off](#two-views-the-step-and-the-hand-off)
- [What makes a step run](#what-makes-a-step-run)
  - [Control](#control)
  - [Data](#data)
  - [Demand](#demand)
  - [Guess](#guess)
  - [Fixed timing or readiness checks](#fixed-timing-or-readiness-checks)
- [The hand-off: push and pull](#the-hand-off-push-and-pull)
  - [Who owns the loop](#who-owns-the-loop)
  - [The two are duals](#the-two-are-duals)
  - [What each makes easy](#what-each-makes-easy)
  - [Combinators: zip and flatMap](#combinators-zip-and-flatmap)
  - [Who sets the pace](#who-sets-the-pace)
  - [Stopping early](#stopping-early)
  - [Who opens the connection](#who-opens-the-connection)
- [Crossing trigger and direction](#crossing-trigger-and-direction)
  - [Two hybrid patterns](#two-hybrid-patterns)
- [Sparse and dense events](#sparse-and-dense-events)
- [The same choices elsewhere](#the-same-choices-elsewhere)
  - [Iterators in languages](#iterators-in-languages)
  - [Query engines](#query-engines)
  - [Stream fusion](#stream-fusion)
  - [Parsers](#parsers)
  - [Logic and rules](#logic-and-rules)
  - [Interrupts and polling](#interrupts-and-polling)
  - [Schedulers](#schedulers)
  - [Graph processing](#graph-processing)
  - [Cache coherence](#cache-coherence)
  - [Distributed systems and operations](#distributed-systems-and-operations)
- [Open questions](#open-questions)
- [References](#references)

## Two views: the step and the hand-off

| View | First axis | Second axis |
| --- | --- | --- |
| A step (node) | What picks the next step? control · data · demand (or guess) | When does it fire? fixed timing · checks readiness |
| A hand-off (edge) | What triggers the transfer? data · demand · control | Who drives it? push (producer) · pull (consumer) |

- Treleaven, Brownbridge and Hopkins (1982): data-driven means "operand availability triggers execution"; demand-driven (reduction) means a need for a result triggers the operation that produces it. Treleaven's 1985 note names all three: control-driven, data-driven and demand-driven. <!-- Verified from the 1982 abstract and the 1985 title only; ACM refused the fetch. Read the full survey before quoting it. -->
- Lampson's *lazy ↔ eager ↔ speculative* covers only part of the first axis. Lazy is demand, eager is data (or ahead-of-time batch), and speculative is a guess at demand (see [Guess](#guess)). Explicit control has no place in his line.
- These are two views of the same system, not two separate realms—every engine is made of steps joined by edges, from micropipeline stages inside a clockless CPU to operators in Flink. The bridge between them is direct:
  - **Fixed timing (a shared clock)** is the hand-off grid's *Control* row, with a clock both sides share.
  - **Checking readiness (a local handshake)** is *Hybrid B* on every edge: `valid` goes forward, `ready` comes back.
- Each layer can pick its own answers. Flink is data-driven and runs on a CPU that looks control-driven from outside and issues instructions data-driven inside. The layer below simulates the layer above.

## What makes a step run

### Control

- A program counter steps through instructions; a state machine, workflow function or timer decides what runs next.
- Hardware: a synchronous state machine. Architecture: VLIW, in-order CPUs. Software: cron, Airflow, durable execution such as Temporal, Ansible playbooks, imperative `read()` loops.
- **The tradeoff.** Explicit control is easy to reason about, debug and combine with mutable state, and it gives precise exceptions and deterministic order. Its price is serialization: the program specifies an order even when steps are independent.

### Data

- An operation fires when its inputs arrive. No program counter: the order comes from the data's dependencies.
- Pure dataflow hardware (Dennis in the 1970s; MIT Tagged-Token and Manchester in the 1980s) stayed niche. What won was dataflow limited one way or the other: bounded to a window inside a control-driven out-of-order core (Tomasulo, 1967), or frozen onto a fixed clock in a systolic array (Kung and Leiserson, 1978). {% include xref.html url="/programming/why-pure-dataflow-lost.html" text="Why pure dataflow lost" %} covers that hardware split in detail.
- Software: stream processors such as Flink and Kafka Streams. Operators fire as records arrive.
- **The tradeoff.** Data-driven execution exposes parallelism naturally and gives low latency on arrival. Its price is overhead and complexity: matching ready inputs, handling mutable state or aliasing, bounding in-flight work, and debugging nondeterministic schedules.
- Name clash: Akidau's "Dataflow Model" (VLDB 2015) takes the operator graph as given. It asks when a result is complete (event time, windows, watermarks), not which step runs next. {% include xref.html url="/programming/derived-data.html#knowing-the-inputs-are-complete" text="Derived data" %} owns it.

### Demand

- A step runs because someone asked for its output. Reduction machines, lazy evaluation, Make building a target, Prolog proving a goal, a pull iterator's `next()`.
- Note on evaluation strategy: lazy evaluation is demand-driven. Strict (call-by-value) evaluation in C, Python or OCaml is *control-driven* (eager in a fixed textual order), not data-driven; true data-driven evaluation is lenient/dataflow (as in Id), where expressions fire as soon as their operands are ready regardless of statement order.
- **The tradeoff.** Demand avoids wasted work on unused outputs and handles infinite streams naturally. Its price is latency on the first request, plus the cost of memoizing or recomputing shared subresults.

### Guess

- Lampson's third end. Speculation runs a step *before* anyone asks, on a guess that someone will. His slogan for it: "Take a flyer." It is demand, predicted.
  - CPU prefetchers and the page cache's readahead fetch the next lines or pages before the program reads them.
  - Branch prediction runs ahead on a guess, and throws the work away if the guess was wrong.
  - HTTP/2 server push sent resources before the browser asked (see [Distributed systems and operations](#distributed-systems-and-operations)).
- **The tradeoff.** Speculation hides latency when guesses are cheap and usually right (sequential reads, loops, pages that always load the same CSS). A wrong guess wastes bandwidth and can evict data someone needed.
- HTTP/2 push was replaced by 103 Early Hints. The server now sends only a list of URLs, and the browser decides whether to fetch them. The guess stayed, and the data moved to pull—Hybrid A below. <!-- TODO: cite the Early Hints RFC 8297 and Chrome's note -->
- An out-of-order core uses three answers at once: control-driven from outside, data-driven issue inside, and speculative fetch ahead of both.

### Fixed timing or readiness checks

- In the node view, a second axis sits beside what picks the next step: does a step fire on **fixed timing** (a clock or schedule guarantees its inputs are ready, with no runtime check), or does it **check readiness** (stalling on an interlock, handshake or backpressure signal until operands and downstream space are ready)?

![A grid of the node view. Columns: a step fires on fixed timing (the clock or compiler guarantees readiness), or checks readiness (via interlocks, handshakes or backpressure). Rows: control (a program counter or schedule) picks the next step, or data dependencies do. Each cell has one example in hardware, in architecture and in software. Control with fixed timing: a synchronous state machine, VLIW and original MIPS (no pipeline interlocks), cron and Airflow. Control with readiness checks: a clockless CPU (Caltech asynchronous MIPS, AMULET), an in-order pipeline with interlocks, durable execution such as Temporal. Data with fixed timing: a systolic array, TPU and static CGRAs, micro-batch streams such as Spark Streaming. Data with readiness checks: ready/valid and asynchronous micropipelines, out-of-order cores and dataflow machines (MIT Tagged-Token, Manchester), stream processing such as Flink with backpressure](/assets/control-data-or-demand/fire-grid.svg)

- Demand has no row of its own in this grid. Inside a graph, it is data run backwards: a request flows up the graph, then values flow down, so each demand-driven design sits in a data cell for its second half. (On the edge view, demand *does* get its own row—see [Crossing trigger and direction](#crossing-trigger-and-direction).)
- Architecture makes the distinction sharp because almost every processor is clocked: original MIPS stood for "Microprocessor without Interlocked Pipeline Stages"—like VLIW, the compiler timed every instruction statically. An interlocked in-order pipeline keeps the clock and program counter, but adds readiness checks that stall on hazards. An out-of-order core moves to the data row and checks operand readiness every cycle.
- Hardware: a synchronous state machine or systolic array relies on fixed clock timing with no readiness checks; a clockless CPU (Caltech's asynchronous MIPS, Manchester's AMULET) and Sutherland's micropipelines (1989) check readiness with a handshake per stage; AXI-Stream ready/valid keeps the clock and checks readiness on every edge.
- Software: fixed-slot consensus (an Ethereum validator proposes because its 12-second slot came up) and micro-batch streams (Spark Streaming) vs. quorum-paced consensus and record-at-a-time streams with backpressure (Flink).
- **The tradeoff.** Fixed timing is easy to reason about and removes readiness-checking hardware and stalls, but runs at the pace of the worst case. Checking readiness adapts to real conditions, but every step can now arrive in many orders, and each order has to be correct.

## The hand-off: push and pull

Zooming into any edge—a function call, a pipeline stage, a pipe, a network link—a producer and a consumer face a new question: who drives the transfer?

### Who owns the loop

- Two signatures. Pull: `next() -> Option<T>`. Push: `for_each(f: fn(T))`. Kirov's test: does the API return a `T`, or take a function of `T`?
- Gang of Four names: *external* iterator (pull) and *internal* iterator (push).
- The side that owns the loop writes straight-line code, with its state in local variables. The other side must reify its state:
  - A pull producer becomes a state machine: a struct with a cursor, and a `next` that resumes from it.
  - A push consumer becomes a callback: a closure that captures its state and returns after each value.
- Example to write out: walking a tree. As a push `for_each`, it is a three-line recursion. As a pull `next`, it needs an explicit stack.
- A coroutine gives both sides a stack. A generator is a producer that *looks* like push code but *runs* as pull. Go's `iter.Pull` converts a push iterator into a pull one by running it on a coroutine. Link to {% include xref.html url="/programming/reifying-control-flow.html#4-not-only-for-concurrency" text="Reifying control flow" %}.
- A shared clock is a third owner of the loop: neither producer nor consumer drives.
- Nystrom's "Iteration inside and out" is the classic essay on this section.

### The two are duals

- Meijer: `IObservable` is `IEnumerable` with its arrows reversed. Every pull operator has a push twin.
- Push is pull in continuation-passing style: the callback is the rest of the consumer's program. {% include xref.html url="/programming/incremental-computation.html#push-is-pull-in-continuation-passing-style" text="Incremental computation" %} follows how memoizing those continuations enables change propagation.
- Same expressive power, different costs. Shaikhha, Dashti and Koch (2018) show that, with the right loop fusion, push and pull query engines run equally fast on linear pipelines. Where asymmetries remain—even with fusion—are multi-input/multi-output shapes (`zip` vs. fan-out, which force buffering on one side), ergonomics, and operational boundaries.

### What each makes easy

| | Push makes easy | Pull makes easy |
| --- | --- | --- |
| Combinators | `filter`, `flatMap`, fan-out to many consumers | `zip`, `take`, merging, fan-in from many producers |
| Pace | the producer sets the pace | backpressure for free: the consumer sets the pace |
| Stopping early | needs a signal back to the producer | stop calling `next` |
| Operations | sources behind NAT, sources nobody knows the address of | knowing a source is down, central control of load |
| Natural fit | event sources: interrupts, clicks, writes | demand sinks: queries, `LIMIT`, builds |

- Latency and wasted polls are left out of the table on purpose. They depend on the trigger, not the direction: a pull that fires on demand wastes nothing, and a push on a timer adds latency. See [Sparse and dense events](#sparse-and-dense-events).

### Combinators: zip and flatMap

- Kiselyov et al., "Stream fusion, to completeness" (2017): push handles `filter` and `flatMap` easily but not `zip`. Pull handles `zip` but makes `flatMap` and `filter` awkward. Their strymonas library supports both.
- Why `zip` breaks push: two producers each own a loop, and only one loop can run. One side must become pull, or a buffer.
- Why `flatMap` is awkward in pull: the inner loop's position has to live in the state machine.
- Why fan-out is easy in push and fan-in easy in pull: the owner of the loop decides who goes next.

### Who sets the pace

- Pull gives backpressure for free. A slow consumer simply asks less often.
- Push needs a separate path for demand. Reactive Streams adds `request(n)`. Unix pipes block the writer when the buffer is full.
- Kafka's design docs explain choosing pull for consumers for this reason. <!-- TODO: quote the "Push vs. pull" section -->
- Pull only wastes work when paired with a *periodic* control trigger (polling when nothing is ready, trading poll interval for latency). Demand-driven pull asks only when a consumer wants a value.

### Stopping early

- In pull, the consumer stops calling `next`. The producer must still be told to clean up: Rust `Drop`, Python `generator.close()`.
- In push, the callback must tell the producer to stop. Go's `yield` returns a `bool`. Rust's `try_fold` threads a `ControlFlow` back.

### Who opens the connection

- In networked systems, push and pull also decide who dials whom. That decides firewalls, discovery and who knows about failure.
- Prometheus's FAQ argues for pull: a failed scrape tells you the target is down (because the monitor owns the list of expected targets), and you can scrape by hand from a laptop. Its Pushgateway exists for jobs that can't be scraped, like short batch jobs.
- Push works from behind NAT and for sources that come and go.

## Crossing trigger and direction

On an edge, *what triggers the transfer* (Treleaven's same three answers: data, demand, or control) and *who drives it* (push or pull) cross into a 3×2 grid:

![A 3 by 2 grid of the hand-off view. Columns: push (producer drives) and pull (consumer drives). Rows: data (inputs arrived at producer), demand (output needed by consumer), and control (timer or program order). Data with push is a natural pair: producer knows first and pushes data (interrupts, Flink, SAX, Rete, webhooks, Ethereum full-tx, write-update). Data with pull is Hybrid A (push signal, pull data): producer wakes and consumer pulls payload (Ethereum hash to GetPooledTransactions, epoll, NAPI, Rust wakers, MESI, Signals). Demand with push is Hybrid B (pull credit, push data): consumer sends credit and producer pushes (Reactive Streams request(n), io_uring, AXI-Stream ready/valid, TCP window, long polling). Demand with pull is a natural pair: consumer knows first and pulls data (iterators, Make, Prolog, StAX, Volcano, work stealing, origin-pull CDN). Control with push runs on the producer (StatsD flush, Bitcoin inv, Ansible, push gossip, Nagle/coalescing, systolic array). Control with pull runs on the consumer (Prometheus scrape, DPDK, read(), pull gossip, GitOps sync, DNS TTL)](/assets/control-data-or-demand/handoff-grid.svg)

- **One rule explains the whole grid: the side that knows the trigger can drive without help.**
  - **Data:** the producer learns first that data arrived, so it can push without help. That is the first natural pair.
  - **Demand:** the consumer knows first that it needs a value, so it can pull without help. That is the other natural pair.
  - **Off the diagonal:** the trigger is known on the wrong side, so a small signal has to carry it across. In Hybrid A, a notification tells the consumer that data arrived. In Hybrid B, a credit tells the producer that demand exists.
  - **Control (schedule or program order):** control lives on whichever side runs the loop—a timer or playbook on the producer (Bitcoin, StatsD, Ansible), or a timer or `read()` call on the consumer (Prometheus, GitOps, a sequential program). So the control row flips direction freely and needs no hybrid.
- **Concrete contrasts along one axis at a time:**
  - Same direction, different trigger: Ethereum (eth/68) pushes each new transaction in full to √peers and announces its hash to the rest as soon as it arrives (data-driven push). Bitcoin Core announces on a Poisson timer—5 seconds on average for inbound peers, 2 for outbound—so no one can tell when a node first saw a transaction (control-driven push). Both then let peers pull missing bodies (`GetPooledTransactions`, `getdata`).
  - Same trigger, different direction: StatsD flushes on a timer (control-driven push); Prometheus scrapes on an interval (control-driven pull). Gossip rounds run on the same periodic clock either way.

### Two hybrid patterns

Because the trigger sits on the wrong side of the edge in the two off-diagonal cells, those cells force the two classic hybrid architectures:

- **Hybrid A (Data + Pull): push the signal, pull the data.** The producer knows data arrived, so it pushes a tiny wake-up signal; the consumer pulls the payload.
  - Mempools: announce a hash, and let a peer that lacks the transaction fetch the body.
  - Kernel I/O (`epoll`, `kqueue`): the kernel pushes a readiness notification ("this fd is readable"), and user space pulls the bytes with `read()`.
  - Cache coherence: write-invalidate (MESI) pushes an invalidation signal; readers pull the cache line only on a miss. Cache leases do the same over a network.
  - Signals: push a dirty mark on write, pull the recomputed value on read.
  - Rust futures: the executor pulls with `poll`, the waker pushes "try again".
  - Linux NAPI: push one interrupt, turn interrupts off, pull the queue.
  - 103 Early Hints: push a speculative list of URLs, let the browser pull the ones it lacks.
  - Why it wins: the small signal is cheap to send, safe to coalesce or drop, and the big payload moves only if the consumer actually wants it.
- **Hybrid B (Demand + Push): pull the demand, push the data.** The consumer knows it has demand or buffer space, so it sends a tiny credit back; the producer pushes data up to that credit.
  - Reactive Streams: the consumer sends `request(n)`, and the producer pushes up to `n` items.
  - Kernel I/O (`io_uring`, IOCP): user space posts buffers as credits up front; the kernel pushes data directly into them and posts a completion.
  - Hardware ready/valid handshakes (AXI-Stream) and micropipelines: `valid` goes forward with the data, `ready` comes back as credit—this is the bridge from the edge view back to the node view's "checks readiness" column.
  - TCP receive windows: the receiver advertises buffer space; the sender pushes within the window.
  - Long polling: the client pulls an HTTP request and holds it open so the server can push the response as soon as an event occurs.
- **A third mix (push by default, pull on miss):** Noria and Readyset push writes eagerly through a materialized dataflow graph, and pull evicted/missing state back with upqueries—combining eager push on the hot path with demand pull for cold state.

## Sparse and dense events

- The old rule: push when events are rare, pull when they are constant. The 3×2 grid shows it has two separate causes, and most examples mix them.
- **Trigger (Data ↔ Control timer).** A step that fires per event costs one message per event. A step that fires on a timer costs one per tick, events or not. The crossover sits where the event rate meets the tick rate.
  - Interrupts (Data + Push) for light traffic, polling (Control + Pull) for heavy traffic.
  - Webhooks for rare events, scraping for constant metrics.
  - Swap the triggers and the costs swap with them. A StatsD client pushes on a flush timer and pays per tick. Long polling pulls over HTTP but pays about one request per event.
  - Batching—Nagle, interrupt coalescing, group commit, doorbell suppression in virtio and `io_uring`—is the move down from the *Data* row to the *Control (timer)* row when events get dense.
- **Direction (Push ↔ Pull, same trigger).** Hold the trigger fixed and the reach still differs.
  - Push BFS touches only the frontier's edges; pull touches every vertex. Push for a small frontier, pull for a large one.
  - Gossip rounds run on the same periodic clock either way. Push spreads fast while few nodes know; pull finishes the tail once most do.
  - Cache coherence: write-update pushes every write to all sharers; write-invalidate pushes one signal so multiple writes before a read coalesce, and non-readers never pull the line.

## The same choices elsewhere

Each row shows which axis is actually moving: **direction** (push vs. pull), **trigger** (data vs. demand vs. control), **both**, or **hybrid** (Hybrid A vs. Hybrid B).

| Field | Pull | Push | Hybrid | What varies |
| --- | --- | --- | --- | --- |
| Iterators | Python `__next__`, Rust `Iterator`, Java `Iterator` | Ruby `each`, Smalltalk `do:`, Go `iter.Seq` | generators; Go `iter.Pull` | direction |
| Query engines | Volcano | HyPer, Umbra, DuckDB since 2021 | morsel-driven pipelines | direction |
| Stream fusion | stream fusion (`unfoldr`) | `foldr/build`, Clojure transducers, Java Streams `Sink` | strymonas | direction |
| Reactive streams | `IEnumerable` | `IObservable`, Rx | Reactive Streams `request(n)` | both (demand vs. data) |
| Futures | Rust `poll` | JS promises, C# continuations | Rust wakers | both |
| Incremental computation | Make, Adapton | Jane Street Incremental | signals | both |
| Parsers | StAX, a parser calling its lexer | SAX, Bison push parsers | | direction |
| Logic | Prolog, backward chaining | Rete, bottom-up Datalog | magic sets | both |
| Devices | polling, DPDK | interrupts | Linux NAPI | both (timer vs. data) |
| Kernel I/O | | `SIGIO` | `epoll`/`kqueue` (Hybrid A); `io_uring`/IOCP (Hybrid B) | hybrid (A vs. B) |
| Schedulers | work stealing | work sharing | Linux RT `push_rt_task` and `pull_rt_task` | direction |
| Graphs | gather (pull-based PageRank) | scatter (Pregel) | direction-optimizing BFS | direction |
| Cache coherence | | write-update | write-invalidate (MESI) | hybrid (signal vs. data) |
| Gossip | pull anti-entropy | push rumor-mongering | push-pull | direction (same clock) |
| Mempools | | Ethereum full-tx broadcast | hash announcements, then `GetPooledTransactions` or `getdata` | both (trigger in Bitcoin vs. Ethereum) |
| Replication | Kafka followers fetch | Raft leader sends `AppendEntries` | | direction |
| Messaging | Kafka consumers | RabbitMQ, webhooks | long polling | both |
| Metrics | Prometheus | StatsD, OpenTelemetry push | Pushgateway | direction (same timer) |
| Deploys | Puppet agents, GitOps (Argo CD, Flux) | Ansible, CI deploy jobs | | direction (control: timer vs. script) |
| Web and mail | polling, IMAP, POP, origin-pull CDNs | SSE, WebSockets, SMTP, HTTP/2 server push | 103 Early Hints | both |
| Caches | DNS with TTLs | invalidation messages | lease plus invalidate | both |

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
- Shaikhha et al. (2018): on linear pipelines, the speed difference comes from fusion, not direction. `LIMIT` is easy in pull; push needs an early-stop signal.

### Stream fusion

- Haskell: `foldr/build` fusion is push. Stream fusion (Coutts, Leshchinskiy, Stewart, 2007) is pull, through `unfoldr`-style steppers. Each fails on the combinators the other handles.
- Clojure transducers: push, as functions from reducer to reducer.
- Java Streams: push internally through `Sink`; `Spliterator` is pull, for splitting work across threads.

### Parsers

- XML: SAX pushes events into handlers. StAX lets the program pull them.
- A recursive-descent parser pulls tokens from its lexer. Bison offers push parsers (`%define api.push-pull push`) for input that arrives in pieces, like a REPL or a network stream.

### Logic and rules

- Forward chaining (Rete, production systems, bottom-up Datalog) is data-driven push: a new fact triggers every rule it matches.
- Backward chaining (Prolog) is demand-driven pull: a goal asks for the facts it needs.
- The magic-sets transform compiles a demand-driven query into a data-driven bottom-up evaluation by materializing *demand* itself as ordinary data ("magic" tuples), so bottom-up rules only compute facts that are actually demanded.

### Interrupts and polling

- An interrupt pushes on arrival (Data + Push). Polling pulls on a timer (Control + Pull).
- Linux NAPI: take one interrupt, turn interrupts off, then poll until the queue is empty. DPDK polls all the time.
- virtio and `io_uring` suppress kicks and notifications under load. Link to {% include xref.html url="/programming/ring-buffers.html" text="Ring buffers" %}.
- Kernel I/O splits cleanly across the two hybrids: `epoll`/`kqueue` is Hybrid A (the kernel pushes "ready", user space pulls with `read()`), while `io_uring`/IOCP is Hybrid B (user space posts buffers as credits, the kernel pushes data into them and posts a completion).

### Schedulers

- Work sharing pushes new tasks to other workers. Work stealing lets idle workers pull (Blumofe and Leiserson, 1999).
- Stealing puts the coordination cost on idle workers, who have time to spare—zero polling overhead when every worker is busy.
- Linux's real-time scheduler does both. Link to {% include xref.html url="/programming/schedulers-everywhere.html" text="Schedulers everywhere" %}.

### Graph processing

- Push (scatter): each active vertex updates its neighbours. Needs atomics, but touches only active vertices.
- Pull (gather): each vertex reads its neighbours. No write conflicts, but touches every vertex.
- Beamer, Asanović and Patterson (2012), direction-optimizing BFS: push while the frontier is small, switch to pull once it is large.
- Same split in sparse matrix-vector products: column-wise (push) or row-wise (pull).

### Cache coherence

- Write-update pushes every modified cache line to all sharers (Data + Push).
- Write-invalidate (MESI) pushes only a tiny invalidation message and lets readers pull the line on their next miss (Hybrid A: push signal, pull data).
- Write-invalidate won in mainstream CPUs because repeated writes to a line before anyone reads it coalesce into one invalidation, and cores that never read the line again never pull the data.

### Distributed systems and operations

- Gossip: Demers et al. (1987) compare push, pull and push-pull anti-entropy on the same periodic round clock. Push spreads an update fast while few nodes have it; pull finishes the tail doubly-exponentially once most do.
- Replication: a Raft leader pushes (`AppendEntries`) to track commit progress and enforce term leadership. Kafka followers pull, reusing the same fetch path consumers use so slow followers don't stall the leader.
- HTTP/2 server push: the server guessed what the client would need and pushed bytes. Chrome removed it in 2022; 103 Early Hints kept the guess and switched the payload to pull. <!-- TODO: cite Chrome's removal notice -->
- Deploys: GitOps pulls on a reconciliation loop, so the cluster needs no inbound credentials. Ansible and CI deploy jobs push under script/event control and need credentials into production. Possible link to the authorization series.

- Close: the choice is not about expressive power. It is about who knows the trigger, who holds the loop or connection, who pays for idle time, and which small signal crosses the edge first.

## Open questions

- Trim the push/pull section in {% include xref.html url="/programming/code-that-waits.html#push-or-pull" text="Code that waits" %} to a short summary and a link to this post?

## References

- B. Lampson, [*Hints and Principles for Computer System Design*](https://arxiv.org/abs/2011.02455), 2020. §5, "Lazy ↔ eager ↔ speculative".
- P. Treleaven, D. Brownbridge, R. Hopkins, [*Data-driven and demand-driven computer architecture*](https://doi.org/10.1145/356869.356873), ACM Computing Surveys, 1982.
- P. Treleaven, *Control-driven, data-driven and demand-driven computer architecture*, Parallel Computing 2(3), 1985.
- R. Tomasulo, *An efficient algorithm for exploiting multiple arithmetic units*, IBM Journal, 1967.
- H. T. Kung, C. Leiserson, [*Systolic arrays (for VLSI)*](https://www.eecs.harvard.edu/htk/static/files/1978-cmu-cs-report-kung-leiserson.pdf), CMU-CS-79-103, April 1978.
- I. Sutherland, *Micropipelines*, CACM 32(6), 1989. Turing Award lecture.
- T. Akidau et al., [*The Dataflow Model*](https://www.vldb.org/pvldb/vol8/p1792-Akidau.pdf), VLDB, 2015.
- [EIP-2464: eth/65 transaction announcements and retrievals](https://eips.ethereum.org/EIPS/eip-2464); [devp2p eth protocol](https://github.com/ethereum/devp2p/blob/master/caps/eth.md).
- Bitcoin Core, [Replace global trickle node with random delays](https://github.com/bitcoin/bitcoin/pull/7125) (#7125), 2015; [net_processing.cpp constants](https://doxygen.bitcoincore.org/net__processing_8cpp.html).
- Arm, [*AMBA AXI-Stream protocol specification*](https://developer.arm.com/documentation/ihi0051/latest/), IHI 0051. A transfer happens only on a clock cycle where both TVALID and TREADY are high.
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
- R. Blumofe, C. Leiserson, *Scheduling multithreaded computations by work stealing*, JACM, 1999.
- S. Beamer, K. Asanović, D. Patterson, *Direction-optimizing breadth-first search*, SC, 2012.
- A. Demers et al., *Epidemic algorithms for replicated database maintenance*, PODC, 1987.
