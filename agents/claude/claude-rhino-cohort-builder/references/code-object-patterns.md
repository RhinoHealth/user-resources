# Code object patterns

Use an explicit code object for a custom runtime, a reusable parameterized workflow, or a same-site join when `rhino_join_query` is unavailable. This file covers inputs and implementation patterns. Read `rhino-mcp-capabilities.md` section 6 for the code-object contract.

## Contents

1. Inputs to collect before writing a code object
2. The spec card
3. Pattern A: concept check
4. Pattern B: candidates and funnel
5. Pattern C: analysis columns (time-to-event)
6. Optional Pattern D: typed criteria for reusable code objects
7. Writing new code objects

## 1. Inputs to collect before writing a code object

Fill each item by discovery where possible; ask the user only for what remains.

| Input | How to get it |
|---|---|
| Site | Discover: `rhino_project_summary`. All inputs must be from one site; run once per site for multi-site. |
| Input datasets and slot order | Discover: `rhino_dataset_list`; map each criterion to its OMOP table (`omop-tables.md`). Confirm with the user. |
| Columns used | Discover: `rhino_dataset_get_schema`. Never guess column names. |
| Join key | Default `person_id`; `visit_occurrence_id` for event-to-visit. |
| Output grain | Default one row per person for cohorts; state it explicitly. |
| Concept sets | **Ask the user** (phenotype template in `phenotype-guide.md`); verify against data. |
| Include descendants | Ask; default yes. Needs `concept_ancestor`. |
| Index date rule | Use the request or project definition; ask if the qualifying event is unresolved. |
| Time windows | Ask; express relative to index (e.g. "any time before", "0–365 days after"). |
| Study window | Discover data coverage and ask if the intended window is unresolved. |
| Criteria order (funnel) | Default: entry, window, age, prior observation, washout, other inclusions, exclusions. |
| Output names | Default `<Site> - <phenotype> candidates` / `cohort`. |
| Parameters vs hard-coding | Default: concept IDs and windows in `run_params` so the object can be re-run. |

Ask for unresolved analysis-defining inputs in one message. Offer options for confirmation:

