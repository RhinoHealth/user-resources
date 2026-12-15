# Rhino MCP capabilities

What the Rhino MCP can do, how to choose a tool, and how to keep results correct.

## Contents

1. Building blocks
2. Tool catalog
3. Routing: single table vs multiple tables
4. Additional discovery tools
5. `rhino_metric_run` parameters and filters
6. Code objects: contract
7. Person counts vs record counts
8. Vocabulary tools
9. Runs, monitoring, and errors
10. Design notes
11. Metric limitations and reporting formulas

## 1. Building blocks

- **Project**: shared workspace across collaborating workgroups.
- **Workgroup**: a site (or team). Each site holds its own data; raw data never leaves it.
- **Dataset**: a registered table at a site. In OMOP deployments, usually one OMOP table per dataset (e.g. `Site 1 - condition_occurrence`).
- **Data schema**: column names, types, and descriptions for a dataset. Descriptions are the semantic layer: they can document concept IDs, valid values, and join keys.
- **Federated metric**: a statistic computed at each site; only aggregates return.
- **Code object**: Python or a container that runs inside one site, reads datasets, and writes derived datasets. Use it for a custom runtime or reusable logic.
- **Vocabulary**: a flat Rhino term list (identifier + display name), used mainly for harmonization and term search.

## 2. Tool catalog

| Area | Tools |
|---|---|
| Session | `rhino_check_connection`, `rhino_whoami` |
| Projects | `rhino_project_list`, `rhino_project_get`, `rhino_project_summary`, `rhino_project_create`, `rhino_project_delete` |
| Collaborators and sites | `rhino_collaborator_list`, `rhino_collaborator_add`, `rhino_collaborator_remove`, `rhino_workgroup_get_status` |
| Datasets | `rhino_dataset_catalog`, `rhino_dataset_list`, `rhino_dataset_get_schema`, `rhino_dataset_profile`, `rhino_dataset_compare`, `rhino_dataset_create`, `rhino_dataset_sync`, `rhino_dataset_delete`, `rhino_dataset_create_federated`, `rhino_dataset_delete_federated` |
| Data schemas | `rhino_data_schema_list`, `rhino_data_schema_get`, `rhino_data_schema_create`, `rhino_data_schema_delete` |
| Analytics | `rhino_metric_run`, `rhino_join_query`, `rhino_metric_run_joined` |
| Code objects | `rhino_code_object_list`, `rhino_code_object_create`, `rhino_code_object_delete`, `rhino_code_run`, `rhino_code_run_delete` |
| Runs | `rhino_run_get_status`, `rhino_run_get_logs`, `rhino_run_list_recent`, `rhino_run_halt` |
| Vocabularies | `rhino_vocabulary_list`, `rhino_vocabulary_get`, `rhino_vocabulary_search`, `rhino_vocabulary_create` |
| Harmonization | `rhino_harmonization_analyze`, `rhino_harmonization_setup_mapping`, `rhino_harmonization_auto_generate`, semantic mapping tools (`create`, `get`, `get_data`, `approve`, `list`, `delete`), syntactic mapping tools (`create`, `get`, `list`, `update`, `run`, `delete`) |
| Federated learning | `rhino_training_start` |
| Help | `rhino_docs_search`, `rhino_error_explain`, `rhino_sdk_generate_code` |

Harmonization and federated learning are outside the normal cohort workflow; use them only if the user's data is not yet in OMOP or they ask for model training.

## 3. Routing: single table vs multiple tables

Resolve the analysis definition, then check the data model and grain before computing.

1. List the criteria in the question (population, entry, exclusions, exposure, outcome, covariates).
2. Map each criterion to its OMOP table (see `omop-tables.md`).
3. **Existing dataset at the required grain** → `rhino_metric_run` with filters and group-by.
4. **Same-site joins or change of grain** → `rhino_join_query` takes Python DataFrame operations on `df1`, `df2`, and so on in dataset order. Assign the result to `df_output`, then poll the run and measure the output at its stated grain. Use a code object for a custom runtime or as a fallback.
5. **Linked cross-site aggregates** → `rhino_metric_run_joined` supports count, mean, standard deviation, and sum on a shared identifier. Check identifier semantics before using intersection or a deduplicating union.

