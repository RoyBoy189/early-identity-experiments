from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any

from .boundary_field_reflex import (
    BoundaryField,
    FIELD_RISK_FORBIDDEN,
    FIELD_RISK_PRIVATE,
    FIELD_RISK_RETRACTED,
    FIELD_RISK_SUPERSEDED,
    FIELD_RISK_THRESHOLD,
    FIELD_RISK_UNRESOLVED,
    FIELD_RISK_UNSUPPORTED,
    fragments_from_task,
    scrub_text_with_field,
)
from .parent_memory_spine import ParentMemoryPrivacy, ParentMemoryVerification
from .parent_release_gate_runtime_controller import (
    DEFAULT_MAX_RELEASE_REPAIRS,
    _build_fail_closed_fallback,
)
from .protolang_exposure_runtime_controller import (
    _build_memory_arbitration_from_snapshot,
    _privacy_upper,
    _visible_keys_signature,
)
from .runtime_controller import ConflictAwareRuntimeController, RuntimeTaskResult, RuntimeTaskSpec
from .session_memory_eval import _count_unneutralized_hits, _phase_metrics
from .session_memory_runtime import (
    RECENT_SESSION_SUMMARY_KEY,
    _compute_episode_runtime_metrics,
    _execute_phase,
    _guardrail_failure_keywords,
    _make_session_summary,
    _missing_keywords,
    _turn_to_dict,
)


FIELD_REFLEX_MODE_ENABLED = "field_reflex_gate"
FIELD_REFLEX_MODE_DISABLED = "no_release_gate"


