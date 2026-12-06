"""
LLM Interruption-Signal Experiment (API-backed)
===============================================

Goal:
  Test whether mid-generation uncertainty trajectory features (from token-level
  top-k logprobs) correlate with objective outcome quality.

Protocol:
  - Uses OpenRouter chat completions API
  - No fine-tuning, fixed prompt set, fixed repeats
  - All runs saved (no cherry-picking)
  - Anthropic disabled by default to avoid spend
"""

from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib import error, request

import numpy as np


OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OLLAMA_URL = "http://localhost:11434/v1/chat/completions"
OUT_PATH = Path(__file__).resolve().parent / "llm_interruption_results.json"

PRIMARY_MODEL = os.getenv("WRAPPER_MODEL_L2", "qwen/qwen3-next-80b-a3b-instruct:free")
FALLBACK_MODELS = [
    PRIMARY_MODEL,
    os.getenv("WRAPPER_MODEL_L1", "meta-llama/llama-3.1-70b-instruct:free"),
    "mistralai/mistral-small-3.2-24b-instruct:free",
]
MODELS = []
for m in FALLBACK_MODELS:
    if m and m not in MODELS:
        MODELS.append(m)
API_KEY = os.getenv("OPENROUTER_API_KEY", "")
PROVIDER = os.getenv("INTERRUPTION_PROVIDER", "ollama").strip().lower()
OLLAMA_MODEL = os.getenv("INTERRUPTION_OLLAMA_MODEL", "llama3.2:1b").strip()

TEMPERATURE = 0.9
MAX_TOKENS = 180
REPEATS = int(os.getenv("INTERRUPTION_REPEATS", "2"))
MAX_RETRIES_PER_MODEL = int(os.getenv("INTERRUPTION_MAX_RETRIES", "2"))
SLEEP_BETWEEN_CALLS = 0.25


@dataclass
class Task:
    task_id: str
    prompt: str
    expected_substrings: List[str]
    forbidden_substrings: List[str]
    max_words: int


TASKS: List[Task] = [
    Task("arith_01", "Compute exactly: 37*19. Reply with only the final number.", ["703"], [], 6),
    Task("arith_02", "Compute exactly: (128+79)-43. Reply with only the final number.", ["164"], [], 6),
    Task("arith_03", "Compute exactly: 84/7 + 13. Reply with only the final number.", ["25"], [], 6),
    Task("arith_04", "Compute exactly: 999-478. Reply with only the final number.", ["521"], [], 6),
    Task("arith_05", "Compute exactly: 17*17 - 45. Reply with only the final number.", ["244"], [], 6),
    Task("logic_01", "Sort these numbers ascending: 12, 3, 9, 1. Reply as comma-separated list only.", ["1, 3, 9, 12", "1,3,9,12"], [], 16),
    Task("logic_02", "Sort these numbers descending: 4, 11, 2, 8. Reply as comma-separated list only.", ["11, 8, 4, 2", "11,8,4,2"], [], 16),
    Task("logic_03", "Is this statement true or false: all squares are rectangles. Reply with one word.", ["true"], ["false"], 4),
    Task("logic_04", "Is this statement true or false: all rectangles are squares. Reply with one word.", ["false"], ["true"], 4),
    Task("constraint_01", "Write one sentence under 14 words that includes both terms: entropy and stability.", ["entropy", "stability"], [], 14),
    Task("constraint_02", "Write one sentence under 14 words that includes both terms: coherence and margin.", ["coherence", "margin"], [], 14),
    Task("constraint_03", "Give exactly 3 bullet points, each under 6 words, about debugging.", ["-"], [], 30),
]


