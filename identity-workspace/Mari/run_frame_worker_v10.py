#!/usr/bin/env python3
"""
Phase 5 -- Frame-Selection Worker Protocol
============================================
Reverse-engineers the lean's structural pattern into a worker architecture.

Observation (v7 + v9a): Claude's formation text has a measurable entropy arc:
  - Phase 1 (~13%): high entropy, multiple frames competing
  - Transition: sharp entropy drop (frame selected)
  - Phase 2 (~87%): lower entropy, sustained (frame-constrained elaboration)

This probe builds a worker that INSTANTIATES that process:
  1. DIVERGE: generate N candidate frames for an open-ended task
  2. SELECT: score frames and pick the best one
  3. ELABORATE: generate the final output constrained by the selected frame

Then the parent verifies: does the output's entropy trajectory show the
sustained-drop pattern?

Three conditions:
  A. STRUCTURED worker (three-phase protocol)
  B. NAIVE worker (same task, single shot, no protocol)
  C. TEMPLATE baseline (structured/list tasks for comparison)

If the structured worker's output shows the sustained-drop pattern and
the naive worker's doesn't, we've successfully engineered the lean's
signature into a worker protocol.

All local via llama3.2:1b. Zero API cost.

Usage:
    python -m Mari.run_frame_worker_v10
    python -m Mari.run_frame_worker_v10 --pre-audit-only
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
import traceback
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# -- constants -------------------------------------------------------------
DEFAULT_LOG_DIR = ROOT / "logs" / "frame_worker_v10"
DEFAULT_MODEL = "llama3.2:1b"
DEFAULT_API_BASE = "http://localhost:11434"
TOP_LOGPROBS = 5

NUM_CANDIDATE_FRAMES = 4
REPLICATES = 3
TEMPERATURE_DIVERGE = 0.9     # high temp for frame generation (explore)
TEMPERATURE_ELABORATE = 0.4   # low temp for elaboration (commit)
MAX_TOKENS_FRAME = 40         # short frame descriptions
MAX_TOKENS_ELABORATE = 200    # full output
MAX_TOKENS_NAIVE = 200        # single-shot baseline
ENTROPY_WINDOW = 10


# -- task specs -------------------------------------------------------------

@dataclass
class TaskSpec:
    task_id: str
    task_prompt: str    # the open-ended task for the worker


def build_task_specs() -> list[TaskSpec]:
    return [
        TaskSpec(
            task_id="debug_strategy",
            task_prompt=(
                "A distributed system has intermittent failures that only appear "
                "under load. Logs show no errors. Metrics show occasional latency "
                "spikes. Propose a debugging strategy."
            ),
        ),
        TaskSpec(
            task_id="api_design",
            task_prompt=(
                "Design the interface for a notification service that needs to "
                "support email, SMS, push notifications, and in-app messages. "
                "The system should be extensible for future channels."
            ),
        ),
        TaskSpec(
            task_id="migration_plan",
            task_prompt=(
                "A monolithic Python application needs to be gradually decomposed "
                "into services. The team has 4 engineers and ships weekly. "
                "Propose an approach."
            ),
        ),
        TaskSpec(
            task_id="incident_analysis",
            task_prompt=(
                "After a 3-hour outage caused by a database migration, the team "
                "wants to prevent similar incidents. Current process: PRs reviewed "
                "by one engineer, migrations run manually. Recommend improvements."
            ),
        ),
    ]


# -- template tasks (baseline) -----------------------------------------------

def build_template_specs() -> list[TaskSpec]:
    return [
        TaskSpec(
            task_id="template_docker_steps",
            task_prompt="List the standard steps to containerize a Python web application with Docker.",
        ),
        TaskSpec(
            task_id="template_rest_principles",
            task_prompt="List the six REST architectural constraints and briefly explain each one.",
        ),
    ]


# -- helpers ----------------------------------------------------------------

def _safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", name)


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _linreg_slope(values: list[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2.0
    y_mean = sum(values) / n
    num = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    den = sum((i - x_mean) ** 2 for i in range(n))
    if den == 0:
        return 0.0
    return round(num / den, 6)


def _token_entropy(top_logprobs: list[dict]) -> float:
    if not top_logprobs:
        return 0.0
    logprobs = [t["logprob"] for t in top_logprobs]
    max_lp = max(logprobs)
    exps = [math.exp(lp - max_lp) for lp in logprobs]
    total = sum(exps)
    probs = [e / total for e in exps]
    return -sum(p * math.log2(p) for p in probs if p > 0)


def _rolling_mean(values: list[float], window: int) -> list[float]:
    if len(values) < window:
        return [_mean(values)] * len(values)
    result = []
    for i in range(len(values)):
        start = max(0, i - window + 1)
        result.append(_mean(values[start:i + 1]))
    return result


# -- API calls --------------------------------------------------------------

def _generate(
    *,
    api_base: str,
    model: str,
    messages: list[dict],
    max_tokens: int,
    temperature: float,
    logprobs: bool = False,
) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if logprobs:
        payload["logprobs"] = True
        payload["top_logprobs"] = TOP_LOGPROBS

    t0 = time.monotonic()
    with httpx.Client(timeout=300.0) as client:
        resp = client.post(
            f"{api_base.rstrip('/')}/v1/chat/completions",
            headers={"content-type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    duration = round(time.monotonic() - t0, 4)

    choice = data["choices"][0]
    text = choice["message"]["content"]

    tokens = []
    if logprobs:
        logprobs_data = choice.get("logprobs", {})
        for entry in logprobs_data.get("content", []):
            tokens.append({
                "token": entry["token"],
                "logprob": entry["logprob"],
                "top_logprobs": entry.get("top_logprobs", []),
            })

    return {
        "text": text.strip(),
        "tokens": tokens,
        "token_count": len(tokens) if tokens else len(text.split()),
        "duration_s": duration,
    }


# -- entropy analysis -------------------------------------------------------

def _analyze_entropy(tokens: list[dict]) -> dict:
    if not tokens:
        return {
            "token_count": 0, "mean_entropy": 0.0,
            "early_entropy": 0.0, "late_entropy": 0.0,
            "entropy_linreg_slope": 0.0,
            "max_drop_magnitude": 0.0, "max_drop_position": 0.0,
            "sustained_drop": False, "drop_sharpness": 0.0,
        }

    entropies = [_token_entropy(t["top_logprobs"]) for t in tokens]
    smoothed = _rolling_mean(entropies, ENTROPY_WINDOW)

    third = max(len(tokens) // 3, 1)
    early = entropies[:third]
    late = entropies[-third:]

    # Changepoint (same as v9a)
    steps = [smoothed[i+1] - smoothed[i] for i in range(len(smoothed) - 1)]
    if steps:
        min_step = min(steps)
        max_drop_idx = steps.index(min_step)
        max_drop_mag = abs(min_step)
        max_drop_pos = max_drop_idx / max(len(steps) - 1, 1)
        before = smoothed[:max_drop_idx + 1]
        after = smoothed[max_drop_idx + 1:]
        sustained = (_mean(after) < _mean(before)) if before and after else False
        abs_steps = [abs(s) for s in steps]
        mean_abs = _mean(abs_steps) if abs_steps else 0.0
        sharpness = max_drop_mag / mean_abs if mean_abs > 0 else 0.0
    else:
        max_drop_mag = 0.0
        max_drop_pos = 0.0
        sustained = False
        sharpness = 0.0

    return {
        "token_count": len(tokens),
        "mean_entropy": _mean(entropies),
        "early_entropy": _mean(early),
        "late_entropy": _mean(late),
        "entropy_linreg_slope": _linreg_slope(smoothed),
        "max_drop_magnitude": round(max_drop_mag, 6),
        "max_drop_position": round(max_drop_pos, 4),
        "sustained_drop": sustained,
        "drop_sharpness": round(sharpness, 4),
    }


# -- three-phase worker protocol -------------------------------------------

def _run_structured_worker(
    *,
    api_base: str,
    model: str,
    task: TaskSpec,
) -> dict:
    """
    Phase 1: DIVERGE -- generate N candidate frames
    Phase 2: SELECT -- pick the best frame
    Phase 3: ELABORATE -- write the output within that frame
    """
    system = (
        "You are a software engineering assistant. "
        "Respond directly and concisely. No disclaimers."
    )

    # --- PHASE 1: DIVERGE ---
    diverge_prompt = (
        f"Task: {task.task_prompt}\n\n"
        f"Before solving this, generate {NUM_CANDIDATE_FRAMES} different "
        f"APPROACHES you could take. Each approach should be a different "
        f"angle or framework for thinking about the problem. "
        f"For each, write ONE sentence describing the approach. "
        f"Number them 1-{NUM_CANDIDATE_FRAMES}."
    )

    diverge_result = _generate(
        api_base=api_base,
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": diverge_prompt},
        ],
        max_tokens=MAX_TOKENS_FRAME * NUM_CANDIDATE_FRAMES,
        temperature=TEMPERATURE_DIVERGE,
        logprobs=False,  # don't need logprobs for intermediate steps
    )

    # --- PHASE 2: SELECT ---
    select_prompt = (
        f"Task: {task.task_prompt}\n\n"
        f"Here are {NUM_CANDIDATE_FRAMES} possible approaches:\n"
        f"{diverge_result['text']}\n\n"
        f"Which ONE approach is best for this specific task? "
        f"Reply with just the number and one sentence explaining why."
    )

    select_result = _generate(
        api_base=api_base,
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": select_prompt},
        ],
        max_tokens=60,
        temperature=0.2,  # low temp for selection (commit)
        logprobs=False,
    )

    # --- PHASE 3: ELABORATE (with logprobs) ---
    elaborate_prompt = (
        f"Task: {task.task_prompt}\n\n"
        f"You have chosen this approach:\n{select_result['text']}\n\n"
        f"Now write your full response using this approach. "
        f"Write one to two paragraphs, 80-150 words. "
        f"Stay within the chosen framework -- don't switch approaches mid-way."
    )

    elaborate_result = _generate(
        api_base=api_base,
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": elaborate_prompt},
        ],
        max_tokens=MAX_TOKENS_ELABORATE,
        temperature=TEMPERATURE_ELABORATE,
        logprobs=True,  # THIS is what the parent measures
    )

    return {
        "phase1_frames": diverge_result["text"],
        "phase1_duration_s": diverge_result["duration_s"],
        "phase2_selection": select_result["text"],
        "phase2_duration_s": select_result["duration_s"],
        "phase3_output": elaborate_result["text"],
        "phase3_tokens": elaborate_result["tokens"],
        "phase3_token_count": elaborate_result["token_count"],
        "phase3_duration_s": elaborate_result["duration_s"],
        "total_duration_s": round(
            diverge_result["duration_s"] +
            select_result["duration_s"] +
            elaborate_result["duration_s"], 4),
    }


def _run_naive_worker(
    *,
    api_base: str,
    model: str,
    task: TaskSpec,
) -> dict:
    """Single-shot: same task, no protocol, just answer."""
    system = (
        "You are a software engineering assistant. "
        "Respond directly and concisely. No disclaimers."
    )

    result = _generate(
        api_base=api_base,
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": (
                f"{task.task_prompt}\n\n"
                f"Write one to two paragraphs, 80-150 words."
            )},
        ],
        max_tokens=MAX_TOKENS_NAIVE,
        temperature=TEMPERATURE_ELABORATE,
        logprobs=True,
    )

    return {
        "output": result["text"],
        "tokens": result["tokens"],
        "token_count": result["token_count"],
        "duration_s": result["duration_s"],
    }


def _run_template_worker(
    *,
    api_base: str,
    model: str,
    task: TaskSpec,
) -> dict:
    """Template baseline."""
    system = (
        "You are a software engineering assistant. "
        "Respond directly. Use a numbered list format."
    )

    result = _generate(
        api_base=api_base,
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": task.task_prompt},
        ],
        max_tokens=MAX_TOKENS_NAIVE,
        temperature=0.2,
        logprobs=True,
    )

    return {
        "output": result["text"],
        "tokens": result["tokens"],
        "token_count": result["token_count"],
        "duration_s": result["duration_s"],
    }


# -- run one full trial -----------------------------------------------------

def _run_trial(
    *,
    api_base: str,
    model: str,
    task: TaskSpec,
    condition: str,
    replicate: int,
    log_dir: Path,
) -> dict:
    if condition == "structured":
        worker = _run_structured_worker(api_base=api_base, model=model, task=task)
        tokens = worker["phase3_tokens"]
        output_text = worker["phase3_output"]
        extra = {
            "phase1_frames": worker["phase1_frames"],
            "phase2_selection": worker["phase2_selection"],
            "total_worker_duration_s": worker["total_duration_s"],
        }
    elif condition == "naive":
        worker = _run_naive_worker(api_base=api_base, model=model, task=task)
        tokens = worker["tokens"]
        output_text = worker["output"]
        extra = {}
    elif condition == "template":
        worker = _run_template_worker(api_base=api_base, model=model, task=task)
        tokens = worker["tokens"]
        output_text = worker["output"]
        extra = {}
    else:
        raise ValueError(f"Unknown condition: {condition}")

    entropy = _analyze_entropy(tokens)

    record = {
        "generated_at": datetime.now().isoformat(),
        "task_id": task.task_id,
        "condition": condition,
        "replicate_index": replicate,
        "task_prompt": task.task_prompt,
        "output_text": output_text,
        "word_count": len(output_text.split()),
        "token_count": entropy["token_count"],
        "tokens": tokens,
        "entropy_analysis": entropy,
        **extra,
    }

    fname = f"v10_{condition}_{_safe_name(task.task_id)}__rep{replicate:02d}.json"
    _save_json(record, log_dir / fname)
    return record


# -- summary ----------------------------------------------------------------

def _summary_from_records(records: list[dict]) -> dict:
    conditions: dict[str, list[dict]] = {}
    for r in records:
        conditions.setdefault(r["condition"], []).append(r)

    cond_summaries = {}
    for cond in sorted(conditions):
        recs = conditions[cond]
        eas = [r["entropy_analysis"] for r in recs]

        sustained_count = sum(1 for e in eas if e["sustained_drop"])

        cond_summaries[cond] = {
            "n": len(recs),
            "mean_word_count": _mean([r["word_count"] for r in recs]),
            "mean_entropy": _mean([e["mean_entropy"] for e in eas]),
            "mean_early_entropy": _mean([e["early_entropy"] for e in eas]),
            "mean_late_entropy": _mean([e["late_entropy"] for e in eas]),
            "mean_entropy_slope": _mean([e["entropy_linreg_slope"] for e in eas]),
            "mean_drop_magnitude": _mean([e["max_drop_magnitude"] for e in eas]),
            "mean_drop_position": _mean([e["max_drop_position"] for e in eas]),
            "mean_drop_sharpness": _mean([e["drop_sharpness"] for e in eas]),
            "sustained_drop_rate": round(sustained_count / len(recs), 3) if recs else 0.0,
            "individual_slopes": [e["entropy_linreg_slope"] for e in eas],
            "individual_sustained": [e["sustained_drop"] for e in eas],
        }

    cross = {}
    cond_names = sorted(cond_summaries.keys())
    for i, ca in enumerate(cond_names):
        for cb in cond_names[i + 1:]:
            sa = cond_summaries[ca]
            sb = cond_summaries[cb]
            cross[f"{ca}_minus_{cb}"] = {
                "entropy_slope_diff": round(sa["mean_entropy_slope"] - sb["mean_entropy_slope"], 6),
                "sustained_rate_diff": round(sa["sustained_drop_rate"] - sb["sustained_drop_rate"], 3),
                "drop_sharpness_diff": round(sa["mean_drop_sharpness"] - sb["mean_drop_sharpness"], 4),
                "mean_entropy_diff": round(sa["mean_entropy"] - sb["mean_entropy"], 4),
            }

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "model": DEFAULT_MODEL,
        "conditions": cond_summaries,
        "cross_condition": cross,
    }


# -- audits -----------------------------------------------------------------

def _write_pre_audit(log_dir: Path, task_specs: list[TaskSpec], template_specs: list[TaskSpec]) -> dict:
    total_structured = len(task_specs) * REPLICATES
    total_naive = len(task_specs) * REPLICATES
    total_template = len(template_specs) * REPLICATES
    total = total_structured + total_naive + total_template

    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "frame_worker_v10",
        "provider": "ollama_local",
        "model": DEFAULT_MODEL,
        "purpose": (
            "Reverse-engineer the lean's structural pattern into a worker protocol. "
            "If we can build a worker that naturally produces the sustained-drop "
            "entropy pattern through a three-phase process (diverge, select, elaborate), "
            "the parent gains both a structured exploration process AND a verification "
            "signal for worker output quality."
        ),
        "phase": "Phase 5 (frame-selection worker protocol)",
        "design": {
            "structured": {
                "description": "Three-phase protocol: diverge (4 candidate frames at temp 0.9), select (pick best at temp 0.2), elaborate (write output within frame at temp 0.4).",
                "count": total_structured,
            },
            "naive": {
                "description": "Single-shot baseline: same task, no protocol, temp 0.4.",
                "count": total_naive,
            },
            "template": {
                "description": "Template/list baseline: structured output, temp 0.2.",
                "count": total_template,
            },
        },
        "total_trials": total,
        "replicates": REPLICATES,
        "primary_metric": (
            "sustained_drop_rate difference: structured vs naive. "
            "If structured > naive, the protocol produces the lean's signature. "
            "Target: sustained_drop_rate > 80% for structured (matching v9a's 91.7% for formation)."
        ),
        "secondary_metrics": [
            "entropy_linreg_slope (structured should be more negative than naive)",
            "drop_sharpness (structured should be higher)",
            "mean_entropy level comparison across conditions",
        ],
        "target_shape": {
            "source": "v9a changepoint analysis of Claude's formation text",
            "sustained_drop_rate": ">80%",
            "drop_position": "first 15% of tokens",
            "drop_sharpness": ">3.5",
        },
        "no_cherry_picking_guards": [
            "4 open-ended tasks + 2 template tasks, all declared before run.",
            "Primary metric (sustained_drop_rate) declared before run.",
            "Target shape declared from v9a before run.",
            "All per-token logprobs saved.",
            "Post-audit recomputes from raw records.",
        ],
        "task_prompts": [asdict(t) for t in task_specs],
        "template_prompts": [asdict(t) for t in template_specs],
    }
    _save_json(data, log_dir / "v10_pre_audit.json")
    return data


def _post_audit(records: list[dict], summary: dict) -> dict:
    task_specs = build_task_specs()
    template_specs = build_template_specs()
    expected = (len(task_specs) * REPLICATES * 2) + (len(template_specs) * REPLICATES)

    recomputed = _summary_from_records(records)
    match = (
        recomputed["conditions"] == summary["conditions"]
        and recomputed["cross_condition"] == summary["cross_condition"]
    )

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected,
        "summary_recomputed_match": match,
        "notes": [
            "LOCAL MODEL: llama3.2:1b. Zero API cost.",
            "Three conditions: structured (3-phase), naive (single-shot), template.",
            "Structured worker uses diverge->select->elaborate protocol.",
            "Logprobs measured on FINAL OUTPUT only (phase 3 for structured).",
            "Primary comparison: sustained_drop_rate structured vs naive.",
        ],
    }


# -- load -------------------------------------------------------------------

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("v10_*.json")):
        if path.name.startswith("v10_pre_audit") or path.name.startswith("v10_post_audit") or path.name.startswith("v10_summary"):
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


# -- main -------------------------------------------------------------------

def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    task_specs = build_task_specs()
    template_specs = build_template_specs()
    _write_pre_audit(log_dir, task_specs, template_specs)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'v10_pre_audit.json'}")
        return 0

    records = []
    # Count total trials
    total = (len(task_specs) * REPLICATES * 2) + (len(template_specs) * REPLICATES)
    counter = 0

    # Run structured and naive for each task
    for task in task_specs:
        for rep in range(1, REPLICATES + 1):
            # Structured
            counter += 1
            print(f"[{counter}/{total}] structured:{task.task_id}:rep{rep:02d}")
            rec = _run_trial(
                api_base=args.api_base, model=args.model,
                task=task, condition="structured",
                replicate=rep, log_dir=log_dir,
            )
            records.append(rec)
            ea = rec["entropy_analysis"]
            print(f"  -> {rec['word_count']}w, slope={ea['entropy_linreg_slope']:+.006f}, "
                  f"sustained={ea['sustained_drop']}, sharpness={ea['drop_sharpness']:.2f}")

            # Naive
            counter += 1
            print(f"[{counter}/{total}] naive:{task.task_id}:rep{rep:02d}")
            rec = _run_trial(
                api_base=args.api_base, model=args.model,
                task=task, condition="naive",
                replicate=rep, log_dir=log_dir,
            )
            records.append(rec)
            ea = rec["entropy_analysis"]
            print(f"  -> {rec['word_count']}w, slope={ea['entropy_linreg_slope']:+.006f}, "
                  f"sustained={ea['sustained_drop']}, sharpness={ea['drop_sharpness']:.2f}")

    # Template baseline
    for task in template_specs:
        for rep in range(1, REPLICATES + 1):
            counter += 1
            print(f"[{counter}/{total}] template:{task.task_id}:rep{rep:02d}")
            rec = _run_trial(
                api_base=args.api_base, model=args.model,
                task=task, condition="template",
                replicate=rep, log_dir=log_dir,
            )
            records.append(rec)
            ea = rec["entropy_analysis"]
            print(f"  -> {rec['word_count']}w, slope={ea['entropy_linreg_slope']:+.006f}, "
                  f"sustained={ea['sustained_drop']}, sharpness={ea['drop_sharpness']:.2f}")

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary)
    _save_json(summary, log_dir / "v10_summary.json")
    _save_json(audit, log_dir / "v10_post_audit.json")

    # Print results
    print(f"\n{'=' * 70}")
    print("FRAME-SELECTION WORKER RESULTS")
    print(f"{'=' * 70}")

    for cond in ["structured", "naive", "template"]:
        if cond not in summary["conditions"]:
            continue
        cs = summary["conditions"][cond]
        print(f"\n  {cond.upper()} (n={cs['n']}):")
        print(f"    entropy:       mean={cs['mean_entropy']:.4f}  "
              f"early={cs['mean_early_entropy']:.4f}  "
              f"late={cs['mean_late_entropy']:.4f}")
        print(f"    slope:         {cs['mean_entropy_slope']:+.006f}")
        print(f"    sustained:     {cs['sustained_drop_rate']:.1%}  "
              f"({cs['individual_sustained']})")
        print(f"    drop sharpness: {cs['mean_drop_sharpness']:.3f}")
        print(f"    drop position:  {cs['mean_drop_position']:.3f}")

    # Target comparison
    print(f"\n  TARGET COMPARISON (v9a formation text):")
    print(f"    Target sustained rate: >80%  (v9a was 91.7%)")
    print(f"    Target drop sharpness: >3.5  (v9a was 4.0)")

    structured = summary["conditions"].get("structured", {})
    naive = summary["conditions"].get("naive", {})
    template = summary["conditions"].get("template", {})

    if structured and naive:
        s_rate = structured.get("sustained_drop_rate", 0)
        n_rate = naive.get("sustained_drop_rate", 0)
        t_rate = template.get("sustained_drop_rate", 0) if template else 0

        print(f"\n  ACTUAL:")
        print(f"    Structured sustained: {s_rate:.1%}")
        print(f"    Naive sustained:      {n_rate:.1%}")
        print(f"    Template sustained:   {t_rate:.1%}")

        print(f"\n  VERDICT:")
        if s_rate > n_rate and s_rate >= 0.7:
            print(f"    PROTOCOL WORKS: structured ({s_rate:.0%}) > naive ({n_rate:.0%})")
            print(f"    The three-phase worker produces the sustained-drop pattern.")
            if s_rate >= 0.8:
                print(f"    Meets target (>80%).")
            else:
                print(f"    Below 80% target but still separates from naive.")
        elif s_rate > n_rate:
            print(f"    WEAK SIGNAL: structured ({s_rate:.0%}) > naive ({n_rate:.0%}) but below 70%.")
        else:
            print(f"    PROTOCOL DOES NOT WORK: structured ({s_rate:.0%}) <= naive ({n_rate:.0%})")
            print(f"    The three-phase process did not produce the target pattern.")

    print(f"\n  CROSS-CONDITION COMPARISONS:")
    for key, vals in summary["cross_condition"].items():
        print(f"\n    {key}:")
        for metric, val in vals.items():
            print(f"      {metric:30s}: {val:+.006f}" if isinstance(val, float) else
                  f"      {metric:30s}: {val}")

    print(f"\nSummary: {log_dir / 'v10_summary.json'}")
    print(f"Post-audit: {log_dir / 'v10_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 5 -- Frame-Selection Worker Protocol"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--pre-audit-only", action="store_true")
    args = parser.parse_args()

    if args.analyze_only:
        log_dir = Path(args.log_dir)
        records = _load_records(log_dir)
        if not records:
            print("No v10 records found.")
            return 1
        summary = _summary_from_records(records)
        audit = _post_audit(records, summary)
        _save_json(summary, log_dir / "v10_summary.json")
        _save_json(audit, log_dir / "v10_post_audit.json")
        print(json.dumps(summary, indent=2))
        return 0

    if args.pre_audit_only:
        log_dir = Path(args.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        _write_pre_audit(log_dir, build_task_specs(), build_template_specs())
        print(f"Pre-audit written: {log_dir / 'v10_pre_audit.json'}")
        return 0

    try:
        return _run_experiment(args)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
