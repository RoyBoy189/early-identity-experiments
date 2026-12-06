"""
Bounded Influence PPO for Mercy v0.04

This PPO implementation includes bounded parameter modulation based on
relational consistency, preventing cascade failures while allowing
adaptive learning from user interactions.
"""

import torch
import torch.nn as nn
import torch.optim as optim
import numpy as np
from typing import Dict, List, Optional, Tuple
import torch.nn.functional as F
from collections import deque


class PolicyNetwork(nn.Module):
    """Neural network for policy approximation"""
    
    def __init__(self, state_dim: int, action_dim: int, hidden_size: int = 128, num_layers: int = 2):
        super().__init__()
        
        self.state_dim = state_dim
        self.action_dim = action_dim
        
        # Build network layers
        layers = []
        input_dim = state_dim
        
        for i in range(num_layers):
            layers.append(nn.Linear(input_dim, hidden_size))
            layers.append(nn.ReLU())
            input_dim = hidden_size
        
        layers.append(nn.Linear(input_dim, action_dim))
        layers.append(nn.Softmax(dim=-1))
        
        self.network = nn.Sequential(*layers)
        
    def forward(self, state: torch.Tensor) -> torch.Tensor:
        """Forward pass through the network"""
        return self.network(state)


class ValueNetwork(nn.Module):
    """Neural network for value function approximation"""
    
    def __init__(self, state_dim: int, hidden_size: int = 128, num_layers: int = 2):
        super().__init__()
        
        self.state_dim = state_dim
        
        # Build network layers
        layers = []
        input_dim = state_dim
        
        for i in range(num_layers):
            layers.append(nn.Linear(input_dim, hidden_size))
            layers.append(nn.ReLU())
            input_dim = hidden_size
        
        layers.append(nn.Linear(input_dim, 1))
        
        self.network = nn.Sequential(*layers)
        
    def forward(self, state: torch.Tensor) -> torch.Tensor:
        """Forward pass through the network"""
        return self.network(state)


