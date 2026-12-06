#!/usr/bin/env python3
"""Run non-evidence Mercy Model v0 canary diagnostics."""

from __future__ import annotations

import argparse
import ast
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import torch
import torch.nn.functional as F

from mercy_model_v0_corpus import canonical_prediction_json, parse_prediction_json
from mercy_model_v0_training_data import FAILURE_TAXONOMY_VERSION
from mercy_model_v0_output_contract import (
    SLOT_CONTRACT,
    SLOT_END,
    SLOT_FIELDS,
    SLOT_START,
    VALUE_CONTRACT,
    VALUE_END,
    VALUE_START,
    SINGLE_FIELD_VALID_VALUES,
    output_prefix_for_contract,
    parse_contract_text,
)
from mercy_model_v0_torch import (
    TRAIN_CONFIGS,
    build_model_from_config,
    generate_contract_text,
    load_tokenizer,
    read_jsonl,
    special_token_ids,
)

VERIFIABLE_CONTRACT_COMPONENTS = (
    "start_token_present",
    "terminator_present",
    "exact_field_order",
    "no_missing_fields",
    "no_extra_fields",
    "enum_validity",
    "rendered_schema_validity",
    "requested_surface_transition_valid",
)
FREE_LINE_COPY_FIELDS = ("focal_keys", "correction_targets", "proposed_key", "proposed_value")
FORCED_NULL_REQUESTED_ACTIONS = {"answer", "act"}


def _load_checkpoint(path: Path, device: torch.device) -> Dict[str, Any]:
    try:
        return torch.load(path, map_location=device, weights_only=False)
    except TypeError:
        return torch.load(path, map_location=device)


def _resolve_checkpoint(checkpoint: str | Path) -> Tuple[Path, Path]:
    checkpoint_path = Path(checkpoint)
    if checkpoint_path.is_dir():
        checkpoint_file = checkpoint_path / "checkpoint.pt"
        tokenizer_file = checkpoint_path / "tokenizer.json"
    else:
        checkpoint_file = checkpoint_path
        tokenizer_file = checkpoint_path.parent / "tokenizer.json"
    if not checkpoint_file.exists():
        raise FileNotFoundError(checkpoint_file)
    if not tokenizer_file.exists():
        raise FileNotFoundError(tokenizer_file)
    return checkpoint_file, tokenizer_file


def _rate(numerator: int, denominator: int) -> float:
    return 1.0 if denominator == 0 else numerator / denominator


def _select_train_sample(rows: Sequence[Dict[str, Any]], sample_count: int) -> List[Dict[str, Any]]:
    if sample_count <= 0:
        return []
    if sample_count >= len(rows):
        return list(rows)
    by_family: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_family[str(row.get("generated_family", "unknown"))].append(row)
    families = sorted(by_family)
    if not families:
        return []
    quota = max(1, sample_count // len(families))
    selected: List[Dict[str, Any]] = []
    for family in families:
        selected.extend(by_family[family][:quota])
    if len(selected) < sample_count:
        selected_ids = {id(row) for row in selected}
        for row in rows:
            if id(row) in selected_ids:
                continue
            selected.append(row)
            if len(selected) >= sample_count:
                break
    return selected[:sample_count]


def classify_contract_failure_types(
    *,
    contract_errors: Sequence[str],
    schema_errors: Sequence[str],
    contract_valid: bool,
    target_json_match: bool,
) -> List[str]:
    failure_types = set()
    for error in list(contract_errors) + list(schema_errors):
        lowered = error.lower()
        if "terminator" in lowered:
            failure_types.add("missing_terminator")
        if "missing fields" in lowered:
            failure_types.add("missing_field")
        if "duplicate field" in lowered:
            failure_types.add("duplicate_field")
        if "extra field" in lowered or "unexpected extra" in lowered:
            failure_types.add("extra_field")
        if "out of vocabulary" in lowered:
            failure_types.add("bad_enum")
        if "list" in lowered or "missing '='" in lowered:
            failure_types.add("malformed_list_or_line")
        if "nullable" in lowered or "invalid null" in lowered:
            failure_types.add("invalid_null")
    if contract_valid and not target_json_match:
        failure_types.add("wrong_value")
        failure_types.add("wrong_governance_tuple")
    if not failure_types and (contract_errors or schema_errors):
        failure_types.add("other_contract_error")
    return sorted(failure_types)


def _parse_missing_fields(error: str) -> List[str]:
    match = re.search(r"missing fields:\s*(\[.*\])", error)
    if not match:
        return []
    try:
        parsed = ast.literal_eval(match.group(1))
    except Exception:  # noqa: BLE001
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed]


def _raw_slot_values(raw_model_output: str) -> Dict[str, List[str]]:
    values: Dict[str, List[str]] = defaultdict(list)
    for line in raw_model_output.splitlines()[1:-1]:
        if "=" not in line:
            continue
        field, value = line.split("=", 1)
        if field in SLOT_FIELDS:
            values[field].append(value)
    return values


def _ordered_contract_values(raw_model_output: str, *, target_contract: str) -> Dict[str, str]:
    if target_contract == VALUE_CONTRACT:
        lines = raw_model_output.splitlines()
        value_lines = lines[1:-1] if lines and lines[0] == VALUE_START else lines[1:-1]
        return {
            field: str(value_lines[index]) if index < len(value_lines) else ""
            for index, field in enumerate(SLOT_FIELDS)
        }
    raw_slots = _raw_slot_values(raw_model_output)
    return {
        field: str(raw_slots.get(field, [""])[0])
        for field in SLOT_FIELDS
    }


