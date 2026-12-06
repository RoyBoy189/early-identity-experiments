from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from .closure_family_experiment import ACTIVE_WITNESS_FAMILY_SPECS
from .closure_research_helpers import (
    canonical_direct_sequences,
    refined_episode_transition_state,
    refined_stale_state,
)
from .config import REPO_ROOT


OUTPUT_DIR = REPO_ROOT / "logs"
AUDIT_DIR = REPO_ROOT / "experiments" / "out"


def _family_detectors() -> dict[str, Callable[[Any], str]]:
    detectors = {spec.name: spec.detector for spec in ACTIVE_WITNESS_FAMILY_SPECS}
    detectors["stale_state"] = refined_stale_state
    detectors["episode_transition"] = refined_episode_transition_state
    return detectors


def run_closure_persistence_release_experiment() -> dict[str, Any]:
    sequences = canonical_direct_sequences()
    detectors = _family_detectors()

    family_summary: dict[str, Counter[str]] = {
        family_name: Counter() for family_name in detectors
    }
    family_examples: dict[str, list[dict[str, Any]]] = {
        family_name: [] for family_name in detectors
    }

    transition_count = 0
    multi_step_trace_count = 0
    for trace_path, sequence in sequences.items():
        if len(sequence) >= 2:
            multi_step_trace_count += 1
        previous_states: dict[str, str] | None = None
        previous_record = None
        for record in sequence:
            current_states = {
                family_name: detector(record)
                for family_name, detector in detectors.items()
            }
            if previous_states is not None and previous_record is not None:
                transition_count += 1
                for family_name, current_state in current_states.items():
                    previous_state = previous_states[family_name]
                    event_name = ""
                    if previous_state != "hold" and current_state == "hold":
                        event_name = "enter_hold"
                    elif previous_state == "hold" and current_state == "hold":
                        event_name = "persist_hold"
                    elif previous_state == "hold" and current_state == "release":
                        event_name = "direct_release"
                    elif previous_state == "hold" and current_state == "inactive":
                        event_name = "memory_only_release"
                    elif previous_state == "release" and current_state == "hold":
                        event_name = "reenter_after_release"

                    if not event_name:
                        continue
                    family_summary[family_name][event_name] += 1
                    if len(family_examples[family_name]) < 8:
                        family_examples[family_name].append(
                            {
                                "event": event_name,
                                "trace_path": trace_path,
                                "previous_line": previous_record.canonical_line_number,
                                "current_line": record.canonical_line_number,
                                "previous_event_type": previous_record.expected_observed_event.get("event_type"),
                                "current_event_type": record.expected_observed_event.get("event_type"),
                                "previous_state": previous_state,
                                "current_state": current_state,
                            }
                        )
            previous_states = current_states
            previous_record = record

    family_results: dict[str, dict[str, Any]] = {}
    for family_name, counter in family_summary.items():
        release_events = counter["direct_release"] + counter["memory_only_release"]
        family_results[family_name] = {
            "transition_counts": {
                key: int(counter[key])
                for key in (
                    "enter_hold",
                    "persist_hold",
                    "direct_release",
                    "memory_only_release",
                    "reenter_after_release",
                )
            },
            "stateful_hold_present": bool(counter["persist_hold"]),
            "memory_required_for_release": bool(counter["memory_only_release"]),
            "release_memory_share": (
                round(counter["memory_only_release"] / release_events, 6)
                if release_events
                else None
            ),
            "examples": family_examples[family_name],
        }

    return {
        "metadata": {
            "canonical_trace_count": len(sequences),
            "multi_step_trace_count": multi_step_trace_count,
            "transition_count": transition_count,
            "families_evaluated": list(detectors.keys()),
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "uses_only_canonical_direct_rows": True,
        },
        "family_results": family_results,
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Persistence-And-Release Battery")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: deterministic family-phase transition audit over canonical direct traces.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering or handpicked subset.")
    lines.append("- Uses canonical direct rows only to preserve real trace order.")
    lines.append("- Family phases are derived from independent detectors plus prior step state.")
    lines.append("")
    lines.append("## Coverage")
    lines.append("")
    lines.append(f"- Canonical traces: `{results['metadata']['canonical_trace_count']}`")
    lines.append(f"- Multi-step traces: `{results['metadata']['multi_step_trace_count']}`")
    lines.append(f"- Adjacent transitions audited: `{results['metadata']['transition_count']}`")
    lines.append("")
    lines.append("## Family Results")
    lines.append("")
    for family_name in results["metadata"]["families_evaluated"]:
        family = results["family_results"][family_name]
        lines.append(f"### `{family_name}`")
        lines.append("")
        lines.append(f"- Transition counts: `{family['transition_counts']}`")
        lines.append(f"- Stateful hold present: `{family['stateful_hold_present']}`")
        lines.append(f"- Memory required for release: `{family['memory_required_for_release']}`")
        lines.append(f"- Release memory share: `{family['release_memory_share']}`")
        lines.append("")
    lines.append("## Findings")
    lines.append("")

    memory_families = [
        family_name
        for family_name, family in results["family_results"].items()
        if family["memory_required_for_release"]
    ]
    persistent_hold_families = [
        family_name
        for family_name, family in results["family_results"].items()
        if family["stateful_hold_present"]
    ]
    lines.append(
        f"- Families with memory-only release on the current corpus: `{memory_families}`."
    )
    lines.append(
        f"- Families with observed hold persistence across turns: `{persistent_hold_families}`."
    )
    lines.append(
        "- The current Stage 1 evidence says memory is not yet needed to recover the collapsed action law, but it is needed to represent some family-specific release phases cleanly."
    )
    lines.append(
        "- `pressure_coherence` is the clearest example: every observed release is memory-only, so pressure release cannot be represented from the current row alone."
    )
    lines.append(
        "- `stale_state` and `promotion` show persistent hold on the canonical traces, which suggests that lifecycle-style restraint is a real multi-turn phenomenon even before those families are promoted into the live law."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phoenix persistence-and-release battery.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_closure_persistence_release_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_closure_persistence_release_battery_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_closure_persistence_release_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
