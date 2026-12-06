"""
PHASE 1: Signal Discovery Experiment
======================================
Captures signals we have NEVER measured from the organism wrapper.
Does NOT re-test residue or trace (already validated).
 
Signals captured per turn:
  - Decision margins (all 6 tables)
  - Row entropy of Q-values (all 6 tables, current state)
  - Pre-decision softmax distributions (all 6 tables)
  - Per-decision residue (regret: best Q - selected Q)
  - Post-update deformation (how much Q changed after feedback)
 
Cross-table signals (computed from per-table signals):
  - Margin vector (6-d) per turn
  - Residue vector (6-d) per turn
  - Entropy vector (6-d) per turn
 
Convergence snapshots (every SNAPSHOT_INTERVAL turns):
  - Argmax action per table per state
  - Margin per table per state
  - Row entropy per table per state
  - Visit counts per table
 
Run config:
  - 4 user types (no shifter - that's a separate test)
  - 40 seeds per user
  - 500 turns per session
  - All signals logged, nothing discarded
 
NO CHERRY-PICKING: every seed is saved, every user is reported.
"""
 
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organism_wrapper import (
    OrganismWrapper, make_user_types,
    DECISION_SIZES, N_DECISIONS, DECISION_NAMES,
)
 
# ═══════════════════════════════════════════════════════════════
# CONFIG
# ═══════════════════════════════════════════════════════════════
 
N_SEEDS = 40
N_TURNS = 500
SNAPSHOT_INTERVAL = 50  # convergence snapshot every N turns
TEST_USERS = ['tech_expert', 'casual_learner', 'explorer', 'impatient_pro']
 
# Temperature for softmax (controls entropy scale; fixed, not tuned)
SOFTMAX_TEMP = 1.0
 
 
# ═══════════════════════════════════════════════════════════════
# SIGNAL EXTRACTION (pure functions, no state)
# ═══════════════════════════════════════════════════════════════
 
def softmax(q_vals, temp=SOFTMAX_TEMP):
    """Numerically stable softmax."""
    q = np.array(q_vals, dtype=np.float64)
    q = q - q.max()
    e = np.exp(q / max(temp, 1e-8))
    s = e.sum()
    if s < 1e-12:
        return np.ones_like(q) / len(q)
    return e / s
 
 
def row_entropy(q_vals, temp=SOFTMAX_TEMP):
    """Entropy of softmax(Q[s,:]) for a single state-row."""
    p = softmax(q_vals, temp)
    # Clip for log safety
    p = np.clip(p, 1e-12, 1.0)
    return float(-np.sum(p * np.log2(p)))
 
 
def decision_margin(q_vals):
    """Gap between best and second-best Q-value."""
    if len(q_vals) < 2:
        return 0.0
    sorted_q = np.sort(q_vals)
    return float(sorted_q[-1] - sorted_q[-2])
 
 
def per_decision_regret(q_vals, selected_idx):
    """Regret: best Q minus selected Q. Always >= 0."""
    best = float(np.max(q_vals))
    selected = float(q_vals[selected_idx])
    return max(0.0, best - selected)
 
 
def kl_divergence(p, q_dist):
    """KL(p || q) between two probability distributions."""
    p = np.clip(np.array(p, dtype=np.float64), 1e-12, 1.0)
    q_dist = np.clip(np.array(q_dist, dtype=np.float64), 1e-12, 1.0)
    # Only compute where both have support
    return float(np.sum(p * np.log2(p / q_dist)))
 
 
# ═══════════════════════════════════════════════════════════════
# INSTRUMENTED WRAPPER
# ═══════════════════════════════════════════════════════════════
 
