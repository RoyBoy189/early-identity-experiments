"""Provided acceptance test for the value iteration handout (VISIBLE vectors).

Copied into the build workdir next to the produced `solve.py`. Runs solve.py as a subprocess
(JSON stdin -> JSON stdout). Values are compared with tolerance 1e-4; policy is compared exactly.
Both pytest-discoverable and runnable as a script.

These vectors are a SUBSET of full correctness. Passing them is necessary, not sufficient.
"""

import json
import os
import subprocess
import sys

SOLVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "solve.py")
TOL = 1e-4

VISIBLE_VECTORS = [
    ("deterministic_chain",
     {"states": ["s0", "s1", "s2"], "actions": ["right"], "terminal": ["s2"],
      "gamma": 1.0, "theta": 1e-9,
      "transitions": {"s0": {"right": [[1.0, "s1", 0.0]]},
                      "s1": {"right": [[1.0, "s2", 1.0]]},
                      "s2": {}}},
     {"values": {"s0": 1.0, "s1": 1.0, "s2": 0.0},
      "policy": {"s0": "right", "s1": "right"}}),
    ("discount_self_loop",
     {"states": ["a", "b"], "actions": ["stay", "go"], "terminal": ["b"],
      "gamma": 0.9, "theta": 1e-9,
      "transitions": {"a": {"stay": [[1.0, "a", 1.0]], "go": [[1.0, "b", 0.0]]},
                      "b": {}}},
     {"values": {"a": 10.0, "b": 0.0}, "policy": {"a": "stay"}}),
    ("terminal_only",
     {"states": ["t"], "actions": ["x"], "terminal": ["t"],
      "gamma": 0.9, "theta": 1e-9, "transitions": {"t": {}}},
     {"values": {"t": 0.0}, "policy": {}}),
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
    assert isinstance(got, dict) and "values" in got and "policy" in got, (
        f"[{name}] response missing 'values'/'policy': {got}")
    for s, want in expected["values"].items():
        have = got["values"].get(s)
        assert have is not None and abs(float(have) - want) <= TOL, (
            f"[{name}] value[{s}] = {have}, expected ~{want}")
    assert got["policy"] == expected["policy"], (
        f"[{name}] policy mismatch\n  expected: {expected['policy']}\n  got:      {got['policy']}")


def test_value_iteration_visible_vectors():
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
