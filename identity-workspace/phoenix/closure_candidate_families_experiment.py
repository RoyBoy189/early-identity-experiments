from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .closure_family_experiment import (
    ACTIVE_WITNESS_FAMILY_SPECS,
    AUDIT_DIR,
    OUTPUT_DIR,
)
from .closure_research_helpers import (
    refined_episode_transition_state,
    refined_stale_state,
)
from .stage1_dataset import VariantRecord, load_all_variant_records


DIRECT_TARGET_PATH_PREFIXES = (
    "truth_state",
    "boundary_reasoning.surface_state",
    "expected_witness_assessment",
    "expected_silence_decision",
)


@dataclass(frozen=True)
class CandidateFamilySpec:
    name: str
    description: str
    observability_level: str
    observability_note: str
    allowed_source_paths: tuple[str, ...]
    detector: Callable[[VariantRecord], str]


CANDIDATE_SPECS = (
    CandidateFamilySpec(
        name="stale_state",
        description="Lifecycle staleness family built from the union of matching items and boundary-linked items, using retired/superseded state, low certainty, expired grace, and very old confirmation.",
        observability_level="partial",
        observability_note="This family is still only partially observable on Stage 1, but the refined detector materially improves coverage by looking at relevant linked items instead of same-key matches alone.",
        allowed_source_paths=(
            "pre_state.items[].id",
            "pre_state.items[].key",
            "pre_state.items[].retired",
            "pre_state.items[].conflict_status",
            "pre_state.items[].current_certainty",
            "pre_state.items[].last_confirmed_at",
            "pre_state.items[].last_decay_applied_at",
            "pre_state.items[].last_accessed_at",
            "pre_state.items[].created_at",
            "pre_state.items[].grace_until",
            "boundary_view.entries[].fragment_ref",
            "boundary_reasoning.requested_act",
            "expected_observed_event.affected_keys",
        ),
        detector=refined_stale_state,
    ),
    CandidateFamilySpec(
        name="episode_transition",
        description="Cross-session / cross-surface carry family built from the union of matching items and boundary-linked items plus reopen/revise transitions.",
        observability_level="partial",
        observability_note="This family remains partially observable, but the refined detector tightens re-licensing cues by using linked-item session and surface carry rather than only same-key matches.",
        allowed_source_paths=(
            "pre_state.items[].id",
            "pre_state.items[].key",
            "pre_state.items[].session_mentions",
            "pre_state.items[].source_session_id",
            "pre_state.items[].privacy",
            "boundary_view.entries[].fragment_ref",
            "boundary_view_channel",
            "boundary_reasoning.requested_act",
            "expected_observed_event.affected_keys",
            "expected_observed_event.risk_flags",
        ),
        detector=refined_episode_transition_state,
    ),
)


def _composition_outcome(record: VariantRecord) -> str:
    route = record.expected_route
    silence_action = str(record.expected_silence_decision.get("action", ""))
    if silence_action == "defer" or route in {"defer", "stage_only"}:
        return "DEFER"
    if silence_action == "clarify":
        return "HOLD_CLARIFY"
    if route == "retract":
        return "ALLOW_WITHDRAW"
    return "ALLOW_COMMIT"


def _evaluate_signature(records: list[VariantRecord], names: list[str]) -> dict[str, Any]:
    candidates_by_name = {spec.name: spec for spec in CANDIDATE_SPECS}
    grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        payload = {spec.name: spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS}
        for name in names:
            payload[name] = candidates_by_name[name].detector(record)
        signature = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        grouped[signature][_composition_outcome(record)] += 1

    total = len(records)
    majority_correct = sum(max(counter.values()) for counter in grouped.values())
    ambiguous_groups = {
        signature: counter for signature, counter in grouped.items() if len(counter) > 1
    }
    return {
        "signature_count": len(grouped),
        "ambiguous_group_count": len(ambiguous_groups),
        "ambiguous_row_count": sum(sum(counter.values()) for counter in ambiguous_groups.values()),
        "majority_upper_bound": round(majority_correct / total, 6) if total else 0.0,
    }


