"""
Formal audit for warm-start + coupling fingerprint experiment outputs.

Usage:
  python code_audit.py [result1.json] [result2.json]

If two files are supplied, the script also reports replication consistency.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
DEFAULT_RESULT = ROOT / "warmstart_fingerprint_results.json"
OUT_PATH = ROOT / "warmstart_fingerprint_audit_results.json"
ARMS = ["hard", "warm", "fresh"]


def _mean(xs: List[float]) -> float:
    return float(np.mean(np.asarray(xs, dtype=np.float64))) if xs else 0.0


def audit_single(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        d = json.load(f)

    findings = []
    passed_integrity = True

    cfg = d.get("config", {})
    n_seeds = int(cfg.get("n_seeds", 0))
    if n_seeds <= 0:
        findings.append("invalid_n_seeds")
        passed_integrity = False

    exp1 = d.get("experiment_1", {})
    exp2 = d.get("experiment_2", {})
    summary = d.get("summary", {})

    for arm in ARMS:
        if arm not in exp1:
            findings.append(f"missing_arm:{arm}")
            passed_integrity = False
            continue
        for metric in ("domain", "general", "convergence_turn"):
            if metric not in exp1[arm]:
                findings.append(f"missing_metric:{arm}:{metric}")
                passed_integrity = False
                continue
            vals = exp1[arm][metric]
            if len(vals) != n_seeds:
                findings.append(f"seed_count_mismatch:{arm}:{metric}:{len(vals)}!={n_seeds}")
                passed_integrity = False

    for k in ("accuracy", "correct_routes", "total_routes"):
        if k not in exp2:
            findings.append(f"missing_experiment2:{k}")
            passed_integrity = False

    # Derived metrics
    hard_d = exp1.get("hard", {}).get("domain", [])
    warm_d = exp1.get("warm", {}).get("domain", [])
    fresh_d = exp1.get("fresh", {}).get("domain", [])
    hard_g = exp1.get("hard", {}).get("general", [])
    warm_g = exp1.get("warm", {}).get("general", [])
    fresh_g = exp1.get("fresh", {}).get("general", [])
    warm_c = exp1.get("warm", {}).get("convergence_turn", [])
    fresh_c = exp1.get("fresh", {}).get("convergence_turn", [])

    warm_minus_hard_domain = _mean(warm_d) - _mean(hard_d)
    warm_minus_fresh_domain = _mean(warm_d) - _mean(fresh_d)
    warm_minus_hard_general = _mean(warm_g) - _mean(hard_g)
    warm_minus_fresh_general = _mean(warm_g) - _mean(fresh_g)
    warm_minus_fresh_conv = _mean(warm_c) - _mean(fresh_c)
    routing_acc = float(exp2.get("accuracy", 0.0))

    # Gates:
    # 1) Warm must beat hard on domain.
    # 2) Warm should not degrade general materially vs hard/fresh (>1% absolute).
    # 3) Warm should converge faster than fresh.
    # 4) Fingerprint routing must be >= 0.80.
    gate = {
        "warm_beats_hard_domain": warm_minus_hard_domain > 0.0,
        "warm_general_guard": (
            abs(warm_minus_hard_general) <= 0.01 and abs(warm_minus_fresh_general) <= 0.01
        ),
        "warm_faster_than_fresh": warm_minus_fresh_conv < 0.0,
        "routing_accuracy_pass": routing_acc >= 0.80,
    }
    gate["pass_rule"] = all(gate.values())

    return {
        "path": str(path),
        "seed_offset": cfg.get("seed_offset"),
        "passed_integrity_checks": passed_integrity,
        "findings": findings,
        "metrics": {
            "warm_minus_hard_domain": warm_minus_hard_domain,
            "warm_minus_fresh_domain": warm_minus_fresh_domain,
            "warm_minus_hard_general": warm_minus_hard_general,
            "warm_minus_fresh_general": warm_minus_fresh_general,
            "warm_minus_fresh_convergence_turns": warm_minus_fresh_conv,
            "routing_accuracy": routing_acc,
            "summary_warm_domain_mean": summary.get("warm_domain_mean"),
            "summary_hard_domain_mean": summary.get("hard_domain_mean"),
            "summary_fresh_domain_mean": summary.get("fresh_domain_mean"),
        },
        "gate": gate,
    }


def main(argv: List[str]):
    files = [Path(a) for a in argv[1:]] if len(argv) > 1 else [DEFAULT_RESULT]
    runs = []
    for p in files:
        if not p.exists():
            runs.append({"path": str(p), "missing": True})
            continue
        runs.append(audit_single(p))

    present = [r for r in runs if not r.get("missing")]
    replication = {}
    if len(present) >= 2:
        signs = [np.sign(r["metrics"]["warm_minus_hard_domain"]) for r in present]
        route_flags = [r["gate"]["routing_accuracy_pass"] for r in present]
        pass_flags = [r["gate"]["pass_rule"] for r in present]
        replication = {
            "runs_compared": len(present),
            "consistent_warm_vs_hard_sign": all(s == signs[0] for s in signs),
            "all_routing_pass": all(route_flags),
            "all_gate_pass": all(pass_flags),
            "any_gate_pass": any(pass_flags),
        }
    else:
        replication = {"runs_compared": len(present), "note": "replication needs >=2 runs"}

    out = {"runs": runs, "replication": replication}
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 96)
    print("WARMSTART/FINGERPRINT AUDIT")
    print(f"saved: {OUT_PATH}")
    print("=" * 96)
    for r in runs:
        if r.get("missing"):
            print(f"missing: {r['path']}")
            continue
        m = r["metrics"]
        g = r["gate"]
        print(
            f"run={r['path']} seed_offset={r.get('seed_offset')} "
            f"integrity={r['passed_integrity_checks']} pass={g['pass_rule']} "
            f"warm-hard={m['warm_minus_hard_domain']:+.4f} "
            f"route={m['routing_accuracy']:.3f}"
        )
    print("-" * 96)
    print(f"replication: {replication}")


if __name__ == "__main__":
    main(sys.argv)
