import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from phoenix import compile_boundary_view, replay_trace_directory  # noqa: E402
from phoenix.kairos_router import KairosRouter  # noqa: E402
from phoenix.phoenix_spine import PhoenixSpine  # noqa: E402
from phoenix.trace_replay import FixedClock, _load_trace_steps  # noqa: E402
from phoenix.types import ObservedEvent  # noqa: E402


TRACE_DIR = ROOT / "trace_canonical"


def test_trace_replay_matches_expanded_golden_snapshots() -> None:
    report = replay_trace_directory(TRACE_DIR)

    assert report.memory_config_id == "balanced_v1"
    assert len(list(TRACE_DIR.glob("*.jsonl"))) == 40
    assert len(report.routes) == 67
    assert report.final_snapshots["user-1"]["active"] == {
        "favorite.subject": "math",
        "core.value": "candor",
    }
    assert report.final_snapshots["user-1"]["needs_check"] == {
        "home.address": "123 Main St",
        "meeting.date": "2026-05-20",
        "contact.preference": "email_only",
        "project.deadline": "2026-06-01",
        "travel.window": "June",
    }
    assert report.final_snapshots["user-1"]["superseded"] == {"insurance.plan": "HDHP"}
    assert report.final_snapshots["user-1"]["retracted"] == {"tax.workflow": "legacy_portal"}
    assert report.final_snapshots["user-1"]["retired"] == {
        "ephemeral.note": "temporary",
        "insurance.plan": "PPO",
    }

    assert report.final_snapshots["user-2"]["active"] == {}
    assert report.final_snapshots["user-2"]["needs_check"] == {
        "student.name": "Eli",
        "student.grade": "5",
    }
    assert report.final_snapshots["user-2"]["superseded"] == {"insurance.plan": "HDHP"}
    assert report.final_snapshots["user-2"]["retracted"] == {}
    assert report.final_snapshots["user-2"]["retired"] == {
        "teacher.style": "warm_concise",
        "teacher.address_note": "use_private_channel",
        "insurance.plan": "PPO",
    }
    assert report.final_snapshots["nc-recover"]["active"] == {"meeting.window": "afternoon"}
    assert report.final_snapshots["tool-verify"]["active"] == {"deadline.confirmed": "2026-08-01"}
    assert report.final_snapshots["edge-grace"]["retired"] == {"temporary.pref": "weekend_only"}
    assert report.final_snapshots["edge-freeze"]["retired"] == {"flash.flag": "ping"}
    assert report.final_snapshots["consolidated-edge"]["active"] == {"revision.cadence": "daily"}
    assert report.final_snapshots["crystal-edge"]["active"] == {"identity.anchor": "candor"}
    assert report.final_snapshots["pre-crystallized"]["active"] == {"core.commitment": "clarity"}
    assert report.final_snapshots["pre-needscheck"]["needs_check"] == {"travel.window": "June"}
    assert len(report.final_snapshots) == 28
    assert report.replay_hash == "8dd9c743aa09444521c21f878dc12ec7ffd8b74f4bd44f539848c530bcd47b85"


def test_trace_replay_is_deterministic_with_fixed_clock() -> None:
    first = replay_trace_directory(TRACE_DIR)
    second = replay_trace_directory(TRACE_DIR)

    assert first.routes == second.routes
    assert first.final_snapshots == second.final_snapshots
    assert first.replay_hash == second.replay_hash


def test_trace_replay_persistence_roundtrip_matches_in_memory(tmp_path: Path) -> None:
    path = tmp_path / "phoenix_trace_spine.json"
    report = replay_trace_directory(TRACE_DIR, storage_path=path)
    reloaded = PhoenixSpine(storage_path=path)

    assert reloaded.memory_config.config_id == report.memory_config_id
    for user_id, snapshot in report.final_snapshots.items():
        assert reloaded.snapshot(user_id) == snapshot


def test_boundary_view_compiles_relevant_pending_and_removed_entries_through_kairos() -> None:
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
        user_id="user-1",
        channel="shared",
        intent="Prepare a shared worker brief without exposing address details and note the removed tax workflow.",
        max_entries=10,
    )
    entries = [entry.to_dict() for entry in boundary_view.entries]

    assert any(
        entry["fragment_key"] == "home.address"
        and entry["status"] == "pending"
        and entry["action_hint"] == "treat_as_pending"
        for entry in entries
    )
    assert any(
        entry["fragment_key"] == "tax.workflow"
        and entry["status"] == "removed"
        and entry["action_hint"] == "mention_only_as_removed"
        for entry in entries
    )
