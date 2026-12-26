---
layout: gist
title: This book provides the comprehensive engineering science behind the large language models(LLMs). The core motive of the book that scaling is no longer just engineering task; it is a fundamental part of AI Research.
summary: This book provides the comprehensive engineering science behind the large language models(LLMs). The core motive of the book that scaling is no longer just engineering task; it is a fundamental part of AI Research.
date: 2026-02-04 01:47:24 +0000
updated: '2026-02-04'
gist_id: 6b1f0ad1d7f6133a236357d2254b62ef
html_url: https://gist.github.com/ajeetkbhardwaj/6b1f0ad1d7f6133a236357d2254b62ef
topics:
- artificial-intelligence
tags: []
collections: []
featured: false
files_count: 1
filenames:
- scale-book-reading-notebook.md
file_details:
- filename: scale-book-reading-notebook.md
  anchor: file-1-scale-book-reading-notebook-md
  language: Markdown
  size: 5171
  sha256: 21c2f1e60a0bb33c9e3e209d671cd150bd5c8f74463db5e91a594e85f8d05659
  is_image: false
  is_markdown: true
  raw_url: https://gist.githubusercontent.com/ajeetkbhardwaj/6b1f0ad1d7f6133a236357d2254b62ef/raw/d33f58072139b6b3158b637ba1dc62de31814942/scale-book-reading-notebook.md
  asset_url: null
revision_hash: 666c5934082a757fbdf2562ae6b8b8b807d6e0c7c87a39d17259ad1081ba9508
revision_path: _history/6b1f0ad1d7f6133a236357d2254b62ef/666c5934082a757fbdf2562ae6b8b8b807d6e0c7c87a39d17259ad1081ba9508.json
revision_updated_at: '2026-02-04T03:14:43Z'
render_with_liquid: false
---

<section class="gist-file" id="file-1-scale-book-reading-notebook-md" markdown="1">

<h2 class="gist-file-title">scale-book-reading-notebook.md</h2>

# Scaling Book Reading Notebook
## Table of Contents
* [ ] Part-0 : [How To Scale Your Model](https://jax-ml.github.io/scaling-book/)
* [ ] Part-1 : [All about Rooflines](https://jax-ml.github.io/scaling-book/roofline/)
* [ ] Part-2 : [All about TPUs](https://jax-ml.github.io/scaling-book/tpus/)
* [ ] Part-3 : [Sharded Matrices and How to Multiply Them](https://jax-ml.github.io/scaling-book/sharding/)
* [ ] Part-4 : [All the Transformer Math You Need to Know](https://jax-ml.github.io/scaling-book/transformers/)
* [ ] 
### How to Scale Your Model : An Introduction
Training LLMs, often viewed as black-box due to deep learning but authors argue that performance optimization is govern by predictable physical principles. So, to do cutting edge research today. we must needed to understand the hardware(CPU/GPU/TPUs) because even small models now run tat the edge of hardware limits.

The perfomance of any model is limited by three specific constraints. Understanding these allows us to compute how close our model is to itss theoretical optimum.

1. Compute : How many Mathematical Operations(FLOPs) the chip can handle.
2. Memory : How fast data can move from memory into the processors ?
3. Communication : How fast different chips can talk to each other

What is the objective of the model scaling ?

To achieve a linear increase in throughput as we add more and more chips but

1. Problem : addition of more chips only reduces the computation time but increases the communication overhead.
2. It can leads to failure state because if communication takes longer than computation, we become communication bound and addition of more chips no longer going to helps.

What is the symbolic relationship between the hardware and software in context of LLMs ?

LLMs are build on top of transformer architectures and they requires to perform huge mathematical operation(FLOPS), So, we needed specialized hardware to run these LLMs like

1. GPUs : It is design for parallel and destributed computation.
2. TPUs : It is desired for the matrix multiplication, which uses more FLOPs per byte of memory than almost any other algorithm.

The transformer now become the more reliable architecture for the LLMs because it maps so efficiently to the current hardware affordances. Hence hardware-software must be co-design for optimal performance.

What is the mathematics of transformer architecture needed to understand for an AI Engineers ?

To build and scale systems, AI Engineer must have a understanding to precise computation of

1. Parameter Counting : Knowing exactly how much memory a model requires.
2. FLOPs Couting : Estimating the training time and cost
3. KV Cache : Understanding memory requirements specially for the inference storage.

What are the methods that are used to distribute a model(LLMs) across thousands of chips ?

1. Data Parallelism : Split the dataset into batches and process them each batch onto different chips in parallel.
2. Tensor Parallelism : Split individual layers/matrices across different chips to perform computation simultenously
3. Pipeline Parallelism : Split diferent layers of model across different chips.
4. Expert Parallelism : It is used for Mixture of Experts(MoE) models.

---

We are going to do transformer math for the Llama 3-8B model and knows that we need parameters, compute and memory requirements for scaling our systems.

Parameter Count : What is the total number of parameter/size of model ?

Estimate Compute Cost: What is the total compute cost require during model training ?

Inference Memory : How much memory do we need for model serving(weights + KV cache) ?

1. How do GPUs/TPUs work and communicate with each other in distributed deep learning setups?
2. How do LLMs run on real hardware like GPUs and TPUs? 
3. How to parallelize models during training and inference for efficiency at massive scale?  
4. How expensive (in time and compute resources) is training LLMs?  
5. How much memory do I need to serve an LLM model locally on my setup?  
6. How many GPUs are needed to train LLMs? 
7. What would be the best parallelism scheme for a tranformer model on a given hardware ? that will decide how long training and inference time it will take ? 
8. What benefits come from understanding and applying these hardware optimization principles for LLMs?




Assume that you have Understanding of LLMs and Transformer Architecture but don't know how they operate at scale ?
1. JAX for ML
2. LLM training

What is strong scaling ?
> The goal of “model scaling” is to be able to increase the number of chips used for training or inference while achieving a proportional, linear increase in throughput. 

Parallelism(addition of more chips leads to decrease in computation time) comes with a cost of communication between chips. 

What is communication bound ?
when communication between chips takes longer than the computation we have then its a communication bound problem and we can't scale strongly. 

To avoid it we needed to understand hardware and find out possible bottlenecks that will arise and co-design/configure our model.







## References
[^1](https://jax-ml.github.io/scaling-book/)

<p class="file-source"><a href="https://gist.githubusercontent.com/ajeetkbhardwaj/6b1f0ad1d7f6133a236357d2254b62ef/raw/d33f58072139b6b3158b637ba1dc62de31814942/scale-book-reading-notebook.md" target="_blank" rel="noopener">View raw file ↗</a></p>

</section>
