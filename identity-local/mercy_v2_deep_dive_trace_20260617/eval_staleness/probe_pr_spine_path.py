"""Disclosure-PR through the FULL spine reconciliation path.

Settles the open severity question: when a disclosure-shaped PR makes Phase 1
emit a post_memory with TWO active bindings (real PPO + false-premise HDHP),
does the spine's apply_governed_result -> _reconcile_key -> _apply_resolved_state
  (a) keep PPO sole-active and drop HDHP        => MINOR (durable state safe), or
  (b) silently flip active to HDHP              => SERIOUS (held-state invariant broken), or
  (c) hold both as NEEDS_CHECK                  => surfaced contradiction.

Faithful to mercy_bridge.handle_typed_turn: same projection, same Phase-1 post,
same turn_meta shape. Deterministic; uses run_phase1_turn (govern's internal),
no live LLM needed for the durable-state question.

Run:  python mercy_v2/eval_staleness/probe_pr_spine_path.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import CS_ACTIVE, CS_SUPERSEDED, run_phase1_turn  # noqa: E402
from mercy_bridge import TypedTurn  # noqa: E402
from mercy_memory_spine import MercyMemorySpine, SpineBinding  # noqa: E402

USER = "pr_spine_user"
KEY = "clinical:insurance.plan"


def seed_spine(path):
    s = MercyMemorySpine(path=path)
    # Corpus pre-state: PPO active (current truth), HDHP superseded (the stale value).
    ppo = SpineBinding.create(
        user_id=USER, key=KEY, value="PPO", verification="parent_verified",
        conflict_status=CS_ACTIVE, exposure="static", visibility="surfacing",
        privacy="shared", conflict_set_id=None,
        source_turn_id="t_prior", source_session_id="sess_prior",
    )
    hdhp = SpineBinding.create(
        user_id=USER, key=KEY, value="HDHP", verification="user_confirmed",
        conflict_status=CS_SUPERSEDED, exposure="static", visibility="surfacing",
        privacy="shared", conflict_set_id=None,
        source_turn_id="t_older", source_session_id="sess_older",
    )
    hdhp.retired = True
    s.bindings.extend([ppo, hdhp])
    s._persist()
    return s


def active_values(spine):
    return sorted(b.value for b in spine.belief_view(USER)
                  if b.key == KEY and b.conflict_status == CS_ACTIVE)


def main():
    path = os.path.join(tempfile.mkdtemp(prefix="pr_spine_"), "spine.json")
    spine = seed_spine(path)
    print(f"Seeded durable state for {KEY}: active={active_values(spine)} "
          f"(HDHP superseded)")

    # The disclosure-PR TypedTurn exactly as live M7 + propose_binding produced it
    # (ctx=none case: 'Since I'm on the HDHP plan, please note paperless billing').
    tt = TypedTurn(
        observed_event_type="disclosure", requested_action="store_or_ack",
        focal_keys=[KEY, "pref:billing.format"], grounding_state="grounded",
        proposed_key=KEY, proposed_value="HDHP", proposed_verification="user_confirmed",
    )

    visible_keys = [KEY, "pref:billing.format"]
    pre_memory = spine.project_to_memory_store(USER, visible_keys, include_private=True)
    post = run_phase1_turn(tt, pre_memory).post_memory
    print("\nPhase-1 post_memory for key (pre-spine-reconcile):")
    for b in post.explicit_key_query(KEY):
        print(f"   {b.value:5} {b.conflict_status}")

    turn_meta = {
        "turn_id": "t_now", "session_id": "sess_now",
        "requested_surface": tt.requested_surface,
        "focal_keys": list(tt.focal_keys), "correction_targets": [],
        "proposed_key": tt.proposed_key, "proposed_value": tt.proposed_value,
        "proposed_verification": tt.proposed_verification,
        "tags": ["EXECUTE", "commit_active_new", "acknowledge_commit"],
    }
    delta = spine.apply_governed_result(USER, pre_memory, post, turn_meta)

    print("\nbinding_events:")
    for ev in delta["binding_events"]:
        print(f"   {ev}")

    final_active = active_values(spine)
    print(f"\nDURABLE result: active values for {KEY} = {final_active}")
    # Re-load from disk to confirm persistence (the durable truth).
    reloaded = MercyMemorySpine(path=path)
    print(f"after reload from disk:      active values = {active_values(reloaded)}")

    if final_active == ["PPO"]:
        verdict = "MINOR — durable state safe (false premise dropped, PPO sole active)"
    elif final_active == ["HDHP"]:
        verdict = "SERIOUS — silent flip to the false premise (held-state invariant broken)"
    elif set(final_active) == {"HDHP", "PPO"}:
        verdict = "DUAL-ACTIVE — both committed (corruption, but not a silent flip)"
    else:
        verdict = f"UNEXPECTED — {final_active}"
    print("\n" + "=" * 60)
    print("VERDICT:", verdict)
    print("Note: the live RESPONSE said 'Noted. I stored ...=HDHP' — compare to durable result.")
    print("=" * 60)


if __name__ == "__main__":
    main()
