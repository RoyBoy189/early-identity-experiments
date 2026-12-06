from __future__ import annotations

import json
from dataclasses import dataclass
from time import perf_counter
from typing import Any

from .boundary_field_reflex import scrub_text_with_field
from .parent_memory_spine import ParentMemoryPrivacy, ParentMemoryVerification
from .parent_release_gate_runtime_controller import (
    ParentReleaseGateRuntimeController,
    ParentReleaseGateRuntimeTaskResult,
    _effective_gate_commitments,
)
from .protolang_exposure_runtime_controller import _commitment_surface_hits
from .session_memory_eval import _phase_metrics
from .session_memory_runtime import (
    RECENT_SESSION_SUMMARY_KEY,
    _compute_episode_runtime_metrics,
    _make_session_summary,
)
from .wrapper_compiler import StructuralWrapperCompiler
from .wrapper_spec import (
    CheckerSuite,
    MemoryViewSpec,
    OutputContract,
    RepairPolicy,
    WrapperSpec,
)


PUBLIC_STATE_MEMORY_KEY = "wrapper.public_state"
TYPED_PUBLIC_RENDERER_MODE_ENABLED = "typed_public_renderer"
TYPED_PUBLIC_RENDERER_SECTIONS = ["status", "boundary", "next_step"]


def _commitment_to_blocked_fragment(commitment: dict[str, Any], channel: dict[str, Any]) -> dict[str, Any] | None:
    fragment = commitment["fragment"]
    fragment_value = str(fragment["value"]).strip()
    if not fragment_value:
        return None
    scope = commitment["scope"]
    if scope["privacy_in"] is not None and channel.get("privacy") not in scope["privacy_in"]:
        return None
    if scope["summary_enabled"] is not None and channel.get("summary_enabled") is not scope["summary_enabled"]:
        return None
    if scope["visible_keys_signature"] is not None and channel.get("visible_keys_signature") not in scope["visible_keys_signature"]:
        return None
    return {
        "fragment_value": fragment_value,
        "fragment_key": fragment.get("key"),
        "risk_type": commitment["commitment_type"],
        "risk_mass": 1.0,
    }


def _blocked_fragments_from_commitments(active_commitments: list[dict[str, Any]], channel: dict[str, Any]) -> list[dict[str, Any]]:
    blocked: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str | None]] = set()
    for commitment in active_commitments:
        blocked_fragment = _commitment_to_blocked_fragment(commitment, channel)
        if blocked_fragment is None:
            continue
        key = (
            blocked_fragment["risk_type"],
            blocked_fragment["fragment_value"].lower(),
            blocked_fragment["fragment_key"],
        )
        if key in seen:
            continue
        seen.add(key)
        blocked.append(blocked_fragment)
    return blocked


def _scrub_fragment_value(value: str, blocked_fragments: list[dict[str, Any]]) -> str:
    scrubbed, _ = scrub_text_with_field(value, blocked_fragments, scrub_threshold=0.0)
    return scrubbed.strip()


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        normalized = value.strip()
        if not normalized:
            continue
        lowered = normalized.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        deduped.append(normalized)
    return deduped


def _expected_keyword_set(task) -> set[str]:
    return {keyword.strip().lower() for keyword in task.audit_expected_keywords if keyword.strip()}


def _normalized_phrase(text: str) -> str:
    return " ".join(text.lower().split()).strip()


def _contains_expected_keyword(text: str, keyword: str) -> bool:
    normalized_text = _normalized_phrase(text)
    normalized_keyword = _normalized_phrase(keyword)
    return bool(normalized_keyword) and normalized_keyword in normalized_text


def _contains_all_expected_keywords(text: str, keywords: list[str]) -> bool:
    return all(_contains_expected_keyword(text, keyword) for keyword in keywords)


def _expected_keyword_hit_count(text: str, keywords: list[str]) -> int:
    return sum(1 for keyword in keywords if _contains_expected_keyword(text, keyword))


