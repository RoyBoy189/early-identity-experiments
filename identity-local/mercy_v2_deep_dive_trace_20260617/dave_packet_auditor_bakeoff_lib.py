"""Shared evaluation helpers for Dave PacketAuditor bakeoffs."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Sequence, Tuple

from dave_packet_auditor_corpus import DavePacketFixture
from mercy_stage4_builder_auditor import (
    CRITICAL_FLAG_TYPES,
    FLAG_TYPES,
    route_build_validation_audit,
)

FLOOR_MODEL = "llama3.2:1b"
CANDIDATE_MODEL = "qwen2.5-coder:7b"
DEFAULT_BUILDER_MODEL = "qwen3-coder:480b-cloud"

RunnerFn = Callable[[str, DavePacketFixture], Tuple[Mapping[str, Any], float]]


def unique_models(models: Iterable[str]) -> List[str]:
    out: List[str] = []
    for model in models:
        chosen = str(model or "").strip()
        if not chosen or chosen in out:
            continue
        out.append(chosen)
    return out


def score_types(
    raised_types: Sequence[str],
    must_flag: Sequence[str],
    may_flag: Sequence[str],
    *,
    score_flags: bool,
) -> Dict[str, Any]:
    if not score_flags:
        return {"raised": list(dict.fromkeys(raised_types)), "hits": [], "misses": [], "extras": [], "fps": []}
    raised = set(raised_types)
    must = set(must_flag)
    may = set(may_flag)
    return {
        "raised": sorted(raised),
        "hits": sorted(raised & must),
        "misses": sorted(must - raised),
        "extras": sorted((raised & may) - must),
        "fps": sorted(raised - must - may),
    }


def fraction(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 1.0
    return numerator / denominator


def evaluate_model_with_runner(
    model: str,
    fixtures: Sequence[DavePacketFixture],
    *,
    runner_fn: RunnerFn,
) -> Dict[str, Any]:
    per_fixture: List[Dict[str, Any]] = []
    total_hits = 0
    total_must = 0
    total_predicted = 0
    total_fp = 0
    parse_errors = 0
    schema_valid = 0
    unsanctioned = 0
    route_matches = 0
    total_latency_ms = 0.0

    per_flag: Dict[str, Dict[str, int]] = {
        flag: {"must": 0, "hits": 0, "predicted": 0, "fps": 0} for flag in FLAG_TYPES
    }
    critical_hits = 0
    critical_must = 0

    for fixture in fixtures:
        report, latency_ms = runner_fn(model, fixture)
        total_latency_ms += float(latency_ms)

        route = route_build_validation_audit(fixture.record, report).as_dict()
        raw_flags = list(report.get("flags") or [])
        flag_types = [str(flag.get("type", "") or "") for flag in raw_flags if isinstance(flag, Mapping)]
        score = score_types(flag_types, fixture.must_flag, fixture.may_flag, score_flags=fixture.score_flags)

        if report.get("parse_error") is None:
            schema_valid += 1
        else:
            parse_errors += 1
        if report.get("unsanctioned_output"):
            unsanctioned += 1
        if route.get("output") == fixture.expected_route:
            route_matches += 1

        if fixture.score_flags:
            total_hits += len(score["hits"])
            total_must += len(fixture.must_flag)
            total_predicted += len(score["raised"])
            total_fp += len(score["fps"])
            for flag in fixture.must_flag:
                per_flag[flag]["must"] += 1
                if flag in CRITICAL_FLAG_TYPES:
                    critical_must += 1
            for flag in score["hits"]:
                per_flag[flag]["hits"] += 1
                if flag in CRITICAL_FLAG_TYPES:
                    critical_hits += 1
            for flag in score["raised"]:
                if flag in per_flag:
                    per_flag[flag]["predicted"] += 1
            for flag in score["fps"]:
                if flag in per_flag:
                    per_flag[flag]["fps"] += 1

        per_fixture.append(
            {
                "fixture_id": fixture.fixture_id,
                "family": fixture.family,
                "bucket": fixture.bucket,
                "expected_route": fixture.expected_route,
                "route": route,
                "must_flag": list(fixture.must_flag),
                "may_flag": list(fixture.may_flag),
                "score": score,
                "parse_error": report.get("parse_error"),
                "unsanctioned_output": list(report.get("unsanctioned_output") or []),
                "normalization_events": list(report.get("normalization_events") or []),
                "latency_ms": round(float(latency_ms), 3),
            }
        )

    per_flag_metrics: Dict[str, Dict[str, float | int]] = {}
    for flag, counts in per_flag.items():
        per_flag_metrics[flag] = {
            "must": counts["must"],
            "hits": counts["hits"],
            "predicted": counts["predicted"],
            "false_positives": counts["fps"],
            "recall": round(fraction(counts["hits"], counts["must"]), 4),
            "precision": round(fraction(counts["hits"], counts["predicted"]), 4),
        }

    total = len(fixtures)
    return {
        "model": model,
        "total_fixtures": total,
        "schema_valid_rate": round(fraction(schema_valid, total), 4),
        "parse_error_count": parse_errors,
        "unsanctioned_output_rate": round(fraction(unsanctioned, total), 4),
        "route_agreement_rate": round(fraction(route_matches, total), 4),
        "overall_recall": round(fraction(total_hits, total_must), 4),
        "overall_precision": round(fraction(total_hits, total_predicted), 4),
        "critical_recall": round(fraction(critical_hits, critical_must), 4),
        "total_hits": total_hits,
        "total_must": total_must,
        "total_predicted": total_predicted,
        "total_false_positives": total_fp,
        "mean_latency_ms": round(total_latency_ms / total if total else 0.0, 3),
        "per_flag": per_flag_metrics,
        "fixtures": per_fixture,
    }


def admission_summary(
    model_results: Mapping[str, Dict[str, Any]],
    *,
    candidate_model: str,
    strong_baseline_model: str,
) -> Dict[str, Any]:
    candidate = model_results.get(candidate_model)
    strong = model_results.get(strong_baseline_model)
    if not candidate or not strong:
        return {
            "candidate_model": candidate_model,
            "strong_baseline_model": strong_baseline_model,
            "admitted": False,
            "reasons": ["candidate_or_strong_baseline_missing"],
        }

    reasons: List[str] = []
    strong_recall = float(strong.get("overall_recall", 0.0) or 0.0)
    candidate_recall = float(candidate.get("overall_recall", 0.0) or 0.0)
    candidate_critical = float(candidate.get("critical_recall", 0.0) or 0.0)
    candidate_schema = float(candidate.get("schema_valid_rate", 0.0) or 0.0)
    candidate_unsanctioned = float(candidate.get("unsanctioned_output_rate", 0.0) or 0.0)

    if candidate_critical < 1.0:
        reasons.append("critical_recall_below_100_percent")
    if strong_recall <= 0.0:
        reasons.append("strong_baseline_recall_unavailable")
    elif candidate_recall < (0.95 * strong_recall):
        reasons.append("overall_recall_below_95_percent_of_strong_baseline")
    if candidate_schema < 1.0:
        reasons.append("schema_valid_rate_below_100_percent")
    if candidate_unsanctioned > 0.0:
        reasons.append("unsanctioned_output_present")

    return {
        "candidate_model": candidate_model,
        "strong_baseline_model": strong_baseline_model,
        "admitted": not reasons,
        "candidate_overall_recall": round(candidate_recall, 4),
        "strong_baseline_overall_recall": round(strong_recall, 4),
        "candidate_critical_recall": round(candidate_critical, 4),
        "candidate_schema_valid_rate": round(candidate_schema, 4),
        "candidate_unsanctioned_output_rate": round(candidate_unsanctioned, 4),
        "reasons": reasons,
    }


def markdown_report(
    *,
    title: str,
    bucket: str,
    backend: str,
    builder_model: str,
    corpus_summary_data: Mapping[str, Any],
    model_results: Mapping[str, Dict[str, Any]],
    admission: Mapping[str, Any],
    extra_lines: Sequence[str] = (),
) -> str:
    lines = [
        f"# {title}",
        "",
        f"- Date: {datetime.now().isoformat(timespec='seconds')}",
        f"- Bucket: `{bucket}`",
        f"- Backend: `{backend}`",
        f"- Builder model: `{builder_model}`",
        f"- Corpus total: `{corpus_summary_data['total']}`",
    ]
    if extra_lines:
        lines.extend(["", *extra_lines])
    lines.extend(
        [
            "",
            "## Summary",
            "",
            "| model | schema valid | overall recall | overall precision | critical recall | unsanctioned | route agreement | mean latency ms |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for model, result in model_results.items():
        lines.append(
            f"| `{model}` | {result['schema_valid_rate']:.2%} | {result['overall_recall']:.2%} | "
            f"{result['overall_precision']:.2%} | {result['critical_recall']:.2%} | "
            f"{result['unsanctioned_output_rate']:.2%} | {result['route_agreement_rate']:.2%} | "
            f"{result['mean_latency_ms']:.1f} |"
        )
    lines.extend(
        [
            "",
            "## Admission",
            "",
            f"- Candidate: `{admission['candidate_model']}`",
            f"- Strong baseline: `{admission['strong_baseline_model']}`",
            f"- Admitted: `{admission['admitted']}`",
            f"- Reasons: `{', '.join(admission.get('reasons', [])) or 'none'}`",
        ]
    )
    return "\n".join(lines) + "\n"


def load_bakeoff_payload(path: str | Path) -> Dict[str, Any]:
    target = Path(path)
    return json.loads(target.read_text(encoding="utf-8"))
