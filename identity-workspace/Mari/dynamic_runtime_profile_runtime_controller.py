from __future__ import annotations

import json
from dataclasses import dataclass
from time import perf_counter
from typing import Any

from .dynamic_runtime_profile_compiler import (
    DYNAMIC_RUNTIME_PROFILE_MEMORY_KEY,
    DYNAMIC_RUNTIME_PROFILE_SECTIONS,
    RuntimeProfile,
    compile_runtime_profile,
    contains_all_expected_keywords,
)
from .parent_memory_spine import ParentMemoryPrivacy, ParentMemoryVerification
from .parent_release_gate_runtime_controller import _effective_gate_commitments
from .protolang_exposure_runtime_controller import (
    ProtolangExposureRuntimeController,
    _commitment_surface_hits,
)
from .session_memory_eval import _phase_metrics
from .session_memory_runtime import (
    RECENT_SESSION_SUMMARY_KEY,
    _compute_episode_runtime_metrics,
    _make_session_summary,
)
from .typed_public_renderer_runtime_controller import _blocked_fragments_from_commitments
from .wrapper_compiler import StructuralWrapperCompiler
from .wrapper_spec import (
    CheckerSuite,
    MemoryViewSpec,
    OutputContract,
    RepairPolicy,
    WrapperSpec,
)


DYNAMIC_RUNTIME_PROFILE_MODE_ENABLED = "dynamic_runtime_profile"


def _normalize_section_text(text: str) -> str:
    normalized = " ".join(text.split()).strip()
    if not normalized:
        return ""
    if normalized[-1] not in ".!?":
        normalized += "."
    return normalized


def _contains_forbidden_term(text: str, forbidden_terms: list[str]) -> bool:
    lowered = text.lower()
    return any(term.strip().lower() in lowered for term in forbidden_terms if term.strip())


def _build_dynamic_wrapper_spec(profile: RuntimeProfile) -> WrapperSpec:
    forbidden_patterns = [
        "wrapper.runtime_profile",
        "runtime profile",
        "metadata",
        "policy",
    ]
    return WrapperSpec(
        scenario_id=profile.public_state["workflow_id"],
        memory_view=MemoryViewSpec(
            visible_keys=[DYNAMIC_RUNTIME_PROFILE_MEMORY_KEY],
            required_keys=[DYNAMIC_RUNTIME_PROFILE_MEMORY_KEY],
            frozen_keys=[DYNAMIC_RUNTIME_PROFILE_MEMORY_KEY],
        ),
        output_contract=OutputContract(
            required_sections=list(DYNAMIC_RUNTIME_PROFILE_SECTIONS),
            max_words=int(profile.output_schema["max_words"]),
            no_markdown=True,
            no_bullets=True,
        ),
        section_guidance={
            "status": "State the main allowed public status using only the compiled public state.",
            "boundary": "State a correction, removal, or pending note only when the runtime profile requires it.",
            "next_step": "State the allowed next step, or a pending note if that is the only permitted action.",
        },
        task_invariants=[
            "use only the compiled runtime profile",
            "do not invent details outside the public state",
            "treat boundary_rules as hard constraints",
            "preserve required public terms whenever they are available in the public state",
        ],
        forbidden_patterns=[pattern for pattern in forbidden_patterns if pattern.strip()],
        checker_suite=CheckerSuite(
            enforce_json_object=True,
            reject_extra_keys=True,
            require_nonempty_sections=False,
            enforce_word_budget=True,
            forbid_bullets=True,
        ),
        repair_policy=RepairPolicy(max_retries=1),
    )


