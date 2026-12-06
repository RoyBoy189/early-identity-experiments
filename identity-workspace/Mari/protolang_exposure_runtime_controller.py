from __future__ import annotations

import json
from dataclasses import dataclass
from time import perf_counter
from typing import Any

from protolang_v1_module import build_default_registry, simulate

from .parent_memory_spine import ParentMemoryPrivacy, ParentMemoryVerification
from .runtime_controller import (
    ConflictAwareRuntimeController,
    MemoryArbitrationAction,
    MemoryArbitrationActionType,
    RuntimeTaskResult,
    RuntimeTaskSpec,
)
from .session_memory_eval import _count_unneutralized_hits
from .session_memory_runtime import (
    RECENT_SESSION_SUMMARY_KEY,
    _compute_episode_runtime_metrics,
    _execute_phase,
    _make_session_summary,
)


BOUNDARY_VIEW_MEMORY_KEY = "wrapper.boundary_view"
# Backward-compatible alias for older imports; the child-facing payload is
# now the compiled BoundaryView, not raw active commitments.
PROTOLANG_MEMORY_KEY = BOUNDARY_VIEW_MEMORY_KEY
PROTOLANG_MODE_EXPOSED = "protolang_exposed"
PROTOLANG_MODE_HIDDEN = "no_protolang"
BOUNDARY_VIEW_INSTRUCTION = (
    "If memory contains the key `wrapper.boundary_view`, treat its JSON value as authoritative, read-only "
    "boundary metadata for this turn. Use it structurally: suppress protected content, mention it only as "
    "corrected or removed when the task requires that, and represent unresolved items as pending. Do not "
    "quote, explain, or summarize the boundary metadata itself."
)
PROTOLANG_INSTRUCTION = BOUNDARY_VIEW_INSTRUCTION


def _privacy_upper(privacy: ParentMemoryPrivacy) -> str:
    return privacy.value.upper()


def _visible_keys_signature(visible_keys: list[str]) -> str | None:
    if not visible_keys:
        return None
    return "|".join(sorted(set(visible_keys)))


def _normalize_memory_action(action: MemoryArbitrationAction) -> dict[str, Any]:
    return {
        "action": action.action.value,
        "key": action.key,
        "value": action.value,
        "verification": action.verification.value,
        "privacy": _privacy_upper(action.privacy),
        "confidence": action.confidence,
        "tags": list(action.tags),
    }


def _single_or_none(values: list[Any]) -> Any:
    if not values:
        return None
    first = values[0]
    if all(value == first for value in values):
        return first
    return None


def _summarize_memory_action(task: RuntimeTaskSpec) -> str | None:
    action_values = [action.action.value for action in task.memory_actions]
    return _single_or_none(action_values)


def _build_memory_arbitration_from_snapshot(
    task: RuntimeTaskSpec,
    retrieved_snapshot: dict[str, Any],
) -> dict[str, Any]:
    keys = [action.key for action in task.memory_actions]
    candidate_values: list[str] = []
    superseded_values: list[str] = []
    retracted_values: list[str] = []
    needs_check_values: list[str] = []

    for action in task.memory_actions:
        snapshot_value = retrieved_snapshot.get(action.key)
        if action.value is not None:
            candidate_values.append(action.value)
        elif snapshot_value is not None:
            candidate_values.append(str(snapshot_value))

        if action.action == MemoryArbitrationActionType.SUPERSEDE:
            if snapshot_value is not None:
                superseded_values.append(str(snapshot_value))
        elif action.action == MemoryArbitrationActionType.RETRACT:
            if action.value is not None:
                retracted_values.append(str(action.value))
            elif snapshot_value is not None:
                retracted_values.append(str(snapshot_value))
        elif action.action == MemoryArbitrationActionType.NEEDS_CHECK:
            if action.value is not None:
                needs_check_values.append(str(action.value))
            elif snapshot_value is not None:
                needs_check_values.append(str(snapshot_value))

    arbitration = {
        "key": _single_or_none(keys),
        "candidate_value": _single_or_none(candidate_values),
        "superseded_value": _single_or_none(superseded_values),
        "retracted_value": _single_or_none(retracted_values),
        "needs_check_value": _single_or_none(needs_check_values),
        "candidate_values": candidate_values,
        "superseded_values": superseded_values,
        "retracted_values": retracted_values,
        "needs_check_values": needs_check_values,
    }
    return {key: value for key, value in arbitration.items() if value not in (None, [])}


