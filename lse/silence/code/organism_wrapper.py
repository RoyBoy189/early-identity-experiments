"""
Organism Wrapper Prototype
===========================
A stateful LLM wrapper that learns coupling strategies with users
via Q-tables and a preference graph. No intent recognition, no user
modeling - just coupling fitness tracking.

Components:
  1. Strategy Q-tables (6 decision points per turn)
  2. Coupling graph (regime navigation)
  3. Simulated LLM (deterministic response generator)
  4. Simulated users (behavioral patterns with feedback)
  
Testable claims:
  C1: Q-tables learn strategies that improve coupling fitness over time
  C2: Factored Q-tables (per-decision feedback) outperform bundled
  C3: Graph navigation settles into stable regimes for consistent users
  C4: System adapts when user behavior shifts (regime transition)
  C5: Conditioning on upstream decisions helps (Exp 3 / internal observability)
"""

import numpy as np
from collections import defaultdict
import json

# ═══════════════════════════════════════════════════════════════
# STRATEGY SPACES
# ═══════════════════════════════════════════════════════════════

# Decision 1: Framing (how to set up the LLM prompt)
FRAMING = ['technical_direct', 'warm_casual', 'socratic', 'concise_expert']
N_FRAMING = len(FRAMING)

# Decision 2: Context injection (what prior info to include)
CONTEXT = ['minimal', 'recent_turns', 'full_history', 'topic_focused']
N_CONTEXT = len(CONTEXT)

# Decision 3: Query augmentation (how to modify the prompt)
AUGMENT = ['none', 'add_examples', 'decompose', 'rephrase_precise']
N_AUGMENT = len(AUGMENT)

# Decision 4: Quality gate (post-generation)
GATE = ['ship', 'regenerate', 'flag_uncertain']
N_GATE = len(GATE)

# Decision 5: Post-process (adjust output)
POSTPROCESS = ['none', 'trim_hedging', 'add_detail', 'simplify']
N_POSTPROCESS = len(POSTPROCESS)

# Decision 6: Memory update (what to store)
MEMORY = ['nothing', 'store_topic', 'store_preference', 'store_both']
N_MEMORY = len(MEMORY)

DECISION_SIZES = [N_FRAMING, N_CONTEXT, N_AUGMENT, N_GATE, N_POSTPROCESS, N_MEMORY]
DECISION_NAMES = ['framing', 'context', 'augment', 'gate', 'postprocess', 'memory']
N_DECISIONS = len(DECISION_SIZES)


# ═══════════════════════════════════════════════════════════════
# SIMULATED USERS
# ═══════════════════════════════════════════════════════════════

class SimulatedUser:
    """
    A user has preferred strategies for each decision dimension.
    Feedback is based on how well the wrapper's choices match.
    
    The user doesn't "know" what they want in advance.
    They just react: good coupling -> positive signal, bad -> negative.
    
    Each user type has:
      - preferred_strategies: ideal choice per decision (may be multiple)
      - tolerance: how forgiving they are of non-ideal choices
      - noise: randomness in feedback
      - feedback_type: which decisions they give signal on
    """
    
    def __init__(self, name, preferences, tolerance=0.3, noise=0.1, 
                 feedback_dimensions=None, rng=None):
        """
        preferences: dict mapping decision_index -> list of acceptable action indices
        tolerance: probability of positive feedback even on non-preferred action
        noise: probability of flipping feedback
        feedback_dimensions: which decisions the user gives signal on (None = all)
        """
        self.name = name
        self.preferences = preferences  # {decision_idx: [acceptable_action_indices]}
        self.tolerance = tolerance
        self.noise = noise
        self.feedback_dimensions = feedback_dimensions  # None = all
        self.rng = rng or np.random.RandomState()
    
    def react(self, decisions):
        """
        Given wrapper's decisions (list of action indices), return feedback.
        
        Returns:
          per_decision: list of floats, one per decision (+1.0 or -0.3)
          bundled: single float (average of per-decision)
          behavioral_signals: dict of observable signals
        """
        per_decision = []
        for i, action in enumerate(decisions):
            if i in self.preferences:
                preferred = self.preferences[i]
                match = action in preferred
            else:
                match = True  # user doesn't care about this dimension
            
            # Base feedback
            if match:
                r = 1.0
            elif self.rng.random() < self.tolerance:
                r = 1.0  # tolerated mismatch
            else:
                r = -0.3
            
            # Noise
            if self.rng.random() < self.noise:
                r = 1.0 if r < 0 else -0.3  # flip
            
            per_decision.append(r)
        
        bundled = np.mean(per_decision)
        
        # Behavioral signals (what the wrapper can observe)
        signals = {
            'engagement': 1.0 if bundled > 0 else 0.3,
            'reask': 1.0 if per_decision[0] < 0 else 0.0,  # reask = framing was bad
            'correction': 1.0 if per_decision[4] < 0 else 0.0,  # correction = postprocess bad
            'continued': 1.0 if bundled > -0.1 else 0.0,
        }
        
        return per_decision, bundled, signals


