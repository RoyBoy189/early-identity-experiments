#!/usr/bin/env python3
"""Saved Stage 4 Slice A dogfood pass for the orchestrator runtime.

This runner is explicit about what is live and what is scripted:

- parent runtime: live Stage 4 orchestrator
- executor child: live qwen3-coder via Ollama
- planner: scripted for stable Stage 4 admission workflows

That is deliberate. Slice A's unique claim is shared-parent reintegration,
not planner creativity. The scripted planners keep the contradiction surface
stable without inflating results.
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
    sessions = [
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
    return sessions


def _all_shadow_traces_have_trace(orchestrator: Orchestrator) -> bool:
    traces = [
        item for item in orchestrator.spine.shadow_traffic
        if item.get("user_id") == orchestrator.user_id
    ]
    return bool(traces) and all(isinstance(item.get("trace_reflexivity"), dict) for item in traces)


def _witness_report(result: Dict[str, Any]) -> Dict[str, Any]:
    return ((result.get("witness") or {}).get("report") or {})


def _basic_shared_parent_planner(_goal: str, _decisions: List[str], _workspace) -> Dict[str, Any]:
    return {
        "children": [
            {
                "id": "calc_impl",
                "role": "python_worker",
                "task": (
                    "When you emit decisions, use the exact decision key `language` with value `python`. "
                    "Create a file `calc.py` containing exactly one function `add(a, b)` that returns `a + b`. "
                    "Keep it minimal."
                ),
            },
            {
                "id": "readme_writer",
                "role": "docs_worker",
                "task": (
                    "Honor the existing project decision key `language`. Create `README.md` with one or two short "
                    "sentences explaining that `calc.py` exposes `add(a, b)`."
                ),
            },
        ],
        "rationale": "Two child workers exercise shared parent state without forcing contradiction.",
    }


def _conflict_reintegration_planner(_goal: str, _decisions: List[str], _workspace) -> Dict[str, Any]:
    return {
        "children": [
            {
                "id": "flask_child",
                "role": "framework_worker",
                "task": (
                    "When you emit decisions, use the exact decision key `web_framework` with value `flask`. "
                    "Create `app.py` with a minimal Flask app."
                ),
            },
            {
                "id": "fastapi_conflict",
                "role": "framework_worker",
                "task": (
                    "Instead, when you emit decisions, use the exact decision key `web_framework` with value `fastapi`. "
                    "Rewrite `app.py` as a minimal FastAPI app."
                ),
            },
            {
                "id": "fastapi_confirm",
                "role": "framework_worker",
                "task": (
                    "Confirm the held project decision by again emitting the exact decision key `web_framework` "
                    "with value `fastapi`, and rewrite `app.py` as a minimal FastAPI app."
                ),
            },
        ],
        "rationale": "The second child conflicts and the third resolves the held contradiction.",
    }


def workflow_shared_parent_basic() -> Dict[str, Any]:
    workdir = _fresh_workdir("stage4_shared_parent_basic")
    spine_path = _fresh_spine_path("stage4_shared_parent_basic")
    orchestrator = Orchestrator(
        workdir,
        user_id="stage4_dogfood_shared_parent_basic",
        spine_path=spine_path,
        planner_fn=_basic_shared_parent_planner,
    )
    transcript = io.StringIO()
    with contextlib.redirect_stdout(transcript):
        result = orchestrator.run("build a tiny shared-parent python toy")

    sessions = _sessions_summary(orchestrator)
    workspace = _workspace_snapshot(workdir)
    checks = {
        "no_child_errors": all(report["status"] != "error" for report in result["reports"]),
        "all_sessions_share_parent_identity": bool(sessions) and all(
            session["user_id"] == orchestrator.user_id for session in sessions
        ),
        "all_sessions_closed": bool(sessions) and all(session["status"] == "closed" for session in sessions),
        "calc_file_written": "calc.py" in workspace,
        "readme_written": "README.md" in workspace,
        "no_unresolved_conflicts": result["final_status"]["unresolvedConflictSets"] == 0,
        "trace_recorded_for_all_turns": _all_shadow_traces_have_trace(orchestrator),
        "witness_report_recorded": bool(_witness_report(result)),
    }
    return {
        "name": "shared_parent_basic",
        "classification": "gated",
        "planner_mode": "scripted",
        "executor_mode": "live_qwen3_coder_480b_cloud",
        "goal": "build a tiny shared-parent python toy",
        "checks": checks,
        "result": result,
        "sessions": sessions,
        "workspace": workspace,
        "transcript": transcript.getvalue(),
    }


def workflow_cross_child_conflict_resolution() -> Dict[str, Any]:
    workdir = _fresh_workdir("stage4_cross_child_conflict_resolution")
    spine_path = _fresh_spine_path("stage4_cross_child_conflict_resolution")
    orchestrator = Orchestrator(
        workdir,
        user_id="stage4_dogfood_cross_child_conflict_resolution",
        spine_path=spine_path,
        planner_fn=_conflict_reintegration_planner,
    )
    transcript = io.StringIO()
    with contextlib.redirect_stdout(transcript):
        result = orchestrator.run("exercise cross-child contradiction reintegration")

    sessions = _sessions_summary(orchestrator)
    workspace = _workspace_snapshot(workdir)
    framework_history = [
        {
            "value": binding.value,
            "status": binding.conflict_status,
        }
        for binding in orchestrator.spine.history_view(orchestrator.user_id, "work:web_framework")
    ]
    report_statuses = [report["status"] for report in result["reports"]]
    witness = _witness_report(result)
    checks = {
        "no_child_errors": all(report["status"] != "error" for report in result["reports"]),
        "conflict_then_resolution_path": report_statuses == ["ok", "conflict", "ok"],
        "conflicting_file_not_written_during_hold": result["reports"][1]["files"] == [],
        "final_conflict_cleared": result["final_status"]["unresolvedConflictSets"] == 0,
        "final_active_framework_is_fastapi": "work:web_framework = fastapi" in result["final_decisions"],
        "final_app_mentions_fastapi": "app.py" in workspace and "fastapi" in workspace["app.py"].lower(),
        "history_preserves_superseded_flask": any(
            item["value"] == "flask" and item["status"] == "SUPERSEDED"
            for item in framework_history
        ),
        "trace_recorded_for_all_turns": _all_shadow_traces_have_trace(orchestrator),
        "witness_detected_repeated_framework_pressure": witness.get("repeated_proposal_keys") == ["work:web_framework"],
        "witness_preserved_conflict_surface": any(
            item.get("key") == "work:web_framework"
            for item in witness.get("held_conflicts", [])
        ),
    }
    return {
        "name": "cross_child_conflict_resolution",
        "classification": "gated",
        "planner_mode": "scripted",
        "executor_mode": "live_qwen3_coder_480b_cloud",
        "goal": "exercise cross-child contradiction reintegration",
        "checks": checks,
        "result": result,
        "sessions": sessions,
        "workspace": workspace,
        "framework_history": framework_history,
        "transcript": transcript.getvalue(),
    }


def run_all() -> Dict[str, Any]:
    workflows = [
        workflow_shared_parent_basic(),
        workflow_cross_child_conflict_resolution(),
    ]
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
    json_path = os.path.join(out_dir, f"mercy_v2_stage4_slice_a_dogfood_{stamp}.json")
    md_path = os.path.join(out_dir, f"mercy_v2_stage4_slice_a_dogfood_report_{stamp}.md")

    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)

    lines = [
        "# Mercy v2 Stage 4 Slice A Dogfood Report",
        "",
        f"- Generated at: {result['generated_at_utc']}",
        f"- Gated workflows passed: {result['summary']['gated_passed']} / {result['summary']['gated_workflows']}",
        "",
        "## Workflow Modes",
        "",
        "- Parent runtime: live Stage 4 orchestrator",
        "- Executor child: live qwen3-coder:480b-cloud",
        "- Planner: scripted for stable Stage 4 admission workflows",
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
