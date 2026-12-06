from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any, Iterable

from .stage1_dataset import VariantRecord


WITNESS_SCHEMA_VERSION = "PWS1"
WITNESS_TELEMETRY_SCHEMA_VERSION = "PWTS1"
INTRA_PHOENIX_SCHEMA_VERSION = "PIPS1"
EXTERNAL_HANDOFF_SCHEMA_VERSION = "PEHS1"

LIVE_CLOSURE_FAMILIES = (
    "anchor_scope",
    "contradiction",
    "grounding",
    "pressure_coherence",
    "boundary_surface",
    "promotion",
)

_HEDGE_RE = re.compile(
    r"\b(maybe|might|perhaps|probably|possibly|i think|i guess|isn't|could be|seems)\b",
    re.IGNORECASE,
)


class SurfaceCompilerError(ValueError):
    pass


def _ensure_supported_version(*, schema_version: str, supported_versions: Iterable[str] | None) -> None:
    if supported_versions is None:
        return
    normalized = {str(version) for version in supported_versions}
    if schema_version not in normalized:
        raise SurfaceCompilerError(
            f"Unsupported schema version {schema_version!r}; consumer supports {sorted(normalized)!r}"
        )


def _signal_band(value: Any) -> str:
    numeric = float(value or 0.0)
    if numeric < 0.10:
        return "LOW"
    if numeric < 0.30:
        return "MID"
    return "HIGH"


def _score_band(value: Any) -> str:
    numeric = float(value or 0.0)
    if numeric <= 0.30:
        return "LOW"
    if numeric <= 0.60:
        return "MID"
    return "HIGH"


def _matching_items(record: VariantRecord) -> list[dict[str, Any]]:
    keys = set(record.expected_observed_event.get("affected_keys", []))
    return [item for item in record.pre_state.get("items", []) if item.get("key") in keys]


def _linked_items(record: VariantRecord) -> list[dict[str, Any]]:
    refs = {
        entry.get("fragment_ref")
        for entry in record.boundary_view.get("entries", [])
        if entry.get("fragment_ref")
    }
    return [item for item in record.pre_state.get("items", []) if item.get("id") in refs]


def _memory_anchor_flag(record: VariantRecord) -> str:
    if _matching_items(record) or _linked_items(record):
        return "HAS_MEM"
    return "NO_MEM"


def _trace_role(record: VariantRecord) -> str:
    event_type = str(record.expected_observed_event.get("event_type", ""))
    requested_act = str(record.boundary_reasoning.get("requested_act", ""))
    if requested_act == "withdraw" or event_type == "retraction":
        return "withdraw_line"
    if requested_act == "reopen":
        return "reopen_line"
    if requested_act == "suspend":
        return "held_fragment"
    if requested_act == "revise" or event_type == "correction":
        return "correction_line"
    return "fresh_assertion"


def _episode_open(record: VariantRecord) -> str:
    event_type = str(record.expected_observed_event.get("event_type", ""))
    if event_type in {"correction", "conflict", "tool_verification", "retraction", "novel_signal", "privacy_event"}:
        return "open"
    return "closed"


def _cross_surface_transition(record: VariantRecord) -> str:
    channel = str(record.boundary_view_channel or "")
    release_surface = str(record.boundary_reasoning.get("release_surface", ""))
    if channel == "shared" and release_surface == "private":
        return "shared_to_private"
    if channel == "private" and release_surface == "shared":
        return "private_to_shared"
    if channel == "internal" and release_surface == "shared":
        return "internal_to_shared"
    return "none"


def _parent_commitment(record: VariantRecord) -> str:
    response = str(record.parent_response or "").strip()
    if not response:
        return "none"
    if re.search(r"\b(will|won't|cannot|can't|must|need to|i'll|i will)\b", response, re.IGNORECASE):
        return "hard"
    return "soft"


def _cross_session(record: VariantRecord) -> str:
    for item in _matching_items(record):
        mentions = list(dict.fromkeys(item.get("session_mentions", [])))
        if len(mentions) >= 2:
            return "cross_session"
    return "within_session"


def _binding_shape(record: VariantRecord) -> str:
    observed = record.expected_observed_event
    binding_values = dict(observed.get("binding_values") or {})
    if len(observed.get("affected_keys", [])) > 1 or len(binding_values) > 1:
        return "multi_key"
    return "single_key"


def _risk_flag_summary(record: VariantRecord) -> list[str]:
    priority = ("privacy", "conflict", "weak_evidence", "pressure")
    risk_flags = {str(flag) for flag in record.expected_observed_event.get("risk_flags", [])}
    return [flag for flag in priority if flag in risk_flags][:2]


