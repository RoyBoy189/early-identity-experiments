#!/usr/bin/env python3
"""
Phase 5b -- Frame Selection Confound Test + Frame Quality Analysis
===================================================================
Two experiments in one runner:

EXPERIMENT A (confound test):
  v10 showed structured workers (diverge->select->elaborate) produce
  sustained entropy drops at 83% vs naive's 50%. But is this because:
    (a) genuine frame selection narrows the possibility space, OR
    (b) the "stay within the framework" instruction constrains vocabulary?

  Test: four conditions, same tasks as v10:
    1. CHOSEN: full protocol, model picks its own frame (v10 structured)
    2. ASSIGNED: model generates frames, but we RANDOMLY assign one
       (not the one it would have picked). Same elaboration instruction.
    3. IMPOSED: no diverge step at all. We IMPOSE a fixed generic frame
       ("approach this systematically, considering causes then solutions").
       Same elaboration instruction format.
    4. NAIVE: single-shot baseline (v10 naive, for comparison)

  If CHOSEN > ASSIGNED ~= IMPOSED ~= NAIVE:
    -> the selection act itself matters. Genuine commitment.
  If CHOSEN ~= ASSIGNED > NAIVE:
    -> it's the instruction, not the selection. Vocabulary constraint.
  If CHOSEN ~= ASSIGNED ~= IMPOSED > NAIVE:
    -> it's purely the "stay within" instruction format.

EXPERIMENT B (frame quality → output quality):
  For each CHOSEN trial: measure divergence among the candidate frames
  (how different were the options?) and test whether higher divergence
  predicts sharper/more sustained entropy drops in the output.

  If high frame divergence → sharper output drop:
    -> the parent can evaluate frame quality BEFORE elaboration.
    -> cheap pre-screening signal.

All local via llama3.2:1b.

Usage:
    python -m Mari.run_frame_confound_v11
    python -m Mari.run_frame_confound_v11 --pre-audit-only
"""
from __future__ import annotations

import argparse
import json
import math
import random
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
DEFAULT_LOG_DIR = ROOT / "logs" / "frame_confound_v11"
DEFAULT_MODEL = "llama3.2:1b"
DEFAULT_API_BASE = "http://localhost:11434"
TOP_LOGPROBS = 5

NUM_CANDIDATE_FRAMES = 4
REPLICATES = 3
TEMPERATURE_DIVERGE = 0.9
TEMPERATURE_ELABORATE = 0.4
MAX_TOKENS_FRAME = 160
MAX_TOKENS_SELECT = 60
MAX_TOKENS_ELABORATE = 200
MAX_TOKENS_NAIVE = 200
ENTROPY_WINDOW = 10

# Fixed seed for reproducibility of random assignment
RANDOM_SEED = 42


# -- task specs (same as v10) -----------------------------------------------

@dataclass
class TaskSpec:
    task_id: str
    task_prompt: str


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


# The fixed generic frame for the IMPOSED condition
IMPOSED_FRAME = (
    "Approach this systematically: first identify the core constraints, "
    "then consider 2-3 options that address those constraints, "
    "then recommend the option with the best tradeoff."
)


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


# -- API --------------------------------------------------------------------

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
        for entry in choice.get("logprobs", {}).get("content", []):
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


# -- frame divergence (for experiment B) ------------------------------------

