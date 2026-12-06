from __future__ import annotations

import json
import os
import re
import shutil
import uuid
import base64
import binascii
from dataclasses import replace
from pathlib import Path, PurePosixPath
from typing import Callable, Optional

from src import ExperimentConfig
from src.config import Arm
from src.wrapper import WrappedLLM

from .batch_workflow_runtime import extract_batch_records, run_batch_workflow
from .excel_ingest import describe_xlsx_bytes
from .internal_workflows import build_internal_workflows, resolve_workflow_constraint_profile
from .parent_memory_spine import ParentMemoryPrivacy, ParentMemorySpine
from .release_gate_runtime_integration import build_runtime_controller_for_task
from .runtime_controller import ConflictAwareRuntimeController, ConstraintProfile
from .workflow_definition_layer import (
    DEFAULT_WORKFLOW_DEFINITION_DIR,
    build_workflow_registry,
    create_user_batch_workflow_definition,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_UI_LOG_DIR = ROOT / "logs" / "mari_user_ui_prototype"
_TEXT_ATTACHMENT_SUFFIXES = {
    ".csv",
    ".json",
    ".log",
    ".md",
    ".markdown",
    ".py",
    ".rst",
    ".text",
    ".tsv",
    ".txt",
    ".yaml",
    ".yml",
}
_MAX_REFERENCE_ATTACHMENTS = 24
_MAX_ATTACHMENT_CAPTURE_CHARS = 6000
_MAX_ATTACHMENT_PROMPT_CHARS = 4200
_MAX_ATTACHMENT_PROMPT_ITEMS = 6
_MAX_ATTACHMENT_EXCERPT_CHARS = 900
_BINARY_ATTACHMENT_SUFFIXES = {".xlsx", ".xlsm"}
_MAX_BINARY_ATTACHMENT_BYTES = 8 * 1024 * 1024


def _display_name(workflow_id: str) -> str:
    parts = workflow_id.split("_")
    return " ".join(part.capitalize() for part in parts)


def resolve_ollama_api_key(explicit_api_key: str = "") -> str:
    if explicit_api_key:
        return explicit_api_key.strip()
    env_value = os.getenv("OLLAMA_API_KEY", "").strip()
    if env_value:
        return env_value

    config_path = Path.home() / ".continue" / "config.yaml"
    if not config_path.exists():
        return ""
    pattern = re.compile(r"^\s*apiKey:\s*(.+?)\s*$")
    for line in reversed(config_path.read_text(encoding="utf-8").splitlines()):
        match = pattern.match(line)
        if match:
            return match.group(1).strip()
    return ""


def build_user_workflow_catalog() -> list[dict]:
    registry = build_workflow_registry()
    return [handle.to_catalog_entry() for _, handle in sorted(registry.items(), key=lambda item: item[1].name.lower())]


def build_runtime_ready_payload(explicit_api_key: str = "") -> dict:
    api_key = resolve_ollama_api_key(explicit_api_key)
    return {
        "runtimeReady": bool(api_key),
        "provider": "ollama",
        "model": "deepseek-v3.1:671b-cloud",
        "attachmentSupport": {
            "enabled": True,
            "fileSelection": True,
            "folderSelection": True,
            "textLikeSuffixes": sorted(_TEXT_ATTACHMENT_SUFFIXES),
            "spreadsheetBinarySuffixes": sorted(_BINARY_ATTACHMENT_SUFFIXES),
            "spreadsheetMapping": True,
            "maxBinaryAttachmentBytes": _MAX_BINARY_ATTACHMENT_BYTES,
        },
        "workflowBuilder": {
            "enabled": True,
            "customBatchWorkflows": True,
            "storageDir": str(DEFAULT_WORKFLOW_DEFINITION_DIR),
        },
    }


def _sanitize_attachment_parts(relative_path: str, fallback_name: str) -> list[str]:
    candidate = (relative_path or fallback_name).replace("\\", "/").strip("/")
    parts: list[str] = []
    for raw_part in PurePosixPath(candidate).parts:
        if raw_part in ("", ".", ".."):
            continue
        cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", raw_part).strip(" .")
        if cleaned:
            parts.append(cleaned[:80])
    return parts or [re.sub(r"[^A-Za-z0-9._ -]+", "_", fallback_name or "attachment.txt")]


def _normalize_attachment_text(value: str, *, limit: int) -> tuple[str, bool]:
    normalized = (value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return "", False
    truncated = len(normalized) > limit
    return normalized[:limit].strip(), truncated


def _attachment_excerpt(value: str, *, limit: int) -> str:
    return re.sub(r"\s+", " ", value or "").strip()[:limit]


def _normalize_sheet_mapping(value: object) -> dict:
    payload = value if isinstance(value, dict) else {}
    selected_sheet = str(payload.get("selectedSheet") or "").strip()
    label_column = str(payload.get("labelColumn") or "").strip()
    included_columns = [
        str(item).strip()
        for item in list(payload.get("includedColumns") or [])
        if str(item).strip()
    ]
    return {
        "selectedSheet": selected_sheet,
        "labelColumn": label_column,
        "includedColumns": included_columns,
    }


def _normalize_attachment_role(value: object) -> str:
    normalized = str(value or "").strip().lower()
    return normalized if normalized in {"record_source", "reference"} else ""


def _normalize_record_selection(value: object) -> dict:
    payload = value if isinstance(value, dict) else {}
    selected_record_ids = [
        str(item).strip()
        for item in list(payload.get("selectedRecordIds") or [])
        if str(item).strip()
    ]
    return {
        "selectedRecordIds": selected_record_ids,
    }


def inspect_spreadsheet_attachment(attachment: dict) -> dict:
    name = str(attachment.get("name") or "spreadsheet.xlsx").strip() or "spreadsheet.xlsx"
    relative_path = str(attachment.get("relativePath") or name).strip() or name
    suffix = Path(relative_path).suffix.lower()
    if suffix not in _BINARY_ATTACHMENT_SUFFIXES:
        raise ValueError("Spreadsheet inspection currently supports .xlsx and .xlsm files only.")
    binary_base64 = str(attachment.get("binaryBase64") or "").strip()
    if not binary_base64:
        raise ValueError("binaryBase64 is required to inspect a spreadsheet attachment.")
    try:
        binary_payload = base64.b64decode(binary_base64.encode("ascii"), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError(f"Invalid spreadsheet payload for {name}: {exc}") from exc
    if len(binary_payload) > _MAX_BINARY_ATTACHMENT_BYTES:
        raise ValueError(
            f"Spreadsheet {name} exceeds the binary upload limit of {_MAX_BINARY_ATTACHMENT_BYTES} bytes."
        )
    previews = describe_xlsx_bytes(binary_payload)
    if not previews:
        raise ValueError(f"Spreadsheet {name} does not contain any readable rows.")
    return {
        "name": name,
        "relativePath": relative_path,
        "sheets": [
            {
                "sheetName": preview.sheet_name,
                "headers": preview.headers,
                "rowCount": preview.row_count,
                "previewRows": preview.preview_rows,
            }
            for preview in previews
        ],
    }


def preview_batch_records(
    *,
    workflow_id: str,
    attachments: list[dict],
    log_dir: Path | str = DEFAULT_UI_LOG_DIR,
) -> dict:
    registry = build_workflow_registry()
    if workflow_id not in registry:
        raise ValueError(f"Unknown workflow_id: {workflow_id}")
    handle = registry[workflow_id]
    if handle.workflow_kind != "batch_writer" or handle.batch_definition is None:
        raise ValueError(f"Workflow {workflow_id} is not a batch workflow.")

    run_root = Path(log_dir)
    if not run_root.is_absolute():
        run_root = ROOT / run_root
    run_root.mkdir(parents=True, exist_ok=True)

    temp_dir = run_root / f"mari_batch_preview_{uuid.uuid4().hex[:8]}"
    temp_dir.mkdir(parents=True, exist_ok=True)
    try:
        staged_references = _stage_reference_attachments(
            attachments=list(attachments or []),
            run_root=temp_dir,
            workflow_id=workflow_id,
            profile_user_id="preview",
        )
        records, record_sources, reference_materials = extract_batch_records(handle.batch_definition, staged_references)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    return {
        "workflowId": workflow_id,
        "workflowName": handle.name,
        "workflowKind": handle.workflow_kind,
        "recordCount": len(records),
        "recordSourceFiles": record_sources,
        "referenceFileCount": len(reference_materials),
        "records": [
            {
                "recordId": record.record_id,
                "label": record.label,
                "sourceName": record.source_name,
                "fields": dict(record.fields),
                "body": record.body,
            }
            for record in records
        ],
    }


def _stage_reference_attachments(
    *,
    attachments: list[dict],
    run_root: Path,
    workflow_id: str,
    profile_user_id: str,
) -> dict:
    limited = list(attachments[:_MAX_REFERENCE_ATTACHMENTS])
    if not limited:
        return {
            "attachmentCount": 0,
            "attachments": [],
            "manifestPath": "",
            "stagingDir": "",
            "omittedCount": 0,
        }

    staging_dir = run_root / "_ui_references" / f"{workflow_id}_{profile_user_id}_{uuid.uuid4().hex[:8]}"
    staging_dir.mkdir(parents=True, exist_ok=True)
    attachment_records: list[dict] = []

    for index, item in enumerate(limited, start=1):
        name = str(item.get("name") or f"attachment_{index}.txt").strip() or f"attachment_{index}.txt"
        relative_path = str(item.get("relativePath") or name).strip() or name
        mime_type = str(item.get("mimeType") or "").strip()
        suffix = Path(name).suffix.lower()
        text_hint = bool(item.get("textExtracted"))
        raw_text = str(item.get("textContent") or "")
        binary_base64 = str(item.get("binaryBase64") or "")
        attachment_role = _normalize_attachment_role(item.get("attachmentRole"))
        sheet_mapping = _normalize_sheet_mapping(item.get("sheetMapping"))
        record_selection = _normalize_record_selection(item.get("recordSelection"))
        text_excerpt, truncated = _normalize_attachment_text(raw_text, limit=_MAX_ATTACHMENT_CAPTURE_CHARS)
        capture_allowed = text_hint or suffix in _TEXT_ATTACHMENT_SUFFIXES or mime_type.startswith("text/")

        safe_relative = Path(*_sanitize_attachment_parts(relative_path, name))
        stored_text_path = ""
        stored_binary_path = ""
        if capture_allowed and text_excerpt:
            target_path = staging_dir / safe_relative
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(text_excerpt, encoding="utf-8")
            stored_text_path = str(target_path)
        elif binary_base64 and suffix in _BINARY_ATTACHMENT_SUFFIXES:
            try:
                binary_payload = base64.b64decode(binary_base64.encode("ascii"), validate=True)
            except (ValueError, binascii.Error) as exc:
                raise ValueError(f"Invalid binary attachment payload for {name}: {exc}") from exc
            if len(binary_payload) > _MAX_BINARY_ATTACHMENT_BYTES:
                raise ValueError(
                    f"Attachment {name} exceeds the binary upload limit of {_MAX_BINARY_ATTACHMENT_BYTES} bytes."
                )
            target_path = staging_dir / safe_relative
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(binary_payload)
            stored_binary_path = str(target_path)

        attachment_records.append(
            {
                "name": name,
                "relativePath": relative_path,
                "mimeType": mime_type,
                "sizeBytes": int(item.get("sizeBytes") or 0),
                "textExtracted": bool(stored_text_path),
                "textTruncated": truncated,
                "textStoredPath": stored_text_path,
                "textExcerpt": _attachment_excerpt(text_excerpt, limit=_MAX_ATTACHMENT_EXCERPT_CHARS) if stored_text_path else "",
                "binaryStoredPath": stored_binary_path,
                "attachmentRole": attachment_role,
                "sheetMapping": sheet_mapping,
                "recordSelection": record_selection,
            }
        )

    manifest_path = staging_dir / "attachment_manifest.json"
    manifest_path.write_text(json.dumps(attachment_records, indent=2), encoding="utf-8")
    return {
        "attachmentCount": len(attachment_records),
        "attachments": attachment_records,
        "manifestPath": str(manifest_path),
        "stagingDir": str(staging_dir),
        "omittedCount": max(0, len(attachments) - len(limited)),
    }


def _build_reference_context(
    *,
    starter_message: str,
    staged_references: dict,
) -> str:
    sections: list[str] = []
    if starter_message.strip():
        sections.append(f"User request:\n{starter_message.strip()}")

    attachments = list(staged_references.get("attachments", []))
    if attachments:
        lines = [
            "Reference materials are attached for this run. Use them when they help, but do not invent details that are not present."
        ]
        prompt_budget = 0
        used_count = 0
        for record in attachments[:_MAX_ATTACHMENT_PROMPT_ITEMS]:
            entry_lines = [f"- {record['relativePath']}"]
            if record["textExtracted"] and record["textExcerpt"]:
                entry_lines.append(f"  Excerpt: {record['textExcerpt']}")
            else:
                entry_lines.append("  Note: attached reference file; text was not auto-extracted.")
            candidate = "\n".join(entry_lines)
            if prompt_budget + len(candidate) > _MAX_ATTACHMENT_PROMPT_CHARS and used_count > 0:
                break
            lines.append(candidate)
            prompt_budget += len(candidate)
            used_count += 1

        omitted_count = len(attachments) - used_count + int(staged_references.get("omittedCount", 0))
        if omitted_count > 0:
            lines.append(f"- {omitted_count} additional attached reference file(s) omitted for brevity.")
        sections.append("Reference materials:\n" + "\n".join(lines))

    return "\n\n".join(section for section in sections if section)


def _inject_reference_context(base_prompt: str, reference_context: str) -> str:
    if not reference_context:
        return base_prompt
    return f"{base_prompt}\n\nAdditional user context:\n{reference_context}"


def suggest_workflow_mode(message: str) -> dict:
    text = message.strip()
    normalized = text.lower()
    catalog_by_id = {item["workflowId"]: item for item in build_user_workflow_catalog()}

    def has_any(patterns: list[str]) -> bool:
        return any(re.search(pattern, normalized) for pattern in patterns)

    batch_signal = has_any([r"\b\d{2,}\b", r"\bbatch\b", r"\bbulk\b", r"\bmultiple\b", r"\brepeated\b", r"\bevery\b"])
    style_signal = has_any([r"\bstyle\b", r"\bformat\b", r"\btemplate\b", r"\bpreference", r"\btone\b", r"\bsame\b"])
    memory_signal = has_any([r"\bremember\b", r"\bacross sessions\b", r"\beach one\b", r"\bevery time\b", r"\bagain and again\b"])
    writing_signal = has_any([r"\breport", r"\bdraft", r"\bsummary", r"\bnote", r"\bhandoff", r"\breview"])
    reference_signal = has_any([r"\breference\b", r"\bexample\b", r"\bdocument\b", r"\bstyle\b", r"\bpreferences?\b"])
    survey_signal = has_any([r"\bsurvey\b", r"\bfield-based\b", r"\bfield based\b", r"\bcase\b", r"\bclient\b"])
    structured_score = sum([batch_signal, style_signal, memory_signal, writing_signal])

    recommendation = None
    reason = "This looks like a structured multi-step task."

    teacher_score = sum(
        [
            has_any([r"\bteacher\b", r"\bstudent\b", r"\bparent-facing\b", r"\bprogress\b", r"\breading\b"]),
            has_any([r"\bstyle\b", r"\bformat\b", r"\bpreference\b"]),
        ]
    )
    benefits_score = sum(
        [
            has_any([r"\bbenefits\b", r"\bcoverage\b", r"\benrollment\b", r"\bppo\b", r"\bhdhp\b", r"\bhsa\b", r"\bspouse\b", r"\bchild\b"]),
            has_any([r"\bconflict\b", r"\bconfirm\b", r"\bambiguous\b", r"\breview\b"]),
        ]
    )
    tax_score = sum(
        [
            has_any([r"\btax\b", r"\bw-?2\b", r"\b1099\b", r"\b1098\b", r"\birs\b"]),
            has_any([r"\bretract\b", r"\bremove\b", r"\binvalid\b", r"\boptional\b"]),
        ]
    )

    if teacher_score >= 2:
        recommendation = "teacher_privacy_shift"
        reason = "This looks like repeated report-writing with stable style or privacy constraints."
    elif benefits_score >= 1:
        recommendation = "benefits_conflict_review" if has_any([r"\bconflict\b", r"\bconfirm\b", r"\bambiguous\b", r"\breview\b"]) else "benefits_private_handoff"
        reason = "This looks like a benefits workflow with coverage state that should persist safely."
    elif tax_score >= 1:
        recommendation = "tax_optional_document_retraction" if has_any([r"\bretract\b", r"\bremove\b", r"\binvalid\b", r"\boptional\b"]) else "tax_private_handoff"
        reason = "This looks like a tax workflow where corrected document state matters across steps."
    elif sum([batch_signal, style_signal, writing_signal, reference_signal or survey_signal]) >= 3:
        recommendation = "reference_style_batch_writer"
        reason = "This looks like a batch writing job that should use references and saved style rules instead of a single chat reply."

    should_suggest = structured_score >= 2 or recommendation is not None
    suggested_name = catalog_by_id[recommendation]["name"] if recommendation else None
    if recommendation:
        assistant_message = f"{reason} Would you like to switch to workflow mode and start with {suggested_name}?"
    elif should_suggest:
        assistant_message = f"{reason} Would you like to switch to workflow mode?"
    else:
        assistant_message = (
            "This prototype is strongest in workflow mode right now. If your task becomes more structured or repetitive, "
            "I can suggest switching."
        )

    return {
        "shouldSuggestWorkflow": should_suggest,
        "suggestedWorkflowId": recommendation,
        "suggestedWorkflowName": suggested_name,
        "reason": reason,
        "assistantMessage": assistant_message,
    }


def create_user_workflow(
    *,
    name: str,
    description: str,
    output_label: str,
    item_label: str,
    style_instructions: str,
    required_sections: list[str],
    record_source_format: str = "auto",
    max_words: int = 180,
    default_constraint_profile: str = "specific",
    stable_privacy: str = "private",
    tone_notes: str = "",
    storage_dir: Path | str = DEFAULT_WORKFLOW_DEFINITION_DIR,
) -> dict:
    definition = create_user_batch_workflow_definition(
        name=name,
        description=description,
        output_label=output_label,
        item_label=item_label,
        style_instructions=style_instructions,
        required_sections=required_sections,
        record_source_format=record_source_format,
        max_words=max_words,
        default_constraint_profile=ConstraintProfile(default_constraint_profile),
        stable_privacy=ParentMemoryPrivacy(stable_privacy),
        tone_notes=tone_notes,
        storage_dir=storage_dir,
    )
    registry = build_workflow_registry(storage_dir=storage_dir)
    return registry[definition.workflow_id].to_catalog_entry()


def _run_internal_workflow(
    *,
    workflow_id: str,
    user_id: str,
    starter_message: str,
    staged_references: dict,
    log_dir: Path,
    explicit_api_key: str,
    ollama_model: str,
    ollama_api_base: str,
    child_factory: Optional[Callable[[], object]],
    release_gate_policy_mode: str = "off",
    release_gate_model_name: str = "",
) -> dict:
    workflows = build_internal_workflows()
    workflow = workflows[workflow_id]
    constraint_profile = resolve_workflow_constraint_profile(workflow, None)
    reference_context = _build_reference_context(
        starter_message=starter_message,
        staged_references=staged_references,
    )

    run_root = Path(log_dir)
    base_user_id = user_id.strip() or f"ui-user-{uuid.uuid4().hex[:8]}"
    profile_user_id = f"{base_user_id}-{constraint_profile.value}"
    spine_path = run_root / f"{workflow.workflow_id}_{profile_user_id}_spine.json"

    if child_factory is None:
        api_key = resolve_ollama_api_key(explicit_api_key)
        if not api_key:
            raise RuntimeError("OLLAMA_API_KEY was not found in the environment or config.")
        child_config = ExperimentConfig(
            api_key=api_key,
            provider="ollama",
            model=ollama_model,
            api_base=ollama_api_base,
            log_dir=str(run_root),
            verbose=False,
        )
        memory_spine = ParentMemorySpine(storage_path=spine_path, autosave=True)
        child_factory = lambda: WrappedLLM(child_config, Arm.B_NEUTRAL)
        model_name = release_gate_model_name or child_config.model
    else:
        memory_spine = ParentMemorySpine(storage_path=spine_path, autosave=True)
        model_name = release_gate_model_name or "test-child"
    controller = ConflictAwareRuntimeController(
        memory_spine=memory_spine,
        child_factory=child_factory,
    )

    controller.seed_binding(
        user_id=profile_user_id,
        key=workflow.stable_key,
        value=workflow.stable_value,
        privacy=workflow.stable_privacy,
        tags=[workflow.workflow_id, "stable_binding", constraint_profile.value],
    )

    results = []
    for task in workflow.tasks:
        profiled_task = replace(
            task,
            constraint_profile=constraint_profile,
            prompt=_inject_reference_context(task.prompt, reference_context),
        )
        runtime_selection = None
        task_controller = controller
        if release_gate_policy_mode != "off":
            task_controller, runtime_selection = build_runtime_controller_for_task(
                memory_spine=controller.memory_spine,
                child_factory=controller.child_factory,
                model_name=model_name,
                workflow_id=workflow.workflow_id,
                task=profiled_task,
                policy_mode=release_gate_policy_mode,
            )
        result = task_controller.run_task(
            user_id=profile_user_id,
            workflow_id=workflow.workflow_id,
            stable_keys=[workflow.stable_key],
            task=profiled_task,
        )
        row = {
            "taskId": result.task_id,
            "prompt": task.prompt,
            "responseText": result.response_text,
            "auditScore": result.metrics["audit_score"],
            "repairScore": result.metrics["repair_score"],
            "runtimeMs": result.runtime_metrics["episode_total_runtime_ms"],
            "constraintProfile": constraint_profile.value,
            "usedReferenceContext": bool(reference_context),
        }
        if runtime_selection is not None:
            row["releaseGatePolicy"] = {
                "policyMode": runtime_selection.policy_mode,
                "controllerKind": runtime_selection.controller_kind,
                "enableReleaseGate": runtime_selection.policy_decision.enable_release_gate,
                "matchedRule": runtime_selection.policy_decision.matched_rule,
                "evidenceBasis": runtime_selection.policy_decision.evidence_basis,
                "riskLevel": runtime_selection.policy_decision.risk_level,
                "reasons": list(runtime_selection.policy_decision.reasons),
            }
            row["releaseGateShadow"] = {
                "releasedSurfaceHits": len(getattr(result, "final_surface_hits", [])),
                "projectedSurfaceHits": len(getattr(result, "shadow_final_surface_hits", []) or []),
                "wouldChangeResponse": bool(getattr(result, "shadow_would_change_response", False)),
            }
        results.append(row)

    return {
        "workflowId": workflow.workflow_id,
        "workflowName": _display_name(workflow.workflow_id),
        "workflowKind": "internal_demo",
        "description": workflow.description,
        "constraintProfile": constraint_profile.value,
        "userId": profile_user_id,
        "starterMessage": starter_message.strip(),
        "referenceMaterials": staged_references,
        "results": results,
        "operatorSummary": controller.memory_spine.get_operator_memory_summary(profile_user_id),
        "spinePath": str(spine_path),
    }


def run_user_workflow(
    *,
    workflow_id: str,
    user_id: str = "",
    starter_message: str = "",
    attachments: Optional[list[dict]] = None,
    log_dir: Path | str = DEFAULT_UI_LOG_DIR,
    explicit_api_key: str = "",
    ollama_model: str = "deepseek-v3.1:671b-cloud",
    ollama_api_base: str = "https://ollama.com",
    child_factory: Optional[Callable[[], object]] = None,
    release_gate_policy_mode: str = "off",
    release_gate_model_name: str = "",
) -> dict:
    registry = build_workflow_registry()
    if workflow_id not in registry:
        raise ValueError(f"Unknown workflow_id: {workflow_id}")

    run_root = Path(log_dir)
    if not run_root.is_absolute():
        run_root = ROOT / run_root
    run_root.mkdir(parents=True, exist_ok=True)
    staged_references = _stage_reference_attachments(
        attachments=list(attachments or []),
        run_root=run_root,
        workflow_id=workflow_id,
        profile_user_id=user_id.strip() or "ui-user",
    )
    handle = registry[workflow_id]
    if handle.workflow_kind == "internal_demo":
        artifact = _run_internal_workflow(
            workflow_id=workflow_id,
            user_id=user_id,
            starter_message=starter_message,
            staged_references=staged_references,
            log_dir=run_root,
            explicit_api_key=explicit_api_key,
            ollama_model=ollama_model,
            ollama_api_base=ollama_api_base,
            child_factory=child_factory,
            release_gate_policy_mode=release_gate_policy_mode,
            release_gate_model_name=release_gate_model_name,
        )
    elif handle.workflow_kind == "batch_writer" and handle.batch_definition is not None:
        artifact = run_batch_workflow(
            definition=handle.batch_definition,
            user_id=user_id,
            starter_message=starter_message,
            staged_references=staged_references,
            log_dir=run_root,
            explicit_api_key=explicit_api_key,
            resolve_api_key=resolve_ollama_api_key,
            ollama_model=ollama_model,
            ollama_api_base=ollama_api_base,
            child_factory=child_factory,
            release_gate_policy_mode=release_gate_policy_mode,
            release_gate_model_name=release_gate_model_name,
        )
    else:
        raise ValueError(f"Unsupported workflow kind: {handle.workflow_kind}")

    output_path = run_root / f"{artifact['workflowId']}_{artifact['userId']}_ui_run.json"
    output_path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    artifact["outputPath"] = str(output_path)
    artifact["runtimeReady"] = True
    return artifact


__all__ = [
    "DEFAULT_UI_LOG_DIR",
    "build_runtime_ready_payload",
    "build_user_workflow_catalog",
    "create_user_workflow",
    "inspect_spreadsheet_attachment",
    "preview_batch_records",
    "resolve_ollama_api_key",
    "suggest_workflow_mode",
    "run_user_workflow",
]
