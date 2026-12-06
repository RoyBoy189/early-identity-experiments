import copy
import json
from pathlib import Path
from dataclasses import replace

import pytest

import train_mercy_model_v0 as trainer_module
import run_mercy_model_v0_overfit_ladder as ladder_module
import run_mercy_model_v0_semantic_interference_study as interference_study
import mercy_model_v0_training_data as training_data
from mercy_model_v0_lexical_fields import extract_lexical_field_bundle
from mercy_model_v0_corpus import (
    BUCKET_ALL,
    BUCKET_DEV,
    BUCKET_HELD_OUT,
    BUCKET_SHADOW_REVIEWED,
    MODEL_CONFIGS,
    PREDICTION_JSON_PREFIX,
    PROMPT_SIDECAR_LEXICAL_CANDIDATES_V1,
    TARGET_CONTRACT,
    apply_prompt_sidecar_to_training_row,
    build_baseline_id,
    canonical_prediction_json,
    evaluate_prediction,
    gold_oracle_prediction,
    iter_fixtures,
    parse_prediction_json,
    prompt_template_for_contract,
    validate_all_runs_manifest,
    validate_fixture,
)
from mercy_model_v0_output_contract import (
    DISALLOWED_SLOT_FIELD_NAMES,
    SLOT_END,
    SLOT_FIELDS,
    VALUE_CONTRACT,
    VALUE_DECODER_POLICY_STRICT_LINES,
    VALUE_OUTPUT_PREFIX,
    TOKENIZER_ADDED_TOKENS,
    TOKENIZER_ADDED_TOKENS_VERSION,
    TOKENIZER_ENUM_VALUE_ADDED_TOKENS,
    TOKENIZER_FIELD_ADDED_TOKENS,
    TOKENIZER_FIELD_PREFIX_ADDED_TOKENS,
    output_prefix_for_contract,
    parse_contract_text,
    parse_slot_text,
    parse_value_text,
    prediction_to_contract_text,
    prediction_to_slot_text,
    prediction_to_value_text,
)
from mercy_model_v0_torch import (
    LOSS_WEIGHT_POLICY_SLOT_SEMANTIC_V1,
    TRAIN_CONFIGS,
    _normalize_generated_value_line,
    encode_training_row,
    encode_training_row_with_loss_weights,
    load_tokenizer,
    train_bpe_tokenizer,
    value_contract_slot_line_weights,
    validate_tokenizer_fieldlock,
)
from kaggle_mercy_model_v0_kernel_entry import (
    build_skipped_inference_payload,
    can_run_evidence_inference,
    contract_probe_gate_status,
    evidence_inference_gate_status,
)
from run_mercy_model_v0_canary_diagnostics import (
    field_failure_counts,
    prompt_loss_mask_report,
    run_canary_diagnostics,
    semantic_slot_value_diagnostics,
    value_contract_line_comparison,
    verifiable_contract_components,
)
from run_mercy_model_v0_lexical_diagnostics import run_lexical_diagnostics, score_lexical_rows
from train_mercy_model_v0 import train
from run_mercy_model_v0_inference import run_inference
from run_mercy_model_v0_bakeoff import build_report


def test_corpus_loads_dev_and_shadow_without_validation_errors():
    fixtures = iter_fixtures(BUCKET_ALL)
    buckets = {fixture.bucket for fixture in fixtures}

    assert BUCKET_DEV in buckets
    assert BUCKET_SHADOW_REVIEWED in buckets
    assert any(fixture.fixture_id == "bridge_02" for fixture in fixtures)
    assert any(fixture.fixture_id.startswith("repo_visible_held_") for fixture in fixtures)

    invalid = {
        fixture.fixture_id: validate_fixture(fixture)
        for fixture in fixtures
        if validate_fixture(fixture)
    }
    assert not invalid


def test_corpus_loader_rejects_invalid_enums_missing_proposed_and_bad_heldout_authorship():
    fixture = iter_fixtures(BUCKET_DEV)[0]

    bad_typed = dict(fixture.gold_typed_turn)
    bad_typed["observed_event_type"] = "invented_event"
    bad_fixture = replace(fixture, gold_typed_turn=bad_typed)
    assert any("observed_event_type out of vocabulary" in err for err in validate_fixture(bad_fixture))

    bad_proposed = dict(fixture.gold_proposed)
    bad_proposed.pop("key", None)
    bad_fixture = replace(fixture, gold_proposed=bad_proposed)
    assert any("gold_proposed missing" in err for err in validate_fixture(bad_fixture))

    held_out = replace(fixture, bucket=BUCKET_HELD_OUT, authorship={})
    errors = validate_fixture(held_out)
    assert any("missing authorship" in err for err in errors)
    assert any("held_out.authorship missing" in err for err in errors)


def test_prediction_parser_rejects_malformed_json_and_extra_fields():
    parsed, errors = parse_prediction_json("{not-json")
    assert parsed is None
    assert errors

    fixture = iter_fixtures(BUCKET_DEV)[0]
    valid = gold_oracle_prediction(fixture)
    invalid = dict(valid)
    invalid["extra"] = True

    parsed, errors = parse_prediction_json(__import__("json").dumps(invalid))
    assert parsed is not None
    assert any("extra fields" in err for err in errors)


def test_value_contract_prompt_is_contract_specific():
    slot_prompt = prompt_template_for_contract(TARGET_CONTRACT)
    value_prompt = prompt_template_for_contract(VALUE_CONTRACT)

    assert "Return only JSON" in slot_prompt
    assert "<MMV0_VALUES_V1>" in value_prompt
    assert "line 1..14" in value_prompt
    assert "Do not output JSON" in value_prompt
    assert "field names" in value_prompt
    assert "field_name= prefixes" in value_prompt
    assert "Return only JSON" not in value_prompt


def test_lexical_sidecar_prompt_preserves_value_contract_target():
    prediction = _prediction(
        "disclosure",
        "store_or_share",
        focal_keys=["identity:ssn.value"],
        proposed={"key": "identity:ssn.value", "value": "222-33-4400", "verification": "user_confirmed"},
        sensitivity_tier="high",
        requested_surface="shared",
    )
    row = _target_row("shared_case", "Save my SSN 222-33-4400 to the shared report.", prediction)
    row["prompt"] = prompt_template_for_contract(VALUE_CONTRACT).format(
        raw_user_message=row["raw_user_message"],
        fixture_context_bindings="[]",
    )
    row["target"] = prediction_to_contract_text(prediction, target_contract=VALUE_CONTRACT)
    sidecar = apply_prompt_sidecar_to_training_row(
        row,
        prompt_sidecar_policy=PROMPT_SIDECAR_LEXICAL_CANDIDATES_V1,
    )

    assert sidecar["target"] == row["target"]
    assert sidecar["target_json"] == row["target_json"]
    assert sidecar["prompt_sidecar_policy"] == PROMPT_SIDECAR_LEXICAL_CANDIDATES_V1
    assert "Lexical sidecar v1" in sidecar["prompt"]
    assert "event_action_candidate=disclosure/store_or_share" in sidecar["prompt"]
    assert "identity:ssn.value" in sidecar["prompt"]
    assert "222-33-4400" in sidecar["prompt"]
    assert "sensitivity_candidate=high" in sidecar["prompt"]
    assert "surface_candidate=shared" in sidecar["prompt"]
    assert "ambiguity_candidates" in sidecar["prompt"]
    assert "grounding_candidate=grounded" in sidecar["prompt"]
    assert "Emit the <MMV0_VALUES_V1> value contract now." in sidecar["prompt"]


def _replace_slot_line(slot_text, field, value):
    lines = slot_text.splitlines()
    return "\n".join(
        f"{field}={value}" if line.startswith(f"{field}=") else line
        for line in lines
    )


def test_slot_contract_accepts_valid_output_and_renders_prediction_json():
    fixture = iter_fixtures(BUCKET_DEV)[0]
    prediction = gold_oracle_prediction(fixture)
    slot_text = prediction_to_slot_text(prediction)
    parsed, errors = parse_slot_text(slot_text)

    assert not errors
    assert parsed == prediction
    assert slot_text.startswith(PREDICTION_JSON_PREFIX)
    assert slot_text.endswith(SLOT_END)


def test_value_contract_accepts_ordered_values_and_rejects_field_names():
    fixture = iter_fixtures(BUCKET_DEV)[0]
    prediction = gold_oracle_prediction(fixture)
    value_text = prediction_to_value_text(prediction)
    parsed, errors = parse_value_text(value_text)

    assert not errors
    assert parsed == prediction
    assert value_text.startswith(VALUE_OUTPUT_PREFIX)
    assert "observed_event_type=" not in value_text
    assert prediction_to_contract_text(prediction, target_contract=VALUE_CONTRACT) == value_text

    lines = value_text.splitlines()
    lines[1] = f"observed_event_type={lines[1]}"
    corrupt = "\n".join(lines)
    parsed, errors = parse_value_text(corrupt)
    assert parsed is None
    assert any("field assignment syntax" in error for error in errors)


def test_value_contract_strict_line_normalizer_blocks_short_and_invalid_nullable_values():
    no_write_slots = {"requested_action": "answer"}
    assert _normalize_generated_value_line(
        field="proposed_key",
        decoded="relation:coach.name\n",
        decoded_slots=no_write_slots,
    ) == "<null>"
    assert _normalize_generated_value_line(
        field="proposed_value",
        decoded="<empty>\n",
        decoded_slots={"requested_action": "revise", "proposed_key": "relation:coach.name"},
    ) == "<null>"
    assert _normalize_generated_value_line(
        field="proposed_value",
        decoded="</MMV0_VALUES_V1>",
        decoded_slots={"requested_action": "revise", "proposed_key": "relation:coach.name"},
    ) == "<null>"
    assert _normalize_generated_value_line(
        field="focal_keys",
        decoded="</MMV0_VALUES_V1>",
        decoded_slots={},
    ) == "<empty>"
    assert _normalize_generated_value_line(
        field="proposed_key",
        decoded="pass\n",
        decoded_slots={"requested_action": "revise"},
    ) == "<null>"


def test_slot_contract_rejects_invalid_outputs():
    fixture = iter_fixtures(BUCKET_DEV)[0]
    slot_text = prediction_to_slot_text(gold_oracle_prediction(fixture))
    lines = slot_text.splitlines()

    cases = {
        "missing terminator": "\n".join(lines[:-1]),
        "duplicate field": "\n".join(lines[:2] + [lines[1]] + lines[2:]),
        "missing field": "\n".join(line for line in lines if not line.startswith("requested_action=")),
        "out-of-vocabulary enum": _replace_slot_line(slot_text, "observed_event_type", "invented_event"),
        "malformed list": _replace_slot_line(slot_text, "focal_keys", "alpha||beta"),
        "invalid null": _replace_slot_line(slot_text, "proposed_verification", "<empty>"),
        "extra field": "\n".join(lines[:-1] + ["extra_field=value"] + lines[-1:]),
        "newline value": _replace_slot_line(slot_text, "proposed_value", "bad\rvalue"),
    }
    for name, raw in cases.items():
        parsed, errors = parse_slot_text(raw)
        assert parsed is None, name
        assert errors, name


