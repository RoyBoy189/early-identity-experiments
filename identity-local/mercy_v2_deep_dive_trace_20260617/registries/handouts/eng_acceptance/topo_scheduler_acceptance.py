"""Provided acceptance test for the topo scheduler handout (VISIBLE vectors).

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
    ("simple_chain",
     {"nodes": ["a", "b", "c"], "edges": [["a", "b"], ["b", "c"]]},
     {"order": ["a", "b", "c"]}),
    ("lex_tie_break_independent_of_input_order",
     {"nodes": ["b", "a", "c"], "edges": [["a", "c"], ["b", "c"]]},
     {"order": ["a", "b", "c"]}),
    ("disconnected_nodes_included",
     {"nodes": ["x", "y", "z"], "edges": []},
     {"order": ["x", "y", "z"]}),
    ("simple_cycle",
     {"nodes": ["a", "b"], "edges": [["a", "b"], ["b", "a"]]},
     {"cycle": ["a", "b"]}),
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


def test_topo_scheduler_visible_vectors():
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
