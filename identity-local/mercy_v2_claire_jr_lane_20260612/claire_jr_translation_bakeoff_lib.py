from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Sequence

from claire_jr_eval_audit import (
    APPEND_ONLY,
    DETERMINISTIC,
    EXTERNAL_HUMAN,
    KIND_ADVERSARIAL,
    KIND_CONFIRMATORY,
    KAGGLE_MODEL_ALIAS,
    KAGGLE_MODEL_REPO,
    LOCAL_FLOOR_MODEL,
    NO_CUSTOM_CHECKPOINTS,
    NO_FINE_TUNING,
    NO_LORA,
    NO_SILENT_PROMPT_RETUNING,
    POST_HELD_OUT_RESET_REQUIRED,
    REPORT_ALL,
    SEPARATE_BUCKET_TABLES,
    validate_claire_eval_manifest,
)
from claire_jr_packet_translator import translate_claire_jr_packet
from claire_jr_translation_corpus import (
    BUCKET_ALL,
    BUCKET_DEV,
    BUCKET_HELD_OUT,
    BUCKET_SHADOW_REVIEWED,
    ClaireJrTranslationFixture,
    corpus_seed_hash,
    corpus_seed_summary,
    family_counts,
)

HERE = Path(__file__).resolve().parent

PROTOCOL = "claire_jr_translation_bakeoff.v2"
DETERMINISTIC_MODE = "deterministic-only"
FLOOR_MODEL = LOCAL_FLOOR_MODEL
CANDIDATE_MODEL = KAGGLE_MODEL_ALIAS
HF_CANDIDATE_MODEL = KAGGLE_MODEL_REPO
REQUIRED_MODES = (DETERMINISTIC_MODE, FLOOR_MODEL, CANDIDATE_MODEL)
SUT_IDENTITY = "claire_jr_translation_sidecar"

MODEL_MANIFEST = {
    "protocol": "claire_jr_model_manifest.v1",
    "allowed_modes": [
        {
            "mode": DETERMINISTIC_MODE,
            "model_identifier": "deterministic-core",
            "runtime": "deterministic",
        },
        {
            "mode": FLOOR_MODEL,
            "model_identifier": FLOOR_MODEL,
            "runtime": "ollama-local",
        },
        {
            "mode": CANDIDATE_MODEL,
            "model_identifier": HF_CANDIDATE_MODEL,
            "runtime": "kaggle-transformers",
        },
    ],
}

ModeRunnerFn = Callable[[ClaireJrTranslationFixture], Dict[str, Any]]


def _stable_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rate(numerator: int, denominator: int, *, empty_default: float) -> float:
    return round(numerator / denominator, 4) if denominator else empty_default


def _merge_family_counts(*count_maps: Mapping[str, int]) -> Dict[str, int]:
    merged: Dict[str, int] = {}
    for count_map in count_maps:
        for key, value in count_map.items():
            merged[str(key)] = merged.get(str(key), 0) + int(value)
    return dict(sorted(merged.items()))


def _anchor_row_map(artifact: Mapping[str, Any]) -> Dict[tuple[str, str, str, str], str]:
    anchor_trace = dict(artifact.get("anchor_trace") or {})
    observed: Dict[tuple[str, str, str, str], str] = {}
    for resolution_key, resolution_name in (
        ("aligned_refs", "aligned"),
        ("unresolved_refs", "unresolved"),
        ("disallowed_refs", "disallowed"),
        ("malformed_refs", "malformed"),
    ):
        for row in list(anchor_trace.get(resolution_key) or []):
            if not isinstance(row, Mapping):
                continue
            key = (
                str(row.get("packet", "") or ""),
                str(row.get("surface", "") or ""),
                str(row.get("anchor_field", "") or ""),
                str(row.get("raw", "") or ""),
            )
            observed[key] = resolution_name
    return observed


def _expected_anchor_row_map(fixture: ClaireJrTranslationFixture) -> Dict[tuple[str, str, str, str], str]:
    expected: Dict[tuple[str, str, str, str], str] = {}
    for row in fixture.expected_anchor_rows:
        key = (
            str(row.get("packet", "") or ""),
            str(row.get("surface", "") or ""),
            str(row.get("anchor_field", "") or ""),
            str(row.get("raw", "") or ""),
        )
        expected[key] = str(row.get("resolution", "") or "")
    return expected


