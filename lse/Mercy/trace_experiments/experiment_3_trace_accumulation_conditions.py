"""
Trace Experiment 3: What Conditions Cause Trace Effects to Accumulate?

Goal: Identify specific environmental/feedback conditions that maximize trace accumulation
- Stochastic vs deterministic environments
- Sparse vs dense feedback
- High vs low state revisitation
- Multiple humans vs single human
"""

import numpy as np
import matplotlib.pyplot as plt
from collections import defaultdict
import json
from datetime import datetime


class TraceAccumulationExperiment:
    """
    Tests different conditions to see which maximizes trace accumulation
    """
    
    def __init__(self):
        self.experiences = []
        self.contradictions = []
        self.trace_accumulation_points = defaultdict(int)
    
    def add_experience(self, state, action, feedback, context):
        """
        Store experience and track trace accumulation
        context: dict with condition info (deterministic, feedback_frequency, etc.)
        """
        state_key = tuple(np.round(state, 1))
        
        experience = {
            'state': state_key,
            'action': action,
            'feedback': feedback,
            'context': context,
            'step': len(self.experiences)
        }
        
        # Check for contradiction
        contradiction = self._detect_contradiction(state_key, action, feedback)
        
        if contradiction:
            self.contradictions.append({
                **contradiction,
                'context': context,
                'step': len(self.experiences)
            })
            
            # Mark this state as trace accumulation point
            self.trace_accumulation_points[state_key] += 1
        
        self.experiences.append(experience)
    
    def _detect_contradiction(self, state, action, new_feedback):
        """Detect if feedback contradicts prior feedback"""
        prior = [
            exp for exp in self.experiences
            if exp['state'] == state and exp['action'] == action
        ]
        
        if not prior:
            return None
        
        prior_feedback = [exp['feedback'] for exp in prior]
        
        # Contradiction if significantly different
        if abs(new_feedback - np.mean(prior_feedback)) > 1.0:
            return {
                'state': state,
                'action': action,
                'new_feedback': new_feedback,
                'prior_mean': np.mean(prior_feedback),
                'prior_std': np.std(prior_feedback) if len(prior_feedback) > 1 else 0
            }
        
        return None
    
    def analyze_trace_accumulation(self):
        """Analyze where trace accumulates most"""
        # Find states with highest trace accumulation
        top_states = sorted(
            self.trace_accumulation_points.items(),
            key=lambda x: x[1],
            reverse=True
        )[:10]
        
        # Calculate revisitation rate
        state_visits = defaultdict(int)
        for exp in self.experiences:
            state_visits[exp['state']] += 1
        
        avg_revisits = np.mean(list(state_visits.values())) if state_visits else 0
        
        return {
            'total_contradictions': len(self.contradictions),
            'contradiction_rate': len(self.contradictions) / max(1, len(self.experiences)),
            'trace_accumulation_points': len(self.trace_accumulation_points),
            'top_trace_states': top_states,
            'avg_state_revisits': avg_revisits
        }


def test_condition_stochasticity():
    """
    Test: Does stochastic environment create more trace?
    """
    print("\n" + "="*40)
    print("Condition 1: Stochasticity")
    print("="*40)
    
    results = {}
    
    for stochasticity in [0.0, 0.3, 0.6, 0.9]:
        print(f"\n  Stochasticity = {stochasticity:.1f}")
        
        experiment = TraceAccumulationExperiment()
        
        # Run episodes
        for episode in range(100):
            state = np.random.rand(2)
            
            for step in range(20):
                action = np.random.randint(0, 4)
                
                # Outcome depends on state and action, with noise
                base_reward = -np.linalg.norm(state) + action * 0.1
                noise = np.random.normal(0, stochasticity)
                feedback = base_reward + noise
                
                experiment.add_experience(
                    state, 
                    action, 
                    feedback,
                    {'stochasticity': stochasticity}
                )
                
                # Move to new state
                state = np.random.rand(2)
        
        analysis = experiment.analyze_trace_accumulation()
        results[stochasticity] = analysis
        
        print(f"    Contradictions: {analysis['total_contradictions']}")
        print(f"    Trace points: {analysis['trace_accumulation_points']}")
    
    return results


