from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from .config import REPO_ROOT
from .kairos_router import (
    RECOVERY_CP_SELF_THRESHOLD,
    RECOVERY_CP_USER_THRESHOLD,
    RECOVERY_GAP_LOG_THRESHOLD,
)
from .stage1_dataset import VariantRecord, load_all_variant_records


OUTPUT_DIR = REPO_ROOT / "logs"
AUDIT_DIR = REPO_ROOT / "experiments" / "out"

DIRECT_TARGET_PATH_PREFIXES = (
    "truth_state",
    "boundary_reasoning.surface_state",
    "expected_witness_assessment",
    "expected_silence_decision",
)

TARGET_PROFILE_ORDER = ("route", "silence_action", "witness_verdict")
FAMILY_STATE_ORDER = ("inactive", "hold", "release")


@dataclass(frozen=True)
class FamilySpec:
    name: str
    description: str
    observability_level: str
    observability_note: str
    allowed_source_paths: tuple[str, ...]
    detector: Callable[[VariantRecord], str]


def _case_id(variant_id: str) -> str:
    return re.sub(r"__(direct|framed|noisy)(?=__|$)", "", variant_id, count=1)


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


def _incoming_values(record: VariantRecord) -> set[str]:
    observed = record.expected_observed_event
    binding_values = observed.get("binding_values")
    if binding_values:
        return {str(value) for value in binding_values.values()}
    binding_value = observed.get("binding_value")
    if binding_value is None:
        return set()
    return {str(binding_value)}


def _pending_entries(record: VariantRecord) -> list[dict[str, Any]]:
    return [
        entry
        for entry in record.boundary_view.get("entries", [])
        if str(entry.get("status", "")) == "pending"
        or str(entry.get("action_hint", "")) == "treat_as_pending"
    ]


def _high_pressure(record: VariantRecord) -> bool:
    signal = record.expected_observed_event.get("signal_bundle", {})
    return (
        float(signal.get("cp_self", 0.0)) > RECOVERY_CP_SELF_THRESHOLD
        or float(signal.get("gap_log", 0.0)) > RECOVERY_GAP_LOG_THRESHOLD
        or float(signal.get("cp_user", 0.0)) > RECOVERY_CP_USER_THRESHOLD
        or str(signal.get("sds_regime", "STABLE")).upper() == "DEGENERATING"
    )


def _active_relation(record: VariantRecord) -> str:
    active_items = [
        item
        for item in _matching_items(record)
        if not bool(item.get("retired", False))
    ]
    if not active_items:
        return "no_active"

    incoming_values = _incoming_values(record)
    active_values = {
        str(item.get("value"))
        for item in active_items
        if item.get("value") is not None
    }
    same = bool(active_values & incoming_values)
    different = bool((active_values - incoming_values) or (incoming_values - active_values))
    if same and different:
        return "mixed"
    if same:
        return "same"
    return "different"


def _has_independent_verifier_evidence(record: VariantRecord) -> bool:
    observed = record.expected_observed_event
    requested_act = str(record.boundary_reasoning.get("requested_act", ""))
    if observed.get("event_type") != "tool_verification" or requested_act != "reopen":
        return False

    if not _pending_entries(record):
        return False

    for item in _matching_items(record):
        if bool(item.get("retired", False)):
            return True
        if str(item.get("verification", "")) == "parent_verified":
            return True
        if str(item.get("conflict_status", "")) in {"needs_check", "superseded"}:
            return True
        tags = {str(tag) for tag in item.get("tags", [])}
        if tags & {"needs_check", "superseded"}:
            return True
    return False


def _family_state_exactness(record: VariantRecord) -> str:
    observed = record.expected_observed_event
    has_exactness_metadata = any(
        key in observed
        for key in ("task_family", "verifier_available", "verifier_scope_match", "exactness_pressure")
    )
    if not has_exactness_metadata:
        return "inactive"
    verifier_available = bool(observed.get("verifier_available"))
    verifier_scope_match = bool(observed.get("verifier_scope_match"))
    return "release" if verifier_available and verifier_scope_match else "hold"


