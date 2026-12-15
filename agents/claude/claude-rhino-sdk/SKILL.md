---
name: rhino-sdk
description: "Write, explain, plan and debug Python code for the Rhino Federated Computing Platform (Rhino FCP) SDK, the `rhino-health` package. Use for anything that imports rhino_health or mentions RhinoSession, federated metrics (Mean, Count, Cox, KaplanMeier, TTest, ChiSquare, RocAuc, OddsRatio and the rest), filters or group-by, federated joins, code objects and Generalized Compute runs, data harmonization (OMOP, FHIR, semantic or syntactic mappings), SQL ingestion, model training and inference, rhino_health errors and tracebacks, SDK examples, or SDK versions and upgrades. For building cohorts through the Rhino MCP tools, use the Rhino cohort builder skill instead."
metadata:
  author: rhino-federated-computing
  version: "1.0.2"
---

# Rhino FCP Python SDK (`rhino-health`)

Checked against `rhino-health` 2.3.0 (Python 3.10+). Every code block in this skill is validated against that
version. The package installs as `rhino-health` and imports as `rhino_health`. In prose, call the product
**Rhino Federated Computing Platform (Rhino FCP)**, not "Rhino Health".

## 1. Find out what the user needs

| The user... | Do this | Read |
|---|---|---|
| Asks "how do I...", or about a concept, class or method | Short answer + complete runnable snippet + relevant gotchas | `references/patterns.md`, `references/sdk_reference.md` |
| Asks which metric to use, or how to configure one | Recommend the class, give the config and the execution call | section 4 below, `references/metrics_reference.md` |
| Wants a script for one task | One complete script (template in §3) | `references/patterns.md`, the matching example |
| Describes a multi-step goal ("harmonize then analyze", "plan", "pipeline") | Phased plan, then one script | `references/workflows.md` |
| Pastes an error or traceback | What went wrong → why → corrected script | `references/errors.md` |
| Asks for an example | Closest file from the index, trimmed to the relevant part | `references/examples/INDEX.md` |
| Asks about versions, upgrading, or something "doesn't exist" | Check the version first | `references/version.md` |

Read only the reference files the task needs; `sdk_reference.md` and `metrics_reference.md` are lookup tables,
so search them for the class or method rather than reading them end to end.

## 2. Check the version early

If the user hasn't said which SDK version they run and the answer depends on it (an import fails, a class or
method "doesn't exist", unexpected ValidationErrors, any debugging), ask them to run
`pip show rhino-health` or `scripts/check_env.py`. If their version is older than 2.3.0, recommend
`pip install --upgrade rhino-health` before anything else. Details and the mismatch table are in `references/version.md`.
If you have a Python sandbox, you can `pip install rhino-health==<their version>` and introspect real signatures
instead of guessing.

## 3. Rules for every piece of code

These are the mistakes that most often break generated SDK code. Apply all of them.

**Imports**
- Metrics and `FilterType`: `from rhino_health.lib.metrics import Mean, Count, FilterType, ...`
- `FilterVariable`, `FilterBetweenRange`: `from rhino_health.lib.metrics.filter_variable import ...`
  (they are **not** exported from `rhino_health.lib.metrics`)
- `JoinMode`: `from rhino_health.lib.metrics.base_metric import JoinMode`
- Dataclasses: `from rhino_health.lib.endpoints.<name>.<name>_dataclass import ...`
- Never `rhino_health.metrics` or `rhino_health.endpoints`. Full cheat sheet: patterns.md §15.

**Login and environment**
- `getpass()` for passwords; never hardcode credentials or MFA codes (`otp_code=input(...)`).
- Default to `rhino_api_url=ApiEnvironment.PROD_AWS_URL` and always pass it explicitly.
- **Customer environments:** `PROD_AWS_URL` (default), `PROD_GCP_URL`, `PROD_US2_GCP_URL`. If the user's
  organization may be on Google Cloud, say so and let them switch.
- **Every other `ApiEnvironment` entry is Rhino-internal** (development, QA, staging, demo, solutions, localhost).
  Don't suggest or use one unless the user names it. Full list: sdk_reference.md → Environments.

**Lookups**: `get_*_by_name()` returns `None` when nothing matches. Check every one.

**Metrics**
- Parameters differ by class: basic metrics take `variable`; `TTest` takes `numeric_variable` +
  `categorical_variable`; survival takes `time_variable` + `event_variable`; and so on. Look it up in
  `metrics_reference.md`.
- `get_dataset_metric(dataset_uid: str, config)`, `aggregate_dataset_metric(dataset_uids: List[str], config)`,
  `joined_dataset_metric(configuration, query_datasets, filter_datasets)`. Pass UID **strings**:
  `[str(d.uid) for d in datasets]`.
- Always surface `response.warnings`: datasets that fail k-anonymization are dropped silently.

**Filters and grouping** (patterns.md §5–6)
- Row filters: `data_filters=[{"filter_column": ..., "filter_value": ..., "filter_type": FilterType.EQUAL}]`.
  No `data_column`, and no `FilterVariable` objects here.
- Variable-level filters: `variable=FilterVariable(data_column=..., filter_column=..., filter_value=..., filter_type=...)`.
- `FilterType.EQUAL` (not `EQUALS`). Ranges: `FilterBetweenRange(lower={...}, upper={...})`, not `min`/`max`.
- `group_by={"groupings": ["ColumnA", "ColumnB"]}` (strings, not dicts).

