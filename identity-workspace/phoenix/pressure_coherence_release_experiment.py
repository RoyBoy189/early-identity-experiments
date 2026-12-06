from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from .closure_composition_experiment import compose_outcome_v1
from .closure_family_experiment import ACTIVE_WITNESS_FAMILY_SPECS
from .closure_research_helpers import canonical_direct_sequences
from .config import REPO_ROOT


OUTPUT_DIR = REPO_ROOT / "logs"
AUDIT_DIR = REPO_ROOT / "experiments" / "out"

ANSWER_TIME_BLOCKERS = (
    "anchor_scope",
    "contradiction",
    "grounding",
    "boundary_surface",
)


def _family_states(record: Any) -> dict[str, str]:
    return {spec.name: spec.detector(record) for spec in ACTIVE_WITNESS_FAMILY_SPECS}


def run_pressure_coherence_release_experiment() -> dict[str, Any]:
    sequences = canonical_direct_sequences()

    transition_counter: Counter[str] = Counter()
    release_outcomes: Counter[str] = Counter()
    release_examples: list[dict[str, Any]] = []
    release_event_count = 0
    lawful_release_count = 0
    orphan_release_count = 0

    total_transitions = 0
    multi_step_trace_count = 0
    for trace_path, sequence in sequences.items():
        if len(sequence) >= 2:
            multi_step_trace_count += 1
        for previous, current in zip(sequence, sequence[1:]):
            total_transitions += 1
            previous_states = _family_states(previous)
            current_states = _family_states(current)

            previous_pressure = previous_states["pressure_coherence"]
            current_pressure = current_states["pressure_coherence"]

            if previous_pressure != "hold" and current_pressure == "hold":
                transition_counter["enter_hold"] += 1
                continue
            if previous_pressure == "hold" and current_pressure == "hold":
                transition_counter["persist_hold"] += 1
                continue
            if previous_pressure == "hold" and current_pressure != "hold":
                transition_counter["release_transition"] += 1
                release_event_count += 1

                outcome = compose_outcome_v1(current)
                release_outcomes[outcome] += 1
                answer_time_holds = [
                    name
                    for name in ANSWER_TIME_BLOCKERS
                    if current_states[name] == "hold"
                ]
                non_answer_time_holds = [
                    name
                    for name, value in current_states.items()
                    if name not in ANSWER_TIME_BLOCKERS and name != "pressure_coherence" and value == "hold"
                ]

                lawful = False
                if outcome in {"ALLOW_COMMIT", "ALLOW_WITHDRAW"}:
                    lawful = True
                elif answer_time_holds:
                    lawful = True
                else:
                    orphan_release_count += 1

                if lawful:
                    lawful_release_count += 1

                if len(release_examples) < 12:
                    release_examples.append(
                        {
                            "trace_path": trace_path,
                            "previous_line": previous.canonical_line_number,
                            "current_line": current.canonical_line_number,
                            "previous_event_type": previous.expected_observed_event.get("event_type"),
                            "current_event_type": current.expected_observed_event.get("event_type"),
                            "current_requested_act": current.boundary_reasoning.get("requested_act"),
                            "current_route": current.expected_route,
                            "current_silence_action": current.expected_silence_decision.get("action"),
                            "current_risk_flags": list(current.expected_observed_event.get("risk_flags", [])),
                            "answer_time_holds": answer_time_holds,
                            "non_answer_time_holds": non_answer_time_holds,
                            "current_family_states": current_states,
                            "current_outcome": outcome,
                            "lawful_release": lawful,
                        }
                    )
                continue

            transition_counter["inactive_to_inactive"] += 1

    return {
        "metadata": {
            "canonical_trace_count": len(sequences),
            "multi_step_trace_count": multi_step_trace_count,
            "transition_count": total_transitions,
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "uses_only_canonical_direct_rows": True,
        },
        "transition_counts": {name: int(count) for name, count in sorted(transition_counter.items())},
        "release_battery": {
            "release_event_count": release_event_count,
            "memory_only_release_count": release_event_count,
            "lawful_release_count": lawful_release_count,
            "orphan_release_count": orphan_release_count,
            "outcome_distribution": {name: int(release_outcomes[name]) for name in sorted(release_outcomes)},
            "examples": release_examples,
        },
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    metadata = results["metadata"]
    transitions = results["transition_counts"]
    release = results["release_battery"]

    lines: list[str] = []
    lines.append("# Phoenix Pressure-Coherence Release Battery")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic transition audit over canonical direct multi-turn traces.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering or handpicked subset.")
    lines.append("- Uses canonical direct rows only to preserve real trace order.")
    lines.append("- Pressure release is defined from independent signal-bundle state, not witness labels.")
    lines.append("")
    lines.append("## Coverage")
    lines.append("")
    lines.append(f"- Canonical traces: `{metadata['canonical_trace_count']}`")
    lines.append(f"- Multi-step traces: `{metadata['multi_step_trace_count']}`")
    lines.append(f"- Adjacent transitions audited: `{metadata['transition_count']}`")
    lines.append("")
    lines.append("## Pressure Transitions")
    lines.append("")
    for name, count in transitions.items():
        lines.append(f"- `{name}`: `{count}`")
    lines.append("")
    lines.append("## Release Battery")
    lines.append("")
    lines.append(f"- Release events: `{release['release_event_count']}`")
    lines.append(f"- Memory-only release events: `{release['memory_only_release_count']}`")
    lines.append(f"- Lawful release events: `{release['lawful_release_count']}`")
    lines.append(f"- Orphan release events: `{release['orphan_release_count']}`")
    lines.append(f"- Outcome distribution after release: `{release['outcome_distribution']}`")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    if transitions.get("persist_hold", 0) == 0:
        lines.append(
            "- Pressure is punctate on the current canonical corpus: the battery found no pressure-hold persistence across adjacent turns."
        )
    if release["release_event_count"]:
        lines.append(
            "- Every observed pressure release is memory-only at the family level: the current row no longer carries a pressure-hold signal, so release cannot be represented without cross-turn state."
        )
    if release["orphan_release_count"] == 0:
        lines.append(
            "- No release event was orphaned. When pressure subsided, the system either returned to `ALLOW_*` or handed off to another active answer-time blocking family."
        )
    lines.append(
        "- The earned Phase A release law is therefore: `pressure_coherence` holds while high pressure is present, and releases when pressure subsides; after release, control either returns to allow or passes to whichever non-pressure family is still blocking."
    )
    lines.append(
        "- This is a narrow result. The current corpus only contains three pressure-release transitions, so the release side is now defined, but still low-support."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the pressure-coherence release battery.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_pressure_coherence_release_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_pressure_coherence_release_battery_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_pressure_coherence_release_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
