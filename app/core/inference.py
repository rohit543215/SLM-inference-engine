"""
Ollama-based inference wrapper.

Replaces llama-cpp-python with Ollama's REST API.
Ollama runs as a local service on http://localhost:11434.
"""

from __future__ import annotations

import time
import logging
from dataclasses import dataclass, field
from typing import Generator

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

OLLAMA_BASE_URL = "http://localhost:11434"


@dataclass
class InferenceResult:
    text: str
    model_name: str
    tokens_in: int
    tokens_out: int
    latency_ms: float
    tokens_per_second: float


@dataclass
class ModelStats:
    model_name: str
    loaded: bool
    model_path: str
    n_ctx: int
    n_threads: int
    n_gpu_layers: int
    total_requests: int = 0
    total_tokens_generated: int = 0
    avg_latency_ms: float = 0.0
    avg_tokens_per_second: float = 0.0
    _latency_history: list[float] = field(default_factory=list, repr=False)
    _tps_history: list[float] = field(default_factory=list, repr=False)

    def record(self, latency_ms: float, tokens_out: int) -> None:
        self.total_requests += 1
        self.total_tokens_generated += tokens_out
        self._latency_history.append(latency_ms)
        tps = (tokens_out / latency_ms * 1000) if latency_ms > 0 else 0
        self._tps_history.append(tps)
        self.avg_latency_ms = sum(self._latency_history) / len(self._latency_history)
        self.avg_tokens_per_second = sum(self._tps_history) / len(self._tps_history)


class OllamaModel:
    """
    Wraps Ollama's REST API to match the same interface as the old LlamaModel.
    model_name here is the Ollama model tag e.g. 'qwen2.5-coder:1.5b'
    """

    def __init__(self, model_name: str, ollama_tag: str) -> None:
        self.model_name = model_name
        self.ollama_tag = ollama_tag
        self.stats = ModelStats(
            model_name=model_name,
            loaded=True,
            model_path=f"ollama://{ollama_tag}",
            n_ctx=settings.n_ctx,
            n_threads=settings.n_threads,
            n_gpu_layers=settings.n_gpu_layers,
        )
        logger.info("Ollama model ready: %s (%s)", model_name, ollama_tag)

    def generate(
        self,
        prompt: str,
        max_tokens: int = 512,
        temperature: float = 0.2,
        top_p: float = 0.95,
        repeat_penalty: float = 1.1,
        stop: list[str] | None = None,
    ) -> InferenceResult:
        t0 = time.perf_counter()

        payload = {
            "model": self.ollama_tag,
            "prompt": prompt,
            "stream": False,
            "options": {
                "num_predict": max_tokens,
                "temperature": temperature,
                "top_p": top_p,
                "repeat_penalty": repeat_penalty,
                "num_ctx": settings.n_ctx,
                "num_thread": settings.n_threads,
            },
        }
        if stop:
            payload["options"]["stop"] = stop

        with httpx.Client(timeout=300) as client:
            resp = client.post(f"{OLLAMA_BASE_URL}/api/generate", json=payload)
            resp.raise_for_status()
            data = resp.json()

        latency_ms = (time.perf_counter() - t0) * 1000
        text = data.get("response", "").strip()
        tokens_in = data.get("prompt_eval_count", len(prompt.split()))
        tokens_out = data.get("eval_count", len(text.split()))
        tps = (tokens_out / latency_ms * 1000) if latency_ms > 0 else 0.0

        self.stats.record(latency_ms, tokens_out)
        logger.debug("[%s] %d in / %d out / %.1f ms / %.1f tok/s", self.model_name, tokens_in, tokens_out, latency_ms, tps)

        return InferenceResult(
            text=text, model_name=self.model_name,
            tokens_in=tokens_in, tokens_out=tokens_out,
            latency_ms=latency_ms, tokens_per_second=tps,
        )

    def generate_stream(
        self,
        prompt: str,
        max_tokens: int = 512,
        temperature: float = 0.2,
        top_p: float = 0.95,
        repeat_penalty: float = 1.1,
        stop: list[str] | None = None,
    ) -> Generator[str, None, None]:
        payload = {
            "model": self.ollama_tag,
            "prompt": prompt,
            "stream": True,
            "options": {
                "num_predict": max_tokens,
                "temperature": temperature,
                "top_p": top_p,
                "repeat_penalty": repeat_penalty,
                "num_ctx": settings.n_ctx,
                "num_thread": settings.n_threads,
            },
        }
        if stop:
            payload["options"]["stop"] = stop

        tokens_out = 0
        t0 = time.perf_counter()

        with httpx.Client(timeout=300) as client:
            with client.stream("POST", f"{OLLAMA_BASE_URL}/api/generate", json=payload) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    import json
                    chunk = json.loads(line)
                    token = chunk.get("response", "")
                    if token:
                        tokens_out += 1
                        yield token
                    if chunk.get("done"):
                        break

        latency_ms = (time.perf_counter() - t0) * 1000
        self.stats.record(latency_ms, tokens_out)

    def unload(self) -> None:
        self.stats.loaded = False
        logger.info("Ollama model %s unregistered.", self.model_name)


# Keep LlamaModel as an alias so existing imports don't break
LlamaModel = OllamaModel