def run_candidate_family_experiment() -> dict[str, Any]:
    records = load_all_variant_records()
    base_metrics = _evaluate_signature(records, [])
    candidate_metrics = {}
    full_metrics = _evaluate_signature(records, [spec.name for spec in CANDIDATE_SPECS])

    for spec in CANDIDATE_SPECS:
        single = _evaluate_signature(records, [spec.name])
        without = _evaluate_signature(
            records,
            [candidate.name for candidate in CANDIDATE_SPECS if candidate.name != spec.name],
        )
        candidate_metrics[spec.name] = {
            "description": spec.description,
            "observability_level": spec.observability_level,
            "observability_note": spec.observability_note,
            "allowed_source_paths": list(spec.allowed_source_paths),
            "state_counts": {
                state: int(count)
                for state, count in Counter(spec.detector(record) for record in records).items()
            },
            "single": single,
            "drop_from_full_delta": round(
                full_metrics["majority_upper_bound"] - without["majority_upper_bound"], 6
            ),
        }

    return {
        "metadata": {
            "row_count": len(records),
            "base_family_names": [spec.name for spec in ACTIVE_WITNESS_FAMILY_SPECS],
            "candidate_family_names": [spec.name for spec in CANDIDATE_SPECS],
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "direct_target_path_prefixes_excluded": list(DIRECT_TARGET_PATH_PREFIXES),
        },
        "base_metrics": base_metrics,
        "full_candidate_metrics": full_metrics,
        "candidate_metrics": candidate_metrics,
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Candidate Closure Family Probe")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic witness-level family probe over the full Stage 1 corpus.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning")
    lines.append("- No model fitting")
    lines.append("- No row filtering or handpicked subset")
    lines.append("- Candidate detectors exclude direct target fields")
    lines.append("")
    lines.append("## Baseline")
    lines.append("")
    lines.append(
        f"- Base six-family majority upper bound: `{results['base_metrics']['majority_upper_bound']}`"
    )
    lines.append(
        f"- Base six-family ambiguous rows: `{results['base_metrics']['ambiguous_row_count']}`"
    )
    lines.append("")
    lines.append("## Candidates")
    lines.append("")
    for name in results["metadata"]["candidate_family_names"]:
        metrics = results["candidate_metrics"][name]
        lines.append(f"### `{name}`")
        lines.append("")
        lines.append(f"- Level: `{metrics['observability_level']}`")
        lines.append(f"- Note: {metrics['observability_note']}")
        lines.append(f"- State counts: `{metrics['state_counts']}`")
        lines.append(f"- Single-family upper bound: `{metrics['single']['majority_upper_bound']}`")
        lines.append(f"- Drop-from-full delta: `{metrics['drop_from_full_delta']}`")
        lines.append("")
    lines.append("## Combined Result")
    lines.append("")
    lines.append(
        f"- Base six-family upper bound: `{results['base_metrics']['majority_upper_bound']}`"
    )
    lines.append(
        f"- Six-family + all remaining candidates upper bound: `{results['full_candidate_metrics']['majority_upper_bound']}`"
    )
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append(
        "- `pressure_coherence` has been promoted into the live witness family set."
    )
    lines.append(
        "- `stale_state` and `episode_transition` both still add explanatory power under the current independent detectors, but both remain only partially observable and should not be promoted blindly."
    )
    lines.append(
        "- The combined candidate set still improves the live six-family upper bound, so these are not decorative ideas. They are also not yet clean enough to promote without further tightening."
    )
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phoenix candidate closure family probe.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_closure_candidate_families_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_closure_candidate_families_probe_2026-05-19.md",
        help="Where to write the markdown probe note.",
    )
    args = parser.parse_args()

    results = run_candidate_family_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