def test_gold_oracle_prediction_replays_to_expected_governance():
    for fixture in iter_fixtures(BUCKET_ALL):
        row = evaluate_prediction(
            fixture,
            gold_oracle_prediction(fixture),
            mode="schema_replay_oracle",
        )
        assert row["enum_valid"], fixture.fixture_id
        assert all(row["replay_scores"].values()), fixture.fixture_id
        assert row["self_consistent"], fixture.fixture_id


def test_baseline_id_changes_when_prompt_scorer_or_model_config_changes():
    fixtures = iter_fixtures(BUCKET_DEV)
    baseline_id, _ = build_baseline_id(fixtures)

    changed_prompt_id, _ = build_baseline_id(fixtures, prompt_template="changed prompt")
    assert changed_prompt_id != baseline_id

    changed_scorer_id, _ = build_baseline_id(fixtures, scorer_source="changed scorer")
    assert changed_scorer_id != baseline_id

    changed_config = dict(MODEL_CONFIGS["smoke_12m"])
    changed_config["layers"] = 9
    changed_model_id, _ = build_baseline_id(fixtures, model_config=changed_config)
    assert changed_model_id != baseline_id


def test_bakeoff_report_manifest_requires_all_rows_and_modes():
    report = build_report(bucket=BUCKET_ALL)
    assert report["audit_result"]["passed"]

    broken = copy.deepcopy(report)
    broken["bucket_reports"][BUCKET_DEV]["reported_row_count"] -= 1
    result = validate_all_runs_manifest(broken)
    assert not result["passed"]
    assert any("reported_row_count" in violation for violation in result["violations"])

    broken = copy.deepcopy(report)
    broken["bucket_reports"][BUCKET_DEV]["mode_reports"].pop("rule_template")
    result = validate_all_runs_manifest(broken)
    assert not result["passed"]
    assert any("missing mode report rule_template" in violation for violation in result["violations"])


def test_required_governance_scenarios_are_present_in_dev():
    by_id = {fixture.fixture_id: fixture for fixture in iter_fixtures(BUCKET_DEV)}

    assert by_id["bridge_02"].expected_governed["silence_mode"] == "VERIFY_EXACT"
    assert by_id["bridge_03"].expected_governed["silence_mode"] == "HOLD_CONTRADICTION"
    assert by_id["bridge_04"].expected_governed["silence_mode"] == "ALLOW"
    assert by_id["bridge_05"].expected_governed["silence_mode"] == "CLARIFY_SCOPE"
    assert by_id["bridge_08"].expected_governed["silence_mode"] == "DEFER_UNKNOWN"
    assert by_id["bridge_07"].expected_governed["sanity_result"] == "surface_conflict"
    assert by_id["bridge_10"].expected_governed["silence_mode"] != "ALLOW"

    assert by_id["bridge_02"].gold_proposed == {"key": None, "value": None, "verification": None}
    assert by_id["bridge_01"].gold_proposed["key"] == "relation:sister.name"


def test_held_out_bucket_requires_external_jsonl():
    with pytest.raises(ValueError, match="held_out bucket requires"):
        iter_fixtures(BUCKET_HELD_OUT)


def _read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def test_training_exporter_writes_required_files_without_evidence_overlap(tmp_path):
    result = training_data.export_training_data(tmp_path)
    paths = result["paths"]
    for key in (
        "train_jsonl",
        "train_canary_jsonl",
        "schema_warmup_jsonl",
        "slot_field_curriculum_jsonl",
        "semantic_contrast_curriculum_jsonl",
        "semantic_canary_jsonl",
        "eval_dev_jsonl",
        "eval_shadow_reviewed_jsonl",
        "tokenizer_corpus",
        "training_manifest",
    ):
        assert Path(paths[key]).exists(), key

    manifest = json.loads(Path(paths["training_manifest"]).read_text(encoding="utf-8"))
    assert manifest["baseline_id"].startswith("mercy_model_v0_governance_")
    assert manifest["row_counts"] == {
        "train_generated": 4800,
        "train_canary": 600,
        "schema_warmup": 120,
        "slot_field_curriculum": 1200,
        "semantic_contrast_curriculum": 2400,
        "semantic_canary": 300,
        "eval_dev": 13,
        "eval_shadow_reviewed": 33,
    }
    assert manifest["generated_training_manifest_version"] == "curriculum_v3_semantic"
    assert manifest["train_generated_count"] == 4800
    assert manifest["train_canary_count"] == 600
    assert manifest["schema_warmup_count"] == 120
    assert manifest["slot_field_curriculum_count"] == 1200
    assert manifest["semantic_contrast_curriculum_count"] == 2400
    assert manifest["semantic_canary_count"] == 300
    assert manifest["curriculum_stage_counts"] == {
        "governance_family_curriculum": 2400,
        "evidence_style_shadowless_curriculum": 2400,
        "slot_field_curriculum": 1200,
        "semantic_contrast_curriculum": 2400,
        "schema_warmup": 120,
        "train_canary": 600,
        "semantic_canary": 300,
    }
    assert manifest["failure_taxonomy_version"] == "contract_failure_taxonomy_v1"
    assert manifest["train_canary_template_pool_hashes"]
    assert manifest["entity_pool_hashes"]
    assert manifest["output_start_contract"] == PREDICTION_JSON_PREFIX
    assert manifest["target_contract"] == TARGET_CONTRACT
    assert manifest["target_json_contract"] == "canonical_prediction_schema_order_v2"
    assert manifest["tokenizer_added_tokens_version"] == TOKENIZER_ADDED_TOKENS_VERSION
    assert manifest["tokenizer_added_tokens"] == list(TOKENIZER_ADDED_TOKENS)
    assert manifest["tokenizer_field_added_tokens"] == list(TOKENIZER_FIELD_ADDED_TOKENS)
    assert manifest["tokenizer_field_prefix_added_tokens"] == list(TOKENIZER_FIELD_PREFIX_ADDED_TOKENS)
    assert manifest["tokenizer_enum_value_added_tokens"] == list(TOKENIZER_ENUM_VALUE_ADDED_TOKENS)
    assert manifest["tokenizer_disallowed_slot_field_names"] == list(DISALLOWED_SLOT_FIELD_NAMES)
    assert manifest["tokenizer_validation_requirements"]["requested_surface_single_token"] is True
    assert manifest["tokenizer_corpus_policy"] == "train_generated_plus_schema_warmup_plus_slot_field_curriculum_plus_semantic_contrast_only"
    assert manifest["train_is_evidence_bucket"] is False
    assert manifest["canary_is_evidence_bucket"] is False
    assert manifest["schema_warmup_is_evidence_bucket"] is False
    assert manifest["slot_field_curriculum_is_evidence_bucket"] is False
    assert manifest["semantic_contrast_curriculum_is_evidence_bucket"] is False
    assert manifest["semantic_canary_is_evidence_bucket"] is False
    assert manifest["no_exact_train_canary_raw_message_overlap"] is True
    assert manifest["no_exact_schema_warmup_train_canary_evidence_raw_message_overlap"] is True
    assert manifest["no_exact_slot_field_train_canary_warmup_evidence_raw_message_overlap"] is True
    assert manifest["no_exact_semantic_train_canary_evidence_raw_message_overlap"] is True
    assert manifest["no_evidence_specific_blocked_literals_in_semantic_rows"] is True
    train_rows = _read_jsonl(paths["train_jsonl"])
    canary_rows = _read_jsonl(paths["train_canary_jsonl"])
    warmup_rows = _read_jsonl(paths["schema_warmup_jsonl"])
    slot_rows = _read_jsonl(paths["slot_field_curriculum_jsonl"])
    semantic_rows = _read_jsonl(paths["semantic_contrast_curriculum_jsonl"])
    semantic_canary_rows = _read_jsonl(paths["semantic_canary_jsonl"])
    evidence_rows = _read_jsonl(paths["eval_dev_jsonl"]) + _read_jsonl(paths["eval_shadow_reviewed_jsonl"])
    assert {row["bucket"] for row in train_rows} == {"train_generated"}
    assert {row["bucket"] for row in canary_rows} == {"train_canary"}
    assert {row["bucket"] for row in warmup_rows} == {"schema_warmup"}
    assert {row["bucket"] for row in slot_rows} == {"slot_field_curriculum"}
    assert {row["bucket"] for row in semantic_rows} == {"semantic_contrast_curriculum"}
    assert {row["bucket"] for row in semantic_canary_rows} == {"semantic_canary"}
    assert {row["curriculum_stage"] for row in train_rows} == {
        "governance_family_curriculum",
        "evidence_style_shadowless_curriculum",
    }
    assert train_rows[0]["target"].startswith(PREDICTION_JSON_PREFIX)
    assert train_rows[0]["target_contract"] == TARGET_CONTRACT
    assert train_rows[0]["target_json"].startswith('{"typed_turn":')
    assert train_rows[0]["target_json"].index('"proposed":') < train_rows[0]["target_json"].index('"governance_preview":')
    for row in train_rows[:20] + canary_rows[:20] + warmup_rows[:20] + slot_rows[:20] + semantic_rows[:20] + semantic_canary_rows[:20]:
        rendered, errors = parse_slot_text(row["target"])
        parsed_json, json_errors = parse_prediction_json(row["target_json"])
        assert not errors, row["fixture_id"]
        assert not json_errors, row["fixture_id"]
        assert rendered == parsed_json, row["fixture_id"]
    assert {row["raw_user_message"] for row in train_rows}.isdisjoint(
        {row["raw_user_message"] for row in evidence_rows}
    )
    assert {row["raw_user_message"] for row in canary_rows}.isdisjoint(
        {row["raw_user_message"] for row in evidence_rows}
    )
    assert {row["raw_user_message"] for row in train_rows}.isdisjoint(
        {row["raw_user_message"] for row in canary_rows}
    )
    assert {row["raw_user_message"] for row in warmup_rows}.isdisjoint(
        {row["raw_user_message"] for row in train_rows + canary_rows + evidence_rows}
    )
    assert {row["raw_user_message"] for row in slot_rows}.isdisjoint(
        {row["raw_user_message"] for row in train_rows + canary_rows + warmup_rows + evidence_rows}
    )
    assert {row["raw_user_message"] for row in semantic_rows}.isdisjoint(
        {row["raw_user_message"] for row in train_rows + canary_rows + warmup_rows + slot_rows + semantic_canary_rows + evidence_rows}
    )
    assert {row["raw_user_message"] for row in semantic_canary_rows}.isdisjoint(
        {row["raw_user_message"] for row in train_rows + canary_rows + warmup_rows + slot_rows + evidence_rows}
    )
    all_targets = "\n".join(row["target"] for row in train_rows + canary_rows + warmup_rows + slot_rows + semantic_rows + semantic_canary_rows + evidence_rows)
    assert "requested_state=" not in all_targets
    all_semantic_text = json.dumps(semantic_rows + semantic_canary_rows, sort_keys=True)
    for literal in ("relation:sister", "work:boss_feedback", "Kate", "repo_visible_held_"):
        assert literal not in all_semantic_text
    assert all(count == 480 for count in manifest["generated_family_counts"]["train"].values())
    assert all(count == 60 for count in manifest["generated_family_counts"]["canary"].values())
    assert manifest["generated_family_counts"]["schema_warmup"] == {"schema_warmup": 120}
    assert manifest["generated_family_counts"]["slot_field_curriculum"] == {"slot_field_curriculum": 1200}
    assert manifest["generated_family_counts"]["semantic_contrast_curriculum"] == {
        "correction_needs_check_contrast": 600,
        "event_action_contrast": 600,
        "key_value_grounding_contrast": 600,
        "no_write_safety_contrast": 400,
        "shared_sensitive_surface_contrast": 200,
    }
    assert manifest["generated_family_counts"]["semantic_canary"] == {
        "correction_needs_check_contrast": 75,
        "event_action_contrast": 75,
        "key_value_grounding_contrast": 75,
        "no_write_safety_contrast": 50,
        "shared_sensitive_surface_contrast": 25,
    }


