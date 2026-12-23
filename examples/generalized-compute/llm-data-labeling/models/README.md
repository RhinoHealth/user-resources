# Models

## Description
Model weights go here, one folder per model. **This repository contains no weights**: download them with [`scripts/download_model.sh`](../scripts/download_model.sh), which puts each model in `models/<name>/`. See [Models and their licenses](../README.md#models-and-their-licenses) for what each model is and the terms it comes with.

The `ARG MODEL` line at the top of the [`Dockerfile`](../Dockerfile) chooses which folder is copied into the container image.

## Resources
- `none/` - An empty folder. Set `ARG MODEL=none` to build an image without weights, for when the weights are supplied as runtime external files or as a dataset on the client (see [choosing where the weights live](../guides/choosing_model_placement.md))

After downloading, you'll also see folders such as `Qwen3-0.6B/` or `Qwen3-4B-Instruct-2507/`. They're ignored by git (see [`.gitignore`](../.gitignore)).

## Getting Help
For additional support, check out [RhinoDocs](https://docs.rhinofcp.com/) or reach out to [support@rhinofcp.com](mailto:support@rhinofcp.com).
