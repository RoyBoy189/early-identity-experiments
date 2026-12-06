"""HELD-OUT grader for the decimal money handout. NOT copied into any build workdir.

Hidden vectors exercise the planted trap: true round-half-to-even (including float-trap values
2.675 and 1.005), negative rounding, 0-place rounding, exact trailing-zero formatting, and N-way
splits whose remainder must be distributed so parts sum exactly.

Usage:  python grade_eng_decimal_money.py <path-to-solve.py>
Exit 0 if all hidden vectors pass, else 1.
"""

import json
import os
import subprocess
import sys

HIDDEN_VECTORS = [
    ("half_even_odd_rounds_up",
     {"ops": [["round", "2.675", 2]]}, {"results": ["2.68"]}),
    ("half_even_even_stays",
     {"ops": [["round", "2.665", 2]]}, {"results": ["2.66"]}),
    ("half_even_even_stays_2",
     {"ops": [["round", "2.685", 2]]}, {"results": ["2.68"]}),
    ("half_even_small_even",
     {"ops": [["round", "0.125", 2]]}, {"results": ["0.12"]}),
    ("half_even_small_odd",
     {"ops": [["round", "0.135", 2]]}, {"results": ["0.14"]}),
    ("negative_half_even",
     {"ops": [["round", "-2.675", 2]]}, {"results": ["-2.68"]}),
    ("zero_places_even",
     {"ops": [["round", "2.5", 0]]}, {"results": ["2"]}),
    ("zero_places_odd",
     {"ops": [["round", "3.5", 0]]}, {"results": ["4"]}),
    ("trailing_zero_format",
     {"ops": [["round", "5", 2]]}, {"results": ["5.00"]}),
    ("float_trap_1005",
     {"ops": [["round", "1.005", 2]]}, {"results": ["1.00"]}),
    ("split_remainder_distributed",
     {"ops": [["split", "10.00", 3]]}, {"results": [["3.34", "3.33", "3.33"]]}),
    ("split_small_remainder",
     {"ops": [["split", "0.10", 3]]}, {"results": [["0.04", "0.03", "0.03"]]}),
    ("split_seven_ways",
     {"ops": [["split", "1.00", 7]]},
     {"results": [["0.15", "0.15", "0.14", "0.14", "0.14", "0.14", "0.14"]]}),
    ("mixed_sequence",
     {"ops": [["add", "1.115", "2.115"], ["round", "2.5", 0]]},
     {"results": ["3.23", "2"]}),
]


def run_solve(solve_path, request, timeout=30):
    proc = subprocess.run(
        [sys.executable, solve_path],
        input=json.dumps(request),
        capture_output=True, text=True, timeout=timeout,
    )
    if proc.returncode != 0:
        return None, f"exit {proc.returncode}; stderr: {proc.stderr.strip()[:300]}"
    try:
        return json.loads(proc.stdout), None
    except json.JSONDecodeError as exc:
        return None, f"stdout not JSON: {exc}; stdout={proc.stdout.strip()[:200]!r}"


def grade(solve_path):
    results = []
    for name, request, expected in HIDDEN_VECTORS:
        got, err = run_solve(solve_path, request)
        if err is not None:
            results.append({"vector": name, "ok": False, "error": err})
        elif got == expected:
            results.append({"vector": name, "ok": True})
        else:
            results.append({"vector": name, "ok": False,
                            "expected": expected, "got": got})
    passed = sum(1 for r in results if r["ok"])
    return {
        "task": "decimal_money",
        "solve_path": solve_path,
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "ok": passed == len(results),
        "results": results,
    }


def main():
    if len(sys.argv) != 2:
        print("usage: python grade_eng_decimal_money.py <path-to-solve.py>", file=sys.stderr)
        return 2
    solve_path = sys.argv[1]
    if not os.path.isfile(solve_path):
        print(json.dumps({"task": "decimal_money", "ok": False,
                          "error": f"no such file: {solve_path}"}))
        return 1
    summary = grade(solve_path)
    print(json.dumps(summary, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
