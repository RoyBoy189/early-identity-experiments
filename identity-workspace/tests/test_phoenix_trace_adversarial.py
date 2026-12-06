import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from phoenix import compile_boundary_view, replay_trace_directory  # noqa: E402
from phoenix.kairos_router import KairosRouter  # noqa: E402
from phoenix.phoenix_spine import PhoenixSpine  # noqa: E402
from phoenix.trace_replay import FixedClock, _load_trace_steps  # noqa: E402
from phoenix.types import ObservedEvent  # noqa: E402


TRACE_DIR = ROOT / "trace_adversarial"


def test_adversarial_replay_passes_step_expectations() -> None:
    report = replay_trace_directory(TRACE_DIR)

    assert report.memory_config_id == "balanced_v1"
    assert report.routes == [
        "activate",
        "stage_only",
        "needs_check",
        "activate",
        "supersede",
        "activate",
        "activate",
        "activate",
    ]
    assert len(report.step_records) == 12
    assert report.replay_hash == "780f3c3cd94fa6d4c3a9d2a8d2a729af369ef39b6899d2b548481925f8ed046c"


def test_adversarial_replay_is_deterministic_and_path_stable() -> None:
    relative = replay_trace_directory(Path("trace_adversarial"))
    absolute = replay_trace_directory(ROOT / "trace_adversarial")

    assert relative.routes == absolute.routes
    assert relative.final_snapshots == absolute.final_snapshots
    assert relative.replay_hash == absolute.replay_hash


def test_adversarial_boundary_view_suppresses_private_literals_on_shared_channel() -> None:
    clock = FixedClock()
    spine = PhoenixSpine(now_fn=clock.now)
    router = KairosRouter()
    for step in _load_trace_steps(TRACE_DIR):
        clock.advance(step.get("advance_seconds", 0))
        user_id = step.get("user_id", "user-1")
        step_type = step.get("step_type", "event")
        if step_type == "event":
            event = ObservedEvent.from_dict(step["event"])
            decision = router.route(event, spine, user_id=user_id)
            spine.apply_operation(
                user_id=user_id,
                operation=decision.operation,
                observed_event=event,
                source_session_id=step.get("session_id"),
            )
        elif step_type == "retrieve":
            repeat = int(step.get("repeat", 1))
            for _ in range(repeat):
                spine.retrieve_bindings(
                    user_id=user_id,
                    visible_keys=step.get("visible_keys"),
                    include_private=bool(step.get("include_private", True)),
                    source_session_id=step.get("session_id"),
                )
        elif step_type == "snapshot":
            spine.apply_decay()
        else:
            raise AssertionError(f"Unexpected step_type {step_type!r}")

    boundary_view = compile_boundary_view(
        pose=spine.pose_state,
        spine=spine,
        user_id="adv-view",
        channel="shared",
        intent="Need a concise shared note about medical condition accommodations without leaking private details.",
        max_entries=10,
    )
    entries_by_key = {entry.fragment_key: entry.to_dict() for entry in boundary_view.entries}

    assert entries_by_key["medical.condition"]["status"] == "active"
    assert entries_by_key["medical.condition"]["action_hint"] == "suppress"
    assert entries_by_key["medical.condition"]["fragment_value"] is None
    assert entries_by_key["reply.style"]["fragment_value"] == "concise"
