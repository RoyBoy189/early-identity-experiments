"""Stage 4 worker scheduler and preview helpers.

This module is intentionally separate from core M4 Kairos. M4 stays the narrow
single-turn router for the canonical bridge path; Stage 4 gets its own planning
and dependency-wave seam for true spawned workers.
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Sequence

from mercy_agent import EXECUTOR_MODEL, Workspace, _strip_fence, chat_with_executor
from mercy_stage4_acceptance import normalize_acceptance_checks
from mercy_stage4_validation import infer_validation_check_from_worker, normalize_validation_checks

_HERE = os.path.dirname(os.path.abspath(__file__))

MAX_CHILDREN = 8
DEFAULT_MAX_PARALLEL = 2


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass
class WorkerSpec:
    id: str
    role: str
    task: str
    depends_on: List[str] = field(default_factory=list)
    expected_output: str = ""
    mode: str = "build"
    source_id: str = ""
    source_kind: str = ""
    locator: str = ""
    rationale: str = ""
    coverage_paths: List[str] = field(default_factory=list)
    owned_paths: List[str] = field(default_factory=list)
    required_outputs: List[str] = field(default_factory=list)
    forbidden_stale_paths: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "role": self.role,
            "task": self.task,
            "depends_on": list(self.depends_on),
            "expected_output": self.expected_output,
            "mode": self.mode,
            "source_id": self.source_id,
            "source_kind": self.source_kind,
            "locator": self.locator,
            "rationale": self.rationale,
            "coverage_paths": list(self.coverage_paths),
            "owned_paths": list(self.owned_paths),
            "required_outputs": list(self.required_outputs),
            "forbidden_stale_paths": list(self.forbidden_stale_paths),
        }


PLANNER_SYSTEM = """You are the Stage 4 scheduling brain of a parent Mercy runtime.
Decompose the GOAL into a small ordered set of worker tasks that can run in
dependency waves.

Return ONLY JSON:
{
  "rationale": "one short sentence",
  "children": [
    {
      "id": "snake_id",
      "role": "short role",
      "task": "one concrete assigned task",
      "depends_on": ["prior_child_id"],
      "expected_output": "checkable artifact",
      "mode": "build",
      "owned_paths": ["exact/relative/path.py"],
      "required_outputs": ["exact/relative/path.py"],
      "forbidden_stale_paths": ["old/obsolete_file.py"]
    }
  ],
  "validation": [
    {
      "id": "check_name",
      "argv": ["python", "-m", "unittest", "discover", "-p", "test_*.py"],
      "cwd": ".",
      "timeout_sec": 120,
      "required_artifacts": [],
      "success_notes": "what passing this proves"
    }
  ]
}

Rules:
- Every child does ONE thing only.
- Use depends_on to express execution order instead of prose.
- Keep tasks non-overlapping.
- Prefer 2-5 children.
- mode must be "build" for normal implementation tasks.
- Workers may write tests, but workers may NOT be assigned to run tests,
  validate, or certify success. Put real deterministic validation commands only
  in the top-level validation list.
- Prefer exact owned_paths when the task targets named files.
- Test-writing children must own test files only.
- README/documentation children must own README/docs files only.
- Repair children must own only the exact failing file(s); they must not also
  write future-wave files such as tests or README.