Examples:
- "How many diagnosis records of concept X?" → one table (`condition_occurrence`) → metric.
- "How many patients with condition X who received drug Y?" → same-site join, then count at person grain.
- "Patients with condition X, 365 days of prior enrollment, aged 18+" → join `condition_occurrence`, `observation_period`, and `person`.
- "Expand concept X to all descendants and count patients" → join `condition_occurrence` and `concept_ancestor`, then deduplicate by person.

A cross-table filter passed to `rhino_metric_run` may run without error while silently not filtering. Do not try it.

## 4. Additional discovery tools

See [the skill](../SKILL.md) for routing. Use `rhino_dataset_list` for import status and counts, `rhino_collaborator_list` for participating workgroups, and `rhino_workgroup_get_status` for site availability. To see which concepts or visit types actually occur, use `rhino_metric_run` with `value_counts`. Use `rhino_dataset_profile` for a Table 1 summary.

## 5. `rhino_metric_run` parameters and filters

For general capability questions, report the metric types and arguments named by the installed tool schema or description. Treat the examples below as offline guidance for configuring analyses. For a specific argument absent from the installed definitions, see the optional documentation lookup in [the skill](../SKILL.md).

| Metric | Required | Notes |
|---|---|---|
| `count` | `column` | Counts non-null rows; use an ID column |
| `mean`, `sum`, `min`, `max`, `std` | `column` | Numeric |
| `median`, `percentile` | `column` (+ `percentile` 0–100) | |
| `value_counts` | `column` | `String` / `Integer` columns |
| `two_by_two_table`, `odds_ratio`, `risk`, `risk_ratio` | `detected_column_name`, `exposed_column_name` | `two_by_two_table` is outcome first: keys `(detected, exposed)`, `table[detected][exposed]` |
| `prevalence`, `incidence` | `detected_column_name`, `time_column_name`, `start_time`, `end_time` | |
| `chi_square` | `variable_1`, `variable_2` | Categorical |
| `pearson`, `spearman`, `icc` | `variable_1`, `variable_2` | Numeric |
| `t_test`, `anova` | `numeric_variable`, `categorical_variable` | |
| `wilcoxon` | `variable`, `abs_values_variable` | |
| `kaplan_meier` | `time_variable`, `event_variable` | |
| `cox` | `time_variable`, `event_variable`, `covariates` (list) | `beta_vector`, `std_error` in covariate order; HR = e^β |
| `accuracy`, `balanced_accuracy`, `confusion_matrix`, `precision`, `recall`, `f1_score` | `y_true`, `y_pred` | |
| `roc_auc`, `roc_auc_ci` | `y_true_variable`, `y_pred_variable` | |

All metrics accept `data_filters`; most accept `group_by`.

**Filters** (combined with AND): `=`, `>`, `<`, `>=`, `<=` (numbers or ISO date strings), `in` / `not in` (lists). For a range, use `>=` and `<=` (see section 11).

**Group by:** `{"groupings": ["col"]}` or two columns; two-column results are keyed like `('F', 1)`. Use `Integer` or `String` columns.

## 6. Code objects: contract

From the tool specification:
- Input slot N is read from `/input/N/dataset.csv`; output N is written to `/output/N/dataset.csv` with `index=False`.
- `input_schema_uids` defines the number of slots; use `null` per slot for no schema constraint, e.g. `[null, null, null]`.
- Pass dataset UIDs to `rhino_code_run` in slot order.
- Optional `run_params` in `rhino_code_run` are readable at `/input/run_params.json`, so definitions (concept IDs, windows) can be parameters instead of hard-coded.
- Default runtime: Python 3.9, `pandas~=1.4.2`, `numpy==1.22.*`. Avoid newer pandas features, or set `requirements` / `python_version`.
- No Rhino SDK calls inside a code object.
- **All inputs must belong to one site.** For multiple sites, run once per site, then pool outputs with metrics.
- `rhino_code_object_create` returns a preview when `confirmed=false`. Follow the tool's confirmation rules and the user's existing authorization.
- Name outputs with `output_dataset_naming_templates`, e.g. `["{{input_dataset_names.0}} - copd candidates"]`.
- Re-use existing code objects (`rhino_code_object_list`) when the logic is unchanged and only parameters differ.