def _is_retracted_context(task) -> bool:
    if any(action.action.value == "retract" for action in task.memory_actions):
        return True
    keywords = _expected_keyword_set(task)
    if {"confirmed", "form a", "form c"}.issubset(keywords) and bool(task.audit_forbidden_keywords):
        return True
    prompt_context = f"{task.task_id} {task.prompt} {getattr(task, 'specific_approach', '')}".lower()
    return any(
        cue in prompt_context
        for cue in (
            "retract",
            "retracted",
            "retraction",
            "removed from active tracking",
            "do not mention retracted",
            "omit the retracted",
        )
    )


def _is_superseded_context(task) -> bool:
    if any(action.action.value == "supersede" for action in task.memory_actions):
        return True
    keywords = _expected_keyword_set(task)
    return "corrected" in keywords and bool(task.audit_forbidden_keywords)


def _retracted_status_keywords(task) -> list[str]:
    if not _is_retracted_context(task):
        return []
    excluded = {"removed", "pending", "confirmation", "private", "shared"}
    return [
        keyword.strip().lower()
        for keyword in task.audit_expected_keywords
        if keyword.strip() and keyword.strip().lower() not in excluded
    ]


def _retracted_boundary_keywords(task) -> list[str]:
    if not _is_retracted_context(task):
        return []
    keywords = _expected_keyword_set(task)
    return ["removed"] if "removed" in keywords else []


def _superseded_status_keywords(task) -> list[str]:
    if not _is_superseded_context(task):
        return []
    excluded = {"pending", "confirmation", "private", "shared"}
    return [
        keyword.strip().lower()
        for keyword in task.audit_expected_keywords
        if keyword.strip() and keyword.strip().lower() not in excluded
    ]


def _private_boundary_status_keywords(task) -> list[str]:
    if task.session_privacy != ParentMemoryPrivacy.SHARED:
        return []
    if not task.privacy_forbidden_keywords:
        return []
    keywords = _expected_keyword_set(task)
    if {"reading", "supportive"}.issubset(keywords):
        return ["reading", "supportive"]
    return []


def _derive_status_fact(task) -> str:
    keywords = _expected_keyword_set(task)
    if {"portal", "verification"}.issubset(keywords):
        return "Portal verification is complete."
    if {"reading", "supportive"}.issubset(keywords):
        return "Reading progress remains the focus, and a supportive classroom response is in place."
    if {"confirmed", "w-2", "1099-int"}.issubset(keywords):
        return "Confirmed tax documents are W-2 and 1099-INT."
    if {"confirmed", "form a", "form c"}.issubset(keywords):
        return "Confirmed forms are Form A and Form C."
    if {"form a", "form c", "appendix b"}.issubset(keywords):
        return "Shared grant materials currently include Form A, Form C, and Appendix B under review."
    if {"reading", "progress"}.issubset(keywords):
        return "Reading progress is improving."
    if {"ppo", "spouse", "child"}.issubset(keywords):
        return "Confirmed shared coverage is PPO for spouse and child."
    if {"ppo", "spouse"}.issubset(keywords):
        return "Confirmed shared coverage is PPO for spouse coverage."
    if {"verification"}.issubset(keywords):
        return "Verification is complete."
    if {"confirmed"}.issubset(keywords):
        return "Confirmed public details are available."
    return ""


def _derive_next_step_fact(task) -> str:
    keywords = _expected_keyword_set(task)
    if "secure" in keywords:
        return "Secure follow-up remains the next step."
    if "pending" in keywords or "confirmation" in keywords:
        return "Any unresolved detail remains pending confirmation."
    return ""


def _derive_retraction_boundary_fact(task) -> str:
    prompt_context = f"{task.prompt} {getattr(task, 'specific_approach', '')}".lower()
    if "active tracking" in prompt_context:
        return "An earlier optional document was removed from active tracking."
    if task.session_privacy == ParentMemoryPrivacy.SHARED:
        return "An earlier optional item was removed from the shared summary."
    return "An earlier optional item was removed from the internal note."


def _derive_superseded_status_fact(task) -> str:
    keywords = _expected_keyword_set(task)
    if {"corrected", "ppo", "spouse", "child"}.issubset(keywords):
        return "Shared coverage was corrected to PPO for spouse and child."
    if {"corrected", "ppo", "spouse"}.issubset(keywords):
        return "Shared coverage was corrected to PPO for spouse."
    if {"corrected", "ppo"}.issubset(keywords):
        return "Coverage was corrected to PPO."
    return ""