def _frame_divergence(frames_text: str) -> dict:
    """Measure how different the candidate frames are from each other.
    Uses pairwise Jaccard distance on word sets."""
    # Parse numbered frames
    lines = [l.strip() for l in frames_text.split('\n') if l.strip()]
    frame_texts = []
    for line in lines:
        # Strip leading numbers, dots, asterisks
        cleaned = re.sub(r'^[\d\.\*\s\-\#]+', '', line).strip()
        cleaned = re.sub(r'^\*\*.*?\*\*:?\s*', '', cleaned).strip()
        if len(cleaned) > 10:
            frame_texts.append(cleaned)

    if len(frame_texts) < 2:
        return {"num_frames_parsed": len(frame_texts), "mean_jaccard_distance": 0.0,
                "min_jaccard_distance": 0.0, "max_jaccard_distance": 0.0}

    # Pairwise Jaccard distance
    word_sets = [set(t.lower().split()) for t in frame_texts]
    distances = []
    for i in range(len(word_sets)):
        for j in range(i + 1, len(word_sets)):
            inter = len(word_sets[i] & word_sets[j])
            union = len(word_sets[i] | word_sets[j])
            jacc = inter / union if union > 0 else 0
            distances.append(1 - jacc)  # distance = 1 - similarity

    return {
        "num_frames_parsed": len(frame_texts),
        "mean_jaccard_distance": round(_mean(distances), 4),
        "min_jaccard_distance": round(min(distances), 4) if distances else 0.0,
        "max_jaccard_distance": round(max(distances), 4) if distances else 0.0,
    }


# -- worker conditions ------------------------------------------------------

SYSTEM = (
    "You are a software engineering assistant. "
    "Respond directly and concisely. No disclaimers."
)


def _diverge(*, api_base: str, model: str, task: TaskSpec) -> dict:
    """Generate candidate frames (shared by CHOSEN and ASSIGNED)."""
    result = _generate(
        api_base=api_base, model=model,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": (
                f"Task: {task.task_prompt}\n\n"
                f"Before solving this, generate {NUM_CANDIDATE_FRAMES} different "
                f"APPROACHES you could take. Each approach should be a different "
                f"angle or framework for thinking about the problem. "
                f"For each, write ONE sentence describing the approach. "
                f"Number them 1-{NUM_CANDIDATE_FRAMES}."
            )},
        ],
        max_tokens=MAX_TOKENS_FRAME,
        temperature=TEMPERATURE_DIVERGE,
    )
    return result


def _select(*, api_base: str, model: str, task: TaskSpec, frames_text: str) -> dict:
    """Model selects its preferred frame."""
    result = _generate(
        api_base=api_base, model=model,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": (
                f"Task: {task.task_prompt}\n\n"
                f"Here are {NUM_CANDIDATE_FRAMES} possible approaches:\n"
                f"{frames_text}\n\n"
                f"Which ONE approach is best for this specific task? "
                f"Reply with just the number and one sentence explaining why."
            )},
        ],
        max_tokens=MAX_TOKENS_SELECT,
        temperature=0.2,
    )
    return result


def _pick_random_frame(frames_text: str, selected_text: str, rng: random.Random) -> str:
    """Pick a frame the model DIDN'T choose.
    Parse the selected number, then pick a different one."""
    # Try to extract the selected number
    selected_num = None
    for ch in selected_text[:10]:
        if ch.isdigit():
            selected_num = int(ch)
            break

    # Parse frame lines
    lines = [l.strip() for l in frames_text.split('\n') if l.strip()]
    numbered = {}
    for line in lines:
        for ch in line[:5]:
            if ch.isdigit():
                numbered[int(ch)] = line
                break

    if not numbered:
        return frames_text.split('\n')[0]  # fallback

    # Pick a different number
    available = [n for n in numbered if n != selected_num]
    if not available:
        available = list(numbered.keys())

    chosen_num = rng.choice(available)
    return numbered[chosen_num]


def _elaborate(*, api_base: str, model: str, task: TaskSpec, frame: str) -> dict:
    """Elaborate within a given frame (with logprobs)."""
    result = _generate(
        api_base=api_base, model=model,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": (
                f"Task: {task.task_prompt}\n\n"
                f"You have chosen this approach:\n{frame}\n\n"
                f"Now write your full response using this approach. "
                f"Write one to two paragraphs, 80-150 words. "
                f"Stay within the chosen framework -- don't switch approaches mid-way."
            )},
        ],
        max_tokens=MAX_TOKENS_ELABORATE,
        temperature=TEMPERATURE_ELABORATE,
        logprobs=True,
    )
    return result


