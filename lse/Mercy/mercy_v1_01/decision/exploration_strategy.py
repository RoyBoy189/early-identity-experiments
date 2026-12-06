"""
Exploration Strategy - Action Diversity Solution

Implements multiple exploration strategies to ensure action diversity.

Research Foundation:
- Epsilon-greedy: Simple and effective (Sutton & Barto 2018)
- UCB: Upper Confidence Bound (Auer et al. 2002)
- Thompson Sampling: Bayesian approach (Russo et al. 2018)
- Boltzmann exploration: Temperature-based (Cesa-Bianchi & Lugosi 2006)
"""

import numpy as np
from typing import Dict, List, Tuple
from collections import defaultdict
from enum import Enum


class ExplorationMode(Enum):
    """Exploration strategy modes"""
    EPSILON_GREEDY = "epsilon_greedy"
    UCB = "ucb"
    THOMPSON_SAMPLING = "thompson"
    BOLTZMANN = "boltzmann"
    ADAPTIVE = "adaptive"


class ExplorationStrategy:
    """
    Multi-strategy exploration for action diversity
    
    Key Innovation: Adaptive exploration that:
    1. Starts with high exploration (learn all actions)
    2. Gradually exploits (use best actions)
    3. Re-explores if performance drops
    4. Context-aware (explore more in novel contexts)
    """
    
    def __init__(self,
                 n_actions: int = 3,
                 mode: ExplorationMode = ExplorationMode.ADAPTIVE,
                 initial_epsilon: float = 0.3,
                 min_epsilon: float = 0.05,
                 epsilon_decay: float = 0.995,
                 ucb_c: float = 2.0,
                 temperature: float = 1.0):
        """
        Initialize exploration strategy
        
        Args:
            n_actions: Number of actions (0, 1, 2)
            mode: Exploration mode
            initial_epsilon: Starting exploration rate
            min_epsilon: Minimum exploration rate
            epsilon_decay: Decay per episode
            ucb_c: UCB exploration constant
            temperature: Boltzmann temperature
        """
        self.n_actions = n_actions
        self.mode = mode
        
        # Epsilon-greedy parameters
        self.epsilon = initial_epsilon
        self.initial_epsilon = initial_epsilon
        self.min_epsilon = min_epsilon
        self.epsilon_decay = epsilon_decay
        
        # UCB parameters
        self.ucb_c = ucb_c
        
        # Boltzmann parameters
        self.temperature = temperature
        
        # Action statistics (per context type)
        self.action_counts = defaultdict(lambda: np.zeros(n_actions))
        self.action_rewards = defaultdict(lambda: np.zeros(n_actions))
        self.action_successes = defaultdict(lambda: np.zeros(n_actions))
        
        # Global statistics
        self.total_steps = 0
        self.episode_count = 0
        
        # Adaptive exploration state
        self.recent_performance = []
        self.performance_window = 10
        
        # Statistics
        self.stats = {
            'explorations': 0,
            'exploitations': 0,
            'actions_tried': set()
        }
    
    def select_action(self,
                     context: Dict,
                     greedy_action: int,
                     confidence: float,
                     force_exploration: bool = False) -> Tuple[int, str]:
        """
        Select action with exploration
        
        Args:
            context: Current context
            greedy_action: Action suggested by policy
            confidence: Confidence in greedy action
            force_exploration: Force exploration regardless of strategy
        
        Returns:
            (selected_action, source) tuple
        """
        
        self.total_steps += 1
        context_key = self._get_context_key(context)
        
        # Force exploration if requested
        if force_exploration:
            action = self._random_action()
            self.stats['explorations'] += 1
            self.stats['actions_tried'].add(action)
            return action, 'forced_exploration'
        
        # High confidence gap resolutions: always exploit
        if confidence > 0.9:
            self.stats['exploitations'] += 1
            self.stats['actions_tried'].add(greedy_action)
            return greedy_action, 'high_confidence'
        
        # Select based on mode
        if self.mode == ExplorationMode.EPSILON_GREEDY:
            action, source = self._epsilon_greedy(greedy_action, context_key)
        
        elif self.mode == ExplorationMode.UCB:
            action, source = self._ucb(greedy_action, context_key)
        
        elif self.mode == ExplorationMode.THOMPSON_SAMPLING:
            action, source = self._thompson_sampling(context_key)
        
        elif self.mode == ExplorationMode.BOLTZMANN:
            action, source = self._boltzmann(greedy_action, context_key)
        
        elif self.mode == ExplorationMode.ADAPTIVE:
            action, source = self._adaptive(greedy_action, context_key, confidence)
        
        else:
            action, source = greedy_action, 'greedy'
        
        # Track statistics
        if source in ['exploration', 'ucb_exploration', 'thompson', 'boltzmann']:
            self.stats['explorations'] += 1
        else:
            self.stats['exploitations'] += 1
        
        self.stats['actions_tried'].add(action)
        
        return action, source
    
    def _epsilon_greedy(self, greedy_action: int, context_key: str) -> Tuple[int, str]:
        """Epsilon-greedy exploration"""
        
        if np.random.random() < self.epsilon:
            # Explore: random action
            action = self._random_action()
            return action, 'exploration'
        else:
            # Exploit: greedy action
            return greedy_action, 'exploitation'
    
    def _ucb(self, greedy_action: int, context_key: str) -> Tuple[int, str]:
        """Upper Confidence Bound exploration"""
        
        counts = self.action_counts[context_key]
        rewards = self.action_rewards[context_key]
        
        # Compute UCB values
        ucb_values = np.zeros(self.n_actions)
        
        for action in range(self.n_actions):
            count = counts[action]
            
            if count == 0:
                # Never tried: infinite UCB
                ucb_values[action] = float('inf')
            else:
                # UCB = average reward + exploration bonus
                avg_reward = rewards[action] / count
                exploration_bonus = self.ucb_c * np.sqrt(
                    2 * np.log(self.total_steps) / count
                )
                ucb_values[action] = avg_reward + exploration_bonus
        
        # Select action with highest UCB
        action = int(np.argmax(ucb_values))
        
        if action == greedy_action:
            return action, 'ucb_exploitation'
        else:
            return action, 'ucb_exploration'
    
    def _thompson_sampling(self, context_key: str) -> Tuple[int, str]:
        """Thompson sampling (Bayesian)"""
        
        successes = self.action_successes[context_key]
        counts = self.action_counts[context_key]
        
        # Sample from Beta distribution for each action
        samples = np.zeros(self.n_actions)
        
        for action in range(self.n_actions):
            # Beta(alpha, beta) where alpha = successes + 1, beta = failures + 1
            alpha = successes[action] + 1
            beta = (counts[action] - successes[action]) + 1
            samples[action] = np.random.beta(alpha, beta)
        
        action = int(np.argmax(samples))
        return action, 'thompson'
    
    def _boltzmann(self, greedy_action: int, context_key: str) -> Tuple[int, str]:
        """Boltzmann (softmax) exploration"""
        
        counts = self.action_counts[context_key]
        rewards = self.action_rewards[context_key]
        
        # Compute Q-values (average rewards)
        q_values = np.zeros(self.n_actions)
        
        for action in range(self.n_actions):
            if counts[action] > 0:
                q_values[action] = rewards[action] / counts[action]
            else:
                q_values[action] = 0.0
        
        # Softmax with temperature
        exp_values = np.exp(q_values / self.temperature)
        probabilities = exp_values / np.sum(exp_values)
        
        # Sample action
        action = np.random.choice(self.n_actions, p=probabilities)
        
        return action, 'boltzmann'
    
    def _adaptive(self, greedy_action: int, context_key: str, 
                 confidence: float) -> Tuple[int, str]:
        """
        Adaptive exploration: Combines multiple strategies
        
        Key insight: Exploration needs depend on:
        1. How well we're doing (performance)
        2. How confident we are (confidence)
        3. How much we've explored this context (counts)
        """
        
        counts = self.action_counts[context_key]
        
        # Phase 1: Initial exploration (try all actions at least once)
        if np.min(counts) == 0:
            # Find untried action
            untried = np.where(counts == 0)[0]
            action = int(np.random.choice(untried))
            return action, 'initial_exploration'
        
        # Phase 2: Performance-based exploration
        if len(self.recent_performance) >= self.performance_window:
            recent_avg = np.mean(self.recent_performance[-self.performance_window:])
            
            # If performance is dropping, explore more
            if len(self.recent_performance) >= self.performance_window * 2:
                older_avg = np.mean(self.recent_performance[-self.performance_window*2:-self.performance_window])
                
                if recent_avg < older_avg * 0.9:  # 10% drop
                    # Performance dropped: increase exploration
                    self.epsilon = min(self.initial_epsilon, self.epsilon * 1.5)
        
        # Phase 3: Confidence-based exploration
        if confidence < 0.5:
            # Low confidence: explore more
            explore_prob = self.epsilon * 2.0
        elif confidence < 0.7:
            # Medium confidence: normal exploration
            explore_prob = self.epsilon
        else:
            # High confidence: exploit more
            explore_prob = self.epsilon * 0.5
        
        # Decide: explore or exploit
        if np.random.random() < explore_prob:
            # Explore: Use UCB for smart exploration
            return self._ucb(greedy_action, context_key)
        else:
            # Exploit: Use greedy
            return greedy_action, 'adaptive_exploitation'
    
    def _random_action(self) -> int:
        """Select random action"""
        return np.random.randint(0, self.n_actions)
    
    def _get_context_key(self, context: Dict) -> str:
        """Convert context to key for statistics"""
        return f"{context.get('energy_level', 'unknown')}_{context.get('task', 'unknown')}"
    
    def update(self, context: Dict, action: int, reward: float, success: bool):
        """
        Update action statistics
        
        Args:
            context: Context where action was taken
            action: Action taken
            reward: Reward received
            success: Whether action succeeded
        """
        
        context_key = self._get_context_key(context)
        
        # Update counts
        self.action_counts[context_key][action] += 1
        
        # Update rewards
        self.action_rewards[context_key][action] += reward
        
        # Update successes
        if success:
            self.action_successes[context_key][action] += 1
        
        # Track recent performance
        self.recent_performance.append(reward)
        if len(self.recent_performance) > self.performance_window * 2:
            self.recent_performance.pop(0)
    
    def end_episode(self):
        """Call at end of episode to decay epsilon"""
        
        self.episode_count += 1
        
        # Decay epsilon
        self.epsilon = max(self.min_epsilon, self.epsilon * self.epsilon_decay)
    
    def get_statistics(self) -> Dict:
        """Get exploration statistics"""
        
        total_decisions = self.stats['explorations'] + self.stats['exploitations']
        
        return {
            'total_steps': self.total_steps,
            'episodes': self.episode_count,
            'current_epsilon': self.epsilon,
            'explorations': self.stats['explorations'],
            'exploitations': self.stats['exploitations'],
            'exploration_rate': self.stats['explorations'] / max(total_decisions, 1),
            'actions_tried': len(self.stats['actions_tried']),
            'all_actions_tried': len(self.stats['actions_tried']) == self.n_actions
        }
