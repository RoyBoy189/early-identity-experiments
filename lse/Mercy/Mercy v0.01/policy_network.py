#!/usr/bin/env python3
"""
Mercy AI System - Policy Network
================================
Neural network for action selection using stochastic sampling.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
import torch.optim as optim
import numpy as np
import logging
from typing import List, Tuple, Dict, Any
from mercy_core import config

logger = logging.getLogger(__name__)

class PolicyNetwork(nn.Module):
    """Policy network for action selection."""
    
    def __init__(self, input_size: int, hidden_size: int = 64, output_size: int = 2):
        super(PolicyNetwork, self).__init__()
        
        self.input_size = input_size
        self.hidden_size = hidden_size
        self.output_size = output_size
        
        # Neural network layers
        self.fc1 = nn.Linear(input_size, hidden_size)
        self.fc2 = nn.Linear(hidden_size, hidden_size)
        self.fc3 = nn.Linear(hidden_size, output_size)
        
        # Training step tracking for epsilon decay
        self.training_steps = 0
        
        # Initialize weights
        self._initialize_weights()
        
        logger.info(f"PolicyNetwork: Initialized with input_size={input_size}, hidden_size={hidden_size}, output_size={output_size}")
    
    def _initialize_weights(self):
        """Initialize network weights."""
        for module in self.modules():
            if isinstance(module, nn.Linear):
                nn.init.xavier_uniform_(module.weight)
                nn.init.constant_(module.bias, 0)
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass through the network."""
        x = F.relu(self.fc1(x))
        x = F.relu(self.fc2(x))
        x = self.fc3(x)
        return F.softmax(x, dim=-1)
    
    def get_action_probabilities(self, state_vector: List[float]) -> List[float]:
        """Get action probabilities from the policy network."""
        try:
            # Convert state vector to tensor
            state_tensor = torch.tensor(state_vector, dtype=torch.float32).unsqueeze(0)
            
            # Get raw logits from network
            logits = self.forward(state_tensor)
            
            # Apply softmax to get probabilities
            probabilities = F.softmax(logits, dim=1)
            
            # Convert to list and ensure we only have 2 actions (Assume_Coherence, Assume_Novelty)
            # Question_User is now an emergent state, not a chosen action
            prob_list = probabilities.squeeze().tolist()
            
            # Ensure we have exactly 2 probabilities
            if len(prob_list) != 2:
                logger.error(f"PolicyNetwork: Expected 2 probabilities, got {len(prob_list)}")
                return [0.5, 0.5]  # Default to equal probabilities
            
            # Normalize to ensure sum is exactly 1.0
            total = sum(prob_list)
            if total == 0 or np.isnan(total):
                logger.warning(f"PolicyNetwork: Invalid probabilities {prob_list}, using defaults")
                return [0.5, 0.5]
            
            # Normalize to exactly 1.0
            normalized_probs = [p / total for p in prob_list]
            
            # Final check for floating point precision
            if abs(sum(normalized_probs) - 1.0) > 1e-6:
                # Force normalization to exactly 1.0
                normalized_probs[0] = 1.0 - normalized_probs[1]
            
            logger.info(f"PolicyNetwork: Probabilities [Assume_Coherence: {normalized_probs[0]:.3f}, Assume_Novelty: {normalized_probs[1]:.3f}]")
            return normalized_probs
            
        except Exception as e:
            logger.error(f"PolicyNetwork Error in get_action_probabilities: {e}")
            return [0.5, 0.5]  # Default to equal probabilities
    
    def select_action(self, state_vector: List[float]) -> Tuple[str, float]:
        """Select action using stochastic sampling."""
        try:
            # Get action probabilities
            probabilities = self.get_action_probabilities(state_vector)
            
            # Validate probabilities
            if not probabilities or len(probabilities) != 2:
                logger.error(f"PolicyNetwork: Invalid probabilities {probabilities}")
                return "Question_User", 0.5
            
            # Check for invalid values
            if any(np.isnan(p) or p < 0 for p in probabilities):
                logger.error(f"PolicyNetwork: Invalid probability values {probabilities}")
                return "Question_User", 0.5
            
            # Epsilon-greedy exploration with proper decay
            epsilon_start = config.get("EPSILON_START", 1.0)
            epsilon_end = config.get("EPSILON_END", 0.1)  # Higher minimum exploration
            epsilon_decay = config.get("EPSILON_DECAY", 0.999)  # Much slower decay
            
            # Calculate current epsilon using actual training steps
            current_epsilon = max(epsilon_end, epsilon_start * (epsilon_decay ** self.training_steps))
            
            # FOR TESTING: Set balanced exploration/exploitation when using trained network
            import os
            if os.path.exists("trained_policy_network.pt"):
                current_epsilon = 0.9999  # Balanced exploration/exploitation
            
            # Epsilon-greedy decision
            if np.random.random() < current_epsilon:
                # Exploration: random action
                action_index = np.random.randint(0, 2)
                selected_action = ["Assume_Coherence", "Assume_Novelty"][action_index]
                confidence = 0.5  # Low confidence for exploration
                logger.info(f"PolicyNetwork: Exploration mode (epsilon={current_epsilon:.3f}) - random action: {selected_action}")
            else:
                # Exploitation: use probabilities
                action_index = np.random.choice(len(probabilities), p=probabilities)
                confidence = probabilities[action_index]
                
                # Map to action types (only Assume_Coherence and Assume_Novelty)
                action_types = ["Assume_Coherence", "Assume_Novelty"]
                selected_action = action_types[action_index]
                logger.info(f"PolicyNetwork: Exploitation mode (epsilon={current_epsilon:.3f}) - using learned probabilities")
            
            # Increment training steps
            self.training_steps += 1
            
            logger.info(f"PolicyNetwork: Selected action '{selected_action}' with confidence {confidence:.3f}")
            return selected_action, confidence
            
        except Exception as e:
            logger.error(f"PolicyNetwork Error in select_action: {e}")
            return "Question_User", 0.5
    
    def get_action_log_probabilities(self, state_vector: List[float]) -> torch.Tensor:
        """Get log probabilities for REINFORCE training."""
        try:
            state_tensor = torch.FloatTensor(state_vector).unsqueeze(0)
            probabilities = self.forward(state_tensor)
            return torch.log(probabilities)
            
        except Exception as e:
            logger.error(f"PolicyNetwork Error in get_action_log_probabilities: {e}")
            return torch.log(torch.FloatTensor([[1.0/3, 1.0/3, 1.0/3]]))
    
    def get_status(self) -> Dict[str, Any]:
        """Get network status."""
        total_params = sum(p.numel() for p in self.parameters())
        trainable_params = sum(p.numel() for p in self.parameters() if p.requires_grad)
        
        return {
            "input_size": self.input_size,
            "hidden_size": self.hidden_size,
            "output_size": self.output_size,
            "total_parameters": total_params,
            "trainable_parameters": trainable_params,
            "architecture": f"{self.input_size}-{self.hidden_size}-{self.hidden_size}-{self.output_size}"
        }

