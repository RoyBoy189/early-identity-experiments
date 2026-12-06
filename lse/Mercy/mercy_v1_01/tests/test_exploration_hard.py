"""
Hard Tests for Exploration Strategy

These tests are STRICT and will fail if exploration is broken.
"""

import pytest
import numpy as np
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1_01.decision.exploration_strategy import ExplorationStrategy, ExplorationMode


class TestExplorationStrategyHard:
    """HARD tests for exploration"""
    
    def setup_method(self):
        """Setup for each test"""
        self.strategy = ExplorationStrategy(
            n_actions=3,
            mode=ExplorationMode.ADAPTIVE,
            initial_epsilon=0.3,
            min_epsilon=0.05
        )
    
    def test_all_actions_must_be_tried(self):
        """HARD: ALL 3 actions MUST be tried within 100 steps"""
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        actions_tried = set()
        
        for _ in range(100):
            action, source = self.strategy.select_action(
                context=context,
                greedy_action=1,  # Always suggest action 1
                confidence=0.5
            )
            
            actions_tried.add(action)
            
            # Update with dummy reward
            self.strategy.update(context, action, reward=0.5, success=True)
        
        # STRICT assertion
        assert len(actions_tried) == 3, \
            f"Must try all 3 actions, only tried {actions_tried}"
        assert 0 in actions_tried, "Action 0 must be tried"
        assert 1 in actions_tried, "Action 1 must be tried"
        assert 2 in actions_tried, "Action 2 must be tried"
    
    def test_exploration_rate_decreases_over_time(self):
        """HARD: Exploration rate must decrease as learning progresses"""
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        # Run 10 episodes
        exploration_rates = []
        
        for episode in range(10):
            explorations = 0
            total = 0
            
            for step in range(50):
                action, source = self.strategy.select_action(
                    context, greedy_action=1, confidence=0.7
                )
                
                if 'exploration' in source or source == 'ucb_exploration':
                    explorations += 1
                total += 1
                
                self.strategy.update(context, action, reward=0.5, success=True)
            
            exploration_rate = explorations / total
            exploration_rates.append(exploration_rate)
            
            self.strategy.end_episode()
        
        # STRICT assertion: Exploration should decrease
        early_rate = np.mean(exploration_rates[:3])
        late_rate = np.mean(exploration_rates[-3:])
        
        assert late_rate < early_rate, \
            f"Exploration should decrease: early={early_rate:.2f}, late={late_rate:.2f}"
    
    def test_high_confidence_always_exploits(self):
        """HARD: High confidence (>0.9) must ALWAYS exploit"""
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        # Test 100 times with high confidence
        for _ in range(100):
            action, source = self.strategy.select_action(
                context,
                greedy_action=1,
                confidence=0.95  # Very high confidence
            )
            
            # STRICT assertion
            assert action == 1, \
                f"High confidence should always use greedy action, got {action}"
            assert source == 'high_confidence', \
                f"Source should be 'high_confidence', got {source}"
    
    def test_forced_exploration_always_explores(self):
        """HARD: Forced exploration must ALWAYS explore"""
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        actions_from_forced = set()
        
        # Force exploration 50 times
        for _ in range(50):
            action, source = self.strategy.select_action(
                context,
                greedy_action=1,
                confidence=0.9,
                force_exploration=True
            )
            
            actions_from_forced.add(action)
            
            # STRICT assertion
            assert source == 'forced_exploration', \
                f"Forced exploration should have correct source, got {source}"
        
        # Should have tried multiple actions
        assert len(actions_from_forced) >= 2, \
            f"Forced exploration should try multiple actions, only tried {actions_from_forced}"
    
    def test_action_statistics_accurate(self):
        """HARD: Action statistics must be 100% accurate"""
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        # Manually track what we do
        expected_counts = {0: 0, 1: 0, 2: 0}
        expected_rewards = {0: 0.0, 1: 0.0, 2: 0.0}
        
        for i in range(30):
            action = i % 3  # Cycle through actions
            reward = 0.5 + (i % 3) * 0.1  # Different rewards
            
            expected_counts[action] += 1
            expected_rewards[action] += reward
            
            self.strategy.update(context, action, reward, success=True)
        
        # Check statistics
        context_key = self.strategy._get_context_key(context)
        actual_counts = self.strategy.action_counts[context_key]
        actual_rewards = self.strategy.action_rewards[context_key]
        
        # STRICT assertions
        for action in range(3):
            assert actual_counts[action] == expected_counts[action], \
                f"Action {action} count: expected {expected_counts[action]}, got {actual_counts[action]}"
            assert abs(actual_rewards[action] - expected_rewards[action]) < 0.01, \
                f"Action {action} reward: expected {expected_rewards[action]}, got {actual_rewards[action]}"
    
    def test_epsilon_decay_works(self):
        """HARD: Epsilon must decay correctly"""
        
        initial_epsilon = self.strategy.epsilon
        
        # Run 20 episodes
        for _ in range(20):
            self.strategy.end_episode()
        
        final_epsilon = self.strategy.epsilon
        
        # STRICT assertions
        assert final_epsilon < initial_epsilon, \
            f"Epsilon should decay: {initial_epsilon} -> {final_epsilon}"
        assert final_epsilon >= self.strategy.min_epsilon, \
            f"Epsilon should not go below min: {final_epsilon} < {self.strategy.min_epsilon}"
    
    def test_ucb_prefers_untried_actions(self):
        """HARD: UCB must prefer untried actions"""
        
        strategy = ExplorationStrategy(
            n_actions=3,
            mode=ExplorationMode.UCB
        )
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        # Try action 1 many times
        for _ in range(20):
            strategy.update(context, action=1, reward=0.8, success=True)
        
        # Now select action - should prefer untried (0 or 2)
        actions_selected = []
        for _ in range(10):
            action, _ = strategy.select_action(context, greedy_action=1, confidence=0.5)
            actions_selected.append(action)
        
        # STRICT assertion: Should have tried untried actions
        assert 0 in actions_selected or 2 in actions_selected, \
            f"UCB should try untried actions, selected: {set(actions_selected)}"
    
    def test_statistics_reporting_accurate(self):
        """HARD: Statistics reporting must be accurate"""
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        # Run some steps
        for i in range(50):
            action, source = self.strategy.select_action(
                context, greedy_action=1, confidence=0.5
            )
            self.strategy.update(context, action, reward=0.5, success=True)
        
        stats = self.strategy.get_statistics()
        
        # STRICT assertions
        assert stats['total_steps'] == 50, \
            f"Total steps should be 50, got {stats['total_steps']}"
        assert stats['explorations'] + stats['exploitations'] == 50, \
            f"Explorations + exploitations should equal total steps"
        assert stats['actions_tried'] >= 1, \
            f"Should have tried at least 1 action"
        assert stats['exploration_rate'] >= 0.0 and stats['exploration_rate'] <= 1.0, \
            f"Exploration rate should be in [0, 1], got {stats['exploration_rate']}"


