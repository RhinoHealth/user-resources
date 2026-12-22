"""
vLLM backend: the recommended engine for batch labeling on a GPU.

Why vLLM rather than a `model.generate()` loop in transformers:
  - continuous batching: it keeps the GPU full by adding new records as others finish
  - paged KV cache: far less memory wasted per sequence, so many more fit at once
  - prefix caching: the shared instructions at the start of every prompt are computed once
  - structured outputs: output can be forced to match a JSON schema, so it always parses
"""

from __future__ import annotations

from .base import Generation


class VLLMBackend:
    def __init__(
        self,
        model_path: str,
        *,
        max_model_len: int = 4096,
        max_tokens: int = 256,
        gpu_memory_utilization: float = 0.90,
        quantization: str | None = None,
        cpu_offload_gb: float = 0,
        max_num_seqs: int | None = None,
        enable_thinking: bool = False,
        reasoning_parser: str | None = None,
        guided: bool = True,
        **engine_kwargs,
    ):
        from vllm import LLM  # imported lazily so other backends work without vLLM installed

        if reasoning_parser:
            # Lets a reasoning model think freely and applies the JSON constraint only
            # to the answer that follows the thinking.
            engine_kwargs["reasoning_parser"] = reasoning_parser
        kwargs = dict(
            model=model_path,
            max_model_len=max_model_len,
            gpu_memory_utilization=gpu_memory_utilization,
            quantization=quantization,
            cpu_offload_gb=cpu_offload_gb,
            **engine_kwargs,
        )
        if max_num_seqs:
            kwargs["max_num_seqs"] = max_num_seqs
        self.llm = LLM(**kwargs)
        self.max_tokens = max_tokens
        self.guided = guided
        # Qwen3 "hybrid" models think out loud before answering unless told not to.
        # For labeling that is wasted time and tokens. Templates that don't use this
        # variable simply ignore it.
        self.chat_template_kwargs = {"enable_thinking": enable_thinking}
        # vLLM rejects a prompt that leaves no room for output, and the error would stop the
        # whole batch. The pipeline uses this limit to skip such records instead.
        self.prompt_token_limit = max_model_len - 1
        self.tokenizer = self.llm.get_tokenizer()

    def count_prompt_tokens(self, conversation: list[dict]) -> int:
        text = self.tokenizer.apply_chat_template(
            conversation, tokenize=False, add_generation_prompt=True, **self.chat_template_kwargs
        )
        return len(self.tokenizer.encode(text, add_special_tokens=False))

    def generate(self, conversations: list[list[dict]], json_schema: dict | None) -> list[Generation]:
        from vllm import SamplingParams
        from vllm.sampling_params import StructuredOutputsParams

        params = SamplingParams(
            temperature=0,  # labeling should be deterministic
            max_tokens=self.max_tokens,
            structured_outputs=StructuredOutputsParams(json=json_schema) if (self.guided and json_schema) else None,
        )
        # One call with the whole batch. vLLM schedules it on the GPU itself; calling
        # generate() once per record would throw away nearly all of its speed.
        outputs = self.llm.chat(
            conversations, params, chat_template_kwargs=self.chat_template_kwargs, use_tqdm=False
        )
        return [
            Generation(
                text=o.outputs[0].text,
                prompt_tokens=len(o.prompt_token_ids or []),
                output_tokens=len(o.outputs[0].token_ids),
            )
            for o in outputs
        ]
