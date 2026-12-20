---
title:  "A packet's path through Linux"
series: networking-in-the-small
category: programming
date: 2026-10-15
---

{% include xref.html url="/programming/interconnects-are-networks.html" text="Part 1" %} brought a packet across PCIe into host memory. {% include xref.html url="/programming/ring-buffers.html" text="Part 2" %} left it sitting in a NIC descriptor ring with its `DD` bit flipped. This article follows what happens next—from that ring to a process returning from `recv()`—and then looks at every way people go around it.

One number sets the frame. On a 100 Gbps link, a minimum-sized 64-byte Ethernet frame takes 84 bytes on the wire once you count the preamble and inter-frame gap: **148.8 million packets per second**, or **6.7 nanoseconds per packet**. Even at 1500 bytes, you have **123 nanoseconds**. A single DRAM miss is 60–100 ns. A syscall, an interrupt, a lock, or a heap allocation can each eat the entire budget on its own.

Linux's networking stack isn't slow because its authors were careless. It is slow because it is a general-purpose, multi-tenant router, firewall, traffic shaper and socket multiplexer sitting between untrusted hardware inputs and untrusted processes. Every stage on the path buys one of those properties. Every bypass—`io_uring`, XDP, `AF_XDP`, DPDK, RDMA—deletes a specific slice of the path, and gives up whatever that slice was buying.

