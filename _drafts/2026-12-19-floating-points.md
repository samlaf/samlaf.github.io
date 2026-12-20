---
title:  "Where the exponent lives"
category: programming
date:   2026-12-19
---

A floating-point number is scientific notation in base two. It spends a fixed budget of bits on three things: a sign, an exponent that sets the scale, and a significand that holds the digits. Every format is a choice about how to split that budget. Exponent bits buy range. Significand bits buy precision.

For forty years that choice barely moved. IEEE 754 fixed it in 1985, and most programmers met only two formats: `float` (32 bits) and `double` (64 bits). Then deep learning arrived, and the budget began to shrink: to 16 bits, then 8, then 6 and 4. At 4 bits there is almost nothing left to split. The formats that work at that size do something new. They take the exponent out of the number and share it across a block of neighbours.

This post follows that path. It starts with how one float stores one number, shows what goes wrong as the bits run out, and ends with where the exponent lives in today's AI formats.

- [One number in 32 bits](#one-number-in-32-bits)
- [A float you can hold in your head](#a-float-you-can-hold-in-your-head)
- [The edges: zero, subnormals, infinity and NaN](#the-edges-zero-subnormals-infinity-and-nan)
- [Range or precision](#range-or-precision)
- [Moving the exponent out of the number](#moving-the-exponent-out-of-the-number)
  - [A worked block](#a-worked-block)
- [Keep the sum wide](#keep-the-sum-wide)
- [Takeaways](#takeaways)
- [References](#references)

## One number in 32 bits

In decimal, scientific notation writes 5.5 as 5.5 × 10⁰. In binary, 5.5 is 101.1₂, which we write as 1.011₂ × 2². A float stores exactly those pieces:

```
-5.5  =  -1.011₂ × 2²

sign   exponent    fraction
1      10000001    01100000000000000000000
       129 − 127 = 2
```

A 32-bit float (FP32) has 1 sign bit, 8 exponent bits and 23 fraction bits. Two tricks make those bits go further.

- **The hidden bit.** In binary, a normalized number always starts with 1. Since that bit is always 1, the format doesn't store it. The 23 stored bits hold the digits after the point, and the significand gets 24 bits of precision for the price of 23.
- **The bias.** The exponent field holds an unsigned number with 127 added. An exponent of 2 is stored as 129, and an exponent of −2 as 125. With the bias, positive floats sort in the same order as their bit patterns read as integers.

The value is (−1)<sup>sign</sup> × 1.fraction × 2<sup>exponent − 127</sup>. A 64-bit float (FP64, or `double`) works the same way with 11 exponent bits, 52 fraction bits and a bias of 1023. To see the fields change as you type a number, try Bartek Szopka's [interactive visualizer](https://bartaz.github.io/ieee754-visualization/) for FP64.

## A float you can hold in your head

FP32 has four billion bit patterns, too many to picture. Carl Burch's [tutorial](https://cburch.com/books/float/) uses a toy 8-bit format instead: 1 sign bit, 4 exponent bits with a bias of 7, and 3 fraction bits. It has only 256 patterns, and it behaves just like the real thing.

5.5 is 1.011₂ × 2², so its exponent field is 2 + 7 = 9, and it is stored as `0 1001 011`.

If every pattern stands for a number, the toy format covers 2⁻⁷ ≈ 0.0078 up to 1.111₂ × 2⁸ = 480. An 8-bit integer covers −128 to 127. The float reaches much smaller and much larger values with the same 8 bits. It pays for that range with precision: it holds only 4 significant bits.

**The gaps grow with the numbers.** Each power-of-two interval holds the same 8 values, one for each fraction pattern. Between 1 and 2, the values sit 1/8 apart. Between 32 and 64, they sit 4 apart: 48, 52, 56 and so on. The toy format can't store 51, so it rounds it to 52. The absolute error grows with the number, but the error relative to the number stays about the same. That is the whole point of floating point: it keeps a fixed number of significant digits at every scale.

**Ties round to even.** When a value falls exactly halfway, it rounds to the neighbour whose last bit is 0. Always rounding up would push every long sum a little high. Rounding to even pushes up half the time and down half the time.

**Arithmetic loses familiar laws.** Addition is still commutative, but it is no longer associative. In the toy format, take x = 1, y = 52 and z = −52:

- (x + y) + z: 1 + 52 rounds back to 52, and 52 − 52 = 0.
- x + (y + z): 52 − 52 = 0, and 1 + 0 = 1.

FP64 has the same problem at a smaller scale. Most decimal fractions have no finite binary form, just as 1/3 has no finite decimal form. 0.1 is stored as the nearest double, which is a little off, so `0.1 + 0.2` gives `0.30000000000000004`, not `0.3`. Each extra significand bit makes the gaps smaller, but no number of bits makes them go away. FP32 holds about 7 significant decimal digits, and FP64 about 16.

## The edges: zero, subnormals, infinity and NaN

The hidden bit has a catch: if every number starts with 1, the format can't store zero. IEEE 754 solves this by reserving the smallest and largest exponent patterns.

**All-zero exponent: subnormals.** Here the hidden bit becomes 0, and the exponent stays at the smallest normal exponent (−126 in FP32). These values fill the gap between zero and the smallest normal number with evenly spaced steps. This is *gradual underflow*. Without it, the format jumps from 1.2 × 10⁻³⁸ straight to 0, and x − y can round to zero even when x ≠ y. Zero itself lives here, as all bits zero. The sign bit still counts, so there is a −0 as well as a +0.

**All-one exponent: infinity and NaN.** A fraction of zero means ±infinity, which is what 1/0 or an overflow gives. Any other fraction means NaN, "not a number", which is what 0/0 or √−1 gives.

| | FP32 | FP64 |
|---|---|---|
| Largest | 3.4 × 10³⁸ | 1.8 × 10³⁰⁸ |
| Smallest normal | 1.2 × 10⁻³⁸ | 2.2 × 10⁻³⁰⁸ |
| Smallest subnormal | 1.4 × 10⁻⁴⁵ | 4.9 × 10⁻³²⁴ |
| Significant decimal digits | about 7 | about 16 |

These edges are not free. Meta's [2018 post](https://engineering.fb.com/2018/11/08/ai-research/floating-point-math/) lists subnormal support among the hardware costs of IEEE floats. In a narrow format, the reserved patterns also cost range. An 8-bit format with 4 exponent bits that reserves a whole exponent value for infinity and NaN tops out at 240. The common FP8 variant, E4M3, drops infinity and keeps a single NaN pattern, and so reaches 448. The 6- and 4-bit formats keep no special values at all: every pattern is a number.

## Range or precision

With the edges in place, a format comes down to one knob: how many bits go to the exponent and how many to the fraction.

![The bits of six formats, one square per bit, drawn at the same scale. Each row has a sign bit, then exponent bits, then fraction bits. FP32: 1 + 8 + 23. BF16: 1 + 8 + 7, the same exponent as FP32 with a shorter fraction. FP16: 1 + 5 + 10, the same length as BF16 but split the other way. FP8 E5M2: 1 + 5 + 2. FP8 E4M3: 1 + 4 + 3. FP4 E2M1: 1 + 2 + 1](/assets/floating-points/per-value-formats.svg)

| Format | Exponent bits | Fraction bits | Largest | Smallest normal | Gap just above 1 |
|---|---|---|---|---|---|
| FP64 | 11 | 52 | 1.8 × 10³⁰⁸ | 2.2 × 10⁻³⁰⁸ | 2.2 × 10⁻¹⁶ |
| FP32 | 8 | 23 | 3.4 × 10³⁸ | 1.2 × 10⁻³⁸ | 1.2 × 10⁻⁷ |
| TF32 | 8 | 10 | 3.4 × 10³⁸ | 1.2 × 10⁻³⁸ | 0.001 |
| BF16 | 8 | 7 | 3.4 × 10³⁸ | 1.2 × 10⁻³⁸ | 0.008 |
| FP16 | 5 | 10 | 65,504 | 6.1 × 10⁻⁵ | 0.001 |
| FP8 E5M2 | 5 | 2 | 57,344 | 6.1 × 10⁻⁵ | 0.25 |
| FP8 E4M3 | 4 | 3 | 448 | 0.016 | 0.125 |
| FP6 E3M2 | 3 | 2 | 28 | 0.25 | 0.25 |
| FP6 E2M3 | 2 | 3 | 7.5 | 1 | 0.125 |
| FP4 E2M1 | 2 | 1 | 6 | 1 | 0.5 |

Read the table from top to bottom and you can see deep learning choose range over precision, again and again.

**FP16 and BF16** have the same 16 bits split in opposite ways. FP16, from IEEE 754, keeps 10 fraction bits but tops out at 65,504. Small gradients fall below its smallest normal value and vanish, so training in FP16 needs *loss scaling*: multiply the loss by a large constant, then divide the gradients by it again. BF16, from Google Brain, is just FP32 with the low 16 bits cut off. It has the same range as FP32 and only 7 fraction bits. It needs no loss scaling, and converting from FP32 is a truncation. Neural networks turned out to tolerate coarse values far better than values that overflow or vanish, and BF16 became the default for training.

**TF32** is not a format you store. NVIDIA's tensor cores, since Ampere, read FP32 inputs, cut their fractions to 10 bits inside the matrix unit, and write FP32 outputs. The 19 bits that remain keep FP32's range and FP16's precision.

**FP8** comes in two flavours because one split doesn't fit all tensors. Graphcore's FP8 study found E4M3 works best for weights and activations, and E5M2 for gradients, which span a wider range. The same study points out that a format's bias is just a fixed scale: pick a different bias and the window of representable values slides up or down. That remark is the seed of the next section. If the bias is a scale, nothing forces the scale to live inside the format.

Meta's post makes a sharper complaint about the whole table: a standard float "keeps as much significand precision at 10^5 as at 10^-5". Network values are nearly Gaussian and mostly fall between −10 and 10, so a format could spend its bits where the values are.[^taper]

## Moving the exponent out of the number

At 4 bits, the knob has nowhere left to turn. FP4 E2M1 has eight magnitudes: 0, 0.5, 1, 1.5, 2, 3, 4 and 6. Its largest value is only 12 times its smallest non-zero one. No tensor fits in that.

The way out is to store the scale once for many values. Values that sit next to each other in a tensor tend to have similar sizes, so they can share one exponent and lose little. Each format then answers one question: how many values share each exponent?

| Where the exponent lives | Examples |
|---|---|
| Nowhere: the programmer fixes the scale | Fixed point; money stored as a count of cents |
| One per tensor | INT8 with a scale factor; FP8 with per-tensor scaling |
| One per block of 16 to 32 values | MSFP, MXFP8/6/4, NVFP4 |
| One per value | IEEE floats, BF16, plain FP8 |

**Block floating point** is an old idea from signal processing, where fixed-point chips used it to keep FFTs in range. Microsoft brought it to deep learning in 2020 with [MSFP](https://www.microsoft.com/en-us/research/blog/a-microsoft-custom-data-type-for-efficient-inference/). MSFP gives each "bounding box" of values one shared exponent. Inside the box, the math runs in fixed point, which is nearly as cheap as integer math, and the cost of scaling is spread over every value in the box. Microsoft reported that MSFP12 costs 4 times less than INT8, and MSFP16 3 times less than BF16, at comparable accuracy. Most models stayed within 1% of their FP32 accuracy at MSFP12. Some didn't: MobileNet-V1 fell to 86% of its FP32 accuracy.

**MX** (microscaling) turned the idea into an open standard in 2023, backed by AMD, Arm, Intel, Meta, Microsoft, NVIDIA and Qualcomm through the Open Compute Project. An MX block holds 32 values in FP8, FP6, FP4 or INT8, plus one 8-bit scale in a format called E8M0. E8M0 is all exponent and no fraction, so the scale is always a power of two, and applying it is a shift. The scale adds 8 bits per 32 values, so MXFP4 costs 4.25 bits per value.

**NVFP4**, on NVIDIA's Blackwell GPUs, changes two things. Its blocks hold 16 values instead of 32. And its block scale is an FP8 E4M3 number, so the scale can fall between powers of two. A second, FP32 scale covers the whole tensor and keeps the block scales in E4M3's range. NVFP4 costs 4.5 bits per value.

![Three block formats, drawn at the same scale as the figure above. MSFP12: one 8-bit exponent shared by 16 values, and each value is a sign bit and 3 fraction bits with no exponent of its own: 4.5 bits per value. MXFP4: one E8M0 scale, 8 exponent bits, shared by 32 values, and each value is a tiny float with a sign bit, 2 exponent bits and 1 fraction bit: 4.25 bits per value. NVFP4: one E4M3 scale, with a sign bit, 4 exponent bits and 3 fraction bits, shared by 16 of the same 4-bit values: 4.5 bits per value, plus one FP32 scale for the whole tensor](/assets/floating-points/block-formats.svg)

The figure shows one more difference. An MSFP value has no exponent of its own: inside a block, it is a plain fixed-point number. An MX or NVFP4 value is still a tiny float with a 2-bit exponent, so it keeps some range of its own on top of the shared scale.

### A worked block

Take four values that share one block: 0.12, −0.5, 2.9 and 0.03. Encode them MX-style in FP4.

1. **Pick the scale from the largest value.** The largest is 2.9, which lies between 2¹ and 2². FP4's largest exponent is 2, so the scale is 2<sup>1 − 2</sup> = 0.5.
2. **Divide by the scale:** 0.24, −1, 5.8 and 0.06.
3. **Round to FP4:** 0, −1, 6 and 0.
4. **Decode by multiplying back:** 0, −0.5, 3.0 and 0.

The large value comes back with an error of 0.1. The −0.5 comes back exact. The two small values become zero. That is the price of a shared exponent: the largest value in a block sets the scale, and its small neighbours lose their low bits. One outlier can flatten a whole block.

That price gives the new formats two new knobs.

- **Block size.** Smaller blocks mean each outlier hurts fewer neighbours, but each value carries more scale overhead. NVFP4's 16 values per block costs 0.5 bits per value. MX's 32 costs 0.25.
- **Scale format.** A power-of-two scale is cheap but coarse: in the example, it mapped 2.9 to 5.8 when it could have used the full range up to 6. An E4M3 scale can land close to 2.9 / 6, so the largest value uses nearly the whole FP4 range.

## Keep the sum wide

Narrow formats work for storing and multiplying numbers. They don't work for adding them up. A dot product in a matrix multiply sums thousands of products. If each partial sum were rounded back to FP8, the toy example above (1 + 52 = 52) would happen over and over, and the small terms would disappear. So hardware multiplies narrow and adds wide. Tensor cores take FP8 or FP4 inputs and accumulate in higher precision.

The extreme version is the *Kulisch accumulator*: a fixed-point register wide enough to hold any sum of products exactly. Its sums are exact and don't depend on the order of the terms. For FP32 inputs it needs over 500 bits, which is too large. For 8-bit inputs it is small enough to build. Meta's ELMA design pairs it with 8-bit log-domain numbers, where a multiply becomes an add. Its 8-bit ResNet-50 lost 0.9 points of top-1 accuracy against FP32, without retraining. In a 32 × 32 systolic array, it used 0.865 times the power of an int8/32 multiply-add.

Training keeps one more wide copy: the master weights. An update is often tiny compared with the weight it changes. In BF16, the gap just above 1 is about 0.008, so adding 0.001 to a weight of 1 does nothing. Mixed-precision training keeps an FP32 copy of the weights and applies updates there.

Scientific computing, which needs FP64 answers, is learning the same lesson from the other side. [Dongarra and colleagues](https://arxiv.org/html/2411.12090v1) show that NVIDIA's chips have grown much faster in low precision than in FP64. The B200's FP64 tensor throughput (40 TFLOP/s) is lower than the H200's (67). Their answer is to keep precision in the algorithm, not in each number. *Iterative refinement* solves a linear system in FP16, then computes the error in FP64 and corrects it. On an A100, that solver ran 4.4 times faster than a plain FP64 solver and used 5.8 times less energy. Going further, a B200 can emulate FP64 matrix math by splitting each number into several narrow slices, and on the HPL benchmark the emulation ran about twice as fast as native FP64.

The pattern is the same as in AI training. Precision you can't afford in every number, you keep in the places that need it: the accumulator, the master weights, or a correction step.

## Takeaways

- A float is a bit budget. Exponent bits buy range, fraction bits buy precision, and a few reserved patterns handle zero, overflow and errors.
- Float error is relative. Gaps grow with the numbers, and addition is not associative.
- As formats shrink, deep learning gives up precision before range: BF16 over FP16, E5M2 for gradients.
- Below 8 bits, the exponent leaves the number. One scale per block of 16 or 32 values (MX, NVFP4) makes 4-bit values usable. Block size and scale format are the new knobs.
- Precision you can't keep in each value, you keep in the sum, in a master copy, or in the algorithm.
- For where low precision sits among the other ways to scale LLMs, see {% include xref.html url="/programming/llm-scaling-cheat-sheet.html" text="LLM scaling techniques cheat sheet" %}. For why halving the bytes per value matters so much, see the roofline in {% include xref.html url="/programming/performance-models.html#the-roofline-bottleneck-analysis-as-a-picture" text="Five models of performance" %}.

## References

How a float works:

1. Steven W. Smith, [Floating point (real numbers)](https://www.dspguide.com/ch4/3.htm), *The Scientist and Engineer's Guide to Digital Signal Processing*, chapter 4.
2. Chua Hock-Chuan, [A tutorial on data representation](https://www3.ntu.edu.sg/home/ehchua/programming/java/datarepresentation.html), Nanyang Technological University. Worked FP32 examples, including subnormals.
3. Bartek Szopka, [IEEE 754 floating point visualization](https://bartaz.github.io/ieee754-visualization/), JSConf EU 2013. Interactive, for FP64.
4. Carl Burch, [Floating-point representation](https://cburch.com/books/float/), Hendrix College, 2011. The toy 8-bit format.

Formats for AI:

5. Jeff Johnson, [Making floating point math highly efficient for AI hardware](https://engineering.fb.com/2018/11/08/ai-research/floating-point-math/), Meta, 2018. Posits, log numbers, Kulisch accumulation and ELMA. Paper: [Rethinking floating point for deep learning](https://arxiv.org/abs/1811.01721).
6. Graphcore, [AI float white paper](https://docs.graphcore.ai/projects/ai-float-white-paper/en/latest/ai-float.html), and Noune et al., [8-bit numerical formats for deep neural networks](https://arxiv.org/abs/2206.02915), 2022.
7. Dongarra, Gunnels, Bayraktar, Haidar and Ernst, [Hardware trends impacting floating-point computations in scientific applications](https://arxiv.org/html/2411.12090v1), 2024.
8. [Precision at scale: NVIDIA's floating-point formats](https://www.reddit.com/r/AIProgrammingHardware/comments/1uxzrf2/precision_at_scale_nvidias_floatingpoint_formats/), r/AIProgrammingHardware.
9. Rouhani et al., [A Microsoft custom data type for efficient inference](https://www.microsoft.com/en-us/research/blog/a-microsoft-custom-data-type-for-efficient-inference/), Microsoft Research, 2020. MSFP.
10. Rouhani et al., [Microscaling data formats for deep learning](https://arxiv.org/abs/2310.10537), 2023. MX.
11. NVIDIA, [Introducing NVFP4 for efficient and accurate low-precision inference](https://developer.nvidia.com/blog/introducing-nvfp4-for-efficient-and-accurate-low-precision-inference).

[^taper]: Two designs try this. *Posits* (Gustafson) give the exponent a variable number of bits, so values near ±1 get more fraction bits and values near 0 or infinity get fewer. *Logarithmic number systems* store log₂ of each value, which turns a multiply into an add, at the cost of large lookup tables for addition. Meta's ELMA design uses both ideas; see [Keep the sum wide](#keep-the-sum-wide).
