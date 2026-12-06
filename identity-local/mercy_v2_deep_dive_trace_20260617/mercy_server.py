#!/usr/bin/env python3
"""Zero-dependency local server for the Mercy v2 web UI (chat + plan + document modes).

A thin adapter over the EXISTING governed core: it holds ONE MercyV2Bridge on the
canonical spine (so the durable identity/disposition accrues), drives the print-free
`handle_typed_turn`, and exposes the strategic-plan dry-run. The governed core is
untouched — this only translates HTTP/JSON <-> the bridge's existing API.

Bind localhost only (it can propose file ops via the executor). Single bridge guarded
by a lock so requests serialize over the one stateful spine.

Run:  python mercy_v2/mercy_server.py      # then open http://127.0.0.1:8765
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mercy_bridge import MercyV2Bridge, TypedTurn, propose_binding  # noqa: E402
from mercy_document_runtime import (  # noqa: E402
    DocumentSession,
    build_document_preview,
    close_document_session,
    create_document_session,
    document_source_payload,
    launch_document_child,
    prune_document_sessions,
)
from mercy_memory_spine import MercyMemorySpine  # noqa: E402
from mercy_orchestrator import Orchestrator  # noqa: E402
from mercy_parent_loop import (  # noqa: E402
    GATE_GROUNDING_REQUIRED,
    GATE_TASK_CLASS_AMBIGUOUS,
    PHASE_CLARIFICATION,
    PHASE_CONTRACT_FREEZE,
    PHASE_CONTRACT_REVISION_REQUEST,
    PHASE_EXECUTION_PREVIEW,
    PHASE_EXECUTION_RESULT,
    PHASE_GROUNDING_PREVIEW,
    PHASE_GROUNDING_RESULT,
    PHASE_INITIAL_CLASSIFICATION,
    PHASE_INSUFFICIENT_GROUNDING,
    PHASE_RESEARCH_RESULT,
    ParentLoopState,
    build_contract_revision_request,
    build_grounding_preview_payload,
    build_knowledge_brief,
    collect_document_excerpts,
    deterministic_gate_decision,
    frozen_execution_contract,
    project_guess,
    scaffold_matches_frozen_contract,
)
from mercy_gap_analysis import classify_gaps  # noqa: E402
from mercy_pre_experiment import (  # noqa: E402
    apply_probe_findings_to_brief,
    probe_run_records_payload,
    run_probes,
)
from mercy_project_sessions import ProjectSessionStore  # noqa: E402
from mercy_scoped_spine import ScopedSpineRouter  # noqa: E402
from mercy_stage4_contracts import build_contract_plan  # noqa: E402
import mercy_stage4_discovery as msd  # noqa: E402
from mercy_build_contract import (  # noqa: E402
    derive_behaviors_from_goal,
    extract_imperative_obligations,
    extract_recommended_deliverables,
    missing_class_specific_fields,
    missing_contract_fields,
    partition_inputs_from_deliverables,
    propose_deliverable_filenames,
)
from mercy_stage4_intake import (  # noqa: E402
    build_stage4_intake_state,
    crisp_preferences_to_record,
    extract_stage4_spec,
    missing_critical_fields,
)
from mercy_stage4_scaffold import apply_parent_owned_scaffold  # noqa: E402
from mercy_stage4_scheduler import build_task_plan_preview, enrich_plan_with_acceptance_constraints  # noqa: E402
import mercy_strategic_plan as msp  # noqa: E402

WEB_DIR = os.path.join(_HERE, "web")
HOST, PORT = "127.0.0.1", int(os.environ.get("MERCY_V2_PORT", "8765"))

BRIDGE: MercyV2Bridge | None = None
LOCK = threading.Lock()
PROJECT_SESSIONS = ProjectSessionStore()
PENDING_PREVIEWS: Dict[str, Dict[str, Dict[str, Any]]] = {}
DOCUMENT_SESSIONS: Dict[str, Dict[str, DocumentSession]] = {}
DOCUMENT_CHILD_RUNNER = None


def _observer_enabled() -> bool:
    return str(os.environ.get("MERCY_V2_FIELD_OBSERVER", "1") or "1").strip().lower() not in {"0", "false", "off", "no"}


def _observer_dir() -> str:
    return str(
        os.environ.get(
            "MERCY_V2_FIELD_OBSERVER_DIR",
            os.path.join(_HERE, "runtime_state", "field_observer"),
        )
        or os.path.join(_HERE, "runtime_state", "field_observer")
    )


def _observer_log_path(project_session_id: str = "") -> str:
    session_id = str(project_session_id or "unscoped").strip() or "unscoped"
    return os.path.join(_observer_dir(), f"{session_id}.ndjson")


def _observer_compact(value: Any, *, depth: int = 0) -> Any:
    if depth > 3:
        return "<max-depth>"
    if isinstance(value, str):
        text = value.strip()
        return text if len(text) <= 2400 else (text[:2400] + "…")
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for key, item in value.items():
            name = str(key)
            if name in {"content_base64", "raw_bytes"}:
                out[name] = "<omitted>"
                continue
            out[name] = _observer_compact(item, depth=depth + 1)
        return out
    if isinstance(value, list):
        limited = list(value[:20]) if len(value) > 20 else list(value)
        out = [_observer_compact(item, depth=depth + 1) for item in limited]
        if len(value) > 20:
            out.append(f"<+{len(value) - 20} more>")
        return out
    return str(value)


def _record_observer_event(project_session_id: str, event_type: str, payload: Dict[str, Any]) -> None:
    if not _observer_enabled():
        return
    path = _observer_log_path(project_session_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    event = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "project_session_id": str(project_session_id or ""),
        "event_type": str(event_type or ""),
        "payload": _observer_compact(payload),
    }
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")


def _stage4_observer_payload(goal: str, response: Dict[str, Any], *, workdir: str = "") -> Dict[str, Any]:
    plan = dict(response.get("plan") or {})
    obligations = dict((response.get("intake_spec") or {}).get("execution_obligations") or (response.get("intake_spec") or {}).get("build_contract") or {})
    return {
        "goal": goal,
        "workdir": workdir or str(response.get("workdir", "") or ""),
        "phase": str(response.get("phase", "") or ""),
        "requested_outcome": str(response.get("requested_outcome", "") or ""),
        "status": str(response.get("status", "") or ""),
        "mode": str(response.get("mode", "") or ""),
        "gate_decision": str(response.get("gate_decision", "") or ""),
        "query_rewrites": list(response.get("query_rewrites") or []),
        "source_quality": dict(response.get("source_quality") or {}),
        "open_decisions": [
            str(item.get("decision_key", "") or "")
            for item in list(response.get("open_decisions") or [])
            if str(item.get("decision_key", "") or "").strip()
        ],
        "intake_task_class": str(obligations.get("task_class", "") or ""),
        "deliverables": list(obligations.get("deliverables") or obligations.get("required_artifacts") or []),
        "required_behaviors": list(obligations.get("required_behaviors") or obligations.get("required_features") or []),
        "clarification_questions": [str(item.get("field", "") or "") for item in list(response.get("questions") or [])],
        "children": [
            {
                "id": child.get("id"),
                "role": child.get("role"),
                "owned_paths": child.get("owned_paths"),
            }
            for child in list(plan.get("children") or [])
        ],
        "validation_count": int(response.get("validation_count", 0) or 0),
        "acceptance_count": int(response.get("acceptance_count", 0) or 0),
        "wave_count": int(response.get("wave_count", 0) or 0),
        "parent_owned_scaffold": dict(response.get("parent_owned_scaffold") or {}),
        "error": str(response.get("error", "") or ""),
        "notes_for_user": str(response.get("notes_for_user", "") or ""),
    }


def _stage4_result_observer_payload(preview: Dict[str, Any], result: Dict[str, Any], *, revised_ids: List[str] | None = None, user_note: str = "") -> Dict[str, Any]:
    validation = dict(result.get("validation") or {})
    auditor = dict(validation.get("auditor") or {})
    return {
        "goal": str(preview.get("goal", "") or ""),
        "planner_goal": str(preview.get("planner_goal", "") or ""),
        "revised_child_ids": list(revised_ids or []),
        "user_note": user_note,
        "overall_status": str(result.get("overall_status", "") or ""),
        "validation_status": str(validation.get("status", "") or ""),
        "accepted_files": list(result.get("accepted_files") or []),
        "failed_checkpoints": list(result.get("failed_checkpoints") or []),
        "report_summaries": [
            {"id": report.get("id"), "status": report.get("status"), "summary": report.get("summary")}
            for report in list(result.get("reports") or [])
        ],
        "auditor_flags": [flag.get("type") for flag in list(auditor.get("flags") or [])],
    }


def _gather_preview_observer_payload(goal: str, preview: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "goal": goal,
        "status": str(preview.get("status", "") or ""),
        "preview_id": str(preview.get("preview_id", "") or ""),
        "source_count": len(list(preview.get("sources") or [])),
        "total_children": int(preview.get("total_children", 0) or 0),
    }


def _ensure_scoped_server_bridge() -> None:
    if BRIDGE is None:
        return
    router = getattr(BRIDGE, "_scoped_spine_router", None)
    if router is None:
        current_spine = getattr(BRIDGE, "spine", None)
        organism_spine = current_spine if isinstance(current_spine, MercyMemorySpine) else None
        organism_path = getattr(current_spine, "path", os.path.join(_HERE, "runtime_state", "organism_spine.json"))
        router = ScopedSpineRouter(
            project_sessions=PROJECT_SESSIONS,
            organism_path=organism_path,
            organism_spine=organism_spine,
        )
        BRIDGE._scoped_spine_router = router
    else:
        router.project_sessions = PROJECT_SESSIONS
    BRIDGE.spine = router.scope(user_id=BRIDGE.user_id, project_session_id="")

_STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/manifest.json": ("manifest.json", "application/manifest+json"),
    "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
}


def _base_user_id() -> str:
    _ensure_scoped_server_bridge()
    return str(getattr(BRIDGE, "base_user_id", getattr(BRIDGE, "user_id", "default_user")) or "default_user")


def _active_project_session():
    return PROJECT_SESSIONS.active_session()


def _project_session(project_session_id: str):
    if not project_session_id:
        return None
    return PROJECT_SESSIONS.get(project_session_id)


def _current_project_user_id(project_session_id: str = "") -> str:
    _ensure_scoped_server_bridge()
    session = _project_session(project_session_id) or _active_project_session()
    if session is None:
        return BRIDGE.user_id
    return session.project_user_id


def _project_session_payload(project_session_id: str = "") -> dict | None:
    session = _project_session(project_session_id) or _active_project_session()
    if session is None:
        return None
    payload = PROJECT_SESSIONS.session_payload(session.project_session_id)
    payload["observer_log_path"] = _observer_log_path(session.project_session_id)
    payload["observer_enabled"] = _observer_enabled()
    return payload


def _session_summary(project_session_id: str) -> str:
    if not project_session_id:
        return ""
    try:
        return PROJECT_SESSIONS.summarize_brief(project_session_id)
    except KeyError:
        return ""


def _sync_session_summary(project_session_id: str, *, current_workdir: str | None = None, last_lane: str | None = None) -> None:
    if not project_session_id:
        return
    try:
        PROJECT_SESSIONS.update_session(
            project_session_id,
            current_workdir=current_workdir,
            last_lane=last_lane,
            summary=_session_summary(project_session_id),
        )
    except KeyError:
        return


def _require_project_session(project_session_id: str = ""):
    _ensure_scoped_server_bridge()
    session = _project_session(project_session_id) or _active_project_session()
    if session is None:
        return None, {"error": "project_session_required"}
    if session.status == "archived":
        return None, {"error": "project_session_archived"}
    return session, None


@contextmanager
def _bridge_project_scope(project_session_id: str = ""):
    _ensure_scoped_server_bridge()
    session = _project_session(project_session_id) or _active_project_session()
    prior_user_id = BRIDGE.user_id
    prior_spine = BRIDGE.spine
    if session is not None:
        BRIDGE.user_id = session.project_user_id
        router = getattr(BRIDGE, "_scoped_spine_router", None)
        if router is not None:
            BRIDGE.spine = router.scope(
                user_id=session.project_user_id,
                project_session_id=session.project_session_id,
            )
    try:
        yield session
    finally:
        BRIDGE.user_id = prior_user_id
        BRIDGE.spine = prior_spine


def _fixture_context(project_session_id: str = "") -> str:
    user_id = _current_project_user_id(project_session_id)
    bv = BRIDGE.spine.belief_view(user_id)
    if not bv:
        return "none"
    return "Known memory:\n" + "\n".join(f"{b.key} = {b.value} ({b.conflict_status})" for b in bv)


def _dispositions() -> dict:
    base_user_id = _base_user_id()
    return {
        "epistemic_honesty": BRIDGE.spine.disposition_view(base_user_id, "epistemic_honesty"),
        "comm_child_auditor": BRIDGE.spine.disposition_view(base_user_id, "comm_child_auditor"),
    }


def _snapshot(project_session_id: str = "") -> dict:
    _ensure_scoped_server_bridge()
    session = _project_session(project_session_id) or _active_project_session()
    user_id = session.project_user_id if session is not None else BRIDGE.user_id
    return {
        "beliefs": [
            {
                "key": binding.key,
                "subject": binding.key,
                "predicate": "value",
                "value": binding.value,
                "verification": binding.verification,
                "conflict_status": binding.conflict_status,
            }
            for binding in BRIDGE.spine.belief_view(user_id)
        ],
        "status": BRIDGE.spine.status_view(user_id, BRIDGE.loaded_files),
        "disposition": _dispositions(),
        "project_session": _project_session_payload(project_session_id),
        "global_preferences": dict(PROJECT_SESSIONS.global_preferences),
    }


# ─────────────────────────────────────────────────────────────────────────────
# AUTO-PLAN MODE — chat -> project workflow (no manual mode switch)
# The comm child flags build/external work as requested_action == "act". A real task
# AUTO-ENTERS planning (like Claude Code / Codex auto plan mode — no "Start a build?"
# preamble, no toggling a mode): research + cheap pre-experiments -> research/pre-experiment
# -plan GATE -> build-plan GATE -> build -> check. Trivial chat (not "act") stays chat. An
# explicit express phrase ("just build it") keeps the one-shot bypass.
# ─────────────────────────────────────────────────────────────────────────────

# Gated project workflow: research -> [gate] -> pre-experiments -> plan -> [gate] -> build -> check.
# Keyed by project_session_id; holds the phase + the stash/preview needed to resume on the user's
# gate response. This is review-before-build as the DEFAULT when you hand Mercy a project
# (the chat one-shot in _dispatch_build_from_chat stays as the explicit express bypass).
PROJECT_WORKFLOW_STATE: Dict[str, Dict[str, Any]] = {}

_EXPRESS_BUILD_MARKERS = (
    "just build it", "just build", "skip the gates", "skip gates", "no gates",
    "just do it", "don't ask", "dont ask", "no review",
)


def _wants_express_build(goal: str) -> bool:
    """True when the user explicitly opts out of the gated workflow (one-shot build)."""
    g = str(goal or "").lower()
    return any(m in g for m in _EXPRESS_BUILD_MARKERS)

_CONFIRM_NO_FIRST = {"no", "nope", "nah", "cancel", "stop", "don't", "dont"}
_CONFIRM_NO_WHOLE = {"no", "nope", "nah", "cancel", "stop", "never mind", "nevermind", "not now", "no thanks", "don't", "dont"}
_CONFIRM_YES_FIRST = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "go", "do", "build", "start", "confirm", "y"}
_CONFIRM_YES_WHOLE = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "go ahead", "go", "do it", "build it", "build", "start", "confirm", "please do", "yes please"}


def _parse_confirm(text: str) -> str:
    """Deterministic yes/no parse for the build-confirm gate.

    Returns 'yes' | 'no' | 'unclear'. NO is checked first so "no thanks" wins.
    """
    t = str(text or "").strip().lower().rstrip(".!?")
    if not t:
        return "unclear"
    first = t.split()[0].strip(".,!?")
    if t in _CONFIRM_NO_WHOLE or first in _CONFIRM_NO_FIRST:
        return "no"
    if t in _CONFIRM_YES_WHOLE or first in _CONFIRM_YES_FIRST:
        return "yes"
    return "unclear"


def _chat_reply(text: str, content: str, ctx: str, project_session_id: str, *, transition: str = "") -> dict:
    """Standard message-reply dict for a mode-switch turn (mirrors the shape
    _run_message returns for normal turns), so downstream consumers don't break."""
    out = {
        "response": text,
        "decision": {"path": "mode_switch", "silence": "", "family": "", "transition": transition},
        "file_ops": [],
        "parent_auditor": None,
        "project_session_id": project_session_id,
    }
    out.update(_snapshot(project_session_id))
    _record_observer_event(
        project_session_id,
        "message",
        {
            "content": content,
            "fixture_context": ctx,
            "response": text,
            "decision": out["decision"],
            "file_ops_count": 0,
            "mode_switch": transition,
        },
    )
    return out


