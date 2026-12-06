"""Provided acceptance test for the LRU+TTL cache handout (VISIBLE vectors).

Copied into the build workdir next to the produced `solve.py`. Runs solve.py as a subprocess
(JSON stdin -> JSON stdout). Both pytest-discoverable and runnable as a script.

These vectors are a SUBSET of full correctness. Passing them is necessary, not sufficient.
"""

import json
import os
import subprocess
import sys

SOLVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "solve.py")

VISIBLE_VECTORS = [
    ("lru_evicts_least_recently_used",
     {"capacity": 2, "ops": [
         ["set", "a", 1, 0, 100], ["set", "b", 2, 1, 100], ["get", "a", 2],
         ["set", "c", 3, 3, 100], ["get", "b", 4], ["get", "a", 5]]},
     {"results": [None, None, 1, "b", None, 1]}),
    ("set_existing_updates_value",
     {"capacity": 2, "ops": [
         ["set", "a", 1, 0, 100], ["set", "a", 9, 1, 100], ["get", "a", 2]]},
     {"results": [None, None, 9]}),
    ("ttl_expiry_on_get",
     {"capacity": 2, "ops": [
         ["set", "a", 1, 0, 5], ["get", "a", 3], ["get", "a", 5]]},
     {"results": [None, 1, None]}),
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


def test_lru_ttl_cache_visible_vectors():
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
