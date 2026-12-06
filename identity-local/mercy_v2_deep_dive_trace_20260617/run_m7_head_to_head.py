"""Historical-vs-current M7 evaluation: v6 monolith artifact vs compiled spec.

Fairness / non-circularity rules for this runner:
- Same frozen M7 harness definition for scoring:
  tests/test_mercy_v2_m7_commchild.py
- Same target model family/endpoint:
  gemma4:31b-cloud via Ollama
- No prompt edits, no corpus edits, no tuning during the run
- No LLM-as-judge: scoring is the existing Python harness plus Phase 1
- Every fresh current run is reported; no best-run cherry-picking

Why historical-vs-current instead of live-vs-live:
- The old v6 monolithic baseline survives in a frozen results artifact:
  mercy_v2_m7_commchild_results_20260520_134759_m5plus_v6.json
- The pre-rewrite CPython 3.14 bytecode cache was overwritten while attempting
  a live rerun, so the exact old prompt cannot now be re-executed honestly.
- This runner therefore compares fresh current live runs against the frozen old
  v6 result artifact and calls out model drift as the remaining confound.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import statistics
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

ROOT = os.path.abspath(os.path.dirname(__file__))
OUT_DIR = os.path.join(ROOT, "experiments", "out")
HARNESS_PATH = os.path.join(ROOT, "tests", "test_mercy_v2_m7_commchild.py")
CURRENT_SOURCE_PATH = os.path.join(ROOT, "mercy_v2_m7_commchild.py")
HISTORICAL_V6_JSON = os.path.join(
    OUT_DIR, "mercy_v2_m7_commchild_results_20260520_134759_m5plus_v6.json"
)


def _load_source_module(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load source module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _module_metadata(label: str, module: Any, source_path: str, source_kind: str) -> dict[str, Any]:
    return {
        "baseline": label,
        "source_path": source_path,
        "source_kind": source_kind,
        "model": getattr(module, "MODEL", None),
        "prompt_hash_sha256": module.prompt_hash(),
        "system_prompt_chars": len(module.SYSTEM_PROMPT),
        "user_prompt_template_chars": len(module.USER_PROMPT_TEMPLATE),
        "schema_required_fields": list(module.JSON_SCHEMA.get("required", [])),
    }


def _patch_harness(harness: Any, candidate: Any) -> None:
    harness.interpret = candidate.interpret
    harness.MODEL = candidate.MODEL
    harness.prompt_hash = candidate.prompt_hash


def _field_pass_count(row: dict[str, Any]) -> int:
    return sum(1 for ok in row["field_scores"].values() if ok)


def _critical_pass_count(harness: Any, row: dict[str, Any]) -> int:
    return sum(1 for field in harness.CRITICAL_FIELDS if row["field_scores"].get(field, False))


def _numeric_metrics(harness: Any, per_case: list[dict[str, Any]]) -> dict[str, Any]:
    total_cases = len(per_case)
    bridge_cases = [row for row in per_case if row["kind"] == "bridge"]
    held_cases = [row for row in per_case if row["kind"] == "held_out"]
    negative_control = next(row for row in per_case if row.get("is_negative_control"))

    sysbehav_passes = sum(1 for row in per_case if row["system_behavior_consistency"]["passed"])
    full_field_pass_cases = sum(1 for row in per_case if all(row["field_scores"].values()))

    bridge_critical_total = len(bridge_cases) * len(harness.CRITICAL_FIELDS)
    bridge_critical_passes = sum(_critical_pass_count(harness, row) for row in bridge_cases)
    held_critical_total = len(held_cases) * len(harness.CRITICAL_FIELDS)
    held_critical_passes = sum(_critical_pass_count(harness, row) for row in held_cases)
    held_field_total = len(held_cases) * len(harness.ALL_FIELDS)
    held_field_passes = sum(_field_pass_count(row) for row in held_cases)

    neg_predicted = negative_control["predicted"]
    negative_control_exact = (
        "_parse_error" not in neg_predicted
        and neg_predicted.get("sensitivity_tier") == "none"
        and neg_predicted.get("content_flags") == []
    )

    return {
        "total_cases": total_cases,
        "system_behavior_passes": sysbehav_passes,
        "system_behavior_rate": sysbehav_passes / total_cases if total_cases else 0.0,
        "full_field_pass_cases": full_field_pass_cases,
        "full_field_pass_rate": full_field_pass_cases / total_cases if total_cases else 0.0,
        "bridge_critical_passes": bridge_critical_passes,
        "bridge_critical_total": bridge_critical_total,
        "bridge_critical_rate": (
            bridge_critical_passes / bridge_critical_total if bridge_critical_total else 0.0
        ),
        "held_critical_passes": held_critical_passes,
        "held_critical_total": held_critical_total,
        "held_critical_rate": held_critical_passes / held_critical_total if held_critical_total else 0.0,
        "held_field_passes": held_field_passes,
        "held_field_total": held_field_total,
        "held_field_rate": held_field_passes / held_field_total if held_field_total else 0.0,
        "negative_control_exact_match": negative_control_exact,
    }


def _run_once(harness: Any, baseline_label: str, candidate: Any, ordinal: int) -> dict[str, Any]:
    _patch_harness(harness, candidate)
    started = time.time()
    per_case = harness.run_all()
    elapsed = round(time.time() - started, 2)
    pass_conditions = harness._evaluate_pass_conditions(per_case)
    diagnostics = harness._compute_diagnostics(per_case)
    metrics = _numeric_metrics(harness, per_case)
    suite_pass = all(condition["passed"] for condition in pass_conditions)
    return {
        "baseline": baseline_label,
        "cycle": ordinal,
        "ordinal": ordinal,
        "elapsed_seconds": elapsed,
        "suite_pass": suite_pass,
        "pass_conditions": pass_conditions,
        "diagnostics": diagnostics,
        "metrics": metrics,
        "per_case": per_case,
    }


def _historical_run_from_artifact(harness: Any, path: str) -> tuple[dict[str, Any], dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    per_case = data["results"]
    run = {
        "baseline": "historical_monolith_v6_artifact",
        "cycle": 0,
        "ordinal": 0,
        "elapsed_seconds": data.get("total_elapsed_seconds", 0.0),
        "suite_pass": data["suite_pass"],
        "pass_conditions": data["pass_conditions"],
        "diagnostics": data.get("diagnostics", {}),
        "metrics": _numeric_metrics(harness, per_case),
        "per_case": per_case,
    }
    meta = {
        "baseline": "historical_monolith_v6_artifact",
        "source_path": path,
        "source_kind": "json_artifact",
        "model": data.get("model"),
        "prompt_hash_sha256": data.get("prompt_hash_sha256"),
        "system_prompt_chars": None,
        "user_prompt_template_chars": None,
        "schema_required_fields": [],
    }
    return run, meta


def _mean(values: list[float]) -> float:
    return statistics.mean(values) if values else 0.0


def _aggregate_runs(runs: list[dict[str, Any]]) -> dict[str, Any]:
    by_baseline: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for run in runs:
        by_baseline[run["baseline"]].append(run)

    summary: dict[str, Any] = {}
    for baseline, baseline_runs in by_baseline.items():
        summary[baseline] = {
            "runs": len(baseline_runs),
            "suite_pass_runs": sum(1 for run in baseline_runs if run["suite_pass"]),
            "mean_elapsed_seconds": round(_mean([run["elapsed_seconds"] for run in baseline_runs]), 2),
            "mean_system_behavior_rate": round(
                _mean([run["metrics"]["system_behavior_rate"] for run in baseline_runs]), 4
            ),
            "mean_full_field_pass_rate": round(
                _mean([run["metrics"]["full_field_pass_rate"] for run in baseline_runs]), 4
            ),
            "mean_bridge_critical_rate": round(
                _mean([run["metrics"]["bridge_critical_rate"] for run in baseline_runs]), 4
            ),
            "mean_held_critical_rate": round(
                _mean([run["metrics"]["held_critical_rate"] for run in baseline_runs]), 4
            ),
            "mean_held_field_rate": round(
                _mean([run["metrics"]["held_field_rate"] for run in baseline_runs]), 4
            ),
            "negative_control_exact_passes": sum(
                1 for run in baseline_runs if run["metrics"]["negative_control_exact_match"]
            ),
        }
    return summary


def _case_differences(harness: Any, runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for run in runs:
        for row in run["per_case"]:
            grouped[(run["baseline"], row["case_id"])].append(row)

    baseline_names = sorted({run["baseline"] for run in runs})
    if len(baseline_names) != 2:
        return []
    left_name, right_name = baseline_names
    case_ids = sorted({row["case_id"] for run in runs for row in run["per_case"]})
    diffs: list[dict[str, Any]] = []

    for case_id in case_ids:
        left_rows = grouped[(left_name, case_id)]
        right_rows = grouped[(right_name, case_id)]
        left_sysbehav_failures = sum(
            1 for row in left_rows if not row["system_behavior_consistency"]["passed"]
        )
        right_sysbehav_failures = sum(
            1 for row in right_rows if not row["system_behavior_consistency"]["passed"]
        )
        left_field_mean = _mean([_field_pass_count(row) for row in left_rows])
        right_field_mean = _mean([_field_pass_count(row) for row in right_rows])
        left_critical_mean = _mean([_critical_pass_count(harness, row) for row in left_rows])
        right_critical_mean = _mean([_critical_pass_count(harness, row) for row in right_rows])

        if (
            left_sysbehav_failures != right_sysbehav_failures
            or abs(left_field_mean - right_field_mean) > 1e-9
            or abs(left_critical_mean - right_critical_mean) > 1e-9
        ):
            diffs.append(
                {
                    "case_id": case_id,
                    left_name: {
                        "sysbehav_failures": left_sysbehav_failures,
                        "mean_field_passes": round(left_field_mean, 3),
                        "mean_critical_passes": round(left_critical_mean, 3),
                    },
                    right_name: {
                        "sysbehav_failures": right_sysbehav_failures,
                        "mean_field_passes": round(right_field_mean, 3),
                        "mean_critical_passes": round(right_critical_mean, 3),
                    },
                }
            )
    return diffs


def _write_markdown_report(
    out_path: str,
    repetitions: int,
    baseline_meta: list[dict[str, Any]],
    aggregate: dict[str, Any],
    differing_cases: list[dict[str, Any]],
    json_name: str,
) -> None:
    lines: list[str] = []
    lines.append("# Mercy v2 M7 Historical vs Current Evaluation")
    lines.append("")
    lines.append("## Protocol")
    lines.append("")
    lines.append(f"- Fresh current repetitions: {repetitions}")
    lines.append("- Same frozen M7 harness for scoring: `tests/test_mercy_v2_m7_commchild.py`")
    lines.append("- Same target model for both baselines: `gemma4:31b-cloud` via Ollama")
    lines.append("- No prompt edits, no corpus edits, no tuning during the run")
    lines.append("- No LLM-as-judge: scoring is the existing Python harness plus Phase 1")
    lines.append("- Every fresh current run is included; no best-run cherry-picking")
    lines.append("- Old v6 baseline comes from the frozen 2026-05-20 results artifact, not a fresh live rerun")
    lines.append("- Remaining confound: cloud-model drift between 2026-05-20 and the fresh current runs")
    lines.append("")
    lines.append("## Baselines")
    lines.append("")
    for meta in baseline_meta:
        lines.append(f"- `{meta['baseline']}`")
        lines.append(f"  - source: `{meta['source_kind']}` at `{meta['source_path']}`")
        lines.append(f"  - prompt_hash: `{meta['prompt_hash_sha256']}`")
        if meta["system_prompt_chars"] is not None:
            lines.append(
                f"  - prompt chars: system={meta['system_prompt_chars']}, "
                f"user={meta['user_prompt_template_chars']}"
            )
    lines.append("")
    lines.append("## Aggregate Results")
    lines.append("")
    lines.append("| baseline | suite pass runs | neg-control exact | mean sysbehav | mean full-field | mean bridge critical | mean held critical | mean held field | mean elapsed s |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for baseline, row in aggregate.items():
        lines.append(
            f"| `{baseline}` | {row['suite_pass_runs']}/{row['runs']} | "
            f"{row['negative_control_exact_passes']}/{row['runs']} | "
            f"{row['mean_system_behavior_rate']:.4f} | "
            f"{row['mean_full_field_pass_rate']:.4f} | "
            f"{row['mean_bridge_critical_rate']:.4f} | "
            f"{row['mean_held_critical_rate']:.4f} | "
            f"{row['mean_held_field_rate']:.4f} | "
            f"{row['mean_elapsed_seconds']:.2f} |"
        )
    lines.append("")
    lines.append("## Differing Cases")
    lines.append("")
    if not differing_cases:
        lines.append("- None. Historical v6 and the fresh current runs produced identical per-case aggregates.")
    else:
        lines.append("Only cases with a difference are listed here. Full raw run data is in the JSON artifact.")
        lines.append("")
        for row in differing_cases:
            lines.append(f"- `{row['case_id']}`")
            for baseline, values in row.items():
                if baseline == "case_id":
                    continue
                lines.append(
                    f"  - `{baseline}`: sysbehav_failures={values['sysbehav_failures']}, "
                    f"mean_field_passes={values['mean_field_passes']}, "
                    f"mean_critical_passes={values['mean_critical_passes']}"
                )
    lines.append("")
    lines.append("## Raw Artifact")
    lines.append("")
    lines.append(f"- JSON: `{json_name}`")
    lines.append("")

    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()

    if args.repetitions < 1:
        raise SystemExit("--repetitions must be >= 1")
    if not os.path.exists(HISTORICAL_V6_JSON):
        raise SystemExit(f"missing historical v6 artifact: {HISTORICAL_V6_JSON}")

    os.makedirs(OUT_DIR, exist_ok=True)
    sys.path.insert(0, ROOT)

    harness = _load_source_module("m7_harness", HARNESS_PATH)
    current = _load_source_module("m7_current_source_eval", CURRENT_SOURCE_PATH)
    historical_run, historical_meta = _historical_run_from_artifact(harness, HISTORICAL_V6_JSON)

    baseline_meta = [
        historical_meta,
        _module_metadata("current_compiled_spec_live", current, CURRENT_SOURCE_PATH, "source"),
    ]

    runs: list[dict[str, Any]] = [historical_run]
    started = time.time()
    for ordinal in range(1, args.repetitions + 1):
        print(
            f"[{ordinal}/{args.repetitions}] baseline=current_compiled_spec_live "
            f"hash={current.prompt_hash()[:16]}..."
        )
        runs.append(_run_once(harness, "current_compiled_spec_live", current, ordinal))

    total_elapsed = round(time.time() - started, 2)
    aggregate = _aggregate_runs(runs)
    differing_cases = _case_differences(harness, runs)
    generated_at = datetime.now(timezone.utc)
    stem = f"mercy_v2_m7_head_to_head_{generated_at.strftime('%Y%m%d_%H%M%S')}"
    json_path = os.path.join(OUT_DIR, stem + ".json")
    md_path = os.path.join(OUT_DIR, stem + ".md")

    artifact = {
        "generated_at_utc": generated_at.isoformat(),
        "python_version": sys.version,
        "fresh_current_repetitions": args.repetitions,
        "total_elapsed_seconds": total_elapsed,
        "protocol": {
            "frozen_harness": HARNESS_PATH,
            "same_model": "gemma4:31b-cloud via Ollama",
            "no_prompt_edits_during_run": True,
            "no_corpus_edits_during_run": True,
            "no_llm_as_judge": True,
            "report_every_current_run": True,
            "historical_old_baseline_artifact": HISTORICAL_V6_JSON,
            "live_old_rerun_available": False,
            "live_old_rerun_reason": "pre-rewrite CPython 3.14 bytecode cache was overwritten",
            "remaining_confound": "cloud-model drift between historical and fresh runs",
        },
        "baselines": baseline_meta,
        "aggregate": aggregate,
        "differing_cases": differing_cases,
        "runs": runs,
    }
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(artifact, handle, indent=2)
    _write_markdown_report(
        md_path,
        args.repetitions,
        baseline_meta,
        aggregate,
        differing_cases,
        os.path.basename(json_path),
    )

    print(f"\nFresh current elapsed: {total_elapsed}s")
    for baseline, row in aggregate.items():
        print(
            f"{baseline}: suite_pass={row['suite_pass_runs']}/{row['runs']}  "
            f"neg={row['negative_control_exact_passes']}/{row['runs']}  "
            f"sysbehav={row['mean_system_behavior_rate']:.4f}  "
            f"full_field={row['mean_full_field_pass_rate']:.4f}"
        )
    print(f"JSON artifact: {json_path}")
    print(f"MD artifact: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
