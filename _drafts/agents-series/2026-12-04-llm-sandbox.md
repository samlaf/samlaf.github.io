---
title:  "LLM sandboxing: making the gateway correct and unavoidable"
series: "LLM agents, Part 3"
series_url: "/programming/agents-series-intro.html"
category: programming
date:   2026-12-04
---

> This is Part 3 of a five-part [series on LLM agents](/programming/agents-series-intro.html).
>
> 1. **[The harness landscape](/programming/the-harness-landscape.html)** — *the loop*: what a harness is, how it grew from ReAct to Claude Code, and why the field split over who writes the control flow: the model (RLM, Prime Agent) or the harness author (Cordis, DeepSeek Harness).
> 2. **[Harnesses as effect handlers](/programming/harnesses-as-effect-handlers.html)** — *the effects*: algebraic effects as the theory under harness plugins, why a one-shot handler is a coroutine, and the three ways to fork an agent.
> 3. **LLM sandboxing** — *the boundary*: a compute sandbox joined to a capability gateway, so that the gateway is both correct and unavoidable.
> 4. **[What agents change](/programming/what-agents-change.html)** — *the authority*: four assumptions of ordinary sandboxing that agents break, and how to decide and delegate authority that changes while the agent runs.
> 5. **[Forking a checkpointable world](/programming/forking-a-checkpointable-world.html)** — *the undo*: agent effects can't be undone, so forking needs world snapshots, a trace, and continuations you can save.

> This article applies the [series on authorization](/programming/authorization-series-intro.html) to AI agents. "Part 1" to "Part 4" below, and "the carriers article" and its siblings, point into that series.

