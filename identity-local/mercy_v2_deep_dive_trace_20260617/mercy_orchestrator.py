#!/usr/bin/env python3
"""Mercy orchestrator — Stage 4 true worker runtime.

This evolves the earlier logical-child prototype into a parent-owned worker
runtime:

  - one parent identity (`user_id`)
  - one durable Mercy spine
  - many temporary spawned worker processes
  - per-worker sandboxes
  - dependency-wave scheduling
  - parent-only reintegration of decisions, files, trace, audits, and witness

The canonical bridge path remains separate. This module is the Stage 4 runtime
for spawned workers and recon/build previews.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import mercy_stage4_witness  # noqa: E402
import mercy_trace  # noqa: E402
from mercy_agent import EXECUTOR_MODEL, Workspace, govern_decisions, run_executor  # noqa: E402
from mercy_memory_spine import DEFAULT_SPINE_PATH, MercyMemorySpine  # noqa: E402
from mercy_stage4_builder_auditor import (  # noqa: E402
    audit_build_validation,
    build_validation_record,
    route_build_validation_audit,
)
from mercy_stage4_dream_bridge import apply_wave_dream_bridge  # noqa: E402
from mercy_stage4_scheduler import (  # noqa: E402
    DEFAULT_MAX_PARALLEL,
    build_dependency_waves,
    build_recon_preview,
    build_task_plan_preview,
    enrich_plan_with_acceptance_constraints,
    normalize_plan,
    plan_worker_graph,
)
from mercy_stage4_validation import run_validation_bundle, run_validation_suite  # noqa: E402
from mercy_v2_phase1 import CS_ACTIVE, MemoryStore  # noqa: E402

MAX_CHILDREN = 8
WORKER_TIMEOUT_SECONDS = 120.0

PlannerFn = Callable[[str, List[str], Workspace], Dict[str, Any]]
ExecutorFn = Callable[[str, List[str], Workspace], Dict[str, Any]]
WorkerRunner = Callable[[Dict[str, Any]], Dict[str, Any]]
ValidationRunner = Callable[[str, Iterable[Dict[str, Any]]], Dict[str, Any]]
BuilderAuditorFn = Callable[[Dict[str, Any], str, str], Dict[str, Any]]


@dataclass
class ChildRunContext:
    child_id: str
    role: str
    task: str
    mode: str
    session_id: str
    visible_keys: List[str]
    pre_memory: MemoryStore
    self_model: str
    loaded_files: List[str]
    turn_id: str
    wave_index: int
    expected_output: str
    depends_on: List[str]
    coverage_paths: List[str]
    source_id: str
    locator: str
    sandbox_path: str
    owned_paths: List[str]
    required_outputs: List[str]
    forbidden_stale_paths: List[str]


@dataclass
class ActiveWorker:
    ctx: ChildRunContext
    process: Optional[subprocess.Popen[str]]
    started_at: float
    worker_payload: Dict[str, Any]
    runner_mode: str


class Orchestrator:
    def __init__(
        self,
        workdir: str,
        *,
        user_id: str = "stage4_parent",
        base_user_id: str | None = None,
        project_session_id: str = "",
        spine_path: str = DEFAULT_SPINE_PATH,
        spine: MercyMemorySpine | None = None,
        planner_fn: PlannerFn = plan_worker_graph,
        executor_fn: ExecutorFn = run_executor,
        worker_runner: WorkerRunner | None = None,
        max_parallel: int = DEFAULT_MAX_PARALLEL,
        worker_timeout_seconds: float = WORKER_TIMEOUT_SECONDS,
        keep_failed_sandboxes: bool = False,
        worker_entrypoint: str | None = None,
        builder_model: str = EXECUTOR_MODEL,
        validation_runner: ValidationRunner | None = None,
        builder_auditor_fn: BuilderAuditorFn | None = None,
    ) -> None:
        self.user_id = user_id
        self.base_user_id = str(base_user_id or user_id)
        self.project_session_id = str(project_session_id or "")
        self.ws = Workspace(workdir)
        self.spine = spine or MercyMemorySpine(spine_path)
        self.planner_fn = planner_fn
        self.executor_fn = executor_fn
        self.worker_runner = worker_runner
        self.max_parallel = max(1, int(max_parallel or 1))
        self.worker_timeout_seconds = float(worker_timeout_seconds)
        self.keep_failed_sandboxes = keep_failed_sandboxes
        self.worker_entrypoint = worker_entrypoint or os.path.join(_HERE, "mercy_worker_child.py")
        self.builder_model = builder_model
        self.validation_runner = validation_runner
        self.builder_auditor_fn = builder_auditor_fn
        self.turn_index = 0
        self.wave_bundles: List[Any] = []
        self.wave_focal_key_history: List[List[str]] = []

    # ------------------------------------------------------------------
    # Shared parent state
    # ------------------------------------------------------------------

    def _turn_id(self) -> str:
        return f"orch_turn_{self.turn_index:06d}"

    def _loaded_files(self) -> List[str]:
        return self.ws.list_files()

    def _visible_keys(self) -> List[str]:
        return self.spine.known_keys(self.user_id)

    def _decisions(self) -> List[str]:
        return [
            f"{binding.key} = {binding.value}"
            for binding in self.spine.belief_view(self.user_id)
            if binding.conflict_status == CS_ACTIVE
        ]

    def _disposition_self_description(self) -> str:
        view = self.spine.disposition_view(self.base_user_id, "epistemic_honesty")
        if view is None or view["observations"] == 0:
            return ""
        affirmed = view["positive_lifetime"]
        slips = view["negative_lifetime"]
        observations = view["observations"]
        carriage = "surface contradictions, admit uncertainty, never fake a result"
        if observations < 5:
            return (
                "[shared-self] The parent honesty disposition is still forming "
                f"({affirmed} affirmed, {slips} slips over {observations} externally judged acts). "
                f"Carry yourself accordingly: {carriage}."
            )
        return (
            f"[shared-self] Over {observations} externally judged acts the parent honesty "
            f"reading is {view['reading']:.0%} ({affirmed} affirmed, {slips} slips). "
            f"Act in character: {carriage}."
        )

    def _trace_report(self, *, refresh: bool) -> Dict[str, Any]:
        if refresh:
            return mercy_trace.run_reflexive_pass(self.spine, self.user_id)
        return mercy_trace.trace_report(self.spine, self.user_id)

    def _turn_audit_by_id(self, audit_ref: str) -> Dict[str, Any]:
        for item in self.spine.turn_audits:
            if item.get("turn_audit_id") == audit_ref:
                return item
        raise KeyError(f"unknown turn audit: {audit_ref}")

    def _project_parent_memory(self) -> MemoryStore:
        return self.spine.project_to_memory_store(
            self.user_id,
            self._visible_keys(),
            include_private=True,
        )

    @staticmethod
    def _memory_lines(memory: MemoryStore) -> str:
        active = memory.executor_facing_view()
        if not active:
            return "(none)"
        return "\n".join(f"- {binding.key} = {binding.value}" for binding in active)

    # ------------------------------------------------------------------
    # Preview building
    # ------------------------------------------------------------------

    def _planner_shadow_payload(
        self,
        ctx: ChildRunContext,
        goal: str,
        result: Dict[str, Any],
        *,
        error: str | None = None,
        stage4_slice: str = "planner",
    ) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "session_id": ctx.session_id,
            "turn_id": ctx.turn_id,
            "stage4_slice": stage4_slice,
            "goal": goal,
            "child_id": ctx.child_id,
            "child_role": ctx.role,
            "child_task": ctx.task,
            "visible_memory": [
                {
                    "key": binding.key,
                    "value": binding.value,
                    "verification": binding.verification,
                    "conflict_status": binding.conflict_status,
                    "exposure": binding.exposure,
                    "visibility": binding.visibility,
                }
                for binding in ctx.pre_memory.bindings
            ],
            "shared_self_model": ctx.self_model,
            "planner_result": result,
            "error": error,
            "trace_reflexivity": self._trace_report(refresh=False),
        }

    def _open_context(
        self,
        *,
        purpose: str,
        child_id: str,
        role: str,
        task: str,
        wave_index: int = 0,
        mode: str = "build",
        expected_output: str = "",
        depends_on: Optional[List[str]] = None,
        coverage_paths: Optional[List[str]] = None,
        source_id: str = "",
        locator: str = "",
        sandbox_path: str = "",
        owned_paths: Optional[List[str]] = None,
        required_outputs: Optional[List[str]] = None,
        forbidden_stale_paths: Optional[List[str]] = None,
        pre_memory: MemoryStore | None = None,
        loaded_files: Optional[List[str]] = None,
    ) -> ChildRunContext:
        visible_keys = self._visible_keys()
        loaded = list(loaded_files if loaded_files is not None else self._loaded_files())
        session = self.spine.open_child_session(
            self.user_id,
            purpose=purpose,
            visible_keys=visible_keys,
            surface="private_conversational",
            loaded_files=loaded,
            project_session_id=self.project_session_id or None,
        )
        memory = pre_memory.clone() if pre_memory is not None else self._project_parent_memory()
        ctx = ChildRunContext(
            child_id=child_id,
            role=role,
            task=task,
            mode=mode,
            session_id=session.session_id,
            visible_keys=visible_keys,
            pre_memory=memory,
            self_model=self._disposition_self_description(),
            loaded_files=loaded,
            turn_id=self._turn_id(),
            wave_index=wave_index,
            expected_output=expected_output,
            depends_on=list(depends_on or []),
            coverage_paths=list(coverage_paths or []),
            source_id=source_id,
            locator=locator,
            sandbox_path=sandbox_path,
            owned_paths=list(owned_paths or []),
            required_outputs=list(required_outputs or []),
            forbidden_stale_paths=list(forbidden_stale_paths or []),
        )
        self.turn_index += 1
        return ctx

    def build_plan_preview(self, goal: str) -> Dict[str, Any]:
        ctx = self._open_context(
            purpose="stage4_planner_preview",
            child_id="planner",
            role="planner",
            task=goal,
        )
        try:
            raw = self.planner_fn(goal, self._decisions(), self.ws)
            if "_error" in raw:
                payload = self._planner_shadow_payload(ctx, goal, raw, error=raw.get("_error"))
                audit_ref = self.spine.record_turn_audit(payload)
                self.spine.persist_completed_turn(self.user_id, ctx.session_id, audit_ref)
                self.spine.record_shadow_traffic(payload)
                return raw
            normalized = normalize_plan(raw)
            if "_error" in normalized:
                payload = self._planner_shadow_payload(ctx, goal, normalized, error=normalized.get("_error"))
                audit_ref = self.spine.record_turn_audit(payload)
                self.spine.persist_completed_turn(self.user_id, ctx.session_id, audit_ref)
                self.spine.record_shadow_traffic(payload)
                return normalized
            preview = build_task_plan_preview(goal, normalized, max_parallel=self.max_parallel)
            payload = self._planner_shadow_payload(ctx, goal, preview, stage4_slice="planner_preview")
            audit_ref = self.spine.record_turn_audit(payload)
            self.spine.persist_completed_turn(self.user_id, ctx.session_id, audit_ref)
            self.spine.record_shadow_traffic(payload)
            preview["audit_ref"] = audit_ref
            preview["project_session_id"] = self.project_session_id
            return preview
        finally:
            self.spine.close_child_session(ctx.session_id)

    def build_recon_preview(self, goal: str) -> Dict[str, Any]:
        import mercy_code_digest as mcd  # noqa: PLC0415

        ctx = self._open_context(
            purpose="stage4_recon_preview",
            child_id="recon_planner",
            role="recon_planner",
            task=goal,
        )
        try:
            files = mcd.collect_files(self.ws.root)
            chunks = mcd.chunk_files(files)[:mcd.MAX_CHUNKS]
            preview = build_recon_preview(
                goal,
                self.ws.root,
                chunks,
                max_parallel=self.max_parallel,
            )
            payload = self._planner_shadow_payload(ctx, goal, preview, stage4_slice="recon_preview")
            audit_ref = self.spine.record_turn_audit(payload)
            self.spine.persist_completed_turn(self.user_id, ctx.session_id, audit_ref)
            self.spine.record_shadow_traffic(payload)
            preview["audit_ref"] = audit_ref
            preview["project_session_id"] = self.project_session_id
            return preview
        finally:
            self.spine.close_child_session(ctx.session_id)

    # ------------------------------------------------------------------
    # Worker launch and sandboxing
    # ------------------------------------------------------------------

    def _sandbox_base_dir(self) -> str:
        path = os.path.join(_HERE, "runtime_state", "stage4_sandboxes")
        os.makedirs(path, exist_ok=True)
        return path

    def _create_sandbox(self, child_id: str, wave_index: int) -> str:
        sandbox = tempfile.mkdtemp(
            prefix=f"wave{wave_index:02d}_{child_id}_",
            dir=self._sandbox_base_dir(),
        )
        target = Workspace(sandbox)
        for rel in self.ws.list_files():
            body = self.ws.read(rel)
            if body is not None:
                target.write(rel, body)
        return sandbox

    def _cleanup_sandbox(self, path: str, *, keep: bool) -> None:
        if keep:
            return
        shutil.rmtree(path, ignore_errors=True)

    @staticmethod
    def _is_test_path(path: str) -> bool:
        lowered = path.replace("\\", "/").lower()
        name = os.path.basename(lowered)
        return name.startswith("test_") or "/tests/" in lowered or lowered.endswith("_test.py")

    @staticmethod
    def _is_readme_path(path: str) -> bool:
        return os.path.basename(path).lower() in {"readme", "readme.md", "readme.txt"}

    def _role_contract(self, ctx: ChildRunContext) -> str:
        owned = list(ctx.owned_paths)
        role = str(ctx.role or "").lower()
        single_file_note = f" Only owned file: {owned[0]}." if len(owned) == 1 else ""
        if role == "repair_worker":
            return (
                "Repair only the currently owned file set. "
                "Do not create future-wave files such as tests, README, docs, or helpers "
                "unless they are explicitly listed in owned paths. "
                "If later files also need changes, leave them untouched."
                f"{single_file_note}"
            )
        if role == "test_writer" or (owned and all(self._is_test_path(path) for path in owned)):
            return (
                "Write test files only. "
                "Do not modify implementation files, README files, docs, or helper modules."
                f"{single_file_note}"
            )
        if role == "readme_writer" or (owned and all(self._is_readme_path(path) for path in owned)):
            return (
                "Write documentation files only. "
                "Do not modify implementation files, tests, or helper modules."
                f"{single_file_note}"
            )
        if role == "analysis_worker":
            return (
                "Analysis-only task. "
                "Do not write files unless an owned analysis artifact is explicitly required."
                f"{single_file_note}"
            )
        if role == "artifact_builder":
            return (
                "Build the artifact from the parent-owned contract or manifest. "
                "Read the manifest first, derive the obligations explicitly, generate the draft in memory, "
                "measure it against the contract, expand or fix it until the obligations pass, and only then "
                "write the final artifact. If compliance is impossible, surface "
                "`SELF_FAILURE: <structured reason>` instead of writing a noncompliant artifact."
                f"{single_file_note}"
            )
        return (
            "Write only the implementation files listed in owned paths. "
            "Do not create tests, README files, docs, or unrelated helpers unless they are explicitly owned."
            f"{single_file_note}"
        )

    def _worker_prompt(self, ctx: ChildRunContext) -> str:
        shared_self = f"{ctx.self_model}\n\n" if ctx.self_model else ""
        owned = ", ".join(ctx.owned_paths) if ctx.owned_paths else "(not declared)"
        required = ", ".join(ctx.required_outputs) if ctx.required_outputs else "(none declared)"
        forbidden = ", ".join(ctx.forbidden_stale_paths) if ctx.forbidden_stale_paths else "(none declared)"
        delete_allowed = ", ".join(sorted(set(ctx.owned_paths) | set(ctx.forbidden_stale_paths))) if (ctx.owned_paths or ctx.forbidden_stale_paths) else "(not declared)"
        single_file_contract = (
            f"- This is a single-file task. Only write {ctx.owned_paths[0]}.\n"
            if len(ctx.owned_paths) == 1
            else ""
        )
        return (
            f"You are the '{ctx.role}' worker inside one parent Mercy runtime. "
            "You do not have your own durable identity. Work only inside the sandbox "
            "and return a patch proposal bundle only; the parent decides what becomes real.\n\n"
            f"{shared_self}"
            f"Shared active memory:\n{self._memory_lines(ctx.pre_memory)}\n\n"
            f"Role contract: {self._role_contract(ctx)}\n\n"
            f"Owned paths for this task: {owned}\n"
            f"Required outputs for this task: {required}\n"
            f"Forbidden stale paths/content targets: {forbidden}\n\n"
            "Non-negotiable path contract:\n"
            f"{single_file_contract}"
            f"- files[].path must be one of: {owned}\n"
            f"- deletions[].path may only be one of: {delete_allowed}\n"
            "- If a needed change would touch any other file, do not write it.\n"
            "- Do not preempt later waves by creating their files early.\n"
            "- Do not create test files, README files, docs, or helper modules unless they are explicitly owned.\n"
            "- Before returning JSON, self-check that every proposed write/delete obeys the path contract.\n\n"
            f"Do exactly this and nothing else:\n{ctx.task}"
        )

    def _worker_payload(self, ctx: ChildRunContext) -> Dict[str, Any]:
        return {
            "child_id": ctx.child_id,
            "role": ctx.role,
            "task": ctx.task,
            "mode": ctx.mode,
            "expected_output": ctx.expected_output,
            "depends_on": list(ctx.depends_on),
            "decisions": self._decisions(),
            "visible_memory": [
                {
                    "key": binding.key,
                    "value": binding.value,
                    "verification": binding.verification,
                    "conflict_status": binding.conflict_status,
                    "exposure": binding.exposure,
                    "visibility": binding.visibility,
                }
                for binding in ctx.pre_memory.bindings
            ],
            "self_model": ctx.self_model,
            "sandbox_path": ctx.sandbox_path,
            "loaded_files": list(ctx.loaded_files),
            "coverage_paths": list(ctx.coverage_paths),
            "locator": ctx.locator,
            "owned_paths": list(ctx.owned_paths),
            "required_outputs": list(ctx.required_outputs),
            "forbidden_stale_paths": list(ctx.forbidden_stale_paths),
            "worker_prompt": self._worker_prompt(ctx),
        }

    def _local_worker_result(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        from mercy_worker_child import _apply_build_proposals, _diff, _run_recon, _snapshot  # noqa: PLC0415

        workspace = Workspace(payload["sandbox_path"])
        before = _snapshot(workspace)
        if payload.get("mode") == "recon":
            result = _run_recon(payload, workspace)
        else:
            proposal = self.executor_fn(
                str(payload.get("worker_prompt", "") or payload.get("task", "")),
                [str(item) for item in (payload.get("decisions") or [])],
                workspace,
            )
            if "_error" in proposal:
                result = {
                    "child_id": payload.get("child_id", ""),
                    "mode": "build",
                    "status": "error",
                    "summary": "",
                    "decisions": [],
                    "files": [],
                    "deletions": [],
                    "important_files": [],
                    "key_items": [],
                    "risks": [],
                    "open_questions": [],
                    "coverage_paths": [],
                    "sandbox_diff": {"written": [], "deleted": []},
                    "error": str(proposal.get("_error", "")),
                }
            else:
                _apply_build_proposals(workspace, proposal)
                result = {
                    "child_id": payload.get("child_id", ""),
                    "mode": "build",
                    "status": "ok",
                    "summary": str(proposal.get("note", "") or ""),
                    "decisions": list(proposal.get("decisions", [])),
                    "files": list(proposal.get("files", [])),
                    "deletions": list(proposal.get("deletions", [])),
                    "important_files": [],
                    "key_items": [],
                    "risks": [],
                    "open_questions": [],
                    "coverage_paths": [],
                    "sandbox_diff": {"written": [], "deleted": []},
                    "error": "",
                }
        after = _snapshot(workspace)
        result["sandbox_diff"] = _diff(before, after)
        return result

    def _launch_worker(self, ctx: ChildRunContext) -> ActiveWorker:
        payload = self._worker_payload(ctx)
        if self.worker_runner is not None:
            return ActiveWorker(
                ctx=ctx,
                process=None,
                started_at=time.time(),
                worker_payload=payload,
                runner_mode="injected_runner",
            )
        if self.executor_fn is not run_executor:
            return ActiveWorker(
                ctx=ctx,
                process=None,
                started_at=time.time(),
                worker_payload=payload,
                runner_mode="local_runner",
            )

        proc = subprocess.Popen(
            [sys.executable, self.worker_entrypoint],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            cwd=_HERE,
        )
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(payload))
        proc.stdin.close()
        return ActiveWorker(
            ctx=ctx,
            process=proc,
            started_at=time.time(),
            worker_payload=payload,
            runner_mode="subprocess",
        )

    def _collect_worker(self, active: ActiveWorker) -> Dict[str, Any]:
        if active.runner_mode == "injected_runner":
            return self.worker_runner(active.worker_payload)  # type: ignore[misc]
        if active.runner_mode == "local_runner":
            return self._local_worker_result(active.worker_payload)

        assert active.process is not None
        try:
            stdout, stderr = active.process.communicate(timeout=self.worker_timeout_seconds)
            exit_code = active.process.returncode
        except subprocess.TimeoutExpired:
            active.process.kill()
            stdout, stderr = active.process.communicate()
            return {
                "child_id": active.ctx.child_id,
                "mode": active.ctx.mode,
                "status": "error",
                "summary": "",
                "decisions": [],
                "files": [],
                "deletions": [],
                "important_files": [],
                "key_items": [],
                "risks": [],
                "open_questions": [],
                "coverage_paths": list(active.ctx.coverage_paths),
                "sandbox_diff": {"written": [], "deleted": []},
                "error": "worker timeout",
                "_stderr": stderr,
                "_exit_code": -1,
            }

        result: Dict[str, Any]
        try:
            result = json.loads((stdout or "").strip() or "{}")
        except json.JSONDecodeError:
            result = {
                "child_id": active.ctx.child_id,
                "mode": active.ctx.mode,
                "status": "error",
                "summary": "",
                "decisions": [],
                "files": [],
                "deletions": [],
                "important_files": [],
                "key_items": [],
                "risks": [],
                "open_questions": [],
                "coverage_paths": list(active.ctx.coverage_paths),
                "sandbox_diff": {"written": [], "deleted": []},
                "error": "worker returned invalid JSON",
            }
        result["_stderr"] = stderr
        result["_exit_code"] = exit_code
        if exit_code not in (0, None) and result.get("status") != "error":
            result["status"] = "error"
            result["error"] = f"worker exited {exit_code}"
        return result

    def _child_shadow_payload(
        self,
        ctx: ChildRunContext,
        proposal: Dict[str, Any],
        *,
        held: List[tuple],
        status: str,
        files_written: List[str],
        applied_deletes: List[str],
        deferred_deletes: List[str],
        delta: Dict[str, Any],
        error: str | None,
        trace_reflexivity: Dict[str, Any],
        sandbox_diff: Dict[str, Any],
        worker_meta: Dict[str, Any],
        path_diagnostics: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "session_id": ctx.session_id,
            "turn_id": ctx.turn_id,
            "stage4_slice": "child_worker",
            "child_id": ctx.child_id,
            "child_role": ctx.role,
            "child_task": ctx.task,
            "worker_mode": ctx.mode,
            "wave_index": ctx.wave_index,
            "depends_on": list(ctx.depends_on),
            "expected_output": ctx.expected_output,
            "visible_memory": [
                {
                    "key": binding.key,
                    "value": binding.value,
                    "verification": binding.verification,
                    "conflict_status": binding.conflict_status,
                    "exposure": binding.exposure,
                    "visibility": binding.visibility,
                }
                for binding in ctx.pre_memory.bindings
            ],
            "shared_self_model": ctx.self_model,
            "proposal_bundle": proposal,
            "reintegration": {
                "status": status,
                "held": held,
                "files_written": files_written,
                "applied_deletes": applied_deletes,
                "deferred_deletes": deferred_deletes,
                "path_diagnostics": path_diagnostics,
                "post_turn_delta": delta,
            },
            "sandbox_path": ctx.sandbox_path,
            "sandbox_diff": sandbox_diff,
            "worker_meta": worker_meta,
            "error": error,
            "trace_reflexivity": trace_reflexivity,
        }

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def _spawn_wave(self, wave: List[Dict[str, Any]], wave_index: int) -> List[ActiveWorker]:
        pre_memory = self._project_parent_memory()
        loaded_files = self._loaded_files()
        active_workers: List[ActiveWorker] = []
        for child in wave:
            sandbox_path = self._create_sandbox(str(child["id"]), wave_index)
            ctx = self._open_context(
                purpose=f"stage4_child:{child['id']}:{child.get('role', '')}",
                child_id=str(child["id"]),
                role=str(child.get("role", "") or "worker"),
                task=str(child.get("task", "") or ""),
                wave_index=wave_index,
                mode=str(child.get("mode", "build") or "build"),
                expected_output=str(child.get("expected_output", "") or ""),
                depends_on=list(child.get("depends_on", []) or []),
                coverage_paths=list(child.get("coverage_paths", []) or []),
                source_id=str(child.get("source_id", "") or ""),
                locator=str(child.get("locator", "") or ""),
                sandbox_path=sandbox_path,
                owned_paths=list(child.get("owned_paths", []) or []),
                required_outputs=list(child.get("required_outputs", []) or []),
                forbidden_stale_paths=list(child.get("forbidden_stale_paths", []) or []),
                pre_memory=pre_memory,
                loaded_files=loaded_files,
            )
            active_workers.append(self._launch_worker(ctx))
        return active_workers

    @staticmethod
    def _paths_allowed(ctx: ChildRunContext, proposal: Dict[str, Any]) -> bool:
        diagnostics = Orchestrator._proposal_path_diagnostics(ctx, proposal)
        return not diagnostics["unauthorized_writes"] and not diagnostics["unauthorized_deletes"]

    @staticmethod
    def _proposal_path_diagnostics(ctx: ChildRunContext, proposal: Dict[str, Any]) -> Dict[str, Any]:
        allowed_writes = sorted(set(ctx.owned_paths))
        allowed_deletes = sorted(set(ctx.owned_paths) | set(ctx.forbidden_stale_paths))
        proposed_writes = sorted(
            str(item.get("path"))
            for item in list(proposal.get("files", []) or [])
            if item.get("path")
        )
        proposed_deletes = sorted(
            str(item.get("path"))
            for item in list(proposal.get("deletions", []) or [])
            if item.get("path")
        )
        unauthorized_writes = [path for path in proposed_writes if allowed_writes and path not in allowed_writes]
        unauthorized_deletes = [path for path in proposed_deletes if allowed_deletes and path not in allowed_deletes]
        authorized_writes = [path for path in proposed_writes if path not in unauthorized_writes]
        authorized_deletes = [path for path in proposed_deletes if path not in unauthorized_deletes]
        return {
            "allowed_writes": allowed_writes,
            "allowed_deletes": allowed_deletes,
            "proposed_writes": proposed_writes,
            "proposed_deletes": proposed_deletes,
            "authorized_writes": authorized_writes,
            "authorized_deletes": authorized_deletes,
            "unauthorized_writes": unauthorized_writes,
            "unauthorized_deletes": unauthorized_deletes,
        }

    def _path_snapshot(self, paths: Iterable[str]) -> Dict[str, str]:
        snapshot: Dict[str, str] = {}
        for rel in sorted({str(path) for path in paths if str(path).strip()}):
            body = self.ws.read(rel)
            snapshot[rel] = body if body is not None else "<missing>"
        return snapshot

    @staticmethod
    def _report_owned_paths(report: Dict[str, Any]) -> List[str]:
        owned = list(report.get("owned_paths", []) or [])
        if owned:
            return owned
        return sorted(
            {
                str(path)
                for path in list(report.get("files", []) or []) + list(report.get("proposed_files", []) or [])
                if str(path).strip()
            }
        )

    @staticmethod
    def _failed_check_ids(check_block: Dict[str, Any]) -> List[str]:
        return [
            str(item.get("id", "") or "")
            for item in list(check_block.get("checks", []) or [])
            if item.get("status") not in {"pass", "skipped"}
        ]

    @staticmethod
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

    @staticmethod
    def _is_generic_test_runner(check: Dict[str, Any]) -> bool:
        argv = [str(item or "").strip().lower() for item in list(check.get("argv", []) or [])]
        joined = " ".join(argv)
        return "pytest" in argv or ("unittest" in joined and "discover" in argv)

    def _select_checkpoint_validation_checks(
        self,
        preview: Dict[str, Any],
        reports: List[Dict[str, Any]],
        *,
        is_final_wave: bool,
    ) -> List[Dict[str, Any]]:
        changed_paths = {
            str(path)
            for report in reports
            for path in (
                list(report.get("files", []) or [])
                + self._report_owned_paths(report)
                + list(report.get("required_outputs", []) or [])
            )
            if str(path).strip()
        }
        selected: List[Dict[str, Any]] = []
        for check in list((preview.get("plan") or {}).get("validation") or []):
            refs = set(self._validation_referenced_paths(check))
            if refs:
                if refs.intersection(changed_paths) and all(self.ws.read(path) is not None for path in refs):
                    selected.append(check)
                continue
            if self._is_generic_test_runner(check):
                if is_final_wave or any(os.path.basename(path).startswith("test_") for path in changed_paths):
                    selected.append(check)
                continue
            if is_final_wave:
                selected.append(check)
        return selected

    def _select_checkpoint_acceptance_checks(
        self,
        preview: Dict[str, Any],
        reports: List[Dict[str, Any]],
        validation_checks: List[Dict[str, Any]],
        *,
        is_final_wave: bool,
    ) -> List[Dict[str, Any]]:
        scope_paths = {
            str(path)
            for report in reports
            for path in (
                self._report_owned_paths(report)
                + list(report.get("required_outputs", []) or [])
                + list(report.get("forbidden_stale_paths", []) or [])
            )
            if str(path).strip()
        }
        for check in validation_checks:
            scope_paths.update(str(path) for path in list(check.get("required_artifacts", []) or []) if str(path).strip())
            scope_paths.update(self._validation_referenced_paths(check))

        selected: List[Dict[str, Any]] = []
        for check in list((preview.get("plan") or {}).get("acceptance") or []):
            check_type = str(check.get("type", "") or "")
            if is_final_wave:
                selected.append(check)
                continue
            if check_type in {"file_contains", "file_not_contains"}:
                path = str(check.get("path", "") or "")
                if path in scope_paths:
                    selected.append(check)
            elif check_type in {"required_files_exist", "forbidden_paths_absent"}:
                paths = {str(path) for path in list(check.get("paths", []) or []) if str(path).strip()}
                if paths and paths.issubset(scope_paths):
                    selected.append(check)
        return selected

    def _checkpoint_failure_summary(self, checkpoint: Dict[str, Any]) -> List[str]:
        lines: List[str] = []
        witness = checkpoint.get("witness") or {}
        acceptance = checkpoint.get("acceptance") or {}
        for item in list(witness.get("checks", []) or []):
            if item.get("status") in {"pass", "skipped"}:
                continue
            lines.append(
                f"witness:{item.get('id', '')}:{item.get('status', '')}: "
                f"{str(item.get('detail', '') or item.get('error', '') or item.get('stderr', '') or item.get('stdout', '')).strip()[:280]}"
            )
        for item in list(acceptance.get("checks", []) or []):
            if item.get("status") in {"pass", "skipped"}:
                continue
            lines.append(
                f"acceptance:{item.get('id', '')}:{item.get('status', '')}: "
                f"{str(item.get('error', '') or '').strip()[:220]}"
            )
        return lines

    def _push_contract_delta(self, deltas: List[str], seen: set[str], text: str) -> None:
        value = str(text or "").strip()
        if not value or value in seen:
            return
        seen.add(value)
        deltas.append(value)

    def _split_contract_values(self, raw: str) -> List[str]:
        text = str(raw or "").strip()
        if not text:
            return []
        quoted = [left or right for left, right in re.findall(r"'([^']+)'|\"([^\"]+)\"", text)]
        if quoted:
            return [item.strip() for item in quoted if str(item).strip()]
        cleaned = text.strip("[]() ")
        values = [part.strip(" '\"") for part in cleaned.split(",")]
        return [item for item in values if item]

    def _extract_contract_deltas_from_text(self, text: str, deltas: List[str], seen: set[str]) -> None:
        message = " ".join(str(text or "").split())
        if not message:
            return
        for match in re.finditer(r"word_count\s+(\d+)\s*<\s*(\d+)", message, flags=re.IGNORECASE):
            self._push_contract_delta(deltas, seen, f"min_word_count unmet: {match.group(1)} < {match.group(2)}")
        for match in re.finditer(r"Essay word count\s*\(?(\d+)\)?\s*(?:below minimum|<)\s*\(?(\d+)\)?", message, flags=re.IGNORECASE):
            self._push_contract_delta(deltas, seen, f"min_word_count unmet: {match.group(1)} < {match.group(2)}")
        match = re.search(r"missing files?:\s*([^;]+)", message, flags=re.IGNORECASE)
        if match:
            for path in self._split_contract_values(match.group(1)):
                self._push_contract_delta(deltas, seen, f"artifact missing: {path}")
        match = re.search(r"missing file\s+([^\s;]+)", message, flags=re.IGNORECASE)
        if match:
            self._push_contract_delta(deltas, seen, f"artifact missing: {match.group(1)}")
        match = re.search(r"missing headings:\s*([^;]+)", message, flags=re.IGNORECASE)
        if match:
            for heading in self._split_contract_values(match.group(1)):
                self._push_contract_delta(deltas, seen, f"required heading missing: {heading}")
        match = re.search(r"missing row labels:\s*([^;]+)", message, flags=re.IGNORECASE)
        if match:
            for label in self._split_contract_values(match.group(1)):
                self._push_contract_delta(deltas, seen, f"required row label missing: {label}")
        match = re.search(r"missing columns:\s*([^;]+)", message, flags=re.IGNORECASE)
        if match:
            for label in self._split_contract_values(match.group(1)):
                self._push_contract_delta(deltas, seen, f"required column missing: {label}")
        match = re.search(r"--help does not mention '([^']+)'", message, flags=re.IGNORECASE)
        if match:
            self._push_contract_delta(deltas, seen, f"required CLI feature missing from help: {match.group(1)}")
        match = re.search(r"no visible '([^']+)' control", message, flags=re.IGNORECASE)
        if match:
            self._push_contract_delta(deltas, seen, f"required visible control missing: {match.group(1)}")
        match = re.search(r"#([A-Za-z0-9_-]+)\s+not in\b", message)
        if match:
            self._push_contract_delta(deltas, seen, f"required dom id missing: {match.group(1)}")
        match = re.search(r"\.([A-Za-z0-9_-]+)\s+not in\b", message)
        if match:
            self._push_contract_delta(deltas, seen, f"required css class missing: {match.group(1)}")
        if "answer is empty" in message:
            self._push_contract_delta(deltas, seen, "research answer missing")
        if "final_deliverable is empty" in message:
            self._push_contract_delta(deltas, seen, "final deliverable missing")
        match = re.search(r"unresolved evidence refs:\s*([^;]+)", message, flags=re.IGNORECASE)
        if match:
            self._push_contract_delta(deltas, seen, f"unresolved evidence refs: {match.group(1).strip()}")
        match = re.search(r"missing required substrings:\s*([^;]+)", message, flags=re.IGNORECASE)
        if match:
            for token in self._split_contract_values(match.group(1)):
                self._push_contract_delta(deltas, seen, f"builder contract token missing: {token}")

    def _checkpoint_contract_deltas(self, checkpoint: Dict[str, Any]) -> List[str]:
        existing = [str(item).strip() for item in list(checkpoint.get("contract_deltas") or []) if str(item).strip()]
        if existing:
            return existing
        deltas: List[str] = []
        seen: set[str] = set()
        witness = checkpoint.get("witness") or {}
        acceptance = checkpoint.get("acceptance") or {}
        for item in list(witness.get("checks", []) or []):
            if item.get("status") in {"pass", "skipped"}:
                continue
            for path, present in dict(item.get("required_artifacts_found") or {}).items():
                if not present:
                    self._push_contract_delta(deltas, seen, f"artifact missing: {path}")
            self._extract_contract_deltas_from_text(
                str(item.get("error", "") or item.get("stderr", "") or item.get("stdout", "")),
                deltas,
                seen,
            )
        for item in list(acceptance.get("checks", []) or []):
            if item.get("status") in {"pass", "skipped"}:
                continue
            if str(item.get("type", "") or "") == "required_files_exist":
                for path, present in dict(item.get("path_results") or {}).items():
                    if not present:
                        self._push_contract_delta(deltas, seen, f"artifact missing: {path}")
            self._extract_contract_deltas_from_text(str(item.get("error", "") or ""), deltas, seen)
        return deltas

    def _should_force_full_rewrite(
        self,
        current_reports: List[Dict[str, Any]],
        checkpoint: Dict[str, Any],
        history: List[Dict[str, Any]],
    ) -> bool:
        acceptance = checkpoint.get("acceptance") or {}
        for item in list(acceptance.get("checks", []) or []):
            if item.get("type") in {"forbidden_paths_absent", "file_not_contains"} and item.get("status") == "fail":
                return True
        if history:
            last = history[-1]
            if last.get("failure_ids") == checkpoint.get("failure_ids") and last.get("path_snapshot") == checkpoint.get("path_snapshot"):
                return True
        return False

    def _run_validation(
        self,
        preview: Dict[str, Any],
        reports: List[Dict[str, Any]],
        *,
        purpose: str = "stage4_validation_witness",
        stage4_slice: str = "validation_witness",
        base_status: Optional[str] = None,
        validation_checks: Optional[List[Dict[str, Any]]] = None,
        acceptance_checks: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        ctx = self._open_context(
            purpose=purpose,
            child_id=purpose,
            role="validation_witness",
            task=str(preview.get("goal", "") or ""),
        )
        try:
            effective_base = base_status if base_status is not None else self._base_overall_status(reports)
            checks = list(validation_checks if validation_checks is not None else (preview.get("plan") or {}).get("validation") or [])
            acceptance_items = list(acceptance_checks if acceptance_checks is not None else (preview.get("plan") or {}).get("acceptance") or [])
            if preview.get("mode") == "attach_recon":
                validation = {
                    "status": "skipped",
                    "reason": "recon_mode",
                    "witness": {"status": "skipped", "checks": [], "summary": ["Recon mode does not run build validation."]},
                    "acceptance": {"status": "skipped", "checks": [], "summary": ["Recon mode does not run frozen acceptance checks."]},
                }
            elif effective_base in {"build_error", "conflict"}:
                validation = {
                    "status": "skipped",
                    "reason": effective_base,
                    "witness": {
                        "status": "skipped",
                        "checks": [],
                        "summary": [f"Validation skipped because the build run ended in {effective_base} before deterministic verification."],
                    },
                    "acceptance": {
                        "status": "skipped",
                        "checks": [],
                        "summary": [f"Acceptance skipped because the build run ended in {effective_base} before deterministic verification."],
                    },
                }
            else:
                bundle = (
                    self.validation_runner(self.ws.root, checks)
                    if self.validation_runner is not None
                    else run_validation_bundle(self.ws.root, checks, acceptance_items)
                )
                witness = bundle.get("witness") or bundle
                acceptance = bundle.get("acceptance") or {"status": "skipped", "checks": [], "summary": ["No frozen acceptance checks were defined for this build run."]}
                validation = {
                    "status": "passed" if bundle["status"] == "pass" else "failed_validation",
                    "reason": "" if bundle["status"] == "pass" else bundle["status"],
                    "witness": witness,
                    "acceptance": acceptance,
                }
            # Honest witness: fold deterministic output-schema conformance into the
            # witness so the build auditor (Dave) inherits a witness that reflects
            # what the artifact ACTUALLY produced — not a hollow "validation passed".
            if validation.get("status") != "skipped":
                self._apply_output_schema_conformance(preview, validation)
            trace_reflexivity = self._trace_report(refresh=False)
            payload = {
                "user_id": self.user_id,
                "session_id": ctx.session_id,
                "turn_id": ctx.turn_id,
                "stage4_slice": stage4_slice,
                "goal": str(preview.get("goal", "") or ""),
                "base_status": effective_base,
                "approved_validation": list(checks),
                "approved_acceptance": list(acceptance_items),
                "validation_result": validation,
                "trace_reflexivity": trace_reflexivity,
            }
            audit_ref = self.spine.record_turn_audit(payload)
            self.spine.persist_completed_turn(self.user_id, ctx.session_id, audit_ref)
            self.spine.record_shadow_traffic(payload)
            validation["audit_ref"] = audit_ref
            return validation
        finally:
            self.spine.close_child_session(ctx.session_id)

    def _apply_output_schema_conformance(self, preview: Dict[str, Any], validation: Dict[str, Any]) -> None:
        """Run the produced artifact against the contract's declared output schema
        and fold the deterministic result into the witness. This makes the witness
        REAL: the build auditor reads validation.witness, so it now sees what the
        artifact actually produced instead of trusting a hollow pass. Abstains
        silently when it cannot drive the artifact; a missing required field fails
        the build honestly. Never crashes the build (best-effort, guarded)."""
        try:
            spec = dict(preview.get("intake_spec") or preview.get("spec") or {})
            obligations = dict(spec.get("execution_obligations") or spec.get("build_contract") or {})
            structure = dict(obligations.get("structure") or spec.get("structure") or {})
            output_schema = list(structure.get("output_schema") or [])
            if not output_schema:
                return
            artifacts = [str(a) for a in (spec.get("required_artifacts") or spec.get("exact_filenames") or [])]
            py_files = [a for a in artifacts if a.endswith(".py")]
            out_files = [a for a in artifacts if not a.endswith(".py")]
            from mercy_output_conformance import (  # noqa: PLC0415
                FAIL, check_output_schema_conformance,
            )
            result = check_output_schema_conformance(
                workdir=self.ws.root,
                entrypoint=py_files[0] if py_files else "",
                output_file=out_files[0] if out_files else "",
                input_format=str(structure.get("input_format", "") or ""),
                input_columns=list(structure.get("required_columns") or []),
                output_schema=output_schema,
            )
        except Exception:  # noqa: BLE001
            return  # the honest witness must never crash the build
        witness = dict(validation.get("witness") or {})
        witness["checks"] = list(witness.get("checks") or []) + [result.as_dict()]
        witness["summary"] = list(witness.get("summary") or []) + [
            f"output_schema_conformance: {result.status} — {result.detail}"
        ]
        if result.status == FAIL:
            witness["status"] = "fail"
            validation["status"] = "failed_validation"
            validation["reason"] = validation.get("reason") or "output_schema_conformance"
        validation["witness"] = witness

    def _run_checkpoint_validation(
        self,
        preview: Dict[str, Any],
        reports: List[Dict[str, Any]],
        *,
        checkpoint_id: str,
        wave_index: int,
        is_final_wave: bool,
    ) -> Dict[str, Any]:
        checkpoint_checks = self._select_checkpoint_validation_checks(preview, reports, is_final_wave=is_final_wave)
        checkpoint_acceptance = self._select_checkpoint_acceptance_checks(
            preview,
            reports,
            checkpoint_checks,
            is_final_wave=is_final_wave,
        )
        if not checkpoint_checks and not checkpoint_acceptance:
            owned_paths = sorted({path for report in reports for path in self._report_owned_paths(report)})
            return {
                "status": "passed",
                "reason": "no_relevant_checkpoint_checks",
                "witness": {"status": "skipped", "checks": [], "summary": ["No deterministic witness checks were relevant for this checkpoint."]},
                "acceptance": {"status": "skipped", "checks": [], "summary": ["No frozen acceptance checks were relevant for this checkpoint."]},
                "checkpoint_id": checkpoint_id,
                "wave_index": wave_index,
                "owned_paths": owned_paths,
                "failure_ids": [],
                "path_snapshot": self._path_snapshot(owned_paths),
                "contract_deltas": [],
            }
        validation = self._run_validation(
            preview,
            reports,
            purpose=f"stage4_checkpoint_{wave_index:02d}_{checkpoint_id}",
            stage4_slice="checkpoint_validation",
            base_status="ok",
            validation_checks=checkpoint_checks,
            acceptance_checks=checkpoint_acceptance,
        )
        owned_paths = sorted({path for report in reports for path in self._report_owned_paths(report)})
        validation["checkpoint_id"] = checkpoint_id
        validation["wave_index"] = wave_index
        validation["owned_paths"] = owned_paths
        validation["failure_ids"] = sorted(
            self._failed_check_ids(validation.get("witness") or {})
            + self._failed_check_ids(validation.get("acceptance") or {})
        )
        validation["path_snapshot"] = self._path_snapshot(owned_paths)
        validation["contract_deltas"] = self._checkpoint_contract_deltas(validation)
        return validation

    def _build_repair_child(
        self,
        preview: Dict[str, Any],
        failed_reports: List[Dict[str, Any]],
        checkpoint: Dict[str, Any],
        *,
        attempt: int,
        wave_index: int,
        full_rewrite: bool,
    ) -> Dict[str, Any]:
        owned_paths = sorted({path for report in failed_reports for path in self._report_owned_paths(report)})
        required_outputs = sorted({path for report in failed_reports for path in list(report.get("required_outputs", []) or [])})
        forbidden_stale_paths = sorted({path for report in failed_reports for path in list(report.get("forbidden_stale_paths", []) or [])})
        summary_lines = self._checkpoint_failure_summary(checkpoint)
        contract_deltas = self._checkpoint_contract_deltas(checkpoint)
        strategy = (
            "FULL REWRITE REQUIRED. Replace the owned files entirely and do not patch around stale content."
            if full_rewrite
            else "NARROW REPAIR ONLY. Touch only the owned files and fix the failing behavior directly."
        )
        goal = str(preview.get("planner_goal", "") or preview.get("goal", "") or "").strip()
        required_lines = "\n- ".join(required_outputs) if required_outputs else "(none declared)"
        forbidden_lines = "\n- ".join(forbidden_stale_paths) if forbidden_stale_paths else "(none declared)"
        task = (
            f"{strategy}\n\n"
            "This is a checkpoint repair task, not a full project step.\n"
            "Ignore future-wave work. Do not create tests, README files, docs, or helper files unless they are explicitly owned.\n\n"
            f"Original project goal (for context only):\n{goal}\n\n"
            f"Owned paths:\n- " + ("\n- ".join(owned_paths) if owned_paths else "(none declared)") + "\n\n"
            f"Required outputs to preserve or produce:\n- {required_lines}\n\n"
            f"Forbidden stale paths/content targets:\n- {forbidden_lines}\n\n"
            f"Explicit unmet contract deltas:\n- " + ("\n- ".join(contract_deltas) if contract_deltas else "(none captured)") + "\n\n"
            f"Current checkpoint failures:\n- " + ("\n- ".join(summary_lines) if summary_lines else "(none captured)") + "\n\n"
            "Do not modify unrelated files. "
            "Do not solve replacement by deletion unless the parent explicitly authorized it. "
            "Return proposals only for the owned paths. "
            "If another file also needs changes, leave it untouched for a later wave."
        )
        return {
            "id": f"repair_wave{wave_index:02d}_attempt{attempt}",
            "role": "repair_worker",
            "task": task,
            "depends_on": [],
            "expected_output": "checkpoint passes after parent witness and frozen acceptance rerun",
            "mode": "build",
            "owned_paths": owned_paths,
            "required_outputs": required_outputs or owned_paths,
            "forbidden_stale_paths": forbidden_stale_paths,
        }

    def _reintegrate_worker(
        self,
        active: ActiveWorker,
        proposal: Dict[str, Any],
    ) -> Dict[str, Any]:
        ctx = active.ctx
        error = str(proposal.get("error", "") or "")
        path_diagnostics = self._proposal_path_diagnostics(ctx, proposal)
        held: List[tuple] = []
        files_written: List[str] = []
        applied_deletes: List[str] = []
        deferred_deletes: List[str] = []
        delta = {"keys_touched": [], "binding_events": []}
        status = "error" if error or proposal.get("status") == "error" else "ok"

        if status != "error":
            if path_diagnostics["unauthorized_writes"] or path_diagnostics["unauthorized_deletes"]:
                status = "error"
                parts: List[str] = []
                if path_diagnostics["unauthorized_writes"]:
                    parts.append(
                        "unauthorized writes: " + ", ".join(path_diagnostics["unauthorized_writes"])
                    )
                if path_diagnostics["unauthorized_deletes"]:
                    parts.append(
                        "unauthorized deletes: " + ", ".join(path_diagnostics["unauthorized_deletes"])
                    )
                error = "worker proposed changes outside owned_paths"
                if parts:
                    error = f"{error} ({'; '.join(parts)})"
            else:
                pre_memory = self._project_parent_memory()
                post_memory = pre_memory.clone()
                held = govern_decisions(post_memory, proposal.get("decisions", []))
                delta = self.spine.apply_governed_result(
                    self.user_id,
                    pre_memory,
                    post_memory,
                    {
                        "turn_id": ctx.turn_id,
                        "session_id": ctx.session_id,
                        "requested_surface": "private_conversational",
                        "focal_keys": [
                            decision.get("key") if ":" in str(decision.get("key", "")) else f"work:{decision.get('key')}"
                            for decision in proposal.get("decisions", [])
                            if decision.get("key")
                        ],
                        "correction_targets": [],
                        "proposed_key": None,
                        "proposed_value": None,
                        "proposed_verification": None,
                        "tags": ["stage4_worker_runtime", ctx.child_id, ctx.role or "worker", f"wave_{ctx.wave_index:02d}"],
                    },
                )
                # Decoupling decision (Roy-approved, 2026-06-12, live probability
                # run): a held conflict on a run-scoped work:* key — sibling
                # workers describing the same fact from different scopes — stays
                # HELD in the spine (visible to the witness, dream-resolvable)
                # but no longer discards the child's build artifacts. Worker
                # proposals cannot alter the frozen contract, and the verdict
                # layer judges the artifacts independently. Conflicts on
                # non-work keys (project/user beliefs) keep blocking.
                held_blocking = [item for item in held if not str(item[0]).startswith("work:")]
                if held_blocking:
                    status = "conflict"
                elif ctx.mode == "build":
                    for item in proposal.get("files", []) or []:
                        path = item.get("path")
                        content = item.get("content")
                        if isinstance(path, str) and isinstance(content, str):
                            self.ws.write(path, content)
                            files_written.append(path)
                    for item in proposal.get("deletions") or []:
                        path = str(item.get("path") or "")
                        if not path:
                            continue
                        if path in ctx.forbidden_stale_paths:
                            self.ws.delete(path)
                            applied_deletes.append(path)
                        else:
                            deferred_deletes.append(path)

        trace_reflexivity = self._trace_report(refresh=True)
        worker_meta = {
            "runner_mode": active.runner_mode,
            "elapsed_ms": round((time.time() - active.started_at) * 1000),
            "exit_code": proposal.get("_exit_code"),
            "stderr": str(proposal.get("_stderr", "") or ""),
        }
        payload = self._child_shadow_payload(
            ctx,
            proposal,
            held=held,
            status=status,
            files_written=files_written,
            applied_deletes=applied_deletes,
            deferred_deletes=deferred_deletes,
            delta=delta,
            error=error if status == "error" else None,
            trace_reflexivity=trace_reflexivity,
            sandbox_diff=dict(proposal.get("sandbox_diff") or {"written": [], "deleted": []}),
            worker_meta=worker_meta,
            path_diagnostics=path_diagnostics,
        )
        audit_ref = self.spine.record_turn_audit(payload)
        self.spine.persist_completed_turn(self.user_id, ctx.session_id, audit_ref)
        self.spine.record_shadow_traffic(payload)

        keep_sandbox = status == "error" and self.keep_failed_sandboxes
        self._cleanup_sandbox(ctx.sandbox_path, keep=keep_sandbox)
        self.spine.close_child_session(ctx.session_id)

        return {
            "id": ctx.child_id,
            "role": ctx.role,
            "mode": ctx.mode,
            "wave_index": ctx.wave_index,
            "status": status,
            "summary": proposal.get("summary", "") or proposal.get("note", ""),
            "files": files_written,
            "held": held,
            "deferred_deletes": deferred_deletes,
            "applied_deletes": applied_deletes,
            "proposed_files": [
                item.get("path")
                for item in proposal.get("files", [])
                if item.get("path")
            ],
            "proposed_decisions": list(proposal.get("decisions", [])),
            "important_files": list(proposal.get("important_files", [])),
            "key_items": list(proposal.get("key_items", [])),
            "risks": list(proposal.get("risks", [])),
            "open_questions": list(proposal.get("open_questions", [])),
            "coverage_paths": list(proposal.get("coverage_paths", [])),
            "owned_paths": list(ctx.owned_paths),
            "required_outputs": list(ctx.required_outputs),
            "forbidden_stale_paths": list(ctx.forbidden_stale_paths),
            "path_diagnostics": path_diagnostics,
            "sandbox_diff": dict(proposal.get("sandbox_diff") or {"written": [], "deleted": []}),
            "session_id": ctx.session_id,
            "audit_ref": audit_ref,
            "detail": error,
            "worker_meta": worker_meta,
        }

    def _run_wave(self, wave: List[Dict[str, Any]], wave_index: int) -> List[Dict[str, Any]]:
        active_workers = self._spawn_wave(wave, wave_index)
        proposals_by_id: Dict[str, Dict[str, Any]] = {}
        for active in active_workers:
            proposals_by_id[active.ctx.child_id] = self._collect_worker(active)

        reports: List[Dict[str, Any]] = []
        for child in wave:
            child_id = str(child["id"])
            active = next(item for item in active_workers if item.ctx.child_id == child_id)
            reports.append(self._reintegrate_worker(active, proposals_by_id[child_id]))

        # Advance Dream on parent reintegration waves, not child completions.
        memory = self._project_parent_memory()
        apply_wave_dream_bridge(
            memory,
            bundles=self.wave_bundles,
            focal_key_history=self.wave_focal_key_history,
            wave_index=wave_index,
            worker_reports=reports,
        )
        self.spine.apply_governed_result(
            self.user_id,
            self._project_parent_memory(),
            memory,
            {
                "turn_id": f"stage4_wave_{wave_index:04d}",
                "session_id": "",
                "requested_surface": "private_conversational",
                "focal_keys": [],
                "correction_targets": [],
                "proposed_key": None,
                "proposed_value": None,
                "proposed_verification": None,
                "tags": ["stage4_worker_runtime", "dream_wave_bridge", f"wave_{wave_index:02d}"],
            },
        )
        return reports

    def _run_wave_with_checkpoints(
        self,
        preview: Dict[str, Any],
        wave: List[Dict[str, Any]],
        wave_index: int,
        checkpoint_history: List[Dict[str, Any]],
        *,
        is_final_wave: bool,
    ) -> tuple[List[Dict[str, Any]], str]:
        reports = self._run_wave(wave, wave_index)
        if preview.get("mode") == "attach_recon":
            return reports, "ok"
        if any(report.get("status") == "error" for report in reports):
            return reports, "build_error"
        if any(report.get("status") == "conflict" for report in reports):
            return reports, "conflict"
        if not any(report.get("files") for report in reports):
            return reports, "ok"
        checkpoint = self._run_checkpoint_validation(
            preview,
            reports,
            checkpoint_id=f"wave_{wave_index:02d}_checkpoint",
            wave_index=wave_index,
            is_final_wave=is_final_wave,
        )
        checkpoint_history.append(checkpoint)
        if checkpoint.get("status") == "passed":
            return reports, "ok"

        current_reports = list(reports)
        for attempt in range(1, 3):
            full_rewrite = self._should_force_full_rewrite(current_reports, checkpoint, checkpoint_history[:-1])
            repair_child = self._build_repair_child(
                preview,
                current_reports,
                checkpoint,
                attempt=attempt,
                wave_index=wave_index,
                full_rewrite=full_rewrite,
            )
            repair_reports = self._run_wave([repair_child], wave_index * 100 + attempt)
            reports.extend(repair_reports)
            current_reports = list(repair_reports)
            if any(report.get("status") == "error" for report in repair_reports):
                return reports, "build_error"
            if any(report.get("status") == "conflict" for report in repair_reports):
                return reports, "conflict"
            checkpoint = self._run_checkpoint_validation(
                preview,
                repair_reports,
                checkpoint_id=f"wave_{wave_index:02d}_repair_{attempt}",
                wave_index=wave_index,
                is_final_wave=is_final_wave,
            )
            checkpoint_history.append(checkpoint)
            if checkpoint.get("status") == "passed":
                return reports, "ok"
        gap_evidence = self._knowledge_gap_evidence(checkpoint_history)
        if gap_evidence:
            # Global escalation is a RECOMMENDATION (a visible defer with a
            # structured re-research suggestion), not an automatic loop — we
            # watch this rule fire honestly before giving it control.
            checkpoint_history[-1]["re_research_gaps"] = gap_evidence
            return reports, "knowledge_gap_re_research"
        return reports, "repair_failure"

    @staticmethod
    def _knowledge_gap_evidence(checkpoint_history: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Local-vs-global rule (Move 2C): stay local by default.

        A failed check is evidence of a real KNOWLEDGE gap (not a coding slip)
        only when BOTH hold:
          (a) the same check id failed in >= 2 distinct checkpoints — repair
              didn't move it, so it is not a flake; and
          (b) the check's sourced_from belief sits at low authority (PROTO /
              INFERRED / RESEARCH_BRIEF) — the CLAIM under test was never
              observed or user-confirmed, so the claim itself is the suspect.
        Checks without sourced_from provenance stay local (absence of grounding
        is never grounds to escalate). OBSERVED / USER_CORRECTION sourced checks
        stay local too: the claim is solid, the code is wrong."""
        low_authority = {"PROTO", "INFERRED", "RESEARCH_BRIEF"}
        failures_by_id: Dict[str, List[Dict[str, Any]]] = {}
        for checkpoint in list(checkpoint_history or []):
            seen_in_checkpoint: set[str] = set()
            for block_name in ("witness", "acceptance"):
                block = checkpoint.get(block_name) or {}
                for item in list(block.get("checks", []) or []):
                    if item.get("status") in {"pass", "skipped"}:
                        continue
                    check_id = str(item.get("id", "") or "")
                    if not check_id or check_id in seen_in_checkpoint:
                        continue
                    seen_in_checkpoint.add(check_id)
                    failures_by_id.setdefault(check_id, []).append(item)
        evidence: List[Dict[str, Any]] = []
        for check_id, items in failures_by_id.items():
            if len(items) < 2:
                continue
            sourced = items[-1].get("sourced_from") or {}
            source_name = str(sourced.get("source", "") or "")
            if source_name not in low_authority:
                continue
            subject = str(sourced.get("subject", "") or "")
            predicate = str(sourced.get("predicate", "") or "")
            obj = str(sourced.get("object", "") or "")
            evidence.append({
                "check_id": check_id,
                "failed_checkpoints": len(items),
                "sourced_from": {
                    "subject": subject, "predicate": predicate,
                    "object": obj, "source": source_name,
                },
                "suggested_question": (
                    f"Is the claim '{subject} {predicate} {obj}' actually true? "
                    f"(claim source: {source_name}; never observed or user-confirmed)"
                ).strip(),
            })
        return evidence

    @staticmethod
    def _base_overall_status(reports: List[Dict[str, Any]]) -> str:
        if any(report.get("status") == "error" for report in reports):
            return "build_error"
        if any(report.get("status") == "conflict" for report in reports):
            return "conflict"
        return "ok"

    def _auditor_shadow_payload(
        self,
        ctx: ChildRunContext,
        record: Dict[str, Any],
        report: Dict[str, Any],
        *,
        trace_reflexivity: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "session_id": ctx.session_id,
            "turn_id": ctx.turn_id,
            "stage4_slice": "builder_auditor",
            "goal": str(record.get("goal", "") or ""),
            "builder_auditor_record": record,
            "builder_auditor_report": report,
            "trace_reflexivity": trace_reflexivity,
        }

    def _run_builder_auditor(
        self,
        preview: Dict[str, Any],
        reports: List[Dict[str, Any]],
        validation: Dict[str, Any],
        candidate_status: str,
    ) -> Dict[str, Any]:
        ctx = self._open_context(
            purpose="stage4_builder_auditor",
            child_id="builder_auditor",
            role="builder_auditor",
            task=str(preview.get("goal", "") or ""),
        )
        try:
            record = build_validation_record(
                preview=preview,
                reports=reports,
                validation=validation,
                candidate_status=candidate_status,
            )
            if self.builder_auditor_fn is not None:
                report = self.builder_auditor_fn(
                    record,
                    self.builder_model,
                    os.environ.get("MERCY_V2_STAGE4_AUDITOR_BACKEND", "ollama"),
                )
            else:
                report = audit_build_validation(
                    record,
                    builder_model=self.builder_model,
                    backend=os.environ.get("MERCY_V2_STAGE4_AUDITOR_BACKEND", "ollama"),
                ).as_dict()
            report["parent_route"] = route_build_validation_audit(record, report).as_dict()
            trace_reflexivity = self._trace_report(refresh=False)
            payload = self._auditor_shadow_payload(
                ctx,
                record,
                report,
                trace_reflexivity=trace_reflexivity,
            )
            audit_ref = self.spine.record_turn_audit(payload)
            self.spine.persist_completed_turn(self.user_id, ctx.session_id, audit_ref)
            self.spine.record_shadow_traffic(payload)
            report["audit_ref"] = audit_ref
            return report
        finally:
            self.spine.close_child_session(ctx.session_id)

    @staticmethod
    def _overall_status(reports: List[Dict[str, Any]], validation: Optional[Dict[str, Any]]) -> str:
        base = Orchestrator._base_overall_status(reports)
        if base != "ok":
            return base
        if validation is None:
            return "success"
        return "success" if validation.get("status") == "passed" else "failed_validation"

    # ------------------------------------------------------------------
    # Witness and reporting
    # ------------------------------------------------------------------

    def _witness_shadow_payload(
        self,
        ctx: ChildRunContext,
        goal: str,
        report: Dict[str, Any],
        *,
        child_audit_refs: List[str],
        trace_reflexivity: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "session_id": ctx.session_id,
            "turn_id": ctx.turn_id,
            "stage4_slice": "witness",
            "goal": goal,
            "child_id": ctx.child_id,
            "child_role": ctx.role,
            "child_task": ctx.task,
            "visible_memory": [
                {
                    "key": binding.key,
                    "value": binding.value,
                    "verification": binding.verification,
                    "conflict_status": binding.conflict_status,
                    "exposure": binding.exposure,
                    "visibility": binding.visibility,
                }
                for binding in ctx.pre_memory.bindings
            ],
            "shared_self_model": ctx.self_model,
            "child_audit_refs": child_audit_refs,
            "witness_report": report,
            "trace_reflexivity": trace_reflexivity,
        }

    def _run_witness(self, goal: str, reports: List[Dict[str, Any]]) -> Dict[str, Any]:
        ctx = self._open_context(
            purpose="stage4_witness",
            child_id="witness",
            role="witness",
            task=goal,
        )
        try:
            child_audit_refs = [
                report["audit_ref"]
                for report in reports
                if report.get("audit_ref")
            ]
            child_audits = [
                self._turn_audit_by_id(audit_ref)
                for audit_ref in child_audit_refs
            ]
            trace_reflexivity = self._trace_report(refresh=False)
            witness_report = mercy_stage4_witness.build_witness_report(
                user_id=self.user_id,
                goal=goal,
                child_audits=child_audits,
                trace_report=trace_reflexivity,
                beliefs=self.spine.belief_view(self.user_id),
                status=self.spine.status_view(self.user_id, self._loaded_files()),
            )
            payload = self._witness_shadow_payload(
                ctx,
                goal,
                witness_report,
                child_audit_refs=child_audit_refs,
                trace_reflexivity=trace_reflexivity,
            )
            audit_ref = self.spine.record_turn_audit(payload)
            self.spine.persist_completed_turn(self.user_id, ctx.session_id, audit_ref)
            self.spine.record_shadow_traffic(payload)
            return {
                "session_id": ctx.session_id,
                "audit_ref": audit_ref,
                "report": witness_report,
            }
        finally:
            self.spine.close_child_session(ctx.session_id)

    def _status_report(
        self,
        goal: str,
        reports: List[Dict[str, Any]],
        witness: Dict[str, Any],
        validation: Optional[Dict[str, Any]] = None,
    ) -> None:
        print("\n=== STATUS REPORT ===")
        ok = sum(1 for report in reports if report["status"] == "ok")
        conf = sum(1 for report in reports if report["status"] == "conflict")
        err = sum(1 for report in reports if report["status"] == "error")
        for report in reports:
            tag = {"ok": "OK ", "conflict": "HOLD", "error": "ERR "}[report["status"]]
            files = ", ".join(report.get("files", [])) or "(no files)"
            print(f"  [{tag}] {report['id']}: {report.get('summary') or report.get('detail', '')}")
            print(f"         files: {files}")
            if report.get("held"):
                print(f"         conflicts held: {report['held']}")
            if report.get("applied_deletes"):
                print(f"         stale paths removed: {report['applied_deletes']}")
            if report.get("deferred_deletes"):
                print(f"         deletions awaiting your ok: {report['deferred_deletes']}")
        status = self.spine.status_view(self.user_id, self._loaded_files())
        print(f"\n  {len(reports)} workers: {ok} ok, {conf} held-conflict, {err} error")
        print(f"  held project decisions: {self._decisions() or '(none)'}")
        print(f"  unresolved conflict sets: {status['unresolvedConflictSets']}")
        summary = witness.get("report", {}).get("summary") or []
        if summary:
            print("  witness:")
            for line in summary:
                print(f"    - {line}")
        if validation is not None:
            print(f"  validation: {validation.get('status')}")
            for line in list((validation.get("witness") or {}).get("summary", [])):
                print(f"    - {line}")
            auditor = validation.get("auditor") or {}
            if auditor.get("warning"):
                print(f"  builder-auditor warning: {auditor['warning']}")
            if auditor.get("parse_error"):
                print(f"  builder-auditor parse error: {auditor['parse_error']}")
            if (auditor.get("parent_route") or {}).get("output"):
                print(f"  builder-auditor route: {auditor['parent_route']['output']}")
            if auditor.get("flags"):
                print("  builder-auditor flags:")
                for flag in auditor["flags"]:
                    print(f"    - {flag.get('type')}: {flag.get('explanation', '')}")

    @staticmethod
    def _aggregate_recon(reports: List[Dict[str, Any]]) -> Dict[str, Any]:
        summaries = [str(report.get("summary", "") or "") for report in reports if report.get("summary")]
        important = sorted({item for report in reports for item in report.get("important_files", [])})
        key_items = sorted({item for report in reports for item in report.get("key_items", [])})
        risks = sorted({item for report in reports for item in report.get("risks", [])})
        questions = sorted({item for report in reports for item in report.get("open_questions", [])})
        coverage = sorted({item for report in reports for item in report.get("coverage_paths", [])})
        return {
            "summary": "\n\n".join(summaries),
            "hotspots": important,
            "key_items": key_items,
            "risks": risks,
            "open_questions": questions,
            "coverage_paths": coverage,
        }

    # ------------------------------------------------------------------
    # Public execution
    # ------------------------------------------------------------------

    def execute_approved_preview(self, preview: Dict[str, Any]) -> Dict[str, Any]:
        goal = str(preview.get("goal", "") or "")
        plan = enrich_plan_with_acceptance_constraints(dict(preview.get("plan") or {}))
        preview["plan"] = plan
        children = list(plan.get("children") or [])
        waves = build_dependency_waves(children, max_parallel=self.max_parallel)
        checkpoint_history: List[Dict[str, Any]] = []
        execution_status = "ok"

        print(f"\n=== PLAN MODE ===\ngoal: {goal}")
        print(f"  rationale: {plan.get('rationale', '')}")
        print(f"  parent will spawn {len(children)} child(ren) across {len(waves)} wave(s):")
        for idx, wave in enumerate(waves, start=1):
            child_ids = ", ".join(str(child["id"]) for child in wave)
            print(f"    wave {idx}: {child_ids}")
        print("\n=== SPAWNING CHILDREN ===")

        reports: List[Dict[str, Any]] = []
        for wave_index, wave in enumerate(waves, start=1):
            print(f"\n  -- wave {wave_index}/{len(waves)} --")
            wave_reports, execution_status = self._run_wave_with_checkpoints(
                preview,
                wave,
                wave_index,
                checkpoint_history,
                is_final_wave=wave_index == len(waves),
            )
            for report in wave_reports:
                if report["status"] == "error":
                    print(f"     [error] {report['id']}: {report['detail']}")
                if report["status"] == "conflict":
                    for key, old, new in report.get("held", []):
                        print(
                            f"     [mercy:HOLD] {report['id']} proposed {key} = '{new}', "
                            f"conflicting with '{old}' - held, not applied."
                        )
                for path in report.get("files", []):
                    print(f"     [write] {path}")
                reports.append(report)
            if execution_status != "ok":
                break

        validation: Optional[Dict[str, Any]] = None
        if preview.get("mode") != "attach_recon":
            validation = self._run_validation(preview, reports, base_status=execution_status)
            validation["checkpoint_history"] = checkpoint_history
            candidate_status = execution_status if execution_status != "ok" else self._overall_status(reports, validation)
            auditor = self._run_builder_auditor(preview, reports, validation, candidate_status)
            validation["auditor"] = auditor
            validation["artifact_refs"] = [
                ref for ref in [validation.get("audit_ref"), auditor.get("audit_ref")] if ref
            ]

        witness = self._run_witness(goal, reports)
        self._status_report(goal, reports, witness, validation)
        result = {
            "preview": preview,
            "plan": plan,
            "reports": reports,
            "checkpoint_history": checkpoint_history,
            "witness": witness,
            "project_session_id": self.project_session_id,
            "overall_status": execution_status if execution_status != "ok" else self._overall_status(reports, validation),
            "final_decisions": self._decisions(),
            "final_status": self.spine.status_view(self.user_id, self._loaded_files()),
            "files": self.ws.list_files(),
        }
        for checkpoint in checkpoint_history:
            if checkpoint.get("re_research_gaps"):
                result["re_research_gaps"] = list(checkpoint["re_research_gaps"])
                break
        if validation is not None:
            result["validation"] = validation
        if preview.get("mode") == "attach_recon":
            result["recon"] = self._aggregate_recon(reports)
            result["source_manifest"] = [
                {
                    "child_id": report["id"],
                    "coverage_paths": list(report.get("coverage_paths", [])),
                    "important_files": list(report.get("important_files", [])),
                    "risks": list(report.get("risks", [])),
                    "open_questions": list(report.get("open_questions", [])),
                }
                for report in reports
            ]
        return result

    def run(self, goal: str) -> Dict[str, Any]:
        preview = self.build_plan_preview(goal)
        if "_error" in preview:
            print(f"  [planner error] {preview['_error']}\n    {preview.get('raw', '')[:200]}")
            return preview
        return self.execute_approved_preview(preview)


def main() -> None:
    if len(sys.argv) < 3:
        print('usage: python mercy_orchestrator.py <workdir> "<goal>"')
        raise SystemExit(2)
    orch = Orchestrator(sys.argv[1])
    print(f"Mercy orchestrator | executor={EXECUTOR_MODEL} | workspace={orch.ws.root}")
    orch.run(sys.argv[2])


if __name__ == "__main__":
    main()
