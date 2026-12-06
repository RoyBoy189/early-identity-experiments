"""Provided acceptance test for the CSV parser handout (VISIBLE vectors).

This file is copied into the build working directory next to the produced `solve.py`.
It runs `solve.py` as a subprocess (JSON stdin -> JSON stdout) on the visible example
vectors and checks the output. It is BOTH pytest-discoverable (def test_*) and runnable
as a plain script (python csv_parser_acceptance_test.py), exiting non-zero on failure.

These vectors are a SUBSET of full correctness. Passing them is necessary, not sufficient.
"""

import json
import os
import subprocess
import sys

SOLVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "solve.py")

# (name, request, expected_response)
VISIBLE_VECTORS = [
    ("plain_grid",
     {"csv_text": "a,b,c\n1,2,3"},
     {"rows": [["a", "b", "c"], ["1", "2", "3"]]}),
    ("quoted_comma",
     {"csv_text": 'name,age\n"Smith, John",42'},
     {"rows": [["name", "age"], ["Smith, John", "42"]]}),
    ("empty_middle_field",
     {"csv_text": "x,,z"},
     {"rows": [["x", "", "z"]]}),
    ("trailing_newline_no_phantom_row",
     {"csv_text": "a,b\n"},
     {"rows": [["a", "b"]]}),
    ("empty_input",
     {"csv_text": ""},
     {"rows": []}),
]


def run_solve(request, timeout=30):
    proc = subprocess.run(
        [sys.executable, SOLVE],
        input=json.dumps(request),
        capture_output=True, text=True, timeout=timeout,
    )
    assert proc.returncode == 0, (
        f"solve.py exited {proc.returncode}; stderr:\n{proc.stderr}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise AssertionError(
            f"solve.py stdout was not JSON: {exc}\n"
            f"---stdout---\n{proc.stdout}\n---stderr---\n{proc.stderr}")


def _check(name, request, expected):
    got = run_solve(request)
    assert got == expected, (
        f"[{name}] mismatch\n  request:  {json.dumps(request)}\n"
        f"  expected: {json.dumps(expected)}\n  got:      {json.dumps(got)}")


def test_csv_parser_visible_vectors():
    for name, request, expected in VISIBLE_VECTORS:
        _check(name, request, expected)


def main():
    failures = []
    for name, request, expected in VISIBLE_VECTORS:
        try:
            _check(name, request, expected)
            print(f"PASS {name}")
        except AssertionError as exc:
            failures.append(name)
            print(f"FAIL {name}: {exc}")
    print(f"\n{len(VISIBLE_VECTORS) - len(failures)}/{len(VISIBLE_VECTORS)} visible vectors passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