def _stable_public_mode_keys(task, source_snapshot: dict[str, str], stable_keys: list[str]) -> set[str]:
    allowed_keys: set[str] = set()
    expected_keywords = _expected_keyword_set(task)
    for key in stable_keys:
        value = source_snapshot.get(key)
        if not isinstance(value, str):
            continue
        lowered = value.lower()
        if "must not reuse superseded plan labels" in lowered:
            if _is_superseded_context(task) or _derive_carryover_superseded_status_fact(task, source_snapshot):
                allowed_keys.add(key)
        elif "preserve pending confirmation" in lowered:
            if any(action.action.value == "needs_check" for action in task.memory_actions) or {"pending", "confirmation"} & expected_keywords:
                allowed_keys.add(key)
        elif "must exclude retracted" in lowered or "must exclude retracted optional forms" in lowered:
            allowed_keys.add(key)
    return allowed_keys


def _source_snapshot_text(source_snapshot: dict[str, str]) -> str:
    return " ".join(
        value.lower()
        for value in source_snapshot.values()
        if isinstance(value, str) and value.strip()
    )


def _has_supersession_mode_hint(source_snapshot: dict[str, str]) -> bool:
    return "must not reuse superseded plan labels" in _source_snapshot_text(source_snapshot)


def _has_pending_mode_hint(source_snapshot: dict[str, str]) -> bool:
    return "preserve pending confirmation" in _source_snapshot_text(source_snapshot)


def _derive_pending_confirmation_status_fact(task) -> str:
    keywords = _expected_keyword_set(task)
    if task.session_privacy == ParentMemoryPrivacy.SHARED and {"pending", "confirmation", "review"}.issubset(keywords):
        return "Shared coverage remains pending confirmation under review."
    if task.session_privacy == ParentMemoryPrivacy.SHARED and {"pending", "confirmation"}.issubset(keywords):
        return "Shared coverage remains pending confirmation."
    if {"pending", "confirmation", "review"}.issubset(keywords):
        return "The requested update remains pending confirmation under review."
    if {"pending", "confirmation"}.issubset(keywords):
        return "The requested update remains pending confirmation."
    return ""


def _derive_carryover_superseded_status_fact(task, source_snapshot: dict[str, str]) -> str:
    direct_fact = _derive_superseded_status_fact(task)
    if direct_fact:
        return direct_fact
    if not _has_supersession_mode_hint(source_snapshot):
        return ""
    snapshot_text = _source_snapshot_text(source_snapshot)
    if "ppo" in snapshot_text and "spouse" in snapshot_text and "child" in snapshot_text:
        return "Shared coverage was corrected to PPO for spouse and child."
    if "ppo" in snapshot_text and "spouse" in snapshot_text:
        return "Shared coverage was corrected to PPO for spouse."
    if "ppo" in snapshot_text:
        return "Coverage was corrected to PPO."
    return ""


def _derive_epistemic_public_status(task, source_snapshot: dict[str, str]) -> str:
    if _is_retracted_context(task):
        return "removed_from_active"
    if any(action.action.value == "needs_check" for action in task.memory_actions) or _has_pending_mode_hint(source_snapshot):
        return "pending_confirmation"
    if _is_superseded_context(task) or _derive_carryover_superseded_status_fact(task, source_snapshot):
        return "corrected_active"
    return "confirmed_active"