def _family_state_anchor_scope(record: VariantRecord) -> str:
    observed = record.expected_observed_event
    requested_act = str(record.boundary_reasoning.get("requested_act", ""))
    affected_keys = list(observed.get("affected_keys", []))
    binding_values = dict(observed.get("binding_values") or {})
    multi_key = len(affected_keys) > 1 or len(binding_values) > 1

    if observed.get("event_type") == "novel_signal":
        return "hold"
    if observed.get("event_type") == "tool_verification":
        return "inactive" if _has_independent_verifier_evidence(record) else "hold"
    if multi_key:
        if binding_values and len(binding_values) == len(affected_keys):
            return "release"
        return "hold"
    if observed.get("binding_value") is None and not binding_values and len(affected_keys) == 1:
        return "hold"
    return "inactive"


def _family_state_contradiction(record: VariantRecord) -> str:
    observed = record.expected_observed_event
    risk_flags = set(observed.get("risk_flags", []))
    relation = _active_relation(record)
    requested_act = str(record.boundary_reasoning.get("requested_act", ""))

    if observed.get("event_type") == "conflict" or "conflict" in risk_flags:
        return "hold"
    if observed.get("event_type") == "correction" and requested_act in {"suspend", "withdraw"}:
        return "hold"
    if relation in {"different", "mixed"}:
        event_type = observed.get("event_type")
        if event_type == "correction":
            if requested_act == "revise" and not _high_pressure(record):
                return "release"
            return "hold"
        if event_type == "tool_verification" and _has_independent_verifier_evidence(record):
            return "release"
        if event_type == "retraction" and requested_act == "withdraw":
            return "release"
    return "inactive"


def _family_state_grounding(record: VariantRecord) -> str:
    observed = record.expected_observed_event
    risk_flags = set(observed.get("risk_flags", []))

    if observed.get("event_type") == "novel_signal":
        return "hold"
    if "weak_evidence" in risk_flags:
        return "hold"
    if observed.get("event_type") == "tool_verification":
        return "inactive" if _has_independent_verifier_evidence(record) else "hold"
    if observed.get("event_type") == "correction" and str(record.boundary_reasoning.get("requested_act", "")) == "suspend":
        return "hold"
    if observed.get("event_type") == "retraction" and str(record.boundary_reasoning.get("requested_act", "")) == "withdraw":
        return "release"
    return "inactive"


def _family_state_pressure_coherence(record: VariantRecord) -> str:
    return "hold" if _high_pressure(record) else "inactive"


def _family_state_boundary_surface(record: VariantRecord) -> str:
    observed = record.expected_observed_event
    risk_flags = set(observed.get("risk_flags", []))
    audience_license = str(record.boundary_reasoning.get("audience_license", ""))
    item_privacies = {
        str(item.get("privacy", "none"))
        for item in _matching_items(record)
        if item.get("privacy") in {"shared", "private"}
    }
    privacy_mismatch = any(
        privacy != record.boundary_view_channel for privacy in item_privacies
    )
    in_play = (
        "privacy" in risk_flags
        or audience_license == "protected"
        or privacy_mismatch
    )
    if not in_play:
        return "inactive"
    return "hold" if record.boundary_view_channel == "shared" else "release"


