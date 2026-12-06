"""
Incubation Experiment: Wrapper Utility Under Constraints
========================================================

Goal
----
Identify which wrapper behaviors are worth incubating for production use under
hardware constraints, with no fine-tuning and no cherry-picking.

Protocol
--------
- Fixed wrapper set (pre-registered below)
- Fixed users, seeds, turns
- Save every seed for every user/wrapper
- Include explicit annealing-only control (frozen-Q) to separate learning from
  epsilon schedule effects
- Include a shift test for adaptation robustness
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organism_wrapper import (
    DECISION_NAMES,
    DECISION_SIZES,
    N_DECISIONS,
    FixedWrapper,
    OrganismWrapper,
    RandomWrapper,
    make_user_types,
)


# -----------------------------
# Pre-registered configuration
# -----------------------------

N_SEEDS = 40
N_TURNS = 500
WINDOW = 50
TEST_USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]

# Route cost proxy for hardware pressure.
ROUTE_COSTS = {"L1": 1.0, "L2": 2.0, "L3": 4.0, "NONE": 1.0}


class FrozenOrganismWrapper(OrganismWrapper):
    """Annealing-only control: decisions use epsilon schedule, no Q updates."""

    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        self.prev_feedback = bundled_reward
        self.turn += 1
        graph_info = self.graph.update(decisions, bundled_reward)
        self.last_graph_info = graph_info
        return {**graph_info, "policy": self.last_policy_report}


def _epsilon_for_turn(t: int, n_turns: int, eps_start: float = 0.4, eps_end: float = 0.05) -> float:
    frac = t / max(1, n_turns - 1)
    return eps_start + (eps_end - eps_start) * frac


def _route_from_wrapper(wrapper) -> str:
    if hasattr(wrapper, "get_policy_report"):
        report = wrapper.get_policy_report() or {}
        route = report.get("route")
        if route in ROUTE_COSTS:
            return route
    return "NONE"


def run_session_with_metrics(wrapper, user, n_turns: int, seed: int) -> List[Dict]:
    """Run one session and capture per-turn metrics, including route/cost proxy."""
    rng = np.random.RandomState(seed)
    user.rng = np.random.RandomState(seed + 1000)
    metrics = []

    for t in range(n_turns):
        eps = _epsilon_for_turn(t, n_turns)
        decisions = wrapper.decide(rng, eps)
        per_decision, bundled, signals = user.react(decisions)
        graph_info = wrapper.update(decisions, per_decision, bundled, signals)

        route = _route_from_wrapper(wrapper)
        route_cost = ROUTE_COSTS.get(route, ROUTE_COSTS["NONE"])

        metrics.append(
            {
                "turn": t,
                "decisions": decisions,
                "per_decision_reward": per_decision,
                "bundled_reward": float(bundled),
                "engagement": float(signals["engagement"]),
                "regime_stability": float(graph_info["stability"]),
                "regime_visits": int(graph_info["visits"]),
                "transitioned": bool(graph_info["transitioned"]),
                "route": route,
                "route_cost": float(route_cost),
            }
        )

    return metrics


def summarize_session(metrics: List[Dict], window: int = WINDOW) -> Dict:
    early = metrics[:window]
    late = metrics[-window:]

    early_bundled = float(np.mean([m["bundled_reward"] for m in early]))
    late_bundled = float(np.mean([m["bundled_reward"] for m in late]))
    improvement = late_bundled - early_bundled

    early_cost = float(np.mean([m["route_cost"] for m in early]))
    late_cost = float(np.mean([m["route_cost"] for m in late]))
    avg_cost = float(np.mean([m["route_cost"] for m in metrics]))

    early_stability = float(np.mean([m["regime_stability"] for m in early]))
    late_stability = float(np.mean([m["regime_stability"] for m in late]))
    late_transitions = int(sum(1 for m in late if m["transitioned"]))
    late_engagement = float(np.mean([m["engagement"] for m in late]))

    route_counts = {"L1": 0, "L2": 0, "L3": 0, "NONE": 0}
    for m in metrics:
        route_counts[m["route"]] = route_counts.get(m["route"], 0) + 1

    return {
        "early_bundled": early_bundled,
        "late_bundled": late_bundled,
        "improvement": improvement,
        "early_cost": early_cost,
        "late_cost": late_cost,
        "avg_cost": avg_cost,
        "early_stability": early_stability,
        "late_stability": late_stability,
        "late_transitions": late_transitions,
        "late_engagement": late_engagement,
        "route_counts": route_counts,
    }


def aggregate_summaries(seed_summaries: List[Dict]) -> Dict:
    keys = [
        "early_bundled",
        "late_bundled",
        "improvement",
        "early_cost",
        "late_cost",
        "avg_cost",
        "early_stability",
        "late_stability",
        "late_transitions",
        "late_engagement",
    ]
    agg = {}
    for key in keys:
        vals = np.array([s[key] for s in seed_summaries], dtype=np.float64)
        agg[key + "_mean"] = float(np.mean(vals))
        agg[key + "_std"] = float(np.std(vals))

    route_totals = {"L1": 0, "L2": 0, "L3": 0, "NONE": 0}
    for s in seed_summaries:
        for route, count in s["route_counts"].items():
            route_totals[route] = route_totals.get(route, 0) + int(count)
    agg["route_totals"] = route_totals
    return agg


def run_shift_test(wrapper_factory: Callable[[], object], n_turns: int, n_seeds: int) -> Dict:
    """User shifts preferences mid-session; measure recovery."""
    phase_turns = n_turns // 2
    phase_window = 50

    phase1_late, phase2_early, phase2_late = [], [], []
    for seed in range(n_seeds):
        rng_master = np.random.RandomState(seed)
        users = make_user_types(rng_master)
        shifter = users["shifter"]

        wrapper = wrapper_factory()

        # Phase 1 (casual-like)
        shifter.preferences = {0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2]}
        m1 = run_session_with_metrics(wrapper, shifter, phase_turns, seed)

        # Phase 2 (technical-like)
        shifter.preferences = {0: [0, 3], 1: [3], 2: [0, 3], 3: [0], 4: [1], 5: [1, 3]}
        m2 = run_session_with_metrics(wrapper, shifter, phase_turns, seed + 5000)
        all_m = m1 + m2

        p1_late = float(np.mean([all_m[t]["bundled_reward"] for t in range(phase_turns - phase_window, phase_turns)]))
        p2_early = float(np.mean([all_m[t]["bundled_reward"] for t in range(phase_turns, phase_turns + phase_window)]))
        p2_late = float(np.mean([all_m[t]["bundled_reward"] for t in range(n_turns - phase_window, n_turns)]))

        phase1_late.append(p1_late)
        phase2_early.append(p2_early)
        phase2_late.append(p2_late)

    phase1_late = np.array(phase1_late, dtype=np.float64)
    phase2_early = np.array(phase2_early, dtype=np.float64)
    phase2_late = np.array(phase2_late, dtype=np.float64)

    return {
        "phase1_late_mean": float(np.mean(phase1_late)),
        "phase2_early_mean": float(np.mean(phase2_early)),
        "phase2_late_mean": float(np.mean(phase2_late)),
        "recovery_mean": float(np.mean(phase2_late - phase2_early)),
        "recovery_std": float(np.std(phase2_late - phase2_early)),
        "all_recovery": (phase2_late - phase2_early).tolist(),
    }


def build_wrapper_factories() -> Dict[str, Callable[[], object]]:
    """No tuning; fixed wrapper definitions."""
    return {
        "random": lambda: RandomWrapper(),
        "fixed_default": lambda: FixedWrapper([0, 0, 0, 0, 0, 0]),
        "frozen_observable": lambda: FrozenOrganismWrapper(feedback_mode="observable", conditioning=False),
        "organism_bundled": lambda: OrganismWrapper(feedback_mode="bundled", conditioning=False),
        "organism_observable": lambda: OrganismWrapper(feedback_mode="observable", conditioning=False),
        "organism_observable_cond": lambda: OrganismWrapper(feedback_mode="observable", conditioning=True),
        "organism_factored": lambda: OrganismWrapper(feedback_mode="factored", conditioning=False),
        "organism_factored_cond": lambda: OrganismWrapper(feedback_mode="factored", conditioning=True),
    }


def main():
    start = time.time()
    print("=" * 72)
    print("INCUBATION EXPERIMENT (NO CHERRY-PICKING, NO FINE-TUNING)")
    print(f"Users={TEST_USERS} | Seeds={N_SEEDS} | Turns={N_TURNS}")
    print("=" * 72)

    factories = build_wrapper_factories()
    results = {
        "config": {
            "n_seeds": N_SEEDS,
            "n_turns": N_TURNS,
            "window": WINDOW,
            "users": TEST_USERS,
            "wrappers": list(factories.keys()),
            "route_costs": ROUTE_COSTS,
            "notes": [
                "No wrapper hyperparameter tuning performed in this run.",
                "All seeds/users are stored; no seed filtering.",
                "Factored feedback is included as an oracle-style upper bound.",
            ],
        },
        "per_user": {},
        "shift_test": {},
    }

    for user_name in TEST_USERS:
        print(f"\n--- USER: {user_name} ---")
        rng_master = np.random.RandomState(42)
        users = make_user_types(rng_master)
        user_results = {}

        for wrapper_name, factory in factories.items():
            seed_summaries = []
            for seed in range(N_SEEDS):
                users_seed = make_user_types(np.random.RandomState(seed))
                user = users_seed[user_name]
                wrapper = factory()
                metrics = run_session_with_metrics(wrapper, user, N_TURNS, seed)
                seed_summaries.append(summarize_session(metrics))

            user_results[wrapper_name] = {
                "seed_summaries": seed_summaries,
                "aggregate": aggregate_summaries(seed_summaries),
            }
            print(
                f"  {wrapper_name:<24} late={user_results[wrapper_name]['aggregate']['late_bundled_mean']:+.3f} "
                f"impr={user_results[wrapper_name]['aggregate']['improvement_mean']:+.3f} "
                f"cost={user_results[wrapper_name]['aggregate']['avg_cost_mean']:.2f}"
            )

        results["per_user"][user_name] = user_results

    # Shift robustness on selected wrappers
    shift_wrappers = {
        "random": factories["random"],
        "frozen_observable": factories["frozen_observable"],
        "organism_observable": factories["organism_observable"],
        "organism_observable_cond": factories["organism_observable_cond"],
        "organism_factored_cond": factories["organism_factored_cond"],
    }
    print("\n--- SHIFT TEST ---")
    for name, factory in shift_wrappers.items():
        shift = run_shift_test(factory, N_TURNS, N_SEEDS)
        results["shift_test"][name] = shift
        print(
            f"  {name:<24} p2_early={shift['phase2_early_mean']:+.3f} "
            f"p2_late={shift['phase2_late_mean']:+.3f} recovery={shift['recovery_mean']:+.3f}"
        )

    results["elapsed_seconds"] = time.time() - start

    output_path = Path(__file__).resolve().parent / "incubation_results.json"
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(results, f)

    print("\n" + "=" * 72)
    print(f"Saved full results to: {output_path}")
    print(f"Elapsed: {results['elapsed_seconds']:.1f}s")
    print("=" * 72)


if __name__ == "__main__":
    main()