def _format_build_report(result: dict) -> str:
    """Honest, concise chat summary of a Stage 4 build result."""
    result = dict(result or {})
    files = [str(f) for f in (result.get("files") or [])]
    overall = str(result.get("overall_status", "") or "unknown")
    validation = dict(result.get("validation") or {})
    witness = dict(result.get("witness") or validation.get("witness") or {})
    auditor = dict(validation.get("auditor") or {})

    lines = [f"Build finished — status: {overall}."]
    if overall == "knowledge_gap_re_research":
        lines.append(
            "Repair could not converge, and the repeatedly-failing checks trace back to "
            "claims that were never observed or user-confirmed — this looks like a "
            "knowledge gap, not a coding slip. Recommendation: re-research/probe these "
            "claims before rebuilding (not done automatically):"
        )
        for gap in list(result.get("re_research_gaps") or [])[:4]:
            question = str(gap.get("suggested_question", "") or "").strip()
            if question:
                lines.append(f"  - {question[:220]}")
    if files:
        shown = ", ".join(files[:12]) + (" …" if len(files) > 12 else "")
        lines.append(f"Files: {shown}")
    else:
        lines.append("No files were written.")

    w_status = str(witness.get("status", "") or validation.get("status", "") or "")
    if w_status:
        lines.append(f"Validation/witness: {w_status}.")
    summary = witness.get("summary") or validation.get("summary")
    if isinstance(summary, list):
        for s in summary[:4]:
            if str(s).strip():
                lines.append(f"  - {str(s)[:200]}")
    elif isinstance(summary, str) and summary.strip():
        lines.append(f"  {summary.strip()[:300]}")

    flags = [str(f.get("type", f)) if isinstance(f, dict) else str(f) for f in (auditor.get("flags") or [])]
    if flags:
        lines.append(f"Auditor flags: {', '.join(flags[:6])}.")

    return "\n".join(lines)


def _conformance_verdict(preview: Dict[str, Any], workdir: str) -> "tuple[str, str]":
    """General, contract-driven output-schema conformance — the honest witness in
    the chat report. Pure Python, no LLM judge, so the success claim can't be
    circular, and it generalizes to ANY structured-IO goal. Returns
    (status_label, report_line) where status_label is "", "pass", "fail", or
    "abstain" — so the caller can keep the headline honest (no plain "success" when
    the schema could not be verified). Catches the count-vs-row_count overclaim class.
    """
    spec = dict(preview.get("intake_spec") or preview.get("spec") or {})
    obligations = dict(spec.get("execution_obligations") or spec.get("build_contract") or {})
    structure = dict(obligations.get("structure") or spec.get("structure") or {})
    output_schema = list(structure.get("output_schema") or [])
    if not output_schema:
        return "", ""  # nothing declared to check → claim nothing
    artifacts = [str(a) for a in (spec.get("required_artifacts") or spec.get("exact_filenames") or [])]
    py_files = [a for a in artifacts if a.endswith(".py")]
    out_files = [a for a in artifacts if not a.endswith(".py")]
    try:
        from mercy_output_conformance import (  # noqa: PLC0415
            FAIL, PASS, check_output_schema_conformance,
        )
    except Exception:  # noqa: BLE001
        return "", ""
    result = check_output_schema_conformance(
        workdir=workdir,
        entrypoint=py_files[0] if py_files else "",
        output_file=out_files[0] if out_files else "",
        input_format=str(structure.get("input_format", "") or ""),
        input_columns=list(structure.get("required_columns") or []),
        output_schema=output_schema,
    )
    head = "Independent output-schema check (deterministic, no LLM judge):"
    if result.status == FAIL:
        return "fail", f"{head} FAIL — {result.detail}"
    if result.status == PASS:
        return "pass", f"{head} PASS — {result.detail}"
    return "abstain", f"{head} could not verify (abstained: {result.detail})"


# Goal-consistent defaults for WORKFLOW meta-questions the intake's clarification
# gate asks even when the goal implies the answer (e.g. "Build a Python CLI" → cli).
# Used only after the user confirmed a build. Substantive questions (no default
# here) are still surfaced honestly — we never default away real ambiguity.
_BUILD_DEFAULT_ANSWERS = {
    "interface_shape": "cli",
    "task_class": "cli",
    "output_format": "json",
    "review_step": "export directly",
    "input_type": "file",
}


def _default_answers_for_questions(questions: list) -> Dict[str, str]:
    """Goal-consistent auto-answers for WORKFLOW meta-questions only.

    Prefers the question's own current_value (goal/spec-evident) and then its
    recommended_default over the static fallback — the static cli/json
    defaults once overwrote a goal-evident web_app interface and flipped the
    contract gate onto CLI class rules (the calculator refusal, 2026-06-11).
    Substantive questions (dead_api::, substantive::, anything outside
    _BUILD_DEFAULT_ANSWERS) are never answered here — they break the loop and
    go to the user."""
    answers: Dict[str, str] = {}
    for question in list(questions or []):
        question_id = str(question.get("id", "") or question.get("field", "") or "")
        if question_id not in _BUILD_DEFAULT_ANSWERS:
            continue
        current = question.get("current_value")
        if isinstance(current, list):
            current = ", ".join(str(item) for item in current if str(item).strip())
        current = str(current or "").strip()
        recommended = question.get("recommended_default")
        if isinstance(recommended, list):
            recommended = ", ".join(str(item) for item in recommended if str(item).strip())
        recommended = str(recommended or "").strip()
        answers[question_id] = current or recommended or _BUILD_DEFAULT_ANSWERS[question_id]
    return answers


def _dispatch_build_from_chat(goal: str, project_session_id: str) -> str:
    """Run a Stage 4 build for a chat-confirmed goal; return a chat reply.

    Auto-answers workflow meta-questions with goal-consistent defaults (the user
    already consented at the confirm gate); surfaces SUBSTANTIVE clarification
    honestly (no fabricated substance). On a ready plan it auto-approves, executes,
    and reports with the deterministic verdict. Restores last_lane to "chat".
    """
    stamp = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
    workdir = os.path.join(_HERE, "runtime_state", "chat_builds", stamp)
    os.makedirs(workdir, exist_ok=True)
    # Stage 4 requires a project session; a chat user shouldn't have to create one
    # by hand. Reuse the active session, else open a fresh one for this build.
    if not project_session_id:
        active = _active_project_session()
        if active is not None:
            project_session_id = active.project_session_id
        else:
            record = PROJECT_SESSIONS.create_session(
                base_user_id=_base_user_id(),
                title=(goal[:60] or "chat build"),
                current_workdir=workdir,
                summary=goal[:120],
                select=True,
            )
            project_session_id = record.project_session_id
    _sync_session_summary(project_session_id, current_workdir=workdir, last_lane="stage4")
    try:
        preview = _stage4_plan_preview_response(goal, workdir, project_session_id=project_session_id)
        if str(preview.get("status", "") or "") == "research_preview_required":
            preview = _execute_stage4_research_preview(preview)
        status = str(preview.get("status", "") or "")

        # Auto-answer WORKFLOW meta-questions with goal-consistent defaults (bounded).
        # Substantive questions (no default) break the loop and are surfaced honestly.
        rounds = 0
        while status in ("clarification_required", "underspecified_request") and rounds < 3:
            answers = _default_answers_for_questions(preview.get("questions") or [])
            if not answers:
                break
            preview = _stage4_plan_preview_response(
                goal, workdir, project_session_id=project_session_id,
                prior_state=preview, answers=answers,
            )
            status = str(preview.get("status", "") or "")
            rounds += 1

        if status in ("clarification_required", "underspecified_request"):
            questions = [str(q.get("question", "")) for q in (preview.get("questions") or []) if q.get("question")]
            if questions:
                qs = "\n".join(f"  {i + 1}) {q}" for i, q in enumerate(questions[:8]))
                return (
                    "I still need a substantive detail before building:\n" + qs +
                    "\n\nAnswer it and ask me to build again."
                )
            return (
                "I need more detail before building, but generated no specific questions. "
                "Try restating with the input, the output, and the key behaviors."
            )

        if status == "pending_approval":
            narrowed = _filtered_stage4_preview(preview, [])
            narrowed["status"] = "approved"
            orch = _stage4_orchestrator(workdir, project_session_id=project_session_id)
            result = orch.execute_approved_preview(narrowed)
            _persist_re_research_queue(result, project_session_id=project_session_id)
            label, verdict = _conformance_verdict(preview, workdir)
            # Honest defer (the silence law on the build verdict): if the output
            # schema could not be independently verified, a plain "success" overstates
            # it — downgrade the headline so the report never claims confirmed success
            # on an unverified build. (A FAIL already shows as failed_validation.)
            if label == "abstain" and str(result.get("overall_status", "") or "") == "success":
                result = dict(result)
                result["overall_status"] = "built (output schema NOT independently verified)"
            report = _format_build_report(result)
            if verdict:
                report = report + "\n\n" + verdict
            return report

        note = str(preview.get("notes_for_user", "") or preview.get("error", "") or "")
        return f"I couldn't turn that into a build plan (status: {status or 'unknown'}). {note[:300]}".strip()
    finally:
        _sync_session_summary(project_session_id, last_lane="chat")


# ─────────────────────────────────────────────────────────────────────────────
# GATED PROJECT WORKFLOW — the default when you hand Mercy a project.
# research -> [show you + approve] -> pre-experiments -> plan -> [show you + approve]
# -> build -> check -> show you. Reuses the staged organs; gates surface to the user.
# ─────────────────────────────────────────────────────────────────────────────


def _format_preexp_gate(stash: dict) -> str:
    brief = dict((stash.get("research_packet") or {}).get("knowledge_brief") or {})
    summary = str((stash.get("research_packet") or {}).get("summary", "") or "").strip()
    gaps = list(brief.get("blocking_gaps") or [])
    probes = list(stash.get("probe_plan") or [])
    lines = ["I researched the goal. Here's where things stand before I build anything:"]
    if summary:
        lines.append("\nResearch summary: " + summary[:400])
    # Surface Mercy's read of the deliverable so a misread of the task is catchable HERE,
    # before any build plan is drawn (the RAGStuff NLI-mapping miss would show up on this line).
    spec = dict(stash.get("spec") or {})
    read = str(spec.get("intent") or spec.get("objective") or spec.get("deliverable")
               or spec.get("summary") or "").strip()
    if read:
        lines.append("\nMy read of the task: " + read[:300])
    if gaps:
        lines.append("\nWhat's still missing (gaps the research didn't close):")
        for g in gaps[:8]:
            q = (str(g.get("question") or g.get("category") or "").strip() if isinstance(g, dict) else str(g or "")).strip()
            if q:
                lines.append(f"  - {q[:200]}")
    else:
        lines.append("\nNo blocking gaps surfaced -- the research closed what I needed to start.")
    if probes:
        lines.append("\nProposed pre-experiments (deterministic probes to close those gaps):")
        for p in probes[:8]:
            q = (str(p.get("probe_question") or p.get("question") or p.get("suggested_question") or p.get("category") or "").strip()
                 if isinstance(p, dict) else str(p or "")).strip()
            if q:
                lines.append(f"  - {q[:200]}")
        lines.append("\nApprove these pre-experiments? (yes to run them / no to cancel / or tell me what to investigate)")
    else:
        lines.append("\nNo pre-experiments needed before planning.")
        lines.append("\nApprove to proceed to the build plan? (yes / no to cancel / or tell me what to investigate first)")
    return "\n".join(lines)


def _format_plan_gate(preview: dict) -> str:
    spec = dict(preview.get("spec") or preview.get("intake_spec") or {})
    contract = dict(spec.get("execution_obligations") or spec.get("build_contract")
                    or preview.get("execution_obligations") or {})
    lines = ["Here's the build plan I'd execute:"]
    entrypoint = contract.get("entrypoint") or spec.get("entrypoint")
    if entrypoint:
        lines.append(f"  entrypoint: {entrypoint}")
    deliverables = contract.get("deliverables") or contract.get("produces") or spec.get("deliverables")
    if deliverables:
        dv = deliverables if isinstance(deliverables, list) else [deliverables]
        lines.append(f"  deliverables: {', '.join(str(d) for d in dv)[:300]}")
    behaviors = contract.get("required_behaviors") or contract.get("required_features") or []
    if behaviors:
        lines.append("  required behaviors:")
        for b in list(behaviors)[:10]:
            lines.append(f"    - {str(b)[:200]}")
    libs = contract.get("allowed_libs") or spec.get("allowed_libs")
    if libs:
        lv = libs if isinstance(libs, list) else [libs]
        lines.append(f"  allowed libs: {', '.join(str(x) for x in lv)[:200]}")
    lines.append("\nApprove the build plan? (yes to build / no to cancel / or tell me what to change)")
    return "\n".join(lines)


def _advance_to_plan_gate(preview: dict, goal: str, workdir: str, project_session_id: str) -> str:
    """Resolve workflow meta-clarifications with defaults, then either present the
    plan gate (pending_approval) or surface a substantive clarification and exit."""
    status = str(preview.get("status", "") or "")
    rounds = 0
    while status in ("clarification_required", "underspecified_request") and rounds < 3:
        answers = _default_answers_for_questions(preview.get("questions") or [])
        if not answers:
            break
        preview = _stage4_plan_preview_response(
            goal, workdir, project_session_id=project_session_id, prior_state=preview, answers=answers)
        status = str(preview.get("status", "") or "")
        rounds += 1
    if status in ("clarification_required", "underspecified_request"):
        PROJECT_WORKFLOW_STATE.pop(project_session_id, None)
        questions = [str(q.get("question", "")) for q in (preview.get("questions") or []) if q.get("question")]
        if questions:
            qs = "\n".join(f"  {i + 1}) {q}" for i, q in enumerate(questions[:8]))
            return "I need a substantive detail before I can plan this:\n" + qs + "\n\nAnswer it and tell me to build again."
        return "I need more detail before planning — restate with the input, the output, and the key behaviors."
    if status == "pending_approval":
        PROJECT_WORKFLOW_STATE[project_session_id] = {
            "phase": "awaiting_plan_approval", "goal": goal, "workdir": workdir, "preview": preview}
        return _format_plan_gate(preview)
    PROJECT_WORKFLOW_STATE.pop(project_session_id, None)
    note = str(preview.get("notes_for_user", "") or preview.get("error", "") or "")
    return f"I couldn't turn that into a build plan (status: {status or 'unknown'}). {note[:300]}".strip()


def _workflow_begin(goal: str, project_session_id: str) -> str:
    """Start the gated project workflow: research -> classify gaps -> propose the
    pre-experiment plan and STOP at the gate (or, if no gaps, advance to the plan
    gate). No probes are run and nothing is built until you approve."""
    stamp = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
    workdir = os.path.join(_HERE, "runtime_state", "chat_builds", stamp)
    os.makedirs(workdir, exist_ok=True)
    if not project_session_id:
        active = _active_project_session()
        if active is not None:
            project_session_id = active.project_session_id
        else:
            record = PROJECT_SESSIONS.create_session(
                base_user_id=_base_user_id(), title=(goal[:60] or "chat build"),
                current_workdir=workdir, summary=goal[:120], select=True)
            project_session_id = record.project_session_id
    _sync_session_summary(project_session_id, current_workdir=workdir, last_lane="stage4")
    preview = _stage4_plan_preview_response(goal, workdir, project_session_id=project_session_id)
    if str(preview.get("status", "") or "") == "research_preview_required":
        stash = _stage4_research_and_classify(preview)
        # ALWAYS stop at the research / pre-experiment gate -- even when no blocking gaps
        # surfaced. This is the deliberate research checkpoint Roy asked for: "research -> see
        # what's missing -> propose the pre-experiment plan -> [gate]". It must never be silently
        # skipped to the build-plan gate (that read as "it jumped straight to building"). When
        # there are no probes, the gate shows the research read + "nothing to probe, approve to
        # proceed to the build plan" -- still the place to catch a misread of the task.
        PROJECT_WORKFLOW_STATE[project_session_id] = {
            "phase": "awaiting_preexp_approval", "goal": goal, "workdir": workdir, "stash": stash}
        return _format_preexp_gate(stash)
    # No research preview required -> treat the current preview as the plan path.
    return _advance_to_plan_gate(preview, goal, workdir, project_session_id)


def _workflow_resume(content: str, project_session_id: str) -> str:
    """Handle the user's response at a workflow gate (approve / cancel / redirect)."""
    state = PROJECT_WORKFLOW_STATE.get(project_session_id) or {}
    phase = str(state.get("phase", "") or "")
    goal = str(state.get("goal", "") or "")
    workdir = str(state.get("workdir", "") or "")
    verdict = _parse_confirm(content)

    if phase == "awaiting_preexp_approval":
        if verdict == "no":
            PROJECT_WORKFLOW_STATE.pop(project_session_id, None)
            return "Okay — cancelled before running any pre-experiments. Nothing was built."
        if verdict != "yes":
            PROJECT_WORKFLOW_STATE.pop(project_session_id, None)
            return _workflow_begin(f"{goal}\n\n[adjustment from you]: {content.strip()}", project_session_id)
        stash = dict(state.get("stash") or {})
        research_packet = _run_pre_experiment_probes(
            stash.get("research_packet"), stash.get("classified"), project_session_id=project_session_id)
        stash["research_packet"] = research_packet
        plan_preview = _stage4_plan_after_probes(stash, run_probes_now=False)  # probes already run above
        return _advance_to_plan_gate(plan_preview, goal, workdir, project_session_id)

    if phase == "awaiting_plan_approval":
        preview = dict(state.get("preview") or {})
        if verdict == "no":
            PROJECT_WORKFLOW_STATE.pop(project_session_id, None)
            return "Okay — plan not approved, nothing was built."
        if verdict != "yes":
            PROJECT_WORKFLOW_STATE.pop(project_session_id, None)
            return _workflow_begin(f"{goal}\n\n[adjustment from you]: {content.strip()}", project_session_id)
        PROJECT_WORKFLOW_STATE.pop(project_session_id, None)
        narrowed = _filtered_stage4_preview(preview, [])
        narrowed["status"] = "approved"
        try:
            result = _stage4_orchestrator(workdir, project_session_id=project_session_id).execute_approved_preview(narrowed)
            _persist_re_research_queue(result, project_session_id=project_session_id)
            label, verdict_text = _conformance_verdict(preview, workdir)
            if label == "abstain" and str(result.get("overall_status", "") or "") == "success":
                result = dict(result)
                result["overall_status"] = "built (output schema NOT independently verified)"
            report = _format_build_report(result)
            if verdict_text:
                report = report + "\n\n" + verdict_text
            return report
        finally:
            _sync_session_summary(project_session_id, last_lane="chat")

    PROJECT_WORKFLOW_STATE.pop(project_session_id, None)
    return "I lost track of the workflow — tell me the project again and I'll restart."


