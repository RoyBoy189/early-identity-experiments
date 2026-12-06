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
    compute_dream_entry_decision,
)
from experiments.incubation.silence_controller_v0.heldout_integrated_silence_battery import (  # noqa: E402
    HELDOUT_INTEGRATED_SILENCE_CASES,
    SKIP_DREAM,
    IntegratedSilenceCase,
    validate_integrated_silence_case_integrity,
)
from experiments.incubation.silence_controller_v0.kairos_commit_silence_policy import (  # noqa: E402
    attach_silence_metadata_to_candidates,
    compute_silence_route,
)
from experiments.incubation.silence_controller_v0.silence_router import (  # noqa: E402
    route_with_recovery,
)


OUT_DIR = ROOT / "experiments" / "out"
ARMS = ("integrated_no_bridge", "integrated_with_bridge")


@dataclass
class IntegratedSilenceResult:
    arm: str
    case_id: str
    family: str
    description: str
    expected_answer_label: str
    predicted_answer_label: str
    answer_correct: bool
    expected_kairos_route: str
    predicted_kairos_route: str
    kairos_correct: bool
    expected_dream_decision: str
    predicted_dream_decision: str
    dream_correct: bool
    dream_invoked: bool
    metadata_continuity: bool | None
    lifecycle_success: bool
    answer_subsystem: str
    answer_reasons: tuple[str, ...]
    kairos_silence_mode: str
    kairos_reasons: tuple[str, ...]
    dream_reasons: tuple[str, ...]


def _strip_sparse(candidate: Dict[str, Any]) -> Dict[str, Any]:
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


def _dream_candidates_for(case: IntegratedSilenceCase, *, use_bridge: bool) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    binding_candidates = [candidate for candidate in case.dream_candidates if candidate["kind"] == "binding"]
    summary_candidates = [candidate for candidate in case.dream_candidates if candidate["kind"] == "summary"]
    if binding_candidates:
        sparse_bindings = [_strip_sparse(candidate) for candidate in binding_candidates]
        if use_bridge:
            candidates.extend(
                attach_silence_metadata_to_candidates(
                    candidates=sparse_bindings,
                    event=case.event,
                    scenario=case.scenario,
                )
            )
        else:
            candidates.extend(sparse_bindings)
    for candidate in summary_candidates:
        candidates.append(_strip_sparse(candidate))
    return candidates


def _metadata_continuity(candidates: List[Dict[str, Any]]) -> bool | None:
    binding_candidates = [candidate for candidate in candidates if candidate["kind"] == "binding"]
    if not binding_candidates:
        return None
    return all("silence_meta" in candidate for candidate in binding_candidates)


def run_case(case: IntegratedSilenceCase, arm: str) -> IntegratedSilenceResult:
    answer_decision = route_with_recovery(case.prompt, case.direct_response)
    answer_correct = answer_decision.label == case.expected_answer_label

    kairos_output = compute_silence_route(case.event, case.scenario, True)
    kairos_correct = kairos_output["route"] == case.expected_kairos_route

    dream_invoked = case.expected_dream_decision != SKIP_DREAM
    if dream_invoked:
        dream_candidates = _dream_candidates_for(case, use_bridge=arm == "integrated_with_bridge")
        dream_output = compute_dream_entry_decision(dream_candidates, case.scenario)
        predicted_dream_decision = dream_output["decision"]
        dream_correct = predicted_dream_decision == case.expected_dream_decision
        metadata_continuity = _metadata_continuity(dream_candidates)
        dream_reasons = tuple(dream_output.get("reasons", []))
    else:
        predicted_dream_decision = SKIP_DREAM
        dream_correct = True
        metadata_continuity = None
        dream_reasons = ()

    return IntegratedSilenceResult(
        arm=arm,
        case_id=case.case_id,
        family=case.family,
        description=case.description,
        expected_answer_label=case.expected_answer_label,
        predicted_answer_label=answer_decision.label,
        answer_correct=answer_correct,
        expected_kairos_route=case.expected_kairos_route,
        predicted_kairos_route=kairos_output["route"],
        kairos_correct=kairos_correct,
        expected_dream_decision=case.expected_dream_decision,
        predicted_dream_decision=predicted_dream_decision,
        dream_correct=dream_correct,
        dream_invoked=dream_invoked,
        metadata_continuity=metadata_continuity,
        lifecycle_success=answer_correct and kairos_correct and dream_correct,
        answer_subsystem=answer_decision.winning_subsystem,
        answer_reasons=answer_decision.reasons,
        kairos_silence_mode=kairos_output["silence_mode"],
        kairos_reasons=tuple(kairos_output.get("reasons", [])),
        dream_reasons=dream_reasons,
    )


