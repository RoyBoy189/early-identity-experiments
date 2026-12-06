#!/usr/bin/env python3
"""
Robust Chat with Mercy
=====================
More robust chat interface that handles interruptions.
"""

import sys
import logging
import signal
import time

# Disable all logging to reduce noise
logging.disable(logging.CRITICAL)

def signal_handler(sig, frame):
    """Handle interruption gracefully."""
    print("\n\nGoodbye! Thanks for chatting with Mercy!")
    sys.exit(0)

def robust_chat():
    """Robust chat with Mercy."""
    # Set up signal handler
    signal.signal(signal.SIGINT, signal_handler)
    
    print("🤖 Robust Chat with Mercy")
    print("=" * 30)
    print("💡 Tips:")
    print("  • Be direct and clear")
    print("  • Type 'quit' to exit")
    print("  • Press Ctrl+C to exit")
    print()
    
    try:
        print("Loading Mercy (this may take a moment)...")
        
        # Import with error handling
        try:
            from mercy_engine import MercyEngine
        except Exception as e:
            print(f"❌ Import error: {e}")
            print("Try restarting the Python environment.")
            return
        
        # Initialize Mercy
        mercy = MercyEngine()
        
        if not mercy.initialize():
            print("❌ Failed to initialize Mercy")
            return
        
        if not mercy.load_initial_persona():
            print("❌ Failed to load persona")
            return
        
        print("✅ Mercy is ready!")
        print("💬 Start chatting...")
        print()
        
        # Chat loop with error handling
        while True:
            try:
                # Get user input
                user_input = input("You: ").strip()
                
                if user_input.lower() in ['quit', 'exit', 'q']:
                    print("Goodbye!")
                    break
                
                if not user_input:
                    continue
                
                # Process with Mercy
                result = mercy.process_user_input(user_input)
                
                if result.get("success"):
                    print(f"Mercy: {result['response']}")
                    action = result['action']
                    confidence = result.get('confidence', 0)
                    
                    # Show action type
                    if action == "Question_User":
                        print(f"[🤔 Questioning - Confidence: {confidence:.2f}]")
                    elif action == "Assume_Coherence":
                        print(f"[✅ Assuming coherence - Confidence: {confidence:.2f}]")
                    elif action == "Assume_Novelty":
                        print(f"[🆕 Assuming novelty - Confidence: {confidence:.2f}]")
                    else:
                        print(f"[{action} - Confidence: {confidence:.2f}]")
                else:
                    print(f"Error: {result.get('error', 'Unknown')}")
                
                print()
                
            except KeyboardInterrupt:
                print("\nGoodbye!")
                break
            except Exception as e:
                print(f"Error processing input: {e}")
                print("Try again with a different input.")
                print()
        
    except Exception as e:
        print(f"❌ Chat failed: {e}")
        print("Try running the script again.")

if __name__ == "__main__":
    robust_chat() 