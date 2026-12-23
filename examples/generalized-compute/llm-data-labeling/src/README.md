# Source code

## Description
The labeling code that runs inside the container, called by [`run.py`](../run.py). You only need to read this to change how labeling works. **To label your own data, edit [`task.yaml`](../task.yaml) instead**: nothing here is specific to the sample task.

## Resources
- `backends/` - The inference engines that run the model (see its [README](backends/README.md))
- `__init__.py` - Marks this folder as a Python package
- `evaluation.py` - Scores labels against known answers: per-field accuracy, precision and recall for lists, and how often each kind of trap was wrongly extracted. Used by `evaluate.py` and by `run.py` when it measures accuracy on the client
- `gpu_monitor.py` - Records peak GPU memory during a run, for the metrics summary
- `labeler.py` - Turns `task.yaml` into the prompt, the JSON schema the model's answer must follow, and a validator for that answer
- `model_source.py` - Finds the model weights (`/model`, `/external_data` or `/input`) and the input and output files inside the container
- `pipeline.py` - Reads the input CSV in chunks, labels each chunk and writes the results as it goes, so a long job's work isn't lost if it stops

## Getting Help
For additional support, check out [RhinoDocs](https://docs.rhinofcp.com/) or reach out to [support@rhinofcp.com](mailto:support@rhinofcp.com).
