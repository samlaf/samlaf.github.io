---
title:  "Why pure dataflow lost"
category: programming
---

<!-- OUTLINE. Headings and notes only; prose to come. -->

Pure dataflow processors promised to get rid of the program counter: an instruction fires as soon as its inputs arrive, so the hardware uncovers all the parallelism in a program by itself. Dennis's static dataflow (1970s) and the tagged-token machines at MIT and Manchester (1980s) built that vision. None of them replaced the von Neumann core.

What won was dataflow limited along one of two axes. Out-of-order cores kept the program counter and ran dynamic dataflow inside a small instruction window. Systolic arrays and TPUs kept the whole graph and froze its schedule into the wiring and the clock. The top-right corner—whole-program, dynamic dataflow—stayed empty.

The same split shows up in software whenever a system builds a computation graph: build systems (Make vs. Shake), incremental computation (`map` vs. `bind`), and LLM agents (static plan-then-execute vs. ReAct loops). Fixing the graph ahead of time buys efficiency and safety; letting runtime data reshape it buys generality, at a real cost in machinery and trust.

**Scope:** {% include xref.html url="/programming/control-data-or-demand.html" text="Control, data or demand" %} covers the broader split between control-driven, data-driven and demand-driven execution, plus push vs. pull across boundaries. {% include xref.html url="/programming/incremental-computation.html#static-and-dynamic-graphs" text="Incremental computation" %} owns applicative vs. monadic graphs in build systems and incremental engines. {% include xref.html url="/programming/what-agents-change.html#data-becomes-executable" text="What agents change" %} owns the agent security defense map.