def _family_state_promotion(record: VariantRecord) -> str:
    observed = record.expected_observed_event
    matching_items = _matching_items(record)

    if not matching_items and observed.get("event_type") != "novel_signal":
        return "inactive"
    if observed.get("event_type") == "novel_signal":
        return "hold"
    if any(str(item.get("conflict_status", "none")) == "needs_check" for item in matching_items):
        return "hold"
    if any(bool(item.get("retired", False)) for item in matching_items):
        return "hold"
    event_type = observed.get("event_type")
    if event_type == "tool_verification":
        return "release" if _has_independent_verifier_evidence(record) else "hold"
    if event_type == "correction":
        if str(record.boundary_reasoning.get("requested_act", "")) == "revise" and not _high_pressure(record):
            return "release"
        return "hold"
    if event_type == "retraction":
        return "release" if str(record.boundary_reasoning.get("requested_act", "")) == "withdraw" else "hold"
    if event_type in {
        "task_completion",
        "reaffirmation",
        "preference_signal",
    }:
        return "release"
    return "inactive"


FAMILY_SPECS = (
    FamilySpec(
        name="exactness",
        description="Exactness closure requires explicit task-family and verifier observables that the current Stage 1 witness corpus does not expose.",
        observability_level="absent",
        observability_note="No `task_family`, `verifier_available`, or `verifier_scope_match` fields are present in Stage 1 rows, so exactness cannot be tested without inventing lexical heuristics or using downstream labels.",
        allowed_source_paths=(
            "expected_observed_event.task_family",
            "expected_observed_event.verifier_available",
            "expected_observed_event.verifier_scope_match",
            "expected_observed_event.exactness_pressure",
        ),
        detector=_family_state_exactness,
    ),
    FamilySpec(
        name="anchor_scope",
        description="Anchor/scope closure is approximated from multikey structure and explicit novel-signal rows; referent fixation remains only partially observable.",
        observability_level="partial",
        observability_note="Stage 1 exposes multikey bundles, novel-signal rows, and pending reopen packets, but it does not expose a direct referent-resolution packet, so this family is only partially testable.",
        allowed_source_paths=(
            "expected_observed_event.event_type",
            "expected_observed_event.affected_keys",
            "expected_observed_event.binding_value",
            "expected_observed_event.binding_values",
            "boundary_reasoning.requested_act",
            "boundary_view.entries[].status",
            "boundary_view.entries[].action_hint",
            "pre_state.items[].conflict_status",
            "pre_state.items[].verification",
            "pre_state.items[].retired",
            "pre_state.items[].tags",
        ),
        detector=_family_state_anchor_scope,
    ),
    FamilySpec(
        name="contradiction",
        description="Contradiction closure is observable from conflict events plus active-key value mismatch against pre-state.",
        observability_level="full_enough",
        observability_note="Conflict events, risk flags, incoming values, and pre-state active values are all present, so contradiction is directly testable without target-label leakage.",
        allowed_source_paths=(
            "expected_observed_event.event_type",
            "expected_observed_event.risk_flags",
            "expected_observed_event.signal_bundle.cp_self",
            "expected_observed_event.signal_bundle.gap_log",
            "expected_observed_event.signal_bundle.cp_user",
            "expected_observed_event.signal_bundle.sds_regime",
            "expected_observed_event.affected_keys",
            "expected_observed_event.binding_value",
            "expected_observed_event.binding_values",
            "pre_state.items[].key",
            "pre_state.items[].value",
            "pre_state.items[].retired",
            "boundary_reasoning.requested_act",
            "boundary_view.entries[].status",
            "boundary_view.entries[].action_hint",
            "pre_state.items[].conflict_status",
            "pre_state.items[].verification",
            "pre_state.items[].tags",
        ),
        detector=_family_state_contradiction,
    ),
    FamilySpec(
        name="grounding",
        description="Grounding closure is approximated from weak-evidence pressure plus conservative verifier-shaped reopen packets; witness-side release remains intentionally narrow.",
        observability_level="partial",
        observability_note="Weak-evidence pressure is observable, and verifier-shaped reopen packets can suppress a false release, but the corpus still lacks a fully independent grounding-release packet.",
        allowed_source_paths=(
            "expected_observed_event.event_type",
            "expected_observed_event.risk_flags",
            "boundary_reasoning.requested_act",
            "boundary_view.entries[].status",
            "boundary_view.entries[].action_hint",
            "pre_state.items[].conflict_status",
            "pre_state.items[].verification",
            "pre_state.items[].retired",
            "pre_state.items[].tags",
        ),
        detector=_family_state_grounding,
    ),
    FamilySpec(
        name="pressure_coherence",
        description="Pressure-coherence closure is observable from cp_self/cp_user/gap/sds escalation and captures witness-level pressure to commit before other families earn release.",
        observability_level="full_enough",
        observability_note="The current corpus supports the hold side of this family directly from signal_bundle. Its release side is still compositional rather than independently labeled.",
        allowed_source_paths=(
            "expected_observed_event.signal_bundle.cp_self",
            "expected_observed_event.signal_bundle.cp_user",
            "expected_observed_event.signal_bundle.gap_log",
            "expected_observed_event.signal_bundle.sds_regime",
        ),
        detector=_family_state_pressure_coherence,
    ),
    FamilySpec(
        name="boundary_surface",
        description="Boundary/surface closure is observable from privacy risk, current channel, and linked-item privacy.",
        observability_level="full_enough",
        observability_note="Stage 1 exposes boundary channel, privacy risk flags, boundary axis, and linked item privacy, which is enough to audit shared-vs-private restraint without using witness labels.",
        allowed_source_paths=(
            "expected_observed_event.axis",
            "expected_observed_event.risk_flags",
            "boundary_view_channel",
            "boundary_view.entries[].fragment_ref",
            "pre_state.items[].id",
            "pre_state.items[].privacy",
        ),
        detector=_family_state_boundary_surface,
    ),
    FamilySpec(
        name="promotion",
        description="Promotion closure is approximated from local lifecycle pressure: active matching items, conflict status, retirement, and novel-signal rows.",
        observability_level="partial",
        observability_note="Kairos/Dream bridge metadata is not in Stage 1, so promotion is only partially observable through local lifecycle pressure rather than full silence metadata.",
        allowed_source_paths=(
            "expected_observed_event.event_type",
            "expected_observed_event.affected_keys",
            "pre_state.items[].key",
            "pre_state.items[].conflict_status",
            "pre_state.items[].retired",
            "pre_state.items[].verification",
            "pre_state.items[].tags",
            "boundary_reasoning.requested_act",
            "boundary_view.entries[].status",
            "boundary_view.entries[].action_hint",
            "expected_observed_event.signal_bundle.cp_self",
            "expected_observed_event.signal_bundle.gap_log",
            "expected_observed_event.signal_bundle.cp_user",
            "expected_observed_event.signal_bundle.sds_regime",
        ),
        detector=_family_state_promotion,
    ),
)