- [The receive path, step by step](#the-receive-path-step-by-step)
  - [DMA and the RX ring](#dma-and-the-rx-ring)
  - [From interrupts to NAPI](#from-interrupts-to-napi)
  - [XDP, `sk_buff` and GRO](#xdp-sk_buff-and-gro)
  - [Steering across cores](#steering-across-cores)
  - [The stack, the socket queue and the copy](#the-stack-the-socket-queue-and-the-copy)
  - [The transmit path, in mirror](#the-transmit-path-in-mirror)
- [Where the time goes](#where-the-time-goes)
- [The ways around it](#the-ways-around-it)
  - [Amortize inside the kernel: GRO, TSO and `io_uring`](#amortize-inside-the-kernel-gro-tso-and-io_uring)
  - [Short-circuit at the ring: XDP and `AF_XDP`](#short-circuit-at-the-ring-xdp-and-af_xdp)
  - [Evict the kernel: DPDK](#evict-the-kernel-dpdk)
  - [Evict the CPU: RDMA](#evict-the-cpu-rdma)
- [The pattern underneath](#the-pattern-underneath)
- [References](#references)

## The receive path, step by step

Here is the journey a packet takes from the wire to a user buffer on an ordinary Linux socket:

```
  wire
   │
   ▼
┌──────────────────────────────────────────────────────────┐
│ NIC (MAC, checksum, RSS hash → pick RX queue)            │
│   PCIe MemWr DMA into pre-posted buffer (L3 via DDIO)    │
│   writeback RX descriptor (len, hash, flags, DD bit)     │
│   raise MSI-X interrupt (subject to coalescing timer)    │
└───────────────────────────┬──────────────────────────────┘
                            │ hardirq
                            ▼
┌──────────────────────────────────────────────────────────┐
│ Driver IRQ handler                                       │
│   mask queue IRQ, napi_schedule() → raise NET_RX_SOFTIRQ │
└───────────────────────────┬──────────────────────────────┘
                            │ softirq / ksoftirqd
                            ▼
┌──────────────────────────────────────────────────────────┐
│ NAPI poll loop (up to budget = 64 packets per poll)      │
│   1. run XDP hook (raw frame, before sk_buff exists!)    │
│      └─ XDP_DROP / XDP_TX / XDP_REDIRECT (e.g. AF_XDP)   │
│   2. allocate & populate sk_buff (or merge via GRO)      │
│   3. refill RX ring with fresh buffers, ring tail bell   │
└───────────────────────────┬──────────────────────────────┘
                            │ XDP_PASS
                            ▼
┌──────────────────────────────────────────────────────────┐
│ Kernel stack                                             │
│   tc ingress / packet taps (tcpdump) / bridge            │
│   IP routing & netfilter (PREROUTING → INPUT)            │
│   TCP/UDP demux, state machine, ACKs, reordering         │
│   enqueue sk_buff onto socket's sk_receive_queue         │
│   wake sleeping thread (sk_data_ready → epoll)           │
└───────────────────────────┬──────────────────────────────┘
                            │ syscall: recv()
                            ▼
┌──────────────────────────────────────────────────────────┐
│ User space                                               │
│   copy payload from kernel sk_buff → user buffer         │
│   free sk_buff, return byte count                        │
└──────────────────────────────────────────────────────────┘
```

Every arrow in that picture is a handoff across a boundary—silicon to driver, interrupt to softirq, driver to protocol stack, kernel to user space—and almost every one has its own queue, its own backpressure, and its own failure mode.

### DMA and the RX ring

The NIC cannot allocate host memory. Before a single packet arrives, the driver allocates buffers (modern drivers pull pages from a per-queue `page_pool` to avoid hitting the kernel's global page allocator on every packet), maps them for DMA through the IOMMU if one is active, writes their DMA addresses into the RX descriptor ring, and updates the NIC's tail register with an MMIO write.

When a frame arrives on the wire, the NIC checks the FCS, computes an RSS hash over the packet headers to choose one of its RX queues, and issues a PCIe `MemWr` TLP to DMA the payload into the next posted buffer. On modern server CPUs with Direct Data I/O (DDIO, or equivalent cache-stashing), that DMA write lands directly in the CPU's L3 cache rather than DRAM—as long as the working set of the RX ring fits inside the L3 slice allocated to I/O. Once the ring overflows that slice, every packet turns into a DRAM round trip.

Next, the NIC writes back completion metadata (length, checksum status, RSS hash, and the `DD` bit) into the descriptor itself, and raises an MSI-X interrupt for that queue. To keep light-to-moderate traffic from firing an interrupt per frame, the NIC holds off the interrupt behind a hardware coalescing timer or frame-count threshold (configurable via `ethtool -C`).

### From interrupts to NAPI

Interrupting the CPU on every packet breaks down catastrophically under load. Mogul and Ramakrishnan named the failure mode **receive livelock** in 1996: as packet arrival rate rises, the CPU spends 100% of its cycles taking hardware interrupts and queueing packets, leaving zero cycles for the protocol stack or user processes to drain them. Throughput doesn't plateau; it collapses to zero.

Linux's answer is **NAPI** (New API), which switches dynamically from push to pull:

1. The first packet triggers an MSI-X hardirq.
2. The driver's hardirq handler does almost nothing: it masks further interrupts on that RX queue, calls `napi_schedule()` to put the queue's `napi_struct` on the current CPU's poll list, raises `NET_RX_SOFTIRQ`, and returns.
3. The softirq handler (`net_rx_action`) calls the driver's `poll()` function in a loop, draining up to `weight` packets (typically 64) per poll and up to `netdev_budget` packets (default 300) or 2 ms per softirq invocation. If more work remains, it yields to `ksoftirqd` so user processes aren't starved forever.
4. Only when a poll drains fewer than `weight` packets—meaning the ring caught up—does NAPI call `napi_complete_done()` and unmask the queue's interrupt.

{% include xref.html url="/programming/control-data-or-demand.html#two-hybrid-patterns" text="Control, data or demand" %} calls this **Hybrid A** (push one small signal, pull the batch). Light traffic gets low latency from the interrupt; heavy traffic pays zero interrupts and becomes pure polling.

### XDP, `sk_buff` and GRO

Inside the driver's NAPI poll function, the driver now holds a raw frame in a DMA buffer. Two things happen here that decide the ceiling for everything above.

First, if an **XDP** (eXpress Data Path) eBPF program is attached to the interface, it runs *right now*, on the raw page, before any kernel networking metadata has been allocated. If XDP returns `XDP_DROP` or `XDP_TX` or `XDP_REDIRECT`, the rest of the Linux stack never hears about the packet.

Second, if the packet continues into Linux, the driver allocates and populates an `sk_buff`—the kernel's universal packet descriptor. An `sk_buff` is roughly 232 bytes (four cache lines before you touch a byte of payload). It holds pointers into the packet buffer (`head`, `data`, `tail`, `end`), plus room for protocol offsets, checksum state, VLAN tags, RSS hash, timestamps, netfilter marks, cgroup and network-namespace pointers, and reference counts for cloning. That struct is the price of generality: every subsystem downstream—bridging, `tc`, `iptables`/`nftables`, `tcpdump`, IPsec, TCP, sockets—speaks `sk_buff`.

To keep from paying that per-packet stack walk 8 million times a second on bulk TCP, NAPI runs **GRO** (Generic Receive Offload) right as packets leave the driver. GRO buffers consecutive in-order segments belonging to the same TCP (or UDP/tunnel) flow and stitches their payloads into a single super-packet—up to 64 KB—chained onto one `sk_buff`. Instead of walking IP, netfilter, TCP, and the socket queue 45 times for 45 × 1500-byte frames, the kernel walks them once. That turns a 123 ns per-packet budget into a ~5 µs per-super-packet budget, which is the main reason ordinary Linux TCP can saturate 100 Gbps links on large streams.

### Steering across cores

A modern NIC has dozens of RX queues, each with its own MSI-X vector pinned to a CPU core. **RSS** (Receive Side Scaling) hashes the packet's 5-tuple in hardware so every packet of a given flow lands on the same RX queue, preserving in-order delivery without cross-core locking inside the driver.

RSS keeps a flow on one core, but not necessarily the *right* core. If the NIC interrupts core 3 while the application thread calling `recv()` is running on core 19, every cache line of the packet and the socket struct has to bounce across the interconnect between cores. Linux layers three progressively stronger fixes on top of RSS:

- **RPS** (Receive Packet Steering): software RSS, for NICs with a single queue—hashes the packet on the IRQ core and enqueues it onto another core's backlog with an IPI.
- **RFS** (Receive Flow Steering): tracks which CPU last called `recv()` on each socket, and steers packets in software to that core.
- **aRFS** (Accelerated RFS): pushes that mapping down into the NIC's hardware flow table, so the NIC itself DMAs the packet into the L3 cache of the exact core running the application.

### The stack, the socket queue and the copy

Once an `sk_buff` (or GRO super-packet) leaves NAPI, it runs the gauntlet:

1. **Taps and ingress hooks:** packet taps (`AF_PACKET` / `tcpdump`) clone the `sk_buff` metadata if active; `tc` ingress classifiers/actions run; if the interface is enslaved to a bridge or OVS, forwarding happens here.
2. **IP layer:** verifies header length and checksum, runs netfilter `PREROUTING` (where connection tracking and NAT live), consults the routing table (FIB) to decide whether the packet is forwarded or locally delivered, and runs `INPUT` hooks.
3. **Transport layer (TCP/UDP):** looks up the destination socket in a hash table by 4-tuple, validates sequence numbers, updates the receive window and congestion/ACK state, handles out-of-order reassembly, and appends the `sk_buff` to the socket's `sk_receive_queue` (bounded by `rmem`—if the app falls behind, TCP's receive window closes; for UDP, the packet is dropped).
4. **Wakeup and copy:** `sk_data_ready()` wakes any thread blocked in `recv()` or `epoll_wait()`. When user space calls `recv()`, the kernel crosses the syscall boundary, takes the socket lock, copies the payload from the `sk_buff` pages into the user-supplied buffer, frees the `sk_buff` and returns the page to the pool, and returns to user space.

### The transmit path, in mirror

Sending reverses the pipeline, with three notable differences:

- **Copy first, unless zero-copy:** `send()` copies user bytes into kernel `sk_buff`s so the caller can immediately overwrite its buffer. `MSG_ZEROCOPY` avoids the copy by pinning the user's pages, but then user space cannot reuse the buffer until the kernel posts a completion notification on the socket's error queue—and for small writes, the page pinning and notification cost more than the copy.
- **Deferred segmentation (GSO / TSO):** TCP hands down a 64 KB `sk_buff` and lets the NIC slice it into MTU-sized segments in hardware (**TSO**), or lets the driver slice it just before the ring (**GSO**).
- **Queueing disciplines (`qdisc`):** between the IP layer and the NIC's TX ring sits the traffic control layer (`fq`, `fq_codel`, `htb`). Fair Queueing (`fq`) paces packets out on timers—which modern congestion control like BBR depends on—before the driver maps the `sk_buff` fragments into the TX descriptor ring and writes the MMIO tail doorbell (batched via `xmit_more` when several packets are queued together). When the NIC finishes transmitting, a TX completion interrupt fires so the driver can unmap and free the `sk_buff`s.

## Where the time goes

Stepping back from the code, the overhead in the standard path comes from five distinct taxes—and notice that each one corresponds to a real guarantee the kernel is providing:

1. **Per-packet metadata and memory management.** Allocating, initializing, refcounting and freeing an `sk_buff`, plus DMA mapping and page recycling. This is why small packets hurt so much more than big ones: the tax is per packet, not per byte.
2. **Privilege and scheduling crossings.** Hardirq entry, softirq dispatch, thread wakeup, `epoll_wait()`, and `recv()`/`send()`. Each boundary crossing flushes or pollutes CPU state and pays hardware vulnerability mitigations.
3. **Data copies and cache-line bounces.** Copying bytes from kernel buffers into user buffers (and back on TX), plus moving packet headers and socket locks between the core that serviced the NIC and the core running the application.
4. **Generality hooks.** Network namespaces, cgroups, netfilter/conntrack, routing tables, `tc`, `qdisc`, packet taps. Even when a rule table is empty, the hooks and branches live in the hot path.
5. **The POSIX socket contract.** A byte stream with copy-safe buffers, arbitrary per-call sizes, and independent file descriptors prevents user space and hardware from sharing memory directly.

At 100 Gbps with 64 KB GRO super-packets, you have ~5 µs per super-packet and the kernel easily keeps up. At 100 Gbps with 64-byte packets (DNS, DDoS filtering, L4 load balancing, market data, tiny RPCs), GRO can't merge across unrelated flows, you have 6.7 ns per packet, and every one of those five taxes is fatal.

## The ways around it

Kernel bypass is usually taught as a pile of competing acronyms. It is clearer read as a ladder ordered by **how much of the Linux path you delete**—and what you have to build or give up in exchange.

| Mechanism | What it skips | Who owns the NIC | Who runs TCP/IP | Payload copy? | Trust boundary |
| --- | --- | --- | --- | --- | --- |
| **Sockets + GRO/TSO** | per-packet stack walk (coalesced) | kernel | kernel | yes (unless `MSG_ZEROCOPY`) | process ↔ kernel |
| **`io_uring` (net)** | syscalls (amortized via rings + `SQPOLL`) | kernel | kernel | yes (unless zero-copy TX/RX) | process ↔ kernel |
| **XDP (eBPF)** | `sk_buff`, stack, user space | kernel | kernel (or none) | no | verified eBPF in kernel |
| **`AF_XDP`** | `sk_buff`, kernel TCP/IP, copy | kernel (shared per queue) | user space | no (UMEM) | process ↔ kernel (UMEM offsets) |
| **DPDK** | entire kernel data path | user space (NIC or VF) | user space (or none) | no (hugepages) | process ↔ silicon (IOMMU) |
| **RDMA (IB / RoCEv2)** | kernel *and* remote CPU (one-sided) | NIC hardware (QPs) | NIC silicon | no (direct DMA to app RAM) | app ↔ NIC (MRs + RKeys) |

### Amortize inside the kernel: GRO, TSO and `io_uring`

The cheapest optimization is to stay inside Linux and stop paying the two worst per-packet taxes: stack walks and syscalls.

GRO and TSO amortize the stack walk across dozens of packets. **`SO_BUSY_POLL`** lets a thread spin briefly on the NAPI queue inside `recv()`/`epoll_wait()` before sleeping, trading a bit of CPU for lower tail latency by cutting out the interrupt and wakeup path.

**`io_uring`** attacks the syscall boundary using the shared-memory submission and completion rings from {% include xref.html url="/programming/ring-buffers.html#io_uring" text="Part 2" %}: batch dozens of `recv`/`send` operations into one `io_uring_enter` (or zero syscalls with `SQPOLL`), use multishot receives with provided-buffer rings so the kernel picks a buffer when data arrives, and use `IORING_OP_SEND_ZC` (and on newer kernels, zero-copy receive backed by NIC header/data split and registered memory) to drop the payload copy. You keep the entire Linux TCP/IP stack, namespaces, firewalling and tooling.

### Short-circuit at the ring: XDP and `AF_XDP`

When you can't afford `sk_buff` allocation at all, you have to intercept the packet inside the NAPI poll loop.

**XDP** runs a verified eBPF program on the raw DMA buffer the moment the driver pulls a descriptor off the RX ring. The program reads or rewrites packet bytes in place and returns one of five verdicts:

- `XDP_DROP` — discard the frame immediately and recycle the page. This is how edge proxies drop volumetric DDoS floods at tens of millions of packets per second per core before the kernel allocates a single `sk_buff`.
- `XDP_TX` — bounce the (possibly rewritten) frame straight back out the same NIC's TX ring. L4 load balancers like Meta's Katran encapsulate incoming packets and hairpin them back out at line rate without ever touching the IP stack.
- `XDP_REDIRECT` — forward to another NIC, another CPU, or an `AF_XDP` socket.
- `XDP_PASS` — hand the packet up to the normal Linux stack as usual.

That last verdict is what makes XDP so practical: **selective bypass**. SSH, BGP, control-plane traffic and slow-path flows keep using ordinary Linux sockets; only the hot path short-circuits.

**`AF_XDP`** extends that selective bypass into user space. An XDP program redirects selected queues or flows into a user-space `XSK` socket backed by a registered **UMEM** region and four rings (`fill`, `rx`, `tx`, `completion`), as {% include xref.html url="/programming/ring-buffers.html#af_xdp" text="Part 2" %} laid out. In zero-copy mode, the NIC DMAs packets straight into the user process's UMEM buffers. Unlike DPDK, the kernel still owns the NIC: `ip`, `ethtool`, permissions and the rest of the queues stay intact. The catch is that once a packet lands in UMEM, you have raw Ethernet frames—if you want TCP, you have to run a user-space stack on top.

### Evict the kernel: DPDK

**DPDK** (Data Plane Development Kit) takes the next step: remove the kernel from the data path completely. You unbind a NIC (or an SR-IOV virtual function) from its Linux kernel driver and bind it to `vfio-pci`. A user-space Poll Mode Driver (PMD) maps the NIC's PCIe BARs into the process, allocates DMA rings in pinned hugepages (with the IOMMU programmed via VFIO to keep DMA inside that process's memory), pins dedicated CPU cores, and spins in an infinite poll loop with interrupts turned off.

What disappears: hardirqs, softirqs, NAPI, `sk_buff`s, syscalls, context switches, and copies. A single core can forward tens of millions of 64-byte packets per second with deterministic microsecond latency.

What you pay:
- **Burned cores.** A polling thread sits at 100% CPU whether traffic is 100 Mpps or zero.
- **No kernel ecosystem.** The NIC vanishes from `ip`, `iptables`, `tcpdump`, and standard sockets.
- **No kernel TCP/IP.** DPDK gives you raw Ethernet frames (plus `rte_ring` queues between threads). Anything above Layer 2—ARP, IP, TCP, TLS—must be built or linked into user space (VPP, F-Stack, Seastar, Ans).

### Evict the CPU: RDMA

DPDK eliminates the OS, but the host CPU is still reading descriptors, parsing headers, running transport state machines, and touching every packet. **RDMA** (Remote Direct Memory Access—InfiniBand, RoCEv2 over Ethernet, or iWARP over TCP) moves the transport protocol itself into the NIC's silicon.

The programming model changes completely:

1. **Control plane (via the kernel):** user space opens a device via `ibverbs`, creates **Queue Pairs** (QPs—each a send queue + receive queue + completion queue), and **registers Memory Regions** (MRs). The kernel pins those physical pages, programs the NIC's page table (MTT) and IOMMU, and hands back keys (`LKey` for local access, `RKey` for remote access).
2. **Data plane (straight to silicon):** user space writes a Work Queue Element (WQE) into its queue pair in RAM and rings the NIC's MMIO doorbell directly—no syscall, no kernel. The NIC's hardware engine segments messages, adds transport headers, handles ACKs and retransmissions, and DMAs straight from or into the registered user memory.

RDMA supports two-sided verbs (`SEND`/`RECV`, where the remote CPU posts receive buffers) and **one-sided verbs** (`RDMA READ`, `RDMA WRITE`, atomics). With a one-sided verb, a client supplies a remote virtual address and `RKey`, and the remote NIC DMAs straight into or out of the remote process's RAM **without involving the remote CPU at all**. That is why distributed shared-buffer-pool databases like FaRM ({% include xref.html url="/programming/carving-a-database-at-its-joints.html" text="Carving a database at its joints" %}) and ML training collectives run over RDMA: single-digit microsecond latency and near-zero remote CPU cost.

RDMA is not free magic, either. Kalia, Kaminsky and Andersen showed that naive RDMA code quickly bottlenecks on PCIe round trips and NIC-internal QP cache misses (the NIC only caches state for a bounded number of active QPs; blow past it and the NIC starts thrashing host RAM over PCIe). And running RDMA over Ethernet (**RoCEv2**) historically depended on a **lossless** network using Priority Flow Control (PFC) plus ECN/DCQCN—because classic InfiniBand hardware assumed drops were rare and fell off a cliff on packet loss. PFC brings its own nightmares (head-of-line blocking, pause storms, deadlocks across switches). That tension is why newer datacenter transports—AWS's **SRD** (Scalable Reliable Datagram) in Nitro cards, Google's Falcon, and Ultra Ethernet—keep transport offload in NIC silicon while dropping the lossless-fabric requirement, spraying packets across multiple paths and tolerating out-of-order delivery in hardware.

## The pattern underneath

Look across every rung of that ladder and two patterns from the rest of these series show up immediately.

**First: the control plane stays in the kernel while the data plane migrates toward silicon.** Even in DPDK and RDMA, the kernel isn't gone—it moves out of the hot path and into setup. `vfio-pci` owns IOMMU isolation and device assignment. `ibverbs` owns memory registration, pinning, and `RKey` issuance. XDP and `AF_XDP` let the kernel own NIC configuration and privilege checks while packets bypass the stack. Cutting the kernel out of *every packet* works precisely because the kernel still arbitrates *who gets to talk to which memory and which queues*.

**Second: every jump in speed narrows the contract.** POSIX sockets promise arbitrary byte streams, copy-safe buffers, multi-tenant isolation, firewalling, and live introspection on every flow. `io_uring` narrows the syscall contract. `AF_XDP` narrows buffers to offsets in a pre-registered UMEM. DPDK narrows NIC sharing to whole devices or VFs. RDMA narrows communication to pinned memory regions and hardware-fixed verbs. You don't beat Linux by writing a cleverer `sk_buff`; you beat it by deleting guarantees your workload doesn't need.

Now put a hypervisor and a guest VM on top of this NIC, and the exact same ladder repeats one boundary higher: emulated NICs, virtio rings backed by the host kernel (`tap` and `vhost-net`), virtio rings backed by a host DPDK switch (`vhost-user`), hardware passthrough (`SR-IOV`/`VFIO`), and finally **vDPA**—where the NIC itself speaks the virtio ring layout while software keeps the control plane. That is {% include xref.html url="/programming/virtio-and-vdpa.html" text="Part 4" %}.

## References

- J. Damato, [Monitoring and Tuning the Linux Networking Stack: Receiving Data](https://blog.packagecloud.io/monitoring-tuning-linux-networking-stack-receiving-data/) (Packagecloud).
- J. C. Mogul and K. K. Ramakrishnan, [Eliminating Receive Livelock in an Interrupt-Driven Kernel](https://www.usenix.org/conference/usenix-1996-annual-technical-conference/eliminating-receive-livelock-interrupt-driven), USENIX ATC 1996 (extended in ACM TOCS, 1997).
- Linux kernel documentation: [NAPI](https://docs.kernel.org/networking/napi.html), [Scaling in the Linux Networking Stack](https://docs.kernel.org/networking/scaling.html), and [AF_XDP](https://docs.kernel.org/networking/af_xdp.html).
- T. Høiland-Jørgensen et al., [The eXpress Data Path: Fast Programmable Packet Processing in the Operating System Kernel](https://people.netfilter.org/hawk/papers/xdp_conext18.pdf), ACM CoNEXT 2018.
- A. Kalia, M. Kaminsky and D. G. Andersen, [Design Guidelines for High Performance RDMA Systems](https://www.usenix.org/conference/atc16/technical-sessions/presentation/kalia), USENIX ATC 2016.
- L. Shalev et al., [A Cloud-Optimized Transport Protocol for Elastic and Scalable HPC](https://doi.org/10.1109/MM.2020.3016891) (AWS SRD), IEEE Micro, 2020.
