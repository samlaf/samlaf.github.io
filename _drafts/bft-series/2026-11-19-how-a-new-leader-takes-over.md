---
title:  "How a new leader takes over"
series: "BFT consensus, Part 2"
series_url: "/blockchain/bft-series-intro.html"
category: blockchain
date:   2026-11-19
---

> This is Part 2 of a four-part [series on BFT consensus](/blockchain/bft-series-intro.html).
>
> 1. **[Equivocation in space and time](/blockchain/equivocation-in-space-and-time.html)** — *the fault*: why Byzantine thresholds sit at one third and four fifths, and how votes, disks, signatures, and trusted counters stop a node from telling two stories.
> 2. **How a new leader takes over** — *the leader*: how a new leader learns what the old one may have decided, by finding the lock (PBFT, Tendermint) or by proving that nothing was decided (Simplex).
> 3. **[Many proposers](/blockchain/many-proposers.html)** — *the data*: letting every node propose at once, by covering slots (MCP, BigDipper) or by picking anchors in a DAG (Bullshark, Mysticeti).
> 4. **[Ordering without executing](/blockchain/ordering-without-executing.html)** — *the state*: whether replicas agree on the transactions or on the state they produce, and why blockchains sign a state root.

<!-- STUB. Outline and notes only; prose to come. Notes come from the hackmd draft "Simplex". -->

Working title.

**Thesis:** every leader-based protocol must answer one question: how does a new leader take over without undoing a decision the old one may have made? Each protocol is a different answer. Two choices sort them:

- **Strong or weak certificates.** Does a certificate lock future leaders into respecting it (PBFT, Tendermint, Raft)? Or can a future leader override it with a proof that nothing was decided (Simplex)?
- **When to advance.** Does a node move to the next view on finalization (PBFT, Tendermint, Raft) or on a certificate (Simplex, chained HotStuff)? Advancing on a certificate allows pipelining, but weakens what a certificate means.

The tradeoff is roughly "faster finalization, weaker signals along the way" against "slower recovery, stronger signals along the way."

**Scope:** [Agreeing while machines fail](/programming/agreeing-while-machines-fail.html) owns the crash-tolerant leader axis, Raft's election rule, and Flexible Paxos; link to it. Part 1 owns the quorum math (why n ≥ 3f + 1); this post uses it.

## 1. The question every protocol answers

- The new leader's danger: some honest node may hold a certificate the leader hasn't seen.
- Two ways out: find the lock (collect state from n − f nodes, or wait long enough to hear from all honest ones), or prove that no lock exists.

## 2. Comparison

| Protocol        | View change                             | Cert meaning                 | When advance view?      |
| --------------- | --------------------------------------- | ---------------------------- | ----------------------- |
| **PBFT**        | Heavy (find the lock)                   | Strong lock                  | On finalization         |
| **HotStuff**    | Light (lock = 1 cert)                   | Strong lock (after 2 rounds) | On cert (pipelined)     |
| **Tendermint**  | Normal msg (rotate leader)              | Strong lock                  | On finalization         |
| **Simplex**     | Normal msg (= no-decision proof)        | Weak (overridable w/ proof)  | On cert (pipelined)     |
| **Raft**        | Election (leader completeness)          | Strong (Leader Completeness) | On commit               |
| **CFT Simplex** | Dummy block votes (= no-decision proof) | Weak (proposal alone)        | On proposal (pipelined) |

![Lineage of leader-based protocols: PBFT to HotStuff and Tendermint, then to chained HotStuff and Simplex, with Raft and CFT Simplex as crash-tolerant analogs](/assets/how-a-new-leader-takes-over/protocol-lineage.png)

## 3. PBFT and Simplex lines of work

![The PBFT and Simplex lines of work, and the fast-path protocols built on each](/assets/how-a-new-leader-takes-over/pbft-and-simplex-lines-of-work.png)

![PBFT/Tendermint style vs Simplex style: time per faulty leader, certificate strength, view-change complexity, proposal size](/assets/how-a-new-leader-takes-over/pbft-vs-simplex-tradeoffs.png)

## 4. Simplex in detail

