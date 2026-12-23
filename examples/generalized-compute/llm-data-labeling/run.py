"""
Label a CSV of free-text records with an LLM.

Inside a Generalized Compute container no arguments are needed: the input, output and
model weights are found at their standard locations (see src/model_source.py).

Outside a container (e.g. testing on a GPU machine), pass them explicitly:

    python run.py --input data/notes.csv --output out/labels.csv \
                  --model models/Qwen3-4B-Instruct-2507

Engine options (--quantization, --cpu-offload-gb, ...) are passed to the backend.
Run with --help to see them all.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time
from pathlib import Path

from src.backends import make_backend
from src.evaluation import Score, read_by_id, score
from src.gpu_monitor import GPUMemoryMonitor
from src.labeler import Task
from src.model_source import ROOT, default_io_paths, find_model_dir
from src.pipeline import label_csv, prompt_token_counts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task", default=str(Path(__file__).parent / "task.yaml"))
    ap.add_argument("--input", default=None, help="CSV with the id and text columns named in the task file "
                    "(default: /input/dataset.csv or /input/0/dataset.csv)")
    ap.add_argument("--output", default=None, help="Where to write the labeled CSV "
                    "(default: the matching /output/... path)")
    ap.add_argument("--model", default=None, help="Directory containing the model weights "
                    "(default: $MODEL_PATH, else searched for under /model, /external_data, /input)")
    ap.add_argument("--backend", default="vllm", choices=["vllm", "transformers"])
    ap.add_argument("--no-evidence", action="store_true", help="Override task.yaml: don't ask for evidence quotes")
    ap.add_argument("--evidence-first", action="store_true",
                    help="Override task.yaml: write evidence quotes before the labels")
    ap.add_argument("--batch-size", type=int, default=256, help="Records sent to the engine per call")
    ap.add_argument("--limit", type=int, default=None, help="Only label the first N records")
    ap.add_argument("--metrics-out", default=None, help="Optional JSON file for run metrics")
    ap.add_argument("--count-tokens", action="store_true",
                    help="Don't label anything: report how long the prompts are, to choose --max-model-len. "
                         "Needs only the tokenizer (no GPU), and writes summary numbers only.")

    ev = ap.add_argument_group("accuracy on the client (optional; see the README)")
    ev.add_argument("--truth-input", type=int, default=None,
                    help="Index of the input dataset holding known answers, e.g. 1 for /input/1/dataset.csv. "
                         "After labeling, the run scores itself against it and writes only summary numbers.")
    ev.add_argument("--truth", default=None, help="Path to a CSV of known answers (instead of --truth-input)")
    ev.add_argument("--accuracy-output", default=None,
                    help="Where to write the summary numbers (default: /output/1/dataset.csv in a container, "
                         "else next to --output)")
    ev.add_argument("--eval-split", choices=["all", "dev", "test"], default="all",
                    help="Score only the dev or test part of the known answers (see evaluate.py)")
    ev.add_argument("--min-eval-records", type=int, default=20,
                    help="Don't report on fewer records than this: percentages over a handful of records can "
                         "give away individual answers")
    ev.add_argument("--federated-eval", action="store_true",
                    help="Also write a per-record metrics CSV (integer counts only, no labels or text) for "
                         "cross-site federated evaluation with the Rhino SDK; see guides/federated_evaluation.md")
    ev.add_argument("--federated-output", default=None,
                    help="Where to write the per-record federated metrics (default: /output/2/dataset.csv in a "
                         "container, else next to --output)")

    eng = ap.add_argument_group("engine options")
    eng.add_argument("--max-model-len", type=int, default=4096)
    eng.add_argument("--max-tokens", type=int, default=256, help="Upper bound on output tokens per record")
    eng.add_argument("--gpu-memory-utilization", type=float, default=0.90)
    eng.add_argument("--quantization", default=None, help="e.g. fp8 (quantize at load time); "
                     "pre-quantized checkpoints such as AWQ are detected automatically")
    eng.add_argument("--cpu-offload-gb", type=float, default=0, help="GB of weights to keep in CPU RAM")
    eng.add_argument("--max-num-seqs", type=int, default=None, help="Max sequences the engine runs at once")
    eng.add_argument("--no-guided", action="store_true", help="Disable JSON-schema-constrained output")
    eng.add_argument("--enforce-eager", action=argparse.BooleanOptionalAction,
                     default=os.environ.get("ENFORCE_EAGER", "0") == "1",
                     help="vLLM: skip torch.compile/CUDA graphs (faster startup, slower generation). "
                          "Defaults to on in the container image (ENFORCE_EAGER=1).")
    eng.add_argument("--kv-cache-dtype", default="auto",
                     help="vLLM: 'fp8' stores the KV cache in 8 bits, fitting ~2x more notes in flight")
    eng.add_argument("--enable-thinking", action="store_true",
                     help="Let reasoning models (e.g. Qwen3-8B) think before answering. Raise --max-tokens too.")
    eng.add_argument("--reasoning-parser", default=None,
                     help="vLLM reasoning parser (e.g. qwen3) so the JSON constraint applies after the thinking")

    hf = ap.add_argument_group("transformers backend options")
    hf.add_argument("--micro-batch-size", type=int, default=16, help="Records per generate() call (1 = row by row)")
    hf.add_argument("--max-gpu-memory-gib", type=float, default=None,
                    help="GPU memory budget for weights; layers that don't fit are kept in CPU RAM")
    hf.add_argument("--max-cpu-memory-gib", type=float, default=None)
    hf.add_argument("--load-in-4bit", action="store_true",
                    help="Quantize the weights to 4 bits while loading (bitsandbytes NF4; needs a GPU)")
    ap.add_argument("--allow-cpu", action="store_true",
                    help="If there's no GPU, run on the CPU instead of stopping. Only for testing the "
                         "container with a small model and a few records")

    # On FCP, the `run_params` JSON given when starting a code run is written to
    # /input/run_params.json. Its keys override the defaults above (use the option names with
    # underscores, e.g. {"max_model_len": 2048, "limit": 20}), so options can change from run
    # to run without rebuilding the image. Options given on the command line still win.
    run_params_path = ROOT / "input" / "run_params.json"
    if run_params_path.is_file():
        params = json.loads(run_params_path.read_text() or "{}")
        known = {a.dest for a in ap._actions}
        unknown = sorted(set(params) - known)
        if unknown:
            raise SystemExit(f"Unknown keys in run_params: {unknown}. Valid keys: {sorted(known - {'help'})}")
        ap.set_defaults(**params)
        print(f"run_params: {params}")
    args = ap.parse_args()

    # Client sites often have no internet access. Fail fast instead of hanging on a
    # download if the weights aren't where we expect them.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    # vLLM uses FlashInfer's sampler whenever it can find the `ninja` build tool, and that
    # sampler is compiled from source on first use. A fresh container would pay that compile
    # on every run (and needs a C++ compiler to do it). PyTorch's built-in sampler needs no
    # compilation and is just as fast for greedy (temperature 0) labeling.
    os.environ.setdefault("VLLM_USE_FLASHINFER_SAMPLER", "0")
    # vLLM needs an NVIDIA GPU. Without one, stop with an explanation, unless --allow-cpu is set
    # (testing the container on a laptop): then fall back to the transformers backend on the CPU.
    # That's fine for checking that everything is wired up with a small model, but far too slow
    # for real labeling, so on FCP a missing GPU should fail fast rather than crawl for hours.
    # Check through NVIDIA's management library (NVML), which doesn't start CUDA in this process.
    # A plain torch.cuda.is_available() would, and vLLM then can't start its engine process
    # ("Cannot re-initialize CUDA in forked subprocess"). Must be set before torch is imported.
    os.environ.setdefault("PYTORCH_NVML_BASED_CUDA_CHECK", "1")
    import torch
    if args.backend == "vllm" and not args.count_tokens and not torch.cuda.is_available():
        if not args.allow_cpu:
            raise SystemExit(
                "No NVIDIA GPU is visible in this container. On an FCP client, check that the client has a "
                "GPU and that the image sets NVIDIA_VISIBLE_DEVICES=all and NVIDIA_DRIVER_CAPABILITIES="
                "compute,utility (see the Dockerfile). To test on a machine without a GPU, add "
                '"allow_cpu": true to run_params (or --allow-cpu).')
        print("WARNING: no NVIDIA GPU found, so using the transformers backend on the CPU instead "
              "of vLLM (--allow-cpu). Use this only to test with a small model and a few records.")
        args.backend = "transformers"
    args.model = str(find_model_dir(args.model))
    default_in, default_out = default_io_paths()
    in_container_layout = args.output is None
    args.input = args.input or str(default_in)
    args.output = args.output or str(default_out)
    print(f"input: {args.input}\noutput: {args.output}\nmodel: {args.model}")

    task = Task.from_yaml(args.task)
    if args.no_evidence:
        task.include_evidence = False
    if args.evidence_first:
        task.evidence_first = True
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)

    if args.count_tokens:
        report_prompt_lengths(task, args)
        return

    # Known answers: read them now, so a problem with the file shows up before the model loads.
    truth = None
    if args.truth_input is not None:
        args.truth = str(ROOT / "input" / str(args.truth_input) / "dataset.csv")
    if args.truth:
        truth = read_by_id(args.truth, task.id_column, required=list(task.labels))
        out = Path(args.output)
        if args.accuracy_output is None:
            args.accuracy_output = str(ROOT / "output" / "1" / "dataset.csv") if in_container_layout \
                else str(out.with_name(f"{out.stem}_accuracy.csv"))
        if args.federated_output is None:
            args.federated_output = str(ROOT / "output" / "2" / "dataset.csv") if in_container_layout \
                else str(out.with_name(f"{out.stem}_federated.csv"))
        print(f"known answers: {args.truth} ({len(truth)} records)\naccuracy output: {args.accuracy_output}")
        if args.federated_eval:
            print(f"federated metrics output: {args.federated_output}")

    if args.backend == "vllm":
        backend_kwargs = dict(
            max_model_len=args.max_model_len, max_tokens=args.max_tokens,
            gpu_memory_utilization=args.gpu_memory_utilization, quantization=args.quantization,
            cpu_offload_gb=args.cpu_offload_gb, max_num_seqs=args.max_num_seqs, guided=not args.no_guided,
            enforce_eager=args.enforce_eager, enable_thinking=args.enable_thinking,
            reasoning_parser=args.reasoning_parser, kv_cache_dtype=args.kv_cache_dtype,
        )
    else:
        backend_kwargs = dict(
            max_tokens=args.max_tokens, micro_batch_size=args.micro_batch_size,
            max_gpu_memory_gib=args.max_gpu_memory_gib, max_cpu_memory_gib=args.max_cpu_memory_gib,
            load_in_4bit=args.load_in_4bit,
        )

    with GPUMemoryMonitor() as gpu:
        t0 = time.perf_counter()
        backend = make_backend(args.backend, args.model, **backend_kwargs)
        load_s = time.perf_counter() - t0
        print(f"model loaded in {load_s:.1f}s")
        stats = label_csv(task, backend, args.input, args.output, batch_size=args.batch_size, limit=args.limit)

    metrics = {"model": args.model, "model_load_s": round(load_s, 1), **stats.as_dict(),
               "gpu_peak_mib": round(gpu.peak_mib), "gpu_total_mib": round(gpu.total_mib),
               "include_evidence": task.include_evidence, "evidence_first": task.evidence_first,
               "engine": {k: v for k, v in vars(args).items() if k not in ("task", "input", "output", "metrics_out")}}
    print(json.dumps(metrics, indent=2))
    if args.metrics_out:
        Path(args.metrics_out).write_text(json.dumps(metrics, indent=2))

    if truth is not None:
        s = score(task, read_by_id(args.output, task.id_column), truth, split=args.eval_split)
        write_accuracy(args, s)
        if args.federated_eval:
            write_federated(args, s)


def report_prompt_lengths(task: Task, args: argparse.Namespace) -> None:
    """Measure every record's prompt length and write summary numbers, to choose --max-model-len.

    Only the tokenizer is loaded, so this is quick and needs no GPU. Like the accuracy report,
    the output holds summary numbers only, never anything about an individual record.
    """
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(args.model)

    def count(conversation: list[dict]) -> int:
        text = tok.apply_chat_template(conversation, tokenize=False, add_generation_prompt=True,
                                       enable_thinking=args.enable_thinking)
        return len(tok.encode(text, add_special_tokens=False))

    counts = sorted(prompt_token_counts(task, count, args.input, args.limit))
    if not counts:
        raise SystemExit(f"No records in {args.input}")
    pct = lambda q: counts[min(len(counts) - 1, int(q * len(counts)))]
    fits = args.max_model_len - 1  # vLLM needs room for at least one output token
    # The longest prompt plus the longest answer, rounded up to a multiple of 256.
    suggested = -(-(counts[-1] + args.max_tokens) // 256) * 256
    rows = [
        ("records", len(counts)),
        ("prompt_tokens_median", pct(0.5)),
        ("prompt_tokens_95th_percentile", pct(0.95)),
        ("prompt_tokens_max", counts[-1]),
        ("max_tokens", args.max_tokens),
        ("max_model_len", args.max_model_len),
        ("records_too_long_for_max_model_len", sum(c > fits for c in counts)),
        ("suggested_max_model_len", suggested),
    ]
    with open(args.output, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["metric", "value"])
        writer.writerows(rows)
    print("prompt lengths (tokens):")
    for name, value in rows:
        print(f"  {name}: {value}")


def write_accuracy(args: argparse.Namespace, s: Score) -> None:
    """Write summary accuracy numbers only, from an already-computed score.

    Nothing about individual records (ids, values, which ones were wrong) is printed or
    written, so the result can be looked at by people who can't see the data.
    """
    out = Path(args.accuracy_output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["metric", "count", "total", "fraction"])
        writer.writeheader()
        if s.records < args.min_eval_records:
            print(f"Accuracy not reported: only {s.records} labeled records have known answers, "
                  f"fewer than --min-eval-records ({args.min_eval_records}).")
            writer.writerow({"metric": "not_reported:too_few_records", "count": s.records,
                             "total": args.min_eval_records, "fraction": ""})
            return
        rows = s.aggregate_rows(args.min_eval_records)
        writer.writerows(rows)
    print("accuracy against the known answers:")
    for r in rows:
        counts = f"{r['count']}/{r['total']} " if r["total"] != "" else ""
        fraction = f"{r['fraction']:.1%}" if r["fraction"] != "" else "n/a"
        print(f"  {r['metric']}: {counts}({fraction})")


def write_federated(args: argparse.Namespace, s: Score) -> None:
    """Write one row of integer counts per record, for cross-site federated metrics.

    The columns are counts, never labels or text (see Score.per_record_fieldnames). They are
    meant to be aggregated across records and across sites by the Rhino SDK's federated metrics
    -- federated Mean of `all_fields_correct` for cross-site accuracy, federated Sum of the
    tp_/npred_/ntrue_ and trap_ columns for precision, recall, F1 and trap-leakage rates -- so
    only those aggregates ever leave the client. See guides/federated_evaluation.md.

    Like the summary report, this is skipped for fewer than --min-eval-records records, so a
    tiny site never emits per-record rows.
    """
    out = Path(args.federated_output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=s.per_record_fieldnames())
        writer.writeheader()
        if s.records < args.min_eval_records:
            print(f"Federated metrics not written: only {s.records} records, fewer than "
                  f"--min-eval-records ({args.min_eval_records}).")
            return
        writer.writerows(s.per_record)
    print(f"federated per-record metrics: {len(s.per_record)} rows ({len(s.per_record_fieldnames())} "
          f"count columns) -> {out}")


if __name__ == "__main__":
    main()