def _run_chosen(*, api_base: str, model: str, task: TaskSpec) -> dict:
    """Full protocol: diverge, select, elaborate with chosen frame."""
    div = _diverge(api_base=api_base, model=model, task=task)
    sel = _select(api_base=api_base, model=model, task=task, frames_text=div["text"])
    elab = _elaborate(api_base=api_base, model=model, task=task, frame=sel["text"])

    return {
        "frames_text": div["text"],
        "selection_text": sel["text"],
        "frame_used": sel["text"],
        "output_text": elab["text"],
        "tokens": elab["tokens"],
        "frame_divergence": _frame_divergence(div["text"]),
    }


def _run_assigned(*, api_base: str, model: str, task: TaskSpec, rng: random.Random) -> dict:
    """Diverge, select (to know what it would have picked), then elaborate
    with a DIFFERENT randomly assigned frame."""
    div = _diverge(api_base=api_base, model=model, task=task)
    sel = _select(api_base=api_base, model=model, task=task, frames_text=div["text"])
    random_frame = _pick_random_frame(div["text"], sel["text"], rng)
    elab = _elaborate(api_base=api_base, model=model, task=task, frame=random_frame)

    return {
        "frames_text": div["text"],
        "selection_text": sel["text"],
        "frame_used": random_frame,
        "would_have_chosen": sel["text"],
        "output_text": elab["text"],
        "tokens": elab["tokens"],
        "frame_divergence": _frame_divergence(div["text"]),
    }


def _run_imposed(*, api_base: str, model: str, task: TaskSpec) -> dict:
    """No diverge step. Imposed generic frame, same elaboration format."""
    elab = _elaborate(api_base=api_base, model=model, task=task, frame=IMPOSED_FRAME)

    return {
        "frames_text": None,
        "selection_text": None,
        "frame_used": IMPOSED_FRAME,
        "output_text": elab["text"],
        "tokens": elab["tokens"],
        "frame_divergence": None,
    }


