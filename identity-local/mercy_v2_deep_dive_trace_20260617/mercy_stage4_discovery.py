"""Lightweight parent-owned Stage 4 discovery for local artifacts.

This is not a research lane. It is a pre-build inspection pass that helps the
parent ground planning when the goal references local artifacts such as images
or PDFs.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, Iterable, List, Sequence

import mercy_document_child as mdc

_ARTIFACT_RE = re.compile(
    r"([A-Za-z]:[\\/][^\s\"'<>|]+|(?:\.{0,2}[\\/])?[A-Za-z0-9_./\\-]+\.(?:png|jpg|jpeg|webp|pdf|txt|md|csv|json))",
    flags=re.IGNORECASE,
)

_IMAGE_MIME_BY_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}

_IGNORE_LINE_SUBSTRINGS = (
    "statements of",
    "substantially all disclosures",
    "omitted",
    "for the periods indicated below",
    "these financial statements",
    "engagement, and no assurance",
)

_CALENDAR_MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def _clean_list(items: Iterable[str]) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _resolve_goal_paths(goal: str, workdir: str) -> List[str]:
    candidates: List[str] = []
    for match in _ARTIFACT_RE.finditer(str(goal or "")):
        raw = match.group(1).strip().strip("()[]{}<>\"'`,.;:")
        if not raw:
            continue
        norm = raw.replace("\\", "/")
        if os.path.isabs(raw):
            candidate = raw
        else:
            candidate = os.path.join(workdir, norm)
        if os.path.exists(candidate):
            candidates.append(os.path.abspath(candidate))
    return _clean_list(candidates)


def _read_text_artifact(path: str) -> Dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read(12_000)
    except (OSError, UnicodeDecodeError):
        return {"kind": "text_artifact", "path": path, "status": "error", "text": "", "warnings": ["text_unreadable"]}
    return {
        "kind": "text_artifact",
        "path": path,
        "status": "ok",
        "text": text,
        "warnings": [],
    }


def _ocr_artifact(path: str, mime_type: str) -> Dict[str, Any]:
    result = mdc.ocr_document(path, mime_type)
    return {
        "kind": "document_artifact",
        "path": path,
        "status": str(result.get("status", "") or ""),
        "text": str(result.get("text", "") or ""),
        "warnings": [str(item) for item in (result.get("warnings") or [])],
        "engine_used": str(result.get("engine_used", "") or ""),
        "fallback_used": bool(result.get("fallback_used", False)),
        "page_count": int(result.get("page_count", 0) or 0),
    }


def _artifact_record(path: str) -> Dict[str, Any]:
    ext = os.path.splitext(path)[1].lower()
    if ext in _IMAGE_MIME_BY_EXT:
        return _ocr_artifact(path, _IMAGE_MIME_BY_EXT[ext])
    return _read_text_artifact(path)


def _looks_like_label(line: str) -> bool:
    text = str(line or "").strip()
    lowered = text.lower()
    if not text:
        return False
    if len(text) > 48:
        return False
    if any(ch.isdigit() for ch in text):
        return False
    if "%" in text or "," in text:
        return False
    if any(fragment in lowered for fragment in _IGNORE_LINE_SUBSTRINGS):
        return False
    words = [piece for piece in text.split() if piece]
    if not (1 <= len(words) <= 5):
        return False
    if words and words[0].lower() in {"one", "for", "these"}:
        return False
    return True


def _discover_row_labels(text: str) -> List[str]:
    labels: List[str] = []
    section_started = False
    for raw in str(text or "").splitlines():
        line = raw.strip()
        lowered = line.lower()
        if lowered in {"revenues", "expenses"}:
            section_started = True
            continue
        if not section_started:
            continue
        if "these financial statements" in lowered:
            break
        if not _looks_like_label(line):
            continue
        labels.append(line)
    return _clean_list(labels)


def _default_xlsx_filenames(spec: Dict[str, Any]) -> List[str]:
    formats = {str(item).strip().lower() for item in list(spec.get("artifact_formats", []) or [])}
    if "xlsx" not in formats:
        return []
    interface_shape = str(spec.get("interface_shape", "") or "").strip().lower()
    existing = [str(item).strip() for item in list(spec.get("exact_filenames", []) or []) if str(item).strip()]
    files: List[str] = list(existing)
    if not any(item.lower().endswith(".xlsx") for item in files):
        files.append("generated_spreadsheet.xlsx")
    if interface_shape in {"script", "cli", ""} and not any(item.lower().endswith(".py") for item in files):
        files.append("build_generated_spreadsheet.py")
    return files


def _worksheet_name_from_discovery(spec: Dict[str, Any], row_labels: Sequence[str]) -> str:
    existing = str(spec.get("worksheet_name", "") or "").strip()
    if existing:
        return existing
    if row_labels:
        return "Generated Spreadsheet"
    return ""


def _normalized_month_columns(spec: Dict[str, Any]) -> List[str]:
    existing = [str(item).strip() for item in list(spec.get("required_columns", []) or []) if str(item).strip()]
    lowered = {item.lower() for item in existing}
    found = [month for month in _CALENDAR_MONTHS if month.lower() in lowered]
    return found if len(found) >= 3 else []


def _method_hints(spec: Dict[str, Any], artifact_records: Sequence[Dict[str, Any]]) -> List[str]:
    hints: List[str] = []
    formats = {str(item).strip().lower() for item in list(spec.get("artifact_formats", []) or [])}
    if "xlsx" in formats:
        hints.append("Use openpyxl to create a real XLSX workbook file, not placeholder text or base64 output.")
    if any(record.get("kind") == "document_artifact" for record in artifact_records):
        hints.append("Ground row labels, headers, and structure on the discovered local artifact text before inventing defaults.")
    return _clean_list(hints)


def _planner_packet(
    goal: str,
    spec: Dict[str, Any],
    artifact_records: Sequence[Dict[str, Any]],
    *,
    row_labels: Sequence[str],
    worksheet_name: str,
    exact_filenames: Sequence[str],
    method_hints: Sequence[str],
) -> str:
    lines: List[str] = [
        goal.strip(),
        "",
        "PARENT DISCOVERY PACKET (grounded local context):",
    ]
    for record in artifact_records:
        rel = str(record.get("path", "") or "")
        warnings = ", ".join(str(item) for item in (record.get("warnings") or [])) or "none"
        lines.append(f"- inspected local artifact: {rel}")
        lines.append(f"  status: {record.get('status', '')}")
        if record.get("engine_used"):
            lines.append(f"  extraction engine: {record.get('engine_used')}")
        lines.append(f"  warnings: {warnings}")
        text = str(record.get("text", "") or "").strip()
        if text:
            preview = " ".join(text.split())[:800]
            lines.append(f"  extracted text preview: {preview}")
    if row_labels:
        lines.append("- discovered candidate row labels:")
        for label in row_labels:
            lines.append(f"  - {label}")
    if worksheet_name:
        lines.append(f"- parent default worksheet name: {worksheet_name}")
    if exact_filenames:
        lines.append("- parent default exact filenames:")
        for name in exact_filenames:
            lines.append(f"  - {name}")
    if method_hints:
        lines.append("- method hints:")
        for hint in method_hints:
            lines.append(f"  - {hint}")
    lines.append(
        "- treat this packet as grounded local context; do not invent a different schema if the discovered artifact already provides one."
    )
    return "\n".join(lines).strip()


def discover_project_context(goal: str, workdir: str, *, intake_spec: Dict[str, Any] | None = None) -> Dict[str, Any]:
    spec = dict(intake_spec or {})
    artifact_paths = _resolve_goal_paths(goal, workdir)
    if not artifact_paths:
        return {
            "status": "none",
            "artifact_paths": [],
            "artifacts": [],
            "spec_updates": {},
            "method_hints": [],
            "planner_packet": "",
            "notes_for_user": "No local artifact references were discovered in the build goal.",
        }

    artifacts = [_artifact_record(path) for path in artifact_paths]
    text_chunks = [str(record.get("text", "") or "") for record in artifacts if str(record.get("text", "") or "").strip()]
    merged_text = "\n".join(text_chunks)
    discovered_rows = _discover_row_labels(merged_text)
    exact_filenames = _clean_list(list(spec.get("exact_filenames", []) or []))
    default_filenames = _default_xlsx_filenames(spec)
    exact_filenames = _clean_list(exact_filenames + default_filenames)
    worksheet_name = _worksheet_name_from_discovery(spec, discovered_rows)
    method_hints = _method_hints(spec, artifacts)
    normalized_months = _normalized_month_columns(spec)

    spec_updates: Dict[str, Any] = {}
    if discovered_rows and not list(spec.get("required_row_labels", []) or []):
        spec_updates["required_row_labels"] = discovered_rows
    if worksheet_name and not str(spec.get("worksheet_name", "") or "").strip():
        spec_updates["worksheet_name"] = worksheet_name
    current_exact = _clean_list(list(spec.get("exact_filenames", []) or []))
    if exact_filenames and set(exact_filenames) != set(current_exact):
        spec_updates["exact_filenames"] = exact_filenames
    if normalized_months and normalized_months != list(spec.get("required_columns", []) or []):
        spec_updates["required_columns"] = normalized_months
    if "openpyxl" not in {str(item).strip().lower() for item in list(spec.get("allowed_libs", []) or [])} and "xlsx" in {
        str(item).strip().lower() for item in list(spec.get("artifact_formats", []) or [])
    }:
        spec_updates["allowed_libs"] = _clean_list(list(spec.get("allowed_libs", []) or []) + ["openpyxl"])

    return {
        "status": "ok",
        "artifact_paths": artifact_paths,
        "artifacts": artifacts,
        "spec_updates": spec_updates,
        "method_hints": method_hints,
        "planner_packet": _planner_packet(
            goal,
            spec,
            artifacts,
            row_labels=spec_updates.get("required_row_labels", list(spec.get("required_row_labels", []) or [])),
            worksheet_name=str(spec_updates.get("worksheet_name", "") or spec.get("worksheet_name", "") or ""),
            exact_filenames=spec_updates.get("exact_filenames", exact_filenames),
            method_hints=method_hints,
        ),
        "notes_for_user": "The parent inspected local artifacts referenced in the goal and turned the findings into grounded planning context.",
    }