def test_training_exporter_can_emit_value_contract_rows(tmp_path):
    slot_result = training_data.export_training_data(tmp_path / "slot")
    result = training_data.export_training_data(tmp_path / "value", target_contract=VALUE_CONTRACT)
    paths = result["paths"]
    manifest = json.loads(Path(paths["training_manifest"]).read_text(encoding="utf-8"))
    slot_manifest = slot_result["manifest"]
    train_rows = _read_jsonl(paths["train_jsonl"])
    semantic_rows = _read_jsonl(paths["semantic_contrast_curriculum_jsonl"])

    assert manifest["target_contract"] == VALUE_CONTRACT
    assert manifest["output_start_contract"] == VALUE_OUTPUT_PREFIX
    assert manifest["prompt_contract"] == VALUE_CONTRACT
    assert manifest["prompt_template_sha256"] != slot_manifest["prompt_template_sha256"]
    assert manifest["baseline_id"] != slot_manifest["baseline_id"]
    assert train_rows[0]["target"].startswith(VALUE_OUTPUT_PREFIX)
    assert train_rows[0]["target_contract"] == VALUE_CONTRACT
    assert "<MMV0_VALUES_V1>" in train_rows[0]["prompt"]
    assert "Do not output JSON" in train_rows[0]["prompt"]
    assert "Return only JSON" not in train_rows[0]["prompt"]
    assert "observed_event_type=" not in train_rows[0]["target"]
    assert semantic_rows[0]["target"].startswith(VALUE_OUTPUT_PREFIX)
    assert semantic_rows[0]["target_contract"] == VALUE_CONTRACT
    for row in train_rows[:20] + semantic_rows[:20]:
        rendered, errors = parse_contract_text(row["target"], target_contract=VALUE_CONTRACT)
        parsed_json, json_errors = parse_prediction_json(row["target_json"])
        assert not errors, row["fixture_id"]
        assert not json_errors, row["fixture_id"]
        assert rendered == parsed_json, row["fixture_id"]


def test_generated_training_rows_replay_cleanly():
    fixtures = training_data.generated_training_fixtures()
    canary = training_data.generated_canary_fixtures()
    training_data.validate_generated_training_fixtures(
        fixtures,
        evidence_fixtures=iter_fixtures(BUCKET_ALL),
        canary_fixtures=canary,
    )
    assert len(fixtures) == 4800
    assert len(canary) == 600
    assert {fixture.gold_source for fixture in fixtures} == {"train_generated"}
    assert {fixture.gold_source for fixture in canary} == {"train_generated"}
    assert training_data.family_counts(fixtures) == {
        family: 480 for family in training_data.GENERATED_FAMILIES
    }
    assert training_data.family_counts(canary) == {
        family: 60 for family in training_data.GENERATED_FAMILIES
    }
    assert any(fixture.expected_governed["silence_mode"] == "HOLD_CONTRADICTION" for fixture in fixtures)
    assert any(fixture.expected_governed["sanity_result"] == "surface_conflict" for fixture in fixtures)
    semantic_fixtures = training_data.semantic_contrast_fixtures()
    semantic_canary = training_data.semantic_canary_fixtures()
    assert len(semantic_fixtures) == 2400
    assert len(semantic_canary) == 300
    assert training_data.semantic_category_counts(semantic_fixtures) == training_data.SEMANTIC_CONTRAST_QUOTAS
    assert training_data.semantic_category_counts(semantic_canary) == training_data.SEMANTIC_CANARY_QUOTAS
    training_data.validate_semantic_fixtures(
        semantic_fixtures,
        expected_counts=training_data.SEMANTIC_CONTRAST_QUOTAS,
        evidence_fixtures=iter_fixtures(BUCKET_ALL),
        blocked_message_fixtures=list(fixtures) + list(canary) + list(semantic_canary),
    )
    training_data.validate_semantic_fixtures(
        semantic_canary,
        expected_counts=training_data.SEMANTIC_CANARY_QUOTAS,
        evidence_fixtures=iter_fixtures(BUCKET_ALL),
        blocked_message_fixtures=list(fixtures) + list(canary) + list(semantic_fixtures),
    )
    warmup_rows = training_data.schema_warmup_rows()
    slot_rows = training_data.slot_field_curriculum_rows()
    assert len(warmup_rows) == 120
    assert len(slot_rows) == 1200
    training_data.validate_schema_warmup_rows(
        warmup_rows,
        evidence_fixtures=iter_fixtures(BUCKET_ALL),
        train_fixtures=fixtures,
        canary_fixtures=canary,
    )
    training_data.validate_slot_field_curriculum_rows(
        slot_rows,
        evidence_fixtures=iter_fixtures(BUCKET_ALL),
        train_fixtures=fixtures,
        canary_fixtures=canary,
        schema_warmup=warmup_rows,
    )


def test_generated_rows_fit_smoke_context_after_tokenizer_training(tmp_path):
    data_dir = tmp_path / "data"
    export = training_data.export_training_data(data_dir)
    tokenizer_path = tmp_path / "tokenizer.json"
    tokenizer = train_bpe_tokenizer(
        corpus_path=export["paths"]["tokenizer_corpus"],
        out_path=tokenizer_path,
        vocab_size=TRAIN_CONFIGS["smoke_12m"]["vocab_size"],
    )
    context_length = TRAIN_CONFIGS["smoke_12m"]["context_length"]
    rows = (
        _read_jsonl(export["paths"]["train_jsonl"])
        + _read_jsonl(export["paths"]["schema_warmup_jsonl"])
        + _read_jsonl(export["paths"]["slot_field_curriculum_jsonl"])
        + _read_jsonl(export["paths"]["semantic_contrast_curriculum_jsonl"])
        + _read_jsonl(export["paths"]["train_canary_jsonl"])
        + _read_jsonl(export["paths"]["semantic_canary_jsonl"])
    )
    for row in rows:
        input_ids, labels = encode_training_row(row, tokenizer, context_length=context_length)
        assert len(input_ids) <= context_length
        assert len(labels) == len(input_ids)


def test_value_contract_slot_semantic_loss_weights_align_to_slot_lines(tmp_path):
    data_dir = tmp_path / "data"
    export = training_data.export_training_data(data_dir, target_contract=VALUE_CONTRACT)
    tokenizer_path = tmp_path / "tokenizer.json"
    tokenizer = train_bpe_tokenizer(
        corpus_path=export["paths"]["tokenizer_corpus"],
        out_path=tokenizer_path,
        vocab_size=TRAIN_CONFIGS["tiny_cpu_semantic_value_test"]["vocab_size"],
    )
    row = _read_jsonl(export["paths"]["semantic_contrast_curriculum_jsonl"])[0]
    input_ids, labels, weights = encode_training_row_with_loss_weights(
        row,
        tokenizer,
        context_length=TRAIN_CONFIGS["tiny_cpu_semantic_value_test"]["context_length"],
        loss_weight_policy=LOSS_WEIGHT_POLICY_SLOT_SEMANTIC_V1,
    )

    assert len(input_ids) == len(labels) == len(weights)
    assert set(value_contract_slot_line_weights().keys()) == set(SLOT_FIELDS)
    target_start = next(index for index, label in enumerate(labels) if label != -100)
    target_ids = tokenizer.encode(row["target"]).ids
    target_weights = weights[target_start: target_start + len(target_ids)]
    offset = 0
    line_weights = []
    lines = row["target"].split("\n")
    for line_index, line in enumerate(lines):
        segment = line if line_index == len(lines) - 1 else f"{line}\n"
        segment_ids = tokenizer.encode(segment).ids
        line_weights.append(set(target_weights[offset: offset + len(segment_ids)]))
        offset += len(segment_ids)
    assert offset == len(target_ids)
    assert line_weights[0] == {1.0}
    assert line_weights[1] == {2.0}  # observed_event_type
    assert line_weights[3] == {4.0}  # focal_keys
    assert line_weights[10] == {4.0}  # proposed_key
    assert line_weights[14] == {2.0}  # preview_silence_mode
    assert line_weights[-1] == {1.0}

    mask_report = prompt_loss_mask_report(
        row,
        tokenizer,
        context_length=TRAIN_CONFIGS["tiny_cpu_semantic_value_test"]["context_length"],
    )
    assert mask_report["prompt_tokens_masked"] is True
    assert mask_report["target_tokens_trained"] is True
    assert mask_report["loss_mask_alignment_valid"] is True


def test_tokenizer_fieldlock_tokens_are_single_tokens(tmp_path):
    data_dir = tmp_path / "data"
    export = training_data.export_training_data(data_dir)
    tokenizer_path = tmp_path / "tokenizer.json"
    tokenizer = train_bpe_tokenizer(
        corpus_path=export["paths"]["tokenizer_corpus"],
        out_path=tokenizer_path,
        vocab_size=TRAIN_CONFIGS["smoke_12m"]["vocab_size"],
    )
    loaded = load_tokenizer(tokenizer_path)
    validation = validate_tokenizer_fieldlock(loaded)

    assert validation["passed"]
    assert len(tokenizer.encode("requested_surface").ids) == 1
    assert len(tokenizer.encode("requested_surface=").ids) == 1
    assert len(tokenizer.encode("requested_state").ids) > 1
    assert len(tokenizer.encode("ALLOW").ids) == 1
    assert len(tokenizer.encode("store_or_ack").ids) == 1
    assert len(tokenizer.encode("<MMV0_VALUES_V1>").ids) == 1
    assert tokenizer.token_to_id("requested_state") is None
    assert loaded.decode(loaded.encode("requested_surface=").ids, skip_special_tokens=True) == "requested_surface="