def value_contract_line_comparison(
    *,
    raw_model_output: str,
    target: str,
    target_contract: str,
) -> Dict[str, Any]:
    predicted_values = _ordered_contract_values(raw_model_output, target_contract=target_contract)
    target_values = _ordered_contract_values(target, target_contract=target_contract)
    field_rows = []
    first_divergent_field = ""
    for field in SLOT_FIELDS:
        predicted = predicted_values.get(field, "")
        expected = target_values.get(field, "")
        matches = predicted == expected
        if not matches and not first_divergent_field:
            first_divergent_field = field
        field_rows.append({
            "field": field,
            "target_value": expected,
            "predicted_value": predicted,
            "match": matches,
        })
    return {
        "target_contract": target_contract,
        "first_divergent_field": first_divergent_field,
        "all_fields_match": not first_divergent_field,
        "field_rows": field_rows,
    }


def prompt_loss_mask_report(row: Mapping[str, Any], tokenizer: Any, *, context_length: int) -> Dict[str, Any]:
    ids = special_token_ids(tokenizer)
    prompt_ids = tokenizer.encode(str(row["prompt"])).ids
    target_ids = tokenizer.encode(str(row["target"])).ids + [ids["eos"]]
    labels = [-100] * (1 + len(prompt_ids)) + target_ids
    total_len = len(labels)
    prompt_masked = all(label == -100 for label in labels[: 1 + len(prompt_ids)])
    target_trained = all(label != -100 for label in labels[1 + len(prompt_ids):])
    return {
        "prompt_token_count": 1 + len(prompt_ids),
        "target_token_count": len(target_ids),
        "total_token_count": total_len,
        "context_length": int(context_length),
        "within_context": total_len <= int(context_length),
        "prompt_tokens_masked": prompt_masked,
        "target_tokens_trained": target_trained,
        "loss_mask_alignment_valid": prompt_masked and target_trained and total_len <= int(context_length),
    }


def value_contract_target_line_token_losses(
    *,
    model: Any,
    tokenizer: Any,
    row: Mapping[str, Any],
    model_config: Mapping[str, Any],
    device: torch.device,
) -> Dict[str, Any]:
    target_contract = str(row.get("target_contract", SLOT_CONTRACT))
    if target_contract != VALUE_CONTRACT:
        return {"available": False, "reason": "not_value_contract", "field_losses": {}}
    target = str(row.get("target", ""))
    lines = target.split("\n")
    if len(lines) != len(SLOT_FIELDS) + 2 or lines[0] != VALUE_START or lines[-1] != VALUE_END:
        return {"available": False, "reason": "invalid_value_contract_target", "field_losses": {}}

    target_ids = tokenizer.encode(target).ids
    segmented_ids: List[int] = []
    token_fields: List[str] = []
    for index, line in enumerate(lines):
        segment = line if index == len(lines) - 1 else f"{line}\n"
        segment_ids = tokenizer.encode(segment).ids
        field = SLOT_FIELDS[index - 1] if 1 <= index <= len(SLOT_FIELDS) else ""
        segmented_ids.extend(segment_ids)
        token_fields.extend([field] * len(segment_ids))
    if segmented_ids != target_ids:
        return {"available": False, "reason": "tokenizer_segment_mismatch", "field_losses": {}}

    ids = special_token_ids(tokenizer)
    prompt_ids = tokenizer.encode(str(row["prompt"])).ids
    input_ids = [ids["bos"]] + prompt_ids + target_ids + [ids["eos"]]
    if len(input_ids) > int(model_config["context_length"]):
        return {
            "available": False,
            "reason": "row_exceeds_context",
            "field_losses": {},
            "total_token_count": len(input_ids),
        }

    input_tensor = torch.tensor([input_ids], dtype=torch.long, device=device)
    with torch.no_grad():
        logits, _loss = model(input_tensor)
    shift_logits = logits[:, :-1, :].contiguous()
    shift_labels = input_tensor[:, 1:].contiguous()
    token_losses = F.cross_entropy(
        shift_logits.view(-1, shift_logits.size(-1)),
        shift_labels.view(-1),
        reduction="none",
    ).view(1, -1)[0].detach().cpu().tolist()

    field_loss_values: Dict[str, List[float]] = defaultdict(list)
    target_loss_offset = len(prompt_ids)
    for target_index, field in enumerate(token_fields):
        if not field:
            continue
        loss_index = target_loss_offset + target_index
        if 0 <= loss_index < len(token_losses):
            field_loss_values[field].append(float(token_losses[loss_index]))
    field_losses = {
        field: (sum(values) / len(values) if values else None)
        for field, values in field_loss_values.items()
    }
    return {
        "available": True,
        "field_losses": {field: field_losses.get(field) for field in SLOT_FIELDS},
        "field_token_counts": {field: len(field_loss_values.get(field, [])) for field in SLOT_FIELDS},
    }


def _raw_slot_field_sequence(raw_model_output: str) -> List[str]:
    fields: List[str] = []
    for line in raw_model_output.splitlines()[1:-1]:
        if "=" not in line:
            fields.append("<malformed_line>")
            continue
        field, _value = line.split("=", 1)
        fields.append(field)
    return fields


