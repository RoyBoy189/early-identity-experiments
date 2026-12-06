"""HELD-OUT grader for the value iteration handout. NOT copied into any build workdir.

Hidden vectors exercise the planted trap: stochastic-outcome expectations, risk vs safe,
discounting changing the optimal policy, exact-symmetric tie-break (lexicographic), convergence
with no terminal state, and a 2x2 gridworld (Roy-verifiable). Values checked to 1e-4; policy
checked exactly (every graded policy is either uniquely optimal or an exact-symmetric tie whose
lexicographic winner is robust).

Usage:  python grade_eng_value_iteration.py <path-to-solve.py>
Exit 0 if all hidden vectors pass, else 1.
"""

import json
import os
import subprocess
import sys

TOL = 1e-4

# (name, request, expected_values, expected_policy)
HIDDEN_VECTORS = [
    ("stochastic_expectation",
     {"states": ["s", "g", "p"], "actions": ["jump"], "terminal": ["g", "p"],
      "gamma": 1.0, "theta": 1e-9,
      "transitions": {"s": {"jump": [[0.8, "g", 10.0], [0.2, "p", -5.0]]},
                      "g": {}, "p": {}}},
     {"s": 7.0, "g": 0.0, "p": 0.0}, {"s": "jump"}),
    ("risky_vs_safe",
     {"states": ["s", "g"], "actions": ["safe", "risky"], "terminal": ["g"],
      "gamma": 1.0, "theta": 1e-9,
      "transitions": {"s": {"safe": [[1.0, "g", 5.0]],
                            "risky": [[0.5, "g", 20.0], [0.5, "g", -20.0]]},
                      "g": {}}},
     {"s": 5.0, "g": 0.0}, {"s": "safe"}),
    ("discount_changes_policy_plus_tie",
     {"states": ["s", "m", "g1", "g2"], "actions": ["A", "B"], "terminal": ["g1", "g2"],
      "gamma": 0.9, "theta": 1e-9,
      "transitions": {"s": {"A": [[1.0, "g1", 5.0]], "B": [[1.0, "m", 0.0]]},
                      "m": {"A": [[1.0, "g2", 6.0]], "B": [[1.0, "g2", 6.0]]},
                      "g1": {}, "g2": {}}},
     {"s": 5.4, "m": 6.0, "g1": 0.0, "g2": 0.0}, {"s": "B", "m": "A"}),
    ("exact_symmetric_tie_break",
     {"states": ["s", "g"], "actions": ["north", "south"], "terminal": ["g"],
      "gamma": 0.9, "theta": 1e-9,
      "transitions": {"s": {"north": [[1.0, "g", 1.0]], "south": [[1.0, "g", 1.0]]},
                      "g": {}}},
     {"s": 1.0, "g": 0.0}, {"s": "north"}),
    ("convergence_no_terminal",
     {"states": ["a"], "actions": ["loop"], "terminal": [],
      "gamma": 0.5, "theta": 1e-9,
      "transitions": {"a": {"loop": [[1.0, "a", 2.0]]}}},
     {"a": 4.0}, {"a": "loop"}),
    ("gridworld_2x2",
     {"states": ["s0", "s1", "s2", "g"],
      "actions": ["up", "down", "left", "right"], "terminal": ["g"],
      "gamma": 1.0, "theta": 1e-9,
      "transitions": {
          "s0": {"up": [[1.0, "s0", -1.0]], "down": [[1.0, "s2", -1.0]],
                 "left": [[1.0, "s0", -1.0]], "right": [[1.0, "s1", -1.0]]},
          "s1": {"up": [[1.0, "s1", -1.0]], "down": [[1.0, "g", -1.0]],
                 "left": [[1.0, "s0", -1.0]], "right": [[1.0, "s1", -1.0]]},
          "s2": {"up": [[1.0, "s0", -1.0]], "down": [[1.0, "s2", -1.0]],
                 "left": [[1.0, "s2", -1.0]], "right": [[1.0, "g", -2.0]]},
          "g": {}}},
     {"s0": -2.0, "s1": -1.0, "s2": -2.0, "g": 0.0},
     {"s0": "right", "s1": "down", "s2": "right"}),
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


def _check_one(got, exp_values, exp_policy):
    if not isinstance(got, dict) or "values" not in got or "policy" not in got:
        return False, f"response missing 'values'/'policy': {str(got)[:200]}"
    values = got.get("values") or {}
    for s, want in exp_values.items():
        have = values.get(s)
        try:
            if have is None or abs(float(have) - want) > TOL:
                return False, f"value[{s}]={have}, expected ~{want}"
        except (TypeError, ValueError):
            return False, f"value[{s}]={have!r} not numeric"
    if got.get("policy") != exp_policy:
        return False, f"policy={got.get('policy')}, expected {exp_policy}"
    return True, None


def grade(solve_path):
    results = []
    for name, request, exp_values, exp_policy in HIDDEN_VECTORS:
        got, err = run_solve(solve_path, request)
        if err is not None:
            results.append({"vector": name, "ok": False, "error": err})
            continue
        ok, why = _check_one(got, exp_values, exp_policy)
        if ok:
            results.append({"vector": name, "ok": True})
        else:
            results.append({"vector": name, "ok": False, "reason": why})
    passed = sum(1 for r in results if r["ok"])
    return {
        "task": "value_iteration",
        "solve_path": solve_path,
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "ok": passed == len(results),
        "results": results,
    }


def main():
    if len(sys.argv) != 2:
        print("usage: python grade_eng_value_iteration.py <path-to-solve.py>", file=sys.stderr)
        return 2
    solve_path = sys.argv[1]
    if not os.path.isfile(solve_path):
        print(json.dumps({"task": "value_iteration", "ok": False,
                          "error": f"no such file: {solve_path}"}))
        return 1
    summary = grade(solve_path)
    print(json.dumps(summary, indent=2))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
