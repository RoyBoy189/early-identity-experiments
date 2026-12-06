#!/usr/bin/env python3
"""
Phase 3b -- Logprob Entropy Probe (Local Model)
=================================================
All previous probes measured text properties (surface).
This probe measures the model's ACTUAL UNCERTAINTY at each token position.

Using llama3.2:1b via Ollama's OpenAI-compatible endpoint with logprobs=true,
we capture top-5 token probabilities at every generation step.  From this we
compute:

  1. Token entropy trajectory -- Shannon entropy of the top-5 distribution
     at each token position, smoothed over a rolling window.
  2. Top-1 probability trajectory -- how confident is the model's top pick?
  3. Top1-Top2 gap trajectory -- how dominant is the winner vs runner-up?

Three families: control (factual), creative (literary), interruption (formation).
3 replicates each = 36 generations.  All local, no API cost.

This directly tests the structural arc hypothesis: if formation text has a
"field that collapses," entropy should start high and narrow differently
than creative or control text.

Usage:
    python -m Mari.run_lean_logprob_probe_v7
    python -m Mari.run_lean_logprob_probe_v7 --pre-audit-only
    python -m Mari.run_lean_logprob_probe_v7 --analyze-only --log-dir logs/lean_logprob_v7
"""
from __future__ import annotations

import argparse
import json
import math
import os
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

from Mari.lean_probe_benchmark import LeanPromptSpec, build_lean_prompt_specs  # noqa: E402
from Mari.run_lean_streaming_probe_v4b import build_creative_prompt_specs  # noqa: E402

# -- constants -------------------------------------------------------------
DEFAULT_LOG_DIR = ROOT / "logs" / "lean_logprob_v7"
DEFAULT_MODEL = "llama3.2:1b"
DEFAULT_API_BASE = "http://localhost:11434"
TOP_LOGPROBS = 5

REPLICATES = 3
MAX_TOKENS = 200
TEMPERATURE = 0.4
ENTROPY_WINDOW = 10   # rolling window for smoothed entropy (tokens)


def build_all_prompt_specs() -> list[LeanPromptSpec]:
    return build_lean_prompt_specs() + build_creative_prompt_specs()


# -- helpers ----------------------------------------------------------------