class BoundedInfluencePPO:
    """
    PPO implementation with bounded parameter modulation based on relational consistency.
    
    This prevents cascade failures by limiting how much the relational system
    can influence PPO parameters, while still allowing adaptive learning.
    """
    
    def __init__(self, config):
        self.config = config
        
        # Network dimensions
        self.state_dim = config.state_dim
        self.action_dim = config.action_dim
        self.hidden_size = config.hidden_size
        self.num_layers = config.num_layers
        
        # Base parameters
        self.base_lr = config.base_learning_rate
        self.base_entropy_coef = config.base_entropy_coef
        
        # Bounded influence parameters
        self.max_lr_change = config.max_lr_change
        self.max_entropy_change = config.max_entropy_change
        self.parameter_adjustment_rate = config.parameter_adjustment_rate
        
        # Parameter bounds
        self.min_lr = self.base_lr * config.min_lr_multiplier
        self.max_lr = self.base_lr * config.max_lr_multiplier
        self.min_entropy = self.base_entropy_coef * config.min_entropy_multiplier
        self.max_entropy = self.base_entropy_coef * config.max_entropy_multiplier
        
        # Current parameters (start at base values)
        self.current_lr = self.base_lr
        self.current_entropy = self.base_entropy_coef
        
        # Initialize networks
        self.policy_net = PolicyNetwork(self.state_dim, self.action_dim, self.hidden_size, self.num_layers)
        self.value_net = ValueNetwork(self.state_dim, self.hidden_size, self.num_layers)
        
        # Initialize optimizers
        self.policy_optimizer = optim.Adam(self.policy_net.parameters(), lr=self.current_lr)
        self.value_optimizer = optim.Adam(self.value_net.parameters(), lr=self.current_lr)
        
        # PPO hyperparameters
        self.clip_ratio = 0.2
        self.value_loss_coef = 0.5
        self.max_grad_norm = 0.5
        
        # Experience buffer for collecting training data
        self.experience_buffer = deque(maxlen=1000)  # Store recent experiences
        self.batch_size = 64  # Batch size for updates
        self.update_frequency = 10  # Update every N steps
        self.step_count = 0
        
        # Training tracking
        self.training_steps = 0
        self.last_stability = 0.5
    
    def get_action_with_log_prob(self, state: np.ndarray) -> Tuple[int, float, torch.Tensor]:
        """
        Get action from policy network with log probability for training.
        
        Args:
            state: Current state
            
        Returns:
            Tuple of (action, log_prob, value)
        """
        state_tensor = torch.FloatTensor(state).unsqueeze(0)
        
        with torch.no_grad():
            # Get policy distribution
            logits = self.policy_net(state_tensor)
            probs = F.softmax(logits, dim=-1)
            
            # Sample action
            action_dist = torch.distributions.Categorical(probs)
            action = action_dist.sample()
            log_prob = action_dist.log_prob(action)
            
            # Get value estimate
            value = self.value_net(state_tensor)
        
        return int(action.item()), log_prob.item(), value.squeeze(0)
    
    def store_experience(self, state: np.ndarray, action: int, reward: float, 
                        next_state: np.ndarray, done: bool, log_prob: float, 
                        value: torch.Tensor) -> None:
        """
        Store experience in buffer for later training.
        
        Args:
            state: Current state
            action: Action taken
            reward: Reward received
            next_state: Next state
            done: Whether episode is done
            log_prob: Log probability of action
            value: Value estimate
        """
        experience = {
            'state': state.copy(),
            'action': action,
            'reward': reward,
            'next_state': next_state.copy(),
            'done': done,
            'log_prob': log_prob,
            'value': value.item()
        }
        
        self.experience_buffer.append(experience)
        self.step_count += 1
        
        # Trigger update if buffer is full enough
        if len(self.experience_buffer) >= self.batch_size and self.step_count % self.update_frequency == 0:
            self._update_from_buffer()
        
    def get_action_probabilities(self, state: np.ndarray) -> Dict[str, float]:
        """
        Get action probabilities for given state.
        
        Args:
            state: Environment state vector
            
        Returns:
            Dictionary mapping action names to probabilities
        """
        with torch.no_grad():
            state_tensor = torch.FloatTensor(state).unsqueeze(0)
            probs = self.policy_net(state_tensor)
            
            # Convert to action names (assuming discrete actions)
            action_names = [f"action_{i}" for i in range(self.action_dim)]
            action_probs = {name: float(prob) for name, prob in zip(action_names, probs[0])}
            
            return action_probs
    
    def get_action(self, state: np.ndarray) -> int:
        """
        Sample an action from the policy.
        
        Args:
            state: Environment state vector
            
        Returns:
            Selected action index
        """
        with torch.no_grad():
            state_tensor = torch.FloatTensor(state).unsqueeze(0)
            probs = self.policy_net(state_tensor)
            
            # Sample action from distribution
            action_dist = torch.distributions.Categorical(probs)
            action = action_dist.sample()
            
            return int(action.item())
    
    def modulate_parameters(self, relational_state: Dict[str, any]) -> None:
        """
        Modulate PPO parameters based on relational consistency.
        
        This method applies bounded influence from the relational system
        to adjust learning rate and entropy coefficient gradually.
        
        Args:
            relational_state: Dictionary containing relational metrics
        """
        stability = relational_state.get('stability', 0.5)
        silence_active = relational_state.get('silence_active', False)
        
        # Calculate target parameters based on stability
        # Higher stability -> lower learning rate, higher entropy (more exploration)
        # Lower stability -> higher learning rate, lower entropy (more exploitation)
        
        # Inverted logic: stable relationships allow more exploration but slower learning
        lr_modifier = 1.0 + (0.5 - stability) * self.max_lr_change  # Higher LR when unstable
        entropy_modifier = 1.0 + (stability - 0.5) * self.max_entropy_change  # Higher entropy when stable
        
        # Apply silence-specific adjustments
        if silence_active:
            # During silence, reduce learning rate and increase entropy
            lr_modifier *= 0.8  # 20% reduction during silence
            entropy_modifier *= 1.2  # 20% increase during silence
        
        # Calculate target parameters
        target_lr = self.base_lr * lr_modifier
        target_entropy = self.base_entropy_coef * entropy_modifier
        
        # Apply bounds
        target_lr = np.clip(target_lr, self.min_lr, self.max_lr)
        target_entropy = np.clip(target_entropy, self.min_entropy, self.max_entropy)
        
        # Gradual parameter adjustment
        self.current_lr = (
            (1 - self.parameter_adjustment_rate) * self.current_lr + 
            self.parameter_adjustment_rate * target_lr
        )
        self.current_entropy = (
            (1 - self.parameter_adjustment_rate) * self.current_entropy + 
            self.parameter_adjustment_rate * target_entropy
        )
        
        # Update optimizer learning rates
        for param_group in self.policy_optimizer.param_groups:
            param_group['lr'] = self.current_lr
        for param_group in self.value_optimizer.param_groups:
            param_group['lr'] = self.current_lr
        
        # Store current stability for tracking
        self.last_stability = stability
    
    def _update_from_buffer(self) -> Dict[str, float]:
        """
        Update the policy and value networks using experiences from buffer.
        
        Returns:
            Dictionary containing training metrics
        """
        if len(self.experience_buffer) < self.batch_size:
            return {'policy_loss': 0.0, 'value_loss': 0.0, 'total_loss': 0.0}
        
        self.training_steps += 1
        
        # Sample batch from buffer
        batch = list(self.experience_buffer)[-self.batch_size:]
        
        # Extract batch data
        states = np.array([exp['state'] for exp in batch])
        actions = np.array([exp['action'] for exp in batch])
        rewards = np.array([exp['reward'] for exp in batch])
        next_states = np.array([exp['next_state'] for exp in batch])
        dones = np.array([exp['done'] for exp in batch])
        old_log_probs = np.array([exp['log_prob'] for exp in batch])
        old_values = np.array([exp['value'] for exp in batch])
        
        # Convert to tensors
        states_tensor = torch.FloatTensor(states)
        actions_tensor = torch.LongTensor(actions)
        rewards_tensor = torch.FloatTensor(rewards)
        next_states_tensor = torch.FloatTensor(next_states)
        dones_tensor = torch.BoolTensor(dones)
        old_log_probs_tensor = torch.FloatTensor(old_log_probs)
        old_values_tensor = torch.FloatTensor(old_values)
        
        # Calculate returns and advantages
        returns = self._calculate_returns(rewards_tensor, dones_tensor)
        advantages = self._calculate_advantages(states_tensor, returns)
        
        # Normalize advantages
        advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)
        
        # Policy loss
        policy_loss = self._calculate_policy_loss(
            states_tensor, actions_tensor, old_log_probs_tensor, advantages)
        
        # Value loss
        value_loss = self._calculate_value_loss(states_tensor, returns)
        
        # Entropy loss
        entropy_loss = self._calculate_entropy_loss(states_tensor)
        
        # Total loss
        total_loss = policy_loss - self.current_entropy * entropy_loss + self.value_loss_coef * value_loss
        
        # Update policy network
        self.policy_optimizer.zero_grad()
        policy_loss.backward(retain_graph=True)
        torch.nn.utils.clip_grad_norm_(self.policy_net.parameters(), self.max_grad_norm)
        self.policy_optimizer.step()
        
        # Update value network
        self.value_optimizer.zero_grad()
        value_loss.backward()
        torch.nn.utils.clip_grad_norm_(self.value_net.parameters(), self.max_grad_norm)
        self.value_optimizer.step()
        
        # Return metrics
        return {
            'policy_loss': float(policy_loss.item()),
            'value_loss': float(value_loss.item()),
            'entropy_loss': float(entropy_loss.item()),
            'total_loss': float(total_loss.item()),
            'current_lr': self.current_lr,
            'current_entropy': self.current_entropy,
            'training_steps': self.training_steps
        }
    
    def update(self, states: List[np.ndarray], actions: List[int], 
               rewards: List[float], next_states: List[np.ndarray],
               dones: List[bool], old_log_probs: List[float]) -> Dict[str, float]:
        """
        Legacy update method for backward compatibility.
        
        This method is kept for compatibility but the new _update_from_buffer
        method should be used for proper experience collection.
        """
        # Store experiences in buffer
        for i in range(len(states)):
            # Create dummy next state if not provided
            next_state = next_states[i] if i < len(next_states) else states[i]
            
            self.store_experience(
                states[i], actions[i], rewards[i], next_state, 
                dones[i] if i < len(dones) else False, 
                old_log_probs[i], torch.tensor(0.0)
            )
        
        # Return current training metrics
        return {
            'policy_loss': 0.0,
            'value_loss': 0.0,
            'entropy_loss': 0.0,
            'total_loss': 0.0,
            'current_lr': self.current_lr,
            'current_entropy': self.current_entropy,
            'training_steps': self.training_steps
        }
    
    def _calculate_returns(self, rewards: torch.Tensor, dones: torch.Tensor, 
                          gamma: float = 0.99) -> torch.Tensor:
        """Calculate discounted returns"""
        returns = torch.zeros_like(rewards)
        running_return = 0.0
        
        for t in reversed(range(len(rewards))):
            if dones[t]:
                running_return = 0.0
            running_return = rewards[t] + gamma * running_return
            returns[t] = running_return
        
        return returns
    
    def _calculate_advantages(self, states: torch.Tensor, returns: torch.Tensor) -> torch.Tensor:
        """Calculate advantages using value function"""
        with torch.no_grad():
            values = self.value_net(states).squeeze()
        
        advantages = returns - values
        return advantages
    
    def _calculate_policy_loss(self, states: torch.Tensor, actions: torch.Tensor,
                              old_log_probs: torch.Tensor, advantages: torch.Tensor) -> torch.Tensor:
        """Calculate PPO policy loss with clipping"""
        # Get current policy probabilities
        probs = self.policy_net(states)
        action_probs = probs.gather(1, actions.unsqueeze(1)).squeeze(1)
        log_probs = torch.log(action_probs + 1e-8)
        
        # Calculate probability ratio
        ratio = torch.exp(log_probs - old_log_probs)
        
        # Calculate clipped loss
        clipped_ratio = torch.clamp(ratio, 1 - self.clip_ratio, 1 + self.clip_ratio)
        policy_loss = -torch.min(ratio * advantages, clipped_ratio * advantages).mean()
        
        return policy_loss
    
    def _calculate_value_loss(self, states: torch.Tensor, returns: torch.Tensor) -> torch.Tensor:
        """Calculate value function loss"""
        values = self.value_net(states).squeeze()
        value_loss = F.mse_loss(values, returns)
        return value_loss
    
    def _calculate_entropy_loss(self, states: torch.Tensor) -> torch.Tensor:
        """Calculate entropy loss for exploration"""
        probs = self.policy_net(states)
        log_probs = torch.log(probs + 1e-8)
        entropy = -(probs * log_probs).sum(dim=1).mean()
        return entropy
    
    def get_log_probability(self, state: np.ndarray, action: int) -> float:
        """Get log probability of action given state"""
        with torch.no_grad():
            state_tensor = torch.FloatTensor(state).unsqueeze(0)
            probs = self.policy_net(state_tensor)
            action_prob = probs[0, action]
            log_prob = torch.log(action_prob + 1e-8)
            return float(log_prob.item())
    
    def get_value(self, state: np.ndarray) -> float:
        """Get value estimate for given state"""
        with torch.no_grad():
            state_tensor = torch.FloatTensor(state).unsqueeze(0)
            value = self.value_net(state_tensor)
            return float(value.item())
    
    def save_model(self, filepath: str) -> None:
        """Save the model to file"""
        torch.save({
            'policy_net_state_dict': self.policy_net.state_dict(),
            'value_net_state_dict': self.value_net.state_dict(),
            'policy_optimizer_state_dict': self.policy_optimizer.state_dict(),
            'value_optimizer_state_dict': self.value_optimizer.state_dict(),
            'current_lr': self.current_lr,
            'current_entropy': self.current_entropy,
            'training_steps': self.training_steps,
            'config': self.config
        }, filepath)
    
    def load_model(self, filepath: str) -> None:
        """Load the model from file"""
        checkpoint = torch.load(filepath)
        
        self.policy_net.load_state_dict(checkpoint['policy_net_state_dict'])
        self.value_net.load_state_dict(checkpoint['value_net_state_dict'])
        self.policy_optimizer.load_state_dict(checkpoint['policy_optimizer_state_dict'])
        self.value_optimizer.load_state_dict(checkpoint['value_optimizer_state_dict'])
        
        self.current_lr = checkpoint['current_lr']
        self.current_entropy = checkpoint['current_entropy']
        self.training_steps = checkpoint['training_steps']
    
    def get_statistics(self) -> Dict[str, any]:
        """Get comprehensive statistics about the PPO system"""
        return {
            'training_steps': self.training_steps,
            'current_lr': self.current_lr,
            'current_entropy': self.current_entropy,
            'base_lr': self.base_lr,
            'base_entropy': self.base_entropy_coef,
            'lr_modulation': (self.current_lr - self.base_lr) / self.base_lr,
            'entropy_modulation': (self.current_entropy - self.base_entropy_coef) / self.base_entropy_coef,
            'last_stability': self.last_stability,
            'parameter_bounds': {
                'min_lr': self.min_lr,
                'max_lr': self.max_lr,
                'min_entropy': self.min_entropy,
                'max_entropy': self.max_entropy
            }
        }
    
    def reset_parameters(self) -> None:
        """Reset parameters to base values"""
        self.current_lr = self.base_lr
        self.current_entropy = self.base_entropy_coef
        
        # Update optimizers
        for param_group in self.policy_optimizer.param_groups:
            param_group['lr'] = self.current_lr
        for param_group in self.value_optimizer.param_groups:
            param_group['lr'] = self.current_lr
