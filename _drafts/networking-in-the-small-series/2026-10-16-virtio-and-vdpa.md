---
title:  "Virtio, vhost and vDPA"
series: networking-in-the-small
category: programming
date: 2026-10-16
---

<!-- DRAFT / OUTLINE -->

An interface invented *because there was no hardware* ended up becoming the hardware contract. Virtio began as a way to stop pretending a VM had an emulated `e1000` NIC. Ten years later, SmartNICs and DPUs implement virtqueues directly in silicon—*virtio without the "virt"*.

The through-line is the separation of the data plane from the control plane, and where each one lives across the guest/host/hardware boundary.

- [The ladder: from emulation to silicon](#the-ladder-from-emulation-to-silicon)
- [Why SR-IOV broke what virtio fixed](#why-sr-iov-broke-what-virtio-fixed)
- [vDPA: hardware data plane, software control plane](#vdpa-hardware-data-plane-software-control-plane)
- [References](#references)

## The ladder: from emulation to silicon

1. **Emulation (`e1000`, `rtl8139`).** Software pretends to be legacy hardware; every register access traps into the VMM.
2. **Paravirtualization (`virtio`).** Drop the pretense: agree on a shared-memory ring ({% include xref.html url="/programming/ring-buffers.html" text="Ring buffers" %}) plus two doorbells (`kick` and `call`), with suppression (`NO_NOTIFY`, `EVENT_IDX`) to avoid VM exits.
3. **Moving the backend (`vhost`, `vhost-user`).** Hand guest memory mappings plus `ioeventfd`/`irqfd` to a host kernel thread (`vhost-net`) or a userspace switch (`vhost-user` + DPDK/OVS). The VMM steps out of the data path while the guest driver stays unchanged.
4. **Hardware passthrough (`SR-IOV` / `VFIO`).** Give the guest a virtual function directly via IOMMU and posted interrupts. Wirespeed, no host CPU in the data path.
5. **Virtio in hardware (`packed virtqueues` + `vDPA`).** The hardware speaks the virtio ring layout directly, while a software control plane mediates setup, feature negotiation, and migration.

## Why SR-IOV broke what virtio fixed

- Vendor-specific guest drivers (breaking guest portability and image uniformity).
- Live migration becomes hard: hardware state isn't standardized, and dirty-page tracking across DMA requires IOMMU/device support.
- Control-plane sprawl vs. keeping policy, switching, and fallback in the host.

## vDPA: hardware data plane, software control plane

- **Data plane:** standard virtio ring layout (especially packed virtqueues, which match the phase-tag shape silicon already builds—see {% include xref.html url="/programming/ring-buffers.html" text="Ring buffers" %}) executed directly by the NIC/DPU.
- **Control plane:** mediated by the host kernel's vDPA framework and VMM, so the guest sees an ordinary `virtio` device and can live-migrate between software `vhost` and hardware vDPA (or across vendors).
- **Virtio beyond VMs:** containers and bare-metal workloads talking to a SmartNIC/DPU through the same vendor-neutral virtio driver stack.

## References

- [Achieving network wirespeed in an open standard manner: introducing vDPA (Red Hat)](https://www.redhat.com/en/blog/achieving-network-wirespeed-open-standard-manner-introducing-vdpa)
- [Virtio without the "virt" (LWN.net)](https://lwn.net/Articles/805235/)
- [Virtio devices and drivers overview (Red Hat)](https://www.redhat.com/en/blog/virtio-devices-and-drivers-overview-headjack-and-phone)
- [QEMU Internals: vhost architecture (Stefan Hajnoczi)](http://blog.vmsplice.net/2011/09/qemu-internals-vhost-architecture.html)
- [Comparing virtio, NVMe, and io\_uring queue designs (Stefan Hajnoczi)](https://blog.vmsplice.net/2022/06/comparing-virtio-nvme-and-iouring-queue.html)