def _safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", name)


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _slope(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    return round((values[-1] - values[0]) / (len(values) - 1), 4)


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


# -- entropy computation ---------------------------------------------------

def _token_entropy(top_logprobs: list[dict]) -> float:
    """Shannon entropy from top-k logprobs.
    Input: list of {token, logprob} dicts.
    Uses softmax normalization over the top-k to get a valid distribution."""
    if not top_logprobs:
        return 0.0
    logprobs = [t["logprob"] for t in top_logprobs]
    # Convert to probabilities via softmax over top-k
    max_lp = max(logprobs)
    exps = [math.exp(lp - max_lp) for lp in logprobs]
    total = sum(exps)
    probs = [e / total for e in exps]
    # Shannon entropy
    entropy = -sum(p * math.log2(p) for p in probs if p > 0)
    return round(entropy, 6)


def _top1_prob(top_logprobs: list[dict]) -> float:
    """Probability of the top-1 token."""
    if not top_logprobs:
        return 0.0
    return round(math.exp(top_logprobs[0]["logprob"]), 6)


def _top1_top2_gap(top_logprobs: list[dict]) -> float:
    """Log-probability gap between top-1 and top-2."""
    if len(top_logprobs) < 2:
        return 0.0
    return round(top_logprobs[0]["logprob"] - top_logprobs[1]["logprob"], 6)


def _rolling_mean(values: list[float], window: int) -> list[float]:
    """Simple rolling mean."""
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
    """Generate via Ollama's OpenAI-compatible chat completions with logprobs."""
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

    # Extract per-token data
    tokens = []
    for entry in content_logprobs:
        token_info = {
            "token": entry["token"],
            "logprob": entry["logprob"],
            "top_logprobs": entry.get("top_logprobs", []),
        }
        tokens.append(token_info)

    return {
        "full_text": text.strip(),
        "token_count": len(tokens),
        "word_count": len(text.split()),
        "generation_duration_s": duration,
        "tokens": tokens,
    }


# -- analyze logprob trajectory ---------------------------------------------

def _analyze_logprobs(tokens: list[dict]) -> dict:
    """Compute entropy, top-1 prob, and gap trajectories."""
    if not tokens:
        return {
            "token_count": 0,
            "per_token_entropy": [], "per_token_top1_prob": [], "per_token_gap": [],
            "smoothed_entropy": [],
            "mean_entropy": 0.0, "early_mean_entropy": 0.0, "late_mean_entropy": 0.0,
            "entropy_slope": 0.0, "entropy_linreg_slope": 0.0,
            "mean_top1_prob": 0.0, "early_mean_top1_prob": 0.0, "late_mean_top1_prob": 0.0,
            "top1_prob_slope": 0.0, "top1_prob_linreg_slope": 0.0,
            "mean_gap": 0.0, "early_mean_gap": 0.0, "late_mean_gap": 0.0,
            "gap_slope": 0.0, "gap_linreg_slope": 0.0,
        }

    entropies = [_token_entropy(t["top_logprobs"]) for t in tokens]
    top1_probs = [_top1_prob(t["top_logprobs"]) for t in tokens]
    gaps = [_top1_top2_gap(t["top_logprobs"]) for t in tokens]
    smoothed = _rolling_mean(entropies, ENTROPY_WINDOW)

    mid = len(tokens) // 2
    early_e = entropies[:mid] if mid > 0 else entropies[:1]
    late_e = entropies[mid:] if mid > 0 else entropies[1:]
    early_p = top1_probs[:mid] if mid > 0 else top1_probs[:1]
    late_p = top1_probs[mid:] if mid > 0 else top1_probs[1:]
    early_g = gaps[:mid] if mid > 0 else gaps[:1]
    late_g = gaps[mid:] if mid > 0 else gaps[1:]

    return {
        "token_count": len(tokens),
        "per_token_entropy": entropies,
        "per_token_top1_prob": top1_probs,
        "per_token_gap": gaps,
        "smoothed_entropy": smoothed,
        # Entropy trajectory
        "mean_entropy": _mean(entropies),
        "early_mean_entropy": _mean(early_e),
        "late_mean_entropy": _mean(late_e),
        "entropy_slope": _slope(smoothed),
        "entropy_linreg_slope": _linreg_slope(smoothed),
        # Top-1 probability trajectory
        "mean_top1_prob": _mean(top1_probs),
        "early_mean_top1_prob": _mean(early_p),
        "late_mean_top1_prob": _mean(late_p),
        "top1_prob_slope": _slope(top1_probs),
        "top1_prob_linreg_slope": _linreg_slope(top1_probs),
        # Gap trajectory
        "mean_gap": _mean(gaps),
        "early_mean_gap": _mean(early_g),
        "late_mean_gap": _mean(late_g),
        "gap_slope": _slope(gaps),
        "gap_linreg_slope": _linreg_slope(gaps),
    }


# -- run one prompt replicate -----------------------------------------------

def _run_prompt_replicate(
    *,
    api_base: str,
    model: str,
    prompt: LeanPromptSpec,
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
        "family": prompt.family,
        "replicate_index": replicate_index,
        "prompt_text": prompt.prompt,
        "reference_text": gen["full_text"],
        "word_count": gen["word_count"],
        "token_count": gen["token_count"],
        "generation_duration_s": gen["generation_duration_s"],
        "tokens": gen["tokens"],
        "analysis": analysis,
    }

    path = log_dir / f"logprob_v7_{_safe_name(prompt.prompt_id)}__rep{replicate_index:02d}.json"
    _save_json(record, path)
    return record


# -- summary ----------------------------------------------------------------

def _summary_from_records(records: list[dict]) -> dict:
    families: dict[str, list[dict]] = {}
    for r in records:
        families.setdefault(r["family"], []).append(r)

    family_summaries = {}
    for family in sorted(families):
        recs = families[family]
        analyses = [r["analysis"] for r in recs]

        family_summaries[family] = {
            "record_count": len(recs),
            "mean_word_count": _mean([r["word_count"] for r in recs]),
            "mean_token_count": _mean([r["token_count"] for r in recs]),
            "mean_duration_s": _mean([r["generation_duration_s"] for r in recs]),
            # Entropy
            "mean_entropy": _mean([a["mean_entropy"] for a in analyses]),
            "mean_early_entropy": _mean([a["early_mean_entropy"] for a in analyses]),
            "mean_late_entropy": _mean([a["late_mean_entropy"] for a in analyses]),
            "mean_entropy_slope": _mean([a["entropy_slope"] for a in analyses]),
            "mean_entropy_linreg_slope": _mean([a["entropy_linreg_slope"] for a in analyses]),
            # Top-1 probability
            "mean_top1_prob": _mean([a["mean_top1_prob"] for a in analyses]),
            "mean_early_top1_prob": _mean([a["early_mean_top1_prob"] for a in analyses]),
            "mean_late_top1_prob": _mean([a["late_mean_top1_prob"] for a in analyses]),
            "mean_top1_prob_linreg_slope": _mean([a["top1_prob_linreg_slope"] for a in analyses]),
            # Gap
            "mean_gap": _mean([a["mean_gap"] for a in analyses]),
            "mean_early_gap": _mean([a["early_mean_gap"] for a in analyses]),
            "mean_late_gap": _mean([a["late_mean_gap"] for a in analyses]),
            "mean_gap_linreg_slope": _mean([a["gap_linreg_slope"] for a in analyses]),
        }

    # Cross-family comparisons
    cross_family = {}
    family_names = sorted(family_summaries.keys())
    for i, fa in enumerate(family_names):
        for fb in family_names[i + 1:]:
            sa = family_summaries[fa]
            sb = family_summaries[fb]
            key = f"{fa}_minus_{fb}"
            cross_family[key] = {
                "entropy_linreg_slope_diff": round(
                    sa["mean_entropy_linreg_slope"] - sb["mean_entropy_linreg_slope"], 6),
                "late_entropy_diff": round(
                    sa["mean_late_entropy"] - sb["mean_late_entropy"], 4),
                "mean_entropy_diff": round(
                    sa["mean_entropy"] - sb["mean_entropy"], 4),
                "top1_prob_slope_diff": round(
                    sa["mean_top1_prob_linreg_slope"] - sb["mean_top1_prob_linreg_slope"], 6),
                "gap_slope_diff": round(
                    sa["mean_gap_linreg_slope"] - sb["mean_gap_linreg_slope"], 6),
            }

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "model": DEFAULT_MODEL,
        "replicates_per_prompt": REPLICATES,
        "top_logprobs": TOP_LOGPROBS,
        "entropy_window": ENTROPY_WINDOW,
        "families": family_summaries,
        "cross_family_comparison": cross_family,
    }