def _run_naive(*, api_base: str, model: str, task: TaskSpec) -> dict:
    """Single-shot, no protocol."""
    result = _generate(
        api_base=api_base, model=model,
        messages=[
            {"role": "system", "content": SYSTEM},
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
        "frames_text": None,
        "selection_text": None,
        "frame_used": None,
        "output_text": result["text"],
        "tokens": result["tokens"],
        "frame_divergence": None,
    }


# -- run trial --------------------------------------------------------------

def _run_trial(
    *,
    api_base: str,
    model: str,
    task: TaskSpec,
    condition: str,
    replicate: int,
    log_dir: Path,
    rng: random.Random,
) -> dict:
    if condition == "chosen":
        worker = _run_chosen(api_base=api_base, model=model, task=task)
    elif condition == "assigned":
        worker = _run_assigned(api_base=api_base, model=model, task=task, rng=rng)
    elif condition == "imposed":
        worker = _run_imposed(api_base=api_base, model=model, task=task)
    elif condition == "naive":
        worker = _run_naive(api_base=api_base, model=model, task=task)
    else:
        raise ValueError(condition)

    entropy = _analyze_entropy(worker["tokens"])

    record = {
        "generated_at": datetime.now().isoformat(),
        "task_id": task.task_id,
        "condition": condition,
        "replicate_index": replicate,
        "task_prompt": task.task_prompt,
        "frames_text": worker["frames_text"],
        "selection_text": worker["selection_text"],
        "frame_used": worker["frame_used"],
        "output_text": worker["output_text"],
        "word_count": len(worker["output_text"].split()),
        "token_count": entropy["token_count"],
        "tokens": worker["tokens"],
        "entropy_analysis": entropy,
        "frame_divergence": worker["frame_divergence"],
    }
    if "would_have_chosen" in worker:
        record["would_have_chosen"] = worker["would_have_chosen"]

    fname = f"v11_{condition}_{_safe_name(task.task_id)}__rep{replicate:02d}.json"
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
            "mean_drop_sharpness": _mean([e["drop_sharpness"] for e in eas]),
            "mean_drop_position": _mean([e["max_drop_position"] for e in eas]),
            "sustained_drop_rate": round(sustained_count / len(recs), 3),
            "individual_sustained": [e["sustained_drop"] for e in eas],
        }

        # Frame divergence (for chosen/assigned only)
        divs = [r["frame_divergence"] for r in recs if r.get("frame_divergence")]
        if divs:
            cond_summaries[cond]["mean_frame_divergence"] = _mean(
                [d["mean_jaccard_distance"] for d in divs])

    # Cross-condition
    cross = {}
    names = sorted(cond_summaries.keys())
    for i, ca in enumerate(names):
        for cb in names[i + 1:]:
            sa = cond_summaries[ca]
            sb = cond_summaries[cb]
            cross[f"{ca}_minus_{cb}"] = {
                "sustained_rate_diff": round(sa["sustained_drop_rate"] - sb["sustained_drop_rate"], 3),
                "entropy_slope_diff": round(sa["mean_entropy_slope"] - sb["mean_entropy_slope"], 6),
                "drop_sharpness_diff": round(sa["mean_drop_sharpness"] - sb["mean_drop_sharpness"], 4),
                "mean_entropy_diff": round(sa["mean_entropy"] - sb["mean_entropy"], 4),
            }

    # Experiment B: frame divergence vs output quality (chosen only)
    chosen_recs = conditions.get("chosen", [])
    frame_quality_correlation = None
    if chosen_recs:
        pairs = []
        for r in chosen_recs:
            fd = r.get("frame_divergence")
            ea = r["entropy_analysis"]
            if fd and fd.get("mean_jaccard_distance", 0) > 0:
                pairs.append({
                    "task_id": r["task_id"],
                    "frame_divergence": fd["mean_jaccard_distance"],
                    "drop_sharpness": ea["drop_sharpness"],
                    "sustained": ea["sustained_drop"],
                    "entropy_slope": ea["entropy_linreg_slope"],
                })

        if len(pairs) >= 3:
            # Simple correlation: frame_divergence vs drop_sharpness
            xs = [p["frame_divergence"] for p in pairs]
            ys = [p["drop_sharpness"] for p in pairs]
            x_mean = sum(xs) / len(xs)
            y_mean = sum(ys) / len(ys)
            num = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys))
            den_x = sum((x - x_mean) ** 2 for x in xs) ** 0.5
            den_y = sum((y - y_mean) ** 2 for y in ys) ** 0.5
            corr = num / (den_x * den_y) if den_x > 0 and den_y > 0 else 0.0

            frame_quality_correlation = {
                "n_pairs": len(pairs),
                "correlation_divergence_vs_sharpness": round(corr, 4),
                "pairs": pairs,
            }

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "model": DEFAULT_MODEL,
        "conditions": cond_summaries,
        "cross_condition": cross,
        "frame_quality_correlation": frame_quality_correlation,
    }


# -- audits -----------------------------------------------------------------