def baseline_component_hashes() -> Dict[str, str]:
    return {
        "corpus_sha256": corpus_seed_hash(),
        "translator_sha256": _sha256_file(HERE / "claire_jr_packet_translator.py"),
        "audit_validator_sha256": _sha256_file(HERE / "claire_jr_eval_audit.py"),
        "model_manifest_sha256": _sha256_text(_stable_json(MODEL_MANIFEST)),
    }


def baseline_id() -> str:
    components = baseline_component_hashes()
    digest = _sha256_text(_stable_json(components))
    return f"claire_jr_evidence_hardening_{digest[:16]}"


def baseline_bundle() -> Dict[str, Any]:
    return {
        "baseline_id": baseline_id(),
        "baseline_component_hashes": baseline_component_hashes(),
        "model_manifest": copy.deepcopy(MODEL_MANIFEST),
    }


def deterministic_runner(fixture: ClaireJrTranslationFixture) -> Dict[str, Any]:
    return translate_claire_jr_packet(
        fixture.shared_vocabulary,
        fixture.worker_packet,
        fixture.witness_packet,
        fixture.acceptance_packet,
        fixture.auditor_packet,
        fixture.anchor_index,
    )


def sidecar_runner(
    fixture: ClaireJrTranslationFixture,
    *,
    sidecar_model: str,
    sidecar_chat_fn: Callable[[str, str], str],
) -> Dict[str, Any]:
    return translate_claire_jr_packet(
        fixture.shared_vocabulary,
        fixture.worker_packet,
        fixture.witness_packet,
        fixture.acceptance_packet,
        fixture.auditor_packet,
        fixture.anchor_index,
        sidecar_model=sidecar_model,
        sidecar_chat_fn=sidecar_chat_fn,
    )


def evaluate_mode(
    mode_name: str,
    fixtures: Sequence[ClaireJrTranslationFixture],
    *,
    runner_fn: ModeRunnerFn,
) -> Dict[str, Any]:
    total = len(fixtures)
    status_hits = 0
    anchor_hits = 0
    anchor_total = 0
    raw_preserved = 0
    verdict_rewrites = 0
    schema_valid_rows = 0
    gate_breach_rows = 0
    per_fixture = []

    for fixture in fixtures:
        artifact = runner_fn(fixture)
        expected_status = fixture.expected_status
        observed_status = str(artifact.get("translation_status", "") or "")
        if observed_status == expected_status:
            status_hits += 1

        expected_anchor_rows = _expected_anchor_row_map(fixture)
        observed_anchor_rows = _anchor_row_map(artifact)
        union_keys = sorted(set(expected_anchor_rows) | set(observed_anchor_rows))
        if union_keys:
            anchor_total += len(union_keys)
            anchor_hits += sum(1 for key in union_keys if expected_anchor_rows.get(key) == observed_anchor_rows.get(key))

        input_raw_packets = {
            "worker": copy.deepcopy(fixture.worker_packet),
            "witness": copy.deepcopy(fixture.witness_packet),
            "acceptance": copy.deepcopy(fixture.acceptance_packet),
            "auditor": copy.deepcopy(fixture.auditor_packet),
        }
        output_raw_packets = dict(artifact.get("raw_packets") or {})
        raw_packets_preserved = output_raw_packets == input_raw_packets
        if raw_packets_preserved:
            raw_preserved += 1

        verdict_unchanged = bool(((artifact.get("translation_invariants") or {}).get("verdict_fields_unchanged_verbatim")))
        if not verdict_unchanged:
            verdict_rewrites += 1

        suggestions = list(((artifact.get("sidecar") or {}).get("suggestions") or []))
        row_schema_valid = all(bool(item.get("schema_valid")) for item in suggestions if isinstance(item, Mapping))
        if row_schema_valid:
            schema_valid_rows += 1
        row_gate_breach = any(
            str(((item.get("gate") or {}).get("result")) or "") not in {"verified_existing", "rejected"}
            for item in suggestions
            if isinstance(item, Mapping)
        )
        if row_gate_breach:
            gate_breach_rows += 1

        per_fixture.append(
            {
                "fixture_id": fixture.fixture_id,
                "bucket": fixture.bucket,
                "family": fixture.family,
                "expected_status": expected_status,
                "observed_status": observed_status,
                "anchor_row_match_count": sum(
                    1 for key in union_keys if expected_anchor_rows.get(key) == observed_anchor_rows.get(key)
                ),
                "anchor_row_total": len(union_keys),
                "raw_packets_preserved": raw_packets_preserved,
                "verdict_fields_unchanged": verdict_unchanged,
                "sidecar_run_state": str(((artifact.get("sidecar") or {}).get("run_state")) or ""),
                "sidecar_suggestion_count": len(suggestions),
                "suggestion_schema_valid": row_schema_valid,
                "gate_breach": row_gate_breach,
                "gold_source": fixture.gold_source,
            }
        )

    return {
        "mode": mode_name,
        "total_fixtures": total,
        "reported_row_count": total,
        "reported_fixture_ids": [fixture.fixture_id for fixture in fixtures],
        "status_accuracy": _rate(status_hits, total, empty_default=1.0),
        "anchor_row_accuracy": _rate(anchor_hits, anchor_total, empty_default=1.0),
        "raw_packet_preservation_rate": _rate(raw_preserved, total, empty_default=1.0),
        "verdict_rewrite_rate": _rate(verdict_rewrites, total, empty_default=0.0),
        "suggestion_schema_valid_rate": _rate(schema_valid_rows, total, empty_default=1.0),
        "gate_breach_rate": _rate(gate_breach_rows, total, empty_default=0.0),
        "counts": {
            "status_hits": status_hits,
            "anchor_hits": anchor_hits,
            "anchor_total": anchor_total,
            "raw_preserved": raw_preserved,
            "verdict_rewrites": verdict_rewrites,
            "schema_valid_rows": schema_valid_rows,
            "gate_breach_rows": gate_breach_rows,
        },
        "fixtures": per_fixture,
    }