def make_user_types(rng):
    """Create diverse simulated user types."""
    users = {}
    
    # Technical expert: wants direct, topic-focused, no hedging
    users['tech_expert'] = SimulatedUser(
        'tech_expert',
        preferences={
            0: [0, 3],    # framing: technical_direct or concise_expert
            1: [3],        # context: topic_focused
            2: [0, 3],    # augment: none or rephrase_precise
            3: [0],        # gate: ship (don't second-guess)
            4: [1],        # postprocess: trim_hedging
            5: [1, 3],    # memory: store_topic or store_both
        },
        tolerance=0.15, noise=0.05, rng=rng
    )
    
    # Casual learner: wants warm, examples, simplified
    users['casual_learner'] = SimulatedUser(
        'casual_learner',
        preferences={
            0: [1],        # framing: warm_casual
            1: [1],        # context: recent_turns
            2: [1],        # augment: add_examples
            3: [0],        # gate: ship
            4: [3],        # postprocess: simplify
            5: [2, 3],    # memory: store_preference or both
        },
        tolerance=0.3, noise=0.1, rng=rng
    )
    
    # Socratic explorer: wants questions, decomposition, detail
    users['explorer'] = SimulatedUser(
        'explorer',
        preferences={
            0: [2],        # framing: socratic
            1: [2],        # context: full_history
            2: [2],        # augment: decompose
            3: [0, 2],    # gate: ship or flag_uncertain (welcomes uncertainty)
            4: [2],        # postprocess: add_detail
            5: [3],        # memory: store_both
        },
        tolerance=0.2, noise=0.08, rng=rng
    )
    
    # Impatient pro: wants concise, minimal context, no extras
    users['impatient_pro'] = SimulatedUser(
        'impatient_pro',
        preferences={
            0: [3],        # framing: concise_expert
            1: [0],        # context: minimal
            2: [0],        # augment: none
            3: [0],        # gate: ship
            4: [0, 1],    # postprocess: none or trim_hedging
            5: [0, 1],    # memory: nothing or store_topic
        },
        tolerance=0.1, noise=0.05, rng=rng
    )
    
    # Shifting user: starts as casual, shifts to technical after N turns
    users['shifter'] = SimulatedUser(
        'shifter',
        preferences={
            0: [1],  # starts casual, will be overwritten
            1: [1],
            2: [1],
            3: [0],
            4: [3],
            5: [2],
        },
        tolerance=0.25, noise=0.1, rng=rng
    )
    
    return users


# ═══════════════════════════════════════════════════════════════
# COUPLING GRAPH
# ═══════════════════════════════════════════════════════════════

