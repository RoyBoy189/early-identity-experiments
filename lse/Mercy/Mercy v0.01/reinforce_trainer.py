#!/usr/bin/env python3
"""
Mercy AI System - REINFORCE Trainer
===================================
Policy gradient training using REINFORCE algorithm.
"""

import torch
import torch.nn.functional as F
import numpy as np
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
from mercy_core import Action, config
from policy_network import PolicyNetworkManager
from scar_memory import ScarMemory

logger = logging.getLogger(__name__)

class ReinforceTrainer:
    """REINFORCE algorithm trainer for policy network."""
    
    def __init__(self, policy_network_manager: PolicyNetworkManager, scar_memory: ScarMemory):
        self.policy_network_manager = policy_network_manager
        self.scar_memory = scar_memory
        self.learning_rate = config.get("REINFORCE_LEARNING_RATE", 0.001)
        self.discount_factor = config.get("REINFORCE_DISCOUNT_FACTOR", 0.95)
        self.gradient_clip_value = config.get("GRADIENT_CLIP_VALUE", 1.0)
        
        # Training history
        self.training_history = []
        self.recent_rewards = []
        
        logger.info(f"ReinforceTrainer: Initialized with learning_rate={self.learning_rate}")
    
    def train_on_experience(self, experience: Dict[str, Any], reward: float) -> Dict[str, Any]:
        """Train the policy network on a single experience."""
        try:
            # Extract experience components
            state_vector = experience['state']
            action_log_prob = experience['action_log_prob']
            
            # Calculate baseline
            baseline = self._calculate_dynamic_baseline()
            
            # Calculate advantage
            advantage = reward - baseline
            
            # Normalize advantage
            normalized_advantage = self._normalize_advantage(advantage)
            
            # Get log probability directly from the Policy Network
            # This ensures the loss is connected to the network's computational graph
            state_tensor = torch.tensor(state_vector, dtype=torch.float32, requires_grad=True)
            action_probs = self.policy_network_manager.policy_network(state_tensor)
            
            # Get the log probability of the action that was actually taken
            # We need to determine which action was taken from the experience
            if 'action_index' in experience:
                action_index = experience['action_index']
            else:
                # Default to first action (Assume_Coherence)
                action_index = 0
            
            # Get log probability of the taken action
            log_prob = torch.log(action_probs[0, action_index])
            
            # Calculate policy loss for this single experience
            policy_loss = -log_prob * normalized_advantage
            
            # Update policy network
            self._update_policy_network(policy_loss)
            
            # Record training info
            training_info = {
                "timestamp": datetime.now().isoformat(),
                "reward": reward,
                "baseline": baseline,
                "advantage": advantage,
                "normalized_advantage": normalized_advantage,
                "policy_loss": policy_loss.item() if hasattr(policy_loss, 'item') else policy_loss,
                "experience_id": experience.get('involved_scar_id', 'unknown')
            }
            self.training_history.append(training_info)
            
            # Update recent rewards for baseline calculation
            self.recent_rewards.append(reward)
            if len(self.recent_rewards) > 100:  # Keep only recent 100 rewards
                self.recent_rewards = self.recent_rewards[-100:]
            
            logger.info(f"ReinforceTrainer: Trained on experience with reward={reward:.3f}, advantage={advantage:.3f}")
            return {"success": True, "training_info": training_info}
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in train_on_experience: {e}")
            return {"success": False, "error": str(e)}
    
    def train_on_feedback(self, feedback: str, action_history: List[Action]) -> Dict[str, Any]:
        """Train the policy network on user feedback."""
        try:
            if not action_history:
                logger.warning("ReinforceTrainer: No action history provided for training")
                return {"success": False, "error": "No action history"}
            
            # Calculate reward from feedback
            reward = self._calculate_reward_from_feedback(feedback)
            
            # Calculate baseline
            baseline = self._calculate_dynamic_baseline()
            
            # Calculate advantage
            advantage = reward - baseline
            
            # Normalize advantage
            normalized_advantage = self._normalize_advantage(advantage)
            
            # Get log probabilities for actions in history
            log_probs = []
            for action in action_history:
                # Recreate state vector for the action (simplified)
                state_vector = self._recreate_state_vector_for_action(action)
                log_prob = self.policy_network_manager.get_action_log_probabilities(state_vector)
                log_probs.append(log_prob)
            
            # Calculate policy loss
            policy_loss = self._calculate_policy_loss(log_probs, normalized_advantage)
            
            # Update policy network
            self._update_policy_network(policy_loss)
            
            # Update truth values for scars involved in actions
            self._update_truth_values_for_actions(action_history, reward)
            
            # Record training info
            training_info = {
                "timestamp": datetime.now().isoformat(),
                "reward": reward,
                "baseline": baseline,
                "advantage": advantage,
                "normalized_advantage": normalized_advantage,
                "policy_loss": policy_loss.item() if hasattr(policy_loss, 'item') else policy_loss,
                "action_count": len(action_history),
                "feedback": feedback[:100]  # Truncate for logging
            }
            self.training_history.append(training_info)
            
            logger.info(f"ReinforceTrainer: Trained with reward={reward:.3f}, advantage={advantage:.3f}")
            return {"success": True, "training_info": training_info}
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in train_on_feedback: {e}")
            return {"success": False, "error": str(e)}
    
    def _calculate_reward_from_feedback(self, feedback: str) -> float:
        """Calculate reward from user feedback."""
        try:
            feedback_lower = feedback.lower()
            
            # Positive feedback indicators
            positive_indicators = [
                "good", "great", "excellent", "perfect", "right", "correct", "yes", "agree",
                "understand", "helpful", "useful", "accurate", "appropriate", "sensible",
                "smart", "intelligent", "reasonable", "logical", "coherent", "consistent"
            ]
            
            # Negative feedback indicators
            negative_indicators = [
                "bad", "wrong", "incorrect", "no", "disagree", "confused", "unclear",
                "inappropriate", "silly", "stupid", "illogical", "incoherent", "inconsistent",
                "misunderstood", "off-topic", "irrelevant"
            ]
            
            # Calculate user reward
            user_reward = 0.0
            positive_count = sum(1 for indicator in positive_indicators if indicator in feedback_lower)
            negative_count = sum(1 for indicator in negative_indicators if indicator in feedback_lower)
            
            if positive_count > negative_count:
                user_reward = 1.0
            elif negative_count > positive_count:
                user_reward = -1.0
            else:
                user_reward = 0.0  # Neutral
            
            # Add structural conscience penalty for Question_User actions
            structural_penalty = 0.0
            if hasattr(self, 'last_action_type') and self.last_action_type == "Question_User":
                structural_penalty = -0.2  # Small penalty for questioning
                logger.info(f"ReinforceTrainer: Applied structural penalty (-0.2) for Question_User")
            
            # Calculate total reward: R_total = R_user + R_structural
            total_reward = user_reward + structural_penalty
            
            logger.info(f"ReinforceTrainer: User reward={user_reward:.3f}, structural penalty={structural_penalty:.3f}, total={total_reward:.3f}")
            return total_reward
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in _calculate_reward_from_feedback: {e}")
            return 0.0
    
    def _calculate_dynamic_baseline(self) -> float:
        """Calculate dynamic baseline using trig graph approach."""
        try:
            # Get recent rewards
            if len(self.recent_rewards) < 5:
                # Use simple average if not enough history
                baseline = sum(self.recent_rewards) / len(self.recent_rewards) if self.recent_rewards else 0.0
            else:
                # Use trig graph approach with dynamic K
                recent_rewards = self.recent_rewards[-10:]  # Last 10 rewards
                
                # Calculate structural significance as dynamic K
                k_factor = self._calculate_structural_significance()
                
                # Trig graph baseline calculation
                reward_sum = sum(recent_rewards)
                reward_count = len(recent_rewards)
                
                if reward_count > 0:
                    # Wave-like baseline calculation
                    baseline = (reward_sum / reward_count) * (1 + k_factor * 0.1)
                else:
                    baseline = 0.0
            
            logger.info(f"ReinforceTrainer: Calculated dynamic baseline {baseline:.3f}")
            return baseline
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in _calculate_dynamic_baseline: {e}")
            return 0.0
    
    def _calculate_structural_significance(self) -> float:
        """Calculate structural significance for dynamic K factor."""
        try:
            # Get current SEA (Structural Evolution Anchor) significance
            viable_scars = self.scar_memory.get_scars_by_tag("sip") + self.scar_memory.get_scars_by_tag("origin")
            
            if not viable_scars:
                return 1.0  # Default K factor
            
            # Calculate average confidence of structural anchors
            total_confidence = sum(scar.truth_value.confidence for scar in viable_scars)
            avg_confidence = total_confidence / len(viable_scars)
            
            # Use confidence as K factor (higher confidence = higher K)
            k_factor = avg_confidence
            
            logger.info(f"ReinforceTrainer: Calculated structural significance K={k_factor:.3f}")
            return k_factor
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in _calculate_structural_significance: {e}")
            return 1.0
    
    def _normalize_advantage(self, advantage: float) -> float:
        """Normalize advantage for training stability."""
        try:
            # Add to recent rewards for normalization
            self.recent_rewards.append(advantage)
            
            # Keep only recent rewards
            if len(self.recent_rewards) > 100:
                self.recent_rewards = self.recent_rewards[-100:]
            
            # Calculate running statistics
            if len(self.recent_rewards) > 1:
                mean_advantage = np.mean(self.recent_rewards)
                std_advantage = np.std(self.recent_rewards)
                
                if std_advantage > 0:
                    normalized_advantage = (advantage - mean_advantage) / std_advantage
                else:
                    normalized_advantage = advantage
            else:
                normalized_advantage = advantage
            
            # Clip to prevent extreme values
            normalized_advantage = max(-3.0, min(3.0, normalized_advantage))
            
            return normalized_advantage
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in _normalize_advantage: {e}")
            return advantage
    
    def _recreate_state_vector_for_action(self, action: Action) -> List[float]:
        """Recreate state vector for an action (simplified)."""
        try:
            # This is a simplified recreation - in practice, you'd want to store the actual state
            # For now, we'll create a basic vector based on action type
            if action.action_type == "Assume_Coherence":
                return [0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1]
            elif action.action_type == "Assume_Novelty":
                return [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
            else:  # Question_User
                return [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
                
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in _recreate_state_vector_for_action: {e}")
            return [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
    
    def _calculate_single_policy_loss(self, action_log_prob: float, advantage: float) -> torch.Tensor:
        """Calculate policy loss for a single experience."""
        try:
            # Convert to tensors
            log_prob_tensor = torch.tensor(action_log_prob, dtype=torch.float32, requires_grad=True)
            advantage_tensor = torch.tensor(advantage, dtype=torch.float32)
            
            # Calculate REINFORCE loss: -log_prob * advantage
            loss = -log_prob_tensor * advantage_tensor
            
            return loss
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in _calculate_single_policy_loss: {e}")
            return torch.tensor(0.0, requires_grad=True)
    
    def _calculate_policy_loss(self, log_probs: List[torch.Tensor], advantage: float) -> torch.Tensor:
        """Calculate policy loss for REINFORCE."""
        try:
            if not log_probs:
                return torch.tensor(0.0)
            
            # Convert advantage to tensor
            advantage_tensor = torch.tensor(advantage, dtype=torch.float32)
            
            # Calculate loss for each action
            losses = []
            for log_prob in log_probs:
                # Get the log probability of the taken action (simplified)
                action_log_prob = log_prob[0, 0]  # Assume first action
                loss = -action_log_prob * advantage_tensor
                losses.append(loss)
            
            # Average the losses
            total_loss = torch.stack(losses).mean()
            
            return total_loss
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in _calculate_policy_loss: {e}")
            return torch.tensor(0.0)
    
    def _update_policy_network(self, loss: torch.Tensor):
        """Update the policy network."""
        try:
            if self.policy_network_manager.policy_network is None:
                logger.error("ReinforceTrainer: Policy network not initialized")
                return
            
            # Zero gradients
            self.policy_network_manager.optimizer.zero_grad()
            
            # Backward pass
            loss.backward()
            
            # Gradient clipping
            torch.nn.utils.clip_grad_norm_(
                self.policy_network_manager.policy_network.parameters(), 
                self.gradient_clip_value
            )
            
            # Update weights
            self.policy_network_manager.optimizer.step()
            
            logger.info(f"ReinforceTrainer: Updated policy network with loss {loss.item():.6f}")
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in _update_policy_network: {e}")
    
    def _update_truth_values_for_actions(self, action_history: List[Action], reward: float):
        """Update truth values for scars involved in actions."""
        try:
            for action in action_history:
                for scar_id in action.scar_ids:
                    # Update truth value based on reward
                    if reward > 0:
                        # Positive feedback
                        self.scar_memory.update_scar_truth_value(scar_id, 1.0, 1.0)
                    elif reward < 0:
                        # Negative feedback
                        self.scar_memory.update_scar_truth_value(scar_id, 0.0, 1.0)
                    else:
                        # Neutral feedback
                        self.scar_memory.update_scar_truth_value(scar_id, 0.5, 1.0)
            
            logger.info(f"ReinforceTrainer: Updated truth values for {len(action_history)} actions")
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in _update_truth_values_for_actions: {e}")
    
    def get_training_stats(self) -> Dict[str, Any]:
        """Get training statistics."""
        try:
            if not self.training_history:
                return {"training_count": 0}
            
            recent_training = self.training_history[-10:]  # Last 10 training sessions
            
            return {
                "training_count": len(self.training_history),
                "recent_rewards": [t["reward"] for t in recent_training],
                "recent_advantages": [t["advantage"] for t in recent_training],
                "average_reward": np.mean([t["reward"] for t in recent_training]),
                "average_advantage": np.mean([t["advantage"] for t in recent_training]),
                "learning_rate": self.learning_rate,
                "discount_factor": self.discount_factor
            }
            
        except Exception as e:
            logger.error(f"ReinforceTrainer Error in get_training_stats: {e}")
            return {"error": str(e)}
    
    def get_status(self) -> Dict[str, Any]:
        """Get trainer status."""
        return {
            "status": "initialized",
            "learning_rate": self.learning_rate,
            "discount_factor": self.discount_factor,
            "gradient_clip_value": self.gradient_clip_value,
            "training_stats": self.get_training_stats()
        } 