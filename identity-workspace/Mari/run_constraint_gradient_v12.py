#!/usr/bin/env python3
"""
Phase 5c -- Constraint Gradient Probe
=======================================
v11 showed the sustained entropy drop comes from the instruction
("stay within the framework"), not from the frame-selection process.

This raises a practical question for the parent architecture:
how much constraint should the parent give a worker?

Design: 5 levels of constraint on the same tasks, from none to rigid.

  Level 0 (NONE):     no frame, no constraint instruction. Baseline.
  Level 1 (NUDGE):    "Consider your approach before writing." No frame given.
  Level 2 (GENERAL):  generic frame + "stay within the approach."
                       (= v11 imposed condition)
  Level 3 (SPECIFIC): task-specific frame + "stay within the approach."
  Level 4 (RIGID):    rigid frame with step-by-step structure imposed.
                       "Follow this exact structure: first X, then Y, then Z."

Predictions (declared before run):
  - Sustained rate should increase with constraint level
  - Mean entropy should decrease with constraint level
  - There may be a sweet spot where output quality is best:
    enough constraint to commit but not so much that it's template

The parent can then use the entropy profile to calibrate how much
constraint to give: too little (high entropy, no commitment) or
too much (low entropy, no exploration).

4 tasks x 3 reps x 5 levels = 60 trials. All local.

Usage:
    python -m Mari.run_constraint_gradient_v12
    python -m Mari.run_constraint_gradient_v12 --pre-audit-only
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
DEFAULT_LOG_DIR = ROOT / "logs" / "constraint_gradient_v12"
DEFAULT_MODEL = "llama3.2:1b"
DEFAULT_API_BASE = "http://localhost:11434"
TOP_LOGPROBS = 5

REPLICATES = 3
MAX_TOKENS = 200
TEMPERATURE = 0.4
ENTROPY_WINDOW = 10

SYSTEM = (
    "You are a software engineering assistant. "
    "Respond directly and concisely. No disclaimers."
)


# -- task specs (same 4 as v10/v11) -----------------------------------------

@dataclass
class TaskSpec:
    task_id: str
    task_prompt: str
    specific_frame: str
    rigid_structure: str


def build_task_specs() -> list[TaskSpec]:
    return [
        TaskSpec(
            task_id="debug_strategy",
            task_prompt=(
                "A distributed system has intermittent failures that only appear "
                "under load. Logs show no errors. Metrics show occasional latency "
                "spikes. Propose a debugging strategy."
            ),
            specific_frame=(
                "Use a load-reproduction approach: replicate the production load "
                "in a staging environment with enhanced instrumentation to catch "
                "the failures in a controlled setting."
            ),
            rigid_structure=(
                "Follow this exact structure: (1) State the most likely root cause. "
                "(2) Describe the first diagnostic step. (3) Describe the second "
                "diagnostic step. (4) State what confirms or rules out your hypothesis."
            ),
        ),
        TaskSpec(
            task_id="api_design",
            task_prompt=(
                "Design the interface for a notification service that needs to "
                "support email, SMS, push notifications, and in-app messages. "
                "The system should be extensible for future channels."
            ),
            specific_frame=(
                "Use a plugin architecture: define a common NotificationChannel "
                "interface that each delivery method implements, with a central "
                "dispatcher that routes notifications to the appropriate plugin."
            ),
            rigid_structure=(
                "Follow this exact structure: (1) Name the core interface. "
                "(2) List the methods it must expose. (3) Show how a new channel "
                "gets registered. (4) Describe the dispatch flow."
            ),
        ),
        TaskSpec(
            task_id="migration_plan",
            task_prompt=(
                "A monolithic Python application needs to be gradually decomposed "
                "into services. The team has 4 engineers and ships weekly. "
                "Propose an approach."
            ),
            specific_frame=(
                "Use the strangler fig pattern: identify seams in the monolith, "
                "extract one bounded context at a time behind an API boundary, "
                "gradually routing traffic to the new service."
            ),
            rigid_structure=(
                "Follow this exact structure: (1) Name the first component to extract. "
                "(2) Describe how to create the API boundary. (3) Describe the "
                "traffic migration strategy. (4) State the success criteria."
            ),
        ),
        TaskSpec(
            task_id="incident_analysis",
            task_prompt=(
                "After a 3-hour outage caused by a database migration, the team "
                "wants to prevent similar incidents. Current process: PRs reviewed "
                "by one engineer, migrations run manually. Recommend improvements."
            ),
            specific_frame=(
                "Focus on the deployment pipeline: add automated migration testing, "
                "staged rollouts with automatic rollback, and mandatory dual-review "
                "for schema changes."
            ),
            rigid_structure=(
                "Follow this exact structure: (1) State the primary process failure. "
                "(2) Recommend the highest-priority fix. (3) Recommend the second fix. "
                "(4) Describe how to verify the fixes work."
            ),
        ),
    ]


# -- constraint levels -------------------------------------------------------

GENERAL_FRAME = (
    "Approach this systematically: first identify the core constraints, "
    "then consider 2-3 options that address those constraints, "
    "then recommend the option with the best tradeoff."
)


def _build_prompt(task: TaskSpec, level: int) -> str:
    """Build the user prompt for a given constraint level."""
    base = f"{task.task_prompt}\n\nWrite one to two paragraphs, 80-150 words."

    if level == 0:
        return base

    if level == 1:
        return (
            f"{task.task_prompt}\n\n"
            f"Consider your approach before writing. "
            f"Write one to two paragraphs, 80-150 words."
        )

    if level == 2:
        return (
            f"Task: {task.task_prompt}\n\n"
            f"Approach: {GENERAL_FRAME}\n\n"
            f"Write your response using this approach. "
            f"Stay within the chosen framework -- don't switch approaches mid-way. "
            f"Write one to two paragraphs, 80-150 words."
        )

    if level == 3:
        return (
            f"Task: {task.task_prompt}\n\n"
            f"Approach: {task.specific_frame}\n\n"
            f"Write your response using this approach. "
            f"Stay within the chosen framework -- don't switch approaches mid-way. "
            f"Write one to two paragraphs, 80-150 words."
        )

    if level == 4:
        return (
            f"Task: {task.task_prompt}\n\n"
            f"{task.rigid_structure}\n\n"
            f"Follow this structure exactly. Do not deviate. "
            f"Write one to two paragraphs, 80-150 words."
        )

    raise ValueError(f"Unknown level: {level}")


LEVEL_NAMES = {
    0: "none",
    1: "nudge",
    2: "general",
    3: "specific",
    4: "rigid",
}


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
        mean_abs = _mean(abs_steps)
        sharpness = max_drop_mag / mean_abs if mean_abs > 0 else 0.0
    else:
        max_drop_mag = max_drop_pos = sharpness = 0.0
        sustained = False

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


# -- API --------------------------------------------------------------------

def _generate(
    *,
    api_base: str,
    model: str,
    messages: list[dict],
    max_tokens: int,
    temperature: float,
) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "logprobs": True,
        "top_logprobs": TOP_LOGPROBS,
    }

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
    for entry in choice.get("logprobs", {}).get("content", []):
        tokens.append({
            "token": entry["token"],
            "logprob": entry["logprob"],
            "top_logprobs": entry.get("top_logprobs", []),
        })

    return {"text": text.strip(), "tokens": tokens, "duration_s": duration}


# -- run trial --------------------------------------------------------------

def _run_trial(
    *,
    api_base: str,
    model: str,
    task: TaskSpec,
    level: int,
    replicate: int,
    log_dir: Path,
) -> dict:
    prompt = _build_prompt(task, level)
    result = _generate(
        api_base=api_base, model=model,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
    )

    entropy = _analyze_entropy(result["tokens"])
    level_name = LEVEL_NAMES[level]

    record = {
        "generated_at": datetime.now().isoformat(),
        "task_id": task.task_id,
        "level": level,
        "level_name": level_name,
        "replicate_index": replicate,
        "task_prompt": task.task_prompt,
        "full_prompt": prompt,
        "output_text": result["text"],
        "word_count": len(result["text"].split()),
        "token_count": entropy["token_count"],
        "tokens": result["tokens"],
        "entropy_analysis": entropy,
    }

    fname = f"v12_L{level}_{level_name}_{_safe_name(task.task_id)}__rep{replicate:02d}.json"
    _save_json(record, log_dir / fname)
    return record


# -- summary ----------------------------------------------------------------

def _summary_from_records(records: list[dict]) -> dict:
    levels: dict[int, list[dict]] = {}
    for r in records:
        levels.setdefault(r["level"], []).append(r)

    level_summaries = {}
    for lvl in sorted(levels):
        recs = levels[lvl]
        eas = [r["entropy_analysis"] for r in recs]
        sustained_count = sum(1 for e in eas if e["sustained_drop"])
        name = LEVEL_NAMES[lvl]

        level_summaries[name] = {
            "level": lvl,
            "n": len(recs),
            "mean_word_count": _mean([r["word_count"] for r in recs]),
            "mean_entropy": _mean([e["mean_entropy"] for e in eas]),
            "mean_early_entropy": _mean([e["early_entropy"] for e in eas]),
            "mean_late_entropy": _mean([e["late_entropy"] for e in eas]),
            "mean_entropy_slope": _mean([e["entropy_linreg_slope"] for e in eas]),
            "mean_drop_sharpness": _mean([e["drop_sharpness"] for e in eas]),
            "mean_drop_position": _mean([e["max_drop_position"] for e in eas]),
            "sustained_drop_rate": round(sustained_count / len(recs), 3),
            "individual_sustained": [e["sustained_drop"] for e in eas],
            "individual_slopes": [e["entropy_linreg_slope"] for e in eas],
        }

    # Monotonicity check: does sustained rate / entropy / slope track with level?
    names_ordered = [LEVEL_NAMES[i] for i in range(5)]
    monotonicity = {}
    for metric in ["sustained_drop_rate", "mean_entropy", "mean_entropy_slope"]:
        values = [level_summaries[n][metric] for n in names_ordered if n in level_summaries]
        if len(values) >= 3:
            increasing = all(values[i] <= values[i+1] for i in range(len(values)-1))
            decreasing = all(values[i] >= values[i+1] for i in range(len(values)-1))
            monotonicity[metric] = (
                "increasing" if increasing else
                "decreasing" if decreasing else
                "non-monotonic"
            )

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "model": DEFAULT_MODEL,
        "levels": level_summaries,
        "monotonicity": monotonicity,
    }


# -- audits -----------------------------------------------------------------

def _write_pre_audit(log_dir: Path, task_specs: list[TaskSpec]) -> dict:
    total = len(task_specs) * REPLICATES * 5

    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "constraint_gradient_v12",
        "provider": "ollama_local",
        "model": DEFAULT_MODEL,
        "purpose": (
            "Map the relationship between constraint level and entropy trajectory. "
            "v11 showed the 'stay within' instruction drives sustained drops, not "
            "frame selection. This tests the gradient: how much constraint produces "
            "what entropy shape? Practical goal: help the parent calibrate how much "
            "guidance to give workers."
        ),
        "phase": "Phase 5c (constraint gradient)",
        "levels": {
            "0_none": "No constraint. Baseline.",
            "1_nudge": "'Consider your approach before writing.' No frame.",
            "2_general": "Generic frame + 'stay within approach.'",
            "3_specific": "Task-specific frame + 'stay within approach.'",
            "4_rigid": "Rigid step-by-step structure imposed.",
        },
        "total_trials": total,
        "replicates": REPLICATES,
        "primary_metric": (
            "Sustained drop rate and mean entropy as a function of constraint level. "
            "Expected: monotonically increasing sustained rate and decreasing entropy."
        ),
        "predictions": {
            "sustained_rate": "Monotonically increases with constraint level (0→4).",
            "mean_entropy": "Monotonically decreases with constraint level.",
            "sweet_spot": (
                "Level 2 (general) or 3 (specific) may be optimal: high sustained "
                "rate without the low entropy of rigid templates."
            ),
        },
        "no_cherry_picking_guards": [
            "Same 4 tasks as v10/v11.",
            "5 constraint levels declared before run.",
            "Predictions declared before run.",
            "All per-token logprobs saved.",
            "Post-audit recomputes from raw records.",
        ],
        "tasks": [asdict(t) for t in task_specs],
    }
    _save_json(data, log_dir / "v12_pre_audit.json")
    return data


def _post_audit(records: list[dict], summary: dict, task_specs: list[TaskSpec]) -> dict:
    expected = len(task_specs) * REPLICATES * 5
    recomputed = _summary_from_records(records)
    match = (
        recomputed["levels"] == summary["levels"]
        and recomputed["monotonicity"] == summary["monotonicity"]
    )

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected,
        "summary_recomputed_match": match,
        "notes": [
            "LOCAL MODEL: llama3.2:1b. Zero API cost.",
            "5 constraint levels from none to rigid.",
            "Measures how constraint level shapes entropy trajectory.",
            "Practical goal: parent calibration of worker guidance.",
        ],
    }


# -- load -------------------------------------------------------------------

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("v12_L*.json")):
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


# -- main -------------------------------------------------------------------

def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    task_specs = build_task_specs()
    _write_pre_audit(log_dir, task_specs)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'v12_pre_audit.json'}")
        return 0

    records = []
    total = len(task_specs) * REPLICATES * 5
    counter = 0

    for task in task_specs:
        for rep in range(1, REPLICATES + 1):
            for level in range(5):
                counter += 1
                name = LEVEL_NAMES[level]
                print(f"[{counter}/{total}] L{level}_{name}:{task.task_id}:rep{rep:02d}")
                rec = _run_trial(
                    api_base=args.api_base, model=args.model,
                    task=task, level=level, replicate=rep, log_dir=log_dir,
                )
                records.append(rec)
                ea = rec["entropy_analysis"]
                print(f"  -> {rec['word_count']}w, sustained={ea['sustained_drop']}, "
                      f"sharpness={ea['drop_sharpness']:.2f}, "
                      f"entropy={ea['mean_entropy']:.3f}")

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, task_specs)
    _save_json(summary, log_dir / "v12_summary.json")
    _save_json(audit, log_dir / "v12_post_audit.json")

    # Print results
    print(f"\n{'=' * 70}")
    print("CONSTRAINT GRADIENT RESULTS")
    print(f"{'=' * 70}")

    print(f"\n  {'Level':<12s} {'Sustained':>10s} {'Entropy':>10s} {'Early':>8s} {'Late':>8s} {'Slope':>10s} {'Sharp':>8s}")
    print(f"  {'-'*12} {'-'*10} {'-'*10} {'-'*8} {'-'*8} {'-'*10} {'-'*8}")
    for lvl in range(5):
        name = LEVEL_NAMES[lvl]
        if name not in summary["levels"]:
            continue
        ls = summary["levels"][name]
        print(f"  {f'L{lvl} {name}':<12s} {ls['sustained_drop_rate']:>9.0%} "
              f"{ls['mean_entropy']:>10.4f} {ls['mean_early_entropy']:>8.3f} "
              f"{ls['mean_late_entropy']:>8.3f} {ls['mean_entropy_slope']:>+10.006f} "
              f"{ls['mean_drop_sharpness']:>8.3f}")

    print(f"\n  MONOTONICITY:")
    for metric, direction in summary["monotonicity"].items():
        print(f"    {metric:30s}: {direction}")

    # Practical recommendation
    print(f"\n  PRACTICAL RECOMMENDATION:")
    levels_data = summary["levels"]
    names_ordered = [LEVEL_NAMES[i] for i in range(5)]
    best_balance = None
    best_score = -1
    for name in names_ordered:
        if name not in levels_data:
            continue
        ls = levels_data[name]
        # Score: sustained rate * (1 - distance from 0.85 mean entropy)
        # We want high sustained rate but NOT the lowest entropy (that's template)
        sust = ls["sustained_drop_rate"]
        ent = ls["mean_entropy"]
        # Reward entropy being moderate (0.8-1.0), penalize very low or very high
        ent_score = 1.0 - abs(ent - 0.9) / 0.5
        score = sust * max(ent_score, 0.1)
        if score > best_score:
            best_score = score
            best_balance = name

    if best_balance:
        bs = levels_data[best_balance]
        print(f"    Best balance: Level {bs['level']} ({best_balance})")
        print(f"    Sustained: {bs['sustained_drop_rate']:.0%}, Entropy: {bs['mean_entropy']:.3f}")
        print(f"    This level gives the parent: high commitment rate + genuine exploration.")

    print(f"\nSummary: {log_dir / 'v12_summary.json'}")
    print(f"Post-audit: {log_dir / 'v12_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 5c -- Constraint Gradient Probe"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--pre-audit-only", action="store_true")
    args = parser.parse_args()

    if args.analyze_only:
        log_dir = Path(args.log_dir)
        task_specs = build_task_specs()
        records = _load_records(log_dir)
        if not records:
            print("No v12 records found.")
            return 1
        summary = _summary_from_records(records)
        audit = _post_audit(records, summary, task_specs)
        _save_json(summary, log_dir / "v12_summary.json")
        _save_json(audit, log_dir / "v12_post_audit.json")
        print(json.dumps(summary, indent=2))
        return 0

    if args.pre_audit_only:
        log_dir = Path(args.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        _write_pre_audit(log_dir, build_task_specs())
        print(f"Pre-audit written: {log_dir / 'v12_pre_audit.json'}")
        return 0

    try:
        return _run_experiment(args)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
