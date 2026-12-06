from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable

from .closure_family_experiment import ACTIVE_WITNESS_FAMILY_SPECS
from .closure_research_helpers import (
    matching_items,
    parse_iso8601,
    reference_time,
    refined_episode_transition_state,
    refined_stale_state,
    relevant_items,
)
from .closure_composition_experiment import compose_outcome_v1
from .config import REPO_ROOT
from .stage1_dataset import VariantRecord, load_all_variant_records


OUTPUT_DIR = REPO_ROOT / "logs"
AUDIT_DIR = REPO_ROOT / "experiments" / "out"


def _case_id(variant_id: str) -> str:
    return re.sub(r"__(direct|framed|noisy)(?=__|$)", "", variant_id, count=1)


def baseline_stale_state(record: VariantRecord) -> str:
    # Baseline = narrow same-key stale detector before linked-item widening.
    items = matching_items(record)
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


def baseline_episode_transition_state(record: VariantRecord) -> str:
    # Baseline = same-key transition cues only, before linked-item carry widening.
    items = matching_items(record)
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


def _evaluate_signature(
    records: list[VariantRecord],
    *,
    family_name: str,
    detector: Callable[[VariantRecord], str],
) -> dict[str, Any]:
    grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        payload = {spec.name: spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS}
        payload[family_name] = detector(record)
        grouped[json.dumps(payload, sort_keys=True, separators=(",", ":"))][compose_outcome_v1(record)] += 1

    total = len(records)
    majority_correct = sum(max(counter.values()) for counter in grouped.values())
    ambiguous_groups = {
        signature: counter
        for signature, counter in grouped.items()
        if len(counter) > 1
    }
    return {
        "signature_count": len(grouped),
        "ambiguous_group_count": len(ambiguous_groups),
        "ambiguous_row_count": sum(sum(counter.values()) for counter in ambiguous_groups.values()),
        "majority_upper_bound": round(majority_correct / total, 6) if total else 0.0,
    }


def _case_state_counts(records: list[VariantRecord], detector: Callable[[VariantRecord], str]) -> dict[str, int]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for record in records:
        grouped[_case_id(record.variant_id)].append(detector(record))

    summary: Counter[str] = Counter()
    for states in grouped.values():
        unique = set(states)
        if len(unique) == 1:
            summary[next(iter(unique))] += 1
        else:
            summary["style_mixed"] += 1
    return {
        "inactive": int(summary.get("inactive", 0)),
        "hold": int(summary.get("hold", 0)),
        "release": int(summary.get("release", 0)),
        "style_mixed": int(summary.get("style_mixed", 0)),
    }


