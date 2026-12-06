"""
Comprehensive Test Runner for MERCY V4 Components

Runs all component tests and generates summary report.
"""

import sys
import os
import subprocess
import time
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def run_test_file(test_file: str) -> dict:
    """Run a single test file and return results."""
    print(f"\n{'='*70}")
    print(f"Running: {test_file}")
    print(f"{'='*70}\n")

    start_time = time.time()

    try:
        result = subprocess.run(
            [sys.executable, test_file],
            capture_output=True,
            text=True,
            timeout=120
        )

        elapsed = time.time() - start_time

        # Parse output for pass/fail counts
        output = result.stdout + result.stderr
        lines = output.split('\n')

        passed = 0
        failed = 0
        for line in lines:
            if 'passed' in line.lower() and 'failed' in line.lower():
                # Extract numbers from summary line
                parts = line.split()
                for i, part in enumerate(parts):
                    if 'passed' in part.lower() and i > 0:
                        try:
                            passed = int(parts[i-1])
                        except:
                            pass
                    if 'failed' in part.lower() and i > 0:
                        try:
                            failed = int(parts[i-1])
                        except:
                            pass

        return {
            'file': test_file,
            'passed': passed,
            'failed': failed,
            'elapsed': elapsed,
            'exit_code': result.returncode,
            'output': output
        }

    except subprocess.TimeoutExpired:
        return {
            'file': test_file,
            'passed': 0,
            'failed': 0,
            'elapsed': 120.0,
            'exit_code': -1,
            'output': 'TIMEOUT: Test exceeded 120 seconds'
        }
    except Exception as e:
        return {
            'file': test_file,
            'passed': 0,
            'failed': 0,
            'elapsed': 0.0,
            'exit_code': -2,
            'output': f'ERROR: {str(e)}'
        }


def main():
    """Run all tests and generate report."""
    print("\n" + "="*70)
    print("MERCY V4 COMPREHENSIVE TEST SUITE")
    print("="*70)

    test_dir = Path(__file__).parent

    # Define test files in order
    test_files = [
        test_dir / 'test_heartbeat.py',
        test_dir / 'test_bayesian_engine.py',
        test_dir / 'test_inference_engine.py',
        test_dir / 'test_router.py',
        test_dir / 'test_eyes_corrected.py',
        test_dir / 'test_consolidation.py',
    ]

    # Filter to existing files
    existing_tests = [str(f) for f in test_files if f.exists()]

    if not existing_tests:
        print("\n[ERROR] No test files found!")
        return 1

    print(f"\nFound {len(existing_tests)} test files")
    for test_file in existing_tests:
        print(f"  - {Path(test_file).name}")

    # Run all tests
    results = []
    for test_file in existing_tests:
        result = run_test_file(test_file)
        results.append(result)

    # Generate summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)

    total_passed = 0
    total_failed = 0
    total_elapsed = 0.0

    print(f"\n{'Test File':<35} {'Passed':>8} {'Failed':>8} {'Time':>10}")
    print("-" * 70)

    for result in results:
        test_name = Path(result['file']).name
        passed = result['passed']
        failed = result['failed']
        elapsed = result['elapsed']

        total_passed += passed
        total_failed += failed
        total_elapsed += elapsed

        status = "[OK]" if failed == 0 and result['exit_code'] == 0 else "[FAIL]"
        print(f"{test_name:<35} {passed:>8} {failed:>8} {elapsed:>9.2f}s  {status}")

    print("-" * 70)
    print(f"{'TOTAL':<35} {total_passed:>8} {total_failed:>8} {total_elapsed:>9.2f}s")

    # Overall status
    print("\n" + "="*70)
    if total_failed == 0 and all(r['exit_code'] == 0 for r in results):
        print("[SUCCESS] ALL TESTS PASSED")
        print(f"   {total_passed} tests across {len(results)} files")
        print(f"   Completed in {total_elapsed:.2f} seconds")
        exit_code = 0
    else:
        print("[FAILURE] SOME TESTS FAILED")
        print(f"   {total_passed} passed, {total_failed} failed")
        print(f"   {sum(1 for r in results if r['exit_code'] != 0)} file(s) with failures")
        exit_code = 1

    print("="*70 + "\n")

    # Show failures if any
    if total_failed > 0:
        print("\n" + "="*70)
        print("FAILURE DETAILS")
        print("="*70)

        for result in results:
            if result['failed'] > 0 or result['exit_code'] != 0:
                print(f"\n{Path(result['file']).name}:")
                print("-" * 70)

                # Show last 30 lines of output
                lines = result['output'].split('\n')
                for line in lines[-30:]:
                    if '[FAIL]' in line or '[ERROR]' in line or 'Traceback' in line:
                        print(line)

    return exit_code


if __name__ == "__main__":
    exit(main())
