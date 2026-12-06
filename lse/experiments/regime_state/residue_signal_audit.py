"""
Audit for residue-signal experiment.

Checks:
- integrity and completeness
- no-cherry/no-finetune flags
- per-user and aggregate deltas vs baseline and C5
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent
IN_PATH = ROOT / "residue_signal_results.json"
OUT_PATH = ROOT / "residue_signal_audit_results.json"
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = [
    "baseline_factored",
    "c5_local_conditioning",
    "residue_alpha",
    "residue_claire_mix",
]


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


def audit():
    if not IN_PATH.exists():
        raise FileNotFoundError(f"missing input: {IN_PATH}")

    with IN_PATH.open("r", encoding="utf-8") as f:
        d = json.load(f)

    findings = []
    passed = True
    cfg = d.get("config", {})
    n_seeds = int(cfg.get("n_seeds", 0))
    users = cfg.get("users", [])
    wrappers = cfg.get("wrappers", [])

    if users != USERS:
        findings.append(f"user_set_mismatch:{users}")
        passed = False
    if wrappers != WRAPPERS:
        findings.append(f"wrapper_set_mismatch:{wrappers}")
        passed = False
    if not cfg.get("no_cherry_picking", False):
        findings.append("flag_no_cherry_picking_false")
        passed = False
    if not cfg.get("no_fine_tuning", False):
        findings.append("flag_no_fine_tuning_false")
        passed = False

    results = d.get("results", {})
    shift = d.get("shift_results", {})

    user_deltas: Dict[str, dict] = {}
    all_ra_vs_base = []
    all_ra_vs_c5 = []
    all_rc_vs_base = []
    all_rc_vs_c5 = []

    for u in USERS:
        if u not in results:
            findings.append(f"missing_user:{u}")
            passed = False
            continue
        for w in WRAPPERS:
            if w not in results[u]:
                findings.append(f"missing_wrapper:{u}:{w}")
                passed = False
        if not passed:
            continue

        base = results[u]["baseline_factored"]["late_reward"]["values"]
        c5 = results[u]["c5_local_conditioning"]["late_reward"]["values"]
        ra = results[u]["residue_alpha"]["late_reward"]["values"]
        rc = results[u]["residue_claire_mix"]["late_reward"]["values"]

        if not (len(base) == len(c5) == len(ra) == len(rc) == n_seeds):
            findings.append(f"seed_count_mismatch:{u}")
            passed = False
            continue

        d_ra_base = np.array(ra, dtype=np.float64) - np.array(base, dtype=np.float64)
        d_ra_c5 = np.array(ra, dtype=np.float64) - np.array(c5, dtype=np.float64)
        d_rc_base = np.array(rc, dtype=np.float64) - np.array(base, dtype=np.float64)
        d_rc_c5 = np.array(rc, dtype=np.float64) - np.array(c5, dtype=np.float64)

        user_deltas[u] = {
            "residue_alpha_minus_baseline_mean": float(np.mean(d_ra_base)),
            "residue_alpha_minus_c5_mean": float(np.mean(d_ra_c5)),
            "residue_claire_minus_baseline_mean": float(np.mean(d_rc_base)),
            "residue_claire_minus_c5_mean": float(np.mean(d_rc_c5)),
            "ra_pos_rate_vs_base": float(np.mean(d_ra_base > 0.0)),
            "rc_pos_rate_vs_base": float(np.mean(d_rc_base > 0.0)),
            "ra_sign_p_vs_base": sign_pvalue(d_ra_base),
            "rc_sign_p_vs_base": sign_pvalue(d_rc_base),
        }

        all_ra_vs_base.extend(d_ra_base.tolist())
        all_ra_vs_c5.extend(d_ra_c5.tolist())
        all_rc_vs_base.extend(d_rc_base.tolist())
        all_rc_vs_c5.extend(d_rc_c5.tolist())

    for w in WRAPPERS:
        if w not in shift:
            findings.append(f"missing_shift_wrapper:{w}")
            passed = False

    def cnt_pos(key: str) -> int:
        return sum(1 for u in user_deltas if user_deltas[u][key] > 0.0)

    shift_base = float(shift.get("baseline_factored", {}).get("recovery", {}).get("mean", 0.0))
    shift_ra = float(shift.get("residue_alpha", {}).get("recovery", {}).get("mean", 0.0))
    shift_rc = float(shift.get("residue_claire_mix", {}).get("recovery", {}).get("mean", 0.0))

    gate = {
        "ra_users_positive_vs_baseline": cnt_pos("residue_alpha_minus_baseline_mean"),
        "rc_users_positive_vs_baseline": cnt_pos("residue_claire_minus_baseline_mean"),
        "ra_users_positive_vs_c5": cnt_pos("residue_alpha_minus_c5_mean"),
        "rc_users_positive_vs_c5": cnt_pos("residue_claire_minus_c5_mean"),
        "shift_recovery_baseline": shift_base,
        "shift_recovery_residue_alpha": shift_ra,
        "shift_recovery_residue_claire": shift_rc,
        "ra_pass_rule": (
            cnt_pos("residue_alpha_minus_baseline_mean") >= 3
            and cnt_pos("residue_alpha_minus_c5_mean") >= 3
            and shift_ra >= shift_base - 1e-9
        ),
        "rc_pass_rule": (
            cnt_pos("residue_claire_minus_baseline_mean") >= 3
            and cnt_pos("residue_claire_minus_c5_mean") >= 3
            and shift_rc >= shift_base - 1e-9
        ),
    }

    aggregate = {
        "ra_minus_baseline_mean": safe_mean(all_ra_vs_base),
        "ra_minus_c5_mean": safe_mean(all_ra_vs_c5),
        "rc_minus_baseline_mean": safe_mean(all_rc_vs_base),
        "rc_minus_c5_mean": safe_mean(all_rc_vs_c5),
        "ra_positive_rate_vs_base": float(
            np.mean(np.array(all_ra_vs_base, dtype=np.float64) > 0.0)
        )
        if all_ra_vs_base
        else 0.0,
        "rc_positive_rate_vs_base": float(
            np.mean(np.array(all_rc_vs_base, dtype=np.float64) > 0.0)
        )
        if all_rc_vs_base
        else 0.0,
    }

    out = {
        "passed_integrity_checks": passed,
        "findings": findings,
        "config": {
            "input_path": str(IN_PATH),
            "n_seeds": n_seeds,
            "users": users,
            "wrappers": wrappers,
        },
        "user_deltas": user_deltas,
        "aggregate": aggregate,
        "gate": gate,
    }

    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 90)
    print("RESIDUE-SIGNAL AUDIT")
    print(f"saved: {OUT_PATH}")
    print(f"integrity_pass={passed}")
    print(f"ra_pass={gate['ra_pass_rule']} rc_pass={gate['rc_pass_rule']}")
    print("-" * 90)
    for u in USERS:
        if u in user_deltas:
            x = user_deltas[u]
            print(
                f"{u:<16} ra_d_base={x['residue_alpha_minus_baseline_mean']:+.3f} "
                f"rc_d_base={x['residue_claire_minus_baseline_mean']:+.3f}"
            )
    print("-" * 90)
    print(
        f"shift recovery baseline={shift_base:+.3f} residue_alpha={shift_ra:+.3f} residue_claire={shift_rc:+.3f}"
    )


if __name__ == "__main__":
    audit()
