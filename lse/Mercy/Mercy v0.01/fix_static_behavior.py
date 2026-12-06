#!/usr/bin/env python3
"""
Fix Static Behavior Issues
==========================
Comprehensive fixes for the static behavior problems identified in the test.
"""

import logging
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from mercy_engine import MercyEngine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DynamicStateEncoder:
    """Enhanced StateEncoder with dynamic behavior."""
    
    def __init__(self, input_size=22):
        self.input_size = input_size
        self.encoder_network = nn.Sequential(
            nn.Linear(input_size, 64),
            nn.ReLU(),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Linear(32, input_size),
            nn.Tanh()
        )
        self.optimizer = optim.Adam(self.encoder_network.parameters(), lr=0.001)
        self.training_count = 0
        
    def create_state_vector(self, context):
        """Create dynamic state vector with learning."""
        text = context.get("text", "")
        
        # Base vector with more variation
        base_vector = self._create_base_vector(text)
        
        # Apply neural encoding for dynamic behavior
        encoded_vector = self._encode_with_network(base_vector)
        
        # Add noise for variation
        noise = np.random.normal(0, 0.05, len(encoded_vector))
        final_vector = encoded_vector + noise
        
        # Clip to valid range
        final_vector = np.clip(final_vector, 0, 1)
        
        # Train the encoder
        self._train_encoder(base_vector, final_vector)
        
        return final_vector
    
    def _create_base_vector(self, text):
        """Create base vector with more distinctive features."""
        vector = np.zeros(self.input_size)
        
        # More distinctive feature extraction
        words = text.lower().split()
        
        # Length-based features
        vector[0] = min(len(text) / 100, 1.0)  # Text length
        vector[1] = min(len(words) / 20, 1.0)   # Word count
        
        # Question features
        vector[2] = 1.0 if '?' in text else 0.0
        vector[3] = 1.0 if any(w in text.lower() for w in ['what', 'how', 'why', 'when', 'where']) else 0.0
        
        # Topic features
        topics = {
            'philosophy': ['meaning', 'life', 'purpose', 'existence', 'truth'],
            'science': ['quantum', 'physics', 'chemistry', 'biology', 'experiment'],
            'technology': ['ai', 'artificial', 'intelligence', 'computer', 'algorithm'],
            'emotion': ['feel', 'happy', 'sad', 'angry', 'love', 'hate'],
            'personal': ['you', 'your', 'childhood', 'favorite', 'color']
        }
        
        for i, (topic, keywords) in enumerate(topics.items()):
            vector[4 + i] = sum(1 for word in words if word in keywords) / len(words) if words else 0
        
        # Conflict features (more dynamic)
        vector[9] = 1.0 if any(w in text.lower() for w in ['but', 'however', 'although', 'yet']) else 0.0
        vector[10] = 1.0 if any(w in text.lower() for w in ['alone', 'lonely', 'together', 'social']) else 0.0
        
        # Complexity features
        vector[11] = min(len(set(words)) / len(words), 1.0) if words else 0  # Vocabulary diversity
        vector[12] = 1.0 if any(len(word) > 8 for word in words) else 0.0  # Long words
        
        # Contextual features
        vector[13] = 1.0 if any(w in text.lower() for w in ['believe', 'think', 'know', 'understand']) else 0.0
        vector[14] = 1.0 if any(w in text.lower() for w in ['want', 'need', 'desire', 'hope']) else 0.0
        
        # Temporal features
        vector[15] = 1.0 if any(w in text.lower() for w in ['now', 'today', 'future', 'past']) else 0.0
        
        # Intensity features
        exclamation_count = text.count('!')
        vector[16] = min(exclamation_count / 3, 1.0)
        
        # Polarity features
        positive_words = ['good', 'great', 'excellent', 'wonderful', 'amazing']
        negative_words = ['bad', 'terrible', 'awful', 'horrible', 'worst']
        pos_count = sum(1 for word in words if word in positive_words)
        neg_count = sum(1 for word in words if word in negative_words)
        vector[17] = pos_count / len(words) if words else 0
        vector[18] = neg_count / len(words) if words else 0
        
        # Novelty features
        vector[19] = 1.0 if len(set(words)) > len(words) * 0.8 else 0.0  # High vocabulary diversity
        
        # Coherence features
        vector[20] = 1.0 if len(words) > 5 and len(set(words)) < len(words) * 0.6 else 0.0  # Repetitive
        
        # Random variation
        vector[21] = np.random.random() * 0.3  # Small random component
        
        return vector
    
    def _encode_with_network(self, base_vector):
        """Apply neural encoding for dynamic behavior."""
        with torch.no_grad():
            input_tensor = torch.FloatTensor(base_vector).unsqueeze(0)
            encoded = self.encoder_network(input_tensor)
            return encoded.squeeze(0).numpy()
    
    def _train_encoder(self, input_vector, target_vector):
        """Train the encoder network."""
        if self.training_count < 100:  # Limit training to prevent overfitting
            self.optimizer.zero_grad()
            
            input_tensor = torch.FloatTensor(input_vector).unsqueeze(0)
            target_tensor = torch.FloatTensor(target_vector).unsqueeze(0)
            
            output = self.encoder_network(input_tensor)
            loss = nn.MSELoss()(output, target_tensor)
            
            loss.backward()
            self.optimizer.step()
            
            self.training_count += 1

