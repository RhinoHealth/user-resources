from .base import Backend, Generation


def make_backend(name: str, model_path: str, **kwargs) -> Backend:
    if name == "vllm":
        from .vllm_backend import VLLMBackend
        return VLLMBackend(model_path, **kwargs)
    if name == "transformers":
        from .hf_backend import HFBackend
        return HFBackend(model_path, **kwargs)
    raise ValueError(f"unknown backend: {name}")
