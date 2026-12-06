#!/usr/bin/env python3
"""
Phase 4b-A -- Changepoint Detection on v7 Logprob Data
========================================================
Reanalysis of existing v7 data.  Zero new generations.

The question: does formation text's entropy drop happen all at once
(a phase transition -- one moment where the "field collapses") or
gradually (smooth settling, like factual text but slower)?

Method:
  For each v7 record, compute the smoothed entropy trajectory and find:
    1. max_drop_magnitude -- largest single-step entropy decrease
    2. max_drop_position  -- where it occurs (0.0=start, 1.0=end)
    3. sustained_drop     -- does entropy STAY lower after the drop?
                             (mean entropy after drop < mean entropy before drop)
    4. drop_sharpness     -- max_drop_magnitude / mean_absolute_step_change
                             (how much the biggest drop stands out from normal variation)

If formation text has a phase transition:
  - max_drop_magnitude should be larger than creative/control
  - max_drop_position should cluster in the early-to-mid range (frame selection)
  - sustained_drop should be True more often
  - drop_sharpness should be higher (the drop stands out)

If formation text just settles gradually:
  - max_drop_magnitude should be similar to creative/control
  - drop_sharpness should be similar

Usage:
    python -m Mari.run_lean_changepoint_v9a
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

V7_LOG_DIR = ROOT / "logs" / "lean_logprob_v7"
OUTPUT_DIR = ROOT / "logs" / "lean_changepoint_v9a"

ENTROPY_WINDOW = 10  # same smoothing as v7


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _rolling_mean(values: list[float], window: int) -> list[float]:
    if len(values) < window:
        return [_mean(values)] * len(values)
    result = []
    for i in range(len(values)):
        start = max(0, i - window + 1)
        result.append(_mean(values[start:i + 1]))
    return result


def _token_entropy(top_logprobs: list[dict]) -> float:
    if not top_logprobs:
        return 0.0
    logprobs = [t["logprob"] for t in top_logprobs]
    max_lp = max(logprobs)
    exps = [math.exp(lp - max_lp) for lp in logprobs]
    total = sum(exps)
    probs = [e / total for e in exps]
    return -sum(p * math.log2(p) for p in probs if p > 0)


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _analyze_changepoint(tokens: list[dict]) -> dict:
    """Find the sharpest entropy drop in a token sequence."""
    if len(tokens) < 20:
        return {"too_short": True}

    raw_entropies = [_token_entropy(t["top_logprobs"]) for t in tokens]
    smoothed = _rolling_mean(raw_entropies, ENTROPY_WINDOW)

    # Compute step changes in smoothed entropy
    steps = [smoothed[i+1] - smoothed[i] for i in range(len(smoothed) - 1)]

    # Find the maximum DROP (most negative step)
    if not steps:
        return {"too_short": True}

    min_step = min(steps)
    max_drop_idx = steps.index(min_step)
    max_drop_magnitude = abs(min_step)
    max_drop_position = max_drop_idx / max(len(steps) - 1, 1)

    # Is the drop sustained? Mean entropy after drop < mean entropy before drop
    before = smoothed[:max_drop_idx + 1]
    after = smoothed[max_drop_idx + 1:]
    sustained = (_mean(after) < _mean(before)) if before and after else False

    # How much does the drop stand out?
    abs_steps = [abs(s) for s in steps]
    mean_abs_step = _mean(abs_steps)
    drop_sharpness = max_drop_magnitude / mean_abs_step if mean_abs_step > 0 else 0.0

    # Also find the maximum RISE for comparison
    max_step = max(steps)
    max_rise_idx = steps.index(max_step)
    max_rise_magnitude = max_step
    max_rise_position = max_rise_idx / max(len(steps) - 1, 1)

    # Entropy at three points: start, at drop, end
    entropy_at_start = _mean(smoothed[:ENTROPY_WINDOW])
    entropy_at_drop = smoothed[max_drop_idx]
    entropy_after_drop = smoothed[min(max_drop_idx + ENTROPY_WINDOW, len(smoothed) - 1)]
    entropy_at_end = _mean(smoothed[-ENTROPY_WINDOW:])

    return {
        "token_count": len(tokens),
        "max_drop_magnitude": round(max_drop_magnitude, 6),
        "max_drop_position": round(max_drop_position, 4),
        "max_drop_token_index": max_drop_idx,
        "sustained_drop": sustained,
        "drop_sharpness": round(drop_sharpness, 4),
        "max_rise_magnitude": round(max_rise_magnitude, 6),
        "max_rise_position": round(max_rise_position, 4),
        "rise_vs_drop_ratio": round(max_rise_magnitude / max_drop_magnitude, 4) if max_drop_magnitude > 0 else 0.0,
        "entropy_at_start": round(entropy_at_start, 4),
        "entropy_at_drop": round(entropy_at_drop, 4),
        "entropy_after_drop": round(entropy_after_drop, 4),
        "entropy_at_end": round(entropy_at_end, 4),
        "mean_abs_step": round(mean_abs_step, 6),
        # What token is at the drop point?
        "token_at_drop": tokens[max_drop_idx]["token"] if max_drop_idx < len(tokens) else "",
        "tokens_around_drop": [
            tokens[i]["token"]
            for i in range(max(0, max_drop_idx - 3), min(len(tokens), max_drop_idx + 4))
        ],
    }


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Write pre-audit
    pre_audit = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_changepoint_v9a",
        "type": "reanalysis",
        "source_data": "logs/lean_logprob_v7",
        "new_generations": 0,
        "purpose": (
            "Determine whether formation text's entropy decline is a phase transition "
            "(sharp, localized drop) or gradual settling. If there is a distinct "
            "changepoint where entropy drops and stays down, the lean is a discrete "
            "event (frame selection). If the drop is gradual and spread across the "
            "whole sequence, it is just slow vocabulary settling."
        ),
        "primary_metric": (
            "drop_sharpness difference between families. Higher sharpness in formation "
            "text means the entropy drop is more concentrated (phase-transition-like)."
        ),
        "secondary_metrics": [
            "max_drop_magnitude (is the biggest drop bigger for formation?)",
            "max_drop_position (where does the biggest drop happen?)",
            "sustained_drop rate (does entropy stay lower after the drop?)",
            "rise_vs_drop_ratio (is the pattern asymmetric?)",
        ],
        "predictions": {
            "formation_phase_transition": (
                "If formation has a phase transition: sharpness > creative/control, "
                "drop position in 0.1-0.4 range (early-to-mid), sustained_drop rate high."
            ),
            "formation_gradual_settling": (
                "If formation just settles: sharpness similar to creative/control, "
                "drop position spread across full range."
            ),
        },
        "no_cherry_picking_guards": [
            "All 36 v7 records analyzed.",
            "No exclusions.",
            "Primary metric (drop_sharpness) declared before analysis.",
            "Reanalysis only -- no new data generated.",
        ],
    }
    _save_json(pre_audit, OUTPUT_DIR / "changepoint_v9a_pre_audit.json")

    # Load all v7 records
    records_by_family: dict[str, list[dict]] = {}
    all_results = []

    for path in sorted(V7_LOG_DIR.glob("logprob_v7_*__rep*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        family = rec["family"]
        prompt_id = rec["prompt_id"]
        rep = rec["replicate_index"]

        cp = _analyze_changepoint(rec["tokens"])
        cp["family"] = family
        cp["prompt_id"] = prompt_id
        cp["replicate_index"] = rep

        records_by_family.setdefault(family, []).append(cp)
        all_results.append(cp)

    # Summarize by family
    print("=" * 70)
    print("CHANGEPOINT ANALYSIS (v9a)")
    print("=" * 70)

    family_summaries = {}
    for family in ["interruption", "creative", "control"]:
        recs = records_by_family.get(family, [])
        valid = [r for r in recs if "too_short" not in r]

        if not valid:
            print(f"\n  {family.upper()}: no valid records")
            continue

        magnitudes = [r["max_drop_magnitude"] for r in valid]
        positions = [r["max_drop_position"] for r in valid]
        sharpnesses = [r["drop_sharpness"] for r in valid]
        sustained_count = sum(1 for r in valid if r["sustained_drop"])
        rise_ratios = [r["rise_vs_drop_ratio"] for r in valid]

        summary = {
            "n": len(valid),
            "mean_drop_magnitude": round(_mean(magnitudes), 6),
            "mean_drop_position": round(_mean(positions), 4),
            "mean_drop_sharpness": round(_mean(sharpnesses), 4),
            "sustained_drop_rate": round(sustained_count / len(valid), 3),
            "mean_rise_vs_drop_ratio": round(_mean(rise_ratios), 4),
            "drop_positions": [round(p, 3) for p in sorted(positions)],
            "individual_sharpnesses": [round(s, 3) for s in sharpnesses],
        }
        family_summaries[family] = summary

        print(f"\n  {family.upper()} (n={len(valid)}):")
        print(f"    Drop magnitude:  {summary['mean_drop_magnitude']:.4f}")
        print(f"    Drop position:   {summary['mean_drop_position']:.3f}  (positions: {summary['drop_positions']})")
        print(f"    Drop sharpness:  {summary['mean_drop_sharpness']:.3f}  (individual: {summary['individual_sharpnesses']})")
        print(f"    Sustained rate:  {summary['sustained_drop_rate']:.1%}")
        print(f"    Rise/drop ratio: {summary['mean_rise_vs_drop_ratio']:.3f}")

        # Show what tokens are at the drop points
        print(f"    Tokens at drop:")
        for r in valid:
            ctx = " ".join(t.strip() for t in r["tokens_around_drop"])
            print(f"      [{r['prompt_id']}:rep{r['replicate_index']}] "
                  f"pos={r['max_drop_position']:.2f} "
                  f"mag={r['max_drop_magnitude']:.3f} "
                  f"sharp={r['drop_sharpness']:.2f} "
                  f'  "...{ctx}..."')

    # Pairwise comparisons
    print(f"\n  PAIRWISE COMPARISONS:")
    for fa, fb in [("interruption", "creative"), ("interruption", "control"), ("creative", "control")]:
        if fa in family_summaries and fb in family_summaries:
            sa = family_summaries[fa]
            sb = family_summaries[fb]
            print(f"\n    {fa} vs {fb}:")
            print(f"      sharpness diff:  {sa['mean_drop_sharpness'] - sb['mean_drop_sharpness']:+.3f}")
            print(f"      magnitude diff:  {sa['mean_drop_magnitude'] - sb['mean_drop_magnitude']:+.4f}")
            print(f"      position diff:   {sa['mean_drop_position'] - sb['mean_drop_position']:+.3f}")
            print(f"      sustained diff:  {sa['sustained_drop_rate'] - sb['sustained_drop_rate']:+.1%}")

    # Save full results
    full_summary = {
        "generated_at": datetime.now().isoformat(),
        "source": "logs/lean_logprob_v7",
        "total_records_analyzed": len(all_results),
        "family_summaries": family_summaries,
        "all_records": all_results,
    }
    _save_json(full_summary, OUTPUT_DIR / "changepoint_v9a_summary.json")

    # Post-audit
    post_audit = {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": 36,
        "actual_record_count": len(all_results),
        "record_count_complete": len(all_results) == 36,
        "summary_file": "changepoint_v9a_summary.json",
        "notes": [
            "Reanalysis of v7 data. Zero new generations.",
            "Changepoint = largest single-step entropy drop in smoothed trajectory.",
            "Primary metric: drop_sharpness (how much the biggest drop stands out).",
            "All 36 v7 records analyzed, no exclusions.",
        ],
    }
    _save_json(post_audit, OUTPUT_DIR / "changepoint_v9a_post_audit.json")

    print(f"\nSummary: {OUTPUT_DIR / 'changepoint_v9a_summary.json'}")
    print(f"Post-audit: {OUTPUT_DIR / 'changepoint_v9a_post_audit.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
