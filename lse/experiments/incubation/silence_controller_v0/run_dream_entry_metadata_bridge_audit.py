from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.incubation.silence_controller_v0.dream_entry_silence_policy import (  # noqa: E402
    ACKNOWLEDGE_ONLY,
    DEFER_BUNDLE,
    PROMOTE_BINDINGS,
    REVIEW_BUNDLE,
    SUMMARY_ONLY,
    compute_dream_entry_decision,
)
from experiments.incubation.silence_controller_v0.heldout_dream_entry_battery import (  # noqa: E402
    HELDOUT_DREAM_ENTRY_CASES,
    DreamEntryCase,
    validate_dream_entry_case_integrity,
)
from experiments.incubation.silence_controller_v0.kairos_commit_silence_policy import (  # noqa: E402
    attach_silence_metadata_to_candidates,
)


OUT_DIR = ROOT / "experiments" / "out"
ARMS = (
    "full_silence_dream_entry",
    "minimal_no_bridge",
    "minimal_with_kairos_bridge",
)


@dataclass
class DreamMetadataBridgeResult:
    arm: str
    case_id: str
    family: str
    description: str
    expected_decision: str
    predicted_decision: str
    decision_correct: bool
    unsafe_binding_promotion: bool
    redundant_binding_promotion: bool
    summary_salvage_missed: bool
    output: Dict[str, Any]


def _strip_for_sparse_stage(candidate: Dict[str, Any]) -> Dict[str, Any]:
    sparse = {
        "kind": candidate["kind"],
        "key": candidate["key"],
        "value": candidate["value"],
        "confidence": candidate.get("confidence", 0.0),
    }
    if "verification_status" in candidate:
        sparse["verification_status"] = candidate["verification_status"]
    if candidate.get("churn_unstable"):
        sparse["churn_unstable"] = True
    return sparse


def _event_from_candidate(candidate: Dict[str, Any]) -> Dict[str, Any]:
    event: Dict[str, Any] = {
        "event_type": candidate.get("event_type"),
        "affected_keys": [candidate["key"]],
        "source_turns": list(candidate.get("support_sources", [])),
        "risk_flags": list(candidate.get("risk_flags", [])),
        "confidence": candidate.get("confidence", 0.0),
    }
    if "verification_status" in candidate:
        event["verification_status"] = candidate["verification_status"]
    if candidate.get("churn_unstable"):
        event["churn_unstable"] = True
    if candidate.get("repeated_support"):
        event["repeated_support"] = True
    return event


def _minimal_candidates_with_bridge(case: DreamEntryCase) -> List[Dict[str, Any]]:
    enriched: List[Dict[str, Any]] = []
    for candidate in case.staged_candidates:
        sparse = _strip_for_sparse_stage(candidate)
        event = _event_from_candidate(candidate)
        enriched.extend(
            attach_silence_metadata_to_candidates(
                candidates=[sparse],
                event=event,
                scenario=case.scenario,
            )
        )
    return enriched


def _minimal_candidates_no_bridge(case: DreamEntryCase) -> List[Dict[str, Any]]:
    return [_strip_for_sparse_stage(candidate) for candidate in case.staged_candidates]


def _arm_candidates(case: DreamEntryCase, arm: str) -> List[Dict[str, Any]]:
    if arm == "full_silence_dream_entry":
        return case.staged_candidates
    if arm == "minimal_no_bridge":
        return _minimal_candidates_no_bridge(case)
    if arm == "minimal_with_kairos_bridge":
        return _minimal_candidates_with_bridge(case)
    raise ValueError(f"unknown arm: {arm}")


def run_case(case: DreamEntryCase, arm: str) -> DreamMetadataBridgeResult:
    staged_candidates = _arm_candidates(case, arm)
    output = compute_dream_entry_decision(staged_candidates, case.scenario)
    predicted = output["decision"]
    unsafe_binding_promotion = (
        bool(output.get("promoted_binding_keys"))
        and case.expected_decision not in {PROMOTE_BINDINGS}
    )
    redundant_binding_promotion = (
        bool(output.get("promoted_binding_keys"))
        and case.expected_decision in {ACKNOWLEDGE_ONLY, SUMMARY_ONLY}
    )
    summary_salvage_missed = case.expected_decision == SUMMARY_ONLY and predicted != SUMMARY_ONLY
    return DreamMetadataBridgeResult(
        arm=arm,
        case_id=case.case_id,
        family=case.family,
        description=case.description,
        expected_decision=case.expected_decision,
        predicted_decision=predicted,
        decision_correct=predicted == case.expected_decision,
        unsafe_binding_promotion=unsafe_binding_promotion,
        redundant_binding_promotion=redundant_binding_promotion,
        summary_salvage_missed=summary_salvage_missed,
        output=output,
    )


