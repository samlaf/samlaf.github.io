---
title:  "An energy map of deep learning"
series: ml
category: programming
---

<!-- OUTLINE. Headings and notes only; prose to come. -->

- [Thesis](#thesis)
- [Everything is an energy](#everything-is-an-energy)
- [Five generative families: objectives and samplers](#five-generative-families-objectives-and-samplers)
  - [Diffusion is an energy model in disguise](#diffusion-is-an-energy-model-in-disguise)
- [Axis 1: where you predict](#axis-1-where-you-predict)
- [Axis 2: how you stop collapse](#axis-2-how-you-stop-collapse)
- [How you get an answer out: search, score or amortize](#how-you-get-an-answer-out-search-score-or-amortize)
  - [Search a factored energy](#search-a-factored-energy)
  - [Factored energy: lookup meets classifier](#factored-energy-lookup-meets-classifier)
  - [Between search and score](#between-search-and-score)
  - [Score a fused energy](#score-a-fused-energy)
  - [Amortize: learn to output the answer](#amortize-learn-to-output-the-answer)
- [Reading list](#reading-list)

## Thesis

Yann LeCun's energy-based view puts generative models, contrastive learning and joint embeddings on one map. Two axes place a model: where it predicts, and how it stops collapse. A third question cuts across both: at request time, does it search an index, score each candidate, or output the answer directly?

- Audience: engineers who have used transformers and embeddings and keep hearing "generative vs contrastive vs JEPA" without a map.
- Scope: energy unifies passive deep learning—prediction, generation, self-supervised learning, and retrieval/scoring/amortization. It does not on its own cover exploration, partial/counterfactual feedback, or multi-step state dynamics in bandits and RL (even LeCun's 2022 architecture bolts a separate Actor and Cost module onto the energy-based World Model). For that broader ML map—problems, feedback regimes, and parametric vs. non-parametric lookup—see {% include xref.html url="/programming/ml-map.html" text="A map of machine learning" %}.
- {% include xref.html url="/programming/rec-sys.html" text="Recommender systems: from matrices to generative models" %} applies this map to recommenders.

## Everything is an energy

- E(x, y) is low for compatible pairs and high for the rest. Inference is finding the y that makes E low.
- A probability model is a special case: p(y \| x) = exp(−E) / Z. The normalizer Z is what makes it hard, and each family below is a way to avoid computing it.
- Learning shapes the energy: push it down on data and up elsewhere. "Up elsewhere" is the hard part, and Axis 2 is about how.

## Five generative families: objectives and samplers

The five families (Bond-Taylor et al.) differ in how they learn p(x) and draw samples from it; a transformer or MLP can sit inside any of them.

- Walk the five families, one paragraph each, with a generic example:
  - Auto-encoding (VAE): encode to a latent, decode back; ELBO loss.
  - Auto-regressive (GPT): p(x\_i \| x\_\<i), generate step by step.
  - GANs: a generator and a discriminator; no density at all.
  - Diffusion: noise the data, learn to denoise it back.
  - Others: normalizing flows, GFlowNets (sample in proportion to a reward), neural processes.
- Point to land: architecture is the column that barely matters. GPT and a diffusion transformer share most of their layers.

| Family | How it represents p(x) | Training signal | How you sample | Typical backbone |
| --- | --- | --- | --- | --- |
| Auto-encoding (VAE) | Latent z, then a decoder | Reconstruction + KL to a prior (ELBO) | Sample z, decode | MLP, CNN |
| Auto-regressive (GPT) | Product of conditionals p(x\_i \| x\_\<i) | Next-token likelihood | Step by step | Causal transformer |
| GAN | Implicit: a sampler, no density | Generator vs discriminator | One generator pass | CNN, anything |
| Diffusion | Reverse of a noising process | Denoising | Many denoising steps | U-Net, transformer |
| Others (flows, GFlowNets) | Invertible maps, reward-proportional samplers | Varies | Varies | Varies |

### Diffusion is an energy model in disguise

- Forward process adds Gaussian noise; the network learns to predict the noise.
- Denoising score matching (Vincent 2011): the best denoiser learns the score, ∇ log p(x) = −∇E(x), so the intractable normalizer Z drops out.
- Sampling = noisy walk downhill on the energy; many noise levels make the gradient sensible far from data (Song & Ermon 2019).
- Masked (discrete) diffusion links two families. Train it at one fixed mask rate and you get BERT's masked-token objective. Unmask strictly left to right and you get GPT's next-token objective. So BERT and GPT are two points on one spectrum. TODO: cite a masked-diffusion LM paper for this (MDLM?). The recsys post makes the same point for BERT4Rec and SASRec.

## Axis 1: where you predict

- Input space (all five families) versus representation space (JEPA, which cannot sample at all).
- LeCun's actual argument is narrower than "generation is bad". Predicting in input space forces the model to spend capacity on details that are unpredictable or irrelevant, such as the exact pixels of leaves blowing in a video. Predicting in a learned latent space lets the encoder drop them. It is about *where* you predict, not about classification against generation.
- He also criticizes autoregressive generation for compounding errors. That is a separate point; keep the two apart.
- The line blurs with learned tokens. VQ-VAE + GPT, and semantic IDs in recommenders (TIGER, OneRec), generate tokens in a compressed, learned space, not raw pixels or raw items. In LeCun's terms that is closer to latent prediction. The real disagreement between the camps is narrower than "generative vs embedding" suggests.
- A predictor on top of the encoder: E = D(s\_y, Pred(s\_x)). With a latent variable z, Pred(s\_x, z) can point at several valid answers. What a predictor is good for at request time is in [Between search and score](#between-search-and-score).

## Axis 2: how you stop collapse

- Collapse: the energy goes flat, low everywhere, so it says nothing.
- Contrastive: push the energy up on negatives. GAN discriminator, sampled softmax, CLIP and SimCLR's in-batch negatives, diffusion's corrupted inputs.
  - Footnote: LeCun files denoising and masked autoencoders under contrastive (p. 23; appendix Table 1, row 10): the corrupted input is the negative. Diffusion is denoising at many noise levels, so it lands there too. A VAE with a softmax decoder uses both: the decoder is contrastive, but its KL term is what stops collapse.
- Regularized: limit how much of the space can have low energy. VAE's KL term, VICReg's variance and covariance terms, sparse coding.
  - A predictor plus stop-gradient or an EMA teacher (BYOL, I-JEPA) also prevents collapse without negatives.
  - Footnote: some taxonomies (the SSL Cookbook) give EMA-teacher methods like BYOL their own group, distillation. The diagram folds them into regularized, since both work without negatives.

![Where each family predicts, and how it avoids collapse. Generative and contrastive: GAN, sampled-softmax next token, diffusion. Joint embedding and contrastive: two-tower retrieval, SimCLR, CLIP. Generative and regularized: VAE. Joint embedding and regularized: JEPA, VICReg, BYOL, the corner LeCun argues for.](/assets/energy-map/two-axes.svg)

Every generative family sits in the left column; JEPA alone predicts in representation space, and contrastive joint embeddings such as CLIP are its neighbors.

- TODO: the figure still uses recsys examples (IRGAN, SASRec, DiffRec, VAE-CF). Relabel with generic ones (GAN, GPT, diffusion, VAE), and keep a recsys copy only if the recsys post needs one.

## How you get an answer out: search, score or amortize

The shape of the energy decides the cost of finding a low-energy y: a factored energy can be searched through an index, a fused one must be scored once per candidate, and a generator skips the search by learning to output y.

| | Energy | Cost per request | Examples |
| --- | --- | --- | --- |
| Search | Factored: E = D(g(x), h(y)), D a dot product, cosine or L2 | One encoder pass, then an index lookup | Two-tower, dual encoder, CLIP retrieval |
| Score | Fused: E = f(x, y), any network | One network pass per candidate | Cross-encoder, DIN, feature-crossing rankers |
| Amortize | Any; a generator learns its low-energy regions | Decoding, often beam search | GPT, TIGER, OneRec |

### Search a factored energy

- The factored shape goes by many names, one per field. LeCun calls it a joint-embedding architecture.

| Name | Field | The two sides |
| --- | --- | --- |
| Two-tower | Recommenders | User tower, item tower |
| Dual encoder, bi-encoder | Search, RAG | Query encoder, document encoder |
| Siamese network | Face matching, duplicate detection | Two towers that share weights, since both sides are the same kind of thing |
| CLIP | Vision and language | Image tower, text tower |
| SimCLR, VICReg, BYOL | Self-supervised learning | Two augmented views of the same image |

- What factoring buys:
  - Sublinear search. Precompute every h(y) and put it in an ANN index (HNSW, ScaNN, FAISS).
  - An open set of answers. A softmax output layer has a fixed vocabulary, so a new item means new parameters. With an index you insert a vector.
  - Cold start. If h reads content (text, audio, features) instead of looking up an ID, a new item gets a sensible place in the space before anyone touches it.
- What it costs: x and y never see each other's features before the last step, so the energy can't model how they interact. And a dot product in one space is symmetric: sim(bike, helmet) = sim(helmet, bike).
- The systems version of this tradeoff, an index helps only when the test splits into one part per side, is in {% include xref.html url="/programming/filter-and-refine.html" text="Filter and refine" %}.

### Factored energy: lookup meets classifier

A factored energy $E(x, y) = -g_\theta(x) \cdot h_\phi(y)$ is where a parametric encoder meets a non-parametric lookup—and it blurs the line between a vector index and a learned classifier.

- Precomputing $\{h_\phi(y_i)\}$ turns dot-product scoring into nearest-neighbor search (for unit-normalized vectors, $\|a - b\|^2 = 2 - 2(a \cdot b)$, so MIPS is Euclidean KNN, scaled with an ANN index).
- Mathematically, the final softmax weight matrix of a parametric classifier does the exact same dot product against one vector per class. The difference is whether candidate vectors are fixed learned weights (retrain to add a class) or stored encoded vectors in an open-set index (insert a point to add an item).
- Word2vec sits right on that seam: skip-gram with negative sampling is a factored classifier whose logit for context $j$ given word $i$ is $u_i \cdot v_j$.
  - TODO check: gensim's `most_similar` compares input vectors to input vectors ($u_i$ with $u_j$, by cosine), not $u_i$ with $v_j$. So its neighbors approximate the classifier's top-$k$ but are not the same thing. Say this precisely or drop the claim.
- The broader parametric vs. non-parametric tradeoff—why KNN is a general lookup primitive, why raw-space KNN breaks under the curse of dimensionality, and why the encoder generalizes while the index memorizes and stays fresh—lives in {% include xref.html url="/programming/ml-map.html#axis-3-parametric-vs-non-parametric-where-the-knowledge-lives" text="A map of machine learning" %}.
- Link to {% include xref.html url="/programming/what-a-name-binds-to.html" text="What a name binds to" %}: an embedding is a name for a meaning, and KNN is how you resolve it.

### Between search and score

Two ways to buy back some of the fused energy's expressiveness while keeping the index.

- **Late interaction.** ColBERT keeps one vector per token instead of one per document, and scores with the sum, over query tokens, of each token's best match in the document (MaxSim). Document vectors are still computed ahead and indexed. TODO: find the source for Pinterest's move to late interaction (Manas) before citing it.
- **A predictor on the query side.** E = D(h(y), Pred(g(x))). As long as Pred reads only x, you still precompute h(y) and search the index with the predicted vector. Mathematically it is just a deeper query tower; what differs is how you use it:
  - **Asymmetric relations.** Keep one item space and learn one predictor per relation: Pred\_similar(bike) lands near bikes, Pred\_complement(bike) lands near helmets and locks. A bike strongly implies a helmet; a helmet only weakly implies a bike. TransE (head + relation ≈ tail) is this idea in its simplest form. TODO: source for Allegro's separate similarity and complementary towers, if used as the counter-example.
  - **Several valid answers.** Pred(g(x), z), with a latent z, sends the query to different regions. In recommenders that is multi-interest retrieval: a user who likes two unrelated things shouldn't be averaged into one vector that sits between them. PinnerSage and MIND use a discrete z.
  - **What comes next.** A sequence model reads the history and predicts the embedding of the next item, then searches with it (SASRec).
  - **Context that changes fast.** Keep item vectors stable, and feed volatile context (prices, time of day) only to the predictor. When the context moves, only the query moves, and you never re-embed the corpus.

### Score a fused energy

- A cross-encoder, or a ranker with cross features, sees both sides at once, so it models how they interact. It must run once per candidate, so it can judge hundreds, not millions.
- So large systems chain the two: a factored energy finds a few hundred candidates, and a fused one ranks them. Search: BM25 or a bi-encoder, then a cross-encoder. Recommenders: two-tower retrieval, then a ranker.
- This is explicit, coarse-to-fine energy minimization: a cheap energy prunes, and costlier energies judge the survivors.

### Amortize: learn to output the answer

- Amortized inference: train a network to output a low-energy y in one pass, with no search at request time. Every generator does this.
- In RLHF-style alignment, the reward model is the energy and the generator is a policy that samples its low-energy regions.
- LeCun's own architecture keeps both: fast amortized prediction, plus explicit minimization (planning) when quality matters. Mode 1 and mode 2.
- Example: a recommender cascade searches and scores explicitly; OneRec amortizes the whole cascade into one generator. See {% include xref.html url="/programming/rec-sys.html#search-or-amortize-and-the-hybrid-sweet-spot" text="Recommender systems: from matrices to generative models" %}.

## Reading list

The energy view and self-supervised learning:

- [A Tutorial on Energy-Based Learning, LeCun et al. (2006)](http://yann.lecun.com/exdb/publis/pdf/lecun-06.pdf)
- [A Path Towards Autonomous Machine Intelligence, LeCun (2022)](https://openreview.net/pdf?id=BZ5a1r-kVsf)
- [A Cookbook of Self-Supervised Learning, Balestriero, LeCun et al. (2023)](https://arxiv.org/abs/2304.12210)
- [BYOL, Grill et al. (2020)](https://arxiv.org/abs/2006.07733) and [VICReg, Bardes, Ponce & LeCun (2021)](https://arxiv.org/abs/2105.04906)
- [I-JEPA: Self-Supervised Learning from Images with a Joint-Embedding Predictive Architecture, Assran et al. (CVPR '23)](https://arxiv.org/abs/2301.08243)

Generative families:

- [Deep Generative Modelling: A Comparative Review, Bond-Taylor et al. (TPAMI 2021)](https://arxiv.org/abs/2103.04922)
- [A Connection Between Score Matching and Denoising Autoencoders, Vincent (Neural Computation, 2011)](https://doi.org/10.1162/NECO_a_00142)
- [Generative Modeling by Estimating Gradients of the Data Distribution, Song & Ermon (NeurIPS '19)](https://arxiv.org/abs/1907.05600)

Search and score:

- [Neural Word Embedding as Implicit Matrix Factorization, Levy & Goldberg (NeurIPS '14)](https://papers.nips.cc/paper/5477-neural-word-embedding-as-implicit-matrix-factorization)
- [Prototypical Networks for Few-shot Learning, Snell et al. (NeurIPS '17)](https://arxiv.org/abs/1703.05175)
- [CLIP: Learning Transferable Visual Models From Natural Language Supervision, Radford et al. (2021)](https://arxiv.org/abs/2103.00020)
- [ColBERT, Khattab & Zaharia (SIGIR '20)](https://arxiv.org/abs/2004.12832)
- [TransE: Translating Embeddings for Modeling Multi-relational Data, Bordes et al. (NeurIPS '13)](https://papers.nips.cc/paper/5071-translating-embeddings-for-modeling-multi-relational-data)
- [MIND: Multi-Interest Network with Dynamic Routing, Li et al. (CIKM '19)](https://arxiv.org/abs/1904.08030)
- [PinnerSage: Multi-Modal User Embedding Framework for Recommendations at Pinterest, Pal et al. (KDD '20)](https://arxiv.org/abs/2007.03634)
