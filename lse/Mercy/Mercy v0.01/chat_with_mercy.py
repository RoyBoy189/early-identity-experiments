#!/usr/bin/env python3
"""
Chat with Mercy
==============
Robust chat interface with better error handling.
"""

import logging
import sys
from mercy_engine import MercyEngine

# Reduce logging noise
logging.basicConfig(level=logging.ERROR)

def chat_with_mercy():
    """Chat with Mercy with robust error handling."""
    print("Chat with Mercy")
    print("=" * 25)
    print("Tips for better interaction:")
    print("  • Be direct and clear in your answers")
    print("  • Provide context when possible")
    print("  • Try 'Yes, I understand' or 'No, that's not right'")
    print("  • Type 'quit' to exit")
    print()
    
    try:
        print("Loading Mercy...")
        mercy = MercyEngine()
        
        if not mercy.initialize():
            print("❌ Failed to initialize")
            return
        
        if not mercy.load_initial_persona():
            print("❌ Failed to load persona")
            return
        
        print("✅ Mercy is ready!")
        print("💬 Start chatting...")
        print()
        
        # Chat loop with robust error handling
        interaction_count = 0
        while True:
            try:
                interaction_count += 1
                print(f"[Interaction {interaction_count}] You: ", end="", flush=True)
                
                # Get user input with timeout protection
                try:
                    user_input = input().strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nGoodbye!")
                    break
                
                if user_input.lower() in ['quit', 'exit', 'q']:
                    print("Goodbye!")
                    break
                
                if not user_input:
                    print("Please type something or 'quit' to exit.")
                    continue
                
                # Process with Mercy
                print("Processing...", end="", flush=True)
                result = mercy.process_user_input(user_input)
                print("\r", end="", flush=True)  # Clear "Processing..."
                
                if result.get("success"):
                    print(f"Mercy: {result['response']}")
                    action = result['action']
                    confidence = result.get('confidence', 0)
                    
                    # Show action type with explanation
                    if action == "Question_User":
                        print(f"[🤔 Questioning - Confidence: {confidence:.2f}]")
                        print("   → Mercy is uncertain and wants to understand better")
                    elif action == "Assume_Coherence":
                        print(f"[✅ Assuming coherence - Confidence: {confidence:.2f}]")
                        print("   → Mercy sees familiar patterns and embraces them")
                    elif action == "Assume_Novelty":
                        print(f"[🆕 Assuming novelty - Confidence: {confidence:.2f}]")
                        print("   → Mercy welcomes new ideas and change")
                    else:
                        print(f"[{action} - Confidence: {confidence:.2f}]")
                else:
                    print(f"Error: {result.get('error', 'Unknown error occurred')}")
                
                print()
                
            except KeyboardInterrupt:
                print("\nGoodbye!")
                break
            except EOFError:
                print("\nGoodbye!")
                break
            except Exception as e:
                print(f"\nError in interaction {interaction_count}: {e}")
                print("Continuing... (type 'quit' to exit)")
                print()
        
    except Exception as e:
        print(f"❌ Fatal error: {e}")
        print("Please restart the chat.")
        return

if __name__ == "__main__":
    try:
        chat_with_mercy()
    except KeyboardInterrupt:
        print("\nGoodbye!")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        sys.exit(1) 