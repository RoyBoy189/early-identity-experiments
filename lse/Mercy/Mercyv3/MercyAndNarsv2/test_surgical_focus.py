"""
Test the Surgical Focus feature - The Surgeon vs The Lecturer

This script tests whether MERCY:
1. Loads test_physicsengine.py correctly
2. Focuses ONLY on get_status() function when asked
3. Catches the "MAYBE_OK" bug (returns string instead of DriftStatus enum)
4. Does NOT lecture about the entire file structure
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from belief_store import BeliefStore
from llm_bridge import LLMBridge
from coding_context import CodingContext

def test_surgical_focus():
    """Test that MERCY focuses on specific function instead of lecturing."""
    print("\n" + "="*70)
    print("TEST: Surgical Focus - The Surgeon vs The Lecturer")
    print("="*70)

    # Initialize
    belief_store = BeliefStore()
    llm_bridge = LLMBridge(belief_store)

    # Step 1: Load the test file
    print("\n[Step 1] Loading test_physicsengine.py...")
    test_file = Path(__file__).parent / "test_physicsengine.py"
    if not test_file.exists():
        print(f"❌ FAIL: test_physicsengine.py not found at {test_file}")
        return False

    file_content = test_file.read_text(encoding='utf-8')
    print(f"✓ Loaded {len(file_content)} characters")

    # Step 2: Query with surgical intent
    print("\n[Step 2] Sending query: 'debug get_status'")
    print("Expected: MERCY should focus ONLY on get_status() function")
    print("Expected: MERCY should catch the 'MAYBE_OK' string bug")
    print("\nQuerying LLM Bridge...\n")

    context = CodingContext()
    response_text, extractions, meta = llm_bridge.query(
        user_query="debug get_status",
        context=context,
        current_file=str(test_file),
        code_snippet=file_content,
        mercy_confidence=0.7
    )

    response = response_text

    # Step 3: Analyze the response
    print("\n" + "="*70)
    print("RESPONSE FROM MERCY:")
    print("="*70)
    print(response)
    print("="*70)

    # Check for success indicators
    print("\n[Step 3] Analyzing response quality...")

    success_indicators = []
    failure_indicators = []

    # SUCCESS: Should mention the specific function
    if "get_status" in response.lower():
        success_indicators.append("✓ Mentions target function 'get_status'")
    else:
        failure_indicators.append("✗ Does NOT mention 'get_status'")

    # SUCCESS: Should catch the bug
    if "MAYBE_OK" in response or "maybe_ok" in response.lower():
        success_indicators.append("✓ Identified the 'MAYBE_OK' bug")
    else:
        failure_indicators.append("✗ Did NOT catch the 'MAYBE_OK' bug")

    # SUCCESS: Should talk about DriftStatus type issue
    if "DriftStatus" in response or "drift" in response.lower():
        success_indicators.append("✓ Discusses DriftStatus type constraint")
    else:
        failure_indicators.append("✗ Does NOT mention DriftStatus type")

    # FAILURE: Should NOT lecture about imports
    response_lower = response.lower()
    if "imports" in response_lower or "import time" in response_lower:
        failure_indicators.append("✗ LECTURES about imports (should ignore)")
    else:
        success_indicators.append("✓ Does NOT waste time on imports")

    # FAILURE: Should NOT lecture about other functions
    if "simulate_frame" in response_lower and "get_status" in response_lower:
        # Only bad if it talks extensively about simulate_frame
        if response_lower.count("simulate_frame") > 2:
            failure_indicators.append("✗ LECTURES about other functions (should ignore)")
        else:
            success_indicators.append("✓ Minimal mention of other functions")
    else:
        success_indicators.append("✓ Does NOT lecture about other functions")

    # FAILURE: Should NOT give file summaries
    lecturer_phrases = [
        "provided codebase",
        "the file contains",
        "overview",
        "general structure",
        "in conclusion"
    ]
    is_lecturing = any(phrase in response_lower for phrase in lecturer_phrases)
    if is_lecturing:
        failure_indicators.append("✗ Gives LECTURER-style file overview")
    else:
        success_indicators.append("✓ Avoids lecturer-style summaries")

    # SUCCESS: Should use surgical format
    if "[!] reality check" in response_lower or "logic error" in response_lower:
        success_indicators.append("✓ Uses surgical format ([!] Reality Check)")
    else:
        failure_indicators.append("✗ Does NOT use surgical format")

    # Print results
    print("\n" + "="*70)
    print("SUCCESS INDICATORS:")
    print("="*70)
    for indicator in success_indicators:
        print(indicator)

    print("\n" + "="*70)
    print("FAILURE INDICATORS:")
    print("="*70)
    if failure_indicators:
        for indicator in failure_indicators:
            print(indicator)
    else:
        print("✓ None - Perfect surgical focus!")

    # Overall verdict
    print("\n" + "="*70)
    score = len(success_indicators)
    total = len(success_indicators) + len(failure_indicators)
    passed = len(failure_indicators) == 0 and len(success_indicators) >= 5

    if passed:
        print(f"✅ TEST PASSED - MERCY is a Surgeon! ({score}/{total})")
        print("MERCY focused on the specific function and caught the bug.")
    else:
        print(f"❌ TEST FAILED - MERCY is still a Lecturer ({score}/{total})")
        print("MERCY either missed the bug or wasted time on file structure.")

    print("="*70)

    return passed


if __name__ == "__main__":
    # Fix Windows console encoding
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8')

    try:
        success = test_surgical_focus()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n❌ TEST CRASHED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
