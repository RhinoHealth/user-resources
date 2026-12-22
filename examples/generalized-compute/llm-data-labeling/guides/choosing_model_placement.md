# Choosing Where Your Model Weights Live

When you run an LLM on a Rhino Federated Computing Platform (FCP) client, the model weights have to reach the machine that hosts the data. There are three ways to get them there, plus a fourth option where the model doesn't run on the client at all.

The labeling code in this example is the same for every option. The only thing that changes is the folder the weights are loaded from, and [`src/model_source.py`](../src/model_source.py) finds that folder automatically. So you can start with one option and switch later without rewriting anything.

## Contents
- [The options at a glance](#the-options-at-a-glance)
- [How to choose](#how-to-choose)
- [Option 1: Weights inside the container image](#option-1-weights-inside-the-container-image)
- [Option 2: Weights as runtime external files](#option-2-weights-as-runtime-external-files)
- [Option 3: Weights as a dataset on the client](#option-3-weights-as-a-dataset-on-the-client)
- [Option 4: A trusted integration (model runs outside the client)](#option-4-a-trusted-integration-model-runs-outside-the-client)
- [Model licenses](#model-licenses)
- [Edge cases](#edge-cases)

## The options at a glance

| | Where the weights appear in the container | Reused between runs? | Can be shared with other workgroups? | Weights leave the customer's network? |
|---|---|---|---|---|
| 1. In the container image | `/model` | Yes, while the image stays cached on the client | Only by sharing the image | Yes (stored in the container registry) |
| 2. Runtime external files | `/external_data/<path>` | No, downloaded on every run | Yes, by publishing each file to a project | Yes (stored in the workgroup's FCP-managed S3 bucket) |
| 3. Dataset on the client | `/input/<n>/file_data/...` | Yes, they live on the client | No | No |
| 4. Trusted integration | Not applicable: the model is called over the network | Not applicable | Not applicable | The *data* is sent to the external service |

## How to choose

Work through these questions in order. The first "yes" is usually your answer.

1. **Is the model closed-source, or does the client lack a suitable GPU?**
   Use a [trusted integration](#option-4-a-trusted-integration-model-runs-outside-the-client). Check the [`resource-utilization`](../../../rhino-sdk/resource-utilization) example to see what GPU and RAM a client actually has.

2. **Must the weights never leave the customer's network?** (For example, a model fine-tuned on the customer's own patients.)
   Store them [as a dataset on the client](#option-3-weights-as-a-dataset-on-the-client). Options 1 and 2 both upload the weights to FCP-managed storage.

3. **Are the code and weights fairly stable, and does the client have room to keep the image cached?**
   Put the weights [in the container image](#option-1-weights-inside-the-container-image). This is the preferred option whenever it fits.

4. **Do the weights change often, or does your workgroup need to share the weights with other workgroups in the project?**
   Use [runtime external files](#option-2-weights-as-runtime-external-files), but keep in mind the weights are downloaded on every run.

5. **Are the weights too large to download on every run, or to keep cached in an image?**
   Store them [as a dataset on the client](#option-3-weights-as-a-dataset-on-the-client).

## Option 1: Weights inside the container image

**This is the preferred option.** The client keeps a container image after the first time it pulls it. Before each later run it checks the registry for a newer version, and only downloads what changed.

How big is the image? This example's image is about 17 GB without weights (mostly vLLM, PyTorch and CUDA libraries), about 25 GB with Qwen3-4B-Instruct-2507, and about 33 GB with Qwen3-8B.

**Watch out for:**
- **A full disk can push the image out of the cache.** Clients don't delete images after a run, but clients running on Kubernetes remove unused images when the disk gets full (by default, above 85% use). A very large image on a client with little free disk may then be pulled again on the next run. Check the client's free disk space before choosing this option for a large model.
- **Frequent rebuilds cancel out the caching.** Every change to the code *or* the weights means rebuilding the image, pushing it to the registry, and the client pulling it again. If you're still iterating on either, a different option may be faster overall.
- **Docker layer order matters.** Copy the weights into the image *before* your code (see the [`Dockerfile`](../Dockerfile)). Then a code change only rebuilds and re-pushes the small code layer, and the weight layer is reused.

## Option 2: Weights as runtime external files

The weights are uploaded once to your workgroup's FCP-managed S3 bucket and appear inside the container at `/external_data/<path>` for any run that lists them in `external_storage_file_paths`. See [`run_on_fcp.ipynb`](../run_on_fcp.ipynb) for the steps with this example, and [`runtime_external_files.ipynb`](../../../rhino-sdk/runtime_external_files.ipynb) for more about the bucket.

**Your workgroup needs a bucket first.** Rhino creates it on request: contact [support@rhinofcp.com](mailto:support@rhinofcp.com) if you don't have one.

A run must list **every file** it needs in `external_storage_file_paths`. Listing a folder isn't enough. The notebook builds the list for you from your local copy of the model folder.

**Good for:**
- **Weights that change often.** Swap the files in the bucket; no image rebuild is needed.
- **Reuse across projects.** Files in your workgroup's bucket aren't tied to a project, so the same upload works in every project your workgroup is in.
- **Sharing weights with other workgroups.** For example, a workgroup that owns fine-tuned weights can share them with collaborators in a project. Publishing works one file at a time, in one project at a time, so a model means publishing each of its files:
  ```python
  from rhino_health.lib.endpoints.runtime_file.runtime_file_dataclass import RuntimeFilePublishInput

  # Publishing needs each file's full path, starting with your runtime files bucket's name.
  buckets = session.runtime_file.get_runtime_files(project.uid).model_extra
  bucket_root = next(name for name, node in buckets.items()
                     if (node.info or {}).get("file_type") == "Code Artifacts")
  for path in external_storage_file_paths:  # e.g. "models/Qwen3-4B-Instruct-2507/config.json"
      session.runtime_file.publish(
          RuntimeFilePublishInput(file_path=f"{bucket_root}/{path}", project=project.uid)
      )
  ```
  Use the full path here even though your own runs list the shorter path: publishing with the short path fails with "Object matching query does not exist". `session.runtime_file.unpublish_runtime_file(...)` takes the same input and stops sharing a file. Collaborators find published files with `session.runtime_file.get_runtime_files(project_uid, include_collaborator_files=True)`. They list each file by its **full path in the bucket** (starting with the bucket name), and the files appear in their container at `/external_data/<that full path>`. With the short path, their run is rejected with "Runtime file ... does not exist". Collaborators see only the files you published, not the rest of your bucket.

**Watch out for:**
- **The client downloads the weights on every run.** For a multi-gigabyte model this adds time to every run and is the main reason to prefer option 1 or 3 for large models. In our test, a client in the cloud downloaded Qwen3-4B's 8 GB in about a minute (about 155 MB/s); a client with a slower connection to the bucket takes proportionally longer, on every run. The client also needs free disk space for a full copy of the weights during each run.
- **Never store sensitive information in runtime files.**

## Option 3: Weights as a dataset on the client

The weights are copied onto the client and registered as an FCP dataset made only of files. Clients usually have no internet access, so download the model on another machine (e.g. with `scripts/download_model.sh`) and copy the folder to the client, typically over SFTP; see [Getting Data Onto the Client](../../../../tutorials/1_Advanced/1_Data_Engineering/0_intro_to_data_engineering/Tutorial_0_Getting_Data_Onto_the_Client/README.md). To register it, point the dataset's `file_base_path` at the model folder and give no CSV, and FCP generates the CSV itself (one row per file). When you run the code, you pass that dataset as an additional input, and the weights appear under `/input/<n>/file_data/`, with the folder structure kept. See [`run_on_fcp.ipynb`](../run_on_fcp.ipynb).

Registering the dataset copies every file into FCP's storage on the client and computes a checksum for each, so it takes a while for a large model and needs that much free disk: about 11 minutes for MedGemma 1.5 4B's 8 GB in our test, and roughly an hour each for MedGemma 27B (51 GB) and Qwen3-32B (62 GB), scaling with size. This happens once, and is the main reason this option suits large weights: you pay the copy once at import, then every run links to the stored files with no further copying — unlike runtime external files, which re-download the weights on every run. **Wait for the import to finish before starting a run** (the dataset's import status becomes `Complete`); a run started earlier fails with "Failed exporting input dataset". While the copy is still going, the status can read `Error`. Runs link to the stored files instead of copying them, so starting a run doesn't add any copying.

**Good for:**
- **Very large weights.** They already live on the client, so nothing is downloaded at run time.
- **Choosing a model at run time.** Upload several weight datasets; the dataset you pass to a run is the model it uses. No rebuild and no code change.
- **Keeping weights inside the customer's firewall.** The weights are never uploaded to an FCP-managed bucket.

**Watch out for:**
- **Weights cannot be published to other workgroups** the way runtime external files can.
- **Registering a dataset with both a CSV and files** requires a column of file paths relative to the files folder. Registering the files alone, as here, avoids that.

## Option 4: A trusted integration (model runs outside the client)

Trusted integrations let the client call an external model service, for example Amazon Bedrock, instead of running the model locally. [CONFIRM: details once the trusted integration example is written]

**Good for:**
- Clients without a suitable GPU.
- Closed-source models that cannot be downloaded.

**Watch out for:**
- **The data being labeled is sent to the external service.** Make sure that is allowed by the data owner's governance and agreements.
- Per-request cost and rate limits.

## Model licenses
A model's license can also decide where its weights may go. Qwen (Apache 2.0) can be copied and shared freely. MedGemma's [HAI-DEF terms](https://developers.google.com/health-ai-developer-foundations/terms) treat giving the weights to another organization as distributing them, which is allowed only on conditions (see [Models and their licenses](../README.md#models-and-their-licenses)). With options 1 and 2, the client that pulls the image or downloads the runtime files often belongs to another organization. With option 3, each site can download the model itself under its own acceptance of the terms, so nothing is redistributed.

## Edge cases
- **A model baked into the image wins.** `src/model_source.py` searches `/model`, then `/external_data`, then `/input`, and uses the first place it finds a model. So if the image has weights in it, weights you supply as runtime files or a dataset are **ignored**; the only sign is the `Using model found at /model` line in the run's log. When you supply the weights another way, build the image with `ARG MODEL=none`.
- **More than one model found.** If the container finds more than one model in the same place (for example, two weight datasets passed as inputs), it stops instead of guessing. Choose one with the `model` option in the code run's `run_params`, e.g. `{"model": "/input/1/file_data"}`. (Outside FCP, `--model` or the `MODEL_PATH` environment variable do the same.)
