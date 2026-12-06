from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import os
import time
import traceback
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "runtime_state"
ARTIFACT = RUNTIME / "deep_dive_trace_20260617.json"
MAX_MODEL_CALLS = 10
SOURCE_HEAD = "d4bdd5c51061365edb33d37cc1b471040b2a95c1"

TASK = (
    "Build Python CLI csv_summary.py using only stdlib csv/json/argparse. "
    "The input CSV columns are name and score. Write summary.json with fields "
    "count and average_score. Create no unrelated files. Research first and "
    "show the plan before building."
)

os.environ.update(
    {
        "MERCY_V2_PARENT_MODEL": "glm-4.6:cloud",
        "MERCY_V2_PARENT_PROVIDER": "ollama",
        "MERCY_V2_EXECUTOR_MODEL": "glm-4.6:cloud",
        "MERCY_V2_EXECUTOR_PROVIDER": "ollama",
        "MERCY_V2_STAGE4_AUDITOR_MODEL": "gemma4:31b-cloud",
        "MERCY_V2_STAGE4_AUDITOR_FALLBACK_MODEL": "__none__",
        "MERCY_V2_STAGE4_AUDITOR_BACKEND": "ollama",
        "MERCY_V2_AUDITOR": "off",
        "MERCY_V2_OLLAMA_TIMEOUT": "90",
        "MERCY_V2_STAGE4_AUDITOR_TIMEOUT_SEC": "90",
        "MERCY_V2_FIELD_OBSERVER": "1",
        "MERCY_V2_FIELD_OBSERVER_DIR": str(RUNTIME / "field_observer"),
    }
)


class ProviderAbort(BaseException):
    pass


def jsonable(value: Any) -> Any:
    if dataclasses.is_dataclass(value):
        return jsonable(dataclasses.asdict(value))
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "as_dict") and callable(value.as_dict):
        return jsonable(value.as_dict())
    return repr(value)


trace: dict[str, Any] = {
    "source_head": SOURCE_HEAD,
    "isolated_root": str(ROOT),
    "task": TASK,
    "constraints": {
        "research_only_main_checkout": True,
        "non_anthropic_only": True,
        "max_model_calls": MAX_MODEL_CALLS,
        "stop_on_first_provider_failure": True,
        "approval_owner": "Roy",
    },
    "model_configuration": {
        "m7": "gemma4:31b-cloud",
        "parent": "glm-4.6:cloud",
        "executor": "glm-4.6:cloud",
        "stage4_auditor": "gemma4:31b-cloud",
        "parent_auditor": "off",
    },
    "approvals": [],
    "model_calls": [],
    "steps": [],
}


def save_trace() -> None:
    RUNTIME.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(jsonable(trace), indent=2), encoding="utf-8")


def start_call(model: str, tag: str, transport: str) -> dict[str, Any]:
    if len(trace["model_calls"]) >= MAX_MODEL_CALLS:
        raise ProviderAbort(f"model call budget exceeded before {tag} ({model})")
    record = {
        "index": len(trace["model_calls"]) + 1,
        "model": model,
        "tag": tag,
        "transport": transport,
        "started_at_unix": time.time(),
        "status": "started",
    }
    trace["model_calls"].append(record)
    save_trace()
    return record


def finish_call(record: dict[str, Any], *, status: str, error: str = "") -> None:
    record["status"] = status
    record["duration_ms"] = round((time.time() - record["started_at_unix"]) * 1000)
    if error:
        record["error"] = error[:500]
    save_trace()


def read_tree(root: Path) -> dict[str, str]:
    if not root.exists():
        return {}
    out: dict[str, str] = {}
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        rel = path.relative_to(root).as_posix()
        try:
            out[rel] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            out[rel] = "<binary-or-unreadable>"
    return out


def workflow_snapshot(server: Any, session_id: str) -> dict[str, Any]:
    state = dict(server.PROJECT_WORKFLOW_STATE.get(session_id) or {})
    return {
        "phase": state.get("phase", ""),
        "goal": state.get("goal", ""),
        "workdir": state.get("workdir", ""),
        "state": jsonable(state),
    }


