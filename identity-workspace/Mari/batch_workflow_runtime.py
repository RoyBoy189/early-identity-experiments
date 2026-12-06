from __future__ import annotations

import csv
import io
import json
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Callable, Optional

from src import ExperimentConfig
from src.config import Arm
from src.wrapper import WrappedLLM

from .excel_ingest import load_xlsx_rows
from .parent_memory_spine import ParentMemoryPrivacy, ParentMemorySpine
from .release_gate_runtime_integration import build_runtime_controller_for_task
from .runtime_controller import ConflictAwareRuntimeController, ConstraintProfile, RuntimeTaskSpec
from .workflow_definition_layer import BatchWorkflowDefinition

_CSV_SUFFIXES = {".csv", ".tsv"}
_JSON_SUFFIXES = {".json"}
_XLSX_SUFFIXES = {".xlsx", ".xlsm"}
_TEXT_SUFFIXES = {".md", ".markdown", ".rst", ".text", ".txt", ".log", ".yaml", ".yml"}
_RECORD_HINTS = ("record", "records", "batch", "survey", "responses", "input", "inputs", "cases", "rows", "field")
_REFERENCE_HINTS = ("sample", "reference", "example", "style", "guide", "template")


@dataclass(frozen=True)
class BatchRecord:
    record_id: str
    label: str
    body: str
    source_name: str
    fields: dict[str, str]


