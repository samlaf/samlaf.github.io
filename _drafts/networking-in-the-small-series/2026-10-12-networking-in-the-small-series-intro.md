---
title:  "Networking in the small"
category: programming
date: 2026-10-12
---

<!-- DRAFT. First pass after splitting from the Networking series. -->

{% include xref.html url="/programming/networking-in-the-large-series-intro.html" text="Networking in the large" %} follows the same IPC mechanisms across scopes from an application's RPC down to the Internet's links. This companion series stays inside one machine, where the wires are PCIe lanes, the queues live in shared RAM, and the boundaries are privilege rings, kernels, hypervisors and devices.

The same questions keep coming back, under different constraints. A PCIe tree is a switched packet network pretending to be a 1992 bus. Every fast I/O interface—NIC descriptor rings, NVMe, virtqueues, Xen rings, `io_uring`, `AF_XDP`—is shared memory plus a doorbell, shaped mainly by who sits on the other end and whether you trust them. And when software virtualizes a NIC, the data plane and control plane pull apart until silicon ends up implementing a paravirtual ring directly.

## The articles

1. **{% include xref.html url="/programming/interconnects-are-networks.html" text="Interconnects are networks" %}** — PCIe is a packet network wearing a 1992 bus costume. Where it puts reliability, why that doesn't violate the end-to-end argument, how enumeration is addressing and routing under another name, and why a PCIe address names the slot, not the card.
2. **{% include xref.html url="/programming/ring-buffers.html" text="Ring buffers" %}** — the one data structure under every fast boundary: shared memory plus a doorbell. NIC descriptor rings, NVMe, virtqueues, Xen, `io_uring` and `AF_XDP` compared on five axes, the last of which is trust.
3. **{% include xref.html url="/programming/a-packets-path-through-linux.html" text="A packet's path through Linux" %}** — from the NIC's DMA into a descriptor ring, through NAPI, `sk_buff` and the socket buffer, to `recv()`. Then the ways around it: `io_uring`, XDP, `AF_XDP`, DPDK and RDMA.
4. **{% include xref.html url="/programming/virtio-and-vdpa.html" text="Virtio, vhost and vDPA" %}** — from emulated NICs (`e1000`) to paravirtual rings (`virtio`), moving the backend out of the VMM (`vhost`, `vhost-user`), passthrough (`SR-IOV` / `VFIO`), and back into silicon with packed virtqueues and vDPA—wirespeed in hardware, control plane in software.

## How it fits with the other series

{% include xref.html url="/programming/networking-in-the-large-series-intro.html" text="Networking in the large" %} covers the protocols, naming and binding across machines, from IPC up to RPC. This series covers the machine boundary underneath it: buses, rings, kernel bypass and virtualized device I/O.
