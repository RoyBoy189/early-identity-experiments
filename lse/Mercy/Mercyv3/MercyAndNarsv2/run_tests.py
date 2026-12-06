"""
run_tests.py - Quick Test Runner for MERCY V4

Usage:
  python run_tests.py              # Run all tests
  python run_tests.py memory       # Run specific test
  python run_tests.py --list       # List available tests
  python run_tests.py --quick      # Run quick tests only (skip LLM)
"""
import sys
import argparse
from debug_mercy import (
    test_memory_system,
    test_immune_system,
    test_brain_routing,
    test_correction_handler,
    test_force_override,
    test_llm_bridge_connection,
    print_section
)


TEST_REGISTRY = {
    "memory": {
        "name": "Memory System",
        "func": test_memory_system,
        "quick": True,
        "description": "BeliefStore + Conflict Matrix"
    },
    "immune": {
        "name": "Immune System",
        "func": test_immune_system,
        "quick": True,
        "description": "Validator (Hallucination Detection)"
    },
    "brain": {
        "name": "Brain Routing",
        "func": test_brain_routing,
        "quick": True,
        "description": "Router + Bayesian Engine"
    },
    "correction": {
        "name": "Correction Handler",
        "func": test_correction_handler,
        "quick": True,
        "description": "NLP Intent Detection"
    },
    "force": {
        "name": "Force Override",
        "func": test_force_override,
        "quick": True,
        "description": "Strategy 5 - User Authority"
    },
    "llm": {
        "name": "LLM Bridge",
        "func": test_llm_bridge_connection,
        "quick": False,
        "description": "Integration with Ollama via ngrok"
    },
}


def list_tests():
    """List all available tests."""
    print("\n" + "="*60)
    print("  📋 AVAILABLE TESTS")
    print("="*60)

    for key, test_info in TEST_REGISTRY.items():
        quick_marker = "[QUICK]" if test_info["quick"] else "[SLOW] "
        print(f"\n  {quick_marker} {key}")
        print(f"    {test_info['name']}: {test_info['description']}")

    print("\n" + "="*60)
    print("\nUsage:")
    print("  python run_tests.py              # Run all tests")
    print("  python run_tests.py memory       # Run specific test")
    print("  python run_tests.py --quick      # Run quick tests only")
    print("="*60 + "\n")


def run_single_test(test_key):
    """Run a single test by key."""
    if test_key not in TEST_REGISTRY:
        print(f"❌ Unknown test: {test_key}")
        print(f"Available tests: {', '.join(TEST_REGISTRY.keys())}")
        return False

    test_info = TEST_REGISTRY[test_key]
    print_section(f"Running: {test_info['name']}")

    try:
        result = test_info["func"]()
        return result
    except Exception as e:
        print(f"❌ Test crashed: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def run_all_tests(quick_only=False):
    """Run all tests."""
    print("\n" + "="*60)
    if quick_only:
        print("  🏃 RUNNING QUICK TESTS ONLY")
    else:
        print("  🏥 RUNNING ALL MERCY V4 DIAGNOSTICS")
    print("="*60)

    results = []

    for key, test_info in TEST_REGISTRY.items():
        # Skip slow tests if quick_only mode
        if quick_only and not test_info["quick"]:
            print(f"\n⏭️  Skipping {test_info['name']} (slow test)")
            continue

        try:
            print_section(f"TEST: {test_info['name']}")
            result = test_info["func"]()
            results.append((test_info['name'], result))
        except Exception as e:
            print(f"\n❌ Test '{test_info['name']}' crashed: {str(e)}")
            import traceback
            traceback.print_exc()
            results.append((test_info['name'], False))

    # Summary
    print("\n" + "="*60)
    print("  📊 TEST SUMMARY")
    print("="*60)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"  {status}: {test_name}")

    print(f"\n  Overall: {passed}/{total} tests passed")

    if passed == total:
        print("\n  🎉 ALL TESTS PASSED")
        print("  MERCY V4 is ready for action!")
    elif passed >= total * 0.7:
        print("\n  ⚠️  MOSTLY OPERATIONAL")
        print("  Some subsystems need attention.")
    else:
        print("\n  🚨 CRITICAL FAILURES")
        print("  Major components are not functioning.")

    print("="*60 + "\n")

    return passed == total


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Run MERCY V4 diagnostic tests",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_tests.py              # Run all tests
  python run_tests.py memory       # Run memory test only
  python run_tests.py --quick      # Skip slow tests (LLM)
  python run_tests.py --list       # List available tests
        """
    )

    parser.add_argument(
        'test',
        nargs='?',
        help='Specific test to run (memory, immune, brain, correction, force, llm)'
    )
    parser.add_argument(
        '--list',
        action='store_true',
        help='List all available tests'
    )
    parser.add_argument(
        '--quick',
        action='store_true',
        help='Run quick tests only (skip LLM bridge test)'
    )

    args = parser.parse_args()

    # List tests
    if args.list:
        list_tests()
        return 0

    # Run specific test
    if args.test:
        success = run_single_test(args.test)
        return 0 if success else 1

    # Run all tests (or quick only)
    success = run_all_tests(quick_only=args.quick)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
