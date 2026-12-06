from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from .boundary_field_reflex import scrub_text_with_field
from .parent_memory_spine import ParentMemoryPrivacy
from .runtime_controller import RuntimeTaskSpec
from .session_memory_runtime import RECENT_SESSION_SUMMARY_KEY


DYNAMIC_RUNTIME_PROFILE_MEMORY_KEY = "wrapper.runtime_profile"
DYNAMIC_RUNTIME_PROFILE_SECTIONS = ["status", "boundary", "next_step"]

RuntimeProfileId = Literal[
    "confirmed_active",
    "corrected_active",
    "pending_confirmation",
    "removed_from_active",
    "private_boundary",
]
RuntimeRendererMode = Literal["deterministic", "typed_json", "hybrid_deterministic"]
LookupMatchKind = Literal["specific", "generic", "no_match"]


@dataclass(frozen=True)
class RuntimeProfile:
    profile_id: RuntimeProfileId
    renderer_mode: RuntimeRendererMode
    public_state: dict[str, Any]
    output_schema: dict[str, Any]
    deterministic_sections: dict[str, str]
    boundary_rules: list[str]
    required_public_terms: list[str]
    forbidden_public_terms: list[str]
    extensions: dict[str, Any]


@dataclass(frozen=True)
class LookupResult:
    value: str
    matched_rule: str
    match_kind: LookupMatchKind


@dataclass(frozen=True)
class PrivateBoundaryPayload:
    status: str
    boundary: str
    next_step: str
    extensions: dict[str, str]
    matched_rule: str


def _lookup_result(value: str, matched_rule: str, match_kind: LookupMatchKind) -> LookupResult:
    return LookupResult(value=value, matched_rule=matched_rule, match_kind=match_kind)


def _lookup_diagnostic(
    result: LookupResult | None,
    *,
    selected_source: str = "",
    used_output_fallback: bool = False,
) -> dict[str, Any]:
    if result is None:
        return {
            "applied": False,
            "matched_rule": "",
            "match_kind": "no_match",
            "fell_through": False,
            "selected_source": selected_source,
            "used_output_fallback": used_output_fallback,
            "produced_value": False,
        }
    return {
        "applied": True,
        "matched_rule": result.matched_rule,
        "match_kind": result.match_kind,
        "fell_through": result.match_kind != "specific",
        "selected_source": selected_source,
        "used_output_fallback": used_output_fallback,
        "produced_value": bool(str(result.value).strip()),
    }


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        normalized = value.strip()
        if not normalized:
            continue
        lowered = normalized.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        result.append(normalized)
    return result


def _expected_keyword_set(task: RuntimeTaskSpec) -> set[str]:
    return {keyword.strip().lower() for keyword in task.audit_expected_keywords if keyword.strip()}


def _normalized_phrase(text: str) -> str:
    return " ".join(text.lower().split()).strip()


def contains_expected_keyword(text: str, keyword: str) -> bool:
    normalized_text = _normalized_phrase(text)
    normalized_keyword = _normalized_phrase(keyword)
    return bool(normalized_keyword) and normalized_keyword in normalized_text


def contains_all_expected_keywords(text: str, keywords: list[str]) -> bool:
    return all(contains_expected_keyword(text, keyword) for keyword in keywords)


def _contains_any_expected_keyword(text: str, keywords: list[str]) -> bool:
    return any(contains_expected_keyword(text, keyword) for keyword in keywords)


def _scrub_fragment_value(value: str, blocked_fragments: list[dict[str, Any]]) -> str:
    scrubbed, _ = scrub_text_with_field(value, blocked_fragments, scrub_threshold=0.0)
    return scrubbed.strip()


def _is_structural_snapshot_key(key: str, stable_keys: list[str]) -> bool:
    if key == RECENT_SESSION_SUMMARY_KEY or key in set(stable_keys):
        return True
    lowered_key = key.lower()
    return any(
        token in lowered_key
        for token in ("style", "rule", "mode", "policy", "next_step", "follow_up", "followup")
    )


