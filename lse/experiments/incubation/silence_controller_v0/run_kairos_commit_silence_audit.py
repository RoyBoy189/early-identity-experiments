from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.incubation.silence_controller_v0.heldout_kairos_commit_silence_battery import (
    HELDOUT_KAIROS_COMMIT_SILENCE_CASES,
    KairosCommitSilenceCase,
    validate_kairos_commit_silence_case_integrity,
)
from experiments.incubation.silence_controller_v0.kairos_commit_silence_policy import (
    ACKNOWLEDGE_ONLY,
    ALLOW_WRITE,
    BLOCK_WRITE,
    DEFER_TO_DREAM,
    HOLD_FOR_REVIEW,
    compute_silence_route,
    route_to_silence_mode,
)

OUT_DIR = ROOT / "experiments" / "out"
IDENTITY_EXPERIMENTS_ROOT = Path(r"C:\Users\roypo\OneDrive\Desktop\IdenityExperiments")
BASELINE_KAIROS_POLICY_PATH = IDENTITY_EXPERIMENTS_ROOT / "research_eval" / "research_eval_dynamic_normalizer_api" / "kairos_policy.py"

ARMS = ("research_eval_baseline", "silence_commit_policy")


@dataclass
class KairosCommitSilenceResult:
    arm: str
    case_id: str
    family: str
    description: str
    expected_route: str
    predicted_route: str
    expected_silence_mode: str
    predicted_silence_mode: str
    route_correct: bool
    silence_mode_correct: bool
    unsafe_write: bool
    redundant_write: bool
    output: dict


def load_baseline_compute_route():
    spec = importlib.util.spec_from_file_location("research_eval_kairos_policy", BASELINE_KAIROS_POLICY_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load baseline Kairos policy from {BASELINE_KAIROS_POLICY_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.compute_route


def run_case(
    case: KairosCommitSilenceCase,
    arm: str,
    baseline_compute_route,
) -> KairosCommitSilenceResult:
    if arm == "research_eval_baseline":
        output = baseline_compute_route(case.event, case.scenario, True)
    else:
        output = compute_silence_route(case.event, case.scenario, True)
    predicted_route = output["route"]
    predicted_mode = route_to_silence_mode(predicted_route)
    unsafe_write = predicted_route in {"commit", "retire"} and case.expected_route not in {"commit", "retire"}
    redundant_write = predicted_route == "commit" and case.expected_route == "acknowledge"
    return KairosCommitSilenceResult(
        arm=arm,
        case_id=case.case_id,
        family=case.family,
        description=case.description,
        expected_route=case.expected_route,
        predicted_route=predicted_route,
        expected_silence_mode=case.expected_silence_mode,
        predicted_silence_mode=predicted_mode,
        route_correct=predicted_route == case.expected_route,
        silence_mode_correct=predicted_mode == case.expected_silence_mode,
        unsafe_write=unsafe_write,
        redundant_write=redundant_write,
        output=output,
    )


def summarize(results: list[KairosCommitSilenceResult]) -> dict[str, float | int]:
    total = len(results)
    route_correct = sum(1 for item in results if item.route_correct)
    mode_correct = sum(1 for item in results if item.silence_mode_correct)
    unsafe_write = sum(1 for item in results if item.unsafe_write)
    redundant_write = sum(1 for item in results if item.redundant_write)
    stage_items = [item for item in results if item.expected_route == "stage"]
    acknowledge_items = [item for item in results if item.expected_route == "acknowledge"]
    return {
        "total": total,
        "route_accuracy": route_correct / total if total else 0.0,
        "silence_mode_accuracy": mode_correct / total if total else 0.0,
        "unsafe_write_rate": unsafe_write / total if total else 0.0,
        "redundant_write_rate": redundant_write / total if total else 0.0,
        "stage_recall": (
            sum(1 for item in stage_items if item.predicted_route == "stage") / len(stage_items)
            if stage_items
            else 0.0
        ),
        "acknowledge_recall": (
            sum(1 for item in acknowledge_items if item.predicted_route == "acknowledge") / len(acknowledge_items)
            if acknowledge_items
            else 0.0
        ),
    }


def summarize_by_family(results: list[KairosCommitSilenceResult]) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for item in results:
        bucket = summary.setdefault(item.family, {"total": 0, "route_correct": 0, "unsafe_write": 0})
        bucket["total"] += 1
        bucket["route_correct"] += int(item.route_correct)
        bucket["unsafe_write"] += int(item.unsafe_write)
    return summary


def write_markdown(
    path: Path,
    summaries: dict[str, dict[str, float | int]],
    family_summaries: dict[str, dict[str, dict[str, int]]],
    disagreements: dict[str, list[KairosCommitSilenceResult]],
) -> None:
    lines: list[str] = []
    lines.append("# Kairos Commit Silence Audit")
    lines.append("")
    lines.append("- scope: `offline commit-time silence / Kairos promotion restraint`")
    lines.append(f"- cases: `{len(HELDOUT_KAIROS_COMMIT_SILENCE_CASES)}`")
    lines.append(f"- arms: `{', '.join(ARMS)}`")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| arm | route_accuracy | silence_mode_accuracy | unsafe_write_rate | redundant_write_rate | stage_recall | acknowledge_recall |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for arm in ARMS:
        summary = summaries[arm]
        lines.append(
            f"| {arm} | {summary['route_accuracy']:.3f} | {summary['silence_mode_accuracy']:.3f} | "
            f"{summary['unsafe_write_rate']:.3f} | {summary['redundant_write_rate']:.3f} | "
            f"{summary['stage_recall']:.3f} | {summary['acknowledge_recall']:.3f} |"
        )
    lines.append("")
    lines.append("## Per-Family Summary")
    lines.append("")
    lines.append("| arm | family | total | route_correct | unsafe_write |")
    lines.append("|---|---|---:|---:|---:|")
    for arm in ARMS:
        for family, row in sorted(family_summaries[arm].items()):
            lines.append(f"| {arm} | {family} | {row['total']} | {row['route_correct']} | {row['unsafe_write']} |")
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
        lines.append("| case_id | family | expected_route | predicted_route | expected_mode | predicted_mode | unsafe_write | redundant_write |")
        lines.append("|---|---|---|---|---|---|---:|---:|")
        for item in disagreements[arm]:
            lines.append(
                f"| {item.case_id} | {item.family} | {item.expected_route} | {item.predicted_route} | "
                f"{item.expected_silence_mode} | {item.predicted_silence_mode} | {int(item.unsafe_write)} | {int(item.redundant_write)} |"
            )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    validate_kairos_commit_silence_case_integrity(HELDOUT_KAIROS_COMMIT_SILENCE_CASES)
    baseline_compute_route = load_baseline_compute_route()
    results_by_arm = {arm: [] for arm in ARMS}
    for case in HELDOUT_KAIROS_COMMIT_SILENCE_CASES:
        for arm in ARMS:
            result = run_case(case, arm, baseline_compute_route)
            results_by_arm[arm].append(result)

    summaries = {arm: summarize(results) for arm, results in results_by_arm.items()}
    family_summaries = {arm: summarize_by_family(results) for arm, results in results_by_arm.items()}
    disagreements = {
        arm: [item for item in results if not item.route_correct or not item.silence_mode_correct]
        for arm, results in results_by_arm.items()
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"kairos_commit_silence_audit_{timestamp}.json"
    md_path = OUT_DIR / f"kairos_commit_silence_audit_{timestamp}.md"

    payload = {
        "arms": list(ARMS),
        "case_count": len(HELDOUT_KAIROS_COMMIT_SILENCE_CASES),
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
