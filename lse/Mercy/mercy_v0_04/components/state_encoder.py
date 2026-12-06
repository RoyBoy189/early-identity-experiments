"""
Simplified State Encoder for Mercy v0.04

This encoder provides stable normalization and context extraction
without the complex sensitivity issues of previous versions.
"""

import numpy as np
from typing import Dict, List, Optional, Tuple


class StateEncoder:
    """
    Simplified state encoder with stable normalization.
    
    This encoder focuses on reliable state representation without
    complex internal state tracking that could cause sensitivity issues.
    """
    
    def __init__(self, config):
        self.config = config
        
        # Dimensions
        self.environment_dim = config.environment_dim
        self.context_dimension = config.context_dimension
        
        # Normalization parameters
        self.normalization_rate = config.normalization_rate
        self.stability_threshold = config.stability_threshold
        self.min_std_value = config.min_std_value
        self.observation_count_threshold = config.observation_count_threshold
        
        # Statistics tracking
        self.observation_count = 0
        self.running_mean = np.zeros(self.environment_dim)
        self.running_variance = np.ones(self.environment_dim)
        self.mean_values = np.zeros(self.environment_dim)
        self.std_values = np.ones(self.environment_dim)
        
        # Context extraction
        self.context_features = []
        
    def encode_environment(self, raw_state: np.ndarray) -> np.ndarray:
        """
        Encode raw environment state into normalized representation.
        
        Args:
            raw_state: Raw environment state vector
            
        Returns:
            Normalized state vector
        """
        if len(raw_state) != self.environment_dim:
            raise ValueError(f"Expected state dimension {self.environment_dim}, got {len(raw_state)}")
        
        # Update statistics
        self._update_statistics(raw_state)
        
        # Normalize state
        normalized_state = self._normalize_state(raw_state)
        
        return normalized_state
    
    def extract_context(self, state: np.ndarray, cycle: int) -> np.ndarray:
        """
        Extract context vector for relational consistency engine.
        
        Args:
            state: Normalized state vector
            cycle: Current cycle number
            
        Returns:
            Context vector for pattern matching
        """
        # Basic context features
        context_features = []
        
        # State features
        context_features.extend(state.tolist())
        
        # Temporal features
        context_features.append(np.sin(cycle * 0.01))  # Cyclical time
        context_features.append(np.cos(cycle * 0.01))  # Cyclical time
        context_features.append(cycle % 100 / 100.0)   # Normalized cycle
        
        # Statistical features
        context_features.append(np.mean(state))
        context_features.append(np.std(state))
        context_features.append(np.max(state))
        context_features.append(np.min(state))
        
        # Ensure context dimension matches expected size
        context_vector = np.array(context_features[:self.context_dimension])
        
        # Pad or truncate to exact dimension
        if len(context_vector) < self.context_dimension:
            padding = np.zeros(self.context_dimension - len(context_vector))
            context_vector = np.concatenate([context_vector, padding])
        elif len(context_vector) > self.context_dimension:
            context_vector = context_vector[:self.context_dimension]
        
        return context_vector
    
    def _update_statistics(self, state: np.ndarray) -> None:
        """Update running statistics for normalization"""
        self.observation_count += 1
        
        # Use exponential moving average for stability
        alpha = min(self.normalization_rate, 1.0 / self.observation_count)
        
        # Update running mean and variance
        delta = state - self.running_mean
        self.running_mean += alpha * delta
        self.running_variance += alpha * (delta * delta - self.running_variance)
        
        # Update final statistics only after sufficient observations
        if self.observation_count > self.observation_count_threshold:
            self.mean_values = self.running_mean.copy()
            self.std_values = np.sqrt(self.running_variance + 1e-8)
            
            # Ensure minimum standard deviation for stability
            self.std_values = np.maximum(self.std_values, self.min_std_value)
    
    def _normalize_state(self, state: np.ndarray) -> np.ndarray:
        """Normalize state using current statistics"""
        if self.observation_count <= self.observation_count_threshold:
            # Use simple normalization for early observations
            return (state - np.mean(state)) / (np.std(state) + 1e-8)
        
        # Use learned statistics
        normalized = (state - self.mean_values) / self.std_values
        
        # Clip extreme values to prevent instability
        normalized = np.clip(normalized, -5.0, 5.0)
        
        return normalized
    
    def get_statistics(self) -> Dict[str, any]:
        """Get encoder statistics"""
        return {
            'observation_count': self.observation_count,
            'mean_values': self.mean_values.tolist(),
            'std_values': self.std_values.tolist(),
            'running_mean': self.running_mean.tolist(),
            'running_variance': self.running_variance.tolist(),
            'normalization_stable': self.observation_count > self.observation_count_threshold
        }
    
    def reset(self) -> None:
        """Reset encoder to initial state"""
        self.observation_count = 0
        self.running_mean = np.zeros(self.environment_dim)
        self.running_variance = np.ones(self.environment_dim)
        self.mean_values = np.zeros(self.environment_dim)
        self.std_values = np.ones(self.environment_dim)
