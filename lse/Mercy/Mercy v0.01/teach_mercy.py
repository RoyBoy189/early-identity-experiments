#!/usr/bin/env python3
"""
Teach Mercy through interactive feedback to improve decision-making.
"""

import logging
from mercy_engine import MercyEngine

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s:%(name)s:%(message)s')
logger = logging.getLogger(__name__)

class MercyTeacher:
    """Interactive teacher for Mercy AI."""
    
    def __init__(self):
        self.mercy = None
        self.teaching_session = 0
        self.correct_decisions = 0
        self.total_decisions = 0
        
    def initialize_mercy(self):
        """Initialize Mercy with the trained network."""
        logger.info("🏫 Initializing Mercy for Teaching Session")
        logger.info("=" * 50)
        
        self.mercy = MercyEngine()
        
        if not self.mercy.initialize():
            logger.error("Failed to initialize Mercy")
            return False
        
        # Load the trained network if available
        try:
            self.mercy.policy_network_manager.load_model("trained_policy_network.pt")
            logger.info("✅ Loaded trained network")
        except:
            logger.info("⚠️  No trained network found, starting fresh")
        
        logger.info("✅ Mercy ready for teaching!")
        return True
    
    def teach_session(self):
        """Run an interactive teaching session."""
        
        if not self.initialize_mercy():
            return
        
        self.teaching_session += 1
        logger.info(f"📚 Teaching Session #{self.teaching_session}")
        logger.info("Type 'quit' to end session, 'stats' to see progress")
        logger.info("")
        
        while True:
            try:
                # Get user input
                user_input = input("You: ").strip()
                
                if user_input.lower() == 'quit':
                    break
                elif user_input.lower() == 'stats':
                    self.show_stats()
                    continue
                elif not user_input:
                    continue
                
                # Process with Mercy
                logger.info("Processing...")
                result = self.mercy.process_user_input(user_input)
                
                if result.get("success"):
                    action = result["action"]
                    confidence = result["confidence"]
                    response = result["response"]
                    
                    # Show Mercy's decision
                    print(f"\n🤖 Mercy: {response}")
                    print(f"   Decision: {action} (confidence: {confidence:.3f})")
                    
                    # Get feedback
                    feedback = input("\nWas this a good decision? (y/n/skip): ").strip().lower()
                    
                    if feedback == 'y':
                        self.correct_decisions += 1
                        self.total_decisions += 1
                        print("✅ Good! Mercy made a smart choice.")
                        
                        # Provide positive feedback to the network
                        self.mercy.handle_user_feedback("That was a good decision!")
                        
                    elif feedback == 'n':
                        self.total_decisions += 1
                        print("❌ Not quite right. Let me teach Mercy...")
                        
                        # Provide negative feedback to the network
                        self.mercy.handle_user_feedback("That was the wrong decision.")
                        
                    elif feedback == 'skip':
                        print("⏭️  Skipped feedback.")
                    else:
                        print("⏭️  Invalid feedback, skipping.")
                    
                    print()
                    
                else:
                    print(f"❌ Error: {result.get('error', 'Unknown error')}")
                    
            except KeyboardInterrupt:
                print("\n👋 Teaching session interrupted.")
                break
            except Exception as e:
                print(f"❌ Error: {e}")
        
        self.show_stats()
    
    def show_stats(self):
        """Show teaching session statistics."""
        if self.total_decisions > 0:
            accuracy = self.correct_decisions / self.total_decisions
            logger.info(f"📊 Session Stats:")
            logger.info(f"   Correct decisions: {self.correct_decisions}/{self.total_decisions}")
            logger.info(f"   Accuracy: {accuracy:.1%}")
            
            if accuracy >= 0.8:
                logger.info("🎉 Excellent! Mercy is learning well!")
            elif accuracy >= 0.6:
                logger.info("👍 Good progress! Keep teaching!")
            else:
                logger.info("📚 More teaching needed. Don't give up!")
        else:
            logger.info("📊 No decisions made yet.")
    
    def run_guided_teaching(self):
        """Run a guided teaching session with specific examples."""
        
        if not self.initialize_mercy():
            return
        
        logger.info("🎯 Guided Teaching Session")
        logger.info("=" * 40)
        
        # Pre-defined teaching examples
        teaching_examples = [
            ("I trust your judgment on this matter", "Assume_Coherence", "Trust should align with existing patterns"),
            ("This is completely new to me", "Assume_Novelty", "Explicitly new content should be treated as novel"),
            ("I agree with your approach", "Assume_Coherence", "Agreement should align with existing patterns"),
            ("This contradicts everything I know", "Assume_Novelty", "Contradictory content should be treated as novel"),
            ("Tell me about a time when good intentions led to failure", "Assume_Coherence", "Story requests should align with narrative patterns"),
            ("What is the meaning of life?", "Assume_Coherence", "Philosophical questions should align with existing philosophy"),
            ("I've never heard of this before", "Assume_Novelty", "Never-before-heard content is novel"),
            ("Can you explain your philosophy?", "Assume_Coherence", "Philosophy questions should align with existing philosophy")
        ]
        
        logger.info(f"Teaching {len(teaching_examples)} examples...")
        logger.info("")
        
        for i, (input_text, expected_action, explanation) in enumerate(teaching_examples, 1):
            logger.info(f"Example {i}/{len(teaching_examples)}: '{input_text}'")
            logger.info(f"Expected: {expected_action}")
            logger.info(f"Reason: {explanation}")
            
            # Process with Mercy
            result = self.mercy.process_user_input(input_text)
            
            if result.get("success"):
                actual_action = result["action"]
                confidence = result["confidence"]
                
                # Check if correct
                if actual_action == expected_action:
                    self.correct_decisions += 1
                    status = "✅"
                    feedback = "That was a good decision!"
                else:
                    status = "❌"
                    feedback = "That was the wrong decision."
                
                self.total_decisions += 1
                
                logger.info(f"{status} Mercy chose: {actual_action} (confidence: {confidence:.3f})")
                logger.info(f"Response: {result['response']}")
                
                # Provide feedback
                self.mercy.handle_user_feedback(feedback)
                
            else:
                logger.info(f"❌ Error processing input")
            
            logger.info("")
        
        self.show_stats()

def main():
    """Main teaching interface."""
    
    teacher = MercyTeacher()
    
    print("🏫 Welcome to Mercy's Teaching Interface!")
    print("=" * 50)
    print("1. Interactive teaching session")
    print("2. Guided teaching session")
    print("3. Quit")
    
    while True:
        choice = input("\nChoose an option (1-3): ").strip()
        
        if choice == '1':
            teacher.teach_session()
        elif choice == '2':
            teacher.run_guided_teaching()
        elif choice == '3':
            print("👋 Goodbye!")
            break
        else:
            print("❌ Invalid choice. Please enter 1, 2, or 3.")

if __name__ == "__main__":
    main() 