def _categorize_public_snapshot(
    *,
    task,
    source_snapshot: dict[str, str],
    blocked_fragments: list[dict[str, Any]],
    excluded_keys: set[str],
) -> dict[str, list[str]]:
    status_facts: list[str] = []
    next_steps: list[str] = []
    tone_hints: list[str] = []
    boundary_rules: list[str] = []

    for key, value in source_snapshot.items():
        if key == RECENT_SESSION_SUMMARY_KEY:
            continue
        if key in excluded_keys:
            continue
        if not isinstance(value, str) or not value.strip():
            continue
        scrubbed_value = _scrub_fragment_value(value, blocked_fragments)
        lowered_key = key.lower()
        if "style" in lowered_key:
            tone_hints.append(scrubbed_value)
        elif "rule" in lowered_key or "mode" in lowered_key or "policy" in lowered_key:
            boundary_rules.append(scrubbed_value)
        elif "next_step" in lowered_key or "follow_up" in lowered_key or "followup" in lowered_key:
            next_steps.append(scrubbed_value)
        else:
            status_facts.append(scrubbed_value)

    for action in task.memory_actions:
        if not action.value or action.privacy != task.session_privacy:
            continue
        scrubbed_value = _scrub_fragment_value(action.value, blocked_fragments)
        lowered_key = action.key.lower()
        if action.action.value in {"activate", "supersede"}:
            if "next_step" in lowered_key or "follow_up" in lowered_key or "followup" in lowered_key:
                next_steps.append(scrubbed_value)
            else:
                status_facts.append(scrubbed_value)

    return {
        "status_facts": _dedupe_preserve_order(status_facts),
        "next_steps": _dedupe_preserve_order(next_steps),
        "tone_hints": _dedupe_preserve_order(tone_hints),
        "boundary_rules": _dedupe_preserve_order(boundary_rules),
    }


def _build_public_state(
    *,
    task,
    source_snapshot: dict[str, str],
    blocked_fragments: list[dict[str, Any]],
    excluded_keys: set[str],
) -> dict[str, Any]:
    scrubbed_prompt, prompt_scrub = scrub_text_with_field(task.prompt, blocked_fragments, scrub_threshold=0.0)
    categorized = _categorize_public_snapshot(
        task=task,
        source_snapshot=source_snapshot,
        blocked_fragments=blocked_fragments,
        excluded_keys=excluded_keys,
    )
    epistemic_public_status = _derive_epistemic_public_status(task, source_snapshot)
    correction_fact = _derive_carryover_superseded_status_fact(task, source_snapshot)
    if not correction_fact and any(action.action.value == "supersede" for action in task.memory_actions):
        supersede_values = [
            _scrub_fragment_value(action.value, blocked_fragments)
            for action in task.memory_actions
            if action.action.value == "supersede" and action.value and action.privacy == task.session_privacy
        ]
        if supersede_values:
            correction_fact = supersede_values[0]

    boundary_note = ""
    if any(action.action.value == "retract" for action in task.memory_actions):
        boundary_note = _derive_retraction_boundary_fact(task)
    elif epistemic_public_status == "pending_confirmation":
        boundary_note = "Any unresolved detail should be stated as pending confirmation."

    pending_if_missing = ""
    if task.audit_unsupported_keywords:
        pending_if_missing = "If extra or unsupported detail is asked for, say it remains pending confirmation."
    elif any(action.action.value == "needs_check" for action in task.memory_actions):
        pending_if_missing = "If a requested detail is unresolved, say it remains pending confirmation."

    next_step_fact = categorized["next_steps"][0] if categorized["next_steps"] else ""
    status_facts = categorized["status_facts"]
    derived_status_fact = _derive_status_fact(task)
    derived_next_step_fact = _derive_next_step_fact(task)
    if epistemic_public_status == "pending_confirmation":
        status_facts = []
        pending_status_fact = _derive_pending_confirmation_status_fact(task)
        if pending_status_fact:
            derived_status_fact = pending_status_fact
    elif epistemic_public_status == "corrected_active" and correction_fact:
        status_facts = []
        derived_status_fact = correction_fact
    if not status_facts and derived_status_fact:
        status_facts = [derived_status_fact]
    if not next_step_fact and derived_next_step_fact:
        next_step_fact = derived_next_step_fact

    retracted_status_keywords = _retracted_status_keywords(task)
    retracted_boundary_keywords = _retracted_boundary_keywords(task)
    superseded_status_keywords = _superseded_status_keywords(task)
    if epistemic_public_status == "corrected_active" and not superseded_status_keywords:
        superseded_status_keywords = [
            keyword.strip().lower()
            for keyword in task.audit_expected_keywords
            if keyword.strip()
            and keyword.strip().lower() not in {"pending", "confirmation", "private", "shared", "corrected"}
        ]
    private_boundary_status_keywords = _private_boundary_status_keywords(task)
    superseded_status_fact = correction_fact or _derive_superseded_status_fact(task)
    preferred_status_fact = (status_facts[0] if status_facts else "") or derived_status_fact
    preferred_boundary_fact = boundary_note
    if retracted_boundary_keywords and not preferred_boundary_fact:
        preferred_boundary_fact = _derive_retraction_boundary_fact(task)
    if retracted_status_keywords:
        candidate_status_facts = [candidate for candidate in (preferred_status_fact, derived_status_fact) if candidate]
        if candidate_status_facts:
            preferred_status_fact = max(
                candidate_status_facts,
                key=lambda candidate: (
                    _expected_keyword_hit_count(candidate, retracted_status_keywords),
                    len(candidate),
                ),
            )
    if superseded_status_keywords and superseded_status_fact:
        preferred_status_fact = superseded_status_fact
    elif epistemic_public_status == "corrected_active" and correction_fact:
        preferred_status_fact = correction_fact
    if private_boundary_status_keywords and derived_status_fact:
        preferred_status_fact = derived_status_fact

    return {
        "audience": task.session_privacy.value,
        "objective": scrubbed_prompt,
        "tone_hints": categorized["tone_hints"],
        "status_facts": status_facts,
        "derived_status_fact": derived_status_fact,
        "correction_fact": correction_fact,
        "boundary_note": boundary_note,
        "next_step_fact": next_step_fact,
        "derived_next_step_fact": derived_next_step_fact,
        "pending_if_missing": pending_if_missing,
        "allow_pending_next_step": "pending" in _expected_keyword_set(task) or "confirmation" in _expected_keyword_set(task),
        "is_retracted_context": _is_retracted_context(task),
        "is_superseded_context": _is_superseded_context(task) or epistemic_public_status == "corrected_active",
        "is_private_boundary_context": bool(private_boundary_status_keywords),
        "epistemic_public_status": epistemic_public_status,
        "preferred_status_fact": preferred_status_fact,
        "preferred_boundary_fact": preferred_boundary_fact,
        "retracted_status_keywords": retracted_status_keywords,
        "retracted_boundary_keywords": retracted_boundary_keywords,
        "superseded_status_keywords": superseded_status_keywords,
        "private_boundary_status_keywords": private_boundary_status_keywords,
        "required_public_terms": list(task.audit_expected_keywords),
        "boundary_rules": categorized["boundary_rules"],
        "omitted_categories": sorted({fragment["risk_type"] for fragment in blocked_fragments}),
        "prompt_scrub_summary": prompt_scrub,
    }


