"""
Find the model weights and the input/output files inside a Generalized Compute container.

The same container image works whichever way the model weights are delivered; only the
place they show up differs:

  baked into the image   -> /model                       (COPY'd in the Dockerfile)
  runtime external files -> /external_data/<path>         (listed in external_storage_file_paths)
  a dataset on the client-> /input/<n>/file_data/...      (passed as an extra input dataset)

Rather than hard-coding one of these, `find_model_dir` searches them in order and uses the
first folder that looks like a Hugging Face model (it contains a config.json). To skip the
search, give the path with the `model` run parameter on FCP (run_params {"model": "<path>"}),
or with --model or the MODEL_PATH environment variable when running locally.

When the weights come from a dataset, choosing *which* dataset you pass as input at run
time is how you choose the model. No rebuild is needed.
"""

from __future__ import annotations

import os
from pathlib import Path

# Everything is relative to "/" inside a real container. Set GC_ROOT to a folder that mimics
# that layout (input/, output/, external_data/, model/; note: model/, singular, as inside the image) to test path handling without Docker.
ROOT = Path(os.environ.get("GC_ROOT", "/"))

# Searched in this order.
MODEL_SEARCH_ROOTS = [ROOT / "model", ROOT / "external_data", ROOT / "input"]
# How deep below each root to look for config.json. Keeps the search fast on large datasets.
MAX_DEPTH = 5


def _model_dirs_under(root: Path) -> list[Path]:
    found: dict[Path, Path] = {}  # real path -> first path it was found at
    if not root.is_dir():
        return []
    root_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        depth = len(Path(dirpath).parts) - root_depth
        if "config.json" in filenames and any(f.endswith(".safetensors") for f in filenames):
            # FCP adds symlinks such as /input/file_data -> /input/0/file_data, so the same
            # folder can be reached by two paths. Count it once.
            found.setdefault(Path(dirpath).resolve(), Path(dirpath))
            dirnames.clear()  # don't descend into a model folder
        elif depth >= MAX_DEPTH:
            dirnames.clear()
    return sorted(found.values())


def find_model_dir(explicit: str | None = None) -> Path:
    explicit = explicit or os.environ.get("MODEL_PATH")
    if explicit:
        p = Path(explicit).expanduser()
        if not p.is_dir():
            raise SystemExit(f"Model directory not found: {p}")
        return p

    for root in MODEL_SEARCH_ROOTS:
        candidates = _model_dirs_under(root)
        if len(candidates) == 1:
            print(f"Using model found at {candidates[0]}")
            return candidates[0]
        if len(candidates) > 1:
            listing = "\n  ".join(map(str, candidates))
            raise SystemExit(
                f"Found more than one model under {root}. Choose one with the `model` run parameter "
                f'(on FCP, run_params {{"model": "<path>"}}; locally, --model or MODEL_PATH):\n  {listing}'
            )

    raise SystemExit(
        "No model weights found. Looked for a folder containing config.json + *.safetensors under "
        + ", ".join(map(str, MODEL_SEARCH_ROOTS))
        + ". Bake the weights into the image at /model, list them in external_storage_file_paths, "
          "pass them as an input dataset, or give their path with the `model` run parameter "
          "(--model or MODEL_PATH when running locally)."
    )


def default_io_paths() -> tuple[Path, Path]:
    """Input/output CSV paths following the Generalized Compute conventions.

    A Code Object with a single input uses /input/dataset.csv -> /output/dataset.csv.
    With more than one input (e.g. the notes plus a dataset holding the model weights),
    each input gets a numbered folder: /input/0/dataset.csv -> /output/0/dataset.csv.
    """
    if (ROOT / "input/dataset.csv").is_file():
        return ROOT / "input/dataset.csv", ROOT / "output/dataset.csv"
    return ROOT / "input/0/dataset.csv", ROOT / "output/0/dataset.csv"
