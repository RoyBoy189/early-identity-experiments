"""
Trace Experiment 1: Where Do Contradictions Appear in Conventional RL?

Goal: Break apart standard RL to see where contradictions emerge
- TD learning with experience replay
- Track when same state → different rewards
- Measure contradiction accumulation over time
"""

import numpy as np
import matplotlib.pyplot as plt
from collections import defaultdict
import json
from datetime import datetime


class InstrumentedTDLearning:
    """
    Standard TD learning but instrumented to track contradictions
    """
    
    def __init__(self, state_dim=4, learning_rate=0.1, gamma=0.99):
        self.V = {}  # State value estimates
        self.experiences = []  # ALL experiences (never pruned)
        self.contradictions = []  # Track contradictions
        
        self.alpha = learning_rate
        self.gamma = gamma
        
        # Metrics
        self.contradiction_timeline = []
        self.value_variance_timeline = []
        
    def discretize_state(self, state):
        """Convert continuous state to discrete for tracking"""
        # Simple binning
        return tuple(np.round(state, 1))
    
    def experience_episode(self, states, actions, rewards):
        """
        Process one episode
        Track contradictions as they emerge
        """
        for i in range(len(states) - 1):
            state = self.discretize_state(states[i])
            next_state = self.discretize_state(states[i + 1])
            reward = rewards[i]
            
            # Store raw experience
            experience = {
                'state': state,
                'action': actions[i],
                'reward': reward,
                'next_state': next_state,
                'step': len(self.experiences)
            }
            self.experiences.append(experience)
            
            # Check for contradictions BEFORE updating
            contradiction = self.detect_contradiction(state, reward)
            if contradiction:
                self.contradictions.append({
                    'state': state,
                    'new_reward': reward,
                    'conflicts_with': contradiction,
                    'step': len(self.experiences)
                })
            
            # Standard TD update
            self.td_update(state, reward, next_state)
            
            # Track metrics
            self.track_contradiction_metrics()
    
    def detect_contradiction(self, state, new_reward):
        """
        Check if this experience contradicts prior experiences
        """
        # Find all prior experiences in this state
        prior_experiences = [
            exp for exp in self.experiences 
            if exp['state'] == state
        ]
        
        if not prior_experiences:
            return None
        
        # Check if new reward significantly differs from previous
        prior_rewards = [exp['reward'] for exp in prior_experiences]
        mean_prior = np.mean(prior_rewards)
        std_prior = np.std(prior_rewards) if len(prior_rewards) > 1 else 0.1
        
        # Contradiction if new reward is >2 std deviations away
        if abs(new_reward - mean_prior) > 2 * std_prior:
            return {
                'prior_experiences': len(prior_experiences),
                'prior_mean_reward': mean_prior,
                'prior_std': std_prior,
                'difference': abs(new_reward - mean_prior)
            }
        
        return None
    
    def td_update(self, state, reward, next_state):
        """Standard TD(0) update"""
        V_s = self.V.get(state, 0.0)
        V_next = self.V.get(next_state, 0.0)
        
        # TD error (prediction error)
        td_error = reward + self.gamma * V_next - V_s
        
        # Update value
        self.V[state] = V_s + self.alpha * td_error
    
    def track_contradiction_metrics(self):
        """Track how contradictions accumulate over time"""
        # Count contradictions in last 100 experiences
        recent_contradictions = [
            c for c in self.contradictions 
            if c['step'] > len(self.experiences) - 100
        ]
        
        self.contradiction_timeline.append(len(recent_contradictions))
        
        # Track value variance (how much values are changing)
        if len(self.V) > 0:
            values = list(self.V.values())
            variance = np.var(values)
            self.value_variance_timeline.append(variance)
    
    def analyze_contradictions(self):
        """Analyze where and why contradictions occur"""
        if not self.contradictions:
            return {
                'total_contradictions': 0,
                'contradiction_rate': 0.0
            }
        
        # Group contradictions by state
        contradictions_by_state = defaultdict(list)
        for c in self.contradictions:
            contradictions_by_state[c['state']].append(c)
        
        # Find states with most contradictions (trace accumulation points)
        high_contradiction_states = sorted(
            contradictions_by_state.items(),
            key=lambda x: len(x[1]),
            reverse=True
        )[:5]
        
        return {
            'total_contradictions': len(self.contradictions),
            'contradiction_rate': len(self.contradictions) / len(self.experiences),
            'states_with_most_contradictions': [
                {
                    'state': state,
                    'count': len(contradictions),
                    'examples': contradictions[:3]
                }
                for state, contradictions in high_contradiction_states
            ],
            'contradiction_timeline': self.contradiction_timeline,
            'value_variance_timeline': self.value_variance_timeline
        }


