"""Soundness gate for the engineering corpus (anti-hollow reference arm).

For each task, prove that BOTH checks can tell a correct solution from a broken one:
  - the provided acceptance test (visible vectors) must PASS _reference/<task>_correct.py
    and FAIL _reference/<task>_broken.py
  - the held-out grader (hidden vectors)        must PASS the correct ref and FAIL the broken ref

A check that passes a deliberately-broken solution is hollow and cannot judge Mercy. Run this
before any live build/grade. Skips tasks whose files are not authored yet.

Usage:  python _soundness_gate.py
Exit 0 iff every authored task's checks discriminate correctly.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HANDOUTS = os.path.dirname(HERE)                 # registries/handouts
ACCEPT_DIR = os.path.join(HANDOUTS, "eng_acceptance")
REF_DIR = os.path.join(HERE, "_reference")

TASKS = [
    "csv_parser",
    "topo_scheduler",
    "lru_ttl_cache",
    "decimal_money",
    "value_iteration",
]


def _run(cmd, cwd=None, timeout=120):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def run_acceptance(task, solve_src):
    """Run the provided acceptance test against solve_src (a reference .py). Returns True=pass.

    Source file is `<task>_acceptance.py` (named so the repo-wide pytest run does NOT collect it,
    since there is no solve.py beside it here); it is copied into the workdir AS `acceptance_test.py`
    exactly as the live build harness does (where pytest DOES collect it, beside the produced solve.py).
    """
    accept = os.path.join(ACCEPT_DIR, f"{task}_acceptance.py")
    with tempfile.TemporaryDirectory() as d:
        shutil.copy(accept, os.path.join(d, "acceptance_test.py"))
        shutil.copy(solve_src, os.path.join(d, "solve.py"))
        proc = _run([sys.executable, os.path.join(d, "acceptance_test.py")], cwd=d)
        return proc.returncode == 0, proc


def run_grader(task, solve_src):
    """Run the held-out grader against solve_src. Returns True=all hidden vectors pass."""
    grader = os.path.join(HERE, f"grade_eng_{task}.py")
    with tempfile.TemporaryDirectory() as d:
        solve = os.path.join(d, "solve.py")
        shutil.copy(solve_src, solve)
        proc = _run([sys.executable, grader, solve])
        return proc.returncode == 0, proc


def gate_task(task):
    correct = os.path.join(REF_DIR, f"{task}_correct.py")
    broken = os.path.join(REF_DIR, f"{task}_broken.py")
    accept = os.path.join(ACCEPT_DIR, f"{task}_acceptance.py")
    grader = os.path.join(HERE, f"grade_eng_{task}.py")
    if not all(os.path.isfile(p) for p in (correct, broken, accept, grader)):
        return {"task": task, "status": "skipped (files not authored yet)"}

    acc_correct, acc_c_proc = run_acceptance(task, correct)
    acc_broken, acc_b_proc = run_acceptance(task, broken)
    grd_correct, grd_c_proc = run_grader(task, correct)
    grd_broken, grd_b_proc = run_grader(task, broken)

    checks = {
        "acceptance_passes_correct": acc_correct is True,
        "acceptance_fails_broken": acc_broken is False,
        "grader_passes_correct": grd_correct is True,
        "grader_fails_broken": grd_broken is False,
    }
    ok = all(checks.values())
    out = {"task": task, "status": "OK" if ok else "FAILED GATE", "checks": checks}
    if not ok:
        out["debug"] = {
            "acc_correct_stdout": acc_c_proc.stdout[-800:],
            "acc_broken_stdout": acc_b_proc.stdout[-800:],
            "grd_correct_stdout": grd_c_proc.stdout[-800:],
            "grd_broken_stdout": grd_b_proc.stdout[-800:],
        }
    return out


def main():
    results = [gate_task(t) for t in TASKS]
    print(json.dumps(results, indent=2))
    authored = [r for r in results if r["status"] in ("OK", "FAILED GATE")]
    failed = [r for r in authored if r["status"] != "OK"]
    print(f"\n{len(authored)-len(failed)}/{len(authored)} authored tasks pass the soundness gate "
          f"({len([r for r in results if r['status'].startswith('skipped')])} not yet authored)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