- Tendermint's new leader waits 2Δ before proposing, to hear which certificates honest nodes hold. Otherwise an honest node might hold a higher certificate than the leader knows, and safety could break.
- Simplex skips the wait. If n − f nodes vote for the dummy block in a view, then by quorum intersection no block was finalized in that view: the finalize voters and the dummy voters would have to share an honest node, and an honest node does only one. So the timeout votes are themselves the proof of what didn't happen, and the new leader proposes right away on its highest notarized chain.

The protocol as an IO automaton (after Lynch, *Distributed Algorithms*, 1996). Keep as notes; the post will need far less.

```
Parameters:
  n           — number of players
  f < n/3     — max Byzantine faults
  Δ           — timeout parameter (conservative upper bound on δ)
  L : ℕ → [n] — leader function, L(h) = H*(h) mod n
  H           — collision-resistant hash function

AUTOMATON  SimplexPlayer(i)        — one per player i ∈ [n]

SIGNATURE
  Input:
    receive(⟨propose, h, b₀…bₕ⟩, from j)
    receive(⟨vote, h, b⟩, from j)
    receive(⟨finalize, h⟩, from j)
    timeout(h)                          — local timer T_h fires
  Output:
    send(⟨propose, h, b₀…bₕ⟩, to all)
    send(⟨vote, h, b⟩, to all)
    send(⟨finalize, h⟩, to all)
    output(LOG)                         — finalized log to client
  Internal:
    enter_iteration(h)
    start_timer(h, 3Δ)
    cancel_timer(h)

STATE
  iter         : ℕ           := 1          — current iteration
  voted[h]     : Bool        := false      — have I voted in iter h?
  timer_set[h] : Bool        := false      — is T_h active?
  votes[h][b]  : Set⟨player⟩ := ∅          — vote sigs collected per (h,b)
  fin_msgs[h]  : Set⟨player⟩ := ∅          — finalize sigs collected per h
  notarized    : Set⟨Block⟩  := {genesis}  — blocks I consider notarized
  finalized    : Set⟨ℕ⟩      := ∅          — iterations I consider finalized
  LOG          : List⟨Block⟩ := []         — finalized output log

Derived predicates:
  is_notarized(h, b) ≡ |votes[h][b]| ≥ 2n/3
  is_finalized(h)    ≡ |fin_msgs[h]| ≥ 2n/3
  notarized_chain(h) ≡ ∃ chain b₀…bₕ : ∀k ≤ h, bₖ ∈ notarized
  dummy(h)           ≡ (h, ⊥, ⊥)

TRANSITIONS

── T1: ENTER ITERATION
  enter_iteration(h)
    Pre:  iter = h − 1
          notarized_chain(h − 1)
    Eff:  iter := h
          voted[h] := false
          start timer T_h for 3Δ seconds
          timer_set[h] := true

── T2: LEADER PROPOSE
  send(⟨propose, h, b₀…bₕ⟩, to all)
    Pre:  i = L(h)
          iter = h
          b₀…bₕ₋₁ is a notarized chain of length h−1
          bₕ = (h, H(b₀…bₕ₋₁), txs)
          txs includes all unseen transactions
    Eff:  (none beyond message send)

── T3: VOTE ON PROPOSAL
  receive(⟨propose, h, b₀…bₕ⟩, from L(h))
    Pre:  iter = h
          voted[h] = false
          verify_sig(L(h), msg)
          bₕ is well-formed: bₕ = (h, H(b₀…bₕ₋₁), txs)
          b₀…bₕ₋₁ is a notarized chain in my view
    Eff:  voted[h] := true
          send(⟨vote, h, bₕ⟩, to all)

── T4: TIMEOUT — VOTE FOR DUMMY
  timeout(h)
    Pre:  iter = h
          timer_set[h] = true
    Eff:  timer_set[h] := false
          send(⟨vote, h, dummy(h)⟩, to all)

── T5: COLLECT VOTE
  receive(⟨vote, h, b⟩, from j)
    Pre:  verify_sig(j, msg)
    Eff:  votes[h][b] := votes[h][b] ∪ {j}
          if is_notarized(h, b) then
              notarized := notarized ∪ {b}

── T6: ADVANCE ITERATION (+ maybe SEND FINALIZE)
  — triggered whenever notarized_chain(h) becomes true, while iter = h
    Pre:  iter = h
          notarized_chain(h)
    Eff:  if timer_set[h] then          — timer hasn't fired yet
              cancel_timer(h)
              timer_set[h] := false
              send(⟨finalize, h⟩, to all)
          send my notarized chain of length h to all
          iter := h + 1
          start timer T_{h+1} for 3Δ seconds
          timer_set[h+1] := true

── T7: COLLECT FINALIZE
  receive(⟨finalize, h⟩, from j)
    Pre:  verify_sig(j, msg)
    Eff:  fin_msgs[h] := fin_msgs[h] ∪ {j}
          if is_finalized(h) then
              finalized := finalized ∪ {h}

── T8: OUTPUT FINALIZED LOG
  output(LOG)
    Pre:  ∃ h ∈ finalized :
            notarized_chain(h) with concrete blocks b₀…bₕ
            LOG can be extended with txs from b₀…bₕ
    Eff:  LOG := extract_transactions(b₀…bₕ)
```