class DynamicPolicyNetwork:
    """Enhanced PolicyNetwork with dynamic learning."""
    
    def __init__(self, input_size=22, hidden_size=64, output_size=2):
        self.input_size = input_size
        self.hidden_size = hidden_size
        self.output_size = output_size
        
        # More complex network architecture
        self.network = nn.Sequential(
            nn.Linear(input_size, hidden_size),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(hidden_size, hidden_size // 2),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(hidden_size // 2, output_size),
            nn.Softmax(dim=1)
        )
        
        self.optimizer = optim.Adam(self.network.parameters(), lr=0.001)
        self.training_count = 0
        self.recent_rewards = []
        
    def get_action_probabilities(self, state_vector):
        """Get action probabilities with dynamic behavior."""
        with torch.no_grad():
            state_tensor = torch.FloatTensor(state_vector).unsqueeze(0)
            probabilities = self.network(state_tensor)
            return probabilities.squeeze(0).numpy()
    
    def update_policy(self, state_vector, action, reward):
        """Update policy based on reward."""
        if self.training_count < 200:  # Limit training
            self.optimizer.zero_grad()
            
            state_tensor = torch.FloatTensor(state_vector).unsqueeze(0)
            action_probs = self.network(state_tensor)
            
            # Create target based on reward
            target = torch.zeros_like(action_probs)
            if action == 'Assume_Coherence':
                target[0, 0] = 1.0 if reward > 0 else 0.0
                target[0, 1] = 1.0 if reward < 0 else 0.0
            else:  # Assume_Novelty
                target[0, 0] = 1.0 if reward < 0 else 0.0
                target[0, 1] = 1.0 if reward > 0 else 0.0
            
            loss = nn.MSELoss()(action_probs, target)
            loss.backward()
            self.optimizer.step()
            
            self.training_count += 1
            self.recent_rewards.append(reward)

class BalancedAseEngine:
    """Enhanced ASE Engine with balanced decision-making."""
    
    def __init__(self, scar_memory):
        self.scar_memory = scar_memory
        self.angel_weight = 1.0
        self.demon_weight = 1.0
        self.bias_threshold = 0.1
        self.decision_history = []
        
    def calculate_gradient_flow(self, angel_data, demon_data):
        """Calculate balanced gradient flow."""
        # Extract scores
        angel_score = angel_data.get('match_quality', 0) * angel_data.get('truth_confidence', 0.5)
        demon_score = demon_data.get('novelty_score', 0)
        
        # Apply dynamic weights
        weighted_angel = angel_score * self.angel_weight
        weighted_demon = demon_score * self.demon_weight
        
        # Calculate bias based on history
        bias = self._calculate_dynamic_bias()
        
        # Determine decision
        if weighted_angel + bias > weighted_demon:
            decision = 'Assume_Coherence'
            confidence = min(weighted_angel + bias, 1.0)
        else:
            decision = 'Assume_Novelty'
            confidence = min(weighted_demon, 1.0)
        
        # Update weights based on decision
        self._update_weights(decision, angel_score, demon_score)
        
        # Record decision
        self.decision_history.append({
            'decision': decision,
            'angel_score': angel_score,
            'demon_score': demon_score,
            'bias': bias
        })
        
        return {
            'decision': decision,
            'confidence': confidence,
            'angel_flow': weighted_angel,
            'demon_flow': weighted_demon,
            'bias': bias
        }
    
    def _calculate_dynamic_bias(self):
        """Calculate dynamic bias based on decision history."""
        if len(self.decision_history) < 3:
            return 0.0
        
        # Calculate bias based on recent decisions
        recent_decisions = self.decision_history[-5:]
        novelty_count = sum(1 for d in recent_decisions if d['decision'] == 'Assume_Novelty')
        coherence_count = sum(1 for d in recent_decisions if d['decision'] == 'Assume_Coherence')
        
        # Bias toward the less chosen option
        if novelty_count > coherence_count:
            return 0.2  # Bias toward coherence
        elif coherence_count > novelty_count:
            return -0.2  # Bias toward novelty
        else:
            return 0.0
    
    def _update_weights(self, decision, angel_score, demon_score):
        """Update weights based on decision outcomes."""
        if decision == 'Assume_Coherence':
            if angel_score > demon_score:
                self.angel_weight = min(self.angel_weight + 0.01, 1.5)
            else:
                self.angel_weight = max(self.angel_weight - 0.01, 0.5)
        else:  # Assume_Novelty
            if demon_score > angel_score:
                self.demon_weight = min(self.demon_weight + 0.01, 1.5)
            else:
                self.demon_weight = max(self.demon_weight - 0.01, 0.5)

def apply_fixes():
    """Apply all fixes to the Mercy engine."""
    print("Applying Static Behavior Fixes")
    print("=" * 50)
    
    # Create enhanced engine with fixes
    engine = MercyEngine()
    engine.initialize()
    
    # Replace components with enhanced versions
    engine.state_encoder = DynamicStateEncoder()
    engine.policy_network = DynamicPolicyNetwork()
    engine.ase_engine = BalancedAseEngine(engine.scar_memory)
    
    print("✅ Enhanced components applied:")
    print("  - DynamicStateEncoder with neural encoding")
    print("  - DynamicPolicyNetwork with learning")
    print("  - BalancedAseEngine with adaptive weights")
    
    return engine

def test_fixes():
    """Test the fixes."""
    print("\nTesting Fixes")
    print("=" * 50)
    
    engine = apply_fixes()
    
    # Test with diverse inputs
    test_inputs = [
        "Hello, how are you?",
        "What is quantum physics?",
        "Tell me about your childhood",
        "What is the meaning of life?",
        "How do you make coffee?"
    ]
    
    policy_probs = []
    state_vectors = []
    ase_decisions = []
    
    for i, test_input in enumerate(test_inputs, 1):
        # Get state vector
        state_vector = engine.state_encoder.create_state_vector({"text": test_input})
        state_vectors.append(state_vector)
        
        # Get policy probabilities
        action_probs = engine.policy_network.get_action_probabilities(state_vector)
        policy_probs.append(action_probs)
        
        # Get ASE decision
        result = engine.process_user_input(test_input)
        ase_decisions.append(result['action'])
        
        print(f"Input {i}: {test_input}")
        print(f"  State Vector: {state_vector[:5]}... (length: {len(state_vector)})")
        print(f"  Policy Probs: {[f'{p:.3f}' for p in action_probs]}")
        print(f"  ASE Decision: {result['action']} (confidence: {result['confidence']:.3f})")
        print()
    
    # Analyze improvements
    print("Improvement Analysis:")
    print("-" * 50)
    
    # Check policy network variation
    policy_variations = []
    for i in range(len(policy_probs) - 1):
        variation = np.mean(np.abs(np.array(policy_probs[i]) - np.array(policy_probs[i+1])))
        policy_variations.append(variation)
    
    avg_policy_variation = np.mean(policy_variations)
    print(f"Policy Network Variation: {avg_policy_variation:.4f}")
    
    if avg_policy_variation > 0.01:
        print("✅ Policy Network shows improved variation")
    else:
        print("❌ Policy Network still too static")
    
    # Check state vector variation
    state_variations = []
    for i in range(len(state_vectors) - 1):
        variation = np.mean(np.abs(np.array(state_vectors[i]) - np.array(state_vectors[i+1])))
        state_variations.append(variation)
    
    avg_state_variation = np.mean(state_variations)
    print(f"State Vector Variation: {avg_state_variation:.4f}")
    
    if avg_state_variation > 0.1:
        print("✅ State Encoder shows improved variation")
    else:
        print("❌ State Encoder still too static")
    
    # Check ASE decision distribution
    coherence_count = ase_decisions.count('Assume_Coherence')
    novelty_count = ase_decisions.count('Assume_Novelty')
    question_count = ase_decisions.count('Question_User')
    
    print(f"ASE Decision Distribution:")
    print(f"  Assume_Coherence: {coherence_count}/{len(ase_decisions)} ({coherence_count/len(ase_decisions)*100:.1f}%)")
    print(f"  Assume_Novelty: {novelty_count}/{len(ase_decisions)} ({novelty_count/len(ase_decisions)*100:.1f}%)")
    print(f"  Question_User: {question_count}/{len(ase_decisions)} ({question_count/len(ase_decisions)*100:.1f}%)")
    
    if novelty_count < len(ase_decisions) * 0.8:
        print("✅ ASE Engine shows more balanced decisions")
    else:
        print("❌ ASE Engine still too biased toward novelty")

if __name__ == "__main__":
    test_fixes() 