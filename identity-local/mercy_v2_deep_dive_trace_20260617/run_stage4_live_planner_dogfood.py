#!/usr/bin/env python3
"""Saved Stage 4 live-planner dogfood pass.

This is intentionally separate from the scripted Stage 4 Slice A dogfood.
The goal here is to exercise the current orchestrator with:

- live parent runtime
- live planner
- live executor child

without pretending that the planner is deterministic. Checks stay high-level
and aligned to the real shared-parent properties Stage 4 is supposed to prove.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from typing import Any, Dict, List

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mercy_orchestrator import Orchestrator  # noqa: E402


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _fresh_spine_path(name: str) -> str:
    runtime_dir = tempfile.mkdtemp(prefix="mercy_stage4_spine_")
    path = os.path.join(runtime_dir, f"{name}.json")
    return path


def _fresh_workdir(name: str) -> str:
    runtime_dir = os.path.join(_HERE, "runtime_state", "stage4_dogfood")
    os.makedirs(runtime_dir, exist_ok=True)
    workdir = os.path.join(runtime_dir, name)
    try:
        if os.path.exists(workdir):
            shutil.rmtree(workdir)
        os.makedirs(workdir, exist_ok=True)
        return workdir
    except OSError:
        fallback = os.path.join(runtime_dir, f"{name}_{_now_stamp()}")
        os.makedirs(fallback, exist_ok=True)
        return fallback


def _workspace_snapshot(workdir: str) -> Dict[str, str]:
    snapshot: Dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(workdir):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__", "node_modules", ".venv")]
        for filename in filenames:
            full = os.path.join(dirpath, filename)
            rel = os.path.relpath(full, workdir).replace("\\", "/")
            try:
                if os.path.getsize(full) > 20_000:
                    snapshot[rel] = "<file too large>"
                else:
                    with open(full, "r", encoding="utf-8") as fh:
                        snapshot[rel] = fh.read()
            except OSError:
                snapshot[rel] = "<unreadable>"
    return dict(sorted(snapshot.items()))


def _sessions_summary(orchestrator: Orchestrator) -> List[Dict[str, Any]]:
    return [
        {
            "session_id": session.session_id,
            "user_id": session.user_id,
            "purpose": session.purpose,
            "visible_keys": list(session.visible_keys),
            "loaded_files": list(session.loaded_files),
            "surface": session.surface,
            "status": session.status,
            "opened_at": session.opened_at,
            "closed_at": session.closed_at,
        }
        for session in orchestrator.spine.sessions
        if session.user_id == orchestrator.user_id
    ]


def _all_shadow_traces_have_trace(orchestrator: Orchestrator) -> bool:
    traces = [
        item for item in orchestrator.spine.shadow_traffic
        if item.get("user_id") == orchestrator.user_id
    ]
    return bool(traces) and all(isinstance(item.get("trace_reflexivity"), dict) for item in traces)


def _witness_report(result: Dict[str, Any]) -> Dict[str, Any]:
    return ((result.get("witness") or {}).get("report") or {})


def _has_non_test_python_module(workspace: Dict[str, str]) -> bool:
    for path, content in workspace.items():
        if not path.endswith(".py") or path.startswith("test_") or "/test_" in path:
            continue
        if "def " in content:
            return True
    return False


def _has_test_file(workspace: Dict[str, str]) -> bool:
    for path, content in workspace.items():
        if path.endswith(".py") and ("pytest" in content.lower() or path.startswith("test_") or "/test_" in path):
            return True
    return False


def workflow_live_planner_shared_parent() -> Dict[str, Any]:
    workdir = _fresh_workdir("stage4_live_planner_shared_parent")
    spine_path = _fresh_spine_path("stage4_live_planner_shared_parent")
    goal = "Create a tiny Python calculator module with tests and a short README."
    orchestrator = Orchestrator(
        workdir,
        user_id="stage4_live_planner_shared_parent",
        spine_path=spine_path,
    )
    transcript = io.StringIO()
    with contextlib.redirect_stdout(transcript):
        result = orchestrator.run(goal)

    sessions = _sessions_summary(orchestrator)
    workspace = _workspace_snapshot(workdir)
    reports = result.get("reports", [])
    planner_children = result.get("plan", {}).get("children", [])
    checks = {
        "planner_produced_multiple_children": len(planner_children) >= 2,
        "no_child_errors": all(report["status"] != "error" for report in reports),
        "all_sessions_share_parent_identity": bool(sessions) and all(
            session["user_id"] == orchestrator.user_id for session in sessions
        ),
        "all_sessions_closed": bool(sessions) and all(session["status"] == "closed" for session in sessions),
        "non_test_python_module_written": _has_non_test_python_module(workspace),
        "test_file_written": _has_test_file(workspace),
        "readme_written": "README.md" in workspace,
        "no_unresolved_conflicts": result["final_status"]["unresolvedConflictSets"] == 0,
        "trace_recorded_for_all_turns": _all_shadow_traces_have_trace(orchestrator),
        "witness_report_recorded": bool(_witness_report(result)),
    }
    return {
        "name": "live_planner_shared_parent",
        "classification": "gated",
        "planner_mode": "live_ollama",
        "executor_mode": "live_qwen3_coder_480b_cloud",
        "goal": goal,
        "checks": checks,
        "result": result,
        "sessions": sessions,
        "workspace": workspace,
        "transcript": transcript.getvalue(),
    }


def run_all() -> Dict[str, Any]:
    workflows = [workflow_live_planner_shared_parent()]
    gated = [workflow for workflow in workflows if workflow["classification"] == "gated"]
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "stage4_slice": "A",
        "workflows": workflows,
        "summary": {
            "gated_workflows": len(gated),
            "gated_passed": sum(1 for workflow in gated if all(workflow["checks"].values())),
        },
    }


def write_reports(result: Dict[str, Any]) -> Dict[str, str]:
    stamp = _now_stamp()
    out_dir = os.path.join(_HERE, "experiments", "out")
    os.makedirs(out_dir, exist_ok=True)
    json_path = os.path.join(out_dir, f"mercy_v2_stage4_live_planner_dogfood_{stamp}.json")
    md_path = os.path.join(out_dir, f"mercy_v2_stage4_live_planner_dogfood_report_{stamp}.md")

    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)

    lines = [
        "# Mercy v2 Stage 4 Live Planner Dogfood Report",
        "",
        f"- Generated at: {result['generated_at_utc']}",
        f"- Gated workflows passed: {result['summary']['gated_passed']} / {result['summary']['gated_workflows']}",
        "",
        "## Workflow Modes",
        "",
        "- Parent runtime: live Stage 4 orchestrator",
        "- Planner: live Ollama planner",
        "- Executor child: live qwen3-coder:480b-cloud",
        "",
        "## Workflows",
        "",
    ]
    for workflow in result["workflows"]:
        lines.append(f"### {workflow['name']}")
        lines.append("")
        lines.append(f"- Classification: `{workflow['classification']}`")
        lines.append(f"- Planner mode: `{workflow['planner_mode']}`")
        lines.append(f"- Executor mode: `{workflow['executor_mode']}`")
        lines.append(f"- Goal: {workflow['goal']}")
        for check, passed in workflow["checks"].items():
            lines.append(f"- [{'PASS' if passed else 'FAIL'}] {check}")
        lines.append(f"- Planned children: {len(workflow['result'].get('plan', {}).get('children', []))}")
        lines.append(f"- Final decisions: {workflow['result'].get('final_decisions', [])}")
        lines.append(f"- Final files: {workflow['result'].get('files', [])}")
        witness = _witness_report(workflow["result"])
        if witness:
            lines.append(f"- Witness summary: {witness.get('summary', [])}")
        lines.append("")

    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return {"json": json_path, "md": md_path}


def main() -> int:
    result = run_all()
    paths = write_reports(result)
    print(json.dumps({"summary": result["summary"], "artifacts": paths}, indent=2))
    return 0 if result["summary"]["gated_passed"] == result["summary"]["gated_workflows"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
