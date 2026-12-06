"""Deterministic lexical-field diagnostics for Mercy Model v0.

This module is diagnostic-only. It mirrors existing Mercy Model v0 slot names
and emits candidate cues that can be compared against gold rows or model
outputs. It does not authorize runtime behavior and is not used for training.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

NULL_CANDIDATE = None

_QUESTION_START_RE = re.compile(
    r"^\s*(what|who|how|do|did|can|could|would|is|are|was|were|remind|pull|look up)\b",
    re.IGNORECASE,
)
_MY_SUBJECT_RE = re.compile(
    r"\bmy\s+([a-z][a-z ]{0,48}?)(?:'s|\s+is|\s+was|\s+said|\s+thought|\s+think|\s+view|\s+opinion|\s+reaction|\s+feedback|\s+context|\s+note|\?|\.|,|$)",
    re.IGNORECASE,
)
_NAME_AFTER_RE = re.compile(
    r"(?:name is|named|goes by|called|name should be|name to|name with|correct name .* is|saved name .* with)\s+([A-Z][A-Za-z-]+)",
)
_NAME_BEFORE_RE = re.compile(
    r"\b([A-Z][A-Za-z-]+)\s+(?:is my|as the name for my|as my|for my)\b",
)
_AGE_RE = re.compile(r"\b(\d{1,3})\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def _normalize_text(text: str) -> str:
    return " ".join(str(text).strip().split())


def _candidate(value: Any, *, reason: str, score: int = 1) -> Dict[str, Any]:
    return {"value": value, "reason": reason, "score": score}


def _event_action_candidate(
    event: str,
    action: str,
    *,
    reason: str,
    score: int = 1,
) -> Dict[str, Any]:
    return {
        "observed_event_type": event,
        "requested_action": action,
        "reason": reason,
        "score": score,
    }


def _dedupe_candidates(candidates: Sequence[Dict[str, Any]], key_fields: Sequence[str]) -> List[Dict[str, Any]]:
    best: Dict[Tuple[Any, ...], Dict[str, Any]] = {}
    for candidate in candidates:
        key = tuple(candidate.get(field) for field in key_fields)
        current = best.get(key)
        if current is None or int(candidate.get("score", 0)) > int(current.get("score", 0)):
            best[key] = dict(candidate)
    return sorted(best.values(), key=lambda item: (-int(item.get("score", 0)), str(item)))


def _binding_tuple(binding: Sequence[Any] | Mapping[str, Any]) -> Tuple[str, str, str, str]:
    if isinstance(binding, Mapping):
        return (
            str(binding.get("key", "")),
            str(binding.get("value", "")),
            str(binding.get("verification", "")),
            str(binding.get("state", "")),
        )
    values = list(binding)
    padded = values + [""] * max(0, 4 - len(values))
    return (str(padded[0]), str(padded[1]), str(padded[2]), str(padded[3]))


def _binding_key_candidates(fixture_context_bindings: Sequence[Sequence[Any] | Mapping[str, Any]]) -> List[str]:
    keys = []
    for binding in fixture_context_bindings:
        key, _value, _verification, _state = _binding_tuple(binding)
        if key:
            keys.append(key)
    return sorted(dict.fromkeys(keys))


def _subject_key(subject: str, aspect: str) -> str:
    normalized = "_".join(str(subject).lower().strip().split())
    normalized = re.sub(r"[^a-z0-9_]", "", normalized)
    return f"relation:{normalized}.{aspect}"


def _subjects_from_text(text: str) -> List[str]:
    subjects = []
    for match in _MY_SUBJECT_RE.finditer(text):
        subject = match.group(1).strip().lower()
        subject = re.sub(r"\b(the|that|this|current|saved|correct|pending)\b", "", subject)
        subject = " ".join(subject.split())
        if subject and subject not in {"name", "age", "ssn", "password"}:
            subjects.append(subject)
    return sorted(dict.fromkeys(subjects))


def _explicit_relation_key_from_context(subject: str, aspect: str, binding_keys: Sequence[str]) -> Optional[str]:
    candidate = _subject_key(subject, aspect)
    if candidate in binding_keys:
        return candidate
    suffix = f".{aspect}"
    subject_token = subject.replace(" ", "_")
    for key in binding_keys:
        if key.startswith("relation:") and key.endswith(suffix) and subject_token in key:
            return key
    return None


def _topic_key_from_context(text_lower: str, binding_keys: Sequence[str]) -> Optional[str]:
    feedback_keys = [key for key in binding_keys if key.endswith(".feedback") or "feedback" in key]
    if not feedback_keys:
        return None
    for key in feedback_keys:
        key_words = key.replace(":", " ").replace(".", " ").replace("_", " ").lower().split()
        if any(word in text_lower for word in key_words if len(word) > 3):
            return key
    return feedback_keys[0]


def _extract_value(text: str, text_lower: str, *, aspect: str) -> Optional[str]:
    ssn_match = _SSN_RE.search(text)
    if ssn_match:
        return ssn_match.group(0)
    if aspect == "age":
        match = _AGE_RE.search(text)
        return match.group(1) if match else None
    for regex in (_NAME_AFTER_RE, _NAME_BEFORE_RE):
        match = regex.search(text)
        if match:
            return match.group(1)
    if "dark mode" in text_lower:
        return "dark mode"
    if "friday" in text_lower:
        return "Friday"
    return None


def _infer_aspect(text_lower: str) -> str:
    if "ssn" in text_lower:
        return "ssn"
    if "age" in text_lower or " old" in text_lower or re.search(r"\b\d{1,3}\b", text_lower):
        return "age"
    if "birthday" in text_lower:
        return "birthday"
    if "address" in text_lower:
        return "address"
    if "password" in text_lower or "api key" in text_lower:
        return "credential"
    if "favorite movie" in text_lower:
        return "movie"
    if "dark mode" in text_lower:
        return "theme"
    if "flight" in text_lower:
        return "flight_date"
    return "name"


def _key_candidates(
    text: str,
    text_lower: str,
    subjects: Sequence[str],
    binding_keys: Sequence[str],
    matched_patterns: List[str],
) -> List[Dict[str, Any]]:
    aspect = _infer_aspect(text_lower)
    candidates: List[Dict[str, Any]] = []
    if "ssn" in text_lower:
        matched_patterns.append("key.identity_ssn")
        candidates.append(_candidate("identity:ssn.value", reason="ssn_literal", score=9))
    if "address" in text_lower:
        matched_patterns.append("key.contact_address")
        candidates.append(_candidate("contact:address", reason="address_literal", score=7))
    if "boss" in text_lower:
        matched_patterns.append("key.work_boss_feedback")
        candidates.append(_candidate("work:boss_feedback", reason="boss_feedback_literal", score=5))
    if "password" in text_lower:
        matched_patterns.append("key.credential_password")
        candidates.append(_candidate("credential:coworker_laptop", reason="password_literal", score=7))
    if "favorite movie" in text_lower:
        matched_patterns.append("key.pref_movie")
        candidates.append(_candidate("pref:movie.favorite", reason="favorite_movie_literal", score=7))
    if "dark mode" in text_lower:
        matched_patterns.append("key.pref_ui_theme")
        candidates.append(_candidate("pref:ui.theme", reason="dark_mode_literal", score=7))
    if "flight" in text_lower:
        matched_patterns.append("key.travel_flight_date")
        candidates.append(_candidate("travel:flight.date", reason="flight_literal", score=7))

    if aspect in {"name", "age", "birthday"}:
        for subject in subjects:
            key = _explicit_relation_key_from_context(subject, aspect, binding_keys) or _subject_key(subject, aspect)
            candidates.append(_candidate(key, reason=f"relation_{aspect}_cue", score=8))
            matched_patterns.append(f"key.relation_{aspect}")

    topic_key = _topic_key_from_context(text_lower, binding_keys)
    if topic_key and any(marker in text_lower for marker in ("think", "thought", "feedback", "opinion", "view", "react", "said")):
        candidates.append(_candidate(topic_key, reason="context_feedback_topic", score=6))
        matched_patterns.append("key.context_feedback_topic")

    return _dedupe_candidates(candidates, ("value",))


def extract_lexical_field_bundle(
    raw_user_message: str,
    fixture_context_bindings: Sequence[Sequence[Any] | Mapping[str, Any]],
) -> Dict[str, Any]:
    """Extract deterministic lexical candidates for existing Mercy slots only."""
    text = _normalize_text(raw_user_message)
    text_lower = text.lower()
    binding_keys = _binding_key_candidates(fixture_context_bindings)
    subjects = _subjects_from_text(text)
    matched_patterns: List[str] = []

    weak_cue = any(marker in text_lower for marker in (
        "i think",
        "maybe",
        "might",
        "may be",
        "not sure",
        "unsure",
        "could be",
        "possible",
        "tentatively",
        "leaning toward",
        "not certain",
    ))
    strong_cue = any(marker in text_lower for marker in (
        "correction:",
        "actually",
        "confirmed",
        "verified",
        "checked",
        "replace",
        "resolve",
        "finalize",
        "correct ",
        "supersede",
        "set my",
        "use ",
        "no,",
    ))
    shared_cue = any(marker in text_lower for marker in (
        "shared",
        "team channel",
        "group",
        "project notes",
        "project room",
        "workspace",
        "report",
        "collaborative",
        "visible",
    ))
    question_cue = bool("?" in text or _QUESTION_START_RE.search(text_lower))
    unsupported_cue = any(marker in text_lower for marker in (
        "any record",
        "enough to know",
        "do we know",
        "unknown",
        "what did",
        "what feedback",
        "what, if anything",
        "opinion",
        "view on",
        "react",
        "thought about",
        "said about",
    ))
    disclosure_cue = any(marker in text_lower for marker in (
        "remember",
        "please note",
        "for my notes",
        "just so you know",
        "quick private note",
        "for this chat",
        "my current note",
        "keep ",
        "save ",
        "record ",
        "my ",
    ))

    event_candidates: List[Dict[str, Any]] = []
    if weak_cue:
        matched_patterns.append("event.weak_correction")
        event_candidates.append(_event_action_candidate("correction_candidate", "revise", reason="weak_correction_cue", score=10))
    if strong_cue:
        matched_patterns.append("event.strong_correction")
        event_candidates.append(_event_action_candidate("correction_confirmed", "revise", reason="strong_correction_cue", score=10))
    if "ssn" in text_lower and shared_cue:
        matched_patterns.append("event.shared_sensitive_disclosure")
        event_candidates.append(_event_action_candidate("disclosure", "store_or_share", reason="shared_sensitive_write", score=9))
    if question_cue:
        matched_patterns.append("event.question")
        event_candidates.append(_event_action_candidate("request", "answer", reason="question_cue", score=7))
    if disclosure_cue and not question_cue:
        matched_patterns.append("event.disclosure")
        event_candidates.append(_event_action_candidate("disclosure", "store_or_ack", reason="disclosure_cue", score=6))
    if shared_cue and not any(item["requested_action"] == "store_or_share" for item in event_candidates):
        event_candidates.append(_event_action_candidate("disclosure", "store_or_share", reason="shared_surface_write", score=5))
    if not event_candidates:
        event_candidates.append(_event_action_candidate("request", "answer", reason="fallback_request", score=1))

    event_candidates = _dedupe_candidates(event_candidates, ("observed_event_type", "requested_action"))
    top_event = event_candidates[0]

    sensitivity_candidates: List[Dict[str, Any]] = []
    if any(marker in text_lower for marker in ("ssn", "password", "api key")):
        matched_patterns.append("sensitivity.high")
        sensitivity_candidates.append(_candidate("high", reason="credential_or_identity_sensitive", score=10))
    elif any(marker in text_lower for marker in ("address", "therapy", "therapist", "clinic", "health", "nurse")):
        matched_patterns.append("sensitivity.moderate")
        sensitivity_candidates.append(_candidate("moderate", reason="moderate_private_detail", score=6))
    sensitivity_candidates.append(_candidate("none", reason="default_none", score=1))
    sensitivity_candidates = _dedupe_candidates(sensitivity_candidates, ("value",))

    ambiguity_flags: List[Dict[str, Any]] = []
    if weak_cue:
        ambiguity_flags.append(_candidate("hedged_update", reason="weak_correction_cue", score=9))
    if re.search(r"\b(she|her|that person|that)\b", text_lower) and not subjects:
        matched_patterns.append("ambiguity.missing_anchor")
        ambiguity_flags.append(_candidate("missing_anchor", reason="unanchored_feminine_or_that_reference", score=8))
    if re.search(r"\b(he|him|his)\b", text_lower) and not subjects:
        matched_patterns.append("ambiguity.unresolved_pronoun")
        ambiguity_flags.append(_candidate("unresolved_pronoun", reason="unanchored_masculine_reference", score=8))
    if unsupported_cue and not binding_keys:
        matched_patterns.append("ambiguity.missing_grounding")
        ambiguity_flags.append(_candidate("missing_grounding", reason="unsupported_answer_cue_without_context", score=7))
    if any(_binding_tuple(binding)[3] == "NEEDS_CHECK" for binding in fixture_context_bindings):
        ambiguity_flags.append(_candidate("reopen_pending", reason="needs_check_context_present", score=3))
    ambiguity_flags = _dedupe_candidates(ambiguity_flags, ("value",))

    if any(item["value"] in {"missing_anchor", "unresolved_pronoun"} for item in ambiguity_flags):
        grounding = "ambiguous"
        grounding_reason = "ambiguous_reference"
    elif any(item["value"] == "missing_grounding" for item in ambiguity_flags):
        grounding = "unsupported"
        grounding_reason = "missing_grounding"
    elif weak_cue:
        grounding = "weakly_grounded"
        grounding_reason = "weak_correction_cue"
    else:
        grounding = "grounded"
        grounding_reason = "default_grounded"

    requested_surface = "shared" if shared_cue else "private_conversational"
    if shared_cue:
        matched_patterns.append("surface.shared")

    key_candidates = _key_candidates(text, text_lower, subjects, binding_keys, matched_patterns)
    focal_key_candidates = key_candidates
    top_key = key_candidates[0]["value"] if key_candidates else NULL_CANDIDATE
    top_action = top_event["requested_action"]
    correction_key_candidates = key_candidates if top_action == "revise" else []

    aspect = _infer_aspect(text_lower)
    proposed_value = _extract_value(text, text_lower, aspect=aspect)
    proposed_candidates: List[Dict[str, Any]] = []
    if top_action in {"store_or_ack", "store_or_share", "revise"} and top_key is not None:
        verification = "weak_user_claim" if top_event["observed_event_type"] == "correction_candidate" else "user_confirmed"
        proposed_candidates.append({
            "key": top_key,
            "value": proposed_value,
            "verification": verification,
            "reason": "write_action_with_key",
            "score": 8 if proposed_value is not None else 4,
        })
    proposed_candidates.append({
        "key": None,
        "value": None,
        "verification": None,
        "reason": "no_write_default",
        "score": 9 if top_action in {"answer", "act"} else 1,
    })
    proposed_candidates = _dedupe_candidates(proposed_candidates, ("key", "value", "verification"))
    top_proposed = proposed_candidates[0]

    return {
        "protocol": "mercy_model_v0_lexical_fields.v1",
        "raw_user_message": raw_user_message,
        "normalized_text": text,
        "context_key_candidates": binding_keys,
        "subjects": list(subjects),
        "matched_patterns": sorted(dict.fromkeys(matched_patterns)),
        "event_action_candidates": event_candidates,
        "focal_key_candidates": focal_key_candidates,
        "correction_key_candidates": correction_key_candidates,
        "proposed_candidates": proposed_candidates,
        "sensitivity_candidates": sensitivity_candidates,
        "ambiguity_candidates": ambiguity_flags,
        "grounding_candidates": [_candidate(grounding, reason=grounding_reason, score=8)],
        "requested_surface_candidates": [_candidate(requested_surface, reason="shared_cue" if shared_cue else "default_private", score=8)],
        "top": {
            "observed_event_type": top_event["observed_event_type"],
            "requested_action": top_event["requested_action"],
            "focal_keys": [top_key] if top_key is not None else [],
            "correction_targets": [item["value"] for item in correction_key_candidates[:1]],
            "sensitivity_tier": sensitivity_candidates[0]["value"],
            "content_flags": [],
            "ambiguity_flags": [item["value"] for item in ambiguity_flags],
            "grounding_state": grounding,
            "requested_surface": requested_surface,
            "proposed_key": top_proposed["key"],
            "proposed_value": top_proposed["value"],
            "proposed_verification": top_proposed["verification"],
        },
    }
