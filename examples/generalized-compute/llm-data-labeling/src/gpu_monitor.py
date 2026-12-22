"""Samples GPU memory in a background thread so we can report the peak during a run.

Note: this measures the whole device (all processes), the same number nvidia-smi shows.
vLLM reserves most of the GPU up front (see `gpu_memory_utilization`) and fills it with
KV cache, so for vLLM the peak mostly reflects that setting, not the model size.
"""

from __future__ import annotations

import threading
import time


class GPUMemoryMonitor:
    def __init__(self, device_index: int = 0, interval_s: float = 0.25):
        self.device_index = device_index
        self.interval_s = interval_s
        self.peak_mib = 0.0
        self.total_mib = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __enter__(self):
        try:
            import pynvml
            pynvml.nvmlInit()
            self._handle = pynvml.nvmlDeviceGetHandleByIndex(self.device_index)
            self.total_mib = pynvml.nvmlDeviceGetMemoryInfo(self._handle).total / 2**20
        except Exception:  # no GPU / no NVML: monitoring is optional
            self._handle = None
            return self
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _run(self):
        import pynvml
        while not self._stop.is_set():
            used = pynvml.nvmlDeviceGetMemoryInfo(self._handle).used / 2**20
            self.peak_mib = max(self.peak_mib, used)
            time.sleep(self.interval_s)

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread:
            self._thread.join()