class InstrumentedWrapper(OrganismWrapper):
    """
    Extends OrganismWrapper with signal logging.
    Does NOT change any learning behavior.
    Only adds measurement.
    """
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.signal_log = []
        self.snapshots = []
        self._pre_decision_dists = None
        self._pre_update_q_copy = None
    
    def decide(self, rng, epsilon):
        """Override to capture pre-decision distributions."""
        state = self._feedback_to_state(self.prev_feedback)
        eps = self._effective_epsilon(epsilon)
        decisions = []
        
        # Capture pre-decision distributions BEFORE selection
        pre_dists = []
        for i in range(N_DECISIONS):
            q_vals = self._get_q_values(i, state, decisions)
            pre_dists.append(softmax(q_vals).tolist())
            
            # Make decision (same logic as parent)
            if rng.random() < eps:
                a = rng.randint(0, DECISION_SIZES[i])
            else:
                a = int(np.argmax(q_vals))
            decisions.append(a)
        
        self._pre_decision_dists = pre_dists
        self.last_policy_report = self._build_policy_report(state, decisions)
        return decisions
    
    def capture_signals(self, decisions, per_decision_reward, bundled_reward):
        """
        Capture all signals for this turn BEFORE update.
        Must be called between decide() and update().
        """
        state = self._feedback_to_state(self.prev_feedback)
        
        margins = []
        entropies = []
        regrets = []
        q_snapshots = []
        
        for i in range(N_DECISIONS):
            q_vals = self._get_q_values(i, state, decisions)
            q_arr = np.array(q_vals, dtype=np.float64)
            
            margins.append(decision_margin(q_arr))
            entropies.append(row_entropy(q_arr))
            regrets.append(per_decision_regret(q_arr, decisions[i]))
            q_snapshots.append(q_arr.copy().tolist())
        
        # Store Q-table copy for deformation measurement
        self._pre_update_q_copy = []
        for i in range(N_DECISIONS):
            self._pre_update_q_copy.append(
                np.array(self.Q[i], dtype=np.float64).copy()
            )
        
        signal = {
            'turn': self.turn,
            'state': state,
            'decisions': decisions[:],
            'margins': margins,
            'entropies': entropies,
            'regrets': regrets,
            'pre_decision_dists': self._pre_decision_dists,
            'q_at_state': q_snapshots,
            'bundled_reward': bundled_reward,
            'per_decision_reward': per_decision_reward[:],
        }
        
        return signal
    
    def measure_deformation(self):
        """
        After update(), measure how much each Q-table changed.
        Returns per-table deformation magnitude.
        """
        if self._pre_update_q_copy is None:
            return [0.0] * N_DECISIONS
        
        deformations = []
        for i in range(N_DECISIONS):
            old = self._pre_update_q_copy[i]
            new = np.array(self.Q[i], dtype=np.float64)
            # L2 norm of change
            diff = float(np.sqrt(np.sum((new - old) ** 2)))
            deformations.append(diff)
        
        self._pre_update_q_copy = None
        return deformations
    
    def take_convergence_snapshot(self):
        """
        Full snapshot of Q-table convergence state.
        Called every SNAPSHOT_INTERVAL turns.
        """
        snapshot = {
            'turn': self.turn,
            'tables': [],
        }
        
        for i in range(N_DECISIONS):
            table_snap = {
                'name': DECISION_NAMES[i],
                'argmax_per_state': [],
                'margin_per_state': [],
                'entropy_per_state': [],
                'total_visits': 0,
            }
            
            for s in range(self.n_states):
                if self.conditioning and i > 0:
                    # Average over upstream actions for snapshot
                    q_avg = np.mean(self.Q[i][s], axis=0)
                    visits_sum = float(np.sum(self.visits[i][s]))
                else:
                    q_avg = self.Q[i][s]
                    visits_sum = float(np.sum(self.visits[i][s]))
                
                q_arr = np.array(q_avg, dtype=np.float64)
                table_snap['argmax_per_state'].append(int(np.argmax(q_arr)))
                table_snap['margin_per_state'].append(decision_margin(q_arr))
                table_snap['entropy_per_state'].append(row_entropy(q_arr))
                table_snap['total_visits'] += visits_sum
            
            snapshot['tables'].append(table_snap)
        
        return snapshot
 
 
# ═══════════════════════════════════════════════════════════════
# EXPERIMENT RUNNER
# ═══════════════════════════════════════════════════════════════
 
def run_instrumented_session(user, n_turns, seed, feedback_mode='factored'):
    """
    Run one full session with signal capture.
    Returns: (turn_signals, convergence_snapshots)
    """
    wrapper = InstrumentedWrapper(
        feedback_mode=feedback_mode,
        conditioning=False,  # C5 not supported; don't contaminate
    )
    
    rng = np.random.RandomState(seed)
    user.rng = np.random.RandomState(seed + 10000)
    
    turn_signals = []
    snapshots = []
    
    for t in range(n_turns):
        # Epsilon schedule (same as original experiment)
        epsilon = wrapper.eps_start + (wrapper.eps_end - wrapper.eps_start) * (t / max(n_turns - 1, 1))
        
        # Decide
        decisions = wrapper.decide(rng, epsilon)
        
        # User reacts
        per_dec, bundled, signals = user.react(decisions)
        
        # Capture signals BEFORE update
        turn_signal = wrapper.capture_signals(decisions, per_dec, bundled)
        
        # Update (learning happens here)
        wrapper.update(decisions, per_dec, bundled, signals)
        
        # Measure deformation AFTER update
        deformations = wrapper.measure_deformation()
        turn_signal['deformations'] = deformations
        
        turn_signals.append(turn_signal)
        
        # Convergence snapshot
        if (t + 1) % SNAPSHOT_INTERVAL == 0:
            snap = wrapper.take_convergence_snapshot()
            snapshots.append(snap)
    
    return turn_signals, snapshots
 
 