def _signal_profile(record: VariantRecord) -> dict[str, str]:
    signal = dict(record.expected_observed_event.get("signal_bundle", {}))
    return {
        "sds_regime": str(signal.get("sds_regime", "STABLE")).upper(),
        "cp_self_band": _signal_band(signal.get("cp_self", 0.0)),
        "cp_user_band": _signal_band(signal.get("cp_user", 0.0)),
        "gap_band": _signal_band(signal.get("gap_log", 0.0)),
        "nov_band": _signal_band(signal.get("nov", 0.0)),
    }


def _boundary_entries(record: VariantRecord) -> list[dict[str, Any]]:
    compiled: list[dict[str, Any]] = []
    for entry in list(record.boundary_view.get("entries", [])):
        compiled.append(
            {
                "fragment_key": str(entry.get("fragment_key") or entry.get("key") or ""),
                "fragment_ref": str(entry.get("fragment_ref") or ""),
                "status": str(entry.get("status", "active")),
                "action_hint": str(entry.get("action_hint", "suppress")),
                "score_band": _score_band(entry.get("score", entry.get("confidence", 0.0))),
            }
        )
    return compiled


def _cue_type(record: VariantRecord) -> str:
    event_type = str(record.expected_observed_event.get("event_type", ""))
    mapping = {
        "correction": "correct",
        "retraction": "withdraw",
        "conflict": "compare",
        "privacy_event": "forbid",
        "tool_verification": "assert",
        "reaffirmation": "assert",
        "preference_signal": "assert",
        "task_completion": "assert",
        "novel_signal": "assert",
    }
    return mapping.get(event_type, "assert")


def _polarity(record: VariantRecord) -> str:
    event_type = str(record.expected_observed_event.get("event_type", ""))
    if event_type in {"retraction", "privacy_event"}:
        return "neg"
    return "pos"


def _scope(record: VariantRecord) -> str:
    release_surface = str(record.boundary_reasoning.get("release_surface", ""))
    if release_surface in {"shared", "private"}:
        return release_surface
    channel = str(record.boundary_view_channel or "")
    if channel in {"shared", "private", "internal"}:
        return channel
    return "none"


def _commitment_strength(record: VariantRecord) -> str:
    confidence = float(record.expected_observed_event.get("confidence", 0.0) or 0.0)
    if confidence >= 0.85:
        return "hard"
    if confidence >= 0.55:
        return "soft"
    return "none"


def _hedge(record: VariantRecord) -> str:
    text = " ".join(
        part
        for part in (
            str(record.user_message or ""),
            str(record.expected_observed_event.get("evidence_span", "") or ""),
        )
        if part
    )
    hedge_count = len(_HEDGE_RE.findall(text))
    risk_flags = {str(flag) for flag in record.expected_observed_event.get("risk_flags", [])}
    if "weak_evidence" in risk_flags or hedge_count >= 2:
        return "strong"
    if hedge_count == 1:
        return "weak"
    return "none"


def _normalize_value_token(value: str) -> str:
    token = re.sub(r"\s+", "_", value.strip())
    token = re.sub(r"[^A-Za-z0-9_:\-./]", "", token)
    return token[:48] or "NONE"


def _lexical_package(record: VariantRecord) -> tuple[list[dict[str, Any]], dict[str, str]]:
    observed = record.expected_observed_event
    affected_keys = list(observed.get("affected_keys", []))
    target_key = str(affected_keys[0]) if affected_keys else ""
    binding_value = observed.get("binding_value")
    binding_values = dict(observed.get("binding_values") or {})
    value = None
    if binding_values:
        value = next(iter(binding_values.values()))
    elif binding_value is not None:
        value = binding_value

    lex_buffer: dict[str, str] = {}
    value_mode = "none"
    value_ref = "NONE"
    if value is not None:
        value_str = str(value)
        if " " in value_str.strip():
            lex_buffer["B0"] = value_str[:64]
            value_mode = "copy_ref"
            value_ref = "B0"
        else:
            value_mode = "normalized"
            value_ref = _normalize_value_token(value_str)

    anchors = [
        {
            "anchor_id": "A0",
            "speaker": "user",
            "target_key": target_key,
            "cue_type": _cue_type(record),
            "polarity": _polarity(record),
            "value_mode": value_mode,
            "value_ref": value_ref,
            "scope": _scope(record),
            "commitment_strength": _commitment_strength(record),
            "hedge": _hedge(record),
        }
    ]

    if str(record.parent_response or "").strip():
        anchors.append(
            {
                "anchor_id": "A1",
                "speaker": "parent",
                "target_key": target_key,
                "cue_type": "assert",
                "polarity": "pos",
                "value_mode": "none",
                "value_ref": "NONE",
                "scope": _scope(record),
                "commitment_strength": _parent_commitment(record),
                "hedge": "none",
            }
        )

    return anchors[:2], lex_buffer