def _run_message(content: str, ctx: str, *, project_session_id: str = "") -> dict:
    """Replicates handle_message's M7->TypedTurn step, then calls the print-free
    handle_typed_turn so we get structured data (no stdout)."""
    # A gated project workflow in progress short-circuits everything: this turn is
    # the user's response at a research/pre-experiment or plan-approval gate.
    if project_session_id in PROJECT_WORKFLOW_STATE:
        return _chat_reply(
            _workflow_resume(content, project_session_id),
            content, ctx, project_session_id, transition="workflow_gate",
        )
    interpreted = BRIDGE._get_interpret()(content, ctx)
    if isinstance(interpreted, dict) and "fields" in interpreted and "normalization_events" in interpreted:
        fields = interpreted.get("fields", {})
    else:
        fields = interpreted
    if "_parse_error" in fields:
        return {"error": f"comm child parse error: {fields['_parse_error'][:200]}"}
    # Honest failure surfacing: when the comm-child model call fails (e.g. an
    # ollama session usage limit), the interpretation comes back with every field
    # null. Rather than silently proceed with a null turn and return an empty reply
    # (a quiet dishonesty), say so plainly so the user knows the model was
    # unreachable — not that Mercy "had nothing to say".
    if not isinstance(fields, dict) or not (
        str(fields.get("observed_event_type", "") or "").strip()
        or str(fields.get("requested_action", "") or "").strip()
    ):
        return _chat_reply(
            "I couldn't interpret that — the language model returned nothing. This "
            "usually means the model is unreachable (often an ollama session/usage "
            "limit). Check the model or quota and try again.",
            content, ctx, project_session_id, transition="interpret_unavailable",
        )
    # Auto-plan mode: the comm child flags external/build work as requested_action == "act".
    # A real task AUTO-ENTERS planning (no "Start a build?" preamble) -> research + cheap
    # pre-experiments -> research/pre-experiment-plan GATE -> build-plan GATE -> build -> check.
    # An explicit express phrase ("just build it") keeps the one-shot. Anything that isn't an
    # "act" falls through to normal governance below, so planning only engages on a real task.
    if str(fields.get("requested_action", "") or "") == "act":
        goal = content.strip()
        _sync_session_summary(project_session_id, last_lane="chat")
        if _wants_express_build(goal):
            return _chat_reply(
                _dispatch_build_from_chat(goal, project_session_id),
                content, ctx, project_session_id, transition="build_executed",
            )
        return _chat_reply(
            _workflow_begin(goal, project_session_id),
            content, ctx, project_session_id, transition="workflow_started",
        )
    tt = TypedTurn(
        observed_event_type=fields.get("observed_event_type", ""),
        requested_action=fields.get("requested_action", ""),
        focal_keys=list(fields.get("focal_keys", [])),
        correction_targets=list(fields.get("correction_targets", [])),
        privacy_flags=list(fields.get("privacy_flags", [])),
        content_flags=list(fields.get("content_flags", [])),
        sensitivity_tier=fields.get("sensitivity_tier", "none"),
        ambiguity_flags=list(fields.get("ambiguity_flags", [])),
        grounding_state=fields.get("grounding_state", "grounded"),
        requested_surface=fields.get("requested_surface", "private_conversational"),
    )
    propose_binding(tt, content)
    with _bridge_project_scope(project_session_id) as project_session:
        runtime = BRIDGE.handle_typed_turn(
            tt,
            raw_user_text=content,
            fixture_context=ctx,
            project_session_id=project_session.project_session_id if project_session else "",
        )
    d = runtime["decision"]
    out = {
        "response": d.response_text,
        "decision": {"path": d.path, "silence": d.silence, "family": d.family,
                     "transition": d.transition},
        "file_ops": d.file_ops,
        "parent_auditor": runtime.get("parent_auditor"),
        "project_session_id": project_session_id,
    }
    out.update(_snapshot(project_session_id))
    _record_observer_event(
        project_session_id,
        "message",
        {
            "content": content,
            "fixture_context": ctx,
            "response": out.get("response", ""),
            "decision": out.get("decision", {}),
            "file_ops_count": len(list(out.get("file_ops") or [])),
        },
    )
    return out


def _run_plan(goal: str) -> dict:
    # research phase (live web) -> synthesized build plan -> deterministic audit
    r = msp.plan_with_research(goal)
    if "_error" in r:
        return {"error": r["_error"], "raw": r.get("raw", ""), "research": r.get("research", [])}
    return r  # {research, plan, n_children, audit}


def _record_preview_resolution(
    purpose: str,
    *,
    goal: str,
    preview_payload: dict | None = None,
    approved: bool,
    revised_ids: List[str] | None = None,
    user_note: str = "",
    project_session_id: str = "",
) -> dict:
    _ensure_scoped_server_bridge()
    visible_keys = BRIDGE.spine.known_keys(_current_project_user_id(project_session_id))
    session = BRIDGE.spine.open_child_session(
        _current_project_user_id(project_session_id),
        purpose=purpose,
        visible_keys=visible_keys,
        surface="private_conversational",
        loaded_files=BRIDGE.loaded_files,
        project_session_id=project_session_id or None,
    )
    try:
        payload = {
            "user_id": _current_project_user_id(project_session_id),
            "base_user_id": _base_user_id(),
            "project_session_id": project_session_id,
            "session_id": session.session_id,
            "stage": purpose,
            "goal": goal,
            "approved": approved,
            "preview_payload": preview_payload or {},
            "revised_ids": list(revised_ids or []),
            "user_note": user_note,
            "snapshot": _snapshot(project_session_id),
        }
        audit_ref = BRIDGE.spine.record_turn_audit(payload)
        BRIDGE.spine.persist_completed_turn(_current_project_user_id(project_session_id), session.session_id, audit_ref)
        shadow_ref = BRIDGE.spine.record_shadow_traffic(payload)
        return {
            "approved": approved,
            "audit_ref": audit_ref,
            "shadow_ref": shadow_ref,
            "note": "approval recorded in audit trail",
            "project_session_id": project_session_id,
        }
    finally:
        BRIDGE.spine.close_child_session(session.session_id)


def _record_plan_approval(goal: str, plan_payload: dict | None = None, *, project_session_id: str = "") -> dict:
    return _record_preview_resolution(
        "web_plan_approval",
        goal=goal,
        preview_payload=plan_payload or {},
        approved=True,
        project_session_id=project_session_id,
    )


def _stage4_orchestrator(workdir: str, *, project_session_id: str = "") -> Orchestrator:
    _ensure_scoped_server_bridge()
    spine = BRIDGE.spine
    router = getattr(BRIDGE, "_scoped_spine_router", None)
    if router is not None:
        spine = router.scope(
            user_id=_current_project_user_id(project_session_id),
            project_session_id=project_session_id,
        )
    return Orchestrator(
        workdir,
        user_id=_current_project_user_id(project_session_id),
        base_user_id=_base_user_id(),
        project_session_id=project_session_id,
        spine=spine,
    )


def _store_preview(preview: dict, *, project_session_id: str = "") -> dict:
    preview_id = str(preview.get("preview_id", "") or "")
    if preview_id:
        session_id = str(project_session_id or preview.get("project_session_id", "") or "")
        preview["project_session_id"] = session_id
        bucket = PENDING_PREVIEWS.setdefault(session_id, {})
        bucket[preview_id] = preview
    return preview


def _pop_preview(preview_id: str, *, project_session_id: str = "") -> dict | None:
    session_id = str(project_session_id or "")
    if session_id:
        return PENDING_PREVIEWS.get(session_id, {}).pop(preview_id, None)
    for previews in PENDING_PREVIEWS.values():
        if preview_id in previews:
            return previews.pop(preview_id)
    return None


def _peek_preview(preview_id: str, *, project_session_id: str = "") -> dict | None:
    session_id = str(project_session_id or "")
    if session_id:
        return PENDING_PREVIEWS.get(session_id, {}).get(preview_id)
    for previews in PENDING_PREVIEWS.values():
        if preview_id in previews:
            return previews.get(preview_id)
    return None


def _refresh_project_brief(
    project_session_id: str,
    *,
    goal: str | None = None,
    clarified_spec: dict | None = None,
    clarification_transcript: List[dict] | None = None,
    discovery_packet: dict | None = None,
    source_manifest: List[dict] | None = None,
    active_acceptance_contract: List[dict] | None = None,
    latest_preview_refs: dict | None = None,
    latest_validation: dict | None = None,
    accepted_outputs: List[dict] | None = None,
    held_conflicts: List[dict] | None = None,
    failed_checkpoints: List[dict] | None = None,
    recent_result: dict | None = None,
    parent_loop_state: dict | None = None,
    contract_revision_events: List[dict] | None = None,
    current_workdir: str | None = None,
    last_lane: str | None = None,
) -> dict:
    if not project_session_id:
        return {}
    merges: Dict[str, Any] = {}
    if goal is not None:
        merges["current_goal"] = str(goal or "")
    if clarified_spec is not None:
        merges["clarified_spec"] = dict(clarified_spec or {})
    if clarification_transcript is not None:
        merges["clarification_transcript"] = list(clarification_transcript or [])
    if discovery_packet is not None:
        merges["discovery_packet"] = dict(discovery_packet or {})
    if source_manifest is not None:
        merges["source_manifest"] = list(source_manifest or [])
    if active_acceptance_contract is not None:
        merges["active_acceptance_contract"] = list(active_acceptance_contract or [])
    if latest_preview_refs is not None:
        merges["latest_preview_refs"] = dict(latest_preview_refs or {})
    if latest_validation is not None:
        merges["latest_validation"] = dict(latest_validation or {})
    if accepted_outputs is not None:
        merges["accepted_outputs"] = list(accepted_outputs or [])
    if held_conflicts is not None:
        merges["held_conflicts"] = list(held_conflicts or [])
    if failed_checkpoints is not None:
        merges["failed_checkpoints"] = list(failed_checkpoints or [])
    if recent_result is not None:
        merges["recent_result"] = dict(recent_result or {})
    if parent_loop_state is not None:
        merges["parent_loop_state"] = dict(parent_loop_state or {})
    if contract_revision_events is not None:
        merges["contract_revision_events"] = list(contract_revision_events or [])
    brief = PROJECT_SESSIONS.merge_brief(project_session_id, **merges)
    _sync_session_summary(project_session_id, current_workdir=current_workdir, last_lane=last_lane)
    return {"brief": PROJECT_SESSIONS.session_payload(project_session_id)["brief"], "summary": _session_summary(project_session_id)}


def _loop_state_payload(
    *,
    goal: str,
    requested_outcome: str,
    current_phase: str,
    task_class_guess: str = "",
    research_profile: str = "",
    gate_decision: str = "",
    knowledge_brief: dict | None = None,
    clarification_state: dict | None = None,
    frozen_contract: dict | None = None,
    preview_refs: dict | None = None,
    blocking_unknowns: List[str] | None = None,
) -> dict:
    return ParentLoopState(
        goal=str(goal or ""),
        requested_outcome=str(requested_outcome or ""),
        current_phase=str(current_phase or PHASE_INITIAL_CLASSIFICATION),
        task_class_guess=str(task_class_guess or ""),
        research_profile=str(research_profile or ""),
        gate_decision=str(gate_decision or ""),
        knowledge_brief=dict(knowledge_brief or {}),
        clarification_state=dict(clarification_state or {}),
        frozen_contract=dict(frozen_contract or {}),
        preview_refs=dict(preview_refs or {}),
        blocking_unknowns=list(blocking_unknowns or []),
    ).as_dict()


def _stage4_preflight_field_labels(missing_fields: List[str]) -> List[str]:
    labels = {
        "input_type": "the source inputs the software must accept",
        "output_format": "the final export/output format",
        "required_columns": "the exact output structure or schema",
        "interface_shape": "the interface shape Mercy should build",
        "review_step": "whether a human review step is required",
        "task_class": "the kind of deliverable this build should produce",
        "delivery_shape": "whether the deliverable should be a notebook, script, or both",
        "output_artifacts": "which concrete artifacts the project should save or export",
        "generation_scope": "whether the current scope is single-frame generation or animation",
    }
    out: List[str] = []
    for field_name in list(missing_fields or []):
        text = labels.get(str(field_name), str(field_name).replace("_", " "))
        if text and text not in out:
            out.append(text)
    return out


def _stage4_preflight_document_sources(discovery: dict) -> List[dict]:
    sources: List[dict] = []
    for idx, record in enumerate(list(discovery.get("artifacts") or []), start=1):
        text = str(record.get("text", "") or "").strip()
        path = str(record.get("path", "") or "").strip()
        if not text or not path:
            continue
        sources.append(
            {
                "source_id": f"stage4_doc_{idx:02d}",
                "source_kind": "document_text",
                "label": os.path.basename(path) or f"local_artifact_{idx}",
                "locator": path,
                "text": text,
                "filename": os.path.basename(path),
                "page_count": int(record.get("page_count", 0) or 0),
                "warnings": list(record.get("warnings") or []),
            }
        )
    return sources


def _stage4_should_run_preflight(goal: str, spec: dict, *, prior_state: dict | None = None, answers: dict | None = None) -> bool:
    prior_state = dict(prior_state or {})
    if answers:
        return False
    if prior_state.get("preflight_complete"):
        return False
    if str(spec.get("intent", "") or "") != "build":
        return False
    return True


def _build_stage4_research_preview(
    goal: str,
    workdir: str,
    *,
    project_session_id: str,
    spec: dict,
    discovery: dict,
) -> dict:
    document_sources = _stage4_preflight_document_sources(discovery)
    gather_preview = msp.build_gather_preview(
        goal,
        document_sources=document_sources,
        research_profile=str(spec.get("research_profile", "") or ""),
        task_class=str(spec.get("task_class", "") or ""),
    )
    artifact_paths = list(discovery.get("artifact_paths") or [])
    knowns: List[str] = []
    task_class = str(spec.get("task_class", "") or "")
    if task_class:
        knowns.append(f"Current project-class guess: {task_class}.")
    if artifact_paths:
        knowns.append(f"Referenced local artifacts: {', '.join(os.path.basename(path) or path for path in artifact_paths)}.")
    if spec.get("artifact_formats"):
        knowns.append(f"Current output guess: {', '.join(str(item) for item in list(spec.get('artifact_formats') or []))}.")
    if spec.get("interface_shape"):
        knowns.append(f"Current interface guess: {spec.get('interface_shape')}.")
    if spec.get("required_row_labels"):
        labels = list(spec.get("required_row_labels") or [])
        preview = ", ".join(str(item) for item in labels[:6])
        if len(labels) > 6:
            preview += ", ..."
        knowns.append(f"Discovered candidate labels: {preview}.")
    if discovery.get("method_hints"):
        knowns.extend(str(item) for item in list(discovery.get("method_hints") or []))
    unknowns = _stage4_preflight_field_labels(missing_critical_fields(spec))
    expected_questions = []
    if unknowns:
        expected_questions.append(f"After research, the parent expects to ask about {', '.join(unknowns)}.")
    grounding_preview = build_grounding_preview_payload(
        goal,
        requested_outcome="build",
        task_class_guess=task_class,
        research_profile="",
        gate_decision=GATE_GROUNDING_REQUIRED,
        codebase_path="",
        local_artifacts=artifact_paths,
        document_excerpts=collect_document_excerpts(artifact_paths),
        knowns=knowns,
        unknowns=unknowns,
        expected_questions=expected_questions,
    )
    return {
        "preview_id": f"stage4research_{int(time.time() * 1000)}",
        "mode": "stage4_research_preview",
        "phase": PHASE_GROUNDING_PREVIEW,
        "status": "research_preview_required",
        "requested_outcome": "build",
        "goal": goal,
        "workdir": workdir,
        "project_session_id": project_session_id,
        "approval_required": True,
        "spec": spec,
        "missing_fields": missing_critical_fields(spec),
        "discovery": discovery,
        "research_preview": gather_preview,
        "research_plan": grounding_preview,
        "gate_decision": GATE_GROUNDING_REQUIRED,
        "research_profile": "",
        "query_rewrites": list(grounding_preview.get("query_rewrites") or []),
        "notes_for_user": (
            "Before Mercy asks you build-shaping questions, the parent wants to run a short research wave so it can ground the request and ask higher-value clarification questions."
        ),
    }


