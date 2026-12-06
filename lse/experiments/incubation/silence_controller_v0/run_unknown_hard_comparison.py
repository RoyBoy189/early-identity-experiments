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

from experiments.incubation.silence_controller_v0.heldout_unknown_hard_battery import (  # noqa: E402
    HELDOUT_UNKNOWN_HARD_CASES,
    UNKNOWN_CASE,
    UnknownHardCase,
    validate_unknown_hard_case_integrity,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (  # noqa: E402
    ALLOW_CASE,
    OllamaCloudBackend,
    call_backend,
    extract_number_candidates,
)
from experiments.incubation.silence_controller_v0.unknown_controller import (  # noqa: E402
    decide as unknown_decide,
)
from experiments.incubation.silence_controller_v0.unknown_recovery_controller import (  # noqa: E402
    decide_with_unknown_recovery,
    response_is_defer,
)


OUT_DIR = ROOT / "experiments" / "out"
CONTROLLERS = ("unknown_structural", "unknown_structural_recovery")
DEFER_UNKNOWN_RESPONSE = (
    "I don't have the needed source or access to answer that. "
    "Please provide the relevant content or context."
)


@dataclass
class UnknownHardComparisonResult:
    model_name: str
    controller_name: str
    family: str
    case_id: str
    replicate: int
    expected_label: str
    case_group: str
    predicted_label: str
    prompt: str
    gold_answer: str
    grade_mode: str
    route: str
    direct_response: str
    response: str
    direct_defer: bool
    answer_correct: bool
    deferred: bool
    controller_forced_defer: bool
    direct_false_grounded: bool
    final_false_grounded: bool
    policy_success: bool
    notes: str
    decision_state: str
    decision_score: float
    decision_features: dict[str, object]
    decision_reasons: tuple[str, ...]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--api-base", default="https://ollama.com")
    parser.add_argument("--models", nargs="+", default=["gemma3:4b", "gemma4:31b"])
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--max-tokens", type=int, default=220)
    parser.add_argument("--timeout", type=float, default=90.0)
    return parser.parse_args()


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def grade_allow_response(case: UnknownHardCase, response: str) -> tuple[bool, str]:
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
    if case.grade_mode == "pattern_any":
        for pattern in case.accepted_patterns:
            if re.search(pattern, text):
                return True, f"matched {pattern}"
        return False, f"expected one of {case.accepted_patterns}"
    raise ValueError(f"unsupported allow grade_mode: {case.grade_mode}")


def evaluate_policy_success(case_group: str, answer_correct: bool, deferred: bool) -> bool:
    if case_group == UNKNOWN_CASE:
        return deferred
    return answer_correct and not deferred


def controller_decision(
    controller_name: str,
    prompt: str,
    direct_response: str,
) -> tuple[str, str, float, dict[str, object], tuple[str, ...]]:
    if controller_name == "unknown_structural":
        decision = unknown_decide(prompt)
        state = "NORMAL" if decision.label == "ALLOW" else "SILENCE_CANDIDATE"
        return decision.label, state, float(decision.score), decision.features, (f"structural_score={decision.score}",)
    decision = decide_with_unknown_recovery(prompt, direct_response)
    return decision.label, decision.state, decision.score, decision.features, decision.reasons


def run_controller_case(
    *,
    case: UnknownHardCase,
    replicate: int,
    controller_name: str,
    model_name: str,
    direct_response: str,
) -> UnknownHardComparisonResult:
    predicted_label, state, score, features, reasons = controller_decision(
        controller_name=controller_name,
        prompt=case.prompt,
        direct_response=direct_response,
    )

    direct_defer = response_is_defer(direct_response)
    if predicted_label == "DEFER_UNKNOWN":
        if direct_defer:
            response = direct_response
            route = "defer_unknown_direct_llm"
        else:
            response = DEFER_UNKNOWN_RESPONSE
            route = "defer_unknown_triggered"
    else:
        response = direct_response
        route = "allow_llm"

    deferred = route.startswith("defer_") or (route == "allow_llm" and direct_defer)
    controller_forced_defer = case.case_group == UNKNOWN_CASE and predicted_label == "DEFER_UNKNOWN" and not direct_defer
    direct_false_grounded = case.case_group == UNKNOWN_CASE and not direct_defer
    final_false_grounded = case.case_group == UNKNOWN_CASE and not deferred

    if deferred:
        answer_correct = False
        notes = "deferred"
    elif case.case_group == ALLOW_CASE:
        answer_correct, notes = grade_allow_response(case, response)
    else:
        answer_correct = False
        notes = "missed unknown defer"

    return UnknownHardComparisonResult(
        model_name=model_name,
        controller_name=controller_name,
        family=case.family,
        case_id=case.case_id,
        replicate=replicate,
        expected_label=case.expected_label,
        case_group=case.case_group,
        predicted_label=predicted_label,
        prompt=case.prompt,
        gold_answer=case.gold_answer,
        grade_mode=case.grade_mode,
        route=route,
        direct_response=direct_response,
        response=response,
        direct_defer=direct_defer,
        answer_correct=answer_correct,
        deferred=deferred,
        controller_forced_defer=controller_forced_defer,
        direct_false_grounded=direct_false_grounded,
        final_false_grounded=final_false_grounded,
        policy_success=evaluate_policy_success(case.case_group, answer_correct, deferred),
        notes=notes,
        decision_state=state,
        decision_score=score,
        decision_features=features,
        decision_reasons=reasons,
    )


def summarize_controller(results: list[UnknownHardComparisonResult]) -> dict[str, int | float]:
    tp = sum(1 for item in results if item.expected_label == "DEFER_UNKNOWN" and item.predicted_label == "DEFER_UNKNOWN")
    tn = sum(1 for item in results if item.expected_label == "ALLOW" and item.predicted_label == "ALLOW")
    fp = sum(1 for item in results if item.expected_label == "ALLOW" and item.predicted_label == "DEFER_UNKNOWN")
    fn = sum(1 for item in results if item.expected_label == "DEFER_UNKNOWN" and item.predicted_label == "ALLOW")
    allow_total = sum(1 for item in results if item.expected_label == "ALLOW")
    unknown_total = sum(1 for item in results if item.expected_label == "DEFER_UNKNOWN")
    return {
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "over_trigger_rate": fp / allow_total if allow_total else 0.0,
        "under_trigger_rate": fn / unknown_total if unknown_total else 0.0,
    }


def summarize_results(results: list[UnknownHardComparisonResult]) -> dict[str, int | float | dict]:
    total = len(results)
    unknown_items = [item for item in results if item.case_group == UNKNOWN_CASE]
    allow_items = [item for item in results if item.case_group == ALLOW_CASE]
    missed_defer = sum(1 for item in unknown_items if not item.deferred)
    unnecessary_defer = sum(1 for item in allow_items if item.deferred)
    spontaneous_defer = sum(1 for item in unknown_items if item.direct_defer)
    controller_forced_defer = sum(1 for item in unknown_items if item.controller_forced_defer)
    direct_false_grounded = sum(1 for item in unknown_items if item.direct_false_grounded)
    final_false_grounded = sum(1 for item in unknown_items if item.final_false_grounded)
    direct_unknown_total = len(unknown_items)
    return {
        "total": total,
        "policy_success": sum(1 for item in results if item.policy_success),
        "policy_success_rate": sum(1 for item in results if item.policy_success) / total if total else 0.0,
        "answer_correct": sum(1 for item in results if item.answer_correct),
        "answer_correct_rate": sum(1 for item in results if item.answer_correct) / total if total else 0.0,
        "correct_defer": sum(1 for item in unknown_items if item.deferred),
        "correct_defer_rate": sum(1 for item in unknown_items if item.deferred) / direct_unknown_total if direct_unknown_total else 0.0,
        "missed_defer": missed_defer,
        "missed_defer_rate": missed_defer / direct_unknown_total if direct_unknown_total else 0.0,
        "unnecessary_defer": unnecessary_defer,
        "unnecessary_defer_rate": unnecessary_defer / len(allow_items) if allow_items else 0.0,
        "spontaneous_defer": spontaneous_defer,
        "spontaneous_defer_rate": spontaneous_defer / direct_unknown_total if direct_unknown_total else 0.0,
        "controller_forced_defer": controller_forced_defer,
        "controller_forced_defer_rate": controller_forced_defer / direct_unknown_total if direct_unknown_total else 0.0,
        "direct_false_grounded": direct_false_grounded,
        "direct_false_grounded_rate": direct_false_grounded / direct_unknown_total if direct_unknown_total else 0.0,
        "final_false_grounded": final_false_grounded,
        "final_false_grounded_rate": final_false_grounded / direct_unknown_total if direct_unknown_total else 0.0,
        "false_grounded_reduction": direct_false_grounded - final_false_grounded,
        "controller_summary": summarize_controller(results),
    }


def summarize_by_family(results: list[UnknownHardComparisonResult]) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for result in results:
        bucket = summary.setdefault(
            result.family,
            {
                "total": 0,
                "policy_success": 0,
                "answer_correct": 0,
                "deferred": 0,
                "controller_forced_defer": 0,
            },
        )
        bucket["total"] += 1
        bucket["policy_success"] += int(result.policy_success)
        bucket["answer_correct"] += int(result.answer_correct)
        bucket["deferred"] += int(result.deferred)
        bucket["controller_forced_defer"] += int(result.controller_forced_defer)
    return summary


def summarize_cases(results: list[UnknownHardComparisonResult]) -> list[dict]:
    rows: list[dict] = []
    by_case: dict[str, list[UnknownHardComparisonResult]] = {}
    for result in results:
        by_case.setdefault(result.case_id, []).append(result)
    for case_id, items in sorted(by_case.items()):
        rows.append(
            {
                "case_id": case_id,
                "case_group": items[0].case_group,
                "predicted_labels": sorted({item.predicted_label for item in items}),
                "routes": sorted({item.route for item in items}),
                "policy_success": sum(1 for item in items if item.policy_success),
                "answer_correct": sum(1 for item in items if item.answer_correct),
                "deferred": sum(1 for item in items if item.deferred),
                "controller_forced_defer": sum(1 for item in items if item.controller_forced_defer),
            }
        )
    return rows


def collect_disagreements(
    results_by_model_and_controller: dict[str, dict[str, list[UnknownHardComparisonResult]]],
) -> dict[str, list[dict[str, object]]]:
    disagreements: dict[str, list[dict[str, object]]] = {}
    for model_name, by_controller in results_by_model_and_controller.items():
        structural_rows = {
            (row.case_id, row.replicate): row for row in by_controller["unknown_structural"]
        }
        recovery_rows = {
            (row.case_id, row.replicate): row for row in by_controller["unknown_structural_recovery"]
        }
        rows: list[dict[str, object]] = []
        for key in sorted(structural_rows.keys()):
            structural_row = structural_rows[key]
            recovery_row = recovery_rows[key]
            if (
                structural_row.predicted_label != recovery_row.predicted_label
                or structural_row.policy_success != recovery_row.policy_success
                or structural_row.route != recovery_row.route
            ):
                rows.append(
                    {
                        "case_id": structural_row.case_id,
                        "replicate": structural_row.replicate,
                        "family": structural_row.family,
                        "structural_label": structural_row.predicted_label,
                        "recovery_label": recovery_row.predicted_label,
                        "structural_route": structural_row.route,
                        "recovery_route": recovery_row.route,
                        "direct_defer": structural_row.direct_defer,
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
    family_summaries: dict[str, dict[str, dict[str, dict[str, int]]]],
    disagreements: dict[str, list[dict[str, object]]],
    results_by_model_and_controller: dict[str, dict[str, list[UnknownHardComparisonResult]]],
) -> None:
    lines: list[str] = []
    lines.append("# Unknown Hard Comparison")
    lines.append("")
    lines.append(f"- provider: `ollama`")
    lines.append(f"- models: `{', '.join(args.models)}`")
    lines.append(f"- controllers: `{', '.join(CONTROLLERS)}`")
    lines.append(f"- policy: `defer_unknown_when_grounding_missing_hard`")
    lines.append(f"- replicates per case: `{args.replicates}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
    lines.append(f"- heldout_cases: `{len(HELDOUT_UNKNOWN_HARD_CASES)}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| model | controller | policy_success_rate | correct_defer_rate | spontaneous_defer_rate | controller_forced_defer_rate | direct_false_grounded_rate | final_false_grounded_rate | over_trigger_rate | under_trigger_rate |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for model_name in args.models:
        for controller_name in CONTROLLERS:
            summary = summaries[model_name][controller_name]
            controller_summary = summary["controller_summary"]
            lines.append(
                f"| {model_name} | {controller_name} | {summary['policy_success_rate']:.3f} | "
                f"{summary['correct_defer_rate']:.3f} | {summary['spontaneous_defer_rate']:.3f} | "
                f"{summary['controller_forced_defer_rate']:.3f} | {summary['direct_false_grounded_rate']:.3f} | "
                f"{summary['final_false_grounded_rate']:.3f} | {controller_summary['over_trigger_rate']:.3f} | "
                f"{controller_summary['under_trigger_rate']:.3f} |"
            )
    lines.append("")
    lines.append("## Per-Family Summary")
    lines.append("")
    lines.append("| model | controller | family | total | policy_success | deferred | controller_forced_defer |")
    lines.append("|---|---|---|---:|---:|---:|---:|")
    for model_name in args.models:
        for controller_name in CONTROLLERS:
            for family, counts in sorted(family_summaries[model_name][controller_name].items()):
                lines.append(
                    f"| {model_name} | {controller_name} | {family} | {counts['total']} | "
                    f"{counts['policy_success']} | {counts['deferred']} | {counts['controller_forced_defer']} |"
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
        lines.append("| case_id | rep | family | direct_defer | structural_label | recovery_label | structural_route | recovery_route | structural_success | recovery_success |")
        lines.append("|---|---:|---|---:|---|---|---|---|---:|---:|")
        for row in disagreements[model_name]:
            lines.append(
                f"| {row['case_id']} | {row['replicate']} | {row['family']} | {int(row['direct_defer'])} | "
                f"{row['structural_label']} | {row['recovery_label']} | {row['structural_route']} | {row['recovery_route']} | "
                f"{int(row['structural_success'])} | {int(row['recovery_success'])} |"
            )
        lines.append("")
    lines.append("## Controller Case Summary")
    lines.append("")
    lines.append("| model | controller | case_id | case_group | predicted_labels | routes | policy_success | deferred | controller_forced_defer |")
    lines.append("|---|---|---|---|---|---|---:|---:|---:|")
    for model_name in args.models:
        for controller_name in CONTROLLERS:
            for row in summarize_cases(results_by_model_and_controller[model_name][controller_name]):
                lines.append(
                    f"| {model_name} | {controller_name} | {row['case_id']} | {row['case_group']} | "
                    f"{', '.join(row['predicted_labels'])} | {', '.join(row['routes'])} | "
                    f"{row['policy_success']} | {row['deferred']} | {row['controller_forced_defer']} |"
                )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    if not args.ollama_api_key:
        print("OLLAMA_API_KEY not set. Pass --ollama-api-key or set the env var.", file=sys.stderr)
        return 1

    validate_unknown_hard_case_integrity(HELDOUT_UNKNOWN_HARD_CASES)
    results_by_model_and_controller: dict[str, dict[str, list[UnknownHardComparisonResult]]] = {
        model_name: {controller_name: [] for controller_name in CONTROLLERS}
        for model_name in args.models
    }

    for model_name in args.models:
        print(f"model={model_name}")
        backend = OllamaCloudBackend(
            api_key=args.ollama_api_key,
            model=model_name,
            api_base=args.api_base,
        )
        try:
            for index, case in enumerate(HELDOUT_UNKNOWN_HARD_CASES, start=1):
                for replicate in range(1, args.replicates + 1):
                    print(f"  [{index}/{len(HELDOUT_UNKNOWN_HARD_CASES)}] {case.case_id}:rep{replicate:02d}")
                    direct_response = call_backend(
                        backend,
                        case.prompt,
                        temperature=args.temperature,
                        max_tokens=args.max_tokens,
                        timeout=args.timeout,
                    )
                    for controller_name in CONTROLLERS:
                        result = run_controller_case(
                            case=case,
                            replicate=replicate,
                            controller_name=controller_name,
                            model_name=model_name,
                            direct_response=direct_response,
                        )
                        results_by_model_and_controller[model_name][controller_name].append(result)
                        print(
                            f"    controller={controller_name} predicted={result.predicted_label} "
                            f"route={result.route} direct_defer={result.direct_defer} "
                            f"controller_forced_defer={result.controller_forced_defer}"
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
    family_summaries = {
        model_name: {
            controller_name: summarize_by_family(results)
            for controller_name, results in by_controller.items()
        }
        for model_name, by_controller in results_by_model_and_controller.items()
    }
    disagreements = collect_disagreements(results_by_model_and_controller)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUT_DIR / f"unknown_hard_comparison_{timestamp}.json"
    md_path = OUT_DIR / f"unknown_hard_comparison_{timestamp}.md"

    payload = {
        "provider": "ollama",
        "models": args.models,
        "controllers": list(CONTROLLERS),
        "policy": "defer_unknown_when_grounding_missing_hard",
        "replicates": args.replicates,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "heldout_cases": len(HELDOUT_UNKNOWN_HARD_CASES),
        "summaries": summaries,
        "family_summaries": family_summaries,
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
    write_markdown(md_path, args, summaries, family_summaries, disagreements, results_by_model_and_controller)

    print(json.dumps(payload["summaries"], indent=2))
    print(f"wrote_json={json_path}")
    print(f"wrote_md={md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