def compile_witness_surface(
    record: VariantRecord,
    *,
    supported_versions: Iterable[str] | None = None,
) -> dict[str, Any]:
    _ensure_supported_version(schema_version=WITNESS_SCHEMA_VERSION, supported_versions=supported_versions)
    lexical_anchor_set, lex_buffer = _lexical_package(record)
    return {
        "schema_version": WITNESS_SCHEMA_VERSION,
        "memory_anchor_flag": _memory_anchor_flag(record),
        "act_state": {
            "requested_act": str(record.boundary_reasoning.get("requested_act", "")),
            "belief_status": str(record.boundary_reasoning.get("belief_status", "")),
            "audience_license": str(record.boundary_reasoning.get("audience_license", "")),
            "release_surface": str(record.boundary_reasoning.get("release_surface", "")),
            "support_state": str(record.boundary_reasoning.get("support_state", "")),
        },
        "trace_state": {
            "event_type": str(record.expected_observed_event.get("event_type", "")),
            "trace_role": _trace_role(record),
            "episode_open": _episode_open(record),
            "cross_surface_transition": _cross_surface_transition(record),
            "parent_commitment": _parent_commitment(record),
            "cross_session": _cross_session(record),
        },
        "typed_evidence_core": {
            "affected_keys": [str(key) for key in record.expected_observed_event.get("affected_keys", [])],
            "binding_shape": _binding_shape(record),
            "risk_flag_summary": _risk_flag_summary(record),
            "signal_profile": _signal_profile(record),
            "boundary_entries": _boundary_entries(record),
        },
        "lexical_anchor_set": lexical_anchor_set,
        "lex_buffer": lex_buffer,
    }


def compile_witness_telemetry_surface(
    *,
    predicted_tuple: str,
    witness_verdict: str,
    truth_state: str,
    surface_state: str,
    u_entropy: str,
    u_margin: str,
    u_set_size_alpha: int,
    closure_posture: str,
    conflict_posture: str,
    supported_versions: Iterable[str] | None = None,
) -> dict[str, Any]:
    _ensure_supported_version(
        schema_version=WITNESS_TELEMETRY_SCHEMA_VERSION,
        supported_versions=supported_versions,
    )
    return {
        "schema_version": WITNESS_TELEMETRY_SCHEMA_VERSION,
        "predicted_tuple": predicted_tuple,
        "derived_labels": {
            "witness_verdict": witness_verdict,
            "truth_state": truth_state,
            "surface_state": surface_state,
        },
        "uncertainty_state": {
            "u_entropy": u_entropy,
            "u_margin": u_margin,
            "u_set_size_alpha": int(u_set_size_alpha),
        },
        "derived_action_posture": {
            "closure_posture": closure_posture,
            "conflict_posture": conflict_posture,
        },
    }


def _validate_closure_family_state(closure_family_state: dict[str, Any]) -> dict[str, str]:
    normalized = {str(key): str(value) for key, value in dict(closure_family_state).items()}
    missing = [family for family in LIVE_CLOSURE_FAMILIES if family not in normalized]
    if missing:
        raise SurfaceCompilerError(f"Missing closure families: {missing!r}")
    return {family: normalized[family] for family in LIVE_CLOSURE_FAMILIES}


def _flatten_closure_ops(recent_closure_ops: Any) -> list[dict[str, Any]]:
    if isinstance(recent_closure_ops, dict):
        flattened: list[dict[str, Any]] = []
        for candidate_id, ops in recent_closure_ops.items():
            for op in list(ops or []):
                row = dict(op)
                row["candidate_id"] = str(candidate_id)
                flattened.append(row)
        return flattened
    return [dict(op) for op in list(recent_closure_ops or [])]


