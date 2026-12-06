"""
Audit nonlocal-head-lite runs.

Usage:
  python nonlocal_head_lite_audit.py [run1.json] [run2.json]

If two runs are provided (primary + replication), this script reports
per-run integrity/gates and replication consistency.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
DEFAULT_PRIMARY = ROOT / "nonlocal_head_lite_results.json"
DEFAULT_REPL = ROOT / "nonlocal_head_lite_results_replication.json"
OUT_PATH = ROOT / "nonlocal_head_lite_audit_results.json"
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = ["baseline_factored", "c5_local_conditioning", "flow_alpha", "nonlocal_head_lite"]


def safe_mean(x: List[float]) -> float:
    return float(np.mean(np.array(x, dtype=np.float64))) if x else 0.0


def sign_pvalue(diffs: np.ndarray) -> float:
    n = len(diffs)
    if n == 0:
        return 1.0
    pos = int(np.sum(diffs > 0))
    exp = n / 2.0
    var = n / 4.0
    if var < 1e-12:
        return 1.0
    z = (pos - exp) / math.sqrt(var)
    return float(math.erfc(abs(z) / math.sqrt(2.0)))


def audit_single(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        d = json.load(f)

    findings = []
    passed_integrity = True

    cfg = d.get("config", {})
    n_seeds = int(cfg.get("n_seeds", 0))
    if cfg.get("users", []) != USERS:
        findings.append(f"user_set_mismatch:{cfg.get('users')}")
        passed_integrity = False
    if cfg.get("wrappers", []) != WRAPPERS:
        findings.append(f"wrapper_set_mismatch:{cfg.get('wrappers')}")
        passed_integrity = False
    if not cfg.get("no_cherry_picking", False):
        findings.append("flag_no_cherry_picking_false")
        passed_integrity = False
    if not cfg.get("no_fine_tuning", False):
        findings.append("flag_no_fine_tuning_false")
        passed_integrity = False

    results = d.get("results", {})
    shift = d.get("shift_results", {})
    user_deltas: Dict[str, dict] = {}
    all_vs_base = []
    all_vs_c5 = []
    all_vs_flow = []

    for u in USERS:
        if u not in results:
            findings.append(f"missing_user:{u}")
            passed_integrity = False
            continue
        for w in WRAPPERS:
            if w not in results[u]:
                findings.append(f"missing_wrapper:{u}:{w}")
                passed_integrity = False
        if not passed_integrity:
            continue

        base = results[u]["baseline_factored"]["late_reward"]["values"]
        c5 = results[u]["c5_local_conditioning"]["late_reward"]["values"]
        flow = results[u]["flow_alpha"]["late_reward"]["values"]
        nh = results[u]["nonlocal_head_lite"]["late_reward"]["values"]
        if not (len(base) == len(c5) == len(flow) == len(nh) == n_seeds):
            findings.append(f"seed_count_mismatch:{u}")
            passed_integrity = False
            continue

        d_base = np.array(nh, dtype=np.float64) - np.array(base, dtype=np.float64)
        d_c5 = np.array(nh, dtype=np.float64) - np.array(c5, dtype=np.float64)
        d_flow = np.array(nh, dtype=np.float64) - np.array(flow, dtype=np.float64)
        user_deltas[u] = {
            "nonlocal_minus_baseline_mean": float(np.mean(d_base)),
            "nonlocal_minus_c5_mean": float(np.mean(d_c5)),
            "nonlocal_minus_flow_mean": float(np.mean(d_flow)),
            "pos_rate_vs_baseline": float(np.mean(d_base > 0.0)),
            "pos_rate_vs_c5": float(np.mean(d_c5 > 0.0)),
            "sign_p_vs_baseline": sign_pvalue(d_base),
            "sign_p_vs_c5": sign_pvalue(d_c5),
        }
        all_vs_base.extend(d_base.tolist())
        all_vs_c5.extend(d_c5.tolist())
        all_vs_flow.extend(d_flow.tolist())

    for w in WRAPPERS:
        if w not in shift:
            findings.append(f"missing_shift_wrapper:{w}")
            passed_integrity = False

    users_pos_base = sum(1 for u in user_deltas if user_deltas[u]["nonlocal_minus_baseline_mean"] > 0.0)
    users_pos_c5 = sum(1 for u in user_deltas if user_deltas[u]["nonlocal_minus_c5_mean"] > 0.0)
    shift_base = float(shift.get("baseline_factored", {}).get("recovery", {}).get("mean", 0.0))
    shift_nh = float(shift.get("nonlocal_head_lite", {}).get("recovery", {}).get("mean", 0.0))

    gate = {
        "users_positive_vs_baseline": users_pos_base,
        "users_positive_vs_c5": users_pos_c5,
        "shift_recovery_baseline": shift_base,
        "shift_recovery_nonlocal": shift_nh,
        "pass_rule": (
            users_pos_base >= 3
            and users_pos_c5 >= 3
            and shift_nh >= shift_base - 1e-9
        ),
    }

    return {
        "path": str(path),
        "seed_offset": cfg.get("seed_offset"),
        "passed_integrity_checks": passed_integrity,
        "findings": findings,
        "user_deltas": user_deltas,
        "aggregate": {
            "nonlocal_minus_baseline_mean": safe_mean(all_vs_base),
            "nonlocal_minus_c5_mean": safe_mean(all_vs_c5),
            "nonlocal_minus_flow_mean": safe_mean(all_vs_flow),
            "nonlocal_positive_rate_vs_baseline": float(
                np.mean(np.array(all_vs_base, dtype=np.float64) > 0.0)
            )
            if all_vs_base
            else 0.0,
        },
        "gate": gate,
    }


def main(argv: List[str]):
    files = []
    if len(argv) >= 2:
        files = [Path(a) for a in argv[1:]]
    else:
        files = [DEFAULT_PRIMARY]
        if DEFAULT_REPL.exists():
            files.append(DEFAULT_REPL)

    runs = []
    for p in files:
        if not p.exists():
            runs.append({"path": str(p), "missing": True})
            continue
        runs.append(audit_single(p))

    # Replication consistency: signs and pass agreement across present runs.
    present = [r for r in runs if not r.get("missing")]
    replication = {}
    if len(present) >= 2:
        signs_base = [np.sign(r["aggregate"]["nonlocal_minus_baseline_mean"]) for r in present]
        signs_c5 = [np.sign(r["aggregate"]["nonlocal_minus_c5_mean"]) for r in present]
        gate_flags = [bool(r["gate"]["pass_rule"]) for r in present]
        replication = {
            "runs_compared": len(present),
            "consistent_sign_vs_baseline": all(s == signs_base[0] for s in signs_base),
            "consistent_sign_vs_c5": all(s == signs_c5[0] for s in signs_c5),
            "all_runs_gate_pass": all(gate_flags),
            "any_run_gate_pass": any(gate_flags),
        }
    else:
        replication = {
            "runs_compared": len(present),
            "note": "replication check requires at least 2 runs",
        }

    out = {
        "runs": runs,
        "replication": replication,
    }
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 100)
    print("NONLOCAL-HEAD-LITE AUDIT")
    print(f"saved: {OUT_PATH}")
    print("=" * 100)
    for r in runs:
        if r.get("missing"):
            print(f"missing: {r['path']}")
            continue
        print(
            f"run={r['path']} seed_offset={r.get('seed_offset')} "
            f"integrity={r['passed_integrity_checks']} pass={r['gate']['pass_rule']} "
            f"d_base={r['aggregate']['nonlocal_minus_baseline_mean']:+.4f} "
            f"d_c5={r['aggregate']['nonlocal_minus_c5_mean']:+.4f}"
        )
    print("-" * 100)
    print(f"replication: {replication}")


if __name__ == "__main__":
    main(sys.argv)
