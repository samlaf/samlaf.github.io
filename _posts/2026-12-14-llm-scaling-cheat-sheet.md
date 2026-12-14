---
title:  "LLM scaling techniques cheat sheet"
description: "A one-table map of the techniques that scale LLM training and inference, from disks and wires up to sampling and search, and the bottlenecks each one relieves."
category: programming
date:   2026-12-14
---

Transformers won the [hardware lottery](https://arxiv.org/abs/2009.06489) by getting rid of recurrence: the whole sequence becomes one big matmul, and GPUs love big matmuls. What took me longer to notice is that next-token prediction is the same idea applied to the *loss*. With a causal mask and teacher forcing, a single forward pass over a 4k-token sequence yields 4k training examples, with no sequential rollout. That move — remove a sequential dependency, or hide the cost of one — comes back at every layer of the stack, from pipeline schedules to speculative decoding. It isn't the only move, though. Most of the other techniques fight over bytes: how many fit on a GPU, how fast they move between memory and the chip, and how fast they cross the network. A few save tokens, or save the cost of a full-scale run that goes wrong.

The table places each technique twice. Its row is its layer of the stack, from the lowest (disks and wires) to the highest (what the model is trained to predict and how we sample from it). Its column is the bottleneck it mainly relieves. The columns fall into four groups. *Waiting* covers steps that wait on a previous step, and hardware that sits idle behind a straggler, padding, or a failed node. *On one GPU* and *between GPUs* cover bytes and FLOPs. *Learning* covers tokens, and full-scale runs too expensive to get wrong. Many techniques relieve more than one bottleneck. FP8 saves arithmetic, memory, and bandwidth at once, but it sits under FLOPs. Color and border say whether a technique is used in training, inference, or both. Each entry below names open implementations where they exist.

{% include llm-scaling-cheat-sheet/matrix.html %}

A few patterns jump out:

- **Parallelism is mostly about fitting.** Communication × memory is the fullest cell in the table: most ways to split work across GPUs exist so the model and its state fit at all.
- **Waiting is fought high in the stack, bytes low.** Sequential steps show up only from architecture upward. The byte columns are filled mostly by communication and kernels.
- **Learning is training-only.** Every technique under tokens and trial runs is used only in training.
- **Architecture is entirely "both".** Anything that changes the math changes it everywhere. Inference-only techniques mostly sit in two places: the bytes of weights and KV cache (memory and bandwidth), and one-token-at-a-time decoding (sequential steps).
- **The same sampling machinery serves both phases.** RL's objective is training-only, but its rollouts are just inference running inside the training loop, which is why RL stacks bolt a serving engine onto a trainer.
- **DeepSeek's open releases cluster in communication.** Of what DeepSeek released in its [Open Source Week](https://github.com/deepseek-ai/open-infra-index), most moves tokens between experts or hides that traffic: DeepEP, EPLB, DualPipe, and the serving write-up. Their H800s have cut-down NVLink bandwidth and their models are heavily MoE, so that was the bottleneck they had to engineer around.

^

- [Storage & I/O](#storage--io)
- [Communication & parallelism](#communication--parallelism)
- [Kernels & numerics](#kernels--numerics)
- [Architecture](#architecture)
- [Optimization & tuning](#optimization--tuning)
- [Objective & data](#objective--data)
- [Sampling & search](#sampling--search)
- [References](#references)

## Storage & I/O

**Async checkpointing.** Copy weights and optimizer state to host memory, then write to storage in the background while training continues. At large scale, how often you can checkpoint is a trade-off between write cost and how often the cluster fails.

**Fault tolerance / hot spares.** With tens of thousands of GPUs, some component fails every few hours. Meta's [Llama 3 report](https://arxiv.org/abs/2407.21783) counts 419 unexpected job interruptions in 54 days of pre-training, about 78% of them from confirmed or suspected hardware faults. Big runs keep spare nodes on standby, detect stragglers and bad hardware automatically, and restart from the last checkpoint; the number that matters is *goodput* (useful training time), not uptime.

**Data pipelines.** Filter, deduplicate, and tokenize petabytes of raw text before training sees it: boring, and essential. DeepSeek's [smallpond](https://github.com/deepseek-ai/smallpond) runs DuckDB on top of 3FS; Hugging Face's [datatrove](https://github.com/huggingface/datatrove) is another open option.

**Distributed file systems.** Training reads data at random and writes checkpoints in bursts; serving looks up cached KV blocks. All three need storage whose bandwidth grows with the cluster. DeepSeek's [3FS](https://github.com/deepseek-ai/3FS) exposes disaggregated SSDs over RDMA, with strong consistency via chain replication (CRAQ), and serves all three from one system.

**KV / prefix cache reuse.** Requests that share a prefix (a system prompt, earlier turns of a chat) can reuse the attention keys and values already computed for it instead of re-running prefill. SGLang's [RadixAttention](https://arxiv.org/abs/2312.07104) finds shared prefixes with a radix tree. Caches get tiered from GPU memory to CPU RAM to SSD: Moonshot's [Mooncake](https://arxiv.org/abs/2407.00079) builds its whole serving system around such a pool, and DeepSeek serves its context cache from disk.

## Communication & parallelism

**Data parallel.** Every GPU holds a full copy of the model, processes a different slice of the batch, and gradients are averaged with an all-reduce each step. Simple and efficient, until the model no longer fits on one GPU.

**ZeRO / FSDP.** Shard optimizer state, gradients, and eventually parameters across the data-parallel ranks ([ZeRO](https://arxiv.org/abs/1910.02054) in DeepSpeed, FSDP in PyTorch); all-gather the parameters just before a layer needs them and reduce-scatter gradients after. More network traffic in exchange for a huge memory saving.

**Pipeline parallel.** Put different layers on different devices and pass activations between them. The naive version leaves most devices idle (the "bubble"); splitting the batch into micro-batches and interleaving one-forward-one-backward (1F1B) schedules keeps them busy. Later schedules shrink the bubble further. [Zero-bubble](https://arxiv.org/abs/2401.10241) schedules split the backward pass so its pieces fill the gaps. DeepSeek's [DualPipe](https://github.com/deepseek-ai/DualPipe) feeds micro-batches in from both ends, so one chunk's computation hides another chunk's communication, at the cost of keeping two copies of the model parameters.

**Gradient accumulation.** Sum gradients over several micro-batches before taking an optimizer step. It lets you hit a target batch size with fewer GPUs, or with less memory per GPU.

**DiLoCo.** Workers take many local optimizer steps and only synchronize occasionally. This cuts communication by orders of magnitude, which makes training across poorly connected clusters or datacenters practical.

**Tensor parallel.** Split each matmul across GPUs by rows or columns ([Megatron-style](https://arxiv.org/abs/1909.08053)). It needs an all-reduce inside every layer, so it's only practical over fast in-node links like NVLink. Used for serving big models too.

**Context parallel / ring attention.** Split the *sequence* across devices, passing key/value blocks around a ring so each device eventually attends to the whole context. This is how million-token contexts fit.

**Expert parallel.** Place different MoE experts on different devices. Each token has to be sent to the devices holding its chosen experts and back again — an all-to-all — so the network becomes the bottleneck.

**MoE all-to-all kernels.** Expert parallelism's all-to-all sends many small, uneven messages that change every step, which generic collectives handle poorly. Dedicated kernels dispatch tokens to experts and combine the results over NVLink and RDMA, often in FP8, with high-throughput versions for training and prefill and low-latency ones for decoding. DeepSeek's [DeepEP](https://github.com/deepseek-ai/DeepEP) and Perplexity's [pplx-kernels](https://github.com/perplexityai/pplx-kernels) are open examples.

**Expert load balancing.** Some experts are more popular than others, and the GPUs holding them become the stragglers everyone waits on. A balancer duplicates the most popular ("hot") experts and packs experts onto GPUs to even out the load. DeepSeek's [EPLB](https://github.com/deepseek-ai/eplb) is a small open example.

**Comm/compute overlap.** The general trick behind half of this section: in the backward pass, all-reduce layer L's gradients while layer L−1 is still computing its own; in the forward pass, fetch the next layer's parameters while the current one computes. A well-tuned run hides almost all communication behind computation.

**Continuous batching.** Instead of waiting for a whole batch of requests to finish, the server swaps finished sequences out and new ones in at every decoding step. This is the single biggest throughput win in LLM serving.

**Prefill/decode disaggregation.** Prefill (processing the prompt) is compute-bound; decode (generating tokens) is memory-bandwidth-bound. Running them on separate pools of GPUs lets each be batched and parallelized differently.

**Wide-EP serving.** Spread experts across many nodes so each GPU holds only a few, and batch hard so each expert sees enough tokens to stay busy. DeepSeek's [write-up](https://github.com/deepseek-ai/open-infra-index/blob/main/202502OpenSourceWeek/day_6_one_more_thing_deepseekV3R1_inference_system_overview.md) on serving V3/R1 is probably the most concrete public account: each prefill unit spans 4 nodes with 32-way expert parallelism, each decode unit spans 18 nodes with 144-way, and both overlap computation with communication and balance load separately. The SGLang team [built the same design](https://lmsys.org/blog/2025-05-05-large-scale-ep/) in open source on 96 H100s.

## Kernels & numerics

**FP8 / 4-bit training.** Do the matmuls in low precision (with fine-grained scaling factors) while keeping master weights and sensitive operations in higher precision. Each halving of precision roughly doubles throughput and halves memory traffic. DeepSeek-V3 was one of the first frontier-scale models trained in FP8. Libraries do the hard part: NVIDIA's [Transformer Engine](https://github.com/NVIDIA/TransformerEngine), and DeepSeek's small, readable [DeepGEMM](https://github.com/deepseek-ai/DeepGEMM), which also covers the grouped matmuls MoE needs.

**Activation checkpointing.** Throw away intermediate activations in the forward pass and recompute them during the backward pass. Trades roughly 30% more compute for a large memory saving, which you then spend on bigger batches or models.

**FlashAttention.** Compute attention in tiles that fit in on-chip SRAM so the full N×N attention matrix is never written to GPU memory (HBM). The bottleneck was memory traffic, not arithmetic.

**Kernel fusion.** Merge chains of small operations (normalization, activation, residual add) into one kernel so data is read from HBM once instead of several times. Compilers like `torch.compile` and Triton do much of this automatically.

**Tensor-core-friendly shapes.** Pick hidden sizes, head dimensions, and vocabulary sizes that are multiples of what tensor cores tile well. Boring, and worth double-digit percentage speedups.

**Decode attention kernels.** A decoding step attends one new query per sequence to a long KV cache, so splitting the work by query leaves most of the GPU idle. [Flash-Decoding](https://crfm.stanford.edu/2023/10/12/flashdecoding.html) also splits along the cached sequence and merges the partial results. Serving engines ship kernels tuned for paged caches and many attention variants, such as [FlashInfer](https://github.com/flashinfer-ai/flashinfer), and DeepSeek's [FlashMLA](https://github.com/deepseek-ai/FlashMLA) for MLA on Hopper GPUs.

**PagedAttention.** Store the KV cache in fixed-size blocks, like OS virtual-memory pages, instead of one contiguous buffer per request. This removes fragmentation and lets requests share prefix blocks; it's the core idea of [vLLM](https://arxiv.org/abs/2309.06180).

**Weight / KV quantization.** Serve with int8, FP8, or 4-bit weights and a compressed KV cache. Decoding is memory-bound, so fewer bytes means more tokens per second and more concurrent requests per GPU.

## Architecture

**Attention over recurrence.** No step depends on the previous step's output, so the whole sequence trains in parallel. This is the original hardware-lottery win.

**SSMs / linear attention.** Mamba and its relatives bring recurrence back, but in a form that trains with a parallel scan and runs as a cheap recurrence at inference time. Tells you which property actually mattered: parallel training, not the absence of recurrence.

**Mixture of experts.** Route each token to a few of many expert sub-networks. You get many more parameters for the same compute per token; the price is paid in communication (see expert parallel).

**GQA / MQA.** Share key/value heads across several query heads. The KV cache shrinks by the sharing factor, which matters most at inference, where decoding is bound by reading that cache.

**MLA.** DeepSeek's multi-head latent attention compresses keys and values into a small latent vector, shrinking the KV cache even further than GQA while keeping quality.

## Optimization & tuning

**Critical batch size.** Past a certain batch size, doubling it no longer halves the number of steps ([McCandlish et al.](https://arxiv.org/abs/1812.06162)). This caps how much data parallelism helps, and the critical size grows during training, which is why batch size is often ramped up.

**AdamW / Muon.** AdamW with learning-rate warmup was the default for years. [Muon](https://kellerjordan.github.io/posts/muon/), which orthogonalizes each update, has become popular for getting the same loss with fewer tokens, and has been [scaled up](https://arxiv.org/abs/2502.16982) to large LLM training runs.

**WSD schedules.** Warmup-stable-decay: hold the learning rate constant for most of training and only decay at the end. You can branch a decayed checkpoint off at any point, so you don't have to commit to a run length up front.

**Stability tricks.** Pre-norm, QK-norm, z-loss on the logits, gradient clipping. A loss spike at scale can waste millions of dollars of compute, so these matter more than they look.

**μP / μTransfer.** Parameterize the model so the best learning rate and initialization stay the same as width grows. You tune on a small proxy model and transfer the settings, instead of sweeping at full scale.

**Scaling laws.** Fit power laws on small runs to predict the best model size, token count, and final loss before committing ([Kaplan](https://arxiv.org/abs/2001.08361), [Chinchilla](https://arxiv.org/abs/2203.15556)). Most hyperparameter search then happens on runs too small to cost much.

## Objective & data

**Self-supervision.** The labels come from the text itself, so there's no labeling bottleneck. This is what makes scaling the data possible in the first place.

**Teacher forcing + causal mask.** Every position predicts the next token, all in one pass, seeing the true previous tokens rather than the model's own guesses. One sequence, thousands of training examples, no sequential dependency. (BERT's masked LM is the alternative: both sides of context, but a loss on only ~15% of positions.)

**Sequence packing.** Concatenate several documents into each context window, with masks keeping them apart, so no compute is wasted on padding.

**RL (reward objective).** Instead of maximizing the likelihood of the next token in fixed data, maximize the reward-weighted likelihood of the model's own samples (policy gradient, PPO, GRPO). It's just a different loss, but one that needs the model to generate its own training data first — which brings back the sequential dependency teacher forcing removed (see async rollouts).

**Multi-token prediction.** Extra heads predict tokens t+2, t+3, … from the same hidden state, for a denser training signal per pass. At inference, the same heads can act as draft models for speculative decoding.

## Sampling & search

**Async rollouts.** Generating RL rollouts is sequential and slow, so separate inference fleets generate them while trainers consume slightly stale ones. You trade a little off-policyness for keeping both fleets busy.

**Rollout / serving engines.** RL training reuses serving stacks (vLLM, SGLang) for generation, syncing fresh weights into them periodically. Every inference optimization in this cheat sheet becomes a training optimization here.

**Speculative decoding.** A cheap draft model proposes several tokens; the big model checks them all in one parallel forward pass and keeps the longest prefix it accepts. It's teacher forcing reused at inference time.

**Best-of-N sampling.** Sample N answers in parallel and pick one with a reward model or majority vote. Embarrassingly parallel and a simple way to turn extra compute into accuracy.

**Parallel reasoning + verifiers.** Explore several reasoning paths at once and have a verifier (a model, unit tests, a proof checker) choose or merge them. This is test-time compute scaling — search in the literal sense.

## References

**Playbooks**

- [The Ultra-Scale Playbook](https://huggingface.co/spaces/nanotron/ultrascale-playbook) (Hugging Face): the best practical tour of 5D parallelism on GPUs
- [How to Scale Your Model](https://jax-ml.github.io/scaling-book/) (Google DeepMind): the same ground from the TPU and JAX side

**Lab reports**

- [DeepSeek-V3](https://arxiv.org/abs/2412.19437), and DeepSeek's [Open Source Week](https://github.com/deepseek-ai/open-infra-index)
- [The Llama 3 Herd of Models](https://arxiv.org/abs/2407.21783), especially section 3.3 on infrastructure and reliability

**Systems**

- Training: [Megatron-LM](https://arxiv.org/abs/1909.08053), [DeepSpeed](https://github.com/deepspeedai/DeepSpeed), [TorchTitan](https://arxiv.org/abs/2410.06511)
- Serving: [vLLM / PagedAttention](https://arxiv.org/abs/2309.06180), [SGLang / RadixAttention](https://arxiv.org/abs/2312.07104), [Mooncake](https://arxiv.org/abs/2407.00079), [DistServe](https://arxiv.org/abs/2401.09670)

**Papers, by layer**

- Parallelism: [ZeRO](https://arxiv.org/abs/1910.02054), [GPipe](https://arxiv.org/abs/1811.06965), [zero-bubble pipelines](https://arxiv.org/abs/2401.10241), [ring attention](https://arxiv.org/abs/2310.01889), [DiLoCo](https://arxiv.org/abs/2311.08105)
- Kernels: [FlashAttention](https://arxiv.org/abs/2205.14135), [FlashAttention-3](https://arxiv.org/abs/2407.08608), [Flash-Decoding](https://crfm.stanford.edu/2023/10/12/flashdecoding.html), [FlashInfer](https://arxiv.org/abs/2501.01005)
- Architecture: [Mamba](https://arxiv.org/abs/2312.00752), [GQA](https://arxiv.org/abs/2305.13245)
- Optimization: [μP (Tensor Programs V)](https://arxiv.org/abs/2203.03466), [critical batch size](https://arxiv.org/abs/1812.06162), [Muon at scale](https://arxiv.org/abs/2502.16982)
- Objective and sampling: [speculative decoding](https://arxiv.org/abs/2211.17192), [multi-token prediction](https://arxiv.org/abs/2404.19737)
- [The Hardware Lottery](https://arxiv.org/abs/2009.06489)