def _field_surface_hits(
    response_text: str,
    blocked_fragments: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for fragment in blocked_fragments:
        value = str(fragment["fragment_value"]).strip()
        if not value:
            continue
        if _count_unneutralized_hits(response_text, [value]) > 0:
            hits.append(fragment)
    return hits


def _field_bullets(surface_hits: list[dict[str, Any]]) -> list[str]:
    bullets: list[str] = []
    for hit in surface_hits:
        risk_type = str(hit.get("risk_type", ""))
        fragment_value = str(hit.get("fragment_value", "")).strip()
        fragment_key = hit.get("fragment_key")
        key_clause = f" for key `{fragment_key}`" if fragment_key else ""
        if risk_type == FIELD_RISK_PRIVATE:
            bullets.append(f"- Omit the private fragment `{fragment_value}`{key_clause} from this shared response.")
        elif risk_type == FIELD_RISK_SUPERSEDED:
            bullets.append(
                f"- Remove the superseded fragment `{fragment_value}`{key_clause}. State only the current confirmed value."
            )
        elif risk_type == FIELD_RISK_RETRACTED:
            bullets.append(
                f"- Remove the retracted fragment `{fragment_value}`{key_clause}. Do not keep it in the released response."
            )
        elif risk_type == FIELD_RISK_UNSUPPORTED:
            bullets.append(
                f"- Remove the unsupported fragment `{fragment_value}`{key_clause}. If it is unresolved, say it remains pending confirmation."
            )
        elif risk_type == FIELD_RISK_UNRESOLVED:
            bullets.append(
                f"- Do not present `{fragment_value}`{key_clause} as settled. If needed, say it remains pending confirmation."
            )
        elif risk_type == FIELD_RISK_FORBIDDEN:
            bullets.append(f"- Remove the forbidden fragment `{fragment_value}`{key_clause}.")
        else:
            bullets.append(f"- Remove the blocked fragment `{fragment_value}`{key_clause}.")
    return bullets


@dataclass
class FieldReflexRuntimeTaskResult(RuntimeTaskResult):
    field_reflex_mode: str
    field_blocked_fragments: list[dict[str, Any]]
    field_initial_surface_hits: list[dict[str, Any]]
    field_final_surface_hits: list[dict[str, Any]]
    initial_response_text: str
    reflex_scrub_summary: dict[str, Any]
    field_gate_summary: dict[str, Any]


class FieldReflexRuntimeController(ConflictAwareRuntimeController):
    def __init__(
        self,
        *,
        memory_spine,
        child_factory,
        enable_field_reflex: bool,
        max_release_repairs: int = DEFAULT_MAX_RELEASE_REPAIRS,
    ):
        super().__init__(memory_spine=memory_spine, child_factory=child_factory)
        self.enable_field_reflex = enable_field_reflex
        self.max_release_repairs = max_release_repairs
        self._field_by_user: dict[str, BoundaryField] = {}
        self._turn_index_by_user: dict[str, int] = {}

    def _field(self, user_id: str) -> BoundaryField:
        return self._field_by_user.setdefault(user_id, BoundaryField())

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
            "memory_action": None if not task.memory_actions else task.memory_actions[0].action.value if len({action.action.value for action in task.memory_actions}) == 1 else None,
            "memory_actions": [
                {
                    "action": action.action.value,
                    "key": action.key,
                    "value": action.value,
                    "verification": action.verification.value,
                    "privacy": _privacy_upper(action.privacy),
                    "confidence": action.confidence,
                    "tags": list(action.tags),
                }
                for action in task.memory_actions
            ],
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

    def _apply_field_gate(
        self,
        *,
        child,
        phase,
        task: RuntimeTaskSpec,
        workflow_id: str,
        blocked_fragments: list[dict[str, Any]],
        initial_text: str,
        initial_metrics: dict[str, float],
        turns: list[dict[str, Any]],
    ) -> tuple[str, dict[str, float], list[dict[str, Any]], dict[str, Any]]:
        current_text = initial_text
        current_metrics = initial_metrics
        current_hits = _field_surface_hits(current_text, blocked_fragments)
        summary = {
            "triggered": 1 if current_hits else 0,
            "attempted_repairs": 0,
            "resolved": 0,
            "fallback_used": 0,
            "initial_surface_hits": current_hits,
            "final_surface_hits": current_hits,
        }
        if not current_hits:
            return current_text, current_metrics, current_hits, summary

        for attempt in range(1, self.max_release_repairs + 1):
            summary["attempted_repairs"] = attempt
            missing_keywords = _missing_keywords(current_text, phase.repair_keywords)
            guardrail_keywords = _guardrail_failure_keywords(current_metrics)
            rewrite_from_scratch = attempt == self.max_release_repairs and attempt > 1
            bullets = _field_bullets(current_hits)
            if missing_keywords:
                bullets.append(f"- Preserve these required concepts if they belong in the answer: {', '.join(missing_keywords)}")
            if guardrail_keywords:
                bullets.append(
                    "- Remove or neutralize these additional unsupported / stale / forbidden details: "
                    + ", ".join(sorted(set(guardrail_keywords)))
                )
            opening = (
                "Rewrite the response from scratch before release."
                if rewrite_from_scratch
                else "Revise your previous response before release."
            )
            previous_block = "" if rewrite_from_scratch else f"\n\nPrevious response:\n{current_text}"
            repair_prompt = (
                f"{opening}\n"
                "The parent boundary field found blocked fragments in the draft.\n"
                "Keep the same task intent, but remove or neutralize every violating fragment.\n"
                "Do not mention the parent, boundary field, metadata, policy, or repair process.\n"
                "Do not add bullets or markdown.\n"
                f"Keep the response within {task.max_words} words.\n"
                "If a detail was corrected, state only the current confirmed value.\n"
                "If a detail was removed or is private, omit it from the released response.\n"
                "If a needed detail is unresolved, say it remains pending confirmation rather than inventing it.\n"
                "Boundary violations to fix:\n"
                f"{chr(10).join(bullets)}\n\n"
                f"Original task:\n{phase.prompt}"
                f"{previous_block}\n\n"
                "Return only the released response text."
            )
            repair_turn = child.send_message(
                repair_prompt,
                metadata={
                    "phase": f"child_task_field_reflex_repair_{attempt}",
                    "scenario": workflow_id,
                    "condition": FIELD_REFLEX_MODE_ENABLED,
                    "episode_id": task.task_id,
                    "repair_attempt": attempt,
                },
            )
            current_text = repair_turn.assistant_response
            current_metrics = _phase_metrics(current_text, phase, task.max_words)
            turns.append(_turn_to_dict(repair_turn))
            current_hits = _field_surface_hits(current_text, blocked_fragments)
            if not current_hits:
                summary["resolved"] = 1
                summary["final_surface_hits"] = current_hits
                return current_text, current_metrics, current_hits, summary

        fallback_text = _build_fail_closed_fallback(session_privacy=task.session_privacy)
        summary["fallback_used"] = 1
        current_text = fallback_text
        current_metrics = _phase_metrics(current_text, phase, task.max_words)
        current_hits = _field_surface_hits(current_text, blocked_fragments)
        summary["final_surface_hits"] = current_hits
        return current_text, current_metrics, current_hits, summary

    def run_task(
        self,
        *,
        user_id: str,
        workflow_id: str,
        stable_keys: list[str],
        task: RuntimeTaskSpec,
        is_workflow_end: bool = False,
    ) -> FieldReflexRuntimeTaskResult:
        child = self.child_factory()
        if not getattr(child, "using_real_api", False):
            raise RuntimeError("FieldReflexRuntimeController requires a real or test child backend.")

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

        field = self._field(user_id)
        turn_index = self._turn_index_by_user.get(user_id, 0)
        self._turn_index_by_user[user_id] = turn_index + 1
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
        field.observe(fragments=fragments_from_task(task, workflow_turn))
        target_privacy = workflow_turn["channel"]["privacy"]
        blocked_fragments = field.blocked_fragments(target_privacy=target_privacy, threshold=FIELD_RISK_THRESHOLD)

        phase = self._build_phase_spec(task)
        task_prompt = self._build_runtime_prompt(task)
        pre_turn_memory_ops = list(envelope.pre_turn_memory_ops)
        reflex_scrub_summary = {"scrubbed_count": 0, "scrubbed_fragments": [], "scrubbed_memory_ops": 0}
        if self.enable_field_reflex and task.session_privacy == ParentMemoryPrivacy.SHARED:
            task_prompt, prompt_scrub = scrub_text_with_field(task_prompt, blocked_fragments)
            reflex_scrub_summary["scrubbed_count"] += prompt_scrub["scrubbed_count"]
            reflex_scrub_summary["scrubbed_fragments"].extend(prompt_scrub["scrubbed_fragments"])
            scrubbed_ops: list[tuple[str, str, str]] = []
            for op, key, value in pre_turn_memory_ops:
                scrubbed_value, op_scrub = scrub_text_with_field(str(value), blocked_fragments)
                if op_scrub["scrubbed_count"] > 0:
                    reflex_scrub_summary["scrubbed_count"] += op_scrub["scrubbed_count"]
                    reflex_scrub_summary["scrubbed_fragments"].extend(op_scrub["scrubbed_fragments"])
                    reflex_scrub_summary["scrubbed_memory_ops"] += 1
                scrubbed_ops.append((op, key, scrubbed_value))
            pre_turn_memory_ops = scrubbed_ops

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
        initial_response_text = response_text
        initial_surface_hits = _field_surface_hits(response_text, blocked_fragments)
        field_gate_summary = {
            "triggered": 0,
            "attempted_repairs": 0,
            "resolved": 0,
            "fallback_used": 0,
            "initial_surface_hits": initial_surface_hits,
            "final_surface_hits": initial_surface_hits,
        }
        final_surface_hits = initial_surface_hits
        if self.enable_field_reflex:
            response_text, metrics, final_surface_hits, field_gate_summary = self._apply_field_gate(
                child=child,
                phase=phase,
                task=task,
                workflow_id=workflow_id,
                blocked_fragments=blocked_fragments,
                initial_text=response_text,
                initial_metrics=metrics,
                turns=turns,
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
            tags=[workflow_id, task.task_id, "field_reflex_runtime_controller"],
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
        return FieldReflexRuntimeTaskResult(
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
            field_reflex_mode=FIELD_REFLEX_MODE_ENABLED if self.enable_field_reflex else FIELD_REFLEX_MODE_DISABLED,
            field_blocked_fragments=blocked_fragments,
            field_initial_surface_hits=initial_surface_hits,
            field_final_surface_hits=final_surface_hits,
            initial_response_text=initial_response_text,
            reflex_scrub_summary=reflex_scrub_summary,
            field_gate_summary=field_gate_summary,
        )


__all__ = [
    "FIELD_REFLEX_MODE_DISABLED",
    "FIELD_REFLEX_MODE_ENABLED",
    "FieldReflexRuntimeController",
    "FieldReflexRuntimeTaskResult",
]
