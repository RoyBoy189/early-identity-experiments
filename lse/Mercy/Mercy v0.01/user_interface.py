#!/usr/bin/env python3
"""
Mercy AI System - User Interface
================================
Simple command-line interface for interacting with Mercy.
"""

import sys
import logging
from typing import Dict, Any
from mercy_engine import MercyEngine

logger = logging.getLogger(__name__)

class UserInterface:
    """Simple command-line user interface for Mercy."""
    
    def __init__(self):
        self.mercy_engine = MercyEngine()
        self.running = False
        
        logger.info("UserInterface: Initialized")
    
    def run(self):
        """Run the user interface."""
        try:
            print("Mercy AI System")
            print("==================")
            print("Type 'help' for commands, 'quit' to exit")
            print()
            
            # Initialize Mercy
            print("Initializing Mercy...")
            if not self.mercy_engine.initialize():
                print("❌ Failed to initialize Mercy")
                return
            
            # Load initial persona
            print("Loading initial persona...")
            if not self.mercy_engine.load_initial_persona():
                print("❌ Failed to load initial persona")
                return
            
            print("✅ Mercy is ready!")
            print()
            
            self.running = True
            
            # Main interaction loop
            while self.running:
                try:
                    # Get user input
                    user_input = input("You: ").strip()
                    
                    if not user_input:
                        continue
                    
                    # Process commands
                    if user_input.startswith('/'):
                        self._process_command(user_input[1:])
                        continue
                    
                    # Process regular input
                    result = self.mercy_engine.process_user_input(user_input)
                    
                    if result.get("success"):
                        print(f"Mercy: {result['response']}")
                        
                        # Show action info in debug mode
                        if result.get("action"):
                            print(f"[Action: {result['action']}, Confidence: {result.get('confidence', 0):.3f}]")
                    else:
                        print(f"Mercy: {result.get('response', 'I encountered an error.')}")
                    
                    print()
                    
                except KeyboardInterrupt:
                    print("\nShutting down...")
                    break
                except EOFError:
                    print("\nShutting down...")
                    break
                except Exception as e:
                    print(f"Error: {e}")
                    logger.error(f"UserInterface Error in main loop: {e}")
            
            # Shutdown
            self.mercy_engine.shutdown()
            print("Goodbye!")
            
        except Exception as e:
            logger.error(f"UserInterface Error in run: {e}")
            print(f"Fatal error: {e}")
    
    def _process_command(self, command: str):
        """Process user commands."""
        try:
            parts = command.split()
            cmd = parts[0].lower()
            args = parts[1:] if len(parts) > 1 else []
            
            if cmd == "help":
                self._show_help()
            elif cmd == "status":
                self._show_status()
            elif cmd == "feedback":
                self._handle_feedback(args)
            elif cmd == "save":
                self._save_state(args)
            elif cmd == "load":
                self._load_state(args)
            elif cmd == "quit":
                self.running = False
            elif cmd == "debug":
                self._toggle_debug()
            else:
                print(f"Unknown command: {cmd}")
                print("Type 'help' for available commands")
                
        except Exception as e:
            logger.error(f"UserInterface Error in _process_command: {e}")
            print(f"Command error: {e}")
    
    def _show_help(self):
        """Show help information."""
        print("\nAvailable Commands:")
        print("  /help                    - Show this help")
        print("  /status                  - Show system status")
        print("  /feedback <message>      - Provide feedback to Mercy")
        print("  /save [filename]         - Save system state")
        print("  /load [filename]         - Load system state")
        print("  /debug                   - Toggle debug mode")
        print("  /quit                    - Exit the program")
        print("\nTips:")
        print("  - Just type normally to chat with Mercy")
        print("  - Provide feedback after interactions to help Mercy learn")
        print("  - Use /status to see how Mercy is doing")
        print()
    
    def _show_status(self):
        """Show system status."""
        try:
            status = self.mercy_engine.get_status()
            
            print("\nMercy Status:")
            print(f"  Interactions: {status.get('interaction_count', 0)}")
            print(f"  Current Phase: {status.get('current_phase', 1)}")
            print(f"  Action History: {status.get('action_history_size', 0)} actions")
            
            # Memory status
            memory_status = status.get('scar_memory_status', {})
            print(f"  Memory: {memory_status.get('scar_count', 0)} scars")
            print(f"  Memory Usage: {memory_status.get('memory_usage_percent', 0):.1f}%")
            
            # Policy network status
            policy_status = status.get('policy_network_status', {})
            if policy_status.get('status') == 'initialized':
                network_status = policy_status.get('network_status', {})
                print(f"  Policy Network: {network_status.get('architecture', 'Unknown')}")
                print(f"  Parameters: {network_status.get('total_parameters', 0)}")
            
            # Training status
            trainer_status = status.get('reinforce_trainer_status', {})
            if trainer_status.get('status') == 'initialized':
                training_stats = trainer_status.get('training_stats', {})
                print(f"  Training Sessions: {training_stats.get('training_count', 0)}")
                if training_stats.get('average_reward') is not None:
                    print(f"  Avg Reward: {training_stats.get('average_reward', 0):.3f}")
            
            print()
            
        except Exception as e:
            logger.error(f"UserInterface Error in _show_status: {e}")
            print(f"Error getting status: {e}")
    
    def _handle_feedback(self, args):
        """Handle user feedback."""
        try:
            if not args:
                print("Usage: /feedback <your feedback message>")
                return
            
            feedback = " ".join(args)
            result = self.mercy_engine.handle_user_feedback(feedback)
            
            if result.get("success"):
                print("✅ Feedback processed successfully")
                
                # Show training info
                training_result = result.get("training_result", {})
                if training_result.get("success"):
                    training_info = training_result.get("training_info", {})
                    reward = training_info.get("reward", 0)
                    advantage = training_info.get("advantage", 0)
                    print(f"  Reward: {reward:.3f}")
                    print(f"  Advantage: {advantage:.3f}")
            else:
                print(f"❌ Failed to process feedback: {result.get('error', 'Unknown error')}")
            
            print()
            
        except Exception as e:
            logger.error(f"UserInterface Error in _handle_feedback: {e}")
            print(f"Feedback error: {e}")
    
    def _save_state(self, args):
        """Save system state."""
        try:
            filename = args[0] if args else "mercy_state.json"
            
            if self.mercy_engine.save_state(filename):
                print(f"✅ State saved to {filename}")
            else:
                print(f"❌ Failed to save state to {filename}")
            
            print()
            
        except Exception as e:
            logger.error(f"UserInterface Error in _save_state: {e}")
            print(f"Save error: {e}")
    
    def _load_state(self, args):
        """Load system state."""
        try:
            filename = args[0] if args else "mercy_state.json"
            
            if self.mercy_engine.load_state(filename):
                print(f"✅ State loaded from {filename}")
            else:
                print(f"❌ Failed to load state from {filename}")
            
            print()
            
        except Exception as e:
            logger.error(f"UserInterface Error in _load_state: {e}")
            print(f"Load error: {e}")
    
    def _toggle_debug(self):
        """Toggle debug logging."""
        try:
            current_level = logging.getLogger().level
            if current_level == logging.DEBUG:
                logging.getLogger().setLevel(logging.INFO)
                print("🔇 Debug mode disabled")
            else:
                logging.getLogger().setLevel(logging.DEBUG)
                print("🔊 Debug mode enabled")
            
            print()
            
        except Exception as e:
            logger.error(f"UserInterface Error in _toggle_debug: {e}")
            print(f"Debug toggle error: {e}")

def main():
    """Main entry point."""
    try:
        # Configure logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        
        # Create and run interface
        ui = UserInterface()
        ui.run()
        
    except Exception as e:
        logger.error(f"Main Error: {e}")
        print(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main() 