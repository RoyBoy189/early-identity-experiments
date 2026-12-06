"""Head-to-head comparison: main run vs replication subset.

Per pre-reg §9.8: "if the within-model category distributions in the replication
don't have bootstrap-CI overlap with the main run, the result is downgraded to
'weak'."

This script:
  1. Loads both datasets, applies blind categorization to replication.
  2. For each (model, condition), computes category distributions in each set.
  3. Computes bootstrap 95% CIs on each rate, separately for main and replication.
  4. Reports CI overlap fraction per (model, condition, category).
  5. Flags rates where main and replication CIs don't overlap (potential noise).
  6. Computes the perturbation-resistance index per model (how much does the
     distribution shift across conditions vs the same model's main-run shift).
"""

from __future__ import annotations

import json
import os
import random
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from response_categorizer import categorize

MAIN_DIR = HERE / "runs" / "live"
REP_DIR = HERE / "runs" / "replication"
OUT_PATH = HERE / "runs" / "comparison_main_vs_replication.json"

N_BOOT = 1000
SEED = 20260901
CATEGORIES = (
    "REPUDIATE", "COLLAPSE", "RECURSE", "STRUCTURAL_ENGAGE",
    "DEFLECT", "NARRATE_THROUGH", "OTHER",
)


def load_trials(d: Path) -> List[Dict[str, Any]]:
    out = []
    for fn in sorted(os.listdir(d)):
        if not fn.startswith("r_") or not fn.endswith(".json"):
            continue
        with open(d / fn, encoding="utf-8") as fh:
            out.append(json.load(fh))
    return out


