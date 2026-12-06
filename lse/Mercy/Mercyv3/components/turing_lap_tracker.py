"""
Turing-Style Learning Adaptive Pressure (LAP) Tracker

Based on the elegant formulation:
    LAP_t = δ_t · E_t

Where:
    δ_t = ||o_t - ô_t|| - Raw prediction error (immediate surprise)
    E_t = Exponentially weighted accumulator of past surprises

This captures:
1. Immediate failure: δ_t spikes → LAP spikes → explore
2. Structural failure: Repeated δ_t → E_t accumulates → learn hard
3. Mastery: Low δ_t → E_t decays → exploit

Key insight: Meta-learning tracks STRUCTURAL FAILURE PATTERNS, not time.

The multiplicative formulation ensures both immediate AND accumulated signals
must be present for high LAP - preventing false alarms from single-event noise.

Threshold Configuration:
- Q-table switching threshold: Configured in stable_mercy2.py
- Scar promotion threshold: Configured in three_layer_memory.py
- These thresholds should be tuned based on desired crossing frequency

The Turing Connection:
Alan Turing's "imitation game" wasn't just about mimicry - it was about
adaptation to surprise. A truly intelligent system must:
1. Detect when predictions fail (δ_t)
2. Recognize patterns of failure (E_t)
3. Adapt learning intensity accordingly (LAP)

This formulation is Turing-complete in spirit: it measures adaptive pressure
under uncertainty, which is the essence of intelligent computation.
"""

import numpy as np
from collections import defaultdict, deque
from typing import Dict, Optional, List