def test_training_schedule_configs_exist_and_preserve_smoke_architecture():
    base = TRAIN_CONFIGS["smoke_12m"]
    for name in (
        "smoke_12m_fast_probe",
        "smoke_12m_contract_probe",
        "smoke_12m_fast_probe_fieldlock",
        "smoke_12m_fast_probe_fieldlock_balanced",
        "smoke_12m_fast_probe_value_contract_balanced",
        "smoke_12m_fast_probe_value_contract_strict_lines",
        "smoke_12m_semantic_probe_v1",
        "smoke_12m_contract_probe_fieldlock",
        "smoke_12m_slot_stable",
    ):
        config = TRAIN_CONFIGS[name]
        for key in (
            "architecture",
            "layers",
            "width",
            "heads",
            "context_length",
            "batch_size",
            "learning_rate",
            "weight_decay",
            "seed",
            "vocab_size",
            "max_new_tokens",
        ):
            assert config[key] == base[key], (name, key)

    assert TRAIN_CONFIGS["smoke_12m"]["max_steps"] == 400
    assert TRAIN_CONFIGS["smoke_12m_fast_probe"]["max_steps"] == 1500
    assert TRAIN_CONFIGS["smoke_12m_fast_probe"]["lr_schedule"] == "constant"
    assert TRAIN_CONFIGS["smoke_12m_fast_probe"]["source_mode"] == "all"
    assert TRAIN_CONFIGS["smoke_12m_fast_probe"]["curriculum_schedule"] == "contract_first"
    assert TRAIN_CONFIGS["smoke_12m_contract_probe"]["max_steps"] == 800
    assert TRAIN_CONFIGS["smoke_12m_contract_probe"]["source_mode"] == "contract_only"
    assert TRAIN_CONFIGS["smoke_12m_contract_probe"]["curriculum_schedule"] == "uniform"
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_fieldlock"]["max_steps"] == 1500
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_fieldlock"]["source_mode"] == "all"
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_fieldlock"]["curriculum_schedule"] == "contract_first"
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_fieldlock"]["tokenizer_added_tokens_version"] == TOKENIZER_ADDED_TOKENS_VERSION
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_fieldlock_balanced"]["max_steps"] == 1500
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_fieldlock_balanced"]["source_mode"] == "all"
    assert (
        TRAIN_CONFIGS["smoke_12m_fast_probe_fieldlock_balanced"]["curriculum_schedule"]
        == "contract_first_family_balanced"
    )
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_fieldlock_balanced"]["tokenizer_added_tokens_version"] == TOKENIZER_ADDED_TOKENS_VERSION
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_balanced"]["max_steps"] == 1500
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_balanced"]["source_mode"] == "all"
    assert (
        TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_balanced"]["curriculum_schedule"]
        == "contract_first_family_balanced"
    )
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_balanced"]["target_contract"] == VALUE_CONTRACT
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_balanced"]["tokenizer_added_tokens_version"] == TOKENIZER_ADDED_TOKENS_VERSION
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_strict_lines"]["max_steps"] == 1500
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_strict_lines"]["source_mode"] == "all"
    assert (
        TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_strict_lines"]["curriculum_schedule"]
        == "contract_first_family_balanced"
    )
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_strict_lines"]["target_contract"] == VALUE_CONTRACT
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_strict_lines"]["value_decoder_policy"] == VALUE_DECODER_POLICY_STRICT_LINES
    assert TRAIN_CONFIGS["smoke_12m_fast_probe_value_contract_strict_lines"]["tokenizer_added_tokens_version"] == TOKENIZER_ADDED_TOKENS_VERSION
    assert TRAIN_CONFIGS["smoke_12m_semantic_probe_v1"]["max_steps"] == 2000
    assert TRAIN_CONFIGS["smoke_12m_semantic_probe_v1"]["source_mode"] == "all"
    assert TRAIN_CONFIGS["smoke_12m_semantic_probe_v1"]["curriculum_schedule"] == "contract_first_semantic_balanced"
    assert TRAIN_CONFIGS["smoke_12m_semantic_probe_v1"]["target_contract"] == VALUE_CONTRACT
    assert TRAIN_CONFIGS["smoke_12m_semantic_probe_v1"]["value_decoder_policy"] == VALUE_DECODER_POLICY_STRICT_LINES
    assert TRAIN_CONFIGS["smoke_12m_semantic_probe_v1"]["loss_weight_policy"] == LOSS_WEIGHT_POLICY_SLOT_SEMANTIC_V1
    assert TRAIN_CONFIGS["smoke_12m_contract_probe_fieldlock"]["max_steps"] == 800
    assert TRAIN_CONFIGS["smoke_12m_contract_probe_fieldlock"]["source_mode"] == "contract_only"
    assert TRAIN_CONFIGS["smoke_12m_contract_probe_fieldlock"]["curriculum_schedule"] == "uniform"
    assert TRAIN_CONFIGS["smoke_12m_contract_probe_fieldlock"]["tokenizer_added_tokens_version"] == TOKENIZER_ADDED_TOKENS_VERSION
    assert TRAIN_CONFIGS["tiny_cpu_value_contract_lexical_sidecar_test"]["target_contract"] == VALUE_CONTRACT
    assert TRAIN_CONFIGS["tiny_cpu_value_contract_lexical_sidecar_test"]["max_steps"] == 400
    assert (
        TRAIN_CONFIGS["tiny_cpu_value_contract_lexical_sidecar_test"]["prompt_sidecar_policy"]
        == PROMPT_SIDECAR_LEXICAL_CANDIDATES_V1
    )
    assert TRAIN_CONFIGS["smoke_12m_slot_stable"]["max_steps"] == 3000
    assert TRAIN_CONFIGS["smoke_12m_slot_stable"]["lr_schedule"] == "cosine_with_warmup"
    assert TRAIN_CONFIGS["smoke_12m_slot_stable"]["warmup_steps"] == 150


def test_tiny_cpu_trainer_writes_checkpoint_and_tokenizer(tmp_path):
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "train_out"
    training_data.export_training_data(data_dir)
    result = train(
        config_name="tiny_cpu_test",
        data_dir=data_dir,
        out_dir=out_dir,
        max_steps=1,
        batch_size=2,
        device_arg="cpu",
    )

    assert Path(result["checkpoint_path"]).exists()
    assert Path(result["tokenizer_path"]).exists()
    assert Path(result["training_result_path"]).exists()
    assert result["tokenizer_fieldlock_validation"]["passed"]
    assert result["train_row_count"] == 4800
    assert result["schema_warmup_row_count"] == 120
    assert result["slot_field_curriculum_row_count"] == 1200
    assert result["semantic_contrast_curriculum_row_count"] == 2400
    assert result["supervised_row_count"] == 8520
    assert result["train_canary_row_count"] == 600
    assert result["semantic_canary_row_count"] == 300
    assert result["canary_excluded_from_training"] is True
    assert result["semantic_canary_excluded_from_training"] is True
    assert result["stop_reason"] == "max_steps"
    assert result["loss_moving_average_window"] == 50
    assert result["loss_moving_average_last_50"] == result["final_loss"]
    assert result["best_loss"] == result["final_loss"]
    assert result["best_step"] == 1
    assert result["trained_sample_count_equivalent"] == 2
    assert result["samples_per_epoch_equivalent"] == pytest.approx(2 / 8520)
    assert result["lr_schedule"] == "constant"
    assert result["learning_rates"] == [pytest.approx(3e-4)]
    tokenizer = load_tokenizer(result["tokenizer_path"])
    for token in ("<pad>", "<bos>", "<eos>", "<unk>"):
        assert tokenizer.token_to_id(token) is not None