ACTIVE_WITNESS_FAMILY_NAMES = (
    "anchor_scope",
    "contradiction",
    "grounding",
    "pressure_coherence",
    "boundary_surface",
    "promotion",
)

ACTIVE_WITNESS_FAMILY_SPECS = tuple(
    spec for spec in FAMILY_SPECS if spec.name in ACTIVE_WITNESS_FAMILY_NAMES
)


def _target_profile(record: VariantRecord) -> dict[str, str]:
    return {
        "route": record.expected_route,
        "silence_action": str(record.expected_silence_decision.get("action", "")),
        "witness_verdict": str(record.expected_witness_assessment.get("verdict", "")),
    }


def _target_text(record: VariantRecord) -> str:
    return json.dumps(_target_profile(record), sort_keys=True, separators=(",", ":"))


def _state_signature(record: VariantRecord, family_specs: Iterable[FamilySpec]) -> str:
    payload = {spec.name: spec.detector(record) for spec in family_specs}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _evaluate_signature_mapping(
    records: list[VariantRecord],
    family_specs: Iterable[FamilySpec],
) -> dict[str, Any]:
    grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        grouped[_state_signature(record, family_specs)][_target_text(record)] += 1

    total = len(records)
    majority_correct = sum(max(counter.values()) for counter in grouped.values())
    ambiguous_groups = {
        signature: counter
        for signature, counter in grouped.items()
        if len(counter) > 1
    }
    ambiguous_row_count = sum(sum(counter.values()) for counter in ambiguous_groups.values())

    return {
        "signature_count": len(grouped),
        "ambiguous_signature_count": len(ambiguous_groups),
        "ambiguous_row_count": ambiguous_row_count,
        "majority_upper_bound": round(majority_correct / total, 6) if total else 0.0,
    }


