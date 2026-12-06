"""
Incubation Experiment Audit
==========================

Audits `incubation_results.json` with explicit, reproducible checks.
No cherry-picking: all users and seeds are inspected.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


RESULTS_PATH = Path(__file__).resolve().parent / "incubation_results.json"


def mean_diff(a: List[float], b: List[float]) -> float:
    return float(np.mean(np.array(a, dtype=np.float64) - np.array(b, dtype=np.float64)))


def paired_pass_rate(a: List[float], b: List[float], threshold: float = 0.0) -> float:
    d = np.array(a, dtype=np.float64) - np.array(b, dtype=np.float64)
    return float(np.mean(d > threshold))


def extract_metric(per_user: Dict, user: str, wrapper: str, key: str) -> List[float]:
    return [float(s[key]) for s in per_user[user][wrapper]["seed_summaries"]]


def completeness_check(data: Dict) -> Tuple[bool, List[str]]:
    cfg = data["config"]
    users = cfg["users"]
    wrappers = cfg["wrappers"]
    expected_seeds = cfg["n_seeds"]

    issues = []
    for user in users:
        if user not in data["per_user"]:
            issues.append(f"missing user block: {user}")
            continue
        for wrapper in wrappers:
            if wrapper not in data["per_user"][user]:
                issues.append(f"missing wrapper block: user={user}, wrapper={wrapper}")
                continue
            n = len(data["per_user"][user][wrapper]["seed_summaries"])
            if n != expected_seeds:
                issues.append(
                    f"seed count mismatch user={user}, wrapper={wrapper}, got={n}, expected={expected_seeds}"
                )
    return (len(issues) == 0), issues


def audit():
    if not RESULTS_PATH.exists():
        raise FileNotFoundError(f"Missing results file: {RESULTS_PATH}")

    with RESULTS_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)

    per_user = data["per_user"]
    users = data["config"]["users"]

    report = {
        "checks": {},
        "per_user": {},
        "global": {},
        "verdict": {},
    }

    # A0: Completeness / no missing seeds
    ok, issues = completeness_check(data)
    report["checks"]["A0_completeness"] = {"passed": ok, "issues": issues}

    # A1: Learning signal beyond annealing (observable vs frozen_observable)
    a1 = {}
    for user in users:
        obs = extract_metric(per_user, user, "organism_observable", "late_bundled")
        frozen = extract_metric(per_user, user, "frozen_observable", "late_bundled")
        a1[user] = {
            "mean_diff_obs_minus_frozen": mean_diff(obs, frozen),
            "paired_pass_rate": paired_pass_rate(obs, frozen, threshold=0.0),
        }
    report["checks"]["A1_learning_beyond_annealing"] = a1

    # A2: Realism gap (factored minus observable)
    a2 = {}
    for user in users:
        fact = extract_metric(per_user, user, "organism_factored", "late_bundled")
        obs = extract_metric(per_user, user, "organism_observable", "late_bundled")
        a2[user] = {
            "mean_diff_factored_minus_observable": mean_diff(fact, obs),
            "paired_pass_rate": paired_pass_rate(fact, obs, threshold=0.0),
        }
    report["checks"]["A2_realism_gap_oracle_advantage"] = a2

    # A3: Conditioning effect
    a3 = {}
    for user in users:
        obs_cond = extract_metric(per_user, user, "organism_observable_cond", "late_bundled")
        obs_no = extract_metric(per_user, user, "organism_observable", "late_bundled")
        fact_cond = extract_metric(per_user, user, "organism_factored_cond", "late_bundled")
        fact_no = extract_metric(per_user, user, "organism_factored", "late_bundled")
        a3[user] = {
            "observable_cond_minus_no_cond": mean_diff(obs_cond, obs_no),
            "observable_cond_pass_rate": paired_pass_rate(obs_cond, obs_no, threshold=0.005),
            "factored_cond_minus_no_cond": mean_diff(fact_cond, fact_no),
            "factored_cond_pass_rate": paired_pass_rate(fact_cond, fact_no, threshold=0.005),
        }
    report["checks"]["A3_conditioning_value"] = a3

    # A4: Cost-performance frontier (late reward and avg cost)
    frontier = {}
    for user in users:
        wrappers = data["config"]["wrappers"]
        rows = []
        for w in wrappers:
            agg = per_user[user][w]["aggregate"]
            rows.append(
                {
                    "wrapper": w,
                    "late_bundled_mean": agg["late_bundled_mean"],
                    "avg_cost_mean": agg["avg_cost_mean"],
                    "improvement_mean": agg["improvement_mean"],
                }
            )

        # Identify non-dominated wrappers (maximize reward/improvement, minimize cost)
        non_dominated = []
        for i, a in enumerate(rows):
            dominated = False
            for j, b in enumerate(rows):
                if i == j:
                    continue
                better_or_equal = (
                    b["late_bundled_mean"] >= a["late_bundled_mean"]
                    and b["improvement_mean"] >= a["improvement_mean"]
                    and b["avg_cost_mean"] <= a["avg_cost_mean"]
                )
                strictly_better = (
                    b["late_bundled_mean"] > a["late_bundled_mean"]
                    or b["improvement_mean"] > a["improvement_mean"]
                    or b["avg_cost_mean"] < a["avg_cost_mean"]
                )
                if better_or_equal and strictly_better:
                    dominated = True
                    break
            if not dominated:
                non_dominated.append(a["wrapper"])

        frontier[user] = {"rows": rows, "non_dominated": sorted(non_dominated)}
    report["checks"]["A4_cost_performance_frontier"] = frontier

    # A5: Shift robustness
    shift = data["shift_test"]
    report["checks"]["A5_shift_recovery"] = shift

    # Global concise verdict
    global_flags = {
        "completeness_passed": report["checks"]["A0_completeness"]["passed"],
        "learning_beats_annealing_all_users": all(
            report["checks"]["A1_learning_beyond_annealing"][u]["mean_diff_obs_minus_frozen"] > 0.0
            for u in users
        ),
        "conditioning_strong_any_user": any(
            report["checks"]["A3_conditioning_value"][u]["observable_cond_minus_no_cond"] > 0.01
            or report["checks"]["A3_conditioning_value"][u]["factored_cond_minus_no_cond"] > 0.01
            for u in users
        ),
    }
    report["global"] = global_flags

    summary = []
    if not global_flags["completeness_passed"]:
        summary.append("Data integrity issue: missing users/wrappers/seeds.")
    if global_flags["learning_beats_annealing_all_users"]:
        summary.append("Observable learning outperforms annealing-only control for all users.")
    else:
        summary.append("Learning-vs-annealing advantage is not universal across users.")
    if global_flags["conditioning_strong_any_user"]:
        summary.append("Conditioning provides meaningful gains for at least one user regime.")
    else:
        summary.append("Conditioning gains remain weak under current state design.")
    report["verdict"]["summary"] = summary

    out_path = Path(__file__).resolve().parent / "incubation_audit_results.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("=" * 72)
    print("INCUBATION AUDIT COMPLETE")
    print(f"Read:  {RESULTS_PATH}")
    print(f"Wrote: {out_path}")
    print("=" * 72)
    for line in summary:
        print(f"- {line}")


if __name__ == "__main__":
    audit()