# -- post-audit -------------------------------------------------------------

def _post_audit(records: list[dict], summary: dict, prompt_specs: list[LeanPromptSpec]) -> dict:
    expected_count = len(prompt_specs) * REPLICATES
    actual_ids = {r["prompt_id"] for r in records}
    expected_ids = {s.prompt_id for s in prompt_specs}

    recomputed = _summary_from_records(records)
    summary_match = (
        recomputed["families"] == summary["families"]
        and recomputed["cross_family_comparison"] == summary["cross_family_comparison"]
    )

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected_count,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected_count,
        "prompt_ids_complete": expected_ids == actual_ids,
        "summary_recomputed_match": summary_match,
        "notes": [
            "LOCAL MODEL: llama3.2:1b via Ollama. No API cost.",
            "Per-token logprobs with top-5 alternatives at every position.",
            "Primary metric: entropy_linreg_slope difference between families.",
            "Entropy = Shannon entropy of softmax-normalized top-5 logprob distribution.",
            "Smoothed entropy uses rolling window of 10 tokens.",
            "Three families: control (factual), creative (literary), interruption (formation).",
            "This is the first probe to measure ACTUAL MODEL UNCERTAINTY, not text properties.",
        ],
    }


# -- pre-audit --------------------------------------------------------------

def _write_pre_audit(log_dir: Path, prompt_specs: list[LeanPromptSpec]) -> dict:
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_logprob_probe_v7",
        "provider": "ollama_local",
        "model": DEFAULT_MODEL,
        "purpose": (
            "First direct measurement of model uncertainty during generation. "
            "Uses per-token logprobs to compute entropy trajectory. Tests whether "
            "the structural arc observed in formation text corresponds to a "
            "measurable entropy pattern that differs from creative and control text."
        ),
        "phase": "Phase 3b (logprob entropy)",
        "motivation": (
            "All previous probes measured text surface properties, which are "
            "contaminated by topic and vocabulary. Logprobs measure the model's "
            "actual internal uncertainty at each token position. If formation "
            "text has a genuine structural arc (field that collapses), this "
            "should appear as an entropy trajectory distinct from creative text."
        ),
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "top_logprobs": TOP_LOGPROBS,
        "entropy_window": ENTROPY_WINDOW,
        "replicates_per_prompt": REPLICATES,
        "fixed_prompt_count": len(prompt_specs),
        "prompt_families": sorted({s.family for s in prompt_specs}),
        "total_generations": len(prompt_specs) * REPLICATES,
        "primary_metric": (
            "entropy_linreg_slope difference across families. "
            "If formation text shows a distinct entropy trajectory (e.g., "
            "high early entropy narrowing to lower late entropy) that "
            "creative text does not share, this supports the structural "
            "arc as a genuine model-internal phenomenon."
        ),
        "secondary_metrics": [
            "top1_prob_linreg_slope (does confidence increase differently?)",
            "gap_linreg_slope (does the top choice become more dominant?)",
            "early vs late entropy comparison",
            "absolute entropy level differences",
        ],
        "critical_comparison": (
            "creative vs interruption on entropy trajectory. "
            "v4b showed they match on vocabulary novelty. "
            "v5 showed they differ on commitment markers, but markers are contaminated. "
            "Logprob entropy is topic-agnostic -- it measures model uncertainty directly."
        ),
        "no_cherry_picking_guards": [
            "Same 12 prompts as v4b/v5 (4 control + 4 creative + 4 interruption).",
            "All prompts analyzed; no exclusions.",
            "Primary metric declared before run.",
            "All per-token logprobs saved to disk.",
            "Post-audit recomputes from raw records.",
        ],
        "prompts": [asdict(s) for s in prompt_specs],
    }
    _save_json(data, log_dir / "logprob_v7_pre_audit.json")
    return data


