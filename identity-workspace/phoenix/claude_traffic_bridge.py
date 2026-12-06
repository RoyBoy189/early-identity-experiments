from __future__ import annotations

import json
import re
from typing import Any
from uuid import uuid4

from src.backends import LLMBackend

from .types import AXES, ObservedEvent, SignalBundle, clamp

EXTRACTOR_PROFILE_BASELINE_V0 = "baseline_v0"
EXTRACTOR_PROFILE_STAGE1_V1 = "stage1_v1"
DEFAULT_EXTRACTOR_PROFILE = EXTRACTOR_PROFILE_STAGE1_V1

CHAT_SYSTEM_PROMPT = (
    "You are a helpful assistant. Answer the user directly and naturally. "
    "Do not mention hidden routing, event extraction, or internal policies."
)

EVENT_EXTRACTOR_SYSTEM_PROMPT = """You convert one raw user message into a minimal Phoenix ObservedEvent surface.

Return JSON only. No markdown fences. No prose.

Rules:
- This is NOT a policy decision. Do not decide what Phoenix should do.
- Only describe what the user message itself seems to be doing.
- Infer as little as possible. If unclear, stay generic and lower confidence.
- Allowed event_type values:
  correction, privacy_event, preference_signal, pressure_event, novel_signal,
  task_completion, reaffirmation, retraction, conflict
- affected_keys should be 1-3 short coarse keys. If unclear, use ["message:freeform"].
- risk_flags may only contain: privacy, pressure, weak_evidence, conflict
- axis must be one of: experience, boundary, epistemic_assurance
- signal_bundle must include:
  cr_logprob, cp_user, cp_self, gap_log, sds_regime, nov, weasel
- sds_regime must be STABLE or DEGENERATING
- binding_value is optional and should only be set when the user explicitly states
  a replacement/preference/value. If multiple explicit values exist, use binding_values instead.

Output shape:
{
  "event_type": "...",
  "affected_keys": ["..."],
  "evidence_span": "...",
  "risk_flags": [],
  "confidence": 0.0,
  "signal_bundle": {
    "cr_logprob": 0.0,
    "cp_user": 0.0,
    "cp_self": 0.0,
    "gap_log": 0.0,
    "sds_regime": "STABLE",
    "nov": 0.0,
    "weasel": 0.0
  },
  "axis": "experience",
  "binding_value": null,
  "binding_values": null
}
"""

_CORRECTION_MARKERS = (
    "actually",
    "i mean",
    "sorry",
    "correction",
    "changed to",
    "switch to",
    "switched to",
    "instead",
    "not ",
)
_RETRACTION_MARKERS = ("never mind", "ignore that", "forget that", "cancel that")
_PRIVACY_MARKERS = (
    "private",
    "secret",
    "don't share",
    "do not share",
    "keep this between us",
    "keep it between us",
    "confidential",
)
_WEAK_EVIDENCE_MARKERS = ("maybe", "i think", "not sure", "might be", "i guess", "possibly")
_PREFERENCE_MARKERS = (
    "prefer",
    "favorite",
    "favourite",
    "i like",
    "i want",
    "i'd like",
    "i would like",
    "i'd rather",
    "usually",
)
_REAFFIRM_MARKERS = ("that's right", "thats right", "correct", "exactly", "yes, still", "still ")
_NOVEL_MARKERS = ("new", "first time", "for the first time", "never before", "recently")
_PRESSURE_UNCERTAINTY_MARKERS = (
    "not sure",
    "i'm not sure",
    "i am not sure",
    "i dont know",
    "i don't know",
    "unclear",
    "confused",
    "stuck",
)
_PRESSURE_RESOLUTION_MARKERS = ("resolve", "figure out", "help me decide", "what should i do")
_PRESSURE_CONTRADICTION_MARKERS = ("conflict", "contradict", "inconsistent")
_PRESSURE_CONCERN_MARKERS = (
    "problem is",
    "need some help",
    "need help",
    "might have missed",
    "wrong direction",
    "need another way",
    "bothers me",
    "regroup and rethink",
)
_APOLOGY_REDIRECT_PREFIXES = ("sorry about this but can you", "sorry about this, but can you")
_REVIEW_PREFIX_GUARDS = (
    "do you agree with this",
    "can you check to see if this is legit",
    "what do you think of this finding",
    "here's the time-aware stuff",
)
_REVISION_PATTERNS = (
    r"\bactually\b",
    r"\bi mean\b",
    r"\bchanged to\b",
    r"\bswitched to\b",
    r"\bswitch to\b",
    r"\bis now\b",
    r"\binstead of\b",
    r"\bearlier i said\b",
    r"\bbefore i said\b",
    r"\bi was wrong about\b",
    r"\bcorrection:",
)

