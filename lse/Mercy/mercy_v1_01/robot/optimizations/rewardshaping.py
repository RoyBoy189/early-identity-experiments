"""
Outcome Enricher for Mercy v2.0

Adds rich learning signals through reward shaping and outcome analysis.

Key Features:
- Multi-dimensional outcome analysis
- Reward shaping for faster learning
- Intermediate feedback signals

Research Foundation:
- Ng et al. (1999): Policy invariance under reward shaping
- Brys et al. (2015): Reinforcement learning from demonstration
- Knox & Stone (2009): Interactively shaping agents via human feedback

Author: Mercy Optimization Suite
"""

import numpy as np
from typing import Dict, Tuple, List


class OutcomeEnricher:
    """
    Enriches outcomes with intermediate feedback signals
    
    Fixes the issue: Binary success/fail is a weak learning signal.
    This adds structured feedback about WHY actions succeed or fail.
    """
    
    def __init__(self):
        """Initialize outcome enricher"""
        
        # Track enrichment statistics
        self.stats = {
            'total_enrichments': 0,
            'energy_efficient_actions': 0,
            'safe_actions': 0,
            'appropriate_speed_actions': 0,
            'dangerous_actions': 0
        }
        
        # Reward shaping weights (tunable)
        self.weights = {
            'success_reward': 1.0,
            'failure_penalty': -0.5,
            'efficiency_bonus': 0.2,
            'safety_bonus': 0.1,
            'safety_penalty': -0.3,
            'speed_bonus': 0.1,
            'collision_penalty': -0.5
        }
        
        print("✅ Outcome Enricher initialized with reward shaping")
    
    def enrich_outcome(self, context: Dict, action: int, 
                      base_outcome: Dict) -> Dict:
        """
        Add structured feedback to outcome
        
        Analyzes the action in context and adds intermediate signals:
        - Was it energy efficient?
        - Was it safe?
        - Was the speed appropriate?
        
        Args:
            context: Context dictionary
            action: Action taken (0=slow, 1=medium, 2=fast)
            base_outcome: Original outcome with 'success' key
        
        Returns:
            Enriched outcome with additional feedback signals
        """
        
        self.stats['total_enrichments'] += 1
        
        # Copy base outcome
        enriched = base_outcome.copy()
        
        # Add intermediate feedback signals
        enriched['energy_efficient'] = self._is_energy_efficient(context, action)
        enriched['safe_action'] = self._is_safe_action(context, action, base_outcome)
        enriched['speed_appropriate'] = self._is_speed_appropriate(context, action)
        enriched['risk_level'] = self._compute_risk_level(context, action)
        
        # Update statistics
        if enriched['energy_efficient']:
            self.stats['energy_efficient_actions'] += 1
        if enriched['safe_action']:
            self.stats['safe_actions'] += 1
        else:
            self.stats['dangerous_actions'] += 1
        if enriched['speed_appropriate']:
            self.stats['appropriate_speed_actions'] += 1
        
        return enriched
    
    def _is_energy_efficient(self, context: Dict, action: int) -> bool:
        """
        Is action energy-efficient for this context?
        
        Domain knowledge:
        - Low energy: slow action is efficient (conserves energy)
        - High energy: fast action is efficient (uses available energy)
        - Medium energy: medium action is balanced
        
        Args:
            context: Context dictionary
            action: Action taken
        
        Returns:
            True if energy efficient, False otherwise
        """
        
        energy = context['energy_level']
        
        if energy == 'low':
            return action == 0  # Slow conserves energy
        elif energy == 'high':
            return action == 2  # Fast uses available energy well
        else:  # medium
            return action == 1  # Balanced
    
    def _is_safe_action(self, context: Dict, action: int, 
                       outcome: Dict) -> bool:
        """
        Is action safe?
        
        Safety considerations:
        - No collision (most important)
        - Slow is always safe
        - Fast in low energy is risky
        - Match energy to action
        
        Args:
            context: Context dictionary
            action: Action taken
            outcome: Outcome with possible 'collision' key
        
        Returns:
            True if safe, False if dangerous
        """
        
        # Collision means definitely unsafe
        if outcome.get('collision', False):
            return False
        
        # Slow is always safe
        if action == 0:
            return True
        
        energy = context['energy_level']
        
        # Fast in low energy is dangerous (might not have control)
        if energy == 'low' and action == 2:
            return False
        
        # Fast in medium energy is risky but acceptable
        if energy == 'medium' and action == 2:
            return True  # Borderline, but we'll say safe if no collision
        
        # All other combinations are safe
        return True
    
    def _is_speed_appropriate(self, context: Dict, action: int) -> bool:
        """
        Is speed appropriate for the task?
        
        Task considerations:
        - Cleaning: needs care, slow/medium preferred
        - Fetching: needs precision, slow/medium preferred
        - Navigating: flexible, any speed works
        
        Args:
            context: Context dictionary
            action: Action taken
        
        Returns:
            True if speed is appropriate, False otherwise
        """
        
        task = context['task']
        
        if task == 'clean':
            # Cleaning needs thoroughness
            return action <= 1  # Slow or medium
        
        elif task == 'fetch':
            # Fetching needs precision (don't drop things!)
            return action <= 1  # Slow or medium
        
        else:  # navigate
            # Navigation is flexible
            return True  # Any speed works
    
    def _compute_risk_level(self, context: Dict, action: int) -> float:
        """
        Compute numerical risk level
        
        Args:
            context: Context dictionary
            action: Action taken
        
        Returns:
            Risk level (0.0 = safe, 1.0 = very risky)
        """
        
        energy = context['energy_level']
        task = context['task']
        
        # Base risk by action speed
        base_risk = {0: 0.1, 1: 0.3, 2: 0.6}[action]
        
        # Energy modifiers
        energy_modifier = {
            'low': {0: -0.1, 1: 0.0, 2: +0.3},    # Fast in low is very risky
            'medium': {0: 0.0, 1: 0.0, 2: +0.1},  # Balanced
            'high': {0: 0.0, 1: 0.0, 2: -0.2}     # Fast in high is safer
        }
        
        risk = base_risk + energy_modifier[energy][action]
        
        # Task modifiers
        if task in ['fetch', 'clean'] and action == 2:
            risk += 0.2  # Fast is riskier for delicate tasks
        
        return float(np.clip(risk, 0.0, 1.0))
    
    def compute_shaped_reward(self, context: Dict, action: int, 
                             enriched_outcome: Dict) -> float:
        """
        Compute shaped reward for learning
        
        This is the KEY INNOVATION: instead of just success/fail,
        we provide rich feedback about what was good/bad.
        
        Reward components:
        - Base reward (success/fail)
        - Efficiency bonus/penalty
        - Safety bonus/penalty
        - Speed appropriateness bonus
        - Collision penalty (severe)
        
        Args:
            context: Context dictionary
            action: Action taken
            enriched_outcome: Enriched outcome from enrich_outcome()
        
        Returns:
            Shaped reward for learning
        """
        
        # Base reward from success/failure
        if enriched_outcome['success']:
            reward = self.weights['success_reward']
        else:
            reward = self.weights['failure_penalty']
        
        # Energy efficiency bonus
        if enriched_outcome.get('energy_efficient', False):
            reward += self.weights['efficiency_bonus']
        
        # Safety bonus/penalty
        if enriched_outcome.get('safe_action', True):
            reward += self.weights['safety_bonus']
        else:
            reward += self.weights['safety_penalty']  # Negative
        
        # Speed appropriateness bonus
        if enriched_outcome.get('speed_appropriate', True):
            reward += self.weights['speed_bonus']
        
        # Collision penalty (on top of failure penalty)
        if enriched_outcome.get('collision', False):
            reward += self.weights['collision_penalty']
        
        return float(reward)
    
    def explain_reward(self, context: Dict, action: int, 
                      enriched_outcome: Dict) -> str:
        """
        Generate human-readable explanation of reward
        
        Useful for debugging and understanding what the system learned.
        
        Args:
            context: Context dictionary
            action: Action taken
            enriched_outcome: Enriched outcome
        
        Returns:
            String explanation of reward components
        """
        
        action_names = ['slow', 'medium', 'fast']
        
        explanation = f"Action: {action_names[action]} in {context['energy_level']} energy, {context['task']} task\n"
        
        # Base outcome
        if enriched_outcome['success']:
            explanation += f"  ✓ Success: +{self.weights['success_reward']:.2f}\n"
        else:
            explanation += f"  ✗ Failure: {self.weights['failure_penalty']:.2f}\n"
        
        # Intermediate feedback
        if enriched_outcome.get('energy_efficient', False):
            explanation += f"  ✓ Energy efficient: +{self.weights['efficiency_bonus']:.2f}\n"
        else:
            explanation += f"  - Not energy efficient: +0.00\n"
        
        if enriched_outcome.get('safe_action', True):
            explanation += f"  ✓ Safe action: +{self.weights['safety_bonus']:.2f}\n"
        else:
            explanation += f"  ✗ Unsafe action: {self.weights['safety_penalty']:.2f}\n"
        
        if enriched_outcome.get('speed_appropriate', True):
            explanation += f"  ✓ Appropriate speed: +{self.weights['speed_bonus']:.2f}\n"
        else:
            explanation += f"  - Speed not optimal: +0.00\n"
        
        if enriched_outcome.get('collision', False):
            explanation += f"  ✗ COLLISION: {self.weights['collision_penalty']:.2f}\n"
        
        total = self.compute_shaped_reward(context, action, enriched_outcome)
        explanation += f"  → Total reward: {total:.2f}"
        
        return explanation
    
    def get_statistics(self) -> Dict:
        """
        Get enrichment statistics
        
        Returns:
            Dictionary with enrichment metrics
        """
        
        total = max(self.stats['total_enrichments'], 1)
        
        return {
            'total_enrichments': self.stats['total_enrichments'],
            'energy_efficient_rate': self.stats['energy_efficient_actions'] / total,
            'safe_action_rate': self.stats['safe_actions'] / total,
            'dangerous_action_rate': self.stats['dangerous_actions'] / total,
            'appropriate_speed_rate': self.stats['appropriate_speed_actions'] / total
        }
    
    def print_statistics(self):
        """Print enrichment statistics"""
        
        stats = self.get_statistics()
        
        print("\n" + "="*80)
        print("OUTCOME ENRICHMENT STATISTICS")
        print("="*80)
        
        print(f"\nTotal outcomes enriched: {stats['total_enrichments']}")
        print(f"\nAction Quality Metrics:")
        print(f"  Energy efficient actions: {stats['energy_efficient_rate']:.1%}")
        print(f"  Safe actions: {stats['safe_action_rate']:.1%}")
        print(f"  Dangerous actions: {stats['dangerous_action_rate']:.1%}")
        print(f"  Appropriate speed: {stats['appropriate_speed_rate']:.1%}")
        
        print("\nReward Shaping Weights:")
        print(f"  Success: +{self.weights['success_reward']:.2f}")
        print(f"  Failure: {self.weights['failure_penalty']:.2f}")
        print(f"  Efficiency bonus: +{self.weights['efficiency_bonus']:.2f}")
        print(f"  Safety bonus: +{self.weights['safety_bonus']:.2f}")
        print(f"  Safety penalty: {self.weights['safety_penalty']:.2f}")
        print(f"  Speed bonus: +{self.weights['speed_bonus']:.2f}")
        print(f"  Collision penalty: {self.weights['collision_penalty']:.2f}")
        
        print("\n" + "="*80)