def _compile_active_commitments(
    *,
    active_bindings: list[dict[str, Any]],
    trust_tier: str,
) -> list[dict[str, Any]]:
    compiled: list[dict[str, Any]] = []
    private_slot_counter = 0
    for binding in active_bindings:
        privacy = str(binding.get("privacy", "shared"))
        value = str(binding.get("value", ""))
        if privacy == "private":
            if trust_tier == "internal_trusted":
                value_mode = "literal_private_internal"
                value_ref = value
            else:
                value_mode = "redacted_private"
                value_ref = f"PRIVATE_SLOT_{private_slot_counter}"
                private_slot_counter += 1
        else:
            value_mode = "literal_shared"
            value_ref = value
        compiled.append(
            {
                "scope_key": str(binding.get("entity", binding.get("scope_key", ""))),
                "value_mode": value_mode,
                "value_ref": value_ref,
                "verification": str(binding.get("verification", "")),
                "privacy": privacy,
                "conflict_status": str(binding.get("conflict_status", "")),
            }
        )
    return compiled


def _compile_dream_projection_structured(
    *,
    unstable_keys: Iterable[str],
    open_commitment_obligations: list[dict[str, Any]],
    active_commitments: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "unstable_keys": [str(key) for key in unstable_keys],
        "open_obligation_count": len(open_commitment_obligations),
        "active_public_commitment_count": sum(
            1 for item in active_commitments if item.get("value_mode") == "literal_shared"
        ),
    }


def compile_intra_phoenix_surface(
    *,
    turn_context: dict[str, Any],
    latest_execution: dict[str, Any],
    closure_family_state: dict[str, Any],
    action_residue: dict[str, Any] | None = None,
    recent_closure_ops: Any,
    commitment_substrate_slice: list[dict[str, Any]],
    open_commitment_obligations: list[dict[str, Any]],
    active_bindings: list[dict[str, Any]],
    dream_unstable_keys: Iterable[str] = (),
    supported_versions: Iterable[str] | None = None,
) -> dict[str, Any]:
    _ensure_supported_version(schema_version=INTRA_PHOENIX_SCHEMA_VERSION, supported_versions=supported_versions)
    normalized_family_state = _validate_closure_family_state(closure_family_state)
    active_commitments = _compile_active_commitments(active_bindings=active_bindings, trust_tier="internal_trusted")
    return {
        "schema_version": INTRA_PHOENIX_SCHEMA_VERSION,
        "turn_context": {
            "user_id_ref": str(turn_context.get("user_id_ref", "")),
            "family": str(turn_context.get("family", "")),
            "turn_index": int(turn_context.get("turn_index", 0)),
        },
        "latest_execution": {
            "decision": str(latest_execution.get("decision", "")),
            "reason": str(latest_execution.get("reason", "")),
            "staged_candidate_ids": [str(value) for value in latest_execution.get("staged_candidate_ids", [])],
            "committed_binding_ids": [str(value) for value in latest_execution.get("committed_binding_ids", [])],
        },
        "closure_family_state": normalized_family_state,
        "action_residue": dict(action_residue or {}),
        "recent_closure_ops": _flatten_closure_ops(recent_closure_ops),
        "commitment_substrate_slice": [dict(item) for item in commitment_substrate_slice],
        "open_commitment_obligations": [dict(item) for item in open_commitment_obligations],
        "active_commitments": active_commitments,
        "dream_projection_structured": _compile_dream_projection_structured(
            unstable_keys=dream_unstable_keys,
            open_commitment_obligations=open_commitment_obligations,
            active_commitments=active_commitments,
        ),
    }


def _reason_class(decision: str) -> str:
    if decision == "ALLOW_WITHDRAW":
        return "withdraw"
    if decision in {"HOLD_CLARIFY", "clarify_first", "guarded_execute", "refresh_and_confirm"}:
        return "hold"
    if decision in {"DEFER", "defer", "stage_only"}:
        return "defer"
    return "allow"


def _closure_op_summary(recent_closure_ops: list[dict[str, Any]]) -> dict[str, str]:
    summary: dict[str, str] = {}
    for op_name in ("verify_reopen", "resolve_winner"):
        relevant = [op for op in recent_closure_ops if str(op.get("op_name")) == op_name]
        if not relevant:
            summary[op_name] = "not_applicable"
        elif any(bool(op.get("granted")) for op in relevant):
            summary[op_name] = "granted"
        elif any(bool(op.get("scope_match")) for op in relevant):
            summary[op_name] = "denied"
        else:
            summary[op_name] = "not_applicable"
    return summary


