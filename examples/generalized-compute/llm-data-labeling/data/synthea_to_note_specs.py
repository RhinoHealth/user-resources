"""
Turn Synthea patient records into specifications for synthetic clinical notes.

Each spec describes one visit: what the note must say the patient currently has (conditions),
currently takes (medications) and had done at this visit (procedures). Those lists are the
answer key. Each spec also has one or two "traps": things the note mentions that must NOT be
extracted, such as a relative's condition or a medication the patient stopped.

generate_synthetic_notes.py then asks an LLM to write a note from each spec.

Synthea (https://synthetichealth.github.io/synthea/, Apache 2.0) generates realistic but
entirely synthetic patient records. To reproduce the records used here (Synthea 3.x jar):

    java -jar synthea-with-dependencies.jar -p 400 -s 20261216 -cs 20261216 -r 20261216 \\
        --exporter.baseDirectory=<dir> --exporter.csv.export=true --exporter.fhir.export=false \\
        --exporter.years_of_history=10 --generate.only_alive_patients=true

    python data/synthea_to_note_specs.py --synthea-csv <dir>/csv --out data/note_specs.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

import pandas as pd

# Procedures that are routine screening, questionnaires or paperwork rather than clinical
# procedures. A useful "procedures" field leaves these out, so the notes don't list them either.
ROUTINE_PROCEDURE = re.compile(
    r"screening|assessment|questionnaire|reconciliation|education|referral|consultation and report|"
    r"surveillance|counseling|evaluation of uterine fundal height|auscultation of the fetal heart|"
    r"review of|examination of gingivae|history and physical|notifications|patient-initiated|guidance",
    re.I,
)

# Conditions that are commonly brought up as negatives ("denies ...") or as a family history.
TRAP_CONDITIONS = [
    "Essential hypertension", "Type 2 diabetes mellitus", "Coronary arteriosclerosis",
    "Chronic obstructive lung disease", "Asthma", "Breast cancer", "Colon cancer",
    "Heart failure", "Stroke", "Chronic kidney disease", "Atrial fibrillation", "Hyperlipidemia",
]
RELATIVES = ["mother", "father", "brother", "sister", "maternal grandmother", "paternal grandfather"]
PLANNED_PROCEDURES = [
    "Colonoscopy", "Echocardiography", "Magnetic resonance imaging of knee", "Upper gastrointestinal endoscopy",
    "Computed tomography of chest", "Physical therapy", "Mammography", "Exercise stress test",
]
NOTE_TYPES = {
    "ambulatory": "outpatient clinic progress note", "outpatient": "outpatient clinic progress note",
    "wellness": "annual wellness visit note", "urgentcare": "urgent care visit note",
    "emergency": "emergency department note", "inpatient": "hospital discharge summary",
}
DENTAL = re.compile(r"dental|tooth|teeth|gingiv|calculus|fluoride", re.I)
MAX_ITEMS = {"conditions": 6, "medications": 6, "procedures": 4}


def strip_tag(description: str) -> str:
    """'Essential hypertension (disorder)' -> 'Essential hypertension'."""
    return re.sub(r"\s*\([^()]*\)\s*$", "", description).strip()


def medication_name(description: str) -> tuple[str, list[str]]:
    """Readable name and ingredient list from an RxNorm description.

    '24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet'
        -> ('metformin hydrochloride 500 mg', ['metformin hydrochloride'])
    """
    d = re.sub(r"\[[^\]]*\]", "", description)  # brand name in brackets
    if d.lstrip().startswith("{"):  # a pack of several products: name the distinct ingredients
        found = re.findall(r"\(?([A-Za-z][A-Za-z \-]*?)\s+\d[\d.]*\s*MG", d)
        ingredients = list(dict.fromkeys(" ".join(f.lower().split()) for f in found if "inert" not in f.lower()))
        return " / ".join(ingredients), ingredients
    d = re.sub(r"^(Abuse-Deterrent\s+)?(\d+(\.\d+)?\s+(HR|ML|ACTUAT|MG)\s+)", "", d.strip(), flags=re.I)
    names, ingredients = [], []
    for part in d.split(" / "):
        m = re.match(r"\s*(.*?)\s+(\d[\d.]*\s*(MG|ML|UNT|MCG|%|MEQ|ACTUAT)(/(ML|MG|HR|ACTUAT))?)", part, re.I)
        if m:
            ingredient = " ".join(m.group(1).lower().split())
            names.append(f"{ingredient} {m.group(2).lower()}")
        else:  # no strength given
            ingredient = " ".join(part.lower().split())
            names.append(ingredient)
        ingredients.append(ingredient)
    return " / ".join(names), ingredients


def active(df: pd.DataFrame, when: pd.Timestamp) -> pd.DataFrame:
    start = pd.to_datetime(df.START, utc=True)
    stop = pd.to_datetime(df.STOP, utc=True)
    return df[(start <= when) & (stop.isna() | (stop > when))]


def build_spec(rng: random.Random, enc: pd.Series, con, med, pro, alg) -> dict | None:
    when = pd.to_datetime(enc.START, utc=True)
    pid = enc.PATIENT
    p_con, p_med = con[con.PATIENT == pid], med[med.PATIENT == pid]

    conditions = sorted({strip_tag(d) for d in active(p_con, when).DESCRIPTION if d.endswith("(disorder)")})
    meds = {}
    for d in active(p_med, when).DESCRIPTION:
        name, ingredients = medication_name(d)
        meds[name] = ingredients
    procedures = sorted({strip_tag(d) for d in pro[pro.ENCOUNTER == enc.Id].DESCRIPTION
                         if not ROUTINE_PROCEDURE.search(d)})
    if not conditions:
        return None

    def cap(items, k):
        return sorted(rng.sample(items, k)) if len(items) > k else items

    conditions = cap(conditions, MAX_ITEMS["conditions"])
    med_names = cap(sorted(meds), MAX_ITEMS["medications"])
    procedures = cap(procedures, MAX_ITEMS["procedures"])

    # Traps: pick one or two kinds this patient's record can support.
    candidates = []
    resolved = sorted({strip_tag(d) for d in p_con[pd.to_datetime(p_con.STOP, utc=True) < when].DESCRIPTION
                       if d.endswith("(disorder)")} - set(conditions))
    if resolved:
        candidates.append(("resolved_condition", rng.choice(resolved)))
    stopped = sorted({medication_name(d)[0] for d in p_med[pd.to_datetime(p_med.STOP, utc=True) < when].DESCRIPTION}
                     - set(med_names))
    if stopped:
        candidates.append(("discontinued_medication", rng.choice(stopped)))
    drug_allergies = alg[(alg.PATIENT == pid) & (alg.CATEGORY == "medication")]
    if len(drug_allergies):
        candidates.append(("drug_allergy", strip_tag(drug_allergies.DESCRIPTION.iloc[0])))
    others = [c for c in TRAP_CONDITIONS if c not in conditions]
    candidates.append(("family_history", f"{rng.choice(others)} (in the patient's {rng.choice(RELATIVES)})"))
    candidates.append(("negated_condition", rng.choice(others)))
    candidates.append(("planned_procedure", rng.choice([p for p in PLANNED_PROCEDURES if p not in procedures])))
    traps = rng.sample(candidates, k=min(len(candidates), rng.choice([1, 2])))

    return {
        "note_id": None,  # assigned after sampling
        "visit_date": str(when.date()),
        "note_type": NOTE_TYPES[enc.ENCOUNTERCLASS],
        "visit_reason": strip_tag(enc.REASONDESCRIPTION) if isinstance(enc.REASONDESCRIPTION, str) else strip_tag(enc.DESCRIPTION),
        "conditions": conditions,
        "medications": [{"name": n, "ingredients": meds[n]} for n in med_names],
        "procedures": procedures,
        "traps": [{"kind": k, "text": t} for k, t in traps],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--synthea-csv", required=True, help="Synthea's csv/ output folder")
    ap.add_argument("--out", default="data/note_specs.jsonl")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    csv = Path(args.synthea_csv)
    enc = pd.read_csv(csv / "encounters.csv")
    con, med = pd.read_csv(csv / "conditions.csv"), pd.read_csv(csv / "medications.csv")
    pro, alg = pd.read_csv(csv / "procedures.csv"), pd.read_csv(csv / "allergies.csv")

    patients = pd.read_csv(csv / "patients.csv").set_index("Id")
    enc = enc[enc.ENCOUNTERCLASS.isin(NOTE_TYPES)]
    by_patient = {k: (con[con.PATIENT == k], med[med.PATIENT == k], alg[alg.PATIENT == k]) for k in enc.PATIENT.unique()}

    def richness(spec: dict) -> float:
        clinical_procs = [p for p in spec["procedures"] if not DENTAL.search(p)]
        return (min(len(spec["conditions"]), 4) + min(len(spec["medications"]), 4)
                + 2 * min(len(clinical_procs), 2) - 2 * (len(spec["procedures"]) - len(clinical_procs) > 0))

    # One visit per patient. Random visits are often nearly empty (a dental cleaning, a cold), so
    # look at up to 15 of the patient's visits and pick at random among the richest few.
    specs = []
    for pid, visits in enc.groupby("PATIENT"):
        p_con, p_med, p_alg = by_patient[pid]
        options = []
        for _, visit in visits.sample(n=min(15, len(visits)), random_state=rng.randrange(2**31)).iterrows():
            spec = build_spec(rng, visit, p_con, p_med, pro[pro.PATIENT == pid], p_alg)
            if spec:
                options.append(spec)
        if options:
            options.sort(key=richness, reverse=True)
            spec = rng.choice(options[:3])
            person = patients.loc[pid]
            birth, visit = pd.Timestamp(person.BIRTHDATE), pd.Timestamp(spec["visit_date"])
            spec["age"] = visit.year - birth.year - ((visit.month, visit.day) < (birth.month, birth.day))
            spec["sex"] = {"M": "man", "F": "woman"}[person.GENDER]
            specs.append(spec)
    rng.shuffle(specs)
    specs = specs[: args.n]
    for i, s in enumerate(specs):
        s["note_id"] = f"NOTE-{i:05d}"
    Path(args.out).write_text("".join(json.dumps(s) + "\n" for s in specs))
    print(f"wrote {len(specs)} note specs to {args.out}")


if __name__ == "__main__":
    main()
