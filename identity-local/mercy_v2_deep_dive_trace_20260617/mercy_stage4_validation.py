"""Parent-owned Stage 4 validation witness.

Workers may propose code and tests, but they never certify success. This module
owns the deterministic witness layer that runs real validation commands against
the promoted workspace snapshot after the build waves finish.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Sequence

from mercy_stage4_acceptance import run_acceptance_suite

ALLOWED_EXECUTABLES = frozenset({"python", "pytest", "node", "npm", "uv", "cargo", "go", "dotnet"})
DEFAULT_TIMEOUT_SEC = 120

_SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv"}


@dataclass
class ValidationCheck:
    id: str
    argv: List[str]
    cwd: str = "."
    timeout_sec: int = DEFAULT_TIMEOUT_SEC
    required_artifacts: List[str] = field(default_factory=list)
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


def _new_check_id(index: int) -> str:
    return f"validation_{index:02d}"


def normalize_validation_check(item: Dict[str, Any], index: int) -> Dict[str, Any]:
    raw_argv = item.get("argv")
    argv = _string_list(raw_argv)
    if not argv:
        return {"_error": f"validation check {index} missing argv"}
    exe = argv[0].strip().lower()
    if exe not in ALLOWED_EXECUTABLES:
        return {"_error": f"validation check {index} uses disallowed command '{argv[0]}'"}
    timeout_raw = item.get("timeout_sec", DEFAULT_TIMEOUT_SEC)
    try:
        timeout_sec = int(timeout_raw)
    except (TypeError, ValueError):
        timeout_sec = DEFAULT_TIMEOUT_SEC
    if timeout_sec <= 0:
        timeout_sec = DEFAULT_TIMEOUT_SEC
    check = ValidationCheck(
        id=str(item.get("id", "") or _new_check_id(index)).strip() or _new_check_id(index),
        argv=argv,
        cwd=str(item.get("cwd", ".") or ".").strip() or ".",
        timeout_sec=timeout_sec,
        required_artifacts=_string_list(item.get("required_artifacts", [])),
        success_notes=str(item.get("success_notes", "") or "").strip(),
    )
    return check.as_dict()


def normalize_validation_checks(raw_checks: Any) -> Dict[str, Any]:
    if raw_checks in (None, ""):
        return {"checks": []}
    if not isinstance(raw_checks, list):
        return {"_error": "validation must be a list"}
    checks: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(raw_checks, start=1):
        normalized = normalize_validation_check(item if isinstance(item, dict) else {}, index)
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


def infer_validation_check_from_worker(child: Dict[str, Any], index: int) -> Dict[str, Any]:
    task = str(child.get("task", "") or "").strip()
    lowered = task.lower()
    if not task:
        return {"_error": f"validation-like child {index} has no task"}

    argv: List[str] | None = None
    if "pytest" in lowered:
        argv = ["pytest", "-q"]
    elif "unittest" in lowered:
        argv = ["python", "-m", "unittest", "discover", "-p", "test_*.py"]
    elif "cargo test" in lowered:
        argv = ["cargo", "test"]
    elif "go test" in lowered:
        argv = ["go", "test", "./..."]
    elif "dotnet test" in lowered:
        argv = ["dotnet", "test"]
    elif "npm test" in lowered:
        argv = ["npm", "test"]
    elif "run tests" in lowered or "validate" in lowered or "confirm pass" in lowered:
        argv = ["python", "-m", "unittest", "discover", "-p", "test_*.py"]

    if not argv:
        child_id = str(child.get("id", "") or f"child_{index}")
        return {"_error": f"validation-like child '{child_id}' could not be converted into a deterministic validation command"}

    return ValidationCheck(
        id=f"from_{str(child.get('id', '') or _new_check_id(index)).strip()}",
        argv=argv,
        cwd=".",
        timeout_sec=DEFAULT_TIMEOUT_SEC,
        required_artifacts=[],
        success_notes=str(child.get("expected_output", "") or "").strip(),
    ).as_dict()


def clone_workspace_snapshot(source_root: str, *, prefix: str = "validation_") -> str:
    base_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runtime_state", "stage4_validation")
    os.makedirs(base_dir, exist_ok=True)
    target = tempfile.mkdtemp(prefix=prefix, dir=base_dir)
    for dirpath, dirnames, filenames in os.walk(source_root):
        dirnames[:] = [name for name in dirnames if name not in _SKIP_DIRS]
        rel_dir = os.path.relpath(dirpath, source_root)
        out_dir = target if rel_dir == "." else os.path.join(target, rel_dir)
        os.makedirs(out_dir, exist_ok=True)
        for filename in filenames:
            src = os.path.join(dirpath, filename)
            dst = os.path.join(out_dir, filename)
            shutil.copy2(src, dst)
    return target


def cleanup_validation_sandbox(path: str, *, keep: bool) -> None:
    if keep:
        return
    shutil.rmtree(path, ignore_errors=True)


def _safe_join(root: str, rel: str) -> str:
    full = os.path.abspath(os.path.join(root, rel))
    if os.path.commonpath([full, root]) != root:
        raise ValueError(f"path escapes validation sandbox: {rel}")
    return full


def _rewrite_argv(argv: Sequence[str]) -> List[str]:
    raw = [str(item) for item in argv]
    if not raw:
        return []
    exe = raw[0].lower()
    if exe == "python":
        return [sys.executable, *raw[1:]]
    if exe == "pytest":
        return [sys.executable, "-m", "pytest", *raw[1:]]
    return raw


def run_validation_check(sandbox_root: str, check: Dict[str, Any]) -> Dict[str, Any]:
    started = time.time()
    argv = _rewrite_argv(check.get("argv", []))
    cwd_rel = str(check.get("cwd", ".") or ".").strip() or "."
    cwd = _safe_join(sandbox_root, cwd_rel)
    timeout_sec = int(check.get("timeout_sec", DEFAULT_TIMEOUT_SEC) or DEFAULT_TIMEOUT_SEC)
    result: Dict[str, Any] = {
        "id": str(check.get("id", "") or ""),
        "argv": list(check.get("argv", [])),
        "cwd": cwd_rel,
        "exit_code": None,
        "stdout": "",
        "stderr": "",
        "duration_ms": 0,
        "required_artifacts": list(check.get("required_artifacts", [])),
        "required_artifacts_found": {},
        "status": "error",
    }
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout_sec,
            check=False,
        )
        result["exit_code"] = proc.returncode
        result["stdout"] = proc.stdout
        result["stderr"] = proc.stderr
    except subprocess.TimeoutExpired as exc:
        result["stdout"] = exc.stdout or ""
        result["stderr"] = exc.stderr or ""
        result["duration_ms"] = round((time.time() - started) * 1000)
        result["status"] = "error"
        result["error"] = f"timeout after {timeout_sec}s"
        return result
    except FileNotFoundError as exc:
        result["duration_ms"] = round((time.time() - started) * 1000)
        result["status"] = "error"
        result["error"] = f"command unavailable: {exc}"
        return result
    except Exception as exc:  # noqa: BLE001
        result["duration_ms"] = round((time.time() - started) * 1000)
        result["status"] = "error"
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result

    missing_artifacts = False
    artifact_map: Dict[str, bool] = {}
    for rel in list(check.get("required_artifacts", [])):
        found = os.path.exists(_safe_join(sandbox_root, str(rel)))
        artifact_map[str(rel)] = found
        if not found:
            missing_artifacts = True
    result["required_artifacts_found"] = artifact_map
    result["duration_ms"] = round((time.time() - started) * 1000)
    if result["exit_code"] == 0 and not missing_artifacts:
        result["status"] = "pass"
    else:
        result["status"] = "fail"
    return result


def _cross_artifact_pass(sandbox_root: str, checks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Track 2a live wiring: derive the deliverable set from the approved
    checks (the documents scaffold attaches one `verify_document::<path>`
    check per deliverable) and verify produced data files against the
    produced schema documents (enum membership). Conservative no-op unless
    the bundle is documents-shaped (>=1 .md and >=1 .jsonl/.csv)."""
    rels: List[str] = []
    for check in checks:
        check_id = str(check.get("id", "") or "")
        if check_id.startswith("verify_document::"):
            rels.append(check_id.split("::", 1)[1])
        for rel in list(check.get("required_artifacts", []) or []):
            rels.append(str(rel))
    rels = list(dict.fromkeys(rel for rel in rels if rel))
    if not any(rel.lower().endswith(".md") for rel in rels):
        return []
    if not any(rel.lower().endswith((".jsonl", ".csv")) for rel in rels):
        return []
    from mercy_cross_artifact import check_cross_artifact_consistency  # noqa: PLC0415
    out: List[Dict[str, Any]] = []
    for item in check_cross_artifact_consistency(sandbox_root, rels):
        out.append({
            "id": str(item.get("id", "") or ""),
            "argv": [],
            "cwd": ".",
            "exit_code": None,
            "stdout": "",
            "stderr": "",
            "duration_ms": 0,
            "required_artifacts": [],
            "required_artifacts_found": {},
            "status": "pass" if item.get("status") == "pass" else "fail",
            "kind": "cross_artifact",
            "error": str(item.get("error", "") or ""),
        })
    return out


