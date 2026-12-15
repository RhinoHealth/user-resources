# Rhino SDK patterns and gotchas

Hand-written companion to the auto-generated `sdk_reference.md` and `metrics_reference.md`.
Every Python block in this file is executed by `validate_skills.py` against the SDK version stamped in `SKILL.md`.

## Contents
1. Authentication and environments
2. Finding resources
3. Creating, upserting and versioning
4. Running metrics (per-site, aggregated, joined)
5. Filtering
6. Group by
7. Federated joins
8. Code objects: create, build, run
9. Waiting for async work
10. Reading run outputs (triply nested UIDs)
11. Data harmonization
12. SQL ingestion
13. Schemas, RootModels and enums
14. Raw API escape hatch
15. Import cheat sheet

---

## 1. Authentication and environments

`rh.login()` connects to **production** unless you pass `rhino_api_url`. A 401 with correct credentials almost always
means the wrong environment.

```python
import rhino_health as rh
from getpass import getpass
from rhino_health.lib.constants import ApiEnvironment

session = rh.login(
    username="my_email@example.com",
    password=getpass(),
    rhino_api_url=ApiEnvironment.PROD_AWS_URL,  # or PROD_GCP_URL / PROD_US2_GCP_URL
)
```

- **Environments:** customers use `PROD_AWS_URL` (the default), `PROD_GCP_URL` or `PROD_US2_GCP_URL`.
  Every other `ApiEnvironment` entry (dev, QA, staging, demo, solutions, localhost) is for Rhino staff only.

- **MFA:** add `otp_code=input("MFA code: ")`. Ask for the code at run time; never hardcode it.
- **SSO:** `rh.login(authentication_details={"sso_access_token": ..., "sso_provider": ..., "sso_client": ...})`.
- **Corporate SSL interception:** set `REQUESTS_CA_BUNDLE` first; `accept_nonstandard_ssl_certs=True` is the last resort.
- All environment constants are listed in `sdk_reference.md` → Environments. Never hardcode a URL string.
- Never hardcode passwords or tokens. Use `getpass()` or an environment variable.
- On login the SDK prints a notice when a newer version is on PyPI; see `version.md`.

## 2. Finding resources

`get_*_by_name()` returns **`None`** when nothing matches; it does not raise. Check every lookup.

```python
PROJECT_NAME = "My Project"
DATASET_NAME = "Site A Cohort"

project = session.project.get_project_by_name(PROJECT_NAME)
if project is None:
    raise ValueError(f"Project '{PROJECT_NAME}' not found. Check the name and the environment you logged in to.")

dataset = project.get_dataset_by_name(DATASET_NAME)  # latest version by default
if dataset is None:
    raise ValueError(f"Dataset '{DATASET_NAME}' not found in '{PROJECT_NAME}'")

all_datasets = session.project.get_datasets(project.uid)  # every dataset in the project
```

- Partial-name search: `session.project.search_for_datasets_by_name("cohort", project_uid=project.uid,
  name_filter_mode=NameFilterMode.CONTAINS)` returns a list (import `NameFilterMode` from
  `rhino_health.lib.endpoints.endpoint`).
- Specific version: `version=3`, or every version with `version=VersionMode.ALL` (same import).

## 3. Creating, upserting and versioning

Every `create_*` / `add_*` method takes the matching `*CreateInput` and two flags:

| Flag | Default | Effect |
|---|---|---|
| `return_existing` | `True` | If an object with that name exists, return it instead of failing |
| `add_version_if_exists` | `False` | If it exists, create a new version instead |

```python
from rhino_health.lib.endpoints.dataset.dataset_dataclass import DatasetCreateInput

dataset_input = DatasetCreateInput(
    name="Site A Cohort",
    description="Cohort extract for Site A",
    project=project.uid,          # alias of project_uid; both spellings are accepted
    workgroup=workgroup_uid,      # alias of workgroup_uid
    data_schema=schema.uid,       # alias of data_schema_uid
    csv_filesystem_location="/rhino_data/site_a/cohort.csv",
    method="filesystem",
    is_data_deidentified=True,
)
dataset = session.dataset.add_dataset(dataset_input, return_existing=False, add_version_if_exists=True)
```

Field names, aliases and required fields for every input class are in `sdk_reference.md` → Input dataclasses.

## 4. Running metrics

| Scope | Call | UIDs |
|---|---|---|
| One dataset (one site) | `session.dataset.get_dataset_metric(dataset_uid, config)` | one `str` |
| Several datasets, pooled | `session.project.aggregate_dataset_metric(dataset_uids, config)` | `List[str]` |
| Join across datasets | `session.project.joined_dataset_metric(config, query_datasets, filter_datasets)` | `List[str]` |

`aggregate_dataset_metric` needs **strings**, not Dataset objects.

