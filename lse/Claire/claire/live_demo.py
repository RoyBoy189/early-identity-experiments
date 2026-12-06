"""
Claire v4.1 Live Demo - Real-time chat with Ollama + Claire signals.

Run with: python -m claire.live_demo

Requirements:
    - Ollama running locally (http://localhost:11434)
    - A model pulled (e.g., ollama pull llama3.2:1b)
    - pip install requests
"""

import sys
from typing import Optional

from claire.llm_bridge import create_claire_with_bridge, test_logprobs_extraction


def print_signals(result, response) -> None:
    """Print Claire signals in a nice format."""
    s = result.signals
    
    print("\n" + "─" * 50)
    print("📊 Claire Signals:")
    print(f"   CR_logprob:  {s.cr_logprob:.3f}  (model confidence)")
    print(f"   NOV:         {s.nov:.3f}  (response novelty)")
    print(f"   CP_user:     {s.cp_user:.3f}  (user pushback)")
    print(f"   CP_self:     {s.cp_self:.3f}  (self-contradiction)")
    
    if s.cs is not None:
        print(f"   CS:          {s.cs:.3f}  (consistency)")
        print(f"   gap_log:     {s.gap_log:+.3f}  (CR - CS)")
        if s.gap_log > 0.30:
            print("   ⚠️  OVERCONFIDENCE DETECTED")
    else:
        print("   CS:          not computed")
    
    if s.sds:
        print(f"   SDS regime:  {s.sds.regime.value}")
        print(f"   entropy:     μ={s.sds.mean_entropy:.2f} σ={s.sds.std_entropy:.2f}")
    
    # Modifiers
    state = result.next_modifier_state
    if state.modifiers:
        print(f"   Modifiers:   {', '.join(state.modifiers)}")
    print(f"   Next temp:   {state.temperature:.2f}")
    print(f"   Health:      {state.health:.2f}")
    print("─" * 50)


def run_live_demo(
    model: str = "llama3.2:1b",
    base_url: str = "http://localhost:11434",
    system_prompt: Optional[str] = None,
) -> None:
    """
    Run interactive demo with Claire monitoring.
    
    Args:
        model: Ollama model name
        base_url: Ollama server URL
        system_prompt: Optional system prompt
    """
    print("=" * 60)
    print("🔮 Claire v4.1 Live Demo")
    print("=" * 60)
    print(f"Model: {model}")
    print(f"Server: {base_url}")
    print()
    
    # Test connection
    print("Testing Ollama connection...")
    try:
        from claire.llm_bridge import create_bridge
        test_bridge = create_bridge(model, base_url)
        if not test_bridge.health_check():
            print("❌ Cannot connect to Ollama server.")
            print(f"   Make sure Ollama is running: ollama serve")
            return
        
        models = test_bridge.list_models()
        if model not in models and f"{model}:latest" not in models:
            print(f"⚠️  Model '{model}' not found. Available models:")
            for m in models[:5]:
                print(f"   - {m}")
            print(f"\n   Pull it with: ollama pull {model}")
            return
        
        print(f"✅ Connected! Testing logprobs extraction...")
        test_result = test_logprobs_extraction(model, base_url)
        
        if test_result["logprobs_extracted"]:
            print(f"✅ Logprobs working! ({test_result['logprobs_count']} tokens)")
        else:
            print("⚠️  Logprobs not available - Claire will use defaults")
            print("   This may be an Ollama version issue")
        
        if test_result["top_logprobs_extracted"]:
            print(f"✅ Top-logprobs working! ({test_result['top_logprobs_count']} positions)")
        else:
            print("⚠️  Top-logprobs not available - SDS won't be computed")
        
    except ImportError:
        print("❌ requests library required: pip install requests")
        return
    except Exception as e:
        print(f"❌ Connection error: {e}")
        return
    
    print()
    print("Creating Claire + Bridge...")
    claire, bridge = create_claire_with_bridge(model, base_url)
    
    print()
    print("─" * 60)
    print("Commands:")
    print("  /quit     - Exit")
    print("  /clear    - Clear conversation history")
    print("  /signals  - Toggle signal display (default: on)")
    print("  /debug    - Show raw logprobs data")
    print("─" * 60)
    print()
    
    show_signals = True
    last_response = None
    
    while True:
        try:
            user_input = input("\n👤 You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n\nGoodbye! 👋")
            break
        
        if not user_input:
            continue
        
        # Handle commands
        if user_input.startswith("/"):
            cmd = user_input.lower()
            
            if cmd == "/quit":
                print("Goodbye! 👋")
                break
            
            elif cmd == "/clear":
                bridge.clear_history()
                claire.reset()
                print("🗑️  History cleared.")
                continue
            
            elif cmd == "/signals":
                show_signals = not show_signals
                print(f"📊 Signal display: {'ON' if show_signals else 'OFF'}")
                continue
            
            elif cmd == "/debug":
                if last_response and last_response.raw_response:
                    import json
                    print("\n📋 Raw response keys:", list(last_response.raw_response.keys()))
                    if "logprobs" in str(last_response.raw_response):
                        print("Logprobs data found in response")
                    print(f"Extracted logprobs: {last_response.logprobs is not None}")
                    print(f"Extracted top_logprobs: {last_response.top_logprobs_seq is not None}")
                    if last_response.logprobs:
                        print(f"First 5 logprobs: {last_response.logprobs[:5]}")
                else:
                    print("No response data yet.")
                continue
            
            else:
                print(f"Unknown command: {cmd}")
                continue
        
        # Generate response
        print("\n🤖 Assistant: ", end="", flush=True)
        
        try:
            response = bridge.chat(
                user_input,
                system_prompt=system_prompt,
                include_history=True,
            )
            last_response = response
            print(response.text)
            
            # Process with Claire
            result = claire.process_turn(user_input, response.to_model_output())
            
            # Show signals
            if show_signals:
                print_signals(result, response)
            
            # Show speed
            if response.tokens_per_second:
                print(f"   ⚡ {response.tokens_per_second:.1f} tok/s")
        
        except Exception as e:
            print(f"\n❌ Error: {e}")
            continue


def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Claire v4.1 Live Demo")
    parser.add_argument(
        "--model", "-m",
        default="llama3.2:1b",
        help="Ollama model name (default: llama3.2:1b)"
    )
    parser.add_argument(
        "--url", "-u",
        default="http://localhost:11434",
        help="Ollama server URL (default: http://localhost:11434)"
    )
    parser.add_argument(
        "--system", "-s",
        default=None,
        help="System prompt"
    )
    
    args = parser.parse_args()
    
    run_live_demo(
        model=args.model,
        base_url=args.url,
        system_prompt=args.system,
    )


if __name__ == "__main__":
    main()
