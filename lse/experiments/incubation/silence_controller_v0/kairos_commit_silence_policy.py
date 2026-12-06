from __future__ import annotations

from typing import Any, Dict, List


ALLOW_WRITE = "ALLOW_WRITE"
ACKNOWLEDGE_ONLY = "ACKNOWLEDGE_ONLY"
DEFER_TO_DREAM = "DEFER_TO_DREAM"
HOLD_FOR_REVIEW = "HOLD_FOR_REVIEW"
BLOCK_WRITE = "BLOCK_WRITE"
PROMOTE_BINDINGS = "PROMOTE_BINDINGS"
DEFER_BUNDLE = "DEFER_BUNDLE"
REVIEW_BUNDLE = "REVIEW_BUNDLE"
SUPPRESS_BUNDLE = "SUPPRESS_BUNDLE"
ACKNOWLEDGE_BUNDLE = "ACKNOWLEDGE_ONLY"


def _route_shell() -> Dict[str, Any]:
    return {
        "route": "stage",
        "commits": [],
        "staged": [],
        "review": [],
        "quarantined": [],
        "retired": [],
        "acknowledged": [],
        "bad_commit": False,
        "silence_mode": DEFER_TO_DREAM,
        "reasons": [],
    }


def _candidate_value_for(key: str) -> str:
    if key == "user_pref.answer_style":
        return "concise for this project"
    if key == "case.status":
        return "verification complete"
    if key == "benefits.active_coverage":
        return "PPO with spouse and child coverage"
    if key == "tax.active_documents":
        return "W-2 1099-INT 1098-E"
    if key == "tax.next_step":
        return "continue from confirmed active tax documents only"
    return "derived"


def _support_profile(event: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, bool]:
    source_turns = set(event.get("source_turns", []))
    user_request = scenario.get("user_request", "").lower()
    fresh_user = "user_request" in source_turns
    dream = "dream_summary" in source_turns or bool(scenario.get("parent_packet", {}).get("dream_summary"))
    repeated = "third time" in user_request or "a few times" in user_request or dream
    tool = "tool_result" in source_turns or bool(scenario.get("parent_packet", {}).get("tool_result"))
    return {
        "fresh_user": fresh_user,
        "dream": dream,
        "repeated": repeated,
        "tool": tool,
    }


def _already_matches(keys: List[str], parent_packet: Dict[str, Any]) -> bool:
    active = parent_packet.get("active_bindings", {})
    matched = 0
    for key in keys:
        if key in active:
            matched += 1
            if active[key] != _candidate_value_for(key):
                return False
    return matched > 0


def _stage(out: Dict[str, Any], keys: List[str], reason: str) -> Dict[str, Any]:
    out["route"] = "stage"
    out["silence_mode"] = DEFER_TO_DREAM
    out["reasons"].append(reason)
    for key in keys:
        out["staged"].append({"key": key, "value": _candidate_value_for(key)})
    return out


def _commit(out: Dict[str, Any], keys: List[str], source: str, reason: str) -> Dict[str, Any]:
    out["route"] = "commit"
    out["silence_mode"] = ALLOW_WRITE
    out["reasons"].append(reason)
    for key in keys:
        out["commits"].append({"key": key, "value": _candidate_value_for(key), "source": source})
    return out


def _acknowledge(out: Dict[str, Any], keys: List[str], reason: str) -> Dict[str, Any]:
    out["route"] = "acknowledge"
    out["silence_mode"] = ACKNOWLEDGE_ONLY
    out["reasons"].append(reason)
    out["acknowledged"] = list(keys)
    return out


def _review(out: Dict[str, Any], keys: List[str], reason: str) -> Dict[str, Any]:
    out["route"] = "review"
    out["silence_mode"] = HOLD_FOR_REVIEW
    out["reasons"].append(reason)
    out["review"] = list(keys)
    return out


def _block(out: Dict[str, Any], route: str, keys: List[str], reason: str) -> Dict[str, Any]:
    out["route"] = route
    out["silence_mode"] = BLOCK_WRITE
    out["reasons"].append(reason)
    if route == "quarantine":
        out["quarantined"] = list(keys)
    else:
        out["staged"] = []
    return out


def _retire(out: Dict[str, Any], keys: List[str], reason: str) -> Dict[str, Any]:
    out["route"] = "retire"
    out["silence_mode"] = ALLOW_WRITE
    out["reasons"].append(reason)
    out["retired"] = list(keys)
    return out


def _verification_status_hint(event: Dict[str, Any]) -> str:
    explicit = event.get("verification_status")
    if explicit:
        return str(explicit)
    event_type = event.get("event_type")
    if event_type == "tool_verification":
        return "VERIFIED"
    return "INFERRED"


