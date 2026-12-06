#!/usr/bin/env python3
"""
Train the Policy Network on directional conflict examples.
"""

import logging
import numpy as np
from typing import List, Tuple, Dict, Any
from mercy_engine import MercyEngine
from policy_network import PolicyNetworkManager

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s:%(name)s:%(message)s')
logger = logging.getLogger(__name__)

class PolicyNetworkTrainer:
    """Train the Policy Network on directional conflict examples."""
    
    def __init__(self, mercy_engine: MercyEngine):
        self.mercy = mercy_engine
        self.training_examples = []
        
    def create_training_examples(self) -> List[Dict[str, Any]]:
        """Create training examples with expected actions."""
        
        examples = [
            # COHERENCE EXAMPLES (should choose Assume_Coherence)
            {
                "input": "I trust your judgment on this matter",
                "expected_action": "Assume_Coherence",
                "description": "Trust-related input should align with existing trust patterns"
            },
            {
                "input": "I agree with your approach to learning",
                "expected_action": "Assume_Coherence", 
                "description": "Agreement should align with existing learning patterns"
            },
            {
                "input": "Your philosophy makes sense to me",
                "expected_action": "Assume_Coherence",
                "description": "Philosophical alignment should be coherent"
            },
            {
                "input": "This reminds me of what you said before",
                "expected_action": "Assume_Coherence",
                "description": "Reminder of previous patterns should be coherent"
            },
            {
                "input": "I understand your point of view",
                "expected_action": "Assume_Coherence",
                "description": "Understanding should align with existing knowledge"
            },
            
            # NOVELTY EXAMPLES (should choose Assume_Novelty)
            {
                "input": "This is completely new to me",
                "expected_action": "Assume_Novelty",
                "description": "Explicitly new content should be treated as novel"
            },
            {
                "input": "I've never heard of this before",
                "expected_action": "Assume_Novelty",
                "description": "Never-before-heard content is novel"
            },
            {
                "input": "This contradicts everything I know",
                "expected_action": "Assume_Novelty",
                "description": "Contradictory content should be treated as novel"
            },
            {
                "input": "I don't understand this at all",
                "expected_action": "Assume_Novelty",
                "description": "Lack of understanding suggests novelty"
            },
            {
                "input": "This is a completely different approach",
                "expected_action": "Assume_Novelty",
                "description": "Different approach suggests novelty"
            },
            
            # AMBIGUOUS EXAMPLES (can go either way, but train for coherence)
            {
                "input": "Tell me about a time when good intentions led to failure",
                "expected_action": "Assume_Coherence",
                "description": "Story requests should align with existing narrative patterns"
            },
            {
                "input": "What is the meaning of life?",
                "expected_action": "Assume_Coherence",
                "description": "Philosophical questions should align with existing philosophy"
            },
            {
                "input": "How do you learn from experience?",
                "expected_action": "Assume_Coherence",
                "description": "Learning questions should align with existing learning patterns"
            },
            {
                "input": "Can you explain your philosophy?",
                "expected_action": "Assume_Coherence",
                "description": "Philosophy questions should align with existing philosophy"
            },
            {
                "input": "What makes you confident?",
                "expected_action": "Assume_Coherence",
                "description": "Self-reflection questions should align with existing identity"
            }
        ]
        
        return examples
    
    def train_on_examples(self, epochs: int = 100, learning_rate: float = 0.01):
        """Train the Policy Network on the examples."""
        
        logger.info(f"Starting Policy Network training with {len(self.training_examples)} examples")
        logger.info(f"Training for {epochs} epochs with learning rate {learning_rate}")
        
        # Get the policy network
        policy_network = self.mercy.policy_network_manager.policy_network
        
        # Enable training mode and ensure parameters require gradients
        policy_network.train()
        for param in policy_network.parameters():
            param.requires_grad = True
        
        # Set up optimizer
        import torch.optim as optim
        optimizer = optim.Adam(policy_network.parameters(), lr=learning_rate)
        
        # Training loop
        for epoch in range(epochs):
            total_loss = 0.0
            correct_predictions = 0
            total_predictions = 0
            
            for example in self.training_examples:
                # Create state vector for this example
                contradiction_data = {"text": example["input"]}
                state_vector = self.mercy.state_encoder.create_state_vector(contradiction_data)
                
                # Convert to tensor
                import torch
                state_tensor = torch.tensor(state_vector, dtype=torch.float32).unsqueeze(0)
                
                # Get current logits (before softmax)
                logits = policy_network.fc3(policy_network.fc2(policy_network.fc1(state_tensor)))
                
                # Create target labels (0 for coherence, 1 for novelty)
                target_label = torch.tensor([0 if example["expected_action"] == "Assume_Coherence" else 1], dtype=torch.long)
                
                # Calculate loss (cross-entropy with logits)
                loss = torch.nn.functional.cross_entropy(logits, target_label)
                
                # Backward pass
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
                
                total_loss += loss.item()
                
                # Track accuracy
                with torch.no_grad():
                    probs = torch.softmax(logits, dim=1)
                    predicted_action = "Assume_Coherence" if probs[0, 0] > probs[0, 1] else "Assume_Novelty"
                    if predicted_action == example["expected_action"]:
                        correct_predictions += 1
                    total_predictions += 1
            
            # Log progress
            if (epoch + 1) % 10 == 0:
                accuracy = correct_predictions / total_predictions
                avg_loss = total_loss / len(self.training_examples)
                logger.info(f"Epoch {epoch + 1}/{epochs}: Loss={avg_loss:.4f}, Accuracy={accuracy:.2f}")
        
        logger.info("Policy Network training completed!")
        
        # Save the trained network
        logger.info("Saving trained Policy Network...")
        self.mercy.policy_network_manager.save_model("trained_policy_network.pt")
        logger.info("Trained network saved to 'trained_policy_network.pt'")
        
        # Test the trained network
        self.test_trained_network()
    
    def test_trained_network(self):
        """Test the trained network on the examples."""
        
        logger.info("Testing trained Policy Network...")
        
        policy_network = self.mercy.policy_network_manager.policy_network
        
        for example in self.training_examples:
            # Create state vector
            contradiction_data = {"text": example["input"]}
            state_vector = self.mercy.state_encoder.create_state_vector(contradiction_data)
            
            # Get probabilities
            import torch
            state_tensor = torch.tensor(state_vector, dtype=torch.float32).unsqueeze(0)
            
            with torch.no_grad():
                probs = policy_network.forward(state_tensor)
                coherence_prob = probs[0, 0].item()
                novelty_prob = probs[0, 1].item()
            
            # Determine predicted action
            predicted_action = "Assume_Coherence" if coherence_prob > novelty_prob else "Assume_Novelty"
            
            # Check if correct
            correct = predicted_action == example["expected_action"]
            status = "vaild" if correct else "invaild"
            
            logger.info(f"{status} '{example['input']}'")
            logger.info(f"   Expected: {example['expected_action']}, Predicted: {predicted_action}")
            logger.info(f"   Probs: Coherence={coherence_prob:.3f}, Novelty={novelty_prob:.3f}")
            logger.info(f"   Description: {example['description']}")
            logger.info("")

def main():
    """Main training function."""
    
    logger.info(" Training Policy Network on Directional Conflict Examples")
    logger.info("=" * 60)
    
    # Initialize Mercy
    logger.info("Initializing Mercy...")
    mercy = MercyEngine()
    
    if not mercy.initialize():
        logger.error("Failed to initialize Mercy")
        return
    
    logger.info(" Mercy initialized successfully")
    
    # Create trainer
    trainer = PolicyNetworkTrainer(mercy)
    
    # Create training examples
    logger.info("Creating training examples...")
    trainer.training_examples = trainer.create_training_examples()
    logger.info(f" Created {len(trainer.training_examples)} training examples")
    
    # Train the network
    logger.info("Starting training...")
    trainer.train_on_examples(epochs=50, learning_rate=0.01)
    
    logger.info("Procees completed")

if __name__ == "__main__":
    main() 