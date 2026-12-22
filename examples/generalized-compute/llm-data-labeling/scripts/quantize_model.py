"""
Quantize a model's weights so a model too big for your GPU fits on it, or runs faster.

    pip install llmcompressor        # in a separate environment: it pins its own torch version
    python scripts/quantize_model.py --scheme awq --model models/medgemma-27b-text-it \
                                     --out models/medgemma-27b-text-it-AWQ

Two schemes:
- fp8  8-bit weights and activations (FP8_DYNAMIC), half the bf16 size. Needs no example
       data, takes minutes, and is usually as accurate as bf16. Runs fast on GPUs with FP8
       support (NVIDIA Ada, e.g. L4, and newer).
- awq  4-bit weights, 16-bit activations (W4A16), a quarter of the bf16 size. AWQ runs a few
       hundred example inputs through the model to find the weight channels that matter most
       for typical activations, and protects them before rounding every weight to 4 bits. The
       examples should look like your real inputs, so by default they are your notes wrapped
       in the same prompt run.py sends, from the "dev" split (records you don't report on).

The result is a normal model folder that vLLM loads directly (no flags needed). Use it like
any other folder under models/, e.g. set `ARG MODEL=medgemma-27b-text-it-AWQ` in the Dockerfile.

Memory: the bf16 weights (about 2 bytes per parameter: ~54 GB for a 27B model) are split
between the GPU, CPU RAM and, if needed, disk. For awq keep the GPU share small, because
calibration moves each layer onto the GPU in turn and needs room there. Measured with
MedGemma 27B on one 24 GB L4 and 62 GB of RAM:
    fp8:  2 minutes  (--max-gpu-memory-gib 20)                       -> 27 GB
    awq: 49 minutes  (--max-gpu-memory-gib 4 --max-cpu-memory-gib 30
                      --offload-folder offload_tmp)                   -> 16 GB

Quantized weights are a modified copy of the model, so its license still applies. MedGemma's
terms require modified files to be marked as modified; this script adds a note to NOTICE.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.evaluation import in_dev_split  # noqa: E402
from src.labeler import Task  # noqa: E402

csv.field_size_limit(10**8)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, help="Folder with the bf16 model")
    ap.add_argument("--out", required=True, help="Folder to write the quantized model to")
    ap.add_argument("--scheme", choices=["fp8", "awq"], required=True)
    ap.add_argument("--awq-symmetric", action="store_true",
                    help="awq: symmetric 4-bit (W4A16) instead of asymmetric (W4A16_ASYM)")
    ap.add_argument("--max-gpu-memory-gib", type=float, default=20,
                    help="GPU memory for the bf16 weights while quantizing. For awq keep this small: "
                         "calibration moves each layer to the GPU and needs room for it there.")
    ap.add_argument("--max-cpu-memory-gib", type=float, default=200,
                    help="CPU RAM for the bf16 weights; whatever doesn't fit goes to --offload-folder on disk")
    ap.add_argument("--offload-folder", default=None, help="Folder for weights that fit in neither")
    ap.add_argument("--task", default="task.yaml")
    ap.add_argument("--calibration-csv", default="data/notes.csv",
                    help="Records to calibrate on (only the dev split is used)")
    ap.add_argument("--num-samples", type=int, default=128)
    ap.add_argument("--max-seq-len", type=int, default=2048)
    args = ap.parse_args()

    from datasets import Dataset
    from llmcompressor import oneshot
    from llmcompressor.modifiers.quantization import QuantizationModifier
    from llmcompressor.modifiers.transform.awq import AWQModifier
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(args.model)
    # Split the bf16 weights between the GPU and CPU RAM, so the whole model needn't fit in either.
    model = AutoModelForCausalLM.from_pretrained(
        args.model, dtype="auto", device_map="auto", offload_folder=args.offload_folder,
        max_memory={0: f"{args.max_gpu_memory_gib}GiB", "cpu": f"{args.max_cpu_memory_gib}GiB"})

    # Only the language model is quantized. Multimodal models (e.g. MedGemma 4B) also have an image
    # encoder, whose layer sizes don't suit 4-bit groups and which text-only labeling never uses.
    ignore = ["lm_head", "re:.*vision_tower.*", "re:.*multi_modal_projector.*"]

    if args.scheme == "fp8":
        recipe = [QuantizationModifier(targets=["Linear"], scheme="FP8_DYNAMIC", ignore=ignore)]
        oneshot(model=model, recipe=recipe)
        description = "quantized to FP8 (FP8_DYNAMIC)"
    else:
        task = Task.from_yaml(args.task)
        rows = [r for r in csv.DictReader(open(args.calibration_csv)) if in_dev_split(r[task.id_column])]
        texts = [tok.apply_chat_template(task.messages(r[task.text_column]), tokenize=False,
                                         add_generation_prompt=True) for r in rows[: args.num_samples]]
        print(f"calibrating on {len(texts)} records")
        ds = Dataset.from_dict({"text": texts}).map(
            lambda x: tok(x["text"], max_length=args.max_seq_len, truncation=True, add_special_tokens=False),
            remove_columns=["text"])
        awq_kwargs = {}
        if any("vision_tower" in name for name, _ in model.named_modules()):
            # AWQ's built-in layer patterns (e.g. ".*v_proj$") would also match the image
            # encoder's layers. Use the same patterns, restricted to the language model.
            from llmcompressor.modifiers.transform.awq.mappings import AWQ_MAPPING_REGISTRY, AWQMapping

            def text_only(pattern: str) -> str:
                return "re:^(?!.*vision_tower)" + pattern[3:] if pattern.startswith("re:") else pattern
            awq_kwargs["mappings"] = [
                AWQMapping(text_only(m.smooth_layer), [text_only(b) for b in m.balance_layers])
                for m in AWQ_MAPPING_REGISTRY[model.config.architectures[0]]]
        recipe = [
            AWQModifier(duo_scaling="both", **awq_kwargs),
            QuantizationModifier(targets=["Linear"], scheme="W4A16" if args.awq_symmetric else "W4A16_ASYM",
                                 ignore=ignore),
        ]
        oneshot(model=model, dataset=ds, recipe=recipe, max_seq_length=args.max_seq_len,
                num_calibration_samples=len(texts))
        description = "quantized to 4 bits (AWQ W4A16)"

    model.save_pretrained(args.out, save_compressed=True)
    tok.save_pretrained(args.out)
    # Copy the other small settings files the model needs (e.g. a multimodal model's image
    # processor settings), without overwriting what was just saved.
    import shutil
    for f in Path(args.model).iterdir():
        if (f.is_file() and f.suffix in (".json", ".jinja", ".model", ".txt") and not f.name.endswith(".index.json")
                and not (Path(args.out) / f.name).exists()):
            shutil.copy2(f, args.out)

    notice = Path(args.model) / "NOTICE"
    if notice.exists():
        Path(args.out, "NOTICE").write_text(
            notice.read_text().rstrip() + f"\n\nThese weights were modified: {description} "
            f"from {Path(args.model).name}.\n")
    print(f"saved to {args.out}")


if __name__ == "__main__":
    main()