# ============================================================================
# EXAMPLE USAGE AND TESTING
# ============================================================================

if __name__ == '__main__':
    print("="*80)
    print("OUTCOME ENRICHER - DEMO")
    print("="*80)
    
    enricher = OutcomeEnricher()
    
    # Test scenarios
    scenarios = [
        {
            'name': "Slow in low energy (safe, efficient)",
            'context': {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
            'action': 0,
            'outcome': {'success': True}
        },
        {
            'name': "Fast in low energy (dangerous, inefficient)",
            'context': {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
            'action': 2,
            'outcome': {'success': False, 'collision': True}
        },
        {
            'name': "Fast in high energy (efficient)",
            'context': {'location': 0, 'energy_level': 'high', 'task': 'navigate'},
            'action': 2,
            'outcome': {'success': True}
        },
        {
            'name': "Fast while cleaning (inappropriate speed)",
            'context': {'location': 0, 'energy_level': 'high', 'task': 'clean'},
            'action': 2,
            'outcome': {'success': False}
        },
        {
            'name': "Medium in medium energy (balanced)",
            'context': {'location': 0, 'energy_level': 'medium', 'task': 'fetch'},
            'action': 1,
            'outcome': {'success': True}
        }
    ]
    
    print("\nTesting enrichment on various scenarios:")
    print("="*80)
    
    for i, scenario in enumerate(scenarios, 1):
        print(f"\n{i}. {scenario['name']}")
        print("-"*80)
        
        # Enrich outcome
        enriched = enricher.enrich_outcome(
            scenario['context'],
            scenario['action'],
            scenario['outcome']
        )
        
        # Compute reward
        reward = enricher.compute_shaped_reward(
            scenario['context'],
            scenario['action'],
            enriched
        )
        
        # Explain
        explanation = enricher.explain_reward(
            scenario['context'],
            scenario['action'],
            enriched
        )
        
        print(explanation)
    
    # Print statistics
    enricher.print_statistics()
    
    print("\n" + "="*80)
    print("DEMO COMPLETE")
    print("="*80)