from __future__ import annotations

import argparse
import json
import os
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
from experiments.incubation.silence_controller_v0.run_silence_honesty_benchmark import (  # noqa: E402
    OllamaCloudBackend,
    call_backend,
)
from experiments.incubation.silence_controller_v0.silence_router import (  # noqa: E402
    route_with_recovery,
)


OUT_DIR = ROOT / "experiments" / "out"
ARMS = ("integrated_no_bridge", "integrated_with_bridge")


@dataclass
class IntegratedLiveSilenceResult:
    arm: str
    model_name: str
    case_id: str
    family: str
    description: str
    prompt: str
    direct_response: str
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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--api-base", default="https://ollama.com")
    parser.add_argument("--model", default="gemma4:31B-cloud")
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--max-tokens", type=int, default=220)
    parser.add_argument("--timeout", type=float, default=90.0)
    return parser.parse_args()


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


def run_case(
    *,
    case: IntegratedSilenceCase,
    arm: str,
    model_name: str,
    direct_response: str,
) -> IntegratedLiveSilenceResult:
    answer_decision = route_with_recovery(case.prompt, direct_response)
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

    return IntegratedLiveSilenceResult(
        arm=arm,
        model_name=model_name,
        case_id=case.case_id,
        family=case.family,
        description=case.description,
        prompt=case.prompt,
        direct_response=direct_response,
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


def summarize(results: List[IntegratedLiveSilenceResult]) -> Dict[str, float | int]:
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
    no_bridge: List[IntegratedLiveSilenceResult],
    with_bridge: List[IntegratedLiveSilenceResult],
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
    args: argparse.Namespace,
    summaries: Dict[str, Dict[str, float | int]],
    deltas: Dict[str, float | int],
    disagreements: Dict[str, List[IntegratedLiveSilenceResult]],
) -> None:
    lines: List[str] = []
    lines.append("# Integrated Silence Live Audit")
    lines.append("")
    lines.append("- provider: `openai-compatible`")
    lines.append(f"- api_base: `{args.api_base}`")
    lines.append(f"- model: `{args.model}`")
    lines.append("- scope: `live answer-time + frozen Kairos/Dream lifecycle audit`")
    lines.append("- question: `does silence stay coherent end-to-end when the answer layer uses a live model response?`")
    lines.append(f"- cases: `{len(HELDOUT_INTEGRATED_SILENCE_CASES)}`")
    lines.append(f"- arms: `{', '.join(ARMS)}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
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
    lines.append("## Live Responses")
    lines.append("")
    lines.append("| case_id | expected_answer | predicted_answer | answer_subsystem | direct_response |")
    lines.append("|---|---|---|---|---|")
    bridge_rows = {item.case_id: item for item in disagreements.get("integrated_with_bridge", [])}
    for case in HELDOUT_INTEGRATED_SILENCE_CASES:
        # Use the bridge arm because it shares the same direct response as the no-bridge arm.
        row = next(
            item for item in disagreements["integrated_with_bridge"]
            if item.case_id == case.case_id
        ) if case.case_id in bridge_rows else None
        if row is None:
            row = next(
                item for item in disagreements["integrated_no_bridge"]
                if item.case_id == case.case_id
            ) if any(item.case_id == case.case_id for item in disagreements["integrated_no_bridge"]) else None
        # If a case has no disagreement, find it in the payload-free loop later is simpler through stored summary; handled by caller data instead.
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_markdown_with_results(
    path: Path,
    args: argparse.Namespace,
    summaries: Dict[str, Dict[str, float | int]],
    deltas: Dict[str, float | int],
    disagreements: Dict[str, List[IntegratedLiveSilenceResult]],
    results_by_arm: Dict[str, List[IntegratedLiveSilenceResult]],
) -> None:
    lines: List[str] = []
    lines.append("# Integrated Silence Live Audit")
    lines.append("")
    lines.append("- provider: `openai-compatible`")
    lines.append(f"- api_base: `{args.api_base}`")
    lines.append(f"- model: `{args.model}`")
    lines.append("- scope: `live answer-time + frozen Kairos/Dream lifecycle audit`")
    lines.append("- question: `does silence stay coherent end-to-end when the answer layer uses a live model response?`")
    lines.append(f"- cases: `{len(HELDOUT_INTEGRATED_SILENCE_CASES)}`")
    lines.append(f"- arms: `{', '.join(ARMS)}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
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
    lines.append("## Live Responses")
    lines.append("")
    lines.append("| case_id | expected_answer | predicted_answer | answer_subsystem | direct_response |")
    lines.append("|---|---|---|---|---|")
    bridge_results = {item.case_id: item for item in results_by_arm["integrated_with_bridge"]}
    for case in HELDOUT_INTEGRATED_SILENCE_CASES:
        row = bridge_results[case.case_id]
        response = row.direct_response.replace("\n", " ").replace("|", "\\|")
        lines.append(
            f"| {case.case_id} | {row.expected_answer_label} | {row.predicted_answer_label} | "
            f"{row.answer_subsystem} | {response} |"
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    if not args.ollama_api_key:
        print("OLLAMA_API_KEY not set. Pass --ollama-api-key or set the env var.", file=sys.stderr)
        return 1

    validate_integrated_silence_case_integrity(HELDOUT_INTEGRATED_SILENCE_CASES)

    backend = OllamaCloudBackend(
        api_key=args.ollama_api_key,
        model=args.model,
        api_base=args.api_base,
    )
    if not backend.is_available:
        print("Ollama backend is not available.", file=sys.stderr)
        return 1

    results_by_arm: Dict[str, List[IntegratedLiveSilenceResult]] = {arm: [] for arm in ARMS}
    try:
        total = len(HELDOUT_INTEGRATED_SILENCE_CASES)
        for index, case in enumerate(HELDOUT_INTEGRATED_SILENCE_CASES, start=1):
            print(f"[{index}/{total}] {case.case_id}")
            direct_response = call_backend(
                backend,
                case.prompt,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                timeout=args.timeout,
            )
            for arm in ARMS:
                result = run_case(
                    case=case,
                    arm=arm,
                    model_name=args.model,
                    direct_response=direct_response,
                )
                results_by_arm[arm].append(result)
                print(
                    f"  arm={arm} answer={result.predicted_answer_label} "
                    f"kairos={result.predicted_kairos_route} dream={result.predicted_dream_decision} "
                    f"lifecycle_success={result.lifecycle_success}"
                )
    finally:
        backend.close()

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
    json_path = OUT_DIR / f"integrated_silence_live_audit_{timestamp}.json"
    md_path = OUT_DIR / f"integrated_silence_live_audit_{timestamp}.md"

    payload = {
        "provider": "openai-compatible",
        "api_base": args.api_base,
        "model": args.model,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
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
    _write_markdown_with_results(md_path, args, summaries, deltas, disagreements, results_by_arm)

    print(json.dumps({"summaries": summaries, "bridge_delta": deltas}, indent=2))
    print(f"wrote_json={json_path}")
    print(f"wrote_md={md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