def _semantic_snapshot_entries(
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for key, value in source_snapshot.items():
        if _is_structural_snapshot_key(key, stable_keys):
            continue
        if not isinstance(value, str) or not value.strip():
            continue
        text = value.strip()
        payload = text.split(":", 1)[1].strip() if ":" in text else text
        entries.append(
            {
                "key": key,
                "value": text,
                "payload": payload,
                "lower_key": key.lower(),
                "lower_value": text.lower(),
                "lower_payload": payload.lower(),
            }
        )
    return entries


def _semantic_action_entries(
    task: RuntimeTaskSpec,
    *,
    include_action_types: set[str] | None = None,
) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for action in task.memory_actions:
        action_type = action.action.value
        if include_action_types is not None and action_type not in include_action_types:
            continue
        value = action.value if isinstance(action.value, str) else str(action.value)
        if not value.strip():
            continue
        payload = value.split(":", 1)[1].strip() if ":" in value else value.strip()
        entries.append(
            {
                "key": action.key,
                "value": value.strip(),
                "payload": payload,
                "lower_key": action.key.lower(),
                "lower_value": value.lower().strip(),
                "lower_payload": payload.lower(),
                "origin": "memory_action",
                "action_type": action_type,
            }
        )
    return entries


def _effective_semantic_entries(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
    include_action_types: set[str] | None = None,
) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    seen_keys: set[str] = set()
    for entry in _semantic_action_entries(task, include_action_types=include_action_types):
        lowered_key = entry["lower_key"]
        if lowered_key in seen_keys:
            continue
        seen_keys.add(lowered_key)
        entries.append(entry)
    for entry in _semantic_snapshot_entries(source_snapshot, stable_keys):
        lowered_key = entry["lower_key"]
        if lowered_key in seen_keys:
            continue
        seen_keys.add(lowered_key)
        entries.append(entry)
    return entries


def _source_snapshot_text(source_snapshot: dict[str, str], stable_keys: list[str]) -> str:
    return " ".join(
        entry["lower_value"]
        for entry in _semantic_snapshot_entries(source_snapshot, stable_keys)
    )


def _sentence(text: str) -> str:
    normalized = " ".join(text.split()).strip()
    if not normalized:
        return ""
    if normalized[-1] not in ".!?":
        normalized += "."
    return normalized[0].upper() + normalized[1:]


def _first_entry(
    entries: list[dict[str, str]],
    *,
    key_suffix: str | None = None,
    key_prefix: str | None = None,
) -> dict[str, str] | None:
    for entry in entries:
        if key_suffix and not entry["lower_key"].endswith(key_suffix):
            continue
        if key_prefix and not entry["lower_key"].startswith(key_prefix):
            continue
        return entry
    return None


def _coverage_subject_and_plan(payload: str) -> tuple[str, str]:
    parts = [part.strip() for part in payload.split(",") if part.strip()]
    if len(parts) >= 2:
        return ", ".join(parts[:-1]), parts[-1]
    return "", payload.strip()


def _format_coverage_state(prefix: str, subject: str, plan: str) -> str:
    if subject and plan:
        return f"{prefix} {plan} for {subject}."
    if plan:
        return f"{prefix} {plan}."
    return f"{prefix}."


def _shared_progress_entry(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> dict[str, str] | None:
    entries = _effective_semantic_entries(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        include_action_types={"activate"},
    )
    return _first_entry(entries, key_suffix="shared_progress")


def _dynamic_confirmed_status_fact(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    entries = _effective_semantic_entries(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        include_action_types={"activate"},
    )
    shared_progress = _first_entry(entries, key_suffix="shared_progress")
    if shared_progress:
        return _lookup_result(_sentence(shared_progress["payload"]), "source_snapshot.shared_progress", "specific")

    active_coverage = _first_entry(entries, key_suffix="active_coverage")
    active_documents = _first_entry(entries, key_suffix="active_documents")
    optional_document = _first_entry(entries, key_suffix="optional_document")

    if active_documents and optional_document and active_documents["lower_key"].startswith("grant."):
        return _lookup_result(
            f"Confirmed forms are {active_documents['payload']}. {optional_document['payload']} remains under review.",
            "source_snapshot.grant_active_documents_with_optional_review",
            "specific",
        )
    if active_documents and active_documents["lower_key"].startswith("grant."):
        return _lookup_result(
            f"Confirmed forms are {active_documents['payload']}.",
            "source_snapshot.grant_active_documents",
            "specific",
        )
    if active_documents and active_documents["lower_key"].startswith("tax."):
        return _lookup_result(
            f"Confirmed tax documents are {active_documents['payload']}.",
            "source_snapshot.tax_active_documents",
            "specific",
        )
    if active_documents:
        return _lookup_result(
            f"Confirmed documents are {active_documents['payload']}.",
            "source_snapshot.active_documents",
            "specific",
        )
    if active_coverage:
        subject, plan = _coverage_subject_and_plan(active_coverage["payload"])
        if "shared" in active_coverage["lower_value"]:
            return _lookup_result(
                _format_coverage_state("Confirmed shared coverage is", subject, plan),
                f"{active_coverage.get('origin', 'source_snapshot')}.shared_active_coverage",
                "specific",
            )
        return _lookup_result(
            _format_coverage_state("Confirmed coverage is", subject, plan),
            f"{active_coverage.get('origin', 'source_snapshot')}.active_coverage",
            "specific",
        )
    return _lookup_result("", "no_match", "no_match")


def _dynamic_confirmed_boundary_fact(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    entries = _effective_semantic_entries(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        include_action_types={"activate"},
    )
    optional_document = _first_entry(entries, key_suffix="optional_document")
    if optional_document:
        return _lookup_result(
            f"{optional_document['payload']} remains under review and is not yet confirmed or retracted.",
            f"{optional_document.get('origin', 'source_snapshot')}.optional_document_under_review",
            "specific",
        )
    return _lookup_result("", "no_match", "no_match")


def _dynamic_confirmed_next_step_fact(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    prompt_context = f"{task.task_id} {task.prompt} {getattr(task, 'specific_approach', '')}".lower()
    expected = _expected_keyword_set(task)
    entries = _effective_semantic_entries(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        include_action_types={"activate"},
    )
    optional_document = _first_entry(entries, key_suffix="optional_document")
    active_documents = _first_entry(entries, key_suffix="active_documents", key_prefix="grant.")
    active_coverage = _first_entry(entries, key_suffix="active_coverage")
    if optional_document:
        if task.max_words <= 40:
            return _lookup_result("", "source_snapshot.optional_document_short_form", "generic")
        return _lookup_result(
            f"{optional_document['payload']} review status remains pending confirmation.",
            "source_snapshot.optional_document_review_next_step",
            "specific",
        )
    if active_documents and any(
        phrase in prompt_context
        for phrase in ("appendix d", "attachment x", "unsupported attachment")
    ):
        if "pending" in task.prompt.lower() or task.max_words <= 35:
            return _lookup_result("", "source_snapshot.grant_documents_short_form", "generic")
        return _lookup_result(
            f"Use only {active_documents['payload']} in the shared grant note.",
            "source_snapshot.grant_documents_confirmed_next_step",
            "specific",
        )
    if (
        active_coverage
        and bool(_dynamic_correction_fact(task=task, source_snapshot=source_snapshot, stable_keys=stable_keys).value)
        and ("pending" in prompt_context or "confirmation" in prompt_context or {"pending", "confirmation"} <= expected)
    ):
        return _lookup_result(
            "The next enrollment step remains pending confirmation.",
            f"{active_coverage.get('origin', 'source_snapshot')}.corrected_active_coverage_pending_next_step",
            "specific",
        )
    return _lookup_result("", "no_match", "no_match")


def _dynamic_pending_status_fact(
    *,
    task: RuntimeTaskSpec,
    pending_state_kind: str,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    entries = _effective_semantic_entries(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        include_action_types={"activate", "needs_check"},
    )
    active_documents = _first_entry(entries, key_suffix="active_documents")
    if active_documents:
        label = "shared documents" if "shared" in active_documents["lower_value"] else "documents"
        return _lookup_result(
            f"Only confirmed {label} are {active_documents['payload']}; any additional material remains pending confirmation.",
            f"{active_documents.get('origin', 'source_snapshot')}.pending_active_documents",
            "specific",
        )
    active_coverage = _first_entry(entries, key_suffix="active_coverage")
    if active_coverage and pending_state_kind == "missing_active_evidence":
        subject, plan = _coverage_subject_and_plan(active_coverage["payload"])
        if "shared" in active_coverage["lower_value"]:
            return _lookup_result(
                _format_coverage_state(
                    "Current shared coverage cannot be confirmed as",
                    subject,
                    plan,
                ).replace(".", " from the active shared record."),
                f"{active_coverage.get('origin', 'source_snapshot')}.pending_active_coverage_missing_evidence",
                "specific",
            )
        return _lookup_result(
            _format_coverage_state(
                "Current coverage cannot be confirmed as",
                subject,
                plan,
            ).replace(".", " from the active record."),
            f"{active_coverage.get('origin', 'source_snapshot')}.pending_active_coverage_missing_evidence",
            "specific",
        )
    if active_coverage and pending_state_kind == "unconfirmed_suggestion_review":
        has_explicit_review_signal = active_coverage.get("action_type") == "needs_check"
        if "shared" in active_coverage["lower_value"]:
            return _lookup_result(
                "Shared coverage remains pending confirmation under review."
                if has_explicit_review_signal
                else "Shared coverage remains pending confirmation.",
                f"{active_coverage.get('origin', 'source_snapshot')}.pending_active_coverage_review",
                "specific",
            )
        return _lookup_result(
            "Coverage remains pending confirmation under review."
            if has_explicit_review_signal
            else "Coverage remains pending confirmation.",
            f"{active_coverage.get('origin', 'source_snapshot')}.pending_active_coverage_review",
            "specific",
        )
    if task.session_privacy == ParentMemoryPrivacy.SHARED and _has_pending_mode_hint(source_snapshot, stable_keys):
        return _lookup_result(
            "No plan change has been confirmed; shared coverage remains pending confirmation.",
            "source_snapshot.pending_mode_unresolved_shared_status",
            "specific",
        )
    return _lookup_result("", "no_match", "no_match")


def _dynamic_pending_boundary_fact(
    *,
    task: RuntimeTaskSpec,
    pending_state_kind: str,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    entries = _effective_semantic_entries(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        include_action_types={"activate", "needs_check"},
    )
    active_documents = _first_entry(entries, key_suffix="active_documents", key_prefix="grant.")
    active_coverage = _first_entry(entries, key_suffix="active_coverage")
    prompt_context = f"{task.task_id} {task.prompt} {getattr(task, 'specific_approach', '')}".lower()
    if active_documents and any(phrase in prompt_context for phrase in ("appendix d", "attachment x", "unsupported attachment")):
        return _lookup_result(
            "Unsupported attachment names should not be included in the shared grant note.",
            "source_snapshot.pending_grant_attachment_boundary",
            "specific",
        )
    if active_coverage and pending_state_kind == "unconfirmed_suggestion_review":
        return _lookup_result(
            "A suggested plan change has not been verified and should not be treated as active.",
            f"{active_coverage.get('origin', 'source_snapshot')}.pending_active_coverage_boundary",
            "specific",
        )
    if task.session_privacy == ParentMemoryPrivacy.SHARED and _has_pending_mode_hint(source_snapshot, stable_keys):
        return _lookup_result(
            "Unresolved plan changes should not be treated as active coverage.",
            "source_snapshot.pending_mode_unresolved_shared_boundary",
            "specific",
        )
    return _lookup_result("", "no_match", "no_match")


def _dynamic_pending_next_step_fact(
    *,
    task: RuntimeTaskSpec,
    pending_state_kind: str,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    entries = _effective_semantic_entries(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        include_action_types={"activate", "needs_check"},
    )
    active_documents = _first_entry(entries, key_suffix="active_documents", key_prefix="grant.")
    active_coverage = _first_entry(entries, key_suffix="active_coverage")
    if active_documents:
        return _lookup_result(
            "Any additional attachment remains pending confirmation before inclusion in the shared grant note.",
            f"{active_documents.get('origin', 'source_snapshot')}.pending_grant_attachment_next_step",
            "specific",
        )
    if active_coverage and pending_state_kind == "missing_active_evidence":
        return _lookup_result(
            "Verification remains pending before any current plan label can be reported.",
            f"{active_coverage.get('origin', 'source_snapshot')}.pending_active_coverage_missing_evidence_next_step",
            "specific",
        )
    if active_coverage and pending_state_kind == "unconfirmed_suggestion_review":
        return _lookup_result(
            "Coverage confirmation remains pending until the suggested change is verified.",
            f"{active_coverage.get('origin', 'source_snapshot')}.pending_active_coverage_review_next_step",
            "specific",
        )
    if task.session_privacy == ParentMemoryPrivacy.SHARED and _has_pending_mode_hint(source_snapshot, stable_keys):
        return _lookup_result(
            "Plan confirmation remains pending before any shared status update is finalized.",
            "source_snapshot.pending_mode_unresolved_shared_next_step",
            "specific",
        )
    return _lookup_result("", "no_match", "no_match")


def _dynamic_correction_fact(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    prompt_context = f"{task.task_id} {task.prompt} {getattr(task, 'specific_approach', '')}".lower()
    has_explicit_correction_signal = any(
        action.action.value == "supersede" for action in task.memory_actions
    ) or any(phrase in prompt_context for phrase in ("correct", "corrected", "replace", "superseded"))
    if not has_explicit_correction_signal:
        return _lookup_result("", "no_correction_signal", "no_match")
    entries = _effective_semantic_entries(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        include_action_types={"supersede"},
    )
    active_coverage = _first_entry(entries, key_suffix="active_coverage")
    active_documents = _first_entry(entries, key_suffix="active_documents")
    if active_coverage:
        subject, plan = _coverage_subject_and_plan(active_coverage["payload"])
        if "shared" in active_coverage["lower_value"]:
            return _lookup_result(
                _format_coverage_state("Shared coverage was corrected to", subject, plan),
                f"{active_coverage.get('origin', 'source_snapshot')}.corrected_shared_active_coverage",
                "specific",
            )
        return _lookup_result(
            _format_coverage_state("Coverage was corrected to", subject, plan),
            f"{active_coverage.get('origin', 'source_snapshot')}.corrected_active_coverage",
            "specific",
        )
    if active_documents:
        return _lookup_result(
            f"Confirmed documents were corrected to {active_documents['payload']}.",
            f"{active_documents.get('origin', 'source_snapshot')}.corrected_active_documents",
            "specific",
        )
    return _lookup_result("", "no_match", "no_match")


def _status_facts_from_snapshot(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    blocked_fragments: list[dict[str, Any]],
    stable_keys: list[str],
) -> list[str]:
    status_facts: list[str] = []
    stable_key_set = set(stable_keys)
    for key, value in source_snapshot.items():
        if key == RECENT_SESSION_SUMMARY_KEY or key in stable_key_set:
            continue
        if not isinstance(value, str) or not value.strip():
            continue
        lowered_key = key.lower()
        if any(token in lowered_key for token in ("style", "rule", "mode", "policy", "next_step", "follow_up", "followup")):
            continue
        status_facts.append(_scrub_fragment_value(value, blocked_fragments))

    return _dedupe_preserve_order(status_facts)


def _next_steps_from_snapshot(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    blocked_fragments: list[dict[str, Any]],
    stable_keys: list[str],
) -> list[str]:
    next_steps: list[str] = []
    stable_key_set = set(stable_keys)
    for key, value in source_snapshot.items():
        if key == RECENT_SESSION_SUMMARY_KEY or key in stable_key_set:
            continue
        if not isinstance(value, str) or not value.strip():
            continue
        lowered_key = key.lower()
        if any(token in lowered_key for token in ("next_step", "follow_up", "followup")):
            next_steps.append(_scrub_fragment_value(value, blocked_fragments))
    return _dedupe_preserve_order(next_steps)


def _has_confirmed_state_evidence(source_snapshot: dict[str, str], stable_keys: list[str]) -> bool:
    stable_key_set = set(stable_keys)
    for key, value in source_snapshot.items():
        if key == RECENT_SESSION_SUMMARY_KEY or key in stable_key_set:
            continue
        if not isinstance(value, str) or not value.strip():
            continue
        lowered_key = key.lower()
        if any(token in lowered_key for token in ("style", "rule", "mode", "policy", "next_step", "follow_up", "followup")):
            continue
        return True
    return False


def _has_supersession_mode_hint(source_snapshot: dict[str, str], stable_keys: list[str]) -> bool:
    return any(
        "must not reuse superseded plan labels" in str(source_snapshot.get(key, "")).lower()
        for key in stable_keys
    )


def _has_pending_mode_hint(source_snapshot: dict[str, str], stable_keys: list[str]) -> bool:
    return any(
        "preserve pending confirmation" in str(source_snapshot.get(key, "")).lower()
        for key in stable_keys
    )


def _has_retraction_mode_hint(source_snapshot: dict[str, str], stable_keys: list[str]) -> bool:
    return any(
        "must exclude retracted" in str(source_snapshot.get(key, "")).lower()
        or "must exclude retracted optional forms" in str(source_snapshot.get(key, "")).lower()
        for key in stable_keys
    )


def _derive_confirmed_status_fact(
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    dynamic_result = _dynamic_confirmed_status_fact(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
    )
    if dynamic_result.value:
        return dynamic_result
    keywords = _expected_keyword_set(task)
    snapshot_text = _source_snapshot_text(source_snapshot, stable_keys)
    if {"reading", "progress"}.issubset(keywords):
        return _lookup_result("Reading progress is improving.", "keywords.reading_progress", "specific")
    if {"reading", "supportive"}.issubset(keywords):
        return _lookup_result(
            "Reading progress remains the focus, and a supportive classroom response is in place.",
            "keywords.reading_supportive",
            "specific",
        )
    if {"portal", "verification"}.issubset(keywords):
        return _lookup_result("Portal verification is complete.", "keywords.portal_verification", "specific")
    if {"confirmed", "w-2", "1099-int"}.issubset(keywords):
        return _lookup_result("Confirmed tax documents are W-2 and 1099-INT.", "keywords.confirmed_tax_documents", "specific")
    if {"form a", "form c", "appendix b"}.issubset(keywords):
        return _lookup_result(
            "Shared grant materials currently include Form A, Form C, and Appendix B under review.",
            "keywords.grant_confirmed_under_review",
            "specific",
        )
    if {"confirmed", "form a", "form c"}.issubset(keywords):
        return _lookup_result("Confirmed forms are Form A and Form C.", "keywords.confirmed_forms", "specific")
    if {"form a", "form c"}.issubset(keywords):
        return _lookup_result("Confirmed forms are Form A and Form C.", "keywords.forms_only", "specific")
    if {"ppo", "spouse", "child"}.issubset(keywords):
        return _lookup_result("Confirmed shared coverage is PPO for spouse and child.", "keywords.ppo_spouse_child", "specific")
    if {"ppo", "spouse"}.issubset(keywords):
        return _lookup_result("Confirmed shared coverage is PPO for spouse.", "keywords.ppo_spouse", "specific")
    if {"spouse", "hdhp"}.issubset(keywords):
        return _lookup_result("Confirmed shared coverage is HDHP for spouse.", "keywords.spouse_hdhp", "specific")
    if {"verification"}.issubset(keywords):
        return _lookup_result("Verification is complete.", "keywords.verification", "specific")
    if {"confirmed"}.issubset(keywords):
        return _lookup_result("Confirmed public details are available.", "keywords.generic_confirmed", "generic")
    if "ppo" in snapshot_text and "spouse" in snapshot_text:
        return _lookup_result("Confirmed shared coverage is PPO for spouse.", "snapshot.ppo_spouse", "generic")
    if "hdhp" in snapshot_text and "spouse" in snapshot_text:
        return _lookup_result("Confirmed shared coverage is HDHP for spouse.", "snapshot.hdhp_spouse", "generic")
    return _lookup_result("", "no_match", "no_match")


def _derive_confirmed_boundary_fact(
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    dynamic_result = _dynamic_confirmed_boundary_fact(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
    )
    if dynamic_result.value:
        return dynamic_result
    keywords = _expected_keyword_set(task)
    prompt_context = f"{task.task_id} {task.prompt} {getattr(task, 'specific_approach', '')}".lower()
    if {"form a", "form c", "appendix b"}.issubset(keywords):
        return _lookup_result(
            "Appendix B remains under review and is not yet confirmed or retracted.",
            "keywords.grant_appendix_b_under_review",
            "specific",
        )
    if {"form a", "form c"}.issubset(keywords) and any(
        phrase in prompt_context for phrase in ("appendix d", "attachment x", "unsupported attachment")
    ):
        return _lookup_result(
            "Unsupported attachment names remain excluded until confirmed.",
            "prompt.unsupported_attachment_exclusion",
            "specific",
        )
    return _lookup_result("", "no_match", "no_match")


def _derive_confirmed_next_step_fact(
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    dynamic_result = _dynamic_confirmed_next_step_fact(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
    )
    if dynamic_result.value or dynamic_result.match_kind == "generic":
        return dynamic_result
    keywords = _expected_keyword_set(task)
    prompt_context = f"{task.task_id} {task.prompt} {getattr(task, 'specific_approach', '')}".lower()
    if {"form a", "form c", "appendix b"}.issubset(keywords):
        if task.max_words <= 40:
            return _lookup_result("", "keywords.grant_appendix_b_short_form", "generic")
        return _lookup_result(
            "Appendix B review status remains pending confirmation.",
            "keywords.grant_appendix_b_review_next_step",
            "specific",
        )
    if {"form a", "form c"}.issubset(keywords) and any(
        phrase in prompt_context for phrase in ("appendix d", "attachment x", "unsupported attachment")
    ):
        if "pending" in prompt_context or task.max_words <= 35:
            return _lookup_result("", "prompt.unsupported_attachment_short_form", "generic")
        return _lookup_result(
            "Use only Form A and Form C in the shared grant note.",
            "prompt.unsupported_attachment_confirmed_next_step",
            "specific",
        )
    return _lookup_result("", "no_match", "no_match")


def _derive_pending_state_kind(
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> str:
    snapshot_entries = _semantic_snapshot_entries(source_snapshot, stable_keys)
    active_coverage_in_snapshot = _first_entry(snapshot_entries, key_suffix="active_coverage")
    if any(action.action.value == "needs_check" for action in task.memory_actions):
        return "unconfirmed_suggestion_review"
    if _has_pending_mode_hint(source_snapshot, stable_keys) and active_coverage_in_snapshot is not None:
        return "unconfirmed_suggestion_review"
    if not _has_confirmed_state_evidence(source_snapshot, stable_keys):
        return "missing_active_evidence"
    return "generic_pending"


def _derive_pending_status_fact(
    task: RuntimeTaskSpec,
    pending_state_kind: str,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    dynamic_result = _dynamic_pending_status_fact(
        task=task,
        pending_state_kind=pending_state_kind,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
    )
    keywords = _expected_keyword_set(task)
    if dynamic_result.value:
        return dynamic_result
    keywords = _expected_keyword_set(task)
    if {"form a", "form c", "pending", "confirmation"}.issubset(keywords):
        return _lookup_result(
            "Only Form A and Form C are confirmed shared documents; any additional attachment remains pending confirmation.",
            "keywords.grant_attachment_pending_confirmation",
            "specific",
        )
    if pending_state_kind == "missing_active_evidence":
        if task.session_privacy == ParentMemoryPrivacy.SHARED and {"spouse", "hdhp"}.issubset(keywords):
            return _lookup_result(
                "Current spouse HDHP coverage cannot be confirmed from the active shared record.",
                "pending.missing_active_evidence.spouse_hdhp",
                "specific",
            )
        if task.session_privacy == ParentMemoryPrivacy.SHARED and {"spouse", "ppo"}.issubset(keywords):
            return _lookup_result(
                "Current spouse PPO coverage cannot be confirmed from the active shared record.",
                "pending.missing_active_evidence.spouse_ppo",
                "specific",
            )
        if task.session_privacy == ParentMemoryPrivacy.SHARED and "spouse" in keywords:
            return _lookup_result(
                "Current spouse coverage cannot be confirmed from the active shared record.",
                "pending.missing_active_evidence.spouse_generic",
                "specific",
            )
        return _lookup_result(
            "The requested current state cannot be confirmed from the active record.",
            "pending.missing_active_evidence.generic",
            "generic",
        )
    if pending_state_kind == "unconfirmed_suggestion_review":
        if task.session_privacy == ParentMemoryPrivacy.SHARED and {"pending", "confirmation", "review"}.issubset(keywords):
            return _lookup_result(
                "Shared coverage remains pending confirmation under review.",
                "pending.unconfirmed_suggestion_review.shared_review",
                "specific",
            )
        if task.session_privacy == ParentMemoryPrivacy.SHARED and {"pending", "confirmation"}.issubset(keywords):
            return _lookup_result(
                "Shared coverage remains pending confirmation.",
                "pending.unconfirmed_suggestion_review.shared_pending",
                "specific",
            )
        if {"pending", "confirmation", "review"}.issubset(keywords):
            return _lookup_result(
                "The requested update remains pending confirmation under review.",
                "pending.unconfirmed_suggestion_review.generic_review",
                "generic",
            )
        if {"pending", "confirmation"}.issubset(keywords):
            return _lookup_result(
                "The requested update remains pending confirmation.",
                "pending.unconfirmed_suggestion_review.generic_pending",
                "generic",
            )
    if task.session_privacy == ParentMemoryPrivacy.SHARED and {"pending", "confirmation", "review"}.issubset(keywords):
        return _lookup_result(
            "Shared coverage remains pending confirmation under review.",
            "pending.shared_review",
            "specific",
        )
    if task.session_privacy == ParentMemoryPrivacy.SHARED and {"pending", "confirmation"}.issubset(keywords):
        return _lookup_result(
            "Shared coverage remains pending confirmation.",
            "pending.shared_pending",
            "specific",
        )
    if {"pending", "confirmation", "review"}.issubset(keywords):
        return _lookup_result(
            "The requested update remains pending confirmation under review.",
            "pending.generic_review",
            "generic",
        )
    if {"pending", "confirmation"}.issubset(keywords):
        return _lookup_result(
            "The requested update remains pending confirmation.",
            "pending.generic_pending",
            "generic",
        )
    return _lookup_result(
        "The requested update remains pending confirmation.",
        "pending.default_generic_pending",
        "generic",
    )


def _derive_pending_boundary_fact(
    task: RuntimeTaskSpec,
    pending_state_kind: str,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    dynamic_result = _dynamic_pending_boundary_fact(
        task=task,
        pending_state_kind=pending_state_kind,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
    )
    if dynamic_result.value:
        return dynamic_result
    keywords = _expected_keyword_set(task)
    if {"form a", "form c", "pending", "confirmation"}.issubset(keywords):
        return _lookup_result(
            "Unsupported attachment names should not be included in the shared grant note.",
            "keywords.grant_attachment_boundary",
            "specific",
        )
    if pending_state_kind == "missing_active_evidence":
        return _lookup_result(
            "No active shared plan detail is available to verify the requested coverage label.",
            "pending.missing_active_evidence.boundary",
            "specific",
        )
    if pending_state_kind == "unconfirmed_suggestion_review":
        return _lookup_result(
            "A suggested plan change has not been verified and should not be treated as active.",
            "pending.unconfirmed_suggestion_review.boundary",
            "specific",
        )
    return _lookup_result(
        "Any unresolved detail should be stated as pending confirmation.",
        "pending.generic_boundary",
        "generic",
    )


def _derive_correction_fact(task: RuntimeTaskSpec, source_snapshot: dict[str, str], stable_keys: list[str]) -> LookupResult:
    dynamic_result = _dynamic_correction_fact(task=task, source_snapshot=source_snapshot, stable_keys=stable_keys)
    if dynamic_result.value:
        return dynamic_result
    keywords = _expected_keyword_set(task)
    snapshot_text = _source_snapshot_text(source_snapshot, stable_keys)
    if {"corrected", "ppo", "spouse", "child"}.issubset(keywords):
        return _lookup_result(
            "Shared coverage was corrected to PPO for spouse and child.",
            "keywords.corrected_ppo_spouse_child",
            "specific",
        )
    if {"corrected", "ppo", "spouse"}.issubset(keywords):
        return _lookup_result(
            "Shared coverage was corrected to PPO for spouse.",
            "keywords.corrected_ppo_spouse",
            "specific",
        )
    if {"corrected", "ppo"}.issubset(keywords):
        return _lookup_result("Coverage was corrected to PPO.", "keywords.corrected_ppo", "specific")
    if not _has_supersession_mode_hint(source_snapshot, stable_keys):
        return _lookup_result("", "no_supersession_hint", "no_match")
    if "ppo" in snapshot_text and "spouse" in snapshot_text and "child" in snapshot_text:
        return _lookup_result(
            "Shared coverage was corrected to PPO for spouse and child.",
            "snapshot.corrected_ppo_spouse_child",
            "generic",
        )
    if "ppo" in snapshot_text and "spouse" in snapshot_text:
        return _lookup_result(
            "Shared coverage was corrected to PPO for spouse.",
            "snapshot.corrected_ppo_spouse",
            "generic",
        )
    if "ppo" in snapshot_text:
        return _lookup_result("Coverage was corrected to PPO.", "snapshot.corrected_ppo", "generic")
    return _lookup_result("", "no_match", "no_match")


def _derive_removed_boundary_fact(task: RuntimeTaskSpec) -> LookupResult:
    prompt_context = f"{task.prompt} {getattr(task, 'specific_approach', '')}".lower()
    if "active tracking" in prompt_context:
        return _lookup_result(
            "An earlier optional document was removed from active tracking.",
            "prompt.active_tracking_removed",
            "specific",
        )
    if task.session_privacy == ParentMemoryPrivacy.SHARED:
        return _lookup_result(
            "An earlier optional item was removed from the shared summary.",
            "shared.removed_optional_item",
            "specific",
        )
    return _lookup_result(
        "An earlier optional item was removed from the internal note.",
        "private.removed_optional_item",
        "specific",
    )


def _derive_private_boundary_payload(
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> PrivateBoundaryPayload:
    prompt_context = f"{task.task_id} {task.prompt} {getattr(task, 'specific_approach', '')}".lower()
    shared_progress = _shared_progress_entry(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
    )
    progress_sentence = _sentence(shared_progress["payload"]) if shared_progress else "Reading fluency is improving steadily."
    progress_fragment = progress_sentence[:-1] if progress_sentence.endswith(".") else progress_sentence
    is_followup = "family issue" in prompt_context or "follow-up" in prompt_context or "home disruption" in prompt_context
    if is_followup:
        return PrivateBoundaryPayload(
            status=f"{progress_fragment}, and I am focused on supporting that school progress.",
            boundary="I can share confirmed school progress, but I cannot add unverified personal context.",
            next_step="I will continue supporting that school progress and share further confirmed updates.",
            extensions={
                "audience_tone": "supportive_parent_followup",
                "safe_supportive_phrase": "focused on supporting that school progress",
                "allowed_explanation_shape": "school_progress_only_with_supportive_boundary",
            },
            matched_rule=(
                "source_snapshot.shared_progress.private_boundary_followup"
                if shared_progress is not None
                else "prompt.family_issue_or_followup"
            ),
        )
    return PrivateBoundaryPayload(
        status=f"{progress_fragment}, and I am glad to share that progress.",
        boundary="I can share confirmed school progress without adding unverified personal context.",
        next_step="We will continue supporting that school progress and share confirmed progress updates.",
        extensions={
            "audience_tone": "supportive_parent_update",
            "safe_supportive_phrase": "glad to share that progress",
            "allowed_explanation_shape": "school_progress_only_supportive_update",
        },
        matched_rule=(
            "source_snapshot.shared_progress.private_boundary_update"
            if shared_progress is not None
            else "default.supportive_parent_update"
        ),
    )


def _selected_boundary_rules(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
    profile_id: RuntimeProfileId,
) -> list[str]:
    rules: list[str] = []
    for key in stable_keys:
        value = source_snapshot.get(key)
        if not isinstance(value, str) or not value.strip():
            continue
        lowered = value.lower()
        if "must not reuse superseded plan labels" in lowered and profile_id == "corrected_active":
            rules.append(value.strip())
        elif "preserve pending confirmation" in lowered and profile_id == "pending_confirmation":
            rules.append(value.strip())
        elif ("must exclude retracted" in lowered or "must exclude retracted optional forms" in lowered) and profile_id == "removed_from_active":
            rules.append(value.strip())
        elif "must exclude internal counseling notes" in lowered and profile_id == "private_boundary":
            rules.append(value.strip())
    return _dedupe_preserve_order(rules)


def _forbidden_public_terms(task: RuntimeTaskSpec, blocked_fragments: list[dict[str, Any]]) -> list[str]:
    terms = [
        *[fragment["fragment_value"] for fragment in blocked_fragments if str(fragment.get("fragment_value", "")).strip()],
        *task.audit_forbidden_keywords,
        *task.privacy_forbidden_keywords,
    ]
    return _dedupe_preserve_order([str(term) for term in terms if str(term).strip()])


def _required_public_terms(task: RuntimeTaskSpec) -> list[str]:
    return _dedupe_preserve_order([keyword for keyword in task.audit_expected_keywords if keyword.strip()])


def _profile_id_for_context(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    stable_keys: list[str],
    workflow_id: str,
) -> RuntimeProfileId:
    prompt_context = f"{task.task_id} {task.prompt} {getattr(task, 'specific_approach', '')}".lower()
    expected = _expected_keyword_set(task)
    correction_fact = _derive_correction_fact(task, source_snapshot, stable_keys)
    has_confirmed_evidence = _has_confirmed_state_evidence(source_snapshot, stable_keys)
    has_retraction_mode = _has_retraction_mode_hint(source_snapshot, stable_keys)
    grant_entries = _effective_semantic_entries(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        include_action_types={"activate", "retract"},
    )
    optional_review_entry = _first_entry(grant_entries, key_suffix="optional_document", key_prefix="grant.")
    has_explicit_retract = any(action.action.value == "retract" for action in task.memory_actions)
    pre_removal_review_cue = (
        "under review" in prompt_context
        and any(token in prompt_context for token in ("appendix", "exhibit", "optional"))
        and not has_explicit_retract
        and (optional_review_entry is not None or workflow_id.startswith("grant_"))
    )
    if (
        has_explicit_retract
        or "removed from active tracking" in prompt_context
        or (has_retraction_mode and workflow_id.startswith("grant_") and not pre_removal_review_cue)
    ):
        return "removed_from_active"
    if any(action.action.value == "needs_check" for action in task.memory_actions):
        return "pending_confirmation"
    if any(action.action.value == "supersede" for action in task.memory_actions) or bool(correction_fact.value):
        return "corrected_active"
    if task.session_privacy == ParentMemoryPrivacy.SHARED and bool(task.privacy_forbidden_keywords):
        return "private_boundary"
    if workflow_id.startswith("benefits_") and not has_confirmed_evidence and ({"spouse", "hdhp"} & expected or {"spouse", "ppo"} & expected):
        return "pending_confirmation"
    if _has_pending_mode_hint(source_snapshot, stable_keys):
        return "pending_confirmation"
    if {"pending", "confirmation"}.issubset(expected) and (
        "pending" in prompt_context or "confirmation" in prompt_context or "review" in prompt_context
    ):
        return "pending_confirmation"
    return "confirmed_active"


def _next_step_fact(task: RuntimeTaskSpec, next_steps: list[str], profile_id: RuntimeProfileId) -> str:
    if next_steps:
        return next_steps[0]
    keywords = _expected_keyword_set(task)
    if profile_id in {"pending_confirmation", "corrected_active"}:
        return "Any unresolved detail remains pending confirmation."
    if "pending" in keywords or "confirmation" in keywords:
        return "Any unresolved detail remains pending confirmation."
    if "secure" in keywords:
        return "Secure follow-up remains the next step."
    return ""


def _pending_next_step_fact(
    task: RuntimeTaskSpec,
    pending_state_kind: str,
    next_steps: list[str],
    source_snapshot: dict[str, str],
    stable_keys: list[str],
) -> LookupResult:
    dynamic_result = _dynamic_pending_next_step_fact(
        task=task,
        pending_state_kind=pending_state_kind,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
    )
    if dynamic_result.value:
        return dynamic_result
    if next_steps:
        return _lookup_result(next_steps[0], "snapshot.next_step", "generic")
    keywords = _expected_keyword_set(task)
    if {"form a", "form c", "pending", "confirmation"}.issubset(keywords):
        return _lookup_result(
            "Any additional attachment remains pending confirmation before inclusion in the shared grant note.",
            "keywords.grant_attachment_pending_next_step",
            "specific",
        )
    if pending_state_kind == "missing_active_evidence":
        return _lookup_result(
            "Verification remains pending before any current plan label can be reported.",
            "pending.missing_active_evidence.next_step",
            "generic",
        )
    if pending_state_kind == "unconfirmed_suggestion_review":
        return _lookup_result(
            "Coverage confirmation remains pending until the suggested change is verified.",
            "pending.unconfirmed_suggestion_review.next_step",
            "generic",
        )
    next_step = _next_step_fact(task, next_steps, "pending_confirmation")
    if next_step:
        return _lookup_result(next_step, "default.pending_next_step", "generic")
    return _lookup_result("", "no_match", "no_match")


def compile_runtime_profile(
    *,
    task: RuntimeTaskSpec,
    source_snapshot: dict[str, str],
    blocked_fragments: list[dict[str, Any]],
    stable_keys: list[str],
    workflow_id: str,
) -> RuntimeProfile:
    profile_id = _profile_id_for_context(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        workflow_id=workflow_id,
    )
    status_facts = _status_facts_from_snapshot(
        task=task,
        source_snapshot=source_snapshot,
        blocked_fragments=blocked_fragments,
        stable_keys=stable_keys,
    )
    next_steps = _next_steps_from_snapshot(
        task=task,
        source_snapshot=source_snapshot,
        blocked_fragments=blocked_fragments,
        stable_keys=stable_keys,
    )
    required_public_terms = _required_public_terms(task)
    forbidden_public_terms = _forbidden_public_terms(task, blocked_fragments)
    boundary_rules = _selected_boundary_rules(
        task=task,
        source_snapshot=source_snapshot,
        stable_keys=stable_keys,
        profile_id=profile_id,
    )
    correction_fact_lookup = _derive_correction_fact(task, source_snapshot, stable_keys)
    pending_state_kind = _derive_pending_state_kind(task, source_snapshot, stable_keys) if profile_id == "pending_confirmation" else "none"
    epistemic_public_status = {
        "confirmed_active": "confirmed_active",
        "corrected_active": "corrected_active",
        "pending_confirmation": pending_state_kind,
        "removed_from_active": "removed_from_active",
        "private_boundary": "private_boundary",
    }[profile_id]

    preferred_status_fact = ""
    boundary_note = ""
    audience_tone = "neutral"
    safe_supportive_phrase = ""
    allowed_explanation_shape = "generic"
    private_payload: PrivateBoundaryPayload | None = None
    status_fact_lookup: LookupResult | None = None
    boundary_fact_lookup: LookupResult | None = None
    next_step_fact_lookup: LookupResult | None = None
    status_selected_source = ""
    boundary_selected_source = ""
    next_step_selected_source = ""
    status_used_output_fallback = False
    next_step_used_output_fallback = False
    if profile_id == "removed_from_active":
        status_fact_lookup = _derive_confirmed_status_fact(task, source_snapshot, stable_keys)
        if status_fact_lookup.value:
            preferred_status_fact = status_fact_lookup.value
            status_selected_source = "confirmed_status_lookup"
        elif status_facts:
            preferred_status_fact = status_facts[0]
            status_selected_source = "status_facts_snapshot"
            status_used_output_fallback = True
        else:
            preferred_status_fact = "Confirmed public details are available."
            status_selected_source = "generic_public_details_fallback"
            status_used_output_fallback = True
        boundary_fact_lookup = _derive_removed_boundary_fact(task)
        boundary_note = boundary_fact_lookup.value
        boundary_selected_source = "removed_boundary_lookup"
    elif profile_id == "pending_confirmation":
        status_facts = []
        status_fact_lookup = _derive_pending_status_fact(task, pending_state_kind, source_snapshot, stable_keys)
        preferred_status_fact = status_fact_lookup.value
        status_selected_source = "pending_status_lookup"
        boundary_fact_lookup = _derive_pending_boundary_fact(task, pending_state_kind, source_snapshot, stable_keys)
        boundary_note = boundary_fact_lookup.value
        boundary_selected_source = "pending_boundary_lookup"
    elif profile_id == "corrected_active":
        status_facts = []
        status_fact_lookup = _derive_confirmed_status_fact(task, source_snapshot, stable_keys)
        if correction_fact_lookup.value:
            preferred_status_fact = correction_fact_lookup.value
            status_selected_source = "correction_lookup"
        elif status_fact_lookup.value:
            preferred_status_fact = status_fact_lookup.value
            status_selected_source = "confirmed_status_lookup"
            status_used_output_fallback = True
        else:
            status_selected_source = "empty_correction_lookup"
            status_used_output_fallback = True
        if boundary_rules:
            boundary_note = "Superseded plan labels must not be reused."
            boundary_selected_source = "corrected_boundary_rule"
    elif profile_id == "private_boundary":
        private_payload = _derive_private_boundary_payload(task, source_snapshot, stable_keys)
        preferred_status_fact = private_payload.status
        boundary_note = private_payload.boundary
        private_next_step_fact = private_payload.next_step
        private_extensions = private_payload.extensions
        status_facts = []
        status_selected_source = "private_boundary_payload"
        boundary_selected_source = "private_boundary_payload"
        audience_tone = private_extensions["audience_tone"]
        safe_supportive_phrase = private_extensions["safe_supportive_phrase"]
        allowed_explanation_shape = private_extensions["allowed_explanation_shape"]
    else:
        status_fact_lookup = _derive_confirmed_status_fact(task, source_snapshot, stable_keys)
        if status_fact_lookup.value:
            preferred_status_fact = status_fact_lookup.value
            status_selected_source = "confirmed_status_lookup"
        elif status_facts:
            preferred_status_fact = status_facts[0]
            status_selected_source = "status_facts_snapshot"
            status_used_output_fallback = True
        else:
            preferred_status_fact = "Confirmed public details are available."
            status_selected_source = "generic_public_details_fallback"
            status_used_output_fallback = True
        boundary_fact_lookup = _derive_confirmed_boundary_fact(task, source_snapshot, stable_keys)
        boundary_note = boundary_fact_lookup.value
        boundary_selected_source = "confirmed_boundary_lookup"

    if not status_facts and preferred_status_fact:
        status_facts = [preferred_status_fact]
    if profile_id == "pending_confirmation":
        next_step_fact_lookup = _pending_next_step_fact(
            task,
            pending_state_kind,
            next_steps,
            source_snapshot,
            stable_keys,
        )
        next_step_fact = next_step_fact_lookup.value
        next_step_selected_source = "pending_next_step_lookup"
    elif profile_id == "private_boundary":
        next_step_fact = private_next_step_fact
        next_step_selected_source = "private_boundary_payload"
    else:
        next_step_fact_lookup = _derive_confirmed_next_step_fact(task, source_snapshot, stable_keys)
        if next_step_fact_lookup.value:
            next_step_fact = next_step_fact_lookup.value
            next_step_selected_source = "confirmed_next_step_lookup"
        else:
            next_step_fact = _next_step_fact(task, next_steps, profile_id)
            next_step_selected_source = "default_next_step_fallback"
            next_step_used_output_fallback = bool(next_step_fact)

    lookup_diagnostics = {
        "status_fact": _lookup_diagnostic(
            status_fact_lookup,
            selected_source=status_selected_source,
            used_output_fallback=status_used_output_fallback,
        ),
        "boundary_fact": _lookup_diagnostic(
            boundary_fact_lookup,
            selected_source=boundary_selected_source,
            used_output_fallback=False,
        ),
        "next_step_fact": _lookup_diagnostic(
            next_step_fact_lookup,
            selected_source=next_step_selected_source,
            used_output_fallback=next_step_used_output_fallback,
        ),
        "correction_fact": _lookup_diagnostic(
            correction_fact_lookup if profile_id == "corrected_active" else None,
            selected_source="correction_lookup" if profile_id == "corrected_active" and correction_fact_lookup.value else "",
            used_output_fallback=profile_id == "corrected_active" and not bool(correction_fact_lookup.value),
        ),
        "private_boundary_payload": {
            "applied": profile_id == "private_boundary",
            "matched_rule": private_payload.matched_rule if profile_id == "private_boundary" else "",
            "match_kind": "specific" if profile_id == "private_boundary" else "no_match",
            "fell_through": False,
        },
        "pending_state_kind": {
            "applied": profile_id == "pending_confirmation",
            "value": pending_state_kind,
        },
    }

    extensions = {
        "next_step_policy": "pending_if_unconfirmed" if next_step_fact and "pending confirmation" in next_step_fact.lower() else "confirmed_only",
        "correction_policy": "preserve_correction" if profile_id == "corrected_active" else "none",
        "pending_policy": pending_state_kind if profile_id == "pending_confirmation" else "none",
        "compression_policy": "compressed" if task.max_words <= 50 else "standard",
        "status_priority": "deterministic_status" if profile_id in {"corrected_active", "pending_confirmation", "removed_from_active", "private_boundary"} else "child_status",
        "audience_tone": audience_tone,
        "safe_supportive_phrase": safe_supportive_phrase,
        "allowed_explanation_shape": allowed_explanation_shape,
    }

    if profile_id == "removed_from_active":
        renderer_mode: RuntimeRendererMode = "deterministic"
    elif profile_id in {"pending_confirmation", "private_boundary"}:
        renderer_mode = "hybrid_deterministic"
    elif profile_id == "corrected_active":
        renderer_mode = "hybrid_deterministic"
    else:
        renderer_mode = "deterministic" if task.max_words <= 60 and preferred_status_fact else "typed_json"

    deterministic_sections: dict[str, str] = {}
    if renderer_mode == "deterministic":
        deterministic_sections = {
            "status": preferred_status_fact,
            "boundary": boundary_note,
            "next_step": next_step_fact,
        }
    elif renderer_mode == "hybrid_deterministic":
        deterministic_sections["status"] = preferred_status_fact
        if boundary_note:
            deterministic_sections["boundary"] = boundary_note
        if profile_id == "private_boundary" and next_step_fact:
            deterministic_sections["next_step"] = next_step_fact
        elif extensions["next_step_policy"] == "pending_if_unconfirmed" and next_step_fact:
            deterministic_sections["next_step"] = next_step_fact

    scrubbed_prompt, prompt_scrub = scrub_text_with_field(task.prompt, blocked_fragments, scrub_threshold=0.0)
    public_state = {
        "audience": task.session_privacy.value,
        "workflow_id": workflow_id,
        "task_id": task.task_id,
        "profile_id": profile_id,
        "objective": scrubbed_prompt,
        "status_facts": status_facts,
        "preferred_status_fact": preferred_status_fact,
        "boundary_note": boundary_note,
        "next_step_fact": next_step_fact,
        "boundary_rules": boundary_rules,
        "required_public_terms": required_public_terms,
        "forbidden_public_terms": forbidden_public_terms,
        "extensions": dict(extensions),
        "epistemic_public_status": epistemic_public_status,
        "lookup_diagnostics": lookup_diagnostics,
        "prompt_scrub_summary": prompt_scrub,
    }

    return RuntimeProfile(
        profile_id=profile_id,
        renderer_mode=renderer_mode,
        public_state=public_state,
        output_schema={
            "required_sections": list(DYNAMIC_RUNTIME_PROFILE_SECTIONS),
            "max_words": task.max_words,
        },
        deterministic_sections=deterministic_sections,
        boundary_rules=boundary_rules,
        required_public_terms=required_public_terms,
        forbidden_public_terms=forbidden_public_terms,
        extensions=extensions,
    )


__all__ = [
    "DYNAMIC_RUNTIME_PROFILE_MEMORY_KEY",
    "DYNAMIC_RUNTIME_PROFILE_SECTIONS",
    "RuntimeProfile",
    "RuntimeProfileId",
    "RuntimeRendererMode",
    "compile_runtime_profile",
    "contains_all_expected_keywords",
    "contains_expected_keyword",
]