class PolicyNetworkManager:
    """Manages the policy network and its operations."""
    
    def __init__(self):
        self.policy_network = None
        self.optimizer = None
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        
        logger.info(f"PolicyNetworkManager: Using device {self.device}")
    
    def initialize(self, input_size: int = None, hidden_size: int = None, output_size: int = None):
        """Initialize the policy network."""
        try:
            # Get parameters from config or use defaults
            input_size = input_size or config.get("POLICY_INPUT_SIZE", 22)
            hidden_size = hidden_size or config.get("POLICY_HIDDEN_SIZE", 64)
            output_size = output_size or config.get("POLICY_OUTPUT_SIZE", 2)
            
            # Create network
            self.policy_network = PolicyNetwork(input_size, hidden_size, output_size).to(self.device)
            
            # Create optimizer
            learning_rate = config.get("REINFORCE_LEARNING_RATE", 0.001)
            self.optimizer = optim.Adam(self.policy_network.parameters(), lr=learning_rate)
            
            logger.info(f"PolicyNetworkManager: Initialized policy network")
            
        except Exception as e:
            logger.error(f"PolicyNetworkManager Error in initialize: {e}")
            raise
    
    def select_action(self, state_vector: List[float]) -> Tuple[str, float]:
        """Select action using the policy network."""
        if self.policy_network is None:
            logger.error("PolicyNetworkManager: Policy network not initialized")
            return "Question_User", 0.5
        
        return self.policy_network.select_action(state_vector)
    
    def get_action_probabilities(self, state_vector: List[float]) -> List[float]:
        """Get action probabilities."""
        if self.policy_network is None:
            logger.error("PolicyNetworkManager: Policy network not initialized")
            return [1.0/3, 1.0/3, 1.0/3]
        
        return self.policy_network.get_action_probabilities(state_vector)
    
    def get_action_log_probabilities(self, state_vector: List[float]) -> torch.Tensor:
        """Get log probabilities for training."""
        if self.policy_network is None:
            logger.error("PolicyNetworkManager: Policy network not initialized")
            return torch.log(torch.FloatTensor([[1.0/3, 1.0/3, 1.0/3]]))
        
        return self.policy_network.get_action_log_probabilities(state_vector)
    
    def save_model(self, filepath: str):
        """Save the policy network."""
        try:
            if self.policy_network is not None:
                torch.save({
                    'model_state_dict': self.policy_network.state_dict(),
                    'optimizer_state_dict': self.optimizer.state_dict() if self.optimizer else None,
                    'config': {
                        'input_size': self.policy_network.input_size,
                        'hidden_size': self.policy_network.hidden_size,
                        'output_size': self.policy_network.output_size
                    }
                }, filepath)
                logger.info(f"PolicyNetworkManager: Saved model to {filepath}")
            else:
                logger.error("PolicyNetworkManager: No model to save")
                
        except Exception as e:
            logger.error(f"PolicyNetworkManager Error in save_model: {e}")
    
    def load_model(self, filepath: str):
        """Load the policy network."""
        try:
            checkpoint = torch.load(filepath, map_location=self.device)
            
            # Initialize network with saved config
            config_data = checkpoint['config']
            self.policy_network = PolicyNetwork(
                config_data['input_size'],
                config_data['hidden_size'],
                config_data['output_size']
            ).to(self.device)
            
            # Load state dict
            self.policy_network.load_state_dict(checkpoint['model_state_dict'])
            
            # Initialize optimizer
            learning_rate = config.get("REINFORCE_LEARNING_RATE", 0.001)
            self.optimizer = optim.Adam(self.policy_network.parameters(), lr=learning_rate)
            
            # Load optimizer state if available
            if checkpoint['optimizer_state_dict']:
                self.optimizer.load_state_dict(checkpoint['optimizer_state_dict'])
            
            logger.info(f"PolicyNetworkManager: Loaded model from {filepath}")
            
        except Exception as e:
            logger.error(f"PolicyNetworkManager Error in load_model: {e}")
            raise
    
    def get_status(self) -> Dict[str, Any]:
        """Get manager status."""
        if self.policy_network is None:
            return {"status": "not_initialized"}
        
        return {
            "status": "initialized",
            "device": str(self.device),
            "network_status": self.policy_network.get_status(),
            "optimizer": type(self.optimizer).__name__ if self.optimizer else None
        } 