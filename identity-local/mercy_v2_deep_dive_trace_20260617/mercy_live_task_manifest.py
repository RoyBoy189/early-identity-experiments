"""Manifest loader for Mercy v2 live dogfood tasks."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping

from mercy_experiment_harness import sha256_file

HERE = Path(__file__).resolve().parent
DEFAULT_MANIFEST_PATH = HERE / "registries" / "experiments" / "live_task_manifest_v1.jsonl"
ALLOWED_LANES = {"stage4", "repair_loop"}
REQUIRED_LIST_FIELDS = (
    "constraints",
    "expected_artifacts",
    "expected_behaviors",
    "allowed_libs",
    "acceptance_checks",
)
REQUIRED_BOOL_FIELDS = ("should_clarify", "should_defer")


def _string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        text = str(item or "").strip()
        if text:
            out.append(text)
    return out


def _string_map(value: Any) -> Dict[str, str]:
    if not isinstance(value, Mapping):
        return {}
    out: Dict[str, str] = {}
    for key, item in value.items():
        text = str(item or "")
        if text:
            out[str(key)] = text
    return out


@dataclass(frozen=True)
class LiveTask:
    task_id: str
    lane: str
    goal: str
    category: str
    constraints: List[str] = field(default_factory=list)
    expected_artifacts: List[str] = field(default_factory=list)
    expected_behaviors: List[str] = field(default_factory=list)
    allowed_libs: List[str] = field(default_factory=list)
    should_clarify: bool = False
    should_defer: bool = False
    acceptance_checks: List[str] = field(default_factory=list)
    seed_files: Dict[str, str] = field(default_factory=dict)
    notes: str = ""

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> "LiveTask":
        if not isinstance(row, Mapping):
            raise ValueError("live task row must be an object")
        task_id = str(row.get("task_id", "") or "").strip()
        lane = str(row.get("lane", "") or "").strip()
        goal = str(row.get("goal", "") or "").strip()
        category = str(row.get("category", "") or "").strip()
        if not task_id:
            raise ValueError("live task missing task_id")
        if lane not in ALLOWED_LANES:
            raise ValueError(f"live task {task_id!r} has unsupported lane {lane!r}")
        if not goal:
            raise ValueError(f"live task {task_id!r} missing goal")
        if not category:
            raise ValueError(f"live task {task_id!r} missing category")
        for key in REQUIRED_LIST_FIELDS:
            if key not in row:
                raise ValueError(f"live task {task_id!r} missing {key}")
            if not isinstance(row.get(key), list):
                raise ValueError(f"live task {task_id!r} field {key!r} must be a list")
        for key in REQUIRED_BOOL_FIELDS:
            if key not in row:
                raise ValueError(f"live task {task_id!r} missing {key}")
            if not isinstance(row.get(key), bool):
                raise ValueError(f"live task {task_id!r} field {key!r} must be a bool")
        if "seed_files" in row and not isinstance(row.get("seed_files"), Mapping):
            raise ValueError(f"live task {task_id!r} field 'seed_files' must be an object")
        return cls(
            task_id=task_id,
            lane=lane,
            goal=goal,
            category=category,
            constraints=_string_list(row.get("constraints")),
            expected_artifacts=_string_list(row.get("expected_artifacts")),
            expected_behaviors=_string_list(row.get("expected_behaviors")),
            allowed_libs=_string_list(row.get("allowed_libs")),
            should_clarify=bool(row.get("should_clarify")),
            should_defer=bool(row.get("should_defer")),
            acceptance_checks=_string_list(row.get("acceptance_checks")),
            seed_files=_string_map(row.get("seed_files")),
            notes=str(row.get("notes", "") or ""),
        )

    def as_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "lane": self.lane,
            "goal": self.goal,
            "category": self.category,
            "constraints": list(self.constraints),
            "expected_artifacts": list(self.expected_artifacts),
            "expected_behaviors": list(self.expected_behaviors),
            "allowed_libs": list(self.allowed_libs),
            "should_clarify": self.should_clarify,
            "should_defer": self.should_defer,
            "acceptance_checks": list(self.acceptance_checks),
            "seed_files": dict(self.seed_files),
            "notes": self.notes,
        }


def load_live_task_manifest(path: str | Path = DEFAULT_MANIFEST_PATH) -> List[LiveTask]:
    manifest_path = Path(path)
    if not manifest_path.exists():
        raise ValueError(f"live task manifest missing: {manifest_path}")
    seen: set[str] = set()
    tasks: List[LiveTask] = []
    for line_number, raw_line in enumerate(manifest_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{manifest_path}:{line_number}: invalid JSON: {exc}") from exc
        task = LiveTask.from_dict(row)
        if task.task_id in seen:
            raise ValueError(f"duplicate live task id {task.task_id!r} in {manifest_path}")
        seen.add(task.task_id)
        tasks.append(task)
    if not tasks:
        raise ValueError(f"no live tasks loaded from {manifest_path}")
    return tasks


def live_task_manifest_sha256(path: str | Path = DEFAULT_MANIFEST_PATH) -> str:
    return sha256_file(path)