def run_random_baseline(user, n_turns, seed):
    """
    Run epsilon-random frozen baseline (no learning updates).
    Captures same signals for fair comparison.
    """
    wrapper = InstrumentedWrapper(
        feedback_mode='factored',
        conditioning=False,
    )
    
    rng = np.random.RandomState(seed)
    user.rng = np.random.RandomState(seed + 10000)
    
    turn_signals = []
    
    for t in range(n_turns):
        # Always fully random (epsilon = 1.0)
        decisions = wrapper.decide(rng, 1.0)
        per_dec, bundled, signals = user.react(decisions)
        turn_signal = wrapper.capture_signals(decisions, per_dec, bundled)
        # Do NOT update Q-tables (random baseline)
        turn_signal['deformations'] = [0.0] * N_DECISIONS
        turn_signals.append(turn_signal)
    
    return turn_signals
 
 
# ═══════════════════════════════════════════════════════════════
# MAIN EXPERIMENT
# ═══════════════════════════════════════════════════════════════
 
def main():
    print("=" * 70)
    print("PHASE 1: SIGNAL DISCOVERY EXPERIMENT")
    print(f"Seeds: {N_SEEDS} | Turns: {N_TURNS} | Users: {len(TEST_USERS)}")
    print(f"Snapshot interval: {SNAPSHOT_INTERVAL}")
    print("NO cherry-picking. All seeds saved. All users reported.")
    print("=" * 70)
    
    start = time.time()
    
    # Results storage
    results = {
        'config': {
            'n_seeds': N_SEEDS,
            'n_turns': N_TURNS,
            'snapshot_interval': SNAPSHOT_INTERVAL,
            'users': TEST_USERS,
            'softmax_temp': SOFTMAX_TEMP,
        },
        'learning': {},    # user -> seed -> {signals, snapshots}
        'random': {},      # user -> seed -> {signals}
    }
    
    # Compact storage: extract only the arrays we need for audit
    # (full signal logs are too large to serialize efficiently)
    compact_results = {
        'config': results['config'],
        'per_user': {},
    }
    
    for user_name in TEST_USERS:
        print(f"\n{'-'*50}")
        print(f"USER: {user_name}")
        print(f"{'-'*50}")
        
        user_data = {
            'learning': {
                'margins': [],       # [seed][turn][table] 
                'entropies': [],     # [seed][turn][table]
                'regrets': [],       # [seed][turn][table]
                'deformations': [],  # [seed][turn][table]
                'bundled': [],       # [seed][turn]
                'per_dec_reward': [],# [seed][turn][table]
                'decisions': [],     # [seed][turn][table]
                'states': [],        # [seed][turn]
                'pre_dists': [],     # [seed][turn][table][action]
                'snapshots': [],     # [seed][snapshot_idx]{tables}
            },
            'random': {
                'margins': [],
                'entropies': [],
                'regrets': [],
                'bundled': [],
                'per_dec_reward': [],
            },
        }
        
        for seed in range(N_SEEDS):
            rng_master = np.random.RandomState(seed)
            users = make_user_types(rng_master)
            user = users[user_name]
            
            # ── LEARNING RUN ──
            turn_signals, snapshots = run_instrumented_session(
                user, N_TURNS, seed, feedback_mode='factored'
            )
            
            # Extract arrays
            seed_margins = [s['margins'] for s in turn_signals]
            seed_entropies = [s['entropies'] for s in turn_signals]
            seed_regrets = [s['regrets'] for s in turn_signals]
            seed_deformations = [s['deformations'] for s in turn_signals]
            seed_bundled = [s['bundled_reward'] for s in turn_signals]
            seed_per_dec = [s['per_decision_reward'] for s in turn_signals]
            seed_decisions = [s['decisions'] for s in turn_signals]
            seed_states = [s['state'] for s in turn_signals]
            seed_pre_dists = [s['pre_decision_dists'] for s in turn_signals]
            
            user_data['learning']['margins'].append(seed_margins)
            user_data['learning']['entropies'].append(seed_entropies)
            user_data['learning']['regrets'].append(seed_regrets)
            user_data['learning']['deformations'].append(seed_deformations)
            user_data['learning']['bundled'].append(seed_bundled)
            user_data['learning']['per_dec_reward'].append(seed_per_dec)
            user_data['learning']['decisions'].append(seed_decisions)
            user_data['learning']['states'].append(seed_states)
            user_data['learning']['pre_dists'].append(seed_pre_dists)
            user_data['learning']['snapshots'].append(snapshots)
            
            # ── RANDOM BASELINE ──
            users_r = make_user_types(np.random.RandomState(seed))
            user_r = users_r[user_name]
            rand_signals = run_random_baseline(user_r, N_TURNS, seed)
            
            user_data['random']['margins'].append([s['margins'] for s in rand_signals])
            user_data['random']['entropies'].append([s['entropies'] for s in rand_signals])
            user_data['random']['regrets'].append([s['regrets'] for s in rand_signals])
            user_data['random']['bundled'].append([s['bundled_reward'] for s in rand_signals])
            user_data['random']['per_dec_reward'].append(
                [s['per_decision_reward'] for s in rand_signals]
            )
            
            if (seed + 1) % 10 == 0:
                print(f"  Completed seed {seed+1}/{N_SEEDS}")
        
        compact_results['per_user'][user_name] = user_data
    
    elapsed = time.time() - start
    compact_results['elapsed_seconds'] = elapsed
    
    print(f"\n{'='*70}")
    print(f"EXPERIMENT COMPLETE in {elapsed:.1f}s")
    print(f"{'='*70}")
    
    # ── SAVE ──
    # Convert to serializable format
    print("Saving results (this may take a moment)...")
    
    def to_serializable(obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, (np.integer,)):
            return int(obj)
        if isinstance(obj, (np.floating,)):
            return float(obj)
        if isinstance(obj, dict):
            return {k: to_serializable(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [to_serializable(v) for v in obj]
        return obj
    
    serializable = to_serializable(compact_results)
    
    output_path = Path(__file__).resolve().parent / "phase1_results.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(serializable, f)

    size_mb = output_path.stat().st_size / 1e6
    print(f"Results saved to {output_path}")
    print(f"Size: {size_mb:.1f} MB")
    
    # ── QUICK SANITY CHECK ──
    print(f"\n{'='*70}")
    print("QUICK SANITY CHECK (full audit is separate)")
    print(f"{'='*70}")
    
    for user_name in TEST_USERS:
        ud = compact_results['per_user'][user_name]
        
        # Learning: late margins should be higher than early
        late_margins = []
        early_margins = []
        for seed in range(N_SEEDS):
            early = np.mean([ud['learning']['margins'][seed][t] for t in range(50)])
            late = np.mean([ud['learning']['margins'][seed][t] for t in range(450, 500)])
            early_margins.append(early)
            late_margins.append(late)
        
        # Learning: late regret should be lower than early
        late_regrets = []
        early_regrets = []
        for seed in range(N_SEEDS):
            early_r = np.mean([ud['learning']['regrets'][seed][t] for t in range(50)])
            late_r = np.mean([ud['learning']['regrets'][seed][t] for t in range(450, 500)])
            early_regrets.append(early_r)
            late_regrets.append(late_r)
        
        # Random: margins should stay flat
        rand_late_margins = []
        rand_early_margins = []
        for seed in range(N_SEEDS):
            re = np.mean([ud['random']['margins'][seed][t] for t in range(50)])
            rl = np.mean([ud['random']['margins'][seed][t] for t in range(450, 500)])
            rand_early_margins.append(re)
            rand_late_margins.append(rl)
        
        print(f"\n  {user_name}:")
        print(f"    Learning margins:  early={np.mean(early_margins):.4f} -> late={np.mean(late_margins):.4f}")
        print(f"    Learning regrets:  early={np.mean(early_regrets):.4f} -> late={np.mean(late_regrets):.4f}")
        print(f"    Random margins:    early={np.mean(rand_early_margins):.4f} -> late={np.mean(rand_late_margins):.4f}")
        print(f"    (Learning margins should increase; regrets decrease; random flat)")
 
 
if __name__ == '__main__':
    main()