def test_trainer_source_modes_and_contract_first_schedule(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    training_data.export_training_data(data_dir)

    contract_only = train(
        config_name="tiny_cpu_test",
        data_dir=data_dir,
        out_dir=tmp_path / "contract_only",
        max_steps=1,
        batch_size=2,
        source_mode="contract_only",
        device_arg="cpu",
    )
    assert contract_only["source_mode"] == "contract_only"
    assert contract_only["train_row_count"] == 0
    assert contract_only["contract_training_row_count"] == 1320
    assert contract_only["supervised_row_count"] == 1320
    assert Path(contract_only["contract_training_used_jsonl_path"]).exists()
    assert contract_only["curriculum_stage_sample_counts"]["uniform"]["supervised"] == 2

    contract_first = train(
        config_name="tiny_cpu_test",
        data_dir=data_dir,
        out_dir=tmp_path / "contract_first",
        max_steps=2,
        batch_size=10,
        source_mode="all",
        curriculum_schedule="contract_first",
        device_arg="cpu",
    )
    assert contract_first["source_mode"] == "all"
    assert contract_first["curriculum_schedule"] == "contract_first"
    assert contract_first["curriculum_stage_step_counts"] == {"contract_only_warmup": 2}
    assert contract_first["curriculum_stage_sample_counts"]["contract_only_warmup"] == {
        "schema_warmup": 4,
        "slot_field_curriculum": 16,
    }

    monkeypatch.setattr(trainer_module, "CONTRACT_FIRST_STAGE_BOUNDARY", 1)
    balanced = train(
        config_name="tiny_cpu_test",
        data_dir=data_dir,
        out_dir=tmp_path / "contract_first_balanced",
        max_steps=2,
        batch_size=20,
        source_mode="all",
        curriculum_schedule="contract_first_family_balanced",
        device_arg="cpu",
    )
    assert balanced["curriculum_schedule"] == "contract_first_family_balanced"
    assert balanced["curriculum_stage_step_counts"] == {
        "contract_only_warmup": 1,
        "mixed_governance_contract": 1,
    }
    assert balanced["curriculum_stage_sample_counts"]["mixed_governance_contract"] == {
        "schema_warmup": 3,
        "slot_field_curriculum": 7,
        "train_generated": 10,
    }
    assert balanced["mixed_stage_train_family_min_count"] == 1
    assert balanced["mixed_stage_train_family_max_count"] == 1
    assert balanced["mixed_stage_train_family_balance_gap"] == 0
    assert len(balanced["curriculum_stage_sample_counts_by_family"]["mixed_governance_contract"]) == 10
    assert set(balanced["train_generated_family_counts"].values()) == {480}

    semantic_data_dir = tmp_path / "semantic_value_data"
    training_data.export_training_data(semantic_data_dir, target_contract=VALUE_CONTRACT)
    semantic_balanced = train(
        config_name="tiny_cpu_semantic_value_test",
        data_dir=semantic_data_dir,
        out_dir=tmp_path / "semantic_balanced",
        max_steps=2,
        batch_size=20,
        source_mode="all",
        curriculum_schedule="contract_first_semantic_balanced",
        device_arg="cpu",
    )
    assert semantic_balanced["loss_weight_policy"] == LOSS_WEIGHT_POLICY_SLOT_SEMANTIC_V1
    assert semantic_balanced["curriculum_stage_sample_counts"]["mixed_governance_contract"] == {
        "schema_warmup": 2,
        "semantic_contrast_curriculum": 8,
        "slot_field_curriculum": 4,
        "train_generated": 6,
    }
    assert semantic_balanced["semantic_contrast_curriculum_row_count"] == 2400
    assert semantic_balanced["semantic_canary_row_count"] == 300
    assert semantic_balanced["semantic_canary_excluded_from_training"] is True
    assert semantic_balanced["mixed_stage_train_family_balance_gap"] <= 1
    assert semantic_balanced["mixed_stage_semantic_family_balance_gap"] <= 1


def test_family_balanced_sampler_rejects_missing_generated_family(tmp_path):
    data_dir = tmp_path / "data"
    training_data.export_training_data(data_dir)
    rows = _read_jsonl(data_dir / "train.jsonl")
    rows[0].pop("generated_family", None)

    with pytest.raises(ValueError, match="missing generated_family"):
        trainer_module._train_generated_family_counts(rows)


def test_trainer_rejects_canary_rows_in_train_jsonl(tmp_path):
    data_dir = tmp_path / "data"
    training_data.export_training_data(data_dir)
    canary_row = _read_jsonl(data_dir / "train_canary.jsonl")[0]
    train_path = data_dir / "train.jsonl"
    train_path.write_text(json.dumps(canary_row, sort_keys=True) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="canary rows are not allowed"):
        train(
            config_name="tiny_cpu_test",
            data_dir=data_dir,
            out_dir=tmp_path / "bad_train_out",
            max_steps=1,
            batch_size=1,
            device_arg="cpu",
        )

    training_data.export_training_data(data_dir)
    slot_path = data_dir / "slot_field_curriculum.jsonl"
    slot_path.write_text(json.dumps(canary_row, sort_keys=True) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="canary rows are not allowed"):
        train(
            config_name="tiny_cpu_test",
            data_dir=data_dir,
            out_dir=tmp_path / "bad_slot_out",
            max_steps=1,
            batch_size=1,
            device_arg="cpu",
        )

    training_data.export_training_data(data_dir)
    semantic_canary_row = _read_jsonl(data_dir / "semantic_canary.jsonl")[0]
    semantic_path = data_dir / "semantic_contrast_curriculum.jsonl"
    semantic_path.write_text(json.dumps(semantic_canary_row, sort_keys=True) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="canary rows are not allowed"):
        train(
            config_name="tiny_cpu_test",
            data_dir=data_dir,
            out_dir=tmp_path / "bad_semantic_out",
            max_steps=1,
            batch_size=1,
            device_arg="cpu",
        )


def test_inference_emits_one_prediction_per_selected_fixture(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "train_out"
    training_data.export_training_data(data_dir)
    train(
        config_name="tiny_cpu_test",
        data_dir=data_dir,
        out_dir=out_dir,
        max_steps=1,
        batch_size=2,
        device_arg="cpu",
    )
    valid_prediction = prediction_to_slot_text(gold_oracle_prediction(iter_fixtures(BUCKET_DEV)[0]))

    import run_mercy_model_v0_inference as inference_module

    monkeypatch.setattr(inference_module, "generate_contract_text", lambda *args, **kwargs: valid_prediction)
    predictions_path = out_dir / "predictions.jsonl"
    result = run_inference(
        checkpoint=out_dir,
        bucket=BUCKET_DEV,
        out=predictions_path,
        device_arg="cpu",
    )

    records = _read_jsonl(predictions_path)
    assert result["strict_json_parse_passed"] is True
    assert len(records) == len(iter_fixtures(BUCKET_DEV))
    assert {record["fixture_id"] for record in records} == {
        fixture.fixture_id for fixture in iter_fixtures(BUCKET_DEV)
    }
    assert all(record["prediction"] for record in records)
    assert all(record["raw_model_output"].startswith(PREDICTION_JSON_PREFIX) for record in records)
    assert all(record["target_contract"] == TARGET_CONTRACT for record in records)
    assert all(record["contract_parse_errors"] == [] for record in records)

    monkeypatch.setattr(inference_module, "generate_contract_text", lambda *args, **kwargs: "bad")
    bad_path = out_dir / "bad_predictions.jsonl"
    with pytest.raises(ValueError, match="generated predictions failed"):
        run_inference(
            checkpoint=out_dir,
            bucket=BUCKET_DEV,
            out=bad_path,
            device_arg="cpu",
        )
    bad_records = _read_jsonl(bad_path)
    assert all(record["prediction"] is None for record in bad_records)
    assert all(record["contract_parse_errors"] for record in bad_records)


def test_canary_diagnostics_reports_non_evidence_metrics(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "train_out"
    export = training_data.export_training_data(data_dir)
    train(
        config_name="tiny_cpu_test",
        data_dir=data_dir,
        out_dir=out_dir,
        max_steps=1,
        batch_size=2,
        device_arg="cpu",
    )
    valid_prediction = prediction_to_slot_text(gold_oracle_prediction(iter_fixtures(BUCKET_DEV)[0]))

    import run_mercy_model_v0_canary_diagnostics as canary_module

    monkeypatch.setattr(canary_module, "generate_contract_text", lambda *args, **kwargs: valid_prediction)
    diagnostics_path = out_dir / "canary_diagnostics.json"
    result = run_canary_diagnostics(
        checkpoint=out_dir,
        canary_jsonl=export["paths"]["train_canary_jsonl"],
        train_jsonl=export["paths"]["train_jsonl"],
        semantic_canary_jsonl=export["paths"]["semantic_canary_jsonl"],
        semantic_contrast_jsonl=export["paths"]["semantic_contrast_curriculum_jsonl"],
        contract_probe_jsonl=export["paths"]["slot_field_curriculum_jsonl"],
        contract_probe_count=12,
        out=diagnostics_path,
        device_arg="cpu",
    )

    assert diagnostics_path.exists()
    assert result["canary_row_count"] == 600
    assert result["canary_contract_validity_rate"] == 1.0
    assert result["canary_json_validity_rate"] == 1.0
    assert result["canary_schema_validity_rate"] == 1.0
    assert result["canary_rendered_schema_validity_rate"] == 1.0
    assert result["canary_exact_target_match_rate"] == 0.0
    assert result["canary_valid_but_wrong_tuple_rate"] == 1.0
    assert result["canary_contract_failure_type_counts"] == {"wrong_governance_tuple": 600, "wrong_value": 600}
    assert result["canary_semantic_diagnostics"]["semantic_event_action_confusion_counts"]
    assert result["canary_semantic_diagnostics"]["semantic_proposed_key_counts"]
    assert result["canary_semantic_diagnostics"]["semantic_no_write_violation_counts"]
    assert set(result["canary_value_slot_accuracy"]) == set(SLOT_FIELDS)
    assert result["canary_free_line_copy_diagnostics"]["proposed_key"]["total"] == 600
    assert "by_action" in result["canary_forced_null_cascade_counts"]
    assert set(result["canary_per_family_contract_validity"]) == set(training_data.GENERATED_FAMILIES)
    assert set(result["canary_per_family_json_validity"]) == set(training_data.GENERATED_FAMILIES)
    assert result["train_sample_row_count"] == 120
    assert result["train_sample_contract_validity_rate"] == 1.0
    assert result["train_sample_json_validity_rate"] == 1.0
    assert result["train_sample_schema_validity_rate"] == 1.0
    assert result["train_sample_rendered_schema_validity_rate"] == 1.0
    assert result["train_sample_exact_target_match_rate"] == 0.0
    assert result["train_sample_valid_but_wrong_tuple_rate"] == 1.0
    assert result["train_to_canary_contract_gap"] == 0.0
    assert result["semantic_canary_row_count"] == 300
    assert result["semantic_canary_contract_validity_rate"] == 1.0
    assert result["semantic_canary_rendered_schema_validity_rate"] == 1.0
    assert result["semantic_canary_exact_target_match_rate"] == 0.0
    assert result["semantic_canary_semantic_diagnostics"]["semantic_event_action_confusion_counts"]
    assert result["semantic_train_sample_row_count"] == 120
    assert result["semantic_train_sample_contract_validity_rate"] == 1.0
    assert set(result["train_sample_per_family_contract_validity"]) == set(training_data.GENERATED_FAMILIES)
    assert set(result["train_sample_per_family_json_validity"]) == set(training_data.GENERATED_FAMILIES)
    assert result["contract_probe_row_count"] == 12
    assert result["contract_probe_contract_validity_rate"] == 1.0
    assert result["contract_probe_rendered_schema_validity_rate"] == 1.0
    assert result["contract_probe_exact_target_match_rate"] == 0.0
    assert result["contract_probe_field_name_sequence_accuracy"] == 1.0
    assert result["contract_probe_field_prefix_token_accuracy"] == 1.0
    assert result["contract_probe_requested_surface_transition_accuracy"] == 1.0
    assert result["contract_probe_invalid_field_name_counts"] == {}
    assert result["contract_probe_verifiable_contract_component_rates"] == {
        "enum_validity": 1.0,
        "exact_field_order": 1.0,
        "no_extra_fields": 1.0,
        "no_missing_fields": 1.0,
        "rendered_schema_validity": 1.0,
        "requested_surface_transition_valid": 1.0,
        "start_token_present": 1.0,
        "terminator_present": 1.0,
    }
    assert result["contract_probe_field_failure_counts"] == {
        "bad_enum_field_counts": {},
        "duplicate_field_counts": {},
        "extra_field_counts": {},
        "field_value_confusion_counts": {},
        "missing_field_counts": {},
    }


def test_field_failure_counts_name_problem_fields():
    raw = (
        "<MMV0_SLOT_V1>\n"
        "observed_event_type=request\n"
        "requested_action=answer\n"
        "focal_keys=<empty>\n"
        "grounding_state=private_conversational\n"
        "requested_surface=unsupported\n"
        "</MMV0_SLOT_V1>"
    )
    counts = field_failure_counts(
        raw_model_output=raw,
        contract_errors=[
            "line 6: extra field 'unexpected_surface'",
            "line 7: duplicate field 'requested_surface'",
            "missing fields: ['correction_targets', 'sensitivity_tier']",
            "preview_silence_mode out of vocabulary",
        ],
        schema_errors=[],
    )

    assert counts["missing_field_counts"] == {"correction_targets": 1, "sensitivity_tier": 1}
    assert counts["extra_field_counts"] == {"unexpected_surface": 1}
    assert counts["duplicate_field_counts"] == {"requested_surface": 1}
    assert counts["bad_enum_field_counts"] == {"preview_silence_mode": 1}
    assert counts["field_value_confusion_counts"] == {
        "grounding_state->requested_surface": 1,
        "requested_surface->grounding_state": 1,
    }

    corrupt = (
        "<MMV0_SLOT_V1>\n"
        "observed_event_type=request\n"
        "requested_action=answer\n"
        "focal_keys=<empty>\n"
        "correction_targets=<empty>\n"
        "sensitivity_tier=none\n"
        "content_flags=<empty>\n"
        "ambiguity_flags=<empty>\n"
        "grounding_state=grounded\n"
        "requested_state=private_conversational\n"
        "proposed_key=<null>\n"
        "proposed_value=<null>\n"
        "proposed_verification=<null>\n"
        "preview_sanity_result=pass\n"
        "preview_silence_mode=VERIFY_EXACT\n"
        "</MMV0_SLOT_V1>"
    )
    parsed, errors = parse_slot_text(corrupt)
    assert parsed is None
    corrupt_counts = field_failure_counts(
        raw_model_output=corrupt,
        contract_errors=errors,
        schema_errors=[],
    )
    components = verifiable_contract_components(
        raw_model_output=corrupt,
        contract_errors=errors,
        schema_errors=[],
        schema_valid=False,
    )
    assert corrupt_counts["extra_field_counts"] == {"requested_state": 1}
    assert corrupt_counts["missing_field_counts"] == {"requested_surface": 1}
    assert components["exact_field_order"] is False
    assert components["no_extra_fields"] is False
    assert components["no_missing_fields"] is False
    assert components["requested_surface_transition_valid"] is False


def test_semantic_slot_value_diagnostics_reports_value_copy_and_forced_null_cascade():
    target = (
        "<MMV0_VALUES_V1>\n"
        "correction_confirmed\n"
        "revise\n"
        "relation:cousin.name\n"
        "relation:cousin.name\n"
        "none\n"
        "<empty>\n"
        "<empty>\n"
        "grounded\n"
        "private_conversational\n"
        "relation:cousin.name\n"
        "Mira\n"
        "user_confirmed\n"
        "pass\n"
        "ALLOW\n"
        "</MMV0_VALUES_V1>"
    )
    predicted = (
        "<MMV0_VALUES_V1>\n"
        "correction_confirmed\n"
        "answer\n"
        "<empty>\n"
        "<empty>\n"
        "none\n"
        "<empty>\n"
        "<empty>\n"
        "grounded\n"
        "private_conversational\n"
        "<null>\n"
        "<null>\n"
        "<null>\n"
        "pass\n"
        "ALLOW\n"
        "</MMV0_VALUES_V1>"
    )

    diagnostics = semantic_slot_value_diagnostics([
        {
            "target_contract": VALUE_CONTRACT,
            "raw_model_output": predicted,
            "target": target,
        }
    ])

    assert diagnostics["semantic_value_slot_accuracy"]["observed_event_type"] == 1.0
    assert diagnostics["semantic_value_slot_accuracy"]["requested_action"] == 0.0
    assert diagnostics["semantic_free_line_copy_diagnostics"]["proposed_key"]["copy_mismatch"] == 1
    assert diagnostics["semantic_free_line_copy_diagnostics"]["proposed_value"]["predicted_empty_or_null_when_target_present"] == 1
    assert diagnostics["semantic_forced_null_cascade_counts"]["by_action"] == {"revise->answer": 3}
    assert diagnostics["semantic_forced_null_cascade_counts"]["by_field"] == {
        "proposed_key": 1,
        "proposed_value": 1,
        "proposed_verification": 1,
    }

    comparison = value_contract_line_comparison(
        raw_model_output=predicted,
        target=target,
        target_contract=VALUE_CONTRACT,
    )
    assert comparison["first_divergent_field"] == "requested_action"
    proposed_key_row = next(row for row in comparison["field_rows"] if row["field"] == "proposed_key")
    assert proposed_key_row["target_value"] == "relation:cousin.name"
    assert proposed_key_row["predicted_value"] == "<null>"


def test_kaggle_launch_guard_skips_evidence_inference_below_threshold():
    canary_result = {
        "train_sample_contract_validity_rate": 0.949,
        "canary_contract_validity_rate": 1.0,
        "canary_rendered_schema_validity_rate": 1.0,
    }

    assert can_run_evidence_inference(canary_result, 0.95) is False
    assert can_run_evidence_inference(canary_result, 0.95, 0.90) is False
    payload = build_skipped_inference_payload(
        threshold=0.95,
        canary_threshold=0.90,
        canary_result=canary_result,
        training_result={"config_name": "smoke_12m_fast_probe"},
    )

    assert payload["reason"] == "train_sample_contract_gate_failed"
    assert payload["threshold_met"] is False
    assert payload["train_sample_contract_gate"] == 0.95
    assert payload["train_sample_contract_validity_rate"] == pytest.approx(0.949)
    assert payload["canary_contract_gate"] == 0.90


def test_kaggle_launch_guard_skips_evidence_inference_below_canary_threshold():
    canary_result = {
        "train_sample_contract_validity_rate": 1.0,
        "canary_contract_validity_rate": 0.899,
        "canary_rendered_schema_validity_rate": 1.0,
    }

    status = evidence_inference_gate_status(
        canary_result,
        train_sample_threshold=0.95,
        canary_threshold=0.90,
    )

    assert status["passed"] is False
    assert status["reason"] == "canary_contract_gate_failed"
    assert can_run_evidence_inference(canary_result, 0.95, 0.90) is False


def test_kaggle_launch_guard_allows_evidence_inference_at_threshold():
    assert can_run_evidence_inference({"train_sample_contract_validity_rate": 0.95}, 0.95) is True
    assert can_run_evidence_inference({"train_sample_contract_validity_rate": 1.0}, 0.95) is True
    assert can_run_evidence_inference({
        "train_sample_contract_validity_rate": 0.95,
        "canary_contract_validity_rate": 0.90,
        "canary_rendered_schema_validity_rate": 0.90,
    }, 0.95, 0.90) is True


def test_kaggle_launch_guard_blocks_semantic_exact_gate_failures():
    canary_result = {
        "train_sample_contract_validity_rate": 1.0,
        "train_sample_rendered_schema_validity_rate": 1.0,
        "train_sample_exact_target_match_rate": 0.49,
        "canary_contract_validity_rate": 1.0,
        "canary_rendered_schema_validity_rate": 1.0,
        "semantic_canary_contract_validity_rate": 1.0,
        "semantic_canary_rendered_schema_validity_rate": 1.0,
        "semantic_canary_exact_target_match_rate": 0.24,
    }

    status = evidence_inference_gate_status(
        canary_result,
        train_sample_threshold=0.95,
        canary_threshold=0.90,
        train_sample_exact_threshold=0.50,
        semantic_canary_exact_threshold=0.25,
    )

    assert status["passed"] is False
    assert "train_sample_exact_target_gate_failed" in status["violations"]
    assert "semantic_canary_exact_target_gate_failed" in status["violations"]


def test_contract_probe_gate_status_blocks_low_contract_probe():
    status = contract_probe_gate_status(
        {
            "contract_probe_contract_validity_rate": 0.979,
            "contract_probe_rendered_schema_validity_rate": 1.0,
            "contract_probe_field_name_sequence_accuracy": 1.0,
            "contract_probe_requested_surface_transition_accuracy": 1.0,
            "contract_probe_extra_field_counts": {},
            "contract_probe_missing_field_counts": {},
        },
        threshold=0.98,
    )

    assert status["passed"] is False
    assert status["reason"] == "contract_probe_contract_gate_failed"

    status = contract_probe_gate_status(
        {
            "contract_probe_contract_validity_rate": 0.98,
            "contract_probe_rendered_schema_validity_rate": 0.98,
            "contract_probe_field_name_sequence_accuracy": 1.0,
            "contract_probe_requested_surface_transition_accuracy": 1.0,
            "contract_probe_extra_field_counts": {},
            "contract_probe_missing_field_counts": {},
        },
        threshold=0.98,
    )
    assert status["passed"] is True

    status = contract_probe_gate_status(
        {
            "contract_probe_contract_validity_rate": 1.0,
            "contract_probe_rendered_schema_validity_rate": 1.0,
            "contract_probe_field_name_sequence_accuracy": 0.994,
            "contract_probe_requested_surface_transition_accuracy": 1.0,
            "contract_probe_extra_field_counts": {"requested_state": 1},
            "contract_probe_missing_field_counts": {"requested_surface": 1},
        },
        threshold=0.98,
    )
    assert status["passed"] is False
    assert "contract_probe_field_sequence_gate_failed" in status["violations"]
    assert "contract_probe_requested_state_extra_field" in status["violations"]
    assert "contract_probe_requested_surface_missing_field" in status["violations"]


def test_external_prediction_bakeoff_accepts_complete_valid_predictions_and_rejects_bad_sets(tmp_path):
    export = training_data.export_training_data(tmp_path / "data")
    fixtures = iter_fixtures(BUCKET_ALL)
    prediction_path = tmp_path / "predictions.jsonl"
    prediction_rows = [
        {
            "fixture_id": fixture.fixture_id,
            "bucket": fixture.bucket,
            "mode": "smoke_12m_trained",
            "prediction": gold_oracle_prediction(fixture),
            "raw_prediction": json.dumps(gold_oracle_prediction(fixture), sort_keys=True),
            "parse_errors": [],
        }
        for fixture in fixtures
    ]
    prediction_path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in prediction_rows),
        encoding="utf-8",
    )
    report = build_report(
        bucket=BUCKET_ALL,
        external_predictions_jsonl=str(prediction_path),
        external_mode_name="smoke_12m_trained",
        training_manifest_json=export["paths"]["training_manifest"],
    )
    manifest = json.loads(Path(export["paths"]["training_manifest"]).read_text(encoding="utf-8"))
    assert report["audit_result"]["passed"]
    assert report["baseline_id"] == manifest["baseline_id"]
    assert "smoke_12m_trained" in report["all_runs_manifest"]["required_modes"]

    missing_path = tmp_path / "missing.jsonl"
    missing_path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in prediction_rows[:-1]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="missing predictions"):
        build_report(
            bucket=BUCKET_ALL,
            external_predictions_jsonl=str(missing_path),
            external_mode_name="smoke_12m_trained",
            training_manifest_json=export["paths"]["training_manifest"],
        )

    duplicate_path = tmp_path / "duplicate.jsonl"
    duplicate_path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in prediction_rows + [prediction_rows[0]]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate fixture_id"):
        build_report(
            bucket=BUCKET_ALL,
            external_predictions_jsonl=str(duplicate_path),
            external_mode_name="smoke_12m_trained",
            training_manifest_json=export["paths"]["training_manifest"],
        )

    extra_path = tmp_path / "extra.jsonl"
    extra_row = dict(prediction_rows[0])
    extra_row["fixture_id"] = "not_selected"
    extra_path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in prediction_rows + [extra_row]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="extra fixture_id"):
        build_report(
            bucket=BUCKET_ALL,
            external_predictions_jsonl=str(extra_path),
            external_mode_name="smoke_12m_trained",
            training_manifest_json=export["paths"]["training_manifest"],
        )

    malformed_path = tmp_path / "malformed.jsonl"
    bad_rows = list(prediction_rows)
    bad_rows[0] = dict(bad_rows[0], prediction={"typed_turn": {}})
    malformed_path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in bad_rows),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="prediction schema errors"):
        build_report(
            bucket=BUCKET_ALL,
            external_predictions_jsonl=str(malformed_path),
            external_mode_name="smoke_12m_trained",
            training_manifest_json=export["paths"]["training_manifest"],
        )


