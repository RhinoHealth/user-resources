# Generalized Compute Example - LLM Data Labeling

## Description
This example uses a large language model (LLM) to label free-text records on a Rhino Federated Computing Platform (FCP) client, using Generalized Compute. The data never leaves the client: the model runs next to it, reads each record, and writes the labels to a new output dataset.

The included task reads synthetic clinical notes and extracts three lists: the patient's current **conditions**, current **medications**, and the **procedures** performed at the visit. It compares two models from different families, Qwen3 (Alibaba) and MedGemma (Google), at two sizes. **The code itself is task-agnostic.** Everything specific to the task lives in [`task.yaml`](task.yaml), so you can label your own data by editing that one file.

**It shows how to:**
* Label a dataset with an LLM in batches, efficiently, on a single GPU using [vLLM](https://docs.vllm.ai/)
* Force the model's output to follow a JSON schema so every response can be parsed
* Use the same container image whether the model weights are baked into the image, supplied as runtime external files, or stored as a dataset on the client ([choosing where weights live](guides/choosing_model_placement.md))
* Measure labeling accuracy against a labeled sample before labeling real data
* Choose a model size, precision and settings that fit your GPU ([efficiency guide](guides/efficient_inference.md))

## Contents
- [Resources](#resources)
- [Prerequisites](#prerequisites)
- [Models and their licenses](#models-and-their-licenses)
- [Quick start: test the container locally](#quick-start-test-the-container-locally)
- [Measure speed and accuracy on a GPU](#measure-speed-and-accuracy-on-a-gpu)
- [Run on FCP](#run-on-fcp)
- [Label your own data](#label-your-own-data)
- [Measuring accuracy across sites](#measuring-accuracy-across-sites)
- [Results on the sample data](#results-on-the-sample-data)
- [Troubleshooting](#troubleshooting)
- [Getting Help](#getting-help)

## Resources
- `data/` - The sample dataset (see its [README](data/README.md) and [About the sample data](#about-the-sample-data))
  - `generate_synthetic_notes.py` - Writes a note from each specification with an LLM
  - `ground_truth.csv` - The correct answers for each sample note, used by `evaluate.py`
  - `note_specs.jsonl` - What each note must contain, made by `synthea_to_note_specs.py`
  - `notes.csv` - 279 synthetic clinical notes (`note_id`, `note_text`). This is the input dataset.
  - `synthea_to_note_specs.py` - Turns synthetic patient records from [Synthea](https://synthetichealth.github.io/synthea/) into note specifications
- `guides/` - Background reading (see its [README](guides/README.md))
  - `choosing_model_placement.md` - Whether to put model weights in the container image, in runtime external files, or in a dataset on the client
  - `efficient_inference.md` - Making LLM inference fast and memory-efficient on a single GPU, with measured results
  - `federated_evaluation.md` - Measuring accuracy across several clients with the SDK's federated metrics, without pooling the data
- `models/` - Downloaded models, one folder each (the repo contains no weights; see its [README](models/README.md)). The `MODEL` line at the top of the Dockerfile chooses which one is baked into the image; `none` means no weights.
- `scripts/` - Helper scripts (see its [README](scripts/README.md))
  - `benchmark.sh` - Runs `run.py` and `evaluate.py` for one configuration and saves the results
  - `download_model.sh` - Downloads Qwen, MedGemma or any Hugging Face model into `models/<name>/`
  - `quantize_model.py` - Makes a smaller FP8 or 4-bit (AWQ) copy of a model, for GPUs too small for the original
- `src/` - The labeling code that runs in the container (see its [README](src/README.md))
  - `backends/` - Inference engines: `vllm_backend.py` (recommended) and `hf_backend.py` (Hugging Face transformers, including layer offloading)
  - `evaluation.py` - Scores labels against known answers (used by `evaluate.py` and by `run.py` on the client)
  - `gpu_monitor.py` - Records peak GPU memory during a run
  - `labeler.py` - Turns `task.yaml` into prompts, a JSON schema and an output validator
  - `model_source.py` - Finds the model weights and the input/output files inside the container
  - `pipeline.py` - Reads the input CSV in chunks, labels each chunk and writes results as it goes
- `.dockerignore` - Keeps the build context small
- `.gitignore` - Keeps downloaded weights and local test output out of git
- `Dockerfile` - Builds the Generalized Compute container image
- `evaluate.py` - Compares labels with the ground truth and reports accuracy
- `requirements.txt` - Python dependencies, pinned to the versions this example was tested with
- `run.py` - The entry point: labels the input dataset and writes the output dataset
- `run_on_fcp.ipynb` - Runs the container on FCP with the Rhino SDK, for each model placement
- `federated_evaluation.ipynb` - Measures accuracy across several clients with federated metrics, on two simulated sites
- `task.yaml` - **The labeling task: input columns, label definitions and prompt. Edit this to label your own data.**

## Prerequisites
- **To test the container locally:** Docker, on Linux or macOS. No GPU is needed.
- **To measure speed and accuracy before running on FCP:** a Linux machine with an NVIDIA GPU with enough memory for your chosen model ([how much is enough?](guides/efficient_inference.md#1-estimate-memory-before-you-pick-a-model)), and Python 3.12. The 4B models and the L4 numbers here were measured on a 24 GB NVIDIA L4; the 27B and 32B models, which need a larger GPU, on an 80 GB NVIDIA A100.
- **To run on FCP:** an FCP project, a client with an NVIDIA GPU, and the [Rhino Python SDK](https://docs.rhinofcp.com/).
- To download models: the `hf` command (`pip install huggingface_hub`). If pip refuses with "externally-managed-environment" (common with Homebrew's Python on macOS), use `pipx install huggingface_hub` instead.
- To download MedGemma: a Hugging Face account that has accepted its terms (see [Models and their licenses](#models-and-their-licenses)).

## Models and their licenses
This repository contains no model weights. [`scripts/download_model.sh`](scripts/download_model.sh) downloads them into `models/`, and you choose which one goes into the image with the `ARG MODEL` line at the top of the [`Dockerfile`](Dockerfile).

| Command | Model | License |
|---|---|---|
| `scripts/download_model.sh qwen-small` | Qwen3-0.6B, for local testing | Apache 2.0 |
| `scripts/download_model.sh qwen` | Qwen3-4B-Instruct-2507 | Apache 2.0 |
| `scripts/download_model.sh medgemma-small` | MedGemma 1.5 4B, for local testing | Health AI Developer Foundations (HAI-DEF) terms |
| `scripts/download_model.sh medgemma` | MedGemma 27B (text only) | HAI-DEF terms |
| `scripts/download_model.sh both` | Qwen3-4B-Instruct-2507 and MedGemma 27B | as above |
| `scripts/download_model.sh <org>/<repo>` | any other Hugging Face model | that model's license |

**MedGemma is gated.** Before downloading it, log in to Hugging Face, open the model's page (e.g. [google/medgemma-27b-text-it](https://huggingface.co/google/medgemma-27b-text-it)) and accept the [HAI-DEF terms of use](https://developers.google.com/health-ai-developer-foundations/terms), then run `hf auth login` on the machine you download from. Read the terms and the [prohibited use policy](https://developers.google.com/health-ai-developer-foundations/prohibited-use-policy) before you use it. In particular:
- **Sharing the weights with another organization counts as distributing them**, including in a container image or a runtime-files bucket that another organization's client downloads. The terms allow it on conditions: recipients must get a copy of the terms, modified weights (e.g. quantized ones) must be marked as modified, and a notice must go with the weights. The download script saves that notice as `NOTICE` in the model's folder, so it goes wherever the folder goes.
- **If each site downloads MedGemma itself** and registers it as a dataset on its own client ([option 3](guides/choosing_model_placement.md#option-3-weights-as-a-dataset-on-the-client)), every site holds its own license and nothing is redistributed.
- The terms do not allow using the model for automated decisions about patients' care. Labels from this example are for research and data abstraction, and should be reviewed by people.

## Quick start: test the container locally
**Develop with a small model, then switch to the one you'll actually use.** A small model from the same family (here Qwen3-0.6B, 1.4 GB) goes through the same code paths as a large one but builds, loads and runs in a fraction of the time, so you can find problems with your inputs, `task.yaml` or container in minutes. Its labels won't be accurate; that's not what this step is for.

1. **Download the small model.** Each model goes in its own folder under `models/`, so several can sit side by side:
   ```bash
   scripts/download_model.sh qwen-small        # -> models/Qwen3-0.6B/
   ```
   The `ARG MODEL` line at the top of the [`Dockerfile`](Dockerfile), marked "REPLACE", chooses which one is baked into the image. It's already set to `Qwen3-0.6B`.

2. **Prepare an input folder** laid out the way FCP presents it to the container ([standard input/output paths](../../../tutorials/1_Advanced/1_Data_Engineering/0_intro_to_data_engineering/Tutorial_3_Data_Preparation/README.md#standard-io-file-paths)). The `run_params.json` file is how FCP passes per-run options (see [Run on FCP](#run-on-fcp)); here it limits the test to 5 notes and allows running without a GPU:
   ```bash
   mkdir -p local_test/input
   cp data/notes.csv local_test/input/dataset.csv
   echo '{"limit": 5, "allow_cpu": true}' > local_test/input/run_params.json
   ```

3. **Build and run the container** with [`utils/gc-docker-run.sh`](../../../utils/gc-docker-run.sh), which runs it the way an FCP client does: `/input` read-only, `/output` writable, and no network access:
   ```bash
   ../../../utils/gc-docker-run.sh local_test/input local_test/output
   ```
   The first build takes a while: the image is ~17 GB, mostly vLLM, PyTorch and CUDA libraries. Later builds reuse those layers. **Make sure you have at least 20 GB of free disk space first**; Docker fails partway through the build with "input/output error" or "read-only file system" when the disk fills up.

   Two errors you're likely to see here:
   - **`Permission denied`**: the script isn't marked executable after cloning the repo. Fix it once with `chmod +x ../../../utils/gc-docker-run.sh`.
   - **`Output directory must be empty.`**: the script won't overwrite earlier results. Before running again, remove them with `rm -rf local_test/output`.

4. **Check `local_test/output/dataset.csv`.** One row per note: the `conditions`, `medications` and `procedures` lists (as JSON, e.g. `["Asthma", "Hypertension"]`), and `parse_error`, which is empty when the model's answer was valid.

Without an NVIDIA GPU (e.g. on a Mac), `"allow_cpu": true` makes the container print a warning and run the model on the CPU with the transformers backend instead of vLLM. Without it, the container stops with "No NVIDIA GPU is visible", which is what you want on FCP: a missing GPU should fail in seconds, not label slowly for hours. Expect a few minutes for 5 notes. **Expect wrong labels and some parse errors too**: that's the small model, not a bug. This step only checks that everything is wired up; accuracy is measured with the real model in the next section. On a machine with an NVIDIA GPU and the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), it uses vLLM, like it will on FCP.

**To test the weights-as-a-dataset option** ([what's that?](guides/choosing_model_placement.md)), set `ARG MODEL=none` so the image has no weights, and pass them as a second input instead:
```bash
mkdir -p local_test_ds/input/0 local_test_ds/input/1/file_data
cp data/notes.csv local_test_ds/input/0/dataset.csv
cp -r models/Qwen3-0.6B/* local_test_ds/input/1/file_data/
echo '{"limit": 5, "allow_cpu": true}' > local_test_ds/input/run_params.json
../../../utils/gc-docker-run.sh local_test_ds/input local_test_ds/output   # output: local_test_ds/output/0/dataset.csv
```
**Afterwards, set `ARG MODEL` back to the model you want baked in** (e.g. `Qwen3-0.6B`). Otherwise the next image you build, including one you push to FCP, will have no weights in it.

## Measure speed and accuracy on a GPU
**Optional before your first FCP run.** If you don't have a GPU machine, skip to [Run on FCP](#run-on-fcp) and use a small test run there instead. Measuring here is faster to iterate on, though, when you're choosing a model or tuning settings.

Once the container works, measure the model you plan to use on a Linux machine with an NVIDIA GPU. This doesn't need Docker:

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
scripts/download_model.sh qwen       # Qwen3-4B-Instruct-2507, ~8 GB

python run.py --input data/notes.csv --output results/labels.csv --model models/Qwen3-4B-Instruct-2507
python evaluate.py --pred results/labels.csv --truth data/ground_truth.csv
```

The first run spends 1-2 minutes compiling the model before labeling starts. That's normal; see [section 7 of the efficiency guide](guides/efficient_inference.md#7-account-for-startup-time-on-fcp). `evaluate.py` reports precision, recall and F1 for each list, the share of notes with every list exactly right, and how often the model fell for each kind of trap in the sample notes (see [About the sample data](#about-the-sample-data)). Add `--split test` to score only the notes that weren't used to tune the prompt. With your own data, see [Label your own data](#label-your-own-data).

To compare several settings, `scripts/benchmark.sh` runs both steps and saves the results under `results/<name>/`.

## Run on FCP
[`run_on_fcp.ipynb`](run_on_fcp.ipynb) runs the container on FCP with the Rhino SDK. A few things must exist on the platform before you open it — the notebook's settings cell asks for each one (your username, a project, the image URI, and the path to the notes on the client).

### Before you open the notebook
1. **An FCP account** on your workgroup's instance, and the [Rhino Python SDK](https://docs.rhinofcp.com/) installed (`pip install rhino_health`) to run the notebook.
2. **A project to run in.** [Create one](https://docs.rhinofcp.com/projects/creating-a-new-project) if you don't have it, and note its exact name — the notebook looks the project up by name (case-sensitive).
3. **The notes on the client.** Put the CSV you want to label on the client's mounted storage (e.g. `/rhino_data/llm-labeling/notes.csv`). That path goes in the notebook, which [registers it as a dataset](https://docs.rhinofcp.com/datasets/registering-configuring-and-exporting-datasets) in the project for you — you don't import it by hand. To measure accuracy, put a hand-labeled known-answers CSV on the client too ([details](#measuring-accuracy-when-you-cant-see-the-data)).
4. **The image in your workgroup's registry** — build and push it as below.

### Build and push the image
Build from this folder and push to your workgroup's Rhino-hosted ECR with [`utils/docker-push.sh`](../../../utils/docker-push.sh) (`docker-push.sh <repo-name> <tag>`), after setting `ARG MODEL` at the top of the Dockerfile to the model you'll run (e.g. `Qwen3-4B-Instruct-2507`).

- **Set up your machine to reach the ECR first.** You need Docker and the AWS CLI, and you must authenticate to your workgroup's registry before pushing (the script builds and pushes but does not log you in). See [configuring your environment](https://docs.rhinofcp.com/getting-started/quick-start-guide/fcp-client-installation-and-environment-configuration) and [pushing containers to the ECR](https://docs.rhinofcp.com/getting-started/quick-start-guide/pushing-containers-to-the-ecr), which also tells you your registry name. The resulting URI (`<account>.dkr.ecr.<region>.amazonaws.com/<repo>:<tag>`) is the `IMAGE_URI` you paste into the notebook.
- **Use a new tag for every push**: tags are immutable, so pushing an existing tag fails.

### In the notebook
Open [`run_on_fcp.ipynb`](run_on_fcp.ipynb). **For your first run, bake the weights into the image** — the simplest option, and the notebook's default (`PLACEMENT = "image"`):

1. **Fill in the settings and log in.** Your username, project, image URI and the notes path from the steps above; then connect to the project.
2. **Register the notes** (and optionally the known answers) as datasets in the project.
3. **Create a Generalized Compute code object** with the image, and run it on a few notes first.
4. **Check the results**: the output dataset on the client has one row per note. If you passed known answers ([see below](#measuring-accuracy-when-you-cant-see-the-data)), a second output dataset has the accuracy numbers.

Once that works, read [choosing where the weights live](guides/choosing_model_placement.md). Weights can also be supplied as runtime external files or as a dataset on the client, which can suit large models, weights that change often, or weights that must stay on the customer's network. The notebook covers all three.

**What to expect.** All three placements were tested end to end on an FCP client with one NVIDIA L4, labeling all 279 sample notes:

| Placement | Model | Before the container starts | Model load | Labeling |
|---|---|---|---|---|
| In the image | Qwen3-4B-Instruct-2507 | Image pull (first run only) | 67 s | 71 s (3.9 notes/s) |
| Runtime external files | Qwen3-4B-Instruct-2507 | About 1 min to download 8 GB, on every run | 68 s | (20-note test run) |
| Dataset on the client | MedGemma 1.5 4B | Nothing; the 8 GB import took about 11 min, once | 107 s | 98 s (2.9 notes/s) |

The accuracy reported by the runs on FCP matched the measurements in [Results on the sample data](#results-on-the-sample-data). The first run on a client also pulls the image: about 17 GB, plus the weights if they're baked in. Later runs only pull the layers that changed.

**Large models on a bigger GPU.** MedGemma 27B and Qwen3-32B don't fit comfortably on a 24 GB L4, but run well on a larger GPU. All six configurations below were tested end to end on an FCP client with one **NVIDIA A100 (80 GB)**, with the weights supplied [as a dataset on the client](guides/choosing_model_placement.md#option-3-weights-as-a-dataset-on-the-client) — the right fit for weights this large. Each labeled all 279 notes with **no parse failures**, and in-container speed matched the same GPU outside FCP (the container's own networking adds no penalty):

| Model | Precision | Weights | Model load | Labeling |
|---|---|---|---|---|
| MedGemma 27B | bf16 | 51 GB | 137 s | 1.69 notes/s |
| MedGemma 27B | FP8 | 27 GB | 95 s | 1.72 notes/s |
| MedGemma 27B | AWQ (4-bit) | 16 GB | 117 s | 1.79 notes/s |
| Qwen3-32B | bf16 | 62 GB | 136 s | 2.36 notes/s |
| Qwen3-32B | FP8 | 32 GB | 122 s | 2.14 notes/s |
| Qwen3-32B | AWQ (4-bit) | 19 GB | 83 s | 2.40 notes/s |

Importing each large model as a dataset took roughly an hour, once, scaling with size (against about 11 minutes for the 8 GB 4B model); after that the weights live on the client and every run links to them. The quantized checkpoints load fastest at run time because there is less to read from disk. Accuracy for these runs is in [Results on the sample data](#results-on-the-sample-data).

**Changing options without rebuilding:** the code run's `run_params` are written to `/input/run_params.json`, and `run.py` reads them as option values, e.g. `{"limit": 20}` for a test run or `{"max_model_len": 2048}`. Rebuilding the image to change an option would mean pushing again, and clients would pull it again instead of using their cached copy.

**GPU access:** the Dockerfile sets `NVIDIA_VISIBLE_DEVICES=all` and `NVIDIA_DRIVER_CAPABILITIES=compute,utility`. Keep these if you write your own Dockerfile: on clients that run on Kubernetes, containers don't request a GPU, and without these variables they can't see it. The image also needs a C compiler (`gcc`), which vLLM uses to build a small GPU helper when it starts.

## Label your own data
1. Edit [`task.yaml`](task.yaml). The comments at the top list the label types you can use.
   - `input` - the names of your id and text columns
   - `labels` - the fields you want, with a clear description of each. Spell out the edge cases; the [efficiency guide](guides/efficient_inference.md#3-show-the-model-the-exact-output-format) shows how much this matters.
   - `include_evidence` - turn on to also get a quote from the text supporting each label, if people will review the labels (about 2× slower)
   - `prompt` - reword it for your kind of text. Keep `{field_descriptions}` and `{text}` in `user_template`, and double any other braces (`{{ }}`).
2. **Check that your longest records fit.** Each record plus the instructions must fit in `max_model_len` (4,096 tokens by default; the instructions use about 500, leaving roughly 2,500 words of English for the record). Longer records aren't labeled: they get a `parse_error` starting with "too long". To measure your records, run with `run_params` `{"count_tokens": true}` (or `python run.py --count-tokens ...`): it labels nothing, needs no GPU, and reports the longest prompt and a suggested `max_model_len`. Raise `max_model_len` if your GPU has room ([section 6 of the efficiency guide](guides/efficient_inference.md#6-set-the-context-length-from-your-data)).
3. Label a small sample whose correct answers you know, and measure accuracy with `evaluate.py` before labeling everything ([why](guides/efficient_inference.md#10-measure-accuracy-on-data-you-didnt-tune-on)). The answers go in a CSV like [`data/ground_truth.csv`](data/ground_truth.csv): your id column, then one column per label with the same names, empty for null. Lists are JSON, e.g. `["Asthma", "Hypertension"]`, and their items are matched leniently: case, doses and dosage forms are ignored, and a prediction can add words ("Biopsy of breast mass" matches "Biopsy of breast") or drop up to half of them ("hypertension" matches "Essential hypertension"). Other text must match exactly (`present`, not `Present`); numbers match by value (`51` and `51.0` are the same). Only records that appear in both files are scored.
4. Pick the smallest model that's accurate enough, and **tune the prompt for each model separately**: the same wording can help one model and hurt another (see [Results on the sample data](#results-on-the-sample-data)). Download each candidate with `scripts/download_model.sh` and compare them as in [Measure speed and accuracy on a GPU](#measure-speed-and-accuracy-on-a-gpu), passing each one with `--model`.

### Measuring accuracy when you can't see the data
On FCP, the person writing the code often can't see the records being labeled. Three ways to measure accuracy anyway:

- **Let the container score itself on the client** (recommended). Someone who can see the data labels a sample by hand, in the format above, and registers it as a dataset. Pass it to the code run as an extra input, and tell `run.py` which input it is with `run_params`, e.g. `{"truth_input": 1}`. After labeling, the run compares its labels with the known answers and writes **summary numbers only** (accuracy per field, all fields correct, parse failures) to a second output dataset and the run log. Nothing about individual records is reported, and any group smaller than 20 records is left out (`min_eval_records`). [`run_on_fcp.ipynb`](run_on_fcp.ipynb) has the optional steps. To try it locally, add the answers as a second input:
  ```bash
  mkdir -p local_test_eval/input/0 local_test_eval/input/1
  cp data/notes.csv local_test_eval/input/0/dataset.csv
  cp data/ground_truth.csv local_test_eval/input/1/dataset.csv
  echo '{"limit": 20, "truth_input": 1, "allow_cpu": true}' > local_test_eval/input/run_params.json
  ../../../utils/gc-docker-run.sh local_test_eval/input local_test_eval/output   # numbers: local_test_eval/output/1/dataset.csv
  ```
  To tune prompts without fooling yourself ([why](guides/efficient_inference.md#10-measure-accuracy-on-data-you-didnt-tune-on)), add `"eval_split": "dev"` while tuning and `"test"` for the final number.
- **Someone with access to the data** runs the container and `evaluate.py` where the data lives. `evaluate.py` also lists every wrong answer, which helps when tuning, but those details must stay with the data.
- **Use a sample that resembles the real data** and can be shared, such as public or synthetic records, as this example does (see [About the sample data](#about-the-sample-data)). Accuracy on the real data may differ, so check it with one of the other two ways before relying on it.

### About the sample data
All 279 notes are **synthetic**, so they contain no real patient information and can be shared freely. They were made in two steps:

1. **Synthetic patients.** [Synthea](https://synthetichealth.github.io/synthea/) (Apache 2.0) generated 400 realistic but entirely fictional patient histories. For each patient, [`synthea_to_note_specs.py`](data/synthea_to_note_specs.py) picks one visit and lists what the note must contain: the patient's active conditions, current medications, and the procedures done at that visit. Those lists are the answer key.
2. **Notes written from the lists.** An LLM (Microsoft [phi-4](https://huggingface.co/microsoft/phi-4)) wrote one note per visit, using exactly those names and nothing else. Each note was checked automatically and then re-read by the model with targeted yes/no questions; notes that failed were rewritten, and 21 of 300 that kept failing were dropped. A different model family (phi-4) wrote the notes than the ones being graded (Qwen and MedGemma), so they aren't graded on text in their own style.

Each note also contains one or two **traps**: things that are mentioned but must not be extracted, because they're not current or not the patient's. There are six kinds: a resolved condition, a medication the patient stopped, a drug allergy, a relative's condition (family history), a condition the note rules out ("no history of ..."), and a procedure that's only planned. `evaluate.py` reports how often each kind was wrongly extracted.

Notes are split into a **dev** set (93 notes), used to tune the prompt and label definitions, and a **test** set (186 notes), used only for the final numbers.

To regenerate: see the docstring of [`synthea_to_note_specs.py`](data/synthea_to_note_specs.py) for the Synthea command, then run `python data/generate_synthetic_notes.py --model <path-to-phi-4> --quantization fp8`.

## Measuring accuracy across sites
The accuracy report above is per client. When the container runs on **several** clients, you can
measure accuracy **across all of them together** with the Rhino SDK's federated metrics, without
copying any site's data into one place.

Pass `"federated_eval": true` in `run_params` (alongside the known answers) and each run writes an
extra output: one row per record of **integer counts only** -- no labels, no text -- such as
`all_fields_correct` (0/1), `tp_/npred_/ntrue_` per field, and trap present/leaked flags. The SDK
then aggregates those counts across sites: a federated `Mean` of `all_fields_correct` for cross-site
accuracy, and a federated `Sum` of the count columns for precision, recall, F1 and trap-leakage
rates. Only the combined numbers ever leave a client.

The key is that every metric is a ratio of two sums, so you **sum the counts across sites and divide
once**, rather than averaging each site's percentage (which mis-weights sites of different sizes).
[`federated_evaluation.ipynb`](federated_evaluation.ipynb) runs this end to end on two simulated
sites, and [`guides/federated_evaluation.md`](guides/federated_evaluation.md) explains the idea and
the privacy model.

## Results on the sample data
Measured on one NVIDIA L4 (24 GB), on the 186 test notes. Details and more comparisons are in the [efficiency guide](guides/efficient_inference.md).

| Model | Speed | Conditions F1 | Medications F1 | Procedures F1 | All 3 lists exactly right |
|---|---|---|---|---|---|
| Qwen3-4B-Instruct-2507 | 4.1 notes/s | 0.96 | 0.97 | 0.80 | 64% |
| MedGemma 1.5 4B | 4.3 notes/s | 0.93 | 0.93 | 0.71 | 34% |

Both models find nearly every item (recall 0.93-0.99 for conditions and medications). The difference is in what they wrongly add: MedGemma 1.5 4B extracted the planned procedure in 38 of 79 notes that had one, a stopped medication in 15 of 48, and a resolved condition in 9 of 34, against 21, 1 and 2 for Qwen3-4B. Procedures are the hardest list for both, because the line between "done at this visit" and "planned" or "routine" is the hardest to draw.

The prompt was tuned on the dev notes. A clearer definition of procedures raised Qwen3-4B's dev score from 59% to 69% all-correct, while the same change lowered MedGemma 1.5 4B's from 47% to 32%. Tune for the model you'll use.

**MedGemma 27B** needs about 54 GB in its original precision, so it doesn't fit on a 24 GB L4 without a workaround. On the first 100 notes:

| MedGemma 27B on the L4 | Speed | All 3 lists exactly right |
|---|---|---|
| 4-bit, loaded with bitsandbytes (transformers) | 0.12 notes/s | 63% |
| 8-bit (FP8) with part of the model in CPU memory (vLLM) | 0.06 notes/s | 64% |
| Original precision, most layers in CPU memory (transformers) | 0.003 notes/s (30 notes only) | 60% |

On the same 100 notes, Qwen3-4B got 68% and MedGemma 1.5 4B 38%. MedGemma 27B fell for almost no traps (1 in 150), but it was 35 times slower than the 4B models and no more accurate overall than Qwen3-4B. The efficiency guide explains the workarounds and when they're worth it.

### Larger models on a bigger GPU (A100 80 GB)
With a GPU large enough to hold them, the 27B and 32B models run at a practical speed instead of needing the L4 workarounds above. Measured on FCP on the 186 test notes (the operational numbers — load time, throughput, dataset-placement import — are in [Run on FCP](#run-on-fcp)):

| Model | Precision | Conditions F1 | Medications F1 | Procedures F1 | All 3 lists exactly right |
|---|---|---|---|---|---|
| Qwen3-32B | bf16 | 0.96 | 0.97 | 0.87 | 66.7% |
| Qwen3-32B | FP8 | 0.96 | 0.97 | 0.87 | 65.6% |
| Qwen3-32B | AWQ | 0.95 | 0.97 | 0.90 | 65.6% |
| MedGemma 27B | bf16 | 0.95 | 0.97 | 0.88 | 64.5% |
| MedGemma 27B | FP8 | 0.95 | 0.97 | 0.87 | 62.9% |
| MedGemma 27B | AWQ | 0.95 | 0.97 | 0.87 | 62.4% |

Three things stand out, and they echo the smaller-model results:
- **The big models edge out the 4B, but only just.** Qwen3-32B bf16 is the most accurate here at 66.7%, against 64% for Qwen3-4B — a few points for roughly 25× the weights and about half the speed. A bigger model mostly buys a little accuracy, not speed.
- **Quantization is nearly free on these models.** FP8 and AWQ cost at most 1-2 points of all-correct, and on Qwen3-32B AWQ even edged procedures up (0.90 F1). Unlike the 8B on the L4, where 4-bit cost 13 points, 4-bit holds up well at this size — but still check it on your own data.
- **MedGemma 27B remains the best rule-follower.** As on the L4, it extracted the fewest planned procedures and other traps; its all-correct rate trails Qwen only because it adds more items that aren't in the answer key.

## Troubleshooting
- **"No NVIDIA GPU is visible in this container"**: on FCP, check that the client has a GPU, and that the image sets `NVIDIA_VISIBLE_DEVICES=all` and `NVIDIA_DRIVER_CAPABILITIES=compute,utility` (this example's Dockerfile does). Some clients start containers without requesting a GPU and only expose it to images that set these. Locally without a GPU, add `"allow_cpu": true` to `run_params.json`.
- **"Failed to find C compiler"** in the run's log: the image has no `gcc`. This example's Dockerfile installs it; add it to your own if you wrote one.
- **"Failed exporting input dataset"**: an input dataset wasn't ready on the client. A weights dataset takes minutes to import, and a run started before the import finishes fails like this. Wait until the dataset's import status is `Complete` (the notebook does).
- **"cannot be overwritten because the tag is immutable"** when pushing: push with a new tag, e.g. add `-v2`.
- **"No model weights found"**: the container looked in `/model`, `/external_data` and `/input` and found no folder with `config.json` and `*.safetensors`. Check that the weights were baked in, listed in `external_storage_file_paths`, or passed as an input dataset.
- **"Found more than one model"**: more than one set of weights was found. Pass only one, or choose one with `run_params`, e.g. `{"model": "/input/1/file_data"}`.
- **The wrong model was used** (the log says `Using model found at /model` when you supplied the weights another way): weights baked into the image take priority. Rebuild with `ARG MODEL=none`.
- **Out of GPU memory, or "KV cache is needed, which is larger than the available KV cache memory"**: the model plus its working memory doesn't fit. Lower `--max-model-len`, use a quantized model, or see [section 6 of the efficiency guide](guides/efficient_inference.md#6-set-the-context-length-from-your-data).
- **Many `parse_error` values in the output**: make sure constrained output isn't disabled (`--no-guided`), and that `max_tokens` is large enough for your fields (truncated responses can't be parsed).
- **GPU memory still in use after stopping a run** (local testing): vLLM's worker process can outlive its parent. Check `nvidia-smi` and stop any leftover `VLLM::EngineCore` process.

## Getting Help
For additional support, check out [RhinoDocs](https://docs.rhinofcp.com/) or reach out to [support@rhinofcp.com](mailto:support@rhinofcp.com).
