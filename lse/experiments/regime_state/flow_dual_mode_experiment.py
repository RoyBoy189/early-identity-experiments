"""
Flow + residue dual-mode experiment.

Arms:
  - baseline_factored
  - c5_local_conditioning
  - flow_alpha
  - flow_residue_dual_mode

Dual mode:
  - Stabilize mode: damp alpha on high flow + high residue.
  - Recovery mode: after transition, reduce damp and boost exploration.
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

from organism_wrapper import (  # noqa: E402
    DECISION_SIZES,
    N_DECISIONS,
    OrganismWrapper,
    make_user_types,
)


OUT_PATH = Path(
    os.getenv(
        "FLOW_DUAL_OUT",
        str(Path(__file__).resolve().parent / "flow_dual_mode_results.json"),
    )
)
N_SEEDS = int(os.getenv("FLOW_DUAL_SEEDS", "40"))
N_TURNS = int(os.getenv("FLOW_DUAL_TURNS", "500"))
WINDOW = int(os.getenv("FLOW_DUAL_WINDOW", "50"))
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = [
    "baseline_factored",
    "c5_local_conditioning",
    "flow_alpha",
    "flow_residue_dual_mode",
]


class FlowAlphaWrapper(OrganismWrapper):
    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self.last_regret_vec = np.zeros(N_DECISIONS, dtype=np.float64)
        self.last_offdiag_flow = 0.0
        self.last_alpha_scale = 1.0
        self.last_update_mag_mean = 0.0

    @staticmethod
    def _compute_regret_vec(per_decision_reward: List[float], picked_q: List[float]) -> np.ndarray:
        return np.asarray(
            [abs(float(per_decision_reward[i]) - float(picked_q[i])) for i in range(N_DECISIONS)],
            dtype=np.float64,
        )

    @staticmethod
    def _offdiag_mean(a: np.ndarray, b: np.ndarray) -> float:
        mat = np.outer(a, b)
        return float((np.sum(mat) - np.trace(mat)) / (N_DECISIONS * (N_DECISIONS - 1)))

    def _flow_scale(self) -> float:
        s = 1.0 - 1.4 * float(self.last_offdiag_flow)
        return float(np.clip(s, 0.30, 1.0))

    def _effective_epsilon(self, base_epsilon):
        return super()._effective_epsilon(base_epsilon)

    def _compute_alpha_scale(self, signals: Dict[str, float]) -> float:
        return self._flow_scale()

    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        state = self._feedback_to_state(self.prev_feedback)
        self.turn += 1

        alpha_scale = self._compute_alpha_scale(signals if isinstance(signals, dict) else {})
        self.last_alpha_scale = alpha_scale

        update_mag = np.zeros(N_DECISIONS, dtype=np.float64)
        for i in range(N_DECISIONS):
            a = decisions[i]
            if self.feedback_mode == "factored":
                r = float(per_decision_reward[i])
            elif self.feedback_mode == "bundled":
                r = float(bundled_reward)
            else:
                r = float(bundled_reward)

            if self.conditioning and i > 0:
                upstream_a = decisions[i - 1]
                self.visits[i][state, upstream_a, a] += 1
                n = self.visits[i][state, upstream_a, a]
                alpha = (self.lr / (1 + self.lr_decay * n)) * alpha_scale
                old_q = float(self.Q[i][state, upstream_a, a])
                delta = alpha * (r - old_q)
                self.Q[i][state, upstream_a, a] = old_q + delta
                update_mag[i] = abs(delta)
            else:
                self.visits[i][state, a] += 1
                n = self.visits[i][state, a]
                alpha = (self.lr / (1 + self.lr_decay * n)) * alpha_scale
                old_q = float(self.Q[i][state, a])
                delta = alpha * (r - old_q)
                self.Q[i][state, a] = old_q + delta
                update_mag[i] = abs(delta)

        self.last_offdiag_flow = self._offdiag_mean(self.last_regret_vec, update_mag)
        self.last_update_mag_mean = float(np.mean(update_mag))

        picked_q = []
        if self.last_policy_report and "per_decision" in self.last_policy_report:
            picked_q = [float(d.get("picked_q", 0.0)) for d in self.last_policy_report["per_decision"]]
        if len(picked_q) == N_DECISIONS:
            self.last_regret_vec = self._compute_regret_vec(per_decision_reward, picked_q)
        else:
            self.last_regret_vec = np.full(N_DECISIONS, abs(float(bundled_reward)), dtype=np.float64)

        graph_info = self.graph.update(decisions, bundled_reward)
        self.last_graph_info = graph_info
        self.prev_feedback = bundled_reward
        return {
            **graph_info,
            "policy": self.last_policy_report,
            "offdiag_flow": float(self.last_offdiag_flow),
            "alpha_scale": float(self.last_alpha_scale),
            "update_mag_mean": float(self.last_update_mag_mean),
            "residue_mean": float(np.mean(self.last_regret_vec)),
        }


class FlowResidueDualModeWrapper(FlowAlphaWrapper):
    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self.transition_cooldown = 0

    def _effective_epsilon(self, base_epsilon):
        eps = super()._effective_epsilon(base_epsilon)
        if self.transition_cooldown > 0:
            eps = float(np.clip(eps * 1.18, self.eps_end, 0.95))
        return eps

    def _compute_alpha_scale(self, signals: Dict[str, float]) -> float:
        flow = float(self.last_offdiag_flow)
        residue = float(np.mean(self.last_regret_vec))
        transitioned = bool(self.last_graph_info.get("transitioned", False))

        if transitioned:
            self.transition_cooldown = 12
        elif self.transition_cooldown > 0:
            self.transition_cooldown -= 1

        # Base flow damp
        scale = 1.0 - 1.0 * flow

        # Additional damp only when both communication flow and residue are high
        if flow > 0.10 and residue > 0.22:
            scale *= 0.85

        # Recovery mode: relax damp after regime transition
        if self.transition_cooldown > 0:
            scale = max(scale, 0.88)

        return float(np.clip(scale, 0.30, 1.0))


def run_session(wrapper, user, n_turns: int, seed: int):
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
                "offdiag_flow": float(info.get("offdiag_flow", 0.0)),
                "alpha_scale": float(info.get("alpha_scale", 1.0)),
                "update_mag_mean": float(info.get("update_mag_mean", 0.0)),
                "residue_mean": float(info.get("residue_mean", 0.0)),
            }
        )
    return metrics


def summarize_session(metrics: List[dict], window: int):
    arr = np.array([m["bundled_reward"] for m in metrics], dtype=np.float64)
    early = float(np.mean(arr[:window]))
    late = float(np.mean(arr[-window:]))
    transitions_late = int(sum(1 for m in metrics[-window:] if m["transitioned"]))
    stab_late = float(np.mean([m["regime_stability"] for m in metrics[-window:]]))
    flow_mean = float(np.mean([m["offdiag_flow"] for m in metrics]))
    alpha_mean = float(np.mean([m["alpha_scale"] for m in metrics]))
    update_mag_mean = float(np.mean([m["update_mag_mean"] for m in metrics]))
    residue_mean = float(np.mean([m["residue_mean"] for m in metrics]))
    return {
        "early_reward": early,
        "late_reward": late,
        "improvement": late - early,
        "late_transitions": transitions_late,
        "late_stability": stab_late,
        "offdiag_flow_mean": flow_mean,
        "alpha_scale_mean": alpha_mean,
        "update_mag_mean": update_mag_mean,
        "residue_mean": residue_mean,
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


def main():
    rng = np.random.RandomState(42)
    users = make_user_types(rng)
    factories = {
        "baseline_factored": lambda: OrganismWrapper(feedback_mode="factored", conditioning=False),
        "c5_local_conditioning": lambda: OrganismWrapper(feedback_mode="factored", conditioning=True),
        "flow_alpha": lambda: FlowAlphaWrapper(feedback_mode="factored", conditioning=False),
        "flow_residue_dual_mode": lambda: FlowResidueDualModeWrapper(feedback_mode="factored", conditioning=False),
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
            user_rng = np.random.RandomState(seed + 2000)
            shifter.rng = user_rng
            shifter.preferences = {0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2]}
            m1 = run_session(w, shifter, N_TURNS // 2, seed)
            shifter.preferences = {0: [0, 3], 1: [3], 2: [0, 3], 3: [0], 4: [1], 5: [1, 3]}
            m2 = run_session(w, shifter, N_TURNS // 2, seed + 5000)
            m = m1 + m2
            p2e = float(np.mean([m[t]["bundled_reward"] for t in range((N_TURNS // 2), (N_TURNS // 2) + WINDOW)]))
            p2l = float(np.mean([m[t]["bundled_reward"] for t in range(N_TURNS - WINDOW, N_TURNS)]))
            seed_stats.append({"phase2_early": p2e, "phase2_late": p2l, "recovery": p2l - p2e})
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
            "flow_definition": "mean_offdiag(outer(regret_{t-1}, update_mag_t))",
            "dual_mode_rule": "stabilize(flow,residue)+recovery(transition cooldown)",
        },
        "results": results,
        "shift_results": shift,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 96)
    print("FLOW DUAL-MODE EXPERIMENT COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 96)
    for u in USERS:
        b = out["results"][u]["baseline_factored"]["late_reward"]["mean"]
        c5 = out["results"][u]["c5_local_conditioning"]["late_reward"]["mean"]
        fl = out["results"][u]["flow_alpha"]["late_reward"]["mean"]
        fd = out["results"][u]["flow_residue_dual_mode"]["late_reward"]["mean"]
        print(f"{u:<16} base={b:+.3f} c5={c5:+.3f} flow={fl:+.3f} dual={fd:+.3f}")
    print("-" * 96)
    for w in WRAPPERS:
        rec = out["shift_results"][w]["recovery"]["mean"]
        print(f"shift_recovery {w:<28} {rec:+.3f}")


if __name__ == "__main__":
    main()