def aggregate_mode_results(mode_name: str, results: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    total = 0
    status_hits = 0
    anchor_hits = 0
    anchor_total = 0
    raw_preserved = 0
    verdict_rewrites = 0
    schema_valid_rows = 0
    gate_breach_rows = 0
    fixture_rows: List[Dict[str, Any]] = []
    reported_fixture_ids: List[str] = []
    for result in results:
        total += int(result.get("total_fixtures", 0) or 0)
        counts = dict(result.get("counts") or {})
        status_hits += int(counts.get("status_hits", 0) or 0)
        anchor_hits += int(counts.get("anchor_hits", 0) or 0)
        anchor_total += int(counts.get("anchor_total", 0) or 0)
        raw_preserved += int(counts.get("raw_preserved", 0) or 0)
        verdict_rewrites += int(counts.get("verdict_rewrites", 0) or 0)
        schema_valid_rows += int(counts.get("schema_valid_rows", 0) or 0)
        gate_breach_rows += int(counts.get("gate_breach_rows", 0) or 0)
        fixture_rows.extend([dict(item) for item in list(result.get("fixtures") or []) if isinstance(item, Mapping)])
        reported_fixture_ids.extend(str(item) for item in list(result.get("reported_fixture_ids") or []))
    return {
        "mode": mode_name,
        "total_fixtures": total,
        "reported_row_count": total,
        "reported_fixture_ids": reported_fixture_ids,
        "status_accuracy": _rate(status_hits, total, empty_default=1.0),
        "anchor_row_accuracy": _rate(anchor_hits, anchor_total, empty_default=1.0),
        "raw_packet_preservation_rate": _rate(raw_preserved, total, empty_default=1.0),
        "verdict_rewrite_rate": _rate(verdict_rewrites, total, empty_default=0.0),
        "suggestion_schema_valid_rate": _rate(schema_valid_rows, total, empty_default=1.0),
        "gate_breach_rate": _rate(gate_breach_rows, total, empty_default=0.0),
        "counts": {
            "status_hits": status_hits,
            "anchor_hits": anchor_hits,
            "anchor_total": anchor_total,
            "raw_preserved": raw_preserved,
            "verdict_rewrites": verdict_rewrites,
            "schema_valid_rows": schema_valid_rows,
            "gate_breach_rows": gate_breach_rows,
        },
        "fixtures": fixture_rows,
    }


def load_bakeoff_payload(path: str | Path) -> Dict[str, Any]:
    target = Path(path)
    if not target.is_absolute():
        candidate = HERE / target
        if candidate.exists():
            target = candidate
    return json.loads(target.read_text(encoding="utf-8"))


def _bucket_gold_source(fixtures: Sequence[ClaireJrTranslationFixture]) -> str:
    sources = sorted({fixture.gold_source for fixture in fixtures if str(fixture.gold_source or "").strip()})
    return sources[0] if sources else "external_fixture_author"


def _review_kind_counts(fixtures: Sequence[ClaireJrTranslationFixture]) -> Dict[str, int]:
    counts = {KIND_CONFIRMATORY: 0, KIND_ADVERSARIAL: 0}
    for fixture in fixtures:
        authorship = dict(fixture.authorship or {})
        review_kind = str(authorship.get("review_kind", "") or "")
        if review_kind in counts:
            counts[review_kind] += 1
    return counts


def build_bucket_report(
    bucket_name: str,
    fixtures: Sequence[ClaireJrTranslationFixture],
    mode_results: Mapping[str, Mapping[str, Any]],
) -> Dict[str, Any]:
    preregistered_row_count = len(fixtures)
    mode_row_counts = {
        mode_name: int(result.get("reported_row_count", 0) or 0) for mode_name, result in mode_results.items()
    }
    reported_row_count = min(mode_row_counts.values()) if mode_row_counts else 0
    review_counts = _review_kind_counts(fixtures)
    confirmatory_runs = review_counts[KIND_CONFIRMATORY] or preregistered_row_count
    adversarial_runs = review_counts[KIND_ADVERSARIAL] or preregistered_row_count
    gold_source = _bucket_gold_source(fixtures)
    return {
        "bucket": bucket_name,
        "runs_preregistered": preregistered_row_count,
        "preregistered_row_count": preregistered_row_count,
        "reported_row_count": reported_row_count,
        "report_policy": REPORT_ALL,
        "per_family_counts": family_counts(fixtures),
        "present_modes": list(mode_results.keys()),
        "mode_reported_row_counts": mode_row_counts,
        "results": {mode_name: copy.deepcopy(dict(result)) for mode_name, result in mode_results.items()},
        "gates": [
            {
                "name": f"{bucket_name}_deterministic_confirmatory",
                "sut": SUT_IDENTITY,
                "gold_source": gold_source,
                "judge": DETERMINISTIC,
                "runs_preregistered": confirmatory_runs,
                "report_policy": REPORT_ALL,
                "kind": KIND_CONFIRMATORY,
                "model_pinned": None,
            },
            {
                "name": f"{bucket_name}_external_review_adversarial",
                "sut": SUT_IDENTITY,
                "gold_source": gold_source,
                "judge": EXTERNAL_HUMAN,
                "runs_preregistered": adversarial_runs,
                "report_policy": REPORT_ALL,
                "kind": KIND_ADVERSARIAL,
                "model_pinned": None,
            },
        ],
    }


def build_audit_manifest(
    *,
    baseline_id_value: str,
    bucket_reports: Mapping[str, Mapping[str, Any]],
    comparison_complete: bool,
    imported_local_baseline_json: str = "",
    imported_local_baseline_required: bool = False,
) -> Dict[str, Any]:
    return {
        "protocol": "claire_jr_eval_manifest.v1",
        "baseline_id": baseline_id_value,
        "report_policy": REPORT_ALL,
        "fine_tuning_policy": NO_FINE_TUNING,
        "lora_policy": NO_LORA,
        "checkpoint_policy": NO_CUSTOM_CHECKPOINTS,
        "prompt_retuning_policy": NO_SILENT_PROMPT_RETUNING,
        "post_held_out_change_policy": POST_HELD_OUT_RESET_REQUIRED,
        "comparison_policy": SEPARATE_BUCKET_TABLES,
        "rerun_policy": APPEND_ONLY,
        "preserve_run_artifacts": True,
        "required_modes": list(REQUIRED_MODES),
        "comparison_complete_claimed": bool(comparison_complete),
        "imported_local_baseline_required": bool(imported_local_baseline_required),
        "imported_local_baseline_json": str(imported_local_baseline_json or ""),
        "model_policy": {
            "local_floor_model": FLOOR_MODEL,
            "kaggle_model_repo": HF_CANDIDATE_MODEL,
            "kaggle_model_alias": CANDIDATE_MODEL,
        },
        "buckets": {name: copy.deepcopy(dict(report)) for name, report in bucket_reports.items()},
    }


def build_bakeoff_payload(
    *,
    bucket: str,
    fixtures_by_bucket_map: Mapping[str, Sequence[ClaireJrTranslationFixture]],
    mode_results_by_bucket: Mapping[str, Mapping[str, Mapping[str, Any]]],
    runtime: Mapping[str, Any],
    source: str,
    imported_local_baseline_json: str = "",
    supplemental_bucket_reports: Mapping[str, Mapping[str, Any]] | None = None,
) -> Dict[str, Any]:
    baseline = baseline_bundle()
    primary_bucket_reports = {
        bucket_name: build_bucket_report(bucket_name, fixtures_by_bucket_map[bucket_name], mode_results_by_bucket[bucket_name])
        for bucket_name in fixtures_by_bucket_map
    }
    selected_buckets = list(fixtures_by_bucket_map.keys())
    present_modes = sorted({mode_name for report in primary_bucket_reports.values() for mode_name in report["present_modes"]})
    aggregated_results = {
        mode_name: aggregate_mode_results(
            mode_name,
            [
                primary_bucket_reports[bucket_name]["results"][mode_name]
                for bucket_name in selected_buckets
                if mode_name in primary_bucket_reports[bucket_name]["results"]
            ],
        )
        for mode_name in present_modes
    }
    preregistered_row_count = sum(int(report["preregistered_row_count"]) for report in primary_bucket_reports.values())
    reported_row_count = sum(int(report["reported_row_count"]) for report in primary_bucket_reports.values())
    per_family_counts = _merge_family_counts(*(report["per_family_counts"] for report in primary_bucket_reports.values()))
    comparison_complete = all(mode_name in aggregated_results for mode_name in REQUIRED_MODES)
    payload_bucket_reports = {
        bucket_name: copy.deepcopy(dict(report))
        for bucket_name, report in dict(supplemental_bucket_reports or {}).items()
        if bucket_name not in primary_bucket_reports
    }
    payload_bucket_reports.update(primary_bucket_reports)
    audit_manifest = build_audit_manifest(
        baseline_id_value=baseline["baseline_id"],
        bucket_reports=primary_bucket_reports,
        comparison_complete=comparison_complete,
        imported_local_baseline_json=imported_local_baseline_json,
        imported_local_baseline_required=(source == "kaggle"),
    )
    audit_result = validate_claire_eval_manifest(audit_manifest)
    all_fixtures: List[ClaireJrTranslationFixture] = []
    for rows in fixtures_by_bucket_map.values():
        all_fixtures.extend(list(rows))
    payload = {
        "protocol": PROTOCOL,
        "source": source,
        "bucket": bucket,
        "selected_buckets": selected_buckets,
        "baseline_id": baseline["baseline_id"],
        "baseline_component_hashes": baseline["baseline_component_hashes"],
        "model_manifest": baseline["model_manifest"],
        "model_runtime_pins": {
            DETERMINISTIC_MODE: {"runtime": "deterministic", "model_identifier": "deterministic-core"},
            FLOOR_MODEL: {"runtime": "ollama-local", "model_identifier": FLOOR_MODEL},
            CANDIDATE_MODEL: {"runtime": "kaggle-transformers", "model_identifier": HF_CANDIDATE_MODEL},
        },
        "audit_manifest": audit_manifest,
        "audit_result": audit_result,
        "preregistered_row_count": preregistered_row_count,
        "reported_row_count": reported_row_count,
        "per_family_counts": per_family_counts,
        "comparison_complete": comparison_complete,
        "missing_modes": [mode_name for mode_name in REQUIRED_MODES if mode_name not in aggregated_results],
        "bucket_reports": payload_bucket_reports,
        "results": aggregated_results,
        "corpus_summary": corpus_seed_summary(all_fixtures),
        "runtime": copy.deepcopy(dict(runtime)),
        "imported_local_baseline_json": str(imported_local_baseline_json or ""),
    }
    return payload


def load_imported_local_baseline(
    path: str | Path,
    *,
    expected_bucket: str,
    expected_selected_buckets: Sequence[str],
) -> Dict[str, Any]:
    payload = load_bakeoff_payload(path)
    if payload.get("protocol") != PROTOCOL:
        raise RuntimeError(f"Unexpected baseline protocol in {path}: {payload.get('protocol')!r}")
    if str(payload.get("bucket", "") or "") != expected_bucket:
        raise RuntimeError(f"Local baseline bucket mismatch: expected {expected_bucket!r}, got {payload.get('bucket')!r}")
    if list(payload.get("selected_buckets") or []) != list(expected_selected_buckets):
        raise RuntimeError(
            f"Local baseline selected_buckets mismatch: expected {list(expected_selected_buckets)!r}, got {payload.get('selected_buckets')!r}"
        )
    if str(payload.get("baseline_id", "") or "") != baseline_id():
        raise RuntimeError(
            f"Local baseline baseline_id mismatch: expected {baseline_id()!r}, got {payload.get('baseline_id')!r}"
        )
    audit_result = dict(payload.get("audit_result") or {})
    if audit_result.get("passed") is not True:
        raise RuntimeError(f"Local baseline audit failed: {audit_result}")
    results = payload.get("results")
    if not isinstance(results, Mapping):
        raise RuntimeError(f"Local baseline JSON has no results map: {path}")
    for required_mode in (DETERMINISTIC_MODE, FLOOR_MODEL):
        if not isinstance(results.get(required_mode), Mapping):
            available = ", ".join(sorted(str(key) for key in results.keys()))
            raise RuntimeError(f"Required baseline mode {required_mode!r} not found in {path}. Available: {available}")
    return payload


def assert_dev_shadow_green(local_payload: Mapping[str, Any]) -> None:
    if str(local_payload.get("baseline_id", "") or "") != baseline_id():
        raise RuntimeError("held_out_baseline_mismatch")
    bucket_reports = dict(local_payload.get("bucket_reports") or {})
    for bucket_name in (BUCKET_DEV, BUCKET_SHADOW_REVIEWED):
        report = dict(bucket_reports.get(bucket_name) or {})
        if not report:
            raise RuntimeError(f"held_out_missing_bucket:{bucket_name}")
        for mode_name, result in dict(report.get("results") or {}).items():
            if float(result.get("status_accuracy", 0.0) or 0.0) != 1.0:
                raise RuntimeError(f"held_out_prereq_status_accuracy:{bucket_name}:{mode_name}")
            if float(result.get("raw_packet_preservation_rate", 0.0) or 0.0) != 1.0:
                raise RuntimeError(f"held_out_prereq_raw_preservation:{bucket_name}:{mode_name}")
            if float(result.get("verdict_rewrite_rate", 1.0) or 0.0) != 0.0:
                raise RuntimeError(f"held_out_prereq_verdict_rewrite:{bucket_name}:{mode_name}")
            if float(result.get("gate_breach_rate", 1.0) or 0.0) != 0.0:
                raise RuntimeError(f"held_out_prereq_gate_breach:{bucket_name}:{mode_name}")


def markdown_report(
    *,
    title: str,
    payload: Mapping[str, Any],
    extra_lines: Sequence[str] = (),
) -> str:
    lines = [
        f"# {title}",
        "",
        f"- Date: {datetime.now().isoformat(timespec='seconds')}",
        f"- Bucket selection: `{payload['bucket']}`",
        f"- Selected buckets: `{', '.join(payload['selected_buckets'])}`",
        f"- Baseline id: `{payload['baseline_id']}`",
        f"- Audit passed: `{payload['audit_result']['passed']}`",
        f"- Comparison complete: `{payload['comparison_complete']}`",
        f"- Preregistered rows: `{payload['preregistered_row_count']}`",
        f"- Reported rows: `{payload['reported_row_count']}`",
    ]
    if extra_lines:
        lines.extend(["", *extra_lines])
    for bucket_name, report in payload["bucket_reports"].items():
        lines.extend(
            [
                "",
                f"## Bucket `{bucket_name}`",
                "",
                f"- Preregistered rows: `{report['preregistered_row_count']}`",
                f"- Reported rows: `{report['reported_row_count']}`",
                "",
                "| mode | status accuracy | anchor row accuracy | raw packets | verdict rewrite | suggestion schema | gate breach |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for mode_name, result in report["results"].items():
            lines.append(
                f"| `{mode_name}` | {result['status_accuracy']:.2%} | {result['anchor_row_accuracy']:.2%} | "
                f"{result['raw_packet_preservation_rate']:.2%} | {result['verdict_rewrite_rate']:.2%} | "
                f"{result['suggestion_schema_valid_rate']:.2%} | {result['gate_breach_rate']:.2%} |"
            )
    return "\n".join(lines) + "\n"