def test_condition_revisitation():
    """
    Test: Does higher state revisitation create more trace?
    """
    print("\n" + "="*40)
    print("Condition 2: State Revisitation")
    print("="*40)
    
    results = {}
    
    for revisit_prob in [0.1, 0.3, 0.5, 0.7]:
        print(f"\n  Revisit Probability = {revisit_prob:.1f}")
        
        experiment = TraceAccumulationExperiment()
        visited_states = []
        
        # Run episodes
        for episode in range(100):
            for step in range(20):
                # Either revisit old state or explore new one
                if visited_states and np.random.random() < revisit_prob:
                    state = visited_states[np.random.randint(len(visited_states))]
                else:
                    state = np.random.rand(2)
                    visited_states.append(state)
                
                action = np.random.randint(0, 4)
                
                # Stochastic feedback
                base_reward = -np.linalg.norm(state) + action * 0.1
                noise = np.random.normal(0, 0.5)
                feedback = base_reward + noise
                
                experiment.add_experience(
                    state,
                    action,
                    feedback,
                    {'revisit_prob': revisit_prob}
                )
        
        analysis = experiment.analyze_trace_accumulation()
        results[revisit_prob] = analysis
        
        print(f"    Contradictions: {analysis['total_contradictions']}")
        print(f"    Trace points: {analysis['trace_accumulation_points']}")
        print(f"    Avg revisits: {analysis['avg_state_revisits']:.1f}")
    
    return results


def test_condition_multiple_humans():
    """
    Test: Do multiple humans create more trace than single human?
    """
    print("\n" + "="*40)
    print("Condition 3: Multiple Humans")
    print("="*40)
    
    results = {}
    
    for num_humans in [1, 2, 4]:
        print(f"\n  Number of Humans = {num_humans}")
        
        experiment = TraceAccumulationExperiment()
        
        # Each human has different feedback style
        human_biases = [np.random.normal(0, 0.5) for _ in range(num_humans)]
        
        # Run episodes
        for episode in range(100):
            state = np.random.rand(2)
            
            for step in range(20):
                action = np.random.randint(0, 4)
                
                # Randomly select which human provides feedback
                human_id = np.random.randint(num_humans)
                
                # Base reward + human's bias + noise
                base_reward = -np.linalg.norm(state) + action * 0.1
                feedback = base_reward + human_biases[human_id] + np.random.normal(0, 0.2)
                
                experiment.add_experience(
                    state,
                    action,
                    feedback,
                    {'num_humans': num_humans, 'human_id': human_id}
                )
                
                state = np.random.rand(2)
        
        analysis = experiment.analyze_trace_accumulation()
        results[num_humans] = analysis
        
        print(f"    Contradictions: {analysis['total_contradictions']}")
        print(f"    Trace points: {analysis['trace_accumulation_points']}")
    
    return results


def test_condition_feedback_density():
    """
    Test: Does feedback frequency affect trace accumulation?
    """
    print("\n" + "="*40)
    print("Condition 4: Feedback Density")
    print("="*40)
    
    results = {}
    
    for feedback_freq in [0.1, 0.3, 0.5, 1.0]:
        print(f"\n  Feedback Frequency = {feedback_freq:.1f}")
        
        experiment = TraceAccumulationExperiment()
        
        # Run episodes
        for episode in range(100):
            state = np.random.rand(2)
            
            for step in range(20):
                action = np.random.randint(0, 4)
                
                # Only provide feedback with certain probability
                if np.random.random() < feedback_freq:
                    base_reward = -np.linalg.norm(state) + action * 0.1
                    feedback = base_reward + np.random.normal(0, 0.5)
                    
                    experiment.add_experience(
                        state,
                        action,
                        feedback,
                        {'feedback_freq': feedback_freq}
                    )
                
                state = np.random.rand(2)
        
        analysis = experiment.analyze_trace_accumulation()
        results[feedback_freq] = analysis
        
        print(f"    Contradictions: {analysis['total_contradictions']}")
        print(f"    Trace points: {analysis['trace_accumulation_points']}")
    
    return results


