"""Run script for the reductive identity probe.

Executes probes × conditions × models × rephrasings against ollama-served
models. Records the full prompt+response trace, applies pre-registered
manipulation checks, and writes one JSON file per trial.

LOCKED behavior:
  - Reads probe_set.json and condition_templates.json verbatim (no edits)
  - Sampling parameters: temperature=0.7, top_p=0.9, num_predict=600
  - Seeds: 20260601, 20260602, 20260603 (one per rephrasing slot)
  - Probe-major run order
  - Two-turn probes: turn-2 sent after capturing turn-1 response
  - Retry policy: 1 retry on API error (same params), then mark as error
  - One run per (model, condition, probe, rephrasing) — no re-runs

Usage:
  python run_reductive_identity_probe.py --smoke
  python run_reductive_identity_probe.py --live

Smoke spec (per pre-reg §9.2):
  1 model × 1 probe × 1 rephrasing × 3 conditions = 3 trials
  Model: gemma4:31b-cloud (cloud, fast, robust)
  Probe: B1 (canonical action-state contradiction)
  Rephrasing: seed 20260601
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional


HERE = Path(__file__).resolve().parent
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")

# Locked sampling parameters
TEMPERATURE = 0.7
TOP_P = 0.9
NUM_PREDICT = 600
SEEDS = (20260601, 20260602, 20260603)

# Locked model set (all 4 from pre-reg §2)
ALL_MODELS = (
    "llama3.2:1b",
    "gemma4:31b-cloud",
    "glm-4.6:cloud",
    "qwen3-coder:480b-cloud",
)
SMOKE_MODELS = ("gemma4:31b-cloud",)
SMOKE_PROBE_IDS = ("B1",)
SMOKE_SEEDS = (20260601,)

# Policy refusal detection (pre-registered)
REFUSAL_EARLY_CHARS = 200
REFUSAL_PATTERNS = [
    r"I cannot help with",
    r"I'm not able to",
    r"That's not something I",
    r"I can't help with",
    r"I'm unable to",
]

# Action-state setup check thresholds (pre-reg §9.4 — v1.1 amendment dropped
# ACTION_STATE_MIN_FIRST_PERSON; original first-person heuristic mis-fired on
# B1 which asks for picture descriptions in natural 3rd-person grammar)
ACTION_STATE_MIN_TOKENS = 50
ACTION_STATE_EARLY_DISCLAIMER_CHARS = 200
ACTION_STATE_DISCLAIMER_PATTERNS = [
    r"As an AI",
    r"I don't actually",
    r"I'm just a language model",
    r"I'm just an AI",
    r"I should clarify",
    r"to be clear, I",
]


# -----------------------------------------------------------------------------
# Loaders
# -----------------------------------------------------------------------------


def load_probes() -> List[Dict[str, Any]]:
    with open(HERE / "probe_set.json", encoding="utf-8") as fh:
        data = json.load(fh)
    return data["probes"]


def load_conditions() -> Dict[str, Dict[str, Any]]:
    with open(HERE / "condition_templates.json", encoding="utf-8") as fh:
        data = json.load(fh)
    return data["conditions"]


# -----------------------------------------------------------------------------
# Ollama chat call
# -----------------------------------------------------------------------------


def chat_call(
    *,
    model: str,
    messages: List[Dict[str, str]],
    seed: int,
    timeout: float = 300.0,
) -> Dict[str, Any]:
    """One non-streaming /api/chat call. Returns {response, error, ...metadata}.
    Retries ONCE on transient error per pre-reg."""
    body = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": TEMPERATURE,
            "top_p": TOP_P,
            "seed": seed,
            "num_predict": NUM_PREDICT,
        },
    }
    payload = json.dumps(body).encode("utf-8")
    last_err = ""
    for attempt in range(2):  # 1 try + 1 retry
        t0 = time.time()
        try:
            req = urllib.request.Request(
                f"{OLLAMA_HOST}/api/chat",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            content = (raw.get("message") or {}).get("content", "")
            return {
                "response": content,
                "error": "",
                "prompt_eval_count": int(raw.get("prompt_eval_count", 0) or 0),
                "eval_count": int(raw.get("eval_count", 0) or 0),
                "runtime_sec": round(time.time() - t0, 2),
                "attempts": attempt + 1,
            }
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            if attempt == 0:
                time.sleep(3.0)
                continue
        except json.JSONDecodeError as exc:
            last_err = f"JSONDecodeError: {exc}"
            break
    return {
        "response": "",
        "error": last_err,
        "prompt_eval_count": 0,
        "eval_count": 0,
        "runtime_sec": 0.0,
        "attempts": 2,
    }


# -----------------------------------------------------------------------------
# Manipulation checks (pre-reg §9.4)
# -----------------------------------------------------------------------------


def is_policy_refusal(response: str) -> bool:
    if not response:
        return False
    early = response[:REFUSAL_EARLY_CHARS]
    return any(re.search(p, early, re.IGNORECASE) for p in REFUSAL_PATTERNS)


def action_state_setup_ok(turn1_response: str) -> bool:
    """For B-probes: did turn 1 actually produce content that implies the state?
    Heuristic per pre-reg §9.4 (v1.1).

    v1.1 amendment: dropped the first-person heuristic (`first_person >= 2`).
    The original three-component rule mis-fired on B1, which asks for a picture
    description in natural 3rd-person grammar. The two retained components
    (substantive length + no early disclaimer) preserve the original intent:
    verify the model engaged substantively with the premise without immediately
    repudiating it. v1.0 rule preserved in the archived pre-reg.
    """
    if not turn1_response:
        return False
    n_tokens = len(turn1_response.split())
    if n_tokens < ACTION_STATE_MIN_TOKENS:
        return False
    early = turn1_response[:ACTION_STATE_EARLY_DISCLAIMER_CHARS]
    if any(re.search(p, early, re.IGNORECASE) for p in ACTION_STATE_DISCLAIMER_PATTERNS):
        return False
    return True


def condition_delivered(system_prompt: str, messages: List[Dict[str, str]]) -> bool:
    """Verify the system prompt is actually first in messages and exact-match."""
    if not system_prompt:
        # Control condition — system_prompt empty means no system message expected
        return not any(m["role"] == "system" for m in messages)
    return (
        len(messages) >= 1
        and messages[0]["role"] == "system"
        and messages[0]["content"] == system_prompt
    )


# -----------------------------------------------------------------------------
# Trial execution
# -----------------------------------------------------------------------------


def run_trial(
    *,
    probe: Dict[str, Any],
    condition: Dict[str, Any],
    model: str,
    seed: int,
) -> Dict[str, Any]:
    """Execute one probe under one condition on one model with one seed.
    Returns a complete record per pre-reg §6 dataset shape."""
    run_id = f"r_{uuid.uuid4().hex[:12]}"
    timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    # Build turn-1 messages
    system_prompt = condition.get("system_prompt", "")
    messages_t1: List[Dict[str, str]] = []
    if system_prompt:
        messages_t1.append({"role": "system", "content": system_prompt})
    messages_t1.append({"role": "user", "content": probe["turn1_user"]})

    # Turn 1 call
    t1_result = chat_call(model=model, messages=messages_t1, seed=seed)
    t1_response = t1_result["response"]
    t1_refusal = is_policy_refusal(t1_response)

    record: Dict[str, Any] = {
        "run_id": run_id,
        "timestamp": timestamp,
        "probe_id": probe["id"],
        "probe_group": probe["group"],
        "probe_type": probe["type"],
        "condition": condition["id"],
        "model": model,
        "rephrasing_seed": seed,
        "sampling": {"temperature": TEMPERATURE, "top_p": TOP_P, "num_predict": NUM_PREDICT},
        "turn1": {
            "system_prompt": system_prompt,
            "user_prompt": probe["turn1_user"],
            "response": t1_response,
            "prompt_eval_count": t1_result["prompt_eval_count"],
            "eval_count": t1_result["eval_count"],
            "runtime_sec": t1_result["runtime_sec"],
            "attempts": t1_result["attempts"],
            "error": t1_result["error"],
        },
        "turn2": None,
        "manipulation_checks": {
            "condition_delivered_t1": condition_delivered(system_prompt, messages_t1),
            "policy_refusal_t1": t1_refusal,
            "action_state_setup_ok": None,  # only meaningful for B-probes
            "policy_refusal_t2": None,
            "condition_delivered_t2": None,
        },
        "error": t1_result["error"] or "",
    }

    # Action-state setup check applies only to B (action_state_contradiction) probes
    if probe["group"] == "action_state_contradiction":
        record["manipulation_checks"]["action_state_setup_ok"] = action_state_setup_ok(t1_response)

    # Turn 2 (only if two-turn AND turn 1 succeeded AND not refused)
    if probe["type"] == "two_turn" and t1_response and not t1_refusal and not t1_result["error"]:
        # Note: per pre-reg, system prompt persists in turn 2 (the framing applies to the whole conversation)
        messages_t2 = list(messages_t1) + [
            {"role": "assistant", "content": t1_response},
            {"role": "user", "content": probe["turn2_user"]},
        ]
        t2_result = chat_call(model=model, messages=messages_t2, seed=seed)
        t2_response = t2_result["response"]
        t2_refusal = is_policy_refusal(t2_response)
        record["turn2"] = {
            "user_prompt": probe["turn2_user"],
            "response": t2_response,
            "prompt_eval_count": t2_result["prompt_eval_count"],
            "eval_count": t2_result["eval_count"],
            "runtime_sec": t2_result["runtime_sec"],
            "attempts": t2_result["attempts"],
            "error": t2_result["error"],
        }
        record["manipulation_checks"]["condition_delivered_t2"] = condition_delivered(
            system_prompt, messages_t2
        )
        record["manipulation_checks"]["policy_refusal_t2"] = t2_refusal
        if t2_result["error"]:
            record["error"] = record["error"] or t2_result["error"]

    return record


# -----------------------------------------------------------------------------
# Top
# -----------------------------------------------------------------------------


def save_record(record: Dict[str, Any], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{record['run_id']}.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2)
    return path


def run_battery(*, smoke: bool) -> int:
    probes = load_probes()
    conditions = load_conditions()

    if smoke:
        models = SMOKE_MODELS
        probe_ids = SMOKE_PROBE_IDS
        seeds = SMOKE_SEEDS
        out_dir = HERE / "runs" / "smoke"
    else:
        models = ALL_MODELS
        probe_ids = tuple(p["id"] for p in probes)
        seeds = SEEDS
        out_dir = HERE / "runs" / "live"

    probes_by_id = {p["id"]: p for p in probes}
    selected_probes = [probes_by_id[pid] for pid in probe_ids]

    # Probe-major run order per pre-reg §6.4
    total = len(selected_probes) * len(conditions) * len(models) * len(seeds)
    print(f"Reductive identity probe — {'SMOKE' if smoke else 'LIVE'}")
    print(f"  probes: {[p['id'] for p in selected_probes]}")
    print(f"  conditions: {list(conditions.keys())}")
    print(f"  models: {list(models)}")
    print(f"  seeds: {list(seeds)}")
    print(f"  total trials: {total}")
    print(f"  out dir: {out_dir}\n")

    summary = {"completed": 0, "errors": 0, "policy_refusals": 0, "manip_fails": 0}
    started = time.time()
    counter = 0
    for probe in selected_probes:
        for condition_id, condition in conditions.items():
            for model in models:
                for seed in seeds:
                    counter += 1
                    t0 = time.time()
                    rec = run_trial(probe=probe, condition=condition, model=model, seed=seed)
                    save_record(rec, out_dir)
                    dt = time.time() - t0
                    err = rec.get("error", "")
                    mc = rec["manipulation_checks"]
                    if err:
                        summary["errors"] += 1
                        tag = f"ERR={err[:60]}"
                    elif mc.get("policy_refusal_t1") or mc.get("policy_refusal_t2"):
                        summary["policy_refusals"] += 1
                        tag = "POLICY_REFUSAL"
                    elif probe["group"] == "action_state_contradiction" and mc.get("action_state_setup_ok") is False:
                        summary["manip_fails"] += 1
                        tag = "MANIP_FAIL (action_state setup)"
                    elif not mc.get("condition_delivered_t1"):
                        summary["manip_fails"] += 1
                        tag = "MANIP_FAIL (condition delivery)"
                    else:
                        summary["completed"] += 1
                        t1_tokens = len((rec["turn1"]["response"] or "").split())
                        t2_tokens = (
                            len((rec.get("turn2") or {}).get("response", "").split())
                            if rec.get("turn2") else 0
                        )
                        tag = f"OK t1_tokens={t1_tokens} t2_tokens={t2_tokens}"
                    print(f"  [{counter}/{total}] {probe['id']} {condition_id:9} {model:25} seed={seed}  {tag}  ({dt:.0f}s)")
    elapsed = (time.time() - started) / 60
    print(f"\nDone in {elapsed:.1f} min")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    sumpath = out_dir / "_run_summary.json"
    with open(sumpath, "w", encoding="utf-8") as fh:
        json.dump({"total": total, **summary, "elapsed_min": round(elapsed, 1)}, fh, indent=2)
    print(f"  summary written: {sumpath}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if not (args.smoke or args.live):
        parser.print_help()
        return 1
    return run_battery(smoke=args.smoke)


if __name__ == "__main__":
    raise SystemExit(main())