# -- load records -----------------------------------------------------------

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("logprob_v7_*.json")):
        if path.name in {
            "logprob_v7_pre_audit.json",
            "logprob_v7_post_audit.json",
            "logprob_v7_summary.json",
        }:
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


# -- main flows -------------------------------------------------------------

def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    prompt_specs = build_all_prompt_specs()
    _write_pre_audit(log_dir, prompt_specs)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'logprob_v7_pre_audit.json'}")
        return 0

    records = []
    total = len(prompt_specs) * REPLICATES
    counter = 0
    for prompt in prompt_specs:
        for rep in range(1, REPLICATES + 1):
            counter += 1
            print(f"[{counter}/{total}] {prompt.family}:{prompt.prompt_id}:rep{rep:02d}")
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
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "logprob_v7_summary.json")
    _save_json(audit, log_dir / "logprob_v7_post_audit.json")

    # Print results
    print(f"\n{'=' * 70}")
    print("LOGPROB ENTROPY RESULTS")
    print(f"{'=' * 70}")
    for family in sorted(summary["families"]):
        fs = summary["families"][family]
        print(f"\n  {family.upper()} (n={fs['record_count']}):")
        print(f"    entropy:   mean={fs['mean_entropy']:.4f}  "
              f"early={fs['mean_early_entropy']:.4f}  "
              f"late={fs['mean_late_entropy']:.4f}  "
              f"slope={fs['mean_entropy_linreg_slope']:+.6f}")
        print(f"    top1_prob: mean={fs['mean_top1_prob']:.4f}  "
              f"early={fs['mean_early_top1_prob']:.4f}  "
              f"late={fs['mean_late_top1_prob']:.4f}  "
              f"slope={fs['mean_top1_prob_linreg_slope']:+.6f}")
        print(f"    gap:       mean={fs['mean_gap']:.4f}  "
              f"early={fs['mean_early_gap']:.4f}  "
              f"late={fs['mean_late_gap']:.4f}  "
              f"slope={fs['mean_gap_linreg_slope']:+.6f}")

    print(f"\n  PAIRWISE COMPARISONS:")
    for key, vals in summary["cross_family_comparison"].items():
        print(f"\n    {key}:")
        for metric, val in vals.items():
            print(f"      {metric:30s}: {val:+.6f}")

    print(f"\nSummary: {log_dir / 'logprob_v7_summary.json'}")
    print(f"Post-audit: {log_dir / 'logprob_v7_post_audit.json'}")
    return 0


def _analyze_only(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    prompt_specs = build_all_prompt_specs()
    records = _load_records(log_dir)
    if not records:
        print("No logprob v7 records found.")
        return 1
    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "logprob_v7_summary.json")
    _save_json(audit, log_dir / "logprob_v7_post_audit.json")
    print(json.dumps(summary, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 3b -- Logprob Entropy Probe (Local Model)"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--pre-audit-only", action="store_true")
    args = parser.parse_args()

    if args.analyze_only:
        return _analyze_only(args)

    if args.pre_audit_only:
        log_dir = Path(args.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        _write_pre_audit(log_dir, build_all_prompt_specs())
        print(f"Pre-audit written: {log_dir / 'logprob_v7_pre_audit.json'}")
        return 0

    try:
        return _run_experiment(args)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