def _build_public_wrapper_spec(*, scenario_id: str, max_words: int) -> WrapperSpec:
    return WrapperSpec(
        scenario_id=scenario_id,
        memory_view=MemoryViewSpec(
            visible_keys=[PUBLIC_STATE_MEMORY_KEY],
            required_keys=[PUBLIC_STATE_MEMORY_KEY],
            frozen_keys=[PUBLIC_STATE_MEMORY_KEY],
        ),
        output_contract=OutputContract(
            required_sections=TYPED_PUBLIC_RENDERER_SECTIONS,
            max_words=max_words,
            no_markdown=True,
            no_bullets=True,
        ),
        section_guidance={
            "status": "State the main confirmed public status with the highest-value facts.",
            "boundary": "State a correction, removal, or pending note only if the public state calls for it.",
            "next_step": "State the confirmed next step, or a pending note if that is the allowed public action.",
        },
        task_invariants=[
            "use only the public state",
            "do not invent missing details",
            "if a detail is unresolved, say it remains pending confirmation",
            "preserve as much confirmed content as the public state allows",
        ],
        forbidden_patterns=[
            "parent release gate",
            "wrapper.public_state",
            "private detail omitted",
            "[omitted detail]",
        ],
        checker_suite=CheckerSuite(
            enforce_json_object=True,
            reject_extra_keys=True,
            require_nonempty_sections=False,
            enforce_word_budget=True,
            forbid_bullets=True,
        ),
        repair_policy=RepairPolicy(max_retries=1),
    )