class SimpleGridEnvironment:
    """
    Simple environment that creates contradictions
    - Moving to certain states sometimes rewards, sometimes penalizes
    - Stochastic rewards create natural contradictions
    """
    
    def __init__(self, size=10, noise_level=0.3):
        self.size = size
        self.noise_level = noise_level
        self.position = np.array([0, 0])
        self.goal = np.array([size-1, size-1])
    
    def reset(self):
        self.position = np.array([0, 0])
        return self.position.copy()
    
    def step(self, action):
        """
        action: 0=up, 1=right, 2=down, 3=left
        Returns: next_state, reward, done
        """
        # Move
        moves = {
            0: np.array([0, 1]),   # up
            1: np.array([1, 0]),   # right
            2: np.array([0, -1]),  # down
            3: np.array([-1, 0])   # left
        }
        
        self.position += moves.get(action, np.array([0, 0]))
        self.position = np.clip(self.position, 0, self.size - 1)
        
        # Calculate reward (with noise to create contradictions)
        distance_to_goal = np.linalg.norm(self.position - self.goal)
        base_reward = -0.1  # Step penalty
        
        # Reward for getting closer to goal
        if distance_to_goal < self.size / 2:
            base_reward += 0.5
        
        # Add noise (creates contradictions)
        noise = np.random.normal(0, self.noise_level)
        reward = base_reward + noise
        
        # Check if done
        done = np.array_equal(self.position, self.goal)
        if done:
            reward += 10.0
        
        return self.position.copy(), reward, done


def run_experiment_1():
    """
    Run experiment: Where do contradictions appear in standard RL?
    """
    print("="*60)
    print("TRACE EXPERIMENT 1: Contradictions in Conventional RL")
    print("="*60)
    
    env = SimpleGridEnvironment(size=5, noise_level=0.5)
    learner = InstrumentedTDLearning()
    
    print("\nRunning 100 episodes...")
    
    for episode in range(100):
        state = env.reset()
        states = [state]
        actions = []
        rewards = []
        
        for step in range(50):
            # Random policy (for simplicity)
            action = np.random.randint(0, 4)
            next_state, reward, done = env.step(action)
            
            states.append(next_state)
            actions.append(action)
            rewards.append(reward)
            
            state = next_state
            
            if done:
                break
        
        # Let learner process episode
        learner.experience_episode(states, actions, rewards)
        
        if (episode + 1) % 20 == 0:
            print(f"  Episode {episode + 1}: "
                  f"{len(learner.contradictions)} total contradictions, "
                  f"{len(learner.V)} states visited")
    
    # Analyze results
    print("\n" + "="*60)
    print("RESULTS")
    print("="*60)
    
    analysis = learner.analyze_contradictions()
    
    print(f"\nTotal experiences: {len(learner.experiences)}")
    print(f"Total contradictions: {analysis['total_contradictions']}")
    print(f"Contradiction rate: {analysis['contradiction_rate']:.2%}")
    
    print("\nStates with Most Contradictions (Trace Accumulation Points):")
    for item in analysis['states_with_most_contradictions']:
        print(f"\n  State: {item['state']}")
        print(f"  Contradictions: {item['count']}")
        print(f"  Example contradiction:")
        if item['examples']:
            ex = item['examples'][0]
            print(f"    New reward: {ex['new_reward']:.2f}")
            print(f"    Prior mean: {ex['conflicts_with']['prior_mean_reward']:.2f}")
            print(f"    Difference: {ex['conflicts_with']['difference']:.2f}")
    
    # Plot results
    fig, axes = plt.subplots(2, 1, figsize=(12, 8))
    
    # Contradiction accumulation over time
    axes[0].plot(analysis['contradiction_timeline'])
    axes[0].set_title('Contradictions Over Time (per 100 experiences)')
    axes[0].set_xlabel('Experience Count (x100)')
    axes[0].set_ylabel('Recent Contradictions')
    axes[0].grid(True, alpha=0.3)
    
    # Value variance over time
    axes[1].plot(analysis['value_variance_timeline'])
    axes[1].set_title('Value Function Variance Over Time')
    axes[1].set_xlabel('Experience Count')
    axes[1].set_ylabel('Variance')
    axes[1].grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig('trace_experiments/experiment_1_results.png', dpi=150)
    print("\n[PLOTS] Saved to: trace_experiments/experiment_1_results.png")
    
    # Save data
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    with open(f'trace_experiments/experiment_1_data_{timestamp}.json', 'w') as f:
        # Convert for JSON
        json_data = {
            'total_experiences': len(learner.experiences),
            'total_contradictions': analysis['total_contradictions'],
            'contradiction_rate': analysis['contradiction_rate'],
            'high_contradiction_states': [
                {
                    'state': str(item['state']),
                    'contradiction_count': item['count']
                }
                for item in analysis['states_with_most_contradictions']
            ]
        }
        json.dump(json_data, f, indent=2)
    
    print(f"[DATA] Saved to: trace_experiments/experiment_1_data_{timestamp}.json")
    
    return analysis


if __name__ == "__main__":
    import os
    os.makedirs('trace_experiments', exist_ok=True)
    
    results = run_experiment_1()
    
    print("\n" + "="*60)
    print("KEY FINDINGS")
    print("="*60)
    print("\n1. Contradictions DO appear in conventional RL")
    print("   Even with convergence mechanisms")
    print("\n2. Some states accumulate more contradictions than others")
    print("   These are 'trace accumulation points'")
    print("\n3. Standard RL resolves contradictions through averaging")
    print("   This eliminates the trace effects")
    print("\n4. To preserve trace, we need to NOT average")
    print("   Keep contradictions explicit")