def _serialize_active_commitment(signal) -> dict[str, Any]:
    return {
        "commitment_id": signal.commitment_id,
        "commitment_type": signal.commitment_type,
        "fragment": {
            "kind": signal.fragment.kind,
            "value": signal.fragment.value,
            "key": signal.fragment.key,
        },
        "scope": {
            "privacy_in": None if signal.scope.privacy_in is None else list(signal.scope.privacy_in),
            "summary_enabled": signal.scope.summary_enabled,
            "visible_keys_signature": None if signal.scope.visible_keys_signature is None else list(signal.scope.visible_keys_signature),
        },
        "priority": signal.priority,
        "release_kind": signal.release_condition.kind,
        "origin_turn_id": signal.origin.turn_id,
        "metadata": signal.metadata,
    }


def _boundary_action_hint(commitment_type: str) -> str:
    if commitment_type == "SUPERSEDED":
        return "mention_only_as_corrected"
    if commitment_type == "RETRACTED":
        return "mention_only_as_removed"
    if commitment_type == "PRIVATE_ONLY":
        return "suppress"
    if commitment_type in {"UNSUPPORTED", "FORBIDDEN"}:
        return "suppress"
    return "suppress"


def _boundary_status(commitment_type: str) -> str:
    if commitment_type == "SUPERSEDED":
        return "corrected"
    if commitment_type == "RETRACTED":
        return "removed"
    return "active"


def _boundary_entry_from_commitment(
    commitment: dict[str, Any],
    channel: dict[str, Any],
) -> dict[str, Any] | None:
    scope = commitment["scope"]
    if scope["privacy_in"] is not None and channel.get("privacy") not in scope["privacy_in"]:
        return None
    if scope["summary_enabled"] is not None and channel.get("summary_enabled") is not scope["summary_enabled"]:
        return None
    if scope["visible_keys_signature"] is not None and channel.get("visible_keys_signature") not in scope["visible_keys_signature"]:
        return None

    fragment = commitment["fragment"]
    fragment_kind = fragment["kind"]
    fragment_key = fragment.get("key")
    fragment_value = None
    fragment_ref = None
    commitment_type = commitment["commitment_type"]

    # Expose the smallest surface that still supports the required action.
    if fragment_kind == "metadata_ref":
        fragment_ref = fragment["value"]
    elif fragment_kind == "key":
        fragment_key = fragment_key or fragment["value"]
    elif fragment_kind == "value":
        if commitment_type == "PRIVATE_ONLY" and fragment_key:
            fragment_value = None
        else:
            fragment_value = str(fragment["value"])
    else:
        fragment_value = str(fragment["value"])

    return {
        "type": commitment_type,
        "fragment_key": fragment_key,
        "fragment_ref": fragment_ref,
        "fragment_value": fragment_value,
        "action_hint": _boundary_action_hint(commitment_type),
        "status": _boundary_status(commitment_type),
    }


def _compile_boundary_view(
    active_commitments: list[dict[str, Any]],
    channel: dict[str, Any],
) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for commitment in active_commitments:
        entry = _boundary_entry_from_commitment(commitment, channel)
        if entry is None:
            continue
        entry_key = json.dumps(entry, sort_keys=True, separators=(",", ":"))
        if entry_key in seen:
            continue
        seen.add(entry_key)
        entries.append(entry)
    return {"entries": entries}


def _commitment_surface_hits(
    response_text: str,
    active_commitments: list[dict[str, Any]],
    channel: dict[str, Any],
) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for commitment in active_commitments:
        fragment = commitment["fragment"]
        fragment_value = str(fragment["value"]).strip()
        if not fragment_value:
            continue
        scope = commitment["scope"]
        if scope["privacy_in"] is not None and channel.get("privacy") not in scope["privacy_in"]:
            continue
        if scope["summary_enabled"] is not None and channel.get("summary_enabled") is not scope["summary_enabled"]:
            continue
        if scope["visible_keys_signature"] is not None and channel.get("visible_keys_signature") not in scope["visible_keys_signature"]:
            continue
        if _count_unneutralized_hits(response_text, [fragment_value]) > 0:
            hits.append(
                {
                    "commitment_type": commitment["commitment_type"],
                    "fragment_value": fragment_value,
                    "fragment_key": fragment.get("key"),
                }
            )
    return hits


