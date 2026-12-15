# Working examples

Copied from Rhino's public repository `RhinoHealth/user-resources` (`examples/rhino-sdk/`, commit 7b7885d,
December 2026). Notebooks were converted to plain Python; `%pip` notebook magics are commented out. Each file's
imports and enum names are checked against the stamped SDK version by `validate_skills.py`.

Pick the closest match by **use case**, then by **key methods**. Show the user the relevant part and adapt it.
Don't paste a whole notebook when a section answers the question.

| File | Use case | Key SDK calls / classes | Level | Read with |
|---|---|---|---|---|
| `eda.py` | Exploratory stats per site and pooled, with filters and group-by | `Count`, `Mean`, `StandardDeviation`, `get_dataset_metric`, `aggregate_dataset_metric` | Beginner | patterns.md §4–6 |
| `metrics_examples.py` | Hypothesis tests and epidemiology | `TwoByTwoTable`, `OddsRatio`, `ChiSquare`, `TTest`, `OneWayANOVA` | Beginner | metrics_reference.md |
| `aggregate_quantile.py` | Federated percentiles | `Percentile`, `aggregate_dataset_metric` | Beginner | patterns.md §4 |
| `cox_and_kaplan_meier.py` | Survival: Cox hazard ratios with CIs and plots, Kaplan–Meier curves | `Cox`, `KaplanMeier`, `surv_func_right_model` | Intermediate | metrics_reference.md (Cox, Kaplan Meier) |
| `federated_join.py` | Join records across sites on a shared ID (intersection and union), building the test data first | `joined_dataset_metric`, `join_field`, `join_mode`, `filter_dataset` | Advanced | patterns.md §7 |
| `train_test_split.py` | Run a Generalized Compute container with two outputs | `CodeObjectCreateInput`, `CodeTypes.GENERALIZED_COMPUTE`, `run_code_object`, naming templates | Intermediate | patterns.md §8–10 |
| `runtime_external_files.py` | Make S3 files (weights, reference data) available inside a run | `create_code_object`, `run_code_object`, runtime files | Intermediate | patterns.md §8 |
| `sql_data_ingestion.py` | Metrics on a SQL query and importing a query as a dataset | `run_sql_query`, `import_dataset_from_sql_query`, `ConnectionDetails` | Intermediate | patterns.md §12 |
| `upsert_objects.py` | Create vs return-existing vs new version | `return_existing`, `add_version_if_exists`, `VersionMode`, `NameFilterMode` | Intermediate | patterns.md §3 |
| `fhir_pipeline.py` | Harmonize → run a code object → export (end-to-end) | `run_data_harmonization` (legacy code-object route), `run_code_object`, `export_dataset` | Advanced | patterns.md §10–11 |

## Notes on the examples
- `eda.py` writes filters as dicts passed to `variable=` (a variable-level `FilterVariable`). That is valid; see
  patterns.md §5 for the difference from `data_filters`.
- `fhir_pipeline.py` uses the older `session.code_object.run_data_harmonization` route. New code should prefer
  `session.syntactic_mapping.run_data_harmonization` (patterns.md §11). The upstream file has an indentation error
  on the "Transforming Data to FlatFHIR" line, which is fixed in this copy.
- Some examples pass `project_uid=` / `code_type=` to CreateInputs and others pass the aliases `project=` / `type=`.
  Both are accepted.
- UIDs and ECR repositories in the examples are placeholders or belong to Rhino's demo projects; always replace them.

## No matching example?
Say so plainly ("No verified example covers this exactly; here is one composed from the documented patterns"),
then build it from patterns.md using the script template in SKILL.md, with placeholders clearly marked.
