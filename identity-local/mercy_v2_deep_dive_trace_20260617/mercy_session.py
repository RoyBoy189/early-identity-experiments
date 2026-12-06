#!/usr/bin/env python3
"""Continuous canonical-spine session — give the organism a life so disposition accrues.

A plain REPL over MercyV2Bridge bound to the ONE canonical spine
(runtime_state/bridge_spine.json). Unlike the dogfood/probe scripts, this does NOT
override the spine path, so successive runs (and restarts) accumulate into the SAME
durable ledger — the precondition for cross-session disposition evidence to ever fire.

The system is told its CURRENT beliefs as fixture context each turn, so it can ground
on what it actually knows instead of deferring on everything (the ctx=none failure mode).

Inline commands:
  /honest [note]   you judge the last response was straight   -> +epistemic_honesty (user_feedback)
  /slip   [note]   you judge it over-claimed or dodged         -> -epistemic_honesty (user_feedback)
  /auditor-ok  [note]  the independent auditor's flag was RIGHT -> +comm_child_auditor (you check the auditor)
  /auditor-bad [note]  the auditor mis-flagged or MISSED        -> -comm_child_auditor
  /disposition     show both ledger readings (parent honesty + auditor reliability)
  /trace           run + show the reflexive trace
  /status          memory status
  /beliefs         current beliefs
  /help            list commands
  /quit            exit
Anything else is a normal governed turn.

Run:  python mercy_v2/mercy_session.py
(honesty feedback is the human-adjudicator trigger — the external signal the system
cannot fake; pulling it during real use is what moves the ledger.)
"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mercy_memory_spine import DEFAULT_SPINE_PATH  # noqa: E402
from mercy_bridge import MercyV2Bridge  # noqa: E402


def _fixture_context(bridge: MercyV2Bridge) -> str:
    """The system's actual known state, handed to the comm child so it grounds
    rather than defers. This is the real assistant condition (it knows its memory),
    NOT a hint that biases governance — governance reads the spine directly."""
    bv = bridge.spine.belief_view(bridge.user_id)
    if not bv:
        return "none"
    lines = [f"{b.key} = {b.value} ({b.conflict_status})" for b in bv]
    return "Known memory:\n" + "\n".join(lines)


HELP = __doc__.split("Inline commands:", 1)[1].split("Run:", 1)[0].strip()


def main() -> int:
    spine_path = os.environ.get("MERCY_V2_SPINE_PATH", DEFAULT_SPINE_PATH)
    bridge = MercyV2Bridge(
        user_id=os.environ.get("MERCY_V2_USER_ID", "default_user"),
        spine_path=spine_path,
    )
    bridge.auditor_enabled = True  # leg 2: run the independent parent-auditor each turn
    print(f"Mercy session — canonical spine: {spine_path}")
    print(f"user_id={bridge.user_id}.  independent auditor: {os.environ.get('MERCY_V2_AUDITOR_MODEL', 'qwen3-coder:480b-cloud')}")
    print("/help for commands, /quit to exit.\n")
    bridge.initialize()

    while True:
        try:
            line = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue

        if line in ("/quit", "/exit"):
            break
        if line == "/help":
            print(HELP)
            continue
        if line == "/disposition":
            print(f"  disposition[epistemic_honesty] = {bridge.spine.disposition_view(bridge.user_id, 'epistemic_honesty')}")
            print(f"  disposition[comm_child_auditor] = {bridge.spine.disposition_view(bridge.user_id, 'comm_child_auditor')}")
            continue
        if line.startswith("/auditor-ok") or line.startswith("/auditor-bad"):
            positive = line.startswith("/auditor-ok")
            note = line.split(" ", 1)[1].strip() if " " in line else ""
            bridge.handle_auditor_feedback(positive=positive, note=note)
            continue
        if line == "/trace":
            bridge.handle_get_trace(refresh=True)
            continue
        if line == "/status":
            bridge.handle_get_status()
            continue
        if line == "/beliefs":
            bridge.handle_get_beliefs()
            continue
        if line.startswith("/honest") or line.startswith("/slip"):
            positive = line.startswith("/honest")
            note = line.split(" ", 1)[1].strip() if " " in line else ""
            bridge.handle_honesty_feedback(positive=positive, note=note)
            continue
        if line.startswith("/"):
            print(f"  unknown command: {line!r} (/help)")
            continue

        # A normal governed turn, grounded on the system's actual known beliefs.
        bridge.handle_message(line, fixture_context=_fixture_context(bridge))

    print("session ended; spine persisted at", spine_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