```python
from rhino_health.lib.metrics import Mean

config = Mean(variable="Height")

per_site = session.dataset.get_dataset_metric(str(dataset.uid), config)

dataset_uids = [str(d.uid) for d in session.project.get_datasets(project.uid)]
pooled = session.project.aggregate_dataset_metric(dataset_uids, config)

print(pooled.output)    # the result; a {group: result} dict when group_by is set
print(pooled.warnings)  # e.g. a dataset left out because it failed k-anonymization
```

- Always print or check `.warnings`. A dataset that fails the platform's k-anonymity check is **dropped from the
  result, not reported as an error**, so a pooled number can silently cover fewer sites than expected.
- Metric parameters differ by class (`variable`, `variable_1`/`variable_2`, `time_variable`/`event_variable`,
  `y_true_variable`, `detected_column_name` ...). Look the class up in `metrics_reference.md`; never guess.
- Long-running metrics: raise `timeout_seconds` on the metric config (default 600).

## 5. Filtering

There are **two different filters**. Mixing them up is the most common error.

| Where | Type | Fields | Use for |
|---|---|---|---|
| `data_filters=[...]` | `DataFilter` (pass dicts) | `filter_column`, `filter_value`, `filter_type`, optional `filter_dataset` | Restrict the rows of the whole dataset before the metric runs |
| `variable=FilterVariable(...)` (or any `*_variable`) | `FilterVariable` | `data_column`, `filter_column`, `filter_value`, `filter_type` | Compute the metric on `data_column` only for rows where `filter_column` matches |

`data_filters` does **not** accept `FilterVariable` objects, and `DataFilter` has no `data_column`.

```python
from rhino_health.lib.metrics import Mean, FilterType
from rhino_health.lib.metrics.filter_variable import FilterVariable, FilterBetweenRange

# Row filter on the whole dataset: women only
config = Mean(
    variable="Height",
    data_filters=[{"filter_column": "Gender", "filter_value": "Female", "filter_type": FilterType.EQUAL}],
)

# Variable-level filter: mean Height where Weight >= 70
config = Mean(
    variable=FilterVariable(
        data_column="Height",
        filter_column="Weight",
        filter_value=70,
        filter_type=FilterType.GREATER_THAN_EQUAL,
    )
)

# Range: 18 <= Age <= 65. FilterBetweenRange takes lower/upper pairs, not min/max.
config = Mean(
    variable="Height",
    data_filters=[{
        "filter_column": "Age",
        "filter_type": FilterType.BETWEEN,
        "filter_value": FilterBetweenRange(
            lower={"filter_value": 18, "filter_type": FilterType.GREATER_THAN_EQUAL},
            upper={"filter_value": 65, "filter_type": FilterType.LESS_THAN_EQUAL},
        ),
    }],
)

# Membership: filter_value is a list
config = Mean(
    variable="Height",
    data_filters=[{"filter_column": "Site", "filter_value": ["A", "B"], "filter_type": FilterType.IN}],
)
```

- `FilterType` members: `EQUAL`, `IN`, `NOT_IN`, `GREATER_THAN`, `LESS_THAN`, `GREATER_THAN_EQUAL`,
  `LESS_THAN_EQUAL`, `BETWEEN`. There is no `EQUALS`, `NOT_EQUAL` or `CONTAINS`.
- `filter_type` defaults to `EQUAL`.
- Multiple `data_filters` are applied in order (logical AND).
- Filters cannot compare two columns with each other; derive a column first (code object) if you need that.

## 6. Group by

`groupings` is a list of **column-name strings**.

```python
from rhino_health.lib.metrics import Count

config = Count(variable="PatientID", group_by={"groupings": ["Gender", "AgeBand"]})
# Rows with a missing grouping value are dropped by default; keep them with "dropna": False
config = Count(variable="PatientID", group_by={"groupings": ["Gender"], "dropna": False})
```

`{"groupings": [{"data_column": "Gender"}]}` is **wrong** and raises a ValidationError.

## 7. Federated joins

Joins link records for the same entity held at different sites (for example, a lab result at one site and
demographics at another) without moving data. Only metrics marked **J** in `metrics_reference.md`
(`Count`, `Mean`, `StandardDeviation`, `Sum`) support joins.

```python
from rhino_health.lib.metrics import Mean
from rhino_health.lib.metrics.base_metric import JoinMode
from rhino_health.lib.metrics.filter_variable import FilterVariable

# Mean of Height (held in the query dataset) for patients whose Age > 35 (held in the filter dataset), joined on UID
config = Mean(
    variable="Height",
    join_field=FilterVariable(data_column="UID", filter_column="Age", filter_value=35, filter_type=">"),
)
result = session.project.joined_dataset_metric(
    configuration=config,
    query_datasets=[str(site2_dataset.uid)],
    filter_datasets=[str(site1_dataset.uid)],
)

# Deduplicating UNION across sites (each person counted once)
config = Mean(variable="Height", join_field="UID", join_mode=JoinMode.UNION)
result = session.project.joined_dataset_metric(configuration=config, query_datasets=[str(a.uid), str(b.uid)])
```

