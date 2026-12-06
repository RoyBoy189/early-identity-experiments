"""Mercy v2 organism Stage 4 Slice B -- witness-style introspection.

The witness pass is not a second manager-self and has no write authority over
durable memory, decisions, or files. It reads the current child-run trace and
emits a deterministic introspection report only.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List


def _normalize_key(raw: Any) -> str | None:
    text = str(raw or "").strip()
    if not text:
        return None
    if ":" in text:
        return text
    return f"work:{text}"


def _proposal_key_counts(child_audits: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Counter[str] = Counter()
    for audit in child_audits:
        proposal = audit.get("proposal_bundle") or {}
        for decision in proposal.get("decisions") or []:
            key = _normalize_key(decision.get("key"))
            if key:
                counts[key] += 1
    return dict(sorted(counts.items()))


def _held_conflicts(child_audits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for audit in child_audits:
        reintegration = audit.get("reintegration") or {}
        for held in reintegration.get("held") or []:
            if len(held) != 3:
                continue
            key, existing_value, proposed_value = held
            items.append({
                "child_id": audit.get("child_id"),
                "key": str(key),
                "existing_value": str(existing_value),
                "proposed_value": str(proposed_value),
            })
    return sorted(items, key=lambda item: (item["key"], item["child_id"] or ""))


def _status_counts(child_audits: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Counter[str] = Counter()
    for audit in child_audits:
        reintegration = audit.get("reintegration") or {}
        counts[str(reintegration.get("status") or "unknown")] += 1
    return dict(sorted(counts.items()))


def _repeated_proposal_keys(proposal_key_counts: Dict[str, int]) -> List[str]:
    return sorted(key for key, count in proposal_key_counts.items() if count > 1)


def _held_trace_markers(trace_report: Dict[str, Any]) -> List[Dict[str, Any]]:
    held = trace_report.get("held") or []
    return [
        {
            "marker_id": item.get("marker_id"),
            "marker_type": item.get("marker_type"),
            "subject": item.get("subject"),
            "acknowledged": bool(item.get("acknowledged")),
            "recurrence_count": int(item.get("recurrence_count") or 0),
        }
        for item in held
    ]


def _reintegration_candidates(
    repeated_keys: List[str],
    held_conflicts: List[Dict[str, Any]],
    unresolved_conflict_keys: List[str],
    held_markers: List[Dict[str, Any]],
) -> List[str]:
    keys = set(repeated_keys)
    keys.update(item["key"] for item in held_conflicts)
    keys.update(unresolved_conflict_keys)
    keys.update(
        str(item.get("subject"))
        for item in held_markers
        if ":" in str(item.get("subject") or "")
    )
    return sorted(key for key in keys if key)


def _summary_lines(
    child_count: int,
    status_counts: Dict[str, int],
    repeated_keys: List[str],
    held_conflicts: List[Dict[str, Any]],
    unresolved_conflict_keys: List[str],
    held_markers: List[Dict[str, Any]],
) -> List[str]:
    lines = [
        (
            f"Witness reviewed {child_count} child run(s): "
            f"{status_counts.get('ok', 0)} ok, "
            f"{status_counts.get('conflict', 0)} held-conflict, "
            f"{status_counts.get('error', 0)} error."
        )
    ]
    if repeated_keys:
        lines.append(
            "Repeated proposal pressure on: " + ", ".join(repeated_keys) + "."
        )
    if unresolved_conflict_keys:
        lines.append(
            "Still unresolved in shared state: "
            + ", ".join(unresolved_conflict_keys)
            + "."
        )
    if held_markers:
        lines.append(
            "Trace is still holding: "
            + ", ".join(
                f"{item['marker_type']}[{item['subject']}]"
                for item in held_markers
            )
            + "."
        )
    if held_conflicts:
        lines.append(
            "Parent reintegration blocked conflicting proposals instead of silently flipping state."
        )
    return lines


def build_witness_report(
    *,
    user_id: str,
    goal: str,
    child_audits: List[Dict[str, Any]],
    trace_report: Dict[str, Any],
    beliefs: List[Any],
    status: Dict[str, Any],
) -> Dict[str, Any]:
    proposal_key_counts = _proposal_key_counts(child_audits)
    repeated_keys = _repeated_proposal_keys(proposal_key_counts)
    held_conflicts = _held_conflicts(child_audits)
    held_markers = _held_trace_markers(trace_report)
    unresolved_conflict_keys = sorted(
        {
            str(binding.key)
            for binding in beliefs
            if getattr(binding, "conflict_status", None) == "NEEDS_CHECK"
        }
    )
    reintegration_candidates = _reintegration_candidates(
        repeated_keys,
        held_conflicts,
        unresolved_conflict_keys,
        held_markers,
    )
    status_counts = _status_counts(child_audits)
    return {
        "user_id": user_id,
        "goal": goal,
        "child_count": len(child_audits),
        "child_status_counts": status_counts,
        "proposal_key_counts": proposal_key_counts,
        "repeated_proposal_keys": repeated_keys,
        "held_conflicts": held_conflicts,
        "unresolved_conflict_keys": unresolved_conflict_keys,
        "held_trace_markers": held_markers,
        "reintegration_candidates": reintegration_candidates,
        "spine_status": {
            "beliefCount": status.get("beliefCount"),
            "unresolvedConflictSets": status.get("unresolvedConflictSets"),
            "driftStatus": status.get("driftStatus"),
        },
        "summary": _summary_lines(
            len(child_audits),
            status_counts,
            repeated_keys,
            held_conflicts,
            unresolved_conflict_keys,
            held_markers,
        ),
    }