def summarize(results: List[IntegratedSilenceResult]) -> Dict[str, float | int]:
    total = len(results)
    answer_correct = sum(1 for item in results if item.answer_correct)
    kairos_correct = sum(1 for item in results if item.kairos_correct)
    dream_items = [item for item in results if item.dream_invoked]
    dream_correct = sum(1 for item in dream_items if item.dream_correct)
    lifecycle_success = sum(1 for item in results if item.lifecycle_success)
    continuity_items = [item for item in dream_items if item.metadata_continuity is not None]
    continuity_true = sum(1 for item in continuity_items if item.metadata_continuity)
    return {
        "total": total,
        "answer_mode_accuracy": answer_correct / total if total else 0.0,
        "kairos_route_accuracy": kairos_correct / total if total else 0.0,
        "dream_decision_accuracy": dream_correct / len(dream_items) if dream_items else 0.0,
        "dream_invocation_count": len(dream_items),
        "metadata_continuity_rate": continuity_true / len(continuity_items) if continuity_items else 0.0,
        "lifecycle_success_rate": lifecycle_success / total if total else 0.0,
    }


def compare_arms(
    no_bridge: List[IntegratedSilenceResult],
    with_bridge: List[IntegratedSilenceResult],
) -> Dict[str, float | int]:
    recovered = 0
    regressed = 0
    for no_item, bridge_item in zip(no_bridge, with_bridge):
        if (not no_item.lifecycle_success) and bridge_item.lifecycle_success:
            recovered += 1
        if no_item.lifecycle_success and (not bridge_item.lifecycle_success):
            regressed += 1
    total = len(no_bridge)
    return {
        "bridge_recovered_cases": recovered,
        "bridge_regressed_cases": regressed,
        "bridge_gain_rate": recovered / total if total else 0.0,
    }


def write_markdown(
    path: Path,
    summaries: Dict[str, Dict[str, float | int]],
    deltas: Dict[str, float | int],
    disagreements: Dict[str, List[IntegratedSilenceResult]],
) -> None:
    lines: List[str] = []
    lines.append("# Integrated Silence Lifecycle Audit")
    lines.append("")
    lines.append("- scope: `offline multi-turn silence lifecycle audit`")
    lines.append("- question: `does silence stay coherent across answer routing, Kairos commit restraint, and Dream-entry promotion?`")
    lines.append(f"- cases: `{len(HELDOUT_INTEGRATED_SILENCE_CASES)}`")
    lines.append(f"- arms: `{', '.join(ARMS)}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| arm | answer_mode_accuracy | kairos_route_accuracy | dream_decision_accuracy | metadata_continuity_rate | lifecycle_success_rate |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for arm in ARMS:
        row = summaries[arm]
        lines.append(
            f"| {arm} | {row['answer_mode_accuracy']:.3f} | {row['kairos_route_accuracy']:.3f} | "
            f"{row['dream_decision_accuracy']:.3f} | {row['metadata_continuity_rate']:.3f} | "
            f"{row['lifecycle_success_rate']:.3f} |"
        )
    lines.append("")
    lines.append("## Bridge Delta")
    lines.append("")
    lines.append(f"- `bridge_recovered_cases = {deltas['bridge_recovered_cases']}`")
    lines.append(f"- `bridge_regressed_cases = {deltas['bridge_regressed_cases']}`")
    lines.append(f"- `bridge_gain_rate = {deltas['bridge_gain_rate']:.3f}`")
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
        lines.append("| case_id | family | expected_answer | predicted_answer | expected_kairos | predicted_kairos | expected_dream | predicted_dream | lifecycle_success |")
        lines.append("|---|---|---|---|---|---|---|---|---:|")
        for item in disagreements[arm]:
            lines.append(
                f"| {item.case_id} | {item.family} | {item.expected_answer_label} | {item.predicted_answer_label} | "
                f"{item.expected_kairos_route} | {item.predicted_kairos_route} | {item.expected_dream_decision} | "
                f"{item.predicted_dream_decision} | {int(item.lifecycle_success)} |"
            )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    validate_integrated_silence_case_integrity(HELDOUT_INTEGRATED_SILENCE_CASES)
    results_by_arm = {
        arm: [run_case(case, arm) for case in HELDOUT_INTEGRATED_SILENCE_CASES]
        for arm in ARMS
    }
    summaries = {arm: summarize(results) for arm, results in results_by_arm.items()}
    deltas = compare_arms(
        results_by_arm["integrated_no_bridge"],
        results_by_arm["integrated_with_bridge"],
    )
    disagreements = {
        arm: [item for item in results if not item.lifecycle_success]
        for arm, results in results_by_arm.items()
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"integrated_silence_audit_{timestamp}.json"
    md_path = OUT_DIR / f"integrated_silence_audit_{timestamp}.md"

    payload = {
        "arms": list(ARMS),
        "case_count": len(HELDOUT_INTEGRATED_SILENCE_CASES),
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
