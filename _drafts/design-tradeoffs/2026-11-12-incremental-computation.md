---
title:  "Incremental computation"
series: design-tradeoffs
category: programming
---

- [Redo only what changed](#redo-only-what-changed)
- [Push and pull](#push-and-pull)
- [Push is pull in continuation-passing style](#push-is-pull-in-continuation-passing-style)
- [Static and dynamic graphs](#static-and-dynamic-graphs)
- [Glitches](#glitches)
- [Where FRP fits](#where-frp-fits)
- [The systems side by side](#the-systems-side-by-side)
- [References](#references)

## Redo only what changed

A program computes an output from inputs. When one input changes, redo only the work that depends on it. Make does this for files, a spreadsheet for cells, a UI framework for the screen, and a database for materialized views. [Rado Kirov's series][kirov-1] works through the problem from first principles, and this post follows its path:

1. Push or pull: does a change announce itself, or does a reader ask?
2. Push is pull rewritten in continuation-passing style.
3. Static or dynamic graphs: is the dependency graph known before the program runs?
4. Glitches: what a reader sees while a change is still spreading.

Butler Lampson's [*Hints and Principles for Computer System Design*][lampson] lists this choice as one of its oppositions: *recompute ↔ adjust*, with the slogan "Take small steps." Recomputing is simple and always right. Adjusting is fast, but only if the system knows what changed.

Databases know, because they keep their state in two forms. Lampson calls them *being*, the current values, and *becoming*, the log of changes that produced them. He goes further: "Being (the values of the variables) is just a cache." A view that reads the log gets each change as a value it can add or subtract. General systems keep only being. They know which input changed, but not how, so they rerun each affected node in full and compare its old and new output to decide whether to go on. {% include xref.html url="/programming/derived-data.html" text="Derived data" %} covers the database side.

## Push and pull

Kirov's test is the type signature. In a pull-based API, methods look like `(...): T`: you ask for a value and get it back. In a push-based API, they look like `((x: T) => ...): ...`: you hand over a function, and the system calls it when a value is ready.

- **Pull** is demand-driven. Nothing runs until someone reads the output. Then the system walks back through the inputs and recomputes what is out of date. Make works this way: you ask for a target. [Adapton][adapton] is the research system built around demand.
- **Push** is data-driven. A change to an input travels forward, and each node that depends on it runs again. Jane Street's [Incremental][js-incremental] works this way: you set inputs, call `stabilize`, and changes flow forward to the outputs.

Most real systems mix the two:

- **Signals.** The [TC39 Signals proposal][tc39-signals], like Solid and Preact, pushes a "dirty" mark forward on a write, and recomputes lazily on a read: "Computed Signals are lazy, i.e., pull-based".
- **Push-pull FRP.** [Elliott's 2009 paper][push-pull-frp] splits a behavior into a discrete part, "reactive values", and a continuous part, "time functions". Reactive values are evaluated by push, "leaving pull for time functions".
- **Noria and Readyset.** Writes push changes forward through the dataflow graph. A miss pulls a result back with an "upquery". {% include xref.html url="/programming/db-caches.html#query-results-readyset" text="Database caches" %} covers the cache side.

The same split runs through iterators, query engines, interrupts and gossip. {% include xref.html url="/programming/control-data-or-demand.html" text="Control, data or demand" %} covers it across the field, and the pattern behind these mixes: push a small signal, pull the data.

## Push is pull in continuation-passing style

The push signature `((x: T) => ...)` is a continuation: a function that stands for "the rest of the program". Rewrite a pull computation in continuation-passing style (CPS), so it calls the rest of the program with each value instead of returning it, and you get a push computation. Erik Meijer's duality between iterables and observables makes the same observation for collections. So CPS is the program transformation, and push-based reactivity is the runtime structure it produces. {% include xref.html url="/programming/control-data-or-demand.html#the-two-are-duals" text="Control, data or demand" %} follows the duality outside incremental computation.

This matters for incremental computation, because incrementality is about rerunning or skipping the rest of the computation when one input changes. CPS turns the rest of the computation into a value you can store, memoize, and call again.

Kirov's example computes `sqrt(x² + y²)` as four operations: `op1 = square(x)`, `op2 = square(y)`, `op3 = op1 + op2`, and `op4 = sqrt(op3)`. He rewrites it into a CPS-like form, and then memoizes each continuation. The naive version has a bug: "as soon as `op1` is the same as before we will skip to the end, ignoring any change to `op2`." The fix is to memoize `op3`'s two inputs together. A continuation captures the rest of the program, but a node with two inputs depends on both, and the memo must too.

The same idea runs through the research systems:

- **Self-adjusting computation.** In [Acar, Blelloch and Harper's adaptive functional programming][afp], reading a changeable value takes a closure: `read(m, fn v => ...)`. The runtime records each reader in a dynamic dependence graph. When `m` changes, change propagation re-runs just that reader, not the whole program. Jane Street's Incremental is [based on this work][js-incremental-blog].
- **Build systems.** [Build Systems à la Carte][bsalc] calls one of its schedulers "suspending": a task that needs a dependency pauses while the dependency builds. The paper notes that suspending "can be done with cheap green threads and blocking (the original approach of Shake) or using continuation-passing style [...] (what Shake currently does)."

## Static and dynamic graphs

In Incremental, `map` and `map2` connect a node to inputs fixed when you build the graph. `bind` is different. Whenever its input changes, it calls a function that returns a new node, "possibly with an arbitrary DAG below it". So a value can decide which part of the graph exists.

[Build Systems à la Carte][bsalc] names the same split. An applicative task declares its dependencies before it runs, so the graph is static, as in Make. A monadic task can read one value and then decide what to depend on next, so the graph is dynamic, as in Excel and Shake. A dynamic graph is more expressive, but the system learns the dependencies only by running the task. That makes it harder to stay minimal and rebuild nothing extra.

A SQL view sits on the static side: the dataflow graph is fixed when you create the view.

## Glitches

Take Kirov's graph again. `op3` reads both `op1` and `op2`. Suppose `x` and `y` change together. A naive push runs `op1`, then `op3`, then `op4`, and only then `op2`, `op3`, and `op4` again. For a moment, `op4` holds a value computed from the new `x` and the old `y`, a state no input ever had. That transient value is a glitch. Kirov's push version notes that "the two input updates can arrive at different times", and keeps state in `op3` to cope.

Each family of systems fixes glitches its own way:

- **Heights.** Incremental gives each node a height greater than all its inputs, and `stabilize` visits nodes "in non-decreasing order of 'height'". A node runs only after every input has settled.
- **Lazy pulls.** Signals recompute on read, after the write has marked everything dirty. The TC39 proposal calls its computation "glitch-free".
- **Timestamps.** Differential Dataflow labels every update with a logical time, and a reader can wait until no more input can arrive for a time. {% include xref.html url="/programming/derived-data.html#glitches" text="Derived data" %} covers this database-scale version.

## Where FRP fits

Functional reactive programming started as a semantics, not as an implementation technique. In [Elliott and Hudak's Fran][fran] (ICFP 1997), a behavior is a value that varies over continuous time, and an event is a stream of timestamped occurrences. That definition says nothing about recomputing less. Implementations use incremental techniques to make it efficient, as push-pull FRP does.

Libraries like RxJS are reactive streams, not FRP in Elliott's sense. Kirov's view is that "reactive programming with streams can solve many problems of which incremental computation is just one of," and that "incremental computation does not need the full power of Rxjs reactive primitives." Signals are the opposite case: a small API that does incremental computation and little else.

## The systems side by side

| System | Push or pull | Graph | How it avoids glitches | How it detects a change |
| --- | --- | --- | --- | --- |
| Make | Pull | Static | Builds in dependency order | File timestamps |
| Shake | Pull, suspending | Dynamic | Builds in dependency order | Verifying traces |
| Adapton | Pull | Dynamic | Recomputes on demand | Equality |
| Incremental | Push, on `stabilize` | Static with `map`, dynamic with `bind` | Heights | Cutoff, `phys_equal` by default |
| Signals | Push dirty marks, pull values | Dynamic, tracked on each run | Lazy recomputation | Equality |

{% include xref.html url="/programming/derived-data.html#the-systems-side-by-side" text="Derived data" %} has the same table for database engines.

## References

1. [Incremental Computation, part 1][kirov-1], [part 2][kirov-2], and [part 3][kirov-3] — Rado Kirov, 2020; push and pull, CPS, memoizing continuations
2. [Build Systems à la Carte][bsalc] — Mokhov, Mitchell, Peyton Jones, ICFP 2018; applicative and monadic tasks, and the suspending scheduler
3. [Adaptive Functional Programming][afp] — Acar, Blelloch, Harper, TOPLAS 2006; modifiables, readers, and change propagation
4. [Incremental][js-incremental] and [Introducing Incremental][js-incremental-blog] — Jane Street; heights, cutoffs, and `bind`
5. [Adapton][adapton] — Hammer et al., PLDI 2014; demand-driven incremental computation
6. [JavaScript Signals proposal][tc39-signals] — TC39; lazy, glitch-free computed signals
7. [Functional Reactive Animation][fran] — Elliott and Hudak, ICFP 1997; behaviors and events
8. [Push-Pull Functional Reactive Programming][push-pull-frp] — Elliott, Haskell Symposium 2009; push for reactive values, pull for time functions
9. [Hints and Principles for Computer System Design][lampson] — Lampson, 2020; recompute ↔ adjust, being ↔ becoming

[kirov-1]: https://rkirov.github.io/posts/incremental_computation/ "Incremental Computation (part 1)"
[kirov-2]: https://rkirov.github.io/posts/incremental_computation_2 "Incremental Computation (part 2)"
[kirov-3]: https://rkirov.github.io/posts/incremental_computation_3 "Incremental Computation (part 3)"
[bsalc]: https://www.microsoft.com/en-us/research/uploads/prod/2018/03/build-systems.pdf "Build Systems à la Carte"
[afp]: https://www.cs.cmu.edu/~rwh/papers/afp/toplas06.pdf "Adaptive Functional Programming"
[js-incremental]: https://github.com/janestreet/incremental "Incremental"
[js-incremental-blog]: https://blog.janestreet.com/introducing-incremental/ "Introducing Incremental"
[adapton]: http://adapton.org/ "Adapton"
[tc39-signals]: https://github.com/tc39/proposal-signals "JavaScript Signals standard proposal"
[fran]: http://conal.net/papers/icfp97/ "Functional Reactive Animation"
[push-pull-frp]: http://conal.net/papers/push-pull-frp/ "Push-Pull Functional Reactive Programming"
[lampson]: https://arxiv.org/abs/2011.02455 "Hints and Principles for Computer System Design"