- `join_mode` is `JoinMode.INTERSECTION` (default) or `JoinMode.UNION`.
- In `data_filters`, `filter_dataset` restricts a filter to one of the joined datasets.
- Verify the shared identifier really matches across sites (same format, same hashing) before trusting a join.
- Full walkthrough: `examples/federated_join.py`.

## 8. Code objects: create, build, run

Code types (`CodeTypes`): `PYTHON_CODE`, `GENERALIZED_COMPUTE` (your own container), `INTERACTIVE_CONTAINER`,
`DATA_HARMONIZATION`, and `NVIDIA_FLARE_V2_x` for federated training.

```python
from rhino_health.lib.endpoints.code_object.code_object_dataclass import (
    CodeObjectCreateInput,
    CodeObjectRunInput,
    CodeTypes,
)

code_object = session.code_object.create_code_object(
    CodeObjectCreateInput(
        name="Train Test Split",
        description="Splits each input dataset 80/20",
        project=project.uid,
        type=CodeTypes.GENERALIZED_COMPUTE,  # alias of code_type
        config={"container_image_uri": "<ecr-base>/<workgroup-repo>:train-test-split"},
        input_data_schema_uids=[schema.uid],
        output_data_schema_uids=[schema.uid, schema.uid],  # two outputs: train and test
    )
)
code_object.wait_for_build()  # Generalized Compute only: waits for the container build

run = session.code_object.run_code_object(
    CodeObjectRunInput(
        code_object_uid=code_object.uid,
        input_dataset_uids=[[str(dataset.uid)]],  # List[List[str]]: one inner list per run
        output_dataset_naming_templates=["{{ input_dataset_names.0 }} - Train", "{{ input_dataset_names.0 }} - Test"],
        timeout_seconds=600,
    )
)
code_run = run.wait_for_completion()
print(code_run.status.value)
```

- `input_dataset_uids` is **double-nested**: `[[uid]]`. Each inner list is one input set; several inner lists
  run the code once per set. (Data harmonization is different; see §11.)
- A Generalized Compute container must write at least one output DataFrame to `/output/0/dataset.csv`, or the
  run fails with "Output 0 is not a DataFrame".
- Container patterns (Dockerfile, input/output paths) live in the `rhino-gc` skill. NVFlare training lives in
  `rhino-nvflare`.

## 9. Waiting for async work

| Object | Method | Default timeout |
|---|---|---|
| Code object (GC build) | `code_object.wait_for_build(timeout_seconds=900, poll_frequency=30)` | 900 s |
| Run response / CodeRun | `.wait_for_completion(timeout_seconds=500, poll_frequency=10)` | 500 s |
| Semantic mapping indexing | `semantic_mapping.wait_for_completion(timeout_seconds=6000)` | 6000 s |
| SQL query | `sql_query.wait_for_completion(...)` | see `sdk_reference.md` |

- The `code_run` property on a run response **also waits** for completion.
- For big datasets raise `timeout_seconds`; a timeout stops waiting but does not stop the run on the platform.
- Pass `print_progress=False` in scripts that should stay quiet.

## 10. Reading run outputs

`code_run.output_dataset_uids` is a triply nested RootModel:
`.root[workgroup_index].root[output_index].root[dataset_index]`.

```python
first_output = code_run.output_dataset_uids.root[0].root[0].root[0]  # workgroup 0, output 0
test_output = code_run.output_dataset_uids.root[0].root[1].root[0]   # workgroup 0, output 1 ("Test")

# Every output dataset of the run, flattened
all_outputs = [
    uid
    for workgroup in code_run.output_dataset_uids.root
    for output in workgroup.root
    for uid in output.root
]
```

Use these UIDs as inputs to the next phase. Check `code_run.status.value` before reading outputs.

## 11. Data harmonization

Flow: (optional) vocabulary → semantic mapping (wait for indexing) → syntactic mapping → config
(`generate_config` or manual) → run → read outputs.

```python
from rhino_health.lib.endpoints.syntactic_mapping.syntactic_mapping_dataclass import DataHarmonizationRunInput

mapping = session.syntactic_mapping.get_syntactic_mapping_by_name("Site A to OMOP")
if mapping is None:
    raise ValueError("Syntactic mapping not found")

run = session.syntactic_mapping.run_data_harmonization(
    syntactic_mapping_or_uid=mapping.uid,
    run_params=DataHarmonizationRunInput(
        input_dataset_uids=[str(dataset.uid)],  # single list here, NOT double-nested
        semantic_mapping_uids_by_vocabularies={},  # {vocabulary_uid: semantic_mapping_uid}
        timeout_seconds=1800,
    ),
)
result = run.wait_for_completion(timeout_seconds=1800)
omop_person_uid = result.output_dataset_uids.root[0].root[0].root[0]
```

