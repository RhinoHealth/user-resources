# Rhino FCP Examples - Generalized Compute
This folder contains examples for using Rhino FCP's Generalized Compute capability

## Table of Contents
- [dcm2png](./dcm2png/README.md) - Process input CSV and DICOM files and transform the DICOM to png format, storing CSV, DICOM, and other files as outputs. This is runs multi-step code (executing multiple python files sequentially) 
- [extract-dicom-tags](./extract-dicom-tags/README.md) - Process input CSV and DICOM files and extract DICOM tags from the input, storing these in the output CSV file. Read the list of tags from a dynamic run-time parameter
- [gpu-with-conda](./gpu-with-conda/README.md) - Perform operations with cudf using GPUs in remotely executed code, building the container image using conda
- [gpu-with-pip](./gpu-with-pip/README.md) - Perform operations with cupy using GPUs in remotely executed code
- [llm-data-labeling](./llm-data-labeling/README.md) - Label free-text records (here, clinical notes) with a large language model on a GPU, with the weights baked into the image, supplied as runtime external files, or stored as a dataset on the client. Includes accuracy measurement on the client and guides to efficient inference
- [merge-datasets](merge-datasets/README.md) - Process two input CSVs and merge them into one output CSV
- [merge-multiple-datasets](merge-multiple-datasets/README.md) - Process an arbitrary number of input CSVs and merge them into one output CSV
- [run-encrypted-code](./run-encrypted-code/README.md) - Locally encrypt the code that you would like to have run and build a container image using just the encrypted code (and not the source code). Have the container execute the encrypted code, using the decryption key as an input parameter provided during run time
- [split-to-multiple-parts](./split-to-multiple-parts/README.md) - Process an input CSV and split it into an arbitrary number of output CSVs, based on a run-time parameter
- [train-test-split](./train-test-split/README.md) - Process an input CSV and split it into two output CSVs

## Getting Help
For additional support, check out [RhinoDocs](https://docs.rhinofcp.com/) or reach out to [support@rhinofcp.com](mailto:support@rhinofcp.com).