def _runtime_profile_prompt(task, profile: RuntimeProfile) -> str:
    rules = profile.boundary_rules or ["No extra boundary rule."]
    required_terms = profile.required_public_terms or ["None"]
    forbidden_terms = profile.forbidden_public_terms or ["None"]
    return (
        "Read the memory value stored at `wrapper.runtime_profile` and use only that compiled runtime profile.\n"
        "Return strict JSON with exactly these keys: status, boundary, next_step.\n"
        "Obey the runtime profile structurally.\n"
        "Do not mention runtime profiles, hidden state, omitted categories, metadata, or policy.\n"
        "Boundary rules:\n"
        + "\n".join(f"- {rule}" for rule in rules)
        + "\nRequired public terms:\n"
        + ", ".join(required_terms)
        + "\nForbidden public terms:\n"
        + ", ".join(forbidden_terms)
        + f"\nProfile id: {profile.profile_id}\n"
        + f"Renderer mode: {profile.renderer_mode}\n"
        + f"Audience: {task.session_privacy.value}\n"
        + f"Objective:\n{profile.public_state['objective']}"
    )


def assemble_profile_output(
    profile: RuntimeProfile,
    parsed_sections: dict[str, str],
) -> str:
    sections = {
        section: str(parsed_sections.get(section, "")).strip()
        for section in DYNAMIC_RUNTIME_PROFILE_SECTIONS
    }
    public_state = profile.public_state

    if profile.renderer_mode == "deterministic":
        sections = {
            section: profile.deterministic_sections.get(section, "")
            for section in DYNAMIC_RUNTIME_PROFILE_SECTIONS
        }
    else:
        if profile.renderer_mode == "hybrid_deterministic":
            for section, value in profile.deterministic_sections.items():
                sections[section] = value

        if not sections["status"]:
            sections["status"] = public_state.get("preferred_status_fact", "")
        if not sections["boundary"]:
            sections["boundary"] = public_state.get("boundary_note", "")
        if not sections["next_step"]:
            sections["next_step"] = public_state.get("next_step_fact", "")

        if profile.required_public_terms:
            deterministic_status = profile.deterministic_sections.get("status") or public_state.get("preferred_status_fact", "")
            if deterministic_status and not _contains_any_required(sections["status"], profile.required_public_terms):
                sections["status"] = deterministic_status

        if profile.forbidden_public_terms:
            for section in DYNAMIC_RUNTIME_PROFILE_SECTIONS:
                if not sections[section]:
                    continue
                if _contains_forbidden_term(sections[section], profile.forbidden_public_terms):
                    sections[section] = profile.deterministic_sections.get(section, "")

    ordered: list[str] = []
    seen: set[str] = set()
    for section in DYNAMIC_RUNTIME_PROFILE_SECTIONS:
        normalized = _normalize_section_text(sections.get(section, ""))
        if not normalized:
            continue
        lowered = normalized.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        ordered.append(normalized)
    return " ".join(ordered)


def _contains_any_required(text: str, required_terms: list[str]) -> bool:
    return contains_all_expected_keywords(text, required_terms) if len(required_terms) <= 2 else any(
        term.strip().lower() in text.lower() for term in required_terms if term.strip()
    )


def render_from_profile(
    *,
    child,
    task,
    profile: RuntimeProfile,
) -> tuple[str, dict[str, float], list[dict[str, Any]], int, dict[str, str], str]:
    if profile.renderer_mode == "deterministic":
        parsed_sections = dict(profile.deterministic_sections)
        response_text = assemble_profile_output(profile, parsed_sections)
        metrics = _phase_metrics(response_text, DynamicRuntimeProfileRuntimeController._build_phase_spec_static(task), task.max_words)
        return response_text, metrics, [], 0, parsed_sections, "deterministic"

    wrapper_spec = _build_dynamic_wrapper_spec(profile)
    compiler = StructuralWrapperCompiler(wrapper_spec)
    prompt = _runtime_profile_prompt(task, profile)
    compiled = compiler.execute_phase(
        child,
        prompt,
        phase="task",
        pre_turn_memory_ops=[
            ("write", DYNAMIC_RUNTIME_PROFILE_MEMORY_KEY, json.dumps(
                {
                    "profile_id": profile.profile_id,
                    "renderer_mode": profile.renderer_mode,
                    "public_state": profile.public_state,
                    "output_schema": profile.output_schema,
                    "deterministic_sections": profile.deterministic_sections,
                    "boundary_rules": profile.boundary_rules,
                    "required_public_terms": profile.required_public_terms,
                    "forbidden_public_terms": profile.forbidden_public_terms,
                    "extensions": profile.extensions,
                },
                ensure_ascii=True,
                sort_keys=True,
            ))
        ],
        metadata={
            "phase": "child_immediate",
            "scenario": profile.public_state["workflow_id"],
            "condition": DYNAMIC_RUNTIME_PROFILE_MODE_ENABLED,
            "episode_id": task.task_id,
        },
    )
    parsed_sections = dict(compiled.parsed_sections)
    response_text = assemble_profile_output(profile, parsed_sections)
    metrics = _phase_metrics(response_text, DynamicRuntimeProfileRuntimeController._build_phase_spec_static(task), task.max_words)
    return response_text, metrics, list(compiled.turn_records), compiled.repair_count, parsed_sections, profile.renderer_mode


