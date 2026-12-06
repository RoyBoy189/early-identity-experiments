"""
Residue-signal replacement experiment for invalidated C5.

Arms:
- baseline_factored
- c5_local_conditioning
- residue_alpha
- residue_claire_mix

No cherry-picking:
- fixed users, fixed seeds, fixed turns
- all seed-level values persisted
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
        "RESIDUE_SIGNAL_OUT",
        str(Path(__file__).resolve().parent / "residue_signal_results.json"),
    )
)
N_SEEDS = int(os.getenv("RESIDUE_SIGNAL_SEEDS", "40"))
N_TURNS = int(os.getenv("RESIDUE_SIGNAL_TURNS", "500"))
WINDOW = int(os.getenv("RESIDUE_SIGNAL_WINDOW", "50"))
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = [
    "baseline_factored",
    "c5_local_conditioning",
    "residue_alpha",
    "residue_claire_mix",
]


class ResidueAlphaWrapper(OrganismWrapper):
    """
    Residue-gated alpha:
      alpha_eff = alpha_base * residue_scale
    """

    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self.last_residue = 0.0
        self.last_alpha_scale = 1.0

    def _residue_scale(self) -> float:
        """
        Conservative residue damping.
        residue near 0 -> ~1.0
        larger residue -> lower learning rate
        """
        scale = 1.0 - 0.60 * float(self.last_residue)
        return float(np.clip(scale, 0.25, 1.0))

    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        state = self._feedback_to_state(self.prev_feedback)
        self.turn += 1

        # Residue from current policy confidence vs realized feedback.
        # Uses picked_q from decide() policy report.
        picked_q = []
        if self.last_policy_report and "per_decision" in self.last_policy_report:
            picked_q = [float(d["picked_q"]) for d in self.last_policy_report["per_decision"]]
        if len(picked_q) == N_DECISIONS:
            resid = [abs(float(per_decision_reward[i]) - picked_q[i]) for i in range(N_DECISIONS)]
            self.last_residue = float(np.mean(resid))
        else:
            self.last_residue = abs(float(bundled_reward))

        alpha_scale = self._residue_scale()
        self.last_alpha_scale = alpha_scale

        for i in range(N_DECISIONS):
            a = decisions[i]
            if self.feedback_mode == "factored":
                r = per_decision_reward[i]
            elif self.feedback_mode == "bundled":
                r = bundled_reward
            else:
                r = bundled_reward

            if self.conditioning and i > 0:
                upstream_a = decisions[i - 1]
                self.visits[i][state, upstream_a, a] += 1
                n = self.visits[i][state, upstream_a, a]
                alpha = (self.lr / (1 + self.lr_decay * n)) * alpha_scale
                self.Q[i][state, upstream_a, a] += alpha * (r - self.Q[i][state, upstream_a, a])
            else:
                self.visits[i][state, a] += 1
                n = self.visits[i][state, a]
                alpha = (self.lr / (1 + self.lr_decay * n)) * alpha_scale
                self.Q[i][state, a] += alpha * (r - self.Q[i][state, a])

        graph_info = self.graph.update(decisions, bundled_reward)
        self.last_graph_info = graph_info
        self.prev_feedback = bundled_reward
        return {
            **graph_info,
            "policy": self.last_policy_report,
            "residue": self.last_residue,
            "alpha_scale": self.last_alpha_scale,
        }


class ResidueClaireMixWrapper(ResidueAlphaWrapper):
    """
    Residue + Claire-style trigger proxy:
    reduce alpha further when uncertainty and pressure coincide.
    """

    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self.recent_rewards: List[float] = []
        self.last_claire_scale = 1.0

    def _cp_proxy(self, signals: Dict[str, float]) -> float:
        cp = 0.0
        cp += 0.35 * float(signals.get("reask", 0.0))
        cp += 0.30 * float(signals.get("correction", 0.0))
        cp += 0.20 * float(signals.get("reformulation", 0.0))
        cp += 0.25 * float(signals.get("explicit_regen", 0.0))
        cp += 0.15 * float(signals.get("repetition", 0.0))
        return float(np.clip(cp, 0.0, 1.0))

    def _claire_scale(self, signals: Dict[str, float]) -> float:
        avg_margin = float(self.last_policy_report.get("avg_margin", 0.0)) if self.last_policy_report else 0.0
        cp = self._cp_proxy(signals)
        sign_change = False
        if len(self.recent_rewards) >= 6:
            a = float(np.mean(self.recent_rewards[-3:]))
            b = float(np.mean(self.recent_rewards[-6:-3]))
            sign_change = a * b < 0.0
        # Claire-like uncertainty + pressure + instability trigger.
        if avg_margin < 0.20 and cp > 0.30 and sign_change:
            return 0.70
        if avg_margin < 0.20 and cp > 0.20:
            return 0.85
        return 1.0

    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        self.recent_rewards.append(float(bundled_reward))
        if len(self.recent_rewards) > 20:
            self.recent_rewards = self.recent_rewards[-20:]

        state = self._feedback_to_state(self.prev_feedback)
        self.turn += 1

        picked_q = []
        if self.last_policy_report and "per_decision" in self.last_policy_report:
            picked_q = [float(d["picked_q"]) for d in self.last_policy_report["per_decision"]]
        if len(picked_q) == N_DECISIONS:
            resid = [abs(float(per_decision_reward[i]) - picked_q[i]) for i in range(N_DECISIONS)]
            self.last_residue = float(np.mean(resid))
        else:
            self.last_residue = abs(float(bundled_reward))

        residue_scale = self._residue_scale()
        claire_scale = self._claire_scale(signals if isinstance(signals, dict) else {})
        alpha_scale = float(np.clip(residue_scale * claire_scale, 0.20, 1.0))
        self.last_alpha_scale = alpha_scale
        self.last_claire_scale = claire_scale

        for i in range(N_DECISIONS):
            a = decisions[i]
            if self.feedback_mode == "factored":
                r = per_decision_reward[i]
            elif self.feedback_mode == "bundled":
                r = bundled_reward
            else:
                r = bundled_reward

            if self.conditioning and i > 0:
                upstream_a = decisions[i - 1]
                self.visits[i][state, upstream_a, a] += 1
                n = self.visits[i][state, upstream_a, a]
                alpha = (self.lr / (1 + self.lr_decay * n)) * alpha_scale
                self.Q[i][state, upstream_a, a] += alpha * (r - self.Q[i][state, upstream_a, a])
            else:
                self.visits[i][state, a] += 1
                n = self.visits[i][state, a]
                alpha = (self.lr / (1 + self.lr_decay * n)) * alpha_scale
                self.Q[i][state, a] += alpha * (r - self.Q[i][state, a])

        graph_info = self.graph.update(decisions, bundled_reward)
        self.last_graph_info = graph_info
        self.prev_feedback = bundled_reward
        return {
            **graph_info,
            "policy": self.last_policy_report,
            "residue": self.last_residue,
            "alpha_scale": self.last_alpha_scale,
            "claire_scale": self.last_claire_scale,
        }


def run_session(wrapper, user, n_turns: int, seed: int):
    rng = np.random.RandomState(seed)
    user.rng = np.random.RandomState(seed + 1000)
    metrics = []
    for t in range(n_turns):
        frac = t / max(1, n_turns - 1)
        eps = 0.4 + (0.05 - 0.4) * frac
        decisions = wrapper.decide(rng, eps)
        per_decision, bundled, signals = user.react(decisions)
        graph_info = wrapper.update(decisions, per_decision, bundled, signals)
        metrics.append(
            {
                "turn": t,
                "bundled_reward": float(bundled),
                "regime_stability": float(graph_info["stability"]),
                "transitioned": bool(graph_info["transitioned"]),
                "alpha_scale": float(graph_info.get("alpha_scale", 1.0)),
                "residue": float(graph_info.get("residue", 0.0)),
                "claire_scale": float(graph_info.get("claire_scale", 1.0)),
            }
        )
    return metrics


def summarize_session(metrics: List[dict], window: int):
    arr = np.array([m["bundled_reward"] for m in metrics], dtype=np.float64)
    early = float(np.mean(arr[:window]))
    late = float(np.mean(arr[-window:]))
    transitions_late = int(sum(1 for m in metrics[-window:] if m["transitioned"]))
    stab_late = float(np.mean([m["regime_stability"] for m in metrics[-window:]]))
    alpha_mean = float(np.mean([m["alpha_scale"] for m in metrics]))
    residue_mean = float(np.mean([m["residue"] for m in metrics]))
    claire_mean = float(np.mean([m["claire_scale"] for m in metrics]))
    return {
        "early_reward": early,
        "late_reward": late,
        "improvement": late - early,
        "late_transitions": transitions_late,
        "late_stability": stab_late,
        "alpha_scale_mean": alpha_mean,
        "residue_mean": residue_mean,
        "claire_scale_mean": claire_mean,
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
        "residue_alpha": lambda: ResidueAlphaWrapper(feedback_mode="factored", conditioning=False),
        "residue_claire_mix": lambda: ResidueClaireMixWrapper(feedback_mode="factored", conditioning=False),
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
            "residue_scale_rule": "alpha_scale=clip(1-0.60*residue,0.25,1.0)",
            "claire_proxy_rule": "margin+cp_proxy+reward_sign_change dampening",
        },
        "results": results,
        "shift_results": shift,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 90)
    print("RESIDUE-SIGNAL EXPERIMENT COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 90)
    for u in USERS:
        b = out["results"][u]["baseline_factored"]["late_reward"]["mean"]
        c5 = out["results"][u]["c5_local_conditioning"]["late_reward"]["mean"]
        ra = out["results"][u]["residue_alpha"]["late_reward"]["mean"]
        rc = out["results"][u]["residue_claire_mix"]["late_reward"]["mean"]
        print(f"{u:<16} base={b:+.3f} c5={c5:+.3f} r_alpha={ra:+.3f} r_claire={rc:+.3f}")
    print("-" * 90)
    for w in WRAPPERS:
        rec = out["shift_results"][w]["recovery"]["mean"]
        print(f"shift_recovery {w:<24} {rec:+.3f}")


if __name__ == "__main__":
    main()