class TestExplorationModesHard:
    """HARD tests for different exploration modes"""
    
    def test_epsilon_greedy_mode(self):
        """HARD: Epsilon-greedy mode must work correctly"""
        
        strategy = ExplorationStrategy(
            n_actions=3,
            mode=ExplorationMode.EPSILON_GREEDY,
            initial_epsilon=0.5
        )
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        explorations = 0
        total = 100
        
        for _ in range(total):
            action, source = strategy.select_action(context, greedy_action=1, confidence=0.5)
            
            if source == 'exploration':
                explorations += 1
            
            strategy.update(context, action, reward=0.5, success=True)
        
        exploration_rate = explorations / total
        
        # STRICT assertion: Should be close to epsilon (0.5)
        assert 0.3 < exploration_rate < 0.7, \
            f"Exploration rate should be ~0.5, got {exploration_rate}"
    
    def test_ucb_mode(self):
        """HARD: UCB mode must work correctly"""
        
        strategy = ExplorationStrategy(
            n_actions=3,
            mode=ExplorationMode.UCB
        )
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        actions_tried = set()
        
        for _ in range(50):
            action, source = strategy.select_action(context, greedy_action=1, confidence=0.5)
            actions_tried.add(action)
            strategy.update(context, action, reward=0.5, success=True)
        
        # STRICT assertion: UCB should try all actions
        assert len(actions_tried) == 3, \
            f"UCB should try all actions, tried {actions_tried}"
    
    def test_adaptive_mode_initial_exploration(self):
        """HARD: Adaptive mode must try all actions initially"""
        
        strategy = ExplorationStrategy(
            n_actions=3,
            mode=ExplorationMode.ADAPTIVE
        )
        
        context = {'location': 0, 'energy_level': 'medium', 'task': 'navigate'}
        
        actions_tried = set()
        steps = 0
        
        # Should try all actions within reasonable time
        while len(actions_tried) < 3 and steps < 50:
            action, source = strategy.select_action(context, greedy_action=1, confidence=0.5)
            actions_tried.add(action)
            strategy.update(context, action, reward=0.5, success=True)
            steps += 1
        
        # STRICT assertion
        assert len(actions_tried) == 3, \
            f"Adaptive should try all actions initially, tried {actions_tried} in {steps} steps"
        assert steps <= 20, \
            f"Should try all actions quickly, took {steps} steps"


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