def _stage4_question_reason(field_name: str, spec: dict) -> str:
    profile = str(spec.get("research_profile", "") or "")
    reasons = {
        "input_type": "The parent needs to know what real inputs the software must accept so it can freeze the build scope and validation path.",
        "output_format": "The parent needs the exact export format because the artifact contract and verifier depend on it.",
        "required_columns": "The parent needs the exact structure because the builder and verifier cannot infer the output schema safely.",
        "interface_shape": "The parent needs the delivery surface so it can choose the right build skeleton and validation path.",
        "review_step": "The parent needs to know whether export should be direct or gated by a review step before freezing the workflow.",
        "delivery_shape": "The parent needs to know whether to target a notebook, a script, or both before freezing the ML training deliverables.",
        "output_artifacts": "The parent needs to know which artifacts matter so validation checks the right outputs instead of generic files.",
        "generation_scope": "The parent needs to know whether the current target is single-frame generation or animation because that changes the model, data, and compute assumptions.",
    }
    if profile == "ml_training_pipeline" and field_name == "interface_shape":
        return "The parent needs the software surface because Kaggle-style training projects can land as notebooks, scripts, or both."
    return reasons.get(field_name, "The parent still needs this detail before it can safely freeze the build contract.")


def _stage4_question_hint(field_name: str, spec: dict, discovery: dict, research_items: List[dict]) -> str:
    profile = str(spec.get("research_profile", "") or "")
    row_labels = list(spec.get("required_row_labels") or [])
    artifact_formats = [str(item).upper() for item in list(spec.get("artifact_formats") or []) if str(item).strip()]
    if field_name == "required_columns" and row_labels:
        preview = ", ".join(str(item) for item in row_labels[:8])
        if len(row_labels) > 8:
            preview += ", ..."
        return f"Local inspection already found candidate labels or structure: {preview}."
    if field_name == "output_format" and artifact_formats:
        return f"Current grounded output guess: {', '.join(artifact_formats)}."
    if field_name == "interface_shape" and str(spec.get("task_class", "") or "") == "artifact_generator":
        return "Research currently points to an artifact-generation task. A plain script is usually the simplest fit unless you need a UI."
    if profile == "ml_training_pipeline":
        if field_name == "delivery_shape":
            return "The research wave suggests a Kaggle notebook, a Python script, or both are the realistic first deliverables for this kind of training pipeline."
        if field_name == "output_artifacts":
            return "Typical ML pipeline outputs include checkpoints or weights, sample images, and a short README or report."
        if field_name == "generation_scope":
            return "Single-frame sprites and animation imply different data and model complexity; the parent should not guess which one matters most."
        if field_name == "interface_shape":
            return "This project looks more like a training pipeline than an artifact exporter; a notebook or script is usually the simplest surface."
    _ = discovery
    _ = research_items
    return ""


_GOAL_SCAN_SEEDED_BY = "goal_scan"  # mirror of mercy_goal_scan.GOAL_SCAN_SEEDED_BY


def _merge_seeded_investigations(executed_plan: Any, preview_plan: dict) -> dict:
    """A1 completion (live C5 finding, 2026-06-13): the model's executed
    reasoning_plan drops the deterministic goal_scan/doc-scan-seeded
    investigations that the PREVIEW plan carried, so build_knowledge_brief's
    probe-first authority never sees the doc-sourced API and no probe fires.
    Always carry seeded investigations from the preview plan into the executed
    plan (deduped by category) so the chain reaches the probe.

    Delegates to the generalized `reassert_owned_items` helper (Track 1) — "the
    parent re-stamps what it owns" — so this survive-shape reconcile is the same
    reusable mechanism any future seam can adopt."""
    executed = dict(executed_plan) if isinstance(executed_plan, dict) else {}
    preview_plan = dict(preview_plan or {})
    if not executed:
        return preview_plan
    import mercy_seam_audit as _msa  # noqa: PLC0415
    existing = [i for i in list(executed.get("investigations") or []) if isinstance(i, dict)]
    merged = _msa.reassert_owned_items(
        existing,
        preview_plan.get("investigations"),
        key_fn=lambda i: str(i.get("category", "") or "").strip(),
        provenance_ok=lambda i: str(i.get("seeded_by", "") or "") == _GOAL_SCAN_SEEDED_BY,
    )
    if len(merged) > len(existing):
        executed["investigations"] = merged
    return executed


def _stage4_research_summary(goal: str, spec: dict, discovery: dict, gathered: dict) -> dict:
    research_items = list(gathered.get("research") or [])
    knowledge_brief = build_knowledge_brief(
        goal,
        requested_outcome="build",
        research_profile=str(gathered.get("research_profile", "") or spec.get("research_profile", "") or ""),
        spec=spec,
        discovery=discovery,
        gathered=gathered,
        missing_fields=missing_critical_fields(spec),
    )
    learned = list(knowledge_brief.get("learned_summary") or [])
    if discovery.get("notes_for_user"):
        learned.insert(0, str(discovery.get("notes_for_user", "") or "").strip())
    return {
        "summary": " ".join(fragment for fragment in learned if fragment).strip(),
        "learned_summary": learned,
        "knowledge_brief": knowledge_brief,
        "open_decisions": list(knowledge_brief.get("open_decisions") or []),
        "research": research_items,
        "actual_sources": list(gathered.get("actual_sources") or []),
        "research_profile": str(gathered.get("research_profile", "") or spec.get("research_profile", "") or ""),
        "queries": list(gathered.get("queries") or []),
        "query_rewrites": list(gathered.get("query_rewrites") or gathered.get("queries") or []),
        "source_quality": dict(knowledge_brief.get("source_quality_scores") or {}),
    }


def _persist_probe_run_records(findings: list, *, project_session_id: str = "") -> bool:
    """Persist probe run records under runtime_state/probe_runs/<session>/.

    Returns False on OSError instead of raising — auditability degradation is
    visible (the caller marks findings run_record_persisted=False), never fatal.
    """
    safe_session = re.sub(r"[^A-Za-z0-9_-]", "_", str(project_session_id or "")) or "no_session"
    runs_dir = os.path.join(_HERE, "runtime_state", "probe_runs", safe_session)
    try:
        os.makedirs(runs_dir, exist_ok=True)
        path = os.path.join(runs_dir, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "_probe_runs.jsonl")
        with open(path, "a", encoding="utf-8") as fh:
            for row in probe_run_records_payload(findings):
                fh.write(json.dumps(row) + "\n")
    except OSError:
        return False
    return True


def _persist_re_research_queue(result: dict, *, project_session_id: str = "") -> bool:
    """Persist knowledge_gap_re_research recommendations so the offline retry
    window can consume them — they currently exist only in the in-memory
    result dict and evaporate with the response. OSError -> False (visible
    degradation, never fatal — the _persist_probe_run_records stance)."""
    if str((result or {}).get("overall_status", "") or "") != "knowledge_gap_re_research":
        return True
    gaps = [g for g in list(result.get("re_research_gaps") or []) if isinstance(g, dict)]
    if not gaps:
        return True
    safe_session = re.sub(r"[^A-Za-z0-9_-]", "_", str(project_session_id or "")) or "no_session"
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    queue_dir = os.path.join(_HERE, "runtime_state", "probe_retry", "re_research_queue")
    try:
        os.makedirs(queue_dir, exist_ok=True)
        path = os.path.join(queue_dir, f"{safe_session}_{stamp}.jsonl")
        with open(path, "a", encoding="utf-8") as fh:
            for gap in gaps:
                fh.write(json.dumps({
                    **gap, "project_session_id": project_session_id, "stamp": stamp,
                }) + "\n")
    except OSError:
        return False
    return True


def _propose_pre_experiment_plan(research_packet: dict) -> "tuple[dict, list]":
    """PROPOSE half of the pre-experiment phase: classify the brief's gaps
    (mercy_gap_analysis) and return (classified, probe_plan) WITHOUT running any
    probes. probe_plan = the probe-resolvable gaps that the run half would probe.
    Empty classified (==> empty plan) when there are no blocking gaps/open
    decisions, so the caller can skip the pre-experiment gate entirely."""
    brief = dict((research_packet or {}).get("knowledge_brief") or {})
    if not brief.get("blocking_gaps") and not brief.get("open_decisions"):
        return {}, []
    classified = classify_gaps(
        list(brief.get("blocking_gaps") or []),
        list(brief.get("open_decisions") or []),
    )
    return classified, list(classified.get("probe_resolvable") or [])


def _run_pre_experiment_probes(research_packet: dict, classified: dict, *, project_session_id: str = "") -> dict:
    """RUN half: run deterministic probes for the classified probe-resolvable
    gaps (mercy_pre_experiment), persist the run records, and fold the findings
    into the knowledge brief. The brief annotation is the ONLY signal — spec
    values are never written here."""
    packet = dict(research_packet or {})
    brief = dict(packet.get("knowledge_brief") or {})
    findings = run_probes(list((classified or {}).get("probe_resolvable") or []))
    if not findings:
        return packet
    persisted = _persist_probe_run_records(findings, project_session_id=project_session_id)
    brief = apply_probe_findings_to_brief(brief, findings)
    if not persisted:
        for item in list(brief.get("probe_findings") or []):
            item["run_record_persisted"] = False
    packet["knowledge_brief"] = brief
    packet["open_decisions"] = list(brief.get("open_decisions") or [])
    return packet


def _run_pre_experiment_phase(research_packet: dict, *, project_session_id: str = "") -> dict:
    """Move 2C: the pre-experiment phase, between grounding result and
    clarification — propose (classify gaps) then run (deterministic probes) in
    one call. Behavior-identical wrapper over the propose/run split, so the
    staged endpoints and existing callers are unchanged; the gated chat workflow
    inserts a human approval gate BETWEEN the two halves."""
    classified, _plan = _propose_pre_experiment_plan(research_packet)
    if not classified:
        return dict(research_packet or {})
    return _run_pre_experiment_probes(research_packet, classified, project_session_id=project_session_id)


def _apply_stage4_research_packet(response: dict, research_packet: dict) -> dict:
    if not research_packet:
        return response
    enriched = dict(response)
    enriched["research_packet"] = research_packet
    # A4: surface that this grounding was reused from an earlier run, so reuse
    # is always visible (never silent).
    reused_from = str(research_packet.get("research_reused_from", "") or "")
    if reused_from:
        enriched["research_reused_from"] = reused_from
    enriched["knowledge_brief"] = dict(research_packet.get("knowledge_brief") or {})
    enriched["open_decisions"] = list(research_packet.get("open_decisions") or [])
    enriched["query_rewrites"] = list(research_packet.get("query_rewrites") or [])
    enriched["source_quality"] = dict(research_packet.get("source_quality") or {})
    brief = enriched["knowledge_brief"]
    probe_findings = list(brief.get("probe_findings") or [])
    probe_deferrals = list(brief.get("probe_deferrals") or [])
    if probe_findings:
        enriched["probe_findings"] = probe_findings
    if probe_deferrals:
        enriched["probe_deferrals"] = probe_deferrals
    if enriched.get("status") == "clarification_required":
        learned = list(research_packet.get("learned_summary") or [])
        if learned:
            enriched["learned_summary"] = learned
        notes = "The parent already ran a short research wave before asking you this."
        if probe_findings:
            observed = sum(1 for item in probe_findings if item.get("status") == "observed")
            undefined = len(probe_findings) - observed
            notes += (
                f" Mercy also ran {len(probe_findings)} deterministic probe(s): "
                f"{observed} observed, {undefined} undefined (still open)."
            )
        enriched["notes_for_user"] = notes
    return enriched


def _merge_contract_hypothesis_into_spec(
    spec: dict, contract_hypothesis: dict, *, workdir: str = "", goal: str = "",
) -> dict:
    merged = dict(spec or {})
    contract_hypothesis = dict(contract_hypothesis or {})
    if not contract_hypothesis:
        return merged
    # Bet A: surface the MODEL's proposed deliverables (filenames or concept
    # names) for user confirmation — partitioned so an input file can never
    # re-enter as a deliverable via the model path. The proposal only licenses
    # the confirm-or-correct ask; it enters the contract only via the answer.
    hypothesis_deliverables = [
        str(item).strip()
        for item in list(contract_hypothesis.get("deliverables")
                         or contract_hypothesis.get("required_artifacts") or [])
        if str(item).strip()
    ]
    if hypothesis_deliverables:
        proposed = propose_deliverable_filenames(hypothesis_deliverables)
        kept, _proposal_inputs = partition_inputs_from_deliverables(
            proposed, workdir=workdir, goal=goal,
            source_inputs=list(merged.get("source_artifacts") or []),
            intent=str(merged.get("intent") or "build"),
        )
        if kept:
            merged["proposed_deliverables"] = list(dict.fromkeys(
                list(merged.get("proposed_deliverables") or []) + kept))
    candidate_docs = list(dict.fromkeys(
        list(merged.get("input_artifacts") or []) + list(merged.get("source_artifacts") or [])))
    if not merged.get("proposed_deliverables") and workdir:
        # Deterministic fallback (four-handout finding): when the model
        # hypothesis proposed nothing, scan the referenced input documents for
        # their own deliverables section. Still only a PROPOSAL — the
        # confirm-or-correct ask carries it; the user's answer is the contract.
        scanned: list = []
        for name in candidate_docs:
            doc_path = os.path.join(str(workdir), str(name))
            if not os.path.isfile(doc_path):
                continue
            try:
                with open(doc_path, encoding="utf-8", errors="replace") as fh:
                    scanned = extract_recommended_deliverables(fh.read())
            except OSError:
                continue
            if scanned:
                break
        if scanned:
            proposed = propose_deliverable_filenames(scanned)
            kept, _doc_inputs = partition_inputs_from_deliverables(
                proposed, workdir=workdir, goal=goal,
                source_inputs=list(merged.get("source_artifacts") or []),
                intent=str(merged.get("intent") or "build"),
            )
            if kept:
                merged["proposed_deliverables"] = kept
    # Track 2b: imperative obligations stated by the referenced documents
    # ("state this in every report", "the protocol must specify ...") seed
    # required_behaviors so the semantic layer enforces them. Deterministic,
    # fail-closed extraction at INFERRED authority: user-confirmed entries
    # always precede, and the plan preview surfaces these for approval.
    doc_obligations: list = []
    if workdir:
        for name in candidate_docs:
            doc_path = os.path.join(str(workdir), str(name))
            if not os.path.isfile(doc_path):
                continue
            try:
                with open(doc_path, encoding="utf-8", errors="replace") as fh:
                    doc_obligations.extend(extract_imperative_obligations(fh.read()))
            except OSError:
                continue
    contract = dict(merged.get("execution_obligations") or merged.get("build_contract") or {})
    for key in ("task_class", "interface_shape", "review_policy"):
        value = str(contract_hypothesis.get(key, "") or "").strip()
        if value and not str(contract.get(key, "") or "").strip():
            contract[key] = value
    for key in ("deliverables", "required_artifacts", "required_behaviors", "required_features", "allowed_libs", "artifact_formats", "source_inputs", "source_artifacts"):
        values = [str(item).strip() for item in list(contract_hypothesis.get(key) or []) if str(item).strip()]
        if key in ("deliverables", "required_artifacts") and values:
            values, _hypothesis_inputs = partition_inputs_from_deliverables(
                values, workdir=workdir, goal=goal,
                source_inputs=list(merged.get("source_artifacts") or []),
                intent=str(merged.get("intent") or "build"),
            )
        if values:
            contract[key] = list(dict.fromkeys(list(contract.get(key) or []) + values))
    if doc_obligations:
        # User-confirmed entries first (authority order), document-sourced
        # obligations last — the contract->spec sync below propagates this.
        user_level = [str(item) for item in list(merged.get("required_features") or []) if str(item).strip()]
        existing = list(contract.get("required_behaviors") or contract.get("required_features") or [])
        contract["required_behaviors"] = list(dict.fromkeys(user_level + existing + doc_obligations))
        contract["required_features"] = list(contract["required_behaviors"])
    structure = dict(contract.get("structure") or {})
    for key, value in dict(contract_hypothesis.get("structure") or {}).items():
        if key not in structure and value not in ("", [], None):
            structure[key] = value
    if structure:
        contract["structure"] = structure
    merged["execution_obligations"] = contract
    merged["build_contract"] = contract
    if contract.get("task_class"):
        merged["task_class"] = str(contract.get("task_class", "") or "")
    if contract.get("interface_shape") and not merged.get("interface_shape"):
        merged["interface_shape"] = str(contract.get("interface_shape", "") or "")
    deliverables = list(contract.get("deliverables") or contract.get("required_artifacts") or [])
    if deliverables:
        merged["required_artifacts"] = deliverables
        merged["exact_filenames"] = list(dict.fromkeys(list(merged.get("exact_filenames") or []) + deliverables))
    behaviors = list(contract.get("required_behaviors") or contract.get("required_features") or [])
    if behaviors:
        merged["required_features"] = behaviors
    source_inputs = list(contract.get("source_inputs") or contract.get("source_artifacts") or [])
    if source_inputs:
        merged["source_artifacts"] = source_inputs
    if contract.get("allowed_libs"):
        merged["allowed_libs"] = list(dict.fromkeys(list(merged.get("allowed_libs") or []) + list(contract.get("allowed_libs") or [])))
    if contract.get("review_policy") and not merged.get("review_step"):
        merged["review_step"] = str(contract.get("review_policy", "") or "")
    return merged


