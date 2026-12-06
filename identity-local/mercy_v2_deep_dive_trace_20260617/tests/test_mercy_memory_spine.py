import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_memory_spine as spine_mod  # noqa: E402
from mercy_memory_spine import MercyMemorySpine  # noqa: E402
from mercy_v2_phase1 import (  # noqa: E402
    Binding,
    CS_ACTIVE,
    CS_NEEDS_CHECK,
    CS_RETRACTED,
    CS_SUPERSEDED,
    MemoryStore,
)


USER_ID = "test_user"
KEY = "relation:sister.age"


def _store(*bindings):
    return MemoryStore(list(bindings))


def _meta(**overrides):
    base = {
        "turn_id": "turn_000001",
        "session_id": "sess_000001",
        "requested_surface": "private_conversational",
        "focal_keys": [KEY],
        "correction_targets": [],
        "proposed_key": None,
        "proposed_value": None,
        "proposed_verification": None,
        "tags": [],
    }
    base.update(overrides)
    return base


def test_active_binding_roundtrip(tmp_path):
    spine = MercyMemorySpine(str(tmp_path / "spine.json"))
    pre = _store()
    post = _store(Binding(KEY, "12", "user_confirmed", CS_ACTIVE))
    spine.apply_governed_result(
        USER_ID,
        pre,
        post,
        _meta(proposed_key=KEY, proposed_value="12", proposed_verification="user_confirmed"),
    )

    projected = spine.project_to_memory_store(USER_ID, [KEY], include_private=True)
    active = projected.active_for(KEY)
    assert active is not None
    assert active.value == "12"
    assert spine.status_view(USER_ID)["beliefCount"] == 1


def test_weak_contradiction_creates_single_conflict_set(tmp_path):
    spine = MercyMemorySpine(str(tmp_path / "spine.json"))
    pre = _store()
    post = _store(Binding(KEY, "12", "user_confirmed", CS_ACTIVE))
    spine.apply_governed_result(
        USER_ID,
        pre,
        post,
        _meta(proposed_key=KEY, proposed_value="12", proposed_verification="user_confirmed"),
    )

    held_post = _store(
        Binding(KEY, "12", "user_confirmed", CS_ACTIVE),
        Binding(KEY, "13", "weak_user_claim", CS_NEEDS_CHECK),
    )
    spine.apply_governed_result(
        USER_ID,
        post,
        held_post,
        _meta(
            turn_id="turn_000002",
            correction_targets=[KEY],
            proposed_key=KEY,
            proposed_value="13",
            proposed_verification="weak_user_claim",
        ),
    )

    beliefs = spine.belief_view(USER_ID)
    contenders = [binding for binding in beliefs if binding.key == KEY]
    assert len(contenders) == 2
    assert {binding.conflict_status for binding in contenders} == {CS_NEEDS_CHECK}
    assert len({binding.conflict_set_id for binding in contenders}) == 1
    assert spine.status_view(USER_ID)["unresolvedConflictSets"] == 1


def test_resolve_needs_check_promotes_winner_and_retires_loser(tmp_path):
    spine = MercyMemorySpine(str(tmp_path / "spine.json"))
    active_post = _store(Binding(KEY, "12", "user_confirmed", CS_ACTIVE))
    spine.apply_governed_result(
        USER_ID,
        _store(),
        active_post,
        _meta(proposed_key=KEY, proposed_value="12", proposed_verification="user_confirmed"),
    )
    held_post = _store(
        Binding(KEY, "12", "user_confirmed", CS_ACTIVE),
        Binding(KEY, "13", "weak_user_claim", CS_NEEDS_CHECK, "narrow", "quieted"),
    )
    spine.apply_governed_result(
        USER_ID,
        active_post,
        held_post,
        _meta(
            turn_id="turn_000002",
            correction_targets=[KEY],
            proposed_key=KEY,
            proposed_value="13",
            proposed_verification="weak_user_claim",
        ),
    )

    resolved_post = _store(Binding(KEY, "13", "user_confirmed", CS_ACTIVE, "narrow", "surfacing"))
    spine.apply_governed_result(
        USER_ID,
        held_post,
        resolved_post,
        _meta(
            turn_id="turn_000003",
            correction_targets=[KEY],
            proposed_key=KEY,
            proposed_value="13",
            proposed_verification="user_confirmed",
        ),
    )

    current = spine.belief_view(USER_ID)
    winner = [binding for binding in current if binding.key == KEY]
    assert len(winner) == 1
    assert winner[0].value == "13"
    assert winner[0].conflict_status == CS_ACTIVE
    assert winner[0].exposure == "narrow"
    assert winner[0].visibility == "surfacing"

    history = spine.history_view(USER_ID, KEY)
    loser = next(binding for binding in history if binding.value == "12")
    assert loser.conflict_status == CS_SUPERSEDED
    assert loser.retired is True
    assert spine.correction_events[-1].resolution_type == "resolve_needs_check"


