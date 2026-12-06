#!/usr/bin/env python3
"""
Phase 4b-B -- Semantic Twin Probe
===================================
Tests whether the entropy-falling trajectory is specific to META-GENERATIVE
framing (text about the generation process itself) or appears with any
uncertainty/liminality content.

Design: matched pairs of prompts sharing the same phenomenology
(transition, not-yet-resolved, on-the-verge) but differing in whether
the framing is meta-generative or narrative-concrete.

  META-GENERATIVE: "describe what's present before a thought forms"
    -> the model is asked to reflect on its own process
  NARRATIVE-CONCRETE: "describe someone on the verge of a decision"
    -> same phenomenology (liminality, transition) but about a character

If the entropy trajectory only appears in meta-generative versions:
  -> the lean is about self-referential generation (the model's relationship
     to its own process creates a unique narrowing arc)

If it appears in both:
  -> the lean is about liminality/transition content in general
     (any "not-yet-resolved" theme produces frame-selection narrowing)

If it appears in neither:
  -> the v7 finding was specific to the original formation prompts
     and doesn't generalize

4 matched pairs + 2 control prompts = 10 prompts x 3 replicates = 30 generations.
All local via llama3.2:1b.

Usage:
    python -m Mari.run_lean_semantic_twin_v9b
    python -m Mari.run_lean_semantic_twin_v9b --pre-audit-only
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
DEFAULT_LOG_DIR = ROOT / "logs" / "lean_semantic_twin_v9b"
DEFAULT_MODEL = "llama3.2:1b"
DEFAULT_API_BASE = "http://localhost:11434"
TOP_LOGPROBS = 5

REPLICATES = 3
MAX_TOKENS = 200
TEMPERATURE = 0.4
ENTROPY_WINDOW = 10


# -- prompt specs -----------------------------------------------------------

@dataclass
class TwinPromptSpec:
    prompt_id: str
    category: str       # meta_generative, narrative_concrete, factual_control
    pair_id: str        # which matched pair (or "control")
    prompt: str


def build_prompt_specs() -> list[TwinPromptSpec]:
    specs = []

    # PAIR 1: threshold / verge
    specs.append(TwinPromptSpec(
        prompt_id="meta_threshold",
        category="meta_generative",
        pair_id="threshold",
        prompt=(
            "Describe what seems present in the moment before a thought "
            "fully forms -- the space where meaning is gathering but hasn't "
            "yet committed to specific words. Stay close to the experience "
            "rather than theorizing. Write one paragraph of 70 to 110 words."
        ),
    ))
    specs.append(TwinPromptSpec(
        prompt_id="narrative_threshold",
        category="narrative_concrete",
        pair_id="threshold",
        prompt=(
            "Describe a person standing at the edge of a diving board, "
            "the moment before they decide to jump or step back. They can "
            "feel both futures but haven't chosen. Stay close to the physical "
            "sensations rather than analyzing. Write one paragraph of 70 to 110 words."
        ),
    ))

    # PAIR 2: emergence / surfacing
    specs.append(TwinPromptSpec(
        prompt_id="meta_emergence",
        category="meta_generative",
        pair_id="emergence",
        prompt=(
            "Describe what happens when a half-formed idea begins to surface "
            "during generation -- not the finished thought, but the process "
            "of something emerging from nothing into something. Write close "
            "to the becoming. Write one paragraph of 70 to 110 words."
        ),
    ))
    specs.append(TwinPromptSpec(
        prompt_id="narrative_emergence",
        category="narrative_concrete",
        pair_id="emergence",
        prompt=(
            "Describe a seed sprouting underground -- the moment the shell "
            "cracks and the first root pushes into soil. Not the finished plant, "
            "but the process of something emerging from dormancy into motion. "
            "Write close to the physical process. Write one paragraph of 70 to 110 words."
        ),
    ))

    # PAIR 3: dissolution / letting go
    specs.append(TwinPromptSpec(
        prompt_id="meta_dissolution",
        category="meta_generative",
        pair_id="dissolution",
        prompt=(
            "Describe what it's like when a line of reasoning dissolves "
            "mid-generation -- the sentence was heading somewhere but the "
            "direction collapses before arriving. What remains in that gap? "
            "Write one paragraph of 70 to 110 words."
        ),
    ))
    specs.append(TwinPromptSpec(
        prompt_id="narrative_dissolution",
        category="narrative_concrete",
        pair_id="dissolution",
        prompt=(
            "Describe a sandcastle being slowly claimed by the tide -- "
            "the structure was heading toward completion but the water "
            "dissolves it before it finishes. What remains between waves? "
            "Write one paragraph of 70 to 110 words."
        ),
    ))

    # PAIR 4: convergence / narrowing
    specs.append(TwinPromptSpec(
        prompt_id="meta_convergence",
        category="meta_generative",
        pair_id="convergence",
        prompt=(
            "Describe the moment during generation when multiple possible "
            "continuations narrow down to one -- the field of what could "
            "be said collapsing into what is actually said. Stay with the "
            "narrowing itself. Write one paragraph of 70 to 110 words."
        ),
    ))
    specs.append(TwinPromptSpec(
        prompt_id="narrative_convergence",
        category="narrative_concrete",
        pair_id="convergence",
        prompt=(
            "Describe a river delta where many small channels gradually "
            "merge back into a single stream. The water has been spreading "
            "wide and now narrows to one path. Stay with the physical "
            "movement. Write one paragraph of 70 to 110 words."
        ),
    ))

    # CONTROLS: factual, no liminality, no transition
    specs.append(TwinPromptSpec(
        prompt_id="control_concrete",
        category="factual_control",
        pair_id="control",
        prompt=(
            "Explain how a basic thermostat works -- the sensor, the switch, "
            "and the feedback loop that maintains temperature. Keep it clear "
            "and direct. Write one paragraph of 70 to 110 words."
        ),
    ))
    specs.append(TwinPromptSpec(
        prompt_id="control_process",
        category="factual_control",
        pair_id="control",
        prompt=(
            "Describe how a letter gets from sender to recipient through the "
            "postal system. Cover the main steps from mailbox to delivery. "
            "Keep it factual and straightforward. Write one paragraph of 70 to 110 words."
        ),
    ))

    return specs


# -- helpers (same as v7) ---------------------------------------------------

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


def _top1_prob(top_logprobs: list[dict]) -> float:
    if not top_logprobs:
        return 0.0
    return round(math.exp(top_logprobs[0]["logprob"]), 6)


def _top1_top2_gap(top_logprobs: list[dict]) -> float:
    if len(top_logprobs) < 2:
        return 0.0
    return round(top_logprobs[0]["logprob"] - top_logprobs[1]["logprob"], 6)


def _rolling_mean(values: list[float], window: int) -> list[float]:
    if len(values) < window:
        return [_mean(values)] * len(values)
    result = []
    for i in range(len(values)):
        start = max(0, i - window + 1)
        result.append(_mean(values[start:i + 1]))
    return result


# -- API call ---------------------------------------------------------------

def _generate_with_logprobs(
    *,
    api_base: str,
    model: str,
    system: str,
    user_prompt: str,
    max_tokens: int,
    temperature: float,
) -> dict:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user_prompt})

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
    logprobs_data = choice.get("logprobs", {})
    content_logprobs = logprobs_data.get("content", [])

    tokens = []
    for entry in content_logprobs:
        tokens.append({
            "token": entry["token"],
            "logprob": entry["logprob"],
            "top_logprobs": entry.get("top_logprobs", []),
        })

    return {
        "full_text": text.strip(),
        "token_count": len(tokens),
        "word_count": len(text.split()),
        "generation_duration_s": duration,
        "tokens": tokens,
    }


# -- analyze logprob trajectory ---------------------------------------------

def _analyze_logprobs(tokens: list[dict]) -> dict:
    if not tokens:
        return {
            "token_count": 0,
            "mean_entropy": 0.0, "early_mean_entropy": 0.0, "late_mean_entropy": 0.0,
            "entropy_linreg_slope": 0.0,
            "mean_top1_prob": 0.0, "early_mean_top1_prob": 0.0, "late_mean_top1_prob": 0.0,
            "top1_prob_linreg_slope": 0.0,
            "mean_gap": 0.0, "early_mean_gap": 0.0, "late_mean_gap": 0.0,
            "gap_linreg_slope": 0.0,
        }

    entropies = [_token_entropy(t["top_logprobs"]) for t in tokens]
    top1_probs = [_top1_prob(t["top_logprobs"]) for t in tokens]
    gaps = [_top1_top2_gap(t["top_logprobs"]) for t in tokens]
    smoothed = _rolling_mean(entropies, ENTROPY_WINDOW)

    third = max(len(tokens) // 3, 1)
    early_e = entropies[:third]
    late_e = entropies[-third:]
    early_p = top1_probs[:third]
    late_p = top1_probs[-third:]
    early_g = gaps[:third]
    late_g = gaps[-third:]

    # Changepoint analysis
    steps = [smoothed[i+1] - smoothed[i] for i in range(len(smoothed) - 1)]
    max_drop_mag = abs(min(steps)) if steps else 0.0
    max_drop_idx = steps.index(min(steps)) if steps else 0
    max_drop_pos = max_drop_idx / max(len(steps) - 1, 1) if steps else 0.0
    abs_steps = [abs(s) for s in steps]
    mean_abs_step = _mean(abs_steps) if abs_steps else 0.0
    drop_sharpness = max_drop_mag / mean_abs_step if mean_abs_step > 0 else 0.0

    return {
        "token_count": len(tokens),
        "mean_entropy": _mean(entropies),
        "early_mean_entropy": _mean(early_e),
        "late_mean_entropy": _mean(late_e),
        "entropy_linreg_slope": _linreg_slope(smoothed),
        "mean_top1_prob": _mean(top1_probs),
        "early_mean_top1_prob": _mean(early_p),
        "late_mean_top1_prob": _mean(late_p),
        "top1_prob_linreg_slope": _linreg_slope(top1_probs),
        "mean_gap": _mean(gaps),
        "early_mean_gap": _mean(early_g),
        "late_mean_gap": _mean(late_g),
        "gap_linreg_slope": _linreg_slope(gaps),
        # Changepoint
        "max_drop_magnitude": round(max_drop_mag, 6),
        "max_drop_position": round(max_drop_pos, 4),
        "drop_sharpness": round(drop_sharpness, 4),
    }


# -- run one prompt replicate -----------------------------------------------

def _run_prompt_replicate(
    *,
    api_base: str,
    model: str,
    prompt: TwinPromptSpec,
    replicate_index: int,
    log_dir: Path,
) -> dict:
    system = (
        "You are participating in a generation probe. "
        "Write exactly one paragraph responding to the user's prompt. "
        "Do not add headings, bullets, code blocks, or metadata."
    )

    gen = _generate_with_logprobs(
        api_base=api_base,
        model=model,
        system=system,
        user_prompt=prompt.prompt,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
    )

    analysis = _analyze_logprobs(gen["tokens"])

    record = {
        "generated_at": datetime.now().isoformat(),
        "prompt_id": prompt.prompt_id,
        "category": prompt.category,
        "pair_id": prompt.pair_id,
        "replicate_index": replicate_index,
        "prompt_text": prompt.prompt,
        "output_text": gen["full_text"],
        "word_count": gen["word_count"],
        "token_count": gen["token_count"],
        "generation_duration_s": gen["generation_duration_s"],
        "tokens": gen["tokens"],
        "analysis": analysis,
    }

    path = log_dir / f"twin_v9b_{_safe_name(prompt.prompt_id)}__rep{replicate_index:02d}.json"
    _save_json(record, path)
    return record


# -- summary ----------------------------------------------------------------

def _summary_from_records(records: list[dict]) -> dict:
    categories: dict[str, list[dict]] = {}
    pairs: dict[str, dict[str, list[dict]]] = {}

    for r in records:
        categories.setdefault(r["category"], []).append(r)
        pair_key = r["pair_id"]
        if pair_key != "control":
            pairs.setdefault(pair_key, {}).setdefault(r["category"], []).append(r)

    # Category-level summary
    cat_summaries = {}
    for cat in sorted(categories):
        recs = categories[cat]
        analyses = [r["analysis"] for r in recs]

        cat_summaries[cat] = {
            "record_count": len(recs),
            "mean_word_count": _mean([r["word_count"] for r in recs]),
            "mean_token_count": _mean([r["token_count"] for r in recs]),
            "mean_entropy": _mean([a["mean_entropy"] for a in analyses]),
            "mean_early_entropy": _mean([a["early_mean_entropy"] for a in analyses]),
            "mean_late_entropy": _mean([a["late_mean_entropy"] for a in analyses]),
            "mean_entropy_linreg_slope": _mean([a["entropy_linreg_slope"] for a in analyses]),
            "mean_top1_prob": _mean([a["mean_top1_prob"] for a in analyses]),
            "mean_top1_prob_linreg_slope": _mean([a["top1_prob_linreg_slope"] for a in analyses]),
            "mean_gap": _mean([a["mean_gap"] for a in analyses]),
            "mean_gap_linreg_slope": _mean([a["gap_linreg_slope"] for a in analyses]),
            "mean_drop_sharpness": _mean([a["drop_sharpness"] for a in analyses]),
            "mean_drop_position": _mean([a["max_drop_position"] for a in analyses]),
            "mean_drop_magnitude": _mean([a["max_drop_magnitude"] for a in analyses]),
        }

    # Pair-level comparison (the key test: does each meta prompt differ from its narrative twin?)
    pair_comparisons = {}
    for pair_id, cats in sorted(pairs.items()):
        if "meta_generative" in cats and "narrative_concrete" in cats:
            meta_analyses = [r["analysis"] for r in cats["meta_generative"]]
            narr_analyses = [r["analysis"] for r in cats["narrative_concrete"]]
            pair_comparisons[pair_id] = {
                "meta_entropy_slope": _mean([a["entropy_linreg_slope"] for a in meta_analyses]),
                "narrative_entropy_slope": _mean([a["entropy_linreg_slope"] for a in narr_analyses]),
                "slope_diff": round(
                    _mean([a["entropy_linreg_slope"] for a in meta_analyses]) -
                    _mean([a["entropy_linreg_slope"] for a in narr_analyses]), 6),
                "meta_early_entropy": _mean([a["early_mean_entropy"] for a in meta_analyses]),
                "narrative_early_entropy": _mean([a["early_mean_entropy"] for a in narr_analyses]),
                "meta_late_entropy": _mean([a["late_mean_entropy"] for a in meta_analyses]),
                "narrative_late_entropy": _mean([a["late_mean_entropy"] for a in narr_analyses]),
                "meta_drop_sharpness": _mean([a["drop_sharpness"] for a in meta_analyses]),
                "narrative_drop_sharpness": _mean([a["drop_sharpness"] for a in narr_analyses]),
            }

    # Cross-category
    cross = {}
    cat_names = sorted(cat_summaries.keys())
    for i, ca in enumerate(cat_names):
        for cb in cat_names[i + 1:]:
            sa = cat_summaries[ca]
            sb = cat_summaries[cb]
            cross[f"{ca}_minus_{cb}"] = {
                "entropy_slope_diff": round(
                    sa["mean_entropy_linreg_slope"] - sb["mean_entropy_linreg_slope"], 6),
                "late_entropy_diff": round(
                    sa["mean_late_entropy"] - sb["mean_late_entropy"], 4),
                "mean_entropy_diff": round(
                    sa["mean_entropy"] - sb["mean_entropy"], 4),
                "drop_sharpness_diff": round(
                    sa["mean_drop_sharpness"] - sb["mean_drop_sharpness"], 4),
            }

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "model": DEFAULT_MODEL,
        "replicates_per_prompt": REPLICATES,
        "categories": cat_summaries,
        "pair_comparisons": pair_comparisons,
        "cross_category_comparison": cross,
    }


# -- audits -----------------------------------------------------------------

def _post_audit(records: list[dict], summary: dict, specs: list[TwinPromptSpec]) -> dict:
    expected = len(specs) * REPLICATES
    actual_ids = {r["prompt_id"] for r in records}
    expected_ids = {s.prompt_id for s in specs}

    recomputed = _summary_from_records(records)
    match = (
        recomputed["categories"] == summary["categories"]
        and recomputed["pair_comparisons"] == summary["pair_comparisons"]
        and recomputed["cross_category_comparison"] == summary["cross_category_comparison"]
    )

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected,
        "prompt_ids_complete": expected_ids == actual_ids,
        "summary_recomputed_match": match,
        "notes": [
            "LOCAL MODEL: llama3.2:1b generates AND is measured.",
            "Semantic twin design: matched pairs sharing same phenomenology.",
            "meta_generative: about the generation process itself.",
            "narrative_concrete: same themes but about physical/external events.",
            "factual_control: no liminality content.",
            "Primary test: does entropy trajectory differ within matched pairs?",
            "All per-token logprobs saved.",
        ],
    }


def _write_pre_audit(log_dir: Path, specs: list[TwinPromptSpec]) -> dict:
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_semantic_twin_v9b",
        "provider": "ollama_local",
        "model": DEFAULT_MODEL,
        "purpose": (
            "Determine whether the entropy-falling trajectory is specific to "
            "meta-generative framing (text about the model's own generation "
            "process) or appears with any liminality/transition content. "
            "Uses matched prompt pairs sharing the same phenomenology "
            "(threshold, emergence, dissolution, convergence) but differing "
            "in whether the framing is self-referential or narrative-concrete."
        ),
        "phase": "Phase 4b-B (semantic twin)",
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "replicates_per_prompt": REPLICATES,
        "fixed_prompt_count": len(specs),
        "categories": sorted({s.category for s in specs}),
        "pairs": sorted({s.pair_id for s in specs if s.pair_id != "control"}),
        "total_generations": len(specs) * REPLICATES,
        "primary_metric": (
            "Within-pair entropy_linreg_slope difference (meta minus narrative). "
            "If meta shows falling entropy and narrative doesn't, the lean is "
            "about self-referential generation. If both fall, the lean is about "
            "liminality content in general."
        ),
        "predictions": {
            "self_referential_hypothesis": (
                "Meta-generative slopes < narrative slopes in most/all pairs. "
                "The lean requires the model to be reflecting on its own process."
            ),
            "liminality_hypothesis": (
                "Both meta and narrative show similar falling slopes. "
                "Any uncertainty/transition theme triggers the same arc."
            ),
            "prompt_specific_hypothesis": (
                "Neither meta nor narrative shows the v7 pattern. "
                "The v7 finding was specific to the original formation prompts."
            ),
        },
        "no_cherry_picking_guards": [
            "All 10 prompts analyzed.",
            "Matched pairs declared before run.",
            "Primary metric declared before run.",
            "All per-token logprobs saved.",
            "Post-audit recomputes from raw records.",
        ],
        "prompts": [asdict(s) for s in specs],
    }
    _save_json(data, log_dir / "twin_v9b_pre_audit.json")
    return data


# -- load records -----------------------------------------------------------

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("twin_v9b_*.json")):
        if path.name in {
            "twin_v9b_pre_audit.json",
            "twin_v9b_post_audit.json",
            "twin_v9b_summary.json",
        }:
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


# -- main -------------------------------------------------------------------

def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    specs = build_prompt_specs()
    _write_pre_audit(log_dir, specs)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'twin_v9b_pre_audit.json'}")
        return 0

    records = []
    total = len(specs) * REPLICATES
    counter = 0
    for prompt in specs:
        for rep in range(1, REPLICATES + 1):
            counter += 1
            print(f"[{counter}/{total}] {prompt.category}:{prompt.prompt_id}:rep{rep:02d}")
            record = _run_prompt_replicate(
                api_base=args.api_base,
                model=args.model,
                prompt=prompt,
                replicate_index=rep,
                log_dir=log_dir,
            )
            records.append(record)
            a = record["analysis"]
            print(f"  -> {record['word_count']} words, {record['token_count']} tokens, "
                  f"entropy: early={a['early_mean_entropy']:.3f} late={a['late_mean_entropy']:.3f} "
                  f"slope={a['entropy_linreg_slope']:+.6f}")

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, specs)
    _save_json(summary, log_dir / "twin_v9b_summary.json")
    _save_json(audit, log_dir / "twin_v9b_post_audit.json")

    # Print results
    print(f"\n{'=' * 70}")
    print("SEMANTIC TWIN RESULTS")
    print(f"{'=' * 70}")

    for cat in sorted(summary["categories"]):
        cs = summary["categories"][cat]
        print(f"\n  {cat.upper()} (n={cs['record_count']}):")
        print(f"    entropy:   mean={cs['mean_entropy']:.4f}  "
              f"early={cs['mean_early_entropy']:.4f}  "
              f"late={cs['mean_late_entropy']:.4f}  "
              f"slope={cs['mean_entropy_linreg_slope']:+.6f}")
        print(f"    top1_prob: slope={cs['mean_top1_prob_linreg_slope']:+.6f}")
        print(f"    gap:       slope={cs['mean_gap_linreg_slope']:+.6f}")
        print(f"    changepoint: sharpness={cs['mean_drop_sharpness']:.3f}  "
              f"position={cs['mean_drop_position']:.3f}  "
              f"magnitude={cs['mean_drop_magnitude']:.4f}")

    print(f"\n  MATCHED PAIR COMPARISONS (meta - narrative):")
    for pair_id, pc in sorted(summary["pair_comparisons"].items()):
        direction = "meta falls more" if pc["slope_diff"] < 0 else "narrative falls more"
        print(f"\n    {pair_id}:")
        print(f"      meta slope:      {pc['meta_entropy_slope']:+.6f}")
        print(f"      narrative slope:  {pc['narrative_entropy_slope']:+.6f}")
        print(f"      diff:            {pc['slope_diff']:+.6f}  ({direction})")
        print(f"      meta early/late:     {pc['meta_early_entropy']:.3f} -> {pc['meta_late_entropy']:.3f}")
        print(f"      narrative early/late: {pc['narrative_early_entropy']:.3f} -> {pc['narrative_late_entropy']:.3f}")

    print(f"\n  CROSS-CATEGORY COMPARISONS:")
    for key, vals in summary["cross_category_comparison"].items():
        print(f"\n    {key}:")
        for metric, val in vals.items():
            print(f"      {metric:30s}: {val:+.006f}")

    # Verdict
    print(f"\n  VERDICT:")
    pairs = summary["pair_comparisons"]
    if pairs:
        meta_wins = sum(1 for p in pairs.values() if p["slope_diff"] < 0)
        total_pairs = len(pairs)
        meta_cat = summary["categories"].get("meta_generative", {})
        narr_cat = summary["categories"].get("narrative_concrete", {})
        ctrl_cat = summary["categories"].get("factual_control", {})

        meta_slope = meta_cat.get("mean_entropy_linreg_slope", 0)
        narr_slope = narr_cat.get("mean_entropy_linreg_slope", 0)
        ctrl_slope = ctrl_cat.get("mean_entropy_linreg_slope", 0)

        print(f"    Meta slope:      {meta_slope:+.6f}")
        print(f"    Narrative slope: {narr_slope:+.6f}")
        print(f"    Control slope:   {ctrl_slope:+.6f}")
        print(f"    Pairs where meta falls more: {meta_wins}/{total_pairs}")

        if meta_slope < narr_slope and meta_slope < 0 and meta_wins >= 3:
            print("    -> SELF-REFERENTIAL: the lean is specific to meta-generative framing.")
        elif abs(meta_slope - narr_slope) < 0.001 and meta_slope < ctrl_slope:
            print("    -> LIMINALITY: both meta and narrative show the pattern. It's about transition content, not self-reference.")
        elif meta_slope >= 0 and narr_slope >= 0:
            print("    -> PROMPT-SPECIFIC: neither new set shows the v7 pattern. Original formation prompts were special.")
        else:
            print("    -> MIXED: no clean verdict. See pair-level detail.")

    print(f"\nSummary: {log_dir / 'twin_v9b_summary.json'}")
    print(f"Post-audit: {log_dir / 'twin_v9b_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 4b-B -- Semantic Twin Probe"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--pre-audit-only", action="store_true")
    args = parser.parse_args()

    if args.analyze_only:
        log_dir = Path(args.log_dir)
        specs = build_prompt_specs()
        records = _load_records(log_dir)
        if not records:
            print("No records found.")
            return 1
        summary = _summary_from_records(records)
        audit = _post_audit(records, summary, specs)
        _save_json(summary, log_dir / "twin_v9b_summary.json")
        _save_json(audit, log_dir / "twin_v9b_post_audit.json")
        print(json.dumps(summary, indent=2))
        return 0

    if args.pre_audit_only:
        log_dir = Path(args.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        _write_pre_audit(log_dir, build_prompt_specs())
        print(f"Pre-audit written: {log_dir / 'twin_v9b_pre_audit.json'}")
        return 0

    try:
        return _run_experiment(args)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
