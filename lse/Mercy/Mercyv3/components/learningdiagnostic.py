"""
Learning Pipeline Debugger

Traces why robot isn't learning despite running.

Problem: 2.3% improvement (should be 15%+)
Hypothesis: Learning pipeline broken somewhere
"""

import numpy as np
import time


class LearningPipelineDebugger:
    """Debug the learning pipeline step by step."""
    
    @staticmethod
    def trace_full_pipeline(mercy_robot, duration: float = 10.0):
        """
        Trace entire pipeline to find where it breaks.
        
        Pipeline:
        1. Sensors → Body
        2. Body → State Estimation
        3. State → Cognitive Metrics
        4. Metrics → Brain
        5. Brain → Action Selection
        6. Action → Learning Update
        7. Update → Policy Improvement
        """
        print("\n" + "="*70)
        print("LEARNING PIPELINE TRACE")
        print("="*70)
        
        mercy_robot.start()
        
        # Collect data over time
        samples = []
        for i in range(int(duration / 0.5)):
            time.sleep(0.5)
            
            diag = mercy_robot.get_status()
            
            sample = {
                'time': i * 0.5,
                'body': diag.get('body', {}),
                'brain': diag.get('brain', {}),
                'memory': diag.get('memory', {}),
            }
            samples.append(sample)
        
        mercy_robot.stop()
        
        # Analyze each stage
        print("\n[STAGE 1] Sensor → State Estimation")
        LearningPipelineDebugger._check_state_estimation(samples)
        
        print("\n[STAGE 2] State → Cognitive Metrics")
        LearningPipelineDebugger._check_cognitive_metrics(samples)
        
        print("\n[STAGE 3] Metrics → Brain Decision")
        LearningPipelineDebugger._check_brain_decisions(samples)
        
        print("\n[STAGE 4] Action → Learning")
        LearningPipelineDebugger._check_learning(samples)
        
        print("\n[STAGE 5] Learning → Policy")
        LearningPipelineDebugger._check_policy_updates(samples)
    
    @staticmethod
    def _check_state_estimation(samples):
        """Check if state estimation is working."""
        print("  Checking state estimation...")
        
        if len(samples) < 2:
            print("    ✗ Not enough samples")
            return
        
        # Check if state is changing
        states = []
        for s in samples:
            state_diag = s['body'].get('state_estimator', {})
            pose = state_diag.get('pose', [0, 0, 0])
            states.append(pose)
        
        # Compute total movement
        if len(states) >= 2:
            first_pos = np.array(states[0][:2])
            last_pos = np.array(states[-1][:2])
            displacement = np.linalg.norm(last_pos - first_pos)
            
            print(f"    Position change: {displacement:.3f}m")
            
            if displacement < 0.01:
                print("    ✗ PROBLEM: Robot not moving!")
                print("       - Commands not reaching motors?")
                print("       - Safety layer blocking everything?")
            else:
                print("    ✓ State estimation working")
        
        # Check innovation (novelty signal)
        innovations = []
        for s in samples:
            state_diag = s['body'].get('state_estimator', {})
            innov = state_diag.get('innovation_magnitude', 0)
            innovations.append(innov)
        
        if innovations:
            avg_innov = np.mean(innovations)
            max_innov = np.max(innovations)
            
            print(f"    Innovation magnitude: avg={avg_innov:.4f}, max={max_innov:.4f}")
            
            if max_innov < 0.001:
                print("    ✗ PROBLEM: Innovation always near zero!")
                print("       This breaks novelty computation")
    
    @staticmethod
    def _check_cognitive_metrics(samples):
        """Check if cognitive metrics are computing correctly."""
        print("  Checking cognitive metrics...")
        
        # Extract metrics over time
        novelties = []
        confidences = []
        
        for s in samples:
            body_diag = s['body']
            # Metrics might be in different location depending on implementation
            novelties.append(0.0)  # Placeholder - need actual path
            confidences.append(0.0)
        
        print(f"    ⚠ Cannot extract metrics from diagnostics")
        print(f"       Need to add cognitive metrics to body diagnostics")
        print(f"       Add this to body_loop.py feedback:")
        print(f"         'cognitive_metrics': {{'novelty': ..., 'confidence': ...}}")
    
    @staticmethod
    def _check_brain_decisions(samples):
        """Check if Brain is making decisions."""
        print("  Checking Brain decisions...")
        
        brain_samples = [s['brain'] for s in samples]
        
        episodes = [b.get('episode_count', 0) for b in brain_samples]
        
        if len(episodes) >= 2:
            episode_rate = (episodes[-1] - episodes[0]) / len(samples)
            print(f"    Episode rate: {episode_rate:.2f} episodes/sample")
            
            if episode_rate < 0.1:
                print("    ✗ PROBLEM: Very low episode rate")
                print("       Brain not making progress")
        
        # Check short-circuit rate
        if brain_samples:
            last_brain = brain_samples[-1]
            sc_rate = last_brain.get('short_circuit_rate', 0)
            
            print(f"    Short-circuit rate: {sc_rate:.1%}")
            
            if sc_rate > 0.9:
                print("    ⚠ Very high short-circuit rate")
                print("       Environment appears too boring")
    
    @staticmethod
    def _check_learning(samples):
        """Check if learning is happening."""
        print("  Checking learning updates...")
        
        memory_samples = [s['memory'] for s in samples]
        
        if memory_samples:
            first_mem = memory_samples[0]
            last_mem = memory_samples[-1]
            
            start_size = first_mem.get('prioritized', {}).get('size', 0)
            end_size = last_mem.get('prioritized', {}).get('size', 0)
            
            memories_added = end_size - start_size
            
            print(f"    Memories added: {memories_added}")
            
            if memories_added == 0:
                print("    ✗ PROBLEM: No memories being stored!")
                print("       Brain not calling memory.add()")
            else:
                rate = memories_added / len(samples)
                print(f"    Memory rate: {rate:.2f} per sample")
                
                if rate < 0.1:
                    print("    ⚠ Low memory rate")
    
    @staticmethod
    def _check_policy_updates(samples):
        """Check if policy is being updated."""
        print("  Checking policy updates...")
        print("    ⚠ Policy update tracking not implemented")
        print("       Need to add update counter to Mercy diagnostics")


