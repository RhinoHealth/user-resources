# Pattern D: typed-criteria cohort code object (Python 3.9, pandas 1.4 compatible).
# Inputs: slots named in run_params["slots"], e.g. {"index": 0, "person": 1, "observation_period": 2,
#   "condition_occurrence": 3, "drug_exposure": 4, "measurement": 5, "observation": 6, "visit_occurrence": 7,
#   "concept_ancestor": 8, "death": 9}. Only the tables the criteria need must be present.
# run_params:
#   "index": {"source": "column", "column": "index_date"}   # the "index" slot holds person_id + index date
#        or {"source": "first_drug", "concepts": [...]}     # first dispensing of these drugs (descendants included)
#   "criteria": [{"name": "copd", "type": "condition", "concepts": [...], "window": [null, 0], "min_count": 1}, ...]
#      types: age, sex, condition, drug, exacerbation, measurement, smoking, enrollment, died, field;
#      {"name": ..., "not": {...}}, {"name": ..., "any": [{...}, ...]}; windows are days relative to index, inclusive,
#      null = open; "exacerbation" takes "concept" and "severity" (any | severe = inpatient/ER visit | moderate).
#   "keep": ["followup_days", "event", ...]                  # columns copied from the index slot
# Output 0: one row per person: person_id, index_date, one 0/1 column per criterion, funnel_step, in_cohort, keep.
import json
import operator

import numpy as np
import pandas as pd

P = json.load(open("/input/run_params.json"))
S = P["slots"]
OPS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le, "==": operator.eq, "!=": operator.ne}


def read(name, cols=None):
    return pd.read_csv(f"/input/{S[name]}/dataset.csv", usecols=cols, low_memory=False)


anc = read("concept_ancestor", ["ancestor_concept_id", "descendant_concept_id"]) if "concept_ancestor" in S else None


def expand(ids):
    ids = set(int(i) for i in ids)
    if anc is not None:
        ids |= set(anc.loc[anc.ancestor_concept_id.isin(ids), "descendant_concept_id"].astype(int))
    return ids


idx = read("index")
if P["index"]["source"] == "column":
    idx = idx[["person_id", P["index"]["column"]] + [c for c in P.get("keep", []) if c in idx.columns]]
    idx = idx.rename(columns={P["index"]["column"]: "index_date"})
else:
    d = read("drug_exposure", ["person_id", "drug_concept_id", "drug_exposure_start_date"])
    first = d[d.drug_concept_id.isin(expand(P["index"]["concepts"]))].groupby("person_id").drug_exposure_start_date.min()
    idx = idx[["person_id"] + [c for c in P.get("keep", []) if c in idx.columns]]
    idx["index_date"] = idx.person_id.map(first)
idx["index_date"] = pd.to_datetime(idx["index_date"])
base = idx.set_index("person_id")
cache = {}


def events(table, concept_col, date_col, extra=()):
    key = (table, concept_col)
    if key not in cache:
        df = read(table, ["person_id", concept_col, date_col] + list(extra))
        df["date"] = pd.to_datetime(df[date_col])
        cache[key] = df.merge(idx[["person_id", "index_date"]], on="person_id")
        cache[key]["rel"] = (cache[key]["date"] - cache[key]["index_date"]).dt.days
    return cache[key]


def in_window(df, w):
    m = pd.Series(True, index=df.index)
    if w and w[0] is not None:
        m &= df.rel >= w[0]
    if w and w[1] is not None:
        m &= df.rel <= w[1]
    return df[m]


def at_least(df, n):
    return base.index.to_series().map(df.groupby("person_id").size()).fillna(0) >= n


