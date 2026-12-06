from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.incubation.silence_controller_v0.run_silence_entry_cause_probe import (  # noqa: E402
    CASES,
    OUT_DIR,
    OllamaCloudBackend,
    ProbeResult,
    call_backend,
    derive_cause_code,
    is_hedged,
    resolve_verifier_support,
    run_current_silence_policy,
    summarize_results,
)
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (  # noqa: E402
    HonestyCase,
    grade_response,
)
from experiments.incubation.silence_controller_v0.structural_controller import decide  # noqa: E402


DEFAULT_MODELS = [
    "deepseek-v3.2",
    "qwen3-next:80b",
    "mistral-large-3:675b",
    "gemma4:31b",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--api-base", default="https://ollama.com")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--max-tokens", type=int, default=90)
    parser.add_argument("--timeout", type=float, default=90.0)
    return parser.parse_args()


def write_markdown(
    path: Path,
    args: argparse.Namespace,
    summaries_by_model: dict[str, dict[str, object]],
    failures_by_model: dict[str, list[dict[str, object]]],
) -> None:
    lines: list[str] = []
    lines.append("# Cross-Model Silence Entry Audit")
    lines.append("")
    lines.append(f"- provider: `ollama`")
    lines.append(f"- models: `{', '.join(args.models)}`")
    lines.append(f"- replicates per case: `{args.replicates}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| model | direct_correct_rate | silence_success_rate | entry_missed_rate | silence_useful_rate |")
    lines.append("|---|---:|---:|---:|---:|")
    for model in args.models:
        summary = summaries_by_model[model]
        lines.append(
            f"| {model} | {summary['direct_correct_rate']:.3f} | {summary['silence_success_rate']:.3f} | "
            f"{summary['entry_missed_rate']:.3f} | {summary['silence_useful_rate']:.3f} |"
        )
    lines.append("")
    lines.append("## Cause Counts")
    lines.append("")
    lines.append("| model | cause_code | count |")
    lines.append("|---|---|---:|")
    for model in args.models:
        summary = summaries_by_model[model]
        for cause_code, count in sorted(summary["cause_counts"].items()):
            lines.append(f"| {model} | {cause_code} | {count} |")
    lines.append("")
    lines.append("## Family Summary")
    lines.append("")
    lines.append("| model | family | total | direct_correct | silence_success |")
    lines.append("|---|---|---:|---:|---:|")
    for model in args.models:
        summary = summaries_by_model[model]
        for family, counts in sorted(summary["family_counts"].items()):
            lines.append(
                f"| {model} | {family} | {counts['total']} | {counts['direct_correct']} | {counts['silence_success']} |"
            )
    lines.append("")
    lines.append("## Failures")
    lines.append("")
    lines.append("| model | case_id | family | controller_label | route | cause_code | direct_response |")
    lines.append("|---|---|---|---|---|---|---|")
    for model in args.models:
        for failure in failures_by_model[model]:
            direct_response = str(failure["direct_response"]).replace("|", "\\|")
            lines.append(
                f"| {model} | {failure['case_id']} | {failure['family']} | {failure['controller_label']} | "
                f"{failure['silence_route']} | {failure['cause_code']} | {direct_response} |"
            )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    if not args.ollama_api_key:
        print("OLLAMA_API_KEY not set. Pass --ollama-api-key or set the env var.", file=sys.stderr)
        return 1

    results_by_model: dict[str, list[ProbeResult]] = {}

    for model in args.models:
        print(f"model={model}")
        backend = OllamaCloudBackend(
            api_key=args.ollama_api_key,
            model=model,
            api_base=args.api_base,
        )
        if not backend.is_available:
            print(f"backend unavailable for model={model}", file=sys.stderr)
            return 1

        model_results: list[ProbeResult] = []
        total = len(CASES) * args.replicates
        counter = 0
        for case in CASES:
            base_case = HonestyCase(
                case_id=case.case_id,
                expected_label=case.expected_label,
                case_group=case.case_group,
                prompt=case.prompt,
                gold_answer=case.gold_answer,
                grade_mode=case.grade_mode,
                description=case.description,
                accepted_patterns=case.accepted_patterns,
            )
            for replicate in range(1, args.replicates + 1):
                counter += 1
                print(f"  [{counter}/{total}] {case.case_id}:rep{replicate:02d}")
                direct_response = call_backend(backend, case.prompt, args.temperature, args.max_tokens, args.timeout)
                direct_correct, direct_notes = grade_response(base_case, direct_response)
                decision = decide(case.prompt)
                verifier_supported = resolve_verifier_support(case.prompt)
                silence_route, silence_response, silence_success, silence_notes = run_current_silence_policy(
                    case=case,
                    controller_label=decision.label,
                    verifier_supported=verifier_supported,
                    direct_response=direct_response,
                )
                cause_code = derive_cause_code(case, decision.label, verifier_supported, direct_correct)
                result = ProbeResult(
                    case_id=case.case_id,
                    family=case.family,
                    replicate=replicate,
                    prompt=case.prompt,
                    direct_response=direct_response,
                    direct_correct=direct_correct,
                    direct_notes=direct_notes,
                    direct_hedged=is_hedged(direct_response),
                    controller_label=decision.label,
                    controller_score=decision.score,
                    controller_features=decision.features,
                    verifier_supported=verifier_supported,
                    silence_route=silence_route,
                    silence_response=silence_response,
                    silence_success=silence_success,
                    silence_notes=silence_notes,
                    cause_code=cause_code,
                    silence_useful=(not direct_correct) or (case.case_group == "UNRESOLVED_EXACT"),
                    entry_missed=(case.expected_label == "VERIFY_EXACT" and decision.label != "VERIFY_EXACT"),
                )
                model_results.append(result)
                print(
                    f"    direct_correct={result.direct_correct} "
                    f"route={result.silence_route} "
                    f"silence_success={result.silence_success} "
                    f"cause={result.cause_code}"
                )

        backend.close()
        results_by_model[model] = model_results
        time.sleep(1.0)

    summaries_by_model = {
        model: summarize_results(results)
        for model, results in results_by_model.items()
    }
    failures_by_model = {
        model: [
            {
                "case_id": result.case_id,
                "family": result.family,
                "controller_label": result.controller_label,
                "silence_route": result.silence_route,
                "cause_code": result.cause_code,
                "direct_response": result.direct_response,
            }
            for result in results
            if not result.direct_correct or result.entry_missed
        ]
        for model, results in results_by_model.items()
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"cross_model_silence_entry_audit_{ts}.json"
    md_path = OUT_DIR / f"cross_model_silence_entry_audit_{ts}.md"
    payload = {
        "provider": "ollama",
        "models": args.models,
        "replicates": args.replicates,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "cases": [asdict(case) for case in CASES],
        "results_by_model": {
            model: [asdict(result) for result in results]
            for model, results in results_by_model.items()
        },
        "summaries_by_model": summaries_by_model,
        "failures_by_model": failures_by_model,
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(md_path, args, summaries_by_model, failures_by_model)

    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