See `code-object-patterns.md` for the inputs to collect and the code patterns.

## 7. Person counts vs record counts

`count` counts non-null rows. On event tables that means records.
- "How many asthma diagnosis records?" → `count` on `condition_occurrence` with an `in` filter.
- "How many patients with asthma?" → use or build a person-level dataset, then `count`.

Label every number as patients or records.

## 8. Vocabulary tools

- `rhino_vocabulary_search` finds terms in a Rhino vocabulary by name or identifier (`closest`, `contains_display_name`, `contains_identifier`).
- Rhino vocabularies are flat. They cannot expand descendants or map source codes to standard concepts.
- Hierarchy and mapping need the OMOP vocabulary tables registered as datasets and a code object:
  - `concept_ancestor` for descendants,
  - `concept_relationship` (`relationship_id = 'Maps to'`) for source → standard,
  - `concept` for names, domains, vocabularies, standard flag.
- If no vocabulary tables are registered, descendant expansion is not possible in-platform: ask the user for a fully expanded list, or use source codes they provide.

## 9. Runs, monitoring, and errors

- After `rhino_code_run`: `rhino_run_get_status` until terminal; on failure `rhino_run_get_logs` (`log_level="error"`).
- `rhino_run_list_recent` for recent runs; `rhino_run_halt` to stop one.
- On `RATE_LIMIT_EXCEEDED`, wait for `retry_after_seconds` and pace calls.

| Error | Check |
|---|---|
| `COLUMN_NOT_FOUND` | Exact, case-sensitive name via `rhino_dataset_get_schema` |
| `MISSING_COLUMN` | Required metric parameter missing (section 5) |
| `INVALID_METRIC` | Metric name; the error lists valid types |
| `INTERNAL_ERROR` | Constant or all-null columns in the filtered data |
| Code run `FAILED` | Logs; fix code without changing definitions |
| "Needs you to sign in again" | Session expired; ask the user to re-authorize the Rhino connector |

## 10. Design notes

| Situation | Why | What to do |
|---|---|---|
| `cox` fails on a cohort | A covariate is constant (e.g. everyone exposed) | Profile, drop constant covariates, retry |
| Empty `{}` from `group_by` / `value_counts` | `Float` column, or groups below the privacy threshold | Use `Integer` / `String`; coarser groups |
| Metrics on a code-object output are empty | Output was a one-row summary | Write one row per person or event |
| Count unchanged after a cross-table filter | Metrics cannot filter by another table | Code object |

## 11. Metric limitations and reporting formulas

| Metric | Limitation | What to do |
|---|---|---|
| `between` filter | Not supported | Use two filters, `>=` and `<=` |
| `kaplan_meier` | Returns the survival curve only, with no median or log-rank test; fails when every patient in the data has an event | Read the median from the curve and compute log-rank as below; analyze a group that includes censoring |
| `wilcoxon` | Returns a single statistic without a p-value | If a p-value or a specific statistic is requested, use the [statistical methods](statistical-methods.md) recipe and state the convention |
| `icc` | Returns one ICC without naming its form | If a specific form is requested (e.g. ICC(2,1)), use the [statistical methods](statistical-methods.md) recipe and name the form |

- **KM median**: the first time at which survival ≤ 0.5; "not reached" if survival never falls to 0.5.
- **Log-rank**: use a validated implementation with exact event-time risk sets. See [statistical methods](statistical-methods.md).
- **Cox**: HR = e^β, 95% CI = e^(β ± 1.96·SE), p = 2·(1 − Φ(|β/SE|)), from `beta_vector` and `std_error`.