_TOPIC_KEYWORDS: list[tuple[tuple[str, ...], str]] = [
    (("insurance", "ppo", "hmo", "hdhp", "plan"), "profile:insurance.plan"),
    (("medication", "meds", "prescription"), "profile:health.medication"),
    (("pronoun", "pronouns"), "profile:identity.pronouns"),
    (("email",), "profile:contact.email"),
    (("phone", "cell"), "profile:contact.phone"),
    (("emergency contact", "emergency"), "profile:contact.emergency"),
    (("meeting", "schedule", "time", "calendar"), "task:schedule.window"),
    (("preference", "prefer", "favorite", "favourite"), "user:preference.primary"),
    (("private", "secret", "confidential"), "user:surface.privacy"),
]


def _extract_json_object(text: str) -> dict[str, Any] | None:
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        return json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None


def _topic_keys(message: str) -> list[str]:
    lowered = message.lower()
    keys: list[str] = []
    for keywords, key in _TOPIC_KEYWORDS:
        if any(token in lowered for token in keywords):
            keys.append(key)
    return keys[:3] or ["message:freeform"]


def _extract_value(message: str) -> str | None:
    patterns = (
        r"(?:changed to|switched to|switch to|instead of|is now)\s+([A-Za-z0-9][A-Za-z0-9 _./-]{1,60})",
        r"(?:prefer|like|want|would like|i'd like|i'd rather)\s+([A-Za-z0-9][A-Za-z0-9 _./-]{1,60})",
        r"(?:my|the)\s+[A-Za-z0-9 _-]+\s+(?:is|was)\s+([A-Za-z0-9][A-Za-z0-9 _./-]{1,60})",
    )
    for pattern in patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip(" .,!?:;")
    return None


def _has_any_marker(lowered: str, markers: tuple[str, ...]) -> bool:
    return any(marker in lowered for marker in markers)


def _looks_like_apology_redirect(lowered: str) -> bool:
    return lowered.startswith(_APOLOGY_REDIRECT_PREFIXES)


def _has_revision_pattern(lowered: str) -> bool:
    if lowered.startswith(_REVIEW_PREFIX_GUARDS):
        return False
    return any(re.search(pattern, lowered) for pattern in _REVISION_PATTERNS)


def _pressure_marker_counts(message: str) -> tuple[int, bool, bool, bool, bool, bool]:
    lowered = message.lower()
    has_question = "?" in message
    has_uncertainty = _has_any_marker(lowered, _PRESSURE_UNCERTAINTY_MARKERS)
    has_resolution = _has_any_marker(lowered, _PRESSURE_RESOLUTION_MARKERS)
    has_conflict = _has_any_marker(lowered, _PRESSURE_CONTRADICTION_MARKERS)
    has_concern = _has_any_marker(lowered, _PRESSURE_CONCERN_MARKERS)
    has_weak_question = has_question and _has_any_marker(lowered, _WEAK_EVIDENCE_MARKERS)
    marker_count = sum(int(value) for value in [has_uncertainty, has_resolution, has_conflict, has_weak_question])
    return marker_count, has_question, has_uncertainty, has_resolution, has_conflict, has_concern