# ============================================================================
# SPECIFIC CHECKS FOR YOUR PROBLEM
# ============================================================================

class Mercy23PercentDebugger:
    """
    Specific debugging for your 2.3% improvement issue.
    
    The robot moves but doesn't learn. Why?
    """
    
    @staticmethod
    def diagnose_23_percent_problem():
        """Print diagnostic plan for 2.3% issue."""
        print("\n" + "="*70)
        print("DIAGNOSING 2.3% IMPROVEMENT ISSUE")
        print("="*70)
        
        print("\nSymptom: Robot moves but barely learns (2.3% vs 15% needed)")
        
        print("\nPossible causes (in order of likelihood):")
        
        print("\n1. LEARNING RATE TOO LOW (MOST LIKELY)")
        print("   If learning rate = 0.001, robot needs 1000s of examples")
        print("   But only gets ~100-200 in your test")
        print("   Fix: Increase learning rate to 0.01 or use LAP multiplier")
        
        print("\n2. NO REWARD SIGNAL")
        print("   If reward is always 0, nothing to learn from")
        print("   Check: Are rewards being computed?")
        print("   Fix: Implement proper reward based on distance to goal")
        
        print("\n3. EXPLORATION vs EXPLOITATION IMBALANCE")
        print("   100% random actions = pure exploration, no use of learned policy")
        print("   Fix: Use epsilon-greedy with ε=0.3, not ε=1.0")
        
        print("\n4. CREDIT ASSIGNMENT PROBLEM")
        print("   Robot doesn't know which actions led to better/worse outcomes")
        print("   Fix: Ensure TD error or advantage is computed correctly")
        
        print("\n5. POLICY NOT BEING USED")
        print("   If always falling back to random exploration")
        print("   Then learned policy never gets executed")
        print("   Fix: Make sure non-query actions use learned Q-values")
        
        print("\n" + "="*70)
        print("ACTION PLAN")
        print("="*70)
        
        print("\nStep 1: Add reward signal")
        print("  In brain_loop.py:")
        print("    reward = -distance_to_goal / 5.0  # Negative distance")
        print("    mercy.learn(action, reward)")
        
        print("\nStep 2: Check learning rate")
        print("  In stable_mercy2.py or learning module:")
        print("    self.learning_rate = 0.01  # Not 0.001!")
        
        print("\nStep 3: Reduce exploration")
        print("  In brain_loop.py:")
        print("    if action == 'query' or random() < 0.3:  # Not 1.0!")
        print("        action = random_action()")
        
        print("\nStep 4: Verify policy is used")
        print("  Add logging:")
        print("    if action != 'query':")
        print("        print(f'Using learned policy: action {action}')")


def generate_reward_function_code():
    """Generate proper reward function for navigation."""
    return """
# ============================================================================
# REWARD FUNCTION FOR NAVIGATION TASK
# ============================================================================

# Add to brain_loop.py:

class BrainLoop:
    def __init__(self, body_loop, n_actions: int = 5, user_id: str = "robot"):
        # ... existing init ...
        
        # Navigation goal
        self.goal_position = np.array([5.0, 0.0])  # Set goal
        self.last_distance = None
    
    def _compute_reward(self, feedback: Dict) -> float:
        \"\"\"
        Compute reward based on progress toward goal.
        
        Reward structure:
        - Negative distance to goal (continuous shaping)
        - Bonus for reaching goal
        - Penalty for time (encourage speed)
        - Penalty for collisions (if available)
        \"\"\"
        # Get current position
        state = feedback['state']
        position = np.array(state[:2])
        
        # Distance to goal
        distance = np.linalg.norm(position - self.goal_position)
        
        # Base reward: negative distance (closer = higher reward)
        reward = -distance / 5.0
        
        # Progress reward: Did we get closer?
        if self.last_distance is not None:
            progress = self.last_distance - distance
            reward += progress * 2.0  # Reward progress
        
        self.last_distance = distance
        
        # Goal bonus
        if distance < 0.5:
            reward += 10.0  # Big bonus for reaching goal
            print("  GOAL REACHED!")
        
        # Time penalty (encourage efficiency)
        reward -= 0.01
        
        # Collision penalty (if you track collisions)
        # if feedback.get('collision', False):
        #     reward -= 5.0
        
        return float(reward)
    
    def run(self):
        rate = Rate(5)
        
        while not self.shutdown_flag:
            # ... get feedback ...
            
            # ... brain decision ...
            
            # CRITICAL: Compute proper reward
            reward = self._compute_reward(feedback)
            
            # Learn with this reward
            self.mercy.learn(action, reward)
            
            # ... rest of loop ...
"""


if __name__ == '__main__':
    print("\n" + "="*70)
    print("MERCY V3.1 - LEARNING PIPELINE DEBUGGER")
    print("="*70)
    
    Mercy23PercentDebugger.diagnose_23_percent_problem()
    
    print("\n[CODE FIX] Reward Function")
    print("-" * 70)
    print(generate_reward_function_code())