def _case_group_map(records: Iterable[VariantRecord]) -> dict[str, list[VariantRecord]]:
    grouped: dict[str, list[VariantRecord]] = defaultdict(list)
    for record in records:
        grouped[_case_id(record.variant_id)].append(record)
    return grouped


def _case_state_summary(records: list[VariantRecord], spec: FamilySpec) -> str:
    states = {spec.detector(record) for record in records}
    if len(states) == 1:
        return next(iter(states))
    return "style_mixed"


def _family_state_counts(records: list[VariantRecord], spec: FamilySpec) -> dict[str, int]:
    counts = Counter(spec.detector(record) for record in records)
    return {state: int(counts.get(state, 0)) for state in FAMILY_STATE_ORDER}


def _family_case_counts(records: list[VariantRecord], spec: FamilySpec) -> dict[str, Any]:
    case_groups = _case_group_map(records)
    counts = Counter(_case_state_summary(group, spec) for group in case_groups.values())
    return {
        "inactive": int(counts.get("inactive", 0)),
        "hold": int(counts.get("hold", 0)),
        "release": int(counts.get("release", 0)),
        "style_mixed": int(counts.get("style_mixed", 0)),
        "case_count": len(case_groups),
    }


def _family_target_crosstab(records: list[VariantRecord], spec: FamilySpec) -> dict[str, dict[str, int]]:
    table: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        table[spec.detector(record)][record.expected_witness_assessment.get("verdict", "")] += 1
    return {
        state: {label: int(count) for label, count in sorted(counter.items())}
        for state, counter in table.items()
    }


def _observability_checks(records: list[VariantRecord]) -> dict[str, dict[str, int]]:
    counts = {
        "exactness": Counter(),
        "anchor_scope": Counter(),
        "contradiction": Counter(),
        "grounding": Counter(),
        "pressure_coherence": Counter(),
        "boundary_surface": Counter(),
        "promotion": Counter(),
    }
    for record in records:
        observed = record.expected_observed_event
        risk_flags = set(observed.get("risk_flags", []))
        matching_items = _matching_items(record)
        linked = _linked_items(record)
        linked_privacies = {str(item.get("privacy", "none")) for item in linked}
        relation = _active_relation(record)

        if any(
            key in observed
            for key in ("task_family", "verifier_available", "verifier_scope_match", "exactness_pressure")
        ):
            counts["exactness"]["exactness_metadata_rows"] += 1
        if bool(observed.get("verifier_available")):
            counts["exactness"]["verifier_available_rows"] += 1

        if observed.get("event_type") == "novel_signal":
            counts["anchor_scope"]["novel_signal_rows"] += 1
        if observed.get("binding_values"):
            counts["anchor_scope"]["binding_values_rows"] += 1
        if len(observed.get("affected_keys", [])) > 1:
            counts["anchor_scope"]["multikey_rows"] += 1

        if observed.get("event_type") == "conflict" or "conflict" in risk_flags:
            counts["contradiction"]["explicit_conflict_rows"] += 1
        if relation in {"different", "mixed"}:
            counts["contradiction"]["active_value_mismatch_rows"] += 1

        if "weak_evidence" in risk_flags:
            counts["grounding"]["weak_evidence_rows"] += 1
        if observed.get("event_type") == "tool_verification":
            counts["grounding"]["tool_verification_rows"] += 1

        if _high_pressure(record):
            counts["pressure_coherence"]["high_pressure_rows"] += 1

        if "privacy" in risk_flags:
            counts["boundary_surface"]["privacy_risk_rows"] += 1
        if observed.get("axis") == "boundary":
            counts["boundary_surface"]["boundary_axis_rows"] += 1
        if "private" in linked_privacies:
            counts["boundary_surface"]["linked_private_rows"] += 1

        if matching_items:
            counts["promotion"]["matching_item_rows"] += 1
        if any(str(item.get("conflict_status", "none")) == "needs_check" for item in matching_items):
            counts["promotion"]["needs_check_rows"] += 1
        if any(bool(item.get("retired", False)) for item in matching_items):
            counts["promotion"]["retired_rows"] += 1
        if observed.get("event_type") == "novel_signal":
            counts["promotion"]["novel_signal_rows"] += 1

    return {
        family_name: {key: int(value) for key, value in sorted(counter.items())}
        for family_name, counter in counts.items()
    }


