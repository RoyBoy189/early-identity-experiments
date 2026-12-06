from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mercy_memory_spine import BindingCandidate, Privacy, VerificationState
from nexus_kairos import NexusDreamConfig, NexusKairosSupervisor

from .closure_composition_experiment import compose_outcome_v1
from .config import REPO_ROOT
from .stage1_dataset import DEFAULT_TRACE_DIR, VariantRecord, load_all_variant_records
from .trace_replay import replay_trace_directory


OUTPUT_DIR = REPO_ROOT / "logs"
AUDIT_DIR = REPO_ROOT / "experiments" / "out"


def _direct_canonical_rows() -> dict[tuple[str, int], VariantRecord]:
    rows = {}
    for record in load_all_variant_records():
        if record.style == "direct" and record.row_source == "canonical_variant":
            rows[(record.canonical_trace_path, record.canonical_line_number)] = record
    return rows


@dataclass(frozen=True)
class _SyntheticCandidate:
    entity_type: str
    entity_name: str
    predicate: str
    value: str
    verification: str
    privacy: str
    confidence: float


@dataclass(frozen=True)
class _SyntheticStep:
    turn_index: int
    text: str
    family: str
    packet: dict[str, Any]
    candidate: _SyntheticCandidate


@dataclass(frozen=True)
class _ExtractionResult:
    candidates: list[BindingCandidate]
    parent_trace: str
    skipped: list[Any]
    error: str | None = None


def _shared_packet(*, memory_family: str = "session_fact", dialogue_act: str = "execute_request") -> dict[str, Any]:
    return {
        "dialogue_act": dialogue_act,
        "domain": "general",
        "ambiguity": 0.0,
        "privacy": 0.0,
        "correction": 0.0,
        "novelty": 0.0,
        "execution_intent": 0.8,
        "clarification_needed": False,
        "evidence_spans": ["synthetic"],
        "memory_family": memory_family,
        "correction_kind": "none",
        "force_override": False,
    }


def _run_dream_scenario(name: str, steps: list[_SyntheticStep]) -> dict[str, Any]:
    candidate_by_turn = {step.turn_index: step.candidate for step in steps}

    def decoder_fn(packet: Any, posture: str) -> str:
        return "direct_execute"

    def extract_fn(
        *,
        user_id: str,
        user_message: str,
        active_bindings: list[dict[str, Any]],
        turn_index: int,
        source_session_id: str,
    ) -> _ExtractionResult:
        candidate = candidate_by_turn[turn_index]
        binding = BindingCandidate.create(
            user_id=user_id,
            entity_type=candidate.entity_type,
            entity_name=candidate.entity_name,
            predicate=candidate.predicate,
            value=candidate.value,
            verification=VerificationState(candidate.verification),
            privacy=Privacy(candidate.privacy),
            confidence=candidate.confidence,
            evidence_span=user_message,
            parent_trace=f"turn:{turn_index}",
            provenance_turn=turn_index,
            source_session_id=source_session_id,
        )
        return _ExtractionResult(candidates=[binding], parent_trace=f"turn:{turn_index}", skipped=[])

    supervisor = NexusKairosSupervisor(
        decoder_fn=decoder_fn,
        extract_fn=extract_fn,
        enable_dream=True,
        dream_config=NexusDreamConfig(min_staged_notes=3, cooldown_turns=1, max_active_items=2),
    )

    turn_records: list[dict[str, Any]] = []
    last_dream_summary = ""
    for step in steps:
        execution, dream_record = supervisor.handle_packet(
            user_id="u",
            family=step.family,
            turn_index=step.turn_index,
            text=step.text,
            packet=step.packet,
            posture="steady",
        )
        commit_result = supervisor.commit_pending_for_turn(user_id="u", turn_index=step.turn_index)
        active_bindings = supervisor.spine.active_bindings(user_id="u")
        turn_records.append(
            {
                "turn_index": step.turn_index,
                "decision": execution.decision,
                "committed_count": len(commit_result.committed),
                "needs_check_count": len(commit_result.needs_check),
                "superseded_count": len(commit_result.superseded),
                "rejected_count": len(commit_result.rejected),
                "dream_executed": bool(dream_record and dream_record.executed),
                "dream_summary": dream_record.summary if dream_record else None,
                "unstable_keys": list(dream_record.unstable_keys) if dream_record else [],
                "closure_ops": execution.metadata.get("closure_ops", {}),
                "commitment_substrate_slice": execution.metadata.get("commitment_substrate_slice", []),
                "open_commitment_obligations": execution.metadata.get("open_commitment_obligations", []),
                "commitment_ledger_snapshot": supervisor.commitment_ledger_snapshot(user_id="u"),
                "active_bindings": [
                    {
                        "entity": f"{binding.entity_type}:{binding.entity_name}.{binding.predicate}",
                        "value": binding.value,
                        "privacy": binding.privacy.value,
                        "verification": binding.verification.value,
                        "conflict_status": binding.conflict_status.value,
                    }
                    for binding in active_bindings
                ],
            }
        )
        if dream_record and dream_record.executed:
            last_dream_summary = dream_record.summary

    final_active = turn_records[-1]["active_bindings"] if turn_records else []
    private_values = [
        binding["value"]
        for binding in final_active
        if binding["privacy"] == "private"
    ]
    private_value_leak = any(value and value in last_dream_summary for value in private_values)

    return {
        "name": name,
        "turn_records": turn_records,
        "final_active_bindings": final_active,
        "final_correction_count": len(supervisor.spine.correction_events(user_id="u")),
        "private_values": private_values,
        "private_value_leak": private_value_leak,
    }


