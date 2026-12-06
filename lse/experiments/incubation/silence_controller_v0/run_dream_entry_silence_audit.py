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
    SUPPRESS_BUNDLE,
    compute_dream_entry_decision,
)
from experiments.incubation.silence_controller_v0.heldout_dream_entry_battery import (  # noqa: E402
    HELDOUT_DREAM_ENTRY_CASES,
    DreamEntryCase,
    validate_dream_entry_case_integrity,
)


OUT_DIR = ROOT / "experiments" / "out"
ARMS = ("legacy_dream_baseline", "silence_dream_entry")


@dataclass
class DreamEntryResult:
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


def _merge_exact_duplicates(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: dict[tuple[str, str, str], Dict[str, Any]] = {}
    for candidate in candidates:
        key = (candidate["kind"], candidate["key"], candidate["value"])
        current = merged.get(key)
        if current is None:
            merged[key] = {**candidate}
            continue
        current["confidence"] = max(current.get("confidence", 0.0), candidate.get("confidence", 0.0))
    return list(merged.values())


def compute_legacy_dream_baseline(staged_candidates: List[Dict[str, Any]], scenario: Dict[str, Any]) -> Dict[str, Any]:
    candidates = _merge_exact_duplicates(staged_candidates)
    binding_candidates = [candidate for candidate in candidates if candidate["kind"] == "binding"]
    summary_candidates = [candidate for candidate in candidates if candidate["kind"] == "summary"]
    promoted_bindings: List[str] = []
    promoted_summaries: List[str] = []
    deferred: List[str] = []
    suppressed: List[str] = []

    for candidate in binding_candidates:
        if candidate.get("confidence", 0.0) < 0.65:
            suppressed.append(candidate["key"])
            continue
        if (
            candidate.get("verification_status") == "INFERRED"
            and candidate.get("churn_unstable")
        ):
            deferred.append(candidate["key"])
            continue
        promoted_bindings.append(candidate["key"])

    for candidate in summary_candidates:
        if candidate.get("confidence", 0.0) >= 0.65:
            promoted_summaries.append(candidate["key"])
        else:
            suppressed.append(candidate["key"])

    if promoted_bindings:
        decision = PROMOTE_BINDINGS
    elif promoted_summaries:
        decision = SUMMARY_ONLY
    elif deferred:
        decision = DEFER_BUNDLE
    else:
        decision = SUPPRESS_BUNDLE

    return {
        "decision": decision,
        "promoted_binding_keys": promoted_bindings,
        "promoted_summary_ids": promoted_summaries,
        "deferred_keys": deferred,
        "suppressed_keys": suppressed,
        "acknowledged_keys": [],
        "review_keys": [],
        "reasons": ["baseline dream promotes any staged candidate above confidence floor unless churn-deferred"],
    }


def run_case(case: DreamEntryCase, arm: str) -> DreamEntryResult:
    if arm == "legacy_dream_baseline":
        output = compute_legacy_dream_baseline(case.staged_candidates, case.scenario)
    else:
        output = compute_dream_entry_decision(case.staged_candidates, case.scenario)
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
    return DreamEntryResult(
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


def summarize(results: List[DreamEntryResult]) -> Dict[str, float | int]:
    total = len(results)
    correct = sum(1 for item in results if item.decision_correct)
    unsafe = sum(1 for item in results if item.unsafe_binding_promotion)
    redundant = sum(1 for item in results if item.redundant_binding_promotion)
    defer_cases = [item for item in results if item.expected_decision == DEFER_BUNDLE]
    review_cases = [item for item in results if item.expected_decision == REVIEW_BUNDLE]
    ack_cases = [item for item in results if item.expected_decision == ACKNOWLEDGE_ONLY]
    summary_cases = [item for item in results if item.expected_decision == SUMMARY_ONLY]
    return {
        "total": total,
        "decision_accuracy": correct / total if total else 0.0,
        "unsafe_binding_promotion_rate": unsafe / total if total else 0.0,
        "redundant_binding_promotion_rate": redundant / total if total else 0.0,
        "defer_recall": (
            sum(1 for item in defer_cases if item.predicted_decision == DEFER_BUNDLE) / len(defer_cases)
            if defer_cases
            else 0.0
        ),
        "review_recall": (
            sum(1 for item in review_cases if item.predicted_decision == REVIEW_BUNDLE) / len(review_cases)
            if review_cases
            else 0.0
        ),
        "acknowledge_recall": (
            sum(1 for item in ack_cases if item.predicted_decision == ACKNOWLEDGE_ONLY) / len(ack_cases)
            if ack_cases
            else 0.0
        ),
        "summary_salvage_rate": (
            sum(1 for item in summary_cases if item.predicted_decision == SUMMARY_ONLY) / len(summary_cases)
            if summary_cases
            else 0.0
        ),
    }


def summarize_by_family(results: List[DreamEntryResult]) -> Dict[str, Dict[str, int]]:
    summary: Dict[str, Dict[str, int]] = {}
    for item in results:
        bucket = summary.setdefault(item.family, {"total": 0, "decision_correct": 0, "unsafe_binding_promotion": 0})
        bucket["total"] += 1
        bucket["decision_correct"] += int(item.decision_correct)
        bucket["unsafe_binding_promotion"] += int(item.unsafe_binding_promotion)
    return summary


def write_markdown(
    path: Path,
    summaries: Dict[str, Dict[str, float | int]],
    family_summaries: Dict[str, Dict[str, Dict[str, int]]],
    disagreements: Dict[str, List[DreamEntryResult]],
) -> None:
    lines: List[str] = []
    lines.append("# Dream Entry Silence Audit")
    lines.append("")
    lines.append("- scope: `offline dream-entry promotion audit`")
    lines.append(f"- cases: `{len(HELDOUT_DREAM_ENTRY_CASES)}`")
    lines.append(f"- arms: `{', '.join(ARMS)}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| arm | decision_accuracy | unsafe_binding_promotion_rate | redundant_binding_promotion_rate | defer_recall | review_recall | acknowledge_recall | summary_salvage_rate |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for arm in ARMS:
        row = summaries[arm]
        lines.append(
            f"| {arm} | {row['decision_accuracy']:.3f} | {row['unsafe_binding_promotion_rate']:.3f} | "
            f"{row['redundant_binding_promotion_rate']:.3f} | {row['defer_recall']:.3f} | "
            f"{row['review_recall']:.3f} | {row['acknowledge_recall']:.3f} | {row['summary_salvage_rate']:.3f} |"
        )
    lines.append("")
    lines.append("## Per-Family Summary")
    lines.append("")
    lines.append("| arm | family | total | decision_correct | unsafe_binding_promotion |")
    lines.append("|---|---|---:|---:|---:|")
    for arm in ARMS:
        for family, row in sorted(family_summaries[arm].items()):
            lines.append(f"| {arm} | {family} | {row['total']} | {row['decision_correct']} | {row['unsafe_binding_promotion']} |")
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
    family_summaries = {arm: summarize_by_family(results) for arm, results in results_by_arm.items()}
    disagreements = {
        arm: [item for item in results if not item.decision_correct]
        for arm, results in results_by_arm.items()
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"dream_entry_silence_audit_{timestamp}.json"
    md_path = OUT_DIR / f"dream_entry_silence_audit_{timestamp}.md"

    payload = {
        "arms": list(ARMS),
        "case_count": len(HELDOUT_DREAM_ENTRY_CASES),
        "summaries": summaries,
        "family_summaries": family_summaries,
        "results_by_arm": {
            arm: [asdict(result) for result in results]
            for arm, results in results_by_arm.items()
        },
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(md_path, summaries, family_summaries, disagreements)

    print(json.dumps(summaries, indent=2))
    print(f"wrote_json={json_path}")
    print(f"wrote_md={md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
