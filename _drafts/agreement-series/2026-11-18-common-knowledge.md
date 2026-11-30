---
title:  "Common knowledge"
category: programming
date: 2026-11-18
---

> A companion to the [series on agreement](/programming/agreement-series-intro.html). [Progress conditions](/programming/progress-conditions.html#3-a-crash-is-a-thread-that-never-runs-again) states this post's result in one line: perfect links still can't coordinate a simultaneous action. This post explains why, and what real systems settle for instead.

- [What TCP solves](#what-tcp-solves)
- [The knowledge ladder](#the-knowledge-ladder)
- [Knowing is a property of sets of runs](#knowing-is-a-property-of-sets-of-runs)
- [Common knowledge needs simultaneity](#common-knowledge-needs-simultaneity)
- [Weaker kinds](#weaker-kinds)
- [Where real systems sit](#where-real-systems-sit)

Two generals camp on opposite hills, with the enemy in the valley between them. If they attack together, they win. If only one attacks, it loses. They can talk only through messengers, who must cross the valley and may be caught. [Gray][gray] (1978) posed the problem: can the generals agree to attack together? They can't. No number of messengers makes it safe.

The usual reply is "but TCP works." It does, and seeing exactly what it solves is the way into [Halpern and Moses][halpern-moses] (1990). Their answer: coordinated attack needs *common knowledge*, and no real system can create it.

## What TCP solves

TCP solves delivery, not agreement. When the sender gets an ack, it learns that its message arrived. The receiver never learns that the ack arrived. It could ack the ack, but then the sender is the one left unsure.

TCP's own close shows this. The side that sends the last ACK can't know whether it arrived, so it waits in TIME_WAIT for twice the maximum segment lifetime. If the other side never got the ACK, it resends its FIN, and the waiting side acks again. TIME_WAIT doesn't settle the question. It is a timer that says "if no FIN came back by now, assume the ACK got through."

Protocols live with this. Instead of acking acks, they let the next message say it. A Raft follower learns that an entry committed from the `leaderCommit` field of the leader's next AppendEntries. Both sides agreed on the protocol in advance, so a later message tells the receiver what the earlier one achieved.

## The knowledge ladder

Messages climb a ladder of knowledge. Halpern and Moses put distributed knowledge at the bottom and common knowledge at the top:

| Rung | Written | Means | Reached by |
| --- | --- | --- | --- |
| Distributed knowledge | Dφ | the group could work out φ by pooling what its members know, though no single member knows it yet | nothing: it holds before anyone talks |
| Someone knows | K<sub>i</sub>φ | φ follows from process *i*'s local state | one delivered message |
| Everyone knows | Eφ | every process knows φ | a delivered message to each process |
| Everyone knows that everyone knows, k levels deep | E<sup>k</sup>φ | E applied k times. A sender that gets an ack knows that the receiver knows (E²). A receiver that gets an ack of its ack knows one level more. | k rounds of delivered messages: acks, then acks of acks |
| Common knowledge | Cφ | E<sup>k</sup>φ for every k: φ ∧ Eφ ∧ E²φ ∧ … | no finite exchange. Only simultaneity, [below](#common-knowledge-needs-simultaneity). |

Each rung costs at least one more round of delivered messages, so no finite exchange reaches the top. That is the intuition behind two generals. The proof is cleaner, and it needs one more idea.

## Knowing is a property of sets of runs

Halpern and Moses define knowledge over the whole system: every run it could produce. At each point of each run, a process has a *view*, its local state. Two points look the same to a process if its view is the same at both. A process knows φ if φ holds at every point that looks the same to it as the current one.

So "*i* knows φ" is not a fact about the run you are in. It is a fact about every run that *i* can't tell apart from it. That is the defining shape of a *hyperproperty*: a rule judged on a set of runs, not on one. The [Hyperproperties](/programming/hyperproperties.html#one-run-or-several) epilogue lays out that class, and knowledge sits squarely in it.

The two-generals proof is an argument about sets of runs. Take any run, and remove the last message that was delivered. The process that sent it can't tell the two runs apart, so anything that was common knowledge in one is common knowledge in the other. Repeat until no message is left. Halpern and Moses's Theorem 5 is the result: when delivery isn't guaranteed, a fact is common knowledge only if it would have been common knowledge with no messages at all. Messages can't create it. Their Proposition 4 shows that coordinated attack needs common knowledge that both are attacking, so a correct protocol never attacks.

The proof is a chain of runs, each one compared with the next. The epilogue's *self-composition* uses the same move to check a program for leaks: run two copies side by side and compare them. Here the comparison proves something impossible instead.

The two fields want opposite things from the same logic. Security wants an observer to learn nothing. Generalized noninterference says that whatever an observer sees, every secret is still possible: the observer never knows the secret. [O'Neill and Halpern][secrecy] define secrecy in exactly these terms, and show that generalized noninterference is a special case. Coordination needs the reverse: everyone must know that everyone knows.[^logics]

[^logics]: The two fields grew their own logics: temporal logic with knowledge operators on one side, HyperLTL and HyperCTL\* on the other. They are not the same logic. [Bozzelli, Maubert and Pinchinat][bozzelli] (FoSSaCS 2015) show that HyperCTL\* and the knowledge logic KCTL\* can each express things the other can't, and propose a logic that covers both.

## Common knowledge needs simultaneity

Lost messengers are not the deep problem. Halpern and Moses show that common knowledge, when it first holds, must become known to every process at the same instant. Everyone's view has to change together. So an action that must happen simultaneously, such as attacking or deciding, is common knowledge once it happens. If common knowledge can't be reached, neither can the action.

That makes the obstacle *simultaneity*, not loss:

| The system has | Can it create common knowledge? | Halpern and Moses |
| --- | --- | --- |
| Lossy links | no | Theorem 5 |
| Reliable links, no bound on delay | no | Theorem 7 |
| Reliable links, delay bounded but uncertain | no | the R2-D2 example, then Theorem 8 |
| Reliable links, delay known exactly, or a shared global clock | yes | the R2-D2 example |

Their R2-D2 example makes the point. A message takes either 0 or ε seconds to arrive. Delivery is guaranteed and the bound is known, yet the sender never learns when the receiver learned, so common knowledge never forms. In their words:

> it is the uncertainty in relative message delivery time that makes it impossible to attain common knowledge, and not the fact that communication is not instantaneous.

Exact delays or a perfect global clock would fix it. No real system has either. Processes start at slightly different moments, and messages take slightly different times. Halpern and Moses call this *temporal imprecision*, and Theorem 8 shows that under it, nothing becomes common knowledge that wasn't common knowledge at the start. Their conclusion: "strictly speaking, common knowledge cannot be attained in practical distributed systems!"

## Weaker kinds

Halpern and Moses then define three weaker kinds of common knowledge, and Panangaden and Taylor add a fourth. Each one is matched to a weaker kind of coordination. Each keeps the "forever" of common knowledge, and relaxes "at the same instant."

| Kind | Everyone comes to know it… | Matches an action done… | Reached with |
| --- | --- | --- | --- |
| Common knowledge, C | at the same instant | simultaneously | nothing real |
| ε-common knowledge, C<sup>ε</sup> | within ε of each other | by everyone within ε | a broadcast that reaches everyone within ε of each other. An asynchronous channel can't give it (Theorem 11). |
| Eventual common knowledge, C<sup>◇</sup> | at some point | by everyone, eventually | a reliable asynchronous broadcast. Lossy links can't give it (Theorem 9). |
| Timestamped common knowledge, C<sup>T</sup> | at time T on each one's own clock | at T on each one's own clock | clocks or phase numbers. It is C, C<sup>ε</sup> or C<sup>◇</sup> when clocks are identical, within ε, or each reach T (Theorem 12). |
| Concurrent common knowledge ([Panangaden and Taylor][panangaden-taylor], 1992) | on one consistent cut, using Lamport's happens-before | concurrently: on one consistent cut | asynchronous messages. They show that the Chandy–Lamport snapshot reaches it. |

Their own example of ε-common knowledge is early-stopping Byzantine agreement. Every correct process decides within ε of the others, so once the first one decides, the decision is ε-common knowledge. Timestamped common knowledge fits protocols that run in phases. Halpern and Moses suggest it is often "a more appropriate notion to reason about than 'true' common knowledge": treat the phase number as the clock.

They close with *internal knowledge consistency*: when it is safe to act as if a weaker kind were the real thing. Their example is a database whose sites commit a transaction at slightly different times. In that "window of vulnerability" the sites disagree, but once they all commit, they behave as if the commit had been common knowledge all along.

## Where real systems sit

None of the protocols in the Agreement series reaches common knowledge. Each settles for a weaker kind, or needs less than any of them.

- **Simultaneous agreement needs the real thing.** [Dwork and Moses][dwork-moses] (1990) study simultaneous Byzantine agreement in the synchronous model, with crash failures. Lockstep rounds act as the shared clock, so common knowledge becomes reachable. Common knowledge among the correct processes is both necessary and sufficient for deciding together.
- **Eventual agreement needs continual common knowledge.** [Halpern, Moses and Waarts][hmw] (2001) study eventual Byzantine agreement, where processes may decide at different times. They still assume synchronous rounds, with crash or omission failures. They define *continual common knowledge*, and show that it gives necessary and sufficient conditions for this kind of agreement. Ordinary common knowledge follows a chain of "looks the same to process *i*" steps, all at one moment. Continual common knowledge also lets each step jump to any other moment of the same run, earlier or later. They use it to turn any such protocol into an optimal one, which decides as early as possible. [Alpturer, Halpern and van der Meyden][alpturer] (2023) later found an optimal program for omission failures that uses only ordinary knowledge and common knowledge, and runs in polynomial time.
- **Paxos and Raft fall outside these results.** Every characterization above assumes synchronous rounds. Paxos and Raft run under partial synchrony, and we found no knowledge-based characterization of consensus there. Our reading: a Paxos learner decides once it knows that a value is *chosen*, meaning a majority accepted it in one ballot. "Chosen" is stable: once true, it stays true. Agreement is judged on one run, so each learner needs only to know that no other value can be chosen. Plain knowledge of a stable fact is enough, with no climb up the ladder. FLP then says that in an asynchronous network with one crash, some run never lets any process decide.
- **Leases need only knowledge, and time supplies it.** The server may allow a write once it knows that no client still holds a lease on the file. It learns this from time passing, not from a message. [Gray and Cheriton][leases] (1989) call this "the ability to draw conclusions after a passage of time, possibly in the absence of communication." So a crashed or partitioned holder can't block the server for long: "the server must delay writes to a file for which the failed client holds a lease until that lease expires." The clock assumption is small: leases need "only that clocks have a known bounded drift, in which case the lease term can be communicated as its duration." [Ben-Zvi and Moses][ben-zvi-moses] (2014) extend Lamport's happens-before to systems with time bounds, where the passage of time carries information, as messages do.
- **2PC and consensus make a decision durable instead of common.** Neither tells everyone at once. Both write the decision down, so any process can learn it later. 2PC writes it at one coordinator, so a participant blocks while the coordinator is down. Consensus writes it at a quorum, so the decision survives a failure. [Who fails?](/programming/who-fails.html) treats this as detecting versus masking a failure.
- **DAG-based BFT borrows concurrent common knowledge.** Fantom's Lachesis papers ([2018][fantom], [2021][lachesis]) borrow it for a DAG-based BFT protocol. They replace "everyone concurrently knows" with "more than 2n/3 concurrently know." But they state the link to their protocol without proof, saying only that one can use "similar proofs as described in the original CCK paper." [Many proposers](/blockchain/many-proposers.html) covers DAG-based protocols.

Problems that seem to need common knowledge almost never do. Each one needs something weaker, and a familiar mechanism provides it:

| Problem | What it really needs | How systems provide it | Covered in |
| --- | --- | --- | --- |
| Commit a transaction across shards | every participant eventually learns the same outcome, not at the same instant | write the outcome durably: at one coordinator (2PC, which blocks while it is down), or replicated by consensus (Paxos Commit) | [Who fails?](/programming/who-fails.html) |
| Replicate a log | each replica knows an entry is chosen, a fact that stays true | quorums that intersect, for safety. A leader and timeouts, for liveness. A timeout is a guess that may be wrong, so it never decides anything on its own. | [Agreeing while machines fail](/programming/agreeing-while-machines-fail.html) |
| Upgrade the protocol, or change the members | every replica switches at the same point in the log, not at the same instant | switch at an agreed log index or block height. That is timestamped common knowledge, with the index as the clock. | [Agreeing while machines fail](/programming/agreeing-while-machines-fail.html) |
| Finalize a block | each node knows the block is final, a fact that stays true | a certificate of votes from more than two thirds of validators. Slashing punishes a validator that signs two conflicting blocks. It deters Byzantine behavior, but it adds no knowledge. | [Equivocation in space and time](/blockchain/equivocation-in-space-and-time.html) |
| Hand out exclusive access for a while | the server knows that the old holder has stopped | a lease, with clocks of bounded drift: elapsed time tells the server, with no message | [Caches](/programming/db-caches.html) |
| Detect a deadlock | a consistent view of the waits-for graph. A deadlock stays once it forms, so a late view is still right. | a consistent snapshot, such as Chandy–Lamport, or a timeout that may abort a transaction that was not deadlocked | [Progress conditions](/programming/progress-conditions.html#from-deadlock-free-to-starvation-free) |
| Act at the same moment | true simultaneity, which needs common knowledge and is out of reach | act at time T by each machine's own clock. Clocks within ε of each other give ε-common knowledge: the actions happen within ε. | [Weaker kinds](#weaker-kinds) |

Common knowledge marks the limit. Every real protocol lives in the gap below it, and the weaker kinds above say how far below.

## Notes from the HackMD draft <!-- omit in toc -->

- Aumann's agreement theorem ([Aaronson's post][aaronson-aumann]) is about another sense of agreement: Bayesians with a common prior can't "agree to disagree" once their beliefs are common knowledge. Lewis (1969) named common knowledge and Aumann (1976) formalized it. It could become a footnote on the term's history.
- The draft's numbered "hierarchy" (levels 0–7) mixed states of knowledge with a problem (consensus) and a consistency model (eventual consistency), which don't sit on one ladder. Its states of knowledge became the ladder table and the weaker-kinds table. Consensus and leases moved to the problems table. Eventual consistency is a consistency level, which [Isolation and consistency](/programming/isolation-and-consistency.html) covers.
- The draft's two summary screenshots became the problems table. Its rows had "common knowledge" as the concept behind every problem. Each row now says what the problem really needs.
- Other references from the draft, not yet read for this post:
  - [Tsakas, PhD paper (Crete 2007)](https://www2.aueb.gr/conferences/Crete2007/PhD%20papers/Tsakas.pdf.pdf)
  - [Sadhana vol. 17 no. 1](https://www.ias.ac.in/article/fulltext/sadh/017/01/0167-0191)
  - [Cornell CS5412 slides on 2PC and 3PC](https://www.cs.cornell.edu/courses/cs5412/2012sp/slides/XI%20-%202PC%20and%203PC.pdf)
  - [arXiv 2504.05173](https://arxiv.org/html/2504.05173v1)

## References <!-- omit in toc -->

1. [Knowledge and Common Knowledge in a Distributed Environment - Halpern and Moses][halpern-moses]
2. [Notes on Data Base Operating Systems - Gray][gray]
3. [Secrecy in Multiagent Systems - O'Neill and Halpern][secrecy]
4. [Unifying Hyperproperties and Epistemic Temporal Logics - Bozzelli, Maubert and Pinchinat][bozzelli]
5. [Knowledge and Common Knowledge in a Byzantine Environment: Crash Failures - Dwork and Moses][dwork-moses]
6. [Concurrent Common Knowledge: Defining Agreement for Asynchronous Systems - Panangaden and Taylor][panangaden-taylor]
7. [Common Knowledge and Aumann's Agreement Theorem - Aaronson][aaronson-aumann]
8. [A Characterization of Eventual Byzantine Agreement - Halpern, Moses and Waarts][hmw]
9. [Optimal Eventual Byzantine Agreement Protocols with Omission Failures - Alpturer, Halpern and van der Meyden][alpturer]
10. [Leases: An Efficient Fault-Tolerant Mechanism for Distributed File Cache Consistency - Gray and Cheriton][leases]
11. [Beyond Lamport's Happened-Before: On Time Bounds and the Ordering of Events in Distributed Systems - Ben-Zvi and Moses][ben-zvi-moses]
12. [Fantom: A Scalable Framework for Asynchronous Distributed Systems - Choi, Park, Nguyen and Cronje][fantom]
13. [Lachesis: Scalable Asynchronous BFT on DAG Streams - Nguyen, Cronje, Kong, Lysenko and Guzev][lachesis]

[halpern-moses]: https://arxiv.org/abs/cs/0006009 "Knowledge and Common Knowledge in a Distributed Environment"
[gray]: https://doi.org/10.1007/3-540-08755-9_9 "Notes on Data Base Operating Systems"
[secrecy]: https://arxiv.org/abs/cs/0307057 "Secrecy in Multiagent Systems"
[bozzelli]: https://arxiv.org/abs/1409.2711 "Unifying Hyper and Epistemic Temporal Logic"
[dwork-moses]: https://doi.org/10.1016/0890-5401(90)90014-9 "Knowledge and Common Knowledge in a Byzantine Environment: Crash Failures"
[panangaden-taylor]: https://doi.org/10.1007/BF02252679 "Concurrent Common Knowledge: Defining Agreement for Asynchronous Systems"
[aaronson-aumann]: https://scottaaronson.blog/?p=2410 "Common Knowledge and Aumann's Agreement Theorem"
[hmw]: https://doi.org/10.1137/S0097539798340217 "A Characterization of Eventual Byzantine Agreement"
[alpturer]: https://arxiv.org/abs/2305.06271 "Optimal Eventual Byzantine Agreement Protocols with Omission Failures"
[leases]: https://doi.org/10.1145/74850.74870 "Leases: An Efficient Fault-Tolerant Mechanism for Distributed File Cache Consistency"
[ben-zvi-moses]: https://doi.org/10.1145/2542181 "Beyond Lamport's Happened-Before: On Time Bounds and the Ordering of Events in Distributed Systems"
[fantom]: https://arxiv.org/abs/1810.10360 "Fantom: A Scalable Framework for Asynchronous Distributed Systems"
[lachesis]: https://arxiv.org/abs/2108.01900 "Lachesis: Scalable Asynchronous BFT on DAG Streams"

## Footnotes <!-- omit in toc -->
