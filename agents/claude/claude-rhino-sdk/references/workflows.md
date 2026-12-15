# Planning multi-step workflows

Use this when a goal needs more than one SDK operation ("harmonize then analyze", "train and validate",
"pull from SQL and compute survival").

## Step 1: Pin down the goal
Extract **data** (which datasets/sites; do they exist yet?), **analysis** (metrics, custom code, harmonization),
**output** (numbers, new datasets, a model, an export) and **constraints** (filters, sites, time window, target
model such as OMOP/FHIR, environment). Ask one focused question if a gap would change the result; otherwise state
the default you chose.

## Step 2: Pick templates

| Template | Use when | Core calls (details in patterns.md) |
|---|---|---|
| **A. Federated analytics** | Descriptive stats, tests, survival, ROC | lookup → metric config → `get_dataset_metric` / `aggregate_dataset_metric` / `joined_dataset_metric` (§4–7) |
| **B. Code object** | Logic metrics can't express: splits, feature engineering, custom outputs | `create_code_object` → `wait_for_build` (GC) → `run_code_object` → `wait_for_completion` → outputs (§8–10) |
| **C. Harmonization** | Map source data to OMOP / FHIR / custom | semantic mapping → syntactic mapping → `generate_config` → `run_data_harmonization` (§11) |
| **D. SQL ingestion** | Data lives in a database | `ConnectionDetails` → `import_dataset_from_sql_query` (§12) |
| **E. Train + infer** | Federated model training and validation | B with an NVFlare/GC training object → `session.code_run.run_inference(...)` → `get_model_params` |
| **F. Composition** | Several of the above | Chain in dependency order: D → C → A/B → E |

Signals: "analyze/compare/statistics" → A; "split/transform/custom" → B; "OMOP/FHIR/map/standardize" → C;
"SQL/database/ingest" → D; "train/predict/ML" → E.

**Chaining rule:** a phase's output datasets are the next phase's inputs. Extract them with
`code_run.output_dataset_uids.root[w].root[o].root[d]` (patterns.md §10).

## Step 3: Write the plan

```markdown
## Goal
One or two sentences.

## Environment and version
rhino-health <version> on <environment> (from ApiEnvironment).

## Prerequisites
- Must already exist: project, datasets, schemas, workgroup permissions, container images ...
- Created by this plan: code objects, mappings, output datasets ...

## Plan
### Phase 0: Setup — log in, find project and datasets. Checkpoint: print project name and dataset count.
### Phase 1: <name> — Template <X>
- Step 1.1 ... `session.<endpoint>.<method>()`
- Checkpoint: how to verify (status, row count, warnings)
### Phase 2: <name> — Template <Y>
- Depends on: Phase 1 outputs
...

## Alternatives considered
Per-site vs pooled, PYTHON_CODE vs GENERALIZED_COMPUTE, etc., and why this choice.

## Implementation
One runnable script.
```

Rules: login happens once in Phase 0; one template per phase; every phase ends with a checkpoint; say which
objects the plan **creates** on the platform (the user should know before running it).

## Step 4: Implement
One script with `# === Phase N: ... ===` separators, constants at the top, and every rule in SKILL.md's
checklist applied. For four or more phases, offer separate scripts per phase.
Closest working examples: A → `examples/eda.py`, `metrics_examples.py`, `cox_and_kaplan_meier.py`,
`aggregate_quantile.py`, `federated_join.py`; B → `train_test_split.py`, `runtime_external_files.py`;
C/F → `fhir_pipeline.py`; D → `sql_data_ingestion.py`; upserts → `upsert_objects.py`.
