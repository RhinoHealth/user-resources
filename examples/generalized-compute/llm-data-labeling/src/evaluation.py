"""
Score predicted labels against known answers.

Used by evaluate.py (on a machine where you can see the data) and by run.py, which can
score its own output on the client when a dataset of known answers is passed as an input
(see "Measuring accuracy when you can't see the data" in the README).

The truth file is a CSV with the id column named in task.yaml and one column per label,
named like the labels.
- Single-value labels: leave a cell empty for null. Text must match exactly ("present" is
  not "Present"); numbers match by value ("51" equals "51.0").
- List labels: a JSON list, e.g. ["Essential hypertension", "Asthma"]. Each predicted name is
  matched to at most one true name, leniently (see names_match), and the field is scored by
  precision, recall and F1.
Only records that appear in both files are scored.

An optional `traps` column holds a JSON list of {"kind": ..., "text": ...}: things the record
mentions that must NOT be extracted (e.g. a relative's condition). TRAP_FIELD says which
field each kind of trap belongs to; the score is how often the trap was wrongly extracted.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field

from .labeler import Task

csv.field_size_limit(10**8)

# Which list field each kind of trap in the sample data could wrongly end up in.
TRAP_FIELD = {
    "resolved_condition": "conditions",
    "family_history": "conditions",
    "negated_condition": "conditions",
    "discontinued_medication": "medications",
    "drug_allergy": "medications",
    "planned_procedure": "procedures",
}

# Words ignored when matching names: doses, units and dosage forms, so that "metformin" matches
# "metformin hydrochloride 500 mg extended release oral tablet".
_IGNORED_WORDS = {
    "mg", "mcg", "ml", "g", "unt", "units", "unit", "meq", "hr", "actuat", "oral", "tablet", "tablets",
    "capsule", "capsules", "injection", "injectable", "solution", "suspension", "extended", "release",
    "er", "xr", "sr", "daily", "bid", "tid", "qd", "po", "prn", "the", "of", "and", "with", "a",
}


def norm(v: str) -> str:
    v = (v or "").strip()
    if v.lower() in ("", "none", "null", "nan"):
        return ""
    # Numbers compare by value: tools that write CSVs (spreadsheets, pandas) often turn 51 into 51.0.
    try:
        x = float(v)
        return str(int(x)) if x.is_integer() else str(x)
    except ValueError:
        return v


def name_words(name: str) -> set[str]:
    name = re.sub(r"\([^)]*\)", " ", name.lower())  # "(disorder)", "(in the patient's mother)"
    words = re.findall(r"[a-z][a-z\-]*", name)  # drops numbers like 500, 2.5
    return {w for w in words if w not in _IGNORED_WORDS}


def names_match(pred: str, true: str) -> bool:
    """Lenient match between a predicted name and a true one, ignoring case, doses and forms.

    - The prediction may add words: "Biopsy of breast: tissue from left breast mass" matches
      "Biopsy of breast", because every word of the true name is in it.
    - It may leave words out if it keeps at least half of them: "hypertension" matches
      "Essential hypertension", but "disease" does not match "Chronic kidney disease".
    """
    wp, wt = name_words(pred), name_words(true)
    if not wp or not wt:
        return False
    return wt <= wp or (wp <= wt and len(wp) * 2 >= len(wt))


def match_lists(pred: list[str], truth: list[str]) -> int:
    """Number of predicted names matched to a true name, each true name used at most once."""
    unused = list(truth)
    hits = 0
    for p in pred:
        for i, t in enumerate(unused):
            if names_match(p, t):
                hits += 1
                del unused[i]
                break
    return hits


def as_list(v) -> list[str]:
    if isinstance(v, list):
        return v
    v = (v or "").strip()
    if not v:
        return []
    try:
        out = json.loads(v)
        return [str(x) for x in out] if isinstance(out, list) else [str(out)]
    except json.JSONDecodeError:
        return [x.strip() for x in v.split(";") if x.strip()]


def in_dev_split(record_id: str) -> bool:
    """A fixed split that puts about 1 in 3 records in "dev", for any kind of id."""
    m = re.search(r"(\d+)$", record_id)
    if m:  # ids ending in a number (like the sample's NOTE-00012): every 3rd one
        return int(m.group(1)) % 3 == 0
    return int(hashlib.sha256(record_id.encode()).hexdigest(), 16) % 3 == 0


def read_by_id(path: str, id_column: str, required: list[str] = ()) -> dict[str, dict]:
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in [id_column, *required] if c not in (reader.fieldnames or [])]
        if missing:
            raise SystemExit(f"Column(s) {missing} not found in {path}. Its columns are: {reader.fieldnames}")
        return {r[id_column]: r for r in reader}


@dataclass
class Score:
    fields: list[str]
    list_fields: set[str]
    id_column: str = ""
    records: int = 0
    skipped_no_truth: int = 0
    parse_failures: int = 0
    all_correct: int = 0
    correct: dict = field(default_factory=lambda: defaultdict(int))  # single-value fields; exact lists
    tp: dict = field(default_factory=lambda: defaultdict(int))       # list fields
    n_pred: dict = field(default_factory=lambda: defaultdict(int))
    n_true: dict = field(default_factory=lambda: defaultdict(int))
    trap_total: dict = field(default_factory=lambda: defaultdict(int))
    trap_extracted: dict = field(default_factory=lambda: defaultdict(int))
    # (id, field, true value, predicted value). Contains real data: never send it off the client.
    errors: list = field(default_factory=list)
    # One dict of integer counts per scored record, for federated metrics (see per_record_fieldnames).
    # These are counts, not labels or text, but they are still per-record: only aggregate across
    # records (and across sites) before anything leaves the client.
    per_record: list = field(default_factory=list)

    def _prf(self, f: str) -> tuple[float, float, float]:
        p = self.tp[f] / self.n_pred[f] if self.n_pred[f] else 1.0
        r = self.tp[f] / self.n_true[f] if self.n_true[f] else 1.0
        return p, r, (2 * p * r / (p + r) if p + r else 0.0)

    def summary(self) -> dict:
        out = {"records": self.records, "skipped_no_truth": self.skipped_no_truth,
               "parse_failures": self.parse_failures}
        single = [f for f in self.fields if f not in self.list_fields]
        if single:
            out["accuracy"] = {f: round(self.correct[f] / self.records, 3) for f in single}
        for f in self.fields:
            if f in self.list_fields:
                p, r, f1 = self._prf(f)
                out.setdefault("lists", {})[f] = {
                    "precision": round(p, 3), "recall": round(r, 3), "f1": round(f1, 3),
                    "exact_match": round(self.correct[f] / self.records, 3)}
        out["all_fields_correct"] = round(self.all_correct / self.records, 3)
        if self.trap_total:
            out["traps_wrongly_extracted"] = {k: f"{self.trap_extracted[k]}/{self.trap_total[k]}"
                                              for k in sorted(self.trap_total)}
        return out

    def per_record_fieldnames(self) -> list[str]:
        """Column order for the per-record metrics CSV (see per_record)."""
        names = [self.id_column or "id", "all_fields_correct", "parse_failure"]
        for f in self.fields:
            if f in self.list_fields:
                names += [f"tp_{f}", f"npred_{f}", f"ntrue_{f}", f"exact_{f}"]
            else:
                names.append(f"correct_{f}")
        for k in sorted(TRAP_FIELD):
            names += [f"trap_present_{k}", f"trap_leaked_{k}"]
        return names

    def aggregate_rows(self, min_records: int) -> list[dict]:
        """Summary numbers only, one row each, safe to leave the client.

        Any group smaller than `min_records` is left out: a percentage over a handful of
        records can give away individual answers (and even its size says something, e.g.
        how many patients have a family history of diabetes).
        """
        def row(metric, count, total):
            return {"metric": metric, "count": count, "total": total,
                    "fraction": round(count / total, 3) if total else ""}

        rows = []
        for f in self.fields:
            if f in self.list_fields:
                p, r, f1 = self._prf(f)
                rows += [row(f"precision:{f}", self.tp[f], self.n_pred[f]),
                         row(f"recall:{f}", self.tp[f], self.n_true[f]),
                         {"metric": f"f1:{f}", "count": "", "total": "", "fraction": round(f1, 3)},
                         row(f"exact_match:{f}", self.correct[f], self.records)]
            else:
                rows.append(row(f"accuracy:{f}", self.correct[f], self.records))
        rows.append(row("all_fields_correct", self.all_correct, self.records))
        rows.append(row("parse_failures", self.parse_failures, self.records))
        rows += [row(f"trap_wrongly_extracted:{k}", self.trap_extracted[k], self.trap_total[k])
                 for k in sorted(self.trap_total) if self.trap_total[k] >= min_records]
        return rows


def score(task: Task, preds: dict[str, dict], truth: dict[str, dict], split: str = "all") -> Score:
    """Compare predictions with the truth. `split` is "all", "dev" or "test" (see in_dev_split)."""
    fields = list(task.labels)
    list_fields = {f for f, spec in task.labels.items() if spec["type"] == "list"}
    s = Score(fields=fields, list_fields=list_fields, id_column=task.id_column)
    s.skipped_no_truth = sum(k not in truth for k in preds)
    preds = {k: v for k, v in preds.items() if k in truth}
    if split != "all":
        # A fixed split, so prompt changes are judged on records they were not tuned on.
        preds = {k: v for k, v in preds.items() if in_dev_split(k) == (split == "dev")}
    if not preds:
        raise SystemExit(f"No records to score: none of the labeled ids are in the truth file "
                         f"(id column: {task.id_column}, split: {split}).")

    for rid, p in preds.items():
        t = truth[rid]
        failed = bool(p.get("parse_error"))
        s.records += 1
        s.parse_failures += failed
        rec = {s.id_column or "id": rid, "parse_failure": int(bool(failed))}
        all_ok = True
        for f in fields:
            if f in list_fields:
                pl, tl = ([] if failed else as_list(p.get(f))), as_list(t.get(f))
                hits = match_lists(pl, tl)
                s.tp[f] += hits
                s.n_pred[f] += len(pl)
                s.n_true[f] += len(tl)
                ok = not failed and hits == len(pl) == len(tl)
                rec[f"tp_{f}"], rec[f"npred_{f}"], rec[f"ntrue_{f}"] = hits, len(pl), len(tl)
                rec[f"exact_{f}"] = int(ok)
            else:
                ok = not failed and norm(p.get(f)) == norm(t.get(f))
                rec[f"correct_{f}"] = int(ok)
            s.correct[f] += ok
            all_ok &= ok
            if not ok:
                s.errors.append((rid, f, t.get(f), "PARSE_FAIL" if failed else p.get(f)))
        rec["all_fields_correct"] = int(all_ok)
        s.all_correct += all_ok

        present = dict.fromkeys(TRAP_FIELD, 0)
        leaked = dict.fromkeys(TRAP_FIELD, 0)
        for trap in _traps(t.get("traps")):
            kind = trap.get("kind")
            f = TRAP_FIELD.get(kind)
            if f not in list_fields:
                continue
            subject = re.sub(r"\s*\(in the patient's [^)]*\)$", "", trap.get("text", ""))
            s.trap_total[kind] += 1
            was = (not failed) and any(names_match(x, subject) for x in as_list(p.get(f)))
            s.trap_extracted[kind] += was
            present[kind] += 1
            leaked[kind] += int(bool(was))
        for k in TRAP_FIELD:
            rec[f"trap_present_{k}"], rec[f"trap_leaked_{k}"] = present[k], leaked[k]
        s.per_record.append(rec)
    return s


def _traps(v) -> list[dict]:
    try:
        out = json.loads(v) if v else []
    except json.JSONDecodeError:
        return []
    return [x for x in out if isinstance(x, dict)] if isinstance(out, list) else []