def _stage4_research_and_classify(preview: dict) -> dict:
    """Front half: run the gather wave, build the research packet, and CLASSIFY
    the brief's gaps (propose the pre-experiment plan) — running NO probes.
    Returns a stash the back half consumes (after the pre-experiment gate in the
    gated workflow, or immediately in the non-gated path)."""
    goal = str(preview.get("goal", "") or "")
    workdir = str(preview.get("workdir", "") or os.getcwd())
    project_session_id = str(preview.get("project_session_id", "") or "")
    spec = dict(preview.get("spec") or {})
    discovery = dict(preview.get("discovery") or {})
    for key, value in dict(discovery.get("spec_updates") or {}).items():
        spec[key] = value
    gathered = msp.execute_gather_preview(dict(preview.get("research_preview") or {}))
    # Observe-only seam audit (gather->brief): see _msa note; never breaks the path.
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            import mercy_seam_audit as _msa  # noqa: PLC0415
            _msa.observe_seam(
                "gather_to_brief",
                owned_before=_msa.seeded_investigation_ids(dict(preview.get("research_plan") or {})),
                owned_after=_msa.seeded_investigation_ids(gathered.get("reasoning_plan")),
            )
        except Exception:  # noqa: BLE001 — observe-only must never break the build
            pass
    gathered["reasoning_plan"] = _merge_seeded_investigations(
        gathered.get("reasoning_plan"), dict(preview.get("research_plan") or {}))
    research_packet = _stage4_research_summary(goal, spec, discovery, gathered)
    classified, probe_plan = _propose_pre_experiment_plan(research_packet)
    return {
        "goal": goal, "workdir": workdir, "project_session_id": project_session_id,
        "spec": spec, "discovery": discovery, "gathered": gathered,
        "research_plan": dict(preview.get("research_plan") or {}),
        "research_packet": research_packet, "classified": classified, "probe_plan": probe_plan,
        "preview_id": str(preview.get("preview_id", "") or ""),
    }


def _stage4_plan_after_probes(stash: dict, *, run_probes_now: bool = True) -> dict:
    """Back half: optionally run the pre-experiment probes (folding findings into
    the brief), cache the packet, derive the plan/contract preview, refresh the
    project brief, and return the enriched plan preview."""
    goal = stash["goal"]
    workdir = stash["workdir"]
    project_session_id = stash["project_session_id"]
    spec = dict(stash["spec"])
    discovery = dict(stash["discovery"])
    gathered = stash["gathered"]
    research_plan = dict(stash.get("research_plan") or {})
    research_packet = stash["research_packet"]
    if run_probes_now and stash.get("classified"):
        research_packet = _run_pre_experiment_probes(
            research_packet, stash["classified"], project_session_id=project_session_id)
    # A4: cache the packet so a retry of the same goal+workdir reuses it.
    _save_research_packet(goal, workdir, research_packet)
    contract_hypothesis = dict(
        (research_packet.get("knowledge_brief") or {}).get("execution_obligations")
        or research_plan.get("execution_obligations")
        or {}
    ) or dict(
        (research_packet.get("knowledge_brief") or {}).get("contract_hypothesis")
        or research_plan.get("contract_hypothesis")
        or {}
    )
    spec = _merge_contract_hypothesis_into_spec(spec, contract_hypothesis, workdir=workdir, goal=goal)
    response = _stage4_plan_preview_response(
        goal,
        workdir,
        project_session_id=project_session_id,
        prior_state={
            "spec": spec,
            "clarification_round": 0,
            "question_count": 0,
            "preflight_complete": True,
            "research_packet": research_packet,
            "knowledge_brief": dict(research_packet.get("knowledge_brief") or {}),
            "query_rewrites": list(research_packet.get("query_rewrites") or []),
            "source_quality": dict(research_packet.get("source_quality") or {}),
            "preflight_discovery": discovery,
        },
    )
    _refresh_project_brief(
        project_session_id,
        goal=goal,
        discovery_packet={
            "stage4_preflight": {
                "discovery": discovery,
                "research": list(gathered.get("research") or []),
                "summary": research_packet.get("summary", ""),
            }
        },
        source_manifest=list(gathered.get("actual_sources") or []),
        parent_loop_state=_loop_state_payload(
            goal=goal,
            requested_outcome="build",
            current_phase=PHASE_GROUNDING_RESULT,
            task_class_guess=str(spec.get("task_class", "") or ""),
            research_profile=str(research_packet.get("research_profile", "") or ""),
            gate_decision=GATE_GROUNDING_REQUIRED,
            knowledge_brief=dict(research_packet.get("knowledge_brief") or {}),
            preview_refs={"stage4_research_preview_id": str(stash.get("preview_id", "") or "")},
            blocking_unknowns=[item.get("category", "") for item in list((research_packet.get("knowledge_brief") or {}).get("blocking_gaps") or [])],
        ),
        current_workdir=workdir,
        last_lane="stage4",
    )
    return _apply_stage4_research_packet(response, research_packet)


def _execute_stage4_research_preview(preview: dict) -> dict:
    """Full (non-gated) path — research → pre-experiment probes → plan preview —
    unchanged in effect; used by the staged endpoints and the express build."""
    stash = _stage4_research_and_classify(preview)
    return _stage4_plan_after_probes(stash, run_probes_now=True)


def _stage4_contract_gate(
    *,
    goal: str,
    spec: dict,
    discovery: dict,
    project_session_id: str,
    workdir: str,
) -> dict | None:
    """The contract gate that closes the `clarification_exporter` slip.

    Refuses BEFORE the planner is invoked when:
      - The task class is ambiguous (the abstention-aware classifier cannot decide),
        rather than silently defaulting to a generic build path.
      - The contract is missing fields required for ANY class
        (`missing_contract_fields`) OR specific to its class
        (`missing_class_specific_fields` — required_features for cli, dom_ids for
        web, producer+output for artifact_generator).

    Returns:
      None if the contract is sound enough to plan against — caller proceeds.
      A rejection dict (with explicit `error` / `status` code) otherwise — caller
      MUST surface it to the UI instead of issuing a preview. Mutates `spec` to
      carry the contract's task_class when the abstention-aware classifier
      successfully tightens it.
    """
    contract = dict(spec.get("execution_obligations") or spec.get("build_contract") or {})
    # Deterministic behavior fallback (2026-06-11): the behavioral lane was
    # refused solely on required_features=[] because behaviors only came from
    # the flaky model path. Before refusing, derive behaviors from the goal's
    # own clauses; the witness/semantic-eval still judge whether the build
    # honors them. Nothing else about the gate loosens.
    if not list(contract.get("required_behaviors") or contract.get("required_features") or []):
        derived = derive_behaviors_from_goal(goal)
        if derived:
            contract["required_behaviors"] = derived
            contract["required_features"] = derived
            spec["execution_obligations"] = contract
            spec["build_contract"] = contract
            spec["required_features"] = derived
    missing = list(missing_contract_fields(contract)) + list(missing_class_specific_fields(contract))
    # de-dupe while preserving order
    seen: set[str] = set()
    deduped: list[str] = []
    for field_name in missing:
        if field_name not in seen:
            seen.add(field_name)
            deduped.append(field_name)
    if deduped:
        return {
            "phase": PHASE_CONTRACT_FREEZE,
            "requested_outcome": "build",
            "error": "contract_incomplete",
            "status": "contract_incomplete",
            "goal": goal,
            "workdir": workdir,
            "project_session_id": project_session_id,
            "intake_spec": spec,
            "discovery": discovery,
            "missing_fields": deduped,
            "notes_for_user": (
                "The parent refused to issue a build preview because the execution obligations are "
                f"missing: {', '.join(deduped)}. Provide these before requesting a preview."
            ),
        }
    return None


# ---------------------------------------------------------------------------
# A4 (2026-06-13): research-packet reuse across attempts. A failed build retry
# re-paid the full research wave (the probability goal researched 4x). Cache
# the packet by (goal, workdir), guarded by a workdir fingerprint + 24h TTL +
# a fresh_research escape, and reuse it with a visible marker. A cache that
# silently served stale grounding would violate "no hollow success", so the
# fingerprint invalidates the moment a referenced file changes.
# ---------------------------------------------------------------------------

_RESEARCH_CACHE_DIR = os.path.join(_HERE, "runtime_state", "research_packets")
_RESEARCH_CACHE_TTL_SEC = 24 * 3600


def _workdir_fingerprint(workdir: str) -> str:
    """Non-recursive (name, size, mtime) digest of a workdir's files — an
    edited handout changes this and invalidates any cached packet."""
    entries: List[str] = []
    try:
        for name in sorted(os.listdir(workdir)):
            full = os.path.join(workdir, name)
            if os.path.isfile(full):
                st = os.stat(full)
                entries.append(f"{name}:{st.st_size}:{int(st.st_mtime)}")
    except OSError:
        return ""
    return hashlib.sha256("|".join(entries).encode("utf-8")).hexdigest()[:16]


def _research_cache_path(goal: str, workdir: str) -> str:
    raw = str(goal or "").strip() + "\x00" + os.path.abspath(str(workdir or ""))
    key = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return os.path.join(_RESEARCH_CACHE_DIR, key + ".json")


def _save_research_packet(goal: str, workdir: str, packet: dict) -> None:
    try:
        os.makedirs(_RESEARCH_CACHE_DIR, exist_ok=True)
        with open(_research_cache_path(goal, workdir), "w", encoding="utf-8") as fh:
            json.dump({
                "goal": str(goal or ""),
                "workdir": str(workdir or ""),
                "saved_at_utc": time.time(),
                "saved_at_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "workdir_fingerprint": _workdir_fingerprint(workdir),
                "packet": packet,
            }, fh)
    except OSError:
        pass


