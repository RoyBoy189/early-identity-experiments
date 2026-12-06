#!/usr/bin/env python3
"""
Simple Chat Test
===============
Very simple test to chat with Mercy.
"""

import sys
import logging

# Disable all logging
logging.disable(logging.CRITICAL)

def simple_chat():
    """Simple chat with Mercy."""
    print("Simple Mercy Chat")
    print("=" * 25)
    print("Type 'quit' to exit")
    print()
    
    try:
        print("Loading Mercy...")
        
        # Import and initialize
        from mercy_engine import MercyEngine
        mercy = MercyEngine()
        
        if not mercy.initialize():
            print("❌ Failed to initialize")
            return
        
        if not mercy.load_initial_persona():
            print("❌ Failed to load persona")
            return
        
        print("✅ Ready! Ask me anything!")
        print()
        
        # Chat loop
        while True:
            try:
                user_input = input("You: ").strip()
                
                if user_input.lower() in ['quit', 'exit', 'q']:
                    print("Goodbye!")
                    break
                
                if not user_input:
                    continue
                
                # Get response
                result = mercy.process_user_input(user_input)
                
                if result.get("success"):
                    print(f"Mercy: {result['response']}")
                    print(f"[{result['action']}, {result.get('confidence', 0):.2f}]")
                else:
                    print(f"Error: {result.get('error', 'Unknown')}")
                
                print()
                
            except KeyboardInterrupt:
                print("\nGoodbye!")
                break
            except Exception as e:
                print(f"Error: {e}")
                print()
        
    except Exception as e:
        print(f"❌ Failed: {e}")

if __name__ == "__main__":
    simple_chat() 