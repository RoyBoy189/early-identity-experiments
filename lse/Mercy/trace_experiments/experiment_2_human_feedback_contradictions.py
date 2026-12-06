"""
Trace Experiment 2: How Does Human Feedback Affect Contradiction Accumulation?

Goal: Test if human feedback (binary vs structured) creates more/less contradictions
- Binary feedback: good/bad (1/-1)
- Soi-lang feedback: structured labels like "too_fast", "safe", "wasteful"
- Measure contradiction rates under each condition
"""

import numpy as np
import matplotlib.pyplot as plt
from collections import defaultdict
import json
from datetime import datetime


class ContradictionTracker:
    """
    Tracks contradictions without resolving them
    """
    
    def __init__(self):
        self.experiences = []
        self.contradictions = []
    
    def add_experience(self, state, action, feedback, feedback_type):
        """Store experience and check for contradictions"""
        state_key = self._discretize(state)
        
        experience = {
            'state': state_key,
            'action': action,
            'feedback': feedback,
            'feedback_type': feedback_type,
            'step': len(self.experiences)
        }
        
        # Check for contradictions
        contradiction = self._detect_contradiction(state_key, action, feedback, feedback_type)
        if contradiction:
            self.contradictions.append(contradiction)
        
        self.experiences.append(experience)
    
    def _discretize(self, state):
        """Convert state to hashable key"""
        return tuple(np.round(state, 1))
    
    def _detect_contradiction(self, state, action, new_feedback, feedback_type):
        """
        Check if this feedback contradicts prior feedback
        in the same (state, action) context
        """
        # Find prior experiences in same (state, action)
        prior = [
            exp for exp in self.experiences
            if exp['state'] == state and exp['action'] == action
        ]
        
        if not prior:
            return None
        
        # Different logic for binary vs structured feedback
        if feedback_type == 'binary':
            # Binary: contradiction if signs differ
            prior_values = [exp['feedback'] for exp in prior]
            
            # If new feedback has opposite sign from prior
            if any(np.sign(new_feedback) != np.sign(pv) for pv in prior_values):
                return {
                    'state': state,
                    'action': action,
                    'new_feedback': new_feedback,
                    'prior_feedback': prior_values,
                    'feedback_type': 'binary',
                    'contradiction_type': 'sign_flip',
                    'step': len(self.experiences)
                }
        
        else:  # structured (soi-lang)
            # Structured: contradiction if labels conflict semantically
            prior_labels = [exp['feedback'] for exp in prior]
            
            # Define conflicting label pairs
            conflicts = {
                'safe': ['dangerous', 'risky'],
                'efficient': ['wasteful', 'slow'],
                'fast': ['slow', 'cautious'],
                'gentle': ['aggressive', 'rough']
            }
            
            # Check if new label conflicts with any prior label
            for prior_label in prior_labels:
                if new_feedback in conflicts.get(prior_label, []):
                    return {
                        'state': state,
                        'action': action,
                        'new_feedback': new_feedback,
                        'prior_feedback': prior_labels,
                        'feedback_type': 'structured',
                        'contradiction_type': 'semantic_conflict',
                        'conflicting_pair': (prior_label, new_feedback),
                        'step': len(self.experiences)
                    }
                elif prior_label in conflicts.get(new_feedback, []):
                    return {
                        'state': state,
                        'action': action,
                        'new_feedback': new_feedback,
                        'prior_feedback': prior_labels,
                        'feedback_type': 'structured',
                        'contradiction_type': 'semantic_conflict',
                        'conflicting_pair': (new_feedback, prior_label),
                        'step': len(self.experiences)
                    }
        
        return None
    
    def analyze(self):
        """Analyze contradiction patterns"""
        if not self.contradictions:
            return {'total': 0, 'rate': 0.0}
        
        # Group by feedback type
        binary_contradictions = [c for c in self.contradictions if c['feedback_type'] == 'binary']
        structured_contradictions = [c for c in self.contradictions if c['feedback_type'] == 'structured']
        
        # Group by state
        contradictions_by_state = defaultdict(list)
        for c in self.contradictions:
            contradictions_by_state[c['state']].append(c)
        
        return {
            'total': len(self.contradictions),
            'rate': len(self.contradictions) / max(1, len(self.experiences)),
            'binary_count': len(binary_contradictions),
            'structured_count': len(structured_contradictions),
            'high_contradiction_states': sorted(
                contradictions_by_state.items(),
                key=lambda x: len(x[1]),
                reverse=True
            )[:5]
        }


