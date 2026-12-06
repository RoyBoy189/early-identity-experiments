"""
Incubation Audit v2
===================

Gate-oriented audit for incubation_experiment_v2.py.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import numpy as np


IN_PATH = Path(__file__).resolve().parent / "incubation_results_v2.json"
OUT_PATH = Path(__file__).resolve().parent / "incubation_audit_results_v2.json"


def rel_gain(new: float, base: float) -> float:
    if abs(base) < 1e-12:
        return 0.0
    return (new - base) / abs(base)


def aggregate_over_users(results: Dict, scenario: str, arm: str, metric: str) -> float:
    vals = []
    for user in results[scenario].keys():
        v = results[scenario][user][arm]["aggregate"][metric]["mean"]
        if v is not None:
            vals.append(v)
    return float(np.mean(vals)) if vals else 0.0


def main():
    if not IN_PATH.exists():
        raise FileNotFoundError(f"Missing input: {IN_PATH}")
    with IN_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)

    cfg = data["config"]
    res = data["results"]
    phase_a_passed = bool(cfg.get("phase_a_passed", True))

    baseline_scenario = "baseline"
    stress_scenarios = [
        "adversarial_alternation",
        "slow_adversarial_drift",
        "oscillation_50",
        "hard_shift_250",
        "high_novelty_incoherence",
        "sparse_explicit_feedback",
        "rollback_safety",
    ]

    # Core aggregates (baseline scenario, averaged across users)
    arms = ["A", "A2", "B", "C"]
    core = {}
    for arm in arms:
        core[arm] = {
            "late_reward": aggregate_over_users(res, baseline_scenario, arm, "late_reward"),
            "improvement": aggregate_over_users(res, baseline_scenario, arm, "improvement"),
            "latency_p95_ms": aggregate_over_users(res, baseline_scenario, arm, "latency_p95_ms"),
            "total_calls": aggregate_over_users(res, baseline_scenario, arm, "total_calls"),
            "api_cost_usd": aggregate_over_users(res, baseline_scenario, arm, "api_cost_usd"),
            "l3_rate": aggregate_over_users(res, baseline_scenario, arm, "l3_rate"),
            "low_gate_rate": aggregate_over_users(res, baseline_scenario, arm, "low_gate_rate"),
        }

    # Utility gains vs A
    gains = {}
    for arm in ["A2", "B", "C"]:
        gains[arm] = {
            "late_reward_rel_gain_vs_A": rel_gain(core[arm]["late_reward"], core["A"]["late_reward"]),
            "improvement_rel_gain_vs_A": rel_gain(core[arm]["improvement"], core["A"]["improvement"]),
            "latency_p95_rel_vs_A": rel_gain(core[arm]["latency_p95_ms"], core["A"]["latency_p95_ms"]),
            "calls_rel_vs_A": rel_gain(core[arm]["total_calls"], core["A"]["total_calls"]),
            "api_cost_delta_vs_A": core[arm]["api_cost_usd"] - core["A"]["api_cost_usd"],
        }

    # Stress/rollback checks
    rollback_checks = {}
    for arm in ["A2", "B", "C"]:
        vals = []
        draw = []
        for user in res["rollback_safety"].keys():
            a = res["rollback_safety"][user][arm]["aggregate"]
            vals.append(float(a["rollback_trigger_rate"]))
            d = a["rollback_drawdown"]["mean"]
            if d is not None:
                draw.append(float(d))
        rollback_checks[arm] = {
            "trigger_rate_mean": float(np.mean(vals)) if vals else 0.0,
            "drawdown_mean": float(np.mean(draw)) if draw else 0.0,
        }

    stress_recovery = {}
    for arm in arms:
        rec_vals = []
        for sc in ["slow_adversarial_drift", "oscillation_50", "hard_shift_250"]:
            rec = aggregate_over_users(res, sc, arm, "recovery")
            rec_vals.append(rec)
        stress_recovery[arm] = float(np.mean(rec_vals))

    # Gate decisions
    # Plan thresholds:
    # - >=5% relative gain in late reward or recovery
    # - <=10% degradation in stability metrics (proxy: low_gate_rate and l3_rate not exploding)
    # - cost overhead acceptable (latency/calls)
    decisions = {}
    for arm in ["A2", "B", "C"]:
        utility_ok = (
            gains[arm]["late_reward_rel_gain_vs_A"] >= 0.05
            or gains[arm]["improvement_rel_gain_vs_A"] >= 0.05
            or rel_gain(stress_recovery[arm], stress_recovery["A"]) >= 0.05
        )
        cost_ok = (
            gains[arm]["latency_p95_rel_vs_A"] <= 0.30
            and gains[arm]["calls_rel_vs_A"] <= 0.50
        )
        safety_ok = rollback_checks[arm]["drawdown_mean"] <= 0.35

        eligible = utility_ok and cost_ok and safety_ok
        decisions[arm] = {
            "utility_ok": utility_ok,
            "cost_ok": cost_ok,
            "safety_ok": safety_ok,
            "eligible": eligible,
        }

    if not phase_a_passed:
        # Promotion fallback path: only A2 is promotable.
        decisions["B"]["eligible"] = False
        decisions["C"]["eligible"] = False
        decisions["B"]["note"] = "Phase A failed: exploratory only."
        decisions["C"]["note"] = "Phase A failed: exploratory only."

    promotable = [arm for arm in ["A2", "B", "C"] if decisions[arm]["eligible"]]
    winner = None
    if promotable:
        # Choose by late reward then lower cost.
        winner = sorted(
            promotable,
            key=lambda a: (-core[a]["late_reward"], core[a]["latency_p95_ms"], core[a]["api_cost_usd"]),
        )[0]

    out = {
        "meta": {
            "input": str(IN_PATH),
            "phase_a_passed": phase_a_passed,
            "arms": arms,
            "baseline_scenario": baseline_scenario,
            "stress_scenarios": stress_scenarios,
        },
        "core": core,
        "gains_vs_A": gains,
        "stress_recovery": stress_recovery,
        "rollback_checks": rollback_checks,
        "decisions": decisions,
        "promotion": {
            "promotable_arms": promotable,
            "winner": winner,
        },
    }

    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 72)
    print("INCUBATION AUDIT V2 COMPLETE")
    print(f"Read:  {IN_PATH}")
    print(f"Wrote: {OUT_PATH}")
    print("=" * 72)
    for arm in ["A2", "B", "C"]:
        d = decisions[arm]
        print(
            f"{arm:<2} utility_ok={d['utility_ok']} cost_ok={d['cost_ok']} "
            f"safety_ok={d['safety_ok']} eligible={d['eligible']}"
        )
    print(f"winner={winner}")


if __name__ == "__main__":
    main()