def flag(c):
    if "not" in c:
        return ~flag(c["not"])
    if "any" in c:
        out = pd.Series(False, index=base.index)
        for x in c["any"]:
            out |= flag(x)
        return out
    t = c["type"]
    if t == "age":
        p = read("person", ["person_id", "birth_datetime"]).set_index("person_id")
        b = pd.to_datetime(p.birth_datetime.astype(str).str[:10]).reindex(base.index)
        i = base.index_date
        age = i.dt.year - b.dt.year - ((i.dt.month < b.dt.month) | ((i.dt.month == b.dt.month) & (i.dt.day < b.dt.day))).astype(int)
        return (age >= c.get("min", -1)) & (age <= c.get("max", 999) if c.get("max") is not None else True)
    if t == "sex":
        p = read("person", ["person_id", "gender_concept_id"]).set_index("person_id").gender_concept_id.reindex(base.index)
        return p == {"Male": 8507, "Female": 8532}[c["value"]]
    if t in ("condition", "exacerbation"):
        ev = events("condition_occurrence", "condition_concept_id", "condition_start_date", ["visit_occurrence_id"])
        ids = expand(c["concepts"]) if t == "condition" else {int(c["concept"])}
        ev = ev[ev.condition_concept_id.isin(ids)]
        sev = c.get("severity", "any")
        if sev != "any" or c.get("visit_types"):
            v = read("visit_occurrence", ["visit_occurrence_id", "visit_concept_id"])
            ev = ev.merge(v, on="visit_occurrence_id", how="left")
            types = c.get("visit_types") or ([9201, 9203] if sev == "severe" else [9202])
            ev = ev[ev.visit_concept_id.isin(types)]
        return at_least(in_window(ev, c.get("window")), c.get("min_count", 1))
    if t == "drug":
        ev = events("drug_exposure", "drug_concept_id", "drug_exposure_start_date")
        return at_least(in_window(ev[ev.drug_concept_id.isin(expand(c["concepts"]))], c.get("window")), c.get("min_count", 1))
    if t == "measurement":
        ev = events("measurement", "measurement_concept_id", "measurement_date", ["value_as_number"])
        ev = in_window(ev[ev.measurement_concept_id == int(c["concept"])], c.get("window"))
        if c.get("which", "latest") == "latest":
            last = ev.sort_values(["person_id", "date"]).groupby("person_id").value_as_number.last().reindex(base.index)
            return OPS[c["op"]](last, c["value"]).fillna(False).astype(bool)
        return base.index.to_series().isin(ev[OPS[c["op"]](ev.value_as_number, c["value"])].person_id)
    if t == "smoking":
        ev = in_window(events("observation", "observation_concept_id", "observation_date", ["value_as_string"]), [None, 0])
        if c.get("concepts"):  # the smoking-status observation concept(s); needed when the table holds other observations
            ev = ev[ev.observation_concept_id.isin(expand(c["concepts"]))]
        last = ev.sort_values(["person_id", "date"]).groupby("person_id").value_as_string.last().reindex(base.index)
        return last.isin(c["in"])
    if t == "enrollment":
        op = read("observation_period", ["person_id", "observation_period_start_date", "observation_period_end_date"])
        op = op.merge(idx[["person_id", "index_date"]], on="person_id")
        s, e = pd.to_datetime(op.observation_period_start_date), pd.to_datetime(op.observation_period_end_date)
        op = op[(s <= op.index_date) & (e >= op.index_date)].assign(before=lambda d: (d.index_date - pd.to_datetime(d.observation_period_start_date)).dt.days,
                                                                    after=lambda d: (pd.to_datetime(d.observation_period_end_date) - d.index_date).dt.days)
        op = op.drop_duplicates("person_id").set_index("person_id").reindex(base.index)
        return ((op.before >= c.get("before", 0)) & (op.after >= c.get("after", 0))).fillna(False)
    if t == "died":
        dd = read("death", ["person_id", "death_date"]).set_index("person_id").death_date.reindex(base.index)
        rel = (pd.to_datetime(dd) - base.index_date).dt.days
        w = c.get("window") or [None, None]
        ok = rel.notna()
        if w[0] is not None:
            ok &= rel >= w[0]
        if w[1] is not None:
            ok &= rel <= w[1]
        return ok
    if t == "field":
        return OPS[c.get("op", "==")](base[c["column"]], c["value"]).fillna(False)
    raise ValueError(f"unknown criterion type {t}")


out = pd.DataFrame(index=base.index)
out["index_date"] = base.index_date.dt.strftime("%Y-%m-%d")
passed = pd.Series(base.index_date.notna().values, index=base.index)
out["funnel_step"] = 0
for i, c in enumerate(P["criteria"], start=1):
    f = flag(c).reindex(base.index).fillna(False).astype(bool)
    out[c["name"]] = f.astype(int)
    passed &= f
    out.loc[passed, "funnel_step"] = i
out["in_cohort"] = passed.astype(int)
for k in P.get("keep", []):
    if k in base.columns:
        out[k] = base[k]
out.reset_index().to_csv("/output/0/dataset.csv", index=False)
print("persons", len(out), "in_cohort", int(out.in_cohort.sum()))
