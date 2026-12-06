"""
Transition-budget experiment for the silence-state line.

Question:
  Does a NARS/Mercy-shaped budget work better when spending is restricted
  to structural transition events instead of being always-on?

Arms:
  - baseline_factored
  - always_budget
  - transition_budget_only

No cherry-picking:
  - fixed users
  - fixed seeds
  - fixed turns
  - fixed transition scenario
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

from organism_wrapper import N_DECISIONS, OrganismWrapper, make_user_types  # noqa: E402

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from budget_isolation_experiment import (  # noqa: E402
    BudgetOnlyWrapper,
    SignalScaffoldWrapper,
    aggregate_seed_stats,
    mean_metric,
    summarize_shift,
)


OUT_PATH = Path(
    os.getenv(
        "TRANSITION_BUDGET_OUT",
        str(Path(__file__).resolve().parent / "transition_budget_results.json"),
    )
)
N_SEEDS = int(os.getenv("TRANSITION_BUDGET_SEEDS", "40"))
N_TURNS = int(os.getenv("TRANSITION_BUDGET_TURNS", "500"))
WINDOW = int(os.getenv("TRANSITION_BUDGET_WINDOW", "50"))
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = ["baseline_factored", "always_budget", "transition_budget_only"]


class TransitionBudgetOnlyWrapper(SignalScaffoldWrapper):
    """
    Budgeted controller where spending is gated by structural events.

    The arm tests the MercyAndNarsv2 read: budget should allocate recovery
    effort after transition/instability, not run as a global controller.
    """

    budget_decay = 0.80
    priority_replenish = 0.52
    durability_replenish = 0.20
    budget_baseline_cost = 0.12
    transition_spend = 0.50
    stabilize_spend = 0.32

    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self.transition_history: List[float] = []
        self.trigger_flags: Dict[str, bool] = {}

    def _alpha_scale(self) -> float:
        if self.focus_cooldown <= 0:
            return 1.0
        if self.last_mode == "transition_recover":
            return 0.98
        if self.last_mode == "memory_guard":
            return 0.74
        return 0.86

    def _epsilon_multiplier(self) -> float:
        if self.focus_cooldown <= 0:
            return 1.0
        if self.last_mode == "transition_recover":
            return 1.20
        if self.last_mode == "undefined_probe":
            return 1.16
        return 1.08

    def _compute_risk(
        self,
        residue_mean: float,
        offdiag_flow: float,
        disagreement: float,
        cp_proxy: float,
        low_conf_ratio: float,
        transitioned: bool,
    ) -> float:
        stability = float(self.last_graph_info.get("stability", 0.0))
        visits = int(self.last_graph_info.get("visits", 0))

        self.transition_history.append(1.0 if transitioned else 0.0)
        if len(self.transition_history) > 12:
            self.transition_history = self.transition_history[-12:]
        churn_rate = float(np.mean(self.transition_history)) if self.transition_history else 0.0

        flags = {
            "transition": bool(transitioned),
            "correction": bool(cp_proxy > 0.30),
            "undefined_policy": bool(low_conf_ratio >= 0.50 or disagreement > 0.93),
            "low_groundedness": bool(
                (visits < 3 or stability < 0.55)
                and (transitioned or cp_proxy > 0.18 or low_conf_ratio >= 0.50)
            ),
            "oscillation": bool(churn_rate >= 0.45 and len(self.transition_history) >= 6),
            "conflict": bool(cp_proxy > 0.22 and disagreement > 0.86),
        }
        self.trigger_flags = flags

        if not any(flags.values()):
            return 0.0

        risk = (
            0.28 * (1.0 if flags["transition"] else 0.0)
            + 0.18 * (1.0 if flags["correction"] else 0.0)
            + 0.18 * (1.0 if flags["undefined_policy"] else 0.0)
            + 0.16 * (1.0 if flags["low_groundedness"] else 0.0)
            + 0.12 * (1.0 if flags["oscillation"] else 0.0)
            + 0.08 * (1.0 if flags["conflict"] else 0.0)
        )
        risk += 0.08 * float(np.clip(offdiag_flow, 0.0, 1.0))
        risk += 0.04 * float(np.clip(residue_mean, 0.0, 1.0))
        return float(np.clip(risk, 0.0, 1.0))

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

        flags = self.trigger_flags
        triggered = any(flags.values())
        priority = float(np.clip(risk, 0.0, 1.0)) if triggered else 0.0
        durability = float(np.clip(0.76 * self.last_durability + 0.24 * priority, 0.0, 1.0))
        budget = float(
            np.clip(
                self.budget_decay * self.last_budget_level
                + self.priority_replenish * priority
                + self.durability_replenish * durability
                - self.budget_baseline_cost,
                0.0,
                1.35,
            )
        )

        spent = 0.0
        mode = "steady"
        if triggered and budget >= 0.78 and (flags.get("transition") or flags.get("oscillation")):
            spent = self.transition_spend
            budget = max(0.0, budget - spent)
            self.focus_cooldown = max(self.focus_cooldown, 8)
            mode = "transition_recover"
        elif triggered and budget >= 0.68 and flags.get("undefined_policy"):
            spent = self.stabilize_spend
            budget = max(0.0, budget - spent)
            self.focus_cooldown = max(self.focus_cooldown, 5)
            mode = "undefined_probe"
        elif triggered and budget >= 0.62 and (flags.get("correction") or flags.get("low_groundedness")):
            spent = self.stabilize_spend
            budget = max(0.0, budget - spent)
            self.focus_cooldown = max(self.focus_cooldown, 4)
            mode = "memory_guard"

        self.last_priority = priority
        self.last_durability = durability
        self.last_budget_level = budget
        self.last_budget_spent = spent
        self.last_mode = mode
        self.last_intervened = spent > 0.0


def is_structural_event(
    transitioned: bool,
    stability: float,
    visits: int,
    disagreement: float,
    cp_proxy: float,
    low_conf_ratio: float,
) -> bool:
    return bool(
        transitioned
        or cp_proxy > 0.30
        or low_conf_ratio >= 0.50
        or disagreement > 0.93
        or ((visits < 3 or stability < 0.55) and (transitioned or cp_proxy > 0.18 or low_conf_ratio >= 0.50))
        or (cp_proxy > 0.22 and disagreement > 0.86)
    )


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

        policy = info.get("policy") or getattr(wrapper, "last_policy_report", {}) or {}
        low_conf_ratio = float(info.get("low_conf_ratio", policy.get("low_conf_count", 0.0) / N_DECISIONS))
        disagreement = float(info.get("disagreement", policy.get("disagreement", 0.0)))
        cp_proxy = float(info.get("cp_proxy", SignalScaffoldWrapper._cp_proxy(signals)))
        transitioned = bool(info["transitioned"])
        stability = float(info["stability"])
        visits = int(info.get("visits", 0))
        structural_event = is_structural_event(
            transitioned=transitioned,
            stability=stability,
            visits=visits,
            disagreement=disagreement,
            cp_proxy=cp_proxy,
            low_conf_ratio=low_conf_ratio,
        )

        metrics.append(
            {
                "turn": t,
                "bundled_reward": float(bundled),
                "regime_stability": stability,
                "regime_visits": visits,
                "transitioned": transitioned,
                "structural_event": structural_event,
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
                "cp_proxy": cp_proxy,
                "low_conf_ratio": low_conf_ratio,
                "disagreement": disagreement,
            }
        )
    return metrics


def summarize_session(metrics: List[dict], window: int) -> dict:
    n = len(metrics)
    stable_turns = [m for m in metrics if not m["structural_event"]]
    unstable_turns = [m for m in metrics if m["structural_event"]]

    def rate(rows: List[dict]) -> float:
        if not rows:
            return 0.0
        return float(np.mean([1.0 if m["intervened"] else 0.0 for m in rows]))

    return {
        "early_reward": mean_metric(metrics, "bundled_reward", 0, window),
        "late_reward": mean_metric(metrics, "bundled_reward", max(0, n - window), n),
        "improvement": mean_metric(metrics, "bundled_reward", max(0, n - window), n)
        - mean_metric(metrics, "bundled_reward", 0, window),
        "late_transitions": int(sum(1 for m in metrics[max(0, n - window) : n] if m["transitioned"])),
        "late_stability": mean_metric(metrics, "regime_stability", max(0, n - window), n),
        "alpha_scale_mean": mean_metric(metrics, "alpha_scale", 0, n),
        "risk_mean": mean_metric(metrics, "risk_score", 0, n),
        "budget_mean": mean_metric(metrics, "budget_level", 0, n),
        "budget_spent_mean": mean_metric(metrics, "budget_spent", 0, n),
        "priority_mean": mean_metric(metrics, "priority", 0, n),
        "durability_mean": mean_metric(metrics, "durability", 0, n),
        "intervention_rate": rate(metrics),
        "stable_intervention_rate": rate(stable_turns),
        "unstable_intervention_rate": rate(unstable_turns),
        "stable_turn_count": len(stable_turns),
        "unstable_turn_count": len(unstable_turns),
        "l3_rate": float(np.mean([1.0 if m["route_guard"] == "L3" else 0.0 for m in metrics])),
    }


def main() -> None:
    rng = np.random.RandomState(42)
    users = make_user_types(rng)
    factories = {
        "baseline_factored": lambda: OrganismWrapper(feedback_mode="factored", conditioning=False),
        "always_budget": lambda: BudgetOnlyWrapper(feedback_mode="factored", conditioning=False),
        "transition_budget_only": lambda: TransitionBudgetOnlyWrapper(
            feedback_mode="factored", conditioning=False
        ),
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
            "always_budget_reference": "BudgetOnlyWrapper from budget_isolation_experiment.py",
            "transition_budget_triggers": [
                "transition",
                "correction_or_reask_pressure",
                "undefined_policy_low_confidence",
                "low_groundedness",
                "oscillation_churn",
                "conflict_proxy",
            ],
            "success_rule": (
                "transition_budget_only should improve transition/recovery behavior versus baseline "
                "while reducing stable-turn interventions versus always_budget and avoiding a "
                "late-reward regression."
            ),
        },
        "results": results,
        "shift_results": shift,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 112)
    print("TRANSITION-BUDGET EXPERIMENT COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 112)
    for u in USERS:
        r = out["results"][u]
        print(
            f"{u:<16} base={r['baseline_factored']['late_reward']['mean']:+.3f} "
            f"always={r['always_budget']['late_reward']['mean']:+.3f} "
            f"transition={r['transition_budget_only']['late_reward']['mean']:+.3f} "
            f"stable_int(always/transition)="
            f"{r['always_budget']['stable_intervention_rate']['mean']:.3f}/"
            f"{r['transition_budget_only']['stable_intervention_rate']['mean']:.3f}"
        )
    print("-" * 112)
    for w in WRAPPERS:
        x = out["shift_results"][w]
        print(
            f"shift {w:<24} phase2_early={x['phase2_early']['mean']:+.3f} "
            f"trans_window={x['transition_window_reward']['mean']:+.3f} "
            f"late_recovery={x['late_recovery']['mean']:+.3f} "
            f"transition_int={x['transition_intervention_rate']['mean']:.3f}"
        )


if __name__ == "__main__":
    main()
