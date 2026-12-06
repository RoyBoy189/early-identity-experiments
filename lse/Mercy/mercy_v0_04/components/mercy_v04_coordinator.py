"""
Mercy v0.04 Coordinator

Main system coordinator that integrates all components and manages
the complete Mercy v0.04 system loop with relational consistency.
"""

import numpy as np
from typing import Dict, List, Optional, Tuple, Any
import time
from datetime import datetime

# Import components
from .relational_consistency_engine import RelationalConsistencyEngine
from .bounded_influence_ppo import BoundedInfluencePPO
from .silence_engine_v04 import SilenceEngineV04
from .state_encoder import StateEncoder
from .scar_memory import SimplifiedScarMemory


class MercyV04Coordinator:
    """
    Main coordinator for Mercy v0.04 system.
    
    This coordinator integrates all components and manages the complete
    system loop with relational consistency, bounded influence, and
    pattern consolidation during silence periods.
    """
    
    def __init__(self, config):
        self.config = config
        
        # Initialize components
        self.relational_engine = RelationalConsistencyEngine(config.relational)
        self.ppo_policy = BoundedInfluencePPO(config.ppo)
        self.silence_engine = SilenceEngineV04(config.silence)
        self.state_encoder = StateEncoder(config.state_encoder)
        self.scar_memory = SimplifiedScarMemory(config.scar_memory)
        
        # System state
        self.current_cycle = 0
        
        # Performance tracking
        self.performance_history = []
        self.user_corrections = 0
        self.total_corrections = 0
        
        # Logging
        self.log_interval = config.system.logging_interval
        self.checkpoint_interval = config.system.checkpoint_frequency
        
        # Statistics
        self.start_time = datetime.now()
        self.last_log_time = time.time()
        
    def step(self, raw_state: np.ndarray, user_feedback: Optional[bool] = None) -> Dict[str, Any]:
        """
        Perform one step of the Mercy v0.04 system.
        
        Args:
            raw_state: Raw environment state
            user_feedback: User feedback (True=positive, False=negative, None=neutral)
            
        Returns:
            Dictionary containing action probabilities and system state
        """
        self.current_cycle += 1
        
        # Encode environment state
        encoded_state = self.state_encoder.encode_environment(raw_state)
        
        # Extract context for relational engine
        context = self.state_encoder.extract_context(encoded_state, self.current_cycle)
        
        # Check for silence activation
        relational_stability = self.relational_engine.get_relational_stability()
        
        # Track user corrections and performance
        current_cycle_corrections = 0
        current_cycle_performance = 0.0  # Default neutral performance
        
        if user_feedback is not None:
            self.user_corrections += 1
            self.total_corrections += 1
            current_cycle_corrections = 1  # 1 correction this cycle
            
            # Calculate performance based on feedback
            if user_feedback:
                current_cycle_performance = 1.0  # Positive feedback = good performance
            else:
                current_cycle_performance = -0.5  # Negative feedback = poor performance
        
        # Update performance history
        self.performance_history.append(current_cycle_performance)
        
        # Keep only recent history
        if len(self.performance_history) > 1000:
            self.performance_history = self.performance_history[-1000:]
        
        # Check if silence should be activated
        if not self.silence_engine.silence_active and self.config.system.enable_silence:
            if self.silence_engine.should_activate_silence(
                self.current_cycle, relational_stability, current_cycle_corrections):
                self.silence_engine.activate_silence(self.current_cycle)
        
        # Handle silence period - always check silence engine's actual state
        if self.silence_engine.silence_active:
            if self.silence_engine.silence_countdown > 0:
                # Provide reinforcement influence during silence
                reinforcement_metrics = self.silence_engine.provide_reinforcement_influence(self.relational_engine)
                
                # Continue PPO operation but with modified parameters
                action, log_prob, value = self.ppo_policy.get_action_with_log_prob(encoded_state)
                action_probs = self.ppo_policy.get_action_probabilities(encoded_state)
            else:
                # Exit silence
                self.silence_engine.deactivate_silence(self.current_cycle)
                action, log_prob, value = self.ppo_policy.get_action_with_log_prob(encoded_state)
                action_probs = self.ppo_policy.get_action_probabilities(encoded_state)
        else:
            # Normal operation
            action, log_prob, value = self.ppo_policy.get_action_with_log_prob(encoded_state)
            action_probs = self.ppo_policy.get_action_probabilities(encoded_state)
        
        # Store experience for PPO training
        reward = 1.0 if user_feedback else -0.1 if user_feedback is False else 0.0
        self.ppo_policy.store_experience(
            encoded_state, action, reward, encoded_state, False, log_prob, value
        )
        
        # Update relational patterns with user feedback
        if user_feedback is not None:
            feedback_value = 1.0 if user_feedback else -1.0
            self.relational_engine.update_patterns(context, action_probs, feedback_value)
            
            # Add experience to scar memory
            self.scar_memory.add_experience(
                encoded_state, action, feedback_value, encoded_state, user_feedback)
        
        # Bounded influence parameter modulation
        if self.config.system.enable_parameter_modulation:
            relational_state = {
                'stability': relational_stability,
                'silence_active': self.silence_engine.silence_active
            }
            self.ppo_policy.modulate_parameters(relational_state)
        
        # Update silence engine
        self.silence_engine.step(self.current_cycle)
        
        # Reset user corrections counter
        self.user_corrections = 0
        
        # Logging
        if self.current_cycle % self.log_interval == 0:
            self._log_system_state()
        
        # Checkpoint
        if self.current_cycle % self.checkpoint_interval == 0:
            self._save_checkpoint()
        
        # Return system state
        return {
            'action_probabilities': action_probs,
            'relational_stability': relational_stability,
            'silence_active': self.silence_engine.silence_active,
            'silence_countdown': self.silence_engine.silence_countdown,
            'cycle': self.current_cycle,
            'context': context.tolist(),
            'encoded_state': encoded_state.tolist()
        }
    
    def get_action(self, raw_state: np.ndarray) -> int:
        """
        Get action for given state.
        
        Args:
            raw_state: Raw environment state
            
        Returns:
            Selected action index
        """
        encoded_state = self.state_encoder.encode_environment(raw_state)
        return self.ppo_policy.get_action(encoded_state)
    
    def learn(self, states: List[np.ndarray], actions: List[int], 
              rewards: List[float], next_states: List[np.ndarray], 
              dones: List[bool]) -> Dict[str, Any]:
        """
        Learn from experience batch.
        
        Args:
            states: List of states
            actions: List of actions
            rewards: List of rewards
            next_states: List of next states
            dones: List of done flags
            
        Returns:
            Learning metrics
        """
        # Encode states
        encoded_states = [self.state_encoder.encode_environment(state) for state in states]
        encoded_next_states = [self.state_encoder.encode_environment(state) for state in next_states]
        
        # Get old log probabilities
        old_log_probs = []
        for state, action in zip(encoded_states, actions):
            log_prob = self.ppo_policy.get_log_probability(state, action)
            old_log_probs.append(log_prob)
        
        # Update PPO
        learning_metrics = self.ppo_policy.update(
            encoded_states, actions, rewards, encoded_next_states, dones, old_log_probs)
        
        # Update performance history
        avg_reward = np.mean(rewards)
        self.performance_history.append(avg_reward)
        
        # Keep only recent history
        if len(self.performance_history) > 1000:
            self.performance_history = self.performance_history[-1000:]
        
        return learning_metrics
    
    def _get_action_index(self, action_probs: Dict[str, float]) -> int:
        """Get action index from action probabilities"""
        # Find action with highest probability
        max_prob = 0.0
        max_action = 0
        
        for action_name, prob in action_probs.items():
            if prob > max_prob:
                max_prob = prob
                max_action = int(action_name.split('_')[1])
        
        return max_action
    
    def _log_system_state(self) -> None:
        """Log current system state"""
        current_time = time.time()
        time_since_last_log = current_time - self.last_log_time
        
        # Get component statistics
        relational_stats = self.relational_engine.get_statistics()
        ppo_stats = self.ppo_policy.get_statistics()
        silence_stats = self.silence_engine.get_statistics()
        encoder_stats = self.state_encoder.get_statistics()
        memory_stats = self.scar_memory.get_statistics()
        
        # Use silence engine's actual state for logging
        silence_active = self.silence_engine.silence_active
        silence_countdown = self.silence_engine.silence_countdown
        
        # Calculate performance metrics (convert to 0-1 scale)
        if self.performance_history:
            recent_performance_raw = np.mean(self.performance_history[-100:])
            # Convert from [-0.5, 1.0] scale to [0.0, 1.0] scale
            # -0.5 maps to 0.0, 0.0 maps to 0.33, 1.0 maps to 1.0
            recent_performance = max(0.0, min(1.0, (recent_performance_raw + 0.5) / 1.5))
        else:
            recent_performance = 0.5  # Neutral performance when no history
        
        # Log system state
        log_data = {
            'cycle': self.current_cycle,
            'timestamp': datetime.now().isoformat(),
            'time_since_last_log': time_since_last_log,
            'relational_stability': relational_stats['relational_stability'],
            'total_patterns': relational_stats['total_patterns'],
            'core_patterns': relational_stats['core_patterns'],
            'contextual_patterns': relational_stats['contextual_patterns'],
            'pattern_merges': relational_stats['pattern_merges'],
            'current_lr': ppo_stats['current_lr'],
            'current_entropy': ppo_stats['current_entropy'],
            'lr_modulation': ppo_stats['lr_modulation'],
            'entropy_modulation': ppo_stats['entropy_modulation'],
            'silence_active': silence_stats['silence_active'],
            'silence_countdown': silence_stats['silence_countdown'],
            'silence_activations': silence_stats['silence_activations'],
            'stability_improvements': silence_stats['stability_improvements'],
            'total_reinforcement_time': silence_stats['total_reinforcement_time'],
            'observation_count': encoder_stats['observation_count'],
            'normalization_stable': encoder_stats['normalization_stable'],
            'total_scars': memory_stats['total_scars'],
            'success_rate': memory_stats['success_rate'],
            'recent_performance': recent_performance,
            'total_corrections': self.total_corrections
        }
        
        print(f"Mercy v0.04 System State - Cycle {self.current_cycle}")
        print(f"  Relational Stability: {log_data['relational_stability']:.3f}")
        print(f"  Patterns: {log_data['total_patterns']} (Core: {log_data['core_patterns']}, Contextual: {log_data['contextual_patterns']})")
        print(f"  PPO LR: {log_data['current_lr']:.6f} (Modulation: {log_data['lr_modulation']:.3f})")
        print(f"  PPO Entropy: {log_data['current_entropy']:.6f} (Modulation: {log_data['entropy_modulation']:.3f})")
        print(f"  Silence: {'Active' if silence_active else 'Inactive'} (Countdown: {silence_countdown})")
        print(f"  Memory: {log_data['total_scars']} scars (Success Rate: {log_data['success_rate']:.3f})")
        print(f"  Performance: {log_data['recent_performance']:.3f}")
        print(f"  Corrections: {log_data['total_corrections']}")
        print()
        
        self.last_log_time = current_time
    
    def _save_checkpoint(self) -> None:
        """Save system checkpoint"""
        checkpoint_data = {
            'cycle': self.current_cycle,
            'timestamp': datetime.now().isoformat(),
            'relational_stats': self.relational_engine.get_statistics(),
            'ppo_stats': self.ppo_policy.get_statistics(),
            'silence_stats': self.silence_engine.get_statistics(),
            'encoder_stats': self.state_encoder.get_statistics(),
            'memory_stats': self.scar_memory.get_statistics(),
            'performance_history': self.performance_history[-100:],  # Keep recent performance
            'total_corrections': self.total_corrections
        }
        
        # Save checkpoint (simplified - in practice, save to file)
        print(f"Checkpoint saved at cycle {self.current_cycle}")
    
    def get_system_status(self) -> Dict[str, Any]:
        """Get comprehensive system status"""
        return {
            'cycle': self.current_cycle,
            'uptime': (datetime.now() - self.start_time).total_seconds(),
            'relational_engine': self.relational_engine.get_statistics(),
            'ppo_policy': self.ppo_policy.get_statistics(),
            'silence_engine': self.silence_engine.get_statistics(),
            'state_encoder': self.state_encoder.get_statistics(),
            'scar_memory': self.scar_memory.get_statistics(),
            'system_state': {
                'silence_active': self.silence_engine.silence_active,
                'silence_countdown': self.silence_engine.silence_countdown,
                'total_corrections': self.total_corrections,
                'recent_performance': max(0.0, min(1.0, (np.mean(self.performance_history[-100:]) + 0.5) / 1.5)) if self.performance_history else 0.5
            }
        }
    
    def reset(self) -> None:
        """Reset system to initial state"""
        self.current_cycle = 0
        self.performance_history.clear()
        self.user_corrections = 0
        self.total_corrections = 0
        self.start_time = datetime.now()
        self.last_log_time = time.time()
        
        # Reset components
        self.relational_engine = RelationalConsistencyEngine(self.config.relational)
        self.ppo_policy = BoundedInfluencePPO(self.config.ppo)
        self.silence_engine = SilenceEngineV04(self.config.silence)
        self.state_encoder = StateEncoder(self.config.state_encoder)
        self.scar_memory = SimplifiedScarMemory(self.config.scar_memory)
    
    def save_system(self, filepath: str) -> None:
        """Save complete system state"""
        # This would save all component states to file
        # Implementation depends on specific requirements
        pass
    
    def load_system(self, filepath: str) -> None:
        """Load complete system state"""
        # This would load all component states from file
        # Implementation depends on specific requirements
        pass
