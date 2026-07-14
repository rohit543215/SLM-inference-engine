"""
FastAPI application — Dynamic SLM Inference Engine
Automatically loads all available Ollama models.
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
    """Load all available models on startup, unload on shutdown."""
    logger.info("🚀 Starting Dynamic SLM Inference Engine...")
    logger.info(f"📝 Concise mode: {'ON' if settings.concise_mode_enabled else 'OFF'}")
    
    # Auto-load all models available in Ollama
    loaded = model_manager.load_all()
    
    if loaded:
        logger.info(f"✅ Loaded models: {loaded}")
        logger.info(f"💡 Default model: {loaded[0]}")
    else:
        logger.warning("⚠️ No models loaded. Pull a model with: ollama pull <model>")
    
    yield
    logger.info("👋 Shutting down...")
    model_manager.unload_all()


# ── FastAPI App ──────────────────────────────────────────────────────────────

app = FastAPI(
    title="Dynamic SLM Inference Engine",
    description="Auto-detects and loads all available Ollama models",
    version="3.0.0",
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
    prompt: str = Field(..., min_length=1, description="Input prompt text")
    model: Optional[str] = Field(default=None, description="Model name (optional, uses default if not specified)")
    max_tokens: int = Field(default=256, ge=1, le=4096, description="Maximum tokens to generate")
    temperature: float = Field(default=0.2, ge=0.0, le=2.0, description="Sampling temperature")
    top_p: float = Field(default=0.95, ge=0.0, le=1.0, description="Nucleus sampling parameter")
    repeat_penalty: float = Field(default=1.1, ge=1.0, le=2.0, description="Penalty for repeated tokens")
    stream: bool = Field(default=False, description="Enable streaming response")
    concise: Optional[bool] = Field(default=None, description="If True, ask model to be concise (overrides global setting)")
    system_prompt: Optional[str] = Field(default=None, description="Custom system prompt (overrides everything)")


class CompletionResponse(BaseModel):
    text: str
    model: str
    model_tag: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_ms: float
    tokens_per_second: float
    concise_mode: bool = Field(default=False, description="Whether concise mode was used")


# ── Helpers ──────────────────────────────────────────────────────────────────

def _prepare_prompt_with_instruction(req: CompletionRequest) -> tuple[str, bool]:
    """Prepare the prompt with system instruction if concise mode is enabled."""
    
    # If custom system prompt is provided, use it
    if req.system_prompt:
        return f"{req.system_prompt}\n\n{req.prompt}", False
    
    # Check if concise mode should be used
    use_concise = req.concise if req.concise is not None else settings.concise_mode_enabled
    
    if use_concise:
        concise_prompt = (
            f"{settings.concise_system_prompt}\n\n"
            f"User request: {req.prompt}"
        )
        logger.info(f"📝 Concise mode ENABLED for this request")
        return concise_prompt, True
    else:
        detailed_prompt = (
            f"{settings.detailed_system_prompt}\n\n"
            f"User request: {req.prompt}"
        )
        logger.info(f"📝 Concise mode DISABLED for this request")
        return detailed_prompt, False


def _get_model(model_identifier: Optional[str] = None):
    """Get a specific model or the first available one."""
    if model_manager.is_empty:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No model loaded. Please load a model first.",
        )
    
    if model_identifier:
        try:
            return model_manager.get(model_identifier)
        except KeyError as e:
            available = ", ".join(model_manager.available_model_names)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Model '{model_identifier}' not found. Available: {available}",
            )
    
    # Default to first available model
    default_model = model_manager.available_model_names[0]
    logger.info(f"Using default model: {default_model}")
    return model_manager.get(default_model)


def _stream_generator(req: CompletionRequest, model, model_alias: str, model_tag: str):
    """Generate streaming tokens."""
    try:
        # Prepare prompt with instruction
        enhanced_prompt,use_concise = _prepare_prompt_with_instruction(req)
        
        # Send model info first
        yield f"data: {model_alias}\n\n"
        
        # Adjust max_tokens if concise mode
        max_tokens = req.max_tokens
        if use_concise and max_tokens > settings.concise_max_tokens:
            max_tokens = settings.concise_max_tokens
            logger.info(f"📝 Limiting tokens to {max_tokens} (concise mode)")
        
        for chunk in model.generate_stream(
            prompt=enhanced_prompt,
            max_tokens=max_tokens,
            temperature=req.temperature,
            top_p=req.top_p,
            repeat_penalty=req.repeat_penalty,
        ):
            yield chunk
    except Exception as e:
        logger.error(f"Streaming error: {e}")
        yield f"Error: {str(e)}"


# ── Inference Endpoint ──────────────────────────────────────────────────────

@app.post("/complete", response_model=CompletionResponse)
async def complete(req: CompletionRequest):
    """Generate a completion using the specified model."""
    
    # Get the requested model
    try:
        model = _get_model(req.model)
        model_alias = req.model if req.model else model_manager.available_model_names[0]
        model_tag = model_manager.get_model_tag(model_alias)
    except HTTPException as e:
        raise e
    
    # Prepare prompt with instruction
    enhanced_prompt,use_concise = _prepare_prompt_with_instruction(req)
    
    
    # Adjust max_tokens if concise mode
    max_tokens = req.max_tokens
    if use_concise and max_tokens > settings.concise_max_tokens:
        max_tokens = settings.concise_max_tokens
        logger.info(f"📝 Limiting tokens to {max_tokens} (concise mode)")
    
    # Handle streaming
    if req.stream:
        return StreamingResponse(
            _stream_generator(req, model, model_alias, model_tag),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )
    
    # Handle non-streaming
    try:
        start = time.time()
        result = model.generate(
            prompt=enhanced_prompt,
            max_tokens=max_tokens,
            temperature=req.temperature,
            top_p=req.top_p,
            repeat_penalty=req.repeat_penalty,
        )
        latency = (time.time() - start) * 1000
        
        return CompletionResponse(
            text=result.text,
            model=model_alias,
            model_tag=model_tag,
            prompt_tokens=result.tokens_in,
            completion_tokens=result.tokens_out,
            total_tokens=result.tokens_in + result.tokens_out,
            latency_ms=round(latency, 2),
            tokens_per_second=round(result.tokens_per_second, 2),
            concise_mode=use_concise,
        )
    
    except Exception as e:
        logger.error(f"Error generating completion: {e}")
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
        "model_tags": model_manager.available_model_tags,
        "default_model": model_manager.available_model_names[0] if not model_manager.is_empty else None,
        "is_ready": not model_manager.is_empty,
        "total_models": len(model_manager.available_model_names),
        "concise_mode": settings.concise_mode_enabled,
        "concise_max_tokens": settings.concise_max_tokens,
    }


# ── Model Management ────────────────────────────────────────────────────────

@app.get("/models")
async def list_models():
    """List all loaded models."""
    return {
        "models": model_manager.available_model_names,
        "model_tags": model_manager.available_model_tags,
        "count": len(model_manager.available_model_names),
        "default": model_manager.available_model_names[0] if not model_manager.is_empty else None,
    }


@app.post("/models/refresh")
async def refresh_models():
    """Refresh the model list - reload all available models."""
    try:
        loaded = model_manager.refresh()
        return {
            "status": "success",
            "message": f"Refreshed models. Loaded: {loaded}",
            "models": model_manager.available_model_names,
            "count": len(loaded),
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to refresh models: {str(e)}",
        )


@app.post("/models/{name}/load")
async def load_model(name: str):
    """Load a model by name."""
    try:
        model_manager.load(name)
        return {
            "status": "success",
            "message": f"Model '{name}' loaded successfully",
            "models": model_manager.available_model_names,
            "count": len(model_manager.available_model_names),
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to load model: {str(e)}",
        )


@app.delete("/models/{name}")
async def unload_model(name: str):
    """Unload a model by name."""
    try:
        if name not in model_manager.available_model_names:
            raise KeyError(f"Model '{name}' not loaded")
        
        # Prevent unloading if it's the only model
        if len(model_manager.available_model_names) == 1:
            raise ValueError("Cannot unload the only loaded model. Use /models/refresh to reload.")
        
        model_manager.unload(name)
        return {
            "status": "success",
            "message": f"Model '{name}' unloaded successfully",
            "models": model_manager.available_model_names,
            "count": len(model_manager.available_model_names),
        }
    except KeyError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to unload model: {str(e)}",
        )


@app.post("/models/default/{name}")
async def set_default_model(name: str):
    """Set the default model."""
    if name not in model_manager.available_model_names:
        available = ", ".join(model_manager.available_model_names)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Model '{name}' not loaded. Available: {available}",
        )
    
    # Reorder the list to put the default first
    models = model_manager.available_model_names
    models.remove(name)
    models.insert(0, name)
    
    logger.info(f"Default model set to: {name}")
    return {
        "status": "success",
        "message": f"Default model set to '{name}'",
        "default_model": name,
        "models": model_manager.available_model_names,
    }


# ── Model Stats ─────────────────────────────────────────────────────────────

@app.get("/models/{name}/stats")
async def get_model_stats(name: str):
    """Get statistics for a specific model."""
    try:
        stats = model_manager.get_stats(name)
        return {
            "model": name,
            "stats": {
                "total_requests": stats.total_requests,
                "total_tokens": stats.total_tokens_generated,
                "average_latency_ms": stats.avg_latency_ms,
                "tokens_per_second": stats.avg_tokens_per_second,
            }
        }
    except KeyError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )


@app.get("/models/stats/all")
async def get_all_model_stats():
    """Get statistics for all loaded models."""
    stats = model_manager.get_all_stats()
    return {
        "models": [
            {
                "name": stat.model_name,
                "total_requests": stat.total_requests,
                "total_tokens": stat.total_tokens_generated,
                "average_latency_ms": stat.avg_latency_ms,
                "tokens_per_second": stat.avg_tokens_per_second,
            }
            for stat in stats
        ]
    }


# ── Compare Models ──────────────────────────────────────────────────────────

class CompareRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    models: list[str] = Field(..., min_items=1, description="List of models to compare")
    max_tokens: int = Field(default=256, ge=1, le=4096)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    top_p: float = Field(default=0.95, ge=0.0, le=1.0)
    repeat_penalty: float = Field(default=1.1, ge=1.0, le=2.0)
    concise: Optional[bool] = Field(default=None, description="If True, ask models to be concise")


@app.post("/compare")
async def compare_models(req: CompareRequest):
    """Compare responses from multiple models."""
    results = {}
    errors = {}
    
    # Check if concise mode should be used
    use_concise = req.concise if req.concise is not None else settings.concise_mode_enabled
    
    for model_name in req.models:
        try:
            # Get the model
            model = _get_model(model_name)
            
            # Prepare prompt with instruction
            if req.concise is not None:
                # Use the concise parameter from request
                if req.concise:
                    enhanced_prompt = f"{settings.concise_system_prompt}\n\nUser request: {req.prompt}"
                    max_tokens = min(req.max_tokens, settings.concise_max_tokens)
                else:
                    enhanced_prompt = f"{settings.detailed_system_prompt}\n\nUser request: {req.prompt}"
                    max_tokens = req.max_tokens
            elif settings.concise_mode_enabled:
                enhanced_prompt = f"{settings.concise_system_prompt}\n\nUser request: {req.prompt}"
                max_tokens = min(req.max_tokens, settings.concise_max_tokens)
            else:
                enhanced_prompt = f"{settings.detailed_system_prompt}\n\nUser request: {req.prompt}"
                max_tokens = req.max_tokens
            
            # Generate response
            start = time.time()
            result = model.generate(
                prompt=enhanced_prompt,
                max_tokens=max_tokens,
                temperature=req.temperature,
                top_p=req.top_p,
                repeat_penalty=req.repeat_penalty,
            )
            latency = (time.time() - start) * 1000
            
            results[model_name] = {
                "text": result.text,
                "tokens": result.tokens_out,
                "latency_ms": round(latency, 2),
                "tokens_per_second": round(result.tokens_per_second, 2),
                "concise_mode": use_concise,
            }
        except Exception as e:
            errors[model_name] = str(e)
    
    return {
        "prompt": req.prompt,
        "results": results,
        "errors": errors,
        "total_models": len(results),
        "concise_mode": use_concise,
    }


# ── Root ────────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    """Root endpoint with API documentation."""
    return {
        "service": "Dynamic SLM Inference Engine",
        "version": "3.0.0",
        "description": "Automatically detects and loads all available Ollama models",
        "models": model_manager.available_model_names,
        "model_tags": model_manager.available_model_tags,
        "default_model": model_manager.available_model_names[0] if not model_manager.is_empty else None,
        "settings": {
            "concise_mode_enabled": settings.concise_mode_enabled,
            "concise_max_tokens": settings.concise_max_tokens,
        },
        "endpoints": {
            "POST /complete": "Generate completions (streaming supported)",
            "GET /health": "Health check",
            "GET /models": "List loaded models",
            "POST /models/refresh": "Refresh and reload all models",
            "POST /models/{name}/load": "Load a model",
            "DELETE /models/{name}": "Unload a model",
            "POST /models/default/{name}": "Set default model",
            "GET /models/{name}/stats": "Get model statistics",
            "GET /models/stats/all": "Get all model statistics",
            "POST /compare": "Compare multiple models",
            "GET /docs": "Interactive API documentation",
        },
        "usage_examples": {
            "concise_mode": {
                "description": "Get brief, to-the-point responses",
                "body": {
                    "prompt": "Write a Python function to reverse a string",
                    "concise": True,
                    "max_tokens": 100
                }
            },
            "detailed_mode": {
                "description": "Get detailed responses with explanations",
                "body": {
                    "prompt": "Write a Python function to reverse a string",
                    "concise": False,
                    "max_tokens": 300
                }
            }
        }
    }


# ── Error Handlers ──────────────────────────────────────────────────────────

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """Custom HTTP exception handler."""
    return {
        "error": exc.detail,
        "status_code": exc.status_code,
    }


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """General exception handler."""
    logger.error(f"Unhandled exception: {exc}")
    return {
        "error": "Internal server error",
        "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
    }