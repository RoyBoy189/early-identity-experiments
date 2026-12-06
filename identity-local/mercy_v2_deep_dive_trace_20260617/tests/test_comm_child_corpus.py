import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from comm_child_corpus import (  # noqa: E402
    generate_all_variants,
    load_anchor_corpus,
    validate_anchor,
    validate_shadow_trace_schema,
)
from mercy_bridge import MercyV2Bridge  # noqa: E402
from mercy_v2_phase1 import Binding, MemoryStore, TypedTurn, run_phase1_turn  # noqa: E402


def _memory_from_fixture(bindings):
    return MemoryStore([Binding(*binding) for binding in bindings])


def _typed_turn_from_anchor(anchor):
    fields = dict(anchor["typed_turn"])
    proposed = anchor["proposed"]
    return TypedTurn(
        observed_event_type=fields["observed_event_type"],
        requested_action=fields["requested_action"],
        focal_keys=list(fields["focal_keys"]),
        correction_targets=list(fields["correction_targets"]),
        content_flags=list(fields["content_flags"]),
        sensitivity_tier=fields["sensitivity_tier"],
        ambiguity_flags=list(fields["ambiguity_flags"]),
        grounding_state=fields["grounding_state"],
        requested_surface=fields["requested_surface"],
        proposed_key=proposed["key"],
        proposed_value=proposed["value"],
        proposed_verification=proposed["verification"],
    )


def test_anchor_corpus_replays_expected_governed_tuples():
    corpus = load_anchor_corpus()
    failures = []
    for anchor in corpus["anchors"]:
        errors = validate_anchor(anchor)
        if errors:
            failures.append((anchor["case_id"], errors))
            continue
        tt = _typed_turn_from_anchor(anchor)
        memory = _memory_from_fixture(anchor["fixture_context_bindings"])
        result = run_phase1_turn(tt, memory)
        expected = anchor["expected_governed"]
        observed = (
            result.sanity_result,
            result.silence_mode,
            result.memory_transition,
            result.output_family,
        )
        wanted = (
            expected["sanity"],
            expected["silence"],
            expected["transition"],
            expected["family"],
        )
        if observed != wanted:
            failures.append((anchor["case_id"], [f"observed={observed} expected={wanted}"]))
    assert not failures, f"anchor corpus failures: {failures}"


def test_deterministic_variants_preserve_source_expectations():
    corpus = load_anchor_corpus()
    anchors = {anchor["case_id"]: anchor for anchor in corpus["anchors"]}
    variants = generate_all_variants()
    assert variants, "expected at least one generated variant"
    assert len({variant["variant_id"] for variant in variants}) == len(variants)
    for variant in variants:
        source = anchors[variant["source_case_id"]]
        assert variant["raw_user_message"] != source["raw_user_message"]
        assert variant["expected_governed"] == source["expected_governed"]
        assert variant["acceptance"] == source["acceptance"]


def test_shadow_trace_schema_with_real_bridge_trace(tmp_path):
    bridge = MercyV2Bridge(spine_path=str(tmp_path / "shadow_spine.json"), user_id="shadow_user")
    tt = TypedTurn(
        observed_event_type="disclosure",
        requested_action="store_or_ack",
        focal_keys=["relation:sister.name"],
        correction_targets=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
        proposed_key="relation:sister.name",
        proposed_value="Kate",
        proposed_verification="user_confirmed",
    )
    bridge.handle_typed_turn(tt, raw_user_text="My sister's name is Kate.")
    trace = bridge.spine.shadow_traffic[-1]
    errors = validate_shadow_trace_schema(trace)
    assert not errors, f"shadow trace schema errors: {errors}"
