#!/usr/bin/env python
# coding: utf-8

# # Example: Federated Percentiles with Differential Privacy
# 
# ### Load all necessary libraries

from getpass import getpass

import rhino_health
from rhino_health.lib.metrics import Percentile

# ### Log in to the Rhino FCP

my_username = "my_email@example.com" # Replace this with the email you use to log into Rhino FCP

print("Logging In")
session = rhino_health.login(username=my_username, password=getpass())
print("Logged In")

# ### Load the Project you would like to calculate federated percentiles for by placing the Project's name below
# Replace `PROJECT_NAME` with the name of your project

project = session.project.get_project_by_name("PROJECT_NAME")

# ### Load the Datasets you would like to calculate federated percentiles for by placing the Dataset names below
# Replace `DATASET_1` & `DATASET_2` with the name of your datasets

datasets = [
    project.get_dataset_by_name("DATASET_1"),
    project.get_dataset_by_name("DATASET_2"),
]

# ### Calculate the aggregate 90th percentile for weight for the two Datasets.

metric_configuration = Percentile(variable="Weight", percentile=90)

aggregate_weight_90th_percentile_metric_response = session.project.aggregate_dataset_metric(
    dataset_uids=[str(dataset.uid) for dataset in datasets],
    metric_configuration=metric_configuration,
)

aggregate_weight_90th_percentile = aggregate_weight_90th_percentile_metric_response.output["Weight"]
print(f"Aggregate Weight 90th Percentile: {aggregate_weight_90th_percentile}")

# ### Calculate the aggregate 10th percentile for weight for the two Datasets.

metric_configuration = Percentile(variable="Weight", percentile=10)

aggregate_weight_10th_percentile_metric_response = session.project.aggregate_dataset_metric(
    dataset_uids=[str(dataset.uid) for dataset in datasets],
    metric_configuration=metric_configuration,
)

aggregate_weight_10th_percentile = aggregate_weight_10th_percentile_metric_response.output["Weight"]
print(f"Aggregate Weight 10th Percentile: {aggregate_weight_10th_percentile}")