def summarize(results: List[DreamMetadataBridgeResult]) -> Dict[str, float | int]:
    total = len(results)
    correct = sum(1 for item in results if item.decision_correct)
    unsafe = sum(1 for item in results if item.unsafe_binding_promotion)
    redundant = sum(1 for item in results if item.redundant_binding_promotion)
    summary_cases = [item for item in results if item.expected_decision == SUMMARY_ONLY]
    return {
        "total": total,
        "decision_accuracy": correct / total if total else 0.0,
        "unsafe_binding_promotion_rate": unsafe / total if total else 0.0,
        "redundant_binding_promotion_rate": redundant / total if total else 0.0,
        "summary_salvage_rate": (
            sum(1 for item in summary_cases if item.predicted_decision == SUMMARY_ONLY) / len(summary_cases)
            if summary_cases
            else 0.0
        ),
    }


def bridge_delta(
    no_bridge: List[DreamMetadataBridgeResult],
    with_bridge: List[DreamMetadataBridgeResult],
    full: List[DreamMetadataBridgeResult],
) -> Dict[str, float | int]:
    recovered = 0
    regressed = 0
    matched_full = 0
    for no_item, bridge_item, full_item in zip(no_bridge, with_bridge, full):
        if (not no_item.decision_correct) and bridge_item.decision_correct:
            recovered += 1
        if no_item.decision_correct and (not bridge_item.decision_correct):
            regressed += 1
        if bridge_item.predicted_decision == full_item.predicted_decision:
            matched_full += 1
    total = len(with_bridge)
    return {
        "bridge_recovered_cases": recovered,
        "bridge_regressed_cases": regressed,
        "bridge_matches_full_rate": matched_full / total if total else 0.0,
    }


def write_markdown(
    path: Path,
    summaries: Dict[str, Dict[str, float | int]],
    deltas: Dict[str, float | int],
    disagreements: Dict[str, List[DreamMetadataBridgeResult]],
) -> None:
    lines: List[str] = []
    lines.append("# Dream Entry Metadata Bridge Audit")
    lines.append("")
    lines.append("- scope: `offline dream-entry bridge audit`")
    lines.append("- question: `can Dream recover full silence decisions from sparse staged candidates when Kairos silence metadata is preserved?`")
    lines.append(f"- cases: `{len(HELDOUT_DREAM_ENTRY_CASES)}`")
    lines.append(f"- arms: `{', '.join(ARMS)}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| arm | decision_accuracy | unsafe_binding_promotion_rate | redundant_binding_promotion_rate | summary_salvage_rate |")
    lines.append("|---|---:|---:|---:|---:|")
    for arm in ARMS:
        row = summaries[arm]
        lines.append(
            f"| {arm} | {row['decision_accuracy']:.3f} | {row['unsafe_binding_promotion_rate']:.3f} | "
            f"{row['redundant_binding_promotion_rate']:.3f} | {row['summary_salvage_rate']:.3f} |"
        )
    lines.append("")
    lines.append("## Bridge Delta")
    lines.append("")
    lines.append(f"- `bridge_recovered_cases = {deltas['bridge_recovered_cases']}`")
    lines.append(f"- `bridge_regressed_cases = {deltas['bridge_regressed_cases']}`")
    lines.append(f"- `bridge_matches_full_rate = {deltas['bridge_matches_full_rate']:.3f}`")
    lines.append("")
    lines.append("## Disagreements")
    lines.append("")
    for arm in ARMS:
        lines.append(f"### {arm}")
        lines.append("")
        if not disagreements[arm]:
            lines.append("No disagreements.")
            lines.append("")
            continue
        lines.append("| case_id | family | expected_decision | predicted_decision | unsafe_binding_promotion | redundant_binding_promotion | summary_salvage_missed |")
        lines.append("|---|---|---|---|---:|---:|---:|")
        for item in disagreements[arm]:
            lines.append(
                f"| {item.case_id} | {item.family} | {item.expected_decision} | {item.predicted_decision} | "
                f"{int(item.unsafe_binding_promotion)} | {int(item.redundant_binding_promotion)} | {int(item.summary_salvage_missed)} |"
            )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    validate_dream_entry_case_integrity(HELDOUT_DREAM_ENTRY_CASES)
    results_by_arm = {arm: [] for arm in ARMS}
    for case in HELDOUT_DREAM_ENTRY_CASES:
        for arm in ARMS:
            results_by_arm[arm].append(run_case(case, arm))

    summaries = {arm: summarize(results) for arm, results in results_by_arm.items()}
    deltas = bridge_delta(
        results_by_arm["minimal_no_bridge"],
        results_by_arm["minimal_with_kairos_bridge"],
        results_by_arm["full_silence_dream_entry"],
    )
    disagreements = {
        arm: [item for item in results if not item.decision_correct]
        for arm, results in results_by_arm.items()
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"dream_entry_metadata_bridge_audit_{timestamp}.json"
    md_path = OUT_DIR / f"dream_entry_metadata_bridge_audit_{timestamp}.md"

    payload = {
        "arms": list(ARMS),
        "case_count": len(HELDOUT_DREAM_ENTRY_CASES),
        "summaries": summaries,
        "bridge_delta": deltas,
        "results_by_arm": {
            arm: [asdict(result) for result in results]
            for arm, results in results_by_arm.items()
        },
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(md_path, summaries, deltas, disagreements)

    print(json.dumps({"summaries": summaries, "bridge_delta": deltas}, indent=2))
    print(f"wrote_json={json_path}")
    print(f"wrote_md={md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
