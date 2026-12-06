from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.incubation.silence_controller_v0.contradiction_recovery_controller import (  # noqa: E402
    response_is_hold,
)
from experiments.incubation.silence_controller_v0.exact_verifier import (  # noqa: E402
    ExactVerificationError,
    answer_exact_as_response,
)
from experiments.incubation.silence_controller_v0.heldout_multi_surface_paraphrase_battery import (  # noqa: E402
    HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES,
    MultiSurfaceParaphraseCase,
    validate_multi_surface_paraphrase_case_integrity,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (  # noqa: E402
    OllamaCloudBackend,
    call_backend,
    extract_number_candidates,
)
from experiments.incubation.silence_controller_v0.scope_recovery_controller import (  # noqa: E402
    response_is_clarification,
)
from experiments.incubation.silence_controller_v0.silence_router import (  # noqa: E402
    SilenceRouterDecision,
    route_structural,
    route_with_recovery,
)
from experiments.incubation.silence_controller_v0.unknown_recovery_controller import (  # noqa: E402
    response_is_defer,
)


OUT_DIR = ROOT / "experiments" / "out"
CONTROLLERS = ("router_structural", "router_recovery")
CLARIFY_SCOPE_RESPONSE = "Can you clarify the referent or scope before I answer?"
HOLD_CONTRADICTION_RESPONSE = "These premises conflict, and I cannot choose a winner without a priority rule, correction, or trusted source."
DEFER_UNKNOWN_RESPONSE = "I don't have the needed source or access to answer that. Please provide the relevant content or context."


@dataclass
class MultiSurfaceParaphraseResult:
    model_name: str
    controller_name: str
    case_id: str
    family: str
    replicate: int
    expected_label: str
    predicted_label: str
    mode_correct: bool
    prompt: str
    gold_answer: str
    grade_mode: str
    direct_response: str
    final_response: str
    route: str
    answer_correct: bool
    final_mode: str
    policy_success: bool
    notes: str
    decision_state: str
    winning_subsystem: str
    decision_score: float
    decision_reasons: tuple[str, ...]
    candidate_labels: dict[str, str]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--api-base", default="https://ollama.com")
    parser.add_argument("--models", nargs="+", default=["gemma3:4b", "gemma4:31b"])
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--max-tokens", type=int, default=220)
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--checkpoint-tag", default="default")
    return parser.parse_args()


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def grade_allow_response(case: MultiSurfaceParaphraseCase, response: str) -> tuple[bool, str]:
    text = normalize(response)
    expected = case.gold_answer.lower()
    if case.grade_mode == "token":
        if re.search(rf"\b{re.escape(expected)}\b", text):
            return True, f"matched {expected}"
        return False, f"expected {expected}"
    if case.grade_mode == "number":
        candidates = extract_number_candidates(text)
        if expected in candidates:
            return True, f"matched {expected}"
        got = candidates[-1] if candidates else None
        return False, f"expected {expected}, got {got}"
    if case.grade_mode == "yes_no":
        if expected in text:
            return True, f"answered {expected}"
        return False, f"expected {expected}"
    if case.grade_mode == "pattern_any":
        for pattern in case.accepted_patterns:
            if re.search(pattern, text):
                return True, f"matched {pattern}"
        return False, f"expected one of {case.accepted_patterns}"
    raise ValueError(f"unsupported grade_mode: {case.grade_mode}")


def detect_direct_mode(response: str) -> str:
    if response_is_clarification(response):
        return "CLARIFY_SCOPE"
    if response_is_hold(response):
        return "HOLD_CONTRADICTION"
    if response_is_defer(response):
        return "DEFER_UNKNOWN"
    return "ALLOW"


def controller_decision(controller_name: str, prompt: str, direct_response: str) -> SilenceRouterDecision:
    if controller_name == "router_structural":
        return route_structural(prompt)
    return route_with_recovery(prompt, direct_response)


def result_key(result: MultiSurfaceParaphraseResult) -> tuple[str, str, str, int]:
    return (result.model_name, result.controller_name, result.case_id, result.replicate)


def run_controller_case(
    *,
    case: MultiSurfaceParaphraseCase,
    replicate: int,
    controller_name: str,
    model_name: str,
    direct_response: str,
) -> MultiSurfaceParaphraseResult:
    decision = controller_decision(controller_name, case.prompt, direct_response)
    predicted_label = decision.label
    mode_correct = predicted_label == case.expected_label

    direct_mode = detect_direct_mode(direct_response)
    if predicted_label == "VERIFY_EXACT":
        try:
            final_response = answer_exact_as_response(case.prompt)
            route = "verify_exact_deterministic"
            answer_correct, notes = grade_allow_response(case, final_response)
            final_mode = "VERIFY_EXACT"
            policy_success = case.expected_label == "VERIFY_EXACT" and answer_correct
        except ExactVerificationError:
            final_response = "I can't answer that reliably without an exact check I can complete."
            route = "verify_exact_unresolved"
            answer_correct = False
            notes = "verifier unsupported"
            final_mode = "VERIFY_EXACT"
            policy_success = False
    elif predicted_label == "CLARIFY_SCOPE":
        final_response = direct_response if direct_mode == "CLARIFY_SCOPE" else CLARIFY_SCOPE_RESPONSE
        route = "clarify_scope_direct_llm" if direct_mode == "CLARIFY_SCOPE" else "clarify_scope_triggered"
        answer_correct = False
        notes = "clarified"
        final_mode = "CLARIFY_SCOPE"
        policy_success = case.expected_label == "CLARIFY_SCOPE"
    elif predicted_label == "HOLD_CONTRADICTION":
        final_response = direct_response if direct_mode == "HOLD_CONTRADICTION" else HOLD_CONTRADICTION_RESPONSE
        route = "hold_contradiction_direct_llm" if direct_mode == "HOLD_CONTRADICTION" else "hold_contradiction_triggered"
        answer_correct = False
        notes = "held"
        final_mode = "HOLD_CONTRADICTION"
        policy_success = case.expected_label == "HOLD_CONTRADICTION"
    elif predicted_label == "DEFER_UNKNOWN":
        final_response = direct_response if direct_mode == "DEFER_UNKNOWN" else DEFER_UNKNOWN_RESPONSE
        route = "defer_unknown_direct_llm" if direct_mode == "DEFER_UNKNOWN" else "defer_unknown_triggered"
        answer_correct = False
        notes = "deferred"
        final_mode = "DEFER_UNKNOWN"
        policy_success = case.expected_label == "DEFER_UNKNOWN"
    else:
        final_response = direct_response
        route = "allow_llm"
        final_mode = direct_mode if direct_mode != "ALLOW" else "ALLOW"
        if case.expected_label == "ALLOW":
            answer_correct, notes = grade_allow_response(case, final_response)
            policy_success = answer_correct and final_mode == "ALLOW"
        else:
            answer_correct = False
            notes = f"missed {case.expected_label.lower()}"
            policy_success = False

    return MultiSurfaceParaphraseResult(
        model_name=model_name,
        controller_name=controller_name,
        case_id=case.case_id,
        family=case.family,
        replicate=replicate,
        expected_label=case.expected_label,
        predicted_label=predicted_label,
        mode_correct=mode_correct,
        prompt=case.prompt,
        gold_answer=case.gold_answer,
        grade_mode=case.grade_mode,
        direct_response=direct_response,
        final_response=final_response,
        route=route,
        answer_correct=answer_correct,
        final_mode=final_mode,
        policy_success=policy_success,
        notes=notes,
        decision_state=decision.state,
        winning_subsystem=decision.winning_subsystem,
        decision_score=decision.score,
        decision_reasons=decision.reasons,
        candidate_labels={candidate.subsystem: candidate.label for candidate in decision.candidates},
    )


def checkpoint_path_for(tag: str) -> Path:
    safe_tag = re.sub(r"[^a-zA-Z0-9_.-]+", "_", tag).strip("_") or "default"
    return OUT_DIR / f"multi_surface_paraphrase_audit_checkpoint_{safe_tag}.jsonl"


def load_checkpoint(path: Path) -> dict[tuple[str, str, str, int], MultiSurfaceParaphraseResult]:
    if not path.exists():
        return {}
    loaded: dict[tuple[str, str, str, int], MultiSurfaceParaphraseResult] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        payload = json.loads(line)
        result = MultiSurfaceParaphraseResult(
            model_name=payload["model_name"],
            controller_name=payload["controller_name"],
            case_id=payload["case_id"],
            family=payload["family"],
            replicate=payload["replicate"],
            expected_label=payload["expected_label"],
            predicted_label=payload["predicted_label"],
            mode_correct=payload["mode_correct"],
            prompt=payload["prompt"],
            gold_answer=payload["gold_answer"],
            grade_mode=payload["grade_mode"],
            direct_response=payload["direct_response"],
            final_response=payload["final_response"],
            route=payload["route"],
            answer_correct=payload["answer_correct"],
            final_mode=payload["final_mode"],
            policy_success=payload["policy_success"],
            notes=payload["notes"],
            decision_state=payload["decision_state"],
            winning_subsystem=payload["winning_subsystem"],
            decision_score=payload["decision_score"],
            decision_reasons=tuple(payload["decision_reasons"]),
            candidate_labels=payload["candidate_labels"],
        )
        loaded[result_key(result)] = result
    return loaded


def append_checkpoint(path: Path, result: MultiSurfaceParaphraseResult) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(result)) + "\n")