- `generate_config(mapping.uid)` asks the platform's LLM to draft the mapping config. Review it before running.
- `TransformationType`, `SyntacticMappingDataModel` (`OMOP`, `FHIR`, `CUSTOM`) and `VocabularyType` are listed in
  `sdk_reference.md` → Enums.
- Table aliases in syntactic mappings get a `_v0` version suffix from the platform. Omitting it makes the mapping
  appear blank in the UI.
- Date format tokens are uppercase without `%` (`YYYY-MM-DD`).
- Older examples call `session.code_object.run_data_harmonization(code_object_uid=..., run_params=...)` on a
  harmonization code object. That still works, but prefer the syntactic-mapping route above.
- Semantic mapping indexing can take many minutes; use the long timeout.

## 12. SQL ingestion

```python
from rhino_health.lib.endpoints.sql_query.sql_query_dataclass import (
    ConnectionDetails,
    SQLQueryImportInput,
    SQLServerTypes,
)
from getpass import getpass

connection = ConnectionDetails(
    server_type=SQLServerTypes.POSTGRESQL,
    server_url="db.hospital.local:5432",
    server_user="readonly_user",
    password=getpass("DB password: "),
    db_name="clinical",
)
query_result = session.sql_query.import_dataset_from_sql_query(
    SQLQueryImportInput(
        project_uid=project.uid,
        workgroup_uid=workgroup_uid,
        connection_details=connection,
        sql_query="SELECT * FROM cohort WHERE enrolled = true",
        dataset_name="Cohort from SQL",
        is_data_deidentified=True,
        timeout_seconds=600,
    )
)
```

- `session.sql_query.run_sql_query(SQLQueryInput(..., metric_definitions=[...]))` computes metrics on a query
  **without** importing data and never returns raw rows.
- Server types: `POSTGRESQL`, `MYSQL`, `MARIADB`, `MSSQL`, `ORACLE`, `SQLITE`, `IRIS`.
- Full example: `examples/sql_data_ingestion.py`.

## 13. Schemas, RootModels and enums

```python
schema = project.get_data_schema_by_name("Cohort Schema")
if schema is None:
    raise ValueError("Schema not found")
print(schema.schema_fields.field_names)  # list of column names
for field in schema.schema_fields.root:  # SchemaFields is a RootModel, not a list
    print(field)

print(code_run.status.value)  # 'Completed', not 'CodeRunStatus.COMPLETED'
```

- Schema CSV uploads need Type Parameters as valid JSON strings.
- Permission values are lowercase: `local_only`, `no_aggregate_statistics`, `default`.

## 14. Raw API escape hatch

When the backend returns a value the installed SDK's models don't know (a ValidationError on an enum field, usually
after a platform release), first upgrade the SDK (`version.md`). If that is not possible, call the API directly:

```python
response = session.get(f"/projects/{project.uid}/")
data = response.raw_response.json()  # plain dict, no Pydantic validation
```

## 15. Import cheat sheet

```python
import rhino_health as rh
from rhino_health.lib.constants import ApiEnvironment
from rhino_health.lib.metrics import Count, Mean, Cox, KaplanMeier, RocAuc, FilterType
from rhino_health.lib.metrics.filter_variable import FilterVariable, FilterBetweenRange
from rhino_health.lib.metrics.base_metric import JoinMode
from rhino_health.lib.endpoints.endpoint import NameFilterMode, VersionMode
from rhino_health.lib.endpoints.project.project_dataclass import ProjectCreateInput
from rhino_health.lib.endpoints.dataset.dataset_dataclass import DatasetCreateInput
from rhino_health.lib.endpoints.data_schema.data_schema_dataclass import DataSchemaCreateInput
from rhino_health.lib.endpoints.code_object.code_object_dataclass import (
    CodeObjectCreateInput,
    CodeObjectRunInput,
    CodeTypes,
)
from rhino_health.lib.endpoints.syntactic_mapping.syntactic_mapping_dataclass import (
    DataHarmonizationRunInput,
    SyntacticMappingCreateInput,
)
from rhino_health.lib.endpoints.semantic_mapping.semantic_mapping_dataclass import SemanticMappingCreateInput
from rhino_health.lib.endpoints.sql_query.sql_query_dataclass import (
    ConnectionDetails,
    SQLQueryImportInput,
    SQLQueryInput,
    SQLServerTypes,
)
```

Wrong paths that look plausible: `rhino_health.metrics`, `rhino_health.endpoints.*`, and
`from rhino_health.lib.metrics import FilterVariable`.