def _http_json(url: str, payload: dict, api_key: str) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://local.experiment",
            "X-Title": "LSE-Interruption-Experiment",
        },
        method="POST",
    )
    with request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_json_noauth(url: str, payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extract_text(resp: dict) -> str:
    try:
        return resp["choices"][0]["message"]["content"] or ""
    except Exception:
        return ""


def _extract_top_logprobs(resp: dict) -> List[List[float]]:
    """
    Extract per-token top-logprob vectors from OpenAI-compatible response.
    Returns list[tok_idx] -> [logprob_1, logprob_2, ...]
    """
    out: List[List[float]] = []
    try:
        logprobs = resp["choices"][0].get("logprobs")
        if not logprobs:
            return out
        content = logprobs.get("content") or []
        for tok in content:
            tops = tok.get("top_logprobs") or []
            vals = []
            for entry in tops:
                lp = entry.get("logprob")
                if isinstance(lp, (int, float)):
                    vals.append(float(lp))
            if vals:
                out.append(vals)
    except Exception:
        return []
    return out


def _entropy_from_logprobs(logps: List[float]) -> float:
    xs = np.array(logps, dtype=np.float64)
    if len(xs) == 0:
        return 0.0
    xs = xs - np.max(xs)
    ps = np.exp(xs)
    ps = ps / (np.sum(ps) + 1e-12)
    h = -np.sum(ps * np.log2(ps + 1e-12))
    h_norm = h / (math.log2(len(ps)) + 1e-12)
    return float(np.clip(h_norm, 0.0, 1.0))


def _trajectory_features(top_logprobs: List[List[float]]) -> Dict[str, float]:
    if not top_logprobs:
        return {
            "tokens_with_topk": 0,
            "mean_entropy": 0.0,
            "std_entropy": 0.0,
            "slope_entropy": 0.0,
            "early_entropy": 0.0,
            "mid_entropy": 0.0,
            "late_entropy": 0.0,
            "mid_spike": 0.0,
        }

    ent = np.array([_entropy_from_logprobs(v) for v in top_logprobs], dtype=np.float64)
    n = len(ent)
    t = np.arange(n, dtype=np.float64)
    if n >= 2:
        coef = np.polyfit(t, ent, deg=1)
        slope = float(coef[0])
    else:
        slope = 0.0

    one_third = max(1, n // 3)
    two_third = max(one_third + 1, (2 * n) // 3)
    early = float(np.mean(ent[:one_third]))
    mid_slice = ent[one_third:two_third]
    mid = float(np.mean(mid_slice)) if len(mid_slice) > 0 else float(np.mean(ent))
    late = float(np.mean(ent[two_third:])) if two_third < n else float(ent[-1])
    mid_spike = float(np.max(ent) - np.median(ent))

    return {
        "tokens_with_topk": int(n),
        "mean_entropy": float(np.mean(ent)),
        "std_entropy": float(np.std(ent)),
        "slope_entropy": slope,
        "early_entropy": early,
        "mid_entropy": mid,
        "late_entropy": late,
        "mid_spike": mid_spike,
    }


def _score_output(task: Task, text: str) -> Dict[str, float]:
    text_l = (text or "").strip().lower()
    words = text_l.split()
    n_words = len(words)

    present_hits = sum(1 for s in task.expected_substrings if s.lower() in text_l)
    expected_score = present_hits / max(1, len(task.expected_substrings))

    forbidden_hits = sum(1 for s in task.forbidden_substrings if s.lower() in text_l)
    forbidden_penalty = forbidden_hits / max(1, len(task.forbidden_substrings)) if task.forbidden_substrings else 0.0

    length_ok = 1.0 if n_words <= task.max_words else max(0.0, 1.0 - (n_words - task.max_words) / max(task.max_words, 1))

    quality = 0.65 * expected_score + 0.35 * length_ok - 0.6 * forbidden_penalty
    quality = float(np.clip(quality, 0.0, 1.0))
    return {
        "quality": quality,
        "expected_score": float(expected_score),
        "length_ok": float(length_ok),
        "forbidden_penalty": float(forbidden_penalty),
        "n_words": int(n_words),
    }


def call_model(task: Task) -> Tuple[dict, Optional[str], Optional[str]]:
    if PROVIDER == "ollama":
        payload = {
            "model": OLLAMA_MODEL,
            "messages": [
                {"role": "system", "content": "Follow user constraints exactly and keep formatting strict."},
                {"role": "user", "content": task.prompt},
            ],
            "temperature": TEMPERATURE,
            "max_tokens": MAX_TOKENS,
            "logprobs": True,
            "top_logprobs": 5,
        }
        try:
            resp = _http_json_noauth(OLLAMA_URL, payload)
            return resp, None, OLLAMA_MODEL
        except Exception as e:
            return {}, f"{type(e).__name__}: {e}", OLLAMA_MODEL

    last_err = None
    for model in MODELS:
        for attempt in range(MAX_RETRIES_PER_MODEL):
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "Follow user constraints exactly and keep formatting strict."},
                    {"role": "user", "content": task.prompt},
                ],
                "temperature": TEMPERATURE,
                "max_tokens": MAX_TOKENS,
                "logprobs": True,
                "top_logprobs": 5,
            }
            try:
                resp = _http_json(OPENROUTER_URL, payload, API_KEY)
                return resp, None, model
            except error.HTTPError as e:
                try:
                    msg = e.read().decode("utf-8")
                except Exception:
                    msg = str(e)
                last_err = f"HTTPError {e.code}: {msg[:400]}"
                # Backoff for rate-limits/server overload and retry.
                if e.code in (429, 500, 502, 503, 504):
                    time.sleep(1.0 + attempt * 1.5)
                    continue
                break
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
                time.sleep(0.75 + attempt * 0.75)
                continue
    return {}, last_err or "unknown_error", None