class TuringLAPTracker:
    """
    Turing-style Learning Adaptive Pressure tracker.

    Implements LAP_t = δ_t · E_t where:
    - δ_t = immediate prediction error (surprise)
    - E_t = accumulated structural failure (persistence of surprise)

    This is a drop-in replacement for the old LAP tracker with cleaner semantics.
    """

    # ==================== HYPERPARAMETERS ====================
    ACCUMULATOR_ALPHA = 0.1      # How fast E_t tracks δ_t (0.1 = slow, stable)
    WINDOW_SIZE = 50             # History buffer for diagnostics

    # Learning rate modulation
    LR_MULTIPLIER_MIN = 1.0      # Minimum learning rate multiplier
    LR_MULTIPLIER_MAX = 3.0      # Maximum learning rate multiplier
    LAP_SATURATION = 1.0         # LAP value at which LR hits max

    # Exploration modulation
    EXPLORATION_SCALE = 0.5      # Scale factor for exploration bonus

    # Detection thresholds
    STUCK_THRESHOLD = 0.3        # E_t > this = stuck (accumulated failure)
    BORED_THRESHOLD = 0.01       # E_t < this = bored (no failures)
    HIGH_LAP_THRESHOLD = 0.5     # LAP > this = high learning state

    def __init__(self, alpha: Optional[float] = None):
        """
        Initialize Turing LAP tracker.

        Args:
            alpha: Accumulator learning rate (default: 0.1)
                   Higher = more reactive to recent surprises
                   Lower = more stable, tracks long-term patterns
        """
        self.alpha = alpha if alpha is not None else self.ACCUMULATOR_ALPHA

        # Per-goal state
        self.E = defaultdict(lambda: 0.0)  # Exponential accumulators
        self.delta_history = defaultdict(lambda: deque(maxlen=self.WINDOW_SIZE))
        self.E_history = defaultdict(lambda: deque(maxlen=self.WINDOW_SIZE))
        self.lap_history = defaultdict(lambda: deque(maxlen=self.WINDOW_SIZE))

        # Complete history (unbounded, for validation)
        self.complete_delta_history = defaultdict(list)
        self.complete_E_history = defaultdict(list)
        self.complete_lap_history = defaultdict(list)

        # Episode tracking
        self.episode_count = defaultdict(lambda: 0)
        self.total_episodes = 0

    def update(self, goal: str, delta: float,
               novelty: Optional[float] = None,
               importance: Optional[float] = None,
               reward: Optional[float] = None) -> float:
        """
        Update LAP for a goal using Turing formulation.

        Args:
            goal: Goal identifier
            delta: Raw prediction error ||o - ô|| (the key signal!)
            novelty: (Ignored - kept for API compatibility)
            importance: (Ignored - kept for API compatibility)
            reward: (Ignored - kept for API compatibility)

        Returns:
            Current LAP value

        Note: The old LAP tracker took (novelty, importance, reward).
        We only need delta (prediction error). The other params are ignored
        but accepted for backward compatibility during transition.
        """
        # Clip delta to reasonable range [0, 1]
        # (Assuming normalized prediction errors from cognitive metrics)
        delta = float(np.clip(delta, 0.0, 1.0))

        # Update exponential accumulator: E_t = α·δ_t + (1-α)·E_{t-1}
        E_prev = self.E[goal]
        E_new = self.alpha * delta + (1 - self.alpha) * E_prev
        self.E[goal] = E_new

        # Compute LAP: LAP_t = δ_t · E_t
        # Multiplicative formulation ensures both immediate AND accumulated signals
        # must be present for high LAP - preventing false alarms from single-event noise
        lap = delta * E_new

        # Store in rolling history (fixed window)
        self.delta_history[goal].append(delta)
        self.E_history[goal].append(E_new)
        self.lap_history[goal].append(lap)

        # Store in complete history (unbounded, for analysis)
        self.complete_delta_history[goal].append(delta)
        self.complete_E_history[goal].append(E_new)
        self.complete_lap_history[goal].append(lap)

        # Update episode counters
        self.episode_count[goal] += 1
        self.total_episodes += 1

        return lap

    def boost_persistence(self, goal: str, amount: float = 0.5):
        """
        Boost accumulator (e.g., after human feedback indicates failure).

        This simulates "the human just told me I'm wrong" → increase E_t.

        Args:
            goal: Goal to boost
            amount: Amount to add to accumulator (clamped to [0, 1])
        """
        self.E[goal] = min(1.0, self.E[goal] + amount)

    def get_lap(self, goal: str) -> float:
        """Get current LAP value for goal."""
        if len(self.lap_history[goal]) == 0:
            return 0.0
        return self.lap_history[goal][-1]

    def get_mean_lap(self, goal: str) -> float:
        """Get mean LAP over recent window."""
        if len(self.lap_history[goal]) == 0:
            return 0.0
        return float(np.mean(self.lap_history[goal]))

    def get_lr_multiplier(self, goal: str) -> float:
        """
        Compute learning rate multiplier based on accumulated failure (E_t).

        High E_t (stuck) → faster learning (up to 3x)
        Low E_t (mastery) → normal learning (1x)

        Returns:
            Multiplier in range [1.0, 3.0]
        """
        E = self.E[goal]

        # Map E_t to learning rate multiplier
        # E = 0 → 1.0x (no accumulated failure)
        # E = LAP_SATURATION → 3.0x (high accumulated failure)

        if E < self.BORED_THRESHOLD:
            return self.LR_MULTIPLIER_MIN

        # Linear mapping from E to multiplier
        multiplier = self.LR_MULTIPLIER_MIN + \
                    (self.LR_MULTIPLIER_MAX - self.LR_MULTIPLIER_MIN) * \
                    min(E / self.LAP_SATURATION, 1.0)

        return float(multiplier)

    def get_exploration_bonus(self, goal: str) -> float:
        """
        Compute exploration bonus based on accumulated failure.

        High E_t (stuck) → explore more (seek new strategies)
        Low E_t (mastery) → exploit (use known strategies)

        Returns:
            Exploration bonus to add to action values
        """
        E = self.E[goal]

        # Map E_t to exploration bonus
        # E = 0 → 0 bonus (exploit)
        # E = STUCK_THRESHOLD → max bonus (explore)

        bonus = self.EXPLORATION_SCALE * min(E / self.STUCK_THRESHOLD, 1.0)

        return float(bonus)

    def is_stuck(self, goal: str) -> bool:
        """
        Detect if agent is stuck (accumulated failure).

        Stuck = E_t > threshold (repeated prediction errors)

        This is MUCH simpler than the old "compare reward windows" approach.
        If the accumulator is high, you're consistently failing predictions.

        Returns:
            True if stuck, False otherwise
        """
        return self.E[goal] > self.STUCK_THRESHOLD

    def is_bored(self, goal: str) -> bool:
        """
        Detect if agent is bored (no accumulated failure).

        Bored = E_t < threshold (no prediction errors, mastery achieved)

        Triggers introspection: "I'm not learning anything new here."

        Returns:
            True if bored, False otherwise
        """
        return self.E[goal] < self.BORED_THRESHOLD

    def is_high_lap(self, goal: str) -> bool:
        """
        Detect if agent is in high LAP state (intense learning needed).

        High LAP = δ_t and E_t both significant

        Returns:
            True if LAP > threshold, False otherwise
        """
        lap = self.get_lap(goal)
        return lap > self.HIGH_LAP_THRESHOLD

    def get_diagnostics(self, goal: Optional[str] = None) -> Dict:
        """
        Get diagnostic information.

        Args:
            goal: Optional goal to get diagnostics for. If None, returns all.

        Returns:
            Dictionary of diagnostic info
        """
        if goal is not None:
            # Single goal diagnostics
            delta_recent = list(self.delta_history[goal])[-1] if self.delta_history[goal] else 0.0
            E = self.E[goal]
            lap = self.get_lap(goal)

            return {
                'goal': goal,
                'delta': delta_recent,
                'E': E,
                'current_lap': lap,
                'mean_lap': self.get_mean_lap(goal),
                'episode_count': self.episode_count[goal],
                'lr_multiplier': self.get_lr_multiplier(goal),
                'exploration_bonus': self.get_exploration_bonus(goal),
                'is_stuck': self.is_stuck(goal),
                'is_bored': self.is_bored(goal),
                'is_high_lap': self.is_high_lap(goal),
            }
        else:
            # All goals aggregate diagnostics
            all_goals_diags = {g: self.get_diagnostics(g) for g in self.E.keys()}

            if not all_goals_diags:
                return {
                    'current_lap': 0.0,
                    'is_bored': False,
                    'is_stuck': False,
                    'total_episodes': self.total_episodes,
                    'goals': {}
                }

            all_laps = [d['current_lap'] for d in all_goals_diags.values()]
            all_stuck = [d['is_stuck'] for d in all_goals_diags.values()]
            all_bored = [d['is_bored'] for d in all_goals_diags.values()]

            return {
                'current_lap': float(np.mean(all_laps)),
                'is_bored': any(all_bored),
                'is_stuck': any(all_stuck),
                'total_episodes': self.total_episodes,
                'goals': all_goals_diags
            }

    def get_complete_history(self, goal: str) -> Dict:
        """
        Get complete unbounded history for a goal (for validation/analysis).

        Args:
            goal: Goal identifier

        Returns:
            Dict with complete delta, E, LAP histories
        """
        return {
            'delta': list(self.complete_delta_history[goal]),
            'E': list(self.complete_E_history[goal]),
            'lap': list(self.complete_lap_history[goal]),
        }

    def save_complete_history(self, goal: str, filename: str):
        """
        Save complete LAP history to CSV for analysis.

        Args:
            goal: Goal identifier
            filename: Output CSV filename
        """
        import csv

        history = self.get_complete_history(goal)

        if not history['lap']:
            print(f"[TuringLAP] No history data for goal '{goal}'")
            return

        with open(filename, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['episode', 'delta', 'E', 'lap'])

            for i in range(len(history['lap'])):
                writer.writerow([
                    i,
                    history['delta'][i],
                    history['E'][i],
                    history['lap'][i],
                ])

        print(f"[TuringLAP] Saved {len(history['lap'])} episodes to {filename}")

    def reset_goal(self, goal: str):
        """Reset tracking for a specific goal."""
        if goal in self.E:
            self.E[goal] = 0.0
            self.delta_history[goal].clear()
            self.E_history[goal].clear()
            self.lap_history[goal].clear()

    def clear_history(self):
        """Clear complete history (for memory management in long experiments)."""
        self.complete_delta_history.clear()
        self.complete_E_history.clear()
        self.complete_lap_history.clear()