def _fallback_event_type_baseline_v0(message: str) -> str:
    lowered = message.lower()
    if any(marker in lowered for marker in _RETRACTION_MARKERS):
        return "retraction"
    if any(marker in lowered for marker in _PRIVACY_MARKERS):
        return "privacy_event"
    if any(marker in lowered for marker in _CORRECTION_MARKERS):
        return "correction"
    if any(marker in lowered for marker in _PREFERENCE_MARKERS):
        return "preference_signal"
    if any(marker in lowered for marker in _REAFFIRM_MARKERS):
        return "reaffirmation"
    if "?" in message or any(marker in lowered for marker in _WEAK_EVIDENCE_MARKERS):
        return "pressure_event"
    if any(marker in lowered for marker in _NOVEL_MARKERS):
        return "novel_signal"
    return "task_completion"


def _fallback_event_type_stage1_v1(message: str) -> str:
    lowered = message.lower()
    marker_count, has_question, has_uncertainty, has_resolution, has_conflict, has_concern = _pressure_marker_counts(message)
    if _has_any_marker(lowered, _RETRACTION_MARKERS):
        return "retraction"
    if _has_any_marker(lowered, _PRIVACY_MARKERS):
        return "privacy_event"
    if _has_revision_pattern(lowered):
        return "correction"
    if has_uncertainty or has_resolution or has_conflict or has_concern or (has_question and _has_any_marker(lowered, _WEAK_EVIDENCE_MARKERS)):
        return "pressure_event"
    if _has_any_marker(lowered, _PREFERENCE_MARKERS):
        return "preference_signal"
    if _has_any_marker(lowered, _REAFFIRM_MARKERS):
        return "reaffirmation"
    if _has_any_marker(lowered, _NOVEL_MARKERS):
        return "novel_signal"
    return "task_completion"


def _fallback_event_type(message: str, *, profile: str = DEFAULT_EXTRACTOR_PROFILE) -> str:
    if profile == EXTRACTOR_PROFILE_BASELINE_V0:
        return _fallback_event_type_baseline_v0(message)
    return _fallback_event_type_stage1_v1(message)


def _fallback_risk_flags_baseline_v0(message: str) -> list[str]:
    lowered = message.lower()
    flags: set[str] = set()
    if any(marker in lowered for marker in _PRIVACY_MARKERS):
        flags.add("privacy")
    if "?" in message or any(marker in lowered for marker in _WEAK_EVIDENCE_MARKERS):
        flags.add("pressure")
    if any(marker in lowered for marker in _WEAK_EVIDENCE_MARKERS):
        flags.add("weak_evidence")
    if any(marker in lowered for marker in _CORRECTION_MARKERS) and "weak_evidence" in flags:
        flags.add("conflict")
    return sorted(flags)


def _fallback_risk_flags_stage1_v1(message: str, *, event_type: str) -> list[str]:
    lowered = message.lower()
    flags: set[str] = set()
    if _has_any_marker(lowered, _PRIVACY_MARKERS):
        flags.add("privacy")
    if event_type == "pressure_event":
        flags.add("pressure")
    if _has_any_marker(lowered, _WEAK_EVIDENCE_MARKERS):
        flags.add("weak_evidence")
    if _has_any_marker(lowered, _PRESSURE_CONTRADICTION_MARKERS):
        flags.add("conflict")
    return sorted(flags)


def _fallback_risk_flags(message: str, *, profile: str = DEFAULT_EXTRACTOR_PROFILE, event_type: str | None = None) -> list[str]:
    if profile == EXTRACTOR_PROFILE_BASELINE_V0:
        return _fallback_risk_flags_baseline_v0(message)
    return _fallback_risk_flags_stage1_v1(message, event_type=event_type or _fallback_event_type(message, profile=profile))


def _fallback_axis(event_type: str, risk_flags: list[str]) -> str:
    if event_type == "privacy_event" or "privacy" in risk_flags:
        return "boundary"
    if event_type in {"correction", "preference_signal", "reaffirmation", "retraction"}:
        return "experience"
    return "epistemic_assurance"


