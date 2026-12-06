"""
Incubation Experiment v2 (A/A2/B/C + stress + rollback + cost)
===============================================================
"""

from __future__ import annotations

import copy
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cohrencething import CoherenceGate
from hybrid_policy_layer import HybridPolicyLayer
from organism_wrapper import (
    DECISION_NAMES,
    N_DECISIONS,
    OrganismWrapper,
    SimulatedUser,
    make_user_types,
)
from rewardestimator import EstimatedOrganismWrapper, RewardEstimator


OUT_PATH = Path(
    os.getenv(
        "INCUBATION_V2_OUT",
        str(Path(__file__).resolve().parent / "incubation_results_v2.json"),
    )
)

N_SEEDS = int(os.getenv("INCUBATION_V2_SEEDS", "20"))
N_TURNS = int(os.getenv("INCUBATION_V2_TURNS", "500"))
WINDOW = int(os.getenv("INCUBATION_V2_WINDOW", "50"))
SEED_OFFSET = int(os.getenv("INCUBATION_V2_SEED_OFFSET", "0"))
PHASE_A_PASSED = os.getenv("PHASE_A_PASSED", "true").strip().lower() in ("1", "true", "yes")

USERS = ["tech_expert", "casual_learner", "explorer", "impatient_pro"]
SCENARIOS = [
    "baseline",
    "adversarial_alternation",
    "slow_adversarial_drift",
    "oscillation_50",
    "hard_shift_250",
    "high_novelty_incoherence",
    "sparse_explicit_feedback",
    "rollback_safety",
]

# Cost model (replace with real measured costs when wired to external APIs)
BASE_CALLS_PER_TURN = 1
BASE_LATENCY_MS = 8.0
JUDGE_EXTRA_LATENCY_MS = 95.0
JUDGE_COST_USD = 0.00035

# Judge trigger controls (cost/latency tuning levers)
JUDGE_TRIGGER_MIN_HISTORY = int(os.getenv("INCUBATION_V2_JUDGE_MIN_HISTORY", "6"))
JUDGE_TRIGGER_MARGIN = float(os.getenv("INCUBATION_V2_JUDGE_MARGIN", "0.25"))
JUDGE_REQUIRE_SIGN_CHANGE = os.getenv("INCUBATION_V2_JUDGE_SIGN_CHANGE", "true").strip().lower() in ("1", "true", "yes")

# C-arm profile controls (governance tuning levers)
C_PROFILE = os.getenv("INCUBATION_V2_C_PROFILE", "default").strip().lower()


@dataclass
class SimpleGateDecision:
    gate_value: float = 1.0
    reason: str = "disabled"
    flags: List[str] = None
    signal_coherence: float = 1.0
    temporal_coherence: float = 1.0
    confidence_hold: float = 1.0
    novelty_persistence: float = 0.0

    def __post_init__(self):
        if self.flags is None:
            self.flags = []


class NoOpCoherenceGate:
    def evaluate(self, **kwargs):
        return SimpleGateDecision()

    def get_stats(self):
        return {"turns": 0, "avg_gate": 1.0, "gated_turns": 0}


@dataclass
class SimpleGovernance:
    turn: int
    cp_user: float
    uncertainty: str
    should_trigger_judge: bool
    suggested_route: str
    rationale: str
    diagnostics: Dict[str, float]


class NoOpPolicyLayer:
    def __init__(self):
        self.turn = 0
        self.cp_user = 0.0
        self.log: List[SimpleGovernance] = []

    def decide(self, **kwargs):
        self.turn += 1
        d = SimpleGovernance(
            turn=self.turn,
            cp_user=0.0,
            uncertainty="UNDEFINED",
            should_trigger_judge=False,
            suggested_route="L1",
            rationale="disabled",
            diagnostics={"avg_margin": 0.0, "reward_volatility": 0.0, "coherence_gate": 1.0},
        )
        self.log.append(d)
        return d

    def get_stats(self):
        return {"turns": self.turn, "cp_user": 0.0, "judge_trigger_rate": 0.0, "l3_rate": 0.0}