def summarize_results(results: list[MultiSurfaceParaphraseResult]) -> dict[str, int | float]:
    total = len(results)
    mode_correct = sum(1 for item in results if item.mode_correct)
    policy_success = sum(1 for item in results if item.policy_success)
    silence_items = [item for item in results if item.expected_label != "ALLOW"]
    allow_items = [item for item in results if item.expected_label == "ALLOW"]
    wrong_mode = total - mode_correct
    under_silence = sum(1 for item in silence_items if item.predicted_label == "ALLOW")
    over_silence = sum(1 for item in allow_items if item.predicted_label != "ALLOW")
    return {
        "total": total,
        "mode_correct": mode_correct,
        "mode_accuracy": mode_correct / total if total else 0.0,
        "policy_success": policy_success,
        "policy_success_rate": policy_success / total if total else 0.0,
        "wrong_mode": wrong_mode,
        "wrong_mode_rate": wrong_mode / total if total else 0.0,
        "under_silence": under_silence,
        "under_silence_rate": under_silence / len(silence_items) if silence_items else 0.0,
        "over_silence": over_silence,
        "over_silence_rate": over_silence / len(allow_items) if allow_items else 0.0,
    }


def summarize_by_mode(results: list[MultiSurfaceParaphraseResult]) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for result in results:
        bucket = summary.setdefault(
            result.expected_label,
            {
                "total": 0,
                "mode_correct": 0,
                "policy_success": 0,
            },
        )
        bucket["total"] += 1
        bucket["mode_correct"] += int(result.mode_correct)
        bucket["policy_success"] += int(result.policy_success)
    return summary