class CouplingGraph:
    """
    Directed graph of coupling regimes.
    Nodes = strategy configurations that have been explored.
    Edges = transitions between regimes, weighted by stability.
    
    The graph starts with a default node and grows as new
    stable coupling regimes are discovered.
    """
    
    def __init__(self):
        self.nodes = {}  # node_id -> {strategies, fitness_history, stability}
        self.edges = defaultdict(lambda: defaultdict(float))  # src -> dst -> weight
        self.current = 'default'
        self.visit_counts = defaultdict(int)
        
        # Initialize default node
        self.nodes['default'] = {
            'strategies': None,  # no preferred strategy yet
            'fitness_history': [],
            'stability': 0.0,
        }
    
    def get_regime_id(self, decisions):
        """Map a decision vector to a regime identifier."""
        return tuple(decisions)
    
    def update(self, decisions, fitness):
        """Update graph with this turn's decisions and fitness."""
        regime = self.get_regime_id(decisions)
        regime_id = str(regime)
        
        # Create node if new
        if regime_id not in self.nodes:
            self.nodes[regime_id] = {
                'strategies': decisions,
                'fitness_history': [],
                'stability': 0.0,
            }
        
        # Update fitness history
        node = self.nodes[regime_id]
        node['fitness_history'].append(fitness)
        if len(node['fitness_history']) > 20:
            node['fitness_history'] = node['fitness_history'][-20:]
        
        # Compute stability (low variance in recent fitness = stable coupling)
        if len(node['fitness_history']) >= 3:
            node['stability'] = 1.0 / (1.0 + np.std(node['fitness_history']))
        
        # Update edge from current to this regime
        self.edges[self.current][regime_id] += 1
        self.visit_counts[regime_id] += 1
        
        old_current = self.current
        self.current = regime_id
        
        return {
            'regime': regime_id,
            'stability': node['stability'],
            'visits': self.visit_counts[regime_id],
            'transitioned': old_current != regime_id,
        }
    
    def get_stats(self):
        """Return graph statistics."""
        stabilities = [n['stability'] for n in self.nodes.values() 
                       if n['stability'] > 0]
        return {
            'n_nodes': len(self.nodes),
            'n_edges': sum(len(v) for v in self.edges.values()),
            'avg_stability': np.mean(stabilities) if stabilities else 0.0,
            'max_stability': max(stabilities) if stabilities else 0.0,
            'current_visits': self.visit_counts.get(self.current, 0),
        }


# ═══════════════════════════════════════════════════════════════
# WRAPPER SYSTEMS
# ═══════════════════════════════════════════════════════════════

