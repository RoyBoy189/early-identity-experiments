"""
Neuroscience & Turing-Inspired Experiments for Mercy

Based on:
1. Neuroscience: Hebbian learning, synaptic plasticity, memory consolidation
2. Turing: Imitation game, learning machines, child machines
3. Cognitive Science: Spacing effect, interleaving, retrieval practice

Goal: Find what actually improves Mercy's performance
"""

import sys
import os
import numpy as np
import random
from typing import Dict, List, Tuple
from collections import defaultdict, deque

# Add parent directory to path
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parent_dir)

from optimized_mercy import OptimizedMercy, create_optimized_mercy


# ============================================================================
# EXPERIMENT 1: HEBBIAN LEARNING - "Neurons that fire together, wire together"
# ============================================================================

class HebbianBooster:
    """
    Strengthen connections between context-action pairs that succeed together
    
    Neuroscience: Hebbian plasticity - successful associations get reinforced
    """
    
    def __init__(self, mercy):
        self.mercy = mercy
        self.association_strength = defaultdict(lambda: defaultdict(float))
        self.success_history = deque(maxlen=100)
    
    def learn_with_hebbian(self, context, action, outcome):
        """Learn with Hebbian reinforcement"""
        
        # Standard learning
        self.mercy.learn(context, action, outcome)
        
        # Hebbian: Strengthen successful associations
        ctx_key = self._hash_context(context)
        
        if outcome.get('success', False):
            # Strengthen this association
            self.association_strength[ctx_key][action] += 0.1
            
            # Also strengthen similar contexts (generalization)
            for similar_ctx in self._get_similar_contexts(context):
                similar_key = self._hash_context(similar_ctx)
                self.association_strength[similar_key][action] += 0.05
        else:
            # Weaken failed associations
            self.association_strength[ctx_key][action] -= 0.05
    
    def decide_with_hebbian(self, context):
        """Use Hebbian associations to bias decisions"""
        
        # Get base decision
        action, reason = self.mercy.decide(context, 0.0)
        
        # Check Hebbian associations
        ctx_key = self._hash_context(context)
        if ctx_key in self.association_strength:
            # Find strongest association
            best_action = max(
                self.association_strength[ctx_key].items(),
                key=lambda x: x[1],
                default=(action, 0)
            )[0]
            
            # Use it if strong enough
            if self.association_strength[ctx_key][best_action] > 0.3:
                return best_action, 'hebbian_association'
        
        return action, reason
    
    def _hash_context(self, ctx):
        return f"{ctx['location']}_{ctx['energy_level']}_{ctx['task']}"
    
    def _get_similar_contexts(self, context):
        """Get contexts similar to this one"""
        similar = []
        
        # Same energy and task, different location
        for loc in range(5):
            if loc != context['location']:
                similar.append({
                    'location': loc,
                    'energy_level': context['energy_level'],
                    'task': context['task']
                })
        
        return similar[:3]  # Limit to 3


# ============================================================================
# EXPERIMENT 2: SPACING EFFECT - Distributed practice beats massed practice
# ============================================================================