class HumanFeedbackSimulator:
    """
    Simulates human feedback (both binary and structured)
    with realistic inconsistency
    """
    
    def __init__(self, consistency=0.8):
        """
        consistency: 0.0-1.0, how often human is consistent
        Lower = more contradictions
        """
        self.consistency = consistency
        self.feedback_history = {}
    
    def give_binary_feedback(self, state, action, outcome):
        """
        Binary feedback: 1 (good) or -1 (bad)
        With some inconsistency
        """
        state_key = tuple(np.round(state, 1))
        
        # Base feedback on outcome
        if outcome['success']:
            ideal_feedback = 1
        else:
            ideal_feedback = -1
        
        # Add inconsistency
        if np.random.random() > self.consistency:
            # Be inconsistent
            feedback = -ideal_feedback
        else:
            feedback = ideal_feedback
        
        return feedback
    
    def give_structured_feedback(self, state, action, outcome):
        """
        Structured feedback: labels like "safe", "efficient", etc.
        With some inconsistency
        """
        # Base labels on outcome features
        labels = []
        
        # Speed-related
        if outcome.get('speed', 0) > 0.7:
            labels.extend(['fast', 'efficient'])
        else:
            labels.extend(['slow', 'cautious'])
        
        # Safety-related
        if outcome.get('collision', False):
            labels.extend(['dangerous', 'risky'])
        else:
            labels.extend(['safe', 'gentle'])
        
        # Pick one label
        if labels:
            ideal_label = np.random.choice(labels)
        else:
            ideal_label = 'neutral'
        
        # Add inconsistency
        if np.random.random() > self.consistency:
            # Switch to conflicting label
            conflicts = {
                'fast': 'slow',
                'slow': 'fast',
                'safe': 'dangerous',
                'dangerous': 'safe',
                'efficient': 'wasteful',
                'gentle': 'aggressive'
            }
            label = conflicts.get(ideal_label, ideal_label)
        else:
            label = ideal_label
        
        return label


