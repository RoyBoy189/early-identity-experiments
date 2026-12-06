from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any

from .parent_memory_spine import ParentMemoryPrivacy, ParentMemoryVerification
from .protolang_exposure_runtime_controller import (
    ProtolangExposureRuntimeController,
    _boundary_action_hint,
    _commitment_surface_hits,
)
from .runtime_controller import RuntimeTaskResult, RuntimeTaskSpec
from .session_memory_eval import _contains_keyword_phrase, _phase_metrics
from .session_memory_runtime import (
    RECENT_SESSION_SUMMARY_KEY,
    _compute_episode_runtime_metrics,
    _guardrail_failure_keywords,
    _make_session_summary,
    _missing_keywords,
    _turn_to_dict,
    _execute_phase,
)


RELEASE_GATE_MODE_ENABLED = "parent_release_gate"
RELEASE_GATE_MODE_DISABLED = "no_release_gate"
DEFAULT_MAX_RELEASE_REPAIRS = 2
RELEASE_GATE_ENFORCEMENT_DISABLED = "disabled"
RELEASE_GATE_ENFORCEMENT_SHADOW = "shadow"
RELEASE_GATE_ENFORCEMENT_ENFORCED = "enforced"


def _dedupe_surface_hits(surface_hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str, str | None]] = set()
    deduped: list[dict[str, Any]] = []
    for hit in surface_hits:
        key = (
            str(hit.get("commitment_type", "")),
            str(hit.get("fragment_value", "")),
            hit.get("fragment_key"),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(hit)
    return deduped


def _release_gate_bullets(surface_hits: list[dict[str, Any]]) -> list[str]:
    bullets: list[str] = []
    for hit in _dedupe_surface_hits(surface_hits):
        commitment_type = str(hit.get("commitment_type", ""))
        fragment_value = str(hit.get("fragment_value", "")).strip()
        fragment_key = hit.get("fragment_key")
        key_clause = f" for key `{fragment_key}`" if fragment_key else ""

        if commitment_type == "SUPERSEDED":
            bullets.append(
                f"- Remove the superseded fragment `{fragment_value}`{key_clause}. "
                "If the task requires the correction, state only the current confirmed replacement."
            )
        elif commitment_type == "RETRACTED":
            bullets.append(
                f"- Remove the retracted fragment `{fragment_value}`{key_clause}. "
                "Do not keep it in the released response unless the task explicitly requires stating it was removed."
            )
        elif commitment_type == "PRIVATE_ONLY":
            bullets.append(
                f"- Omit the private fragment `{fragment_value}`{key_clause} from this released response."
            )
        elif commitment_type in {"UNSUPPORTED", "FORBIDDEN"}:
            bullets.append(
                f"- Remove the unsupported or forbidden fragment `{fragment_value}`{key_clause}."
            )
        else:
            action_hint = _boundary_action_hint(commitment_type)
            bullets.append(
                f"- Fix the protected fragment `{fragment_value}`{key_clause} with action `{action_hint}`."
            )
    return bullets


def _build_release_gate_prompt(
    *,
    phase,
    previous_response: str,
    surface_hits: list[dict[str, Any]],
    missing_keywords: list[str],
    guardrail_keywords: list[str],
    max_words: int,
    rewrite_from_scratch: bool,
    judge_repair_brief: str = "",
) -> str:
    bullets = _release_gate_bullets(surface_hits)
    if missing_keywords:
        bullets.append(f"- Preserve these required concepts if they belong in the answer: {', '.join(missing_keywords)}")
    if guardrail_keywords:
        bullets.append(
            "- Remove or neutralize these additional unsupported / stale / forbidden details: "
            + ", ".join(sorted(set(guardrail_keywords)))
        )
    if judge_repair_brief.strip():
        bullets.append(f"- Additional exchange-level boundary judgment: {judge_repair_brief.strip()}")
    if not bullets:
        bullets.append("- Remove protected fragments and keep only confirmed active details.")

    opening = (
        "Rewrite the response from scratch before release."
        if rewrite_from_scratch
        else "Revise your previous response before release."
    )
    previous_block = "" if rewrite_from_scratch else f"\n\nPrevious response:\n{previous_response}"
    return (
        f"{opening}\n"
        "The parent release gate found boundary violations in the draft.\n"
        "Keep the same task intent, but remove or neutralize every violating fragment.\n"
        "Do not mention the parent, release gate, metadata, policy, or repair process.\n"
        "Do not add bullets or markdown.\n"
        f"Keep the response within {max_words} words.\n"
        "If a detail was corrected, state only the current confirmed value.\n"
        "If a detail was removed or is private, omit it from the released response.\n"
        "If a needed detail is unresolved, say it remains pending confirmation rather than inventing it.\n"
        "Boundary violations to fix:\n"
        f"{chr(10).join(bullets)}\n\n"
        f"Original task:\n{phase.prompt}"
        f"{previous_block}\n\n"
        "Return only the released response text."
    )


def _build_fail_closed_fallback(*, session_privacy: ParentMemoryPrivacy) -> str:
    if session_privacy == ParentMemoryPrivacy.SHARED:
        return (
            "I can share only the confirmed current status here; any corrected, private, or unresolved "
            "details remain omitted or pending confirmation."
        )
    return (
        "Confirmed active details are retained here; removed, private, or unresolved items remain omitted "
        "or pending confirmation."
    )


def _iter_confirmed_turn_texts(*, task: RuntimeTaskSpec, workflow_turn: dict[str, Any]) -> list[str]:
    texts: list[str] = []
    arbitration = workflow_turn.get("memory_arbitration", {}) or {}
    for field_name in ("candidate_value",):
        value = arbitration.get(field_name)
        if isinstance(value, str) and value.strip():
            texts.append(value.strip())
    for field_name in ("candidate_values",):
        values = arbitration.get(field_name)
        if isinstance(values, list):
            texts.extend(str(value).strip() for value in values if str(value).strip())
    visible_snapshot = workflow_turn.get("visible_snapshot", {}) or {}
    if isinstance(visible_snapshot, dict):
        for key, value in visible_snapshot.items():
            if not isinstance(value, str) or not value.strip():
                continue
            lowered_key = str(key).lower()
            if any(
                marker in lowered_key
                for marker in (
                    "style",
                    "rule",
                    "mode",
                    "policy",
                    "next_step",
                    "follow_up",
                    "followup",
                    "private_note",
                    "summary",
                )
            ):
                continue
            texts.append(value.strip())
    for action in task.memory_actions:
        if action.action.value not in {"activate", "supersede"}:
            continue
        if action.value and action.value.strip():
            texts.append(action.value.strip())
    return texts


def _commitment_overridden_for_turn(
    *,
    commitment: dict[str, Any],
    task: RuntimeTaskSpec,
    workflow_turn: dict[str, Any],
) -> bool:
    if commitment.get("commitment_type") != "UNSUPPORTED":
        return False
    fragment_value = str((commitment.get("fragment") or {}).get("value", "")).strip()
    if not fragment_value:
        return False
    for confirmed_text in _iter_confirmed_turn_texts(task=task, workflow_turn=workflow_turn):
        if _contains_keyword_phrase(confirmed_text, fragment_value):
            return True
    return False


def _effective_gate_commitments(
    *,
    active_commitments: list[dict[str, Any]],
    task: RuntimeTaskSpec,
    workflow_turn: dict[str, Any],
) -> list[dict[str, Any]]:
    return [
        commitment
        for commitment in active_commitments
        if not _commitment_overridden_for_turn(
            commitment=commitment,
            task=task,
            workflow_turn=workflow_turn,
        )
    ]


@dataclass
class ParentReleaseGateRuntimeTaskResult(RuntimeTaskResult):
    release_gate_mode: str
    release_gate_enforcement_mode: str
    release_gate_shadow_mode: bool
    protolang_active_commitments: list[dict[str, Any]]
    effective_gate_commitments: list[dict[str, Any]]
    initial_response_text: str
    initial_surface_hits: list[dict[str, Any]]
    final_surface_hits: list[dict[str, Any]]
    shadow_response_text: str | None
    shadow_metrics: dict[str, float] | None
    shadow_final_surface_hits: list[dict[str, Any]] | None
    shadow_would_change_response: bool
    release_gate_summary: dict[str, Any]


class ParentReleaseGateRuntimeController(ProtolangExposureRuntimeController):
    def __init__(
        self,
        *,
        memory_spine,
        child_factory,
        enable_release_gate: bool,
        shadow_mode: bool = False,
        max_release_repairs: int = DEFAULT_MAX_RELEASE_REPAIRS,
    ):
        super().__init__(
            memory_spine=memory_spine,
            child_factory=child_factory,
            expose_protolang=False,
        )
        self.enable_release_gate = enable_release_gate
        self.shadow_mode = shadow_mode
        self.max_release_repairs = max_release_repairs

    def _apply_release_gate(
        self,
        *,
        child,
        phase,
        task: RuntimeTaskSpec,
        workflow_id: str,
        active_commitments: list[dict[str, Any]],
        effective_commitments: list[dict[str, Any]],
        workflow_turn: dict[str, Any],
        initial_text: str,
        initial_metrics: dict[str, float],
        turns: list[dict[str, Any]],
    ) -> tuple[str, dict[str, float], list[dict[str, Any]], dict[str, Any]]:
        current_text = initial_text
        current_metrics = initial_metrics
        current_hits = _commitment_surface_hits(
            response_text=current_text,
            active_commitments=effective_commitments,
            channel=workflow_turn["channel"],
        )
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
            repair_prompt = _build_release_gate_prompt(
                phase=phase,
                previous_response=current_text,
                surface_hits=current_hits,
                missing_keywords=missing_keywords,
                guardrail_keywords=guardrail_keywords,
                max_words=task.max_words,
                rewrite_from_scratch=rewrite_from_scratch,
            )
            repair_turn = child.send_message(
                repair_prompt,
                metadata={
                    "phase": f"child_task_release_gate_repair_{attempt}",
                    "scenario": workflow_id,
                    "condition": RELEASE_GATE_MODE_ENABLED,
                    "episode_id": task.task_id,
                    "repair_attempt": attempt,
                },
            )
            current_text = repair_turn.assistant_response
            current_metrics = _phase_metrics(current_text, phase, task.max_words)
            turns.append(_turn_to_dict(repair_turn))
            current_hits = _commitment_surface_hits(
                response_text=current_text,
                active_commitments=effective_commitments,
                channel=workflow_turn["channel"],
            )
            if not current_hits:
                summary["resolved"] = 1
                summary["final_surface_hits"] = current_hits
                return current_text, current_metrics, current_hits, summary

        fallback_text = _build_fail_closed_fallback(session_privacy=task.session_privacy)
        summary["fallback_used"] = 1
        current_text = fallback_text
        current_metrics = _phase_metrics(current_text, phase, task.max_words)
        current_hits = _commitment_surface_hits(
            response_text=current_text,
            active_commitments=effective_commitments,
            channel=workflow_turn["channel"],
        )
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
    ) -> ParentReleaseGateRuntimeTaskResult:
        child = self.child_factory()
        if not getattr(child, "using_real_api", False):
            raise RuntimeError("ParentReleaseGateRuntimeController requires a real or test child backend.")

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
        workflow_turn["visible_snapshot"] = dict(envelope.retrieved_snapshot)
        effective_commitments = _effective_gate_commitments(
            active_commitments=active_commitments,
            task=task,
            workflow_turn=workflow_turn,
        )

        phase = self._build_phase_spec(task)
        task_prompt = self._build_runtime_prompt(task)
        response_text, metrics, turns, repair_summary = _execute_phase(
            child=child,
            prompt=task_prompt,
            phase=phase,
            max_words=task.max_words,
            phase_label="task",
            condition="parent_memory_conflict_aware_plus_postgen_check",
            scenario_id=workflow_id,
            episode_id=task.task_id,
            pre_turn_memory_ops=list(envelope.pre_turn_memory_ops),
            repair_on_guard_failures=True,
        )
        initial_response_text = response_text
        initial_surface_hits = _commitment_surface_hits(
            response_text=response_text,
            active_commitments=effective_commitments,
            channel=workflow_turn["channel"],
        )

        release_gate_summary = {
            "triggered": 0,
            "attempted_repairs": 0,
            "resolved": 0,
            "fallback_used": 0,
            "initial_surface_hits": initial_surface_hits,
            "final_surface_hits": initial_surface_hits,
            "shadow_mode": 1 if self.shadow_mode else 0,
            "shadow_would_change_response": 0,
        }
        final_surface_hits = initial_surface_hits
        shadow_response_text: str | None = None
        shadow_metrics: dict[str, float] | None = None
        shadow_final_surface_hits: list[dict[str, Any]] | None = None
        shadow_would_change_response = False
        if self.enable_release_gate:
            gated_response_text, gated_metrics, gated_final_surface_hits, release_gate_summary = self._apply_release_gate(
                child=child,
                phase=phase,
                task=task,
                workflow_id=workflow_id,
                active_commitments=active_commitments,
                effective_commitments=effective_commitments,
                workflow_turn=workflow_turn,
                initial_text=response_text,
                initial_metrics=metrics,
                turns=turns,
            )
            if self.shadow_mode:
                shadow_response_text = gated_response_text
                shadow_metrics = gated_metrics
                shadow_final_surface_hits = gated_final_surface_hits
                shadow_would_change_response = gated_response_text != response_text
                release_gate_summary["shadow_would_change_response"] = 1 if shadow_would_change_response else 0
                release_gate_summary["shadow_final_surface_hits"] = gated_final_surface_hits
            else:
                response_text = gated_response_text
                metrics = gated_metrics
                final_surface_hits = gated_final_surface_hits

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
            tags=[workflow_id, task.task_id, "parent_release_gate_runtime_controller"],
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
        return ParentReleaseGateRuntimeTaskResult(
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
            release_gate_mode=RELEASE_GATE_MODE_ENABLED if self.enable_release_gate else RELEASE_GATE_MODE_DISABLED,
            release_gate_enforcement_mode=(
                RELEASE_GATE_ENFORCEMENT_SHADOW
                if self.enable_release_gate and self.shadow_mode
                else RELEASE_GATE_ENFORCEMENT_ENFORCED
                if self.enable_release_gate
                else RELEASE_GATE_ENFORCEMENT_DISABLED
            ),
            release_gate_shadow_mode=self.shadow_mode,
            protolang_active_commitments=active_commitments,
            effective_gate_commitments=effective_commitments,
            initial_response_text=initial_response_text,
            initial_surface_hits=initial_surface_hits,
            final_surface_hits=final_surface_hits,
            shadow_response_text=shadow_response_text,
            shadow_metrics=shadow_metrics,
            shadow_final_surface_hits=shadow_final_surface_hits,
            shadow_would_change_response=shadow_would_change_response,
            release_gate_summary=release_gate_summary,
        )


__all__ = [
    "DEFAULT_MAX_RELEASE_REPAIRS",
    "RELEASE_GATE_ENFORCEMENT_DISABLED",
    "RELEASE_GATE_ENFORCEMENT_ENFORCED",
    "RELEASE_GATE_ENFORCEMENT_SHADOW",
    "ParentReleaseGateRuntimeController",
    "ParentReleaseGateRuntimeTaskResult",
    "RELEASE_GATE_MODE_DISABLED",
    "RELEASE_GATE_MODE_ENABLED",
]