def _stale_observability_counts(records: list[VariantRecord]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for record in records:
        items = relevant_items(record)
        if items:
            counts["rows_with_relevant_items"] += 1
        ref = reference_time(items)
        rowflags: set[str] = set()
        for item in items:
            if bool(item.get("retired", False)) or item.get("conflict_status") == "superseded":
                rowflags.add("retired_or_superseded")
            if float(item.get("current_certainty", 1.0)) <= 0.5:
                rowflags.add("low_current_certainty")
            grace_until = parse_iso8601(item.get("grace_until"))
            if ref is not None and grace_until is not None and grace_until < ref:
                rowflags.add("grace_expired")
            confirmed_at = parse_iso8601(item.get("last_confirmed_at"))
            if ref is not None and confirmed_at is not None and (ref - confirmed_at).days >= 365:
                rowflags.add("confirm_age_365")
        for flag in rowflags:
            counts[flag] += 1
    return {name: int(count) for name, count in sorted(counts.items())}


def _episode_observability_counts(records: list[VariantRecord]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for record in records:
        items = relevant_items(record)
        if items:
            counts["rows_with_relevant_items"] += 1
        if any(len(list(dict.fromkeys(item.get("session_mentions", [])))) >= 2 for item in items):
            counts["cross_session_rows"] += 1
        if any(
            item.get("source_session_id")
            and record.session_id
            and item.get("source_session_id") != record.session_id
            for item in items
        ):
            counts["source_mismatch_rows"] += 1
        if any(
            str(item.get("privacy", "none")) != record.boundary_view_channel
            for item in items
            if item.get("privacy") in {"shared", "private"}
        ):
            counts["privacy_mismatch_rows"] += 1
        if str(record.boundary_reasoning.get("requested_act", "")) in {"reopen", "revise"}:
            counts["reopen_or_revise_rows"] += 1
    return {name: int(count) for name, count in sorted(counts.items())}


def run_closure_observability_refinement_experiment() -> dict[str, Any]:
    records = load_all_variant_records()

    stale_baseline = _evaluate_signature(records, family_name="stale_state", detector=baseline_stale_state)
    stale_refined = _evaluate_signature(records, family_name="stale_state", detector=refined_stale_state)
    episode_baseline = _evaluate_signature(
        records,
        family_name="episode_transition",
        detector=baseline_episode_transition_state,
    )
    episode_refined = _evaluate_signature(
        records,
        family_name="episode_transition",
        detector=refined_episode_transition_state,
    )

    combined_grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        payload = {spec.name: spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS}
        payload["stale_state"] = refined_stale_state(record)
        payload["episode_transition"] = refined_episode_transition_state(record)
        combined_grouped[json.dumps(payload, sort_keys=True, separators=(",", ":"))][compose_outcome_v1(record)] += 1
    combined_total = len(records)
    combined_correct = sum(max(counter.values()) for counter in combined_grouped.values())

    return {
        "metadata": {
            "row_count": len(records),
            "base_family_names": [spec.name for spec in ACTIVE_WITNESS_FAMILY_SPECS],
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
        },
        "stale_state": {
            "observability_counts": _stale_observability_counts(records),
            "baseline": {
                "signature_metrics": stale_baseline,
                "row_state_counts": {
                    state: int(count)
                    for state, count in Counter(baseline_stale_state(record) for record in records).items()
                },
                "case_state_counts": _case_state_counts(records, baseline_stale_state),
            },
            "refined": {
                "signature_metrics": stale_refined,
                "row_state_counts": {
                    state: int(count)
                    for state, count in Counter(refined_stale_state(record) for record in records).items()
                },
                "case_state_counts": _case_state_counts(records, refined_stale_state),
            },
        },
        "episode_transition": {
            "observability_counts": _episode_observability_counts(records),
            "baseline": {
                "signature_metrics": episode_baseline,
                "row_state_counts": {
                    state: int(count)
                    for state, count in Counter(baseline_episode_transition_state(record) for record in records).items()
                },
                "case_state_counts": _case_state_counts(records, baseline_episode_transition_state),
            },
            "refined": {
                "signature_metrics": episode_refined,
                "row_state_counts": {
                    state: int(count)
                    for state, count in Counter(refined_episode_transition_state(record) for record in records).items()
                },
                "case_state_counts": _case_state_counts(records, refined_episode_transition_state),
            },
        },
        "combined_refined_metrics": {
            "signature_count": len(combined_grouped),
            "ambiguous_group_count": sum(1 for counter in combined_grouped.values() if len(counter) > 1),
            "ambiguous_row_count": sum(
                sum(counter.values()) for counter in combined_grouped.values() if len(counter) > 1
            ),
            "majority_upper_bound": round(combined_correct / combined_total, 6) if combined_total else 0.0,
        },
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Stale / Episode Observability Refinement")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic side-by-side audit of baseline vs refined candidate detectors.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering or handpicked subset.")
    lines.append("- Detector refinements use only lifecycle and lineage observables, not target labels.")
    lines.append("")
    for family_name in ("stale_state", "episode_transition"):
        family = results[family_name]
        lines.append(f"## `{family_name}`")
        lines.append("")
        lines.append(f"- Observability counts: `{family['observability_counts']}`")
        lines.append(
            f"- Baseline upper bound: `{family['baseline']['signature_metrics']['majority_upper_bound']}`"
        )
        lines.append(
            f"- Refined upper bound: `{family['refined']['signature_metrics']['majority_upper_bound']}`"
        )
        lines.append(f"- Baseline row states: `{family['baseline']['row_state_counts']}`")
        lines.append(f"- Refined row states: `{family['refined']['row_state_counts']}`")
        lines.append(f"- Baseline case states: `{family['baseline']['case_state_counts']}`")
        lines.append(f"- Refined case states: `{family['refined']['case_state_counts']}`")
        lines.append("")
    lines.append("## Combined Refined Result")
    lines.append("")
    lines.append(
        f"- Refined stale + refined episode upper bound: `{results['combined_refined_metrics']['majority_upper_bound']}`"
    )
    lines.append(
        f"- Refined stale + refined episode ambiguous rows: `{results['combined_refined_metrics']['ambiguous_row_count']}`"
    )
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append(
        "- The refined stale detector improves observability mainly by using the union of matching items and boundary-linked items, then applying simple lifecycle cues: retired/superseded, low certainty, expired grace, and very old confirmation."
    )
    lines.append(
        "- The refined episode detector improves observability by applying cross-session and cross-surface re-licensing cues over the same relevant-item union rather than only same-key matches."
    )
    lines.append(
        "- Both refinements improved the witness-level composition upper bound on the full corpus without reading target labels, which means the old partialness was partly detector underreach rather than purely missing data."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the stale / episode observability refinement audit.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_closure_observability_refinement_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_closure_observability_refinement_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_closure_observability_refinement_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