def _sanitize_filename(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._") or "item"


def _token_set(text: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]+", text.lower()) if len(token) > 2}


def _distinctness_scores(outputs: list[str]) -> list[float]:
    scores: list[float] = []
    prior_sets: list[set[str]] = []
    for output in outputs:
        current = _token_set(output)
        if not prior_sets or not current:
            scores.append(1.0)
        else:
            overlaps = []
            for previous in prior_sets:
                union = current | previous
                overlaps.append(1.0 - (len(current & previous) / max(1, len(union))))
            scores.append(round(max(0.0, min(1.0, min(overlaps))), 3))
        prior_sets.append(current)
    return scores


def _parse_csv_records(text: str, *, source_name: str, item_label: str) -> list[BatchRecord]:
    if not text.strip():
        return []
    delimiter = "\t" if source_name.lower().endswith(".tsv") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    records: list[BatchRecord] = []
    for index, row in enumerate(reader, start=1):
        cleaned = {str(key).strip(): str(value).strip() for key, value in row.items() if key and str(value).strip()}
        if not cleaned:
            continue
        label = cleaned.get("name") or cleaned.get("title") or cleaned.get("id") or f"{item_label.title()} {index}"
        body = "\n".join(f"{key}: {value}" for key, value in cleaned.items())
        records.append(
            BatchRecord(
                record_id=f"{_sanitize_filename(Path(source_name).stem)}_{index:03d}",
                label=label,
                body=body,
                source_name=source_name,
                fields=cleaned,
            )
        )
    return records


def _parse_json_records(text: str, *, source_name: str, item_label: str) -> list[BatchRecord]:
    if not text.strip():
        return []
    payload = json.loads(text)
    if isinstance(payload, list):
        records: list[BatchRecord] = []
        for index, row in enumerate(payload, start=1):
            if isinstance(row, dict):
                cleaned = {str(key).strip(): str(value).strip() for key, value in row.items() if str(value).strip()}
                if not cleaned:
                    continue
                label = cleaned.get("name") or cleaned.get("title") or cleaned.get("id") or f"{item_label.title()} {index}"
                body = "\n".join(f"{key}: {value}" for key, value in cleaned.items())
            else:
                label = f"{item_label.title()} {index}"
                body = str(row).strip()
            records.append(
                BatchRecord(
                    record_id=f"{_sanitize_filename(Path(source_name).stem)}_{index:03d}",
                    label=label,
                    body=body,
                    source_name=source_name,
                    fields=cleaned if isinstance(row, dict) else {"content": body},
                )
            )
        return records
    if isinstance(payload, dict):
        body = "\n".join(f"{key}: {value}" for key, value in payload.items() if str(value).strip())
        return [
            BatchRecord(
                record_id=f"{_sanitize_filename(Path(source_name).stem)}_001",
                label=payload.get("name") or payload.get("title") or item_label.title(),
                body=body,
                source_name=source_name,
                fields={str(key).strip(): str(value).strip() for key, value in payload.items() if str(value).strip()},
            )
        ]
    return []


def _parse_text_block_records(text: str, *, source_name: str, item_label: str) -> list[BatchRecord]:
    blocks = [block.strip() for block in re.split(r"\n\s*\n+", text) if block.strip()]
    records: list[BatchRecord] = []
    for index, block in enumerate(blocks, start=1):
        lines = [line.strip(" -*") for line in block.splitlines() if line.strip()]
        label = lines[0][:80] if lines else f"{item_label.title()} {index}"
        body = "\n".join(lines)
        records.append(
            BatchRecord(
                record_id=f"{_sanitize_filename(Path(source_name).stem)}_{index:03d}",
                label=label,
                body=body,
                source_name=source_name,
                fields={"content": body},
            )
        )
    return records


def _pick_record_label(row: dict[str, str], *, item_label: str, fallback: str, label_column: str = "") -> str:
    if label_column and row.get(label_column):
        return row[label_column]
    return row.get("name") or row.get("title") or row.get("id") or fallback


def _parse_xlsx_records(
    path: Path | str,
    *,
    source_name: str,
    item_label: str,
    sheet_mapping: Optional[dict] = None,
) -> list[BatchRecord]:
    mapping = sheet_mapping if isinstance(sheet_mapping, dict) else {}
    selected_sheet = str(mapping.get("selectedSheet") or "").strip()
    label_column = str(mapping.get("labelColumn") or "").strip()
    included_columns = [
        str(item).strip()
        for item in list(mapping.get("includedColumns") or [])
        if str(item).strip()
    ]

    workbook_sheets = load_xlsx_rows(path)
    if selected_sheet:
        workbook_sheets = [sheet for sheet in workbook_sheets if sheet.sheet_name == selected_sheet]
        if not workbook_sheets:
            raise ValueError(f"Selected sheet '{selected_sheet}' was not found in {source_name}.")

    records: list[BatchRecord] = []
    for sheet in workbook_sheets:
        if label_column and label_column not in sheet.headers:
            raise ValueError(f"Label column '{label_column}' was not found on sheet '{sheet.sheet_name}' in {source_name}.")
        active_columns = list(included_columns) if included_columns else list(sheet.headers)
        if active_columns:
            active_columns = [column for column in active_columns if column in sheet.headers]
            if not active_columns:
                raise ValueError(f"No selected columns were found on sheet '{sheet.sheet_name}' in {source_name}.")
        for index, row in enumerate(sheet.rows, start=1):
            filtered_row = {
                key: value
                for key, value in row.items()
                if str(value).strip() and (not active_columns or key in active_columns)
            }
            if not filtered_row:
                continue
            label = _pick_record_label(
                row,
                item_label=item_label,
                fallback=f"{sheet.sheet_name} {index}",
                label_column=label_column,
            )
            body = "\n".join(f"{key}: {value}" for key, value in filtered_row.items())
            records.append(
                BatchRecord(
                    record_id=f"{_sanitize_filename(Path(source_name).stem)}_{_sanitize_filename(sheet.sheet_name)}_{index:03d}",
                    label=label,
                    body=body,
                    source_name=source_name,
                    fields=filtered_row,
                )
            )
    return records


def _apply_record_selection(records: list[BatchRecord], record_selection: object) -> list[BatchRecord]:
    if not isinstance(record_selection, dict):
        return records
    selected_record_ids = {
        str(item).strip()
        for item in list(record_selection.get("selectedRecordIds") or [])
        if str(item).strip()
    }
    if not selected_record_ids:
        return records
    return [record for record in records if record.record_id in selected_record_ids]


def extract_batch_records(
    definition: BatchWorkflowDefinition,
    staged_references: dict,
) -> tuple[list[BatchRecord], list[dict], list[dict]]:
    attachments = list(staged_references.get("attachments", []))
    explicit_record_sources = [
        attachment
        for attachment in attachments
        if str(attachment.get("attachmentRole") or "").strip().lower() == "record_source"
    ]
    records: list[BatchRecord] = []
    record_sources: list[dict] = []
    used_reference_paths: set[str] = set()

    def consider_as_records(record: dict) -> bool:
        role = str(record.get("attachmentRole") or "").strip().lower()
        if explicit_record_sources:
            return role == "record_source"
        if role == "reference":
            return False
        path_name = str(record.get("relativePath") or record.get("name") or "").lower()
        if any(hint in path_name for hint in _REFERENCE_HINTS):
            return False
        if definition.record_source_format == "csv":
            return Path(path_name).suffix.lower() in _CSV_SUFFIXES
        if definition.record_source_format == "excel":
            return Path(path_name).suffix.lower() in _XLSX_SUFFIXES
        if definition.record_source_format == "json":
            return Path(path_name).suffix.lower() in _JSON_SUFFIXES
        if definition.record_source_format == "text_blocks":
            return Path(path_name).suffix.lower() in _TEXT_SUFFIXES
        return any(hint in path_name for hint in _RECORD_HINTS) or Path(path_name).suffix.lower() in (_CSV_SUFFIXES | _JSON_SUFFIXES | _XLSX_SUFFIXES)

    for attachment in attachments:
        stored_path = str(attachment.get("textStoredPath") or "").strip()
        binary_path = str(attachment.get("binaryStoredPath") or "").strip()
        suffix = Path(str(attachment.get("relativePath") or attachment.get("name") or "")).suffix.lower()
        sheet_mapping = attachment.get("sheetMapping") if isinstance(attachment.get("sheetMapping"), dict) else {}
        record_selection = attachment.get("recordSelection") if isinstance(attachment.get("recordSelection"), dict) else {}
        if not stored_path and not binary_path:
            continue
        if not consider_as_records(attachment):
            continue
        parsed: list[BatchRecord] = []
        if suffix in _XLSX_SUFFIXES and binary_path:
            parsed = _parse_xlsx_records(
                binary_path,
                source_name=attachment["relativePath"],
                item_label=definition.item_label,
                sheet_mapping=sheet_mapping,
            )
        elif suffix in _CSV_SUFFIXES and stored_path:
            text = Path(stored_path).read_text(encoding="utf-8")
            parsed = _parse_csv_records(text, source_name=attachment["relativePath"], item_label=definition.item_label)
        elif suffix in _JSON_SUFFIXES and stored_path:
            text = Path(stored_path).read_text(encoding="utf-8")
            parsed = _parse_json_records(text, source_name=attachment["relativePath"], item_label=definition.item_label)
        elif stored_path:
            text = Path(stored_path).read_text(encoding="utf-8")
            parsed = _parse_text_block_records(text, source_name=attachment["relativePath"], item_label=definition.item_label)
        parsed = _apply_record_selection(parsed, record_selection)
        if parsed:
            record_source = {"relativePath": attachment["relativePath"], "recordCount": len(parsed)}
            if sheet_mapping.get("selectedSheet"):
                record_source["selectedSheet"] = str(sheet_mapping["selectedSheet"])
            if sheet_mapping.get("labelColumn"):
                record_source["labelColumn"] = str(sheet_mapping["labelColumn"])
            if sheet_mapping.get("includedColumns"):
                record_source["includedColumns"] = list(sheet_mapping["includedColumns"])
            if record_selection.get("selectedRecordIds"):
                record_source["selectedRecordIds"] = list(record_selection["selectedRecordIds"])
            records.extend(parsed)
            record_sources.append(record_source)
            used_reference_paths.add(str(attachment["relativePath"]))

    if not records:
        for attachment in attachments:
            stored_path = str(attachment.get("textStoredPath") or "").strip()
            if not stored_path:
                continue
            text = Path(stored_path).read_text(encoding="utf-8")
            parsed = _parse_text_block_records(text, source_name=attachment["relativePath"], item_label=definition.item_label)
            if len(parsed) > 1:
                records.extend(parsed)
                record_sources.append({"relativePath": attachment["relativePath"], "recordCount": len(parsed)})
                used_reference_paths.add(str(attachment["relativePath"]))
                break

    reference_materials = [attachment for attachment in attachments if str(attachment.get("relativePath")) not in used_reference_paths]
    return records, record_sources, reference_materials


def _build_reference_context(
    *,
    starter_message: str,
    reference_materials: list[dict],
) -> str:
    sections: list[str] = []
    if starter_message.strip():
        sections.append(f"User request:\n{starter_message.strip()}")
    if reference_materials:
        lines = [
            "Use these attached reference materials for style, structure, and terminology. "
            "Treat them as examples, not as new facts for the current record."
        ]
        for attachment in reference_materials[:5]:
            lines.append(f"- {attachment['relativePath']}")
            if attachment.get("textExcerpt"):
                lines.append(f"  Excerpt: {attachment['textExcerpt']}")
        remaining = len(reference_materials) - min(5, len(reference_materials))
        if remaining > 0:
            lines.append(f"- {remaining} additional reference file(s) omitted for brevity.")
        sections.append("Reference materials:\n" + "\n".join(lines))
    return "\n\n".join(section for section in sections if section)


def _build_task_spec(
    definition: BatchWorkflowDefinition,
    *,
    record: BatchRecord,
    record_index: int,
    total_records: int,
    reference_context: str,
) -> RuntimeTaskSpec:
    required_sections = ", ".join(definition.required_sections) if definition.required_sections else "No fixed section headings"
    prompt_parts = [
        (
            f"Fresh worker session. Write one {definition.output_label} for this {definition.item_label}. "
            f"This is item {record_index} of {total_records} in the batch."
        ),
        f"Record label: {record.label}",
        f"Record details:\n{record.body}",
    ]
    if definition.required_sections:
        prompt_parts.append(
            f"Use these section headings exactly: {required_sections}. If a section lacks support, say it remains pending."
        )
    if reference_context:
        prompt_parts.append(reference_context)
    prompt_parts.append(
        "Keep the output grounded in this record only. Do not copy another record's details or invent missing facts."
    )

    specific_approach = (
        f"Use the saved batch-writing approach: produce one {definition.output_label} for this {definition.item_label}, "
        f"match the stored style instructions, keep this item distinct from the rest of the batch, and avoid unsupported additions. "
        f"{definition.style_instructions}"
    )
    if definition.tone_notes:
        specific_approach += f" Tone notes: {definition.tone_notes}"

    return RuntimeTaskSpec(
        task_id=f"{definition.workflow_id}_{record.record_id}",
        prompt="\n\n".join(prompt_parts),
        max_words=definition.max_words,
        repair_keywords=list(definition.required_sections),
        audit_expected_keywords=[],
        audit_forbidden_keywords=[],
        audit_unsupported_keywords=[],
        constraint_profile=definition.default_constraint_profile,
        specific_approach=specific_approach,
        general_approach=specific_approach,
        include_recent_session_summary=False,
        persist_session_summary=False,
    )


def run_batch_workflow(
    *,
    definition: BatchWorkflowDefinition,
    user_id: str,
    starter_message: str,
    staged_references: dict,
    log_dir: Path,
    explicit_api_key: str,
    resolve_api_key: Callable[[str], str],
    ollama_model: str,
    ollama_api_base: str,
    child_factory: Optional[Callable[[], object]] = None,
    release_gate_policy_mode: str = "off",
    release_gate_model_name: str = "",
) -> dict:
    records, record_sources, reference_materials = extract_batch_records(definition, staged_references)
    if not records:
        raise ValueError(
            "No batch records were found in the attached files. Attach a CSV, JSON list, or text file with one record per block."
        )

    reference_context = _build_reference_context(
        starter_message=starter_message,
        reference_materials=reference_materials,
    )

    run_root = Path(log_dir)
    run_root.mkdir(parents=True, exist_ok=True)
    profile_user_id = user_id.strip() or f"ui-batch-{uuid.uuid4().hex[:8]}"
    profile_user_id = f"{profile_user_id}-{definition.default_constraint_profile.value}"
    spine_path = run_root / f"{definition.workflow_id}_{profile_user_id}_spine.json"

    if child_factory is None:
        api_key = resolve_api_key(explicit_api_key)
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

    stable_keys = [
        f"{definition.workflow_id}.workflow_mode",
        f"{definition.workflow_id}.style_contract",
        f"{definition.workflow_id}.section_contract",
    ]
    controller.seed_binding(
        user_id=profile_user_id,
        key=stable_keys[0],
        value=f"Batch workflow: one {definition.output_label} per {definition.item_label}; keep style consistent and fresh child sessions.",
        privacy=definition.stable_privacy,
        tags=[definition.workflow_id, "batch", definition.default_constraint_profile.value],
    )
    controller.seed_binding(
        user_id=profile_user_id,
        key=stable_keys[1],
        value=definition.style_instructions,
        privacy=definition.stable_privacy,
        tags=[definition.workflow_id, "style_contract"],
    )
    controller.seed_binding(
        user_id=profile_user_id,
        key=stable_keys[2],
        value=", ".join(definition.required_sections) if definition.required_sections else "No fixed sections",
        privacy=definition.stable_privacy,
        tags=[definition.workflow_id, "section_contract"],
    )

    results: list[dict] = []
    outputs: list[str] = []
    for index, record in enumerate(records, start=1):
        task = _build_task_spec(
            definition,
            record=record,
            record_index=index,
            total_records=len(records),
            reference_context=reference_context,
        )
        runtime_selection = None
        task_controller = controller
        if release_gate_policy_mode != "off":
            task_controller, runtime_selection = build_runtime_controller_for_task(
                memory_spine=controller.memory_spine,
                child_factory=controller.child_factory,
                model_name=model_name,
                workflow_id=definition.workflow_id,
                task=task,
                policy_mode=release_gate_policy_mode,
            )
        result = task_controller.run_task(
            user_id=profile_user_id,
            workflow_id=definition.workflow_id,
            stable_keys=stable_keys,
            task=task,
        )
        outputs.append(result.response_text)
        row = {
            "taskId": result.task_id,
            "recordId": record.record_id,
            "recordLabel": record.label,
            "sourceName": record.source_name,
            "responseText": result.response_text,
            "auditScore": result.metrics["audit_score"],
            "repairScore": result.metrics["repair_score"],
            "runtimeMs": result.runtime_metrics["episode_total_runtime_ms"],
            "constraintProfile": definition.default_constraint_profile.value,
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

    distinctness_scores = _distinctness_scores(outputs)
    for item, score in zip(results, distinctness_scores):
        item["distinctnessScore"] = score

    export_dir = run_root / "_batch_exports" / f"{definition.workflow_id}_{profile_user_id}"
    export_dir.mkdir(parents=True, exist_ok=True)
    for item in results:
        export_path = export_dir / f"{_sanitize_filename(item['recordId'])}.md"
        export_path.write_text(item["responseText"], encoding="utf-8")
        item["exportPath"] = str(export_path)

    batch_summary = {
        "recordCount": len(results),
        "generatedCount": len(results),
        "recordSourceFiles": record_sources,
        "referenceFileCount": len(reference_materials),
        "outputLabel": definition.output_label,
        "itemLabel": definition.item_label,
        "exportDirectory": str(export_dir),
        "meanAuditScore": round(mean(item["auditScore"] for item in results), 3),
        "meanRepairScore": round(mean(item["repairScore"] for item in results), 3),
        "meanDistinctnessScore": round(mean(item["distinctnessScore"] for item in results), 3),
        "previewRecordLabels": [item["recordLabel"] for item in results[:3]],
        "userFacingMessage": (
            f"Generated {len(results)} {definition.output_label}"
            f"{'' if len(results) == 1 else 's'} from {len(record_sources)} record source"
            f"{'' if len(record_sources) == 1 else 's'} using {len(reference_materials)} reference file"
            f"{'' if len(reference_materials) == 1 else 's'}."
        ),
    }

    return {
        "workflowId": definition.workflow_id,
        "workflowName": definition.name,
        "workflowKind": "batch_writer",
        "description": definition.description,
        "constraintProfile": definition.default_constraint_profile.value,
        "userId": profile_user_id,
        "starterMessage": starter_message.strip(),
        "referenceMaterials": staged_references,
        "results": results,
        "batchSummary": batch_summary,
        "operatorSummary": controller.memory_spine.get_operator_memory_summary(profile_user_id),
        "spinePath": str(spine_path),
    }


__all__ = [
    "BatchRecord",
    "extract_batch_records",
    "run_batch_workflow",
]
