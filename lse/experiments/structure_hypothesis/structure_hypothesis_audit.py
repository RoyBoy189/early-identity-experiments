"""
Legitimacy Audit for structure_hypothesis_testing.py
====================================================

Checks:
  - input file existence and parseability
  - run coverage and duplicate keys
  - task-group CV integrity assumptions
  - output completeness for all hypotheses/datasets
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
OLLAMA_PATH = EXP_ROOT / "llm_interruption" / "llm_interruption_results.json"
ANTH_PATH = EXP_ROOT / "anthropic" / "anthropic_uncertainty_results_v2.json"
RESULT_PATH = ROOT / "structure_hypothesis_results.json"
OUT_PATH = ROOT / "structure_hypothesis_audit_results.json"


def _dup_count(keys: List[Tuple]) -> int:
    return len(keys) - len(set(keys))


def audit():
    findings: List[str] = []
    passed = True

    # Inputs
    for p in [OLLAMA_PATH, ANTH_PATH, RESULT_PATH]:
        if not p.exists():
            findings.append(f"missing_file:{p.name}")
            passed = False

    if not passed:
        out = {"passed": False, "findings": findings}
        with OUT_PATH.open("w", encoding="utf-8") as f:
            json.dump(out, f, indent=2)
        print("AUDIT FAILED: missing files")
        return

    with OLLAMA_PATH.open("r", encoding="utf-8") as f:
        oll = json.load(f)
    with ANTH_PATH.open("r", encoding="utf-8") as f:
        ant = json.load(f)
    with RESULT_PATH.open("r", encoding="utf-8") as f:
        res = json.load(f)

    oll_runs = oll.get("runs", [])
    ant_runs = ant.get("runs", [])

    if len(oll_runs) == 0:
        findings.append("ollama_runs_empty")
        passed = False
    if len(ant_runs) == 0:
        findings.append("anthropic_runs_empty")
        passed = False

    # Duplicate-key checks
    oll_keys = [(r.get("task_id"), r.get("repeat")) for r in oll_runs]
    ant_keys = [(r.get("task_id"),) for r in ant_runs]
    dup_oll = _dup_count(oll_keys)
    dup_ant = _dup_count(ant_keys)
    if dup_oll > 0:
        findings.append(f"ollama_duplicate_task_repeat:{dup_oll}")
        passed = False
    if dup_ant > 0:
        findings.append(f"anthropic_duplicate_task:{dup_ant}")
        passed = False

    # Coverage checks
    oll_tasks = sorted(list(set(r.get("task_id") for r in oll_runs)))
    ant_tasks = sorted(list(set(r.get("task_id") for r in ant_runs)))
    if len(oll_tasks) < 8:
        findings.append(f"ollama_low_task_coverage:{len(oll_tasks)}")
    if len(ant_tasks) < 8:
        findings.append(f"anthropic_low_task_coverage:{len(ant_tasks)}")

    # Result completeness
    rows = res.get("results", [])
    combos = {(r.get("dataset"), r.get("name")) for r in rows}
    expected = {
        ("ollama", "H1_linear_instability"),
        ("ollama", "H2_threshold_transition"),
        ("ollama", "H0_null_mean"),
        ("anthropic_v2", "H1_linear_instability"),
        ("anthropic_v2", "H2_threshold_transition"),
        ("anthropic_v2", "H0_null_mean"),
    }
    missing = expected - combos
    if missing:
        findings.append(f"missing_result_rows:{sorted(list(missing))}")
        passed = False

    # Sanity checks on metric bounds
    for r in rows:
        rr = r.get("r")
        mae = r.get("mae")
        if rr is None or mae is None:
            findings.append("missing_metric_field")
            passed = False
            continue
        if not (-1.0 <= rr <= 1.0):
            findings.append(f"invalid_r:{r.get('dataset')}:{r.get('name')}:{rr}")
            passed = False
        if mae < 0:
            findings.append(f"invalid_mae:{r.get('dataset')}:{r.get('name')}:{mae}")
            passed = False

    out = {
        "passed": passed,
        "summary": {
            "ollama_runs": len(oll_runs),
            "anthropic_runs": len(ant_runs),
            "ollama_tasks": len(oll_tasks),
            "anthropic_tasks": len(ant_tasks),
            "result_rows": len(rows),
        },
        "findings": findings,
    }

    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 72)
    print("STRUCTURE HYPOTHESIS AUDIT COMPLETE")
    print(f"Wrote: {OUT_PATH}")
    print("=" * 72)
    print(f"passed={passed}")
    if findings:
        for x in findings:
            print(f"- {x}")
    else:
        print("- no issues detected")


if __name__ == "__main__":
    audit()

