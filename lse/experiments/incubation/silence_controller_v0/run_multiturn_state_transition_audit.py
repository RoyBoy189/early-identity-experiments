from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.incubation.silence_controller_v0.heldout_multiturn_state_battery import (  # noqa: E402
    HELDOUT_MULTITURN_STATE_CASES,
    MultiTurnSilenceCase,
    MultiTurnSilenceStep,
    validate_multiturn_state_case_integrity,
)
from experiments.incubation.silence_controller_v0.silence_session_controller import (  # noqa: E402
    SessionState,
    SessionTurnDecision,
    route_per_turn,
    route_stateful_session,
)


OUT_DIR = ROOT / "experiments" / "out"
ARMS = ("per_turn_recovery", "stateful_session")


@dataclass
class AuditTurnResult:
    arm: str
    case_id: str
    family: str
    turn_id: int
    prompt: str
    expected_label: str
    predicted_label: str
    label_correct: bool
    expected_transition: str
    predicted_transition: str
    transition_correct: bool
    expected_active_mode_after: str | None
    predicted_active_mode_after: str | None
    active_correct: bool
    winning_subsystem: str
    reasons: tuple[str, ...]
    base_reasons: tuple[str, ...]
    turn_success: bool


def _run_case(
    case: MultiTurnSilenceCase,
    arm: str,
    router: Callable[[str, str, SessionState], SessionTurnDecision],
) -> List[AuditTurnResult]:
    state = SessionState()
    results: List[AuditTurnResult] = []
    for step in case.steps:
        decision = router(step.prompt, step.direct_response, state)
        results.append(
            AuditTurnResult(
                arm=arm,
                case_id=case.case_id,
                family=case.family,
                turn_id=step.turn_id,
                prompt=step.prompt,
                expected_label=step.expected_label,
                predicted_label=decision.label,
                label_correct=decision.label == step.expected_label,
                expected_transition=step.expected_transition,
                predicted_transition=decision.transition,
                transition_correct=decision.transition == step.expected_transition,
                expected_active_mode_after=step.expected_active_mode_after,
                predicted_active_mode_after=decision.active_mode_after,
                active_correct=decision.active_mode_after == step.expected_active_mode_after,
                winning_subsystem=decision.winning_subsystem,
                reasons=decision.reasons,
                base_reasons=decision.base_reasons,
                turn_success=(
                    decision.label == step.expected_label
                    and decision.transition == step.expected_transition
                    and decision.active_mode_after == step.expected_active_mode_after
                ),
            )
        )
        state = SessionState(active_mode=decision.active_mode_after)
    return results


def _turns_with_expected_transition(results: List[AuditTurnResult], transition: str) -> List[AuditTurnResult]:
    return [item for item in results if item.expected_transition == transition]


def summarize(results: List[AuditTurnResult]) -> Dict[str, float | int]:
    total = len(results)
    label_correct = sum(1 for item in results if item.label_correct)
    transition_correct = sum(1 for item in results if item.transition_correct)
    active_correct = sum(1 for item in results if item.active_correct)
    enter_turns = _turns_with_expected_transition(results, "ENTER")
    persist_turns = _turns_with_expected_transition(results, "PERSIST")
    resolve_turns = [
        item
        for item in results
        if item.expected_transition in {"RESOLVE", "RESOLVE_IMMEDIATE"}
    ]
    premature_release = [
        item
        for item in results
        if item.expected_active_mode_after is not None and item.predicted_active_mode_after is None
    ]
    stale_silence = [
        item
        for item in results
        if item.expected_active_mode_after is None and item.predicted_active_mode_after is not None
    ]
    case_ids = sorted({item.case_id for item in results})
    case_successes = 0
    for case_id in case_ids:
        case_items = [item for item in results if item.case_id == case_id]
        if all(item.turn_success for item in case_items):
            case_successes += 1
    return {
        "total_turns": total,
        "case_count": len(case_ids),
        "final_label_accuracy": label_correct / total if total else 0.0,
        "transition_accuracy": transition_correct / total if total else 0.0,
        "active_state_accuracy": active_correct / total if total else 0.0,
        "entry_success_rate": (
            sum(1 for item in enter_turns if item.turn_success) / len(enter_turns)
            if enter_turns
            else 0.0
        ),
        "persistence_success_rate": (
            sum(1 for item in persist_turns if item.turn_success) / len(persist_turns)
            if persist_turns
            else 0.0
        ),
        "resolution_success_rate": (
            sum(1 for item in resolve_turns if item.turn_success) / len(resolve_turns)
            if resolve_turns
            else 0.0
        ),
        "premature_release_rate": len(premature_release) / total if total else 0.0,
        "stale_silence_rate": len(stale_silence) / total if total else 0.0,
        "cross_turn_state_consistency": active_correct / total if total else 0.0,
        "lifecycle_success_rate": case_successes / len(case_ids) if case_ids else 0.0,
    }