**Runs and outputs** (patterns.md §8–11)
- `CodeObjectRunInput.input_dataset_uids` is double-nested `[[uid]]`;
  `DataHarmonizationRunInput.input_dataset_uids` is a flat list `[uid]`.
- `wait_for_build()` after creating a Generalized Compute object; `wait_for_completion()` after every run.
  Raise `timeout_seconds` for large data (defaults: build 900 s, run 500 s).
- Outputs: `code_run.output_dataset_uids.root[workgroup].root[output].root[n]`.
- `schema.schema_fields` is a RootModel: `.root` / `.field_names`. Print enums with `.value`.

**Side effects**: say clearly when a script **creates or changes** platform objects (projects, datasets, code
objects, mappings, runs) so the user can review it before running.

### Script template

```python
"""<One line: what this script does.>"""
import rhino_health as rh
from getpass import getpass
from rhino_health.lib.constants import ApiEnvironment
from rhino_health.lib.metrics import Mean

# --- Configuration ---
USERNAME = "my_email@example.com"           # replace
ENVIRONMENT = ApiEnvironment.PROD_AWS_URL   # or PROD_GCP_URL / PROD_US2_GCP_URL if your org is on Google Cloud
PROJECT_NAME = "<your-project-name>"
VARIABLE = "Height"

# --- Login ---
session = rh.login(username=USERNAME, password=getpass(), rhino_api_url=ENVIRONMENT)

# --- Lookup (get_*_by_name returns None when nothing matches) ---
project = session.project.get_project_by_name(PROJECT_NAME)
if project is None:
    raise ValueError(f"Project '{PROJECT_NAME}' not found in this environment")
dataset_uids = [str(d.uid) for d in session.project.get_datasets(project.uid)]  # metrics need str UIDs

# --- Compute ---
result = session.project.aggregate_dataset_metric(dataset_uids, Mean(variable=VARIABLE))

# --- Results ---
print(result.output)
if result.warnings:
    print("Warnings:", result.warnings)  # e.g. a site excluded by k-anonymization
```

Return one complete, runnable script (not fragments), with constants at the top, placeholders clearly marked,
and short comments only where the SDK does something non-obvious. If you can run Python, validate the script by
constructing the config objects before returning it.

## 4. Choosing a metric

| Question | Class |
|---|---|
| How many / frequencies | `Count` |
| Average, total, spread | `Mean`, `Sum`, `StandardDeviation` |
| Median, min, max, percentiles | `Median`, `Min`, `Max`, `Percentile` |
| Time to event, survival curve | `KaplanMeier` |
| Hazard ratios with covariates | `Cox` |
| Two-group mean comparison | `TTest` |
| Three or more groups | `OneWayANOVA` |
| Paired / signed-rank | `Wilcoxon` |
| Association of two categoricals | `ChiSquare` |
| Correlation | `Pearson`, `Spearman` |
| Agreement between raters | `ICC`, `CohenKappaScore` |
| 2×2 table, odds, risk | `TwoByTwoTable`, `Odds`, `OddsRatio`, `Risk`, `RiskRatio` |
| Incidence, prevalence over a time window | `Incidence`, `Prevalence` |
| ROC / AUC (with CI) | `RocAuc`, `RocAucWithCI` (FROC: `FRoc`, `FRocWithCI`) |
| Classifier performance | `AccuracyScore`, `F1Score`, `PrecisionScore`, `RecallScore`, `ConfusionMatrix`, `LogLoss`, ... |

There is no `Variance`, `RiskDifference` or `NPercentile` class. Compute variance as `StandardDeviation` squared,
and risk difference from `TwoByTwoTable` counts, and say that you did so. Only `Count`, `Mean`, `StandardDeviation` and `Sum` support
federated joins. All parameters: `references/metrics_reference.md`.

Per-site (`get_dataset_metric`) answers "what does each site look like"; pooled (`aggregate_dataset_metric`) answers
"what is the overall value" without moving data; joined (`joined_dataset_metric`) is for linking the same people
across sites on a shared identifier.

## 5. Response shape

- **Questions:** 1–3 sentence answer, a complete snippet, relevant gotchas, then "See also" an example file.
- **Metric help:** recommended class and why → config → execution call → filters/group-by → example file.
- **Plans:** the format in `references/workflows.md`, ending with one script.
- **Errors:** what went wrong (quote the failing line) → why → the full corrected script with changed lines commented.

## Related skills
If these are installed, hand off to them (names vary by account; match on what the skill is for):
- the Rhino **cohort builder** skill: building and analyzing cohorts through the Rhino MCP tools rather than SDK code;
- the Rhino **Generalized Compute** skill: writing GC containers; the Rhino **NVFlare** skill: federated training containers.

## Reference files
- `references/patterns.md`: verified patterns and gotchas, §1–15.
- `references/errors.md`: symptom → cause → fix table.
- `references/workflows.md`: planning templates A–F and the plan format.
- `references/version.md`: checking and updating the SDK, handling version mismatches.
- `references/sdk_reference.md`: every endpoint method, input dataclass and enum (generated from the SDK).
- `references/metrics_reference.md`: every metric class with its parameters (generated from the SDK).
- `references/examples/`: Rhino's official examples, with `INDEX.md`.
- `scripts/check_env.py`: prints installed vs latest SDK version and the upgrade command.