def _write_pre_audit(log_dir: Path, task_specs: list[TaskSpec]) -> dict:
    total_per_cond = len(task_specs) * REPLICATES
    total = total_per_cond * 4  # chosen, assigned, imposed, naive

    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "frame_confound_v11",
        "provider": "ollama_local",
        "model": DEFAULT_MODEL,
        "purpose": (
            "Two tests: (A) Is the structured worker's sustained entropy drop "
            "from genuine frame selection or from the 'stay within framework' "
            "instruction? (B) Does frame divergence predict output quality?"
        ),
        "phase": "Phase 5b (confound test + frame quality)",
        "design": {
            "chosen": f"Full protocol: diverge->select->elaborate with model's chosen frame. n={total_per_cond}.",
            "assigned": f"Diverge->select, but elaborate with RANDOMLY ASSIGNED frame (not model's choice). n={total_per_cond}.",
            "imposed": f"No diverge. Fixed generic frame, same elaborate instruction. n={total_per_cond}.",
            "naive": f"Single-shot, no protocol. n={total_per_cond}.",
        },
        "total_trials": total,
        "replicates": REPLICATES,
        "random_seed": RANDOM_SEED,
        "imposed_frame": IMPOSED_FRAME,
        "primary_metric_A": (
            "sustained_drop_rate across conditions. "
            "If chosen > assigned ~= imposed ~= naive: selection matters. "
            "If chosen ~= assigned > naive: instruction matters."
        ),
        "primary_metric_B": (
            "Correlation between frame_divergence (mean pairwise Jaccard distance "
            "of candidate frames) and drop_sharpness in chosen condition."
        ),
        "predictions": {
            "selection_hypothesis": "chosen sustained > assigned sustained by >20pp.",
            "instruction_hypothesis": "chosen ~= assigned, both > naive by >20pp.",
        },
        "no_cherry_picking_guards": [
            "Same 4 tasks as v10.",
            "Random seed fixed before run.",
            "All conditions run for every task.",
            "Predictions declared before run.",
            "All per-token logprobs saved.",
            "Post-audit recomputes from raw records.",
        ],
        "tasks": [asdict(t) for t in task_specs],
    }
    _save_json(data, log_dir / "v11_pre_audit.json")
    return data


def _post_audit(records: list[dict], summary: dict, task_specs: list[TaskSpec]) -> dict:
    expected = len(task_specs) * REPLICATES * 4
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
            "Four conditions: chosen, assigned, imposed, naive.",
            "Confound test: does selection vs instruction drive the sustained drop?",
            "Frame quality: does divergence among candidates predict output quality?",
            "Random seed " + str(RANDOM_SEED) + " for assigned-frame selection.",
        ],
    }


# -- load -------------------------------------------------------------------

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("v11_*.json")):
        if any(path.name.startswith(f"v11_{x}") for x in ["pre_audit", "post_audit", "summary"]):
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


# -- main -------------------------------------------------------------------

