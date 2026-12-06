"""
Phase 1 Interruption-Signal Audit
=================================

Tests whether pre-decision structure carries meaningful predictive signal
in the Q-table setting.

Primary checks:
  A) Per-table correlation: entropy(t, table_i) vs per_dec_reward(t, table_i)
  B) Cross-table divergence: mean pairwise JSD(pre_dists across tables) vs bundled_reward

All users, all seeds are included. No filtering/cherry-picking.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np


RESULTS_PATH = Path(__file__).resolve().parent / "phase1_results.json"
OUT_PATH = Path(__file__).resolve().parent / "phase1_interruption_audit_results.json"

USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
TABLE_NAMES = ["framing", "context", "augment", "gate", "postprocess", "memory"]


def safe_corr(x: np.ndarray, y: np.ndarray) -> float:
    if len(x) < 3:
        return 0.0
    sx = float(np.std(x))
    sy = float(np.std(y))
    if sx < 1e-12 or sy < 1e-12:
        return 0.0
    return float(np.corrcoef(x, y)[0, 1])


def detrended_corr(x: np.ndarray, y: np.ndarray) -> float:
    """
    Correlation after removing linear trend vs turn index from both series.
    """
    n = len(x)
    if n < 3:
        return 0.0
    t = np.arange(n, dtype=np.float64)
    # Residualize x on t
    x_coef = np.polyfit(t, x, deg=1)
    y_coef = np.polyfit(t, y, deg=1)
    x_res = x - (x_coef[0] * t + x_coef[1])
    y_res = y - (y_coef[0] * t + y_coef[1])
    return safe_corr(x_res, y_res)


def normal_two_sided_p(z: float) -> float:
    # Two-sided p-value from normal approximation.
    return float(math.erfc(abs(z) / math.sqrt(2.0)))


def mean_test(values: List[float]) -> Dict:
    arr = np.array(values, dtype=np.float64)
    n = len(arr)
    mean = float(np.mean(arr))
    std = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    if n > 1 and std > 1e-12:
        se = std / math.sqrt(n)
        z = mean / se
        p = normal_two_sided_p(z)
    else:
        z = 0.0
        p = 1.0
    return {"n": n, "mean_r": mean, "std_r": std, "z": float(z), "p_approx": float(p)}


def js_divergence(p: np.ndarray, q: np.ndarray) -> float:
    eps = 1e-12
    p = np.clip(p.astype(np.float64), eps, 1.0)
    q = np.clip(q.astype(np.float64), eps, 1.0)
    p /= np.sum(p)
    q /= np.sum(q)
    m = 0.5 * (p + q)
    kl_pm = float(np.sum(p * np.log2(p / m)))
    kl_qm = float(np.sum(q * np.log2(q / m)))
    return 0.5 * (kl_pm + kl_qm)


def pad_dist(d: List[float], target_len: int = 4) -> np.ndarray:
    arr = np.array(d, dtype=np.float64)
    if len(arr) >= target_len:
        arr = arr[:target_len]
    else:
        arr = np.concatenate([arr, np.zeros(target_len - len(arr), dtype=np.float64)])
    s = float(np.sum(arr))
    if s < 1e-12:
        return np.ones(target_len, dtype=np.float64) / target_len
    return arr / s


def run_audit():
    if not RESULTS_PATH.exists():
        raise FileNotFoundError(f"Missing results file: {RESULTS_PATH}")

    with RESULTS_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)

    out = {
        "meta": {
            "source": str(RESULTS_PATH),
            "users": USERS,
            "tables": TABLE_NAMES,
            "notes": [
                "Per-table significance is tested on seed-level correlations (n=40 per user/table).",
                "Cross-table JSD pads distributions to length 4 so all tables can be compared.",
                "p-values use normal approximation on seed-level means.",
            ],
        },
        "per_table_entropy_reward": {},
        "cross_table_jsd_bundled": {},
        "summary": {},
    }

    significant_counts = {u: 0 for u in USERS}
    weak_effect_counts = {u: 0 for u in USERS}

    for user in USERS:
        user_data = data["per_user"][user]["learning"]
        per_table = {}

        # A) entropy vs per-decision reward, table by table
        for t_idx, t_name in enumerate(TABLE_NAMES):
            seed_rs = []
            seed_rs_detrended = []
            for seed in range(len(user_data["entropies"])):
                ent = np.array([user_data["entropies"][seed][turn][t_idx] for turn in range(len(user_data["entropies"][seed]))], dtype=np.float64)
                rew = np.array([user_data["per_dec_reward"][seed][turn][t_idx] for turn in range(len(user_data["per_dec_reward"][seed]))], dtype=np.float64)
                seed_rs.append(safe_corr(ent, rew))
                seed_rs_detrended.append(detrended_corr(ent, rew))

            stats = mean_test(seed_rs)
            stats_detrended = mean_test(seed_rs_detrended)
            pooled_ent = np.array(user_data["entropies"], dtype=np.float64)[:, :, t_idx].reshape(-1)
            pooled_rew = np.array(user_data["per_dec_reward"], dtype=np.float64)[:, :, t_idx].reshape(-1)
            stats["pooled_r"] = safe_corr(pooled_ent, pooled_rew)
            stats["seed_r_values"] = seed_rs
            stats["detrended"] = stats_detrended
            per_table[t_name] = stats

            if stats["p_approx"] < 0.05:
                significant_counts[user] += 1
            if abs(stats["mean_r"]) < 0.05:
                weak_effect_counts[user] += 1

        out["per_table_entropy_reward"][user] = per_table

        # B) Cross-table JSD vs bundled reward
        seed_rs = []
        seed_rs_detrended = []
        for seed in range(len(user_data["pre_dists"])):
            jsd_series = []
            bund = np.array(user_data["bundled"][seed], dtype=np.float64)
            for turn in range(len(user_data["pre_dists"][seed])):
                dists = user_data["pre_dists"][seed][turn]
                padded = [pad_dist(d, target_len=4) for d in dists]
                pair_jsd = []
                for i in range(len(padded)):
                    for j in range(i + 1, len(padded)):
                        pair_jsd.append(js_divergence(padded[i], padded[j]))
                jsd_series.append(float(np.mean(pair_jsd)) if pair_jsd else 0.0)

            jsd_arr = np.array(jsd_series, dtype=np.float64)
            seed_rs.append(safe_corr(jsd_arr, bund))
            seed_rs_detrended.append(detrended_corr(jsd_arr, bund))

        jsd_stats = mean_test(seed_rs)
        jsd_stats["detrended"] = mean_test(seed_rs_detrended)
        out["cross_table_jsd_bundled"][user] = jsd_stats

    # Summary flags
    out["summary"] = {
        "significant_table_counts": significant_counts,
        "weak_effect_table_counts_abs_r_lt_0_05": weak_effect_counts,
        "interpretation": [
            "If many p-values are significant but |r| is tiny, effects are likely statistically detectable but practically weak.",
            "Seed-level test is stricter than pooled-point test and reduces pseudo-replication risk.",
        ],
    }

    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 72)
    print("PHASE 1 INTERRUPTION AUDIT COMPLETE")
    print(f"Read:  {RESULTS_PATH}")
    print(f"Wrote: {OUT_PATH}")
    print("=" * 72)
    for user in USERS:
        print(
            f"{user:<14} significant_tables={significant_counts[user]} "
            f"weak_effect_tables={weak_effect_counts[user]} "
            f"jsd_mean_r={out['cross_table_jsd_bundled'][user]['mean_r']:+.4f} "
            f"jsd_p={out['cross_table_jsd_bundled'][user]['p_approx']:.4f}"
        )


if __name__ == "__main__":
    run_audit()

