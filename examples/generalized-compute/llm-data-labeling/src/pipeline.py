"""
Read records from a CSV, label them in batches, and write results as we go.

Records are streamed in chunks of `batch_size` rather than loaded all at once, and
each chunk's results are written before the next chunk starts. Memory use therefore
stays flat no matter how large the dataset is, and a crash part-way through keeps
everything labeled so far.
"""

from __future__ import annotations

import csv
import json
import time
from dataclasses import asdict, dataclass
from itertools import islice
from typing import Iterator

from .backends import Backend
from .labeler import Task

csv.field_size_limit(10**8)  # clinical notes can exceed the csv module's 128 KB default


@dataclass
class RunStats:
    records: int = 0
    parse_failures: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0

    @property
    def records_per_s(self) -> float:
        return self.records / self.seconds if self.seconds else 0.0

    @property
    def output_tokens_per_s(self) -> float:
        return self.output_tokens / self.seconds if self.seconds else 0.0

    def as_dict(self) -> dict:
        return {**asdict(self), "records_per_s": round(self.records_per_s, 3),
                "output_tokens_per_s": round(self.output_tokens_per_s, 1)}


def _chunks(rows: Iterator[dict], size: int) -> Iterator[list[dict]]:
    while chunk := list(islice(rows, size)):
        yield chunk


def _check_columns(rows: csv.DictReader, task: Task, in_path: str) -> None:
    # Fail now, with a clear message, rather than after the model has loaded.
    missing = [c for c in (task.id_column, task.text_column) if c not in (rows.fieldnames or [])]
    if missing:
        raise SystemExit(f"Column(s) {missing} named in task.yaml not found in {in_path}. "
                         f"Its columns are: {rows.fieldnames}")


def prompt_token_counts(task: Task, count, in_path: str, limit: int | None = None) -> list[int]:
    """The prompt length, in tokens, of every record. `count` maps a conversation to its token count."""
    with open(in_path, newline="") as fin:
        rows = csv.DictReader(fin)
        _check_columns(rows, task, in_path)
        if limit:
            rows = islice(rows, limit)
        return [count(task.messages(r[task.text_column] or "")) for r in rows]


def label_csv(task: Task, backend: Backend, in_path: str, out_path: str,
              batch_size: int = 256, limit: int | None = None, log=print) -> RunStats:
    schema = task.json_schema()
    label_cols = list(task.labels)
    evidence_cols = [f"evidence_{c}" for c in label_cols] if task.include_evidence else []
    out_cols = [task.id_column, *label_cols, *evidence_cols, "parse_error", "raw_output"]

    stats = RunStats()
    start = time.perf_counter()
    token_limit = getattr(backend, "prompt_token_limit", None)
    with open(in_path, newline="") as fin, open(out_path, "w", newline="") as fout:
        rows = csv.DictReader(fin)
        _check_columns(rows, task, in_path)
        if limit:
            rows = islice(rows, limit)
        writer = csv.DictWriter(fout, fieldnames=out_cols)
        writer.writeheader()

        for chunk in _chunks(rows, batch_size):
            convs = [task.messages(r[task.text_column] or "") for r in chunk]
            # A record too long for the engine's context would make it reject the whole batch.
            # Skip it and say why in its output row instead.
            too_long: dict[int, int] = {}
            if token_limit:
                for i, conv in enumerate(convs):
                    n = backend.count_prompt_tokens(conv)
                    if n > token_limit:
                        too_long[i] = n
            ok = [i for i in range(len(chunk)) if i not in too_long]
            gens = dict(zip(ok, backend.generate([convs[i] for i in ok], schema))) if ok else {}
            for i, row in enumerate(chunk):
                if i in too_long:
                    writer.writerow({task.id_column: row[task.id_column],
                                     "parse_error": f"too long: the prompt is {too_long[i]} tokens and "
                                                    f"max_model_len allows {token_limit}"})
                    stats.parse_failures += 1
                    continue
                gen = gens[i]
                labels, err = task.parse(gen.text)
                out = {task.id_column: row[task.id_column], "parse_error": err or ""}
                if labels:
                    # Lists are written as JSON, e.g. ["lisinopril 10 mg", "metformin"].
                    out.update({c: json.dumps(labels[c]) if isinstance(labels[c], list) else labels[c]
                                for c in label_cols})
                    out.update({f"evidence_{c}": labels.get("evidence", {}).get(c, "") for c in label_cols
                                if task.include_evidence})
                else:
                    out["raw_output"] = gen.text  # keep it so failures can be inspected
                    stats.parse_failures += 1
                writer.writerow(out)
                stats.prompt_tokens += gen.prompt_tokens
                stats.output_tokens += gen.output_tokens
            stats.records += len(chunk)
            fout.flush()
            stats.seconds = time.perf_counter() - start
            log(f"labeled {stats.records} records | {stats.records_per_s:.2f} rec/s | "
                f"parse failures: {stats.parse_failures}")

    stats.seconds = time.perf_counter() - start
    return stats
