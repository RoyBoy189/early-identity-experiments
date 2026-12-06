 # Mercy + Claire Combined Architecture (Kaggle Runtime)

## Purpose

This document describes the combined Mercy + Claire runtime used in Kaggle, including:

- architecture and data flow
- runtime startup and dependency order
- model serving strategy on constrained GPUs
- fallback behavior for reliability
- API contract and operational troubleshooting

It is written for a practical deployment target: Kaggle T4x2 with vLLM + FastAPI.

---

## 1) System Overview

The runtime consists of three cooperating services:

- `Mercy vLLM backend` on port `8001` (grounding/code-first response model)
- `Claire vLLM backend` on port `8002` (metacognitive signal model)
- `Unified FastAPI` on port `8000` (single external API)

The FastAPI layer orchestrates both model backends and combines outputs through bridge logic to produce:

- final assistant text
- Claire signal telemetry
- Mercy+Claire integrated decision
- UI state artifacts (avatar + badges)

---

## 2) Core Components

### A. `kaggle_runtime.py` (generated)

Holds runtime logic and shared data structures:

- `VLLMClient`: async OpenAI-compatible client to vLLM servers
- `ClairePipelineExtractor`: real signal extraction using Claire pipeline
- `PlaceholderClaireExtractor`: heuristic fallback signal extractor
- `UnifiedRuntime`: orchestrates Mercy generation + Claire signals + bridge decisions
- UI mapping helpers:
  - `signals_to_avatar(...)`
  - `compute_badges(...)`

Also exports configuration constants such as model IDs, ports, and token limits.

### B. `kaggle_api.py` (generated)

Defines FastAPI app and endpoints:

- `POST /chat`
- `POST /clear`
- `GET /history`
- `GET /health`

Initializes runtime on startup and exposes a single API surface for clients.

### C. Mercy/Claire Repo Modules (mounted dataset)

Imported through `MERCY_ROOT` and `CLAIRE_ROOT`:

- Mercy bridge and belief modules
- Claire pipeline and model output types
- Integration adapter functions

These modules provide the real semantics of bridge routing and signal interpretation.

---

## 3) End-to-End Request Flow

1. Client sends `POST /chat` to `:8000`
2. Unified runtime builds conversation context
3. Mercy backend (`:8001`) generates candidate response
4. Claire extractor computes signals from the turn
5. Bridge consumes signals + query context and returns decision metadata
6. Runtime may rewrite output (abstain path) if safety/confidence routing requires
7. Runtime computes UI artifacts (avatar state + response badges)
8. API returns structured response payload

If Claire extraction fails, runtime can degrade to placeholder extraction to keep chat responsive.

---

## 4) Deployment and Startup Order

Correct startup order is critical.

1. Install consistent Python stack (vLLM/transformers/tokenizers aligned)
2. Set `MERCY_ROOT` and `CLAIRE_ROOT` from Kaggle dataset mount
3. Generate `kaggle_runtime.py` and `kaggle_api.py`
4. Start Mercy backend (`:8001`)
5. Start Claire backend (`:8002`)
6. Start FastAPI unified server (`:8000`)
7. Run health checks and smoke chat test

If any step is out of order (especially 4-6), `/chat` will fail even if `/health` on `:8000` is alive.

---

## 5) Model Serving Strategy on T4x2

### Why this is hard

Two independent model servers are often harder than one model due to:

- duplicated engine/runtime overhead
- duplicated KV-cache reservation
- memory profiling overhead at startup
- fragmentation after failed launches
- per-model precision/quantization differences

### Current strategy

- Mercy and Claire are launched in separate processes
- GPU assignment is explicit (best-effort split across GPU0/GPU1)
- fallback model chains are used for reliability under memory pressure
- completion length is capped to fit low context budgets

### Fallback philosophy

- Keep top-choice models for quality
- degrade by model size only when required for runtime survival
- preserve API contract using `--served-model-name` aliases

This allows backend model substitution without breaking client request payloads.

---

## 6) API Contract (Unified)

### `GET /health`

Returns status and initialization metadata.

### `POST /chat`

Input:

- `message: str`
- `system_prompt: Optional[str]`

Output includes:

- `text`
- `has_code`, `code_blocks`
- `signals`
- `decision`
- `avatar`
- `badges`
- latency fields

### `POST /clear`

Clears in-memory conversation state.

### `GET /history`

Returns in-memory conversation history.

---

## 7) Resource/Token Constraints

On constrained configs, max context and output limits must match vLLM launch values.

Example failure:

- server launched with low `max_model_len`
- runtime requests large completion (`max_tokens=2048`)
- vLLM returns HTTP 400 context-length error

Mitigation:

- define a runtime-safe output cap (e.g. `MAX_OUTPUT_TOKENS = 256`)
- use bounded generation settings in both Mercy and Claire calls

---

## 8) Known Failure Modes and Fixes

### A. `Connection refused` to `:8001` or `:8002`

Cause: backends not started or crashed.

Fix:

- verify backend health first
- inspect backend logs before starting API layer

### B. `Bfloat16 not supported` on T4

Cause: default dtype on compute capability 7.5.

Fix:

- launch with `--dtype half`

### C. `Cannot find AWQ config`

Cause: forced quantization flag incompatible with model repo.

Fix:

- remove forced quantization flag unless model metadata supports it

### D. `No available memory for cache blocks`

Cause: model weights consume almost all budget; no KV cache left.

Fix:

- smaller model fallback
- reduce `max_model_len`, `max_num_seqs`
- adjust `gpu_memory_utilization` appropriately

### E. Repeated OOM with stale high memory

Cause: leaked/stale worker processes after failures.

Fix:

- kill stale processes + ports
- if needed, hard Kaggle session restart

### F. Opaque `500 Internal Server Error` on `/chat`

Cause: unhandled exception in runtime pipeline.

Fix:

- return detailed error in API exception handler
- add graceful fallback from real Claire extraction to placeholder mode

---

## 9) Operational Checklist

Before launch:

- verify GPU availability (`torch.cuda.is_available()`, device count)
- verify dataset mount and roots
- verify generated files compile

During launch:

- start backends first
- confirm `:8001` and `:8002` health
- then start `:8000`

After launch:

- run `/health` and `/chat` smoke tests
- inspect model candidate selected by fallback chain

If unstable:

- reduce token budgets first
- reduce model size second
- hard-restart session third

---

## 10) Security and Privacy Notes

- Keep Kaggle dataset private for source payloads.
- Treat API keys/tokens as secrets; rotate if exposed.
- Avoid embedding credentials in notebook cells.

---

## 11) Recommended Next Hardening Steps

- Move from `@app.on_event("startup")` to FastAPI lifespan handlers.
- Persist selected backend model IDs in `/health` for transparency.
- Add explicit `/ready` endpoint that checks all three services.
- Add structured logging IDs per request for easier traceability.
- Add integration tests for fallback selection and chat response shape.

---

## 12) Summary

The combined Mercy+Claire architecture is viable on Kaggle, but requires strict control over:

- startup order
- memory-aware model selection
- token budgets
- robust fallback and diagnostics

With these controls, the unified API can remain stable while preserving Mercy/Claire integration semantics under constrained hardware.

