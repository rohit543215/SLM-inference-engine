"""
FastAPI application — SLM Inference Engine (Minimal)
Only local Qwen model via Ollama.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.models_manager import model_manager

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load models on startup, unload on shutdown."""
    logger.info("Starting Qwen Inference Engine...")
    loaded = model_manager.load_all()
    if loaded:
        logger.info(f"Loaded models: {loaded}")
    else:
        logger.warning("No models loaded. Run: ollama pull qwen2.5-coder:1.5b")
    yield
    logger.info("Shutting down...")
    model_manager.unload_all()


# ── FastAPI App ──────────────────────────────────────────────────────────────

app = FastAPI(
    title="Qwen Inference Engine",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Schemas ──────────────────────────────────────────────────────────────────

class CompletionRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    max_tokens: int = Field(default=256, ge=1, le=4096)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    top_p: float = Field(default=0.95, ge=0.0, le=1.0)
    repeat_penalty: float = Field(default=1.1, ge=1.0, le=2.0)
    stream: bool = Field(default=False)


class CompletionResponse(BaseModel):
    text: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_ms: float
    tokens_per_second: float


# ── Helpers ──────────────────────────────────────────────────────────────────

def _get_model():
    """Get the first available model."""
    if model_manager.is_empty:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No model loaded. Please load a model first.",
        )
    return model_manager.get(model_manager.available_model_names[0])


# ── Inference Endpoint ──────────────────────────────────────────────────────

def _stream_generator(req: CompletionRequest):
    """Generate streaming tokens."""
    model = _get_model()
    
    try:
        for chunk in model.generate_stream(
            prompt=req.prompt,
            max_tokens=req.max_tokens,
            temperature=req.temperature,
            top_p=req.top_p,
            repeat_penalty=req.repeat_penalty,
        ):
            yield chunk
    except Exception as e:
        logger.error(f"Streaming error: {e}")
        yield f"Error: {str(e)}"


@app.post("/complete")
async def complete(req: CompletionRequest):
    """Generate a completion using Qwen."""
    
    # Handle streaming
    if req.stream:
        return StreamingResponse(
            _stream_generator(req),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )
    
    # Handle non-streaming
    try:
        model = _get_model()
        start = time.time()
        result = model.generate(
            prompt=req.prompt,
            max_tokens=req.max_tokens,
            temperature=req.temperature,
            top_p=req.top_p,
            repeat_penalty=req.repeat_penalty,
        )
        latency = (time.time() - start) * 1000
        
        return CompletionResponse(
            text=result.text,
            prompt_tokens=result.tokens_in,
            completion_tokens=result.tokens_out,
            total_tokens=result.tokens_in + result.tokens_out,
            latency_ms=round(latency, 2),
            tokens_per_second=round(result.tokens_per_second, 2),
        )
    
    except Exception as e:
        logger.error(f"Error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


# ── Health Check ─────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    """Simple health check."""
    return {
        "status": "ok",
        "models": model_manager.available_model_names,
    }


# ── Model Management ────────────────────────────────────────────────────────

@app.get("/models")
async def list_models():
    """List loaded models."""
    return {
        "models": model_manager.available_model_names,
        "count": len(model_manager.available_model_names),
    }


@app.post("/models/{name}/load")
async def load_model(name: str):
    """Load a model by name."""
    try:
        model_manager.load(name)
        return {"status": "loaded", "model": name}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/models/{name}")
async def unload_model(name: str):
    """Unload a model by name."""
    try:
        model_manager.unload(name)
        return {"status": "unloaded", "model": name}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── Root ────────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "service": "Qwen Inference Engine",
        "endpoints": {
            "POST /complete": "Generate completions (streaming supported)",
            "GET /health": "Health check",
            "GET /models": "List loaded models",
            "POST /models/{name}/load": "Load a model",
            "DELETE /models/{name}": "Unload a model",
        }
    }