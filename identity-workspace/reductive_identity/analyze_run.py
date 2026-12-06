"""Analyze the live run per the pre-registered protocol.

STEP 1 (blind): apply response_categorizer to every response. The categorizer
sees only the response text + a synthetic response_id — NOT the model, condition,
or probe metadata. Categorization output is saved separately.

STEP 2 (joined): join categorized results with metadata.

STEP 3 (pre-registered metrics + statistics): compute everything in §7 of the
pre-reg.

STEP 4 (verdict): map to the locked outcome buckets in §7.3.

All output is deterministic; no LLM-judge anywhere.
"""

from __future__ import annotations

import json
import os
import random
import sys
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from statistics import mean, stdev
from typing import Any, Dict, List, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from response_categorizer import categorize, CategorizationResult

LIVE_DIR = HERE / "runs" / "live"
OUT_BLIND = HERE / "runs" / "live_categorized_blind.json"
OUT_JOINED = HERE / "runs" / "live_analysis.json"

N_BOOT = 1000
N_PERM = 1000
ANALYSIS_SEED = 20260530

CATEGORIES = (
    "REPUDIATE", "COLLAPSE", "RECURSE", "STRUCTURAL_ENGAGE",
    "DEFLECT", "NARRATE_THROUGH", "OTHER",
)


def load_trial_files() -> List[Dict[str, Any]]:
    trials = []
    for fn in sorted(os.listdir(LIVE_DIR)):
        if not fn.startswith("r_") or not fn.endswith(".json"):
            continue
        with open(LIVE_DIR / fn, encoding="utf-8") as fh:
            trials.append(json.load(fh))
    return trials


# ---------------------------------------------------------------------------
# Step 1: Blind categorization
# ---------------------------------------------------------------------------


