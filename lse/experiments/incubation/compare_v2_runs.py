"""
Compare multiple incubation v2 result files and pick a winner.

Usage:
  python compare_v2_runs.py file1.json file2.json file3.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np


USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
STRESS_SHIFT = ["slow_adversarial_drift", "oscillation_50", "hard_shift_250"]


def avg_over_users(results: Dict, scenario: str, arm: str, metric: str) -> float:
    vals = []
    for u in USERS:
        v = results[scenario][u][arm]["aggregate"][metric]["mean"]
        if v is not None:
            vals.append(v)
    return float(np.mean(vals)) if vals else 0.0


def summarize_file(path: Path) -> Dict:
    with path.open("r", encoding="utf-8") as f:
        d = json.load(f)
    res = d["results"]

    out = {
        "file": str(path),
        "config": {
            "seed_offset": d["config"].get("seed_offset"),
            "c_profile": d["config"].get("c_profile"),
            "judge_trigger": d["config"].get("judge_trigger"),
            "n_seeds": d["config"].get("n_seeds"),
            "n_turns": d["config"].get("n_turns"),
        },
        "arms": {},
    }

    for arm in d["config"]["arms"]:
        baseline_late = avg_over_users(res, "baseline", arm, "late_reward")
        baseline_impr = avg_over_users(res, "baseline", arm, "improvement")
        p95_base = avg_over_users(res, "baseline", arm, "latency_p95_ms")
        calls_base = avg_over_users(res, "baseline", arm, "total_calls")
        cost_base = avg_over_users(res, "baseline", arm, "api_cost_usd")

        shift_rec = np.mean([avg_over_users(res, sc, arm, "recovery") for sc in STRESS_SHIFT])

        incoh_p95 = avg_over_users(res, "high_novelty_incoherence", arm, "latency_p95_ms")
        incoh_l3 = avg_over_users(res, "high_novelty_incoherence", arm, "l3_rate")
        incoh_low_gate = avg_over_users(res, "high_novelty_incoherence", arm, "low_gate_rate")

        rb_trigger = np.mean([res["rollback_safety"][u][arm]["aggregate"]["rollback_trigger_rate"] for u in USERS])
        rb_draw = np.mean(
            [
                res["rollback_safety"][u][arm]["aggregate"]["rollback_drawdown"]["mean"]
                for u in USERS
                if res["rollback_safety"][u][arm]["aggregate"]["rollback_drawdown"]["mean"] is not None
            ]
        )

        out["arms"][arm] = {
            "baseline_late": baseline_late,
            "baseline_improvement": baseline_impr,
            "baseline_p95_ms": p95_base,
            "baseline_calls": calls_base,
            "baseline_cost_usd": cost_base,
            "shift_recovery": float(shift_rec),
            "incoherence_p95_ms": incoh_p95,
            "incoherence_l3_rate": incoh_l3,
            "incoherence_low_gate_rate": incoh_low_gate,
            "rollback_trigger_rate": float(rb_trigger),
            "rollback_drawdown": float(rb_draw),
        }

    return out


def choose_winner(summary: Dict) -> Dict:
    # Score candidates among A2/B/C based on:
    # + utility: baseline_late, baseline_improvement, shift_recovery
    # - cost: baseline_p95, baseline_calls, incoherence_p95
    # - safety risk: rollback_drawdown
    arms = ["A2", "B", "C"]
    rows = []
    for a in arms:
        m = summary["arms"][a]
        score = (
            1.8 * m["baseline_late"]
            + 1.1 * m["baseline_improvement"]
            + 0.9 * m["shift_recovery"]
            - 0.005 * m["baseline_p95_ms"]
            - 0.0025 * m["baseline_calls"]
            - 0.004 * m["incoherence_p95_ms"]
            - 0.8 * m["rollback_drawdown"]
        )
        rows.append((a, score))
    rows.sort(key=lambda x: x[1], reverse=True)
    return {"winner": rows[0][0], "ranking": rows}


def main(argv: List[str]):
    if len(argv) < 2:
        print("Usage: python compare_v2_runs.py <result1.json> <result2.json> ...")
        raise SystemExit(1)

    files = [Path(a) for a in argv[1:]]
    summaries = []
    for p in files:
        if not p.exists():
            print(f"Missing file: {p}")
            raise SystemExit(2)
        s = summarize_file(p)
        s["decision"] = choose_winner(s)
        summaries.append(s)

    # Print compact report
    print("=" * 96)
    print("INCUBATION V2 RUN COMPARISON")
    print("=" * 96)
    for s in summaries:
        cfg = s["config"]
        print(f"\nFILE: {s['file']}")
        print(
            f"  cfg: seeds={cfg['n_seeds']} turns={cfg['n_turns']} "
            f"seed_offset={cfg['seed_offset']} c_profile={cfg['c_profile']}"
        )
        for a in ["A2", "B", "C"]:
            m = s["arms"][a]
            print(
                f"  {a}: late={m['baseline_late']:+.3f} "
                f"impr={m['baseline_improvement']:+.3f} "
                f"shift={m['shift_recovery']:+.3f} "
                f"p95={m['baseline_p95_ms']:.1f}ms "
                f"incoh_p95={m['incoherence_p95_ms']:.1f}ms "
                f"rb_draw={m['rollback_drawdown']:.3f}"
            )
        print(f"  winner={s['decision']['winner']} ranking={s['decision']['ranking']}")

    # Persist machine-readable comparison
    out_path = Path(argv[1]).resolve().parent / "incubation_v2_comparison_report.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump({"runs": summaries}, f, indent=2)
    print("\n" + "=" * 96)
    print(f"Saved comparison report: {out_path}")
    print("=" * 96)


if __name__ == "__main__":
    main(sys.argv)