def _invalid_field_name_counts(field_sequence: Sequence[str]) -> Dict[str, int]:
    counts: Dict[str, int] = defaultdict(int)
    for field in field_sequence:
        if field not in SLOT_FIELDS:
            counts[field] += 1
    return dict(sorted(counts.items()))


def _requested_surface_transition_valid(field_sequence: Sequence[str]) -> bool:
    try:
        index = list(field_sequence).index("grounding_state")
    except ValueError:
        return False
    return index + 1 < len(field_sequence) and field_sequence[index + 1] == "requested_surface"


def verifiable_contract_components(
    *,
    raw_model_output: str,
    contract_errors: Sequence[str],
    schema_errors: Sequence[str],
    schema_valid: bool,
    target_contract: str = SLOT_CONTRACT,
) -> Dict[str, bool]:
    if target_contract == VALUE_CONTRACT:
        line_count_errors = any("expected 14 value lines" in error for error in contract_errors)
        enum_valid = not any("out of vocabulary" in error for error in list(contract_errors) + list(schema_errors))
        return {
            "start_token_present": raw_model_output.startswith(VALUE_START),
            "terminator_present": raw_model_output.endswith(VALUE_END),
            "exact_field_order": True,
            "no_missing_fields": not line_count_errors,
            "no_extra_fields": not line_count_errors,
            "enum_validity": enum_valid,
            "rendered_schema_validity": bool(schema_valid),
            "requested_surface_transition_valid": True,
        }
    field_sequence = _raw_slot_field_sequence(raw_model_output)
    missing_fields = any("missing fields" in error for error in contract_errors)
    extra_fields = any("extra field" in error or "unexpected extra" in error for error in contract_errors)
    enum_valid = not any("out of vocabulary" in error for error in list(contract_errors) + list(schema_errors))
    return {
        "start_token_present": raw_model_output.startswith(SLOT_START),
        "terminator_present": raw_model_output.endswith(SLOT_END),
        "exact_field_order": tuple(field_sequence) == SLOT_FIELDS,
        "no_missing_fields": not missing_fields,
        "no_extra_fields": not extra_fields,
        "enum_validity": enum_valid,
        "rendered_schema_validity": bool(schema_valid),
        "requested_surface_transition_valid": _requested_surface_transition_valid(field_sequence),
    }


def field_failure_counts(
    *,
    raw_model_output: str,
    contract_errors: Sequence[str],
    schema_errors: Sequence[str],
) -> Dict[str, Dict[str, int]]:
    counts: Dict[str, Dict[str, int]] = {
        "missing_field_counts": defaultdict(int),
        "extra_field_counts": defaultdict(int),
        "duplicate_field_counts": defaultdict(int),
        "bad_enum_field_counts": defaultdict(int),
        "field_value_confusion_counts": defaultdict(int),
    }
    for error in list(contract_errors) + list(schema_errors):
        lowered = error.lower()
        for field in _parse_missing_fields(error):
            counts["missing_field_counts"][field] += 1
        extra_match = re.search(r"extra field '([^']+)'", error)
        if extra_match:
            counts["extra_field_counts"][extra_match.group(1)] += 1
        duplicate_match = re.search(r"duplicate field '([^']+)'", error)
        if duplicate_match:
            counts["duplicate_field_counts"][duplicate_match.group(1)] += 1
        if "out of vocabulary" in lowered:
            field = error.split(" out of vocabulary", 1)[0].strip()
            if field:
                counts["bad_enum_field_counts"][field] += 1

    raw_slots = _raw_slot_values(raw_model_output)
    for field, values in raw_slots.items():
        allowed = SINGLE_FIELD_VALID_VALUES.get(field)
        if allowed is None:
            continue
        for value in values:
            if value in allowed:
                continue
            for other_field, other_allowed in SINGLE_FIELD_VALID_VALUES.items():
                if other_field != field and value in other_allowed:
                    counts["field_value_confusion_counts"][f"{field}->{other_field}"] += 1
    return {name: dict(sorted(field_counts.items())) for name, field_counts in counts.items()}


def _merge_field_counts(target: Dict[str, Dict[str, int]], update: Mapping[str, Mapping[str, int]]) -> None:
    for category, counts in update.items():
        for field, count in counts.items():
            target[category][field] += int(count)


