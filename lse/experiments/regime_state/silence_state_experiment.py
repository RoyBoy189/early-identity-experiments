"""
Silence-state measurement experiment.

Arms:
  - baseline_factored
  - c5_local_conditioning
  - residue_only
  - composite_signal
  - composite_budgeted

Questions:
  1. Is residue alone enough as a control signal?
  2. Does a composite silence state outperform residue alone?
  3. Does a NARS-like budget mechanism help beyond composite signals?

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

from organism_wrapper import (  # noqa: E402
    DECISION_SIZES,
    N_DECISIONS,
    OrganismWrapper,
    make_user_types,
)


OUT_PATH = Path(
    os.getenv(
        "SILENCE_STATE_OUT",
        str(Path(__file__).resolve().parent / "silence_state_results.json"),
    )
)
N_SEEDS = int(os.getenv("SILENCE_STATE_SEEDS", "40"))
N_TURNS = int(os.getenv("SILENCE_STATE_TURNS", "500"))
WINDOW = int(os.getenv("SILENCE_STATE_WINDOW", "50"))
USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
WRAPPERS = [
    "baseline_factored",
    "c5_local_conditioning",
    "residue_only",
    "composite_signal",
    "composite_budgeted",
]


class SignalScaffoldWrapper(OrganismWrapper):
    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self.last_regret_vec = np.zeros(N_DECISIONS, dtype=np.float64)
        self.last_offdiag_flow = 0.0
        self.last_residue = 0.0
        self.last_disagreement = 0.0
        self.last_cp_proxy = 0.0
        self.last_low_conf_ratio = 0.0
        self.last_risk = 0.0
        self.last_persistence = 0.0
        self.last_alpha_scale = 1.0
        self.last_update_mag_mean = 0.0
        self.last_route_guard = "L1"
        self.last_intervened = False
        self.last_budget_level = 0.0
        self.last_budget_spent = 0.0
        self.last_mode = "steady"
        self.last_priority = 0.0
        self.last_durability = 0.0
        self.focus_cooldown = 0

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

    @staticmethod
    def _cp_proxy(signals: Dict[str, float]) -> float:
        engagement = float(signals.get("engagement", 0.5))
        reask = float(signals.get("reask", 0.0))
        correction = float(signals.get("correction", 0.0))
        continued = float(signals.get("continued", 0.0))
        cp = 0.45 * reask + 0.35 * correction + 0.15 * (1.0 - engagement) + 0.15 * (1.0 - continued)
        return float(np.clip(cp, 0.0, 1.0))

    def _alpha_scale(self) -> float:
        return 1.0

    def _epsilon_multiplier(self) -> float:
        return 1.0

    def _compute_risk(
        self,
        residue_mean: float,
        offdiag_flow: float,
        disagreement: float,
        cp_proxy: float,
        low_conf_ratio: float,
        transitioned: bool,
    ) -> float:
        return float(np.clip(residue_mean, 0.0, 1.0))

    def _update_budget(
        self,
        risk: float,
        disagreement: float,
        low_conf_ratio: float,
        cp_proxy: float,
        transitioned: bool,
    ) -> None:
        self.last_budget_spent = 0.0
        self.last_mode = "steady"
        self.last_priority = risk
        self.last_durability = 0.70 * self.last_durability + 0.30 * risk
        self.last_budget_level = 0.0
        if self.focus_cooldown > 0:
            self.focus_cooldown -= 1

    def _effective_epsilon(self, base_epsilon):
        eps = super()._effective_epsilon(base_epsilon)
        mult = float(np.clip(self._epsilon_multiplier(), 1.0, 1.30))
        if mult > 1.12 or self.last_risk > 0.55:
            self.last_route_guard = "L3"
        elif mult > 1.02 or self.last_risk > 0.32:
            self.last_route_guard = "L2"
        else:
            self.last_route_guard = "L1"
        return float(np.clip(eps * mult, self.eps_end, 0.95))

    def decide(self, rng, epsilon):
        decisions = super().decide(rng, epsilon)
        self.last_intervened = False
        return decisions

    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        state = self._feedback_to_state(self.prev_feedback)
        self.turn += 1

        alpha_scale = self._alpha_scale()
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

        offdiag_flow = self._offdiag_mean(self.last_regret_vec, update_mag)
        self.last_offdiag_flow = offdiag_flow
        self.last_update_mag_mean = float(np.mean(update_mag))

        picked_q = []
        if self.last_policy_report and "per_decision" in self.last_policy_report:
            picked_q = [float(d.get("picked_q", 0.0)) for d in self.last_policy_report["per_decision"]]
        if len(picked_q) == N_DECISIONS:
            regret_vec = self._compute_regret_vec(per_decision_reward, picked_q)
        else:
            regret_vec = np.full(N_DECISIONS, abs(float(bundled_reward)), dtype=np.float64)
        self.last_regret_vec = regret_vec
        residue_mean = float(np.mean(regret_vec))

        graph_info = self.graph.update(decisions, bundled_reward)
        self.last_graph_info = graph_info

        low_conf_ratio = 0.0
        disagreement = 0.0
        if self.last_policy_report:
            low_conf_ratio = float(self.last_policy_report.get("low_conf_count", 0.0)) / float(N_DECISIONS)
            disagreement = float(self.last_policy_report.get("disagreement", 0.0))
        cp_proxy = self._cp_proxy(signals if isinstance(signals, dict) else {})
        transitioned = bool(graph_info.get("transitioned", False))

        risk = self._compute_risk(
            residue_mean=residue_mean,
            offdiag_flow=offdiag_flow,
            disagreement=disagreement,
            cp_proxy=cp_proxy,
            low_conf_ratio=low_conf_ratio,
            transitioned=transitioned,
        )
        self.last_persistence = 0.75 * self.last_persistence + 0.25 * risk
        self._update_budget(
            risk=risk,
            disagreement=disagreement,
            low_conf_ratio=low_conf_ratio,
            cp_proxy=cp_proxy,
            transitioned=transitioned,
        )

        self.last_residue = residue_mean
        self.last_disagreement = disagreement
        self.last_cp_proxy = cp_proxy
        self.last_low_conf_ratio = low_conf_ratio
        self.last_risk = risk
        self.prev_feedback = bundled_reward

        return {
            **graph_info,
            "policy": self.last_policy_report,
            "offdiag_flow": float(self.last_offdiag_flow),
            "alpha_scale": float(self.last_alpha_scale),
            "update_mag_mean": float(self.last_update_mag_mean),
            "residue_mean": float(self.last_residue),
            "disagreement": float(self.last_disagreement),
            "cp_proxy": float(self.last_cp_proxy),
            "low_conf_ratio": float(self.last_low_conf_ratio),
            "risk_score": float(self.last_risk),
            "persistence": float(self.last_persistence),
            "route_guard": self.last_route_guard,
            "intervened": bool(self.last_intervened),
            "budget_level": float(self.last_budget_level),
            "budget_spent": float(self.last_budget_spent),
            "mode": self.last_mode,
            "priority": float(self.last_priority),
            "durability": float(self.last_durability),
        }


class ResidueOnlyWrapper(SignalScaffoldWrapper):
    def _alpha_scale(self) -> float:
        scale = 1.0 - 0.60 * float(self.last_residue)
        return float(np.clip(scale, 0.25, 1.0))

    def _compute_risk(
        self,
        residue_mean: float,
        offdiag_flow: float,
        disagreement: float,
        cp_proxy: float,
        low_conf_ratio: float,
        transitioned: bool,
    ) -> float:
        return float(np.clip(residue_mean, 0.0, 1.0))


class CompositeSignalWrapper(SignalScaffoldWrapper):
    def _alpha_scale(self) -> float:
        scale = 1.0 - 0.80 * float(self.last_risk)
        return float(np.clip(scale, 0.28, 1.0))

    def _epsilon_multiplier(self) -> float:
        if self.last_risk > 0.55:
            return 1.15
        if self.last_risk > 0.35:
            return 1.08
        return 1.0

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
            0.28 * residue_mean
            + 0.24 * offdiag_flow
            + 0.18 * disagreement
            + 0.16 * cp_proxy
            + 0.10 * low_conf_ratio
            + 0.04 * (1.0 if transitioned else 0.0)
        )
        return float(np.clip(risk, 0.0, 1.0))


class CompositeBudgetedWrapper(CompositeSignalWrapper):
    def _alpha_scale(self) -> float:
        scale = 1.0 - 0.75 * float(self.last_risk)
        if self.focus_cooldown > 0:
            if bool(self.last_graph_info.get("transitioned", False)):
                scale = max(scale, 0.84)
            else:
                scale *= 0.88
        return float(np.clip(scale, 0.30, 1.0))

    def _epsilon_multiplier(self) -> float:
        mult = 1.0
        if self.last_risk > 0.50:
            mult = 1.10
        if self.focus_cooldown > 0:
            if bool(self.last_graph_info.get("transitioned", False)) or self.last_risk > 0.60:
                mult = max(mult, 1.18)
            else:
                mult = max(mult, 1.08)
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
        durability = float(np.clip(0.72 * self.last_durability + 0.28 * priority, 0.0, 1.0))
        budget = float(np.clip(0.82 * self.last_budget_level + 0.45 * priority + 0.20 * durability - 0.14, 0.0, 1.50))

        spent = 0.0
        mode = "steady"
        if budget >= 0.95 and (transitioned or priority > 0.62):
            budget = max(0.0, budget - 0.55)
            spent = 0.55
            self.focus_cooldown = max(self.focus_cooldown, 8)
            mode = "recover"
        elif budget >= 0.75 and (disagreement > 0.90 or low_conf_ratio > 0.33 or cp_proxy > 0.30):
            budget = max(0.0, budget - 0.35)
            spent = 0.35
            self.focus_cooldown = max(self.focus_cooldown, 4)
            mode = "stabilize"

        self.last_priority = priority
        self.last_durability = durability
        self.last_budget_level = budget
        self.last_budget_spent = spent
        self.last_mode = mode
        self.last_intervened = spent > 0.0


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
                "disagreement": float(info.get("disagreement", 0.0)),
                "cp_proxy": float(info.get("cp_proxy", 0.0)),
                "low_conf_ratio": float(info.get("low_conf_ratio", 0.0)),
                "risk_score": float(info.get("risk_score", 0.0)),
                "persistence": float(info.get("persistence", 0.0)),
                "route_guard": info.get("route_guard", "L1"),
                "intervened": bool(info.get("intervened", False)),
                "budget_level": float(info.get("budget_level", 0.0)),
                "budget_spent": float(info.get("budget_spent", 0.0)),
                "priority": float(info.get("priority", 0.0)),
                "durability": float(info.get("durability", 0.0)),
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
        "offdiag_flow_mean": float(np.mean([m["offdiag_flow"] for m in metrics])),
        "alpha_scale_mean": float(np.mean([m["alpha_scale"] for m in metrics])),
        "update_mag_mean": float(np.mean([m["update_mag_mean"] for m in metrics])),
        "residue_mean": float(np.mean([m["residue_mean"] for m in metrics])),
        "disagreement_mean": float(np.mean([m["disagreement"] for m in metrics])),
        "cp_proxy_mean": float(np.mean([m["cp_proxy"] for m in metrics])),
        "low_conf_ratio_mean": float(np.mean([m["low_conf_ratio"] for m in metrics])),
        "risk_mean": float(np.mean([m["risk_score"] for m in metrics])),
        "persistence_mean": float(np.mean([m["persistence"] for m in metrics])),
        "budget_mean": float(np.mean([m["budget_level"] for m in metrics])),
        "budget_spent_mean": float(np.mean([m["budget_spent"] for m in metrics])),
        "priority_mean": float(np.mean([m["priority"] for m in metrics])),
        "durability_mean": float(np.mean([m["durability"] for m in metrics])),
        "intervention_rate": float(np.mean([1.0 if m["intervened"] else 0.0 for m in metrics])),
        "l3_rate": float(np.mean([1.0 if m["route_guard"] == "L3" else 0.0 for m in metrics])),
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
        "residue_only": lambda: ResidueOnlyWrapper(feedback_mode="factored", conditioning=False),
        "composite_signal": lambda: CompositeSignalWrapper(feedback_mode="factored", conditioning=False),
        "composite_budgeted": lambda: CompositeBudgetedWrapper(feedback_mode="factored", conditioning=False),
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
            "residue_rule": "alpha_scale=clip(1-0.60*residue,0.25,1.0)",
            "composite_risk_rule": "0.28*residue + 0.24*flow + 0.18*disagreement + 0.16*cp + 0.10*low_conf + 0.04*transition",
            "budget_rule": "budget=0.82*budget + 0.45*priority + 0.20*durability - 0.14; spend on persistent high-priority states",
        },
        "results": results,
        "shift_results": shift,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 108)
    print("SILENCE-STATE EXPERIMENT COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 108)
    for u in USERS:
        base = out["results"][u]["baseline_factored"]["late_reward"]["mean"]
        c5 = out["results"][u]["c5_local_conditioning"]["late_reward"]["mean"]
        residue = out["results"][u]["residue_only"]["late_reward"]["mean"]
        comp = out["results"][u]["composite_signal"]["late_reward"]["mean"]
        budget = out["results"][u]["composite_budgeted"]["late_reward"]["mean"]
        print(
            f"{u:<16} base={base:+.3f} c5={c5:+.3f} residue={residue:+.3f} "
            f"composite={comp:+.3f} budgeted={budget:+.3f}"
        )
    print("-" * 108)
    for w in WRAPPERS:
        rec = out["shift_results"][w]["recovery"]["mean"]
        print(f"shift_recovery {w:<28} {rec:+.3f}")


if __name__ == "__main__":
    main()