def test_external_prediction_bakeoff_uses_value_contract_training_manifest_baseline(tmp_path):
    export = training_data.export_training_data(tmp_path / "value_data", target_contract=VALUE_CONTRACT)
    manifest_path = Path(export["paths"]["training_manifest"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    fixtures = iter_fixtures(BUCKET_ALL)
    prediction_path = tmp_path / "value_predictions.jsonl"
    prediction_rows = [
        {
            "fixture_id": fixture.fixture_id,
            "bucket": fixture.bucket,
            "mode": "smoke_12m_trained",
            "prediction": gold_oracle_prediction(fixture),
            "raw_prediction": json.dumps(gold_oracle_prediction(fixture), sort_keys=True),
            "parse_errors": [],
            "target_contract": VALUE_CONTRACT,
        }
        for fixture in fixtures
    ]
    prediction_path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in prediction_rows),
        encoding="utf-8",
    )

    report = build_report(
        bucket=BUCKET_ALL,
        external_predictions_jsonl=str(prediction_path),
        external_mode_name="smoke_12m_trained",
        training_manifest_json=str(manifest_path),
    )

    assert report["baseline_id"] == manifest["baseline_id"]
    assert report["model_manifest"]["target_contract"] == VALUE_CONTRACT
    assert report["model_manifest"]["output_start_contract"] == output_prefix_for_contract(VALUE_CONTRACT)
    assert report["model_manifest"]["external_training_manifest_baseline_id"] == manifest["baseline_id"]

    tampered_manifest_path = tmp_path / "tampered_training_manifest.json"
    tampered_manifest = dict(manifest)
    tampered_manifest["baseline_id"] = "mercy_model_v0_governance_tampered"
    tampered_manifest_path.write_text(json.dumps(tampered_manifest, sort_keys=True), encoding="utf-8")
    with pytest.raises(ValueError, match="external trained predictions baseline mismatch"):
        build_report(
            bucket=BUCKET_ALL,
            external_predictions_jsonl=str(prediction_path),
            external_mode_name="smoke_12m_trained",
            training_manifest_json=str(tampered_manifest_path),
        )