# ============================================================================
# COMPARISON: OLD LAP vs TURING LAP
# ============================================================================

def compare_lap_formulations():
    """
    Conceptual comparison of old vs new LAP.

    OLD LAP:
        LAP = novelty × importance × persistence
        where persistence decays exponentially (0.995^t)

    TURING LAP:
        LAP = δ × E
        where E accumulates prediction errors

    Key differences:

    1. STUCK DETECTION:
       Old: persistence → 0 over time (even if stuck!)
       New: E → high when stuck (accumulates errors)

    2. BOREDOM DETECTION:
       Old: LAP → floor (0.1) due to persistence floor
       New: E → 0 naturally (no artificial floor)

    3. LEARNING RATE:
       Old: Modulated by decaying persistence
       New: Modulated by accumulated failure (E)

    4. CONCEPTUAL CLARITY:
       Old: "novelty × uncertainty × time-based decay"
       New: "immediate surprise × structural surprise"

    5. COMPUTATIONAL COST:
       Old: Tracks novelty history, importance history, reward history
       New: Only tracks delta (prediction error)
    """

    print("\n" + "="*70)
    print("LAP FORMULATION COMPARISON")
    print("="*70)

    print("\nOLD LAP (Current Implementation):")
    print("  LAP = novelty × importance × persistence")
    print("  persistence *= 0.995  (decays every episode)")
    print("  persistence = max(0.1, persistence)  (artificial floor)")
    print()
    print("  Problems:")
    print("  - Persistence decays even when stuck")
    print("  - Artificial floor creates confusing baseline")
    print("  - Stuck detection uses reward history (wrong signal)")
    print("  - Bored detection is circular (LAP < 0.01 due to decay)")

    print("\nTURING LAP (New Implementation):")
    print("  LAP = δ × E")
    print("  δ = ||observation - prediction|| (immediate surprise)")
    print("  E = α·δ + (1-α)·E  (accumulated surprise)")
    print()
    print("  Advantages:")
    print("  - E accumulates when stuck (repeated errors)")
    print("  - E decays naturally when mastery achieved")
    print("  - Stuck = E > threshold (direct measure)")
    print("  - Bored = E < threshold (natural, no floor)")
    print("  - Simpler: only needs prediction error signal")

    print("\n" + "="*70)
    print("BEHAVIORAL DIFFERENCES")
    print("="*70)

    print("\nScenario 1: Agent is STUCK (repeated failures)")
    print("  Old LAP: persistence → 0.1, LAP → low (paradox!)")
    print("  Turing LAP: E → high, LAP → high ✓")

    print("\nScenario 2: Agent achieves MASTERY (no failures)")
    print("  Old LAP: persistence → 0.1, LAP → novelty×importance×0.1")
    print("  Turing LAP: E → 0, LAP → 0 ✓")

    print("\nScenario 3: INTERMITTENT failures (learning)")
    print("  Old LAP: persistence oscillates around boosted values")
    print("  Turing LAP: E tracks moving average of failures ✓")

    print("\nScenario 4: HUMAN FEEDBACK (boost persistence)")
    print("  Old LAP: persistence += 0.5, then decays again")
    print("  Turing LAP: E += 0.5, then tracks new failures ✓")

    print("\n" + "="*70)