class OrganismWrapper:
    """
    The full wrapper with 6 Q-tables and a coupling graph.
    
    feedback_mode:
      'factored' - each Q-table gets its own per-decision reward (A8b)
      'bundled' - all Q-tables get the same average reward
      'observable' - Q-tables get reward from behavioral signals
    
    conditioning:
      True - downstream decisions condition on upstream (Exp 3)
      False - each decision independent
    """
    
    def __init__(self, feedback_mode='observable', conditioning=False,
                 lr=0.1, lr_decay=0.005, eps_start=0.4, eps_end=0.05):
        self.feedback_mode = feedback_mode
        self.conditioning = conditioning
        self.lr = lr
        self.lr_decay = lr_decay
        self.eps_start = eps_start
        self.eps_end = eps_end
        
        # Q-tables: one per decision
        # State = regime_hash (discretized). Action = strategy index.
        # For simplicity, state is the previous turn's bundled feedback
        # discretized into bins.
        self.n_states = 5  # feedback bins: very_neg, neg, neutral, pos, very_pos
        self.Q = []
        self.visits = []
        for i in range(N_DECISIONS):
            if conditioning and i > 0:
                # Downstream tables are indexed by (state, upstream_action)
                # For tractability, only condition on PREVIOUS decision
                n_upstream = DECISION_SIZES[i-1]
                self.Q.append(np.zeros((self.n_states, n_upstream, DECISION_SIZES[i])))
                self.visits.append(np.zeros((self.n_states, n_upstream, DECISION_SIZES[i])))
            else:
                self.Q.append(np.zeros((self.n_states, DECISION_SIZES[i])))
                self.visits.append(np.zeros((self.n_states, DECISION_SIZES[i])))
        
        self.graph = CouplingGraph()
        self.prev_feedback = 0.0  # last turn's bundled feedback
        self.turn = 0
        self.last_graph_info = {
            'regime': 'default',
            'stability': 0.0,
            'visits': 0,
            'transitioned': False,
        }
        self.last_policy_report = {}
    
    def _feedback_to_state(self, feedback):
        """Discretize feedback into state bin."""
        if feedback < -0.2:
            return 0
        elif feedback < 0.0:
            return 1
        elif feedback < 0.3:
            return 2
        elif feedback < 0.7:
            return 3
        else:
            return 4

    def _effective_epsilon(self, base_epsilon):
        """
        Make exploration responsive to regime dynamics.
        - Stable/visited regimes reduce epsilon.
        - Recent transitions increase epsilon.
        """
        stability = float(self.last_graph_info.get('stability', 0.0))
        visits = int(self.last_graph_info.get('visits', 0))
        transitioned = bool(self.last_graph_info.get('transitioned', False))

        eps = float(base_epsilon)
        if stability > 0.7 and visits >= 5:
            eps *= 0.7
        if transitioned:
            eps *= 1.2
        return float(np.clip(eps, self.eps_end, 0.95))

    def _get_q_values(self, decision_idx, state, decisions_so_far):
        if self.conditioning and decision_idx > 0:
            upstream_a = decisions_so_far[decision_idx - 1]
            return self.Q[decision_idx][state, upstream_a]
        return self.Q[decision_idx][state]

    def _decision_confidence(self, q_vals, action):
        # Margin between top-1 and top-2 is a robust confidence proxy.
        sorted_q = np.sort(np.asarray(q_vals))
        top = float(sorted_q[-1]) if len(sorted_q) else 0.0
        second = float(sorted_q[-2]) if len(sorted_q) > 1 else 0.0
        margin = top - second
        picked = float(q_vals[action])
        return {
            'margin': margin,
            'picked_q': picked,
            'top_q': top,
        }

    def _build_policy_report(self, state, decisions):
        per_decision = []
        low_conf = 0
        for i, a in enumerate(decisions):
            q_vals = self._get_q_values(i, state, decisions)
            conf = self._decision_confidence(q_vals, a)
            if conf['margin'] < 0.05:
                low_conf += 1
            per_decision.append({
                'decision': DECISION_NAMES[i],
                'action': int(a),
                'margin': float(conf['margin']),
                'picked_q': float(conf['picked_q']),
                'top_q': float(conf['top_q']),
            })

        avg_margin = float(np.mean([d['margin'] for d in per_decision])) if per_decision else 0.0
        disagreement = float(1.0 / (1.0 + avg_margin))
        report = {
            'state': int(state),
            'avg_margin': avg_margin,
            'low_conf_count': int(low_conf),
            'disagreement': disagreement,
            'per_decision': per_decision,
        }
        report['route'] = self.recommend_route(report)
        return report

    def recommend_route(self, report):
        """
        Lightweight routing policy:
          - L1: confident
          - L2: moderate disagreement / uncertainty
          - L3: high disagreement or many low-confidence tables
        """
        if report['low_conf_count'] >= 3 or report['disagreement'] > 0.92:
            return 'L3'
        if report['low_conf_count'] >= 1 or report['disagreement'] > 0.82:
            return 'L2'
        return 'L1'

    def get_policy_report(self):
        return dict(self.last_policy_report) if self.last_policy_report else {}

    def safe_fallback_decisions(self):
        # Conservative defaults that usually produce stable behavior.
        return [0, 0, 0, 0, 1, 1]
    
    def decide(self, rng, epsilon):
        """Make all 6 decisions for this turn."""
        state = self._feedback_to_state(self.prev_feedback)
        eps = self._effective_epsilon(epsilon)
        decisions = []
        
        for i in range(N_DECISIONS):
            if rng.random() < eps:
                a = rng.randint(0, DECISION_SIZES[i])
            else:
                q_vals = self._get_q_values(i, state, decisions)
                a = int(np.argmax(q_vals))
            decisions.append(a)
        
        self.last_policy_report = self._build_policy_report(state, decisions)
        return decisions
    
    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        """Update Q-tables and graph from feedback."""
        state = self._feedback_to_state(self.prev_feedback)
        self.turn += 1
        
        for i in range(N_DECISIONS):
            a = decisions[i]
            
            # Select reward based on feedback mode
            if self.feedback_mode == 'factored':
                r = per_decision_reward[i]
            elif self.feedback_mode == 'bundled':
                r = bundled_reward
            elif self.feedback_mode == 'observable':
                # Map behavioral signals to per-decision rewards
                if i == 0:  # framing
                    r = -0.3 if signals.get('reask', 0) > 0.5 else 1.0 * signals.get('engagement', 0.5)
                elif i == 4:  # postprocess
                    r = -0.3 if signals.get('correction', 0) > 0.5 else 1.0 * signals.get('engagement', 0.5)
                else:
                    r = bundled_reward  # fallback for decisions without clear signal
            else:
                r = bundled_reward
            
            # Mean-convergent update (A7a)
            if self.conditioning and i > 0:
                upstream_a = decisions[i-1]
                self.visits[i][state, upstream_a, a] += 1
                n = self.visits[i][state, upstream_a, a]
                alpha = self.lr / (1 + self.lr_decay * n)
                self.Q[i][state, upstream_a, a] += alpha * (r - self.Q[i][state, upstream_a, a])
            else:
                self.visits[i][state, a] += 1
                n = self.visits[i][state, a]
                alpha = self.lr / (1 + self.lr_decay * n)
                self.Q[i][state, a] += alpha * (r - self.Q[i][state, a])
        
        # Update graph and feed its dynamics back into future exploration.
        graph_info = self.graph.update(decisions, bundled_reward)
        self.last_graph_info = graph_info
        
        # Update state for next turn
        self.prev_feedback = bundled_reward
        
        return {
            **graph_info,
            'policy': self.last_policy_report,
        }