def run() -> None:
    import ollama

    import mercy_agent
    import mercy_ollama
    import mercy_server
    import mercy_v2_m7_commchild as m7
    from mercy_bridge import MercyV2Bridge
    from mercy_project_sessions import ProjectSessionStore

    original_gateway_chat = mercy_ollama.chat
    original_direct_chat = m7.ollama.chat
    original_run_executor = mercy_agent.run_executor
    original_orchestrator_factory = mercy_server._stage4_orchestrator

    def counted_gateway_chat(
        model: str,
        messages: list[dict[str, Any]],
        *,
        tag: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        record = start_call(model, tag or "gateway_untagged", "mercy_ollama")
        try:
            response = original_gateway_chat(model, messages, tag=tag, **kwargs)
        except BaseException as exc:
            finish_call(record, status="provider_failure", error=f"{type(exc).__name__}: {exc}")
            raise ProviderAbort(
                f"first provider failure at call {record['index']}: {type(exc).__name__}: {exc}"
            ) from exc
        finish_call(record, status="ok")
        return response

    direct_client = ollama.Client(timeout=90)

    def counted_direct_chat(*args: Any, **kwargs: Any) -> dict[str, Any]:
        model = str(kwargs.get("model") or (args[0] if args else ""))
        record = start_call(model, "m7_direct", "ollama.Client")
        try:
            response = direct_client.chat(*args, **kwargs)
        except BaseException as exc:
            finish_call(record, status="provider_failure", error=f"{type(exc).__name__}: {exc}")
            raise ProviderAbort(
                f"first provider failure at call {record['index']}: {type(exc).__name__}: {exc}"
            ) from exc
        finish_call(record, status="ok")
        return response

    def counted_executor(task: str, decisions: list[str], workspace: Any) -> dict[str, Any]:
        return original_run_executor(task, decisions, workspace)

    captured: dict[str, Any] = {}

    def traced_orchestrator_factory(workdir: str, *, project_session_id: str = "") -> Any:
        orchestrator = original_orchestrator_factory(
            workdir, project_session_id=project_session_id
        )
        orchestrator.executor_fn = counted_executor
        original_execute = orchestrator.execute_approved_preview

        def execute_and_capture(preview: dict[str, Any]) -> dict[str, Any]:
            captured["approved_preview"] = jsonable(preview)
            result = original_execute(preview)
            captured["execution_result"] = jsonable(result)
            return result

        orchestrator.execute_approved_preview = execute_and_capture
        return orchestrator

    mercy_ollama.chat = counted_gateway_chat
    m7.ollama.chat = counted_direct_chat
    mercy_server._stage4_orchestrator = traced_orchestrator_factory

    session_path = RUNTIME / "project_sessions.json"
    spine_path = RUNTIME / "organism_spine.json"
    mercy_server.PROJECT_SESSIONS = ProjectSessionStore(path=str(session_path))
    mercy_server.PROJECT_WORKFLOW_STATE.clear()
    mercy_server.PENDING_PREVIEWS.clear()
    mercy_server.BRIDGE = MercyV2Bridge(
        user_id="deep_dive_trace_user",
        base_user_id="deep_dive_trace_user",
        spine_path=str(spine_path),
    )
    mercy_server.BRIDGE.auditor_enabled = False
    mercy_server._ensure_scoped_server_bridge()

    record = mercy_server.PROJECT_SESSIONS.create_session(
        base_user_id="deep_dive_trace_user",
        title="Mercy v2 deep-dive bounded trace",
        summary=TASK,
        select=True,
    )
    session_id = record.project_session_id
    trace["project_session_id"] = session_id

    stdout = io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout):
            response = mercy_server._run_message(
                TASK, "none", project_session_id=session_id
            )
            trace["steps"].append(
                {
                    "name": "initial_task",
                    "response": response,
                    "workflow": workflow_snapshot(mercy_server, session_id),
                }
            )
            save_trace()

            trace["approvals"].append(
                {
                    "gate": "research_and_pre_experiment",
                    "decision": "yes",
                    "authority": "Roy",
                    "basis": "pre-authorized by the approved deep-dive research plan",
                }
            )
            response = mercy_server._run_message(
                "yes", "none", project_session_id=session_id
            )
            trace["steps"].append(
                {
                    "name": "research_gate_approval",
                    "response": response,
                    "workflow": workflow_snapshot(mercy_server, session_id),
                }
            )
            save_trace()

            trace["approvals"].append(
                {
                    "gate": "build_plan",
                    "decision": "yes",
                    "authority": "Roy",
                    "basis": "pre-authorized by the approved deep-dive research plan",
                }
            )
            response = mercy_server._run_message(
                "yes", "none", project_session_id=session_id
            )
            trace["steps"].append(
                {
                    "name": "build_gate_approval",
                    "response": response,
                    "workflow": workflow_snapshot(mercy_server, session_id),
                }
            )
    finally:
        trace["captured"] = captured
        trace["stdout"] = stdout.getvalue()
        trace["project_session"] = mercy_server.PROJECT_SESSIONS.session_payload(
            session_id
        )
        session = mercy_server.PROJECT_SESSIONS.get(session_id)
        workdir = Path(session.current_workdir) if session else Path()
        trace["workdir"] = str(workdir)
        trace["generated_files"] = read_tree(workdir)
        trace["observer_logs"] = read_tree(RUNTIME / "field_observer")
        if session and Path(session.project_spine_path).exists():
            trace["project_spine"] = json.loads(
                Path(session.project_spine_path).read_text(encoding="utf-8")
            )
        trace["runtime_files"] = sorted(
            path.relative_to(ROOT).as_posix()
            for path in RUNTIME.rglob("*")
            if path.is_file() and path != ARTIFACT
        )
        save_trace()


if __name__ == "__main__":
    try:
        run()
        trace["run_status"] = "completed"
    except ProviderAbort as exc:
        trace["run_status"] = "aborted_on_provider_failure_or_budget"
        trace["error"] = str(exc)
        trace["traceback"] = traceback.format_exc()
    except BaseException as exc:
        trace["run_status"] = "failed"
        trace["error"] = f"{type(exc).__name__}: {exc}"
        trace["traceback"] = traceback.format_exc()
    finally:
        save_trace()
        print(ARTIFACT)
