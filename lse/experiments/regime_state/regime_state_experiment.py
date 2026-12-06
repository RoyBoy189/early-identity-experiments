"""
Regime-aware state conditioning experiment (replacement test for C5).

No cherry-picking:
- fixed users
- fixed wrappers
- fixed seeds
- all per-seed outputs persisted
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
        "REGIME_STATE_OUT",
        str(Path(__file__).resolve().parent / "regime_state_results.json"),
    )
)
N_SEEDS = int(os.getenv("REGIME_STATE_SEEDS", "40"))
N_TURNS = int(os.getenv("REGIME_STATE_TURNS", "500"))
WINDOW = int(os.getenv("REGIME_STATE_WINDOW", "50"))
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = ["baseline_factored", "c5_local_conditioning", "regime_state"]


def _clip_bucket(value: float, edges: List[float]) -> int:
    idx = 0
    for e in edges:
        if value > e:
            idx += 1
    return int(idx)


class RegimeAwareOrganismWrapper(OrganismWrapper):
    """
    Same update rule as OrganismWrapper, but state index includes graph context:
    feedback_bin x stability_bin x visits_bin x transition_bin.
    """

    def __init__(self, feedback_mode: str = "factored", lr: float = 0.1, lr_decay: float = 0.005):
        super().__init__(feedback_mode=feedback_mode, conditioning=False, lr=lr, lr_decay=lr_decay)
        self.n_fb = 5
        self.n_stab = 4
        self.n_vis = 4
        self.n_trn = 2
        self.n_states = self.n_fb * self.n_stab * self.n_vis * self.n_trn

        self.Q = [np.zeros((self.n_states, DECISION_SIZES[i])) for i in range(N_DECISIONS)]
        self.visits = [np.zeros((self.n_states, DECISION_SIZES[i])) for i in range(N_DECISIONS)]

    def _regime_state_idx(self) -> int:
        fb = self._feedback_to_state(self.prev_feedback)
        stab = _clip_bucket(float(self.last_graph_info.get("stability", 0.0)), [0.25, 0.50, 0.75])
        vis = int(self.last_graph_info.get("visits", 0))
        vis_b = 0 if vis <= 1 else (1 if vis <= 4 else (2 if vis <= 9 else 3))
        trn = 1 if bool(self.last_graph_info.get("transitioned", False)) else 0

        idx = (((fb * self.n_stab + stab) * self.n_vis + vis_b) * self.n_trn) + trn
        return int(np.clip(idx, 0, self.n_states - 1))

    def decide(self, rng: np.random.RandomState, epsilon: float):
        state = self._regime_state_idx()
        eps = self._effective_epsilon(epsilon)
        decisions = []
        for i in range(N_DECISIONS):
            if rng.random() < eps:
                a = rng.randint(0, DECISION_SIZES[i])
            else:
                q_vals = self.Q[i][state]
                a = int(np.argmax(q_vals))
            decisions.append(a)
        self.last_policy_report = self._build_policy_report(state, decisions)
        return decisions

    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        state = self._regime_state_idx()
        self.turn += 1

        for i in range(N_DECISIONS):
            a = decisions[i]
            if self.feedback_mode == "factored":
                r = per_decision_reward[i]
            elif self.feedback_mode == "bundled":
                r = bundled_reward
            else:
                r = bundled_reward
            self.visits[i][state, a] += 1
            n = self.visits[i][state, a]
            alpha = self.lr / (1 + self.lr_decay * n)
            self.Q[i][state, a] += alpha * (r - self.Q[i][state, a])

        graph_info = self.graph.update(decisions, bundled_reward)
        self.last_graph_info = graph_info
        self.prev_feedback = bundled_reward
        return {
            **graph_info,
            "policy": self.last_policy_report,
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
            }
        )
    return metrics


def summarize_session(metrics: List[dict], window: int):
    arr = np.array([m["bundled_reward"] for m in metrics], dtype=np.float64)
    early = float(np.mean(arr[:window]))
    late = float(np.mean(arr[-window:]))
    transitions_late = int(sum(1 for m in metrics[-window:] if m["transitioned"]))
    stab_late = float(np.mean([m["regime_stability"] for m in metrics[-window:]]))
    return {
        "early_reward": early,
        "late_reward": late,
        "improvement": late - early,
        "late_transitions": transitions_late,
        "late_stability": stab_late,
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
        "regime_state": lambda: RegimeAwareOrganismWrapper(feedback_mode="factored"),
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
        },
        "results": results,
        "shift_results": shift,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 80)
    print("REGIME-STATE EXPERIMENT COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 80)
    for u in USERS:
        b = out["results"][u]["baseline_factored"]["late_reward"]["mean"]
        c = out["results"][u]["c5_local_conditioning"]["late_reward"]["mean"]
        r = out["results"][u]["regime_state"]["late_reward"]["mean"]
        print(f"{u:<16} baseline={b:+.3f} c5={c:+.3f} regime={r:+.3f}")
    print("-" * 80)
    for w in WRAPPERS:
        rec = out["shift_results"][w]["recovery"]["mean"]
        print(f"shift_recovery {w:<22} {rec:+.3f}")


if __name__ == "__main__":
    main()