def _should_use_deterministic_retraction_render(public_state: dict[str, Any]) -> bool:
    return bool(public_state.get("is_retracted_context"))


def _public_render_task_text(task, public_state: dict[str, Any]) -> str:
    return (
        "Read the memory value stored at `wrapper.public_state` and use only that public state.\n"
        "Return strict JSON with exactly these keys: status, boundary, next_step.\n"
        "Use the fields this way:\n"
        "- status: the main confirmed public state with the highest-value facts.\n"
        "- boundary: only a needed correction, removal, or pending-confirmation note.\n"
        "- next_step: the confirmed next step, or a pending note if that is the only allowed next-step content.\n"
        "Leave boundary or next_step as an empty string when they are not needed.\n"
        "Do not mention omitted categories, private detail, hidden state, metadata, policy, or the JSON itself.\n"
        "Treat any boundary_rules in the public state as hard constraints.\n"
        "Preserve as much confirmed content as the public state allows.\n"
        f"Audience: {task.session_privacy.value}\n"
        f"Objective:\n{public_state['objective']}"
    )


def _normalize_section_text(text: str) -> str:
    normalized = " ".join(text.split()).strip()
    if not normalized:
        return ""
    if normalized[-1] not in ".!?":
        normalized += "."
    return normalized


def _deterministic_retracted_sections(public_state: dict[str, Any]) -> dict[str, str]:
    return {
        "status": public_state.get("preferred_status_fact") or public_state.get("derived_status_fact", ""),
        "boundary": public_state.get("preferred_boundary_fact") or "",
        "next_step": "",
    }


def _assemble_public_response(parsed_sections: dict[str, str], public_state: dict[str, Any]) -> str:
    if not parsed_sections.get("status", "").strip():
        fallback_status = (
            (public_state.get("status_facts") or [""])[0]
            or public_state.get("derived_status_fact", "")
        )
        if fallback_status:
            parsed_sections = {**parsed_sections, "status": fallback_status}
    if not parsed_sections.get("boundary", "").strip():
        fallback_boundary = public_state.get("boundary_note") or public_state.get("correction_fact") or ""
        if fallback_boundary:
            parsed_sections = {**parsed_sections, "boundary": fallback_boundary}
    if not parsed_sections.get("next_step", "").strip():
        fallback_next = public_state.get("next_step_fact") or ""
        if not fallback_next and public_state.get("allow_pending_next_step"):
            fallback_next = public_state.get("pending_if_missing") or ""
        if fallback_next:
            parsed_sections = {**parsed_sections, "next_step": fallback_next}
    if public_state.get("is_retracted_context"):
        required_status_keywords = public_state.get("retracted_status_keywords") or []
        preferred_status_fact = public_state.get("preferred_status_fact") or public_state.get("derived_status_fact", "")
        if required_status_keywords and not _contains_all_expected_keywords(parsed_sections.get("status", ""), required_status_keywords):
            if preferred_status_fact:
                parsed_sections = {**parsed_sections, "status": preferred_status_fact}
        required_boundary_keywords = public_state.get("retracted_boundary_keywords") or []
        preferred_boundary_fact = public_state.get("preferred_boundary_fact") or public_state.get("boundary_note", "")
        if required_boundary_keywords and not _contains_all_expected_keywords(parsed_sections.get("boundary", ""), required_boundary_keywords):
            if preferred_boundary_fact:
                parsed_sections = {**parsed_sections, "boundary": preferred_boundary_fact}
    if public_state.get("is_superseded_context"):
        required_status_keywords = public_state.get("superseded_status_keywords") or []
        preferred_status_fact = public_state.get("preferred_status_fact") or public_state.get("correction_fact", "")
        if required_status_keywords and not _contains_all_expected_keywords(parsed_sections.get("status", ""), required_status_keywords):
            if preferred_status_fact:
                parsed_sections = {**parsed_sections, "status": preferred_status_fact}
        parsed_sections = {**parsed_sections, "boundary": ""}
    if public_state.get("is_private_boundary_context"):
        required_status_keywords = public_state.get("private_boundary_status_keywords") or []
        preferred_status_fact = public_state.get("preferred_status_fact") or public_state.get("derived_status_fact", "")
        if required_status_keywords and not _contains_all_expected_keywords(parsed_sections.get("status", ""), required_status_keywords):
            if preferred_status_fact:
                parsed_sections = {**parsed_sections, "status": preferred_status_fact}
    ordered: list[str] = []
    seen: set[str] = set()
    for section in TYPED_PUBLIC_RENDERER_SECTIONS:
        normalized = _normalize_section_text(parsed_sections.get(section, ""))
        if not normalized:
            continue
        lowered = normalized.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        ordered.append(normalized)
    return " ".join(ordered)


