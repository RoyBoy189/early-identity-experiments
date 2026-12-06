import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from semantic_packet_propagation_benchmark import SameTurnMultiSignalOnlyWrapper  # noqa: E402
from silence_semantics import (  # noqa: E402
    ContradictionPacket,
    contradiction_packets_from_signals,
    has_distinct_high_authority_pair,
)


EXPECTED_PACKET_FIELDS = {
    "predicate_class",
    "belief_action",
    "source",
    "groundedness",
    "independence_group",
    "authority_level",
}

FORBIDDEN_PACKET_FIELDS = {
    "reward",
    "penalty",
    "loss",
    "memory",
    "memory_write",
    "belief",
    "belief_write",
    "q_value",
    "q_delta",
    "forced_action",
}


def _packet(
    predicate_class: str,
    independence_group: str,
    *,
    belief_action: str = "replace",
    groundedness: float = 0.90,
    authority_level: float = 0.90,
    source: str = "behavioral_correction",
) -> ContradictionPacket:
    return ContradictionPacket(
        predicate_class=predicate_class,
        belief_action=belief_action,
        source=source,
        groundedness=groundedness,
        independence_group=independence_group,
        authority_level=authority_level,
    )


def _wrapper() -> SameTurnMultiSignalOnlyWrapper:
    return SameTurnMultiSignalOnlyWrapper(feedback_mode="factored", conditioning=False)


def test_contradiction_packet_schema_stays_small_and_controller_facing():
    assert set(ContradictionPacket.__dataclass_fields__) == EXPECTED_PACKET_FIELDS
    assert set(ContradictionPacket.__dataclass_fields__).isdisjoint(FORBIDDEN_PACKET_FIELDS)


def test_packets_are_derived_only_from_explicit_observed_signals():
    assert contradiction_packets_from_signals({}) == []
    assert contradiction_packets_from_signals({"engagement": 1.0, "reask": 0.49, "correction": 0.49}) == []

    packets = contradiction_packets_from_signals({"reask": 1.0, "correction": 1.0, "engagement": 0.2})

    assert len(packets) == 2
    assert {packet.predicate_class for packet in packets} == {"framing", "postprocess"}
    assert {packet.independence_group for packet in packets} == {"answer_structure", "output_surface"}


def test_packets_do_not_stay_active_without_current_signal():
    wrapper = _wrapper()

    wrapper._capture_signals({"reask": 1.0})
    assert len(wrapper.current_packets) == 1
    assert wrapper.last_packet_predicates == ("framing",)

    wrapper._capture_signals({})
    assert wrapper.current_packets == []
    assert wrapper.last_packet_predicates == tuple()


def test_distinct_high_authority_pair_requires_distinct_predicates_and_groups():
    framing = _packet("framing", "answer_structure", belief_action="refine", source="behavioral_reask")
    same_predicate = _packet("framing", "output_surface")
    same_group = _packet("postprocess", "answer_structure")
    distinct_pair = _packet("postprocess", "output_surface")
    weak_pair = _packet("postprocess", "output_surface", authority_level=0.50)

    assert not has_distinct_high_authority_pair([framing, same_predicate])
    assert not has_distinct_high_authority_pair([framing, same_group])
    assert has_distinct_high_authority_pair([framing, distinct_pair])
    assert not has_distinct_high_authority_pair([framing, weak_pair])


def test_same_turn_wrapper_stays_local_on_single_signal():
    wrapper = _wrapper()

    reask_scales = wrapper._pre_update_action_scales({"reask": 1.0})
    expected_reask = np.ones_like(reask_scales)
    expected_reask[0] = wrapper.target_scale
    assert np.allclose(reask_scales, expected_reask)
    assert not wrapper.last_global_mode
    assert wrapper.last_local_mode

    correction_scales = wrapper._pre_update_action_scales({"correction": 1.0})
    expected_correction = np.ones_like(correction_scales)
    expected_correction[4] = wrapper.target_scale
    assert np.allclose(correction_scales, expected_correction)
    assert not wrapper.last_global_mode
    assert wrapper.last_local_mode


def test_same_turn_wrapper_does_not_promote_temporal_union_without_same_turn_pair():
    wrapper = _wrapper()

    wrapper._pre_update_action_scales({"reask": 1.0})
    scales = wrapper._pre_update_action_scales({"correction": 1.0})

    expected = np.ones_like(scales)
    expected[4] = wrapper.target_scale
    assert np.allclose(scales, expected)
    assert not wrapper.last_global_mode
    assert wrapper.last_local_mode


def test_same_turn_wrapper_goes_global_only_on_same_turn_pair():
    wrapper = _wrapper()

    scales = wrapper._pre_update_action_scales({"reask": 1.0, "correction": 1.0})

    assert np.allclose(scales, np.full_like(scales, wrapper.global_scale))
    assert wrapper.last_global_mode
    assert not wrapper.last_local_mode
    assert wrapper.action_cooldown == wrapper.global_window
