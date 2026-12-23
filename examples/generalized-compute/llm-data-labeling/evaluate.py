"""
Compare predicted labels with the ground truth.

    python evaluate.py --pred out/labels.csv --truth data/ground_truth.csv

Prints per-field accuracy overall and on each "trap" subset (the cases designed to
trip up labelers), plus the parse-failure count. Unparseable records count as wrong.

The truth file is a CSV with the id column named in task.yaml and one column per label,
named like the labels. Leave a cell empty for null. Text must match exactly ("present" is
not "Present"); numbers match by value ("51" equals "51.0"). Only records that appear in both
files are scored.

This needs both files on one machine. When the data can only be seen on an FCP client,
run.py can score its own output there instead: see --truth-input in run.py.
"""

from __future__ import annotations

import argparse
import json

from src.evaluation import read_by_id, score
from src.labeler import Task


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--task", default="task.yaml")
    ap.add_argument("--json-out", default=None, help="Also save the results, plus every wrong answer, as JSON")
    ap.add_argument("--split", choices=["all", "dev", "test"], default="all",
                    help="dev = about 1 in 3 records (use it to tune prompts); test = the rest (report these numbers)")
    args = ap.parse_args()

    task = Task.from_yaml(args.task)
    truth = read_by_id(args.truth, task.id_column, required=list(task.labels))
    preds = read_by_id(args.pred, task.id_column)
    s = score(task, preds, truth, split=args.split)
    print(json.dumps(s.summary(), indent=2))
    if args.json_out:
        with open(args.json_out, "w") as f:
            json.dump({**s.summary(), "errors": s.errors}, f, indent=2)


if __name__ == "__main__":
    main()