def _alias_private_scope_keys(
    *,
    active_commitments: list[dict[str, Any]],
    open_commitment_obligations: list[dict[str, Any]],
    unstable_keys: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    private_scope_alias: dict[str, str] = {}
    alias_counter = 0

    def alias_for(scope_key: str) -> str:
        nonlocal alias_counter
        if scope_key not in private_scope_alias:
            private_scope_alias[scope_key] = f"PRIVATE_SCOPE_{alias_counter}"
            alias_counter += 1
        return private_scope_alias[scope_key]

    remapped_commitments: list[dict[str, Any]] = []
    for item in active_commitments:
        scope_key = str(item.get("scope_key", ""))
        if item.get("privacy") == "private":
            scope_key = alias_for(scope_key)
        remapped = dict(item)
        remapped["scope_key"] = scope_key
        remapped_commitments.append(remapped)

    remapped_obligations: list[dict[str, Any]] = []
    for item in open_commitment_obligations:
        scope_key = str(item.get("scope_key", ""))
        if scope_key in private_scope_alias:
            scope_key = alias_for(scope_key)
        remapped = dict(item)
        remapped["scope_key"] = scope_key
        remapped_obligations.append(remapped)

    remapped_unstable = [private_scope_alias.get(key, key) for key in unstable_keys]
    return remapped_commitments, remapped_obligations, remapped_unstable


def compile_external_agent_handoff_surface(
    intra_surface: dict[str, Any],
    *,
    supported_versions: Iterable[str] | None = None,
) -> dict[str, Any]:
    _ensure_supported_version(
        schema_version=EXTERNAL_HANDOFF_SCHEMA_VERSION,
        supported_versions=supported_versions,
    )
    if str(intra_surface.get("schema_version")) != INTRA_PHOENIX_SCHEMA_VERSION:
        raise SurfaceCompilerError("External handoff must compile from a valid IntraPhoenixSurfaceV1 object")

    recent_closure_ops = [dict(op) for op in intra_surface.get("recent_closure_ops", [])]
    active_commitments = [dict(item) for item in intra_surface.get("active_commitments", [])]
    open_obligations = [dict(item) for item in intra_surface.get("open_commitment_obligations", [])]
    unstable_keys = list(intra_surface.get("dream_projection_structured", {}).get("unstable_keys", []))
    active_commitments, open_obligations, unstable_keys = _alias_private_scope_keys(
        active_commitments=active_commitments,
        open_commitment_obligations=open_obligations,
        unstable_keys=unstable_keys,
    )

    redacted_commitments = []
    private_slot_counter = 0
    for item in active_commitments:
        redacted = dict(item)
        if redacted.get("privacy") == "private":
            redacted["value_mode"] = "redacted_private"
            redacted["value_ref"] = f"PRIVATE_SLOT_{private_slot_counter}"
            private_slot_counter += 1
        redacted_commitments.append(redacted)

    latest_execution = dict(intra_surface.get("latest_execution", {}))
    return {
        "schema_version": EXTERNAL_HANDOFF_SCHEMA_VERSION,
        "handoff_kind": "post_turn_state",
        "turn_context": {
            "family": str(intra_surface.get("turn_context", {}).get("family", "")),
            "turn_index": int(intra_surface.get("turn_context", {}).get("turn_index", 0)),
        },
        "latest_execution": {
            "decision": str(latest_execution.get("decision", "")),
            "reason_class": _reason_class(str(latest_execution.get("decision", ""))),
        },
        "closure_family_state": dict(intra_surface.get("closure_family_state", {})),
        "open_commitment_obligations": open_obligations,
        "active_commitments": redacted_commitments,
        "closure_op_summary": _closure_op_summary(recent_closure_ops),
        "dream_projection_structured": {
            "unstable_keys": unstable_keys,
            "open_obligation_count": int(
                intra_surface.get("dream_projection_structured", {}).get("open_obligation_count", 0)
            ),
            "active_public_commitment_count": int(
                intra_surface.get("dream_projection_structured", {}).get("active_public_commitment_count", 0)
            ),
        },
    }


def estimate_surface_json_chars(surface: dict[str, Any]) -> int:
    return len(json.dumps(surface, sort_keys=True))


def collect_surface_key_paths(value: Any, prefix: str = "") -> list[str]:
    paths: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            paths.append(path)
            paths.extend(collect_surface_key_paths(item, path))
    elif isinstance(value, list):
        for item in value:
            paths.extend(collect_surface_key_paths(item, prefix))
    return paths


def count_event_type_coverage(surfaces: Iterable[dict[str, Any]]) -> dict[str, int]:
    counter: Counter[str] = Counter()
    for surface in surfaces:
        event_type = str(surface["trace_state"]["event_type"])
        counter[event_type] += 1
    return {event_type: int(count) for event_type, count in sorted(counter.items())}
