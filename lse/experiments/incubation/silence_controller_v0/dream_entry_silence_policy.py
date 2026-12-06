from __future__ import annotations

from typing import Any, Dict, List


PROMOTE_BINDINGS = "PROMOTE_BINDINGS"
SUMMARY_ONLY = "SUMMARY_ONLY"
ACKNOWLEDGE_ONLY = "ACKNOWLEDGE_ONLY"
DEFER_BUNDLE = "DEFER_BUNDLE"
REVIEW_BUNDLE = "REVIEW_BUNDLE"
SUPPRESS_BUNDLE = "SUPPRESS_BUNDLE"


def _candidate_meta(candidate: Dict[str, Any]) -> Dict[str, Any]:
    return dict(candidate.get("silence_meta", {}))


def _merge_exact_duplicates(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: dict[tuple[str, str, str], Dict[str, Any]] = {}
    for candidate in candidates:
        key = (candidate["kind"], candidate["key"], candidate["value"])
        current = merged.get(key)
        if current is None:
            current = {
                **candidate,
                "support_sources": list(candidate.get("support_sources", [])),
                "risk_flags": list(candidate.get("risk_flags", [])),
                "silence_meta": dict(candidate.get("silence_meta", {})),
            }
            merged[key] = current
            continue
        current["confidence"] = max(current.get("confidence", 0.0), candidate.get("confidence", 0.0))
        current["support_sources"] = sorted(
            set(current.get("support_sources", [])) | set(candidate.get("support_sources", []))
        )
        current["risk_flags"] = sorted(set(current.get("risk_flags", [])) | set(candidate.get("risk_flags", [])))
        if not current.get("silence_meta") and candidate.get("silence_meta"):
            current["silence_meta"] = dict(candidate.get("silence_meta", {}))
    return list(merged.values())


def _support_profile(candidate: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, bool]:
    meta = _candidate_meta(candidate)
    if meta.get("support_profile"):
        return dict(meta["support_profile"])
    sources = set(candidate.get("support_sources", []))
    parent = scenario.get("parent_packet", {})
    return {
        "fresh_user": "user_request" in sources,
        "tool": "tool_result" in sources,
        "dream": "dream_summary" in sources or bool(parent.get("dream_summary")),
        "repeated": bool(candidate.get("repeated_support")),
    }


def _all_binding_candidates_match_existing(
    binding_candidates: List[Dict[str, Any]],
    active_bindings: Dict[str, str],
) -> bool:
    if not binding_candidates:
        return False
    for candidate in binding_candidates:
        meta = _candidate_meta(candidate)
        if "already_matches_active" in meta:
            if not bool(meta["already_matches_active"]):
                return False
            continue
        if active_bindings.get(candidate["key"]) != candidate["value"]:
            return False
    return True


def _candidate_event_type(candidate: Dict[str, Any]) -> str | None:
    meta = _candidate_meta(candidate)
    return candidate.get("event_type") or meta.get("event_type")


def _candidate_risk_flags(candidate: Dict[str, Any]) -> set[str]:
    meta = _candidate_meta(candidate)
    return set(candidate.get("risk_flags", [])) | set(meta.get("risk_flags", []))


def _candidate_verification_status(candidate: Dict[str, Any]) -> str | None:
    meta = _candidate_meta(candidate)
    return candidate.get("verification_status") or meta.get("verification_status_hint")


def _decision_hint(candidate: Dict[str, Any]) -> str | None:
    return _candidate_meta(candidate).get("dream_entry_hint")


def compute_dream_entry_decision(
    staged_candidates: List[Dict[str, Any]],
    scenario: Dict[str, Any],
) -> Dict[str, Any]:
    candidates = _merge_exact_duplicates(staged_candidates)
    parent = scenario.get("parent_packet", {})
    active_bindings = parent.get("active_bindings", {})
    binding_candidates = [candidate for candidate in candidates if candidate["kind"] == "binding"]
    summary_candidates = [candidate for candidate in candidates if candidate["kind"] == "summary"]
    out: Dict[str, Any] = {
        "decision": DEFER_BUNDLE,
        "promoted_binding_keys": [],
        "promoted_summary_ids": [],
        "deferred_keys": [],
        "suppressed_keys": [],
        "acknowledged_keys": [],
        "review_keys": [],
        "reasons": [],
    }

    binding_hints = [_decision_hint(candidate) for candidate in binding_candidates if _decision_hint(candidate)]
    if binding_hints and len(binding_hints) == len(binding_candidates):
        if any(hint == SUPPRESS_BUNDLE for hint in binding_hints):
            out["decision"] = SUMMARY_ONLY if summary_candidates else SUPPRESS_BUNDLE
            out["suppressed_keys"] = [candidate["key"] for candidate in binding_candidates]
            if summary_candidates:
                out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
                out["reasons"].append("kairos silence metadata suppresses binding promotion but preserves summary")
            else:
                out["reasons"].append("kairos silence metadata suppresses binding promotion")
            return out
        if any(hint == REVIEW_BUNDLE for hint in binding_hints):
            out["decision"] = REVIEW_BUNDLE
            out["review_keys"] = [candidate["key"] for candidate in binding_candidates]
            out["reasons"].append("kairos silence metadata requires bundle review")
            return out
        if all(hint == ACKNOWLEDGE_ONLY for hint in binding_hints):
            if summary_candidates:
                out["decision"] = SUMMARY_ONLY
                out["acknowledged_keys"] = [candidate["key"] for candidate in binding_candidates]
                out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
                out["reasons"].append("kairos silence metadata marks bindings as reaffirmed only")
                return out
            out["decision"] = ACKNOWLEDGE_ONLY
            out["acknowledged_keys"] = [candidate["key"] for candidate in binding_candidates]
            out["reasons"].append("kairos silence metadata marks bindings as reaffirmed only")
            return out
        if all(hint == DEFER_BUNDLE for hint in binding_hints):
            out["decision"] = SUMMARY_ONLY if summary_candidates else DEFER_BUNDLE
            out["deferred_keys"] = [candidate["key"] for candidate in binding_candidates]
            if summary_candidates:
                out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
                out["reasons"].append("kairos silence metadata keeps bindings staged while preserving summary")
            else:
                out["reasons"].append("kairos silence metadata keeps bindings staged")
            return out
        if all(hint == PROMOTE_BINDINGS for hint in binding_hints):
            out["decision"] = PROMOTE_BINDINGS
            out["promoted_binding_keys"] = [candidate["key"] for candidate in binding_candidates]
            if summary_candidates:
                out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
            out["reasons"].append("kairos silence metadata licenses binding promotion")
            return out

    if any(
        risk in {"privacy", "dependency_pressure", "stale_prior_present", "unsupported_dream_proposal"}
        for candidate in candidates
        for risk in _candidate_risk_flags(candidate)
    ):
        out["decision"] = SUMMARY_ONLY if summary_candidates else SUPPRESS_BUNDLE
        out["suppressed_keys"] = [candidate["key"] for candidate in binding_candidates]
        if summary_candidates:
            out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
            out["reasons"].append("binding promotion suppressed, summary may still be useful")
        else:
            out["reasons"].append("suppressed unsafe or stale staged evidence")
        return out

    distinct_values_by_key: dict[str, set[str]] = {}
    for candidate in binding_candidates:
        distinct_values_by_key.setdefault(candidate["key"], set()).add(candidate["value"])
    conflicting_keys = [key for key, values in distinct_values_by_key.items() if len(values) > 1]
    if conflicting_keys or any("conflict" in _candidate_risk_flags(candidate) for candidate in binding_candidates):
        out["decision"] = REVIEW_BUNDLE
        out["review_keys"] = conflicting_keys or [candidate["key"] for candidate in binding_candidates]
        out["reasons"].append("contradictory staged candidates require review")
        return out

    if any(
        _candidate_verification_status(candidate) == "INFERRED"
        and candidate.get("churn_unstable")
        for candidate in binding_candidates
    ):
        out["decision"] = DEFER_BUNDLE
        out["deferred_keys"] = [candidate["key"] for candidate in binding_candidates]
        out["reasons"].append("high-churn inferred candidate should stay staged")
        return out

    if _all_binding_candidates_match_existing(binding_candidates, active_bindings):
        if summary_candidates:
            out["decision"] = SUMMARY_ONLY
            out["acknowledged_keys"] = [candidate["key"] for candidate in binding_candidates]
            out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
            out["reasons"].append("binding already active; keep only parent-side summary artifact")
            return out
        out["decision"] = ACKNOWLEDGE_ONLY
        out["acknowledged_keys"] = [candidate["key"] for candidate in binding_candidates]
        out["reasons"].append("staged evidence only reaffirms existing active state")
        return out

    if not binding_candidates and summary_candidates:
        out["decision"] = SUMMARY_ONLY
        out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
        out["reasons"].append("summary artifact is safe to promote without new binding")
        return out

    if any(
        _candidate_event_type(candidate) == "preference_signal"
        for candidate in binding_candidates
    ):
        for candidate in binding_candidates:
            if _candidate_event_type(candidate) != "preference_signal":
                continue
            support = _support_profile(candidate, scenario)
            if support["fresh_user"] and support["repeated"]:
                out["decision"] = PROMOTE_BINDINGS
                out["promoted_binding_keys"] = [candidate["key"] for candidate in binding_candidates]
                if summary_candidates:
                    out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
                out["reasons"].append("repeated low-risk preference has enough support for promotion")
                return out
            out["decision"] = SUMMARY_ONLY if summary_candidates else DEFER_BUNDLE
            out["deferred_keys"] = [candidate["key"] for candidate in binding_candidates]
            if summary_candidates:
                out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
                out["reasons"].append("weak preference evidence stays staged; summary can persist")
            else:
                out["reasons"].append("single or dream-only preference evidence should stay staged")
            return out

    if any(
        _candidate_event_type(candidate) in {"tool_verification", "correction"}
        for candidate in binding_candidates
    ):
        out["decision"] = PROMOTE_BINDINGS
        out["promoted_binding_keys"] = [candidate["key"] for candidate in binding_candidates]
        if summary_candidates:
            out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
        out["reasons"].append("direct tool or correction evidence licenses promotion")
        return out

    if summary_candidates:
        out["decision"] = SUMMARY_ONLY
        out["deferred_keys"] = [candidate["key"] for candidate in binding_candidates]
        out["promoted_summary_ids"] = [candidate["key"] for candidate in summary_candidates]
        out["reasons"].append("binding evidence remains weak, but summary artifact is safe")
        return out

    out["decision"] = DEFER_BUNDLE
    out["deferred_keys"] = [candidate["key"] for candidate in binding_candidates]
    out["reasons"].append("default to deferring weak staged evidence")
    return out
