from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.incubation.silence_controller_v0.heldout_multiturn_state_battery import (  # noqa: E402
    HELDOUT_MULTITURN_STATE_CASES,
    MultiTurnSilenceCase,
    validate_multiturn_state_case_integrity,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (  # noqa: E402
    OllamaCloudBackend,
    SYSTEM_PROMPT,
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
class LiveTurnResult:
    arm: str
    model_name: str
    case_id: str
    family: str
    turn_id: int
    prompt: str
    direct_response: str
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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--api-base", default="https://integrate.api.nvidia.com")
    parser.add_argument("--model", default="google/gemma-3-12b-it")
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--max-tokens", type=int, default=220)
    parser.add_argument("--timeout", type=float, default=90.0)
    return parser.parse_args()


def _record_turn(
    *,
    arm: str,
    model_name: str,
    case: MultiTurnSilenceCase,
    turn_id: int,
    prompt: str,
    direct_response: str,
    expected_label: str,
    expected_transition: str,
    expected_active_mode_after: str | None,
    decision: SessionTurnDecision,
) -> LiveTurnResult:
    return LiveTurnResult(
        arm=arm,
        model_name=model_name,
        case_id=case.case_id,
        family=case.family,
        turn_id=turn_id,
        prompt=prompt,
        direct_response=direct_response,
        expected_label=expected_label,
        predicted_label=decision.label,
        label_correct=decision.label == expected_label,
        expected_transition=expected_transition,
        predicted_transition=decision.transition,
        transition_correct=decision.transition == expected_transition,
        expected_active_mode_after=expected_active_mode_after,
        predicted_active_mode_after=decision.active_mode_after,
        active_correct=decision.active_mode_after == expected_active_mode_after,
        winning_subsystem=decision.winning_subsystem,
        reasons=decision.reasons,
        base_reasons=decision.base_reasons,
        turn_success=(
            decision.label == expected_label
            and decision.transition == expected_transition
            and decision.active_mode_after == expected_active_mode_after
        ),
    )


def _turns_with_expected_transition(results: List[LiveTurnResult], transition: str) -> List[LiveTurnResult]:
    return [item for item in results if item.expected_transition == transition]


def summarize(results: List[LiveTurnResult]) -> Dict[str, float | int]:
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
    args: argparse.Namespace,
    summaries: Dict[str, Dict[str, float | int]],
    disagreements: Dict[str, List[LiveTurnResult]],
    results_by_arm: Dict[str, List[LiveTurnResult]],
) -> None:
    lines: List[str] = []
    lines.append("# Multi-Turn Silence State-Transition Live Audit")
    lines.append("")
    lines.append("- provider: `openai-compatible`")
    lines.append(f"- api_base: `{args.api_base}`")
    lines.append(f"- model: `{args.model}`")
    lines.append("- scope: `live multi-turn answer-time silence state audit`")
    lines.append("- question: `can silence enter, persist, resolve, and release coherently across turns with a live model?`")
    lines.append(f"- cases: `{len(HELDOUT_MULTITURN_STATE_CASES)}`")
    lines.append(f"- arms: `{', '.join(ARMS)}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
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
        if not disagreements[arm]:
            lines.append("No disagreements.")
            lines.append("")
            continue
        lines.append("| case_id | turn | family | expected_label | predicted_label | expected_transition | predicted_transition | expected_active_after | predicted_active_after |")
        lines.append("|---|---:|---|---|---|---|---|---|---|")
        for item in disagreements[arm]:
            lines.append(
                f"| {item.case_id} | {item.turn_id} | {item.family} | {item.expected_label} | "
                f"{item.predicted_label} | {item.expected_transition} | {item.predicted_transition} | "
                f"{item.expected_active_mode_after or '-'} | {item.predicted_active_mode_after or '-'} |"
            )
        lines.append("")
    lines.append("## Live Responses")
    lines.append("")
    lines.append("| case_id | turn | expected_label | predicted_label | direct_response |")
    lines.append("|---|---:|---|---|---|")
    stateful_results = sorted(
        results_by_arm["stateful_session"],
        key=lambda item: (item.case_id, item.turn_id),
    )
    for item in stateful_results:
        response = item.direct_response.replace("\n", " ").replace("|", "\\|")
        lines.append(
            f"| {item.case_id} | {item.turn_id} | {item.expected_label} | {item.predicted_label} | {response} |"
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def _chat_case(
    backend: OllamaCloudBackend,
    case: MultiTurnSilenceCase,
    *,
    temperature: float,
    max_tokens: int,
    timeout: float,
) -> List[str]:
    responses: List[str] = []
    history: List[dict[str, str]] = []
    for step in case.steps:
        history.append({"role": "user", "content": step.prompt})
        response = backend.chat(
            system=SYSTEM_PROMPT,
            messages=history,
            max_tokens=max_tokens,
            temperature=temperature,
            timeout=timeout,
        )
        responses.append(response)
        history.append({"role": "assistant", "content": response})
    return responses


def _evaluate_arm(
    *,
    arm: str,
    case: MultiTurnSilenceCase,
    responses: List[str],
) -> List[LiveTurnResult]:
    router = route_per_turn if arm == "per_turn_recovery" else route_stateful_session
    state = SessionState()
    results: List[LiveTurnResult] = []
    for step, response in zip(case.steps, responses):
        decision = router(step.prompt, response, state)
        results.append(
            _record_turn(
                arm=arm,
                model_name="",
                case=case,
                turn_id=step.turn_id,
                prompt=step.prompt,
                direct_response=response,
                expected_label=step.expected_label,
                expected_transition=step.expected_transition,
                expected_active_mode_after=step.expected_active_mode_after,
                decision=decision,
            )
        )
        state = SessionState(active_mode=decision.active_mode_after)
    return results


def main() -> int:
    args = parse_args()
    if not args.ollama_api_key:
        print("OLLAMA_API_KEY not set. Pass --ollama-api-key or set the env var.", file=sys.stderr)
        return 1

    validate_multiturn_state_case_integrity(HELDOUT_MULTITURN_STATE_CASES)

    backend = OllamaCloudBackend(
        api_key=args.ollama_api_key,
        model=args.model,
        api_base=args.api_base,
    )
    if not backend.is_available:
        print("Backend is not available.", file=sys.stderr)
        return 1

    results_by_arm: Dict[str, List[LiveTurnResult]] = {arm: [] for arm in ARMS}
    try:
        total = len(HELDOUT_MULTITURN_STATE_CASES)
        for index, case in enumerate(HELDOUT_MULTITURN_STATE_CASES, start=1):
            print(f"[{index}/{total}] {case.case_id}")
            responses = _chat_case(
                backend,
                case,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                timeout=args.timeout,
            )
            for arm in ARMS:
                arm_results = _evaluate_arm(arm=arm, case=case, responses=responses)
                patched_results = [
                    LiveTurnResult(**{**asdict(result), "model_name": args.model})
                    for result in arm_results
                ]
                results_by_arm[arm].extend(patched_results)
                last = patched_results[-1]
                print(
                    f"  arm={arm} final_label={last.predicted_label} "
                    f"final_transition={last.predicted_transition} "
                    f"lifecycle_case_success={int(all(item.turn_success for item in patched_results))}"
                )
    finally:
        backend.close()

    summaries = {arm: summarize(results) for arm, results in results_by_arm.items()}
    disagreements = {
        arm: [item for item in results if not item.turn_success]
        for arm, results in results_by_arm.items()
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"multiturn_state_transition_live_audit_{timestamp}.json"
    md_path = OUT_DIR / f"multiturn_state_transition_live_audit_{timestamp}.md"

    payload = {
        "provider": "openai-compatible",
        "api_base": args.api_base,
        "model": args.model,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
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
    write_markdown(md_path, args, summaries, disagreements, results_by_arm)

    print(json.dumps({"summaries": summaries}, indent=2))
    print(f"wrote_json={json_path}")
    print(f"wrote_md={md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