- [Two coupled subsystems](#two-coupled-subsystems)
  - [1. The compute sandbox](#1-the-compute-sandbox)
  - [2. The capability gateway](#2-the-capability-gateway)
- [The runtime–gateway contract](#the-runtimegateway-contract)
- [The residual interface](#the-residual-interface)
- [Programmable gateways versus declarative LSMs](#programmable-gateways-versus-declarative-lsms)
- [Filesystem mediation is a resource service](#filesystem-mediation-is-a-resource-service)
  - [The path-policy soundness trap](#the-path-policy-soundness-trap)
- [Protocol gateways can see what kernels cannot](#protocol-gateways-can-see-what-kernels-cannot)
- [Secret possession is not authority containment](#secret-possession-is-not-authority-containment)
- [Threat model by enforcement plane](#threat-model-by-enforcement-plane)
- [A complete enforcement stack](#a-complete-enforcement-stack)
- [Cost and compatibility](#cost-and-compatibility)
- [Replaceable runtimes, stable authority boundary](#replaceable-runtimes-stable-authority-boundary)
- [The landscape, scored against the contract](#the-landscape-scored-against-the-contract)
- [Recommended architecture](#recommended-architecture)
- [References](#references)
  - [Primary implementation sources](#primary-implementation-sources)
  - [Foundations](#foundations)
  - [Landscape and performance](#landscape-and-performance)

Sandboxing discussions usually start with the wrong noun. They ask whether untrusted code should run in a container, a microVM, gVisor, WASI, or a language runtime. Those choices answer **where computation happens**. They do not answer **what authority that computation can exercise**. For agents, that distinction decides everything.

Start from the other end. What effects can the workload cause?

- Can it read host files?
- Can it mutate durable state?
- Can it reach the internet, localhost, or a metadata service?
- Can it exercise a credential?
- Can it publish an artifact that will execute later?
- Can it inspect or interfere with another workload?

Every one of these can be controlled at several points. A write to a repository might be prevented because the host path is absent, denied by an LSM, rejected by a filesystem provider, blocked by a tool hook, or refused by server-side branch protection. Those mechanisms are not interchangeable. They see different vocabularies and they live in different trust domains.

So a sandbox is best defined by what it constrains, not by how it is built:

> **A sandbox is an execution environment that restricts the effects a computation can have on the rest of the system.**

That definition is deliberately mechanism-free. It covers a VM, a seccomp filter, a WASI runtime, and a proxy, because all four exist to shrink the same set.

A process inside a perfectly isolated VM can still exfiltrate source code through an allowed API, mutate a host-mounted repository, publish a poisoned artifact, spend cloud credentials, or invoke a token's full administrative authority. Compute isolation protects the host kernel and memory. It does not, by itself, protect resources deliberately exposed to the workload.

A complete design therefore consists of two coupled systems:

> **A replaceable compute sandbox connected to a non-bypassable, host-trusted capability gateway.**

The compute sandbox removes ambient access to the host. The capability gateway selectively reintroduces useful authority as narrow, adjudicated operations: read this workspace, call this API method, publish this artifact, connect using this database role. Raw credentials and host resources remain outside the guest.

The word *coupled* is doing the work. A proxy is not enforcement if the workload can route around it. A VM does not contain authority if it directly mounts host state or receives durable credentials. These are not two systems cooperating: they are one reference monitor whose two required properties are supplied by different technologies. The gateway is the decision point and must be **correct** — right policy, right answer, real credential held outside the guest. The sandbox decides nothing and must make the gateway **unavoidable**, which is a claim about topology rather than about policy. That is the [enforcement article](/programming/authority-enforcement.html)'s PEP/PDP split, with the enforcement point's non-bypassability delegated to whatever substrate you chose. Drop either half and you do not have a weaker sandbox. You have no reference monitor at all.

The condition to aim at is the one [Part 2](/programming/authority-enforcement.html#non-bypassability-is-a-property-of-reach) stated: for every effect the workload can attempt, either no path to the resource exists, or every path passes through a point that decides. Its two halves are absence and judgment. Every mechanism in this article is one of them, applied to one class of effect. The engineering claim is never that a decision point exists. It is that the union of them leaves no path uncovered.

The authorization series supplies that vocabulary: how decisions are represented, what makes a limit real, how copies of decisions travel, and what the capability property actually is and where it can be bought. This article builds the boundary. Its mechanisms hold for any untrusted workload: a CI runner, a plugin host, a serverless function. The examples are agent sandboxes, because that is where the boundary is being built right now. Deciding what authority should exist and handing it over constrains nothing unless a program that declines to use the handle has no other way out, so the boundary comes first. [What agents change](/programming/what-agents-change.html) then points it at a program whose authority is not known until it runs: an agent.

![sandboxing-taxonomy](/assets/llm-sandbox/confinement-hierarchy.png)

## Two coupled subsystems

### 1. The compute sandbox

The compute sandbox owns execution:

- VM or container lifecycle
- Guest image and boot path
- CPU and memory boundaries
- Local disks and snapshots
- PID, IPC, network, mount, and user isolation
- Device exposure
- Command execution and console access
- Guest-local seccomp, capabilities, namespaces, and LSM policy

Its job is to ensure that untrusted computation cannot directly reach the host or invent an unmediated route to external resources.

Possible implementations include QEMU/KVM microVMs, Firecracker, cloud-hypervisor, gVisor, hardened containers, WASI runtimes, or specialized application kernels. They differ dramatically in residual interface, startup cost, compatibility, and the consequences of a kernel compromise. They can nevertheless implement the same side of the contract.

### 2. The capability gateway

The capability gateway owns external effects:

- Network destination policy
- Protocol-aware request policy
- Credential storage and late injection
- Filesystem and persistence mediation
- Database roles and query restrictions
- SSH and source-control operations
- Artifact publication
- Rate limits, budgets, expiry, revocation, and approval
- Structured auditing

The gateway is not merely a firewall. It is a **programmable authority broker**. The guest receives a name, placeholder, or restricted handle. The host retains the actual file, token, socket, key, database credential, or durable resource and decides how each attempted use maps to a real effect.

Notice the shape of what that is. The sandbox half is pure subtraction — no route, no mount, no credential — and subtraction alone would leave a workload that can do nothing useful. So the gateway adds the one thing subtraction cannot express: an entity in the middle that holds the real authority and speaks a protocol. The enforcement article's rule applies exactly. Subtraction plus mediation is construction, and this table is a capability system being rebuilt one resource class at a time.

Gondolin currently combines a microVM runtime with two important gateway families. Its host-side VFS providers serve selected filesystem operations, while its host network stack terminates and replays mediated HTTP/TLS traffic, applies destination and request hooks, and substitutes real secrets for guest-visible placeholders. Iron Proxy isolates the latter idea as an egress product: untrusted workloads receive proxy tokens, real credentials remain at the proxy, and an ordered transform pipeline applies default-deny routing, secret substitution, auditing, and protocol-specific policy.

The abstraction generalizes:

| Host-held authority | Guest-visible capability | Gateway action |
| --- | --- | --- |
| API token | Placeholder token | Inject into an approved request |
| Host directory | Virtual mount | Execute approved VFS operations |
| Internal network route | Synthetic destination | Connect to an approved service |
| SSH private key | Restricted SSH request | Authenticate and perform an approved operation |
| Database credential | Broker session | Authenticate, select a role, and constrain queries |
| Durable deployment state | Publication handle | Validate and commit an approved artifact |

Two rows of that table sit at different rungs, and the difference is worth naming because it is where the gateway's own confused deputy lives.

The broker session is Model 4, in [Part 4](/programming/capabilities.html)'s terms. The guest holds a handle to a thing with operations on it, and there is no designator to supply.

The placeholder token is Model 3. The guest holds an opaque string, chooses a destination, and the gateway matches that destination against policy and substitutes real authority. Designator and authority arrive by separate paths and the gateway recombines them — which is the precise configuration Miller warns produces confused deputies. Any route by which an agent gets an attacker-chosen request to match an approved destination converts the gateway's authority into the agent's: an open redirect on an allowed host, a request-splitting bug, an allowed API that proxies a URL parameter.

The contract below names this (credentials inserted only into approved destinations and fields), and that mitigation is real. It is also exactly ACL-plus-context: the correct answer is expressible and the gateway still has to ask, on every request, forever. A handle to *writer on repository X* has no wrong question available. Where you can afford the facade, prefer the broker-session shape; where you cannot, know that the placeholder row is the one carrying the residual risk.

## The runtime–gateway contract

A VM and a proxy are not independently sufficient. Their composition is the boundary.

The system should maintain an invariant of the form:

> Every effect on an external resource is either impossible or passes through the gateway under a host-authenticated sandbox identity.

The runtime side of the contract must guarantee:

1. No generic NAT, bridged interface, or alternate egress bypasses the gateway.
2. No host filesystem is directly exposed outside explicitly mediated providers.
3. Real credentials do not enter guest environment variables, memory, disks, metadata, or snapshots.
4. Control channels cannot be repurposed into generic tunnels.
5. Gateway failure is fail-closed.
6. Every VM has a host-known, nonforgeable identity.
7. Guest-local storage is ephemeral unless it crosses an explicit publication boundary.
8. CPU, memory, I/O, and gateway-work amplification have enforceable limits.

The gateway side must guarantee:

1. Policy is keyed to the host-known sandbox identity, not a guest-asserted UID.
2. Credentials are inserted as late as possible and only into approved destinations and fields.
3. DNS answers, resolved IPs, redirects, methods, paths, and relevant content are revalidated.
4. Raw-protocol escape hatches are explicit and narrower than the normal mediated path.
5. Authority can be scoped, expired, budgeted, and revoked.
6. Requests, transformations, and decisions are auditable.
7. Responses are part of the threat model: an allowed server must not trivially reflect an injected secret back to the guest.

This contract matters more than packaging. Runtime and gateway can be one project, separate libraries, separate host processes, or a local runtime connected to a remote service. The security property is that the gateway is **unavoidable**.

An `HTTP_PROXY` environment variable is not such a property. A malicious workload can ignore it. DNS redirection alone is not such a property if direct IP egress still exists. Iron Proxy explicitly recommends kernel routing enforcement such as nftables or TPROXY for stronger deployments. Gondolin obtains a tighter composition by withholding generic NAT: the host network backend is the guest's network peer, so unauthorized traffic never becomes an ordinary host connection.

## The residual interface

The thing to examine after constructing the boundary is the **residual interface**: what remains reachable, and at what semantic level?

![residual interface](/assets/llm-sandbox/vm-vs-container.png)

A raw VM's residual interface is mostly structural: block devices, Ethernet frames, virtio queues, boot state, and device models. Policy applied there can usually speak only in structural terms. But that is a property of the exposed device set, not an intrinsic limitation of VMs. Attach a programmable VFS or protocol gateway and semantic operations cross the VM boundary deliberately.

It is tempting to say a container's residual interface is a strict superset of a VM's. That is false. A VM introduces attack surfaces that a container does not have: KVM or HVF ioctls, a VMM, device models, firmware, boot code, and, in systems like Gondolin, host processes parsing hostile filesystem RPC and network protocols. A container under a small seccomp profile with empty namespaces is different in kind, not merely wider.

The honest claim is empirical: for workloads requiring a general-purpose Linux syscall API, a hardware VM usually gives a cleaner boundary against guest-kernel compromise, and hypervisor escapes are rarer than ordinary kernel privilege escalations. That conclusion does not make the VMM free.

Two caveats survive:

- **Granularity runs the other way.** Namespaces are selectively composable: share PID but not network, network but not mounts. A VM is comparatively all-or-nothing per machine. Containers are more expressive within the absence layer even when they provide a weaker kernel boundary.
- **Configuration dominates the label.** A VM with the host home directory mounted read-write and unrestricted NAT may expose more useful authority than a carefully restricted container. Hole-punching is the actual variable.

A third tier changes *who* the adversary is rather than which resources are reachable: confidential-computing systems such as Intel TDX, AMD SEV-SNP, and SGX attempt to remove parts of the host operator from the trusted computing base. That is a distinct problem from protecting a trusted host against an untrusted guest.

## Programmable gateways versus declarative LSMs

JavaScript is computationally more expressive than an SELinux or AppArmor policy language. A host callback can maintain counters, consult a database, ask a human, call another policy service, transform a request, synthesize a file, or redirect writes into memory.

But computational expressivity is not security coverage. A callback can decide only from the facts delivered to it. A Gondolin HTTP hook may understand hostname, resolved IP, method, path, headers, body, and redirects, yet know nothing trustworthy about which guest process originated the request. A VFS provider may see rich file operations while having no visibility into guest `ptrace`, signals, capabilities, IPC, or access to the guest's internal root disk.

![Legibility and programmability are two properties, not one. Gondolin's provider and a Lima virtiofs mount see the same FUSE vocabulary, but only Gondolin's can act on it.](/assets/authority-enforcement/legibility-vs-programmability.png)

An LSM has the opposite shape. SELinux, AppArmor, Smack, TOMOYO, and Landlock hook kernel access-control points across processes, files, sockets, IPC, capabilities, mounts, and other object classes. Their conventional policies are less computationally open-ended but broader and more uniform inside the kernel. BPF LSM occupies another point: programmable eBPF code attached to LSM hooks, with kernel context and verifier-imposed constraints.

| Property | Host capability gateway | Declarative guest LSM | BPF LSM |
| --- | --- | --- | --- |
| Principal | Usually the entire VM | Guest process/domain/profile | Guest task plus hook context |
| Vocabulary | Mediated protocols and resources | Kernel subjects, objects, and operations | Selected kernel-hook context |
| Computation | Arbitrary userspace code and external state | Mostly static/declarative relations | Verified programs and maps |
| Result | Allow, deny, transform, emulate, synthesize | Allow, deny, audit, transition, label | Usually deny/audit plus programmable logic |
| Coverage | Only gateway-backed effects | Broad guest-kernel coverage | Hooks actually instrumented |
| Survives hostile guest kernel | Yes, absent VM/gateway escape | No | No |

The right conclusion is not that one policy language dominates. It is that they protect different trust boundaries. A guest LSM is excellent for separating `agent_t`, `compiler_t`, and `test_t` while the guest kernel remains trustworthy. The host gateway protects host resources and external authority even if that guest kernel is compromised.

If the guest kernel is in the adversary set, the host cannot rely on guest-supplied process identity. A malicious kernel can claim that a request came from UID 200 or `credential_helper_t`. The host gateway must treat the VM and its authenticated transport as the security principal. If two workloads need genuinely different external authority, place them behind different nonforgeable host channels—often different VMs.

## Filesystem mediation is a resource service

Gondolin's VFS is not simply "SELinux written in JavaScript." It is a programmable resource server:

```text
guest filesystem operation
    → sandboxfs/FUSE
    → virtio-serial RPC
    → host provider
    → memory, real filesystem, overlay, or synthetic resource
```

A provider can deny access, return `ENOENT`, redirect writes into a memory layer, synthesize content, maintain quotas, or expose a database as files. Conventional LSMs normally adjudicate access to resources implemented elsewhere; a VFS provider implements the resource itself.

Lima and Gondolin occupy a comparable legibility level but do not literally use the same host protocol. Lima's virtiofs path carries the FUSE protocol over virtio. Gondolin's guest `sandboxfs` translates filesystem operations into Gondolin's own `fs_request` RPC over virtio-serial. Both make filesystem operations legible at the host boundary; Gondolin intentionally exposes programmable providers.

### The path-policy soundness trap

"Deny writes under `.git/hooks`" reads like a few lines. It is a few lines to write and many to make correct.

Path policy must account for symlinks, hard links, rename, bind aliases, already-open handles, and the distinction between a directory entry and an inode. Current Gondolin documentation says `RealFSProvider` blocks symlink traversal escaping the exposed host directory, rejects dangling symlinks for follow-style operations, and offers realpath consultation for shadow policies. That resolves an earlier documentation gap, but it does not make every possible provider composition or aliasing rule automatically sound.

Label-based LSMs such as SELinux avoid some pathname aliasing problems by attaching policy to kernel objects. AppArmor and path-oriented gateways trade some of that object stability for policies that map more directly onto how developers describe a workspace. Neither choice removes the need for careful semantics around creation, linking, rename, and publication.

## Protocol gateways can see what kernels cannot

A guest LSM observing a TLS connection normally sees something like:

```text
connect 140.82.x.x:443
send encrypted bytes
```

A host gateway that terminates TLS can see:

```text
POST api.github.com/repos/acme/project/git/refs
Authorization: placeholder-7f91
body: { ... }
```

It can therefore apply host, IP, method, path, header, body, redirect, and resource-specific policy. It can replace a placeholder with a real credential only after the request has been approved. It can also implement protocol-specific authority: a PostgreSQL gateway may assign a fixed role and reject role-changing SQL; a Git gateway may distinguish fetching from updating a protected ref.

This semantic advantage has a cost. TLS termination expands the trusted userspace parser surface, breaks certificate pinning and end-to-end authenticity inside the guest, and requires compatibility decisions for HTTP versions, QUIC, SSH, raw TCP, WebSockets, gRPC, and other protocols. Mediation relocates the compatibility tax; it does not abolish it.

## Secret possession is not authority containment

Suppose the host owns a token that can create releases, delete branches, and modify repository settings. Giving the guest a placeholder instead of the token establishes **non-extractability**: compromise of the guest does not reveal the reusable credential bytes.

It does not automatically establish **constrained use**. If the gateway allows arbitrary requests to `api.github.com`, the guest may exercise the token's full authority through the gateway without ever learning it.

The proxy is therefore a classic potential confused deputy: it possesses authority on behalf of an untrusted requester and must know *which use* of that authority is justified. Good policies constrain destination, method, path, request fields, repository, branch, amount, rate, time, and sandbox identity. Stronger systems bind a grant to an explicit request–grant–invoke lifecycle.

The placeholder is itself a capability. It may be worthless outside the gateway but valuable to anyone who can still reach that gateway. It should be bound to a sandbox identity, authenticated channel, session, expiry, scope, and budget rather than treated as harmless merely because it is not the upstream bearer secret.

agent-creds shows one way to make that binding structural. Its guest-visible handle is a macaroon rather than an opaque string, so the constraints travel with the artifact instead of living only in gateway-side state: caveats naming host, method, path glob, and validity window are verified cryptographically before the vault will substitute a real credential. A stolen handle is then worth only what its caveats already permitted. This does not dissolve the confused-deputy problem — a caveat set wide enough to cover an agent's entire run recreates it — but it changes the question from *what does the gateway remember about this token* to *what does this token say about itself*.

## Threat model by enforcement plane

The absence/judgment split from the enforcement article hides trust placement. In particular, "malicious code defeats judgment" is true of in-guest judgment but false of a host gateway designed to distrust the guest kernel.

Making that precise means asking two questions instead of one: *which adversary* is a plane rated against, and *which harm* is it meant to prevent. Collapsing them into a single list is how sandboxes end up compared on a number nobody can define. The first axis is how much of the system the attacker controls. Three points on it are enough here: they write the input the agent reads, they run code in the guest, or they own the guest kernel.

Rated against those three, the planes sort cleanly, and the sort is the entire argument for composing them. The first row exists only for agents, which expose a [tool call](/programming/what-agents-change.html#the-tool-call-is-a-semantic-chokepoint) above the syscall layer:

| Enforcement plane | Attacker controls the input | Attacker runs code | Attacker owns the guest kernel |
| --- | --- | --- | --- |
| Tool-call policy | Holds, bounded by policy completeness | Falls — code routes below the tool API | Falls |
| Guest resource universe | Holds | Holds | Falls |
| Guest syscall mediation | Holds | Holds | Falls |
| Guest object mediation | Holds | Holds | Falls |
| VM boundary | Holds | Holds | Holds, absent a VMM escape |
| Host capability gateway | Holds | Holds | Holds |
| Upstream resource policy | Holds | Holds | Holds |

Read down the third column and the recommended architecture writes itself. Everything above the VM boundary is defense in depth; everything at or below it is what you are actually relying on once the guest is fully lost. Read across the first row and you get the honest limit of semantic governance: it is the most legible plane and the first one to go.

Two more attackers cut across every row rather than appearing in one. An attacker who splits a single intent across several individually-permitted requests defeats all seven equally, because every one of them adjudicates one effect at a time. An attacker who can edit the policy artifacts defeats whichever plane reads them — which is the sharpest argument for buying non-bypassability with topology rather than with rules.

The second axis is harm, and it is what the planes are *for*:

| Harm | Compute boundary | Guest LSM | Capability gateway | Semantic governance | Upstream controls |
| --- | --- | --- | --- | --- | --- |
| **H1** Destruction of local or durable state | Contains guest damage; snapshots roll it back | Restricts processes internally | Protects host and durable effects | Catches obvious actions | Branch protection, backups, deletion policy |
| **H2** Persistence into later execution | Makes local guest state disposable | Restricts dangerous guest writes | Controls host VFS writes and publication | Sees hooks, CI edits, and similar intent | Signing, branch rules, deployment gates |
| **H3** Exfiltration through an allowed path | Little once a route is deliberately granted | Limited | Constrains request semantics and credential use | May recognize suspicious intent | Least-privilege API and token scope |
| **H4** Lateral movement to localhost, RFC1918, or metadata | Removes raw host routes | Restricts guest sockets | Rejects internal destinations and rebinding | Secondary | Network-side controls |
| **H5** Resource exhaustion | CPU, memory, and device ceilings | Weak | Request, bandwidth, and parser-work quotas | Weak | Rate limits |
| **H6** Microarchitectural side channels | Limited; requires scheduling or hardware measures | None | None | None | Confidential computing may change host trust |

Together the two tables expose the central division:

> **The compute boundary contains execution. The capability gateway contains authority.**

Neither dominates, and a failure in their contract can invalidate both.

## A complete enforcement stack

The strongest design combines several enforcement planes because each answers a different question. Consider an agent attempting to push a commit to GitHub:

| Enforcement plane | Question it can answer | Security role | Trust limit |
| --- | --- | --- | --- |
| **Tool-call policy** | “May the agent request `git push` for this task?” | Judges semantic intent before execution and can request approval or a temporary grant | Arbitrary code can bypass the tool interface |
| **Guest resource universe** | “Which mounts, processes, networks, users, and IPC objects can this process name?” | Namespaces, mount topology, and omitted resources remove ambient reachability | A compromised guest kernel can reconstruct or bypass these views |
| **Guest syscall mediation** | “May this process invoke `execve`, `socket`, or `mount` with these scalar arguments?” | Seccomp reduces the available syscall interface and kernel attack surface | It lacks resolved-object context; a compromised guest kernel can disable it |
| **Guest object mediation** | “May this subject execute this file, connect this socket, or signal this task?” | DAC, Linux capabilities, and LSMs authorize operations on resolved kernel objects | A compromised guest kernel can disable or bypass the checks |
| **VM boundary** | “Can any code in this guest directly access the host?” | Contains the entire guest, including a hostile root process or compromised guest kernel | A hypervisor, VMM, or device-model escape crosses the boundary |
| **Host capability gateway** | “May this VM perform this exact GitHub operation, and should a credential be injected?” | Retains the real credential and attenuates it to approved destinations and operations | A gateway flaw or alternate route can expose the brokered authority |
| **Upstream resource policy** | “May this GitHub identity update this repository and branch?” | Enforces the final invariant where the resource is actually owned | A broad token, weak branch rule, or upstream authorization error defeats it |

These are not five interchangeable sandboxes, nor are they simply five filters placed in one process. The VM encloses the untrusted compute. The gateway sits outside that enclosure and is the VM's only route to protected external resources. GitHub then applies its own policy at the destination:

```text
┌──────────────────────── VM boundary ────────────────────────┐
│                                                             │
│  agent intent                                               │
│      ↓ tool-call policy                                     │
│  guest process                                              │
│      ↓ namespace and mount view                             │
│      ↓ seccomp syscall mediation                            │
│      ↓ DAC / capabilities / LSM object mediation            │
│  guest kernel                                               │
│                                                             │
└───────────────────┬─────────────────────────────────────────┘
                    │ exclusive mediated channel
                    ↓
             host capability gateway
             - authenticates the VM
             - authorizes the exact request
             - injects a scoped credential
                    │
                    ↓
             GitHub resource policy
             - repository permissions
             - branch protection
             - token scope
```

The composition matters because the failures differ. If malicious code bypasses the tool API and runs Git directly, its namespace still determines what it can reach, seccomp still constrains which kernel entry points it can use, and the LSM still adjudicates operations on resolved objects. If it compromises the guest kernel, all three guest controls should be treated as lost. The VM still protects the host, and the hostile guest still cannot obtain the real GitHub token or open an alternate network route; it can only ask the host gateway to perform an operation. If the gateway mistakenly permits a request, GitHub's own branch and identity policy remains the final backstop.

No layer makes the others redundant. Semantic governance understands *why* an action is being attempted. Namespaces shape the guest's visible universe. Seccomp mediates the syscall vocabulary. LSMs and ordinary kernel access controls mediate resolved objects. The VM establishes the host trust boundary. The capability gateway controls external authority. The resource owner decides the final state transition. The theoretically strongest architecture composes all of them.

Read that table against the series and the theory closes on itself. The guest resource universe is absence. Syscall and object mediation are judgment. The VM is a trust boundary, not a policy. The gateway is a PEP holding a materialized capability. The upstream resource policy is the ACL that was always there, doing the administrative job capabilities are bad at. Every row is one of the two strategies, placed in one of the trust domains, speaking at one of the legibility levels.

## Cost and compatibility

Strength comparisons omit the variable that determines what people actually run. Cold starts span orders of magnitude, as does per-instance memory. Snapshot capability matters as much as nominal isolation: disk snapshots give rollback, while memory snapshots enable fork-from-snapshot and a different workload architecture.

Mediation has its own tax. Every filesystem operation becoming a host RPC is fine for source files and potentially ruinous for large builds. A useful layout keeps toolchains, dependency caches, object files, and scratch data on a guest-local block device while exposing only source, selected outputs, and publication operations through the semantic gateway.

The stronger version is not to mount the host repository at all. Clone it inside the guest, work locally, and publish changes through a controlled Git or artifact capability. This deliberately trades filesystem legibility for absence. It is often both faster and safer.

The dominant failure mode of a strong sandbox is that users disable it. A boundary that survives normal tests, local sockets, language servers, package managers, and caches is more valuable than a theoretically stronger profile that daily work routes around.

## Replaceable runtimes, stable authority boundary

The capability-gateway abstraction makes the compute layer replaceable, but not irrelevant. A coding workload wants a rich, relatively long-lived environment with fast filesystem access, package caches, test servers, and an explicit publication path. A recursive-inference workload may want many cheap, ephemeral, forkable environments where memory-snapshot cloning matters more than a sophisticated workspace VFS.

The same gateway concepts can serve both while the runtime optimization differs. Do not make one sandbox implementation serve every workload, and do not couple external authority to one runtime forever.

## The landscape, scored against the contract

Gondolin is one point in this space. Five others make the axes visible.

| System | Compute boundary | What makes the gateway unavoidable | Filesystem mediation | Credentials | Gateway principal |
| --- | --- | --- | --- | --- | --- |
| **landrun** | Landlock on the host kernel | No gateway | Allow/deny on real host paths | Denied paths, or nothing | — |
| **Codex CLI** | Seatbelt; Landlock, seccomp, and namespaces on Linux | No gateway; network is on or off | Allow/deny on real host paths | None | — |
| **Claude Code** (`sandbox-runtime`) | Seatbelt; bubblewrap; a restricted token in a job object on Windows | Network namespace removed; one permitted loopback port; a WFP block keyed to the sandbox account's SID | Allow/deny on real host paths, with deny-then-allow reads | Optional injection when TLS is terminated | The sandbox instance |
| **nono** | Landlock plus seccomp on the host kernel | seccomp user notification on `connect()`, checking the resolved destination | Allow/deny on real host paths | Phantom token, reverse-proxy injection | The command invocation |
| **Gondolin** | QEMU/KVM microVM | The host stack is the guest's only network peer | Programmable VFS providers over virtio-serial RPC | Placeholder substitution in mediated traffic | The VM |
| **Iron Proxy, agent-creds** | None of its own | Whatever routes the caller: nftables, TPROXY, a network namespace | — | Proxy tokens; macaroon caveats | The client |

Five things fall out of that table.

**The two jobs vary independently.** The first two rows are compute without a gateway. The last row is a gateway without compute. Nothing about a row's first column predicts its third or fifth. This is the article's thesis in tabular form: the interesting quantity is the composition, and most systems ship only one half of it.

**Non-bypassability comes in four strengths.** An environment variable a program may ignore. A syscall filter that inspects each destination. An absent route, where the only descriptor reaching outside is a bind-mounted Unix socket and a program that ignores `HTTP_PROXY` does not escape but simply fails to connect. And a route that was never built, where the host is the peer and NAT does not exist. The last two differ from the second in failure mode: a filter has to be right about every destination, while absence has nothing to be right about. That is the enforcement article's absence, applied at the network layer, and it is usually the cheaper of the two to implement.

**Principal granularity runs opposite to compute strength.** A microVM gateway sees one principal, because the VM boundary destroys the process identities behind it. A host-kernel sandbox shares a kernel with its supervisor, so the supervisor can attribute a request to an exact command using facts the kernel vouches for: process ancestry, a per-command cgroup, a POSIX session id. nono brokers each tool invocation separately for this reason. Buying the stronger compute boundary costs the finer principal, and a guest that re-exports its own process identities is supplying evidence, not authority.

**Mediation depth is its own ladder.** Domain allowlist, then a re-check of the resolved address, then request-level policy on method and path, then credential substitution, then protocol-specific authority. Every system here does the first two. Most stop there and say so plainly: filtering which hosts a workload may reach is not inspecting what it does there.

**Only the microVM mediates the filesystem semantically.** Every host-kernel sandbox in the table allows or denies operations on real host paths. None can transform, shadow, redirect, or synthesize, because a kernel access-control hook answers yes or no and then gets out of the way. An RPC boundary is what turns the filesystem into a resource service.

One entry also qualifies a claim made above. The enforcement-stack table lists "arbitrary code can bypass the tool interface" as the limit of tool-call policy. nono narrows that: its shims sit on `PATH` while Landlock denies execute on the real binaries, so `git` resolves to the broker and `/usr/bin/git` returns `EACCES`. The tool call becomes a kernel-enforced chokepoint rather than a cooperative one, and each invocation gets a fresh sandbox built from its own policy. A build tool and a deployment tool stop sharing authority merely because the same agent called both.

The practical reading is to choose the compute layer from the threat model and the gateway from the set of effects, and to let neither choice decide the other.

## Recommended architecture

For a high-assurance untrusted workload, the target stack is:

1. **Server-side least authority.** Use branch protection, narrowly scoped tokens, repository roles, deployment environments, database roles, and resource-owner policy.
2. **A hardware VM boundary when the guest kernel is in the adversary set.** Keep the base image immutable and guest-local work disposable.
3. **A non-bypassable host capability gateway.** No raw NAT, direct host mounts, or real credentials. Mediate filesystem publication, HTTP/TLS, SSH, databases, and other necessary effects through explicit protocols.
4. **Guest-internal defense in depth.** Use an LSM, capabilities, namespaces, seccomp, and cgroups to separate processes and services while the guest kernel remains intact.
5. **Semantic action governance where available.** Reject obviously dangerous intent, negotiate temporary grants, and explain denials.
6. **Revocation and usable exception handling.** Bind grants to sandbox identity, operation, epoch, budget, and expiry. Make the allow-loop cheap enough that users do not replace it with `*`.

An implementation might separate into:

```text
sandbox-runtime
    lifecycle, images, snapshots, execution
    exclusive routes to gateway channels

capability-gateway
    identity, policy, secrets, request transforms
    HTTP/TLS, SSH, Git, SQL, audit, approval

workspace-service
    VFS providers, overlays, durable publication

policy-control-plane
    declarative matchers, programmable extensions
    grants, expiry, revocation, audit schema
```

They need not be separate deployments. They should be separate architectural interfaces joined by an explicit security contract.

## References

### Primary implementation sources

1. [Gondolin — security design][gondolin-security-design] — threat model, host trust boundary, network mediation, secret substitution, filesystem confinement, and explicit limitations
2. [Gondolin — architecture][gondolin-architecture] — VM lifecycle, `vm.exec` over virtio-serial, `sandboxd`, VFS RPC, and host/guest component placement
3. [Gondolin — VFS providers][gondolin-vfs-providers] — programmable resource providers, real-filesystem hardening, read-only and shadow layers, and provider composition
4. [Gondolin — QEMU backend][gondolin-qemu-backend] — minimal device model and the decision to keep the host as the guest's network peer
5. [Iron Proxy][iron-proxy] — untrusted-client forward proxy, default-deny egress, proxy-token secret substitution, request transforms, auditing, and routing requirements
6. [agent-creds][agent-creds] — per-sandbox Envoy proxy and shared credential vault; the guest holds only a macaroon whose caveats are verified before the vault injects a bearer, Basic, OAuth2, or SigV4 credential, with network-namespace isolation supplying non-bypassability
7. [sandbox-runtime][sandbox-runtime] — the sandbox behind Claude Code's Bash tool: Seatbelt, bubblewrap with the network namespace removed and proxies reached over bind-mounted Unix sockets, a Windows WFP egress fence keyed to a separate account SID, resolved-address re-checking, and experimental TLS termination
8. [Claude Code — sandboxing][claude-code-sandboxing] — configuration surface and the violation reporting that turns a denial into something the model can act on
9. [nono — security model][nono-security-model] — a capability model rather than a VM model, supervisor trust, and per-invocation command policy
10. [nono — Landlock][nono-landlock] and [networking][nono-networking] — ABI v1–v6 access rights, seccomp user notification on `connect()` and `openat`, and the `io_uring_setup` denial that closes the syscall-filter gap
11. [landrun][landrun] — the minimal case: a Landlock wrapper with no gateway at all
12. [Codex CLI — agent approvals and security][codex-cli-agent-approvals] — Seatbelt and Landlock/seccomp profiles with network off by default
13. [Using proxies to hide secrets from Claude Code][using-proxies-hide-secrets] — mitmproxy addons substituting a real API key for a dummy one, `NODE_EXTRA_CA_CERTS` to trust the intercepting CA, and separate proxy configuration for the harness process and its sandboxed subprocesses; forced by environment variable rather than by routing
14. [Lima — filesystem mounts][lima-filesystem-mounts] — reverse-SSHFS, 9p, virtiofs, and mount behavior across VM drivers

### Foundations

The series covers these properly. Listed here because this article leans on them directly.

15. [The Protection of Information in Computer Systems][protection-information-computer-systems] — Saltzer and Schroeder's design principles, including complete mediation and least privilege
16. [Capability Myths Demolished][capability-myths-demolished] — designation, authority, and confinement
17. [The Confused Deputy][confused-deputy] — the failure mode every credential broker must avoid
18. [Macaroons: Cookies with Contextual Caveats][macaroons-cookies-with-contextual] — attenuable grants that carry their own constraints
19. [WASI security principles][wasi-security-principles] — capability-oriented host access
20. [Landlock][landlock] — unprivileged monotonic self-restriction

### Landscape and performance

21. [AI agent sandbox technologies: a 2026 comparison][ai-agent-sandbox-technologies] — startup, memory, eBPF network mediation, and confidential-computing comparisons
22. [Best microVM sandboxes for AI code execution][best-microvm-sandboxes-ai] — vendor-authored comparison including filesystem, directory, and memory snapshot capabilities
23. [List of coding agent sandboxes][list-coding-agent-sandboxes] — curated index of OS primitives, application kernels, microVM runtimes, and local CLI sandboxes

[agent-creds]: https://github.com/dtkav/agent-creds "agent-creds"
[ai-agent-sandbox-technologies]: https://grigio.org/ai-agent-sandbox-technologies-a-complete-2026-comparison/ "AI agent sandbox technologies: a 2026 comparison"
[best-microvm-sandboxes-ai]: https://modal.com/resources/best-microvm-sandboxes-ai-code-execution "Best microVM sandboxes for AI code execution"
[capability-myths-demolished]: https://cgi.cse.unsw.edu.au/~cs9242/20/papers/Miller_YS_03.pdf "Capability Myths Demolished"
[claude-code-sandboxing]: https://code.claude.com/docs/en/sandboxing "Claude Code — sandboxing"
[codex-cli-agent-approvals]: https://developers.openai.com/codex/agent-approvals-security "Codex CLI — agent approvals and security"
[confused-deputy]: https://www.cs.utexas.edu/~witchel/S25-380L/papers/hardy88confused.pdf "The Confused Deputy"
[gondolin-architecture]: https://earendil-works.github.io/gondolin/architecture/ "Gondolin — architecture"
[gondolin-qemu-backend]: https://earendil-works.github.io/gondolin/qemu/ "Gondolin — QEMU backend"
[gondolin-security-design]: https://earendil-works.github.io/gondolin/security/ "Gondolin — security design"
[gondolin-vfs-providers]: https://earendil-works.github.io/gondolin/vfs/ "Gondolin — VFS providers"
[iron-proxy]: https://github.com/paradigmxyz/iron-proxy "Iron Proxy"
[landlock]: https://docs.kernel.org/userspace-api/landlock.html "Landlock"
[landrun]: https://github.com/Zouuup/landrun "landrun"
[lima-filesystem-mounts]: https://lima-vm.io/docs/config/mount/ "Lima — filesystem mounts"
[list-coding-agent-sandboxes]: https://gist.github.com/wincent/2752d8d97727577050c043e4ff9e386e "List of coding agent sandboxes"
[macaroons-cookies-with-contextual]: https://static.googleusercontent.com/media/research.google.com/en/us/pubs/archive/41892.pdf "Macaroons: Cookies with Contextual Caveats"
[nono-landlock]: https://nono.sh/docs/cli/internals/landlock "nono — Landlock"
[nono-networking]: https://nono.sh/docs/cli/features/networking "nono - networking"
[nono-security-model]: https://nono.sh/docs/cli/internals/security-model "nono — security model"
[protection-information-computer-systems]: https://www.cs.virginia.edu/~evans/cs551/saltzer/ "The Protection of Information in Computer Systems"
[sandbox-runtime]: https://github.com/anthropic-experimental/sandbox-runtime "sandbox-runtime"
[using-proxies-hide-secrets]: https://formal.ai/blog/using-proxies-claude-code/ "Using proxies to hide secrets from Claude Code"
[wasi-security-principles]: https://github.com/bytecodealliance/wasi.dev/blob/main/docs/security.md "WASI security principles"