def run_validation_suite(workspace_root: str, checks: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    normalized = [dict(check) for check in checks]
    if not normalized:
        return {
            "status": "skipped",
            "checks": [],
            "summary": ["No validation checks were approved for this build run."],
        }
    sandbox_root = clone_workspace_snapshot(workspace_root)
    results: List[Dict[str, Any]] = []
    try:
        for check in normalized:
            results.append(run_validation_check(sandbox_root, check))
        results.extend(_cross_artifact_pass(sandbox_root, normalized))
    finally:
        cleanup_validation_sandbox(sandbox_root, keep=False)

    return _validation_report(results)


def _validation_report(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    if any(item["status"] == "error" for item in results):
        status = "error"
    elif results and all(item["status"] == "pass" for item in results):
        status = "pass"
    else:
        status = "fail"

    summary = [
        f"{sum(1 for item in results if item['status'] == 'pass')} / {len(results)} validation checks passed."
    ]
    if any(item["status"] == "fail" for item in results):
        summary.append("At least one validation check failed.")
    if any(item["status"] == "error" for item in results):
        summary.append("At least one validation check errored.")
    return {"status": status, "checks": results, "summary": summary}


def run_validation_bundle(
    workspace_root: str,
    checks: Iterable[Dict[str, Any]],
    acceptance_checks: Iterable[Dict[str, Any]],
) -> Dict[str, Any]:
    normalized_checks = [dict(check) for check in checks]
    sandbox_root = clone_workspace_snapshot(workspace_root)
    try:
        if normalized_checks:
            results = [run_validation_check(sandbox_root, check) for check in normalized_checks]
            results.extend(_cross_artifact_pass(sandbox_root, normalized_checks))
            witness = _validation_report(results)
        else:
            witness = {
                "status": "skipped",
                "checks": [],
                "summary": ["No validation checks were approved for this build run."],
            }
        acceptance = run_acceptance_suite(sandbox_root, acceptance_checks)
    finally:
        cleanup_validation_sandbox(sandbox_root, keep=False)
    statuses = [item for item in (witness.get("status"), acceptance.get("status")) if item and item != "skipped"]
    if not statuses:
        status = "skipped"
    elif "error" in statuses:
        status = "error"
    elif all(item == "pass" for item in statuses):
        status = "pass"
    else:
        status = "fail"
    summary = list(witness.get("summary", [])) + list(acceptance.get("summary", []))
    return {
        "status": status,
        "witness": witness,
        "acceptance": acceptance,
        "summary": summary,
    }