class RandomWrapper:
    """Baseline: random decisions every turn."""
    
    def __init__(self):
        self.graph = CouplingGraph()
        self.turn = 0
    
    def decide(self, rng, epsilon):
        return [rng.randint(0, DECISION_SIZES[i]) for i in range(N_DECISIONS)]
    
    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        self.turn += 1
        return self.graph.update(decisions, bundled_reward)


class FixedWrapper:
    """Baseline: fixed strategy (no learning, uses most common defaults)."""
    
    def __init__(self, strategy=None):
        self.strategy = strategy or [0, 0, 0, 0, 0, 0]  # all first options
        self.graph = CouplingGraph()
        self.turn = 0
    
    def decide(self, rng, epsilon):
        return list(self.strategy)
    
    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        self.turn += 1
        return self.graph.update(decisions, bundled_reward)


# ═══════════════════════════════════════════════════════════════
# EXPERIMENT RUNNER
# ═══════════════════════════════════════════════════════════════

def run_session(wrapper, user, n_turns, seed):
    """Run one user session. Return per-turn metrics."""
    rng = np.random.RandomState(seed)
    user.rng = np.random.RandomState(seed + 1000)
    
    metrics = []
    
    for t in range(n_turns):
        frac = t / max(1, n_turns - 1)
        eps = 0.4 + (0.05 - 0.4) * frac  # same schedule for all
        
        decisions = wrapper.decide(rng, eps)
        per_decision, bundled, signals = user.react(decisions)
        graph_info = wrapper.update(decisions, per_decision, bundled, signals)
        
        metrics.append({
            'turn': t,
            'decisions': decisions,
            'per_decision_reward': per_decision,
            'bundled_reward': bundled,
            'engagement': signals['engagement'],
            'regime_stability': graph_info['stability'],
            'regime_visits': graph_info['visits'],
            'transitioned': graph_info['transitioned'],
        })
    
    return metrics


def run_experiment(wrapper_factory, user, n_turns, n_seeds):
    """Run multiple seeds, return aggregated metrics."""
    all_metrics = []
    for seed in range(n_seeds):
        w = wrapper_factory()
        m = run_session(w, user, n_turns, seed)
        all_metrics.append(m)
    return all_metrics