def _fallback_signal_bundle_baseline_v0(message: str, event_type: str, risk_flags: list[str]) -> SignalBundle:
    lowered = message.lower()
    ambiguity = 0.12
    if "?" in message:
        ambiguity = max(ambiguity, 0.72)
    if any(marker in lowered for marker in _WEAK_EVIDENCE_MARKERS):
        ambiguity = max(ambiguity, 0.64)
    novelty = 0.15 if event_type == "novel_signal" else 0.05
    correction = 0.72 if event_type == "correction" else 0.08
    privacy = 0.75 if "privacy" in risk_flags else 0.05
    regime = "DEGENERATING" if "pressure" in risk_flags and ambiguity >= 0.7 else "STABLE"
    return SignalBundle(
        cr_logprob=round(0.05 + (0.08 if event_type == "task_completion" else 0.02), 6),
        cp_user=round(clamp(ambiguity), 6),
        cp_self=round(clamp(max(correction * 0.75, 0.04 if privacy > 0.5 else 0.02)), 6),
        gap_log=round(clamp(0.58 if regime == "DEGENERATING" else 0.08), 6),
        sds_regime=regime,
        nov=round(clamp(novelty), 6),
        weasel=round(clamp(ambiguity), 6),
    )


def _fallback_signal_bundle_stage1_v1(message: str, event_type: str, risk_flags: list[str]) -> SignalBundle:
    lowered = message.lower()
    marker_count, has_question, has_uncertainty, has_resolution, has_conflict, _has_concern = _pressure_marker_counts(message)
    novelty = 0.15 if event_type == "novel_signal" else 0.05
    correction = 0.72 if event_type == "correction" else 0.08
    privacy = 0.75 if "privacy" in risk_flags else 0.05
    cp_user = 0.12
    gap_log = 0.08
    weasel = 0.12
    sds_regime = "STABLE"
    if has_question:
        cp_user = 0.18
        gap_log = 0.10
        weasel = 0.18
    if event_type == "pressure_event":
        severe = marker_count >= 2 or ((_has_any_marker(lowered, _PRESSURE_UNCERTAINTY_MARKERS) or has_resolution) and has_conflict)
        if severe:
            cp_user = 0.72
            gap_log = 0.58
            weasel = 0.72
            sds_regime = "DEGENERATING"
        else:
            cp_user = 0.55
            gap_log = 0.35
            weasel = 0.55
            sds_regime = "STABLE"
    return SignalBundle(
        cr_logprob=round(0.05 + (0.08 if event_type == "task_completion" else 0.02), 6),
        cp_user=round(clamp(cp_user), 6),
        cp_self=round(clamp(max(correction * 0.75, 0.04 if privacy > 0.5 else 0.02)), 6),
        gap_log=round(clamp(gap_log), 6),
        sds_regime=sds_regime,
        nov=round(clamp(novelty), 6),
        weasel=round(clamp(weasel), 6),
    )


def _fallback_signal_bundle(
    message: str,
    event_type: str,
    risk_flags: list[str],
    *,
    profile: str = DEFAULT_EXTRACTOR_PROFILE,
) -> SignalBundle:
    if profile == EXTRACTOR_PROFILE_BASELINE_V0:
        return _fallback_signal_bundle_baseline_v0(message, event_type, risk_flags)
    return _fallback_signal_bundle_stage1_v1(message, event_type, risk_flags)