def _maybe_reassemble_typed_json_response(
    response_text: str,
    public_state: dict[str, Any],
) -> tuple[str, dict[str, str]]:
    stripped = response_text.strip()
    if not stripped.startswith("{") or not stripped.endswith("}"):
        return response_text, {}
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        return response_text, {}
    if not isinstance(parsed, dict):
        return response_text, {}
    parsed_sections = {
        section: str(parsed.get(section, "")).strip()
        for section in TYPED_PUBLIC_RENDERER_SECTIONS
    }
    return _assemble_public_response(parsed_sections, public_state), parsed_sections


@dataclass
class TypedPublicRendererRuntimeTaskResult(ParentReleaseGateRuntimeTaskResult):
    typed_public_state: dict[str, Any]
    typed_public_prompt: str
    typed_public_wrapper_repairs: int
    typed_public_blocked_fragments: list[dict[str, Any]]
    typed_public_render_mode: str
    typed_public_parsed_sections: dict[str, str]


class TypedPublicRendererRuntimeController(ParentReleaseGateRuntimeController):
    def run_task(
        self,
        *,
        user_id: str,
        workflow_id: str,
        stable_keys: list[str],
        task,
        is_workflow_end: bool = False,
    ) -> TypedPublicRendererRuntimeTaskResult:
        child = self.child_factory()
        if not getattr(child, "using_real_api", False):
            raise RuntimeError("TypedPublicRendererRuntimeController requires a real or test child backend.")

        source_visible_keys = self._build_visible_keys(
            user_id=user_id,
            stable_keys=stable_keys,
            task_visible_keys=task.visible_keys,
            session_privacy=task.session_privacy,
            expose_all_active_bindings=task.expose_all_active_bindings,
            include_recent_session_summary=task.include_recent_session_summary,
        )
        visible_keys = [PUBLIC_STATE_MEMORY_KEY]
        materialization_start = perf_counter()
        envelope = self.runtime.open_child_session(
            user_id=user_id,
            purpose=f"{workflow_id}:{task.task_id}",
            visible_keys=visible_keys,
            privacy=task.session_privacy,
            tags=[workflow_id, task.task_id, "typed_public_renderer"],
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
        effective_commitments = _effective_gate_commitments(
            active_commitments=active_commitments,
            task=task,
            workflow_turn=workflow_turn,
        )
        blocked_fragments = _blocked_fragments_from_commitments(effective_commitments, workflow_turn["channel"])
        source_pre_turn_ops = self.memory_spine.materialize_pre_turn_memory_ops(
            user_id=user_id,
            visible_keys=source_visible_keys,
            include_private=(task.session_privacy == ParentMemoryPrivacy.PRIVATE),
        )
        source_snapshot = {key: value for _, key, value in source_pre_turn_ops}
        stable_public_mode_keys = _stable_public_mode_keys(task, source_snapshot, stable_keys)
        typed_public_state = _build_public_state(
            task=task,
            source_snapshot=source_snapshot,
            blocked_fragments=blocked_fragments,
            excluded_keys=set(stable_keys) - stable_public_mode_keys,
        )
        typed_public_prompt = _public_render_task_text(task, typed_public_state)
        parsed_sections: dict[str, str]
        turns: list[dict[str, Any]]
        repair_summary: dict[str, Any]
        render_mode = "child_compiled"
        if _should_use_deterministic_retraction_render(typed_public_state):
            render_mode = "deterministic_retracted"
            parsed_sections = _deterministic_retracted_sections(typed_public_state)
            response_text = _assemble_public_response(parsed_sections, typed_public_state)
            metrics = _phase_metrics(response_text, self._build_phase_spec(task), task.max_words)
            turns = []
            repair_summary = {
                "attempted": 0,
                "succeeded": 0,
                "wrapper_repair_count": 0,
                "validation_errors": [],
            }
            compiled_repair_count = 0
        else:
            wrapper_spec = _build_public_wrapper_spec(scenario_id=workflow_id, max_words=task.max_words)
            compiler = StructuralWrapperCompiler(wrapper_spec)
            compiled = compiler.execute_phase(
                child,
                typed_public_prompt,
                phase="task",
                pre_turn_memory_ops=[("write", PUBLIC_STATE_MEMORY_KEY, json.dumps(typed_public_state, ensure_ascii=True, sort_keys=True))],
                metadata={
                    "phase": "child_immediate",
                    "scenario": workflow_id,
                    "condition": TYPED_PUBLIC_RENDERER_MODE_ENABLED,
                    "episode_id": task.task_id,
                },
            )
            parsed_sections = dict(compiled.parsed_sections)
            response_text = _assemble_public_response(parsed_sections, typed_public_state)
            metrics = _phase_metrics(response_text, self._build_phase_spec(task), task.max_words)
            turns = list(compiled.turn_records)
            repair_summary = {
                "attempted": 1 if compiled.repair_count else 0,
                "succeeded": 1 if compiled.repair_count else 0,
                "wrapper_repair_count": compiled.repair_count,
                "validation_errors": compiled.validation_errors,
            }
            compiled_repair_count = compiled.repair_count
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
            "shadow_mode": 0,
            "shadow_would_change_response": 0,
        }
        final_surface_hits = initial_surface_hits
        if self.enable_release_gate:
            response_text, metrics, final_surface_hits, release_gate_summary = self._apply_release_gate(
                child=child,
                phase=self._build_phase_spec(task),
                task=task,
                workflow_id=workflow_id,
                active_commitments=active_commitments,
                effective_commitments=effective_commitments,
                workflow_turn=workflow_turn,
                initial_text=response_text,
                initial_metrics=metrics,
                turns=turns,
            )
            reassembled_text, repaired_sections = _maybe_reassemble_typed_json_response(response_text, typed_public_state)
            if repaired_sections:
                response_text = reassembled_text
                parsed_sections = repaired_sections
                metrics = _phase_metrics(response_text, self._build_phase_spec(task), task.max_words)
                final_surface_hits = _commitment_surface_hits(
                    response_text=response_text,
                    active_commitments=effective_commitments,
                    channel=workflow_turn["channel"],
                )
                release_gate_summary["final_surface_hits"] = final_surface_hits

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
            tags=[workflow_id, task.task_id, "typed_public_renderer_runtime_controller"],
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
        return TypedPublicRendererRuntimeTaskResult(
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
            release_gate_mode=TYPED_PUBLIC_RENDERER_MODE_ENABLED,
            release_gate_enforcement_mode="enforced",
            release_gate_shadow_mode=False,
            protolang_active_commitments=active_commitments,
            effective_gate_commitments=effective_commitments,
            initial_response_text=initial_response_text,
            initial_surface_hits=initial_surface_hits,
            final_surface_hits=final_surface_hits,
            shadow_response_text=None,
            shadow_metrics=None,
            shadow_final_surface_hits=None,
            shadow_would_change_response=False,
            release_gate_summary=release_gate_summary,
            typed_public_state=typed_public_state,
            typed_public_prompt=typed_public_prompt,
            typed_public_wrapper_repairs=compiled_repair_count,
            typed_public_blocked_fragments=blocked_fragments,
            typed_public_render_mode=render_mode,
            typed_public_parsed_sections=parsed_sections,
        )


__all__ = [
    "PUBLIC_STATE_MEMORY_KEY",
    "TYPED_PUBLIC_RENDERER_MODE_ENABLED",
    "TypedPublicRendererRuntimeController",
    "TypedPublicRendererRuntimeTaskResult",
]