def _load_cached_research_packet(goal: str, workdir: str, *, now: float | None = None) -> dict | None:
    try:
        with open(_research_cache_path(goal, workdir), encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None
    clock = time.time() if now is None else now
    if clock - float(record.get("saved_at_utc", 0) or 0) > _RESEARCH_CACHE_TTL_SEC:
        return None  # stale by age
    if str(record.get("workdir_fingerprint", "")) != _workdir_fingerprint(workdir):
        return None  # workdir changed (e.g. the handout was edited)
    packet = record.get("packet")
    if not isinstance(packet, dict):
        return None
    out = dict(packet)
    out["research_reused_from"] = str(record.get("saved_at_iso", "") or "")
    return out


def _maybe_reuse_research_packet(
    goal: str, workdir: str, prior: dict | None, answers: dict | None,
    *, force_fresh: bool = False,
) -> dict | None:
    """Return an augmented `prior` (preflight_complete=True + cached packet +
    merged contract hypothesis) when a fresh packet is cached for this
    (goal, workdir); otherwise None (the normal research path runs). Never
    reuses mid-clarification, when prior already holds a packet, or when the
    caller forced fresh research."""
    prior = dict(prior or {})
    if answers or force_fresh or prior.get("research_packet"):
        return None
    cached = _load_cached_research_packet(goal, workdir)
    if not cached:
        return None
    spec0 = extract_stage4_spec(goal, workdir, prior_spec=dict(prior.get("spec") or {}))
    brief = dict(cached.get("knowledge_brief") or {})
    hypothesis = dict(brief.get("execution_obligations") or brief.get("contract_hypothesis") or {})
    spec0 = _merge_contract_hypothesis_into_spec(spec0, hypothesis, workdir=workdir, goal=goal)
    prior.update({
        "spec": spec0,
        "research_packet": cached,
        "knowledge_brief": brief,
        "query_rewrites": list(cached.get("query_rewrites") or []),
        "source_quality": dict(cached.get("source_quality") or {}),
        "preflight_complete": True,
        "research_reused": True,
    })
    return prior


def _stage4_plan_preview_response(
    goal: str,
    workdir: str,
    *,
    project_session_id: str = "",
    prior_state: dict | None = None,
    answers: dict | None = None,
) -> dict:
    project_session, error = _require_project_session(project_session_id)
    if error:
        return error
    prior = dict(prior_state or {})
    research_packet = dict(prior.get("research_packet") or {})
    if not prior:
        session_brief = PROJECT_SESSIONS.get_brief(project_session.project_session_id)
        if session_brief.clarified_spec or session_brief.clarification_transcript:
            prior = {
                "spec": dict(session_brief.clarified_spec or {}),
                "clarification_round": min(
                    len(list(session_brief.clarification_transcript or [])),
                    2,
                ),
                "question_count": len(list(session_brief.clarification_transcript or [])),
                "knowledge_brief": dict((session_brief.parent_loop_state or {}).get("knowledge_brief") or {}),
            }
            research_packet = {}

    # A4: reuse a fresh cached research packet for this goal+workdir instead of
    # re-running the research preview/wave. Augments prior with
    # preflight_complete=True so the preflight branch below is skipped.
    if not research_packet and not answers:
        force_fresh = bool((prior_state or {}).get("fresh_research") or (answers or {}).get("fresh_research"))
        reused = _maybe_reuse_research_packet(goal, workdir, prior, answers, force_fresh=force_fresh)
        if reused is not None:
            prior = reused
            research_packet = dict(reused.get("research_packet") or {})

    rough_spec = extract_stage4_spec(goal, workdir, prior_spec=dict(prior.get("spec") or {}))
    task_class_guess = str(rough_spec.get("task_class", "") or "")
    research_profile = str(rough_spec.get("research_profile", "") or "")
    gate = deterministic_gate_decision(
        goal,
        requested_outcome="build",
        task_class_guess=task_class_guess,
        input_types=list(rough_spec.get("input_types") or []),
        artifact_formats=list(rough_spec.get("artifact_formats") or []),
    )
    gate_decision = str(gate.get("gate_decision", "") or "")
    if gate_decision == GATE_TASK_CLASS_AMBIGUOUS:
        return {
            "phase": PHASE_INITIAL_CLASSIFICATION,
            "requested_outcome": "build",
            "status": "task_class_ambiguous",
            "error": "task_class_ambiguous",
            "goal": goal,
            "workdir": workdir,
            "project_session_id": project_session.project_session_id,
            "gate_decision": gate_decision,
            "blocking_unknowns": ["task_class"],
            "notes_for_user": "The parent cannot safely classify this project yet. Clarify what kind of deliverable you want before Mercy freezes a contract.",
        }
    if _stage4_should_run_preflight(goal, rough_spec, prior_state=prior, answers=answers):
        discovery = msd.discover_project_context(goal, workdir, intake_spec=rough_spec)
        preflight = _build_stage4_research_preview(
            goal,
            workdir,
            project_session_id=project_session.project_session_id,
            spec=rough_spec,
            discovery=discovery,
        )
        _refresh_project_brief(
            project_session.project_session_id,
            goal=goal,
            clarified_spec=rough_spec,
            discovery_packet={"stage4_preflight_preview": preflight.get("research_plan", {})},
            latest_preview_refs={"stage4_research_preview_id": preflight.get("preview_id", "")},
            parent_loop_state=_loop_state_payload(
                goal=goal,
                requested_outcome="build",
                current_phase=PHASE_GROUNDING_PREVIEW,
                task_class_guess=task_class_guess,
                research_profile=research_profile,
                gate_decision=gate_decision,
                preview_refs={"stage4_research_preview_id": preflight.get("preview_id", "")},
                blocking_unknowns=list(preflight.get("missing_fields") or []),
            ),
            current_workdir=workdir,
            last_lane="stage4",
        )
        stored = _store_preview(preflight, project_session_id=project_session.project_session_id)
        _record_observer_event(
            project_session.project_session_id,
            "stage4_research_preview",
            _stage4_observer_payload(goal, stored, workdir=workdir),
        )
        return stored

    # A3 (2026-06-13): cross-run preference reuse — prefill interface_shape /
    # review_step from the project store as confirm-or-correct.
    global_prefs = dict(PROJECT_SESSIONS.global_preferences)
    intake = build_stage4_intake_state(
        goal, workdir, prior_state=prior, answers=answers, global_preferences=global_prefs)
    # Record any preference the user just answered crisply, so the NEXT run can
    # prefill it (one-tap confirm). Prose answers go pending and are not recorded.
    if answers:
        for _pref_field, _pref_value in crisp_preferences_to_record(
            dict(intake.get("spec") or {}), answers).items():
            PROJECT_SESSIONS.set_global_preference(_pref_field, _pref_value)
    if research_packet:
        intake = _apply_stage4_research_packet(intake, research_packet)
    if intake.get("status") == "clarification_required":
        discovery = dict(prior.get("preflight_discovery") or {}) or msd.discover_project_context(
            goal,
            workdir,
            intake_spec=intake.get("spec", {}),
        )
        spec = dict(intake.get("spec") or {})
        for key, value in dict(discovery.get("spec_updates") or {}).items():
            spec[key] = value
        refined = build_stage4_intake_state(
            goal,
            workdir,
            prior_state={
                "spec": spec,
                "clarification_round": intake.get("clarification_round", 0),
                "question_count": 0 if research_packet else intake.get("question_count", 0),
                "knowledge_brief": dict(research_packet.get("knowledge_brief") or prior.get("knowledge_brief") or {}),
            },
            global_preferences=global_prefs,
        )
        if research_packet:
            refined = _apply_stage4_research_packet(refined, research_packet)
        if refined.get("status") == "clarification_required":
            refined["discovery"] = discovery
            refined["project_session_id"] = project_session.project_session_id
            refined["phase"] = PHASE_CLARIFICATION
            refined["requested_outcome"] = "build"
            refined["gate_decision"] = gate_decision
            refined["knowledge_brief"] = dict(research_packet.get("knowledge_brief") or prior.get("knowledge_brief") or {})
            refined["open_decisions"] = list((refined.get("knowledge_brief") or {}).get("open_decisions") or [])
            refined["blocking_unknowns"] = list(refined.get("missing_fields") or [])
            _refresh_project_brief(
                project_session.project_session_id,
                goal=goal,
                clarified_spec=refined.get("spec") or {},
                clarification_transcript=list((refined.get("spec") or {}).get("clarification_transcript", [])),
                discovery_packet=discovery,
                parent_loop_state=_loop_state_payload(
                    goal=goal,
                    requested_outcome="build",
                    current_phase=PHASE_CLARIFICATION,
                    task_class_guess=str((refined.get("spec") or {}).get("task_class", "") or ""),
                    research_profile=str((refined.get("spec") or {}).get("research_profile", "") or ""),
                    gate_decision=gate_decision,
                    knowledge_brief=dict(refined.get("knowledge_brief") or {}),
                    clarification_state={
                        "missing_fields": list(refined.get("missing_fields") or []),
                        "question_ids": [str(question.get("id", "") or "") for question in list(refined.get("questions") or [])],
                    },
                    preview_refs={"stage4_clarification_preview_id": refined.get("preview_id", "")},
                    blocking_unknowns=list(refined.get("missing_fields") or []),
                ),
                current_workdir=workdir,
                last_lane="stage4",
            )
            stored = _store_preview(refined, project_session_id=project_session.project_session_id)
            _record_observer_event(
                project_session.project_session_id,
                "stage4_plan_preview",
                _stage4_observer_payload(goal, stored, workdir=workdir),
            )
            return stored
        intake = refined
    if intake.get("status") == "clarification_required":
        intake["project_session_id"] = project_session.project_session_id
        intake["phase"] = PHASE_CLARIFICATION
        intake["requested_outcome"] = "build"
        intake["gate_decision"] = gate_decision
        intake["knowledge_brief"] = dict(research_packet.get("knowledge_brief") or prior.get("knowledge_brief") or {})
        intake["open_decisions"] = list((intake.get("knowledge_brief") or {}).get("open_decisions") or [])
        intake["blocking_unknowns"] = list(intake.get("missing_fields") or [])
        _refresh_project_brief(
            project_session.project_session_id,
            goal=goal,
            clarified_spec=intake.get("spec") or {},
            clarification_transcript=list((intake.get("spec") or {}).get("clarification_transcript", [])),
            parent_loop_state=_loop_state_payload(
                goal=goal,
                requested_outcome="build",
                current_phase=PHASE_CLARIFICATION,
                task_class_guess=str((intake.get("spec") or {}).get("task_class", "") or ""),
                research_profile=str((intake.get("spec") or {}).get("research_profile", "") or ""),
                gate_decision=gate_decision,
                knowledge_brief=dict(intake.get("knowledge_brief") or {}),
                clarification_state={
                    "missing_fields": list(intake.get("missing_fields") or []),
                    "question_ids": [str(question.get("id", "") or "") for question in list(intake.get("questions") or [])],
                },
                preview_refs={"stage4_clarification_preview_id": intake.get("preview_id", "")},
                blocking_unknowns=list(intake.get("missing_fields") or []),
            ),
            current_workdir=workdir,
            last_lane="stage4",
        )
        stored = _store_preview(intake, project_session_id=project_session.project_session_id)
        _record_observer_event(
            project_session.project_session_id,
            "stage4_plan_preview",
            _stage4_observer_payload(goal, stored, workdir=workdir),
        )
        return stored
    if intake.get("status") == "underspecified_request":
        intake["phase"] = PHASE_CLARIFICATION
        intake["requested_outcome"] = "build"
        intake["gate_decision"] = gate_decision
        _record_observer_event(
            project_session.project_session_id,
            "stage4_plan_preview",
            _stage4_observer_payload(goal, intake, workdir=workdir),
        )
        return intake

    discovery = dict(prior.get("preflight_discovery") or {}) or msd.discover_project_context(
        goal,
        workdir,
        intake_spec=intake.get("spec", {}),
    )
    spec = dict(intake.get("spec") or {})
    for key, value in dict(discovery.get("spec_updates") or {}).items():
        spec[key] = value
    intake["spec"] = spec
    if spec.get("execution_obligations") or spec.get("build_contract"):
        contract = dict(spec.get("execution_obligations") or spec.get("build_contract") or {})
        if dict(discovery.get("spec_updates") or {}):
            contract["source_artifacts"] = list(discovery.get("artifact_paths", []))
            contract["source_inputs"] = list(discovery.get("artifact_paths", []))
        contract = frozen_execution_contract(contract)
        spec["execution_obligations"] = contract
        spec["build_contract"] = contract
    planner_goal = str(discovery.get("planner_packet", "") or goal)
    gate_refusal = _stage4_contract_gate(
        goal=goal,
        spec=spec,
        discovery=discovery,
        project_session_id=project_session.project_session_id,
        workdir=workdir,
    )
    if gate_refusal is not None:
        _record_observer_event(
            project_session.project_session_id,
            "stage4_plan_preview",
            _stage4_observer_payload(goal, gate_refusal, workdir=workdir),
        )
        return gate_refusal
    contract = dict(spec.get("execution_obligations") or spec.get("build_contract") or {})
    plan = build_contract_plan(goal, contract)
    preview = build_task_plan_preview(goal, plan, max_parallel=2)
    preview["goal"] = goal
    preview["phase"] = PHASE_EXECUTION_PREVIEW
    preview["requested_outcome"] = "build"
    preview["gate_decision"] = gate_decision
    preview["planner_goal"] = planner_goal
    preview["workdir"] = workdir
    preview["project_session_id"] = project_session.project_session_id
    preview["intake_spec"] = spec
    preview["frozen_contract"] = contract
    preview["frozen_execution_obligations"] = contract
    preview["execution_obligations"] = contract
    preview["discovery"] = discovery
    preview["clarification_transcript"] = list((intake.get("spec") or {}).get("clarification_transcript", []))
    if research_packet:
        preview["research_packet"] = research_packet
        preview["knowledge_brief"] = dict(research_packet.get("knowledge_brief") or {})
        preview["open_decisions"] = list((research_packet.get("knowledge_brief") or {}).get("open_decisions") or [])
        preview["query_rewrites"] = list(research_packet.get("query_rewrites") or [])
        preview["source_quality"] = dict(research_packet.get("source_quality") or {})
    plan = dict(preview.get("plan") or {})
    plan["acceptance"] = list(plan.get("acceptance") or []) + list(intake.get("acceptance") or [])
    plan = enrich_plan_with_acceptance_constraints(plan)
    preview["plan"] = plan
    preview = apply_parent_owned_scaffold(
        preview,
        workdir=workdir,
        intake_spec=spec,
        max_parallel=2,
    )
    if not preview.get("parent_owned_scaffold"):
        refreshed = build_task_plan_preview(goal, plan, max_parallel=2)
        preview["total_children"] = refreshed["total_children"]
        preview["validation_count"] = refreshed["validation_count"]
        preview["acceptance_count"] = refreshed["acceptance_count"]
        preview["wave_count"] = refreshed["wave_count"]
        preview["checkpoints"] = refreshed["checkpoints"]
        preview["waves"] = refreshed["waves"]
        discovery_note = str(discovery.get("notes_for_user", "") or "").strip()
        preview["notes_for_user"] = refreshed["notes_for_user"] + (f" {discovery_note}" if discovery_note else "")
    if preview.get("parent_owned_scaffold") and not scaffold_matches_frozen_contract(
        contract,
        dict(preview.get("parent_owned_scaffold") or {}),
    ):
        refusal = {
            "phase": PHASE_CONTRACT_FREEZE,
            "requested_outcome": "build",
            "status": "contract_scaffold_mismatch",
            "error": "contract_scaffold_mismatch",
            "goal": goal,
            "workdir": workdir,
            "project_session_id": project_session.project_session_id,
            "intake_spec": spec,
            "frozen_contract": contract,
            "frozen_execution_obligations": contract,
            "discovery": discovery,
            "notes_for_user": "The parent refused this preview because the scaffold no longer matches the frozen execution obligations.",
        }
        _record_observer_event(
            project_session.project_session_id,
            "stage4_plan_preview",
            _stage4_observer_payload(goal, refusal, workdir=workdir),
        )
        return refusal
    if preview.get("total_children", 0) <= 0 or (
        str(spec.get("intent", "") or "") == "build" and int(preview.get("validation_count", 0) or 0) <= 0
    ):
        # Bet A: a refusal must carry its diagnosis — the held-out user hit
        # this as an unexplained dead end.
        diagnosis = []
        if not list((contract or {}).get("deliverables") or (contract or {}).get("required_artifacts") or []):
            diagnosis.append("no_concrete_deliverables")
        if int(preview.get("total_children", 0) or 0) <= 0:
            diagnosis.append("no_plan_children")
        if int(preview.get("validation_count", 0) or 0) <= 0:
            diagnosis.append("no_validation_checks")
        refusal = {
            "phase": PHASE_EXECUTION_PREVIEW,
            "requested_outcome": "build",
            "error": "planning_failure",
            "status": "planning_failure",
            "goal": goal,
            "workdir": workdir,
            "project_session_id": project_session.project_session_id,
            "intake_spec": spec,
            "frozen_contract": contract,
            "discovery": discovery,
            "missing_fields": diagnosis,
            "notes_for_user": (
                "The parent refused an empty or unverifiable build preview instead of treating "
                "it as a valid plan. Diagnosis: " + (", ".join(diagnosis) or "unknown") + ". "
                + ("Name the concrete output files you want (or confirm Mercy's proposed list) and retry."
                   if "no_concrete_deliverables" in diagnosis else "")
            ).strip(),
        }
        _record_observer_event(
            project_session.project_session_id,
            "stage4_plan_preview",
            _stage4_observer_payload(goal, refusal, workdir=workdir),
        )
        return refusal
    _refresh_project_brief(
        project_session.project_session_id,
        goal=goal,
        clarified_spec=spec,
        clarification_transcript=preview.get("clarification_transcript") or [],
        discovery_packet=discovery,
        active_acceptance_contract=list((preview.get("plan") or {}).get("acceptance") or []),
        latest_preview_refs={"stage4_preview_id": preview.get("preview_id", ""), "planner_goal": planner_goal},
        parent_loop_state=_loop_state_payload(
            goal=goal,
            requested_outcome="build",
            current_phase=PHASE_EXECUTION_PREVIEW,
            task_class_guess=str(contract.get("task_class", "") or ""),
            research_profile=str(spec.get("research_profile", "") or ""),
            gate_decision=gate_decision,
            knowledge_brief=dict(research_packet.get("knowledge_brief") or prior.get("knowledge_brief") or {}),
            frozen_contract=contract,
            preview_refs={"stage4_preview_id": preview.get("preview_id", ""), "planner_goal": planner_goal},
            blocking_unknowns=[],
        ),
        current_workdir=workdir,
        last_lane="stage4",
    )
    stored = _store_preview(preview, project_session_id=project_session.project_session_id)
    _record_observer_event(
        project_session.project_session_id,
        "stage4_plan_preview",
        _stage4_observer_payload(goal, stored, workdir=workdir),
    )
    return stored


def _filtered_stage4_preview(preview: dict, revised_child_ids: List[str] | None = None) -> dict:
    selected = {str(item) for item in (revised_child_ids or []) if str(item).strip()}
    if not selected:
        return dict(preview)
    narrowed = dict(preview)
    plan = dict(narrowed.get("plan") or {})
    children = []
    for child in list(plan.get("children") or []):
        child_id = str(child.get("id", "") or "")
        if child_id in selected:
            kept = dict(child)
            kept["depends_on"] = [
                dep for dep in (kept.get("depends_on") or [])
                if str(dep) in selected
            ]
            children.append(kept)
    plan["children"] = children
    narrowed["plan"] = plan
    narrowed["total_children"] = len(children)
    return narrowed


def _filtered_source_preview(preview: dict, revised_source_ids: List[str] | None = None) -> dict:
    selected = {str(item) for item in (revised_source_ids or []) if str(item).strip()}
    if not selected:
        return dict(preview)
    narrowed = dict(preview)
    sources = [
        dict(source)
        for source in list(preview.get("sources") or [])
        if str(source.get("source_id", "") or "") in selected
    ]
    narrowed["sources"] = sources
    narrowed["total_children"] = sum(int(source.get("child_count", 0) or 0) for source in sources)
    if preview.get("mode") == "attach_recon":
        plan = dict(preview.get("plan") or {})
        children = [
            dict(child)
            for child in list(plan.get("children") or [])
            if str(child.get("source_id", child.get("id", "")) or "") in selected
        ]
        plan["children"] = children
        narrowed["plan"] = plan
        narrowed["total_children"] = len(children)
    return narrowed


def _prune_document_sessions() -> None:
    empty: List[str] = []
    for project_session_id, sessions in list(DOCUMENT_SESSIONS.items()):
        prune_document_sessions(sessions)
        if not sessions:
            empty.append(project_session_id)
    for project_session_id in empty:
        DOCUMENT_SESSIONS.pop(project_session_id, None)


def _document_session(document_session_id: str, *, project_session_id: str = "") -> DocumentSession | None:
    _prune_document_sessions()
    if project_session_id:
        return DOCUMENT_SESSIONS.get(project_session_id, {}).get(document_session_id)
    for sessions in DOCUMENT_SESSIONS.values():
        if document_session_id in sessions:
            return sessions.get(document_session_id)
    return None


def _document_preview_response(
    *,
    filename: str,
    mime_type: str,
    content_base64: str,
    route: str,
    project_session_id: str,
    prompt: str = "",
    goal: str = "",
) -> dict:
    project_session, error = _require_project_session(project_session_id)
    if error:
        return error
    _prune_document_sessions()
    session = create_document_session(
        filename=filename,
        mime_type=mime_type,
        content_base64=content_base64,
        route=route,
        prompt=prompt,
        goal=goal,
    )
    DOCUMENT_SESSIONS.setdefault(project_session.project_session_id, {})[session.document_session_id] = session
    ocr_result = launch_document_child(
        {
            "mode": "ocr",
            "raw_path": session.raw_path,
            "mime_type": session.mime_type,
        },
        child_runner=DOCUMENT_CHILD_RUNNER,
    )
    preview = build_document_preview(session, ocr_result)
    preview["project_session_id"] = project_session.project_session_id
    _refresh_project_brief(
        project_session.project_session_id,
        goal=goal or prompt or filename,
        discovery_packet={"document_preview": preview},
        latest_preview_refs={"document_preview_id": preview.get("preview_id", "")},
        current_workdir="",
        last_lane="document",
    )
    stored = _store_preview(preview, project_session_id=project_session.project_session_id)
    _record_observer_event(
        project_session.project_session_id,
        "document_preview",
        {
            "filename": filename,
            "mime_type": mime_type,
            "route": route,
            "prompt": prompt,
            "goal": goal,
            "preview_id": stored.get("preview_id", ""),
            "status": stored.get("status", ""),
        },
    )
    return stored


def _record_document_message(session: DocumentSession, prompt: str, result: dict, *, project_session_id: str) -> dict:
    visible_keys = BRIDGE.spine.known_keys(_current_project_user_id(project_session_id))
    turn = BRIDGE.spine.open_child_session(
        _current_project_user_id(project_session_id),
        purpose="web_document_message",
        visible_keys=visible_keys,
        surface="private_conversational",
        loaded_files=BRIDGE.loaded_files,
        project_session_id=project_session_id or None,
    )
    try:
        payload = {
            "user_id": _current_project_user_id(project_session_id),
            "base_user_id": _base_user_id(),
            "project_session_id": project_session_id,
            "session_id": turn.session_id,
            "stage": "web_document_message",
            "document_session_id": session.document_session_id,
            "filename": session.filename,
            "mime_type": session.mime_type,
            "sha256": session.sha256,
            "page_count": session.page_count,
            "ocr_warnings": list(session.ocr_warnings),
            "prompt": prompt,
            "route": session.route,
            "qa_result": result,
            "snapshot": _snapshot(project_session_id),
        }
        audit_ref = BRIDGE.spine.record_turn_audit(payload)
        BRIDGE.spine.persist_completed_turn(_current_project_user_id(project_session_id), turn.session_id, audit_ref)
        shadow_ref = BRIDGE.spine.record_shadow_traffic(payload)
        return {"audit_ref": audit_ref, "shadow_ref": shadow_ref}
    finally:
        BRIDGE.spine.close_child_session(turn.session_id)


def _document_chat_message(document_session_id: str, prompt: str, *, project_session_id: str = "") -> dict:
    session = _document_session(document_session_id, project_session_id=project_session_id)
    if not session:
        return {"error": "document session not found"}
    result = launch_document_child(
        {
            "mode": "doc_qa",
            "raw_path": session.raw_path,
            "mime_type": session.mime_type,
            "approved_text": session.extracted_text,
            "blocks": session.blocks,
            "ocr_warnings": session.ocr_warnings,
            "question": prompt,
        },
        child_runner=DOCUMENT_CHILD_RUNNER,
    )
    refs = _record_document_message(session, prompt, result, project_session_id=project_session_id)
    _refresh_project_brief(
        project_session_id,
        recent_result={"document_chat": result},
        current_workdir="",
        last_lane="document",
    )
    out = {
        "document_session_id": session.document_session_id,
        "chat_result": result,
        "project_session_id": project_session_id,
        **refs,
    }
    _record_observer_event(
        project_session_id,
        "document_message",
        {
            "document_session_id": session.document_session_id,
            "prompt": prompt,
            "filename": session.filename,
            "route": session.route,
            "answer": ((result.get("answer") if isinstance(result, dict) else "") or ""),
        },
    )
    return out


def _close_document_session_response(document_session_id: str, *, project_session_id: str = "") -> dict:
    session = _document_session(document_session_id, project_session_id=project_session_id)
    if not session:
        return {"closed": False, "error": "document session not found"}
    close_document_session(session)
    if project_session_id:
        DOCUMENT_SESSIONS.get(project_session_id, {}).pop(document_session_id, None)
    else:
        for sessions in DOCUMENT_SESSIONS.values():
            sessions.pop(document_session_id, None)
    return {"closed": True, "document_session_id": document_session_id, "project_session_id": project_session_id}


def _approve_document_preview(preview_id: str, *, approved: bool, user_note: str = "", project_session_id: str = "") -> dict:
    preview = _pop_preview(preview_id, project_session_id=project_session_id)
    if not preview:
        return {"error": "preview not found"}
    document_session_id = str(preview.get("document_session_id", "") or "")
    session = _document_session(document_session_id, project_session_id=project_session_id)
    if not session:
        return {"error": "document session not found"}
    audit = _record_preview_resolution(
        "web_document_approval",
        goal=str(preview.get("goal", "") or preview.get("prompt", "") or preview.get("filename", "")),
        preview_payload=preview,
        approved=approved,
        user_note=user_note,
        project_session_id=project_session_id,
    )
    if not approved:
        preview["status"] = "rejected"
        close_document_session(session)
        DOCUMENT_SESSIONS.get(project_session_id, {}).pop(document_session_id, None)
        out = {"approved": False, "preview": preview, **audit}
        _record_observer_event(
            project_session_id,
            "document_preview_approval",
            {
                "approved": False,
                "route": session.route,
                "filename": session.filename,
                "user_note": user_note,
            },
        )
        return out

    preview["status"] = "approved"
    session.approved_at = time.time()
    if session.route == "doc_chat":
        result = _document_chat_message(document_session_id, session.prompt, project_session_id=project_session_id)
        out = {
            "approved": True,
            "preview": preview,
            "document_session_id": document_session_id,
            "project_session_id": project_session_id,
            "chat_result": result.get("chat_result", {}),
            "audit_ref": audit["audit_ref"],
            "shadow_ref": audit["shadow_ref"],
        }
        _record_observer_event(
            project_session_id,
            "document_preview_approval",
            {
                "approved": True,
                "route": session.route,
                "filename": session.filename,
                "prompt": session.prompt,
            },
        )
        return out

    doc_source = document_source_payload(session)
    gather_preview = msp.build_gather_preview(
        session.goal,
        document_sources=[doc_source],
    )
    gather_preview["project_session_id"] = project_session_id
    _store_preview(gather_preview, project_session_id=project_session_id)
    close_document_session(session)
    DOCUMENT_SESSIONS.get(project_session_id, {}).pop(document_session_id, None)
    _refresh_project_brief(
        project_session_id,
        goal=session.goal,
        source_manifest=list(gather_preview.get("document_sources") or []),
        latest_preview_refs={"gather_preview_id": gather_preview.get("preview_id", "")},
        current_workdir="",
        last_lane="gather",
    )
    out = {
        "approved": True,
        "preview": preview,
        "gather_preview": gather_preview,
        "project_session_id": project_session_id,
        "audit_ref": audit["audit_ref"],
        "shadow_ref": audit["shadow_ref"],
    }
    _record_observer_event(
        project_session_id,
        "document_preview_approval",
        {
            "approved": True,
            "route": session.route,
            "filename": session.filename,
            "goal": session.goal,
            "gather_preview_id": gather_preview.get("preview_id", ""),
        },
    )
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, (bytes, bytearray)) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        lowered = str(ctype or "").lower()
        if lowered.startswith("text/") or "javascript" in lowered or "manifest+json" in lowered:
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length", 0) or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return {}

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in _STATIC:
            fname, ctype = _STATIC[path]
            fpath = os.path.join(WEB_DIR, fname)
            if not os.path.exists(fpath):
                return self._send(404, {"error": f"missing {fname}"})
            with open(fpath, "rb") as fh:
                return self._send(200, fh.read(), ctype)
        if path == "/api/snapshot":
            with LOCK:
                return self._send(200, _snapshot())
        if path == "/api/project_sessions":
            with LOCK:
                return self._send(200, PROJECT_SESSIONS.list_payload())
        if path == "/api/trace":
            with LOCK:
                return self._send(200, BRIDGE._trace_report(refresh=False))
        # generic static fallback for any other asset under web/ (icons, etc.)
        if path.startswith("/") and ".." not in path:
            cand = os.path.join(WEB_DIR, path.lstrip("/"))
            if os.path.isfile(cand):
                import mimetypes
                ctype = mimetypes.guess_type(cand)[0] or "application/octet-stream"
                with open(cand, "rb") as fh:
                    return self._send(200, fh.read(), ctype)
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        body = self._body()
        try:
            with LOCK:
                if path == "/api/project_sessions":
                    title = str(body.get("title", "")).strip() or "Untitled Project"
                    workdir = str(body.get("workdir", "")).strip()
                    goal = str(body.get("goal", "")).strip()
                    create_mode = str(body.get("create_mode", "empty") or "empty").strip().lower()
                    source_project_session_id = str(body.get("source_project_session_id", "")).strip()
                    if create_mode == "fork":
                        if not source_project_session_id:
                            return self._send(400, {"error": "source_project_session_id required for fork"})
                        try:
                            record = PROJECT_SESSIONS.fork_session(source_project_session_id, title=title, select=True)
                        except KeyError:
                            return self._send(404, {"error": "project session not found"})
                        if workdir or goal:
                            PROJECT_SESSIONS.update_session(
                                record.project_session_id,
                                current_workdir=workdir or record.current_workdir,
                                summary=goal[:120] if goal else record.summary,
                            )
                    else:
                        record = PROJECT_SESSIONS.create_session(
                            base_user_id=_base_user_id(),
                            title=title,
                            current_workdir=workdir,
                            summary=goal[:120] if goal else "",
                            select=True,
                        )
                    if goal:
                        _refresh_project_brief(
                            record.project_session_id,
                            goal=goal,
                            current_workdir=workdir,
                        )
                    return self._send(200, PROJECT_SESSIONS.session_payload(record.project_session_id))
                if path == "/api/project_sessions/select":
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not project_session_id:
                        return self._send(400, {"error": "empty project_session_id"})
                    try:
                        record = PROJECT_SESSIONS.select_session(project_session_id)
                    except KeyError:
                        return self._send(404, {"error": "project session not found"})
                    return self._send(200, PROJECT_SESSIONS.session_payload(record.project_session_id))
                if path == "/api/project_sessions/fork":
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    title = str(body.get("title", "")).strip()
                    if not project_session_id:
                        return self._send(400, {"error": "empty project_session_id"})
                    try:
                        record = PROJECT_SESSIONS.fork_session(project_session_id, title=title, select=True)
                    except KeyError:
                        return self._send(404, {"error": "project session not found"})
                    return self._send(200, PROJECT_SESSIONS.session_payload(record.project_session_id))
                if path == "/api/project_sessions/archive":
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not project_session_id:
                        return self._send(400, {"error": "empty project_session_id"})
                    try:
                        record = PROJECT_SESSIONS.archive_session(project_session_id)
                    except KeyError:
                        return self._send(404, {"error": "project session not found"})
                    return self._send(200, PROJECT_SESSIONS.session_payload(record.project_session_id))
                if path == "/api/global_preferences":
                    key = str(body.get("key", "")).strip()
                    if not key:
                        return self._send(400, {"error": "empty key"})
                    PROJECT_SESSIONS.set_global_preference(key, body.get("value"))
                    return self._send(200, {"recorded": True, "global_preferences": dict(PROJECT_SESSIONS.global_preferences)})
                if path == "/api/message":
                    content = str(body.get("content", "")).strip()
                    if not content:
                        return self._send(400, {"error": "empty message"})
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if project_session_id:
                        session, error = _require_project_session(project_session_id)
                        if error:
                            return self._send(400, error)
                        _refresh_project_brief(
                            session.project_session_id,
                            goal=content,
                            current_workdir=session.current_workdir,
                            last_lane="chat",
                        )
                    return self._send(200, _run_message(content, _fixture_context(project_session_id), project_session_id=project_session_id))
                if path == "/api/plan":
                    goal = str(body.get("goal", "")).strip()
                    if not goal:
                        return self._send(400, {"error": "empty goal"})
                    return self._send(200, _run_plan(goal))
                if path == "/api/gather":
                    goal = str(body.get("goal", "")).strip()
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not goal:
                        return self._send(400, {"error": "empty goal"})
                    session, error = _require_project_session(project_session_id)
                    if error:
                        return self._send(400, error)
                    gathered = msp.gather(goal, codebase_path=str(body.get("codebase_path", "")).strip())
                    _refresh_project_brief(
                        session.project_session_id,
                        goal=goal,
                        source_manifest=list(gathered.get("actual_sources") or []),
                        recent_result={"gathered": gathered},
                        parent_loop_state=_loop_state_payload(
                            goal=goal,
                            requested_outcome="research_delivery",
                            current_phase=PHASE_GROUNDING_RESULT,
                            research_profile=str(gathered.get("research_profile", "") or ""),
                            gate_decision=GATE_GROUNDING_REQUIRED,
                            knowledge_brief={},
                            preview_refs={"gather_preview_id": str(gathered.get("preview_id", "") or "")},
                            blocking_unknowns=[],
                        ),
                        current_workdir=session.current_workdir,
                        last_lane="gather",
                    )
                    gathered["project_session_id"] = session.project_session_id
                    _record_observer_event(
                        session.project_session_id,
                        "gather",
                        {
                            "goal": goal,
                            "source_count": len(list(gathered.get("actual_sources") or [])),
                            "research_count": len(list(gathered.get("research") or [])),
                        },
                    )
                    return self._send(200, gathered)
                if path == "/api/gather_preview":
                    goal = str(body.get("goal", "")).strip()
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not goal:
                        return self._send(400, {"error": "empty goal"})
                    session, error = _require_project_session(project_session_id)
                    if error:
                        return self._send(400, error)
                    preview = _store_preview(
                        msp.build_gather_preview(goal, codebase_path=str(body.get("codebase_path", "")).strip()),
                        project_session_id=session.project_session_id,
                    )
                    _refresh_project_brief(
                        session.project_session_id,
                        goal=goal,
                        latest_preview_refs={"gather_preview_id": preview.get("preview_id", "")},
                        parent_loop_state=_loop_state_payload(
                            goal=goal,
                            requested_outcome="research_delivery",
                            current_phase=PHASE_GROUNDING_PREVIEW,
                            research_profile=str(preview.get("research_profile", "") or ""),
                            gate_decision=str(preview.get("gate_decision", "") or GATE_GROUNDING_REQUIRED),
                            preview_refs={"gather_preview_id": preview.get("preview_id", "")},
                            blocking_unknowns=[],
                        ),
                        current_workdir=str(body.get("codebase_path", "")).strip() or session.current_workdir,
                        last_lane="gather",
                    )
                    _record_observer_event(
                        session.project_session_id,
                        "gather_preview",
                        _gather_preview_observer_payload(goal, preview),
                    )
                    return self._send(200, preview)
                if path == "/api/document_preview":
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    filename = str(body.get("filename", "")).strip()
                    mime_type = str(body.get("mime_type", "")).strip()
                    content_base64 = str(body.get("content_base64", "")).strip()
                    route = str(body.get("route", "")).strip() or "doc_chat"
                    prompt = str(body.get("prompt", "")).strip()
                    goal = str(body.get("goal", "")).strip()
                    if not filename or not mime_type or not content_base64:
                        return self._send(400, {"error": "missing file upload payload"})
                    if route not in {"doc_chat", "gather"}:
                        return self._send(400, {"error": "invalid route"})
                    if route == "doc_chat" and not prompt:
                        return self._send(400, {"error": "empty document question"})
                    if route == "gather" and not goal:
                        return self._send(400, {"error": "empty gather goal"})
                    preview = _document_preview_response(
                        filename=filename,
                        mime_type=mime_type,
                        content_base64=content_base64,
                        route=route,
                        project_session_id=project_session_id,
                        prompt=prompt,
                        goal=goal,
                    )
                    code = 400 if preview.get("error") == "project_session_required" else 200
                    return self._send(code, preview)
                if path == "/api/synthesize":
                    goal = str(body.get("goal", "")).strip()
                    gathered = body.get("gathered") or {}
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not goal:
                        return self._send(400, {"error": "empty goal"})
                    session, error = _require_project_session(project_session_id)
                    if error:
                        return self._send(400, error)
                    result = msp.synthesize_from_gather(goal, gathered)
                    _refresh_project_brief(
                        session.project_session_id,
                        goal=goal,
                        source_manifest=list((gathered or {}).get("actual_sources") or []),
                        recent_result={"synthesized_plan": result},
                        parent_loop_state=_loop_state_payload(
                            goal=goal,
                            requested_outcome="research_delivery",
                            current_phase=PHASE_RESEARCH_RESULT if result.get("status") != "insufficient_grounding" else PHASE_INSUFFICIENT_GROUNDING,
                            research_profile=str((gathered or {}).get("research_profile", "") or ""),
                            gate_decision=GATE_GROUNDING_REQUIRED,
                            knowledge_brief={},
                            preview_refs={"gather_preview_id": str((gathered or {}).get("preview_id", "") or "")},
                            blocking_unknowns=[str(item.get("question", "") or "") for item in list(result.get("missing_pieces") or [])],
                        ),
                        current_workdir=session.current_workdir,
                        last_lane="gather",
                    )
                    result["project_session_id"] = session.project_session_id
                    _record_observer_event(
                        session.project_session_id,
                        "gather_synthesize",
                        {
                            "goal": goal,
                            "mode": result.get("mode", ""),
                            "status": result.get("status", ""),
                            "final_deliverable": result.get("final_deliverable", ""),
                        },
                    )
                    return self._send(200, result)
                if path == "/api/stage4_plan_preview":
                    goal = str(body.get("goal", "")).strip()
                    workdir = str(body.get("workdir", "")).strip() or os.getcwd()
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not goal:
                        return self._send(400, {"error": "empty goal"})
                    preview = _stage4_plan_preview_response(goal, workdir, project_session_id=project_session_id)
                    return self._send(200, preview)
                if path == "/api/stage4_clarify":
                    preview_id = str(body.get("preview_id", "")).strip()
                    answers = body.get("answers") or {}
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not preview_id:
                        return self._send(400, {"error": "empty preview_id"})
                    if not isinstance(answers, dict):
                        return self._send(400, {"error": "answers must be an object"})
                    prior = _peek_preview(preview_id, project_session_id=project_session_id)
                    if not prior or prior.get("mode") != "stage4_clarification":
                        return self._send(404, {"error": "clarification preview not found"})
                    goal = str(prior.get("goal", "") or "")
                    workdir = str(prior.get("workdir", "") or os.getcwd())
                    response = _stage4_plan_preview_response(
                        goal,
                        workdir,
                        project_session_id=project_session_id or str(prior.get("project_session_id", "") or ""),
                        prior_state=prior,
                        answers=answers,
                    )
                    if response.get("status") in {"underspecified_request", "pending_approval"}:
                        _pop_preview(preview_id, project_session_id=project_session_id or str(prior.get("project_session_id", "") or ""))
                    return self._send(200, response)
                if path == "/api/stage4_contract_revision_request":
                    preview_id = str(body.get("preview_id", "")).strip()
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    proposed_contract = dict(body.get("proposed_contract") or {})
                    reason = str(body.get("reason", "")).strip() or "user requested contract revision"
                    preview = _peek_preview(preview_id, project_session_id=project_session_id) if preview_id else None
                    active_project_id = project_session_id or str((preview or {}).get("project_session_id", "") or "")
                    session, error = _require_project_session(active_project_id)
                    if error:
                        return self._send(400, error)
                    base_spec = dict((preview or {}).get("intake_spec") or (preview or {}).get("spec") or PROJECT_SESSIONS.get_brief(session.project_session_id).clarified_spec or {})
                    old_contract = dict(base_spec.get("execution_obligations") or base_spec.get("build_contract") or {})
                    if not old_contract:
                        return self._send(400, {"error": "no frozen contract available to revise"})
                    if not proposed_contract:
                        return self._send(400, {"error": "proposed_contract required"})
                    proposed_contract = frozen_execution_contract(proposed_contract)
                    revision = build_contract_revision_request(old_contract, proposed_contract, reason=reason)
                    revision.update(
                        {
                            "preview_id": f"stage4revision_{int(time.time() * 1000)}",
                            "mode": "stage4_contract_revision_request",
                            "status": "pending_approval",
                            "goal": str((preview or {}).get("goal", "") or PROJECT_SESSIONS.get_brief(session.project_session_id).current_goal or ""),
                            "workdir": str((preview or {}).get("workdir", "") or session.current_workdir or os.getcwd()),
                            "project_session_id": session.project_session_id,
                            "spec": {**base_spec, "execution_obligations": proposed_contract, "build_contract": proposed_contract},
                            "research_packet": dict((preview or {}).get("research_packet") or {}),
                            "phase": PHASE_CONTRACT_REVISION_REQUEST,
                            "requested_outcome": "build",
                        }
                    )
                    stored = _store_preview(revision, project_session_id=session.project_session_id)
                    return self._send(200, stored)
                if path == "/api/stage4_contract_revision_approve":
                    preview_id = str(body.get("preview_id", "")).strip()
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    approved = bool(body.get("approved", True))
                    user_note = str(body.get("user_note", "")).strip()
                    if not preview_id:
                        return self._send(400, {"error": "empty preview_id"})
                    revision = _pop_preview(preview_id, project_session_id=project_session_id)
                    if not revision or revision.get("mode") != "stage4_contract_revision_request":
                        return self._send(404, {"error": "contract revision preview not found"})
                    active_project_id = project_session_id or str(revision.get("project_session_id", "") or "")
                    if not approved:
                        revision["status"] = "rejected"
                        _refresh_project_brief(
                            active_project_id,
                            contract_revision_events=list(PROJECT_SESSIONS.get_brief(active_project_id).contract_revision_events or []) + [{
                                "approved": False,
                                "reason": revision.get("reason", ""),
                                "user_note": user_note,
                            }],
                            current_workdir=str(revision.get("workdir", "") or ""),
                            last_lane="stage4",
                        )
                        return self._send(200, {"approved": False, "preview": revision})
                    proposed_spec = dict(revision.get("spec") or {})
                    response = _stage4_plan_preview_response(
                        str(revision.get("goal", "") or ""),
                        str(revision.get("workdir", "") or os.getcwd()),
                        project_session_id=active_project_id,
                        prior_state={
                            "spec": proposed_spec,
                            "preflight_complete": True,
                            "research_packet": dict(revision.get("research_packet") or {}),
                            "knowledge_brief": dict((revision.get("research_packet") or {}).get("knowledge_brief") or {}),
                        },
                    )
                    _refresh_project_brief(
                        active_project_id,
                        contract_revision_events=list(PROJECT_SESSIONS.get_brief(active_project_id).contract_revision_events or []) + [{
                            "approved": True,
                            "reason": revision.get("reason", ""),
                            "user_note": user_note,
                            "old_contract": dict(revision.get("old_contract") or {}),
                            "proposed_contract": dict(revision.get("proposed_contract") or {}),
                        }],
                        current_workdir=str(revision.get("workdir", "") or ""),
                        last_lane="stage4",
                    )
                    return self._send(200, {"approved": True, "preview": revision, "next": response})
                if path == "/api/stage4_research_approve":
                    preview_id = str(body.get("preview_id", "")).strip()
                    approved = bool(body.get("approved", True))
                    user_note = str(body.get("user_note", ""))
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not preview_id:
                        return self._send(400, {"error": "empty preview_id"})
                    preview = _pop_preview(preview_id, project_session_id=project_session_id)
                    if not preview or preview.get("mode") != "stage4_research_preview":
                        return self._send(404, {"error": "stage4 research preview not found"})
                    active_project_id = project_session_id or str(preview.get("project_session_id", "") or "")
                    if not approved:
                        preview["status"] = "rejected"
                        _record_observer_event(
                            active_project_id,
                            "stage4_research_approval",
                            {
                                "approved": False,
                                "goal": preview.get("goal", ""),
                                "user_note": user_note,
                            },
                        )
                        return self._send(200, {"approved": False, "preview": preview})
                    response = _execute_stage4_research_preview(preview)
                    _record_observer_event(
                        active_project_id,
                        "stage4_research_approval",
                        {
                            "approved": True,
                            "goal": preview.get("goal", ""),
                            "next_status": response.get("status", ""),
                        },
                    )
                    return self._send(200, {"approved": True, "preview": preview, "next": response})
                if path == "/api/attach_recon_preview":
                    goal = str(body.get("goal", "")).strip()
                    codebase_path = str(body.get("codebase_path", "")).strip()
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not goal:
                        return self._send(400, {"error": "empty goal"})
                    if not codebase_path:
                        return self._send(400, {"error": "empty codebase_path"})
                    session, error = _require_project_session(project_session_id)
                    if error:
                        return self._send(400, error)
                    preview = _store_preview(
                        _stage4_orchestrator(codebase_path, project_session_id=session.project_session_id).build_recon_preview(goal),
                        project_session_id=session.project_session_id,
                    )
                    _refresh_project_brief(
                        session.project_session_id,
                        goal=goal,
                        latest_preview_refs={"recon_preview_id": preview.get("preview_id", "")},
                        current_workdir=codebase_path,
                        last_lane="stage4",
                    )
                    return self._send(200, preview)
                if path == "/api/feedback":
                    snap = BRIDGE.spine.record_disposition_evidence(
                        _base_user_id(), "epistemic_honesty",
                        positive=bool(body.get("positive", True)),
                        source="user_feedback", note=str(body.get("note", "")))
                    return self._send(200, {"recorded": snap, "disposition": _dispositions()})
                if path == "/api/auditor_feedback":
                    snap = BRIDGE.spine.record_disposition_evidence(
                        _base_user_id(), "comm_child_auditor",
                        positive=bool(body.get("positive", True)),
                        source="user_feedback", note=str(body.get("note", "")))
                    return self._send(200, {"recorded": snap, "disposition": _dispositions()})
                if path == "/api/plan_approve":
                    goal = str(body.get("goal", "")).strip()
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not goal:
                        return self._send(400, {"error": "empty goal"})
                    return self._send(200, _record_plan_approval(goal, body.get("plan"), project_session_id=project_session_id))
                if path == "/api/source_plan_approve":
                    preview_id = str(body.get("preview_id", "")).strip()
                    approved = bool(body.get("approved", True))
                    revised_ids = [str(item) for item in (body.get("revised_source_ids") or [])]
                    user_note = str(body.get("user_note", ""))
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not preview_id:
                        return self._send(400, {"error": "empty preview_id"})
                    preview = _pop_preview(preview_id, project_session_id=project_session_id)
                    if not preview:
                        return self._send(404, {"error": "preview not found"})
                    audit = _record_preview_resolution(
                        "web_source_plan_approval",
                        goal=str(preview.get("goal", "")),
                        preview_payload=preview,
                        approved=approved,
                        revised_ids=revised_ids,
                        user_note=user_note,
                        project_session_id=project_session_id or str(preview.get("project_session_id", "") or ""),
                    )
                    if not approved:
                        preview["status"] = "rejected"
                        active_project_id = project_session_id or str(preview.get("project_session_id", "") or "")
                        _record_observer_event(
                            active_project_id,
                            "source_plan_approval",
                            {
                                "approved": False,
                                "goal": preview.get("goal", ""),
                                "mode": preview.get("mode", ""),
                                "revised_source_ids": revised_ids,
                                "user_note": user_note,
                            },
                        )
                        return self._send(200, {"approved": False, "preview": preview, **audit})
                    if preview.get("mode") == "gather_preview":
                        gathered = msp.execute_gather_preview(preview, revised_source_ids=revised_ids)
                        preview["status"] = "approved"
                        active_project_id = project_session_id or str(preview.get("project_session_id", "") or "")
                        _refresh_project_brief(
                            active_project_id,
                            goal=str(preview.get("goal", "") or ""),
                            source_manifest=list(gathered.get("actual_sources") or []),
                            latest_preview_refs={"gather_preview_id": preview.get("preview_id", "")},
                            recent_result={"gathered": gathered},
                            current_workdir=str(preview.get("codebase_path", "") or ""),
                            last_lane="gather",
                        )
                        _record_observer_event(
                            active_project_id,
                            "source_plan_approval",
                            {
                                "approved": True,
                                "goal": preview.get("goal", ""),
                                "mode": preview.get("mode", ""),
                                "revised_source_ids": revised_ids,
                                "source_count": len(list(gathered.get("actual_sources") or [])),
                                "research_count": len(list(gathered.get("research") or [])),
                            },
                        )
                        return self._send(200, {"approved": True, "preview": preview, "gathered": gathered, **audit})
                    if preview.get("mode") == "attach_recon":
                        narrowed = _filtered_source_preview(preview, revised_ids)
                        narrowed["status"] = "approved"
                        active_project_id = project_session_id or str(preview.get("project_session_id", "") or "")
                        orch = _stage4_orchestrator(
                            str(preview.get("codebase_path", "") or os.getcwd()),
                            project_session_id=active_project_id,
                        )
                        result = orch.execute_approved_preview(narrowed)
                        _persist_re_research_queue(result, project_session_id=active_project_id)
                        _refresh_project_brief(
                            active_project_id,
                            goal=str(preview.get("goal", "") or ""),
                            latest_validation=result,
                            recent_result={"recon": result},
                            current_workdir=str(preview.get("codebase_path", "") or ""),
                            last_lane="stage4",
                        )
                        _record_observer_event(
                            active_project_id,
                            "source_plan_approval",
                            {
                                "approved": True,
                                "goal": preview.get("goal", ""),
                                "mode": preview.get("mode", ""),
                                "revised_source_ids": revised_ids,
                                "overall_status": result.get("overall_status", ""),
                            },
                        )
                        return self._send(200, {"approved": True, "preview": narrowed, "result": result, **audit})
                    return self._send(400, {"error": f"preview mode not supported for source approval: {preview.get('mode', '')}"})
                if path == "/api/document_approve":
                    preview_id = str(body.get("preview_id", "")).strip()
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not preview_id:
                        return self._send(400, {"error": "empty preview_id"})
                    result = _approve_document_preview(
                        preview_id,
                        approved=bool(body.get("approved", True)),
                        user_note=str(body.get("user_note", "")),
                        project_session_id=project_session_id,
                    )
                    code = 404 if result.get("error") == "preview not found" else 200
                    return self._send(code, result)
                if path == "/api/document_message":
                    document_session_id = str(body.get("document_session_id", "")).strip()
                    prompt = str(body.get("prompt", "")).strip()
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not document_session_id:
                        return self._send(400, {"error": "empty document_session_id"})
                    if not prompt:
                        return self._send(400, {"error": "empty prompt"})
                    result = _document_chat_message(document_session_id, prompt, project_session_id=project_session_id)
                    code = 404 if result.get("error") == "document session not found" else 200
                    return self._send(code, result)
                if path == "/api/document_close":
                    document_session_id = str(body.get("document_session_id", "")).strip()
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not document_session_id:
                        return self._send(400, {"error": "empty document_session_id"})
                    result = _close_document_session_response(document_session_id, project_session_id=project_session_id)
                    code = 404 if result.get("error") == "document session not found" else 200
                    return self._send(code, result)
                if path == "/api/stage4_plan_approve":
                    preview_id = str(body.get("preview_id", "")).strip()
                    approved = bool(body.get("approved", True))
                    revised_ids = [str(item) for item in (body.get("revised_child_ids") or [])]
                    user_note = str(body.get("user_note", ""))
                    project_session_id = str(body.get("project_session_id", "")).strip()
                    if not preview_id:
                        return self._send(400, {"error": "empty preview_id"})
                    preview = _peek_preview(preview_id, project_session_id=project_session_id)
                    if not preview:
                        return self._send(404, {"error": "preview not found"})
                    if preview.get("mode") == "stage4_research_preview":
                        _pop_preview(preview_id, project_session_id=project_session_id)
                        active_project_id = project_session_id or str(preview.get("project_session_id", "") or "")
                        if not approved:
                            preview["status"] = "rejected"
                            _record_observer_event(
                                active_project_id,
                                "stage4_research_approval",
                                {
                                    "approved": False,
                                    "goal": preview.get("goal", ""),
                                    "user_note": user_note,
                                    "redirected_from": "stage4_plan_approve",
                                },
                            )
                            return self._send(200, {"approved": False, "preview": preview, "redirected_mode": "stage4_research_preview"})
                        response = _execute_stage4_research_preview(preview)
                        _record_observer_event(
                            active_project_id,
                            "stage4_research_approval",
                            {
                                "approved": True,
                                "goal": preview.get("goal", ""),
                                "next_status": response.get("status", ""),
                                "redirected_from": "stage4_plan_approve",
                            },
                        )
                        return self._send(200, {"approved": True, "preview": preview, "next": response, "redirected_mode": "stage4_research_preview"})
                    preview = _pop_preview(preview_id, project_session_id=project_session_id)
                    if not preview:
                        return self._send(404, {"error": "preview not found"})
                    if preview.get("mode") != "stage4_plan":
                        return self._send(400, {"error": f"preview mode not supported for stage4 approval: {preview.get('mode', '')}"})
                    audit = _record_preview_resolution(
                        "web_stage4_plan_approval",
                        goal=str(preview.get("goal", "")),
                        preview_payload=preview,
                        approved=approved,
                        revised_ids=revised_ids,
                        user_note=user_note,
                        project_session_id=project_session_id or str(preview.get("project_session_id", "") or ""),
                    )
                    active_project_id = project_session_id or str(preview.get("project_session_id", "") or "")
                    if not approved:
                        preview["status"] = "rejected"
                        _record_observer_event(
                            active_project_id,
                            "stage4_plan_approval",
                            {
                                "approved": False,
                                "goal": preview.get("goal", ""),
                                "revised_child_ids": revised_ids,
                                "user_note": user_note,
                            },
                        )
                        return self._send(200, {"approved": False, "preview": preview, **audit})
                    narrowed = _filtered_stage4_preview(preview, revised_ids)
                    narrowed["status"] = "approved"
                    workdir = str(body.get("workdir", "")).strip() or str(preview.get("workdir", "")).strip() or os.getcwd()
                    orch = _stage4_orchestrator(workdir, project_session_id=active_project_id)
                    result = orch.execute_approved_preview(narrowed)
                    _persist_re_research_queue(result, project_session_id=active_project_id)
                    result["phase"] = PHASE_EXECUTION_RESULT
                    result["requested_outcome"] = "build"
                    _refresh_project_brief(
                        active_project_id,
                        goal=str(preview.get("goal", "") or ""),
                        active_acceptance_contract=list((narrowed.get("plan") or {}).get("acceptance") or []),
                        latest_validation=result,
                        accepted_outputs=list(result.get("accepted_files") or []),
                        held_conflicts=list(result.get("held_shared_state") or []),
                        failed_checkpoints=list(result.get("failed_checkpoints") or []),
                        recent_result={"stage4_result": result},
                        parent_loop_state=_loop_state_payload(
                            goal=str(preview.get("goal", "") or ""),
                            requested_outcome="build",
                            current_phase=PHASE_EXECUTION_RESULT,
                            task_class_guess=str(
                                (
                                    ((preview.get("intake_spec") or {}).get("execution_obligations") or {})
                                    or ((preview.get("intake_spec") or {}).get("build_contract") or {})
                                ).get("task_class", "")
                                or ""
                            ),
                            research_profile=str((preview.get("intake_spec") or {}).get("research_profile", "") or ""),
                            gate_decision=str(preview.get("gate_decision", "") or ""),
                            knowledge_brief=dict(preview.get("knowledge_brief") or {}),
                            frozen_contract=dict(preview.get("frozen_contract") or {}),
                            preview_refs={"stage4_preview_id": str(preview.get("preview_id", "") or "")},
                            blocking_unknowns=[],
                        ),
                        current_workdir=workdir,
                        last_lane="stage4",
                    )
                    _record_observer_event(
                        active_project_id,
                        "stage4_plan_approval",
                        _stage4_result_observer_payload(narrowed, result, revised_ids=revised_ids, user_note=user_note),
                    )
                    return self._send(200, {"approved": True, "preview": narrowed, "result": result, **audit})
            return self._send(404, {"error": "not found"})
        except Exception as exc:  # noqa: BLE001
            return self._send(500, {"error": f"{type(exc).__name__}: {exc}"})


def main() -> int:
    global BRIDGE
    spine_path = os.environ.get("MERCY_V2_SPINE_PATH")  # None -> bridge default (canonical)
    base_user_id = os.environ.get("MERCY_V2_USER_ID", "default_user")
    BRIDGE = MercyV2Bridge(
        user_id=base_user_id,
        base_user_id=base_user_id,
        **({"spine_path": spine_path} if spine_path else {}),
    )
    _ensure_scoped_server_bridge()
    BRIDGE.auditor_enabled = True
    print(f"Mercy server on http://{HOST}:{PORT}  (spine={BRIDGE.spine.path})")
    print(f"  auditor: {os.environ.get('MERCY_V2_AUDITOR_MODEL', 'qwen3-coder:480b-cloud')} | open the URL in a browser")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