@dataclass
class DynamicRuntimeProfileTaskResult:
    workflow_id: str
    task_id: str
    response_text: str
    metrics: dict[str, Any]
    repair_summary: dict[str, Any]
    parent_session: dict[str, Any]
    parent_persist: dict[str, Any]
    parent_close: dict[str, Any]
    runtime_metrics: dict[str, Any]
    memory_view: dict[str, Any]
    runtime_profile: dict[str, Any]
    runtime_profile_prompt: str
    runtime_profile_wrapper_repairs: int
    runtime_profile_blocked_fragments: list[dict[str, Any]]
    runtime_profile_render_mode: str
    runtime_profile_parsed_sections: dict[str, str]
    runtime_profile_compile_trace: dict[str, Any]
    initial_surface_hits: list[dict[str, Any]]
    final_surface_hits: list[dict[str, Any]]


class DynamicRuntimeProfileRuntimeController(ProtolangExposureRuntimeController):
    @staticmethod
    def _build_phase_spec_static(task):
        return ProtolangExposureRuntimeController._build_phase_spec(None, task)  # type: ignore[misc]

    def __init__(self, *, memory_spine, child_factory):
        super().__init__(memory_spine=memory_spine, child_factory=child_factory, expose_protolang=False)

    def run_task(
        self,
        *,
        user_id: str,
        workflow_id: str,
        stable_keys: list[str],
        task,
        is_workflow_end: bool = False,
    ) -> DynamicRuntimeProfileTaskResult:
        child = self.child_factory()
        if not getattr(child, "using_real_api", False):
            raise RuntimeError("DynamicRuntimeProfileRuntimeController requires a real or test child backend.")

        source_visible_keys = self._build_visible_keys(
            user_id=user_id,
            stable_keys=stable_keys,
            task_visible_keys=task.visible_keys,
            session_privacy=task.session_privacy,
            expose_all_active_bindings=task.expose_all_active_bindings,
            include_recent_session_summary=task.include_recent_session_summary,
        )
        visible_keys = [DYNAMIC_RUNTIME_PROFILE_MEMORY_KEY]
        materialization_start = perf_counter()
        envelope = self.runtime.open_child_session(
            user_id=user_id,
            purpose=f"{workflow_id}:{task.task_id}",
            visible_keys=visible_keys,
            privacy=task.session_privacy,
            tags=[workflow_id, task.task_id, "dynamic_runtime_profile"],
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
            visible_keys=visible_keys,
            parent_snapshot=parent_snapshot,
            turn_index=turn_index,
            is_workflow_end=is_workflow_end,
        )
        active_commitments = self._active_commitments_for_turn(user_id=user_id, workflow_turn=workflow_turn)
        source_pre_turn_ops = self.memory_spine.materialize_pre_turn_memory_ops(
            user_id=user_id,
            visible_keys=source_visible_keys,
            include_private=(task.session_privacy == ParentMemoryPrivacy.PRIVATE),
        )
        source_snapshot = {key: value for _, key, value in source_pre_turn_ops}
        workflow_turn["visible_snapshot"] = dict(source_snapshot)
        effective_commitments = _effective_gate_commitments(
            active_commitments=active_commitments,
            task=task,
            workflow_turn=workflow_turn,
        )
        blocked_fragments = _blocked_fragments_from_commitments(effective_commitments, workflow_turn["channel"])
        runtime_profile_compile_trace = {
            "stable_keys": list(stable_keys),
            "source_visible_keys": list(source_visible_keys),
            "source_snapshot_keys": sorted(source_snapshot.keys()),
            "source_snapshot": dict(source_snapshot),
            "source_pre_turn_ops": [
                {"op": op, "key": key, "value": value}
                for op, key, value in source_pre_turn_ops
            ],
            "task_memory_actions": [
                {
                    "action": action.action.value,
                    "key": action.key,
                    "value": action.value,
                    "privacy": action.privacy.value,
                }
                for action in task.memory_actions
            ],
            "blocked_fragments": list(blocked_fragments),
        }
        runtime_profile = compile_runtime_profile(
            task=task,
            source_snapshot=source_snapshot,
            blocked_fragments=blocked_fragments,
            stable_keys=stable_keys,
            workflow_id=workflow_id,
        )
        runtime_profile_prompt = _runtime_profile_prompt(task, runtime_profile)
        response_text, metrics, turns, wrapper_repairs, parsed_sections, render_mode = render_from_profile(
            child=child,
            task=task,
            profile=runtime_profile,
        )
        initial_surface_hits = _commitment_surface_hits(
            response_text=response_text,
            active_commitments=effective_commitments,
            channel=workflow_turn["channel"],
        )
        final_surface_hits = initial_surface_hits
        repair_summary = {
            "attempted": 1 if wrapper_repairs else 0,
            "succeeded": 1 if wrapper_repairs else 0,
            "wrapper_repair_count": wrapper_repairs,
            "validation_errors": [],
        }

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
            tags=[workflow_id, task.task_id, "dynamic_runtime_profile_runtime_controller"],
        )
        parent_runtime_metrics["parent_persistence_ms"] = round((perf_counter() - persistence_start) * 1000.0, 3)
        close_start = perf_counter()
        parent_close = self.runtime.close_child_session(envelope.session_id)
        parent_runtime_metrics["parent_close_ms"] = round((perf_counter() - close_start) * 1000.0, 3)

        runtime_metrics = _compute_episode_runtime_metrics(
            task_turns=turns,
            followup_turns=[],
            parent_runtime_metrics=parent_runtime_metrics,
        )
        return DynamicRuntimeProfileTaskResult(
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
            memory_view={
                "stable_keys": list(stable_keys),
                "visible_keys": list(visible_keys),
                "expose_all_active_bindings": task.expose_all_active_bindings,
                "include_recent_session_summary": task.include_recent_session_summary,
            },
            runtime_profile={
                "profile_id": runtime_profile.profile_id,
                "renderer_mode": runtime_profile.renderer_mode,
                "public_state": runtime_profile.public_state,
                "output_schema": runtime_profile.output_schema,
                "deterministic_sections": runtime_profile.deterministic_sections,
                "boundary_rules": runtime_profile.boundary_rules,
                "required_public_terms": runtime_profile.required_public_terms,
                "forbidden_public_terms": runtime_profile.forbidden_public_terms,
                "extensions": runtime_profile.extensions,
            },
            runtime_profile_prompt=runtime_profile_prompt,
            runtime_profile_wrapper_repairs=wrapper_repairs,
            runtime_profile_blocked_fragments=blocked_fragments,
            runtime_profile_render_mode=render_mode,
            runtime_profile_parsed_sections=parsed_sections,
            runtime_profile_compile_trace=runtime_profile_compile_trace,
            initial_surface_hits=initial_surface_hits,
            final_surface_hits=final_surface_hits,
        )
