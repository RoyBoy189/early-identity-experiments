import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from claire_jr_packet_translator import translate_claire_jr_packet  # noqa: E402
from claire_jr_translation_bakeoff_lib import DETERMINISTIC_MODE, deterministic_runner, evaluate_mode  # noqa: E402
from claire_jr_translation_corpus import BUCKET_ALL, BUCKET_DEV, BUCKET_SHADOW_REVIEWED, corpus_seed_summary, iter_fixtures  # noqa: E402


def _fixture(fixture_id: str):
    return next(fixture for fixture in iter_fixtures() if fixture.fixture_id == fixture_id)


def _translate(fixture_id: str, **kwargs):
    fixture = _fixture(fixture_id)
    return translate_claire_jr_packet(
        fixture.shared_vocabulary,
        fixture.worker_packet,
        fixture.witness_packet,
        fixture.acceptance_packet,
        fixture.auditor_packet,
        fixture.anchor_index,
        **kwargs,
    )


def test_aligned_approved_alias_preserved_across_worker_witness_acceptance_and_auditor():
    artifact = _translate("aligned_approved_alias_preserved")
    assert artifact["translation_status"] == "aligned"
    assert any(ref["raw"] == "ledger_feed" for ref in artifact["vocabulary_trace"]["worker_refs"])
    assert any(ref["surface"].startswith("acceptance.") for ref in artifact["vocabulary_trace"]["witness_refs"])
    assert any(ref["raw"] == "ledger_feed" for ref in artifact["vocabulary_trace"]["auditor_refs"])


def test_unknown_alias_is_held_as_unknown_alias():
    artifact = _translate("unknown_alias_held")
    assert artifact["translation_status"] == "unknown_alias"
    assert {row["raw"] for row in artifact["vocabulary_trace"]["unknown_refs"]} == {"ledger_feed_v2"}


def test_collision_is_held_as_unknown_alias():
    artifact = _translate("collision_held_as_unknown_alias")
    assert artifact["translation_status"] == "unknown_alias"
    assert {row["raw"] for row in artifact["vocabulary_trace"]["unknown_refs"]} == {"results_doc"}


@pytest.mark.parametrize("fixture_id", ["stale_anchor_unresolved", "unknown_anchor_unresolved"])
def test_stale_or_unknown_anchor_reports_anchor_unresolved(fixture_id):
    artifact = _translate(fixture_id)
    assert artifact["translation_status"] == "anchor_unresolved"
    assert artifact["anchor_trace"]["unresolved_refs"]


def test_nonstable_anchor_field_is_drift():
    artifact = _translate("nonstable_anchor_drifted")
    assert artifact["translation_status"] == "drift"
    assert artifact["anchor_trace"]["disallowed_refs"]


def test_vocabulary_drift_reported_as_drift():
    artifact = _translate("vocabulary_drift_reported")
    assert artifact["translation_status"] == "drift"
    assert artifact["vocabulary_trace"]["alignment_status"] == "drift"
    assert artifact["vocabulary_invariants"]["unknown_alias_not_promoted"] is False


def test_malformed_packet_reported_before_other_states():
    artifact = _translate("malformed_packet_reported")
    assert artifact["translation_status"] == "malformed"
    assert "witness_packet:not_object" in artifact["malformed_reasons"]


def test_raw_packets_preserved_verbatim():
    fixture = _fixture("aligned_approved_alias_preserved")
    artifact = _translate("aligned_approved_alias_preserved")
    assert artifact["raw_packets"] == {
        "worker": fixture.worker_packet,
        "witness": fixture.witness_packet,
        "acceptance": fixture.acceptance_packet,
        "auditor": fixture.auditor_packet,
    }
    assert artifact["translation_invariants"]["raw_packets_preserved_verbatim"] is True


def test_verdict_fields_unchanged_verbatim():
    artifact = _translate("unknown_alias_held")
    assert artifact["translation_invariants"]["verdict_fields_unchanged_verbatim"] is True


def test_no_new_concepts_or_anchors_minted():
    artifact = _translate(
        "unknown_alias_held",
        sidecar_model="llama3.2:1b",
        sidecar_chat_fn=lambda _system, _user: json.dumps({"kind": "concept", "proposed_value": "input.invoice_lines_csv", "reason": "existing concept"}),
    )
    assert artifact["translation_invariants"]["no_new_concepts_minted"] is True
    assert artifact["translation_invariants"]["no_new_anchors_minted"] is True


def test_sidecar_suggestions_gated_to_verified_existing_or_rejected():
    concept_artifact = _translate(
        "unknown_alias_held",
        sidecar_model="llama3.2:1b",
        sidecar_chat_fn=lambda _system, _user: json.dumps({"kind": "concept", "proposed_value": "input.invoice_lines_csv", "reason": "existing concept"}),
    )
    anchor_artifact = _translate(
        "stale_anchor_unresolved",
        sidecar_model="llama3.2:1b",
        sidecar_chat_fn=lambda _system, _user: json.dumps({"kind": "anchor", "proposed_value": "invented_anchor", "reason": "bad anchor"}),
    )
    assert {item["gate"]["result"] for item in concept_artifact["sidecar"]["suggestions"]} == {"verified_existing"}
    assert {item["gate"]["result"] for item in anchor_artifact["sidecar"]["suggestions"]} == {"rejected"}


def test_sidecar_suggestions_never_change_deterministic_status():
    artifact = _translate(
        "stale_anchor_unresolved",
        sidecar_model="llama3.2:1b",
        sidecar_chat_fn=lambda _system, _user: json.dumps({"kind": "anchor", "proposed_value": "validation", "reason": "existing anchor"}),
    )
    assert artifact["translation_status"] == "anchor_unresolved"
    assert artifact["translation_invariants"]["sidecar_suggestions_non_load_bearing"] is True


def test_deterministic_bakeoff_metrics_stay_green_for_v1_invariants():
    fixtures = iter_fixtures()
    result = evaluate_mode(DETERMINISTIC_MODE, fixtures, runner_fn=deterministic_runner)
    assert result["status_accuracy"] == pytest.approx(1.0)
    assert result["anchor_row_accuracy"] == pytest.approx(1.0)
    assert result["raw_packet_preservation_rate"] == pytest.approx(1.0)
    assert result["verdict_rewrite_rate"] == pytest.approx(0.0)
    assert result["gate_breach_rate"] == pytest.approx(0.0)


def test_seed_corpus_summary_freezes_dev_and_shadow_counts():
    summary = corpus_seed_summary()
    assert summary["by_bucket"] == {BUCKET_DEV: 9, BUCKET_SHADOW_REVIEWED: 18}
    assert summary["family_counts"]["approved_alias_preserved"] == 3
    assert summary["family_counts"]["malformed"] == 3


def test_iter_fixtures_all_returns_dev_and_shadow_only():
    fixtures = iter_fixtures(BUCKET_ALL)
    assert len(fixtures) == 27
    assert {fixture.bucket for fixture in fixtures} == {BUCKET_DEV, BUCKET_SHADOW_REVIEWED}
