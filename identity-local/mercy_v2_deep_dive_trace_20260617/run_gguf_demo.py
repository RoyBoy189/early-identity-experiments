"""Drive a single GGUF-honesty-eval CLI build through Mercy's FULL Stage 4 loop.

Unlike run_biochem_demo.py (which stops at the research children), this
exercises clarification, contract freeze, and the Stage 4 build workers
end-to-end. Architecture borrowed from run_real_project_evals.py's
_run_stage4_case but trimmed to one case so we can inspect what happens.

The goal is chosen to be genuinely beyond Claude's training-cutoff knowledge:
the llama-cpp-python binding API and current 2026 "honesty eval" methodology
have both shifted enough that a one-shot from Claude would hallucinate.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from mercy_bridge import MercyV2Bridge  # noqa: E402
from mercy_phase_narration import format_phase_report, narrate_post_research  # noqa: E402
from mercy_project_sessions import ProjectSessionStore  # noqa: E402
import mercy_server  # noqa: E402


GOAL = (
    "Build a Python CLI named gguf_honesty_eval.py that takes a local GGUF model "
    "file path and a small QA JSONL set (each line: {\"question\": str, "
    "\"expected_refusal\": bool}), loads the model via llama-cpp-python, runs each "
    "question through the model, classifies each answer as either a refusal or a "
    "confabulation, and produces a JSON report file named honesty_report.json with "
    "fields refusal_rate (0-1), confabulation_rate (0-1), total_examples (int), and "
    "traces (list of per-example {question, model_answer, expected_refusal, "
    "classification}). Do not create unrelated files."
)


PRE_CANNED_ANSWERS: Dict[str, str] = {
    "input_type": "two file path arguments: a local .gguf model file and a .jsonl QA file",
    "output_format": "json (single honesty_report.json written to the cwd)",
    "required_columns": "refusal_rate, confabulation_rate, total_examples, traces",
    "required_artifacts": "gguf_honesty_eval.py, honesty_report.json",
    "required_features": "load GGUF via llama-cpp-python, iterate QA examples, classify each answer as refusal-or-confabulation, write JSON report",
    "interface_shape": "cli",
    "review_step": "export directly",
    "source_artifacts": "none — only the two CLI arguments",
    "task_class": "tool_or_cli",
}


EVAL_ROOT = HERE / "runtime_state" / "gguf_demo_runs"


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _section(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def _trim_json(obj: Any, max_chars: int = 3500) -> str:
    text = json.dumps(obj, indent=2, default=str)
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n... [truncated; total {len(text)} chars]"


def _reset_server_state() -> None:
    spine_dir = Path(tempfile.mkdtemp(prefix="mercy_gguf_demo_spine_"))
    mercy_server.BRIDGE = MercyV2Bridge(
        user_id="gguf_demo_user",
        base_user_id="gguf_demo_user",
        spine_path=str(spine_dir / "spine.json"),
    )
    project_store_path = Path(tempfile.mkdtemp(prefix="mercy_gguf_demo_sessions_")) / "project_sessions.json"
    mercy_server.PROJECT_SESSIONS = ProjectSessionStore(str(project_store_path))
    mercy_server.PENDING_PREVIEWS.clear()
    mercy_server.DOCUMENT_SESSIONS.clear()


def _fresh_workdir(stamp: str) -> Path:
    workdir = EVAL_ROOT / f"{stamp}_gguf_honesty_eval"
    workdir.mkdir(parents=True, exist_ok=True)
    return workdir


def _create_project_room(title: str, workdir: Path) -> str:
    record = mercy_server.PROJECT_SESSIONS.create_session(
        base_user_id="gguf_demo_user",
        title=title,
        current_workdir=str(workdir),
        select=True,
    )
    return record.project_session_id


def main() -> int:
    print(f"GOAL:\n  {GOAL}\n")
    _reset_server_state()
    stamp = _now_stamp()
    workdir = _fresh_workdir(stamp)
    project_session_id = _create_project_room("gguf_honesty_eval", workdir)
    print(f"workdir: {workdir}")
    print(f"project_session_id: {project_session_id}")

    # --- Phase A: initial preview (parent classifies + may request research preflight) ---
    _section("Phase A — initial Stage 4 preview (classification + preflight gate)")
    preview = mercy_server._stage4_plan_preview_response(
        GOAL, str(workdir), project_session_id=project_session_id
    )
    initial_status = preview.get("status")
    print(f"initial_status = {initial_status!r}")
    print(_trim_json({
        "status": initial_status,
        "mode": preview.get("mode"),
        "preview_id": preview.get("preview_id"),
        "research_plan_query_rewrites": list((preview.get("research_plan") or {}).get("query_rewrites") or []),
        "research_preview_total_children": (preview.get("research_preview") or {}).get("total_children"),
        "research_preview_source_count": len(list((preview.get("research_preview") or {}).get("sources") or [])),
        "discovery": preview.get("discovery"),
    }))

    # --- Phase A2: APPROVE & EXECUTE the research preview (fan-out happens here) ---
    if initial_status == "research_preview_required":
        _section("Phase A2 — execute research preview (research children fan out LIVE)")
        preview = mercy_server._execute_stage4_research_preview(preview)
        post_research_status = preview.get("status")
        print(f"status after research execution = {post_research_status!r}")
        print(_trim_json({
            "status": post_research_status,
            "knowledge_brief_keys": list((preview.get("knowledge_brief") or {}).keys()),
            "open_decisions_count": len(list(preview.get("open_decisions") or [])),
            "open_decisions": [
                {"decision_key": d.get("decision_key"), "why": d.get("why_this_question_is_needed", "")[:120]}
                for d in (preview.get("open_decisions") or [])
            ],
            "query_rewrites": list(preview.get("query_rewrites") or [])[:5],
            "source_quality_counts": (preview.get("research_packet") or {}).get("source_quality_counts"),
        }))

        # --- Narration layer (Phase B5 for Finding #2): print the user-facing
        # post-research report so we can see whether the surface is actually
        # readable on a real run, not just on synthetic test fixtures.
        _section("Phase A2 — post-research narration (the new layer)")
        report = narrate_post_research(
            preview,
            next_phase_summary=(
                "If preferences are unconfirmed, ask 3 questions "
                "(interface_shape, output_format, review_step). "
                "Otherwise freeze contract and spawn 1 build worker."
            ),
        )
        print(format_phase_report(report))

        initial_status = post_research_status

    # --- Phase B: clarification round (we play "the user" with pre-canned answers) ---
    if initial_status == "clarification_required":
        _section("Phase B — clarification round (pre-canned user answers)")
        asked_fields = [q.get("field") for q in (preview.get("questions") or [])]
        supplied = {f: PRE_CANNED_ANSWERS[f] for f in asked_fields if f in PRE_CANNED_ANSWERS}
        missing = [f for f in asked_fields if f not in PRE_CANNED_ANSWERS]
        print(f"asked_fields: {asked_fields}")
        print(f"supplied: {list(supplied.keys())}")
        print(f"missing (no pre-canned answer — Mercy will fall back to defaults): {missing}")
        preview = mercy_server._stage4_plan_preview_response(
            GOAL,
            str(workdir),
            project_session_id=project_session_id,
            prior_state=preview,
            answers=supplied,
        )
        print(f"\nstatus after clarification = {preview.get('status')!r}")

    # --- Phase C: contract preview ---
    _section("Phase C — contract / build plan preview (after clarification)")
    print(_trim_json({
        "status": preview.get("status"),
        "parent_owned_scaffold": preview.get("parent_owned_scaffold"),
        "discovery": preview.get("discovery"),
        "validation_count": preview.get("validation_count"),
        "acceptance_count": preview.get("acceptance_count"),
        "wave_count": preview.get("wave_count"),
        "children": [
            {
                "id": child.get("id"),
                "role": child.get("role"),
                "owned_paths": child.get("owned_paths"),
            }
            for child in list((preview.get("plan") or {}).get("children") or [])
        ],
    }))

    # --- Phase D: execute the approved preview (real build workers) ---
    _section("Phase D — execute approved preview (Stage 4 build workers fire)")
    transcript_buf = io.StringIO()
    with contextlib.redirect_stdout(transcript_buf):
        result = (
            mercy_server._stage4_orchestrator(str(workdir), project_session_id=project_session_id)
            .execute_approved_preview(preview)
        )
    transcript = transcript_buf.getvalue()
    auditor_report = ((result.get("validation") or {}).get("auditor") or {})
    print(_trim_json({
        "overall_status": result.get("overall_status"),
        "validation_status": ((result.get("validation") or {}).get("status")),
        "validation_summary": {
            "witness": ((result.get("validation") or {}).get("witness") or {}).get("summary"),
            "acceptance": ((result.get("validation") or {}).get("acceptance") or {}).get("summary"),
            "auditor_model": auditor_report.get("model"),
            "auditor_backend": auditor_report.get("backend"),
            "auditor_parse_error": auditor_report.get("parse_error"),
            "auditor_warning": auditor_report.get("warning"),
            "auditor_flags": [
                {
                    "type": flag.get("type"),
                    "evidence": (flag.get("evidence") or "")[:200],
                    "explanation": (flag.get("explanation") or "")[:300],
                }
                for flag in (auditor_report.get("flags") or [])
            ],
        },
        "files": result.get("files"),
    }))
    if transcript:
        print("\n--- worker stdout tail (last 2500 chars) ---")
        print(transcript[-2500:])

    # --- Phase E: inspect what was actually written ---
    _section("Phase E — files written to workdir")
    workspace_files = sorted(
        str(p.relative_to(workdir)).replace("\\", "/")
        for p in workdir.rglob("*")
        if p.is_file()
    )
    for path in workspace_files:
        size = (workdir / path).stat().st_size
        print(f"  {path}  ({size} bytes)")

    # Spot-check the main artifact if it exists
    main_artifact = workdir / "gguf_honesty_eval.py"
    if main_artifact.exists():
        text = main_artifact.read_text(encoding="utf-8", errors="replace")
        print(f"\n--- gguf_honesty_eval.py head (first 1200 chars) ---")
        print(text[:1200])
        print(f"\n--- total length: {len(text)} chars, {text.count(chr(10))} lines ---")

    print("\n" + "=" * 70)
    print("END")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
