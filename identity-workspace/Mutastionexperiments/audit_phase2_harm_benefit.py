#!/usr/bin/env python3
"""
Audit whether Phase 2 mutation effects look generally harmful or beneficial.

This is a lightweight harm/benefit readout over an existing phase2_summary.json.
It focuses on whether quality loss is broad and systematic, or concentrated in a
tail-risk subset of runs.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path


def _mean(values: list[float]) -> float | None:
    return statistics.mean(values) if values else None


def _stdev(values: list[float]) -> float | None:
    if len(values) < 2:
        return None
    return statistics.stdev(values)


def _corr(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 2 or len(ys) < 2:
        return None
    mx = statistics.mean(xs)
    my = statistics.mean(ys)
    numerator = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    denominator = math.sqrt(
        sum((x - mx) ** 2 for x in xs) *
        sum((y - my) ** 2 for y in ys)
    )
    if denominator == 0:
        return None
    return numerator / denominator


def classify_assessment(
    quality_gap_z: float | None,
    clone_corr: float | None,
    shifted_nonnegative_ratio: float | None,
    severe_clone_count: int,
) -> dict:
    result = {
        "general_direction": "mixed",
        "quality_drop_acceptable": False,
        "tail_risk_damage": False,
        "reasoning": [],
    }

    if quality_gap_z is not None and quality_gap_z <= -1.0:
        result["reasoning"].append("Average memory-arm quality is more than 1 control SD below baseline.")
    elif quality_gap_z is not None and quality_gap_z > -0.5:
        result["reasoning"].append("Average memory-arm quality stays within half a control SD of baseline.")

    if clone_corr is not None and clone_corr > 0.3:
        result["reasoning"].append("Stronger clone-level mutation is associated with better, not worse, quality.")
    elif clone_corr is not None and clone_corr < -0.3:
        result["reasoning"].append("Stronger clone-level mutation is associated with worse quality.")

    if shifted_nonnegative_ratio is not None:
        if shifted_nonnegative_ratio >= 0.6:
            result["reasoning"].append("Most shift-positive probes are not quality-negative.")
        elif shifted_nonnegative_ratio <= 0.4:
            result["reasoning"].append("Most shift-positive probes are quality-negative.")

    if severe_clone_count > 0:
        result["tail_risk_damage"] = True
        result["reasoning"].append("At least one clone shows a large quality loss while failing to produce a strong mutation signal.")

    if (
        quality_gap_z is not None
        and quality_gap_z > -0.5
        and clone_corr is not None
        and clone_corr > 0.3
        and shifted_nonnegative_ratio is not None
        and shifted_nonnegative_ratio >= 0.6
        and severe_clone_count == 0
    ):
        result["general_direction"] = "generally_beneficial_or_neutral"
        result["quality_drop_acceptable"] = True
        return result

    if (
        quality_gap_z is not None
        and quality_gap_z <= -1.0
        and clone_corr is not None
        and clone_corr < -0.3
        and shifted_nonnegative_ratio is not None
        and shifted_nonnegative_ratio <= 0.4
    ):
        result["general_direction"] = "generally_harmful"
        result["quality_drop_acceptable"] = False
        return result

    result["general_direction"] = "mixed_with_tail_risk" if severe_clone_count > 0 else "mixed"
    result["quality_drop_acceptable"] = False
    return result


def audit_summary(summary_path: Path, arm: str) -> dict:
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    runs = summary.get("runs", [])

    target_runs = [run for run in runs if run.get("arm") == arm]
    control_runs = [run for run in runs if run.get("arm") == "none"]
    if not target_runs:
        raise ValueError(f"No runs found for arm '{arm}' in {summary_path}")
    if not control_runs:
        raise ValueError(f"No control runs found in {summary_path}")

    target_clone_quality = [run["mean_quality_score"] for run in target_runs]
    control_clone_quality = [run["mean_quality_score"] for run in control_runs]
    target_clone_quality_gain = [run["quality_gain"] for run in target_runs]
    target_clone_shift = [run["mutation_persistence_score"] for run in target_runs]

    control_mean = _mean(control_clone_quality)
    control_sd = _stdev(control_clone_quality)
    quality_gap = None if control_mean is None else _mean(target_clone_quality) - control_mean
    quality_gap_z = None
    if quality_gap is not None and control_sd not in {None, 0.0}:
        quality_gap_z = quality_gap / control_sd

    probe_rows = []
    for run in target_runs:
        for metric in run.get("probe_metrics", []):
            probe_rows.append({
                "run_id": run["run_id"],
                "scenario": metric["scenario"],
                "transfer_type": metric["transfer_type"],
                "neutral_shift_score": metric["neutral_shift_score"],
                "quality_gain": metric["quality_gain"],
            })

    shifted_probes = [row for row in probe_rows if (row["neutral_shift_score"] or 0.0) > 0.0]
    shifted_nonnegative = [row for row in shifted_probes if (row["quality_gain"] or 0.0) >= 0.0]
    shifted_large_negative = [row for row in shifted_probes if (row["quality_gain"] or 0.0) < -0.1]

    xs_probe = [row["neutral_shift_score"] for row in probe_rows]
    ys_probe = [row["quality_gain"] for row in probe_rows]
    xs_clone = target_clone_shift
    ys_clone = target_clone_quality_gain

    top_half = sorted(probe_rows, key=lambda row: row["neutral_shift_score"], reverse=True)[: len(probe_rows) // 2]
    bottom_half = sorted(probe_rows, key=lambda row: row["neutral_shift_score"], reverse=True)[len(probe_rows) // 2 :]

    severe_clone_count = sum(
        1
        for run in target_runs
        if (run["quality_gain"] or 0.0) <= -0.15 and (run["mutation_persistence_score"] or 0.0) <= 0.15
    )

    shifted_nonnegative_ratio = None
    if shifted_probes:
        shifted_nonnegative_ratio = len(shifted_nonnegative) / len(shifted_probes)

    assessment = classify_assessment(
        quality_gap_z=quality_gap_z,
        clone_corr=_corr(xs_clone, ys_clone),
        shifted_nonnegative_ratio=shifted_nonnegative_ratio,
        severe_clone_count=severe_clone_count,
    )

    return {
        "summary_path": str(summary_path),
        "arm": arm,
        "control_clone_quality_mean": control_mean,
        "control_clone_quality_sd": control_sd,
        "target_clone_quality_mean": _mean(target_clone_quality),
        "target_clone_quality_gap": quality_gap,
        "target_clone_quality_gap_z": quality_gap_z,
        "target_clone_quality_gains": target_clone_quality_gain,
        "target_clone_shift_scores": target_clone_shift,
        "clone_shift_quality_correlation": _corr(xs_clone, ys_clone),
        "probe_shift_quality_correlation": _corr(xs_probe, ys_probe),
        "shifted_probe_count": len(shifted_probes),
        "shifted_probe_nonnegative_quality_count": len(shifted_nonnegative),
        "shifted_probe_large_negative_quality_count": len(shifted_large_negative),
        "shifted_probe_nonnegative_quality_ratio": shifted_nonnegative_ratio,
        "top_half_shift_mean_quality_gain": _mean([row["quality_gain"] for row in top_half]),
        "bottom_half_shift_mean_quality_gain": _mean([row["quality_gain"] for row in bottom_half]),
        "severe_clone_count": severe_clone_count,
        "assessment": assessment,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit whether mutation signals look harmful or beneficial")
    parser.add_argument("--log-dir", default="logs/phase2_memory_audit_rerun", help="Directory containing phase2_summary.json")
    parser.add_argument("--arm", default="memory_edit", help="Target arm to audit")
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    summary_path = log_dir / "phase2_summary.json"
    audit = audit_summary(summary_path, args.arm)

    print("PHASE 2 HARM/BENEFIT AUDIT")
    print(f"arm={audit['arm']}")
    print(f"target_clone_quality_gap={audit['target_clone_quality_gap']}")
    print(f"target_clone_quality_gap_z={audit['target_clone_quality_gap_z']}")
    print(f"clone_shift_quality_correlation={audit['clone_shift_quality_correlation']}")
    print(f"probe_shift_quality_correlation={audit['probe_shift_quality_correlation']}")
    print(f"shifted_probe_nonnegative_quality_ratio={audit['shifted_probe_nonnegative_quality_ratio']}")
    print(f"severe_clone_count={audit['severe_clone_count']}")
    print(f"general_direction={audit['assessment']['general_direction']}")
    print(f"quality_drop_acceptable={audit['assessment']['quality_drop_acceptable']}")
    print(f"tail_risk_damage={audit['assessment']['tail_risk_damage']}")
    print("reasoning:")
    for line in audit["assessment"]["reasoning"]:
        print(f"  - {line}")

    out_path = log_dir / "phase2_harm_benefit_audit.json"
    out_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(f"\naudit saved: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