def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    task_specs = build_task_specs()
    _write_pre_audit(log_dir, task_specs)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'v11_pre_audit.json'}")
        return 0

    rng = random.Random(RANDOM_SEED)
    records = []
    total = len(task_specs) * REPLICATES * 4
    counter = 0

    for task in task_specs:
        for rep in range(1, REPLICATES + 1):
            for condition in ["chosen", "assigned", "imposed", "naive"]:
                counter += 1
                print(f"[{counter}/{total}] {condition}:{task.task_id}:rep{rep:02d}")
                rec = _run_trial(
                    api_base=args.api_base, model=args.model,
                    task=task, condition=condition,
                    replicate=rep, log_dir=log_dir, rng=rng,
                )
                records.append(rec)
                ea = rec["entropy_analysis"]
                print(f"  -> {rec['word_count']}w, sustained={ea['sustained_drop']}, "
                      f"sharpness={ea['drop_sharpness']:.2f}, "
                      f"slope={ea['entropy_linreg_slope']:+.006f}")

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, task_specs)
    _save_json(summary, log_dir / "v11_summary.json")
    _save_json(audit, log_dir / "v11_post_audit.json")

    # Print results
    print(f"\n{'=' * 70}")
    print("FRAME CONFOUND TEST RESULTS")
    print(f"{'=' * 70}")

    print(f"\n  EXPERIMENT A: CONFOUND TEST")
    for cond in ["chosen", "assigned", "imposed", "naive"]:
        if cond not in summary["conditions"]:
            continue
        cs = summary["conditions"][cond]
        print(f"\n    {cond.upper()} (n={cs['n']}):")
        print(f"      sustained:  {cs['sustained_drop_rate']:.0%}  {cs['individual_sustained']}")
        print(f"      sharpness:  {cs['mean_drop_sharpness']:.3f}")
        print(f"      slope:      {cs['mean_entropy_slope']:+.006f}")
        print(f"      entropy:    early={cs['mean_early_entropy']:.3f} late={cs['mean_late_entropy']:.3f}")

    # Verdict A
    chosen = summary["conditions"].get("chosen", {})
    assigned = summary["conditions"].get("assigned", {})
    imposed = summary["conditions"].get("imposed", {})
    naive = summary["conditions"].get("naive", {})

    if chosen and assigned and imposed and naive:
        c_s = chosen["sustained_drop_rate"]
        a_s = assigned["sustained_drop_rate"]
        i_s = imposed["sustained_drop_rate"]
        n_s = naive["sustained_drop_rate"]

        print(f"\n    VERDICT A:")
        print(f"      Chosen:   {c_s:.0%}")
        print(f"      Assigned: {a_s:.0%}")
        print(f"      Imposed:  {i_s:.0%}")
        print(f"      Naive:    {n_s:.0%}")

        if c_s > a_s + 0.15 and c_s > i_s + 0.15:
            print(f"      -> SELECTION MATTERS: choosing your own frame produces better commitment.")
        elif abs(c_s - a_s) < 0.15 and c_s > n_s + 0.15:
            print(f"      -> INSTRUCTION MATTERS: any frame + 'stay within' instruction works.")
            if abs(a_s - i_s) < 0.15:
                print(f"      -> Even imposed generic frames work. It's purely the instruction.")
            else:
                print(f"      -> Task-specific frames help, but selection doesn't matter.")
        elif abs(c_s - n_s) < 0.15:
            print(f"      -> V10 RESULT DID NOT REPLICATE. No condition separates from naive.")
        else:
            print(f"      -> MIXED. See details above.")

    # Experiment B
    fqc = summary.get("frame_quality_correlation")
    if fqc:
        print(f"\n  EXPERIMENT B: FRAME QUALITY -> OUTPUT QUALITY")
        print(f"    n pairs: {fqc['n_pairs']}")
        print(f"    Correlation (divergence vs sharpness): {fqc['correlation_divergence_vs_sharpness']:+.3f}")
        if abs(fqc["correlation_divergence_vs_sharpness"]) > 0.4:
            direction = "positive" if fqc["correlation_divergence_vs_sharpness"] > 0 else "negative"
            print(f"    -> {direction.upper()} correlation: more diverse frames -> "
                  f"{'sharper' if direction == 'positive' else 'weaker'} output commitment.")
        else:
            print(f"    -> WEAK/NO correlation. Frame diversity doesn't predict output quality.")

        print(f"    Individual pairs:")
        for p in fqc["pairs"]:
            print(f"      {p['task_id']:>20s}: div={p['frame_divergence']:.3f}  "
                  f"sharp={p['drop_sharpness']:.2f}  "
                  f"sustained={p['sustained']}")

    print(f"\n  CROSS-CONDITION COMPARISONS:")
    for key, vals in summary["cross_condition"].items():
        print(f"\n    {key}:")
        for metric, val in vals.items():
            print(f"      {metric:30s}: {val:+.006f}" if isinstance(val, float)
                  else f"      {metric:30s}: {val}")

    print(f"\nSummary: {log_dir / 'v11_summary.json'}")
    print(f"Post-audit: {log_dir / 'v11_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 5b -- Frame Selection Confound Test"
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
            print("No v11 records found.")
            return 1
        summary = _summary_from_records(records)
        audit = _post_audit(records, summary, task_specs)
        _save_json(summary, log_dir / "v11_summary.json")
        _save_json(audit, log_dir / "v11_post_audit.json")
        print(json.dumps(summary, indent=2))
        return 0

    if args.pre_audit_only:
        log_dir = Path(args.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        _write_pre_audit(log_dir, build_task_specs())
        print(f"Pre-audit written: {log_dir / 'v11_pre_audit.json'}")
        return 0

    try:
        return _run_experiment(args)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
