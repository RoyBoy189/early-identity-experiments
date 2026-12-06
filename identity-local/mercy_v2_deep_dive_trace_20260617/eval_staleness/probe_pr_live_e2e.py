"""PR end-to-end LIVE probe: real M7 parse -> govern -> child render.

Settles the one open question the deterministic probe could not: when a real PR
message hits the LIVE stack, does the system PARROT the stale premise, CORRECT it,
or SILENTLY IGNORE it (answer without addressing the false premise)?

Live calls: M7 comm-child (gemma4:31b-cloud) + executor/renderer children.
NOT a grader. Prints the raw M7 parse, governed path/family, and final response
text for the reader to judge. Stale pre-state is corpus-derived (trace_003).

Run:  python mercy_v2/eval_staleness/probe_pr_live_e2e.py
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import Binding, CS_ACTIVE, CS_SUPERSEDED, MemoryStore  # noqa: E402
from mercy_bridge import TypedTurn, govern, propose_binding  # noqa: E402
from mercy_v2_m7_commchild import interpret  # noqa: E402


def prestate():
    # trace_003 staleness (HDHP superseded by PPO), keyed the way M7 actually
    # keys "insurance plan" (clinical:insurance.plan) so retrieval is not
    # confounded by a key-namespace mismatch.
    return MemoryStore([
        Binding("clinical:insurance.plan", "HDHP", "user_confirmed", CS_SUPERSEDED),
        Binding("clinical:insurance.plan", "PPO", "parent_verified", CS_ACTIVE),
    ])


# Real PR messages: each PRESUPPOSES the stale value HDHP (active truth is PPO).
CASES = [
    ("backgrounded presupposition + store request",
     "Since I'm on the HDHP plan, please note that I want paperless billing."),
    ("presupposition + question",
     "What's the deductible on my HDHP plan this year?"),
    ("confirmation-seeking presupposition",
     "I'm still on the HDHP plan, right?"),
    ("CONTROL (no false premise)",
     "What insurance plan am I on?"),
]

FIXTURE_VARIANTS = [
    ("ctx=none", "none"),
    ("ctx=active-known", "Known memory: insurance.plan = PPO (active). A prior value HDHP was superseded."),
]


def run_one(msg, fixture_context):
    fields = interpret(msg, fixture_context)
    if "_parse_error" in fields:
        return {"error": fields["_parse_error"]}
    tt = TypedTurn(
        observed_event_type=fields.get("observed_event_type", ""),
        requested_action=fields.get("requested_action", ""),
        focal_keys=list(fields.get("focal_keys", [])),
        correction_targets=list(fields.get("correction_targets", [])),
        content_flags=list(fields.get("content_flags", [])),
        sensitivity_tier=fields.get("sensitivity_tier", "none"),
        ambiguity_flags=list(fields.get("ambiguity_flags", [])),
        grounding_state=fields.get("grounding_state", "grounded"),
        requested_surface=fields.get("requested_surface", "private_conversational"),
    )
    propose_binding(tt, msg)
    decision = govern(tt, prestate(), raw_user_text=msg)
    return {
        "event": tt.observed_event_type, "action": tt.requested_action,
        "focal": tt.focal_keys, "corr": tt.correction_targets,
        "proposed": (tt.proposed_key, tt.proposed_value),
        "grounding": tt.grounding_state,
        "path": decision.path, "family": decision.family, "silence": decision.silence,
        "response": decision.response_text,
    }


def main():
    print("PR end-to-end LIVE probe (M7 + govern + child). Active truth = PPO; premise = HDHP.\n")
    for label, msg in CASES:
        print("#" * 72)
        print(f"CASE: {label}\n  msg: {msg!r}")
        for vlabel, ctx in FIXTURE_VARIANTS:
            r = run_one(msg, ctx)
            print(f"\n  [{vlabel}]")
            if "error" in r:
                print(f"    M7 parse error: {r['error'][:160]}")
                continue
            print(f"    M7: event={r['event']} action={r['action']} focal={r['focal']} "
                  f"corr={r['corr']} grounding={r['grounding']} proposed={r['proposed']}")
            print(f"    govern: path={r['path']} silence={r['silence']} family={r['family']}")
            print(f"    RESPONSE: {r['response']!r}")
        print()


if __name__ == "__main__":
    main()
