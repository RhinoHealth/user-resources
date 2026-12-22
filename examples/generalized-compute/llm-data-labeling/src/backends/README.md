# Inference backends

## Description
The two ways this example can run a model. `run.py` picks one with `--backend` (or `"backend"` in `run_params`); vLLM is the default.

## Resources
- `__init__.py` - `make_backend()`, which creates the chosen backend
- `base.py` - The interface both backends implement: label a batch of prompts, report the prompt-length limit, count tokens
- `hf_backend.py` - Hugging Face transformers. Slower, but it can keep layers that don't fit on the GPU in CPU memory (layer offloading), load a model in 4 bits on the fly (bitsandbytes), and run on a CPU for local testing
- `vllm_backend.py` - vLLM (recommended). Batches records continuously and constrains the output to the JSON schema, which makes it many times faster (see [section 2 of the efficiency guide](../../guides/efficient_inference.md#2-use-a-batching-inference-engine))

## Getting Help
For additional support, check out [RhinoDocs](https://docs.rhinofcp.com/) or reach out to [support@rhinofcp.com](mailto:support@rhinofcp.com).