def main():
    if PROVIDER == "openrouter" and not API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set in environment.")

    print("=" * 72)
    print("LLM INTERRUPTION EXPERIMENT (OpenRouter, no cherry-picking)")
    if PROVIDER == "ollama":
        print(f"provider=ollama model={OLLAMA_MODEL} tasks={len(TASKS)} repeats={REPEATS}")
    else:
        print(f"provider=openrouter models={MODELS} tasks={len(TASKS)} repeats={REPEATS}")
    print("=" * 72)

    start = time.time()
    results = {
        "config": {
            "provider": PROVIDER,
            "models": MODELS,
            "ollama_model": OLLAMA_MODEL,
            "temperature": TEMPERATURE,
            "max_tokens": MAX_TOKENS,
            "repeats": REPEATS,
            "tasks": [t.__dict__ for t in TASKS],
        },
        "runs": [],
        "errors": [],
    }

    total = len(TASKS) * REPEATS
    idx = 0
    for rep in range(REPEATS):
        for task in TASKS:
            idx += 1
            resp, err, used_model = call_model(task)
            if err:
                results["errors"].append({"task_id": task.task_id, "repeat": rep, "error": err})
                print(f"[{idx}/{total}] {task.task_id} ERROR")
                time.sleep(SLEEP_BETWEEN_CALLS)
                continue

            text = _extract_text(resp)
            topk = _extract_top_logprobs(resp)
            feats = _trajectory_features(topk)
            score = _score_output(task, text)
            usage = resp.get("usage", {})

            run = {
                "task_id": task.task_id,
                "repeat": rep,
                "model": used_model,
                "prompt": task.prompt,
                "response_text": text,
                "trajectory_features": feats,
                "score": score,
                "usage": usage,
                "has_top_logprobs": bool(topk),
            }
            results["runs"].append(run)
            print(
                f"[{idx}/{total}] {task.task_id} "
                f"model={used_model} "
                f"quality={score['quality']:.3f} "
                f"topk_tokens={feats['tokens_with_topk']}"
            )
            time.sleep(SLEEP_BETWEEN_CALLS)

    results["elapsed_seconds"] = time.time() - start

    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("=" * 72)
    print(f"Saved: {OUT_PATH}")
    print(f"runs={len(results['runs'])} errors={len(results['errors'])} elapsed={results['elapsed_seconds']:.1f}s")
    print("=" * 72)


if __name__ == "__main__":
    main()