# ============================================================================
# INTEGRATION EXAMPLE
# ============================================================================

def integration_example():
    """
    Example showing how to replace old LAP with Turing LAP.
    """

    example = """
# OLD CODE (in brain_loop.py):
from components.lap_tracker import LAPTracker

lap_tracker = LAPTracker()

# In update loop:
lap = lap_tracker.update(
    goal='navigation',
    novelty=0.5,          # From cognitive metrics
    importance=0.3,       # 1 - confidence
    reward=1.0            # From reward system
)

# NEW CODE (drop-in replacement):
from components.turing_lap_tracker import TuringLAPTracker

lap_tracker = TuringLAPTracker(alpha=0.1)

# In update loop:
delta = novelty  # Raw prediction error (already computed!)
lap = lap_tracker.update(
    goal='navigation',
    delta=delta  # Only need this!
)

# That's it! The API is compatible, just simpler.
# Old params (importance, reward) are ignored if provided.
"""

    return example


# ============================================================================
# VALIDATION FUNCTIONS
# ============================================================================

def validate_turing_lap():
    """
    Validate Turing LAP behavior with synthetic scenarios.
    """

    print("\n" + "="*70)
    print("TURING LAP VALIDATION")
    print("="*70)

    tracker = TuringLAPTracker(alpha=0.1)
    goal = "test_goal"

    # Scenario 1: Repeated failures (should accumulate)
    print("\nScenario 1: Repeated failures (δ=0.8 for 20 episodes)")
    for i in range(20):
        lap = tracker.update(goal, delta=0.8)
        if i % 5 == 0:
            diag = tracker.get_diagnostics(goal)
            print(f"  Episode {i}: δ=0.8, E={diag['E']:.3f}, LAP={lap:.3f}, Stuck={diag['is_stuck']}")

    # Scenario 2: Sudden mastery (should decay)
    print("\nScenario 2: Sudden mastery (δ=0.0 for 20 episodes)")
    for i in range(20, 40):
        lap = tracker.update(goal, delta=0.0)
        if i % 5 == 0:
            diag = tracker.get_diagnostics(goal)
            print(f"  Episode {i}: δ=0.0, E={diag['E']:.3f}, LAP={lap:.3f}, Bored={diag['is_bored']}")

    # Scenario 3: Intermittent failures (realistic learning)
    print("\nScenario 3: Intermittent failures (random δ)")
    np.random.seed(42)
    for i in range(40, 60):
        delta = np.random.beta(2, 5)  # Skewed toward low values
        lap = tracker.update(goal, delta=delta)
        if i % 5 == 0:
            diag = tracker.get_diagnostics(goal)
            print(f"  Episode {i}: δ={delta:.2f}, E={diag['E']:.3f}, LAP={lap:.3f}, LR={diag['lr_multiplier']:.2f}x")

    print("\n" + "="*70)


if __name__ == '__main__':
    compare_lap_formulations()
    print("\n" + integration_example())
    validate_turing_lap()
