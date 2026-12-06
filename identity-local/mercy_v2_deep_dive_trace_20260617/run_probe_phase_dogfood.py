#!/usr/bin/env python3
"""Dogfood the pre-experiment probe phase end-to-end on the LIVE stage4 path.

Drives a goal with a real API-existence knowledge gap through the same flow the
chat build uses (_stage4_plan_preview_response -> _execute_stage4_research_
preview) and grades the outcome deterministically:

PASS         >= 1 observed probe finding with a full run record, the resolved
             gap is gone/annotated, NO preference question was suppressed, the
             run record jsonl exists on disk, and known_facts carries
             "observed via probe run <id>".
HONEST_DEFER every probe finding is undefined: gaps intact, deferrals visible,
             nothing suppressed. This is a CORRECT outcome, not a failure.
NO_PROBES    research produced no probe-resolvable gap this run (the gap
             phrasing is model-generated, so this can honestly happen).
FAIL         an observed finding without a run record, a preference question
             suppressed, or an undefined finding that suppressed anything.

Requires live research (ollama-cloud via the gateway) — expect minutes, and a
ModelUnavailable abort is reported honestly as NOT_EXERCISED, never as pass.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import mercy_server  # noqa: E402
from mercy_gap_analysis import USER_PREFERENCE_KEYS  # noqa: E402

GOAL = (
    "Build a Python CLI session_mounter.py that checks whether the requests "
    "library exposes a Session.mount method and writes a JSON report report.json. "
    "Use only requests and the standard library."
)

PREFERENCE_KEYS = set(USER_PREFERENCE_KEYS) | {"interface_shape", "output_format", "review_step"}


def main() -> int:
    goal = " ".join(sys.argv[1:]).strip() or GOAL
    workdir = tempfile.mkdtemp(prefix="probe_dogfood_")
    record = mercy_server.PROJECT_SESSIONS.create_session(
        base_user_id="probe_dogfood",
        title="probe phase dogfood",
        current_workdir=workdir,
        summary=goal[:120],
        select=True,
    )
    sid = record.project_session_id
    started = time.time()
    print(f"goal: {goal}\nworkdir: {workdir}\nsession: {sid}\n")

    try:
        preview = mercy_server._stage4_plan_preview_response(goal, workdir, project_session_id=sid)
        if str(preview.get("status", "") or "") == "research_preview_required":
            print("research preview required -> executing the research wave (live models)...")
            preview = mercy_server._execute_stage4_research_preview(preview)
    except Exception as exc:  # noqa: BLE001 — a gateway abort is an honest outcome
        print(f"VERDICT: NOT_EXERCISED — live path aborted: {type(exc).__name__}: {exc}")
        return 2

    brief = dict(preview.get("knowledge_brief") or {})
    findings = list(brief.get("probe_findings") or [])
    deferrals = list(brief.get("probe_deferrals") or [])
    observed = [f for f in findings if f.get("status") == "observed"]
    undefined = [f for f in findings if f.get("status") != "observed"]
    suppressed = [
        str(d.get("decision_key", "") or "")
        for d in list(brief.get("open_decisions") or [])
        if d.get("resolved_by_probe")
    ]
    questions = [str(q.get("field", "") or "") for q in list(preview.get("questions") or [])]

    blocking_gaps = list(brief.get("blocking_gaps") or [])
    print(f"status after research: {preview.get('status')}")
    print(f"blocking gaps remaining: {json.dumps([{k: g.get(k) for k in ('category', 'question')} for g in blocking_gaps])}")
    print(f"probe findings: {len(findings)} ({len(observed)} observed, {len(undefined)} undefined)")
    print(f"deferrals: {json.dumps(deferrals)}")
    print(f"suppressed decisions: {suppressed}")
    print(f"clarification questions still asked: {questions}")

    failures: list[str] = []
    for finding in observed:
        record_dict = finding.get("run_record") or {}
        if not record_dict.get("probe_id"):
            failures.append(f"observed finding without run record: {finding.get('gap_id')}")
        if finding.get("object") not in ("true", "false"):
            failures.append(f"observed finding with non-run-grounded claim: {finding.get('object')!r}")
    preference_suppressed = [key for key in suppressed if key in PREFERENCE_KEYS]
    if preference_suppressed:
        failures.append(f"preference question suppressed: {preference_suppressed}")
    undefined_gap_ids = {f.get("gap_id") for f in undefined}
    if undefined_gap_ids.intersection(set(suppressed)):
        failures.append("an undefined finding suppressed a question")

    probe_facts = [f for f in list(brief.get("known_facts") or []) if "observed via probe run" in str(f)]
    runs_dir = _HERE / "runtime_state" / "probe_runs" / sid
    jsonl_files = list(runs_dir.glob("*_probe_runs.jsonl")) if runs_dir.exists() else []

    if failures:
        verdict = "FAIL"
    elif observed:
        ok = bool(probe_facts or suppressed) and bool(jsonl_files)
        if not jsonl_files:
            failures.append("no persisted run record jsonl found")
        if not (probe_facts or suppressed):
            failures.append("observed finding had no visible effect (no fact, no annotation)")
        verdict = "PASS" if ok else "FAIL"
    elif undefined:
        verdict = "HONEST_DEFER"
    else:
        verdict = "NO_PROBES"

    summary = {
        "verdict": verdict,
        "failures": failures,
        "goal": goal,
        "session": sid,
        "blocking_gaps_after": blocking_gaps,
        "open_decisions_after": [
            {key: d.get(key) for key in ("decision_key", "resolved_by_probe", "observed_value")}
            for d in list(brief.get("open_decisions") or [])
        ],
        "duration_sec": round(time.time() - started, 1),
        "status_after_research": preview.get("status"),
        "observed": len(observed),
        "undefined": len(undefined),
        "suppressed": suppressed,
        "questions_still_asked": questions,
        "probe_known_facts": probe_facts,
        "run_record_files": [str(p) for p in jsonl_files],
        "findings": findings,
        "deferrals": deferrals,
    }
    out_dir = _HERE / "runtime_state" / "probe_dogfood"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "_dogfood.json")
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nVERDICT: {verdict}")
    for failure in failures:
        print(f"  FAIL: {failure}")
    print(f"summary written: {out_path}")
    return 0 if verdict in ("PASS", "HONEST_DEFER") else (1 if verdict == "FAIL" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