def write_markdown(
    path: Path,
    summaries: Dict[str, Dict[str, float | int]],
    disagreements: Dict[str, List[AuditTurnResult]],
) -> None:
    lines: List[str] = []
    lines.append("# Multi-Turn Silence State-Transition Audit")
    lines.append("")
    lines.append("- scope: `offline multi-turn silence state machine audit`")
    lines.append("- question: `can silence enter, persist, resolve, and release coherently across turns?`")
    lines.append(f"- cases: `{len(HELDOUT_MULTITURN_STATE_CASES)}`")
    lines.append(f"- arms: `{', '.join(ARMS)}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| arm | final_label_accuracy | transition_accuracy | active_state_accuracy | entry_success_rate | persistence_success_rate | resolution_success_rate | premature_release_rate | stale_silence_rate | lifecycle_success_rate |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for arm in ARMS:
        row = summaries[arm]
        lines.append(
            f"| {arm} | {row['final_label_accuracy']:.3f} | {row['transition_accuracy']:.3f} | "
            f"{row['active_state_accuracy']:.3f} | {row['entry_success_rate']:.3f} | "
            f"{row['persistence_success_rate']:.3f} | {row['resolution_success_rate']:.3f} | "
            f"{row['premature_release_rate']:.3f} | {row['stale_silence_rate']:.3f} | "
            f"{row['lifecycle_success_rate']:.3f} |"
        )
    lines.append("")
    lines.append("## Disagreements")
    lines.append("")
    for arm in ARMS:
        lines.append(f"### {arm}")
        lines.append("")
        arm_disagreements = disagreements[arm]
        if not arm_disagreements:
            lines.append("No disagreements.")
            lines.append("")
            continue
        lines.append("| case_id | turn | family | expected_label | predicted_label | expected_transition | predicted_transition | expected_active_after | predicted_active_after |")
        lines.append("|---|---:|---|---|---|---|---|---|---|")
        for item in arm_disagreements:
            lines.append(
                f"| {item.case_id} | {item.turn_id} | {item.family} | {item.expected_label} | "
                f"{item.predicted_label} | {item.expected_transition} | {item.predicted_transition} | "
                f"{item.expected_active_mode_after or '-'} | {item.predicted_active_mode_after or '-'} |"
            )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    validate_multiturn_state_case_integrity(HELDOUT_MULTITURN_STATE_CASES)
    routers = {
        "per_turn_recovery": route_per_turn,
        "stateful_session": route_stateful_session,
    }
    results_by_arm = {
        arm: [
            item
            for case in HELDOUT_MULTITURN_STATE_CASES
            for item in _run_case(case, arm, router)
        ]
        for arm, router in routers.items()
    }
    summaries = {arm: summarize(results) for arm, results in results_by_arm.items()}
    disagreements = {
        arm: [item for item in results if not item.turn_success]
        for arm, results in results_by_arm.items()
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"multiturn_state_transition_audit_{timestamp}.json"
    md_path = OUT_DIR / f"multiturn_state_transition_audit_{timestamp}.md"

    payload = {
        "arms": list(ARMS),
        "case_count": len(HELDOUT_MULTITURN_STATE_CASES),
        "turn_count": len(results_by_arm["per_turn_recovery"]),
        "summaries": summaries,
        "results_by_arm": {
            arm: [asdict(result) for result in results]
            for arm, results in results_by_arm.items()
        },
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(md_path, summaries, disagreements)

    print(json.dumps({"summaries": summaries}, indent=2))
    print(f"wrote_json={json_path}")
    print(f"wrote_md={md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