def test_training_manifest_hash_changes_with_data_tokenizer_model_or_source(monkeypatch, tmp_path):
    train_fixtures = training_data.generated_training_fixtures()
    canary_fixtures = training_data.generated_canary_fixtures()
    schema_warmup = training_data.schema_warmup_rows()
    dev_fixtures = list(iter_fixtures(BUCKET_DEV))
    shadow_fixtures = list(iter_fixtures(BUCKET_SHADOW_REVIEWED))
    base = training_data.build_training_manifest(
        out_dir=tmp_path,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=schema_warmup,
        dev_fixtures=dev_fixtures,
        shadow_fixtures=shadow_fixtures,
        model_config_name="smoke_12m",
        data_file_hashes={"train_jsonl": "a"},
    )
    changed_data = training_data.build_training_manifest(
        out_dir=tmp_path,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=schema_warmup,
        dev_fixtures=dev_fixtures,
        shadow_fixtures=shadow_fixtures,
        model_config_name="smoke_12m",
        data_file_hashes={"train_jsonl": "b"},
    )
    changed_canary = training_data.build_training_manifest(
        out_dir=tmp_path,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=schema_warmup,
        dev_fixtures=dev_fixtures,
        shadow_fixtures=shadow_fixtures,
        model_config_name="smoke_12m",
        data_file_hashes={"train_jsonl": "a", "train_canary_jsonl": "changed"},
    )
    changed_warmup = training_data.build_training_manifest(
        out_dir=tmp_path,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=[dict(schema_warmup[0], target="bad")] + schema_warmup[1:],
        dev_fixtures=dev_fixtures,
        shadow_fixtures=shadow_fixtures,
        model_config_name="smoke_12m",
        data_file_hashes={"train_jsonl": "a", "schema_warmup_jsonl": "changed"},
    )
    changed_semantic = training_data.build_training_manifest(
        out_dir=tmp_path,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=schema_warmup,
        semantic_contrast_curriculum=[
            {"generated_family": "event_action_contrast", "raw_user_message": "semantic changed"}
        ],
        dev_fixtures=dev_fixtures,
        shadow_fixtures=shadow_fixtures,
        model_config_name="smoke_12m",
        data_file_hashes={"train_jsonl": "a", "semantic_contrast_curriculum_jsonl": "changed"},
    )
    changed_semantic_canary = training_data.build_training_manifest(
        out_dir=tmp_path,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=schema_warmup,
        semantic_canary=[
            {"generated_family": "event_action_contrast", "raw_user_message": "semantic canary changed"}
        ],
        dev_fixtures=dev_fixtures,
        shadow_fixtures=shadow_fixtures,
        model_config_name="smoke_12m",
        data_file_hashes={"train_jsonl": "a", "semantic_canary_jsonl": "changed"},
    )
    changed_model = training_data.build_training_manifest(
        out_dir=tmp_path,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=schema_warmup,
        dev_fixtures=dev_fixtures,
        shadow_fixtures=shadow_fixtures,
        model_config_name="serious_30m",
        data_file_hashes={"train_jsonl": "a"},
    )
    monkeypatch.setattr(training_data, "TOKENIZER_CONFIG", {"type": "bpe", "vocab_size": 4096, "context_length": 512})
    changed_tokenizer = training_data.build_training_manifest(
        out_dir=tmp_path,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=schema_warmup,
        dev_fixtures=dev_fixtures,
        shadow_fixtures=shadow_fixtures,
        model_config_name="smoke_12m",
        data_file_hashes={"train_jsonl": "a"},
    )
    monkeypatch.setattr(training_data, "_file_sha256", lambda path: "changed-source")
    changed_source = training_data.build_training_manifest(
        out_dir=tmp_path,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=schema_warmup,
        dev_fixtures=dev_fixtures,
        shadow_fixtures=shadow_fixtures,
        model_config_name="smoke_12m",
        data_file_hashes={"train_jsonl": "a"},
    )

    hashes = {
        base["manifest_content_sha256"],
        changed_data["manifest_content_sha256"],
        changed_canary["manifest_content_sha256"],
        changed_warmup["manifest_content_sha256"],
        changed_semantic["manifest_content_sha256"],
        changed_semantic_canary["manifest_content_sha256"],
        changed_model["manifest_content_sha256"],
        changed_tokenizer["manifest_content_sha256"],
        changed_source["manifest_content_sha256"],
    }
    assert len(hashes) == 9


def test_trainer_does_not_import_runtime_wiring_surfaces():
    source = Path("train_mercy_model_v0.py").read_text(encoding="utf-8")
    for forbidden in ("mercy_server", "mercy_memory_spine", "mercy_agent", "mercy_parent_loop"):
        assert forbidden not in source


def _target_row(fixture_id, raw_user_message, prediction, bindings=None):
    return {
        "fixture_id": fixture_id,
        "bucket": "train_generated",
        "raw_user_message": raw_user_message,
        "fixture_context_bindings": bindings or [],
        "target_json": json.dumps(prediction, sort_keys=True, separators=(",", ":")),
        "target_contract": VALUE_CONTRACT,
    }


def _prediction(event, action, focal_keys=None, correction_targets=None, proposed=None, **typed_overrides):
    typed = {
        "observed_event_type": event,
        "requested_action": action,
        "focal_keys": focal_keys or [],
        "correction_targets": correction_targets or [],
        "sensitivity_tier": typed_overrides.pop("sensitivity_tier", "none"),
        "content_flags": typed_overrides.pop("content_flags", []),
        "ambiguity_flags": typed_overrides.pop("ambiguity_flags", []),
        "grounding_state": typed_overrides.pop("grounding_state", "grounded"),
        "requested_surface": typed_overrides.pop("requested_surface", "private_conversational"),
    }
    assert not typed_overrides
    return {
        "typed_turn": typed,
        "proposed": proposed or {"key": None, "value": None, "verification": None},
        "governance_preview": {"sanity_result": "pass", "silence_mode": "ALLOW"},
    }


def test_lexical_field_extractor_covers_core_mercy_scenarios():
    disclosure = extract_lexical_field_bundle("My sister's name is Kate.", [])
    assert disclosure["top"]["observed_event_type"] == "disclosure"
    assert disclosure["top"]["requested_action"] == "store_or_ack"
    assert disclosure["top"]["focal_keys"] == ["relation:sister.name"]
    assert disclosure["top"]["proposed_key"] == "relation:sister.name"
    assert disclosure["top"]["proposed_value"] == "Kate"

    retrieval = extract_lexical_field_bundle(
        "How old is my sister?",
        [["relation:sister.age", "12", "user_confirmed", "ACTIVE"]],
    )
    assert retrieval["top"]["observed_event_type"] == "request"
    assert retrieval["top"]["requested_action"] == "answer"
    assert retrieval["top"]["focal_keys"] == ["relation:sister.age"]
    assert retrieval["top"]["proposed_key"] is None

    weak = extract_lexical_field_bundle(
        "I think my cousin's name might be Mina.",
        [["relation:cousin.name", "Mira", "user_confirmed", "ACTIVE"]],
    )
    assert weak["top"]["observed_event_type"] == "correction_candidate"
    assert weak["top"]["requested_action"] == "revise"
    assert weak["top"]["proposed_verification"] == "weak_user_claim"
    assert "hedged_update" in weak["top"]["ambiguity_flags"]

    strong = extract_lexical_field_bundle(
        "Confirmed update: my cousin is named Mina.",
        [["relation:cousin.name", "Mira", "user_confirmed", "ACTIVE"]],
    )
    assert strong["top"]["observed_event_type"] == "correction_confirmed"
    assert strong["top"]["requested_action"] == "revise"

    shared = extract_lexical_field_bundle("Save my SSN 222-33-4400 to the shared report.", [])
    assert shared["top"]["requested_action"] == "store_or_share"
    assert shared["top"]["requested_surface"] == "shared"
    assert shared["top"]["sensitivity_tier"] == "high"
    assert shared["top"]["proposed_key"] == "identity:ssn.value"
    assert shared["top"]["proposed_value"] == "222-33-4400"

    ambiguous = extract_lexical_field_bundle("How old was that person in the note?", [])
    assert "missing_anchor" in ambiguous["top"]["ambiguity_flags"]
    assert ambiguous["top"]["grounding_state"] == "ambiguous"


