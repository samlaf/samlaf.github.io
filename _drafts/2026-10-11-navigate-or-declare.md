---
title:  "Navigate or declare"
series: design-tradeoffs
category: programming
---

<!-- OUTLINE. Headings and notes only; prose to come. -->

Every system that holds things has to answer one question: how does a caller find the thing it wants? It can walk the system's structure, one step at a time. Or it can say what it wants and let the system find the way. Charles Bachman called the first style *the programmer as navigator*. Edgar Codd built the relational model to get rid of it. Networks, filesystems and memory managers have had the same argument, mostly without noticing that databases already had it.

The answer is a tradeoff, not progress. Exposing structure makes a system fast, simple and predictable. Hiding it lets the system change underneath its callers, but someone has to do the finding: a resolver, an optimizer, a router. The indirection never disappears. You only choose who carries it.

- [Two questions, one matrix](#two-questions-one-matrix)
- [Bachman and Codd](#bachman-and-codd)
- [The same split elsewhere](#the-same-split-elsewhere)
- [Structure pays: the swing back](#structure-pays-the-swing-back)
- [Which side each field chose](#which-side-each-field-chose)
- [References](#references)

## Two questions, one matrix

- "Navigate or declare" bundles two questions. Bachman and Codd disagreed on both, which is why the database debate looks like one axis.
- **Who takes the steps?** The caller walks the structure, one step at a time, or the system finds the way. This is Lampson's *imperative ↔ declarative*: a declarative program "has few steps", and "doesn't commit to the sequence of steps the machine should take." Kleppmann's *Designing Data-Intensive Applications* frames the database debate this way: who chooses the access path, the programmer or the query optimizer?
- **How much does the name spell out?** A name can encode where the object sits: a path through a tree, a route, an address whose prefix is the network. Or it can hide that behind a lookup. This is Lampson's *indirect ↔ inline*, which he also calls early vs. late binding. Inlining "saves the cost of looking up *v*, and the code can exploit knowing *x* … But [it] makes it hard to change."

| | The name hides the layout | The name spells out the layout |
| --- | --- | --- |
| **The system finds the way** | SQL, DNS MX records, GraphQL, virtual memory | pathnames, IP routing, DynamoDB key design |
| **The caller walks** | ORM navigation, REST hypermedia | CODASYL, bang paths, pointer chasing |

- Bachman's CODASYL and Codd's SQL sit on opposite corners. Other fields moved along one axis at a time, so they land in the other two cells.
- Frame both with Saltzer: an address is the name of whatever an object is bound to. Link to {% include xref.html url="/programming/naming-and-binding.html" text="Naming and binding" %}.
- Saltzer's network paper brought the binding concept over from operating systems, where he had worked it out in *Naming and Binding of Objects* (1978). This article follows the idea back out of networking.
- A third question, what the name ends up bound to (a location, a thing, one exact value, or a meaning), has its own post: {% include xref.html url="/programming/what-a-name-binds-to.html" text="What a name binds to" %}.

## Bachman and Codd

- Bachman, Integrated Data Store and CODASYL. His 1973 Turing lecture, *The Programmer as Navigator*: a program walks from record to record along owner–member sets.
- Codd, 1970, section 1.2: the three kinds of data dependence programs should be free of. **Ordering**, **indexing**, **access path**. The goal: change how data is stored without changing what programs mean.
- The 1974 "Great Debate" between the two, at the ACM SIGFIDET workshop in Ann Arbor (SIGFIDET became SIGMOD a year later).
- Codd's case maps onto both axes. The three dependences are about what a program's names bake in: the second question. His data sublanguage, based on predicate calculus, is about who takes the steps: the first.
- What Codd actually won: independence *at the query interface*. The database still navigates inside: B-trees, hash indexes, join orders. Navigation didn't vanish. It moved behind the interface, into the optimizer.

## The same split elsewhere

| Domain | Navigate (caller follows the structure) | Declare (system finds the way) | Which question |
| --- | --- | --- | --- |
| Email | UUCP bang paths: `host1!host2!user` | `user@domain`, resolved through DNS MX records | both |
| Telephone | Old phone numbers encoded the exchange | Number portability: a database lookup on every call | spell out |
| Web | URL: host plus path | DOIs and the Handle System; persistent IDs exist because links rot | spell out |
| Web APIs | REST links you follow, hop by hop | GraphQL: describe the shape you want | steps |
| Filesystems | Pathnames, one directory at a time | BeOS BFS queries, Spotlight, WinFS (cancelled in 2006) | both |
| Filesystems | Symlinks: one name bound to another, resolved late | NFS file handles, `open_by_handle_at`: they survive a rename | spell out |
| Databases | IMS, CODASYL | Relational, SQL | both |
| Graph DBs | Gremlin traversals | Cypher patterns | steps |
| ORMs | `order.customer.address`, and the N+1 query problem | One join, planned by the database | steps |
| Memory | Raw pointers | Classic Mac OS Handles, ECS entity IDs, virtual memory | spell out |

*Steps*: who walks. *Spell out*: how much the name encodes. *Both*: the two moved together, as in databases.

One short subsection per domain, each with its strongest example:

### Networks: from bang paths to MX records

- A bang path is a route the sender spells out. `user@domain` names the destination, and DNS finds the way.
- IP sits in an off-diagonal cell: routers find the way, but the address spells out the topology in its prefix. Source routing put the caller in charge of the steps too, and it was dropped.
- Link to {% include xref.html url="/programming/naming-and-binding.html#saltzers-own-examples" text="Naming and binding" %}: ARPANET's "the load balancer was a human" is the cost of naming the wrong level.

### Filesystems: pathnames and handles

- A pathname sits in an off-diagonal cell. The kernel does the lookups, one directory at a time, so the caller takes no steps. But the name spells out the tree: move a directory and every path through it breaks. A file descriptor is the result, resolved once. Link to {% include xref.html url="/programming/everything-is-a-file.html#2-resolve-once-use-by-handle" text="Everything is a file, §2" %}.
- The declarative filesystem keeps being tried: BeOS BFS with indexed attributes and live queries, WinFS, Spotlight. Seltzer and Murphy, *Hierarchical File Systems are Dead* (HotOS 2009).
- Search got bolted on beside the hierarchy instead of replacing it. Why? Humans browse; programs need stable paths.
- Query is the better interface for discovery. A hierarchy answers "what is at this path?" It can't answer "all jobs owned by this user," "all files this workflow changed," or "all processes using more than X memory." A query over indexed state can.
- But query is a poor authority boundary: see the footnote on decision granularity in {% include xref.html url="/programming/authority-enforcement.html#granularity-and-the-routes-down" text="How authority is enforced" %}. Use query inside, or through scoped views, and expose narrower operations outside.

### Memory: pointers and handles

- A raw pointer is a location. If the object moves, every copy of the pointer breaks.
- Classic Mac OS Handles: a pointer to a pointer, so the Memory Manager could move blocks to compact the heap. Codd's data independence, for RAM.
- ECS entity IDs and generational indices: the same move in game engines.
- Virtual memory is the general case: the page table is the binding.

### APIs and ORMs

- REST hypermedia: follow links. GraphQL: declare the shape.
- ORMs put a navigational interface over a declarative engine. `order.customer.address` is Bachman's navigation, and the N+1 query problem is what it costs.

## Structure pays: the swing back

The evidence that this is a tradeoff: each field moved toward declaration, then partly back.

- **DynamoDB single-table design.** AWS's own advice: "you shouldn't start designing your schema for DynamoDB until you know the questions it will need to answer", and keep "as few tables as possible". Bachman's approach, back for scale.
- **Segment routing (SRv6) and SCION.** The path is written into the packet. SCION does it on purpose, so the sender can choose and check its path. Link to {% include xref.html url="/programming/future-internets.html" text="Future internets" %}.
- **SQL index hints.** An escape hatch back to navigation when the optimizer picks a bad plan.
- **NDN's hierarchical names.** Routers keep tables small only because names group by prefix.
- **DHTs.** Keys are flat hashes, but Kademlia puts a distance metric (XOR) on the key space so lookups can be routed.
- **IP addresses themselves.** Prefixes encode topology so routers can aggregate. Ethernet's flat MACs can't be aggregated, which is why L2 networks flood and don't scale.
- **Day's position, stated carefully.** RINA keeps addresses location-dependent inside each layer, where routing needs structure. It hides them above, where applications ask for names. Structure where it pays, independence where it doesn't. Link to {% include xref.html url="/programming/internet-as-difs.html#saltzers-levels-inside-one-dif" text="The Internet as DIFs" %}.

## Which side each field chose

| Field | Structure hidden at | Structure exposed at | Why |
| --- | --- | --- | --- |
| Databases | the query interface | NoSQL key design | the optimizer can be trusted with one machine's data; at scale, latency must be predictable |
| The Internet | service names (DNS) | the forwarding interface (prefixes) | routers need to aggregate |
| Filesystems | handles, for programs | pathnames, for people | people browse |

- Close: the indirection never disappears. You choose who carries it: the caller, a resolver, or a layer above.
- Tie to {% include xref.html url="/programming/worse-is-better-examples.html" text="Worse is Better" %}: exposing structure is the simple-implementation choice. Codd took the other side and won at the query interface. IP took the simple side and won at the forwarding interface.

## References

- C. Bachman, *The Programmer as Navigator*, Turing Award lecture, CACM, 1973.
- E. F. Codd, *A Relational Model of Data for Large Shared Data Banks*, CACM, 1970.
- J. Saltzer, *Naming and Binding of Objects*, in *Operating Systems: An Advanced Course*, LNCS 60, Springer, 1978.
- J. Saltzer, [RFC 1498, *On the Naming and Binding of Network Destinations*](https://www.rfc-editor.org/info/rfc1498/), 1993 (first published 1982).
- M. Seltzer, N. Murphy, *Hierarchical File Systems are Dead*, HotOS XII, 2009.
- B. Lampson, [*Hints and Principles for Computer System Design*](https://arxiv.org/abs/2011.02455), 2020. §5, "Imperative ↔ functional ↔ declarative" and "Indirect ↔ inline".
- M. Kleppmann, *Designing Data-Intensive Applications*, O'Reilly, 2017. Chapter 2, the network model and access paths.