> To build this I need three things from you:
> 1. **COPD codes**: paste concept IDs or ICD-10 codes (I'll include descendants unless you say otherwise).
> 2. **Exclusion window**: any time before the start date, or only the past year? (Default: any time before.)
> 3. **Age range**: (Default: 40+.)
> I've already found the datasets: person, observation_period, condition_occurrence, concept_ancestor at Site 1.

## 2. The spec card

Show this before creating the code object, and wait for approval:

```
Code object:  <name>   site: <site>
Purpose:      <one line>
Inputs:       0 <dataset> · 1 <dataset> · 2 <dataset> ...        [discovered]
Join / grain: person_id → one row per person                      [default]
Concepts:     <phenotype>: <IDs>, descendants yes                 [user]
Rules:        <entry rule, windows, exclusions>                   [user / default]
Outputs:      0 "<name>" (all candidates) · 1 "<name>" (cohort)   [default]
Then:         <metrics to run on the output>
```

Then call `rhino_code_object_create` with `confirmed=false`, show the preview, and confirm only after the user agrees. If the user asked for the result directly or has pre-approved creating code objects, confirm straight away and include the spec card in your answer instead of waiting.

## 3. Pattern A: concept check

Checks concept sets against one event table. The assistant cannot read rows, so the output has one row per matching record (output 0) and per patient-concept (output 1) with a readable `concept_label`; one `value_counts` call then gives a review table. Small groups are suppressed as usual.

Slots: 0 event table · 1 `concept` · 2 `concept_ancestor`.

`run_params` example:

```json
{"concept_column": "condition_concept_id",
 "source_value_column": "condition_source_value",
 "concept_sets": [{"label": "copd", "include": [<ids>], "descendants": true, "exclude": []}],
 "name_search": [{"label": "copd", "terms": ["obstructive", "emphysema"]}],
 "source_prefixes": [{"label": "copd", "prefixes": ["J44"]}]}
```

```python
# validate: skip  (runs on-site inside a code object: needs pandas/numpy and /input files)
import json
import pandas as pd

P = json.load(open("/input/run_params.json"))
ccol = P["concept_column"]
scol = P.get("source_value_column") if P.get("source_prefixes") else None

concept = pd.read_csv("/input/1/dataset.csv", usecols=["concept_id", "concept_name", "vocabulary_id"])
anc = pd.read_csv("/input/2/dataset.csv", usecols=["ancestor_concept_id", "descendant_concept_id"])
label = pd.Series((concept["concept_id"].astype(str) + " | " + concept["concept_name"]
                   + " | " + concept["vocabulary_id"]).values, index=concept["concept_id"].values)

def expand(ids, desc=True):
    ids = set(int(i) for i in ids)
    if desc and ids:
        ids |= set(anc.loc[anc["ancestor_concept_id"].isin(ids), "descendant_concept_id"].astype(int))
    return ids

sets = {cs["label"]: expand(cs["include"], cs.get("descendants", True)) - expand(cs.get("exclude", []), cs.get("descendants", True))
        for cs in P.get("concept_sets", [])}
names = {}
for ns in P.get("name_search", []):
    pat = "|".join(t.lower() for t in ns["terms"])
    hit = concept.loc[concept["concept_name"].str.lower().str.contains(pat, na=False), "concept_id"]
    names[ns["label"]] = set(hit.astype(int)) - sets.get(ns["label"], set())

cols = ["person_id", ccol] + ([scol] if scol else [])
parts = []
for ch in pd.read_csv("/input/0/dataset.csv", usecols=cols, chunksize=1_000_000,
                      dtype={scol: str} if scol else None):
    ch = ch.dropna(subset=[ccol])
    ch[ccol] = ch[ccol].astype(int)
    for lab, ids in sets.items():
        m = ch[ch[ccol].isin(ids)]
        parts.append(pd.DataFrame({"label": lab, "match_type": "in_set", "concept_id": m[ccol], "person_id": m["person_id"]}))
    for lab, ids in names.items():
        m = ch[ch[ccol].isin(ids)]
        parts.append(pd.DataFrame({"label": lab, "match_type": "name_match_not_in_set", "concept_id": m[ccol], "person_id": m["person_id"]}))
    if scol:
        src = ch[scol].fillna("").str.replace(".", "", regex=False).str.upper()
        for sp in P["source_prefixes"]:
            mask = src.str.startswith(tuple(p.replace(".", "").upper() for p in sp["prefixes"]))
            m = ch[mask]
            parts.append(pd.DataFrame({"label": sp["label"], "match_type": "source_code_match", "concept_id": m[ccol], "person_id": m["person_id"]}))

rec = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["label", "match_type", "concept_id", "person_id"])
rec["concept_label"] = rec["concept_id"].map(label).fillna(rec["concept_id"].astype(str) + " | not in concept table")
out = ["label", "match_type", "concept_id", "concept_label"]
rec[out].to_csv("/output/0/dataset.csv", index=False)
rec.drop_duplicates(["label", "match_type", "concept_id", "person_id"])[out].to_csv("/output/1/dataset.csv", index=False)
print({k: len(v) for k, v in sets.items()}, "concepts per set;", len(rec), "records")
```

Read with `value_counts` on `concept_label`, filtered by `label` and `match_type`. Output 1 gives patients per concept; output 0 gives records.

## 4. Pattern B: candidates and funnel

The core cohort pattern (Phase 1c and Phase 3). One row per person in `person`, one 0/1 flag per criterion, rule variants for comparison, funnel columns, and a cohort-only output.

Slots: 0 `person` · 1 `observation_period` · 2 `condition_occurrence` · 3 `concept_ancestor`. Add slots (e.g. `drug_exposure`, `visit_occurrence`) as the criteria require, following the same flag pattern.

`run_params` example:

```json
{"study_start": "2016-01-01", "study_end": "2024-12-31",
 "entry_concepts": [<ids>], "descendants": true,
 "min_records": 2, "within_days": 365,
 "variants": [{"name": "any_1", "min_records": 1}, {"name": "two_365", "min_records": 2, "within_days": 365}],
 "age_min": 18, "prior_observation_days": 365,
 "exclusions": [{"name": "copd", "concepts": [<ids>], "days_before": null}]}
```

```python
# validate: skip  (runs on-site inside a code object: needs pandas/numpy and /input files)
import json
import numpy as np
import pandas as pd

P = json.load(open("/input/run_params.json"))
anc = pd.read_csv("/input/3/dataset.csv", usecols=["ancestor_concept_id", "descendant_concept_id"])

def expand(ids, desc=True):
    ids = set(int(i) for i in ids)
    if desc and ids:
        ids |= set(anc.loc[anc["ancestor_concept_id"].isin(ids), "descendant_concept_id"].astype(int))
    return ids

def events(ids):
    parts = [ch[ch["condition_concept_id"].isin(ids)] for ch in pd.read_csv(
        "/input/2/dataset.csv", usecols=["person_id", "condition_concept_id", "condition_start_date"], chunksize=1_000_000)]
    df = pd.concat(parts, ignore_index=True)
    df["date"] = pd.to_datetime(df["condition_start_date"])
    return df

def first_qualifying(ev, k, w):
    d = ev[["person_id", "date"]].drop_duplicates().sort_values(["person_id", "date"])
    if k <= 1:
        return d.groupby("person_id")["date"].min()
    d["later"] = d.groupby("person_id")["date"].shift(-(k - 1))
    ok = d["later"].notna()
    if w is not None:
        ok &= (d["later"] - d["date"]).dt.days <= w
    return d[ok].groupby("person_id")["date"].min()

start, end = pd.Timestamp(P["study_start"]), pd.Timestamp(P["study_end"])
person = pd.read_csv("/input/0/dataset.csv", usecols=["person_id", "year_of_birth", "birth_datetime", "gender_concept_id"]).drop_duplicates("person_id")
obs = pd.read_csv("/input/1/dataset.csv", usecols=["person_id", "observation_period_start_date", "observation_period_end_date"],
                  parse_dates=["observation_period_start_date", "observation_period_end_date"])
ent = events(expand(P["entry_concepts"], P.get("descendants", True)))

df = person.copy()
df["index_date"] = df["person_id"].map(first_qualifying(ent, P.get("min_records", 1), P.get("within_days")))
df["has_entry"] = df["index_date"].notna().astype(int)
df["index_in_window"] = df["index_date"].between(start, end).astype(int)
df["index_year"] = df["index_date"].dt.year.astype("Int64")
# exact completed years when birth_datetime is present; year difference only as a fallback
birth = pd.to_datetime(df["birth_datetime"].astype(str).str[:10], errors="coerce")
exact = (df["index_date"].dt.year - birth.dt.year - ((df["index_date"].dt.month < birth.dt.month) | ((df["index_date"].dt.month == birth.dt.month) & (df["index_date"].dt.day < birth.dt.day))).astype(int))
df["age_at_index"] = exact.where(birth.notna(), df["index_year"] - df["year_of_birth"]).astype("Int64")
df["age_ok"] = (df["age_at_index"].fillna(-1) >= P.get("age_min", 0)).astype(int)
if P.get("age_max") is not None:
    df["age_ok"] &= (df["age_at_index"].fillna(999) <= P["age_max"]).astype(int)
df["age_group"] = pd.cut(df["age_at_index"].astype(float), [-1, 17, 34, 49, 64, 200],
                         labels=["0-17", "18-34", "35-49", "50-64", "65+"]).astype(str)
df["sex"] = df["gender_concept_id"].map({8507: "M", 8532: "F"}).fillna("other/unknown")

o = obs.merge(df[["person_id", "index_date"]], on="person_id")
o = o[(o["observation_period_start_date"] <= o["index_date"]) & (o["observation_period_end_date"] >= o["index_date"])]
o = o.drop_duplicates("person_id").set_index("person_id")
prior = (df["index_date"] - df["person_id"].map(o["observation_period_start_date"])).dt.days
df["prior_obs_ok"] = (prior >= P.get("prior_observation_days", 0)).astype(int)
df["days_followup"] = (df["person_id"].map(o["observation_period_end_date"]) - df["index_date"]).dt.days.astype("Int64")
criteria = ["has_entry", "index_in_window", "age_ok", "prior_obs_ok"]

for ex in P.get("exclusions", []):
    ev = events(expand(ex["concepts"], ex.get("descendants", True))).merge(df[["person_id", "index_date"]].dropna(), on="person_id")
    delta = (ev["date"] - ev["index_date"]).dt.days
    ok = delta <= ex.get("days_after", 0)
    if ex.get("days_before") is not None:
        ok &= delta >= -ex["days_before"]
    df[f"no_{ex['name']}"] = (~df["person_id"].isin(ev.loc[ok, "person_id"])).astype(int)
    criteria.append(f"no_{ex['name']}")

for v in P.get("variants", []):
    vi = df["person_id"].map(first_qualifying(ent, v.get("min_records", 1), v.get("within_days")))
    df[f"entry_{v['name']}"] = vi.between(start, end).astype(int)

passed = np.ones(len(df), dtype=bool)
df["funnel_step"], df["dropped_at"] = 0, "none"
for i, c in enumerate(P.get("criteria_order", criteria), start=1):
    ok = df[c].values == 1
    df.loc[passed & ~ok, "dropped_at"] = c
    passed &= ok
    df.loc[passed, "funnel_step"] = i
df["in_cohort"] = passed.astype(int)

df["index_date"] = df["index_date"].dt.strftime("%Y-%m-%d")
df = df.drop(columns=["year_of_birth", "birth_datetime", "gender_concept_id"])
df.to_csv("/output/0/dataset.csv", index=False)
df[df["in_cohort"] == 1].to_csv("/output/1/dataset.csv", index=False)
print("persons", len(df), "entry", int(df["has_entry"].sum()), "cohort", int(df["in_cohort"].sum()))
```

Extending it:
- **Care-setting shortcut:** add `visit_occurrence`, join on `visit_occurrence_id`, and add `groupby("person_id")["date"].min()` over records in the chosen visit concepts as a second candidate index; take the earlier date.
- **Drug criteria:** read `drug_exposure` the same way as `events()`, with `drug_concept_id` and `drug_exposure_start_date`.
- **Washout (incident):** require the first-ever entry record to equal the index date and `prior >= washout_days`.
- **Index concept for 1c:** keep the concept on the index date and map it to a label via `concept`.
- **Drug-based index** (common in treatment studies): set the index date to the first dispensing of the index drug (read `drug_exposure` like `events()`), and apply the condition criteria relative to it. Pattern D does this through `index`.

Read with: `count` grouped by `funnel_step` (funnel), `value_counts` on `dropped_at`, `sum` of `entry_<variant>` (rule sensitivity), `count` grouped by `index_year`, `age_group`, `sex` (sanity and strata), `rhino_dataset_profile` on output 1 (Table 1).

## 5. Pattern C: analysis columns (time-to-event)

Adds `time` and `event` to the cohort for Kaplan–Meier and Cox. Outcome = first record of an outcome concept set after index; censoring at end of observation or study end.

Slots: 0 cohort output from Pattern B · 1 `condition_occurrence` (or the outcome's table) · 2 `concept_ancestor` · 3 `death` (optional; censors at death).

```python
# validate: skip  (runs on-site inside a code object: needs pandas/numpy and /input files)
import json
import os
import pandas as pd

P = json.load(open("/input/run_params.json"))
anc = pd.read_csv("/input/2/dataset.csv", usecols=["ancestor_concept_id", "descendant_concept_id"])
ids = set(P["outcome_concepts"])
ids |= set(anc.loc[anc["ancestor_concept_id"].isin(ids), "descendant_concept_id"])

coh = pd.read_csv("/input/0/dataset.csv", parse_dates=["index_date"])
parts = [ch[ch["condition_concept_id"].isin(ids)] for ch in pd.read_csv(
    "/input/1/dataset.csv", usecols=["person_id", "condition_concept_id", "condition_start_date"], chunksize=1_000_000)]
ev = pd.concat(parts).merge(coh[["person_id", "index_date"]], on="person_id")
ev["date"] = pd.to_datetime(ev["condition_start_date"])
ev = ev[ev["date"] > ev["index_date"]].groupby("person_id")["date"].min()

coh["outcome_date"] = coh["person_id"].map(ev)
# censor at the earliest of end of observation, death (slot 3: death, optional) and study end
censor = coh["index_date"] + pd.to_timedelta(coh["days_followup"], unit="D")
if os.path.exists("/input/3/dataset.csv"):
    death = pd.read_csv("/input/3/dataset.csv", usecols=["person_id", "death_date"], parse_dates=["death_date"])
    censor = censor.where(~coh["person_id"].isin(death.person_id), pd.concat([censor, coh["person_id"].map(death.set_index("person_id")["death_date"])], axis=1).min(axis=1))
censor = censor.clip(upper=pd.Timestamp(P["study_end"]))
coh["event"] = (coh["outcome_date"].notna() & (coh["outcome_date"] <= censor)).astype(int)
coh["time"] = ((coh["outcome_date"].where(coh["event"] == 1, censor)) - coh["index_date"]).dt.days
coh = coh[coh["time"] >= 0]
coh.drop(columns=["outcome_date", "index_date"]).to_csv("/output/0/dataset.csv", index=False)
print("persons", len(coh), "events", int(coh["event"].sum()))
```

Then `kaplan_meier` (`time_variable="time"`, `event_variable="event"`) and `cox` with chosen covariates. Add group and covariate columns in the same step if needed.

## 6. Optional Pattern D: typed criteria for reusable code objects

[Pattern D](pattern_d.py) is a reusable code object for cohorts whose confirmed definitions fit its parameters.
Its index is either a precomputed column or the first dispensing of a matching drug. A prior-exposure exclusion
can filter an existing index. Selecting the first event that qualifies after a washout requires custom index logic.
Use `rhino_join_query` for custom same-site logic. Before reusing Pattern D, verify that its visit settings, enrollment
rule, and concept expansion match the protocol. Pass table slots, index, and ordered criteria in `run_params`.
The output has one row per person with criterion flags, `funnel_step`, `in_cohort`, and selected analysis columns.

Criterion types (windows are days relative to index, inclusive; `null` = open):

| Type | Fields |
|---|---|
| `age` | `min`, `max` (completed years at index, from `birth_datetime`) |
| `sex` | `value`: Male / Female |
| `condition` | `concepts` (descendants included), `window`, `min_count`, `visit_types` |
| `drug` | `concepts` (ingredients or classes; descendants included), `window`, `min_count` |
| `exacerbation` | `concept`, `severity` (any / severe = inpatient or ER visit / moderate = outpatient), `visit_types` to override those defaults, `window`, `min_count` |
| `measurement` | `concept`, `op`, `value`, `window`, `which` (latest / any) |
| `smoking` | `in`: values of `value_as_string`; `concepts`: the smoking-status observation concept(s), required unless the observation table holds only smoking status. Uses the latest status on or before index |
| `enrollment` | `before`, `after`: days of continuous enrollment in the period containing index |
| `died` | `window` |
| `field` | `column`, `op`, `value`: a column of the index table (e.g. `treatment_arm`) |
| combinators | `{"not": {...}}`, `{"any": [{...}, ...]}`; each top-level criterion needs a `name` |

Example `run_params` (COPD triple therapy initiators with a recent exacerbation). Replace each `<...>` with concept IDs verified in the project's vocabulary:

```json
{"slots": {"index": 0, "person": 1, "observation_period": 2, "condition_occurrence": 3, "drug_exposure": 4,
           "visit_occurrence": 5, "concept_ancestor": 6},
 "index": {"source": "column", "column": "index_date"},
 "criteria": [
   {"name": "copd", "type": "condition", "concepts": ["<COPD parent concept>"], "window": [null, 0]},
   {"name": "triple_arm", "type": "field", "column": "treatment_arm", "op": "==", "value": "triple_therapy"},
   {"name": "age_40", "type": "age", "min": 40},
   {"name": "enrolled_365", "type": "enrollment", "before": 365},
   {"name": "exac_prior_year", "type": "exacerbation", "concept": "<exacerbation concept>", "window": [-365, -1], "min_count": 1},
   {"name": "no_asthma", "not": {"type": "condition", "concepts": ["<asthma concept set>"]}},
   {"name": "no_lung_cancer", "not": {"type": "condition", "concepts": ["<lung cancer concept set>"]}}],
 "keep": ["treatment_arm"]}
```

Use `"index": {"source": "first_drug", "concepts": [...]}` to index on the first dispensing of a drug instead.
Funnel: patients remaining after criterion k = `count` where `funnel_step >= k`.

## 7. Writing new code objects

When no pattern fits:
- Validate expected columns at the start; raise a clear error if missing.
- Read only needed columns (`usecols`); filter early; read large tables in chunks.
- Reduce each event table to the needed grain before joining.
- Write one row per person or event; never a one-row summary.
- Keep definitions in `run_params`.
- Don't print patient-level data to logs.
- Stay compatible with Python 3.9 / pandas 1.4.