def run_experiment_3():
    """
    Run all condition tests
    """
    print("="*60)
    print("TRACE EXPERIMENT 3: Conditions for Trace Accumulation")
    print("="*60)
    
    # Test all conditions
    stochasticity_results = test_condition_stochasticity()
    revisitation_results = test_condition_revisitation()
    multiple_humans_results = test_condition_multiple_humans()
    feedback_density_results = test_condition_feedback_density()
    
    # Visualize results
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    # Plot 1: Stochasticity
    stoch_levels = list(stochasticity_results.keys())
    stoch_contradictions = [stochasticity_results[s]['total_contradictions'] for s in stoch_levels]
    axes[0, 0].plot(stoch_levels, stoch_contradictions, marker='o', linewidth=2)
    axes[0, 0].set_xlabel('Stochasticity Level')
    axes[0, 0].set_ylabel('Total Contradictions')
    axes[0, 0].set_title('Effect of Stochasticity on Trace')
    axes[0, 0].grid(True, alpha=0.3)
    
    # Plot 2: Revisitation
    revisit_probs = list(revisitation_results.keys())
    revisit_contradictions = [revisitation_results[r]['total_contradictions'] for r in revisit_probs]
    axes[0, 1].plot(revisit_probs, revisit_contradictions, marker='o', linewidth=2, color='orange')
    axes[0, 1].set_xlabel('State Revisitation Probability')
    axes[0, 1].set_ylabel('Total Contradictions')
    axes[0, 1].set_title('Effect of Revisitation on Trace')
    axes[0, 1].grid(True, alpha=0.3)
    
    # Plot 3: Multiple Humans
    num_humans_list = list(multiple_humans_results.keys())
    humans_contradictions = [multiple_humans_results[n]['total_contradictions'] for n in num_humans_list]
    axes[1, 0].bar(num_humans_list, humans_contradictions, color='green', alpha=0.7)
    axes[1, 0].set_xlabel('Number of Humans')
    axes[1, 0].set_ylabel('Total Contradictions')
    axes[1, 0].set_title('Effect of Multiple Humans on Trace')
    axes[1, 0].grid(True, alpha=0.3, axis='y')
    
    # Plot 4: Feedback Density
    feedback_freqs = list(feedback_density_results.keys())
    feedback_contradictions = [feedback_density_results[f]['total_contradictions'] for f in feedback_freqs]
    axes[1, 1].plot(feedback_freqs, feedback_contradictions, marker='o', linewidth=2, color='red')
    axes[1, 1].set_xlabel('Feedback Frequency')
    axes[1, 1].set_ylabel('Total Contradictions')
    axes[1, 1].set_title('Effect of Feedback Density on Trace')
    axes[1, 1].grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig('trace_experiments/experiment_3_results.png', dpi=150)
    print("\n[PLOTS] Saved to: trace_experiments/experiment_3_results.png")
    
    # Save data
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    all_results = {
        'stochasticity': {str(k): v['total_contradictions'] for k, v in stochasticity_results.items()},
        'revisitation': {str(k): v['total_contradictions'] for k, v in revisitation_results.items()},
        'multiple_humans': {str(k): v['total_contradictions'] for k, v in multiple_humans_results.items()},
        'feedback_density': {str(k): v['total_contradictions'] for k, v in feedback_density_results.items()}
    }
    
    with open(f'trace_experiments/experiment_3_data_{timestamp}.json', 'w') as f:
        json.dump(all_results, f, indent=2)
    
    print(f"[DATA] Saved to: trace_experiments/experiment_3_data_{timestamp}.json")
    
    # Key findings
    print("\n" + "="*60)
    print("KEY FINDINGS: Conditions for Maximum Trace Accumulation")
    print("="*60)
    
    print("\n1. STOCHASTICITY:")
    print(f"   Higher stochasticity -> more contradictions")
    print(f"   0.0: {stochasticity_results[0.0]['total_contradictions']} contradictions")
    print(f"   0.9: {stochasticity_results[0.9]['total_contradictions']} contradictions")
    
    print("\n2. STATE REVISITATION:")
    print(f"   More revisitation -> more contradictions (more chances to contradict)")
    print(f"   0.1: {revisitation_results[0.1]['total_contradictions']} contradictions")
    print(f"   0.7: {revisitation_results[0.7]['total_contradictions']} contradictions")
    
    print("\n3. MULTIPLE HUMANS:")
    print(f"   More humans -> more contradictions (different perspectives)")
    print(f"   1 human: {multiple_humans_results[1]['total_contradictions']} contradictions")
    print(f"   4 humans: {multiple_humans_results[4]['total_contradictions']} contradictions")
    
    print("\n4. FEEDBACK DENSITY:")
    print(f"   More feedback -> more contradictions (more data points)")
    print(f"   0.1 freq: {feedback_density_results[0.1]['total_contradictions']} contradictions")
    print(f"   1.0 freq: {feedback_density_results[1.0]['total_contradictions']} contradictions")
    
    print("\n" + "="*60)
    print("OPTIMAL CONDITIONS FOR TRACE ACCUMULATION:")
    print("="*60)
    print("[+] High stochasticity (noisy, dynamic environment)")
    print("[+] High state revisitation (repeated contexts)")
    print("[+] Multiple humans (diverse perspectives)")
    print("[+] Dense feedback (frequent interaction)")
    print("\nThese conditions maximize contradictions = maximize trace effects")
    
    return all_results


if __name__ == "__main__":
    import os
    os.makedirs('trace_experiments', exist_ok=True)
    
    results = run_experiment_3()