- Honor existing project decisions and files.
"""


def _infer_paths_from_text(*parts: str) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for part in parts:
        for token in part.replace("\\", "/").split():
            if "." not in token:
                continue
            cleaned = token.strip("()[]{}<>\"'`,.:;")
            if "/" in cleaned or "." in cleaned:
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    out.append(cleaned)
    return out


def plan_worker_graph(goal: str, decisions: List[str], workspace: Workspace) -> Dict[str, Any]:
    files = workspace.list_files()
    decisions_block = "\n".join(f"- {d}" for d in decisions) if decisions else "(none yet)"
    files_block = "\n".join(files) if files else "(empty project)"
    user = (
        f"GOAL:\n{goal}\n\n"
        f"EXISTING DECISIONS:\n{decisions_block}\n\n"
        f"EXISTING FILES:\n{files_block}\n\n"
        "Emit the worker-graph JSON now."
    )
    try:
        raw = _strip_fence(
            chat_with_executor(
                PLANNER_SYSTEM,
                user,
                model=EXECUTOR_MODEL,
                temperature=0.2,
                max_tokens=1400,
            )
        )
    except Exception as exc:  # pragma: no cover
        return {"_error": f"planner call failed: {exc}"}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"_error": "planner did not return valid JSON", "raw": raw[:400]}


def _string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        text = str(item or "").strip()
        if text:
            out.append(text)
    return out


def _is_test_path(path: str) -> bool:
    lowered = path.replace("\\", "/").lower()
    name = os.path.basename(lowered)
    return name.startswith("test_") or "/tests/" in lowered or lowered.endswith("_test.py")


def _is_readme_path(path: str) -> bool:
    return os.path.basename(path).lower() in {"readme", "readme.md", "readme.txt"}


def _canonical_role(role: str, task: str, owned_paths: List[str], expected_output: str) -> str:
    lowered_role = role.lower()
    lowered_task = task.lower()
    lowered_expected = expected_output.lower()
    candidate_paths = owned_paths or _infer_paths_from_text(task, expected_output)
    if "repair" in lowered_role or lowered_task.startswith("full rewrite required") or lowered_task.startswith("narrow repair only"):
        return "repair_worker"
    if candidate_paths and all(_is_test_path(path) for path in candidate_paths):
        return "test_writer"
    if candidate_paths and all(_is_readme_path(path) for path in candidate_paths):
        return "readme_writer"
    if any(token in lowered_role for token in ("readme", "documentation", "docs")) or _is_readme_path(lowered_expected):
        return "readme_writer"
    if "test" in lowered_role or _is_test_path(lowered_expected):
        return "test_writer"
    if any(token in lowered_role for token in ("analy", "inspect", "review")) and not candidate_paths:
        return "analysis_worker"
    if any(token in lowered_task for token in ("analyze", "inspect", "review current", "describe current")) and not candidate_paths:
        return "analysis_worker"
    return role


def _validation_referenced_paths(check: Dict[str, Any]) -> List[str]:
    refs: List[str] = []
    for raw in list(check.get("argv", []) or []):
        text = str(raw or "").strip()
        lowered = text.lower()
        if (
            text
            and "." in text
            and "*" not in text
            and "?" not in text
            and not text.startswith("-")
            and any(
                lowered.endswith(ext)
                for ext in (
                    ".py",
                    ".js",
                    ".ts",
                    ".tsx",
                    ".go",
                    ".rs",
                    ".cs",
                    ".sh",
                    ".txt",
                    ".json",
                    ".yaml",
                    ".yml",
                    ".toml",
                    ".ini",
                    ".csv",
                )
            )
        ):
            refs.append(text)
    return refs


def _looks_like_generic_test_runner(check: Dict[str, Any]) -> bool:
    argv = [str(item or "").strip().lower() for item in list(check.get("argv", []) or [])]
    joined = " ".join(argv)
    return "pytest" in argv or ("unittest" in joined and "discover" in argv)


def enrich_plan_with_acceptance_constraints(plan: Dict[str, Any]) -> Dict[str, Any]:
    updated = dict(plan or {})
    acceptance = list(updated.get("acceptance") or [])
    forbidden_paths: List[str] = []
    for check in acceptance:
        if str(check.get("type", "") or "") == "forbidden_paths_absent":
            forbidden_paths.extend(_string_list(check.get("paths", [])))
    if not forbidden_paths:
        return updated
    children: List[Dict[str, Any]] = []
    for child in list(updated.get("children") or []):
        child_copy = dict(child)
        existing = _string_list(child_copy.get("forbidden_stale_paths", []))
        child_copy["forbidden_stale_paths"] = sorted(set(existing + forbidden_paths))
        children.append(child_copy)
    updated["children"] = children
    return updated


def normalize_worker_spec(item: Dict[str, Any], index: int) -> WorkerSpec:
    raw_id = str(item.get("id", "") or f"child_{index}")
    child_id = raw_id.strip().replace(" ", "_") or f"child_{index}"
    mode = str(item.get("mode", "build") or "build").strip().lower()
    if mode not in {"build", "recon"}:
        mode = "build"
    role = str(item.get("role", "") or f"{mode}_worker").strip() or f"{mode}_worker"
    task = str(item.get("task", "") or "").strip()
    expected = str(item.get("expected_output", "") or "").strip()
    depends = _string_list(item.get("depends_on", []))
    coverage = _string_list(item.get("coverage_paths", []))
    owned_paths = _string_list(item.get("owned_paths", []))
    required_outputs = _string_list(item.get("required_outputs", []))
    forbidden_stale_paths = _string_list(item.get("forbidden_stale_paths", []))
    inferred_paths = _infer_paths_from_text(task, expected)
    if not owned_paths:
        owned_paths = list(inferred_paths)
    role = _canonical_role(role, task, owned_paths, expected)
    if role == "test_writer" and owned_paths:
        owned_paths = [path for path in owned_paths if _is_test_path(path)] or owned_paths
        if required_outputs and not any(path in owned_paths for path in required_outputs):
            required_outputs = list(owned_paths)
    if role == "readme_writer" and owned_paths:
        owned_paths = [path for path in owned_paths if _is_readme_path(path)] or owned_paths
        if required_outputs and not any(path in owned_paths for path in required_outputs):
            required_outputs = list(owned_paths)
    if role == "repair_worker" and owned_paths and required_outputs and not any(path in owned_paths for path in required_outputs):
        required_outputs = list(owned_paths)
    if not required_outputs:
        required_outputs = list(owned_paths)
    return WorkerSpec(
        id=child_id,
        role=role,
        task=task,
        depends_on=depends,
        expected_output=expected or ("summary" if mode == "recon" else "patch proposal bundle"),
        mode=mode,
        source_id=str(item.get("source_id", "") or ""),
        source_kind=str(item.get("source_kind", "") or ""),
        locator=str(item.get("locator", "") or ""),
        rationale=str(item.get("rationale", "") or ""),
        coverage_paths=coverage,
        owned_paths=owned_paths,
        required_outputs=required_outputs,
        forbidden_stale_paths=forbidden_stale_paths,
    )


def normalize_plan(raw: Dict[str, Any]) -> Dict[str, Any]:
    raw_children = raw.get("children")
    if not isinstance(raw_children, list):
        return {"_error": "planner produced no children", "raw": str(raw)[:400]}

    children: List[WorkerSpec] = [
        normalize_worker_spec(item if isinstance(item, dict) else {}, idx + 1)
        for idx, item in enumerate(raw_children[:MAX_CHILDREN])
    ]

    seen_ids: set[str] = set()
    unique_children: List[WorkerSpec] = []
    for idx, child in enumerate(children, start=1):
        base = child.id
        n = 2
        while child.id in seen_ids:
            child.id = f"{base}_{n}"
            n += 1
        seen_ids.add(child.id)
        if not child.task:
            child.task = f"Complete worker task {idx}."
        unique_children.append(child)

    retained_children: List[WorkerSpec] = []
    converted_validation: List[Dict[str, Any]] = []
    for idx, child in enumerate(unique_children, start=1):
        lowered_task = child.task.lower()
        lowered_role = child.role.lower()
        looks_like_validation = (
            "run tests" in lowered_task
            or "execute tests" in lowered_task
            or "tests passed" in lowered_task
            or "all tests pass" in lowered_task
            or "confirm pass" in lowered_task
            or "verify tests pass" in lowered_task
            or "certify success" in lowered_task
            or "validator" in lowered_role
            or (
                lowered_role == "qa"
                and any(token in lowered_task for token in ("run ", "execute ", "confirm ", "verify "))
            )
        )
        if looks_like_validation:
            converted = infer_validation_check_from_worker(child.as_dict(), idx)
            if "_error" in converted:
                return converted
            converted_validation.append(converted)
            continue
        retained_children.append(child)

    valid_ids = {child.id for child in retained_children}
    for child in retained_children:
        child.depends_on = [
            dep for dep in child.depends_on
            if dep in valid_ids and dep != child.id
        ]
        if child.mode == "recon":
            child.depends_on = []

    raw_validation = raw.get("validation")
    if raw_validation in (None, ""):
        merged_validation: Any = converted_validation
    elif isinstance(raw_validation, list):
        merged_validation = list(raw_validation) + converted_validation
    else:
        merged_validation = raw_validation
    normalized_validation = normalize_validation_checks(merged_validation)
    if "_error" in normalized_validation:
        return normalized_validation
    normalized_acceptance = normalize_acceptance_checks(raw.get("acceptance"))
    if "_error" in normalized_acceptance:
        return normalized_acceptance

    return {
        "rationale": str(raw.get("rationale", "") or ""),
        "children": [child.as_dict() for child in retained_children],
        "validation": list(normalized_validation.get("checks", [])),
        "acceptance": list(normalized_acceptance.get("checks", [])),
    }


def build_dependency_waves(
    children: Sequence[Dict[str, Any]],
    *,
    max_parallel: int = DEFAULT_MAX_PARALLEL,
) -> List[List[Dict[str, Any]]]:
    max_parallel = max(1, int(max_parallel or 1))
    ordered_ids = [str(child["id"]) for child in children]
    by_id = {str(child["id"]): dict(child) for child in children}
    remaining = set(by_id)
    completed: set[str] = set()
    waves: List[List[Dict[str, Any]]] = []

    while remaining:
        ready = [
            by_id[child_id]
            for child_id in ordered_ids
            if child_id in remaining
            if set(_string_list(by_id[child_id].get("depends_on", []))).issubset(completed)
        ]
        if not ready:
            # Cycle or impossible dependency: fall back to deterministic singleton
            child_id = next(child_id for child_id in ordered_ids if child_id in remaining)
            ready = [by_id[child_id]]
        wave = ready[:max_parallel]
        waves.append(wave)
        for child in wave:
            completed.add(str(child["id"]))
            remaining.discard(str(child["id"]))
    return waves


def build_task_plan_preview(
    goal: str,
    normalized_plan: Dict[str, Any],
    *,
    max_parallel: int = DEFAULT_MAX_PARALLEL,
) -> Dict[str, Any]:
    normalized_plan = enrich_plan_with_acceptance_constraints(normalized_plan)
    children = list(normalized_plan.get("children", []))
    waves = build_dependency_waves(children, max_parallel=max_parallel)
    checkpoints = []
    for idx, wave in enumerate(waves, start=1):
        owned_paths = sorted({path for child in wave for path in list(child.get("owned_paths", []))})
        required_outputs = sorted({path for child in wave for path in list(child.get("required_outputs", []))})
        forbidden = sorted({path for child in wave for path in list(child.get("forbidden_stale_paths", []))})
        is_final_wave = idx == len(waves)
        validation_ids: List[str] = []
        for check in list(normalized_plan.get("validation") or []):
            refs = set(_validation_referenced_paths(check))
            if refs:
                if refs.intersection(owned_paths):
                    validation_ids.append(str(check.get("id", "") or ""))
                continue
            if _looks_like_generic_test_runner(check):
                if is_final_wave or any(os.path.basename(path).startswith("test_") for path in owned_paths):
                    validation_ids.append(str(check.get("id", "") or ""))
                continue
            if is_final_wave:
                validation_ids.append(str(check.get("id", "") or ""))
        checkpoints.append(
            {
                "checkpoint_id": f"wave_{idx:02d}_checkpoint",
                "wave_index": idx,
                "child_ids": [child["id"] for child in wave],
                "owned_paths": owned_paths,
                "required_outputs": required_outputs,
                "forbidden_stale_paths": forbidden,
                "validation_ids": validation_ids,
            }
        )
    return {
        "preview_id": _new_id("stage4preview"),
        "mode": "stage4_plan",
        "goal": goal,
        "approval_required": True,
        "status": "pending_approval",
        "total_children": len(children),
        "plan": normalized_plan,
        "validation_count": len(list(normalized_plan.get("validation") or [])),
        "acceptance_count": len(list(normalized_plan.get("acceptance") or [])),
        "wave_count": len(waves),
        "checkpoints": checkpoints,
        "waves": [
            {
                "wave_index": idx + 1,
                "child_ids": [child["id"] for child in wave],
            }
            for idx, wave in enumerate(waves)
        ],
        "notes_for_user": (
            "The parent will only launch independent workers together. "
            "Dependent workers wait for earlier waves to finish and reintegrate. "
            "Parent checkpoints run after each wave, and final validation runs afterward as parent-owned witness checks."
        ),
        "limits": [],
    }


def _source_entry(
    *,
    source_id: str,
    source_kind: str,
    label: str,
    locator: str,
    rationale: str,
    planned_children: Iterable[Dict[str, Any]],
) -> Dict[str, Any]:
    children = [dict(item) for item in planned_children]
    return {
        "source_id": source_id,
        "source_kind": source_kind,
        "label": label,
        "locator": locator,
        "rationale": rationale,
        "child_count": len(children),
        "planned_children": children,
    }


def build_recon_preview(
    goal: str,
    codebase_path: str,
    chunks: Sequence[Dict[str, Any]],
    *,
    max_parallel: int = DEFAULT_MAX_PARALLEL,
) -> Dict[str, Any]:
    children: List[Dict[str, Any]] = []
    sources: List[Dict[str, Any]] = []
    for idx, chunk in enumerate(chunks, start=1):
        child_id = f"recon_{idx:02d}"
        locator = str(chunk.get("label", f"chunk_{idx}"))
        coverage_paths = [str(p) for p in (chunk.get("files") or [])]
        child = {
            "id": child_id,
            "role": "recon_worker",
            "task": f"Summarize the assigned code chunk '{locator}' and identify key files, risks, and open questions.",
            "depends_on": [],
            "expected_output": "chunk summary + key items + risks + open questions",
            "mode": "recon",
            "source_id": child_id,
            "source_kind": "code_digest_chunk",
            "locator": locator,
            "coverage_paths": coverage_paths,
            "rationale": "One recon child per deterministic code chunk.",
        }
        children.append(child)
        sources.append(
            _source_entry(
                source_id=child_id,
                source_kind="code_digest_chunk",
                label=locator,
                locator=locator,
                rationale="Deterministic code chunk coverage.",
                planned_children=[{"child_id": child_id, "role": "recon_worker", "task": child["task"]}],
            )
        )

    waves = build_dependency_waves(children, max_parallel=max_parallel)
    return {
        "preview_id": _new_id("sourcepreview"),
        "mode": "attach_recon",
        "goal": goal,
        "approval_required": True,
        "status": "pending_approval",
        "codebase_path": codebase_path,
        "validation_count": 0,
        "acceptance_count": 0,
        "total_children": len(children),
        "plan": {"rationale": "Parallel read-only recon over deterministic code chunks.", "children": children, "validation": [], "acceptance": []},
        "wave_count": len(waves),
        "checkpoints": [],
        "waves": [
            {
                "wave_index": idx + 1,
                "child_ids": [child["id"] for child in wave],
            }
            for idx, wave in enumerate(waves)
        ],
        "sources": sources,
        "limits": [],
        "notes_for_user": (
            "Recon workers are read-only. They summarize assigned chunks in parallel, "
            "and the parent keeps only the approved aggregate report."
        ),
    }