- [Two axes: scope and schedule](#two-axes-scope-and-schedule)
- [Out-of-order vs. systolic arrays](#out-of-order-vs-systolic-arrays)
- [Why the top-right corner stayed empty](#why-the-top-right-corner-stayed-empty)
- [The same split in software](#the-same-split-in-software)
- [When data picks the next step](#when-data-picks-the-next-step)
- [Open questions](#open-questions)
- [References](#references)

## Two axes: scope and schedule

- Two refinements of data-driven execution: how much of the program runs as a graph (none, a window, or all of it), and whether the firing order is fixed before the run (static) or found during it (dynamic).
- Pure dataflow, all of it and dynamic, stayed niche. What won was dataflow limited one way or the other:
  - **Limited in scope:** an out-of-order core keeps the program counter and runs dataflow inside a window of a few hundred instructions (Tomasulo, 1967). TRIPS/EDGE runs dataflow inside blocks of up to 128 instructions, and passes values between blocks through registers and memory.
    - The limit was a design choice, made while the pure machines were still being built. Patt, Hwu and Shebanow's HPS (1985) defined itself against Dennis and Arvind: "unlike classical data flow machines, only a small subset of the entire program is in the HPS microengine at any one time." Its parallelism "is limited in scope; ergo, the term 'restricted data flow.'" The paper uses the article's own word for the axis.
    - HPS links Tomasulo to today's cores. It decoded each instruction into micro-ops, merged them into the window's graph with "a generalized Tomasulo algorithm", and retired them in program order. The 2016 retrospective says the industry adopted all of this starting with the Pentium Pro (1995).
  - **Limited in timing:** a systolic array (Kung and Leiserson, 1978) is the graph as wiring. Kung's picture is a heartbeat: data pulses through the cells "in a rhythmic fashion". Every value moves one step per clock, on a schedule fixed in advance, with no readiness checks. Google's TPU (deployed 2015, ISCA 2017) has a weight-stationary systolic matrix unit, and a host CPU sends it instructions.
  - **Between the two:** TRIPS calls its split "static placement, dynamic issue": the compiler decides where each instruction sits, and an instruction fires when its operands arrive. CGRAs map the graph onto the fabric at compile time, and most schedule it there too. Cerebras routes statically, but its data tasks fire when a wavelet arrives.
- "Static" means three different things in this literature, and the map must not mix them:
  1. **Static shape:** the dependency graph's topology is fixed ahead of time (Cerebras, TRIPS, SQL views, Make).
  2. **Static schedule:** the exact firing cycle of every operation is fixed ahead of time (systolic arrays, VLIW).
  3. **Dennis's "static dataflow":** at most one token per arc at a time (no re-entrant loop tags), with firing still decided dynamically at runtime.

![A map of processor designs. The horizontal axis is when the firing order is decided: on the left the compiler or the wiring decides, in the middle the compiler places and the hardware fires, on the right the hardware decides at runtime. The vertical axis is how much of the program runs as a graph: control flow with a program counter in order, a window inside a core with a program counter, or the whole graph with no program counter. Control flow: VLIW (1980s, compiler fills every slot) on the left, the in-order pipeline (1960s, stalls on hazards) left of centre, GPU SIMT (2006, a scoreboard picks a ready warp) on the right. Window: TRIPS/EDGE (2000s) in the middle, out-of-order superscalar (Tomasulo 1967, mainstream in the 1990s) on the right. Whole graph: systolic arrays and the TPU on the left, CGRAs left of centre, Cerebras (2019, static routes, fires on arrival) in the middle, Dennis's static dataflow (1970s) and tagged-token dataflow (1980s, MIT and Manchester) on the right. The widely used designs are systolic arrays, the out-of-order superscalar, the in-order pipeline, VLIW and GPUs; the rest are niche or research](/assets/why-pure-dataflow-lost/dataflow-map.svg)

- The widely used designs sit in two places: on the left of the whole-graph row, and anywhere in the rows that keep a program counter. Nothing widely used sits at the top right.

## Out-of-order vs. systolic arrays

![Two panels. Top, an out-of-order core, dynamic dataflow in a window: four instructions wait in the window. mul r1, r2, r3 and ld r6, [r7] are ready and go to the scheduler, which issues what is ready to execution units that finish in any order. add r4, r1, r5 waits for r1, and sub r8, r4, r6 waits for r4 and r6. Results come back and wake the waiting instructions, and a reorder buffer retires them in program order, so the program still looks sequential. Bottom, a systolic array, static dataflow in the wiring: a three-by-three grid of cells holding weights w11 to w33. Inputs x1 to x3 step right along the rows, partial sums step down the columns, and each column's output yj adds up x1·w1j + x2·w2j + x3·w3j. Weights stay put, each row starts one clock later, everything moves one step per clock, and nothing checks readiness](/assets/why-pure-dataflow-lost/ooo-vs-systolic.svg)

- The out-of-order core spends hardware every cycle asking which instructions are ready, so it runs any code. The systolic array never asks: the compiler and the wiring already decided where each value is on each clock. That buys far more arithmetic per transistor and per watt, but only for work shaped like a matrix multiply.

## Why the top-right corner stayed empty

- **Most of the parallelism is local.** HPS chose a window because its authors found the parallelism in sequential programs "highly localized": "by restricting the active instruction window, we can exploit almost all of the inherent parallelism in the program while incurring very little of the synchronization costs which would be needed to keep the entire program around as a total data flow graph." Looking back in 2016, they add that pure dataflow made it hard to save state on an interrupt, to debug programs, and to verify hardware.
- **The window can't grow into the whole program.** Each cycle, finished results must wake the instructions waiting on them, and the scheduler must pick which ready ones to issue. Palacharla, Jouppi and Smith (1997) found that this logic, together with the bypass network that forwards results, is "likely to be the most critical in the future". Wakeup delay grows quadratically with window size, select delay grows with its logarithm, and bypass delay grows quadratically with issue width. Wider issue needs a bigger window, so both grow at once. They measured only delay, not power or area. So the corner is hard to reach from below too: the out-of-order core can't scale up into it.
- **Token-matching overhead.** Associative matching stores for tagged tokens burned area, power and latency on every single operation—even for straight-line code where a program counter already knows what runs next for free.
- **Mutable state and memory aliasing.** Pure dataflow fits functional programs over immutable values (I-structures in MIT dataflow). Real programs mutate arrays and chase pointers; keeping sequential memory semantics is much easier inside a bounded reorder buffer.
- **Locality and caches.** A sequential thread keeps its working set warm in registers and L1. Fine-grained dataflow tokens scatter work across the machine unless coarsened back into threads (which is how dataflow evolved into multithreaded architectures like Monsoon and Tera/MTA).
- **Control flow, speculation and exceptions.** Branch prediction and precise exceptions are straightforward when instructions retire in program order; rolling back arbitrary graphs of in-flight tokens is hard.
- **Software ecosystem.** Compilers and binaries already target a sequential ISA. Out-of-order execution won because it sped up existing sequential binaries without changing the programming model. Register renaming makes that possible: it gives each register write a fresh physical register, so false dependencies (write-after-read, write-after-write) disappear. In Smith and Sohi's words, instructions in the window "are no longer represented in sequential order, but are partially ordered by their true data dependences", and are "put back into sequential program order as they are retired" (1995). The ISA stays sequential, and the hardware rebuilds the graph for a window as the program runs. Systolic arrays won decades later, once ML workloads made a single fixed-shape kernel (matrix multiply) worth a dedicated accelerator.

## The same split in software

- {% include xref.html url="/programming/incremental-computation.html#static-and-dynamic-graphs" text="Incremental computation" %} has the shape split for software: an applicative build task declares its inputs first (Make, SQL views), and a monadic one picks its next input from a value it read (Excel, Shake, Incremental's `bind`, Build Systems à la Carte).
- Static graphs let the system schedule, fuse, optimize and cache everything up front. Dynamic graphs handle data-dependent control flow, at the price of discovering dependencies only by running the code.

## When data picks the next step

- The dynamic end also has a security cost. When runtime data decides what runs next, untrusted data can pick the instruction.
- LLM agents show the range. CaMeL and plan-then-execute fix the plan before any untrusted data arrives: an applicative graph. A ReAct loop lets each tool result pick the next call: fully monadic. FIDES sits between: it replans, but hides untrusted results in variables so they don't taint its context.
- One paragraph only. {% include xref.html url="/programming/what-agents-change.html#data-becomes-executable" text="What agents change" %} owns the defense map and the patterns.

## Open questions

- Keep this as a standalone hardware/architecture post ("Why pure dataflow lost"), or widen it into a `design-tradeoffs` post on *static vs. dynamic schedules and graphs* (pairing hardware schedules with build systems, query plans, ahead-of-time vs. JIT compilation, and agent plans)?

## References

- P. Treleaven, D. Brownbridge, R. Hopkins, [*Data-driven and demand-driven computer architecture*](https://doi.org/10.1145/356869.356873), ACM Computing Surveys, 1982.
- J. Dennis, D. Misunas, *A preliminary architecture for a basic data-flow processor*, Symposium on Computer Architecture, 1975.
- J. Gurd, C. Kirkham, I. Watson, [*The Manchester prototype dataflow computer*](https://doi.org/10.1145/2465.2468), CACM 28(1), 1985.
- Arvind, R. Nikhil, *Executing a program on the MIT Tagged-Token Dataflow Architecture*, IEEE Transactions on Computers 39(3), 1990.
- R. Tomasulo, *An efficient algorithm for exploiting multiple arithmetic units*, IBM Journal, 1967.
- Y. Patt, W. Hwu, M. Shebanow, *HPS, a new microarchitecture: rationale and introduction*, MICRO-18, 1985. See also Y. Patt, S. Melvin, W. Hwu, M. Shebanow, *Critical issues regarding HPS, a high performance microarchitecture*, MICRO-18, 1985.
- Y. Patt, W. Hwu, S. Melvin, M. Shebanow, *HPS papers: a retrospective*, IEEE Micro 36(4), 2016.
- J. E. Smith, G. Sohi, [*The microarchitecture of superscalar processors*](https://doi.org/10.1109/5.476078), Proceedings of the IEEE 83(12), 1995.
- S. Palacharla, N. Jouppi, J. E. Smith, *Complexity-effective superscalar processors*, ISCA, 1997.
- H. T. Kung, C. Leiserson, [*Systolic arrays (for VLSI)*](https://www.eecs.harvard.edu/htk/static/files/1978-cmu-cs-report-kung-leiserson.pdf), CMU-CS-79-103, April 1978. H. T. Kung, *Why systolic architectures?*, IEEE Computer 15(1), 1982.
- B. Lin et al., [*Static placement, dynamic issue (SPDI) scheduling for EDGE architectures*](https://www.cs.utexas.edu/~lin/papers/pact04.pdf), PACT, 2004.
- N. Jouppi et al., [*In-datacenter performance analysis of a Tensor Processing Unit*](https://arxiv.org/abs/1704.04760), ISCA, 2017.
- D. Burger et al., *Scaling to the end of silicon with EDGE architectures*, IEEE Computer, 2004. See also the [TRIPS evaluation](https://www.cs.utexas.edu/~skeckler/pubs/asplos09.pdf), ASPLOS, 2009.
- Cerebras, [Computing with Cerebras](https://sdk.cerebras.ai/computing-with-cerebras) (SDK docs).
- A. Mokhov, N. Mitchell, S. Peyton Jones, *Build systems à la carte*, ICFP, 2018.
- E. Debenedetti et al., [*Defeating prompt injections by design*](https://arxiv.org/abs/2503.18813) (CaMeL), 2025.
- M. Costa, B. Köpf et al., [*Securing AI agents with information-flow control*](https://arxiv.org/abs/2505.23643) (FIDES), 2025.
- L. Beurer-Kellner et al., [*Design patterns for securing LLM agents against prompt injections*](https://arxiv.org/abs/2506.08837), 2025.
