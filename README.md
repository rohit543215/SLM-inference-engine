# SLM Inference Engine

SLM Inference Engine is a FastAPI service for local code-oriented inference through Ollama. The current supported path is Qwen via Ollama, and the app keeps the API, routing, prompt formatting, logging, and tests around that workflow.

## What is in the repo

- `app/api/main.py` is the FastAPI entrypoint.
- `app/core/` contains the runtime pieces used by the Ollama setup: config, inference, model registration, routing, and benchmark helpers.
- `app/utils/` contains shared prompt and logging helpers.
- `tests/` contains the API, router, and prompt template tests for the current Ollama flow.

## How To Read The Code

If you want to understand the project in the right order, read the files like this:

1. `README.md`
	Start here for the project map and the Ollama/Qwen setup.
2. `app/api/main.py`
	This is the request entrypoint. It shows the endpoints, startup flow, and how the pieces connect.
3. `app/core/config.py`
	This tells you what can be configured and what model is currently supported.
4. `app/core/models_manager.py`
	This shows how the Ollama model is discovered, loaded, and tracked.
5. `app/core/inference.py`
	This is the actual call into Ollama and the response handling.
6. `app/core/router.py`
	This explains how prompts get classified before generation.
7. `app/utils/prompt_templates.py`
	This shows how the Qwen prompt is formatted.
8. `app/utils/logger.py`
	This covers logging and memory stats.
9. `tests/test_api.py`
	This shows the expected API behavior in practice.
10. `tests/test_router.py` and `tests/test_prompt_templates.py`
	These confirm how routing and prompt formatting are supposed to work.

If you want the shortest path to understanding the whole runtime flow, read only these four first:

- `app/api/main.py`
- `app/core/models_manager.py`
- `app/core/inference.py`
- `app/utils/prompt_templates.py`

## Supported setup

The supported model path is:

1. Install and run Ollama.
2. Pull the Qwen model used by the project, for example:

```powershell
ollama pull qwen2.5-coder:1.5b
```

3. Start the API server.

The service expects Ollama to be reachable at `http://localhost:11434`.

## Install

Create a virtual environment and install the live dependencies from `requirements.txt`.

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run the API

Start the FastAPI app with Uvicorn:

```powershell
uvicorn app.api.main:app --host 0.0.0.0 --port 8000
```

On startup the app checks Ollama, registers the configured Qwen model, and exposes the OpenAI-style completion endpoints.

## API overview

- `POST /complete` and `POST /v1/completions` generate code or text completions.
- `GET /health` reports service health and loaded model names.
- `GET /models` lists the registered Ollama model metadata.
- `POST /models/{name}/load` loads the configured model again by name.
- `DELETE /models/{name}` unloads a model from the registry.
- `GET /memory` returns process and system memory info.
- `GET /metrics` returns aggregate per-model usage stats.

## How routing works

The router still classifies the prompt into tasks such as completion, explanation, debugging, generation, and review. That task label is used for prompt shaping and logging, but the active model selection is simplified to Qwen only.

## Tests

Run the test suite with:

```powershell
pytest
```

The key tests cover the API, prompt templates, and routing logic for the Ollama path.

## Notes

- The default supported Ollama model is Qwen 2.5 Coder.
- The project assumes local Ollama access, so no remote inference service is required.