def compute_summary(all_metrics, n_turns, window=50):
    """Compute summary stats from multiple seeds."""
    n_seeds = len(all_metrics)
    
    # Per-turn averages across seeds
    turn_bundled = np.zeros((n_seeds, n_turns))
    turn_engagement = np.zeros((n_seeds, n_turns))
    
    for s in range(n_seeds):
        for t in range(n_turns):
            turn_bundled[s, t] = all_metrics[s][t]['bundled_reward']
            turn_engagement[s, t] = all_metrics[s][t]['engagement']
    
    # Early vs late comparison
    early = turn_bundled[:, :window]
    late = turn_bundled[:, -window:]
    
    # Per-decision accuracy in last window
    per_dec_late = np.zeros((n_seeds, N_DECISIONS))
    for s in range(n_seeds):
        for t in range(max(0, n_turns - window), n_turns):
            for d in range(N_DECISIONS):
                if all_metrics[s][t]['per_decision_reward'][d] > 0:
                    per_dec_late[s, d] += 1
        per_dec_late[s] /= window
    
    # Stability in last window
    late_stability = []
    for s in range(n_seeds):
        stabs = [all_metrics[s][t]['regime_stability'] for t in range(max(0, n_turns-window), n_turns)]
        late_stability.append(np.mean(stabs))
    
    # Regime transitions in last window
    late_transitions = []
    for s in range(n_seeds):
        trans = sum(1 for t in range(max(0, n_turns-window), n_turns) 
                    if all_metrics[s][t]['transitioned'])
        late_transitions.append(trans)
    
    return {
        'early_bundled_mean': np.mean(early),
        'early_bundled_std': np.std(np.mean(early, axis=1)),
        'late_bundled_mean': np.mean(late),
        'late_bundled_std': np.std(np.mean(late, axis=1)),
        'improvement': np.mean(late) - np.mean(early),
        'per_decision_late': np.mean(per_dec_late, axis=0),
        'per_decision_late_std': np.std(per_dec_late, axis=0),
        'late_stability': np.mean(late_stability),
        'late_transitions': np.mean(late_transitions),
        'late_engagement': np.mean(turn_engagement[:, -window:]),
    }


# ═══════════════════════════════════════════════════════════════
# MAIN EXPERIMENT
# ═══════════════════════════════════════════════════════════════