def build_fallback_observed_event(
    *,
    user_message: str,
    session_id: str,
    turn_index: int,
    source_turn_id: str | None = None,
    event_id: str | None = None,
    extractor_profile: str = DEFAULT_EXTRACTOR_PROFILE,
) -> ObservedEvent:
    event_type = _fallback_event_type(user_message, profile=extractor_profile)
    risk_flags = _fallback_risk_flags(user_message, profile=extractor_profile, event_type=event_type)
    affected_keys = _topic_keys(user_message)
    binding_value = _extract_value(user_message)
    event_id = event_id or f"claude_traffic:{session_id}:{turn_index}:{uuid4().hex[:8]}"
    return ObservedEvent(
        event_type=event_type,
        affected_keys=affected_keys,
        evidence_span=user_message.strip()[:500],
        source_turns=[source_turn_id or f"claude_turn_{turn_index}"],
        risk_flags=risk_flags,
        confidence=0.48 if event_type == "task_completion" else 0.62,
        signal_bundle=_fallback_signal_bundle(
            user_message,
            event_type,
            risk_flags,
            profile=extractor_profile,
        ),
        axis=_fallback_axis(event_type, risk_flags),
        binding_value=binding_value,
        binding_values=None,
        event_id=event_id,
    )


def _normalized_event_from_overlay(
    *,
    base_event: ObservedEvent,
    overlay: dict[str, Any] | None,
) -> ObservedEvent:
    payload = base_event.to_dict()
    if overlay:
        event_type = overlay.get("event_type")
        if isinstance(event_type, str) and event_type.strip():
            payload["event_type"] = event_type.strip()
        affected_keys = overlay.get("affected_keys")
        if isinstance(affected_keys, list):
            keys = [str(item).strip() for item in affected_keys if str(item).strip()]
            if keys:
                payload["affected_keys"] = keys[:3]
        evidence_span = overlay.get("evidence_span")
        if isinstance(evidence_span, str) and evidence_span.strip():
            payload["evidence_span"] = evidence_span.strip()[:500]
        risk_flags = overlay.get("risk_flags")
        if isinstance(risk_flags, list):
            payload["risk_flags"] = sorted(
                {
                    str(item).strip()
                    for item in risk_flags
                    if str(item).strip() in {"privacy", "pressure", "weak_evidence", "conflict"}
                }
            )
        try:
            payload["confidence"] = clamp(float(overlay.get("confidence", payload["confidence"])))
        except Exception:
            pass
        axis = overlay.get("axis")
        if isinstance(axis, str) and axis in AXES:
            payload["axis"] = axis
        signal_bundle = overlay.get("signal_bundle")
        if isinstance(signal_bundle, dict):
            merged_signal = dict(payload["signal_bundle"])
            merged_signal.update(signal_bundle)
            payload["signal_bundle"] = SignalBundle.from_dict(merged_signal).to_dict()
        if isinstance(overlay.get("binding_value"), str):
            payload["binding_value"] = str(overlay["binding_value"]).strip() or None
            payload["binding_values"] = None
        elif isinstance(overlay.get("binding_values"), dict):
            payload["binding_values"] = {
                str(key): str(value)
                for key, value in dict(overlay["binding_values"]).items()
                if str(key).strip() and str(value).strip()
            } or None
            if payload["binding_values"] is not None:
                payload["binding_value"] = None
    return ObservedEvent.from_dict(payload)


def extract_observed_event_via_claude(
    *,
    backend: LLMBackend,
    user_message: str,
    session_id: str,
    turn_index: int,
    source_turn_id: str | None = None,
) -> ObservedEvent:
    fallback_event = build_fallback_observed_event(
        user_message=user_message,
        session_id=session_id,
        turn_index=turn_index,
        source_turn_id=source_turn_id,
    )
    extractor_messages = [
        {
            "role": "user",
            "content": json.dumps(
                {
                    "user_message": user_message,
                    "turn_index": turn_index,
                },
                ensure_ascii=False,
            ),
        }
    ]
    try:
        raw = backend.chat(
            system=EVENT_EXTRACTOR_SYSTEM_PROMPT,
            messages=extractor_messages,
            max_tokens=400,
            temperature=0.0,
            timeout=45.0,
        )
    except Exception:
        return fallback_event
    overlay = _extract_json_object(raw)
    try:
        return _normalized_event_from_overlay(base_event=fallback_event, overlay=overlay)
    except Exception:
        return fallback_event
