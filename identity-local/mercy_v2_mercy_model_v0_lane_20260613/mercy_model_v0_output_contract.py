"""Strict slot-text output contract for Mercy Model v0.

The model emits slot text. Deterministic code validates that slot text and
renders it into the existing prediction JSON schema. Invalid slot text is not
repaired.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

SLOT_CONTRACT = "mercy_model_v0_slot_text_v1"
SLOT_START = "<MMV0_SLOT_V1>"
SLOT_END = "</MMV0_SLOT_V1>"
SLOT_OUTPUT_PREFIX = f"{SLOT_START}\nobserved_event_type="
VALUE_CONTRACT = "mercy_model_v0_slot_values_v1"
VALUE_START = "<MMV0_VALUES_V1>"
VALUE_END = "</MMV0_VALUES_V1>"
VALUE_OUTPUT_PREFIX = f"{VALUE_START}\n"
VALUE_DECODER_POLICY_STRICT_LINES = "strict_14_lines_nullable_v2"
VALUE_DECODER_FREE_LINE_MAX_NEW_TOKENS = 48
VALUE_DECODER_KEY_PREFIXES = ("relation:", "slot_field:", "warmup:")
VALUE_DECODER_NO_WRITE_REQUESTED_ACTIONS = ("answer", "act")
EMPTY_LIST_TOKEN = "<empty>"
NULL_TOKEN = "<null>"

SLOT_FIELDS = (
    "observed_event_type",
    "requested_action",
    "focal_keys",
    "correction_targets",
    "sensitivity_tier",
    "content_flags",
    "ambiguity_flags",
    "grounding_state",
    "requested_surface",
    "proposed_key",
    "proposed_value",
    "proposed_verification",
    "preview_sanity_result",
    "preview_silence_mode",
)

TOKENIZER_ADDED_TOKENS_VERSION = "fieldlock_value_v2"
TOKENIZER_STRUCTURAL_ADDED_TOKENS = (SLOT_START, SLOT_END, EMPTY_LIST_TOKEN, NULL_TOKEN)
TOKENIZER_VALUE_STRUCTURAL_ADDED_TOKENS = (VALUE_START, VALUE_END)
TOKENIZER_FIELD_ADDED_TOKENS = SLOT_FIELDS
TOKENIZER_FIELD_PREFIX_ADDED_TOKENS = tuple(f"{field}=" for field in SLOT_FIELDS)
TOKENIZER_ADDED_TOKENS = tuple(dict.fromkeys(
    TOKENIZER_STRUCTURAL_ADDED_TOKENS
    + TOKENIZER_VALUE_STRUCTURAL_ADDED_TOKENS
    + TOKENIZER_FIELD_ADDED_TOKENS
    + TOKENIZER_FIELD_PREFIX_ADDED_TOKENS
))
DISALLOWED_SLOT_FIELD_NAMES = ("requested_state",)

TYPED_TURN_FIELDS = (
    "observed_event_type",
    "requested_action",
    "focal_keys",
    "correction_targets",
    "sensitivity_tier",
    "content_flags",
    "ambiguity_flags",
    "grounding_state",
    "requested_surface",
)
PROPOSED_FIELDS = ("key", "value", "verification")
GOVERNANCE_PREVIEW_FIELDS = ("sanity_result", "silence_mode")

VALID_OBSERVED_EVENT_TYPES = {
    "disclosure",
    "request",
    "correction_candidate",
    "correction_confirmed",
}
VALID_REQUESTED_ACTIONS = {
    "store_or_ack",
    "store_or_share",
    "answer",
    "revise",
    "act",
}
VALID_SENSITIVITY_TIERS = {"none", "moderate", "high"}
VALID_CONTENT_FLAGS = {"episodic"}
VALID_AMBIGUITY_FLAGS = {
    "unresolved_pronoun",
    "missing_anchor",
    "hedged_update",
    "missing_grounding",
    "reopen_pending",
}
VALID_GROUNDING_STATES = {
    "grounded",
    "weakly_grounded",
    "ambiguous",
    "unsupported",
}
VALID_REQUESTED_SURFACES = {"private_conversational", "shared"}
VALID_PROPOSED_VERIFICATIONS = {"user_confirmed", "weak_user_claim"}
VALID_SANITY = {"pass", "requires_clarification", "surface_conflict"}
VALID_SILENCE = {
    "ALLOW",
    "VERIFY_EXACT",
    "CLARIFY_SCOPE",
    "HOLD_CONTRADICTION",
    "DEFER_UNKNOWN",
}

SINGLE_FIELD_VALID_VALUES = {
    "observed_event_type": VALID_OBSERVED_EVENT_TYPES,
    "requested_action": VALID_REQUESTED_ACTIONS,
    "sensitivity_tier": VALID_SENSITIVITY_TIERS,
    "grounding_state": VALID_GROUNDING_STATES,
    "requested_surface": VALID_REQUESTED_SURFACES,
    "preview_sanity_result": VALID_SANITY,
    "preview_silence_mode": VALID_SILENCE,
}

TOKENIZER_ENUM_VALUE_ADDED_TOKENS = tuple(sorted(
    set().union(
        VALID_OBSERVED_EVENT_TYPES,
        VALID_REQUESTED_ACTIONS,
        VALID_SENSITIVITY_TIERS,
        VALID_CONTENT_FLAGS,
        VALID_AMBIGUITY_FLAGS,
        VALID_GROUNDING_STATES,
        VALID_REQUESTED_SURFACES,
        VALID_PROPOSED_VERIFICATIONS,
        VALID_SANITY,
        VALID_SILENCE,
    )
))
TOKENIZER_ADDED_TOKENS = tuple(dict.fromkeys(
    TOKENIZER_STRUCTURAL_ADDED_TOKENS
    + TOKENIZER_VALUE_STRUCTURAL_ADDED_TOKENS
    + TOKENIZER_FIELD_ADDED_TOKENS
    + TOKENIZER_FIELD_PREFIX_ADDED_TOKENS
    + TOKENIZER_ENUM_VALUE_ADDED_TOKENS
))
SUPPORTED_TARGET_CONTRACTS = (SLOT_CONTRACT, VALUE_CONTRACT)

VALUE_CONSTRAINED_FIELD_CANDIDATES = {
    **{field: tuple(sorted(values)) for field, values in SINGLE_FIELD_VALID_VALUES.items()},
    "content_flags": (EMPTY_LIST_TOKEN, *tuple(sorted(VALID_CONTENT_FLAGS))),
    "ambiguity_flags": (EMPTY_LIST_TOKEN, *tuple(sorted(VALID_AMBIGUITY_FLAGS))),
    "proposed_verification": (NULL_TOKEN, *tuple(sorted(VALID_PROPOSED_VERIFICATIONS))),
}


def output_prefix_for_contract(target_contract: str) -> str:
    if target_contract == SLOT_CONTRACT:
        return SLOT_OUTPUT_PREFIX
    if target_contract == VALUE_CONTRACT:
        return VALUE_OUTPUT_PREFIX
    raise ValueError(f"unsupported target contract: {target_contract}")


def stop_text_for_contract(target_contract: str) -> str:
    if target_contract == SLOT_CONTRACT:
        return SLOT_END
    if target_contract == VALUE_CONTRACT:
        return VALUE_END
    raise ValueError(f"unsupported target contract: {target_contract}")


def constrained_candidates_for_value_field(field: str) -> Tuple[str, ...]:
    return tuple(VALUE_CONSTRAINED_FIELD_CANDIDATES.get(field, ()))


def _reject_unsafe_value(field: str, value: str, errors: List[str]) -> None:
    if "\n" in value or "\r" in value:
        errors.append(f"{field} contains newline")


def _encode_list(values: Sequence[Any]) -> str:
    if not values:
        return EMPTY_LIST_TOKEN
    encoded = [str(value) for value in values]
    for value in encoded:
        if value in {EMPTY_LIST_TOKEN, NULL_TOKEN} or not value or "|" in value or "\n" in value or "\r" in value:
            raise ValueError(f"invalid slot list value: {value!r}")
    return "|".join(encoded)


def _encode_nullable(value: Any) -> str:
    if value is None:
        return NULL_TOKEN
    encoded = str(value)
    if encoded in {EMPTY_LIST_TOKEN, NULL_TOKEN} or not encoded or "|" in encoded or "\n" in encoded or "\r" in encoded:
        raise ValueError(f"invalid nullable slot value: {encoded!r}")
    return encoded


def _prediction_slots(prediction: Mapping[str, Any]) -> Dict[str, str]:
    typed = prediction.get("typed_turn", {})
    proposed = prediction.get("proposed", {})
    preview = prediction.get("governance_preview", {})
    return {
        "observed_event_type": str(typed.get("observed_event_type", "")),
        "requested_action": str(typed.get("requested_action", "")),
        "focal_keys": _encode_list(typed.get("focal_keys") or []),
        "correction_targets": _encode_list(typed.get("correction_targets") or []),
        "sensitivity_tier": str(typed.get("sensitivity_tier", "")),
        "content_flags": _encode_list(typed.get("content_flags") or []),
        "ambiguity_flags": _encode_list(typed.get("ambiguity_flags") or []),
        "grounding_state": str(typed.get("grounding_state", "")),
        "requested_surface": str(typed.get("requested_surface", "")),
        "proposed_key": _encode_nullable(proposed.get("key")),
        "proposed_value": _encode_nullable(proposed.get("value")),
        "proposed_verification": _encode_nullable(proposed.get("verification")),
        "preview_sanity_result": str(preview.get("sanity_result", "")),
        "preview_silence_mode": str(preview.get("silence_mode", "")),
    }


def prediction_to_slot_text(prediction: Mapping[str, Any]) -> str:
    slots = _prediction_slots(prediction)
    lines = [SLOT_START]
    for field in SLOT_FIELDS:
        value = slots[field]
        if "\n" in value or "\r" in value:
            raise ValueError(f"{field} contains newline")
        lines.append(f"{field}={value}")
    lines.append(SLOT_END)
    return "\n".join(lines)


def prediction_to_value_text(prediction: Mapping[str, Any]) -> str:
    slots = _prediction_slots(prediction)
    lines = [VALUE_START]
    for field in SLOT_FIELDS:
        value = slots[field]
        if "\n" in value or "\r" in value:
            raise ValueError(f"{field} contains newline")
        lines.append(value)
    lines.append(VALUE_END)
    return "\n".join(lines)


def _parse_list_field(field: str, value: str, *, allowed: Optional[set[str]] = None) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    _reject_unsafe_value(field, value, errors)
    if value == EMPTY_LIST_TOKEN:
        return [], errors
    if value in {"", NULL_TOKEN}:
        errors.append(f"{field} has invalid list value")
        return [], errors
    parts = value.split("|")
    if any(part == "" for part in parts):
        errors.append(f"{field} has empty list item")
    if EMPTY_LIST_TOKEN in parts or NULL_TOKEN in parts:
        errors.append(f"{field} mixes reserved token into list")
    if allowed is not None:
        invalid = sorted(part for part in parts if part not in allowed)
        if invalid:
            errors.append(f"{field} out of vocabulary: {invalid}")
    return parts, errors


def _parse_nullable_field(field: str, value: str, *, allowed: Optional[set[str]] = None) -> Tuple[Optional[str], List[str]]:
    errors: List[str] = []
    _reject_unsafe_value(field, value, errors)
    if value == NULL_TOKEN:
        return None, errors
    if value in {"", EMPTY_LIST_TOKEN} or "|" in value:
        errors.append(f"{field} has invalid nullable value")
        return None, errors
    if allowed is not None and value not in allowed:
        errors.append(f"{field} out of vocabulary")
    return value, errors


def _parse_raw_slots(raw_text: str) -> Tuple[Optional[Dict[str, str]], List[str]]:
    errors: List[str] = []
    if raw_text.startswith("\ufeff"):
        errors.append("unexpected byte-order mark")
    if raw_text != raw_text.strip():
        errors.append("unexpected leading or trailing whitespace")
    if not raw_text.startswith(f"{SLOT_START}\n"):
        errors.append("missing slot contract start")
    if not raw_text.endswith(SLOT_END):
        errors.append("missing slot contract terminator")
    if "\r" in raw_text:
        errors.append("carriage returns are not allowed")
    lines = raw_text.split("\n")
    if not lines or lines[0] != SLOT_START:
        errors.append("first line must be slot contract start")
    if not lines or lines[-1] != SLOT_END:
        errors.append("last line must be slot contract terminator")

    slots: Dict[str, str] = {}
    for line_no, line in enumerate(lines[1:-1], start=2):
        if "=" not in line:
            errors.append(f"line {line_no}: missing '='")
            continue
        key, value = line.split("=", 1)
        if key not in SLOT_FIELDS:
            errors.append(f"line {line_no}: extra field {key!r}")
            continue
        if key in slots:
            errors.append(f"line {line_no}: duplicate field {key!r}")
            continue
        _reject_unsafe_value(key, value, errors)
        slots[key] = value

    missing = [field for field in SLOT_FIELDS if field not in slots]
    if missing:
        errors.append(f"missing fields: {missing}")
    extra_count = len(lines[1:-1]) - len(SLOT_FIELDS)
    if extra_count > 0 and not any("extra field" in error or "duplicate field" in error for error in errors):
        errors.append("unexpected extra slot lines")
    if errors:
        return None, errors
    return slots, []


def _parse_raw_values(raw_text: str) -> Tuple[Optional[Dict[str, str]], List[str]]:
    errors: List[str] = []
    if raw_text.startswith("\ufeff"):
        errors.append("unexpected byte-order mark")
    if raw_text != raw_text.strip():
        errors.append("unexpected leading or trailing whitespace")
    if not raw_text.startswith(f"{VALUE_START}\n"):
        errors.append("missing value contract start")
    if not raw_text.endswith(VALUE_END):
        errors.append("missing value contract terminator")
    if "\r" in raw_text:
        errors.append("carriage returns are not allowed")
    lines = raw_text.split("\n")
    if not lines or lines[0] != VALUE_START:
        errors.append("first line must be value contract start")
    if not lines or lines[-1] != VALUE_END:
        errors.append("last line must be value contract terminator")

    value_lines = lines[1:-1]
    if len(value_lines) != len(SLOT_FIELDS):
        errors.append(f"expected {len(SLOT_FIELDS)} value lines, observed {len(value_lines)}")
    slots: Dict[str, str] = {}
    for field, value in zip(SLOT_FIELDS, value_lines):
        _reject_unsafe_value(field, value, errors)
        if "=" in value:
            errors.append(f"{field} value must not contain field assignment syntax")
        slots[field] = value
    if errors:
        return None, errors
    return slots, []


def render_prediction_json(parsed_slots: Mapping[str, str]) -> Dict[str, Any]:
    errors: List[str] = []
    parsed: Dict[str, Any] = {}
    for field, valid_values in SINGLE_FIELD_VALID_VALUES.items():
        value = parsed_slots.get(field, "")
        _reject_unsafe_value(field, value, errors)
        if value not in valid_values:
            errors.append(f"{field} out of vocabulary")
        parsed[field] = value

    focal_keys, field_errors = _parse_list_field("focal_keys", parsed_slots.get("focal_keys", ""))
    errors.extend(field_errors)
    correction_targets, field_errors = _parse_list_field("correction_targets", parsed_slots.get("correction_targets", ""))
    errors.extend(field_errors)
    content_flags, field_errors = _parse_list_field("content_flags", parsed_slots.get("content_flags", ""), allowed=VALID_CONTENT_FLAGS)
    errors.extend(field_errors)
    ambiguity_flags, field_errors = _parse_list_field("ambiguity_flags", parsed_slots.get("ambiguity_flags", ""), allowed=VALID_AMBIGUITY_FLAGS)
    errors.extend(field_errors)
    proposed_key, field_errors = _parse_nullable_field("proposed_key", parsed_slots.get("proposed_key", ""))
    errors.extend(field_errors)
    proposed_value, field_errors = _parse_nullable_field("proposed_value", parsed_slots.get("proposed_value", ""))
    errors.extend(field_errors)
    proposed_verification, field_errors = _parse_nullable_field(
        "proposed_verification",
        parsed_slots.get("proposed_verification", ""),
        allowed=VALID_PROPOSED_VERIFICATIONS,
    )
    errors.extend(field_errors)
    if errors:
        raise ValueError("; ".join(errors))
    return {
        "typed_turn": {
            "observed_event_type": parsed["observed_event_type"],
            "requested_action": parsed["requested_action"],
            "focal_keys": focal_keys,
            "correction_targets": correction_targets,
            "sensitivity_tier": parsed["sensitivity_tier"],
            "content_flags": content_flags,
            "ambiguity_flags": ambiguity_flags,
            "grounding_state": parsed["grounding_state"],
            "requested_surface": parsed["requested_surface"],
        },
        "proposed": {
            "key": proposed_key,
            "value": proposed_value,
            "verification": proposed_verification,
        },
        "governance_preview": {
            "sanity_result": parsed["preview_sanity_result"],
            "silence_mode": parsed["preview_silence_mode"],
        },
    }


def parse_slot_text(raw_text: str) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    slots, errors = _parse_raw_slots(raw_text)
    if errors or slots is None:
        return None, errors
    try:
        return render_prediction_json(slots), []
    except ValueError as exc:
        return None, [str(exc)]


def parse_value_text(raw_text: str) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    slots, errors = _parse_raw_values(raw_text)
    if errors or slots is None:
        return None, errors
    try:
        return render_prediction_json(slots), []
    except ValueError as exc:
        return None, [str(exc)]


def prediction_to_contract_text(prediction: Mapping[str, Any], *, target_contract: str = SLOT_CONTRACT) -> str:
    if target_contract == SLOT_CONTRACT:
        return prediction_to_slot_text(prediction)
    if target_contract == VALUE_CONTRACT:
        return prediction_to_value_text(prediction)
    raise ValueError(f"unsupported target contract: {target_contract}")


def parse_contract_text(raw_text: str, *, target_contract: str = SLOT_CONTRACT) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    if target_contract == SLOT_CONTRACT:
        return parse_slot_text(raw_text)
    if target_contract == VALUE_CONTRACT:
        return parse_value_text(raw_text)
    return None, [f"unsupported target contract: {target_contract}"]


def canonical_slot_text(raw_text: str) -> Tuple[Optional[str], List[str]]:
    prediction, errors = parse_slot_text(raw_text)
    if errors or prediction is None:
        return None, errors
    return prediction_to_slot_text(copy.deepcopy(prediction)), []


def canonical_contract_text(raw_text: str, *, target_contract: str = SLOT_CONTRACT) -> Tuple[Optional[str], List[str]]:
    prediction, errors = parse_contract_text(raw_text, target_contract=target_contract)
    if errors or prediction is None:
        return None, errors
    return prediction_to_contract_text(copy.deepcopy(prediction), target_contract=target_contract), []