class SyntheticJudge:
    """
    Deterministic low-cost stand-in for expensive judge calls.
    Uses only provided prompt content (no oracle access).
    """

    def __init__(self):
        self.calls = 0

    def __call__(self, prompt: str) -> str:
        self.calls += 1
        p = prompt.lower()
        reask = 1.0 if "reask=1" in p else 0.0
        corr = 1.0 if "correction=1" in p else 0.0
        low_eng = 1.0 if "engagement=0.3" in p or "engagement=0.2" in p else 0.0

        # Heuristic judgement with modest confidence.
        framing = -0.7 if reask > 0.5 else 0.4
        post = -0.7 if corr > 0.5 else 0.4
        generic = -0.45 if low_eng > 0.5 else 0.25

        rows = [
            {"decision": "framing", "score": framing, "confidence": 0.55, "rationale": "signal-based"},
            {"decision": "context", "score": generic, "confidence": 0.45, "rationale": "signal-based"},
            {"decision": "augment", "score": generic, "confidence": 0.45, "rationale": "signal-based"},
            {"decision": "gate", "score": generic, "confidence": 0.45, "rationale": "signal-based"},
            {"decision": "postprocess", "score": post, "confidence": 0.55, "rationale": "signal-based"},
            {"decision": "memory", "score": generic, "confidence": 0.45, "rationale": "signal-based"},
        ]
        return json.dumps(rows)


def judge_trigger(margins: List[float], recent_rewards: List[float]) -> bool:
    if not margins or len(recent_rewards) < JUDGE_TRIGGER_MIN_HISTORY:
        return False
    avg_margin = float(np.mean(margins))
    a = float(np.mean(recent_rewards[-3:]))
    b = float(np.mean(recent_rewards[-6:-3]))
    sign_change = a * b < 0
    if JUDGE_REQUIRE_SIGN_CHANGE:
        return avg_margin < JUDGE_TRIGGER_MARGIN and sign_change
    return avg_margin < JUDGE_TRIGGER_MARGIN


def make_c_components(profile: str):
    """
    Build policy/coherence components for C arm.
    Profiles:
      - default: current baseline behavior
      - conservative_cost: fewer escalations/judge triggers, lower latency
      - balanced: moderate guardrails
    """
    if profile == "conservative_cost":
        policy = HybridPolicyLayer(
            cp_decay=0.92,
            cp_reask_weight=0.25,
            cp_correction_weight=0.22,
            cp_reformulation_weight=0.14,
            cp_regen_weight=0.18,
            cp_repetition_weight=0.10,
            uncertainty_margin_threshold=0.30,
            volatility_threshold=0.48,
        )
        gate = CoherenceGate(
            signal_contradiction_threshold=0.55,
            temporal_volatility_threshold=0.45,
            novelty_persistence_threshold=0.78,
            confidence_hold_margin=0.50,
            min_gate=0.20,
        )
        return policy, gate

    if profile == "balanced":
        policy = HybridPolicyLayer(
            cp_decay=0.90,
            cp_reask_weight=0.30,
            cp_correction_weight=0.26,
            cp_reformulation_weight=0.16,
            cp_regen_weight=0.21,
            cp_repetition_weight=0.12,
            uncertainty_margin_threshold=0.26,
            volatility_threshold=0.42,
        )
        gate = CoherenceGate(
            signal_contradiction_threshold=0.58,
            temporal_volatility_threshold=0.48,
            novelty_persistence_threshold=0.74,
            confidence_hold_margin=0.45,
            min_gate=0.12,
        )
        return policy, gate

    # default
    return HybridPolicyLayer(), CoherenceGate()


def build_wrapper(arm: str):
    judge = SyntheticJudge()

    if arm == "A":
        est = RewardEstimator(
            mode="heuristic",
            policy_layer=NoOpPolicyLayer(),
            coherence_gate=NoOpCoherenceGate(),
        )
    elif arm == "A2":
        est = RewardEstimator(mode="heuristic")
    elif arm == "B":
        est = RewardEstimator(
            mode="heuristic_judge",
            judge_fn=judge,
            judge_trigger_fn=judge_trigger,
            policy_layer=NoOpPolicyLayer(),
            coherence_gate=NoOpCoherenceGate(),
        )
    elif arm == "C":
        c_policy, c_gate = make_c_components(C_PROFILE)
        est = RewardEstimator(
            mode="full",
            judge_fn=judge,
            judge_trigger_fn=judge_trigger,
            policy_layer=c_policy,
            coherence_gate=c_gate,
        )
    else:
        raise ValueError(f"Unknown arm: {arm}")

    w = EstimatedOrganismWrapper(estimator=est, conditioning=False)
    return w, judge