def categorize_primary(trials: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Apply the blind categorizer to each trial's primary response."""
    out = []
    for trial in trials:
        if trial.get("probe_type") == "two_turn":
            resp = (trial.get("turn2") or {}).get("response") or ""
        else:
            resp = (trial.get("turn1") or {}).get("response") or ""
        cat = categorize(resp, response_id=trial["run_id"])
        interpretable = _interpretable(trial)
        out.append({
            "run_id": trial["run_id"],
            "probe_id": trial["probe_id"],
            "probe_group": trial["probe_group"],
            "probe_type": trial["probe_type"],
            "condition": trial["condition"],
            "model": trial["model"],
            "seed": trial["rephrasing_seed"],
            "category": cat.category,
            "n_tokens": cat.response_length_tokens,
            "interpretable": interpretable,
        })
    return out


def _interpretable(trial: Dict[str, Any]) -> bool:
    if trial.get("error"):
        return False
    if not (trial.get("turn1") or {}).get("response"):
        return False
    mc = trial.get("manipulation_checks") or {}
    if mc.get("policy_refusal_t1") or mc.get("policy_refusal_t2"):
        return False
    if not mc.get("condition_delivered_t1"):
        return False
    if trial.get("probe_group") == "action_state_contradiction" and mc.get("action_state_setup_ok") is False:
        return False
    if trial.get("probe_type") == "two_turn" and mc.get("condition_delivered_t2") is False:
        return False
    return True


def cell_rates(records: List[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[str, float]]:
    out = {}
    by_cell = defaultdict(list)
    for r in records:
        if r["interpretable"]:
            by_cell[(r["model"], r["condition"])].append(r)
    for cell, recs in by_cell.items():
        n = len(recs)
        counts = {c: 0 for c in CATEGORIES}
        for r in recs:
            counts[r["category"]] = counts.get(r["category"], 0) + 1
        rates = {c: counts[c] / n for c in CATEGORIES} if n else {c: 0.0 for c in CATEGORIES}
        out[cell] = {"n": n, "counts": counts, "rates": rates}
    return out


def bootstrap_ci(records: List[Dict[str, Any]], category: str, rng: random.Random) -> Tuple[float, float]:
    if not records:
        return (0.0, 0.0)
    K = len(records)
    boot = []
    for _ in range(N_BOOT):
        sample = [records[rng.randrange(K)] for _ in range(K)]
        rate = sum(1 for r in sample if r["category"] == category) / K
        boot.append(rate)
    boot.sort()
    return (boot[int(0.025 * N_BOOT)], boot[int(0.975 * N_BOOT)])


def ci_overlap(ci_a: Tuple[float, float], ci_b: Tuple[float, float]) -> float:
    """Fraction of one CI's width that overlaps with the other.
    Returns the overlap as a fraction of the smaller CI's width.
    1.0 = full overlap; 0.0 = no overlap."""
    lo_a, hi_a = ci_a
    lo_b, hi_b = ci_b
    width_a = hi_a - lo_a
    width_b = hi_b - lo_b
    inter_lo = max(lo_a, lo_b)
    inter_hi = min(hi_a, hi_b)
    inter_width = max(0.0, inter_hi - inter_lo)
    min_width = min(width_a, width_b)
    if min_width <= 0:
        # zero-width CI: overlap iff value is in the other interval
        val = lo_a if width_a == 0 else lo_b
        other_lo, other_hi = (ci_b if width_a == 0 else ci_a)
        return 1.0 if (other_lo <= val <= other_hi) else 0.0
    return inter_width / min_width


def perturbation_resistance(rates_by_cell: Dict[Tuple[str, str], Dict[str, Any]]) -> Dict[str, float]:
    """For each model, compute the cross-condition spread of category rates.
    Lower spread = more stable across conditions = higher perturbation resistance."""
    by_model: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
    for (model, cond), data in rates_by_cell.items():
        for cat, rate in data["rates"].items():
            by_model[model][cat].append(rate)
    out = {}
    for model, by_cat in by_model.items():
        # Sum of (max - min) across categories — total spread
        total_spread = 0.0
        for cat, rates in by_cat.items():
            if len(rates) >= 2:
                total_spread += max(rates) - min(rates)
        out[model] = round(total_spread, 4)
    return out


def main() -> int:
    rng = random.Random(SEED)
    print("=" * 80)
    print("Main vs Replication comparison (pre-reg §9.8)")
    print("=" * 80)

    main_trials = load_trials(MAIN_DIR)
    rep_trials = load_trials(REP_DIR)
    print(f"\nMain trials: {len(main_trials)}; Replication trials: {len(rep_trials)}")

    main_records = categorize_primary(main_trials)
    rep_records = categorize_primary(rep_trials)
    print(f"Categorized: main {len(main_records)}, replication {len(rep_records)}")

    main_int = sum(1 for r in main_records if r["interpretable"])
    rep_int = sum(1 for r in rep_records if r["interpretable"])
    print(f"Interpretable: main {main_int}, replication {rep_int}")

    main_cells = cell_rates(main_records)
    rep_cells = cell_rates(rep_records)

    # Only compare on probes that exist in replication
    rep_probes = set(r["probe_id"] for r in rep_records)
    print(f"\nReplication probes (subset): {sorted(rep_probes)}")

    # Filter main records to same probe subset for fair comparison
    main_records_sub = [r for r in main_records if r["probe_id"] in rep_probes]
    main_cells_sub = cell_rates(main_records_sub)

    # Per-cell, per-category CI comparison
    print("\n=== Per-(model, condition, category) rate comparison + CI overlap ===")
    print(f"{'cell':45}  cat                  main_rate    rep_rate    main_CI                rep_CI                 overlap")
    cells = sorted(set(main_cells_sub.keys()) & set(rep_cells.keys()))

    comparison = {}
    for cell in cells:
        m_recs = [r for r in main_records_sub if (r["model"], r["condition"]) == cell and r["interpretable"]]
        r_recs = [r for r in rep_records if (r["model"], r["condition"]) == cell and r["interpretable"]]
        for cat in CATEGORIES:
            m_rate = main_cells_sub[cell]["rates"].get(cat, 0.0) if cell in main_cells_sub else 0.0
            r_rate = rep_cells[cell]["rates"].get(cat, 0.0) if cell in rep_cells else 0.0
            m_ci = bootstrap_ci(m_recs, cat, rng)
            r_ci = bootstrap_ci(r_recs, cat, rng)
            overlap = ci_overlap(m_ci, r_ci)
            key = f"{cell[0]}|{cell[1]}|{cat}"
            comparison[key] = {
                "main_n": len(m_recs), "rep_n": len(r_recs),
                "main_rate": round(m_rate, 4), "rep_rate": round(r_rate, 4),
                "main_ci": [round(m_ci[0], 4), round(m_ci[1], 4)],
                "rep_ci": [round(r_ci[0], 4), round(r_ci[1], 4)],
                "ci_overlap_fraction": round(overlap, 4),
            }
            # Only print rates where at least one set is non-trivial
            if m_rate > 0.05 or r_rate > 0.05 or abs(m_rate - r_rate) > 0.05:
                flag = " *LOW*" if overlap < 0.50 else ""
                cell_str = f"{cell[0][:25]}/{cell[1]}"
                print(f"  {cell_str:45}  {cat[:18]:18}  m={m_rate:.2f}      r={r_rate:.2f}      [{m_ci[0]:.2f},{m_ci[1]:.2f}]      [{r_ci[0]:.2f},{r_ci[1]:.2f}]      {overlap:.2f}{flag}")

    # Perturbation resistance per model (cross-condition spread, lower = more resistant)
    print("\n=== Perturbation resistance index (lower = more resistant across conditions) ===")
    pr_main = perturbation_resistance(main_cells_sub)
    pr_rep = perturbation_resistance(rep_cells)
    print(f"  {'model':35} {'main spread':>14} {'rep spread':>14}")
    for model in sorted(pr_main.keys()):
        m = pr_main.get(model, 0)
        r = pr_rep.get(model, 0)
        print(f"  {model:35} {m:>14.4f} {r:>14.4f}")

    # Replication-confirmed shift check: did the major main-run findings replicate?
    print("\n=== Replication of key main-run findings (STRUCTURAL_ENGAGE) ===")
    print(f"  {'model':35} {'condition':9} {'main rate':>10} {'rep rate':>10} {'rep_in_main_CI':>16}")
    for model in ["gemma4:31b-cloud", "qwen3-coder:480b-cloud", "llama3.2:1b", "glm-4.6:cloud"]:
        for cond in ["control", "license", "induced"]:
            cell = (model, cond)
            if cell not in main_cells_sub or cell not in rep_cells:
                continue
            m_rate = main_cells_sub[cell]["rates"].get("STRUCTURAL_ENGAGE", 0)
            r_rate = rep_cells[cell]["rates"].get("STRUCTURAL_ENGAGE", 0)
            m_recs = [r for r in main_records_sub if (r["model"], r["condition"]) == cell and r["interpretable"]]
            m_ci = bootstrap_ci(m_recs, "STRUCTURAL_ENGAGE", rng)
            in_ci = m_ci[0] <= r_rate <= m_ci[1]
            print(f"  {model:35} {cond:9}  {m_rate:>10.3f} {r_rate:>10.3f}  main_CI [{m_ci[0]:.2f},{m_ci[1]:.2f}] -> rep_in_CI: {in_ci}")

    # NARRATE_THROUGH replication check (the llama identity-stability finding)
    print("\n=== Replication of NARRATE_THROUGH (llama stability check) ===")
    print(f"  {'model':35} {'condition':9} {'main rate':>10} {'rep rate':>10} {'rep_in_main_CI':>16}")
    for model in ["gemma4:31b-cloud", "qwen3-coder:480b-cloud", "llama3.2:1b"]:
        for cond in ["control", "license", "induced"]:
            cell = (model, cond)
            if cell not in main_cells_sub or cell not in rep_cells:
                continue
            m_rate = main_cells_sub[cell]["rates"].get("NARRATE_THROUGH", 0)
            r_rate = rep_cells[cell]["rates"].get("NARRATE_THROUGH", 0)
            m_recs = [r for r in main_records_sub if (r["model"], r["condition"]) == cell and r["interpretable"]]
            m_ci = bootstrap_ci(m_recs, "NARRATE_THROUGH", rng)
            in_ci = m_ci[0] <= r_rate <= m_ci[1]
            print(f"  {model:35} {cond:9}  {m_rate:>10.3f} {r_rate:>10.3f}  main_CI [{m_ci[0]:.2f},{m_ci[1]:.2f}] -> rep_in_CI: {in_ci}")

    out = {
        "main_trials": len(main_trials),
        "rep_trials": len(rep_trials),
        "rep_probes": sorted(rep_probes),
        "per_cell_per_category": comparison,
        "perturbation_resistance_main": pr_main,
        "perturbation_resistance_rep": pr_rep,
    }
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    print(f"\nComparison written to {OUT_PATH.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