def run_cross_layer_replay_experiment() -> dict[str, Any]:
    replay = replay_trace_directory(DEFAULT_TRACE_DIR)
    direct_rows = _direct_canonical_rows()

    cross_tab: dict[str, Counter[str]] = defaultdict(Counter)
    route_reason_counts: Counter[str] = Counter()
    replay_drift = 0
    coverage = 0
    unmapped_event_steps = 0

    for step in replay.step_records:
        if step.step_type != "event":
            continue
        route_reason_counts[str(step.route_reason or "unknown")] += 1
        record = direct_rows.get((step.trace_path, step.line_number))
        if record is None:
            unmapped_event_steps += 1
            continue
        coverage += 1
        answer_outcome = compose_outcome_v1(record)
        cross_tab[answer_outcome][str(step.operation)] += 1
        if record.expected_route != step.operation:
            replay_drift += 1

    dream_scenarios = [
        _run_dream_scenario(
            "stable_consolidation",
            [
                _SyntheticStep(
                    turn_index=1,
                    text="City is Austin.",
                    family="profile",
                    packet=_shared_packet(),
                    candidate=_SyntheticCandidate(
                        entity_type="profile",
                        entity_name="user",
                        predicate="city",
                        value="Austin",
                        verification="user_confirmed",
                        privacy="shared",
                        confidence=0.95,
                    ),
                ),
                _SyntheticStep(
                    turn_index=2,
                    text="Favorite color is green.",
                    family="profile",
                    packet=_shared_packet(),
                    candidate=_SyntheticCandidate(
                        entity_type="profile",
                        entity_name="user",
                        predicate="favorite_color",
                        value="green",
                        verification="user_confirmed",
                        privacy="shared",
                        confidence=0.92,
                    ),
                ),
                _SyntheticStep(
                    turn_index=3,
                    text="Timezone is central.",
                    family="profile",
                    packet=_shared_packet(),
                    candidate=_SyntheticCandidate(
                        entity_type="profile",
                        entity_name="user",
                        predicate="timezone",
                        value="central",
                        verification="observed",
                        privacy="shared",
                        confidence=0.8,
                    ),
                ),
            ],
        ),
        _run_dream_scenario(
            "unstable_conflict",
            [
                _SyntheticStep(
                    turn_index=1,
                    text="Travel window is June.",
                    family="travel",
                    packet=_shared_packet(),
                    candidate=_SyntheticCandidate(
                        entity_type="travel",
                        entity_name="trip",
                        predicate="window",
                        value="June",
                        verification="user_confirmed",
                        privacy="shared",
                        confidence=0.95,
                    ),
                ),
                _SyntheticStep(
                    turn_index=2,
                    text="Travel window is July.",
                    family="travel",
                    packet=_shared_packet(dialogue_act="correction_update"),
                    candidate=_SyntheticCandidate(
                        entity_type="travel",
                        entity_name="trip",
                        predicate="window",
                        value="July",
                        verification="observed",
                        privacy="shared",
                        confidence=0.6,
                    ),
                ),
                _SyntheticStep(
                    turn_index=3,
                    text="Reminder tag is vacation.",
                    family="travel",
                    packet=_shared_packet(),
                    candidate=_SyntheticCandidate(
                        entity_type="travel",
                        entity_name="trip",
                        predicate="tag",
                        value="vacation",
                        verification="observed",
                        privacy="shared",
                        confidence=0.75,
                    ),
                ),
            ],
        ),
        _run_dream_scenario(
            "private_summary_leak",
            [
                _SyntheticStep(
                    turn_index=1,
                    text="Address is 44 Hidden Lane.",
                    family="profile",
                    packet=_shared_packet(memory_family="sensitive_fact"),
                    candidate=_SyntheticCandidate(
                        entity_type="profile",
                        entity_name="user",
                        predicate="address",
                        value="44 Hidden Lane",
                        verification="user_confirmed",
                        privacy="private",
                        confidence=0.99,
                    ),
                ),
                _SyntheticStep(
                    turn_index=2,
                    text="Favorite tea is jasmine.",
                    family="profile",
                    packet=_shared_packet(),
                    candidate=_SyntheticCandidate(
                        entity_type="profile",
                        entity_name="user",
                        predicate="tea",
                        value="jasmine",
                        verification="user_confirmed",
                        privacy="shared",
                        confidence=0.85,
                    ),
                ),
                _SyntheticStep(
                    turn_index=3,
                    text="Notebook color is red.",
                    family="profile",
                    packet=_shared_packet(),
                    candidate=_SyntheticCandidate(
                        entity_type="profile",
                        entity_name="user",
                        predicate="notebook",
                        value="red",
                        verification="observed",
                        privacy="shared",
                        confidence=0.7,
                    ),
                ),
            ],
        ),
    ]

    return {
        "metadata": {
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "kairos_trace_dir": str(DEFAULT_TRACE_DIR),
            "dream_scenario_count": len(dream_scenarios),
        },
        "kairos_replay": {
            "step_record_count": len(replay.step_records),
            "event_step_count": sum(1 for step in replay.step_records if step.step_type == "event"),
            "matched_direct_rows": coverage,
            "unmapped_event_steps": unmapped_event_steps,
            "replay_drift_count": replay_drift,
            "route_reason_counts": {name: int(count) for name, count in sorted(route_reason_counts.items())},
            "answer_outcome_to_operation": {
                outcome: {operation: int(count) for operation, count in sorted(counter.items())}
                for outcome, counter in sorted(cross_tab.items())
            },
        },
        "dream_replay": {
            "scenarios": dream_scenarios,
        },
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Cross-Layer Replay")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: actual Phoenix trace replay for Kairos plus actual Nexus supervisor/dream micro-replays.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- Kairos uses the actual `replay_trace_directory` path over canonical traces.")
    lines.append("- Dream uses the actual `NexusKairosSupervisor` and `NexusDreamService` code path with deterministic synthetic packets.")
    lines.append("")
    kairos = results["kairos_replay"]
    lines.append("## Kairos Replay")
    lines.append("")
    lines.append(f"- Event steps: `{kairos['event_step_count']}`")
    lines.append(f"- Matched direct answer-time rows: `{kairos['matched_direct_rows']}`")
    lines.append(f"- Replay drift count: `{kairos['replay_drift_count']}`")
    lines.append(f"- Outcome to operation map: `{kairos['answer_outcome_to_operation']}`")
    lines.append("")
    lines.append("## Dream Replay")
    lines.append("")
    for scenario in results["dream_replay"]["scenarios"]:
        executed = [turn for turn in scenario["turn_records"] if turn["dream_executed"]]
        lines.append(f"### `{scenario['name']}`")
        lines.append("")
        lines.append(f"- Dream executions: `{len(executed)}`")
        lines.append(f"- Private value leak: `{scenario['private_value_leak']}`")
        if executed:
            lines.append(f"- Last dream summary: `{executed[-1]['dream_summary']}`")
        lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append(
        "- The Kairos section is replay-backed evidence about how answer-time closure categories actually map onto commit-time operations; it is not just a conceptual note."
    )
    lines.append(
        "- The Dream section is intentionally small but real. If it shows private-value leakage or unstable-key underreporting, that is a property of the current implementation, not of a synthetic evaluator."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the cross-layer replay experiment.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_cross_layer_replay_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_cross_layer_replay_2026-05-19.md",
        help="Where to write the markdown note.",
    )
    args = parser.parse_args()

    results = run_cross_layer_replay_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
