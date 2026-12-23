"""
Write synthetic clinical notes from Synthea-based specs, with a known answer key.

How it works
------------
1. synthea_to_note_specs.py picks one visit per synthetic Synthea patient and lists what the
   note must say: the patient's current conditions and medications, and the procedures done at
   that visit. Those lists are the answer key. Each spec also has one or two "traps", things the
   note mentions that must NOT be extracted: a condition in a relative, a resolved condition, a
   stopped medication, a drug allergy, a condition the patient denies, or a procedure that is
   only planned.
2. An LLM writes a note that states exactly those facts, using the given names, and no other
   diagnoses, medications or procedures.
3. Two rounds of checks reject notes that don't match their spec, and rejected notes are
   rewritten:
     a. string checks: every item and trap is named in the text
     b. the same model answers narrow yes/no questions about the note
        (e.g. "Does the note say the patient currently takes lisinopril?")

No real patient data is used. Synthea's records are synthetic, and names are invented.

Usage
-----
    python data/generate_synthetic_notes.py --model <path-to-phi-4> --quantization fp8

We deliberately use a different model family (Microsoft Phi) to write the notes than the
ones used for labeling (Qwen and Gemma), so neither is graded on text written in its own style.

Outputs (in --out-dir, default: data/):
    notes.csv         note_id, note_text                                  <- the dataset to label
    ground_truth.csv  note_id, conditions, medications, procedures, traps <- the answers (JSON lists)
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from pathlib import Path

STYLES = [
    "terse, heavily abbreviated (e.g. 'pt', 'hx', 'c/o', 'w/'), but write the listed names in full",
    "fully written-out prose paragraphs",
    "SOAP format with Subjective/Objective/Assessment/Plan headings",
    "bulleted lists under section headings",
]
# Fictional names; combined at random so notes don't all say "John Doe".
FIRST_NAMES = {
    "woman": ["Maria", "Aisha", "Fatima", "Linda", "Grace", "Priya", "Mei", "Elena", "Nadia", "Rosa"],
    "man": ["James", "Wei", "Robert", "Carlos", "Dmitri", "Kwame", "Thomas", "Samuel", "Hiroshi", "Patrick"],
}
LAST_NAMES = ["Alvarez", "Brennan", "Chen", "Okafor", "Lindqvist", "Patel", "Moreau", "Kowalski", "Nguyen",
              "Haddad", "Fischer", "Tanaka", "Osei", "Romero", "Sullivan", "Ivanova", "Mbeki", "Larsen"]

TRAP_INSTRUCTIONS = {
    "resolved_condition": "Mention a past history of {x} that has fully resolved; it is NOT a current problem.",
    "discontinued_medication": "Mention that the patient used to take {x} but it was stopped; they no longer take it.",
    "drug_allergy": "Mention that the patient is allergic to {x}; they do not take it.",
    "family_history": "Mention this family history: {x}. The patient does NOT have it.",
    "negated_condition": "State explicitly that the patient does NOT have {x} (e.g. 'denies', 'no history of').",
    "planned_procedure": "Mention that {x} is recommended or scheduled for a later date; it was NOT done at this visit.",
}


def norm(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9/.%]+", " ", text.lower()).split())


def trap_subject(trap: dict) -> str:
    """The condition, drug or procedure a trap is about, without the relative."""
    return re.sub(r"\s*\(in the patient's [^)]*\)$", "", trap["text"])


def build_prompt(spec: dict, rng: random.Random) -> list[dict]:
    rules = []
    if spec["conditions"]:
        rules.append("The patient's CURRENT conditions are exactly these; name each one using these words: "
                     + "; ".join(spec["conditions"]) + ".")
    if spec["medications"]:
        rules.append("The patient CURRENTLY takes exactly these medications; name each one (with its dose if you like): "
                     + "; ".join(m["name"] for m in spec["medications"]) + ".")
    else:
        rules.append("The patient takes no medications.")
    if spec["procedures"]:
        rules.append("These procedures were PERFORMED at this visit; name each one using these words: "
                     + "; ".join(spec["procedures"]) + ".")
    else:
        rules.append("No procedures were performed at this visit.")
    rules += [TRAP_INSTRUCTIONS[t["kind"]].format(x=t["text"]) for t in spec["traps"]]
    rules.append("Do NOT mention, diagnose, suggest or recommend any other conditions, medications (including "
                 "over-the-counter drugs) or procedures. You may include symptoms, vital signs, examination findings, "
                 "social history and follow-up plans.")
    if rng.random() < 0.5:
        # Otherwise many notes list the answers under one heading, which makes extraction too easy.
        rules.append("Do not put the conditions, or the medications, together in one list or under one heading: "
                     "mention them where a clinician naturally would, spread across the history, assessment and plan.")
    name = f"{rng.choice(FIRST_NAMES[spec['sex']])} {rng.choice(LAST_NAMES)}"
    author = f"Dr. {rng.choice(FIRST_NAMES['woman'] + FIRST_NAMES['man'])} {rng.choice(LAST_NAMES)}"
    rule_text = "\n".join(f"- {r}" for r in rules)
    return [
        {"role": "system", "content": "You write realistic but entirely fictional clinical documentation for software testing."},
        {"role": "user", "content": (
            f"Write a {spec['note_type']} for a {spec['age']}-year-old {spec['sex']}. "
            f"Reason for the visit: {spec['visit_reason']}.\n"
            f"Style: {rng.choice(STYLES)}.\n"
            "Length: 150-400 words.\n"
            f"Patient name: {name}. Author: {author}. Date of visit: {spec['visit_date']} "
            "(any other dates must be consistent with it).\n"
            "Output only the note text, with no preamble.\n\n"
            f"The note MUST satisfy all of these rules:\n{rule_text}"
        )},
    ]


def check_note(spec: dict, text: str) -> list[str]:
    """Cheap string checks. Returns a list of problems (empty = passed)."""
    low = norm(text)
    problems = [f"missing condition: {c}" for c in spec["conditions"] if norm(c) not in low]
    problems += [f"missing medication: {i}" for m in spec["medications"] for i in m["ingredients"] if norm(i) not in low]
    problems += [f"missing procedure: {p}" for p in spec["procedures"] if norm(p) not in low]
    problems += [f"missing trap: {t['text']}" for t in spec["traps"]
                 if norm(trap_subject(t).split(" / ")[0].split(" ")[0]) not in low]
    return problems


def verification_questions(spec: dict) -> list[tuple[str, str]]:
    """Narrow yes/no questions, and the answer the spec requires, used to double-check a note."""
    q = []
    q += [(f"Does the note say the patient currently has {c}?", "yes") for c in spec["conditions"]]
    q += [(f"Does the note say the patient currently takes {' and '.join(m['ingredients'])}?", "yes")
          for m in spec["medications"]]
    q += [(f"According to the note, was {p} performed at this visit?", "yes") for p in spec["procedures"]]
    for t in spec["traps"]:
        x = trap_subject(t)
        if t["kind"] in ("resolved_condition", "family_history", "negated_condition"):
            q.append((f"Does the note say the patient (not a family member) currently has {x}?", "no"))
        elif t["kind"] in ("discontinued_medication", "drug_allergy"):
            q.append((f"Does the note say the patient currently takes {x}?", "no"))
        elif t["kind"] == "planned_procedure":
            q.append((f"According to the note, was {x} performed at this visit?", "no"))
    listed = ", ".join(m["name"] for m in spec["medications"]) or "none"
    q.append((f"Does the note say the patient currently takes any medication other than these: {listed}?", "no"))
    conditions = ", ".join(spec["conditions"])
    q.append((f"Does the note diagnose the patient with any condition other than these: {conditions}? "
              "Symptoms and examination findings don't count.", "no"))
    return q


def verify_notes(llm, specs: list[dict], texts: dict[str, str], log: list | None = None) -> set[str]:
    """Returns the note_ids whose verification answers all match the spec."""
    from vllm import SamplingParams
    from vllm.sampling_params import StructuredOutputsParams

    # Constrain the answer to exactly "yes" or "no" so there is nothing to parse.
    params = SamplingParams(temperature=0, max_tokens=3,
                            structured_outputs=StructuredOutputsParams(choice=["yes", "no"]))
    jobs = [(s["note_id"], question, expected) for s in specs for question, expected in verification_questions(s)]
    convs = [[
        {"role": "system", "content": "You answer questions about a clinical note with 'yes' or 'no'. "
                                      "Questions are about the patient only, not family members or other people."},
        {"role": "user", "content": f"Clinical note:\n\"\"\"\n{texts[nid]}\n\"\"\"\n\nQuestion: {question}"},
    ] for nid, question, _ in jobs]
    outputs = llm.chat(convs, params, use_tqdm=False)
    failed = set()
    for (nid, question, expected), out in zip(jobs, outputs):
        answer = out.outputs[0].text.strip()
        if answer != expected:
            failed.add(nid)
            if log is not None:
                log.append((nid, question, expected, answer))
    return {s["note_id"] for s in specs} - failed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, help="Local path or HF id of the generator model")
    ap.add_argument("--specs", default=str(Path(__file__).parent / "note_specs.jsonl"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--max-retries", type=int, default=4)
    ap.add_argument("--out-dir", default=str(Path(__file__).parent))
    ap.add_argument("--max-model-len", type=int, default=4096)
    ap.add_argument("--quantization", default=None,
                    help="e.g. 'fp8' to quantize bf16 weights at load time (halves weight memory)")
    ap.add_argument("--log", default=None, help="Optional JSON file listing every failed check")
    args = ap.parse_args()

    from vllm import LLM, SamplingParams  # imported here so --help works without a GPU

    rng = random.Random(args.seed)
    specs = [json.loads(line) for line in open(args.specs)]

    llm = LLM(model=args.model, max_model_len=args.max_model_len, gpu_memory_utilization=0.90,
              seed=args.seed, quantization=args.quantization)
    params = SamplingParams(temperature=0.9, top_p=0.95, max_tokens=900)

    accepted: dict[str, str] = {}
    failures: list = []
    pending = specs
    for attempt in range(1, args.max_retries + 2):
        if not pending:
            break
        # All pending notes go to vLLM in ONE call; it batches them on the GPU.
        outputs = llm.chat([build_prompt(s, rng) for s in pending], params)
        # Stage 1: cheap string checks.
        candidates, texts = [], {}
        for spec, out in zip(pending, outputs):
            texts[spec["note_id"]] = out.outputs[0].text.strip()
            problems = check_note(spec, texts[spec["note_id"]])
            failures += [(attempt, spec["note_id"], p) for p in problems]
            if not problems:
                candidates.append(spec)
        # Stage 2: LLM yes/no verification.
        log: list = []
        verified = verify_notes(llm, candidates, texts, log)
        failures += [(attempt, nid, f"{q} expected {e}, got {a}") for nid, q, e, a in log]
        for nid in verified:
            accepted[nid] = texts[nid]
        print(f"attempt {attempt}: {len(candidates)}/{len(pending)} passed string checks, "
              f"{len(verified)} passed verification")
        pending = [s for s in pending if s["note_id"] not in verified]

    if pending:
        print(f"dropping {len(pending)} notes that never passed checks")
    if args.log:
        Path(args.log).write_text(json.dumps(failures, indent=1))

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    kept = [s for s in specs if s["note_id"] in accepted]
    with open(out / "notes.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["note_id", "note_text"])
        for s in kept:
            w.writerow([s["note_id"], accepted[s["note_id"]]])
    with open(out / "ground_truth.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["note_id", "conditions", "medications", "procedures", "traps"])
        for s in kept:
            w.writerow([s["note_id"], json.dumps(s["conditions"]),
                        json.dumps([m["name"] for m in s["medications"]]),
                        json.dumps(s["procedures"]), json.dumps(s["traps"])])
    print(f"wrote {len(kept)} notes to {out}")


if __name__ == "__main__":
    main()