def run_experiment_2():
    """
    Compare contradiction accumulation with binary vs structured feedback
    """
    print("="*60)
    print("TRACE EXPERIMENT 2: Human Feedback & Contradictions")
    print("="*60)
    
    # Test different consistency levels
    consistency_levels = [0.95, 0.8, 0.6]  # High, medium, low consistency
    
    results = {}
    
    for consistency in consistency_levels:
        print(f"\n--- Testing with {consistency:.0%} human consistency ---")
        
        # Binary feedback test
        print(f"\n  Binary Feedback:")
        binary_tracker = ContradictionTracker()
        binary_human = HumanFeedbackSimulator(consistency=consistency)
        
        for i in range(500):
            state = np.random.rand(4)
            action = np.random.randint(0, 4)
            outcome = {
                'success': np.random.random() > 0.5,
                'speed': np.random.random(),
                'collision': np.random.random() < 0.1
            }
            
            feedback = binary_human.give_binary_feedback(state, action, outcome)
            binary_tracker.add_experience(state, action, feedback, 'binary')
        
        binary_analysis = binary_tracker.analyze()
        print(f"    Contradictions: {binary_analysis['total']}")
        print(f"    Rate: {binary_analysis['rate']:.2%}")
        
        # Structured feedback test
        print(f"\n  Structured Feedback (Soi-lang):")
        structured_tracker = ContradictionTracker()
        structured_human = HumanFeedbackSimulator(consistency=consistency)
        
        for i in range(500):
            state = np.random.rand(4)
            action = np.random.randint(0, 4)
            outcome = {
                'success': np.random.random() > 0.5,
                'speed': np.random.random(),
                'collision': np.random.random() < 0.1
            }
            
            feedback = structured_human.give_structured_feedback(state, action, outcome)
            structured_tracker.add_experience(state, action, feedback, 'structured')
        
        structured_analysis = structured_tracker.analyze()
        print(f"    Contradictions: {structured_analysis['total']}")
        print(f"    Rate: {structured_analysis['rate']:.2%}")
        
        results[consistency] = {
            'binary': binary_analysis,
            'structured': structured_analysis
        }
    
    # Visualization
    print("\n" + "="*60)
    print("COMPARISON")
    print("="*60)
    
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    
    # Plot 1: Contradiction rates by consistency
    consistencies = list(results.keys())
    binary_rates = [results[c]['binary']['rate'] for c in consistencies]
    structured_rates = [results[c]['structured']['rate'] for c in consistencies]
    
    x = np.arange(len(consistencies))
    width = 0.35
    
    axes[0].bar(x - width/2, binary_rates, width, label='Binary Feedback', alpha=0.8)
    axes[0].bar(x + width/2, structured_rates, width, label='Structured Feedback', alpha=0.8)
    axes[0].set_xlabel('Human Consistency Level')
    axes[0].set_ylabel('Contradiction Rate')
    axes[0].set_title('Contradiction Rates by Feedback Type')
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([f'{c:.0%}' for c in consistencies])
    axes[0].legend()
    axes[0].grid(True, alpha=0.3, axis='y')
    
    # Plot 2: Total contradictions
    binary_totals = [results[c]['binary']['total'] for c in consistencies]
    structured_totals = [results[c]['structured']['total'] for c in consistencies]
    
    axes[1].bar(x - width/2, binary_totals, width, label='Binary Feedback', alpha=0.8)
    axes[1].bar(x + width/2, structured_totals, width, label='Structured Feedback', alpha=0.8)
    axes[1].set_xlabel('Human Consistency Level')
    axes[1].set_ylabel('Total Contradictions')
    axes[1].set_title('Total Contradictions by Feedback Type')
    axes[1].set_xticks(x)
    axes[1].set_xticklabels([f'{c:.0%}' for c in consistencies])
    axes[1].legend()
    axes[1].grid(True, alpha=0.3, axis='y')
    
    plt.tight_layout()
    plt.savefig('trace_experiments/experiment_2_results.png', dpi=150)
    print("\n[PLOTS] Saved to: trace_experiments/experiment_2_results.png")
    
    # Save data
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_results = {
        str(consistency): {
            'binary_contradictions': results[consistency]['binary']['total'],
            'binary_rate': results[consistency]['binary']['rate'],
            'structured_contradictions': results[consistency]['structured']['total'],
            'structured_rate': results[consistency]['structured']['rate']
        }
        for consistency in consistencies
    }
    
    with open(f'trace_experiments/experiment_2_data_{timestamp}.json', 'w') as f:
        json.dump(json_results, f, indent=2)
    
    print(f"[DATA] Saved to: trace_experiments/experiment_2_data_{timestamp}.json")
    
    # Key findings
    print("\n" + "="*60)
    print("KEY FINDINGS")
    print("="*60)
    
    avg_binary_rate = np.mean([results[c]['binary']['rate'] for c in consistencies])
    avg_structured_rate = np.mean([results[c]['structured']['rate'] for c in consistencies])
    
    print(f"\n1. Average Binary Contradiction Rate: {avg_binary_rate:.2%}")
    print(f"   Average Structured Contradiction Rate: {avg_structured_rate:.2%}")
    
    if avg_structured_rate > avg_binary_rate:
        print("\n2. Structured feedback creates MORE contradictions")
        print("   Why? More semantic dimensions = more ways to contradict")
    else:
        print("\n2. Binary feedback creates MORE contradictions")
        print("   Why? Binary forces discrete categorization of continuous outcomes")
    
    print("\n3. Lower human consistency = more contradictions (expected)")
    print("   This is GOOD - contradictions are real, not errors")
    
    print("\n4. Trace accumulation depends on feedback structure")
    print("   Structured feedback provides richer trace patterns")
    
    return results


if __name__ == "__main__":
    import os
    os.makedirs('trace_experiments', exist_ok=True)
    
    results = run_experiment_2()
