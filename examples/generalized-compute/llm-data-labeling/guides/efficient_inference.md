# Running LLMs Efficiently on a Single GPU

Most of what makes LLM labeling fast or slow, cheap or expensive, has nothing to do with FCP. It comes down to a handful of choices about how the model is loaded and called. This guide walks through those choices, with numbers measured on this example's dataset so you can see how much each one matters.

**Test setup for every number below:** one NVIDIA L4 GPU (24 GB), 16 CPU cores, 62 GB RAM, vLLM 0.34 and transformers 5.22, extracting conditions, medications and procedures from the 279 synthetic clinical notes in [`data/`](../data). "All fields correct" means all three lists matched the answer key for a note, measured on the 186-note test split (see [section 10](#10-measure-accuracy-on-data-you-didnt-tune-on)). Your numbers will differ with other hardware and data, but the *relative* differences hold up well.

**The short version**, for a 24 GB GPU like the L4:
- Use **vLLM** with **Qwen3-4B-Instruct-2507**: 3.9 notes per second and 64% of notes with all fields correct. Neither the larger models nor the medical one beat it at a practical speed ([sections 2](#2-use-a-batching-inference-engine), [5](#5-quantize-instead-of-buying-a-bigger-gpu), [9](#9-a-bigger-model-isnt-automatically-better)).
- **Reasoning ("thinking") mode** was the one change that clearly raised accuracy (Qwen3-8B: 44% to 71%), at 6× the run time ([section 4](#4-only-generate-what-you-need)).
- Turn **evidence quotes off** unless someone will review the labels: they more than double the run time ([section 4](#4-only-generate-what-you-need)).
- Leave **eager mode on** (the image's default) for jobs under ~5,000 records, and turn it off for bigger ones ([section 7](#7-account-for-startup-time-on-fcp)).

## Contents
1. [Estimate memory before you pick a model](#1-estimate-memory-before-you-pick-a-model)
2. [Use a batching inference engine](#2-use-a-batching-inference-engine)
3. [Show the model the exact output format](#3-show-the-model-the-exact-output-format)
4. [Only generate what you need](#4-only-generate-what-you-need)
5. [Quantize instead of buying a bigger GPU](#5-quantize-instead-of-buying-a-bigger-gpu)
6. [Set the context length from your data](#6-set-the-context-length-from-your-data)
7. [Account for startup time on FCP](#7-account-for-startup-time-on-fcp)
8. [Models larger than your GPU: offloading](#8-models-larger-than-your-gpu-offloading)
9. [A bigger model isn't automatically better](#9-a-bigger-model-isnt-automatically-better)
10. [Measure accuracy on data you didn't tune on](#10-measure-accuracy-on-data-you-didnt-tune-on)
11. [Practical checklist](#11-practical-checklist)

---

## 1. Estimate memory before you pick a model

GPU memory holds two main things:

- **The model weights.** Roughly *number of parameters × bytes per parameter*: 2 bytes in bf16, 1 byte in FP8, about 0.5 bytes in 4-bit formats such as AWQ.
- **The KV cache.** The model's working memory for every record it is processing. Per token, it is *2 × layers × KV heads × head size × bytes*. The more KV cache is left over after the weights, the more records the engine can process at once, and the faster it goes.

| Model | Weights (bf16) | FP8 | 4-bit (AWQ) | KV cache per token | KV cache per note* |
|---|---|---|---|---|---|
| Qwen3-4B-Instruct-2507 | 7.6 GB | - | - | 144 KB | ~160 MB |
| MedGemma 1.5 4B | 8.1 GB | - | - | 136 KB | ~150 MB |
| Qwen3-8B | 16 GB | 8.9 GB | 5.7 GB | 144 KB | ~160 MB |
| MedGemma 27B | 51 GB | 27 GB | 16 GB | 496 KB | ~560 MB |

\* A typical note here is ~880 prompt tokens plus up to 256 output tokens. The MedGemma models use a sliding window on most layers, so their real per-note cost is somewhat lower than this formula gives.

On a 24 GB GPU, after leaving room for the engine itself:
- **4B in bf16** leaves ~11 GB of KV cache: about 81,000 tokens, room for dozens of notes at once.
- **8B in bf16** fits, but leaves about 24,000 tokens of KV cache, so fewer notes run at once (see [section 5](#5-quantize-instead-of-buying-a-bigger-gpu)).
- **27B in 4-bit** fits, with very little left for the KV cache: only a few notes at a time (see [section 6](#6-set-the-context-length-from-your-data)).
- **27B in bf16 or FP8** doesn't fit at all without [offloading](#8-models-larger-than-your-gpu-offloading).

> To check what GPU and RAM an FCP client actually has, see the [`resource-utilization`](../../../rhino-sdk/resource-utilization) example.

## 2. Use a batching inference engine

The most common pattern we see is a loop that calls `model.generate()` once per row. It works, but the GPU spends most of its time waiting.

| Approach (Qwen3-4B) | Notes per second | Time for 10,000 notes |
|---|---|---|
| transformers, one row at a time | 0.22 | ~12.7 hours |
| transformers, 16 rows per call | 0.51 | ~5.4 hours |
| **vLLM, whole dataset per call** | **3.9** | **~43 minutes** |

The labels were the same: transformers and vLLM gave identical answers on 37 of 40 notes (one row at a time) and 77 of 80 (16 rows), and the rest differed only by small floating-point effects. vLLM is faster because it:
- **adds new records as others finish** (continuous batching), keeping the GPU busy
- **allocates KV cache in small pages** instead of reserving the maximum for every record, so more records fit at once
- **computes the shared start of the prompt once** (prefix caching). Put your instructions *before* the record text so every prompt shares that prefix.

In code, the change is to hand the engine *all* the records in one call and let it schedule them (see [`src/backends/vllm_backend.py`](../src/backends/vllm_backend.py)). For very large datasets, process chunks of a few hundred records so results are written as you go (see [`src/pipeline.py`](../src/pipeline.py)).

## 3. Show the model the exact output format

Put a literal example of the output in the prompt, not just a description of the fields. This example's prompt ends with a JSON template built from [`task.yaml`](../task.yaml) (see `output_template()` in [`src/labeler.py`](../src/labeler.py)). Field names and types described only in prose are easy for a model to get subtly wrong: a list returned as a comma-separated string, a field renamed, an extra wrapper object.

**Constrained output** (vLLM's `structured_outputs`, on by default in this example) goes further: it forces the response to match a JSON schema, so it *always* parses. With the template in place, turning it off made little difference here:

| Qwen3-4B, 279 notes | Unparseable responses | Labeling time | All fields correct |
|---|---|---|---|
| Template + constrained output (default) | 0 | 72 s | 64.5% |
| Template only (`--no-guided`) | 0 | 64 s | 64.0% |

So a good template does most of the work: without constrained output this model still produced valid JSON every time, slightly faster and just as accurate. Constrained output is still cheap insurance on a 100,000-record job, where a handful of malformed responses would otherwise need handling, so leave it on.

## 4. Only generate what you need

Generating output tokens is the slow part. Every token you ask for costs time.

| Change (Qwen3-4B) | Output tokens | Labeling time | All fields correct |
|---|---|---|---|
| **Labels only** (default) | **23,900** | **72 s** | **64.5%** |
| Labels + evidence quote per field (`max_tokens` 512) | 52,100 | 155 s | 61% |

Evidence quotes make human review much easier, but they more than doubled the run time, and accuracy was a little lower, not higher. Turn them on (`include_evidence` in [`task.yaml`](../task.yaml)) when someone will review the labels, and raise `max_tokens` to match: with the default 256, 36 of 186 test notes ran out of room before the answer was complete.

**Reasoning ("thinking") modes** are the extreme case, and the one place in our tests where generating more paid off:

| Qwen3-8B FP8 | Output tokens | Labeling time | All fields correct | Planned procedures wrongly extracted |
|---|---|---|---|---|
| Thinking off | 24,600 | 118 s | 44% | 39 of 79 |
| Thinking on | 234,000 | 727 s | **71%** | **0 of 79** |

With thinking on, the model wrote **9.5× more tokens** and took **6× longer**, and most of its gain came from one kind of mistake: without thinking it listed procedures the note only says are *planned* as if they had been done. Whether that's worth it depends on your task. Here, Qwen3-4B-Instruct-2507 without thinking reached 64% at 10× the speed ([section 9](#9-a-bigger-model-isnt-automatically-better)). Thinking also needs a much larger `max_tokens` (we used 4,096) and context length (8,192). For Qwen3, it is off unless you pass `enable_thinking`.

Also set `max_tokens` close to what a response needs (256 here), so an occasional runaway response can't hold up a batch.

## 5. Quantize instead of buying a bigger GPU

Quantized weights use less memory, which leaves more room for the KV cache, which lets more notes run at once. On the L4 with Qwen3-8B:

| Precision | Weights | KV cache | Notes per second | All fields correct |
|---|---|---|---|---|
| bf16 | 16 GB | 24,576 tokens | 2.2 | 42% |
| **FP8** | **8.9 GB** | **70,656 tokens** | **2.4** | **44%** |
| AWQ (4-bit) | 5.7 GB | 93,696 tokens | 2.7 | 29% |

- **FP8** is the first thing to try on GPUs that support it (NVIDIA Ada/Hopper and newer, which includes the L4). Accuracy is usually indistinguishable from bf16, as here.
- **4-bit (AWQ/GPTQ)** saves more memory but can cost real accuracy: here 13 points, mostly from extracting more procedures that weren't done. Our own 4-bit versions of the 4B models, checked on 30 notes, ranged from no loss to a large one (MedGemma 1.5 4B: 13% against 27% in bf16). Always check a 4-bit model on your own labeled sample.

The speed gain was small here (FP8 +8%, AWQ +25% over bf16), because even bf16 left enough KV cache for this dataset's short notes. Quantization matters most when the KV cache is what limits you: longer records, or a model that barely fits ([section 9](#9-a-bigger-model-isnt-automatically-better)).

The FP8 and AWQ rows used the model makers' own pre-quantized checkpoints, which vLLM recognizes automatically:
```bash
scripts/download_model.sh Qwen/Qwen3-8B-FP8     # or Qwen/Qwen3-8B-AWQ, ...
```
vLLM can also quantize a bf16 model to FP8 while loading it (`--quantization fp8`, or `{"quantization": "fp8"}` in `run_params`). We didn't measure that; it saves the separate download, but the full bf16 weights still have to reach the client.

## 6. Set the context length from your data

The context length (`max_model_len`) is the longest prompt plus response the engine will accept. **The engine must be able to hold at least one maximum-length request in memory**, so leaving this at the model's default can waste memory or stop the model from loading at all.

- Qwen3-4B-Instruct-2507's default context is **262,144 tokens**, which would need ~38 GB of KV cache for a single request.
- MedGemma 27B in 4-bit (AWQ) in vLLM, at a 2,048-token limit, had only **4,630 tokens** of KV cache left after the weights: about four notes at a time.

Measure your longest prompt instead, add `max_tokens`, round up, and use that. Here the median prompt is 878 tokens and the longest is 1,095, so 1,095 + 256 rounds up to 1,536. `run.py --count-tokens` does the measuring: it loads only the tokenizer, so it takes seconds and needs no GPU, and it reports the median, 95th-percentile and longest prompt and a suggested `max_model_len`. On FCP, run it with `run_params` `{"count_tokens": true}` to measure the real records; the output dataset then holds only those summary numbers.

The example itself uses 4,096, to leave room for longer records than the sample notes. Records that still don't fit aren't labeled: their `parse_error` says "too long".

**FP8 KV cache** (`--kv-cache-dtype fp8`) stores the cache in 8 bits instead of 16, so in principle twice as many tokens fit. **This example doesn't use it.** The details, on the L4:

| Qwen3-8B bf16 | KV cache | Model load | Notes per second | All fields correct |
|---|---|---|---|---|
| Default (16-bit) KV cache | 24,576 tokens | 78 s | 2.2 | 42% |
| FP8 KV cache | 40,960 tokens | 94 s | 2.7 | 39% |

- The gain was **+67% cache and +25% speed, not 2×**. An FP8 cache switches vLLM to a different attention backend (FlashInfer), which needs its own working memory.
- Accuracy dropped 3 points (5 of 186 notes), so check it on your own data.
- FlashInfer compiles its kernels the first time they're used ([section 7](#7-account-for-startup-time-on-fcp)). That added ~16 s to startup and requires a C++ compiler, the `ninja` build tool and the CUDA compiler (`nvcc`), all on the `PATH`. Without `ninja` the model fails to start with `No such file or directory: 'ninja'`. In a container that means a CUDA "devel" base image, several GB larger. This example's image doesn't include those tools.

Try it when the KV cache is what limits you, and check the accuracy.

## 7. Account for startup time on FCP

Every FCP code run starts a fresh container, so any one-time setup is paid **on every run**. For vLLM the biggest such cost is compiling the model and capturing CUDA graphs, which normally gets cached on disk but starts empty in a new container.

| Qwen3-4B, 279 notes | Model load | Labeling | Total |
|---|---|---|---|
| Default, empty compile cache (every fresh container) | 125 s | 67 s | 192 s |
| Default, warm compile cache (second run on the same machine) | 45 s | 67 s | 112 s |
| **`enforce_eager=True` (skip compiling)** | **33 s** | **72 s** | **105 s** |

Skipping compilation (`--enforce-eager`) makes generation ~8% slower but saves ~90 s at startup. On this hardware **eager mode is faster overall for jobs under roughly 5,000 records**. For larger jobs, compiled mode wins.

This example's image runs in eager mode by default (`ENFORCE_EAGER=1` in the [`Dockerfile`](../Dockerfile)). For a large job, turn it off for that run with `run_params` `{"enforce_eager": false}`; no rebuild is needed. When running `run.py` yourself, eager mode is off unless you pass `--enforce-eager`.

Startup also includes getting the weights onto the client. On FCP staging, with the same model and an L4 client, model load was 67 s with the weights in the image, 68 s plus about a minute of download with the weights as runtime files, and 107 s with the weights as a dataset (after a one-time import of about 11 minutes). See [choosing_model_placement.md](choosing_model_placement.md) for how to choose.

**Watch for features that compile code on first use.** Some speed-ups are compiled from source the first time they're used: for example FlashInfer's sampler, and the kernels behind an FP8 KV cache ([section 6](#6-set-the-context-length-from-your-data)). On a long-lived server that happens once. In an FCP container it happens on *every* run, and it fails outright if the image doesn't have the build tools. This example turns the FlashInfer sampler off (`VLLM_USE_FLASHINFER_SAMPLER=0`), which costs nothing for greedy labeling. If you do need such a feature, install the build tools in the image and include the compile time in your estimates.

## 8. Models larger than your GPU: offloading

If a model doesn't fit in GPU memory, part of it can be kept in CPU RAM and moved to the GPU when it's needed. This works, but those weights have to cross the PCIe bus **for every generated token**, so it is much slower. Bigger batches help, because one transfer then serves every record in the batch.

MedGemma 27B on the L4, three ways:

| MedGemma 27B on the L4 | Model load | Notes per second | All fields correct |
|---|---|---|---|
| 4-bit (bitsandbytes, transformers), entirely on the GPU | 88 s | 0.12 | 63% (65 test notes) |
| FP8 (27 GB) in vLLM, 14 GB offloaded to CPU (`--cpu-offload-gb 14`) | 363 s | 0.058 | 63% (65 test notes) |
| bf16 (51 GB) in transformers, most layers in CPU RAM | 13 s | 0.003 | 58% (19 test notes) |

The 4-bit model that fits on the GPU was twice as fast as FP8 with offloading, loaded 4× faster, and was just as accurate. Fully in bf16, the model labeled one note every five minutes. For comparison, Qwen3-4B labeled 3.9 notes per second on the same GPU.

**transformers** (`device_map="auto"` with a GPU memory budget): layers that don't fit the budget are kept in CPU RAM. Qwen3-8B with only 8 GB of GPU allowed for weights (about half the layers in CPU RAM), 48 notes:

| Batch size | Notes per second | Time for 48 notes |
|---|---|---|
| All layers on GPU, batch 16 (reference) | 0.41 | 2 min |
| Offloaded, batch 8 | 0.022 | 37 min |
| Offloaded, batch 32 | 0.051 | 16 min |

The labels were the same in every row (47 of 48 notes identical); only speed changes. With offloading, batch size matters enormously: batch 32 was **2.3× faster than batch 8**, because each trip of the CPU-resident layers to the GPU now serves 32 notes instead of 8. Even so, batch 32 was 8× slower than keeping every layer on the GPU.

**Before reaching for offloading:** a 4-bit version of the larger model that fits entirely on the GPU is usually both faster and close in accuracy, but check it ([section 5](#5-quantize-instead-of-buying-a-bigger-gpu)). Offloading also needs that much free *CPU* RAM on the client, and on an FCP client that RAM is shared with the FCP agent itself.

## 9. A bigger model isn't automatically better

| Model on the L4 | Notes per second | All fields correct |
|---|---|---|
| **Qwen3-4B-Instruct-2507** | **3.9** | **64%** |
| MedGemma 1.5 4B | 4.3 | 34% |
| Qwen3-8B FP8 | 2.4 | 44% |
| Qwen3-8B FP8, thinking on | 0.38 | 71% |
| MedGemma 27B 4-bit | 0.12 | 63%* |

\* 65 test notes; the others are on all 186.

Three things stand out:
- **Newer beat larger.** Qwen3-4B-Instruct-2507 is a later release than Qwen3-8B and beat it by 20 points. Most of the 8B's errors were procedures the note only says are *planned* (39 of 79 wrongly extracted, against 21 for the 4B).
- **Medical training didn't help with instructions.** MedGemma 1.5 4B recognized the clinical terms (conditions recall 93%, medications 97%), but it also listed planned procedures (38 of 79), discontinued medications (15 of 48) and resolved conditions (9 of 34), which the task says to leave out.
- **The large model followed the rules but not faster.** MedGemma 27B got every one of those traps right, and its remaining errors were mostly extra items not in the answer key. It matched the 4B Qwen's accuracy at 1/30 of the speed on this GPU.

A model that understands the domain still has to follow your definitions, and you only find out which models do by measuring on labeled data ([section 10](#10-measure-accuracy-on-data-you-didnt-tune-on)). Try the smallest model first and only move up if your measured accuracy isn't good enough.

**On a bigger GPU, the same conclusion holds.** Given a GPU large enough to hold them (an 80 GB A100), MedGemma 27B and Qwen3-32B run at a practical 1.7-2.4 notes/s — no [offloading](#8-models-larger-than-your-gpu-offloading) needed — but still land only a few points above Qwen3-4B's all-correct rate, at roughly half the speed. 4-bit (AWQ) quantization, which cost the 8B model 13 points on the L4 ([section 5](#5-quantize-instead-of-buying-a-bigger-gpu)), costs these larger models almost nothing. The full numbers are in [Larger models on a bigger GPU](../README.md#larger-models-on-a-bigger-gpu-a100-80-gb).

## 10. Measure accuracy on data you didn't tune on

Before labeling a whole dataset, label a sample whose correct answers you know and measure accuracy, including on the specific cases you're worried about. [`evaluate.py`](../evaluate.py) reports precision and recall for each list, the share of notes with every field correct, and how often each "trap" in the sample data (planned procedures, discontinued medications, family history and so on) was wrongly extracted.

If you change the prompt based on what you see, you're tuning it to those records, and accuracy on them will overstate real-world accuracy. Keep part of your labeled sample aside and only look at it at the end: `evaluate.py --split dev` while tuning, `--split test` for the number you report. Every accuracy number in this guide is on the test split.

If you can't see the data, the container can measure its own accuracy on the client against a dataset of known answers, and report only summary numbers: see [Measuring accuracy when you can't see the data](../README.md#measuring-accuracy-when-you-cant-see-the-data). Use `"eval_split": "dev"` and `"test"` in `run_params` the same way.

## 11. Practical checklist

- [ ] Estimated weights + KV cache memory for the target GPU ([section 1](#1-estimate-memory-before-you-pick-a-model))
- [ ] Using a batching engine (vLLM), sending many records per call ([section 2](#2-use-a-batching-inference-engine))
- [ ] Prompt shows the exact output format; constrained output is on ([section 3](#3-show-the-model-the-exact-output-format))
- [ ] Temperature 0; `max_tokens` set; thinking and evidence only if they earn their cost ([section 4](#4-only-generate-what-you-need))
- [ ] Tried FP8 before a larger GPU, and checked any 4-bit model's accuracy ([section 5](#5-quantize-instead-of-buying-a-bigger-gpu))
- [ ] `max_model_len` set from the longest real prompt, measured with `--count-tokens` ([section 6](#6-set-the-context-length-from-your-data))
- [ ] Chose compiled vs eager mode based on dataset size (`{"enforce_eager": false}` for big jobs) ([section 7](#7-account-for-startup-time-on-fcp))
- [ ] Measured accuracy on a held-out labeled sample, on the client if you can't see the data ([section 10](#10-measure-accuracy-on-data-you-didnt-tune-on))
- [ ] `HF_HUB_OFFLINE=1` set so nothing tries to reach the internet from the client
- [ ] When testing on a shared machine: after stopping a run, check `nvidia-smi`. vLLM's worker process (`VLLM::EngineCore`) can outlive a killed parent and keep holding GPU memory.
