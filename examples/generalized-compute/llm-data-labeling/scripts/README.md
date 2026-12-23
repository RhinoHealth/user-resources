# Scripts

## Description
Helper scripts for getting models and measuring them. Run them from the example's folder (the one above this one).

## Resources
- `benchmark.sh` - Runs `run.py` and `evaluate.py` for one configuration and saves the labels, metrics and accuracy under `results/<name>/`. Needs a Linux machine with an NVIDIA GPU (see [Measure speed and accuracy on a GPU](../README.md#measure-speed-and-accuracy-on-a-gpu)). Example: `scripts/benchmark.sh qwen3-4b models/Qwen3-4B-Instruct-2507`
- `download_model.sh` - Downloads a model from Hugging Face into `models/<name>/`. Run it without arguments to see the choices (`qwen-small`, `qwen`, `medgemma-small`, `medgemma`, `both`, or any `<org>/<repo>`). For MedGemma it also saves the required license notice as `NOTICE` (see [Models and their licenses](../README.md#models-and-their-licenses))
- `quantize_model.py` - Makes a smaller copy of a model, in FP8 or 4-bit (AWQ), for GPUs too small for the original. Needs a GPU and the `llmcompressor` package; see the docstring at the top for usage, measured times, and what to watch out for (see also [section 5 of the efficiency guide](../guides/efficient_inference.md#5-quantize-instead-of-buying-a-bigger-gpu))

## Getting Help
For additional support, check out [RhinoDocs](https://docs.rhinofcp.com/) or reach out to [support@rhinofcp.com](mailto:support@rhinofcp.com).
