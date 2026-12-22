"""
Hugging Face transformers backend.

Slower than vLLM for batch labeling, but useful in two situations:
  - the model or hardware isn't supported by vLLM
  - the model is too big for the GPU and you want transformers/accelerate to place some
    layers on the GPU and the rest in CPU RAM (`device_map="auto"` with `max_memory`).
    During each forward pass the CPU-resident layers are moved to the GPU and back, so
    larger batches spread that transfer cost over more records.

`micro_batch_size=1` reproduces the common "loop over rows and call generate() on each"
pattern, which leaves the GPU mostly idle. It is kept here so the difference can be measured.

There is no constrained decoding here: the model is only *asked* for JSON, so expect some
parse failures (they are reported, not hidden).
"""

from __future__ import annotations

from .base import Generation


class HFBackend:
    def __init__(
        self,
        model_path: str,
        *,
        max_tokens: int = 256,
        micro_batch_size: int = 16,
        max_gpu_memory_gib: float | None = None,
        max_cpu_memory_gib: float | None = None,
        load_in_4bit: bool = False,
        enable_thinking: bool = False,
        **_ignored,
    ):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model_path)
        self.tok.padding_side = "left"  # decoder-only models must be left-padded for batched generation
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token

        max_memory = None
        if max_gpu_memory_gib is not None:
            # Anything that doesn't fit within the GPU budget is placed in CPU RAM.
            max_memory = {0: f"{max_gpu_memory_gib}GiB", "cpu": f"{max_cpu_memory_gib or 48}GiB"}
        # bfloat16 halves memory on a GPU; CPUs are generally faster (and better supported) in float32.
        dtype = torch.bfloat16 if torch.cuda.is_available() else torch.float32
        quantization_config = None
        if load_in_4bit:
            # Quantize the weights to 4 bits (NF4) while loading, with bitsandbytes. Needs a GPU and
            # `pip install bitsandbytes`. Note: vLLM dropped bitsandbytes support; use AWQ/GPTQ there.
            from transformers import BitsAndBytesConfig
            quantization_config = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                     bnb_4bit_compute_dtype=torch.bfloat16)
        self.model = AutoModelForCausalLM.from_pretrained(
            model_path, dtype=dtype, device_map="auto", max_memory=max_memory,
            quantization_config=quantization_config,
        )
        self.model.eval()
        self.max_tokens = max_tokens
        self.micro_batch_size = micro_batch_size
        self.enable_thinking = enable_thinking
        self.prompt_token_limit = None  # transformers has no fixed limit; very long prompts just use more memory

    def count_prompt_tokens(self, conversation: list[dict]) -> int:
        text = self.tok.apply_chat_template(conversation, tokenize=False, add_generation_prompt=True,
                                            enable_thinking=self.enable_thinking)
        return len(self.tok.encode(text, add_special_tokens=False))

    def generate(self, conversations: list[list[dict]], json_schema: dict | None) -> list[Generation]:
        results: list[Generation] = []
        for i in range(0, len(conversations), self.micro_batch_size):
            batch = conversations[i:i + self.micro_batch_size]
            prompts = [
                self.tok.apply_chat_template(c, tokenize=False, add_generation_prompt=True,
                                             enable_thinking=self.enable_thinking)
                for c in batch
            ]
            enc = self.tok(prompts, return_tensors="pt", padding=True).to(self.model.device)
            with self.torch.inference_mode():
                out = self.model.generate(**enc, max_new_tokens=self.max_tokens, do_sample=False,
                                          pad_token_id=self.tok.pad_token_id)
            new_tokens = out[:, enc["input_ids"].shape[1]:]
            for j, row in enumerate(new_tokens):
                n_out = int((row != self.tok.pad_token_id).sum())
                results.append(Generation(
                    text=self.tok.decode(row, skip_special_tokens=True),
                    prompt_tokens=int(enc["attention_mask"][j].sum()),
                    output_tokens=n_out,
                ))
        return results