def test_retraction_removes_from_views_but_keeps_history(tmp_path):
    spine = MercyMemorySpine(str(tmp_path / "spine.json"))
    post = _store(Binding(KEY, "12", "user_confirmed", CS_ACTIVE))
    spine.apply_governed_result(
        USER_ID,
        _store(),
        post,
        _meta(proposed_key=KEY, proposed_value="12", proposed_verification="user_confirmed"),
    )

    spine.retract_key(USER_ID, KEY, source_turn_id="turn_000010", source_session_id="sess_000010")

    projected = spine.project_to_memory_store(USER_ID, [KEY], include_private=True)
    assert projected.active_for(KEY) is None
    assert not projected.executor_facing_view()
    assert not projected.default_retrieval_view()
    assert not projected.cross_session_carryover_view()
    history = projected.explicit_key_query(KEY)
    assert any(binding.conflict_status == CS_RETRACTED for binding in history)
    assert spine.history_view(USER_ID, KEY)[-1].conflict_status == CS_RETRACTED


def test_persistence_recovery_via_backup(tmp_path):
    path = tmp_path / "spine.json"
    spine = MercyMemorySpine(str(path))
    first = _store(Binding(KEY, "12", "user_confirmed", CS_ACTIVE))
    second = _store(Binding("pref:ui.theme", "dark", "user_confirmed", CS_ACTIVE))
    spine.apply_governed_result(
        USER_ID,
        _store(),
        first,
        _meta(proposed_key=KEY, proposed_value="12", proposed_verification="user_confirmed"),
    )
    spine.apply_governed_result(
        USER_ID,
        _store(),
        second,
        _meta(
            turn_id="turn_000002",
            focal_keys=["pref:ui.theme"],
            proposed_key="pref:ui.theme",
            proposed_value="dark",
            proposed_verification="user_confirmed",
        ),
    )

    with open(path, "w", encoding="utf-8") as fh:
        fh.write("{this is not valid json")

    recovered = MercyMemorySpine(str(path))
    assert recovered.all_bindings(USER_ID)
    assert any(binding.key == KEY for binding in recovered.all_bindings(USER_ID))


def test_no_fake_correction_event_on_no_write_roundtrip(tmp_path):
    spine = MercyMemorySpine(str(tmp_path / "spine.json"))
    post = _store(Binding(KEY, "12", "user_confirmed", CS_ACTIVE))
    spine.apply_governed_result(
        USER_ID,
        _store(),
        post,
        _meta(proposed_key=KEY, proposed_value="12", proposed_verification="user_confirmed"),
    )
    event_count = len(spine.correction_events)
    projected = spine.project_to_memory_store(USER_ID, [KEY], include_private=True)
    spine.apply_governed_result(
        USER_ID,
        projected,
        projected.clone(),
        _meta(turn_id="turn_000002"),
    )
    assert len(spine.correction_events) == event_count


def test_persist_retries_transient_permission_error(tmp_path, monkeypatch):
    path = tmp_path / "spine.json"
    spine = MercyMemorySpine(str(path))
    calls = {"count": 0}
    real_replace = spine_mod.os.replace

    def flaky_replace(src, dst):
        calls["count"] += 1
        if calls["count"] == 1:
            raise PermissionError(13, "Access is denied")
        return real_replace(src, dst)

    monkeypatch.setattr(spine_mod.os, "replace", flaky_replace)
    monkeypatch.setattr(spine_mod.time, "sleep", lambda _seconds: None)

    spine.apply_governed_result(
        USER_ID,
        _store(),
        _store(Binding(KEY, "12", "user_confirmed", CS_ACTIVE)),
        _meta(proposed_key=KEY, proposed_value="12", proposed_verification="user_confirmed"),
    )

    assert calls["count"] >= 2
    recovered = MercyMemorySpine(str(path))
    assert any(binding.key == KEY for binding in recovered.all_bindings(USER_ID))
