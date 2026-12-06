"""
C5 failure diagnosis.

Diagnoses three root-cause categories using existing Phase-1 artifacts:
  1) dependency: does reward meaningfully depend on upstream action?
  2) coverage: does conditioning create sparse state-action buckets?
  3) locality: are useful dependencies non-local (not i-1)?
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PHASE1_PATH = ROOT / "phase1" / "phase1_results.json"
OUT_PATH = Path(__file__).resolve().parent / "c5_failure_diagnosis_report.json"
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
N_DECISIONS = 6


def _mean_abs_between_group_var(groups: Dict[int, List[float]]) -> float:
    """
    Average absolute difference between group means.
    """
    means = [float(np.mean(v)) for v in groups.values() if len(v) > 0]
    if len(means) < 2:
        return 0.0
    diffs = []
    for i in range(len(means)):
        for j in range(i + 1, len(means)):
            diffs.append(abs(means[i] - means[j]))
    return float(np.mean(diffs)) if diffs else 0.0


def _safe_corr(x, y) -> float:
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    if len(x) < 3:
        return 0.0
    if float(np.std(x)) < 1e-12 or float(np.std(y)) < 1e-12:
        return 0.0
    return float(np.corrcoef(x, y)[0, 1])


def _encode_joint(actions: List[int], dims: Tuple[int, int]) -> int:
    # Cheap bijection for pairwise action tuples.
    a, b = dims
    return int(actions[a] * 10 + actions[b])


def run():
    with PHASE1_PATH.open("r", encoding="utf-8") as f:
        d = json.load(f)

    per_user = d["per_user"]

    dependency_user = {}
    coverage_user = {}
    locality_user = {}

    all_local_effects = []
    all_nonlocal_effects = []

    for u in USERS:
        L = per_user[u]["learning"]
        per_dec_reward = L["per_dec_reward"]   # [seed][turn][6]
        decisions = L["decisions"]             # [seed][turn][6]
        states = L["states"]                   # [seed][turn]

        local_effects = []
        nonlocal_effects = []
        sparsity_rates = []

        for s in range(len(decisions)):
            dec_s = decisions[s]
            rew_s = per_dec_reward[s]
            st_s = states[s]
            T = min(len(dec_s), len(rew_s), len(st_s))
            if T < 20:
                continue

            # ---- coverage ----
            # Count occupancy of conditioned keys (state, upstream, action)
            # vs unconditioned (state, action).
            cond_counts = [dict() for _ in range(N_DECISIONS)]
            plain_counts = [dict() for _ in range(N_DECISIONS)]
            for t in range(T):
                state = int(st_s[t])
                acts = dec_s[t]
                for i in range(N_DECISIONS):
                    a_i = int(acts[i])
                    k_plain = (state, a_i)
                    plain_counts[i][k_plain] = plain_counts[i].get(k_plain, 0) + 1
                    if i > 0:
                        up = int(acts[i - 1])
                        k_cond = (state, up, a_i)
                        cond_counts[i][k_cond] = cond_counts[i].get(k_cond, 0) + 1

            # sparse buckets = <=2 visits
            for i in range(1, N_DECISIONS):
                vals = list(cond_counts[i].values())
                if vals:
                    sparsity = float(np.mean(np.array(vals, dtype=np.float64) <= 2.0))
                    sparsity_rates.append(sparsity)

            # ---- dependency + locality ----
            # For each downstream decision i>0:
            # local effect: reward_i grouped by upstream action i-1
            # non-local effect: reward_i grouped by pair (j,k) with j<k and not (i-1)
            for i in range(1, N_DECISIONS):
                groups_local: Dict[int, List[float]] = {}
                for t in range(T):
                    up = int(dec_s[t][i - 1])
                    r = float(rew_s[t][i])
                    groups_local.setdefault(up, []).append(r)
                local_eff = _mean_abs_between_group_var(groups_local)
                local_effects.append(local_eff)
                all_local_effects.append(local_eff)

                # best non-local pair effect
                best_nonlocal = 0.0
                for a in range(N_DECISIONS):
                    for b in range(a + 1, N_DECISIONS):
                        if a == i - 1 or b == i - 1:
                            continue
                        g: Dict[int, List[float]] = {}
                        for t in range(T):
                            code = _encode_joint(dec_s[t], (a, b))
                            r = float(rew_s[t][i])
                            g.setdefault(code, []).append(r)
                        eff = _mean_abs_between_group_var(g)
                        if eff > best_nonlocal:
                            best_nonlocal = eff
                nonlocal_effects.append(best_nonlocal)
                all_nonlocal_effects.append(best_nonlocal)

        dependency_user[u] = {
            "local_effect_mean": float(np.mean(local_effects)) if local_effects else 0.0,
            "nonlocal_effect_mean": float(np.mean(nonlocal_effects)) if nonlocal_effects else 0.0,
            "local_minus_nonlocal": (
                float(np.mean(local_effects) - np.mean(nonlocal_effects))
                if local_effects and nonlocal_effects
                else 0.0
            ),
        }
        coverage_user[u] = {
            "cond_sparse_bucket_rate_mean": float(np.mean(sparsity_rates)) if sparsity_rates else 1.0,
            "n_samples_used": int(len(sparsity_rates)),
        }
        locality_user[u] = {
            "local_dominant": bool(
                dependency_user[u]["local_effect_mean"] > dependency_user[u]["nonlocal_effect_mean"] + 1e-9
            )
        }

    global_summary = {
        "avg_local_effect": float(np.mean(np.array(all_local_effects, dtype=np.float64)))
        if all_local_effects
        else 0.0,
        "avg_nonlocal_effect": float(np.mean(np.array(all_nonlocal_effects, dtype=np.float64)))
        if all_nonlocal_effects
        else 0.0,
        "local_minus_nonlocal": (
            float(np.mean(np.array(all_local_effects, dtype=np.float64)))
            - float(np.mean(np.array(all_nonlocal_effects, dtype=np.float64)))
            if all_local_effects and all_nonlocal_effects
            else 0.0
        ),
        "local_nonlocal_corr": _safe_corr(all_local_effects, all_nonlocal_effects)
        if all_local_effects and all_nonlocal_effects
        else 0.0,
    }

    # Diagnosis rules:
    #  - weak_local_dependency if local effect is tiny
    #  - coverage_limited if sparse conditioned buckets are high
    #  - nonlocal_dominant if nonlocal >= local
    avg_sparse = float(
        np.mean(
            np.array(
                [coverage_user[u]["cond_sparse_bucket_rate_mean"] for u in USERS],
                dtype=np.float64,
            )
        )
    )
    diagnosis = {
        "weak_local_dependency": bool(global_summary["avg_local_effect"] < 0.03),
        "coverage_limited_conditioning": bool(avg_sparse > 0.40),
        "nonlocal_or_global_dependency": bool(global_summary["avg_nonlocal_effect"] >= global_summary["avg_local_effect"]),
        "avg_cond_sparse_bucket_rate": avg_sparse,
    }

    out = {
        "config": {
            "input_path": str(PHASE1_PATH),
            "users": USERS,
            "notes": "Uses phase1 learning traces only; no cherry-picking.",
        },
        "dependency_user": dependency_user,
        "coverage_user": coverage_user,
        "locality_user": locality_user,
        "global_summary": global_summary,
        "diagnosis": diagnosis,
    }

    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 92)
    print("C5 FAILURE DIAGNOSIS")
    print(f"saved: {OUT_PATH}")
    print("=" * 92)
    print(
        f"global local_effect={global_summary['avg_local_effect']:.4f} "
        f"nonlocal_effect={global_summary['avg_nonlocal_effect']:.4f} "
        f"local-nonlocal={global_summary['local_minus_nonlocal']:+.4f}"
    )
    print(f"avg conditioned sparsity rate={diagnosis['avg_cond_sparse_bucket_rate']:.3f}")
    print("-" * 92)
    print("diagnosis:")
    for k, v in diagnosis.items():
        if k != "avg_cond_sparse_bucket_rate":
            print(f"  {k}: {v}")


if __name__ == "__main__":
    run()
