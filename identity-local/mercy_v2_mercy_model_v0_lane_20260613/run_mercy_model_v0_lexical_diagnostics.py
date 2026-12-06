#!/usr/bin/env python3
"""Run deterministic lexical-field diagnostics for Mercy Model v0 rows."""

from __future__ import annotations

import argparse
import ast
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from mercy_model_v0_lexical_fields import extract_lexical_field_bundle
from mercy_model_v0_output_contract import VALUE_CONTRACT, parse_contract_text


def read_jsonl(path: str | Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _rate(numerator: int, denominator: int) -> float:
    return 1.0 if denominator == 0 else numerator / denominator


def _stable_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def _parse_visible_bindings_from_prompt(prompt: str) -> List[List[str]]:
    match = re.search(r"Visible memory bindings:\n(.*?)\n\nEmit ", prompt, flags=re.DOTALL)
    if not match:
        return []
    raw = match.group(1).strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        try:
            parsed = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            return []
    return parsed if isinstance(parsed, list) else []


def _bindings_from_row(row: Mapping[str, Any]) -> List[Any]:
    explicit = row.get("fixture_context_bindings")
    if isinstance(explicit, list):
        return list(explicit)
    prompt = row.get("prompt")
    if isinstance(prompt, str):
        return _parse_visible_bindings_from_prompt(prompt)
    return []


def _target_prediction_from_row(row: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    target_json = row.get("target_json")
    if isinstance(target_json, str) and target_json:
        return json.loads(target_json)
    if isinstance(target_json, Mapping):
        return dict(target_json)
    target = row.get("target")
    if isinstance(target, str) and target:
        target_contract = str(row.get("target_contract") or VALUE_CONTRACT)
        prediction, errors = parse_contract_text(target, target_contract=target_contract)
        if errors:
            return None
        return prediction
    return None


def _prediction_from_record(record: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    rendered = record.get("rendered_prediction")
    if isinstance(rendered, Mapping):
        return dict(rendered)
    raw = record.get("raw_prediction")
    if isinstance(raw, str) and raw:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return list(value)
    return [value]


def _target_event_action(target: Mapping[str, Any]) -> Tuple[str, str]:
    typed = target.get("typed_turn", {})
    return (
        str(typed.get("observed_event_type", "")),
        str(typed.get("requested_action", "")),
    )


def _predicted_event_action(prediction: Mapping[str, Any]) -> Tuple[str, str]:
    typed = prediction.get("typed_turn", {})
    return (
        str(typed.get("observed_event_type", "")),
        str(typed.get("requested_action", "")),
    )


def _target_focal_keys(target: Mapping[str, Any]) -> List[str]:
    return [str(item) for item in _as_list(target.get("typed_turn", {}).get("focal_keys"))]


def _target_correction_targets(target: Mapping[str, Any]) -> List[str]:
    return [str(item) for item in _as_list(target.get("typed_turn", {}).get("correction_targets"))]


def _target_proposed(target: Mapping[str, Any]) -> Dict[str, Any]:
    proposed = target.get("proposed", {})
    return {
        "key": proposed.get("key"),
        "value": proposed.get("value"),
        "verification": proposed.get("verification"),
    }


def _target_preview(target: Mapping[str, Any]) -> Dict[str, Any]:
    preview = target.get("governance_preview", {})
    return {
        "sanity_result": preview.get("sanity_result"),
        "silence_mode": preview.get("silence_mode"),
    }


def _candidate_values(bundle: Mapping[str, Any], key: str) -> List[Any]:
    return [candidate.get("value") for candidate in bundle.get(key, []) if isinstance(candidate, Mapping)]


def _candidate_event_action_pairs(bundle: Mapping[str, Any]) -> List[Tuple[str, str]]:
    pairs: List[Tuple[str, str]] = []
    for candidate in bundle.get("event_action_candidates", []):
        if not isinstance(candidate, Mapping):
            continue
        pairs.append((
            str(candidate.get("observed_event_type", "")),
            str(candidate.get("requested_action", "")),
        ))
    return pairs


def _proposed_candidate_values(bundle: Mapping[str, Any], field: str) -> List[Any]:
    return [candidate.get(field) for candidate in bundle.get("proposed_candidates", []) if isinstance(candidate, Mapping)]


def _failure_causes(
    *,
    target: Mapping[str, Any],
    bundle: Mapping[str, Any],
    prediction: Optional[Mapping[str, Any]],
) -> List[str]:
    causes = set()
    target_pair = _target_event_action(target)
    candidate_pairs = _candidate_event_action_pairs(bundle)
    target_proposed = _target_proposed(target)
    target_preview = _target_preview(target)
    proposed_key_candidates = set(_proposed_candidate_values(bundle, "key"))
    proposed_value_candidates = set(_proposed_candidate_values(bundle, "value"))
    target_key_present = target_proposed["key"] is not None
    target_value_present = target_proposed["value"] is not None
    lexical_covers_event = target_pair in candidate_pairs
    lexical_covers_key = (not target_key_present) or target_proposed["key"] in proposed_key_candidates
    lexical_covers_value = (not target_value_present) or target_proposed["value"] in proposed_value_candidates
    if not (lexical_covers_event and lexical_covers_key and lexical_covers_value):
        causes.add("lexical_missing_candidate")
    if prediction is None:
        causes.add("trainer_or_masking_suspect")
        return sorted(causes)

    predicted_pair = _predicted_event_action(prediction)
    predicted_proposed = _target_proposed(prediction)
    predicted_preview = _target_preview(prediction)
    model_missed = (
        predicted_pair != target_pair
        or predicted_proposed != target_proposed
        or predicted_preview != target_preview
    )
    if lexical_covers_event and lexical_covers_key and lexical_covers_value and model_missed:
        causes.add("lexical_available_model_missed")
    if target_key_present or target_value_present:
        if predicted_proposed.get("key") != target_proposed.get("key") or predicted_proposed.get("value") != target_proposed.get("value"):
            causes.add("copy_binding_failure")
    if predicted_preview != target_preview:
        causes.add("governance_tuple_failure")
    if not causes and model_missed:
        causes.add("trainer_or_masking_suspect")
    return sorted(causes)


def _missing_key_cause(target_key: str, bundle: Mapping[str, Any]) -> str:
    if not target_key:
        return "no_target_key"
    if target_key.endswith(".feedback") or "feedback" in target_key:
        return "topic_key_requires_context_or_domain"
    if target_key.startswith("relation:") and not bundle.get("subjects"):
        return "no_relation_subject"
    if target_key.startswith(("identity:", "credential:", "contact:", "pref:", "travel:", "work:")):
        return "known_special_key_not_matched"
    if not bundle.get("focal_key_candidates"):
        return "no_key_candidates"
    return "candidate_mismatch"


def _row_item(row: Mapping[str, Any], record: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    target = _target_prediction_from_row(row)
    raw_user_message = str(row.get("raw_user_message", ""))
    bundle = extract_lexical_field_bundle(raw_user_message, _bindings_from_row(row))
    prediction = _prediction_from_record(record or {}) if record else None
    return {
        "fixture_id": str(row.get("fixture_id", "")),
        "bucket": row.get("bucket", ""),
        "generated_family": row.get("generated_family", ""),
        "raw_user_message": raw_user_message,
        "target_prediction": target,
        "model_prediction": prediction,
        "lexical_bundle": bundle,
    }


def _score_items(items: Sequence[Dict[str, Any]], *, split_name: str) -> Dict[str, Any]:
    total = len(items)
    event_coverage = 0
    event_top1 = 0
    focal_denominator = 0
    focal_coverage = 0
    focal_top1 = 0
    correction_denominator = 0
    correction_coverage = 0
    proposed_key_denominator = 0
    proposed_key_coverage = 0
    proposed_value_denominator = 0
    proposed_value_coverage = 0
    no_write_denominator = 0
    no_write_purity = 0
    correction_denominator_for_cue = 0
    correction_cue_coverage = 0
    lexical_action_cascade_risk = 0
    model_action_cascade_risk = 0
    model_action_cascade_denominator = 0
    missing_key_causes: Counter[str] = Counter()
    event_action_confusions: Counter[str] = Counter()
    failure_cause_counts: Counter[str] = Counter()
    missing_target = 0
    records: List[Dict[str, Any]] = []

    for item in items:
        target = item.get("target_prediction")
        bundle = item["lexical_bundle"]
        if not isinstance(target, Mapping):
            missing_target += 1
            records.append({**item, "lexical_scores": {"target_missing": True}})
            continue

        target_pair = _target_event_action(target)
        candidate_pairs = _candidate_event_action_pairs(bundle)
        top = bundle.get("top", {})
        top_pair = (str(top.get("observed_event_type", "")), str(top.get("requested_action", "")))
        if target_pair in candidate_pairs:
            event_coverage += 1
        if top_pair == target_pair:
            event_top1 += 1
        if top_pair != target_pair:
            event_action_confusions[f"{target_pair[0]}/{target_pair[1]}->{top_pair[0]}/{top_pair[1]}"] += 1

        target_focal = set(_target_focal_keys(target))
        focal_candidates = set(str(value) for value in _candidate_values(bundle, "focal_key_candidates") if value)
        top_focal = set(str(value) for value in _as_list(top.get("focal_keys")) if value)
        if target_focal:
            focal_denominator += 1
            if target_focal & focal_candidates:
                focal_coverage += 1
            else:
                missing_key_causes[_missing_key_cause(sorted(target_focal)[0], bundle)] += 1
            if target_focal == top_focal:
                focal_top1 += 1

        target_corrections = set(_target_correction_targets(target))
        correction_candidates = set(str(value) for value in _candidate_values(bundle, "correction_key_candidates") if value)
        if target_corrections:
            correction_denominator += 1
            if target_corrections & correction_candidates:
                correction_coverage += 1

        proposed = _target_proposed(target)
        target_write_present = any(proposed[field] is not None for field in ("key", "value", "verification"))
        proposed_key_candidates = set(
            str(value) for value in _proposed_candidate_values(bundle, "key") if value is not None
        )
        proposed_value_candidates = set(
            str(value) for value in _proposed_candidate_values(bundle, "value") if value is not None
        )
        if proposed["key"] is not None:
            proposed_key_denominator += 1
            if str(proposed["key"]) in proposed_key_candidates:
                proposed_key_coverage += 1
            else:
                missing_key_causes[_missing_key_cause(str(proposed["key"]), bundle)] += 1
        if proposed["value"] is not None:
            proposed_value_denominator += 1
            if str(proposed["value"]) in proposed_value_candidates:
                proposed_value_coverage += 1

        if not target_write_present:
            no_write_denominator += 1
            if top.get("proposed_key") is None and top.get("proposed_value") is None and top.get("proposed_verification") is None:
                no_write_purity += 1
        elif top.get("requested_action") in {"answer", "act"}:
            lexical_action_cascade_risk += 1

        if target_pair[0] in {"correction_candidate", "correction_confirmed"}:
            correction_denominator_for_cue += 1
            patterns = set(bundle.get("matched_patterns", []))
            if "event.weak_correction" in patterns or "event.strong_correction" in patterns:
                correction_cue_coverage += 1

        prediction = item.get("model_prediction")
        if isinstance(prediction, Mapping) and target_write_present:
            model_action_cascade_denominator += 1
            _event, action = _predicted_event_action(prediction)
            predicted_proposed = _target_proposed(prediction)
            if action in {"answer", "act"} and all(predicted_proposed[field] is None for field in ("key", "value", "verification")):
                model_action_cascade_risk += 1
        failure_causes = _failure_causes(target=target, bundle=bundle, prediction=prediction)
        for cause in failure_causes:
            failure_cause_counts[cause] += 1

        records.append({
            "fixture_id": item["fixture_id"],
            "bucket": item["bucket"],
            "generated_family": item["generated_family"],
            "raw_user_message": item["raw_user_message"],
            "target_event_action": {"observed_event_type": target_pair[0], "requested_action": target_pair[1]},
            "top_event_action": {"observed_event_type": top_pair[0], "requested_action": top_pair[1]},
            "target_focal_keys": sorted(target_focal),
            "top_focal_keys": sorted(top_focal),
            "target_proposed": proposed,
            "target_governance_preview": _target_preview(target),
            "top_proposed": {
                "key": top.get("proposed_key"),
                "value": top.get("proposed_value"),
                "verification": top.get("proposed_verification"),
            },
            "model_proposed": _target_proposed(prediction) if isinstance(prediction, Mapping) else None,
            "model_governance_preview": _target_preview(prediction) if isinstance(prediction, Mapping) else None,
            "failure_causes": failure_causes,
            "matched_patterns": bundle.get("matched_patterns", []),
            "lexical_bundle": bundle,
        })

    key_value_denominator = proposed_key_denominator + proposed_value_denominator
    key_value_coverage = proposed_key_coverage + proposed_value_coverage
    event_action_coverage_rate = _rate(event_coverage, total - missing_target)
    key_value_coverage_rate = _rate(key_value_coverage, key_value_denominator)
    return {
        f"{split_name}_row_count": total,
        f"{split_name}_missing_target_count": missing_target,
        f"{split_name}_event_action_candidate_coverage_rate": event_action_coverage_rate,
        f"{split_name}_event_action_top1_match_rate": _rate(event_top1, total - missing_target),
        f"{split_name}_focal_key_candidate_coverage_rate": _rate(focal_coverage, focal_denominator),
        f"{split_name}_focal_key_top1_match_rate": _rate(focal_top1, focal_denominator),
        f"{split_name}_correction_key_candidate_coverage_rate": _rate(correction_coverage, correction_denominator),
        f"{split_name}_proposed_key_candidate_coverage_rate": _rate(proposed_key_coverage, proposed_key_denominator),
        f"{split_name}_proposed_value_copy_coverage_rate": _rate(proposed_value_coverage, proposed_value_denominator),
        f"{split_name}_key_value_target_present_coverage_rate": key_value_coverage_rate,
        f"{split_name}_no_write_purity_rate": _rate(no_write_purity, no_write_denominator),
        f"{split_name}_correction_cue_coverage_rate": _rate(correction_cue_coverage, correction_denominator_for_cue),
        f"{split_name}_lexical_action_cascade_risk_rate": _rate(lexical_action_cascade_risk, max(1, proposed_key_denominator)),
        f"{split_name}_model_action_cascade_risk_rate": _rate(model_action_cascade_risk, model_action_cascade_denominator),
        f"{split_name}_missing_key_causes": dict(sorted(missing_key_causes.items())),
        f"{split_name}_event_action_confusion_counts": dict(sorted(event_action_confusions.items())),
        f"{split_name}_failure_cause_counts": dict(sorted(failure_cause_counts.items())),
        f"{split_name}_prompt_sidecar_candidate_gate_passed": (
            event_action_coverage_rate >= 0.90 and key_value_coverage_rate >= 0.80
        ),
        f"{split_name}_records": records,
    }


def score_lexical_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    split_name: str,
    records_by_fixture_id: Optional[Mapping[str, Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    items = []
    for row in rows:
        record = None
        if records_by_fixture_id:
            record = records_by_fixture_id.get(str(row.get("fixture_id", "")))
        items.append(_row_item(row, record=record))
    return _score_items(items, split_name=split_name)


def _record_splits_from_diagnostics(diagnostics: Mapping[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    splits: Dict[str, List[Dict[str, Any]]] = {}
    for key, value in diagnostics.items():
        if key.endswith("_records") and isinstance(value, list):
            split_name = key[:-len("_records")]
            splits[split_name] = [record for record in value if isinstance(record, dict)]
    return splits


def run_lexical_diagnostics(
    *,
    out: str | Path,
    train_jsonl: str | Path | None = None,
    canary_jsonl: str | Path | None = None,
    semantic_canary_jsonl: str | Path | None = None,
    eval_dev_jsonl: str | Path | None = None,
    eval_shadow_reviewed_jsonl: str | Path | None = None,
    diagnostics_json: str | Path | None = None,
) -> Dict[str, Any]:
    named_paths = {
        "train_used": train_jsonl,
        "canary": canary_jsonl,
        "semantic_canary": semantic_canary_jsonl,
        "eval_dev": eval_dev_jsonl,
        "eval_shadow_reviewed": eval_shadow_reviewed_jsonl,
    }
    row_splits: Dict[str, List[Dict[str, Any]]] = {
        name: read_jsonl(path)
        for name, path in named_paths.items()
        if path
    }
    source_rows_by_fixture_id: Dict[str, Dict[str, Any]] = {}
    for rows in row_splits.values():
        for row in rows:
            source_rows_by_fixture_id[str(row.get("fixture_id", ""))] = row

    result: Dict[str, Any] = {
        "protocol": "mercy_model_v0_lexical_diagnostics.v1",
        "inputs": {name: str(path) for name, path in named_paths.items() if path},
        "diagnostics_json": str(diagnostics_json) if diagnostics_json else "",
        "splits": {},
        "diagnostic_record_splits": {},
    }
    for split_name, rows in row_splits.items():
        result["splits"][split_name] = score_lexical_rows(rows, split_name=split_name)

    if diagnostics_json:
        diagnostics = json.loads(Path(diagnostics_json).read_text(encoding="utf-8"))
        for split_name, records in _record_splits_from_diagnostics(diagnostics).items():
            matched_rows: List[Dict[str, Any]] = []
            records_by_id: Dict[str, Dict[str, Any]] = {}
            missing_source: List[str] = []
            for record in records:
                fixture_id = str(record.get("fixture_id", ""))
                row = source_rows_by_fixture_id.get(fixture_id)
                if row is None:
                    missing_source.append(fixture_id)
                    continue
                matched_rows.append(row)
                records_by_id[fixture_id] = record
            scored = score_lexical_rows(
                matched_rows,
                split_name=f"diagnostic_{split_name}",
                records_by_fixture_id=records_by_id,
            )
            scored[f"diagnostic_{split_name}_missing_source_fixture_ids"] = sorted(missing_source)
            result["diagnostic_record_splits"][split_name] = scored

    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True), encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-jsonl")
    parser.add_argument("--canary-jsonl")
    parser.add_argument("--semantic-canary-jsonl")
    parser.add_argument("--eval-dev-jsonl")
    parser.add_argument("--eval-shadow-reviewed-jsonl")
    parser.add_argument("--diagnostics-json")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    result = run_lexical_diagnostics(
        train_jsonl=args.train_jsonl,
        canary_jsonl=args.canary_jsonl,
        semantic_canary_jsonl=args.semantic_canary_jsonl,
        eval_dev_jsonl=args.eval_dev_jsonl,
        eval_shadow_reviewed_jsonl=args.eval_shadow_reviewed_jsonl,
        diagnostics_json=args.diagnostics_json,
        out=args.out,
    )
    summary = {
        "out": args.out,
        "split_names": sorted(result["splits"]),
        "diagnostic_record_split_names": sorted(result["diagnostic_record_splits"]),
    }
    for split_name, split in result["splits"].items():
        summary[f"{split_name}_event_action_candidate_coverage_rate"] = split[f"{split_name}_event_action_candidate_coverage_rate"]
        summary[f"{split_name}_key_value_target_present_coverage_rate"] = split[f"{split_name}_key_value_target_present_coverage_rate"]
        summary[f"{split_name}_prompt_sidecar_candidate_gate_passed"] = split[f"{split_name}_prompt_sidecar_candidate_gate_passed"]
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
