"""
Scan candidate cross-table communication signals from Phase-1 logs.

Goal:
- find residue-like signals that reflect inter-table coupling
- evaluate predictive relation with next-turn bundled reward
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
IN_PATH = ROOT / "phase1" / "phase1_results.json"
OUT_PATH = Path(__file__).resolve().parent / "qtable_communication_scan_results.json"
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]


def safe_corr(x, y) -> float:
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    if len(x) < 3:
        return 0.0
    if float(np.std(x)) < 1e-12 or float(np.std(y)) < 1e-12:
        return 0.0
    return float(np.corrcoef(x, y)[0, 1])


def detrended_corr(x, y) -> float:
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    n = len(x)
    if n < 3:
        return 0.0
    t = np.arange(n, dtype=np.float64)
    bx = np.polyfit(t, x, 1)
    by = np.polyfit(t, y, 1)
    xr = x - (bx[0] * t + bx[1])
    yr = y - (by[0] * t + by[1])
    return safe_corr(xr, yr)


def residue_sync(vec: np.ndarray) -> float:
    c = vec - float(np.mean(vec))
    n = float(np.linalg.norm(c))
    if n < 1e-12:
        return 0.0
    m = 0.0
    cnt = 0
    for i in range(len(c)):
        for j in range(i + 1, len(c)):
            m += (c[i] * c[j]) / (n * n)
            cnt += 1
    return float(m / max(cnt, 1))


def run_scan():
    with IN_PATH.open("r", encoding="utf-8") as f:
        d = json.load(f)

    global_x = {
        "mean_residue": [],
        "residue_dispersion": [],
        "residue_tension": [],
        "residue_sync": [],
        "offdiag_flow": [],
    }
    global_y = []

    per_user: Dict[str, Dict[str, List[float]]] = {
        u: {k: [] for k in global_x.keys()} for u in USERS
    }

    for u in USERS:
        arr = d["per_user"][u]["learning"]
        regrets = arr["regrets"]
        deforms = arr["deformations"]
        bundled = arr["bundled"]

        for s in range(len(regrets)):
            R = np.asarray(regrets[s], dtype=np.float64)       # [T,6]
            D = np.asarray(deforms[s], dtype=np.float64)       # [T,6]
            B = np.asarray(bundled[s], dtype=np.float64)       # [T]
            T = min(len(R), len(D), len(B))
            if T < 3:
                continue
            R = R[:T]
            D = D[:T]
            B = B[:T]

            mean_res = np.mean(R[:-1], axis=1)
            disp = np.std(R[:-1], axis=1)
            tension = np.mean(np.abs(R[:-1] - mean_res[:, None]), axis=1)
            sync = np.asarray([residue_sync(v) for v in R[:-1]], dtype=np.float64)

            flow = []
            for t in range(T - 1):
                mat = np.outer(R[t], D[t + 1])
                offdiag = (float(np.sum(mat)) - float(np.trace(mat))) / (6.0 * 5.0)
                flow.append(offdiag)
            flow = np.asarray(flow, dtype=np.float64)

            y = B[1:T]

            series = {
                "mean_residue": mean_res,
                "residue_dispersion": disp,
                "residue_tension": tension,
                "residue_sync": sync,
                "offdiag_flow": flow,
            }
            for name, vals in series.items():
                c = safe_corr(vals, y)
                per_user[u][name].append(c)
                global_x[name].extend(vals.tolist())
            global_y.extend(y.tolist())

    summary = {
        "config": {
            "input_path": str(IN_PATH),
            "users": USERS,
            "source_wrapper": "learning",
            "prediction_target": "next_turn_bundled_reward",
        },
        "global": {},
        "per_user_seed_corr_mean": {},
    }

    for name, vals in global_x.items():
        summary["global"][name] = {
            "corr": safe_corr(vals, global_y),
            "detrended_corr": detrended_corr(vals, global_y),
        }

    for u in USERS:
        summary["per_user_seed_corr_mean"][u] = {}
        for name in global_x.keys():
            v = np.asarray(per_user[u][name], dtype=np.float64)
            summary["per_user_seed_corr_mean"][u][name] = float(np.mean(v)) if len(v) else 0.0

    summary["ranked_global_abs_corr"] = sorted(
        [
            (k, abs(v["corr"]))
            for k, v in summary["global"].items()
        ],
        key=lambda x: x[1],
        reverse=True,
    )

    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("=" * 88)
    print("QTABLE COMMUNICATION SIGNAL SCAN")
    print(f"saved: {OUT_PATH}")
    print("=" * 88)
    for k, v in summary["global"].items():
        print(f"{k:<20} corr={v['corr']:+.4f} detr={v['detrended_corr']:+.4f}")
    print("-" * 88)
    print("ranked by |corr|:")
    for k, s in summary["ranked_global_abs_corr"]:
        print(f"  {k:<20} {s:.4f}")


if __name__ == "__main__":
    run_scan()
