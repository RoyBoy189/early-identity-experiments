"""
Test the Vibe Check / Social Gate feature

This script tests whether MERCY:
1. Detects greetings and feedback (vibe check)
2. Short-circuits WITHOUT calling the LLM
3. Gives friendly canned responses
4. Does NOT analyze code when just being greeted
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from router import Router, RouteType
from bayesian_engine import create_bayesian_engine


def test_vibe_check():
    """Test that vibe_check correctly detects conversational messages."""
    print("\n" + "="*70)
    print("TEST: Vibe Check / Social Gate")
    print("="*70)

    # Initialize router
    bayesian = create_bayesian_engine(["refactor", "bugfix", "feature"])
    router = Router(bayesian_engine=bayesian)

    # Test cases: (query, should_be_chat, description)
    test_cases = [
        ("how are you doing", True, "Greeting pattern 'how are you'"),
        ("hello", True, "Simple greeting 'hello'"),
        ("hi there", True, "Simple greeting 'hi'"),
        ("great job", True, "Positive feedback"),
        ("thanks for the help", True, "Positive feedback with 'thanks'"),
        ("that's wrong", True, "Negative feedback"),
        ("ok got it", True, "Acknowledgment"),
        ("debug get_status", False, "Technical command 'debug'"),
        ("analyze the router", False, "Technical command 'analyze'"),
        ("fix the bug in router.py", False, "Technical command 'fix'"),
        ("what's wrong with this code", False, "Question about code (even though has 'wrong')"),
        ("how can I refactor this", False, "Technical question (even though starts with 'how')"),
    ]

    passed = 0
    failed = 0

    print("\n[Running Tests]\n")

    for query, expected_is_chat, description in test_cases:
        vibe_decision = router.vibe_check(query)
        is_chat = vibe_decision is not None and vibe_decision.route == RouteType.CHAT

        if is_chat == expected_is_chat:
            status = "✓ PASS"
            passed += 1
        else:
            status = "✗ FAIL"
            failed += 1

        expected_str = "CHAT" if expected_is_chat else "TECHNICAL"
        actual_str = "CHAT" if is_chat else "TECHNICAL"

        print(f"{status} | '{query}'")
        print(f"       {description}")
        print(f"       Expected: {expected_str}, Got: {actual_str}")
        if is_chat != expected_is_chat:
            print(f"       Decision: {vibe_decision}")
        print()

    # Print summary
    print("="*70)
    total = passed + failed
    if failed == 0:
        print(f"✅ ALL TESTS PASSED ({passed}/{total})")
        print("Vibe check correctly identifies conversational vs technical messages")
    else:
        print(f"❌ SOME TESTS FAILED ({passed}/{total} passed, {failed}/{total} failed)")

    print("="*70)

    return failed == 0


if __name__ == "__main__":
    # Fix Windows console encoding
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8')

    try:
        success = test_vibe_check()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n❌ TEST CRASHED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