## 5. Aside: which protocol is the Raft of BFT?

At most a footnote; the thesis doesn't depend on it.

- Simplex as the Raft of BFT: Raft makes committed entries implicit in who can be elected (the election rule). Simplex makes non-commitment implicit in the timeout votes. Both encode what the new leader needs into the step that changes leaders, instead of running a separate discovery protocol.
- Another reading: Raft is to Tendermint as CFT Simplex is to BFT Simplex.
- Another reading: PBFT is the Raft of BFT. PBFT and VR share an author (Liskov), so PBFT ↔ VR may be the cleaner parallel.
- Flexible Paxos frames Raft as replication quorums intersecting election quorums ([Jack Vanlightly](https://jack-vanlightly.com/blog/2022/6/9/applying-flexible-paxos-to-raft)). Agreement Part 4 already covers this.

  ![Flexible Paxos applied to Raft: replication and election quorum sizes for a 5-node cluster](/assets/how-a-new-leader-takes-over/flexible-paxos-raft-quorums.png)

Arguments against Raft, in case one is needed (Agreement Part 4 already cites Miller):

- <https://transactional.blog/talk/enough-with-all-the-raft>
- <https://decentralizedthoughts.github.io/2020-12-12-raft-liveness-full-omission/>
- <https://arxiv.org/abs/2004.05074>
- <https://news.ycombinator.com/item?id=43285211>

## 6. Bedrock's design space, on these axes

[The Bedrock of Byzantine Fault Tolerance](https://www.usenix.org/conference/nsdi24/presentation/amiri) (Amiri et al., NSDI 2024) maps BFT protocols onto design dimensions and "design choices" that turn one protocol into another.

![Table of BFT protocols by node count, topology, authentication, timers, strategy, phases, and view change](/assets/how-a-new-leader-takes-over/bft-design-space-table.png)

- **Bedrock's P3 (view change) is this post's "how often".** A stable leader (PBFT, Zyzzyva, PoE, SBFT, CheapBFT, FaB, Prime, Kauri, FLB, FTB) is replaced only when suspected faulty, so its view change can be heavy. A rotating leader (HotStuff, Tendermint, Themis) hands over every view, so handover must be cheap. Q/U has no leader at all.
- **Bedrock's two rotation choices are this post's two ways to find the lock.**
  - Design Choice 3 (HotStuff): add a phase to the ordering stage, so the new leader already knows the system's state. That is the extra round that makes a single certificate a lock.
  - Design Choice 4 (Tendermint, Casper): add no phase, but have the new leader wait Δ to hear the highest lock. Bedrock calls this non-responsive.
- **The Simplex answer is missing.** Every leader-based protocol in the table keeps strong locks. None lets timeout votes prove that nothing was decided, so Simplex would be a third rotation choice: no extra phase, no Δ wait, but weak certificates.
- **Most of Bedrock's other columns are fast paths.** Optimistic vs pessimistic strategy, phase counts, and 5f + 1 nodes are the quorum axis of [Agreeing while machines fail](/programming/agreeing-while-machines-fail.html) and Part 1's "Paying in replicas". They change how fast the common case commits, not how a new leader takes over.