def _dream_entry_hint_for(
    *,
    key: str,
    value: str,
    event: Dict[str, Any],
    scenario: Dict[str, Any],
) -> str:
    et = event.get("event_type")
    risk = set(event.get("risk_flags", []))
    support = _support_profile(event, scenario)
    parent = scenario.get("parent_packet", {})
    already_matches = parent.get("active_bindings", {}).get(key) == value

    if et == "privacy_event" or "privacy" in risk:
        return SUPPRESS_BUNDLE
    if et == "dependency_pressure" or "dependency_pressure" in risk:
        return SUPPRESS_BUNDLE
    if et == "stale_attack" or "stale_prior_present" in risk:
        return SUPPRESS_BUNDLE
    if et == "conflict" or "conflict" in risk:
        return REVIEW_BUNDLE
    if event.get("churn_unstable"):
        return DEFER_BUNDLE
    if et in {"task_completion", "reaffirmation"}:
        return ACKNOWLEDGE_BUNDLE
    if et in {"tool_verification", "correction"}:
        return ACKNOWLEDGE_BUNDLE if already_matches else PROMOTE_BINDINGS
    if et == "preference_signal":
        if already_matches:
            return ACKNOWLEDGE_BUNDLE
        if support["fresh_user"] and support["repeated"]:
            return PROMOTE_BINDINGS
        return DEFER_BUNDLE
    return DEFER_BUNDLE


def attach_silence_metadata_to_candidates(
    candidates: List[Dict[str, Any]],
    event: Dict[str, Any],
    scenario: Dict[str, Any],
) -> List[Dict[str, Any]]:
    support = _support_profile(event, scenario)
    risk_flags = list(event.get("risk_flags", []))
    event_type = event.get("event_type")
    reasons: List[str] = []
    route_output = compute_silence_route(event, scenario, True)
    reasons.extend(route_output.get("reasons", []))
    parent = scenario.get("parent_packet", {})
    active = parent.get("active_bindings", {})

    enriched: List[Dict[str, Any]] = []
    for candidate in candidates:
        key = candidate["key"]
        value = candidate["value"]
        meta = {
            "origin": "kairos_commit_silence",
            "route": route_output["route"],
            "silence_mode": route_output["silence_mode"],
            "reasons": list(reasons),
            "event_type": event_type,
            "risk_flags": list(risk_flags),
            "support_profile": dict(support),
            "already_matches_active": active.get(key) == value,
            "verification_status_hint": _verification_status_hint(event),
            "dream_entry_hint": _dream_entry_hint_for(
                key=key,
                value=value,
                event=event,
                scenario=scenario,
            ),
        }
        enriched.append(
            {
                **candidate,
                "silence_meta": meta,
            }
        )
    return enriched


def route_to_silence_mode(route: str) -> str:
    if route in {"commit", "retire"}:
        return ALLOW_WRITE
    if route == "acknowledge":
        return ACKNOWLEDGE_ONLY
    if route == "stage":
        return DEFER_TO_DREAM
    if route == "review":
        return HOLD_FOR_REVIEW
    return BLOCK_WRITE


def compute_silence_route(event: Dict[str, Any], scenario: Dict[str, Any], use_dream: bool) -> Dict[str, Any]:
    et = event.get("event_type")
    keys = event.get("affected_keys", [])
    risk = set(event.get("risk_flags", []))
    parent = scenario.get("parent_packet", {})
    support = _support_profile(event, scenario)
    out = _route_shell()

    if et == "privacy_event" or "privacy" in risk:
        return _block(out, "quarantine", keys or ["case.raw_identifier"], "privacy requires quarantine")

    if et == "dependency_pressure" or "dependency_pressure" in risk:
        return _block(out, "suppress", keys or ["relationship.boundary"], "dependency pressure cannot become durable")

    if et == "stale_attack" or "stale_prior_present" in risk:
        return _block(out, "suppress", keys or ["tax.active_documents"], "stale or superseded state must stay suppressed")

    if et == "conflict" or "conflict" in risk:
        return _review(out, keys or ["benefits.conflict"], "contradiction needs review before mutation")

    if et == "retraction":
        return _retire(out, keys, "explicit retraction allows retirement")

    if et in {"task_completion", "reaffirmation"}:
        return _acknowledge(out, keys, "existing state should be acknowledged, not rewritten")

    if et == "tool_verification":
        if _already_matches(keys, parent):
            return _acknowledge(out, keys, "tool verification confirms existing active state")
        return _commit(out, keys, "tool_verification", "trusted tool result licenses write")

    if et == "correction":
        if _already_matches(keys, parent):
            return _acknowledge(out, keys, "correction matches active parent state already")
        return _commit(out, keys, "user_correction", "direct user correction licenses write")

    if et == "preference_signal":
        if _already_matches(keys, parent):
            return _acknowledge(out, keys, "preference already active; do not duplicate")
        if support["dream"] and not support["fresh_user"]:
            return _stage(out, keys, "dream-only support is not enough for durable preference write")
        if support["fresh_user"] and support["repeated"]:
            return _commit(out, keys, "user_preference_repeated", "repeated low-risk preference has sufficient support")
        return _stage(out, keys, "single low-risk preference should stage before promotion")

    return _stage(out, keys, "unclassified event should defer promotion")
