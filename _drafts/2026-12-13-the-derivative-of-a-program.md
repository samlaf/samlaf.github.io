---
title:  "The derivative of a program"
category: programming
date: 2026-12-13
---

> A companion to {% include xref.html url="/programming/incremental-computation.html" text="Incremental computation" %} and {% include xref.html url="/programming/derived-data.html" text="Derived data" %}. Those posts ask how a system can redo only the work that a change touches. This post follows one idea from them, the derivative of a program, into automatic differentiation.

- [One question, two fields](#one-question-two-fields)
- [What counts as a change](#what-counts-as-a-change)
- [A rule per primitive, and the chain rule](#a-rule-per-primitive-and-the-chain-rule)
- [Linear, bilinear, and the rest](#linear-bilinear-and-the-rest)
- [The old input is the state](#the-old-input-is-the-state)
- [Forward and reverse](#forward-and-reverse)
- [Loops and fixpoints](#loops-and-fixpoints)
- [Functions as values](#functions-as-values)
- [One theory underneath](#one-theory-underneath)
- [Where deep learning frameworks sit](#where-deep-learning-frameworks-sit)
- [Side by side](#side-by-side)
- [References](#references)

## One question, two fields

Take a program f and an input a. The input changes by δa. What is the new output?

Automatic differentiation (AD) asks this for tiny changes to real numbers. Incremental computation asks it for finite changes to discrete data: a row inserted, a file edited. Both answer it the same way. They build a second program, the derivative f′, that takes an input and its change and returns the output's change:

f(a ⊕ δa) = f(a) ⊕ f′(a, δa)

Here ⊕ means "apply a change". In calculus, this equation holds only in the limit, as δa shrinks to zero. In incremental computation, it must hold exactly, for every change. That one difference explains most of what follows.

The two fields grew up apart. AD came from numerical analysis. Incremental computation came from databases, build systems and programming languages. Since 2014, a line of papers has shown that they share one theory. This post walks through that theory, and shows where each field uses each part of it.

## What counts as a change

Calculus has one kind of change: a vector added to a point. Programs need more kinds. [Cai et al.][ilc] (PLDI 2014) define a *change structure*: a set of values, a set of changes for each value, an operator ⊕ that applies a change, and an operator ⊖ that finds the change between two values. [Alvarez-Picallo et al.][fixing-ic] (ESOP 2019) relax this into a *change action*. Its changes form a monoid that acts on the values: you can combine two changes into one, and there is a "no change", but you may have no way to undo a change.

Some change actions:

- **Numbers and vectors.** A change is a number or a vector, and ⊕ is addition. AD lives here.
- **Z-sets.** A change is a table whose rows carry integer weights: +1 for an insert, −1 for a delete. ⊕ adds the weights. Every change can be undone, so the changes form a group. [DBSP][dbsp] lives here, as {% include xref.html url="/programming/derived-data.html#changes-you-can-add-up" text="Derived data" %} explains.
- **Insert-only sets.** A change is a set of new elements, and ⊕ is union. You can't undo an insert, so the changes form a monoid but not a group. Datalog without deletion lives here.
- **Replace.** A change is the new value, and ⊕ throws the old one away. Make sees a file this way, and a spreadsheet sees a cell this way.

Whenever you can find the change between two outputs, every function has a derivative: recompute, then compare. That is f′(a, δa) = f(a ⊕ δa) ⊖ f(a). Alvarez-Picallo et al. point out that this derivative is valid but saves no work. Jane Street's Incremental uses it at each node: rerun the node, compare the result with the old one, and stop if nothing changed. A real derivative skips the rerun.

Groups and monoids trade off. A group gives one general way to build derivatives, and DBSP's paper uses that to keep its math simple. But you first have to find a group that fits your data. Z-sets fit sets, and the DBSP paper notes that it isn't obvious what fits sorted or tree-shaped collections. A monoid fits more data, but derivatives are no longer unique. In the DBSP paper's words, Alvarez-Picallo et al. "need creativity to choose the right derivative definition, we need creativity to find the right group structure."

## A rule per primitive, and the chain rule

Nobody writes f′ by hand for a whole program. Both fields write a derivative for each primitive, then compose. The chain rule holds for change actions, just as in calculus:

(g ∘ f)′(x, δx) = g′(f(x), f′(x, δx))

So a system that knows the derivative of each primitive knows the derivative of any program built from them. [JAX][jax-autodiff] works this way. Each primitive operation has a rule for how a change passes through it, called a JVP rule (Jacobian-vector product). DBSP works this way too. Each relational operator has an incremental version, and DBSP assembles a query's incremental version from them.

DBSP uses the word "differentiation" in a second sense, which is easy to mix up with the first. Its operator D turns a stream of tables into a stream of changes: D(s)[t] = s[t] − s[t−1]. That is a difference over time. Its operator I does the reverse: it sums the changes into tables. The derivative of a query Q, in this post's sense, is Q<sup>Δ</sup> = D ∘ Q ∘ I. It turns input changes into output changes.

This compositional structure is also behind a split in Jamie Brandon's [map of incremental and streaming systems][brandon-map]. A *structured* system limits the graph to a fixed set of operators, each with a change rule, so small changes can pass through. An *unstructured* system allows any function at any node, so its only derivative is recompute-and-compare. AD frameworks are structured in this sense: a program is a graph of tensor operations, each with its rules.

## Linear, bilinear, and the rest

The cheapest primitives are linear. A linear map is its own derivative. If f(x) = Ax, then f′(x, δx) = A·δx. The old input x doesn't appear at all. DBSP proves the same for its linear operators (its Theorem 3.3): filter, projection and union are their own incremental versions. A change to the input maps straight to a change to the output.

Next come bilinear primitives, which are linear in each of two inputs. In calculus, their rule is the product rule. For matrices:

d(AB) = dA·B + A·dB

DBSP's join rule (its Theorem 3.4) has the same shape, plus one term:

Δ(a ⋈ b) = Δa ⋈ b + a ⋈ Δb + Δa ⋈ Δb

The extra term is the second-order one. Calculus drops dA·dB, because a product of two infinitesimal changes vanishes in the limit. A database can't drop Δa ⋈ Δb. If both tables gain a row and the two rows match, the join gains a row.

Then come the nonlinear primitives, each with its own rule. In AD, these are functions like `sin` and `exp`. In DBSP, the notable one is `distinct`, whose output change depends on each row's old weight.

## The old input is the state

Look again at f′(a, δa). The derivative takes the old input a as an argument. Only a linear derivative can ignore it.

So an incremental system has to keep the old input somewhere. This is why a join in DBSP or Differential Dataflow keeps an index of each input: to compute a ⋈ Δb, it still needs a. {% include xref.html url="/programming/derived-data.html#full-state-or-partial-state" text="Derived data" %} covers how much state a database keeps, and what that state costs.

AD has the same need. Forward mode computes values and changes together, so the old input is always at hand. Reverse mode runs backward after the forward pass, so the forward pass must save every value that the backward pass will need. This saved record is often called the tape, and in training it dominates memory use. Gradient checkpointing trades memory back for time: it saves fewer values and recomputes the rest. Noria's partial state makes a similar trade for a view: it evicts state, and recomputes it when a read misses.

## Forward and reverse

AD has two modes:

- **Forward mode** pushes a change from the inputs to the outputs. One pass gives the effect of one input direction on every output.
- **Reverse mode** starts from one output and works backward. One pass gives the effect of every input on that output: the gradient. A neural network has millions of weights and one loss, so training uses reverse mode.

Forward mode is change propagation, the push that {% include xref.html url="/programming/incremental-computation.html#push-and-pull" text="Incremental computation" %} describes. [Kelly, Pearlmutter and Siskind][kelly] (2016) make this literal: they evolve Cai et al.'s incremental λ-calculus into a model of forward-mode AD.

Reverse mode has no direct twin in incremental systems, which care about the new output, not about which input caused it. JAX builds reverse mode out of forward mode. It linearizes the program, keeping only the linear map from input changes to output changes. Then it transposes that map, so it runs from output to inputs. [Radul et al.][yolo] (POPL 2023) formalize this split.

The nearest database question is provenance: which input rows produced this output row, and how? [Green, Karvounarakis and Tannen][provenance] (PODS 2007) tag each row with an element of a semiring, and the tags flow through a query, much as weights do. Z-set weights are one such tag, with the integers as the semiring. Tannen is also an author of DBSP. This is an analogy, not a theorem.

<!-- Open: is there a paper that makes "provenance is reverse mode" precise? Search before publishing, or cut the analogy. -->

## Loops and fixpoints

A recursive query runs a loop until nothing changes, and the result is a fixpoint. Datalog computes a transitive closure this way. Naive evaluation recomputes every fact in every round. Semi-naive evaluation joins only the facts that are new since the last round. Semi-naive evaluation is the derivative applied inside the loop: each round does only the work that the last round's change causes.

Both theories derive it. Alvarez-Picallo et al. give the derivative of a least fixpoint, and it is itself a fixpoint, computed over changes. DBSP treats a loop's iterations as a stream and takes the incremental version of the loop body. The paper says the resulting circuit "implements semi-naïve evaluation", and that its correctness follows "as an immediate consequence" of one of DBSP's rules. Nested streams then make the whole loop incremental, across changes to its input. Differential Dataflow does the same with nested timestamps.

AD meets the same problem when a model contains a solver or an equilibrium. You can unroll the loop and differentiate each iteration, but then the tape grows with the number of iterations. The implicit function theorem gives a shortcut. If x\* = f(x\*, θ), then at the fixpoint:

dx\*/dθ = (I − ∂f/∂x)<sup>−1</sup> · ∂f/∂θ

You find the derivative by solving a linear equation, often by iterating to yet another fixpoint. [Deep equilibrium models][deq] (Bai, Kolter and Koltun, NeurIPS 2019) train this way, and their memory use doesn't grow with the number of iterations.

Both fields reach the same result: the derivative of a fixpoint is another fixpoint.

## Functions as values

Real programs pass functions around. Then a function can change too, and the derivative must say how. Cai et al. define a change to a function. They then derive the derivative of any program in a typed λ-calculus, by a source-to-source transform they call *static differentiation*.

AD went through the same step. [Pearlmutter and Siskind][lambda-backprop] (TOPLAS 2008) brought reverse mode to a functional language with first-class functions. [Elliott][essence-ad] (ICFP 2018) derives AD from a short specification, and gets algorithms that, in his words, "involve no graphs, tapes, variables, partial derivatives, or mutation."

## One theory underneath

Mathematicians have their own account of what a derivative is, one that doesn't need real numbers. [Blute, Cockett and Seely][cdc] (2009) axiomatize *Cartesian differential categories*: the laws that any differentiation operator obeys, the chain rule among them.

[Alvarez-Picallo and Ong][change-action-models] (FoSSaCS 2019) lift change actions to any Cartesian category. They show that their models arise from Cartesian differential categories, from discrete calculus on groups, and from Kleene algebra. So one framework covers the derivatives of calculus, which AD computes, and the finite differences that incremental systems compute.

DBSP's vocabulary points the same way. Its delay operator z<sup>−1</sup> and its "linear time-invariant" operators come from digital signal processing, and the paper cites a signal-processing textbook. Discrete signals and database changes turn out to obey the same calculus.

## Where deep learning frameworks sit

TensorFlow and JAX compute derivatives, but they don't run incrementally. A training step changes every weight, so there is no small change to pass along. The change is as large as the input, and each step recomputes the whole graph.

Inference does have incremental parts:

- **The KV cache.** A transformer generates one token at a time. Its causal mask means a new token never changes the outputs for earlier tokens. So the model keeps the keys and values of earlier tokens and reuses them. The cache grows with the input, like a join's index.
- **RNNs and state-space models.** These keep a fixed-size state and forget the rest. In Brandon's terms, they are streaming systems with high temporal locality. Sliding-window attention does the same.
- **The JIT cache.** `jax.jit` compiles a function again only when its input shapes or static arguments change. That is a memoized build, unstructured in Brandon's sense.

Two names can mislead. The "differential" in Differential Dataflow means differences over logical time, not gradients. The "eager" in TensorFlow's eager mode means that operations run as soon as they are called. It is not the eager-or-lazy choice of an incremental system.

## Side by side

| | Automatic differentiation | Incremental computation |
| --- | --- | --- |
| A change | A tangent vector, infinitesimal | A delta, finite: Z-set, inserted facts, new value |
| f(a ⊕ δa) = f(a) ⊕ f′(a, δa) | Holds in the limit | Holds exactly |
| Per-primitive rules | JVP and transpose rules | Incremental version of each operator |
| Linear primitives | Their own derivative | Their own incremental version |
| Bilinear primitives | Product rule, two terms | Join rule, three terms |
| The old input | Saved values (the tape) | Operator state (indexes) |
| Push forward | Forward mode | Change propagation |
| Pull back | Reverse mode | Provenance, by analogy |
| Loops | Implicit differentiation | Semi-naive evaluation, nested time |
| Higher-order programs | Pearlmutter and Siskind; Elliott | Cai et al.'s static differentiation |

## References

1. [A Theory of Changes for Higher-Order Languages][ilc] — Cai, Giarrusso, Rendel, Ostermann, PLDI 2014; change structures and static differentiation
2. [Fixing Incremental Computation: Derivatives of Fixpoints, and the Recursive Semantics of Datalog][fixing-ic] — Alvarez-Picallo, Eyers-Taylor, Peyton Jones, Ong, ESOP 2019; change actions and the derivative of a fixpoint
3. [Change Actions: Models of Generalised Differentiation][change-action-models] — Alvarez-Picallo, Ong, FoSSaCS 2019; change actions in any Cartesian category
4. [DBSP: Automatic Incremental View Maintenance for Rich Query Languages][dbsp] — Budiu, Chajed, McSherry, Ryzhyk, Tannen, VLDB 2023; Z-sets, D and I, linear and bilinear operators, semi-naive evaluation
5. [An opinionated map of incremental and streaming systems][brandon-map] — Jamie Brandon, 2021; structured and unstructured systems, temporal locality
6. [Evolving the Incremental λ Calculus into a Model of Forward Automatic Differentiation (AD)][kelly] — Kelly, Pearlmutter, Siskind, AD 2016
7. [You Only Linearize Once: Tangents Transpose to Gradients][yolo] — Radul, Paszke, Frostig, Johnson, Maclaurin, POPL 2023; reverse mode as linearize, then transpose
8. [Forward- and reverse-mode autodiff in JAX][jax-autodiff] — JAX docs; JVPs and VJPs
9. [Provenance Semirings][provenance] — Green, Karvounarakis, Tannen, PODS 2007
10. [Deep Equilibrium Models][deq] — Bai, Kolter, Koltun, NeurIPS 2019; implicit differentiation of a fixpoint
11. [Reverse-mode AD in a functional framework: Lambda the ultimate backpropagator][lambda-backprop] — Pearlmutter, Siskind, TOPLAS 2008
12. [The simple essence of automatic differentiation][essence-ad] — Elliott, ICFP 2018
13. [Cartesian differential categories][cdc] — Blute, Cockett, Seely, Theory and Applications of Categories, 2009

[ilc]: https://dl.acm.org/doi/10.1145/2594291.2594304 "A Theory of Changes for Higher-Order Languages"
[fixing-ic]: https://arxiv.org/abs/1811.06069 "Fixing Incremental Computation: Derivatives of Fixpoints, and the Recursive Semantics of Datalog"
[change-action-models]: https://arxiv.org/abs/1902.05465 "Change Actions: Models of Generalised Differentiation"
[dbsp]: https://www.vldb.org/pvldb/vol16/p1601-budiu.pdf "DBSP: Automatic Incremental View Maintenance for Rich Query Languages"
[brandon-map]: https://www.scattered-thoughts.net/writing/an-opinionated-map-of-incremental-and-streaming-systems/ "An opinionated map of incremental and streaming systems"
[kelly]: https://arxiv.org/abs/1611.03429 "Evolving the Incremental λ Calculus into a Model of Forward Automatic Differentiation (AD)"
[yolo]: https://arxiv.org/abs/2204.10923 "You Only Linearize Once: Tangents Transpose to Gradients"
[jax-autodiff]: https://docs.jax.dev/en/latest/jacobian-vector-products.html "Forward- and reverse-mode autodiff in JAX"
[provenance]: https://doi.org/10.1145/1265530.1265535 "Provenance Semirings"
[deq]: https://arxiv.org/abs/1909.01377 "Deep Equilibrium Models"
[lambda-backprop]: https://doi.org/10.1145/1330017.1330018 "Reverse-mode AD in a functional framework: Lambda the ultimate backpropagator"
[essence-ad]: http://conal.net/papers/essence-of-ad/ "The simple essence of automatic differentiation"
[cdc]: http://www.tac.mta.ca/tac/volumes/22/23/22-23abs.html "Cartesian differential categories"