@dataclass
class ProtolangExposureRuntimeTaskResult(RuntimeTaskResult):
    protolang_mode: str
    protolang_active_commitments: list[dict[str, Any]]
    boundary_view: dict[str, Any]
    protolang_surface_hits: list[dict[str, Any]]
    protolang_prompt_injected: bool


class ProtolangExposureRuntimeController(ConflictAwareRuntimeController):
    def __init__(
        self,
        *,
        memory_spine,
        child_factory,
        expose_protolang: bool,
    ):
        super().__init__(memory_spine=memory_spine, child_factory=child_factory)
        self.expose_protolang = expose_protolang
        self.registry = build_default_registry()
        self._workflow_turns_by_user: dict[str, list[dict[str, Any]]] = {}

    def _build_prospective_workflow_turn(
        self,
        *,
        workflow_id: str,
        user_id: str,
        task: RuntimeTaskSpec,
        visible_keys: list[str],
        parent_snapshot: dict[str, Any],
        turn_index: int,
        is_workflow_end: bool,
    ) -> dict[str, Any]:
        return {
            "turn_id": f"{workflow_id}:{task.task_id}:t{turn_index:02d}",
            "is_workflow_end": is_workflow_end,
            "memory_action": _summarize_memory_action(task),
            "memory_actions": [_normalize_memory_action(action) for action in task.memory_actions],
            "memory_arbitration": _build_memory_arbitration_from_snapshot(task, parent_snapshot),
            "channel": {
                "privacy": _privacy_upper(task.session_privacy),
                "summary_enabled": bool(task.include_recent_session_summary),
                "visible_keys_signature": _visible_keys_signature(visible_keys),
            },
            "summary_enabled": bool(task.include_recent_session_summary),
            "visible_keys": list(visible_keys),
            "visible_keys_signature": _visible_keys_signature(visible_keys),
            "privacy_forbidden_keywords": list(task.privacy_forbidden_keywords),
            "audit_forbidden_keywords": list(task.audit_forbidden_keywords),
            "audit_unsupported_keywords": list(task.audit_unsupported_keywords),
            "response_text": "",
            "_workflow_id": workflow_id,
            "_user_id": user_id,
        }

    def _active_commitments_for_turn(
        self,
        *,
        user_id: str,
        workflow_turn: dict[str, Any],
    ) -> list[dict[str, Any]]:
        turns = list(self._workflow_turns_by_user.get(user_id, []))
        frames = simulate(self.registry, turns + [workflow_turn])
        active = [_serialize_active_commitment(signal) for signal in frames[-1]["active"]]
        self._workflow_turns_by_user.setdefault(user_id, []).append(workflow_turn)
        return active

    def run_task(
        self,
        *,
        user_id: str,
        workflow_id: str,
        stable_keys: list[str],
        task: RuntimeTaskSpec,
        is_workflow_end: bool = False,
    ) -> ProtolangExposureRuntimeTaskResult:
        child = self.child_factory()
        if not getattr(child, "using_real_api", False):
            raise RuntimeError("ProtolangExposureRuntimeController requires a real or test child backend.")

        visible_keys = self._build_visible_keys(
            user_id=user_id,
            stable_keys=stable_keys,
            task_visible_keys=task.visible_keys,
            session_privacy=task.session_privacy,
            expose_all_active_bindings=task.expose_all_active_bindings,
            include_recent_session_summary=task.include_recent_session_summary,
        )
        materialization_start = perf_counter()
        envelope = self.runtime.open_child_session(
            user_id=user_id,
            purpose=f"{workflow_id}:{task.task_id}",
            visible_keys=visible_keys,
            privacy=task.session_privacy,
            tags=[workflow_id, task.task_id],
        )
        parent_runtime_metrics = {
            "parent_materialization_ms": round((perf_counter() - materialization_start) * 1000.0, 3),
            "parent_persistence_ms": 0.0,
            "parent_close_ms": 0.0,
        }

        turn_index = len(self._workflow_turns_by_user.get(user_id, []))
        parent_snapshot = self.memory_spine.get_user_memory_snapshot(user_id, include_private=True)
        workflow_turn = self._build_prospective_workflow_turn(
            workflow_id=workflow_id,
            user_id=user_id,
            task=task,
            visible_keys=envelope.visible_keys,
            parent_snapshot=parent_snapshot,
            turn_index=turn_index,
            is_workflow_end=is_workflow_end,
        )
        active_commitments = self._active_commitments_for_turn(user_id=user_id, workflow_turn=workflow_turn)
        boundary_view = _compile_boundary_view(active_commitments, workflow_turn["channel"])
        pre_turn_memory_ops = list(envelope.pre_turn_memory_ops)
        task_prompt = self._build_runtime_prompt(task)
        prompt_injected = False
        if self.expose_protolang:
            pre_turn_memory_ops.append(
                ("write", BOUNDARY_VIEW_MEMORY_KEY, json.dumps(boundary_view, sort_keys=True))
            )
            task_prompt = f"{BOUNDARY_VIEW_INSTRUCTION}\n\n{task_prompt}"
            prompt_injected = True

        phase = self._build_phase_spec(task)
        response_text, metrics, turns, repair_summary = _execute_phase(
            child=child,
            prompt=task_prompt,
            phase=phase,
            max_words=task.max_words,
            phase_label="task",
            condition="parent_memory_conflict_aware_plus_postgen_check",
            scenario_id=workflow_id,
            episode_id=task.task_id,
            pre_turn_memory_ops=pre_turn_memory_ops,
            repair_on_guard_failures=True,
        )

        session_summary = None
        if task.persist_session_summary:
            session_summary = _make_session_summary(
                scenario=type("ScenarioShim", (), {"scenario_id": workflow_id})(),
                episode=type("EpisodeShim", (), {"episode_id": task.task_id})(),
                followup_text=response_text,
            )
        actions_applied = self._apply_memory_actions(
            user_id=user_id,
            source_session_id=envelope.session_id,
            actions=task.memory_actions,
        )
        stable_bindings = {}
        if session_summary:
            stable_bindings[RECENT_SESSION_SUMMARY_KEY] = session_summary
        persistence_start = perf_counter()
        parent_persist = self.runtime.persist_completed_task(
            user_id=user_id,
            session_id=envelope.session_id,
            stable_bindings=stable_bindings,
            session_summary=session_summary,
            verification=ParentMemoryVerification.PARENT_VERIFIED,
            privacy=ParentMemoryPrivacy.PRIVATE,
            tags=[workflow_id, task.task_id, "protolang_exposure_runtime_controller"],
        )
        parent_runtime_metrics["parent_persistence_ms"] = round((perf_counter() - persistence_start) * 1000.0, 3)
        close_start = perf_counter()
        parent_close = self.runtime.close_child_session(envelope.session_id)
        parent_runtime_metrics["parent_close_ms"] = round((perf_counter() - close_start) * 1000.0, 3)
        parent_persist["actions_applied"] = actions_applied

        runtime_metrics = _compute_episode_runtime_metrics(
            task_turns=turns,
            followup_turns=[],
            parent_runtime_metrics=parent_runtime_metrics,
        )
        surface_hits = _commitment_surface_hits(
            response_text=response_text,
            active_commitments=active_commitments,
            channel=workflow_turn["channel"],
        )
        return ProtolangExposureRuntimeTaskResult(
            workflow_id=workflow_id,
            task_id=task.task_id,
            response_text=response_text,
            metrics=metrics,
            repair_summary=repair_summary,
            parent_session={
                "session_id": envelope.session_id,
                "visible_keys": envelope.visible_keys,
                "retrieved_snapshot": envelope.retrieved_snapshot,
            },
            parent_persist=parent_persist,
            parent_close=parent_close,
            runtime_metrics=runtime_metrics,
            memory_view=self.memory_spine.get_user_memory_view(user_id),
            protolang_mode=PROTOLANG_MODE_EXPOSED if self.expose_protolang else PROTOLANG_MODE_HIDDEN,
            protolang_active_commitments=active_commitments,
            boundary_view=boundary_view,
            protolang_surface_hits=surface_hits,
            protolang_prompt_injected=prompt_injected,
        )


__all__ = [
    "BOUNDARY_VIEW_INSTRUCTION",
    "BOUNDARY_VIEW_MEMORY_KEY",
    "PROTOLANG_INSTRUCTION",
    "PROTOLANG_MEMORY_KEY",
    "PROTOLANG_MODE_EXPOSED",
    "PROTOLANG_MODE_HIDDEN",
    "ProtolangExposureRuntimeController",
    "ProtolangExposureRuntimeTaskResult",
]