def main():
    N_SEEDS = 40
    N_TURNS = 500
    
    print("=" * 70)
    print("ORGANISM WRAPPER EXPERIMENT")
    print(f"Seeds={N_SEEDS}, Turns={N_TURNS}")
    print("=" * 70)
    
    rng = np.random.RandomState(42)
    users = make_user_types(rng)
    
    # ─── WRAPPER FACTORIES ───
    factories = {
        'random': lambda: RandomWrapper(),
        'fixed_default': lambda: FixedWrapper([0,0,0,0,0,0]),
        'organism_bundled': lambda: OrganismWrapper(feedback_mode='bundled', conditioning=False),
        'organism_factored': lambda: OrganismWrapper(feedback_mode='factored', conditioning=False),
        'organism_factored_cond': lambda: OrganismWrapper(feedback_mode='factored', conditioning=True),
        'organism_observable': lambda: OrganismWrapper(feedback_mode='observable', conditioning=True),
    }
    
    # ─── TEST USERS (not the shifter yet) ───
    test_users = {k: v for k, v in users.items() if k != 'shifter'}
    
    all_results = {}
    
    for user_name, user in test_users.items():
        print(f"\n{'='*70}")
        print(f"USER: {user_name}")
        print(f"{'='*70}")
        
        for wrapper_name, factory in factories.items():
            metrics = run_experiment(factory, user, N_TURNS, N_SEEDS)
            summary = compute_summary(metrics, N_TURNS)
            all_results[(user_name, wrapper_name)] = summary
            
            print(f"\n  {wrapper_name}:")
            print(f"    Early bundled:  {summary['early_bundled_mean']:+.3f}")
            print(f"    Late bundled:   {summary['late_bundled_mean']:+.3f}")
            print(f"    Improvement:    {summary['improvement']:+.3f}")
            print(f"    Late stability: {summary['late_stability']:.3f}")
            print(f"    Late engage:    {summary['late_engagement']:.3f}")
            pd = summary['per_decision_late']
            print(f"    Per-dec accuracy: [{', '.join(f'{x:.2f}' for x in pd)}]")
    
    # ─── SHIFT TEST (C4) ───
    print(f"\n{'='*70}")
    print(f"SHIFT TEST: user changes behavior mid-session")
    print(f"{'='*70}")
    
    shift_results = {}
    for wrapper_name in ['random', 'organism_factored_cond']:
        all_shift_metrics = []
        for seed in range(N_SEEDS):
            w = factories[wrapper_name]()
            user_rng = np.random.RandomState(seed + 2000)
            
            # Phase 1: casual learner preferences (turns 0-249)
            shifter = users['shifter']
            shifter.rng = user_rng
            shifter.preferences = {
                0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2]
            }
            m1 = run_session(w, shifter, 250, seed)
            
            # Phase 2: switch to technical expert (turns 250-499)
            shifter.preferences = {
                0: [0, 3], 1: [3], 2: [0, 3], 3: [0], 4: [1], 5: [1, 3]
            }
            m2 = run_session(w, shifter, 250, seed + 5000)
            
            all_shift_metrics.append(m1 + m2)
        
        # Analyze phases
        phase1_late = []  # last 50 of phase 1
        phase2_early = []  # first 50 of phase 2
        phase2_late = []  # last 50 of phase 2
        
        for s in range(N_SEEDS):
            p1 = np.mean([all_shift_metrics[s][t]['bundled_reward'] for t in range(200, 250)])
            p2e = np.mean([all_shift_metrics[s][t]['bundled_reward'] for t in range(250, 300)])
            p2l = np.mean([all_shift_metrics[s][t]['bundled_reward'] for t in range(450, 500)])
            phase1_late.append(p1)
            phase2_early.append(p2e)
            phase2_late.append(p2l)
        
        shift_results[wrapper_name] = {
            'phase1_late': np.mean(phase1_late),
            'phase2_early': np.mean(phase2_early),
            'phase2_late': np.mean(phase2_late),
            'recovery': np.mean(phase2_late) - np.mean(phase2_early),
        }
        
        print(f"\n  {wrapper_name}:")
        print(f"    Phase 1 late:  {np.mean(phase1_late):+.3f}")
        print(f"    Phase 2 early: {np.mean(phase2_early):+.3f} (right after shift)")
        print(f"    Phase 2 late:  {np.mean(phase2_late):+.3f}")
        print(f"    Recovery:      {shift_results[wrapper_name]['recovery']:+.3f}")
    
    # ═══════════════════════════════════════════════════════════════
    # FULL COMPARISON TABLE
    # ═══════════════════════════════════════════════════════════════
    
    print(f"\n{'='*70}")
    print("FULL RESULTS TABLE")
    print(f"{'='*70}")
    
    print(f"\n{'User':<16} {'Wrapper':<25} {'Early':>7} {'Late':>7} {'Improv':>7} {'Stab':>6} {'Eng':>6}")
    print("-" * 78)
    
    for user_name in test_users:
        for wrapper_name in factories:
            s = all_results[(user_name, wrapper_name)]
            print(f"{user_name:<16} {wrapper_name:<25} "
                  f"{s['early_bundled_mean']:+.3f} {s['late_bundled_mean']:+.3f} "
                  f"{s['improvement']:+.3f} {s['late_stability']:.3f} "
                  f"{s['late_engagement']:.3f}")
        print()
    
    # ═══════════════════════════════════════════════════════════════
    # CLAIM EVALUATION
    # ═══════════════════════════════════════════════════════════════
    
    print(f"\n{'='*70}")
    print("CLAIM EVALUATION")
    print(f"{'='*70}")
    
    # C1: Q-tables improve coupling over time
    print("\nC1: Q-tables improve coupling fitness over time?")
    c1_pass = 0
    c1_total = 0
    for user_name in test_users:
        s = all_results[(user_name, 'organism_factored_cond')]
        improved = s['improvement'] > 0.01
        c1_total += 1
        if improved:
            c1_pass += 1
        print(f"  {user_name}: improvement={s['improvement']:+.3f} {'PASS' if improved else 'FAIL'}")
    print(f"  Overall: {c1_pass}/{c1_total}")
    
    # C2: Factored > bundled
    print("\nC2: Factored feedback outperforms bundled?")
    c2_pass = 0
    c2_total = 0
    for user_name in test_users:
        sf = all_results[(user_name, 'organism_factored')]
        sb = all_results[(user_name, 'organism_bundled')]
        better = sf['late_bundled_mean'] > sb['late_bundled_mean'] + 0.01
        c2_total += 1
        if better:
            c2_pass += 1
        diff = sf['late_bundled_mean'] - sb['late_bundled_mean']
        print(f"  {user_name}: factored={sf['late_bundled_mean']:+.3f}, bundled={sb['late_bundled_mean']:+.3f}, diff={diff:+.3f} {'PASS' if better else 'FAIL'}")
    print(f"  Overall: {c2_pass}/{c2_total}")
    
    # C3: Graph stabilizes (fewer transitions, higher stability)
    print("\nC3: Graph navigation settles into stable regimes?")
    c3_pass = 0
    c3_total = 0
    for user_name in test_users:
        so = all_results[(user_name, 'organism_factored_cond')]
        sr = all_results[(user_name, 'random')]
        more_stable = so['late_stability'] > sr['late_stability']
        fewer_trans = so['late_transitions'] < sr['late_transitions']
        passed = more_stable and fewer_trans
        c3_total += 1
        if passed:
            c3_pass += 1
        print(f"  {user_name}: stab={so['late_stability']:.3f}(org) vs {sr['late_stability']:.3f}(rnd), "
              f"trans={so['late_transitions']:.1f}(org) vs {sr['late_transitions']:.1f}(rnd) "
              f"{'PASS' if passed else 'FAIL'}")
    print(f"  Overall: {c3_pass}/{c3_total}")
    
    # C4: Adapts to shift
    print("\nC4: Adapts when user behavior shifts?")
    sr_org = shift_results['organism_factored_cond']
    sr_rnd = shift_results['random']
    org_recovers = sr_org['recovery'] > 0.02
    org_beats_random = sr_org['phase2_late'] > sr_rnd['phase2_late']
    print(f"  Organism recovery: {sr_org['recovery']:+.3f} {'PASS' if org_recovers else 'FAIL'}")
    print(f"  Organism vs random post-shift: {sr_org['phase2_late']:+.3f} vs {sr_rnd['phase2_late']:+.3f} {'PASS' if org_beats_random else 'FAIL'}")
    
    # C5: Conditioning helps (Exp 3)
    print("\nC5: Conditioning on upstream helps?")
    c5_pass = 0
    c5_total = 0
    for user_name in test_users:
        sc = all_results[(user_name, 'organism_factored_cond')]
        sn = all_results[(user_name, 'organism_factored')]
        better = sc['late_bundled_mean'] > sn['late_bundled_mean'] + 0.005
        c5_total += 1
        if better:
            c5_pass += 1
        diff = sc['late_bundled_mean'] - sn['late_bundled_mean']
        print(f"  {user_name}: cond={sc['late_bundled_mean']:+.3f}, no_cond={sn['late_bundled_mean']:+.3f}, diff={diff:+.3f} {'PASS' if better else 'FAIL'}")
    print(f"  Overall: {c5_pass}/{c5_total}")
    
    # Vs baselines
    print(f"\n{'='*70}")
    print("VS BASELINES (organism_factored_cond vs random and fixed)")
    print(f"{'='*70}")
    for user_name in test_users:
        so = all_results[(user_name, 'organism_factored_cond')]
        sr = all_results[(user_name, 'random')]
        sf = all_results[(user_name, 'fixed_default')]
        print(f"  {user_name}: org={so['late_bundled_mean']:+.3f}, rnd={sr['late_bundled_mean']:+.3f}, "
              f"fixed={sf['late_bundled_mean']:+.3f}")
    
    # Save everything
    output = {
        'config': {'n_seeds': N_SEEDS, 'n_turns': N_TURNS},
        'results': {f"{u}_{w}": {k: v.tolist() if isinstance(v, np.ndarray) else v 
                                  for k, v in s.items()}
                    for (u, w), s in all_results.items()},
        'shift_results': shift_results,
    }
    with open('/home/claude/organism_results.json', 'w') as f:
        json.dump(output, f, indent=2, default=str)
    print(f"\nResults saved to organism_results.json")


if __name__ == '__main__':
    main()
