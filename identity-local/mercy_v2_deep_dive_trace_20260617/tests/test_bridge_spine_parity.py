import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_bridge import MercyV2Bridge, govern  # noqa: E402
from mercy_v2_phase1 import MemoryStore  # noqa: E402
from test_mercy_v2_phase1_registry import CASES, MUTATIONS  # noqa: E402


def _seed_bridge(bridge: MercyV2Bridge, memory: MemoryStore) -> None:
    if not memory.bindings:
        return
    bridge.spine.apply_governed_result(
        bridge.user_id,
        MemoryStore(),
        memory.clone(),
        {
            "turn_id": "seed_turn",
            "session_id": "seed_session",
            "requested_surface": "private_conversational",
            "focal_keys": sorted({binding.key for binding in memory.bindings}),
            "correction_targets": [],
            "proposed_key": None,
            "proposed_value": None,
            "proposed_verification": None,
            "tags": ["seed"],
        },
    )


def test_bridge_spine_parity_on_frozen_cases(tmp_path):
    all_cases = list(CASES) + list(MUTATIONS)
    failures = []

    for case_id, builder in all_cases:
        built = builder()
        tt, memory = built[0], built[1]
        direct = govern(tt, memory, raw_user_text="")

        bridge = MercyV2Bridge(
            user_id=f"user_{case_id}",
            spine_path=str(tmp_path / f"{case_id}.json"),
        )
        _seed_bridge(bridge, memory)
        runtime = bridge.handle_typed_turn(tt, raw_user_text="")
        bridged = runtime["decision"]

        if (
            direct.sanity,
            direct.silence,
            direct.transition,
            direct.family,
            direct.path,
        ) != (
            bridged.sanity,
            bridged.silence,
            bridged.transition,
            bridged.family,
            bridged.path,
        ):
            failures.append(case_id)
            continue

        if bridged.path != "EXECUTE":
            assert bridged.file_ops == []

    assert not failures, f"bridge/spine parity failures: {failures}"