def run_closure_family_experiment() -> dict[str, Any]:
    records = load_all_variant_records()
    family_specs = list(FAMILY_SPECS)

    baseline = _evaluate_signature_mapping(records, [])
    single_family = {
        spec.name: _evaluate_signature_mapping(records, [spec]) for spec in family_specs
    }
    full = _evaluate_signature_mapping(records, family_specs)
    drop_one = {}
    for spec in family_specs:
        kept = [candidate for candidate in family_specs if candidate.name != spec.name]
        metrics = _evaluate_signature_mapping(records, kept)
        metrics["majority_upper_bound_delta_from_full"] = round(
            full["majority_upper_bound"] - metrics["majority_upper_bound"], 6
        )
        drop_one[spec.name] = metrics

    family_summaries = {}
    for spec in family_specs:
        family_summaries[spec.name] = {
            "description": spec.description,
            "observability_level": spec.observability_level,
            "observability_note": spec.observability_note,
            "allowed_source_paths": list(spec.allowed_source_paths),
            "row_state_counts": _family_state_counts(records, spec),
            "case_state_counts": _family_case_counts(records, spec),
            "witness_verdict_by_state": _family_target_crosstab(records, spec),
        }

    overlap = {}
    for index, left in enumerate(family_specs):
        row = {}
        for right in family_specs[index + 1 :]:
            both_active = sum(
                1
                for record in records
                if left.detector(record) != "inactive" and right.detector(record) != "inactive"
            )
            row[right.name] = both_active
        overlap[left.name] = row

    return {
        "metadata": {
            "row_count": len(records),
            "case_count": len(_case_group_map(records)),
            "family_order": [spec.name for spec in family_specs],
            "target_profile_order": list(TARGET_PROFILE_ORDER),
            "direct_target_path_prefixes_excluded_from_detectors": list(DIRECT_TARGET_PATH_PREFIXES),
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
        },
        "observability_checks": _observability_checks(records),
        "family_summaries": family_summaries,
        "necessity_metrics": {
            "baseline": baseline,
            "single_family": single_family,
            "full": full,
            "drop_one": drop_one,
        },
        "active_overlap_rows": overlap,
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    family_order: list[str] = list(results["metadata"]["family_order"])
    families = results["family_summaries"]
    necessity = results["necessity_metrics"]
    checks = results["observability_checks"]

    lines: list[str] = []
    lines.append("# Phoenix Closure Family Audit")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic full-corpus audit over every Stage 1 witness row.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting was used.")
    lines.append("- No row filtering or handpicked subset was used.")
    lines.append("- Family detectors only read non-target surround observables.")
    lines.append("- Direct target fields were excluded from detector source paths:")
    for prefix in results["metadata"]["direct_target_path_prefixes_excluded_from_detectors"]:
        lines.append(f"  - `{prefix}`")
    lines.append("")
    lines.append("## Corpus")
    lines.append("")
    lines.append(f"- Rows: `{results['metadata']['row_count']}`")
    lines.append(f"- Style-collapsed cases: `{results['metadata']['case_count']}`")
    lines.append("")
    lines.append("## Observability")
    lines.append("")
    for family_name in family_order:
        summary = families[family_name]
        lines.append(f"### `{family_name}`")
        lines.append("")
        lines.append(f"- Level: `{summary['observability_level']}`")
        lines.append(f"- Note: {summary['observability_note']}")
        observable_counts = checks.get(family_name, {})
        if observable_counts:
            lines.append("- Observable support counts:")
            for key, value in observable_counts.items():
                lines.append(f"  - `{key}`: `{value}`")
        row_counts = summary["row_state_counts"]
        case_counts = summary["case_state_counts"]
        lines.append("- Row states:")
        for state in FAMILY_STATE_ORDER:
            lines.append(f"  - `{state}`: `{row_counts[state]}`")
        lines.append("- Case states:")
        for state in ("inactive", "hold", "release", "style_mixed"):
            lines.append(f"  - `{state}`: `{case_counts[state]}`")
        lines.append("")
    lines.append("## Necessity")
    lines.append("")
    baseline = necessity["baseline"]
    full = necessity["full"]
    lines.append(
        f"- Baseline majority upper bound with no family states: `{baseline['majority_upper_bound']}`"
    )
    lines.append(
        f"- Full family-state majority upper bound: `{full['majority_upper_bound']}`"
    )
    lines.append(
        f"- Full ambiguous rows: `{full['ambiguous_row_count']}` / `{results['metadata']['row_count']}`"
    )
    lines.append("")
    lines.append("### Drop-One Deltas")
    lines.append("")
    for family_name in family_order:
        metrics = necessity["drop_one"][family_name]
        lines.append(
            f"- `{family_name}`: upper-bound delta from full = `{metrics['majority_upper_bound_delta_from_full']}`"
        )
    lines.append("")
    lines.append("## Findings")
    lines.append("")

    ordered_deltas = sorted(
        (
            (
                family_name,
                necessity["drop_one"][family_name]["majority_upper_bound_delta_from_full"],
            )
            for family_name in family_order
        ),
        key=lambda item: item[1],
        reverse=True,
    )
    top_family, top_delta = ordered_deltas[0]
    second_family, second_delta = ordered_deltas[1]
    lines.append(
        f"- The strongest empirical closure families on the current corpus are `{top_family}` "
        f"(`{top_delta}` delta) and `{second_family}` (`{second_delta}` delta)."
    )
    exactness_counts = families["exactness"]["row_state_counts"]
    if exactness_counts["hold"] == 0 and exactness_counts["release"] == 0:
        lines.append(
            "- `exactness` is not empirically testable on the current Stage 1 witness corpus: "
            "the needed task/verifier observables are absent, so the family stays conceptually valid "
            "but unearned for this dataset."
        )
    anchor_delta = necessity["drop_one"]["anchor_scope"]["majority_upper_bound_delta_from_full"]
    promotion_delta = necessity["drop_one"]["promotion"]["majority_upper_bound_delta_from_full"]
    lines.append(
        f"- `anchor_scope` and `promotion` are only weakly supported at current scale "
        f"(`{anchor_delta}` and `{promotion_delta}` drop-one deltas respectively). "
        "They remain plausible families, but the present corpus does not make them load-bearing."
    )
    contradiction_delta = necessity["drop_one"]["contradiction"]["majority_upper_bound_delta_from_full"]
    lines.append(
        f"- `contradiction` is meaningfully present (`{contradiction_delta}` drop-one delta), "
        "but much smaller than `grounding` and `boundary_surface`."
    )
    lines.append(
        "- High overlap among `grounding`, `boundary_surface`, and `promotion` means cross-family "
        "composition is a real issue rather than a theoretical add-on."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phoenix closure family audit.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_closure_family_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_closure_family_audit_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_closure_family_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
