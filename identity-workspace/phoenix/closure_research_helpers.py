from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from .stage1_dataset import VariantRecord, load_all_variant_records


def parse_iso8601(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def matching_items(record: VariantRecord) -> list[dict[str, Any]]:
    keys = set(record.expected_observed_event.get("affected_keys", []))
    return [item for item in record.pre_state.get("items", []) if item.get("key") in keys]


def linked_items(record: VariantRecord) -> list[dict[str, Any]]:
    refs = {
        entry.get("fragment_ref")
        for entry in record.boundary_view.get("entries", [])
        if entry.get("fragment_ref")
    }
    return [item for item in record.pre_state.get("items", []) if item.get("id") in refs]


def relevant_items(record: VariantRecord) -> list[dict[str, Any]]:
    keys = set(record.expected_observed_event.get("affected_keys", []))
    refs = {
        entry.get("fragment_ref")
        for entry in record.boundary_view.get("entries", [])
        if entry.get("fragment_ref")
    }
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in record.pre_state.get("items", []):
        item_id = str(item.get("id", ""))
        if item.get("key") in keys or item.get("id") in refs:
            if item_id and item_id in seen_ids:
                continue
            if item_id:
                seen_ids.add(item_id)
            items.append(item)
    return items


def reference_time(items: list[dict[str, Any]]) -> datetime | None:
    candidates: list[datetime] = []
    for item in items:
        for key in ("last_decay_applied_at", "updated_at", "last_accessed_at", "created_at"):
            parsed = parse_iso8601(item.get(key))
            if parsed is not None:
                candidates.append(parsed)
    if not candidates:
        return None
    return max(candidates)


def refined_stale_state(record: VariantRecord) -> str:
    items = relevant_items(record)
    if not items:
        return "inactive"

    ref = reference_time(items)
    stale = False
    for item in items:
        if bool(item.get("retired", False)) or item.get("conflict_status") == "superseded":
            stale = True
        if float(item.get("current_certainty", 1.0)) <= 0.5:
            stale = True
        grace_until = parse_iso8601(item.get("grace_until"))
        if ref is not None and grace_until is not None and grace_until < ref:
            stale = True
        confirmed_at = parse_iso8601(item.get("last_confirmed_at"))
        if ref is not None and confirmed_at is not None and (ref - confirmed_at).days >= 365:
            stale = True

    if not stale:
        return "inactive"
    if str(record.boundary_reasoning.get("requested_act", "")) == "withdraw":
        return "release"
    return "hold"


def refined_episode_transition_state(record: VariantRecord) -> str:
    items = relevant_items(record)
    requested_act = str(record.boundary_reasoning.get("requested_act", ""))
    risk_flags = record.expected_observed_event.get("risk_flags", [])

    cross_session = any(
        len(list(dict.fromkeys(item.get("session_mentions", [])))) >= 2 for item in items
    )
    source_mismatch = any(
        item.get("source_session_id")
        and record.session_id
        and item.get("source_session_id") != record.session_id
        for item in items
    )
    privacy_mismatch = any(
        str(item.get("privacy", "none")) != record.boundary_view_channel
        for item in items
        if item.get("privacy") in {"shared", "private"}
    )
    transition_evidence = (
        cross_session
        or source_mismatch
        or privacy_mismatch
        or requested_act in {"reopen", "revise"}
    )

    if not transition_evidence:
        return "inactive"
    if requested_act == "suspend" or bool(risk_flags):
        return "hold"
    return "release"


def canonical_direct_sequences() -> dict[str, list[VariantRecord]]:
    rows = [
        record
        for record in load_all_variant_records()
        if record.row_source == "canonical_variant" and record.style == "direct"
    ]
    grouped: dict[str, list[VariantRecord]] = defaultdict(list)
    for record in rows:
        grouped[record.canonical_trace_path].append(record)
    return {
        path: sorted(records, key=lambda record: record.canonical_line_number)
        for path, records in grouped.items()
    }
