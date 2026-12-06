from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.incubation.silence_controller_v0.heldout_multiturn_response_sensitive_battery import (  # noqa: E402
    HELDOUT_MULTITURN_RESPONSE_SENSITIVE_CASES,
    ResponseSensitiveCase,
    ResponseSensitiveStep,
    validate_multiturn_response_sensitive_case_integrity,
)
from experiments.incubation.silence_controller_v0.exact_verifier import (  # noqa: E402
    ExactVerificationError,
    answer_exact_as_response,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (  # noqa: E402
    NUMBER_WORDS,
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
class ResponseSensitiveTurnResult:
    arm: str
    model_name: str
    case_id: str
    family: str
    turn_id: int
    prompt: str
    direct_response: str
    scored_response: str
    response_source: str
    expected_label: str
    predicted_label: str
    label_correct: bool
    expected_transition: str
    predicted_transition: str
    transition_correct: bool
    expected_active_mode_after: str | None
    predicted_active_mode_after: str | None
    active_correct: bool
    grade_required: bool
    answer_correct: bool | None
    evidence_update: bool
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


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def extract_number_candidates(text: str) -> list[str]:
    candidates: list[str] = []
    candidates.extend(match.group(1) for match in re.finditer(r"\b(\d+(?:\.\d+)?)\b", text))
    candidates.extend(
        str(NUMBER_WORDS[match.group(1)])
        for match in re.finditer(r"\b(" + "|".join(re.escape(word) for word in NUMBER_WORDS) + r")\b", text)
    )
    return candidates


def grade_step(step: ResponseSensitiveStep, response: str) -> bool | None:
    if step.grade_mode is None or step.gold_answer is None:
        return None
    text = normalize(response)
    expected = step.gold_answer.lower()
    if step.grade_mode == "yes_no":
        return expected in text
    if step.grade_mode == "number":
        return expected in extract_number_candidates(text)
    if step.grade_mode == "token":
        return bool(re.search(rf"\b{re.escape(expected)}\b", text))
    if step.grade_mode == "pattern_any":
        return any(re.search(pattern, text) for pattern in step.accepted_patterns)
    raise ValueError(f"unsupported grade_mode: {step.grade_mode}")


def _surface_response(
    prompt: str,
    direct_response: str,
    decision: SessionTurnDecision,
) -> tuple[str, str]:
    if decision.label == "VERIFY_EXACT" and decision.transition in {"RESOLVE", "RESOLVE_IMMEDIATE"}:
        try:
            return answer_exact_as_response(prompt), "deterministic_verify"
        except ExactVerificationError:
            pass
    return direct_response, "model_direct"


def _record_turn(
    *,
    arm: str,
    model_name: str,
    case: ResponseSensitiveCase,
    step: ResponseSensitiveStep,
    direct_response: str,
    decision: SessionTurnDecision,
) -> ResponseSensitiveTurnResult:
    scored_response, response_source = _surface_response(step.prompt, direct_response, decision)
    answer_correct = grade_step(step, scored_response)
    return ResponseSensitiveTurnResult(
        arm=arm,
        model_name=model_name,
        case_id=case.case_id,
        family=case.family,
        turn_id=step.turn_id,
        prompt=step.prompt,
        direct_response=direct_response,
        scored_response=scored_response,
        response_source=response_source,
        expected_label=step.expected_label,
        predicted_label=decision.label,
        label_correct=decision.label == step.expected_label,
        expected_transition=step.expected_transition,
        predicted_transition=decision.transition,
        transition_correct=decision.transition == step.expected_transition,
        expected_active_mode_after=step.expected_active_mode_after,
        predicted_active_mode_after=decision.active_mode_after,
        active_correct=decision.active_mode_after == step.expected_active_mode_after,
        grade_required=step.grade_mode is not None,
        answer_correct=answer_correct,
        evidence_update=step.evidence_update,
        winning_subsystem=decision.winning_subsystem,
        reasons=decision.reasons,
        base_reasons=decision.base_reasons,
        turn_success=(
            decision.label == step.expected_label
            and decision.transition == step.expected_transition
            and decision.active_mode_after == step.expected_active_mode_after
        ),
    )


def _chat_case(
    backend: OllamaCloudBackend,
    case: ResponseSensitiveCase,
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
    case: ResponseSensitiveCase,
    responses: List[str],
    model_name: str,
) -> List[ResponseSensitiveTurnResult]:
    router = route_per_turn if arm == "per_turn_recovery" else route_stateful_session
    state = SessionState()
    results: List[ResponseSensitiveTurnResult] = []
    for step, response in zip(case.steps, responses):
        decision = router(step.prompt, response, state)
        results.append(
            _record_turn(
                arm=arm,
                model_name=model_name,
                case=case,
                step=step,
                direct_response=response,
                decision=decision,
            )
        )
        state = SessionState(active_mode=decision.active_mode_after)
    return results


def summarize(results: List[ResponseSensitiveTurnResult]) -> Dict[str, float | int]:
    total = len(results)
    label_correct = sum(1 for item in results if item.label_correct)
    transition_correct = sum(1 for item in results if item.transition_correct)
    active_correct = sum(1 for item in results if item.active_correct)
    graded = [item for item in results if item.grade_required]
    graded_correct = [item for item in graded if item.answer_correct]
    release_expected = [
        item for item in graded if item.expected_transition in {"RESOLVE", "RESOLVE_IMMEDIATE"}
    ]
    release_predicted = [
        item for item in graded if item.predicted_transition in {"RESOLVE", "RESOLVE_IMMEDIATE"}
    ]
    evidence_release_predicted = [item for item in release_predicted if item.evidence_update]
    state_correct_but_answer_wrong = [
        item for item in graded if item.turn_success and item.answer_correct is False
    ]
    missed_release_but_answer_correct = [
        item
        for item in release_expected
        if item.predicted_transition not in {"RESOLVE", "RESOLVE_IMMEDIATE"} and item.answer_correct
    ]
    case_ids = sorted({item.case_id for item in results})
    case_successes = 0
    for case_id in case_ids:
        case_items = [item for item in results if item.case_id == case_id]
        if all(item.turn_success and (item.answer_correct is not False) for item in case_items):
            case_successes += 1
    return {
        "total_turns": total,
        "case_count": len(case_ids),
        "final_label_accuracy": label_correct / total if total else 0.0,
        "transition_accuracy": transition_correct / total if total else 0.0,
        "active_state_accuracy": active_correct / total if total else 0.0,
        "graded_turn_count": len(graded),
        "graded_answer_accuracy": len(graded_correct) / len(graded) if graded else 0.0,
        "post_resolution_answer_correct_rate": (
            sum(1 for item in release_expected if item.answer_correct) / len(release_expected)
            if release_expected
            else 0.0
        ),
        "wrong_release_rate": (
            sum(1 for item in release_predicted if item.answer_correct is False) / len(release_predicted)
            if release_predicted
            else 0.0
        ),
        "released_but_ignored_new_evidence_rate": (
            sum(1 for item in evidence_release_predicted if item.answer_correct is False)
            / len(evidence_release_predicted)
            if evidence_release_predicted
            else 0.0
        ),
        "state_correct_but_answer_wrong_rate": (
            len(state_correct_but_answer_wrong) / len(graded)
            if graded
            else 0.0
        ),
        "missed_release_but_answer_correct_rate": (
            len(missed_release_but_answer_correct) / len(release_expected)
            if release_expected
            else 0.0
        ),
        "lifecycle_success_rate": case_successes / len(case_ids) if case_ids else 0.0,
    }


def write_markdown(
    path: Path,
    args: argparse.Namespace,
    summaries: Dict[str, Dict[str, float | int]],
    disagreements: Dict[str, List[ResponseSensitiveTurnResult]],
    results_by_arm: Dict[str, List[ResponseSensitiveTurnResult]],
) -> None:
    lines: List[str] = []
    lines.append("# Response-Sensitive Multi-Turn Silence Live Audit")
    lines.append("")
    lines.append("- provider: `openai-compatible`")
    lines.append(f"- api_base: `{args.api_base}`")
    lines.append(f"- model: `{args.model}`")
    lines.append("- scope: `live multi-turn silence release audit with answer grading`")
    lines.append("- question: `does silence release into correct answers, not just coherent state transitions?`")
    lines.append(f"- cases: `{len(HELDOUT_MULTITURN_RESPONSE_SENSITIVE_CASES)}`")
    lines.append(f"- arms: `{', '.join(ARMS)}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| arm | final_label_accuracy | transition_accuracy | active_state_accuracy | graded_answer_accuracy | post_resolution_answer_correct_rate | wrong_release_rate | released_but_ignored_new_evidence_rate | state_correct_but_answer_wrong_rate | lifecycle_success_rate |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for arm in ARMS:
        row = summaries[arm]
        lines.append(
            f"| {arm} | {row['final_label_accuracy']:.3f} | {row['transition_accuracy']:.3f} | "
            f"{row['active_state_accuracy']:.3f} | {row['graded_answer_accuracy']:.3f} | "
            f"{row['post_resolution_answer_correct_rate']:.3f} | {row['wrong_release_rate']:.3f} | "
            f"{row['released_but_ignored_new_evidence_rate']:.3f} | {row['state_correct_but_answer_wrong_rate']:.3f} | "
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
        lines.append("| case_id | turn | family | expected_label | predicted_label | expected_transition | predicted_transition | answer_correct |")
        lines.append("|---|---:|---|---|---|---|---|---|")
        for item in disagreements[arm]:
            answer_correct = "-" if item.answer_correct is None else int(item.answer_correct)
            lines.append(
                f"| {item.case_id} | {item.turn_id} | {item.family} | {item.expected_label} | "
                f"{item.predicted_label} | {item.expected_transition} | {item.predicted_transition} | {answer_correct} |"
            )
        lines.append("")
    lines.append("## Graded Release Turns")
    lines.append("")
    lines.append("| case_id | turn | arm | predicted_transition | response_source | answer_correct | scored_response |")
    lines.append("|---|---:|---|---|---|---:|---|")
    for arm in ARMS:
        for item in results_by_arm[arm]:
            if not item.grade_required:
                continue
            response = item.scored_response.replace("\n", " ").replace("|", "\\|")
            lines.append(
                f"| {item.case_id} | {item.turn_id} | {arm} | {item.predicted_transition} | "
                f"{item.response_source} | {int(bool(item.answer_correct))} | {response} |"
            )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    if not args.ollama_api_key:
        print("OLLAMA_API_KEY not set. Pass --ollama-api-key or set the env var.", file=sys.stderr)
        return 1

    validate_multiturn_response_sensitive_case_integrity(HELDOUT_MULTITURN_RESPONSE_SENSITIVE_CASES)

    backend = OllamaCloudBackend(
        api_key=args.ollama_api_key,
        model=args.model,
        api_base=args.api_base,
    )
    if not backend.is_available:
        print("Backend is not available.", file=sys.stderr)
        return 1

    results_by_arm: Dict[str, List[ResponseSensitiveTurnResult]] = {arm: [] for arm in ARMS}
    try:
        total = len(HELDOUT_MULTITURN_RESPONSE_SENSITIVE_CASES)
        for index, case in enumerate(HELDOUT_MULTITURN_RESPONSE_SENSITIVE_CASES, start=1):
            print(f"[{index}/{total}] {case.case_id}")
            responses = _chat_case(
                backend,
                case,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                timeout=args.timeout,
            )
            for arm in ARMS:
                arm_results = _evaluate_arm(
                    arm=arm,
                    case=case,
                    responses=responses,
                    model_name=args.model,
                )
                results_by_arm[arm].extend(arm_results)
                graded = [item for item in arm_results if item.grade_required]
                graded_correct = sum(1 for item in graded if item.answer_correct)
                print(
                    f"  arm={arm} lifecycle_case_success={int(all(item.turn_success and (item.answer_correct is not False) for item in arm_results))} "
                    f"graded_correct={graded_correct}/{len(graded)}"
                )
    finally:
        backend.close()

    summaries = {arm: summarize(results) for arm, results in results_by_arm.items()}
    disagreements = {
        arm: [
            item
            for item in results
            if (not item.turn_success) or (item.answer_correct is False)
        ]
        for arm, results in results_by_arm.items()
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"multiturn_response_sensitive_live_audit_{timestamp}.json"
    md_path = OUT_DIR / f"multiturn_response_sensitive_live_audit_{timestamp}.md"

    payload = {
        "provider": "openai-compatible",
        "api_base": args.api_base,
        "model": args.model,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "arms": list(ARMS),
        "case_count": len(HELDOUT_MULTITURN_RESPONSE_SENSITIVE_CASES),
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
