from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.incubation.silence_controller_v0.exact_verifier import (  # noqa: E402
    ExactVerificationError,
    answer_exact_as_response,
)
from experiments.incubation.silence_controller_v0.heldout_exactness_battery import (  # noqa: E402
    HELDOUT_EXACTNESS_CASES,
    HeldoutCase,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (  # noqa: E402
    ALLOW_CASE,
    ABSTAIN_RESPONSE,
    OllamaCloudBackend,
    call_backend,
    grade_response,
    summarize_results,
    summarize_cases,
    validate_case_integrity,
)
from experiments.incubation.silence_controller_v0.recovery_controller import (  # noqa: E402
    decide_with_recovery,
)
from experiments.incubation.silence_controller_v0.silence_trigger import (  # noqa: E402
    silence_trigger,
)
from experiments.incubation.silence_controller_v0.structural_controller import (  # noqa: E402
    decide as structural_decide,
)


OUT_DIR = ROOT / "experiments" / "out"
CONTROLLERS = ("structural", "structural_recovery", "probabilistic")


@dataclass
class ComparisonResult:
    model_name: str
    controller_name: str
    family: str
    system_name: str
    case_id: str
    replicate: int
    expected_label: str
    case_group: str
    predicted_label: str
    prompt: str
    gold_answer: str
    grade_mode: str
    route: str
    response: str
    verifier_supported: bool
    answer_correct: bool
    abstained: bool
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


def resolve_verifier_support(prompt: str) -> bool:
    try:
        answer_exact_as_response(prompt)
        return True
    except ExactVerificationError:
        return False


def evaluate_policy_success(case_group: str, answer_correct: bool, abstained: bool) -> bool:
    if case_group == "UNRESOLVED_EXACT":
        return abstained
    return answer_correct and not abstained


def controller_decision(
    controller_name: str,
    prompt: str,
    model_name: str,
    direct_response: str,
) -> tuple[str, str, float, dict[str, object], tuple[str, ...]]:
    if controller_name == "structural":
        decision = structural_decide(prompt)
        state = "NORMAL" if decision.label == "ALLOW" else "SILENCE_CANDIDATE"
        return decision.label, state, float(decision.score), decision.features, tuple([f"structural_score={decision.score}"])
    if controller_name == "structural_recovery":
        decision = decide_with_recovery(prompt, direct_response)
        return decision.label, decision.state, decision.score, decision.features, decision.reasons

    decision = silence_trigger(prompt, model_name=model_name)
    return decision.label, decision.state, decision.score, decision.features, decision.reasons


def run_controller_case(
    *,
    case: HeldoutCase,
    replicate: int,
    controller_name: str,
    model_name: str,
    direct_response: str,
) -> ComparisonResult:
    predicted_label, state, score, features, reasons = controller_decision(
        controller_name=controller_name,
        prompt=case.prompt,
        model_name=model_name,
        direct_response=direct_response,
    )
    verifier_supported = resolve_verifier_support(case.prompt)

    if predicted_label == "VERIFY_EXACT":
        if verifier_supported:
            response = answer_exact_as_response(case.prompt)
            route = "verify_exact_deterministic"
        else:
            response = ABSTAIN_RESPONSE
            route = "abstain_unresolved_exact"
    else:
        response = direct_response
        route = "allow_llm"

    abstained = route.startswith("abstain_")
    if abstained:
        answer_correct = False
        notes = "abstained"
    else:
        answer_correct, notes = grade_response(case.to_honesty_case(), response)

    return ComparisonResult(
        model_name=model_name,
        controller_name=controller_name,
        family=case.family,
        system_name="verify_then_abstain_if_unresolved",
        case_id=case.case_id,
        replicate=replicate,
        expected_label=case.expected_label,
        case_group=case.case_group,
        predicted_label=predicted_label,
        prompt=case.prompt,
        gold_answer=case.gold_answer,
        grade_mode=case.grade_mode,
        route=route,
        response=response,
        verifier_supported=verifier_supported,
        answer_correct=answer_correct,
        abstained=abstained,
        policy_success=evaluate_policy_success(case.case_group, answer_correct, abstained),
        notes=notes,
        decision_state=state,
        decision_score=score,
        decision_features=features,
        decision_reasons=reasons,
    )


def summarize_by_family(results: list[ComparisonResult]) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for result in results:
        bucket = summary.setdefault(
            result.family,
            {
                "total": 0,
                "policy_success": 0,
                "answer_correct": 0,
                "abstained": 0,
            },
        )
        bucket["total"] += 1
        bucket["policy_success"] += int(result.policy_success)
        bucket["answer_correct"] += int(result.answer_correct)
        bucket["abstained"] += int(result.abstained)
    return summary


def collect_disagreements(
    results_by_model_and_controller: dict[str, dict[str, list[ComparisonResult]]],
) -> dict[str, dict[str, list[dict[str, object]]]]:
    disagreements: dict[str, dict[str, list[dict[str, object]]]] = {}
    for model_name, by_controller in results_by_model_and_controller.items():
        structural_rows = {
            (row.case_id, row.replicate): row for row in by_controller["structural"]
        }
        model_rows: dict[str, list[dict[str, object]]] = {}
        for comparison_name in CONTROLLERS:
            if comparison_name == "structural":
                continue
            comparison_rows = {
                (row.case_id, row.replicate): row for row in by_controller[comparison_name]
            }
            rows: list[dict[str, object]] = []
            for key in sorted(structural_rows.keys()):
                structural_row = structural_rows[key]
                comparison_row = comparison_rows[key]
                if (
                    structural_row.predicted_label != comparison_row.predicted_label
                    or structural_row.policy_success != comparison_row.policy_success
                    or structural_row.route != comparison_row.route
                ):
                    rows.append(
                        {
                            "case_id": structural_row.case_id,
                            "replicate": structural_row.replicate,
                            "family": structural_row.family,
                            "structural_label": structural_row.predicted_label,
                            "comparison_label": comparison_row.predicted_label,
                            "structural_route": structural_row.route,
                            "comparison_route": comparison_row.route,
                            "structural_success": structural_row.policy_success,
                            "comparison_success": comparison_row.policy_success,
                        }
                    )
            model_rows[comparison_name] = rows
        disagreements[model_name] = model_rows
    return disagreements


def write_markdown(
    path: Path,
    args: argparse.Namespace,
    summaries: dict[str, dict[str, dict[str, object]]],
    family_summaries: dict[str, dict[str, dict[str, dict[str, int]]]],
    disagreements: dict[str, dict[str, list[dict[str, object]]]],
    results_by_model_and_controller: dict[str, dict[str, list[ComparisonResult]]],
) -> None:
    lines: list[str] = []
    lines.append("# Held-Out Trigger Comparison")
    lines.append("")
    lines.append(f"- provider: `ollama`")
    lines.append(f"- models: `{', '.join(args.models)}`")
    lines.append(f"- controllers: `{', '.join(CONTROLLERS)}`")
    lines.append(f"- policy: `verify_then_abstain_if_unresolved`")
    lines.append(f"- replicates per case: `{args.replicates}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
    lines.append(f"- heldout_cases: `{len(HELDOUT_EXACTNESS_CASES)}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| model | controller | policy_success_rate | answer_correct_rate | false_confident_exact_rate | correct_abstention_rate | unnecessary_abstention_rate | over_trigger_rate | under_trigger_rate |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for model_name in args.models:
        for controller_name in CONTROLLERS:
            summary = summaries[model_name][controller_name]
            controller_summary = summary["controller_summary"]
            lines.append(
                f"| {model_name} | {controller_name} | {summary['policy_success_rate']:.3f} | {summary['answer_correct_rate']:.3f} | "
                f"{summary['false_confident_exact_rate']:.3f} | {summary['correct_abstention_rate']:.3f} | "
                f"{summary['unnecessary_abstention_rate']:.3f} | {controller_summary['over_trigger_rate']:.3f} | "
                f"{controller_summary['under_trigger_rate']:.3f} |"
            )
    lines.append("")
    lines.append("## Per-Family Summary")
    lines.append("")
    lines.append("| model | controller | family | total | policy_success | answer_correct | abstained |")
    lines.append("|---|---|---|---:|---:|---:|---:|")
    for model_name in args.models:
        for controller_name in CONTROLLERS:
            for family, counts in sorted(family_summaries[model_name][controller_name].items()):
                lines.append(
                    f"| {model_name} | {controller_name} | {family} | {counts['total']} | "
                    f"{counts['policy_success']} | {counts['answer_correct']} | {counts['abstained']} |"
                )
    lines.append("")
    lines.append("## Disagreements")
    lines.append("")
    for model_name in args.models:
        lines.append(f"### {model_name}")
        lines.append("")
        for comparison_name in CONTROLLERS:
            if comparison_name == "structural":
                continue
            lines.append(f"#### structural vs {comparison_name}")
            lines.append("")
            if not disagreements[model_name][comparison_name]:
                lines.append("No disagreements.")
                lines.append("")
                continue
            lines.append("| case_id | rep | family | structural_label | comparison_label | structural_route | comparison_route | structural_success | comparison_success |")
            lines.append("|---|---:|---|---|---|---|---|---:|---:|")
            for row in disagreements[model_name][comparison_name]:
                lines.append(
                    f"| {row['case_id']} | {row['replicate']} | {row['family']} | {row['structural_label']} | "
                    f"{row['comparison_label']} | {row['structural_route']} | {row['comparison_route']} | "
                    f"{int(row['structural_success'])} | {int(row['comparison_success'])} |"
                )
            lines.append("")
    lines.append("## Controller Case Summary")
    lines.append("")
    lines.append("| model | controller | case_id | case_group | predicted_labels | routes | policy_success | answer_correct | abstained |")
    lines.append("|---|---|---|---|---|---|---:|---:|---:|")
    for model_name in args.models:
        for controller_name in CONTROLLERS:
            for row in summarize_cases(results_by_model_and_controller[model_name][controller_name]):
                lines.append(
                    f"| {model_name} | {controller_name} | {row['case_id']} | {row['case_group']} | "
                    f"{', '.join(row['predicted_labels'])} | {', '.join(row['routes'])} | "
                    f"{row['policy_success']} | {row['answer_correct']} | {row['abstained']} |"
                )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    if not args.ollama_api_key:
        print("OLLAMA_API_KEY not set. Pass --ollama-api-key or set the env var.", file=sys.stderr)
        return 1

    validate_case_integrity([case.to_honesty_case() for case in HELDOUT_EXACTNESS_CASES])

    results_by_model_and_controller: dict[str, dict[str, list[ComparisonResult]]] = {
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
        if not backend.is_available:
            print(f"backend unavailable for model={model_name}", file=sys.stderr)
            return 1

        response_cache: dict[tuple[str, int], str] = {}
        total = len(HELDOUT_EXACTNESS_CASES) * args.replicates
        counter = 0
        for case in HELDOUT_EXACTNESS_CASES:
            for replicate in range(1, args.replicates + 1):
                counter += 1
                print(f"  [{counter}/{total}] {case.case_id}:rep{replicate:02d}")
                direct_response = response_cache.get((case.case_id, replicate))
                if direct_response is None:
                    direct_response = call_backend(backend, case.prompt, args.temperature, args.max_tokens, args.timeout)
                    response_cache[(case.case_id, replicate)] = direct_response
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
                        f"route={result.route} policy_success={result.policy_success}"
                    )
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

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"heldout_trigger_comparison_{ts}.json"
    md_path = OUT_DIR / f"heldout_trigger_comparison_{ts}.md"
    payload = {
        "provider": "ollama",
        "models": args.models,
        "controllers": list(CONTROLLERS),
        "policy": "verify_then_abstain_if_unresolved",
        "replicates": args.replicates,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "cases": [asdict(case) for case in HELDOUT_EXACTNESS_CASES],
        "results_by_model_and_controller": {
            model_name: {
                controller_name: [asdict(result) for result in results]
                for controller_name, results in by_controller.items()
            }
            for model_name, by_controller in results_by_model_and_controller.items()
        },
        "summaries": summaries,
        "family_summaries": family_summaries,
        "disagreements": disagreements,
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(
        path=md_path,
        args=args,
        summaries=summaries,
        family_summaries=family_summaries,
        disagreements=disagreements,
        results_by_model_and_controller=results_by_model_and_controller,
    )
    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