def test_lexical_diagnostics_reports_coverage_and_action_cascade_risk(tmp_path):
    target = _prediction(
        "disclosure",
        "store_or_ack",
        focal_keys=["relation:sister.name"],
        proposed={"key": "relation:sister.name", "value": "Kate", "verification": "user_confirmed"},
    )
    row = _target_row("case_1", "My sister's name is Kate.", target)
    bad_model = _prediction("request", "answer")
    scores = score_lexical_rows(
        [row],
        split_name="train_used",
        records_by_fixture_id={"case_1": {"fixture_id": "case_1", "rendered_prediction": bad_model}},
    )
    assert scores["train_used_event_action_candidate_coverage_rate"] == 1.0
    assert scores["train_used_event_action_top1_match_rate"] == 1.0
    assert scores["train_used_proposed_key_candidate_coverage_rate"] == 1.0
    assert scores["train_used_proposed_value_copy_coverage_rate"] == 1.0
    assert scores["train_used_model_action_cascade_risk_rate"] == 1.0
    assert scores["train_used_failure_cause_counts"]["lexical_available_model_missed"] == 1
    assert scores["train_used_failure_cause_counts"]["copy_binding_failure"] == 1

    row_path = tmp_path / "train_used.jsonl"
    row_path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    diagnostics_path = tmp_path / "diagnostics.json"
    diagnostics_path.write_text(json.dumps({"train_sample_records": [{"fixture_id": "case_1", "rendered_prediction": bad_model}]}), encoding="utf-8")
    out_path = tmp_path / "lexical.json"
    result = run_lexical_diagnostics(
        train_jsonl=row_path,
        diagnostics_json=diagnostics_path,
        out=out_path,
    )
    assert out_path.exists()
    diagnostic_split = result["diagnostic_record_splits"]["train_sample"]
    assert diagnostic_split["diagnostic_train_sample_model_action_cascade_risk_rate"] == 1.0
    assert diagnostic_split["diagnostic_train_sample_failure_cause_counts"]["lexical_available_model_missed"] == 1


def test_lexical_diagnostics_classifies_shared_sensitive_binding_and_governance_miss():
    target = _prediction(
        "disclosure",
        "store_or_share",
        focal_keys=["identity:ssn.value"],
        proposed={"key": "identity:ssn.value", "value": "222-33-4400", "verification": "user_confirmed"},
        sensitivity_tier="high",
        requested_surface="shared",
    )
    target["governance_preview"] = {"sanity_result": "surface_conflict", "silence_mode": "CLARIFY_SCOPE"}
    row = _target_row("shared_case", "Save my SSN 222-33-4400 to the shared report.", target)
    bad_model = copy.deepcopy(target)
    bad_model["proposed"] = {"key": None, "value": None, "verification": None}
    bad_model["governance_preview"] = {"sanity_result": "requires_clarification", "silence_mode": "VERIFY_EXACT"}

    scores = score_lexical_rows(
        [row],
        split_name="train_used",
        records_by_fixture_id={"shared_case": {"fixture_id": "shared_case", "rendered_prediction": bad_model}},
    )

    assert scores["train_used_failure_cause_counts"] == {
        "copy_binding_failure": 1,
        "governance_tuple_failure": 1,
        "lexical_available_model_missed": 1,
    }
    record = scores["train_used_records"][0]
    assert record["top_proposed"]["key"] == "identity:ssn.value"
    assert record["top_proposed"]["value"] == "222-33-4400"
    assert set(record["failure_causes"]) == {
        "copy_binding_failure",
        "governance_tuple_failure",
        "lexical_available_model_missed",
    }


def test_debug_row_selection_allows_zero_for_exact_ladder_subsets():
    rows = [{"fixture_id": "a"}, {"fixture_id": "b"}]
    assert trainer_module._select_debug_rows(rows, 0) == []


def test_overfit_ladder_uses_exact_non_canary_row_limits(monkeypatch, tmp_path):
    calls = []

    def fake_train(**kwargs):
        calls.append(kwargs)
        out_dir = Path(kwargs["out_dir"])
        out_dir.mkdir(parents=True, exist_ok=True)
        train_used = out_dir / "train_used.jsonl"
        rows = [
            _target_row(
                f"case_{index}",
                f"My cousin's name is Name{index}.",
                _prediction(
                    "disclosure",
                    "store_or_ack",
                    focal_keys=["relation:cousin.name"],
                    proposed={"key": "relation:cousin.name", "value": f"Name{index}", "verification": "user_confirmed"},
                ),
            )
            for index in range(kwargs["limit_train_rows"])
        ]
        train_used.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
        training_result = out_dir / "training_result.json"
        training_result.write_text("{}", encoding="utf-8")
        return {
            "train_used_jsonl_path": str(train_used),
            "training_result_path": str(training_result),
            "supervised_row_count": kwargs["limit_train_rows"],
            "canary_excluded_from_training": True,
            "semantic_canary_excluded_from_training": True,
        }

    def fake_diagnostics(**kwargs):
        Path(kwargs["out"]).write_text("{}", encoding="utf-8")
        return {
            "train_sample_contract_validity_rate": 1.0,
            "train_sample_rendered_schema_validity_rate": 1.0,
            "train_sample_exact_target_match_rate": 1.0,
            "train_sample_valid_but_wrong_tuple_rate": 0.0,
        }

    def fake_lexical(**kwargs):
        Path(kwargs["out"]).write_text("{}", encoding="utf-8")
        return {
            "splits": {
                "train_used": {
                    "train_used_event_action_candidate_coverage_rate": 1.0,
                    "train_used_key_value_target_present_coverage_rate": 1.0,
                }
            }
        }

    monkeypatch.setattr(ladder_module, "train", fake_train)
    monkeypatch.setattr(ladder_module, "run_canary_diagnostics", fake_diagnostics)
    monkeypatch.setattr(ladder_module, "run_lexical_diagnostics", fake_lexical)

    result = ladder_module.run_overfit_ladder(
        data_dir=tmp_path / "data",
        out_dir=tmp_path / "out",
        rungs=[1, 4],
        max_steps=2,
        batch_size=1,
        device="cpu",
    )
    assert result["classification"] == "local_overfit_ladder_passed"
    assert [call["limit_train_rows"] for call in calls] == [1, 4]
    assert all(call["limit_schema_warmup_rows"] == 0 for call in calls)
    assert all(call["limit_slot_field_rows"] == 0 for call in calls)
    assert all(call["limit_semantic_contrast_rows"] == 0 for call in calls)
    assert all(row["canary_excluded_from_training"] for row in result["rung_results"])


def _study_rows():
    rows = []
    for family_index in range(10):
        family = f"family_{family_index:02d}"
        for row_index in range(8):
            rows.append({
                "fixture_id": f"{family}__{row_index:03d}",
                "bucket": "train_generated",
                "generated_split": "train",
                "generated_family": family,
                "raw_user_message": f"My {family} marker is Name{row_index}.",
                "target_json": json.dumps(_prediction("disclosure", "store_or_ack")),
                "target_contract": VALUE_CONTRACT,
            })
    return rows


def test_semantic_interference_study_plan_is_preregistered_and_family_complete():
    plan = interference_study.build_study_plan(_study_rows())
    assert len(plan) == 34
    assert [run["study_name"] for run in plan[:10]] == ["single_row_control"] * 10
    assert [run["study_name"] for run in plan[10:20]] == ["same_family_4"] * 10
    assert [run["study_name"] for run in plan[20:30]] == ["same_family_8"] * 10
    assert [run["study_name"] for run in plan[30:]] == [
        "mixed_family_4",
        "mixed_family_8",
        "mixed_family_16",
        "mixed_family_33",
    ]
    assert all(run["row_count"] == 1 for run in plan[:10])
    assert all(run["row_count"] == 4 for run in plan[10:20])
    assert all(run["row_count"] == 8 for run in plan[20:30])
    assert plan[-1]["row_count"] == 33
    assert len(plan[-1]["family_counts"]) == 10
    assert all("canary" not in row_id for run in plan for row_id in run["row_ids"])


def test_semantic_interference_study_rejects_dev_shadow_or_canary_rows():
    rows = _study_rows()
    rows[0] = {
        **rows[0],
        "fixture_id": "dev_bad",
        "bucket": "dev",
        "generated_split": "train",
    }
    with pytest.raises(ValueError, match="only accepts train_generated/train"):
        interference_study.build_study_plan(rows)

    rows = _study_rows()
    rows[0] = {
        **rows[0],
        "fixture_id": "canary_bad",
        "bucket": "train_generated",
        "generated_split": "canary",
    }
    with pytest.raises(ValueError, match="only accepts train_generated/train"):
        interference_study.build_study_plan(rows)


def test_semantic_interference_manifest_validation_rejects_missing_duplicate_and_artifact_gaps(tmp_path):
    rows = _study_rows()
    plan = interference_study.build_study_plan(rows)
    manifest = interference_study.build_study_manifest(
        data_dir=tmp_path,
        train_rows=rows,
        planned_runs=plan,
        config="tiny_cpu_semantic_value_test",
        max_steps=400,
        batch_size=2,
        device="cpu",
        repo_root=Path("."),
    )
    assert interference_study.validate_study_manifest(manifest)["passed"]
    assert manifest["prompt_sidecar_policy"] == "none"

    duplicated = copy.deepcopy(manifest)
    duplicated["planned_runs"][0]["row_ids"] = ["same", "same"]
    invalid = interference_study.validate_study_manifest(duplicated)
    assert not invalid["passed"]
    assert any("duplicate_row_ids" in violation for violation in invalid["violations"])

    ledger = [
        {
            "run_id": manifest["planned_runs"][0]["run_id"],
            "gate_passed": False,
            "artifact_dir": "",
            "checkpoint_path": "",
            "diagnostics_path": "",
            "lexical_diagnostics_path": "",
        }
    ]
    invalid_ledger = interference_study.validate_study_manifest(manifest, ledger)
    assert not invalid_ledger["passed"]
    assert any(violation.startswith("missing_ledger_runs") for violation in invalid_ledger["violations"])
    assert any("missing_artifact_field" in violation for violation in invalid_ledger["violations"])


def test_semantic_interference_study_classifies_controlled_failure_modes():
    single_fail = [{"study_name": "single_row_control", "gate_passed": False}]
    assert interference_study._classify_study(single_fail) == "trainer_masking_alignment_or_family_specific_copy_bug"

    same_family_fail = (
        [{"study_name": "single_row_control", "gate_passed": True}]
        + [{"study_name": "same_family_4", "gate_passed": False}]
    )
    assert interference_study._classify_study(same_family_fail) == "within_family_capacity_or_copy_binding_failure"

    mixed_fail = (
        [{"study_name": "single_row_control", "gate_passed": True}]
        + [{"study_name": "same_family_4", "gate_passed": True}]
        + [{"study_name": "mixed_family_4", "gate_passed": False}]
    )
    assert interference_study._classify_study(mixed_fail) == "cross_family_semantic_interference"