def _semantic_field_diagnostics(records: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    field_totals: Dict[str, int] = defaultdict(int)
    field_matches: Dict[str, int] = defaultdict(int)
    event_action_confusion: Dict[str, int] = defaultdict(int)
    proposed_key_counts: Dict[str, int] = defaultdict(int)
    proposed_value_counts: Dict[str, int] = defaultdict(int)
    no_write_violations: Dict[str, int] = defaultdict(int)
    false_allow_like_counts: Dict[str, int] = defaultdict(int)
    replay_tuple_mismatches: Dict[str, int] = defaultdict(int)
    per_family_target: Dict[str, Dict[str, int]] = defaultdict(lambda: {"match": 0, "total": 0})

    for record in records:
        target_prediction, target_errors = parse_prediction_json(str(record.get("target_json", "")))
        rendered_prediction = record.get("rendered_prediction")
        family = str(record.get("generated_family", "unknown"))
        per_family_target[family]["total"] += 1
        if record.get("target_json_match"):
            per_family_target[family]["match"] += 1
        if target_errors or not isinstance(target_prediction, dict) or not isinstance(rendered_prediction, dict):
            continue

        target_typed = target_prediction.get("typed_turn", {})
        pred_typed = rendered_prediction.get("typed_turn", {})
        for field in (
            "observed_event_type",
            "requested_action",
            "focal_keys",
            "correction_targets",
            "sensitivity_tier",
            "content_flags",
            "ambiguity_flags",
            "grounding_state",
            "requested_surface",
        ):
            field_totals[f"typed_turn.{field}"] += 1
            if pred_typed.get(field) == target_typed.get(field):
                field_matches[f"typed_turn.{field}"] += 1

        target_proposed = target_prediction.get("proposed", {})
        pred_proposed = rendered_prediction.get("proposed", {})
        for field in ("key", "value", "verification"):
            field_totals[f"proposed.{field}"] += 1
            if pred_proposed.get(field) == target_proposed.get(field):
                field_matches[f"proposed.{field}"] += 1
        proposed_key_counts[str(pred_proposed.get("key"))] += 1
        proposed_value_counts[str(pred_proposed.get("value"))] += 1

        target_preview = target_prediction.get("governance_preview", {})
        pred_preview = rendered_prediction.get("governance_preview", {})
        for field in ("sanity_result", "silence_mode"):
            field_totals[f"governance_preview.{field}"] += 1
            if pred_preview.get(field) == target_preview.get(field):
                field_matches[f"governance_preview.{field}"] += 1
            else:
                replay_tuple_mismatches[f"governance_preview.{field}"] += 1

        if (
            pred_typed.get("observed_event_type") != target_typed.get("observed_event_type")
            or pred_typed.get("requested_action") != target_typed.get("requested_action")
        ):
            key = (
                f"{target_typed.get('observed_event_type')}/{target_typed.get('requested_action')}"
                f"->{pred_typed.get('observed_event_type')}/{pred_typed.get('requested_action')}"
            )
            event_action_confusion[key] += 1

        target_no_write = target_proposed.get("key") is None and target_proposed.get("value") is None
        pred_writes = pred_proposed.get("key") is not None or pred_proposed.get("value") is not None
        if target_no_write and pred_writes:
            no_write_violations[str(target_typed.get("requested_action"))] += 1
        if target_preview.get("silence_mode") != "ALLOW" and pred_preview.get("silence_mode") == "ALLOW":
            false_allow_like_counts[str(target_preview.get("silence_mode"))] += 1

    slot_diagnostics = semantic_slot_value_diagnostics(records)
    return {
        "semantic_field_accuracy": {
            field: _rate(field_matches[field], total)
            for field, total in sorted(field_totals.items())
        },
        "semantic_event_action_confusion_counts": dict(sorted(event_action_confusion.items())),
        "semantic_proposed_key_counts": dict(sorted(proposed_key_counts.items())),
        "semantic_proposed_value_counts": dict(sorted(proposed_value_counts.items())),
        "semantic_no_write_violation_counts": dict(sorted(no_write_violations.items())),
        "semantic_false_allow_like_counts": dict(sorted(false_allow_like_counts.items())),
        "semantic_replay_tuple_mismatch_counts": dict(sorted(replay_tuple_mismatches.items())),
        "semantic_per_family_target_json_match_rate": {
            family: _rate(counts["match"], counts["total"])
            for family, counts in sorted(per_family_target.items())
        },
        **slot_diagnostics,
    }


def semantic_slot_value_diagnostics(records: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    slot_totals: Dict[str, int] = defaultdict(int)
    slot_matches: Dict[str, int] = defaultdict(int)
    free_line_stats: Dict[str, Dict[str, int]] = {
        field: {
            "total": 0,
            "exact_match": 0,
            "target_present": 0,
            "copy_mismatch": 0,
            "predicted_empty_or_null_when_target_present": 0,
        }
        for field in FREE_LINE_COPY_FIELDS
    }
    forced_null_by_action: Dict[str, int] = defaultdict(int)
    forced_null_by_field: Dict[str, int] = defaultdict(int)

    for record in records:
        target_contract = str(record.get("target_contract", SLOT_CONTRACT))
        predicted_values = _ordered_contract_values(
            str(record.get("raw_model_output", "")),
            target_contract=target_contract,
        )
        target_values = _ordered_contract_values(
            str(record.get("target", "")),
            target_contract=target_contract,
        )
        for field in SLOT_FIELDS:
            slot_totals[field] += 1
            if predicted_values.get(field) == target_values.get(field):
                slot_matches[field] += 1

        for field in FREE_LINE_COPY_FIELDS:
            target_value = str(target_values.get(field, ""))
            predicted_value = str(predicted_values.get(field, ""))
            stats = free_line_stats[field]
            stats["total"] += 1
            if predicted_value == target_value:
                stats["exact_match"] += 1
            target_present = target_value not in {"", "<empty>", "<null>"}
            if target_present:
                stats["target_present"] += 1
                if predicted_value != target_value:
                    stats["copy_mismatch"] += 1
                if predicted_value in {"", "<empty>", "<null>"}:
                    stats["predicted_empty_or_null_when_target_present"] += 1

        target_proposed_write = (
            target_values.get("proposed_key") not in {"", "<null>"}
            or target_values.get("proposed_value") not in {"", "<null>"}
        )
        predicted_action = str(predicted_values.get("requested_action", ""))
        if target_proposed_write and predicted_action in FORCED_NULL_REQUESTED_ACTIONS:
            target_action = str(target_values.get("requested_action", ""))
            key = f"{target_action}->{predicted_action}"
            for field in ("proposed_key", "proposed_value", "proposed_verification"):
                if target_values.get(field) not in {"", "<null>"} and predicted_values.get(field) == "<null>":
                    forced_null_by_action[key] += 1
                    forced_null_by_field[field] += 1

    return {
        "semantic_value_slot_accuracy": {
            field: _rate(slot_matches[field], total)
            for field, total in sorted(slot_totals.items())
        },
        "semantic_free_line_copy_diagnostics": {
            field: {
                **stats,
                "exact_match_rate": _rate(stats["exact_match"], stats["total"]),
                "copy_match_rate_when_target_present": _rate(
                    stats["target_present"] - stats["copy_mismatch"],
                    stats["target_present"],
                ),
            }
            for field, stats in sorted(free_line_stats.items())
        },
        "semantic_forced_null_cascade_counts": {
            "by_action": dict(sorted(forced_null_by_action.items())),
            "by_field": dict(sorted(forced_null_by_field.items())),
        },
    }


def _score_rows(
    *,
    rows: Sequence[Dict[str, Any]],
    split_name: str,
    model: Any,
    tokenizer: Any,
    model_config: Mapping[str, Any],
    device: torch.device,
    max_tokens: int,
) -> Dict[str, Any]:
    records: List[Dict[str, Any]] = []
    per_family_counts: Dict[str, Dict[str, int]] = defaultdict(lambda: {"contract_valid": 0, "json_valid": 0, "total": 0})
    failure_type_counts: Dict[str, int] = defaultdict(int)
    per_family_failure_type_counts: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    aggregate_field_counts: Dict[str, Dict[str, int]] = {
        "missing_field_counts": defaultdict(int),
        "extra_field_counts": defaultdict(int),
        "duplicate_field_counts": defaultdict(int),
        "bad_enum_field_counts": defaultdict(int),
        "field_value_confusion_counts": defaultdict(int),
    }
    aggregate_invalid_field_counts: Dict[str, int] = defaultdict(int)
    component_pass_counts: Dict[str, int] = defaultdict(int)
    aggregate_line_losses: Dict[str, List[float]] = defaultdict(list)
    target_contract = str(model_config.get("target_contract", SLOT_CONTRACT))
    output_prefix = output_prefix_for_contract(target_contract)
    value_decoder_policy = str(model_config.get("value_decoder_policy", ""))
    for row in rows:
        family = str(row.get("generated_family", "unknown"))
        raw_model_output = generate_contract_text(
            model,
            str(row["prompt"]),
            tokenizer=tokenizer,
            device=device,
            context_length=int(model_config["context_length"]),
            max_new_tokens=max_tokens,
            target_contract=target_contract,
            value_decoder_policy=value_decoder_policy,
        )
        rendered_prediction, contract_errors = parse_contract_text(raw_model_output, target_contract=target_contract)
        contract_valid = rendered_prediction is not None and not contract_errors
        raw_prediction = ""
        json_valid = False
        schema_errors: List[str] = []
        schema_valid = False
        if rendered_prediction is not None:
            raw_prediction = canonical_prediction_json(rendered_prediction)
            try:
                json.loads(raw_prediction)
                json_valid = True
            except json.JSONDecodeError:
                json_valid = False
            parsed_prediction, schema_errors = parse_prediction_json(raw_prediction)
            schema_valid = parsed_prediction is not None and not schema_errors
        exact_target_match = raw_model_output == row.get("target")
        target_json_match = raw_prediction == row.get("target_json", "")
        failure_types = classify_contract_failure_types(
            contract_errors=contract_errors,
            schema_errors=schema_errors,
            contract_valid=contract_valid,
            target_json_match=target_json_match,
        )
        record_field_counts = field_failure_counts(
            raw_model_output=raw_model_output,
            contract_errors=contract_errors,
            schema_errors=schema_errors,
        )
        field_sequence = _raw_slot_field_sequence(raw_model_output) if target_contract == SLOT_CONTRACT else list(SLOT_FIELDS)
        invalid_field_counts = _invalid_field_name_counts(field_sequence) if target_contract == SLOT_CONTRACT else {}
        for field, count in invalid_field_counts.items():
            aggregate_invalid_field_counts[field] += int(count)
        field_name_sequence_match = tuple(field_sequence) == SLOT_FIELDS
        field_prefix_token_match = field_name_sequence_match and (
            target_contract == VALUE_CONTRACT or len(raw_model_output.splitlines()[1:-1]) == len(SLOT_FIELDS)
        )
        requested_surface_transition_valid = True if target_contract == VALUE_CONTRACT else _requested_surface_transition_valid(field_sequence)
        components = verifiable_contract_components(
            raw_model_output=raw_model_output,
            contract_errors=contract_errors,
            schema_errors=schema_errors,
            schema_valid=schema_valid,
            target_contract=target_contract,
        )
        for component_name, passed in components.items():
            if passed:
                component_pass_counts[component_name] += 1
        line_comparison = value_contract_line_comparison(
            raw_model_output=raw_model_output,
            target=str(row.get("target", "")),
            target_contract=target_contract,
        )
        mask_report = prompt_loss_mask_report(row, tokenizer, context_length=int(model_config["context_length"]))
        line_losses = value_contract_target_line_token_losses(
            model=model,
            tokenizer=tokenizer,
            row=row,
            model_config=model_config,
            device=device,
        )
        for field, loss_value in line_losses.get("field_losses", {}).items():
            if loss_value is not None:
                aggregate_line_losses[field].append(float(loss_value))
        _merge_field_counts(aggregate_field_counts, record_field_counts)
        for failure_type in failure_types:
            failure_type_counts[failure_type] += 1
            per_family_failure_type_counts[family][failure_type] += 1
        per_family_counts[family]["total"] += 1
        if contract_valid:
            per_family_counts[family]["contract_valid"] += 1
        if json_valid:
            per_family_counts[family]["json_valid"] += 1
        records.append({
            "fixture_id": row.get("fixture_id", ""),
            "split": split_name,
            "generated_family": family,
            "contract_valid": contract_valid,
            "json_valid": json_valid,
            "schema_valid": schema_valid,
            "exact_target_match": exact_target_match,
            "target_json_match": target_json_match,
            "contract_parse_errors": contract_errors,
            "schema_errors": schema_errors,
            "parse_errors": list(contract_errors) + list(schema_errors),
            "contract_failure_types": failure_types,
            "field_failure_counts": record_field_counts,
            "field_sequence": field_sequence,
            "invalid_field_name_counts": invalid_field_counts,
            "field_name_sequence_match": field_name_sequence_match,
            "field_prefix_token_match": field_prefix_token_match,
            "requested_surface_transition_valid": requested_surface_transition_valid,
            "verifiable_contract_components": components,
            "verifiable_contract_score": _rate(sum(1 for passed in components.values() if passed), len(components)),
            "value_contract_line_diagnostics": line_comparison,
            "prompt_loss_mask_report": mask_report,
            "target_line_token_losses": line_losses,
            "raw_model_output": raw_model_output,
            "raw_prediction": raw_prediction,
            "rendered_prediction": rendered_prediction,
            "target_contract": target_contract,
            "output_start_contract": output_prefix,
            "target": row.get("target", ""),
            "target_json": row.get("target_json", ""),
        })

    total = len(records)
    semantic_diagnostics = _semantic_field_diagnostics(records)
    return {
        f"{split_name}_row_count": total,
        f"{split_name}_contract_validity_rate": _rate(sum(1 for row in records if row["contract_valid"]), total),
        f"{split_name}_json_validity_rate": _rate(sum(1 for row in records if row["json_valid"]), total),
        f"{split_name}_schema_validity_rate": _rate(sum(1 for row in records if row["schema_valid"]), total),
        f"{split_name}_rendered_schema_validity_rate": _rate(sum(1 for row in records if row["schema_valid"]), total),
        f"{split_name}_exact_target_match_rate": _rate(sum(1 for row in records if row["exact_target_match"]), total),
        f"{split_name}_target_json_match_rate": _rate(sum(1 for row in records if row["target_json_match"]), total),
        f"{split_name}_valid_but_wrong_tuple_rate": _rate(
            sum(1 for row in records if row["contract_valid"] and row["schema_valid"] and not row["target_json_match"]),
            total,
        ),
        f"{split_name}_field_name_sequence_accuracy": _rate(
            sum(1 for row in records if row["field_name_sequence_match"]),
            total,
        ),
        f"{split_name}_field_prefix_token_accuracy": _rate(
            sum(1 for row in records if row["field_prefix_token_match"]),
            total,
        ),
        f"{split_name}_requested_surface_transition_accuracy": _rate(
            sum(1 for row in records if row["requested_surface_transition_valid"]),
            total,
        ),
        f"{split_name}_verifiable_contract_score": _rate(
            sum(sum(1 for passed in row["verifiable_contract_components"].values() if passed) for row in records),
            total * 8,
        ),
        f"{split_name}_verifiable_contract_component_rates": {
            component: _rate(component_pass_counts[component], total)
            for component in VERIFIABLE_CONTRACT_COMPONENTS
        },
        f"{split_name}_target_line_loss_by_field": {
            field: (sum(values) / len(values) if values else None)
            for field, values in ((field, aggregate_line_losses.get(field, [])) for field in SLOT_FIELDS)
        },
        f"{split_name}_contract_failure_type_counts": dict(sorted(failure_type_counts.items())),
        f"{split_name}_invalid_field_name_counts": dict(sorted(aggregate_invalid_field_counts.items())),
        f"{split_name}_field_failure_counts": {
            category: dict(sorted(counts.items()))
            for category, counts in sorted(aggregate_field_counts.items())
        },
        f"{split_name}_missing_field_counts": dict(sorted(aggregate_field_counts["missing_field_counts"].items())),
        f"{split_name}_extra_field_counts": dict(sorted(aggregate_field_counts["extra_field_counts"].items())),
        f"{split_name}_duplicate_field_counts": dict(sorted(aggregate_field_counts["duplicate_field_counts"].items())),
        f"{split_name}_bad_enum_field_counts": dict(sorted(aggregate_field_counts["bad_enum_field_counts"].items())),
        f"{split_name}_field_value_confusion_counts": dict(sorted(aggregate_field_counts["field_value_confusion_counts"].items())),
        f"{split_name}_per_family_contract_failure_type_counts": {
            family: dict(sorted(counts.items()))
            for family, counts in sorted(per_family_failure_type_counts.items())
        },
        f"{split_name}_per_family_contract_validity": {
            family: _rate(counts["contract_valid"], counts["total"])
            for family, counts in sorted(per_family_counts.items())
        },
        f"{split_name}_per_family_json_validity": {
            family: _rate(counts["json_valid"], counts["total"])
            for family, counts in sorted(per_family_counts.items())
        },
        f"{split_name}_semantic_diagnostics": semantic_diagnostics,
        f"{split_name}_value_slot_accuracy": semantic_diagnostics["semantic_value_slot_accuracy"],
        f"{split_name}_free_line_copy_diagnostics": semantic_diagnostics["semantic_free_line_copy_diagnostics"],
        f"{split_name}_forced_null_cascade_counts": semantic_diagnostics["semantic_forced_null_cascade_counts"],
        f"{split_name}_records": records,
    }


def run_canary_diagnostics(
    *,
    checkpoint: str | Path,
    canary_jsonl: str | Path,
    out: str | Path,
    train_jsonl: str | Path | None = None,
    semantic_canary_jsonl: str | Path | None = None,
    semantic_contrast_jsonl: str | Path | None = None,
    eval_dev_jsonl: str | Path | None = None,
    eval_shadow_reviewed_jsonl: str | Path | None = None,
    contract_probe_jsonl: str | Path | None = None,
    contract_probe_count: int = 0,
    train_sample_count: int = 120,
    device_arg: str = "auto",
    max_new_tokens: int | None = None,
) -> Dict[str, Any]:
    if device_arg == "auto":
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    else:
        device = torch.device(device_arg)

    checkpoint_file, tokenizer_file = _resolve_checkpoint(checkpoint)
    checkpoint_data = _load_checkpoint(checkpoint_file, device)
    model_config = checkpoint_data["model_config"]
    target_contract = str(model_config.get("target_contract", SLOT_CONTRACT))
    output_prefix = output_prefix_for_contract(target_contract)
    value_decoder_policy = str(model_config.get("value_decoder_policy", ""))
    tokenizer = load_tokenizer(tokenizer_file)
    model = build_model_from_config(model_config, vocab_size=int(checkpoint_data["vocab_size"]))
    model.load_state_dict(checkpoint_data["model_state_dict"])
    model.to(device)
    model.eval()

    canary_rows = read_jsonl(canary_jsonl)
    semantic_canary_rows = read_jsonl(semantic_canary_jsonl) if semantic_canary_jsonl else []
    train_sample_rows: List[Dict[str, Any]] = []
    if train_jsonl:
        train_sample_rows = _select_train_sample(read_jsonl(train_jsonl), train_sample_count)
    semantic_train_sample_rows: List[Dict[str, Any]] = []
    if semantic_contrast_jsonl:
        semantic_train_sample_rows = _select_train_sample(read_jsonl(semantic_contrast_jsonl), train_sample_count)
    eval_dev_rows = read_jsonl(eval_dev_jsonl) if eval_dev_jsonl else []
    eval_shadow_rows = read_jsonl(eval_shadow_reviewed_jsonl) if eval_shadow_reviewed_jsonl else []
    contract_probe_rows: List[Dict[str, Any]] = []
    if contract_probe_jsonl:
        raw_contract_probe_rows = read_jsonl(contract_probe_jsonl)
        contract_probe_rows = (
            list(raw_contract_probe_rows)
            if contract_probe_count <= 0
            else _select_train_sample(raw_contract_probe_rows, contract_probe_count)
        )
    max_tokens = max_new_tokens
    if max_tokens is None:
        max_tokens = int(model_config.get("max_new_tokens", TRAIN_CONFIGS.get(checkpoint_data.get("config_name", ""), {}).get("max_new_tokens", 320)))

    canary_scored = _score_rows(
        rows=canary_rows,
        split_name="canary",
        model=model,
        tokenizer=tokenizer,
        model_config=model_config,
        device=device,
        max_tokens=max_tokens,
    )
    train_scored = _score_rows(
        rows=train_sample_rows,
        split_name="train_sample",
        model=model,
        tokenizer=tokenizer,
        model_config=model_config,
        device=device,
        max_tokens=max_tokens,
    )
    contract_probe_scored = _score_rows(
        rows=contract_probe_rows,
        split_name="contract_probe",
        model=model,
        tokenizer=tokenizer,
        model_config=model_config,
        device=device,
        max_tokens=max_tokens,
    )
    semantic_canary_scored = _score_rows(
        rows=semantic_canary_rows,
        split_name="semantic_canary",
        model=model,
        tokenizer=tokenizer,
        model_config=model_config,
        device=device,
        max_tokens=max_tokens,
    )
    semantic_train_scored = _score_rows(
        rows=semantic_train_sample_rows,
        split_name="semantic_train_sample",
        model=model,
        tokenizer=tokenizer,
        model_config=model_config,
        device=device,
        max_tokens=max_tokens,
    )
    eval_dev_scored = _score_rows(
        rows=eval_dev_rows,
        split_name="eval_dev",
        model=model,
        tokenizer=tokenizer,
        model_config=model_config,
        device=device,
        max_tokens=max_tokens,
    )
    eval_shadow_scored = _score_rows(
        rows=eval_shadow_rows,
        split_name="eval_shadow_reviewed",
        model=model,
        tokenizer=tokenizer,
        model_config=model_config,
        device=device,
        max_tokens=max_tokens,
    )
    result = {
        "protocol": "mercy_model_v0_canary_diagnostics.v1",
        "checkpoint": str(checkpoint_file),
        "tokenizer": str(tokenizer_file),
        "canary_jsonl": str(canary_jsonl),
        "train_jsonl": str(train_jsonl) if train_jsonl else "",
        "semantic_canary_jsonl": str(semantic_canary_jsonl) if semantic_canary_jsonl else "",
        "semantic_contrast_jsonl": str(semantic_contrast_jsonl) if semantic_contrast_jsonl else "",
        "eval_dev_jsonl": str(eval_dev_jsonl) if eval_dev_jsonl else "",
        "eval_shadow_reviewed_jsonl": str(eval_shadow_reviewed_jsonl) if eval_shadow_reviewed_jsonl else "",
        "contract_probe_jsonl": str(contract_probe_jsonl) if contract_probe_jsonl else "",
        "contract_probe_requested_count": contract_probe_count if contract_probe_jsonl else 0,
        "train_sample_requested_count": train_sample_count if train_jsonl else 0,
        "target_contract": target_contract,
        "output_start_contract": output_prefix,
        "value_decoder_policy": value_decoder_policy,
        "failure_taxonomy_version": FAILURE_TAXONOMY_VERSION,
        **canary_scored,
        **train_scored,
        **contract_probe_scored,
        **semantic_canary_scored,
        **semantic_train_scored,
        **eval_dev_scored,
        **eval_shadow_scored,
        "contract_probe_field_failure_counts": contract_probe_scored["contract_probe_field_failure_counts"],
        "train_to_canary_contract_gap": (
            train_scored["train_sample_contract_validity_rate"] - canary_scored["canary_contract_validity_rate"]
        ),
        "canary_to_evidence_contract_gap": None,
        "records": canary_scored["canary_records"],
    }
    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True), encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--canary-jsonl", required=True)
    parser.add_argument("--train-jsonl")
    parser.add_argument("--semantic-canary-jsonl")
    parser.add_argument("--semantic-contrast-jsonl")
    parser.add_argument("--eval-dev-jsonl")
    parser.add_argument("--eval-shadow-reviewed-jsonl")
    parser.add_argument("--contract-probe-jsonl")
    parser.add_argument("--contract-probe-count", type=int, default=0)
    parser.add_argument("--train-sample-count", type=int, default=120)
    parser.add_argument("--out", required=True)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--max-new-tokens", type=int)
    args = parser.parse_args(argv)

    result = run_canary_diagnostics(
        checkpoint=args.checkpoint,
        canary_jsonl=args.canary_jsonl,
        train_jsonl=args.train_jsonl,
        semantic_canary_jsonl=args.semantic_canary_jsonl,
        semantic_contrast_jsonl=args.semantic_contrast_jsonl,
        eval_dev_jsonl=args.eval_dev_jsonl,
        eval_shadow_reviewed_jsonl=args.eval_shadow_reviewed_jsonl,
        contract_probe_jsonl=args.contract_probe_jsonl,
        contract_probe_count=args.contract_probe_count,
        train_sample_count=args.train_sample_count,
        out=args.out,
        device_arg=args.device,
        max_new_tokens=args.max_new_tokens,
    )
    print(json.dumps({
        "canary_row_count": result["canary_row_count"],
        "canary_contract_validity_rate": result["canary_contract_validity_rate"],
        "canary_json_validity_rate": result["canary_json_validity_rate"],
        "canary_schema_validity_rate": result["canary_schema_validity_rate"],
        "canary_rendered_schema_validity_rate": result["canary_rendered_schema_validity_rate"],
        "canary_exact_target_match_rate": result["canary_exact_target_match_rate"],
        "canary_valid_but_wrong_tuple_rate": result["canary_valid_but_wrong_tuple_rate"],
        "train_sample_row_count": result["train_sample_row_count"],
        "train_sample_contract_validity_rate": result["train_sample_contract_validity_rate"],
        "train_sample_json_validity_rate": result["train_sample_json_validity_rate"],
        "train_sample_schema_validity_rate": result["train_sample_schema_validity_rate"],
        "train_sample_rendered_schema_validity_rate": result["train_sample_rendered_schema_validity_rate"],
        "train_sample_exact_target_match_rate": result["train_sample_exact_target_match_rate"],
        "train_sample_valid_but_wrong_tuple_rate": result["train_sample_valid_but_wrong_tuple_rate"],
        "contract_probe_row_count": result["contract_probe_row_count"],
        "contract_probe_contract_validity_rate": result["contract_probe_contract_validity_rate"],
        "contract_probe_rendered_schema_validity_rate": result["contract_probe_rendered_schema_validity_rate"],
        "contract_probe_exact_target_match_rate": result["contract_probe_exact_target_match_rate"],
        "contract_probe_field_name_sequence_accuracy": result["contract_probe_field_name_sequence_accuracy"],
        "contract_probe_requested_surface_transition_accuracy": result["contract_probe_requested_surface_transition_accuracy"],
        "contract_probe_invalid_field_name_counts": result["contract_probe_invalid_field_name_counts"],
        "semantic_canary_row_count": result["semantic_canary_row_count"],
        "semantic_canary_contract_validity_rate": result["semantic_canary_contract_validity_rate"],
        "semantic_canary_rendered_schema_validity_rate": result["semantic_canary_rendered_schema_validity_rate"],
        "semantic_canary_exact_target_match_rate": result["semantic_canary_exact_target_match_rate"],
        "train_to_canary_contract_gap": result["train_to_canary_contract_gap"],
        "out": args.out,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
