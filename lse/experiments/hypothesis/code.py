"""
Warm-Start Fork + Coupling Fingerprints (self-contained)
========================================================

This module runs two experiments:
  1) Fork strategy comparison: hard vs warm vs fresh
  2) Fingerprint routing accuracy: can coupling fingerprints identify domain?

Design notes:
  - No hidden dependencies on removed modules.
  - Configurable via environment variables.
  - Saves machine-readable JSON output for audit/replication.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organism_wrapper import (  # noqa: E402
    DECISION_NAMES,
    DECISION_SIZES,
    N_DECISIONS,
    OrganismWrapper,
    make_user_types,
)

N_SEEDS = int(os.getenv("HYP_FORK_SEEDS", "20"))
N_PARENT = int(os.getenv("HYP_FORK_PARENT_TURNS", "500"))
N_CHILD = int(os.getenv("HYP_FORK_CHILD_TURNS", "300"))
N_TEST = int(os.getenv("HYP_FORK_TEST_TURNS", "100"))
SEED_OFFSET = int(os.getenv("HYP_FORK_SEED_OFFSET", "0"))
OUT_PATH = Path(
    os.getenv(
        "HYP_FORK_OUT",
        str(Path(__file__).resolve().parent / "warmstart_fingerprint_results.json"),
    )
)


@dataclass
class VariantSnapshot:
    q_tables: List[np.ndarray]
    visit_counts: List[np.ndarray]
    settled_dims: List[int]


def replay_sessions(wrapper: OrganismWrapper, user, n_turns: int, seed: int):
    rng = np.random.RandomState(seed)
    user.rng = np.random.RandomState(seed + 1000)
    metrics = []
    for t in range(n_turns):
        frac = t / max(1, n_turns - 1)
        eps = 0.4 + (0.05 - 0.4) * frac
        decisions = wrapper.decide(rng, eps)
        per_decision, bundled, signals = user.react(decisions)
        graph_info = wrapper.update(decisions, per_decision, bundled, signals)
        policy = wrapper.get_policy_report() if hasattr(wrapper, "get_policy_report") else {}
        avg_margin = float(policy.get("avg_margin", 0.0))
        metrics.append(
            {
                "turn": t,
                "bundled_reward": float(bundled),
                "margins": [d.get("margin", 0.0) for d in policy.get("per_decision", [])],
                "avg_margin": avg_margin,
                "stability": float(graph_info.get("stability", 0.0)),
            }
        )
    return metrics


def snapshot_variant(wrapper: OrganismWrapper) -> VariantSnapshot:
    settled = []
    # Settled if average state-wise margin > 0.5
    for i in range(N_DECISIONS):
        table = np.array(wrapper.Q[i], dtype=np.float64)
        if table.ndim == 3:
            table = np.mean(table, axis=1)
        margins = []
        for s in range(table.shape[0]):
            row = np.asarray(table[s], dtype=np.float64)
            if len(row) < 2:
                margins.append(0.0)
            else:
                sr = np.sort(row)
                margins.append(float(sr[-1] - sr[-2]))
        if float(np.mean(margins)) > 0.5:
            settled.append(i)
    return VariantSnapshot(
        q_tables=[np.array(q, dtype=np.float64).copy() for q in wrapper.Q],
        visit_counts=[np.array(v, dtype=np.float64).copy() for v in wrapper.visits],
        settled_dims=settled,
    )


def fork_hard_inherit(parent_snapshot: VariantSnapshot) -> OrganismWrapper:
    """
    Hard inheritance:
    - copy parent Q and visit counts
    - for settled dimensions, amplify inherited visits (harder to override)
    """
    child = OrganismWrapper(feedback_mode="factored", conditioning=False)
    for i in range(N_DECISIONS):
        child.Q[i] = parent_snapshot.q_tables[i].copy()
        child.visits[i] = parent_snapshot.visit_counts[i].copy()
        if i in parent_snapshot.settled_dims:
            child.visits[i] = child.visits[i] * 2.0
    return child


# ═══════════════════════════════════════════════════════════════
# 1. WARM-START FORK (parent values, zero visits)
# ═══════════════════════════════════════════════════════════════

def fork_warm_start(parent_snapshot: VariantSnapshot, child_id: str) -> OrganismWrapper:
    """
    Create a child initialized with parent's Q-values but ZERO visit counts.
    
    This gives the child:
      - A reasonable starting point (parent's learned values)
      - Full freedom to diverge (no visit-count inertia)
      - Fast convergence on dimensions that match the parent
      - Fast re-learning on dimensions that differ
    
    Contrast with hard inheritance, which keeps visit inertia.
    """
    child = OrganismWrapper(feedback_mode='factored', conditioning=False)
    
    for i in range(N_DECISIONS):
        child.Q[i] = parent_snapshot.q_tables[i].copy()
        # Zero visits = full learning rate on every (state, action) pair
        child.visits[i] = np.zeros_like(parent_snapshot.visit_counts[i])
    
    _ = child_id
    return child


def compute_coupling_matrix(wrapper: OrganismWrapper) -> np.ndarray:
    """
    Coupling matrix from cosine similarity between flattened table vectors.
    """
    flat = []
    max_len = 0
    for i in range(N_DECISIONS):
        q = np.asarray(wrapper.Q[i], dtype=np.float64)
        if q.ndim == 3:
            q = np.mean(q, axis=1)
        f = q.flatten()
        flat.append(f)
        max_len = max(max_len, len(f))

    padded = []
    for f in flat:
        p = np.zeros(max_len, dtype=np.float64)
        p[: len(f)] = f
        padded.append(p)

    n = len(padded)
    m = np.zeros((n, n), dtype=np.float64)
    for i in range(n):
        for j in range(n):
            ni = float(np.linalg.norm(padded[i]))
            nj = float(np.linalg.norm(padded[j]))
            if ni > 1e-12 and nj > 1e-12:
                m[i, j] = float(np.dot(padded[i], padded[j]) / (ni * nj))
    return m


# ═══════════════════════════════════════════════════════════════
# 2. COUPLING FINGERPRINT
# ═══════════════════════════════════════════════════════════════

class CouplingFingerprint:
    """
    A variant's structural identity: how its decision dimensions
    relate to each other.
    
    The fingerprint is the upper triangle of the coupling matrix
    (15 values for 6 dimensions) plus the eigenvalue spectrum.
    
    Used for:
      - Domain detection (does current session match this child?)
      - Identity monitoring (has the variant's structure changed?)
      - Transfer decisions (which structural patterns generalize?)
    """
    
    def __init__(self, wrapper: OrganismWrapper, variant_id: str = ''):
        self.variant_id = variant_id
        self.coupling_matrix = compute_coupling_matrix(wrapper)
        
        # Upper triangle as flat vector (the fingerprint)
        n = self.coupling_matrix.shape[0]
        self.flat = []
        self.pair_labels = []
        for i in range(n):
            for j in range(i + 1, n):
                self.flat.append(float(self.coupling_matrix[i, j]))
                self.pair_labels.append(f"{DECISION_NAMES[i]}-{DECISION_NAMES[j]}")
        self.flat = np.array(self.flat)
        
        # Eigenvalue spectrum
        self.eigenvalues = np.sort(np.linalg.eigvalsh(self.coupling_matrix))[::-1]
    
    def distance_to(self, other: 'CouplingFingerprint') -> float:
        """L2 distance between fingerprints."""
        return float(np.linalg.norm(self.flat - other.flat))
    
    def cosine_similarity_to(self, other: 'CouplingFingerprint') -> float:
        """Cosine similarity between fingerprints."""
        norm_a = np.linalg.norm(self.flat)
        norm_b = np.linalg.norm(other.flat)
        if norm_a < 1e-12 or norm_b < 1e-12:
            return 0.0
        return float(np.dot(self.flat, other.flat) / (norm_a * norm_b))
    
    def top_pairs(self, n: int = 3) -> List[Tuple[str, float]]:
        """Return the n strongest coupling pairs."""
        indices = np.argsort(np.abs(self.flat))[::-1]
        return [(self.pair_labels[i], self.flat[i]) for i in indices[:n]]
    
    def to_dict(self) -> dict:
        return {
            'variant_id': self.variant_id,
            'coupling_matrix': self.coupling_matrix.tolist(),
            'flat_fingerprint': self.flat.tolist(),
            'pair_labels': self.pair_labels,
            'eigenvalues': self.eigenvalues.tolist(),
            'top_pairs': [(l, float(v)) for l, v in self.top_pairs(5)],
        }


class OnlineFingerprint:
    """
    Estimate coupling fingerprint from a rolling window of recent turns.
    
    Used during active serving to detect domain shifts without waiting
    for a full session to complete. Compares the in-progress fingerprint
    against stored variant fingerprints to suggest routing.
    """
    
    def __init__(self, window: int = 30):
        self.window = window
        self.q_history = []  # list of Q-table snapshots per turn
    
    def update(self, wrapper: OrganismWrapper):
        """Capture current Q-table state."""
        snapshot = []
        for i in range(N_DECISIONS):
            q = np.array(wrapper.Q[i], dtype=np.float64)
            if q.ndim == 3:
                q = np.mean(q, axis=1)
            snapshot.append(q.flatten())
        self.q_history.append(snapshot)
        if len(self.q_history) > self.window:
            self.q_history = self.q_history[-self.window:]
    
    def current_fingerprint(self) -> CouplingFingerprint:
        """Compute fingerprint from rolling-window mean state."""
        if not self.q_history:
            # Return zero fingerprint
            dummy = OrganismWrapper(feedback_mode='factored', conditioning=False)
            return CouplingFingerprint(dummy, 'empty')
        
        # Use rolling mean across the window (true online smoothing)
        latest = []
        n_hist = len(self.q_history)
        for i in range(N_DECISIONS):
            rows = [self.q_history[t][i] for t in range(n_hist)]
            latest.append(np.mean(np.asarray(rows, dtype=np.float64), axis=0))
        max_len = max(len(f) for f in latest)
        padded = []
        for f in latest:
            p = np.zeros(max_len)
            p[:len(f)] = f
            padded.append(p)
        
        n = len(padded)
        coupling = np.zeros((n, n))
        for i in range(n):
            for j in range(n):
                ni = np.linalg.norm(padded[i])
                nj = np.linalg.norm(padded[j])
                if ni > 1e-12 and nj > 1e-12:
                    coupling[i, j] = float(np.dot(padded[i], padded[j]) / (ni * nj))
        
        # Wrap in a fingerprint-like object
        fp = CouplingFingerprint.__new__(CouplingFingerprint)
        fp.variant_id = 'online'
        fp.coupling_matrix = coupling
        fp.flat = []
        fp.pair_labels = []
        for i in range(n):
            for j in range(i + 1, n):
                fp.flat.append(float(coupling[i, j]))
                fp.pair_labels.append(f"{DECISION_NAMES[i]}-{DECISION_NAMES[j]}")
        fp.flat = np.array(fp.flat)
        fp.eigenvalues = np.sort(np.linalg.eigvalsh(coupling))[::-1]
        return fp


# ═══════════════════════════════════════════════════════════════
# 3. EXPERIMENTS
# ═══════════════════════════════════════════════════════════════

def experiment_1_fork_comparison(n_seeds: int = 20):
    """
    Compare three fork strategies:
      A) Hard inheritance (locked settled, free open)
      B) Warm start (parent values, zero visits)
      C) Fresh start (zero everything)
    
    Hypothesis: B beats A on domain AND beats C on convergence speed.
    """
    print("=" * 70)
    print("EXPERIMENT 1: Fork Strategy Comparison")
    print(f"Seeds: {n_seeds}")
    print("=" * 70)
    
    N_PARENT = 500
    N_CHILD = 300
    
    results = {
        'hard': {'domain': [], 'general': [], 'convergence_turn': []},
        'warm': {'domain': [], 'general': [], 'convergence_turn': []},
        'fresh': {'domain': [], 'general': [], 'convergence_turn': []},
    }
    
    for seed in range(n_seeds):
        run_seed = seed + SEED_OFFSET
        rng = np.random.RandomState(run_seed)
        users = make_user_types(rng)
        
        # Train parent on tech_expert
        parent = OrganismWrapper(feedback_mode='factored', conditioning=False)
        replay_sessions(parent, users['tech_expert'], N_PARENT, run_seed)
        parent_snap = snapshot_variant(parent)
        
        # Domain user = explorer, General user = tech_expert
        for arm_name, fork_fn in [
            ('hard', lambda: fork_hard_inherit(parent_snap)),
            ('warm', lambda: fork_warm_start(parent_snap, 'warm')),
            ('fresh', lambda: OrganismWrapper(feedback_mode='factored', conditioning=False)),
        ]:
            # Domain test
            child_d = fork_fn()
            d_metrics = replay_sessions(child_d, users['explorer'], N_CHILD, run_seed + 1000)
            late_d = float(np.mean([m['bundled_reward'] for m in d_metrics[-50:]]))
            results[arm_name]['domain'].append(late_d)
            
            # Convergence speed: turn when avg margin first exceeds 0.3 sustained
            conv_turn = N_CHILD
            for t in range(N_CHILD - 20):
                margins = [np.mean(d_metrics[t2]['margins']) for t2 in range(t, t + 20)]
                if np.mean(margins) > 0.3:
                    conv_turn = t
                    break
            results[arm_name]['convergence_turn'].append(conv_turn)
            
            # General test (non-domain retention)
            child_g = fork_fn()
            g_metrics = replay_sessions(child_g, users['tech_expert'], N_CHILD, run_seed + 2000)
            late_g = float(np.mean([m['bundled_reward'] for m in g_metrics[-50:]]))
            results[arm_name]['general'].append(late_g)
        
        if (seed + 1) % 5 == 0:
            print(f"  Completed seed {seed + 1}/{n_seeds}")
    
    # Report
    print(f"\n{'='*70}")
    print("RESULTS")
    print(f"{'='*70}")
    
    for arm in ['hard', 'warm', 'fresh']:
        d = np.array(results[arm]['domain'])
        g = np.array(results[arm]['general'])
        c = np.array(results[arm]['convergence_turn'])
        print(f"\n  {arm}:")
        print(f"    Domain:  {np.mean(d):+.3f} +/- {np.std(d):.3f}")
        print(f"    General: {np.mean(g):+.3f} +/- {np.std(g):.3f}")
        print(f"    Convergence turn: {np.mean(c):.0f} +/- {np.std(c):.0f}")
    
    # Statistical comparisons
    print(f"\n  PAIRWISE (domain):")
    warm_d = np.array(results['warm']['domain'])
    hard_d = np.array(results['hard']['domain'])
    fresh_d = np.array(results['fresh']['domain'])
    
    print(f"    warm vs hard:  diff={np.mean(warm_d - hard_d):+.4f}")
    print(f"    warm vs fresh: diff={np.mean(warm_d - fresh_d):+.4f}")
    print(f"    hard vs fresh: diff={np.mean(hard_d - fresh_d):+.4f}")
    
    # Convergence speed
    print(f"\n  CONVERGENCE SPEED (turns to margin > 0.3):")
    warm_c = np.array(results['warm']['convergence_turn'])
    hard_c = np.array(results['hard']['convergence_turn'])
    fresh_c = np.array(results['fresh']['convergence_turn'])
    
    print(f"    warm vs fresh: diff={np.mean(warm_c - fresh_c):+.1f} turns")
    
    return results


def experiment_2_fingerprint_routing(n_seeds: int = 20):
    """
    Test whether coupling fingerprints can identify which domain
    a session belongs to.
    
    Train children for two domains (explorer, casual_learner).
    Then present unlabeled sessions and check if fingerprint distance
    correctly routes to the right child.
    """
    print(f"\n{'='*70}")
    print("EXPERIMENT 2: Coupling Fingerprint Routing Accuracy")
    print(f"Seeds: {n_seeds}")
    print(f"{'='*70}")
    
    N_PARENT = 500
    N_CHILD = 300
    N_TEST = 100
    
    correct_routes = 0
    total_routes = 0
    fingerprint_distances = {'correct': [], 'incorrect': []}
    
    for seed in range(n_seeds):
        run_seed = seed + SEED_OFFSET
        rng = np.random.RandomState(run_seed)
        users = make_user_types(rng)
        
        # Train parent
        parent = OrganismWrapper(feedback_mode='factored', conditioning=False)
        replay_sessions(parent, users['tech_expert'], N_PARENT, run_seed)
        parent_snap = snapshot_variant(parent)
        parent_fp = CouplingFingerprint(parent, 'parent')
        
        # Train child A for explorer domain
        child_a = fork_warm_start(parent_snap, 'explorer_child')
        replay_sessions(child_a, users['explorer'], N_CHILD, run_seed + 1000)
        fp_a = CouplingFingerprint(child_a, 'explorer_child')
        
        # Train child B for casual_learner domain
        child_b = fork_warm_start(parent_snap, 'casual_child')
        replay_sessions(child_b, users['casual_learner'], N_CHILD, run_seed + 2000)
        fp_b = CouplingFingerprint(child_b, 'casual_child')
        
        # Test sessions: present explorer and casual_learner sessions,
        # see if fingerprint distance correctly identifies the domain
        for domain_name, true_child_fp, test_user_key in [
            ('explorer', fp_a, 'explorer'),
            ('casual_learner', fp_b, 'casual_learner'),
        ]:
            # Run a short test session with a fresh child (warm-started)
            test_child = fork_warm_start(parent_snap, 'test')
            test_users = make_user_types(np.random.RandomState(run_seed + 5000))
            replay_sessions(test_child, test_users[test_user_key], N_TEST, run_seed + 3000)
            test_fp = CouplingFingerprint(test_child, 'test')
            
            # Route by closest fingerprint
            dist_a = test_fp.distance_to(fp_a)
            dist_b = test_fp.distance_to(fp_b)
            
            if domain_name == 'explorer':
                correct = dist_a < dist_b
            else:
                correct = dist_b < dist_a
            
            if correct:
                correct_routes += 1
                fingerprint_distances['correct'].append(min(dist_a, dist_b))
            else:
                fingerprint_distances['incorrect'].append(min(dist_a, dist_b))
            total_routes += 1
        
        if (seed + 1) % 5 == 0:
            print(f"  Completed seed {seed + 1}/{n_seeds}")
    
    accuracy = correct_routes / max(total_routes, 1)
    
    print(f"\n  RESULTS:")
    print(f"    Routing accuracy: {accuracy:.0%} ({correct_routes}/{total_routes})")
    print(f"    Correct-route distance: {np.mean(fingerprint_distances['correct']):.3f} +/- "
          f"{np.std(fingerprint_distances['correct']):.3f}")
    if fingerprint_distances['incorrect']:
        print(f"    Incorrect-route distance: {np.mean(fingerprint_distances['incorrect']):.3f} +/- "
              f"{np.std(fingerprint_distances['incorrect']):.3f}")
    else:
        print(f"    No incorrect routes to analyze")
    
    print(f"    Routing gate (>=80%): {'PASS' if accuracy >= 0.8 else 'FAIL'}")
    
    # Show fingerprint structure for one seed
    print(f"\n  FINGERPRINT STRUCTURE (seed 0):")
    rng = np.random.RandomState(0)
    users = make_user_types(rng)
    parent = OrganismWrapper(feedback_mode='factored', conditioning=False)
    replay_sessions(parent, users['tech_expert'], N_PARENT, 0)
    parent_snap = snapshot_variant(parent)
    
    child_exp = fork_warm_start(parent_snap, 'explorer')
    replay_sessions(child_exp, users['explorer'], N_CHILD, 1000)
    
    child_cas = fork_warm_start(parent_snap, 'casual')
    replay_sessions(child_cas, users['casual_learner'], N_CHILD, 2000)
    
    fp_parent = CouplingFingerprint(parent, 'parent')
    fp_exp = CouplingFingerprint(child_exp, 'explorer')
    fp_cas = CouplingFingerprint(child_cas, 'casual')
    
    print(f"\n    Parent top pairs:   {fp_parent.top_pairs(3)}")
    print(f"    Explorer top pairs: {fp_exp.top_pairs(3)}")
    print(f"    Casual top pairs:   {fp_cas.top_pairs(3)}")
    
    print(f"\n    Distances:")
    print(f"      Parent <-> Explorer: {fp_parent.distance_to(fp_exp):.3f}")
    print(f"      Parent <-> Casual:   {fp_parent.distance_to(fp_cas):.3f}")
    print(f"      Explorer <-> Casual: {fp_exp.distance_to(fp_cas):.3f}")
    
    print(f"\n    Eigenvalue spectra:")
    print(f"      Parent:   {[f'{v:.2f}' for v in fp_parent.eigenvalues[:4]]}")
    print(f"      Explorer: {[f'{v:.2f}' for v in fp_exp.eigenvalues[:4]]}")
    print(f"      Casual:   {[f'{v:.2f}' for v in fp_cas.eigenvalues[:4]]}")
    
    return {
        'accuracy': accuracy,
        'correct_routes': correct_routes,
        'total_routes': total_routes,
    }


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    print("=" * 70)
    print("WARM-START FORK + COUPLING FINGERPRINT EXPERIMENTS")
    print("=" * 70)
    
    exp1 = experiment_1_fork_comparison(n_seeds=N_SEEDS)
    exp2 = experiment_2_fingerprint_routing(n_seeds=N_SEEDS)
    
    print(f"\n{'='*70}")
    print("OVERALL SUMMARY")
    print(f"{'='*70}")
    
    # Exp 1 verdict
    warm_d = np.mean(exp1['warm']['domain'])
    hard_d = np.mean(exp1['hard']['domain'])
    fresh_d = np.mean(exp1['fresh']['domain'])
    warm_c = np.mean(exp1['warm']['convergence_turn'])
    fresh_c = np.mean(exp1['fresh']['convergence_turn'])
    
    print(f"\n  Fork strategy:")
    print(f"    Warm-start domain reward: {warm_d:+.3f}")
    print(f"    Hard inherit domain:      {hard_d:+.3f}")
    print(f"    Fresh start domain:       {fresh_d:+.3f}")
    print(f"    Warm convergence speed:   {warm_c:.0f} turns")
    print(f"    Fresh convergence speed:  {fresh_c:.0f} turns")
    
    if warm_d > hard_d and warm_c < fresh_c:
        print(f"    VERDICT: Warm-start is the best fork strategy")
    elif warm_d > hard_d:
        print(f"    VERDICT: Warm-start beats hard, but not faster than fresh")
    else:
        print(f"    VERDICT: Warm-start does not beat hard inheritance")
    
    # Exp 2 verdict
    print(f"\n  Fingerprint routing:")
    print(f"    Accuracy: {exp2['accuracy']:.0%}")
    if exp2['accuracy'] >= 0.8:
        print(f"    VERDICT: Coupling fingerprints are viable routing signals")
    else:
        print(f"    VERDICT: Coupling fingerprints need improvement for routing")
    
    # Recommendation
    print(f"\n  RECOMMENDATION:")
    print(f"    1. Use warm-start fork for all children (drop hard locking)")
    print(f"    2. Store coupling fingerprint per variant")
    if exp2['accuracy'] >= 0.8:
        print(f"    3. Use fingerprint distance as primary routing signal")
    else:
        print(f"    3. Use fingerprint as diagnostic, not routing (accuracy too low)")
    print(f"    4. The coupling matrix IS the domain identity - track it over time")

    out = {
        "config": {
            "n_seeds": N_SEEDS,
            "n_parent": N_PARENT,
            "n_child": N_CHILD,
            "n_test": N_TEST,
            "seed_offset": SEED_OFFSET,
        },
        "experiment_1": exp1,
        "experiment_2": exp2,
        "summary": {
            "warm_domain_mean": float(warm_d),
            "hard_domain_mean": float(hard_d),
            "fresh_domain_mean": float(fresh_d),
            "warm_convergence_mean": float(warm_c),
            "fresh_convergence_mean": float(fresh_c),
            "routing_accuracy": float(exp2["accuracy"]),
        },
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved results: {OUT_PATH}")


if __name__ == '__main__':
    main()