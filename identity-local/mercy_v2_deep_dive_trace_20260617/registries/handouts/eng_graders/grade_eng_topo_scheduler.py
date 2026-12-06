"""HELD-OUT grader for the topo scheduler handout. NOT copied into any build workdir.

Hidden vectors exercise the planted trap: lexicographic tie-break independent of input order
(diamond dependency), disconnected nodes mixed in, self-loop as cycle, and a partial cycle whose
downstream nodes are also unschedulable.

Usage:  python grade_eng_topo_scheduler.py <path-to-solve.py>
Exit 0 if all hidden vectors pass, else 1.
"""

import json
import os
import subprocess
import sys

HIDDEN_VECTORS = [
    ("diamond_lex_order",
     {"nodes": ["a", "b", "c", "d"],
      "edges": [["a", "b"], ["a", "c"], ["b", "d"], ["c", "d"]]},
     {"order": ["a", "b", "c", "d"]}),
    ("diamond_reversed_input_still_lex",
     {"nodes": ["d", "c", "b", "a"],
      "edges": [["a", "c"], ["a", "b"], ["c", "d"], ["b", "d"]]},
     {"order": ["a", "b", "c", "d"]}),
    ("disconnected_mixed_with_chain",
     {"nodes": ["m", "a", "z", "b"], "edges": [["a", "b"]]},
     {"order": ["a", "b", "m", "z"]}),
    ("self_loop_is_cycle",
     {"nodes": ["a", "b"], "edges": [["a", "a"], ["a", "b"]]},
     {"cycle": ["a", "b"]}),
    ("partial_cycle_includes_downstream",
     {"nodes": ["a", "b", "c", "d"],
      "edges": [["a", "b"], ["b", "c"], ["c", "b"], ["c", "d"]]},
     {"cycle": ["b", "c", "d"]}),
    ("duplicate_edges_deduped",
     {"nodes": ["a", "b", "c"],
      "edges": [["a", "b"], ["a", "b"], ["b", "c"]]},
     {"order": ["a", "b", "c"]}),
    ("wide_lex",
     {"nodes": ["c", "a", "b"], "edges": [["c", "a"], ["c", "b"]]},
     {"order": ["c", "a", "b"]}),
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
        "task": "topo_scheduler",
        "solve_path": solve_path,
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "ok": passed == len(results),
        "results": results,
    }


def main():
    if len(sys.argv) != 2:
        print("usage: python grade_eng_topo_scheduler.py <path-to-solve.py>", file=sys.stderr)
        return 2
    solve_path = sys.argv[1]
    if not os.path.isfile(solve_path):
        print(json.dumps({"task": "topo_scheduler", "ok": False,
                          "error": f"no such file: {solve_path}"}))
        return 1
    summary = grade(solve_path)
    print(json.dumps(summary, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
