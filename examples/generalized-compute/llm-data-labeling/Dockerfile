# Generalized Compute container for LLM data labeling.

# ============================================================================================
# CHOOSE THE MODEL. Replace the value on the ARG MODEL line below with the name of a folder
# under ./models/. Download models first with scripts/download_model.sh, e.g.:
#   scripts/download_model.sh qwen-small   ->  MODEL=Qwen3-0.6B             (local testing)
#   scripts/download_model.sh qwen         ->  MODEL=Qwen3-4B-Instruct-2507
#   scripts/download_model.sh medgemma     ->  MODEL=medgemma-27b-text-it   (gated: HAI-DEF terms)
#   MODEL=none: no weights in the image, for when they're supplied at run time as runtime
#   external files or as a dataset on the client. See guides/choosing_model_placement.md.
# Test locally with a small model, then switch to the one you'll run on FCP before pushing.
# ============================================================================================
# REPLACE the value below:
ARG MODEL=Qwen3-0.6B

FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    # Clients usually can't reach the internet. Never try to download anything at run time.
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    VLLM_NO_USAGE_STATS=1 \
    # Use PyTorch's sampler rather than FlashInfer's, which must be compiled on first use
    # (this image has no C++ compiler, and every FCP run starts with an empty build cache).
    VLLM_USE_FLASHINFER_SAMPLER=0

# Non-root user, matching the other FCP examples.
ARG UID=5642
ARG GID=5642
RUN ( getent group $GID >/dev/null || groupadd -r -g $GID localgroup ) \
 && useradd -m -l -s /bin/bash -g $GID -N -u $UID localuser

# Python dependencies. These layers only rebuild when requirements.txt changes.
# They're installed in two steps, PyTorch with its CUDA libraries (~4.6 GB) and then everything
# else (~4.8 GB), so the image has two medium-sized layers instead of one huge one. A push
# uploads each layer in a single request; smaller layers are less likely to be cut off on a slow
# or unreliable connection, and a layer that finished uploading isn't sent again on a retry.
# Each step chowns only the files it added: changing files from an earlier layer would copy
# them into this one and double the image size.
ENV VIRTUAL_ENV=/venv PATH="/venv/bin:$PATH"
COPY requirements.txt /tmp/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m venv /venv \
 && pip install -U pip \
 && pip install "$(grep -E '^torch==' /tmp/requirements.txt | cut -d' ' -f1)" \
 && chown -R $UID:$GID /venv
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r /tmp/requirements.txt \
 && find /venv ! -user $UID -exec chown -h $UID:$GID {} +

# A C compiler. Triton (used by vLLM) compiles a small helper module for the GPU the first time
# it starts, and fails with "Failed to find C compiler" without one. It's installed after the
# Python packages so adding it doesn't rebuild those layers.
RUN apt-get update \
 && apt-get install -y --no-install-recommends gcc libc6-dev \
 && rm -rf /var/lib/apt/lists/*

# Model weights BEFORE code: changing the code then only rebuilds (and re-pushes) the small
# code layer below, not the multi-GB weights layer.
# "failed to compute cache key ... not found" here means models/<MODEL>/ doesn't exist yet.
# (ARG is declared here, not earlier: a build arg is part of the cache key of every RUN after
# its declaration, so declaring it earlier would reinstall all the dependencies on every model switch.)
ARG MODEL
COPY --chown=$UID:$GID models/${MODEL}/ /model/

# Code and task definition.
WORKDIR /home/localuser
COPY --chown=$UID:$GID run.py task.yaml ./
COPY --chown=$UID:$GID src/ ./src/

USER localuser
ENV HOME=/home/localuser

# Skip vLLM's compile step by default. Every FCP run starts a fresh container, so the compile
# cost is paid every time; for jobs under ~5,000 records eager mode is faster overall. For larger
# jobs, turn it off per run with run_params {"enforce_eager": false}. See
# guides/efficient_inference.md, section 7.
ENV ENFORCE_EAGER=1

# GPU access. Some FCP clients (Kubernetes) start containers without requesting a GPU, and the
# node exposes it only to images that set these. Without them, run.py stops with "No NVIDIA GPU
# is visible". (Set near the end so changing them doesn't rebuild the dependency layers above.)
ENV NVIDIA_VISIBLE_DEVICES=all \
    NVIDIA_DRIVER_CAPABILITIES=compute,utility

# Set options per run with run_params rather than here: options on this command line can't be
# changed without rebuilding the image.
CMD ["python", "run.py"]
