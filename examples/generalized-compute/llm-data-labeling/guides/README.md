# Guides

## Description
Background reading for running LLMs on FCP. Each guide stands alone, and all use measurements from this example.

## Resources
- [`choosing_model_placement.md`](choosing_model_placement.md) - Whether to put model weights in the container image, in runtime external files, or in a dataset on the client, and how each choice affects run time, disk use, privacy and licensing
- [`efficient_inference.md`](efficient_inference.md) - Making LLM inference fast and memory-efficient on a single GPU: batching engines, output formats, quantization, context length, startup time, offloading and model size, with measured results
- [`federated_evaluation.md`](federated_evaluation.md) - Measuring accuracy across several clients with the SDK's federated metrics: why you sum counts instead of averaging rates, what the container emits, and what stays private

## Getting Help
For additional support, check out [RhinoDocs](https://docs.rhinofcp.com/) or reach out to [support@rhinofcp.com](mailto:support@rhinofcp.com).
