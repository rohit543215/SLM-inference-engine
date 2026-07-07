"""
ModelManager — manages OllamaModel instances.
Checks Ollama service availability and registers configured models.
"""

from __future__ import annotations

import logging
import threading
from typing import Iterator

import httpx

from app.core.config import settings
from app.core.inference import OllamaModel, ModelStats

logger = logging.getLogger(__name__)

OLLAMA_BASE_URL = "http://localhost:11434"


def _ollama_available() -> bool:
    try:
        resp = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        return resp.status_code == 200
    except Exception:
        return False


def _get_ollama_models() -> list[str]:
    """Returns list of model tags currently available in Ollama."""
    try:
        resp = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        data = resp.json()
        return [m["name"] for m in data.get("models", [])]
    except Exception:
        return []


class ModelManager:
    def __init__(self) -> None:
        self._models: dict[str, OllamaModel] = {}
        self._lock = threading.Lock()

    def load_all(self) -> list[str]:
        if not _ollama_available():
            logger.error(
                "Ollama service not running! "
                "Start it by opening the Ollama app or running 'ollama serve'."
            )
            return []

        ollama_models = _get_ollama_models()
        logger.info("Ollama available models: %s", ollama_models)

        loaded = []
        for name, tag in settings.ollama_model_tags.items():
            # Check if any pulled model starts with the tag name
            matched = any(m.startswith(tag.split(":")[0]) for m in ollama_models)
            # Also try exact match
            exact = any(m == tag or m.startswith(tag) for m in ollama_models)
            if exact or matched:
                model = OllamaModel(model_name=name, ollama_tag=tag)
                with self._lock:
                    self._models[name] = model
                loaded.append(name)
                logger.info("Registered model: %s → %s", name, tag)
            else:
                logger.info(
                    "Skipping %s — not found in Ollama. Run: ollama pull %s", name, tag
                )

        if not loaded:
            logger.warning("No models loaded. Pull models with: ollama pull <model>")
        else:
            logger.info("Loaded models: %s", loaded)

        return loaded

    def load(self, model_name: str) -> None:
        tag = settings.ollama_model_tags.get(model_name)
        if tag is None:
            raise ValueError(f"Unknown model: {model_name!r}")
        model = OllamaModel(model_name=model_name, ollama_tag=tag)
        with self._lock:
            self._models[model_name] = model

    def unload(self, model_name: str) -> None:
        with self._lock:
            model = self._models.pop(model_name, None)
        if model:
            model.unload()
        else:
            logger.warning("Model %s not loaded.", model_name)

    def unload_all(self) -> None:
        with self._lock:
            for model in self._models.values():
                model.unload()
            self._models.clear()
        logger.info("All models unregistered.")

    def get(self, model_name: str) -> OllamaModel:
        with self._lock:
            model = self._models.get(model_name)
        if model is None:
            raise KeyError(f"Model '{model_name}' not loaded. Loaded: {self.available_model_names}")
        return model

    def __iter__(self) -> Iterator[OllamaModel]:
        with self._lock:
            return iter(list(self._models.values()))

    @property
    def available_model_names(self) -> list[str]:
        with self._lock:
            return list(self._models.keys())

    @property
    def is_empty(self) -> bool:
        return len(self._models) == 0

    def get_all_stats(self) -> list[ModelStats]:
        with self._lock:
            return [m.stats for m in self._models.values()]

    def get_stats(self, model_name: str) -> ModelStats:
        return self.get(model_name).stats


model_manager = ModelManager()
