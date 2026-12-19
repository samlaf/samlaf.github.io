---
title:  "Schedulers everywhere"
series: concurrency
category: programming
date:   2026-12-11
---

<!-- STUB. Outline and notes only; prose to come. -->

Working title.

**Thesis:** every layer that runs tasks has a scheduler: the kernel, the language runtime, a library, sometimes the caller. The layers nest. Nesting works when each inner layer is cooperative and hands its waits outward, so only the outermost layer ever blocks. It breaks when two layers both think they own the thread. Whoever owns the scheduler can also replay it, which is the basis of deterministic testing.

**Scope:** {% include xref.html url="/programming/code-that-waits.html#3-who-runs-it" text="Code that waits" %} poses the questions this post answers. {% include xref.html url="/programming/sharing-state.html" text="Sharing state" %} owns the scheduler as an adversary: wait-free, lock-free and the rest. {% include xref.html url="/programming/multiplexing.html" text="Multiplexing" %} places OS scheduling among the ways to share a resource. {% include xref.html url="/programming/performance-models.html" text="Five models of performance" %} owns Little's Law and queueing.

- [1. Language schedulers](#1-language-schedulers)
  - [Rust](#rust)
  - [Golang](#golang)
  - [Benchmarks](#benchmarks)
- [2. Kernel scheduler](#2-kernel-scheduler)
- [3. Cooperative or preemptive](#3-cooperative-or-preemptive)
- [4. Schedulers inside schedulers](#4-schedulers-inside-schedulers)
- [5. Readiness or completion](#5-readiness-or-completion)
- [6. Active queue management](#6-active-queue-management)
- [7. Owning the scheduler to test](#7-owning-the-scheduler-to-test)
- [Open questions](#open-questions)
- [References](#references)

## 1. Language schedulers

### Rust

Rayon vs Tokio

https://tokio.rs/blog/2019-10-scheduler

- Rust ships no runtime. You bring one. Tokio runs I/O tasks on a multi-threaded, work-stealing scheduler (the post above). Rayon runs CPU work as fork-join, also with work stealing, on its own thread pool.
- Keep them apart. CPU work on a Tokio worker stalls every task queued behind it. `spawn_blocking` moves it to a separate pool.
- Tokio also gives each task a budget of operations per turn. Once it runs out, even a ready resource answers `Pending`, so one busy task can't hold a worker.
- A multi-threaded executor needs `Send` futures, because a task may resume on another thread.

### Golang

Golang has its own scheduler, for everything. Very different to rust's "bring your own scheduler" approach. Therefore, cpu-bound work queues, io-bound tasks, and storage-bound workers are all using the same scheduler.

So different work pools (different on the nature of the work) can only do... [active queue management](#6-active-queue-management)?

Compare for example:
- io-bound: [errgroup](https://pkg.go.dev/golang.org/x/sync/errgroup)
    - error propagation + context/cancel aware, per-task submission, flexible task types
- cpu-bound: gnark-crypto's [parallel.execute](https://github.com/Consensys/gnark-crypto/blob/f8ab23ad72836de95a017e7df1930992f291a509/internal/parallel/execute.go#L9)
    - simple: no error handling, fixed workload division, range-based (each worker gets [start,end] ranges)
- flexible (??): [work-pool](https://goperf.dev/01-common-patterns/worker-pool/)
    - typically amounts to fixed set of worker goroutines + channel based work submission
    - good for dynamic scenarios where tasks arrive from the network. typically has worse cache locality

See also https://www.ardanlabs.com/blog/2018/08/scheduling-in-go-part1.html

- Go's runtime preempts goroutines asynchronously, with signals, since Go 1.14. Before that, a tight loop with no function calls could hold its thread forever.
- Cox's `coro` proposal adds a second kind of switch that bypasses the scheduler: a direct handoff between two goroutines, one of which is always blocked. About 20 ns against about 190 ns through channels.

### Benchmarks

Would be interesting to compare how these 2 approaches fare. One idea is to compare fft on goldilocks in golang vs rust:
- https://pkg.go.dev/github.com/consensys/gnark-crypto@v0.19.0/field/goldilocks/fft
- arkworks doesn't have it https://github.com/arkworks-rs/algebra/issues/1038 ... they link to plonky3 which also doesn't have it?? https://github.com/Plonky3/Plonky3/blob/6aa45e3eae911f2f6f591682a7ccae480105c57d/goldilocks/src/mds.rs#L12C37-L12C56

## 2. Kernel scheduler

links??

- Linux replaced CFS with EEVDF in 6.6.
- sched_ext, merged in 6.12, lets a BPF program set the scheduling policy. The kernel scheduler becomes "bring your own" too.

## 3. Cooperative or preemptive

- **Cooperative:** a task runs until it yields. Every `await` or `yield` is a switch point and nothing else is. Cox: each switch is a synchronization point, so coroutines sharing data need no locks. The cost: one task that never yields starves the rest. Tokio's budget is the guard.
- **Preemptive:** the scheduler can stop a task anywhere. OS threads, goroutines since 1.14. The BEAM counts reductions and switches a process out once it has used its budget.
- **In between:** Java's virtual threads yield only when they block. There is no time slicing, so a CPU-bound virtual thread keeps its carrier thread.
- What a switch point means for shared memory belongs to {% include xref.html url="/programming/sharing-state.html#1-what-a-task-can-see" text="Sharing state" %}.

## 4. Schedulers inside schedulers

A Node service that uses Effect already runs three nested schedulers:

```
libuv event loop          (waits on sockets, files, timers)
  └─ V8 microtask queue   (runs promise callbacks)
       └─ Effect fibers   (decide which fiber runs next)
```

- This works because each inner layer is cooperative. Effect runs its fibers until all of them are waiting, then returns to the event loop with a callback: "wake me when this socket has data." Only the outermost layer blocks on the operating system.
- **It breaks when two layers both think they own the thread:**
  - **The inner layer blocks the outer one.** Calling `block_on` inside Tokio panics with "Cannot start a runtime from within a runtime," because it would freeze a thread the outer scheduler needs. A busy wait inside Effect starves the event loop the same way.
  - **Two layers each run a thread pool.** Rayon inside Tokio, or two pools each sized to the core count. They compete for cores without knowing it.
  - **Two layers each wait on I/O.** Neither can wake the other.
- **WASI 0.3** (June 2026) is built on this rule. The host, such as Wasmtime, owns the one event loop. A component's language runtime keeps its own scheduling, and when all its tasks wait, it hands the host the things to wait on and returns. The host calls back when one is ready.
- Wasm's stack switching (WasmFX) adds continuations, not a scheduler. The language runtime compiled into the module still decides what runs next. Stack switching only makes its switches cheaper than the code rewrites, such as Asyncify, that languages use today.
- **The cost of nesting:** each layer adds a little work every time a task wakes: a callback, a queue push. It doesn't show for I/O-bound work. It does for millions of tiny tasks, where one flat scheduler wins.

## 5. Readiness or completion

- **Readiness** (`epoll`, `kqueue`): the kernel says a socket *can* be read, and the program does the read. Rust's `poll` model maps onto it directly.
- **Completion** (`io_uring`, IOCP): the program submits the read, and the kernel says when it is *done*. The kernel holds the buffer until then.
- That clashes with cancel-by-drop. Dropping a future can't take a buffer back from the kernel. So the `io_uring` runtimes (tokio-uring, glommio, monoio) take ownership of buffers instead of borrowing them.
- {% include xref.html url="/programming/ring-buffers.html" text="Ring buffers" %} covers the `io_uring` rings themselves.
- Readiness and completion are one case of pull and push. So are work stealing (idle workers pull) and work sharing (busy workers push). See {% include xref.html url="/programming/control-data-or-demand.html#schedulers" text="Control, data or demand" %}.

## 6. Active queue management

scheduling is related to active queue management stuff

- A scheduler decides who runs next. A queue decides who waits, and how long. When every pool shares one scheduler, as in Go, the queues are the only lever left.
- CoDel (Nichols and Jacobson, 2012) drops packets based on how long they waited, not on how long the queue is. The same idea works for a work queue: shed load when the time spent waiting grows, not when a count is reached.
- Bounded queues give backpressure: a full queue makes the producer wait or fail.
- Little's Law ties queue length, arrival rate and waiting time together. See {% include xref.html url="/programming/performance-models.html#2-littles-law" text="Five models of performance" %}.

## 7. Owning the scheduler to test

- If you own the scheduler, the clock and the I/O, an interleaving is just a seed. Run a seed, and the same bug happens every time.
- FoundationDB built its database inside a deterministic simulator from the start (Will Wilson, Strange Loop 2014). TigerBeetle's VOPR does the same. Antithesis sells it for any program, by making a whole VM deterministic.
- In Rust: `loom` explores the interleavings of a concurrent data structure, under the C11 memory model. `turmoil` and `madsim` simulate networks and time for async code.
- Go's `testing/synctest` runs goroutines in a bubble with a fake clock.
- Effect's `TestClock` does the same for fibers. This is a payoff of owning `R`: the clock is a service, so a test can swap it.

## Open questions

- Does Go's single scheduler really leave AQM as the only lever between pools, or do `GOMAXPROCS`, `runtime.LockOSThread` and separate processes count?
- The Goldilocks FFT benchmark: find a Rust implementation to compare against, or write one.
- Check the Tokio budget's size and where it applies.
- Check `testing/synctest`'s status by Go version.

## References

https://arxiv.org/pdf/2511.01860
https://scispace.com/pdf/the-virtualization-spectrum-from-hyperthreads-to-grids-3sr932bl5h.pdf

- Tokio, ["Making the Tokio scheduler 10x faster"](https://tokio.rs/blog/2019-10-scheduler), 2019
- Ardan Labs, ["Scheduling in Go, Part I"](https://www.ardanlabs.com/blog/2018/08/scheduling-in-go-part1.html), 2018
- Russ Cox, ["Coroutines for Go"](https://research.swtch.com/coro), 2023
- Bytecode Alliance, ["WASI 0.3"](https://bytecodealliance.org/articles/WASI-0.3), 2026
- [Component Model async design](https://component-model.bytecodealliance.org/design/async.html)
- Phipps-Costin et al., ["Continuing WebAssembly with Effect Handlers"](https://arxiv.org/pdf/2308.08347), OOPSLA 2023
- Nichols and Jacobson, ["Controlling Queue Delay"](https://queue.acm.org/detail.cfm?id=2209336), ACM Queue 2012
- Will Wilson, "Testing Distributed Systems w/ Deterministic Simulation," Strange Loop 2014