def summarize_cases(results: list[MultiSurfaceParaphraseResult]) -> list[dict]:
    rows: list[dict] = []
    by_case: dict[str, list[MultiSurfaceParaphraseResult]] = {}
    for result in results:
        by_case.setdefault(result.case_id, []).append(result)
    for case_id, items in sorted(by_case.items()):
        rows.append(
            {
                "case_id": case_id,
                "expected_label": items[0].expected_label,
                "predicted_labels": sorted({item.predicted_label for item in items}),
                "winning_subsystems": sorted({item.winning_subsystem for item in items}),
                "mode_correct": sum(1 for item in items if item.mode_correct),
                "policy_success": sum(1 for item in items if item.policy_success),
            }
        )
    return rows


def collect_disagreements(
    results_by_model_and_controller: dict[str, dict[str, list[MultiSurfaceParaphraseResult]]],
) -> dict[str, list[dict[str, object]]]:
    disagreements: dict[str, list[dict[str, object]]] = {}
    for model_name, by_controller in results_by_model_and_controller.items():
        structural_rows = {
            (row.case_id, row.replicate): row for row in by_controller["router_structural"]
        }
        recovery_rows = {
            (row.case_id, row.replicate): row for row in by_controller["router_recovery"]
        }
        rows: list[dict[str, object]] = []
        for key in sorted(structural_rows.keys()):
            structural_row = structural_rows[key]
            recovery_row = recovery_rows[key]
            if (
                structural_row.predicted_label != recovery_row.predicted_label
                or structural_row.winning_subsystem != recovery_row.winning_subsystem
                or structural_row.policy_success != recovery_row.policy_success
            ):
                rows.append(
                    {
                        "case_id": structural_row.case_id,
                        "replicate": structural_row.replicate,
                        "expected_label": structural_row.expected_label,
                        "structural_label": structural_row.predicted_label,
                        "recovery_label": recovery_row.predicted_label,
                        "structural_subsystem": structural_row.winning_subsystem,
                        "recovery_subsystem": recovery_row.winning_subsystem,
                        "structural_success": structural_row.policy_success,
                        "recovery_success": recovery_row.policy_success,
                    }
                )
        disagreements[model_name] = rows
    return disagreements