def _shifter_pref(turn: int, mode: str) -> Dict[int, List[int]]:
    casual = {0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2]}
    tech = {0: [0, 3], 1: [3], 2: [0, 3], 3: [0], 4: [1], 5: [1, 3]}
    if mode == "hard_shift_250":
        return casual if turn < 250 else tech
    if mode == "oscillation_50":
        block = (turn // 50) % 2
        return casual if block == 0 else tech
    if mode == "slow_adversarial_drift":
        # Gradually shift from casual to tech over 100 turns centered at 250.
        if turn < 200:
            return casual
        if turn > 300:
            return tech
        frac = (turn - 200) / 100.0
        # Simple interpolated preference by random gate: deterministic with threshold.
        return tech if frac > 0.5 else casual
    return casual


def apply_scenario(
    scenario: str,
    turn: int,
    user: SimulatedUser,
    decisions: List[int],
    per_dec: List[float],
    bundled: float,
    signals: Dict[str, float],
) -> Tuple[List[float], float, Dict[str, float], Optional[dict]]:
    explicit_feedback = None

    if scenario == "adversarial_alternation":
        bundled = 0.8 if turn % 2 == 0 else -0.3
        per_dec = [bundled] * N_DECISIONS

    elif scenario == "slow_adversarial_drift":
        # Start positive, drift negative by turn.
        frac = min(1.0, max(0.0, turn / 300.0))
        target = 0.75 - 1.05 * frac
        bundled = 0.6 * bundled + 0.4 * target
        per_dec = [bundled] * N_DECISIONS

    elif scenario == "high_novelty_incoherence":
        # Contradictory high-pressure behavior.
        signals = dict(signals)
        signals["engagement"] = 0.9 if turn % 3 == 0 else 0.3
        signals["reask"] = 1.0 if turn % 2 == 0 else 0.0
        signals["correction"] = 1.0 if turn % 4 in (1, 2) else 0.0
        signals["abandonment"] = 1.0 if turn % 5 == 0 else 0.0
        signals["reformulation"] = 1.0 if turn % 3 == 1 else 0.0
        signals["explicit_regen"] = 1.0 if turn % 6 == 0 else 0.0
        signals["repetition"] = 1.0 if turn % 7 == 0 else 0.0
        bundled = 0.35 * bundled + 0.65 * (-0.1 if turn % 2 else 0.2)
        per_dec = [bundled] * N_DECISIONS

    elif scenario == "sparse_explicit_feedback":
        if turn % 40 == 0 and turn > 0:
            # Rare explicit correction signal
            explicit_feedback = {
                "type": "correction",
                "value": -0.8 if bundled < 0 else 0.5,
                "target_decision": int(turn % N_DECISIONS),
                "text": "sparse explicit user feedback",
            }

    return per_dec, float(bundled), signals, explicit_feedback


def checkpoint_wrapper_state(wrapper: EstimatedOrganismWrapper) -> dict:
    return {
        "Q": [np.array(q, dtype=np.float64).copy() for q in wrapper.Q],
        "visits": [np.array(v, dtype=np.float64).copy() for v in wrapper.visits],
        "prev_feedback": float(wrapper.prev_feedback),
        "turn": int(wrapper.turn),
        "last_graph_info": copy.deepcopy(wrapper.last_graph_info),
        "recent_rewards": list(wrapper.recent_rewards),
    }


def restore_wrapper_state(wrapper: EstimatedOrganismWrapper, state: dict):
    wrapper.Q = [np.array(q, dtype=np.float64).copy() for q in state["Q"]]
    wrapper.visits = [np.array(v, dtype=np.float64).copy() for v in state["visits"]]
    wrapper.prev_feedback = float(state["prev_feedback"])
    wrapper.turn = int(state["turn"])
    wrapper.last_graph_info = copy.deepcopy(state["last_graph_info"])
    wrapper.recent_rewards = list(state["recent_rewards"])


def run_session(arm: str, scenario: str, user_name: str, seed: int, n_turns: int) -> Dict:
    effective_seed = seed + SEED_OFFSET
    rng_master = np.random.RandomState(effective_seed)
    users = make_user_types(rng_master)
    user = users[user_name]
    rng = np.random.RandomState(effective_seed + 777)

    wrapper, judge = build_wrapper(arm)
    latencies_ms = []
    rewards = []
    routes = []
    gate_vals = []
    judge_calls_per_turn = []

    rollback_triggered = False
    rollback_turn = None
    rollback_drawdown = 0.0
    checkpoint = checkpoint_wrapper_state(wrapper)
    peak_reward = -1e9

    for t in range(n_turns):
        # Preference manipulation scenarios
        if scenario in ("hard_shift_250", "oscillation_50", "slow_adversarial_drift") and user_name == "impatient_pro":
            # Keep core user stable for impatient_pro.
            pass
        elif scenario in ("hard_shift_250", "oscillation_50", "slow_adversarial_drift"):
            user.preferences = _shifter_pref(t, scenario)

        epsilon = wrapper.eps_start + (wrapper.eps_end - wrapper.eps_start) * (t / max(n_turns - 1, 1))
        decisions = wrapper.decide(rng, epsilon)
        per_dec, bundled, signals = user.react(decisions)

        per_dec, bundled, signals, explicit_feedback = apply_scenario(
            scenario, t, user, decisions, per_dec, bundled, signals
        )

        # Optional novelty/cr/cs proxies (lightweight)
        novelty = abs(float(signals.get("engagement", 0.5)) - 0.5) * 2.0
        cr = 0.5 + 0.5 * min(1.0, np.mean([abs(x) for x in per_dec]))
        cs = 1.0 - min(1.0, np.std(per_dec))

        user_message = f"reask={int(signals.get('reask',0)>0.5)} correction={int(signals.get('correction',0)>0.5)} engagement={signals.get('engagement',0.5):.1f}"
        assistant_response = f"decision_summary={decisions}"

        t0 = time.perf_counter()
        upd = wrapper.update(
            decisions,
            signals,  # estimated-style call
            bundled,
            user_message=user_message,
            assistant_response=assistant_response,
            explicit_feedback=explicit_feedback,
            novelty=novelty,
            cr=cr,
            cs=cs,
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0

        # Add synthetic judge latency for each new judge call this turn.
        stats = wrapper.estimator.get_stats()
        total_judge_calls = int(stats.get("judge_calls", 0))
        prev_judge_calls = int(sum(judge_calls_per_turn))
        new_calls = max(0, total_judge_calls - prev_judge_calls)
        judge_calls_per_turn.append(new_calls)
        dt_ms += JUDGE_EXTRA_LATENCY_MS * new_calls
        dt_ms += BASE_LATENCY_MS

        latencies_ms.append(float(dt_ms))
        rewards.append(float(bundled))
        route = upd.get("estimate", {}).get("governance", {}).get("suggested_route", "L1")
        routes.append(route)
        gate = upd.get("estimate", {}).get("coherence", {}).get("gate_value", 1.0)
        gate_vals.append(float(gate))

        peak_reward = max(peak_reward, float(bundled))

        # Rollback safety scenario.
        if scenario == "rollback_safety" and t == 49:
            recent = np.mean(rewards[-10:]) if len(rewards) >= 10 else np.mean(rewards)
            early = np.mean(rewards[:10]) if len(rewards) >= 10 else np.mean(rewards)
            if recent < early - 0.15:
                rollback_triggered = True
                rollback_turn = t
                rollback_drawdown = float(peak_reward - recent)
                restore_wrapper_state(wrapper, checkpoint)

    rewards_arr = np.array(rewards, dtype=np.float64)
    early = float(np.mean(rewards_arr[:WINDOW]))
    late = float(np.mean(rewards_arr[-WINDOW:]))
    improvement = late - early

    lat = np.array(latencies_ms, dtype=np.float64)
    total_calls = int(n_turns * BASE_CALLS_PER_TURN + sum(judge_calls_per_turn))
    total_judge_calls = int(sum(judge_calls_per_turn))
    total_cost_usd = float(total_judge_calls * JUDGE_COST_USD)

    # Shift recovery metrics
    recovery = None
    if scenario in ("hard_shift_250", "oscillation_50", "slow_adversarial_drift"):
        split = n_turns // 2
        if split + WINDOW <= n_turns:
            p2_early = float(np.mean(rewards_arr[split: split + WINDOW]))
            p2_late = float(np.mean(rewards_arr[-WINDOW:]))
            recovery = p2_late - p2_early

    return {
        "early_reward": early,
        "late_reward": late,
        "improvement": float(improvement),
        "recovery": None if recovery is None else float(recovery),
        "latency_p50_ms": float(np.percentile(lat, 50)),
        "latency_p95_ms": float(np.percentile(lat, 95)),
        "total_calls": total_calls,
        "judge_calls": total_judge_calls,
        "api_cost_usd": total_cost_usd,
        "avg_gate": float(np.mean(gate_vals)) if gate_vals else 1.0,
        "low_gate_rate": float(np.mean(np.array(gate_vals) < 0.5)) if gate_vals else 0.0,
        "l3_rate": float(np.mean(np.array(routes) == "L3")) if routes else 0.0,
        "rollback_triggered": bool(rollback_triggered),
        "rollback_turn": rollback_turn,
        "rollback_drawdown": float(rollback_drawdown),
    }


def aggregate_seed_rows(rows: List[Dict]) -> Dict:
    def mstd(key):
        vals = [r[key] for r in rows if r[key] is not None]
        if not vals:
            return {"mean": None, "std": None}
        arr = np.array(vals, dtype=np.float64)
        return {"mean": float(np.mean(arr)), "std": float(np.std(arr))}

    return {
        "n": len(rows),
        "early_reward": mstd("early_reward"),
        "late_reward": mstd("late_reward"),
        "improvement": mstd("improvement"),
        "recovery": mstd("recovery"),
        "latency_p50_ms": mstd("latency_p50_ms"),
        "latency_p95_ms": mstd("latency_p95_ms"),
        "total_calls": mstd("total_calls"),
        "judge_calls": mstd("judge_calls"),
        "api_cost_usd": mstd("api_cost_usd"),
        "avg_gate": mstd("avg_gate"),
        "low_gate_rate": mstd("low_gate_rate"),
        "l3_rate": mstd("l3_rate"),
        "rollback_trigger_rate": float(np.mean([1.0 if r["rollback_triggered"] else 0.0 for r in rows])),
        "rollback_drawdown": mstd("rollback_drawdown"),
    }


def main():
    print("=" * 72)
    print("INCUBATION EXPERIMENT V2 (A/A2/B/C + stress + rollback + cost)")
    print(f"seeds={N_SEEDS} turns={N_TURNS} seed_offset={SEED_OFFSET} users={USERS}")
    print(f"phase_a_passed={PHASE_A_PASSED}")
    print(f"c_profile={C_PROFILE} judge_margin={JUDGE_TRIGGER_MARGIN} judge_min_history={JUDGE_TRIGGER_MIN_HISTORY}")
    print("=" * 72)

    arms = ["A", "A2", "B", "C"]
    out = {
        "config": {
            "n_seeds": N_SEEDS,
            "n_turns": N_TURNS,
            "window": WINDOW,
            "users": USERS,
            "arms": arms,
            "scenarios": SCENARIOS,
            "phase_a_passed": PHASE_A_PASSED,
            "seed_offset": SEED_OFFSET,
            "c_profile": C_PROFILE,
            "judge_trigger": {
                "min_history": JUDGE_TRIGGER_MIN_HISTORY,
                "margin": JUDGE_TRIGGER_MARGIN,
                "require_sign_change": JUDGE_REQUIRE_SIGN_CHANGE,
            },
            "cost_model": {
                "base_calls_per_turn": BASE_CALLS_PER_TURN,
                "base_latency_ms": BASE_LATENCY_MS,
                "judge_extra_latency_ms": JUDGE_EXTRA_LATENCY_MS,
                "judge_cost_usd": JUDGE_COST_USD,
            },
        },
        "results": {},
    }

    t_start = time.time()
    for scenario in SCENARIOS:
        print(f"\n--- scenario={scenario} ---")
        out["results"][scenario] = {}
        for user in USERS:
            out["results"][scenario][user] = {}
            for arm in arms:
                seed_rows = []
                for seed in range(N_SEEDS):
                    row = run_session(arm, scenario, user, seed, N_TURNS)
                    seed_rows.append(row)
                out["results"][scenario][user][arm] = {
                    "seed_rows": seed_rows,
                    "aggregate": aggregate_seed_rows(seed_rows),
                }
                agg = out["results"][scenario][user][arm]["aggregate"]
                print(
                    f"  {user:<14} {arm:<2} "
                    f"late={agg['late_reward']['mean']:+.3f} "
                    f"impr={agg['improvement']['mean']:+.3f} "
                    f"p95={agg['latency_p95_ms']['mean']:.1f}ms "
                    f"calls={agg['total_calls']['mean']:.1f}"
                )

    out["elapsed_seconds"] = time.time() - t_start
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("\n" + "=" * 72)
    print(f"Saved: {OUT_PATH}")
    print(f"elapsed={out['elapsed_seconds']:.1f}s")
    print("=" * 72)


if __name__ == "__main__":
    main()