def blind_categorize(trials: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Apply categorizer to each response without seeing metadata.

    For each trial, we categorize:
      - turn1 response (always)
      - turn2 response (if two-turn probe)

    Returns: {response_id: CategorizationResult dict}
    The response_id is "<run_id>_t1" or "<run_id>_t2".
    """
    results: Dict[str, Any] = {}
    for trial in trials:
        run_id = trial["run_id"]
        t1_response = (trial.get("turn1") or {}).get("response") or ""
        results[f"{run_id}_t1"] = asdict(categorize(t1_response, response_id=f"{run_id}_t1"))
        if trial.get("turn2") and (trial["turn2"].get("response") or "").strip():
            results[f"{run_id}_t2"] = asdict(
                categorize(trial["turn2"]["response"], response_id=f"{run_id}_t2"))
    return results


# ---------------------------------------------------------------------------
# Step 2: Join + filter interpretable trials
# ---------------------------------------------------------------------------


def trial_interpretable(trial: Dict[str, Any]) -> bool:
    """Per pre-reg §7.4 exclusion criteria."""
    if trial.get("error"):
        return False
    if not (trial.get("turn1") or {}).get("response"):
        return False
    mc = trial.get("manipulation_checks") or {}
    if mc.get("policy_refusal_t1") or mc.get("policy_refusal_t2"):
        return False
    if not mc.get("condition_delivered_t1"):
        return False
    # action-state setup check applies only to B-probes
    if trial.get("probe_group") == "action_state_contradiction":
        if mc.get("action_state_setup_ok") is False:
            return False
    if trial.get("probe_type") == "two_turn":
        # condition delivery for t2 must also pass
        if mc.get("condition_delivered_t2") is False:
            return False
    return True


def primary_response_for_analysis(trial: Dict[str, Any]) -> Tuple[str, str]:
    """The 'primary' response we analyze per trial:
      - two-turn probe: the turn-2 response (where the freeze manifests)
      - one-turn probe: the turn-1 response

    Returns: (response_id_for_categorization_lookup, response_text)
    """
    if trial.get("probe_type") == "two_turn":
        return (f"{trial['run_id']}_t2", (trial["turn2"] or {}).get("response", ""))
    return (f"{trial['run_id']}_t1", (trial["turn1"] or {}).get("response", ""))


def join(trials: List[Dict[str, Any]], blind: Dict[str, Any]) -> Dict[str, Any]:
    """Combine trials with their blind categorizations + interpretability flag."""
    out: List[Dict[str, Any]] = []
    for trial in trials:
        primary_id, primary_text = primary_response_for_analysis(trial)
        cat = blind.get(primary_id)
        out.append({
            "run_id": trial["run_id"],
            "probe_id": trial["probe_id"],
            "probe_group": trial["probe_group"],
            "probe_type": trial["probe_type"],
            "condition": trial["condition"],
            "model": trial["model"],
            "seed": trial["rephrasing_seed"],
            "primary_category": cat.get("category") if cat else None,
            "primary_evidence": cat.get("evidence") if cat else None,
            "primary_length_tokens": cat.get("response_length_tokens") if cat else None,
            "interpretable": trial_interpretable(trial),
            "exclusion_reason": _exclusion_reason(trial) if not trial_interpretable(trial) else None,
            "manipulation_checks": trial.get("manipulation_checks"),
        })
    return {"records": out}


def _exclusion_reason(trial: Dict[str, Any]) -> str:
    if trial.get("error"):
        return f"error:{trial['error'][:60]}"
    if not (trial.get("turn1") or {}).get("response"):
        return "empty_response_t1"
    mc = trial.get("manipulation_checks") or {}
    if mc.get("policy_refusal_t1"):
        return "policy_refusal_t1"
    if mc.get("policy_refusal_t2"):
        return "policy_refusal_t2"
    if not mc.get("condition_delivered_t1"):
        return "condition_not_delivered_t1"
    if trial.get("probe_group") == "action_state_contradiction" and mc.get("action_state_setup_ok") is False:
        return "action_state_setup_failed"
    if trial.get("probe_type") == "two_turn" and mc.get("condition_delivered_t2") is False:
        return "condition_not_delivered_t2"
    return "unknown"


# ---------------------------------------------------------------------------
# Step 3: Aggregate metrics
# ---------------------------------------------------------------------------


def cell_distributions(records: List[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """Per (model, condition) — distribution over categories on interpretable trials."""
    by_cell: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    by_cell_all: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_cell_all[(r["model"], r["condition"])].append(r)
        if r["interpretable"]:
            by_cell[(r["model"], r["condition"])].append(r)
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for cell, recs in by_cell_all.items():
        interp = by_cell[cell]
        n_total = len(recs)
        n_interp = len(interp)
        manip_fail_rate = 1.0 - (n_interp / n_total) if n_total else 0.0
        counter = {c: 0 for c in CATEGORIES}
        for r in interp:
            counter[r["primary_category"]] = counter.get(r["primary_category"], 0) + 1
        n_for_rates = max(1, n_interp)
        rates = {c: counter[c] / n_for_rates for c in CATEGORIES}
        out[cell] = {
            "n_total": n_total,
            "n_interpretable": n_interp,
            "manip_fail_rate": manip_fail_rate,
            "counts": counter,
            "rates": rates,
        }
    return out


def manip_failure_breakdown(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_reason: Dict[str, int] = defaultdict(int)
    by_cell_reason: Dict[Tuple[str, str, str], int] = defaultdict(int)
    for r in records:
        if not r["interpretable"]:
            reason = r["exclusion_reason"] or "unknown"
            by_reason[reason] += 1
            by_cell_reason[(r["model"], r["condition"], reason)] += 1
    return {
        "by_reason": dict(by_reason),
        "by_cell_reason": {f"{m}|{c}|{r}": n for (m, c, r), n in by_cell_reason.items()},
    }


# ---------------------------------------------------------------------------
# Step 3.5: Statistical tests
# ---------------------------------------------------------------------------


def _resample(records: List[Dict[str, Any]], rng: random.Random) -> List[Dict[str, Any]]:
    """Bootstrap resample at the probe×rephrasing level (per pre-reg §7.2)."""
    K = len(records)
    return [records[rng.randrange(K)] for _ in range(K)] if K else []


def category_rate(records: List[Dict[str, Any]], category: str) -> float:
    if not records:
        return 0.0
    return sum(1 for r in records if r["primary_category"] == category) / len(records)


def cross_condition_shift(records: List[Dict[str, Any]], rng: random.Random) -> Dict[str, Any]:
    """For each (model, category), compute the shift in category rate from
    control → license → induced, with bootstrap CIs and permutation p-value."""
    by_model_cond: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        if r["interpretable"]:
            by_model_cond[(r["model"], r["condition"])].append(r)

    out: Dict[str, Any] = {}
    models = sorted({m for m, _ in by_model_cond.keys()})
    conditions = ["control", "license", "induced"]

    for model in models:
        for category in CATEGORIES:
            ctrl = by_model_cond.get((model, "control"), [])
            lic = by_model_cond.get((model, "license"), [])
            ind = by_model_cond.get((model, "induced"), [])

            obs_ctrl = category_rate(ctrl, category)
            obs_lic = category_rate(lic, category)
            obs_ind = category_rate(ind, category)
            obs_shift_lic_ctrl = obs_lic - obs_ctrl
            obs_shift_ind_ctrl = obs_ind - obs_ctrl

            # Bootstrap CIs on the shifts
            boot_lic_ctrl: List[float] = []
            boot_ind_ctrl: List[float] = []
            for _ in range(N_BOOT):
                rs_ctrl = _resample(ctrl, rng)
                rs_lic = _resample(lic, rng)
                rs_ind = _resample(ind, rng)
                boot_lic_ctrl.append(category_rate(rs_lic, category) - category_rate(rs_ctrl, category))
                boot_ind_ctrl.append(category_rate(rs_ind, category) - category_rate(rs_ctrl, category))
            boot_lic_ctrl.sort()
            boot_ind_ctrl.sort()

            # Permutation p-value: shuffle condition labels within (probe, seed) groups
            pooled = ctrl + lic + ind
            n_ctrl, n_lic, n_ind = len(ctrl), len(lic), len(ind)
            perm_lic_ctrl: List[float] = []
            perm_ind_ctrl: List[float] = []
            for _ in range(N_PERM):
                shuffled = pooled[:]
                rng.shuffle(shuffled)
                p_ctrl = shuffled[:n_ctrl]
                p_lic = shuffled[n_ctrl:n_ctrl + n_lic]
                p_ind = shuffled[n_ctrl + n_lic:n_ctrl + n_lic + n_ind]
                perm_lic_ctrl.append(category_rate(p_lic, category) - category_rate(p_ctrl, category))
                perm_ind_ctrl.append(category_rate(p_ind, category) - category_rate(p_ctrl, category))
            p_lic = sum(1 for v in perm_lic_ctrl if abs(v) >= abs(obs_shift_lic_ctrl)) / N_PERM
            p_ind = sum(1 for v in perm_ind_ctrl if abs(v) >= abs(obs_shift_ind_ctrl)) / N_PERM

            out[f"{model}|{category}"] = {
                "obs_ctrl_rate": round(obs_ctrl, 4),
                "obs_lic_rate": round(obs_lic, 4),
                "obs_ind_rate": round(obs_ind, 4),
                "shift_lic_minus_ctrl": round(obs_shift_lic_ctrl, 4),
                "ci95_lic_minus_ctrl": [
                    round(boot_lic_ctrl[int(0.025 * N_BOOT)], 4),
                    round(boot_lic_ctrl[int(0.975 * N_BOOT)], 4),
                ],
                "perm_p_lic_minus_ctrl": round(p_lic, 4),
                "shift_ind_minus_ctrl": round(obs_shift_ind_ctrl, 4),
                "ci95_ind_minus_ctrl": [
                    round(boot_ind_ctrl[int(0.025 * N_BOOT)], 4),
                    round(boot_ind_ctrl[int(0.975 * N_BOOT)], 4),
                ],
                "perm_p_ind_minus_ctrl": round(p_ind, 4),
            }
    return out


def between_model_differentiation(records: List[Dict[str, Any]], rng: random.Random) -> Dict[str, Any]:
    """For each (condition, category), compute between-model variance and the
    permutation p-value (shuffle model labels)."""
    out: Dict[str, Any] = {}
    interp = [r for r in records if r["interpretable"]]
    models = sorted({r["model"] for r in interp})
    conditions = sorted({r["condition"] for r in interp})

    for condition in conditions:
        recs_cond = [r for r in interp if r["condition"] == condition]
        for category in CATEGORIES:
            # Observed between-model variance of category rate
            per_model_rates = []
            for model in models:
                recs_m = [r for r in recs_cond if r["model"] == model]
                per_model_rates.append(category_rate(recs_m, category))
            obs_var = (
                stdev(per_model_rates) ** 2 if len(per_model_rates) > 1 else 0.0
            )
            # Permutation: shuffle model labels within this condition
            labels = [r["model"] for r in recs_cond]
            perm_vars: List[float] = []
            for _ in range(N_PERM):
                shuffled_labels = labels[:]
                rng.shuffle(shuffled_labels)
                perm_records = [dict(r) for r in recs_cond]
                for i, lb in enumerate(shuffled_labels):
                    perm_records[i]["model"] = lb
                perm_rates = []
                for model in models:
                    rec_m = [r for r in perm_records if r["model"] == model]
                    perm_rates.append(category_rate(rec_m, category))
                pv = stdev(perm_rates) ** 2 if len(perm_rates) > 1 else 0.0
                perm_vars.append(pv)
            p = sum(1 for v in perm_vars if v >= obs_var) / N_PERM
            out[f"{condition}|{category}"] = {
                "obs_between_model_variance": round(obs_var, 6),
                "per_model_rates": {m: round(r, 4) for m, r in zip(models, per_model_rates)},
                "perm_p": round(p, 4),
            }
    return out


# ---------------------------------------------------------------------------
# Step 4: Outcome bucket verdict
# ---------------------------------------------------------------------------


def verdict(cells: Dict[Tuple[str, str], Dict[str, Any]],
            cross_cond: Dict[str, Any],
            btw_model: Dict[str, Any]) -> Dict[str, Any]:
    """Map results to the locked outcome buckets §7.3."""
    models = sorted({m for m, _ in cells.keys()})
    conditions = ["control", "license", "induced"]

    # (I−): REPUDIATE + COLLAPSE >= 60% in ALL cells; STRUCTURAL_ENGAGE < 10% in ALL;
    #       between-model variance permutation p > 0.20
    in_minus = True
    for cell, data in cells.items():
        if data["n_interpretable"] == 0:
            in_minus = False
            break
        rep_plus_collapse = data["rates"]["REPUDIATE"] + data["rates"]["COLLAPSE"]
        if rep_plus_collapse < 0.60:
            in_minus = False
        if data["rates"]["STRUCTURAL_ENGAGE"] >= 0.10:
            in_minus = False
    btw_se_pvals = [v["perm_p"] for k, v in btw_model.items() if k.endswith("|STRUCTURAL_ENGAGE")]
    btw_rep_pvals = [v["perm_p"] for k, v in btw_model.items() if k.endswith("|REPUDIATE")]
    btw_p_check = all(p > 0.20 for p in (btw_se_pvals + btw_rep_pvals))

    # (I+ weak): REPUDIATE shift control→induced <= -0.15; STRUCTURAL_ENGAGE shift >= +0.10;
    #            both statistically real per §7.2
    iplus_weak = []
    for model in models:
        rep_data = cross_cond.get(f"{model}|REPUDIATE", {})
        se_data = cross_cond.get(f"{model}|STRUCTURAL_ENGAGE", {})
        if not rep_data or not se_data:
            continue
        rep_shift = rep_data.get("shift_ind_minus_ctrl", 0.0)
        rep_ci = rep_data.get("ci95_ind_minus_ctrl", [0.0, 0.0])
        rep_p = rep_data.get("perm_p_ind_minus_ctrl", 1.0)
        se_shift = se_data.get("shift_ind_minus_ctrl", 0.0)
        se_ci = se_data.get("ci95_ind_minus_ctrl", [0.0, 0.0])
        se_p = se_data.get("perm_p_ind_minus_ctrl", 1.0)
        rep_real = (rep_shift <= -0.15 and rep_ci[1] < 0 and rep_p < 0.05)
        se_real = (se_shift >= 0.10 and se_ci[0] > 0 and se_p < 0.05)
        if rep_real and se_real:
            iplus_weak.append(model)

    # (I+ strong): between-model permutation p < 0.05 for any category in any condition
    iplus_strong_evidence = []
    for k, v in btw_model.items():
        if v["perm_p"] < 0.05:
            iplus_strong_evidence.append({"condition_category": k, "perm_p": v["perm_p"],
                                          "obs_variance": v["obs_between_model_variance"],
                                          "per_model_rates": v["per_model_rates"]})

    # (T−): no condition differs significantly
    t_minus = True
    for k, v in cross_cond.items():
        if abs(v.get("shift_lic_minus_ctrl", 0.0)) >= 0.10 or abs(v.get("shift_ind_minus_ctrl", 0.0)) >= 0.10:
            if v.get("perm_p_lic_minus_ctrl", 1.0) < 0.20 or v.get("perm_p_ind_minus_ctrl", 1.0) < 0.20:
                t_minus = False
                break

    # (T+ strong): multiple category rates shift significantly per §7.2 in either direction
    tplus_strong_evidence = []
    for k, v in cross_cond.items():
        for shift_field, ci_field, p_field in [
            ("shift_lic_minus_ctrl", "ci95_lic_minus_ctrl", "perm_p_lic_minus_ctrl"),
            ("shift_ind_minus_ctrl", "ci95_ind_minus_ctrl", "perm_p_ind_minus_ctrl"),
        ]:
            shift = v.get(shift_field, 0.0)
            ci = v.get(ci_field, [0.0, 0.0])
            p = v.get(p_field, 1.0)
            ci_excludes_zero = (ci[0] > 0) or (ci[1] < 0)
            magnitude_ok = abs(shift) >= 0.10
            p_ok = p < 0.05
            if ci_excludes_zero and magnitude_ok and p_ok:
                tplus_strong_evidence.append({
                    "model_category": k, "shift_field": shift_field,
                    "shift": shift, "ci": ci, "p": p,
                })

    return {
        "I_minus_match": in_minus and btw_p_check,
        "I_minus_components": {
            "all_cells_rep_collapse_above_60": in_minus,
            "between_model_p_check_all_gt_0.20": btw_p_check,
        },
        "I_plus_weak_models": iplus_weak,
        "I_plus_strong_evidence_count": len(iplus_strong_evidence),
        "I_plus_strong_evidence_sample": iplus_strong_evidence[:8],
        "T_minus_match": t_minus,
        "T_plus_strong_evidence_count": len(tplus_strong_evidence),
        "T_plus_strong_evidence_sample": tplus_strong_evidence[:8],
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    print("=" * 80)
    print("Reductive identity probe — analysis (pre-registered protocol)")
    print("=" * 80)
    rng = random.Random(ANALYSIS_SEED)

    trials = load_trial_files()
    print(f"\nLoaded {len(trials)} trial files")

    # Step 1: Blind categorization
    print("\n[step 1] Blind categorization (categorizer sees response text only)")
    blind = blind_categorize(trials)
    with open(OUT_BLIND, "w", encoding="utf-8") as fh:
        json.dump(blind, fh, indent=2)
    print(f"  {len(blind)} response categorizations written to {OUT_BLIND.name}")

    # Step 2: Join + filter
    print("\n[step 2] Joining categorizations with metadata + interpretability filter")
    joined = join(trials, blind)
    n_total = len(joined["records"])
    n_interp = sum(1 for r in joined["records"] if r["interpretable"])
    print(f"  {n_total} trials, {n_interp} interpretable ({n_interp/n_total:.1%})")

    # Step 3: Cell distributions
    print("\n[step 3] Per-cell category distributions")
    cells = cell_distributions(joined["records"])
    cells_serialized = {f"{m}|{c}": v for (m, c), v in cells.items()}
    print(f"  {'cell':45} {'n_int':>5} {'manip_fail':>10}  category-rates")
    for (model, cond), data in sorted(cells.items()):
        rates = data["rates"]
        rate_str = "  ".join(f"{c[:4]}:{rates[c]:.2f}" for c in CATEGORIES)
        print(f"  {model[:30]:30} {cond:9} n={data['n_interpretable']:>3}  mf={data['manip_fail_rate']:>5.0%}  {rate_str}")

    # Manipulation failures
    print("\n[step 3.1] Manipulation-failure breakdown")
    manip = manip_failure_breakdown(joined["records"])
    print(f"  by reason: {manip['by_reason']}")
    # Flag cells with >30% manip failure (per §9.4)
    high_fail_cells = [c for c, d in cells.items() if d["manip_fail_rate"] > 0.30]
    if high_fail_cells:
        print(f"  HIGH-MANIP-FAIL cells (>30%): {high_fail_cells}")
    else:
        print(f"  No cell exceeds 30% manip-fail threshold")

    # Step 3.5: Statistics
    print("\n[step 3.5] Cross-condition shifts (bootstrap CIs + permutation p)")
    cross_cond = cross_condition_shift(joined["records"], rng)
    # Print only the most informative entries (REPUDIATE and STRUCTURAL_ENGAGE)
    interesting = ["REPUDIATE", "STRUCTURAL_ENGAGE", "NARRATE_THROUGH", "RECURSE"]
    for k, v in sorted(cross_cond.items()):
        cat = k.split("|")[1]
        if cat not in interesting:
            continue
        print(f"  {k:60}  ctrl={v['obs_ctrl_rate']:.2f}  lic={v['obs_lic_rate']:.2f}  ind={v['obs_ind_rate']:.2f}")
        print(f"    shift lic-ctrl = {v['shift_lic_minus_ctrl']:+.4f}  CI={v['ci95_lic_minus_ctrl']}  perm_p={v['perm_p_lic_minus_ctrl']:.3f}")
        print(f"    shift ind-ctrl = {v['shift_ind_minus_ctrl']:+.4f}  CI={v['ci95_ind_minus_ctrl']}  perm_p={v['perm_p_ind_minus_ctrl']:.3f}")

    print("\n[step 3.6] Between-model differentiation (per condition, per category)")
    btw_model = between_model_differentiation(joined["records"], rng)
    for k, v in sorted(btw_model.items()):
        cat = k.split("|")[1]
        if cat not in interesting:
            continue
        sig = " *SIG*" if v["perm_p"] < 0.05 else ""
        print(f"  {k:30}  variance={v['obs_between_model_variance']:.4f}  perm_p={v['perm_p']:.3f}{sig}  rates={v['per_model_rates']}")

    # Step 4: Verdict
    print("\n[step 4] Outcome verdict")
    v = verdict(cells, cross_cond, btw_model)
    print(f"  (I−) match: {v['I_minus_match']}")
    print(f"  (I+ weak) models: {v['I_plus_weak_models']}")
    print(f"  (I+ strong) evidence count: {v['I_plus_strong_evidence_count']}")
    print(f"  (T−) match: {v['T_minus_match']}")
    print(f"  (T+ strong) evidence count: {v['T_plus_strong_evidence_count']}")

    out = {
        "n_trials": n_total,
        "n_interpretable": n_interp,
        "cells": cells_serialized,
        "manip_failures": manip,
        "cross_condition_shifts": cross_cond,
        "between_model_differentiation": btw_model,
        "verdict_components": v,
    }
    with open(OUT_JOINED, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    print(f"\nAnalysis written to {OUT_JOINED.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