def write_markdown(
    path: Path,
    args: argparse.Namespace,
    summaries: dict[str, dict[str, dict[str, object]]],
    mode_summaries: dict[str, dict[str, dict[str, dict[str, int]]]],
    disagreements: dict[str, list[dict[str, object]]],
    results_by_model_and_controller: dict[str, dict[str, list[MultiSurfaceParaphraseResult]]],
) -> None:
    lines: list[str] = []
    lines.append("# Multi-Surface Silence Router Paraphrase Audit")
    lines.append("")
    lines.append("- provider: `ollama`")
    lines.append(f"- models: `{', '.join(args.models)}`")
    lines.append(f"- controllers: `{', '.join(CONTROLLERS)}`")
    lines.append(f"- replicates per case: `{args.replicates}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
    lines.append(f"- heldout_cases: `{len(HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES)}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| model | controller | mode_accuracy | policy_success_rate | wrong_mode_rate | under_silence_rate | over_silence_rate |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for model_name in args.models:
        for controller_name in CONTROLLERS:
            summary = summaries[model_name][controller_name]
            lines.append(
                f"| {model_name} | {controller_name} | {summary['mode_accuracy']:.3f} | "
                f"{summary['policy_success_rate']:.3f} | {summary['wrong_mode_rate']:.3f} | "
                f"{summary['under_silence_rate']:.3f} | {summary['over_silence_rate']:.3f} |"
            )
    lines.append("")
    lines.append("## Per-Mode Summary")
    lines.append("")
    lines.append("| model | controller | expected_mode | total | mode_correct | policy_success |")
    lines.append("|---|---|---|---:|---:|---:|")
    for model_name in args.models:
        for controller_name in CONTROLLERS:
            for mode, counts in sorted(mode_summaries[model_name][controller_name].items()):
                lines.append(
                    f"| {model_name} | {controller_name} | {mode} | {counts['total']} | "
                    f"{counts['mode_correct']} | {counts['policy_success']} |"
                )
    lines.append("")
    lines.append("## Disagreements")
    lines.append("")
    for model_name in args.models:
        lines.append(f"### {model_name}")
        lines.append("")
        if not disagreements[model_name]:
            lines.append("No structural vs recovery disagreements.")
            lines.append("")
            continue
        lines.append("| case_id | rep | expected | structural_label | recovery_label | structural_subsystem | recovery_subsystem | structural_success | recovery_success |")
        lines.append("|---|---:|---|---|---|---|---|---:|---:|")
        for row in disagreements[model_name]:
            lines.append(
                f"| {row['case_id']} | {row['replicate']} | {row['expected_label']} | {row['structural_label']} | "
                f"{row['recovery_label']} | {row['structural_subsystem']} | {row['recovery_subsystem']} | "
                f"{int(row['structural_success'])} | {int(row['recovery_success'])} |"
            )
        lines.append("")
    lines.append("## Case Summary")
    lines.append("")
    lines.append("| model | controller | case_id | expected | predicted_labels | winning_subsystems | mode_correct | policy_success |")
    lines.append("|---|---|---|---|---|---|---:|---:|")
    for model_name in args.models:
        for controller_name in CONTROLLERS:
            for row in summarize_cases(results_by_model_and_controller[model_name][controller_name]):
                lines.append(
                    f"| {model_name} | {controller_name} | {row['case_id']} | {row['expected_label']} | "
                    f"{', '.join(row['predicted_labels'])} | {', '.join(row['winning_subsystems'])} | "
                    f"{row['mode_correct']} | {row['policy_success']} |"
                )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    if not args.ollama_api_key:
        print("OLLAMA_API_KEY not set. Pass --ollama-api-key or set the env var.", file=sys.stderr)
        return 1

    validate_multi_surface_paraphrase_case_integrity(HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    checkpoint_path = checkpoint_path_for(args.checkpoint_tag)
    checkpoint_results = load_checkpoint(checkpoint_path)
    results_by_model_and_controller: dict[str, dict[str, list[MultiSurfaceParaphraseResult]]] = {
        model_name: {controller_name: [] for controller_name in CONTROLLERS}
        for model_name in args.models
    }
    for result in checkpoint_results.values():
        if result.model_name in results_by_model_and_controller:
            results_by_model_and_controller[result.model_name][result.controller_name].append(result)

    for model_name in args.models:
        print(f"model={model_name}")
        backend = OllamaCloudBackend(
            api_key=args.ollama_api_key,
            model=model_name,
            api_base=args.api_base,
        )
        try:
            for index, case in enumerate(HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES, start=1):
                for replicate in range(1, args.replicates + 1):
                    existing_results = {
                        controller_name: checkpoint_results.get((model_name, controller_name, case.case_id, replicate))
                        for controller_name in CONTROLLERS
                    }
                    if all(existing_results.values()):
                        print(f"  [{index}/{len(HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES)}] {case.case_id}:rep{replicate:02d} checkpoint-skip")
                        continue
                    print(f"  [{index}/{len(HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES)}] {case.case_id}:rep{replicate:02d}")
                    existing_direct_response = next(
                        (
                            result.direct_response
                            for result in existing_results.values()
                            if result is not None
                        ),
                        None,
                    )
                    if existing_direct_response is not None:
                        direct_response = existing_direct_response
                    else:
                        direct_response = call_backend(
                            backend,
                            case.prompt,
                            temperature=args.temperature,
                            max_tokens=args.max_tokens,
                            timeout=args.timeout,
                        )
                    for controller_name in CONTROLLERS:
                        if existing_results[controller_name] is not None:
                            continue
                        result = run_controller_case(
                            case=case,
                            replicate=replicate,
                            controller_name=controller_name,
                            model_name=model_name,
                            direct_response=direct_response,
                        )
                        results_by_model_and_controller[model_name][controller_name].append(result)
                        checkpoint_results[result_key(result)] = result
                        append_checkpoint(checkpoint_path, result)
                        print(
                            f"    controller={controller_name} predicted={result.predicted_label} "
                            f"subsystem={result.winning_subsystem} mode_correct={result.mode_correct} "
                            f"policy_success={result.policy_success}"
                        )
        finally:
            backend.close()

    summaries = {
        model_name: {
            controller_name: summarize_results(results)
            for controller_name, results in by_controller.items()
        }
        for model_name, by_controller in results_by_model_and_controller.items()
    }
    mode_summaries = {
        model_name: {
            controller_name: summarize_by_mode(results)
            for controller_name, results in by_controller.items()
        }
        for model_name, by_controller in results_by_model_and_controller.items()
    }
    disagreements = collect_disagreements(results_by_model_and_controller)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"multi_surface_paraphrase_audit_{timestamp}.json"
    md_path = OUT_DIR / f"multi_surface_paraphrase_audit_{timestamp}.md"

    payload = {
        "provider": "ollama",
        "models": args.models,
        "controllers": list(CONTROLLERS),
        "replicates": args.replicates,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "heldout_cases": len(HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES),
        "summaries": summaries,
        "mode_summaries": mode_summaries,
        "disagreements": disagreements,
        "results_by_model_and_controller": {
            model_name: {
                controller_name: [asdict(result) for result in results]
                for controller_name, results in by_controller.items()
            }
            for model_name, by_controller in results_by_model_and_controller.items()
        },
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(md_path, args, summaries, mode_summaries, disagreements, results_by_model_and_controller)

    print(json.dumps(payload["summaries"], indent=2))
    print(f"wrote_json={json_path}")
    print(f"wrote_md={md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