class SpacedRepetitionLearner:
    """
    Learn contexts with spaced repetition (like Anki flashcards)
    
    Neuroscience: Spacing effect - distributed practice improves retention
    """
    
    def __init__(self, mercy, all_contexts):
        self.mercy = mercy
        self.all_contexts = all_contexts
        
        # Track when each context was last seen
        self.last_seen = {}
        self.review_intervals = defaultdict(lambda: 1)  # Start with interval of 1
        self.success_counts = defaultdict(int)
    
    def select_context_spaced(self, episode):
        """Select context using spaced repetition algorithm"""
        
        # Find contexts that are "due" for review
        due_contexts = []
        
        for ctx in self.all_contexts:
            ctx_key = self._hash_context(ctx)
            
            if ctx_key not in self.last_seen:
                # Never seen - high priority
                due_contexts.append((ctx, 1000))
            else:
                # Check if due for review
                episodes_since = episode - self.last_seen[ctx_key]
                interval = self.review_intervals[ctx_key]
                
                if episodes_since >= interval:
                    # Due for review
                    urgency = episodes_since / interval
                    due_contexts.append((ctx, urgency))
        
        if due_contexts:
            # Select most urgent
            due_contexts.sort(key=lambda x: x[1], reverse=True)
            return due_contexts[0][0]
        else:
            # All up to date, pick random
            return random.choice(self.all_contexts)
    
    def update_spacing(self, context, success):
        """Update spacing intervals based on success"""
        
        ctx_key = self._hash_context(context)
        
        if success:
            # Success: Increase interval (space it out more)
            self.review_intervals[ctx_key] *= 2
            self.success_counts[ctx_key] += 1
        else:
            # Failure: Reset to short interval (review soon)
            self.review_intervals[ctx_key] = max(1, self.review_intervals[ctx_key] // 2)
    
    def _hash_context(self, ctx):
        return f"{ctx['location']}_{ctx['energy_level']}_{ctx['task']}"


# ============================================================================
# EXPERIMENT 3: INTERLEAVING - Mix different types of problems
# ============================================================================

class InterleavedLearner:
    """
    Interleave different task types instead of blocking
    
    Cognitive Science: Interleaving improves discrimination and transfer
    """
    
    def __init__(self, all_contexts):
        self.all_contexts = all_contexts
        
        # Group by task type
        self.by_task = defaultdict(list)
        for ctx in all_contexts:
            self.by_task[ctx['task']].append(ctx)
        
        self.last_task = None
    
    def select_context_interleaved(self):
        """Select context ensuring task variety"""
        
        # Get tasks different from last one
        available_tasks = [t for t in self.by_task.keys() if t != self.last_task]
        
        if not available_tasks:
            available_tasks = list(self.by_task.keys())
        
        # Pick random task
        task = random.choice(available_tasks)
        self.last_task = task
        
        # Pick random context from that task
        return random.choice(self.by_task[task])


# ============================================================================
# EXPERIMENT 4: TURING'S "CHILD MACHINE" - Start simple, increase complexity
# ============================================================================

class ChildMachineLearner:
    """
    Turing's idea: Start with simple "child machine" and let it learn
    
    Philosophy: Begin with simple tasks, gradually increase complexity
    """
    
    def __init__(self, all_contexts):
        self.all_contexts = all_contexts
        
        # Rank contexts by difficulty
        self.difficulty_ranked = self._rank_by_difficulty(all_contexts)
        self.current_difficulty = 0.0  # 0 = easiest, 1 = hardest
    
    def _rank_by_difficulty(self, contexts):
        """Rank contexts by estimated difficulty"""
        
        ranked = []
        
        for ctx in contexts:
            # Difficulty factors
            difficulty = 0.0
            
            # Task difficulty
            task_diff = {'navigate': 0.0, 'fetch': 0.3, 'clean': 0.6}
            difficulty += task_diff[ctx['task']]
            
            # Energy mismatch difficulty
            # (Low energy is easier to handle than high energy)
            energy_diff = {'low': 0.0, 'medium': 0.2, 'high': 0.4}
            difficulty += energy_diff[ctx['energy_level']]
            
            ranked.append((ctx, difficulty))
        
        # Sort by difficulty
        ranked.sort(key=lambda x: x[1])
        
        return ranked
    
    def select_context_progressive(self, episode, total_episodes):
        """Select context based on progressive difficulty"""
        
        # Gradually increase difficulty
        progress = episode / total_episodes
        self.current_difficulty = progress
        
        # Select from appropriate difficulty range
        max_difficulty = progress * 1.0  # Scale from 0 to 1
        
        available = [
            ctx for ctx, diff in self.difficulty_ranked
            if diff <= max_difficulty
        ]
        
        if not available:
            available = [self.difficulty_ranked[0][0]]
        
        return random.choice(available)


# ============================================================================
# EXPERIMENT 5: SLEEP CONSOLIDATION - Periodic "offline" learning
# ============================================================================

class SleepConsolidation:
    """
    Simulate sleep consolidation - replay and strengthen memories
    
    Neuroscience: Sleep consolidates memories, strengthens important ones
    """
    
    def __init__(self, mercy):
        self.mercy = mercy
        self.memory_buffer = []
    
    def store_experience(self, context, action, outcome):
        """Store experience for later consolidation"""
        
        self.memory_buffer.append({
            'context': context,
            'action': action,
            'outcome': outcome,
            'importance': 1.0 if outcome.get('success') else 0.5
        })
    
    def consolidate(self, n_replays=10):
        """Consolidate memories (like sleep)"""
        
        if len(self.memory_buffer) < 10:
            return
        
        # Sample important memories
        weights = [exp['importance'] for exp in self.memory_buffer]
        total_weight = sum(weights)
        probs = [w / total_weight for w in weights]
        
        # Replay important experiences
        replays = np.random.choice(
            len(self.memory_buffer),
            size=min(n_replays, len(self.memory_buffer)),
            replace=False,
            p=probs
        )
        
        for idx in replays:
            exp = self.memory_buffer[idx]
            # Re-learn with emphasis
            self.mercy.learn(exp['context'], exp['action'], exp['outcome'])


# ============================================================================
# EXPERIMENT RUNNER
# ============================================================================

def simulate_outcome(context, action):
    """Standard outcome simulation"""
    energy = context['energy_level']
    energy_action_match = {'low': 0, 'medium': 1, 'high': 2}
    optimal_action = energy_action_match[energy]
    
    if action == optimal_action:
        success_prob = 0.85
    elif abs(action - optimal_action) == 1:
        success_prob = 0.60
    else:
        success_prob = 0.25
    
    task_difficulty = {'navigate': 1.0, 'fetch': 0.9, 'clean': 0.85}
    success_prob *= task_difficulty[context['task']]
    
    success = np.random.random() < success_prob
    return {'success': success, 'collision': not success and action == 2}


def run_experiment(experiment_name, train_fn, test_contexts, episodes=400):
    """Run a single experiment"""
    
    print(f"\n{'='*80}")
    print(f"EXPERIMENT: {experiment_name}")
    print(f"{'='*80}")
    
    # Train
    train_results = train_fn(episodes)
    
    # Test
    test_results = []
    mercy = train_results['mercy']
    
    for ctx in test_contexts:
        action, _ = mercy.decide(ctx, 0.0)
        outcome = simulate_outcome(ctx, action)
        test_results.append(outcome['success'])
    
    train_success = train_results['train_success']
    test_success = np.mean(test_results)
    
    print(f"\nResults:")
    print(f"  Training: {train_success:.1%}")
    print(f"  Test: {test_success:.1%}")
    print(f"  Gap: {(train_success - test_success):.1%}")
    
    return {
        'name': experiment_name,
        'train': train_success,
        'test': test_success,
        'gap': train_success - test_success
    }


def run_all_experiments(n_trials=3):
    """Run all experiments and compare"""
    
    print("="*80)
    print("NEUROSCIENCE & TURING-INSPIRED EXPERIMENTS")
    print("="*80)
    
    # Generate contexts
    random.seed(42)
    all_contexts = [
        {'location': loc, 'energy_level': energy, 'task': task}
        for loc in range(5)
        for energy in ['low', 'medium', 'high']
        for task in ['navigate', 'fetch', 'clean']
    ]
    
    random.shuffle(all_contexts)
    split_idx = int(len(all_contexts) * 0.7)
    train_contexts = all_contexts[:split_idx]
    test_contexts = all_contexts[split_idx:]
    
    print(f"\nContexts: {len(all_contexts)} total ({len(train_contexts)} train, {len(test_contexts)} test)")
    
    experiments = []
    
    for trial in range(n_trials):
        print(f"\n{'='*80}")
        print(f"TRIAL {trial + 1}/{n_trials}")
        print(f"{'='*80}")
        
        # Baseline
        def baseline_train(episodes):
            mercy = create_optimized_mercy()
            for ep in range(episodes):
                ctx = random.choice(train_contexts)
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome(ctx, action)
                mercy.learn(ctx, action, outcome)
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = run_experiment("Baseline", baseline_train, test_contexts)
        experiments.append(result)
        
        # Experiment 1: Hebbian
        def hebbian_train(episodes):
            mercy = create_optimized_mercy()
            hebbian = HebbianBooster(mercy)
            for ep in range(episodes):
                ctx = random.choice(train_contexts)
                action, _ = hebbian.decide_with_hebbian(ctx)
                outcome = simulate_outcome(ctx, action)
                hebbian.learn_with_hebbian(ctx, action, outcome)
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = run_experiment("Hebbian Learning", hebbian_train, test_contexts)
        experiments.append(result)
        
        # Experiment 2: Spaced Repetition
        def spaced_train(episodes):
            mercy = create_optimized_mercy()
            spaced = SpacedRepetitionLearner(mercy, train_contexts)
            for ep in range(episodes):
                ctx = spaced.select_context_spaced(ep)
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome(ctx, action)
                mercy.learn(ctx, action, outcome)
                spaced.update_spacing(ctx, outcome['success'])
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = run_experiment("Spaced Repetition", spaced_train, test_contexts)
        experiments.append(result)
        
        # Experiment 3: Interleaving
        def interleaved_train(episodes):
            mercy = create_optimized_mercy()
            interleaved = InterleavedLearner(train_contexts)
            for ep in range(episodes):
                ctx = interleaved.select_context_interleaved()
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome(ctx, action)
                mercy.learn(ctx, action, outcome)
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = run_experiment("Interleaving", interleaved_train, test_contexts)
        experiments.append(result)
        
        # Experiment 4: Child Machine (Progressive)
        def child_machine_train(episodes):
            mercy = create_optimized_mercy()
            child = ChildMachineLearner(train_contexts)
            for ep in range(episodes):
                ctx = child.select_context_progressive(ep, episodes)
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome(ctx, action)
                mercy.learn(ctx, action, outcome)
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = run_experiment("Child Machine (Turing)", child_machine_train, test_contexts)
        experiments.append(result)
        
        # Experiment 5: Sleep Consolidation
        def sleep_train(episodes):
            mercy = create_optimized_mercy()
            sleep = SleepConsolidation(mercy)
            for ep in range(episodes):
                ctx = random.choice(train_contexts)
                action, _ = mercy.decide(ctx, 0.0)
                outcome = simulate_outcome(ctx, action)
                mercy.learn(ctx, action, outcome)
                sleep.store_experience(ctx, action, outcome)
                
                # Consolidate every 50 episodes
                if (ep + 1) % 50 == 0:
                    sleep.consolidate(n_replays=20)
            
            stats = mercy.get_comprehensive_stats()
            return {'mercy': mercy, 'train_success': stats['training']['success_rate']}
        
        result = run_experiment("Sleep Consolidation", sleep_train, test_contexts)
        experiments.append(result)
    
    # Aggregate results
    print("\n" + "="*80)
    print("FINAL COMPARISON")
    print("="*80)
    
    exp_names = ["Baseline", "Hebbian Learning", "Spaced Repetition", 
                 "Interleaving", "Child Machine (Turing)", "Sleep Consolidation"]
    
    print(f"\n{'Experiment':<30} {'Train':<15} {'Test':<15} {'Gap':<15}")
    print("-"*75)
    
    for name in exp_names:
        results = [e for e in experiments if e['name'] == name]
        train_mean = np.mean([r['train'] for r in results])
        test_mean = np.mean([r['test'] for r in results])
        gap_mean = np.mean([r['gap'] for r in results])
        test_std = np.std([r['test'] for r in results])
        
        print(f"{name:<30} {train_mean:.1%}  {test_mean:.1%}±{test_std*100:.1f}%  {gap_mean:+.1%}")
    
    # Find best
    best = max(exp_names, key=lambda name: np.mean([e['test'] for e in experiments if e['name'] == name]))
    best_test = np.mean([e['test'] for e in experiments if e['name'] == best])
    
    print(f"\n🏆 BEST: {best} ({best_test:.1%})")


if __name__ == '__main__':
    run_all_experiments(n_trials=3)
