"""Parent-owned Stage 4 acceptance checks.

Acceptance checks are frozen, deterministic assertions about the requested
artifact itself. They are separate from worker-authored tests and separate from
the command-based witness checks.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List

SUPPORTED_ACCEPTANCE_TYPES = frozenset(
    {
        "required_files_exist",
        "forbidden_paths_absent",
        "file_contains",
        "file_not_contains",
    }
)


@dataclass
class AcceptanceCheck:
    id: str
    type: str
    path: str = ""
    paths: List[str] = field(default_factory=list)
    substrings: List[str] = field(default_factory=list)
    success_notes: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        text = str(item or "").strip()
        if text:
            out.append(text)
    return out


def _new_id(index: int) -> str:
    return f"acceptance_{index:02d}"


def normalize_acceptance_check(item: Dict[str, Any], index: int) -> Dict[str, Any]:
    check_type = str(item.get("type", "") or "").strip()
    if check_type not in SUPPORTED_ACCEPTANCE_TYPES:
        return {"_error": f"acceptance check {index} uses unsupported type '{check_type or '(empty)'}'"}

    check = AcceptanceCheck(
        id=str(item.get("id", "") or _new_id(index)).strip() or _new_id(index),
        type=check_type,
        path=str(item.get("path", "") or "").strip(),
        paths=_string_list(item.get("paths", [])),
        substrings=_string_list(item.get("substrings", [])),
        success_notes=str(item.get("success_notes", "") or "").strip(),
    )

    if check_type in {"required_files_exist", "forbidden_paths_absent"} and not check.paths:
        return {"_error": f"acceptance check {index} missing paths"}
    if check_type in {"file_contains", "file_not_contains"}:
        if not check.path:
            return {"_error": f"acceptance check {index} missing path"}
        if not check.substrings:
            return {"_error": f"acceptance check {index} missing substrings"}
    return check.as_dict()


def normalize_acceptance_checks(raw_checks: Any) -> Dict[str, Any]:
    if raw_checks in (None, ""):
        return {"checks": []}
    if not isinstance(raw_checks, list):
        return {"_error": "acceptance must be a list"}
    checks: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(raw_checks, start=1):
        normalized = normalize_acceptance_check(item if isinstance(item, dict) else {}, index)
        if "_error" in normalized:
            return normalized
        base = str(normalized["id"])
        next_id = base
        suffix = 2
        while next_id in seen_ids:
            next_id = f"{base}_{suffix}"
            suffix += 1
        normalized["id"] = next_id
        seen_ids.add(next_id)
        checks.append(normalized)
    return {"checks": checks}


def infer_filename_acceptance(exact_filenames: Iterable[str]) -> List[Dict[str, Any]]:
    filenames = [str(item).strip() for item in exact_filenames if str(item).strip()]
    if not filenames:
        return []
    return [
        {
            "id": "required_output_files",
            "type": "required_files_exist",
            "paths": filenames,
            "success_notes": "Exact required output files exist in the workspace.",
        }
    ]


def _safe_join(root: str, rel: str) -> str:
    full = os.path.abspath(os.path.join(root, rel))
    if os.path.commonpath([full, root]) != root:
        raise ValueError(f"path escapes workspace: {rel}")
    return full


def _check_required_files_exist(root: str, check: Dict[str, Any]) -> Dict[str, Any]:
    found = {}
    missing = []
    for rel in list(check.get("paths", [])):
        ok = os.path.exists(_safe_join(root, str(rel)))
        found[str(rel)] = ok
        if not ok:
            missing.append(str(rel))
    status = "pass" if not missing else "fail"
    return {
        "id": str(check.get("id", "") or ""),
        "type": "required_files_exist",
        "status": status,
        "path_results": found,
        "error": "" if not missing else f"missing files: {', '.join(missing)}",
    }


def _check_forbidden_paths_absent(root: str, check: Dict[str, Any]) -> Dict[str, Any]:
    found = {}
    present = []
    for rel in list(check.get("paths", [])):
        ok = not os.path.exists(_safe_join(root, str(rel)))
        found[str(rel)] = ok
        if not ok:
            present.append(str(rel))
    status = "pass" if not present else "fail"
    return {
        "id": str(check.get("id", "") or ""),
        "type": "forbidden_paths_absent",
        "status": status,
        "path_results": found,
        "error": "" if not present else f"forbidden stale paths present: {', '.join(present)}",
    }


def _read_text(root: str, rel: str) -> str | None:
    try:
        full = _safe_join(root, rel)
        with open(full, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, ValueError):
        return None


def _check_file_contains(root: str, check: Dict[str, Any], *, inverted: bool) -> Dict[str, Any]:
    rel = str(check.get("path", "") or "")
    body = _read_text(root, rel)
    if body is None:
        return {
            "id": str(check.get("id", "") or ""),
            "type": "file_not_contains" if inverted else "file_contains",
            "status": "error",
            "path": rel,
            "matches": {},
            "error": "file unavailable",
        }
    matches = {needle: (needle in body) for needle in list(check.get("substrings", []))}
    if inverted:
        failing = [needle for needle, found in matches.items() if found]
        status = "pass" if not failing else "fail"
        error = "" if not failing else f"forbidden substrings still present: {', '.join(failing)}"
    else:
        failing = [needle for needle, found in matches.items() if not found]
        status = "pass" if not failing else "fail"
        error = "" if not failing else f"missing required substrings: {', '.join(failing)}"
    return {
        "id": str(check.get("id", "") or ""),
        "type": "file_not_contains" if inverted else "file_contains",
        "status": status,
        "path": rel,
        "matches": matches,
        "error": error,
    }


def run_acceptance_check(workspace_root: str, check: Dict[str, Any]) -> Dict[str, Any]:
    check_type = str(check.get("type", "") or "")
    if check_type == "required_files_exist":
        return _check_required_files_exist(workspace_root, check)
    if check_type == "forbidden_paths_absent":
        return _check_forbidden_paths_absent(workspace_root, check)
    if check_type == "file_contains":
        return _check_file_contains(workspace_root, check, inverted=False)
    if check_type == "file_not_contains":
        return _check_file_contains(workspace_root, check, inverted=True)
    return {
        "id": str(check.get("id", "") or ""),
        "type": check_type,
        "status": "error",
        "error": f"unsupported acceptance type: {check_type}",
    }


def run_acceptance_suite(workspace_root: str, checks: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    normalized = [dict(check) for check in checks]
    if not normalized:
        return {
            "status": "skipped",
            "checks": [],
            "summary": ["No frozen acceptance checks were defined for this build run."],
        }
    results = [run_acceptance_check(workspace_root, check) for check in normalized]
    if any(item["status"] == "error" for item in results):
        status = "error"
    elif all(item["status"] == "pass" for item in results):
        status = "pass"
    else:
        status = "fail"
    summary = [
        f"{sum(1 for item in results if item['status'] == 'pass')} / {len(results)} acceptance checks passed."
    ]
    if any(item["status"] == "fail" for item in results):
        summary.append("At least one frozen acceptance check failed.")
    if any(item["status"] == "error" for item in results):
        summary.append("At least one frozen acceptance check errored.")
    return {"status": status, "checks": results, "summary": summary}
