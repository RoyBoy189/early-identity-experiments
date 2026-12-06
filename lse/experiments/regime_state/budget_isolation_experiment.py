"""
Budget-isolation experiment for the silence-state line.

This isolates the NARS-like mechanics from the prior composite controller:
priority, durability, and bounded budget spend.

Arms:
  - baseline_factored
  - c5_local_conditioning
  - residue_only
  - budget_only
  - residue_budget

No cherry-picking:
  - fixed users
  - fixed seeds
  - fixed turns
  - all seed values persisted
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organism_wrapper import OrganismWrapper, make_user_types  # noqa: E402

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from silence_state_experiment import (  # noqa: E402
    N_DECISIONS,
    ResidueOnlyWrapper,
    SignalScaffoldWrapper,
)


OUT_PATH = Path(
    os.getenv(
        "BUDGET_ISOLATION_OUT",
        str(Path(__file__).resolve().parent / "budget_isolation_results.json"),
    )
)
N_SEEDS = int(os.getenv("BUDGET_ISOLATION_SEEDS", "40"))
N_TURNS = int(os.getenv("BUDGET_ISOLATION_TURNS", "500"))
WINDOW = int(os.getenv("BUDGET_ISOLATION_WINDOW", "50"))
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = [
    "baseline_factored",
    "c5_local_conditioning",
    "residue_only",
    "budget_only",
    "residue_budget",
]


class BudgetMechanicMixin:
    """
    NARS-shaped control: priority accumulates durability, durability replenishes
    a bounded budget, and budget spend temporarily increases adaptive search.
    """

    budget_decay = 0.82
    priority_replenish = 0.46
    durability_replenish = 0.22
    budget_baseline_cost = 0.13
    recover_spend = 0.48
    stabilize_spend = 0.30

    def _budget_signal_ready(self, risk: float, transitioned: bool) -> bool:
        return transitioned or risk > 0.52

    def _alpha_scale(self) -> float:
        if self.focus_cooldown > 0:
            if bool(self.last_graph_info.get("transitioned", False)):
                return 0.98
            return 0.88
        return 1.0

    def _epsilon_multiplier(self) -> float:
        mult = 1.0
        if self.last_budget_level > 0.65:
            mult = 1.08
        if self.focus_cooldown > 0:
            mult = max(mult, 1.16)
        if bool(self.last_graph_info.get("transitioned", False)):
            mult = max(mult, 1.18)
        return mult

    def _update_budget(
        self,
        risk: float,
        disagreement: float,
        low_conf_ratio: float,
        cp_proxy: float,
        transitioned: bool,
    ) -> None:
        if self.focus_cooldown > 0:
            self.focus_cooldown -= 1

        priority = float(np.clip(risk, 0.0, 1.0))
        durability = float(np.clip(0.74 * self.last_durability + 0.26 * priority, 0.0, 1.0))
        budget = float(
            np.clip(
                self.budget_decay * self.last_budget_level
                + self.priority_replenish * priority
                + self.durability_replenish * durability
                - self.budget_baseline_cost,
                0.0,
                1.40,
            )
        )

        spent = 0.0
        mode = "steady"
        if budget >= 0.86 and self._budget_signal_ready(priority, transitioned):
            budget = max(0.0, budget - self.recover_spend)
            spent = self.recover_spend
            self.focus_cooldown = max(self.focus_cooldown, 8 if transitioned else 5)
            mode = "recover" if transitioned else "stabilize"
        elif budget >= 0.72 and (disagreement > 0.91 or low_conf_ratio > 0.40 or cp_proxy > 0.35):
            budget = max(0.0, budget - self.stabilize_spend)
            spent = self.stabilize_spend
            self.focus_cooldown = max(self.focus_cooldown, 4)
            mode = "stabilize"

        self.last_priority = priority
        self.last_durability = durability
        self.last_budget_level = budget
        self.last_budget_spent = spent
        self.last_mode = mode
        self.last_intervened = spent > 0.0


class BudgetOnlyWrapper(BudgetMechanicMixin, SignalScaffoldWrapper):
    """
    Budget without residue. Priority comes from policy disagreement, low margin,
    observable correction/reask pressure, and regime transition.
    """

    def _compute_risk(
        self,
        residue_mean: float,
        offdiag_flow: float,
        disagreement: float,
        cp_proxy: float,
        low_conf_ratio: float,
        transitioned: bool,
    ) -> float:
        risk = (
            0.40 * disagreement
            + 0.24 * cp_proxy
            + 0.22 * low_conf_ratio
            + 0.14 * (1.0 if transitioned else 0.0)
        )
        return float(np.clip(risk, 0.0, 1.0))


class ResidueBudgetWrapper(BudgetMechanicMixin, SignalScaffoldWrapper):
    """
    Residue drives priority; the NARS-like budget decides when to spend.
    This separates residue-as-score from residue-as-budgeted-control.
    """

    def _alpha_scale(self) -> float:
        base = 1.0 - 0.45 * float(self.last_residue)
        if self.focus_cooldown > 0:
            if bool(self.last_graph_info.get("transitioned", False)):
                base = max(base, 0.96)
            else:
                base *= 0.90
        return float(np.clip(base, 0.34, 1.0))

    def _compute_risk(
        self,
        residue_mean: float,
        offdiag_flow: float,
        disagreement: float,
        cp_proxy: float,
        low_conf_ratio: float,
        transitioned: bool,
    ) -> float:
        risk = 0.78 * residue_mean + 0.14 * offdiag_flow + 0.08 * (1.0 if transitioned else 0.0)
        return float(np.clip(risk, 0.0, 1.0))


def run_session(wrapper, user, n_turns: int, seed: int) -> List[dict]:
    rng = np.random.RandomState(seed)
    user.rng = np.random.RandomState(seed + 1000)
    metrics = []
    for t in range(n_turns):
        frac = t / max(1, n_turns - 1)
        eps = 0.4 + (0.05 - 0.4) * frac
        decisions = wrapper.decide(rng, eps)
        per_decision, bundled, signals = user.react(decisions)
        info = wrapper.update(decisions, per_decision, bundled, signals)
        metrics.append(
            {
                "turn": t,
                "bundled_reward": float(bundled),
                "regime_stability": float(info["stability"]),
                "transitioned": bool(info["transitioned"]),
                "alpha_scale": float(info.get("alpha_scale", 1.0)),
                "residue_mean": float(info.get("residue_mean", 0.0)),
                "risk_score": float(info.get("risk_score", 0.0)),
                "persistence": float(info.get("persistence", 0.0)),
                "budget_level": float(info.get("budget_level", 0.0)),
                "budget_spent": float(info.get("budget_spent", 0.0)),
                "intervened": bool(info.get("intervened", False)),
                "route_guard": info.get("route_guard", "L1"),
                "priority": float(info.get("priority", 0.0)),
                "durability": float(info.get("durability", 0.0)),
            }
        )
    return metrics


def mean_metric(metrics: List[dict], key: str, start: int, end: int) -> float:
    xs = metrics[start:end]
    if not xs:
        return 0.0
    return float(np.mean([m[key] for m in xs]))


def summarize_session(metrics: List[dict], window: int) -> dict:
    n = len(metrics)
    return {
        "early_reward": mean_metric(metrics, "bundled_reward", 0, window),
        "late_reward": mean_metric(metrics, "bundled_reward", max(0, n - window), n),
        "improvement": mean_metric(metrics, "bundled_reward", max(0, n - window), n)
        - mean_metric(metrics, "bundled_reward", 0, window),
        "late_transitions": int(sum(1 for m in metrics[max(0, n - window) : n] if m["transitioned"])),
        "late_stability": mean_metric(metrics, "regime_stability", max(0, n - window), n),
        "alpha_scale_mean": mean_metric(metrics, "alpha_scale", 0, n),
        "residue_mean": mean_metric(metrics, "residue_mean", 0, n),
        "risk_mean": mean_metric(metrics, "risk_score", 0, n),
        "persistence_mean": mean_metric(metrics, "persistence", 0, n),
        "budget_mean": mean_metric(metrics, "budget_level", 0, n),
        "budget_spent_mean": mean_metric(metrics, "budget_spent", 0, n),
        "priority_mean": mean_metric(metrics, "priority", 0, n),
        "durability_mean": mean_metric(metrics, "durability", 0, n),
        "intervention_rate": float(np.mean([1.0 if m["intervened"] else 0.0 for m in metrics])),
        "l3_rate": float(np.mean([1.0 if m["route_guard"] == "L3" else 0.0 for m in metrics])),
    }


def summarize_shift(metrics: List[dict], n_turns: int, window: int) -> dict:
    split = n_turns // 2
    phase1_late = mean_metric(metrics, "bundled_reward", max(0, split - window), split)
    phase2_early = mean_metric(metrics, "bundled_reward", split, min(n_turns, split + window))
    phase2_mid = mean_metric(metrics, "bundled_reward", min(n_turns, split + window), min(n_turns, split + 2 * window))
    phase2_late = mean_metric(metrics, "bundled_reward", max(0, n_turns - window), n_turns)
    transition_window = mean_metric(metrics, "bundled_reward", split, min(n_turns, split + 2 * window))
    return {
        "phase1_late": phase1_late,
        "phase2_early": phase2_early,
        "phase2_mid": phase2_mid,
        "phase2_late": phase2_late,
        "switch_drop": phase2_early - phase1_late,
        "early_recovery": phase2_mid - phase2_early,
        "late_recovery": phase2_late - phase2_early,
        "transition_window_reward": transition_window,
        "transition_intervention_rate": float(
            np.mean(
                [
                    1.0 if m["intervened"] else 0.0
                    for m in metrics[split : min(n_turns, split + 2 * window)]
                ]
            )
        ),
        "transition_budget_spent": mean_metric(metrics, "budget_spent", split, min(n_turns, split + 2 * window)),
        "transition_risk": mean_metric(metrics, "risk_score", split, min(n_turns, split + 2 * window)),
    }


def aggregate_seed_stats(seed_stats: List[dict]) -> dict:
    out = {}
    for k in seed_stats[0].keys():
        vals = np.array([s[k] for s in seed_stats], dtype=np.float64)
        out[k] = {
            "mean": float(np.mean(vals)),
            "std": float(np.std(vals)),
            "values": [float(v) for v in vals.tolist()],
        }
    return out


def main() -> None:
    rng = np.random.RandomState(42)
    users = make_user_types(rng)
    factories = {
        "baseline_factored": lambda: OrganismWrapper(feedback_mode="factored", conditioning=False),
        "c5_local_conditioning": lambda: OrganismWrapper(feedback_mode="factored", conditioning=True),
        "residue_only": lambda: ResidueOnlyWrapper(feedback_mode="factored", conditioning=False),
        "budget_only": lambda: BudgetOnlyWrapper(feedback_mode="factored", conditioning=False),
        "residue_budget": lambda: ResidueBudgetWrapper(feedback_mode="factored", conditioning=False),
    }

    results: Dict[str, Dict[str, dict]] = {}
    for user_name in USERS:
        user = users[user_name]
        results[user_name] = {}
        for wrapper_name in WRAPPERS:
            stats = []
            for seed in range(N_SEEDS):
                metrics = run_session(factories[wrapper_name](), user, N_TURNS, seed)
                stats.append(summarize_session(metrics, WINDOW))
            results[user_name][wrapper_name] = aggregate_seed_stats(stats)

    shift = {}
    shifter = users["shifter"]
    for wrapper_name in WRAPPERS:
        seed_stats = []
        for seed in range(N_SEEDS):
            w = factories[wrapper_name]()
            shifter.rng = np.random.RandomState(seed + 2000)
            shifter.preferences = {0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2]}
            m1 = run_session(w, shifter, N_TURNS // 2, seed)
            shifter.preferences = {0: [0, 3], 1: [3], 2: [0, 3], 3: [0], 4: [1], 5: [1, 3]}
            m2 = run_session(w, shifter, N_TURNS // 2, seed + 5000)
            seed_stats.append(summarize_shift(m1 + m2, N_TURNS, WINDOW))
        shift[wrapper_name] = aggregate_seed_stats(seed_stats)

    out = {
        "config": {
            "n_seeds": N_SEEDS,
            "n_turns": N_TURNS,
            "window": WINDOW,
            "users": USERS,
            "wrappers": WRAPPERS,
            "feedback_mode": "factored",
            "no_cherry_picking": True,
            "no_fine_tuning": True,
            "budget_only_priority": "0.40*disagreement + 0.24*cp + 0.22*low_conf + 0.14*transition",
            "residue_budget_priority": "0.78*residue + 0.14*offdiag_flow + 0.08*transition",
            "budget_rule": "priority->durability->budget; spend triggers short adaptive search window",
            "transition_metrics": [
                "phase2_early",
                "transition_window_reward",
                "switch_drop",
                "early_recovery",
                "late_recovery",
            ],
        },
        "results": results,
        "shift_results": shift,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 112)
    print("BUDGET-ISOLATION EXPERIMENT COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 112)
    for u in USERS:
        r = out["results"][u]
        print(
            f"{u:<16} base={r['baseline_factored']['late_reward']['mean']:+.3f} "
            f"residue={r['residue_only']['late_reward']['mean']:+.3f} "
            f"budget={r['budget_only']['late_reward']['mean']:+.3f} "
            f"res_budget={r['residue_budget']['late_reward']['mean']:+.3f}"
        )
    print("-" * 112)
    for w in WRAPPERS:
        x = out["shift_results"][w]
        print(
            f"shift {w:<24} phase2_early={x['phase2_early']['mean']:+.3f} "
            f"trans_window={x['transition_window_reward']['mean']:+.3f} "
            f"late_recovery={x['late_recovery']['mean']:+.3f}"
        )


if __name__ == "__main__":
    main()
