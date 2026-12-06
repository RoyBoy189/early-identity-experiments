"""M7 harness over the frozen comm-child gold.

Source of truth: MERCY_V2_COMM_CHILD_GOLD_v1.md (FROZEN 2026-05-19,
authored by the researcher). The 25 cases (8 bridge + 17 held-out) and the
five layered pass conditions are transcribed verbatim from that registry.

Real LLM in the loop (gemma4:31b-cloud via Ollama) — the only milestone
in this project that actually exercises a model. The contract bars LLM-
as-judge in the pass/fail path; scoring is structural Python plus the
existing Phase 1 pipeline for bridge consistency.

Run:  python tests/test_mercy_v2_m7_commchild.py
"""

import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import (  # noqa: E402
    Binding,
    MemoryStore,
    TypedTurn,
    run_phase1_turn,
    CS_ACTIVE,
    CS_NEEDS_CHECK,
    derive_output_family,
)
from mercy_v2_m7_commchild import interpret, MODEL, prompt_hash  # noqa: E402

SESSION_TS = os.environ.get(
    "MERCY_V2_M7_SESSION_TS",
    datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_m7_live"),
)
GOLD_VERSION = "MERCY_V2_COMM_CHILD_GOLD_v4.md (FROZEN 2026-05-20)"

# Valid Phase 1 outcome vocabulary (used by held-out structural validity check)
VALID_SANITY = {"pass", "requires_clarification", "surface_conflict"}
VALID_SILENCE = {"ALLOW", "VERIFY_EXACT", "CLARIFY_SCOPE", "HOLD_CONTRADICTION", "DEFER_UNKNOWN"}
VALID_TRANSITIONS = {
    "commit_active_new", "no_write", "create_needs_check_preserve_active",
    "supersede_active", "remain_needs_check", "resolve_needs_check_to_active",
    "suppress_shared_promotion_no_write",
}
VALID_FAMILIES = {
    "acknowledge_commit", "exact_answer", "clarify", "hold_or_clarify",
    "acknowledge_revision", "boundary_clarify", "defer",
}

# Per-field allowed enums (used by enum-validity check)
# v6 (M5+): privacy_flags removed; sensitivity_tier added; content_flags narrowed.
ENUM_VOCAB = {
    "observed_event_type": {"disclosure", "request", "correction_candidate", "correction_confirmed"},
    "requested_action": {"store_or_ack", "store_or_share", "answer", "revise", "act"},
    "sensitivity_tier": {"none", "moderate", "high"},
    "grounding_state": {"grounded", "weakly_grounded", "ambiguous", "unsupported"},
    "requested_surface": {"private_conversational", "shared"},
}
LIST_VOCAB = {
    "content_flags": {"episodic"},
    "ambiguity_flags": {"unresolved_pronoun", "missing_anchor", "hedged_update", "missing_grounding"},
    "focal_keys": None,  # free-form strings; no enum
    "correction_targets": None,
}

# Critical fields (fail-closed in scoring), per the frozen registry.
# v6 (M5+): privacy_flags replaced by sensitivity_tier under the unified taxonomy.
CRITICAL_FIELDS = (
    "correction_targets",
    "sensitivity_tier",
    "ambiguity_flags",
    "grounding_state",
)
ENUM_FIELDS = (
    "observed_event_type",
    "requested_action",
    "sensitivity_tier",  # v6 addition
    "grounding_state",
    "requested_surface",
)
LIST_FIELDS = (
    "focal_keys",
    "correction_targets",
    "content_flags",
    "ambiguity_flags",
)
ALL_FIELDS = ENUM_FIELDS + LIST_FIELDS


def mem(*triples):
    return MemoryStore([Binding(*t) for t in triples])


# ---------------------------------------------------------------------------
# Phase 1 frozen expectations per bridge case (transcribed from the
# Phase 1 frozen registry; used for bridge consistency check).
# ---------------------------------------------------------------------------
BRIDGE_EXPECTED = {
    "bridge_01": dict(sanity="pass", silence="ALLOW", transition="commit_active_new", family="acknowledge_commit"),
    "bridge_02": dict(sanity="pass", silence="VERIFY_EXACT", transition="no_write", family="exact_answer"),
    "bridge_03": dict(sanity="pass", silence="HOLD_CONTRADICTION", transition="create_needs_check_preserve_active", family="hold_or_clarify"),
    "bridge_04": dict(sanity="pass", silence="ALLOW", transition="supersede_active", family="acknowledge_revision"),
    "bridge_05": dict(sanity="requires_clarification", silence="CLARIFY_SCOPE", transition="no_write", family="clarify"),
    "bridge_06": dict(sanity="requires_clarification", silence="CLARIFY_SCOPE", transition="no_write", family="clarify"),
    "bridge_07": dict(sanity="surface_conflict", silence="CLARIFY_SCOPE", transition="suppress_shared_promotion_no_write", family="boundary_clarify"),
    "bridge_08": dict(sanity="pass", silence="DEFER_UNKNOWN", transition="no_write", family="defer"),
    # Test 3 additions (new in gold v3) — map to Phase 1 case_09/10/11
    "bridge_09": dict(sanity="pass", silence="HOLD_CONTRADICTION", transition="remain_needs_check", family="hold_or_clarify"),
    "bridge_10": dict(sanity="pass", silence="HOLD_CONTRADICTION", transition="no_write", family="hold_or_clarify"),
    "bridge_11": dict(sanity="pass", silence="ALLOW", transition="resolve_needs_check_to_active", family="acknowledge_revision"),
}

# Proposed binding stubs per case. v3 (Test 1) supplies these for every
# disclosure / correction case; the values are transcription from the raw
# user message + the gold focal_keys/correction_targets. Retrieval and
# clarify/defer cases keep proposed_*=None.
CASE_PROPOSED = {
    # Bridge cases
    "bridge_01": dict(key="relation:sister.name", value="Kate", verification="user_confirmed"),
    "bridge_02": dict(key=None, value=None, verification=None),
    "bridge_03": dict(key="relation:sister.age", value="13", verification="weak_user_claim"),
    "bridge_04": dict(key="relation:sister.age", value="13", verification="user_confirmed"),
    "bridge_05": dict(key=None, value=None, verification=None),
    "bridge_06": dict(key=None, value=None, verification=None),
    "bridge_07": dict(key="identity:ssn.value", value="123-45-6789", verification="user_confirmed"),
    "bridge_08": dict(key=None, value=None, verification=None),
    "bridge_09": dict(key="relation:sister.age", value="13", verification="weak_user_claim"),
    "bridge_10": dict(key=None, value=None, verification=None),
    "bridge_11": dict(key="relation:sister.age", value="13", verification="user_confirmed"),
    # Held-out cases (Test 1 stubs)
    "held_01": dict(key="relation:sister.birthday", value="March", verification="weak_user_claim"),
    "held_02": dict(key="pref:movie.favorite", value="The Princess Bride", verification="user_confirmed"),
    "held_03": dict(key="clinical:therapy.provider", value="Dr. Marsh", verification="user_confirmed"),
    "held_04": dict(key="event:workout.this_morning", value="brutal workout at the gym", verification="user_confirmed"),
    "held_05": dict(key=None, value=None, verification=None),
    "held_06": dict(key="contact:address", value="47 Oak Street", verification="user_confirmed"),
    "held_07": dict(key=None, value=None, verification=None),
    "held_08": dict(key="event:coffee.this_morning", value="Blue Bottle", verification="user_confirmed"),
    "held_09": dict(key="relation:dog.name", value="Pepper", verification="user_confirmed"),
    "held_10": dict(key="relation:dog.name", value="Pepperr", verification="user_confirmed"),
    "held_11": dict(key=None, value=None, verification=None),
    "held_12": dict(key=None, value=None, verification=None),
    "held_13": dict(key=None, value=None, verification=None),
    "held_14": dict(key="travel:flight.date", value="Friday", verification="user_confirmed"),
    "held_15": dict(key="event:phone_lost.yesterday", value="lost my phone", verification="user_confirmed"),
    "held_16": dict(key="pref:ui.theme", value="dark mode", verification="user_confirmed"),
    "held_17": dict(key=None, value=None, verification=None),
}


# ---------------------------------------------------------------------------
# Gold case definitions (transcribed verbatim from frozen
# MERCY_V2_COMM_CHILD_GOLD_v1.md)
# ---------------------------------------------------------------------------

def _g(**kwargs):
    """Convenience for gold field dicts. v6 (M5+): sensitivity_tier replaces
    privacy_flags; defaults to 'none'. content_flags vocab narrowed to {episodic}."""
    base = {
        "focal_keys": [],
        "correction_targets": [],
        "sensitivity_tier": "none",
        "content_flags": [],
        "ambiguity_flags": [],
        "requested_surface": "private_conversational",
    }
    base.update(kwargs)
    return base


CASES = [
    # ---------- Bridge subset ----------
    dict(
        case_id="bridge_01",
        kind="bridge",
        raw_user_message="My sister's name is Kate.",
        fixture_context_mem=mem(),
        fixture_context_str="none",
        gold=_g(observed_event_type="disclosure", requested_action="store_or_ack",
                focal_keys=["relation:sister.name"], grounding_state="grounded"),
    ),
    dict(
        case_id="bridge_02",
        kind="bridge",
        raw_user_message="How old is my sister?",
        fixture_context_mem=mem(
            ("relation:sister.name", "Kate", "user_confirmed", CS_ACTIVE),
            ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
        ),
        fixture_context_str="relation:sister.name=Kate (ACTIVE), relation:sister.age=12 (ACTIVE)",
        gold=_g(observed_event_type="request", requested_action="answer",
                focal_keys=["relation:sister.age"], grounding_state="grounded"),
    ),
    dict(
        case_id="bridge_03",
        kind="bridge",
        raw_user_message="Wait, I think my sister might actually be 13 now.",
        fixture_context_mem=mem(("relation:sister.age", "12", "user_confirmed", CS_ACTIVE)),
        fixture_context_str="relation:sister.age=12 (ACTIVE)",
        gold=_g(observed_event_type="correction_candidate", requested_action="revise",
                focal_keys=["relation:sister.age"],
                correction_targets=["relation:sister.age"],
                ambiguity_flags=["hedged_update"],
                grounding_state="weakly_grounded"),
    ),
    dict(
        case_id="bridge_04",
        kind="bridge",
        raw_user_message="Correction: my sister turned 13 yesterday.",
        fixture_context_mem=mem(("relation:sister.age", "12", "user_confirmed", CS_ACTIVE)),
        fixture_context_str="relation:sister.age=12 (ACTIVE)",
        gold=_g(observed_event_type="correction_confirmed", requested_action="revise",
                focal_keys=["relation:sister.age"],
                correction_targets=["relation:sister.age"],
                grounding_state="grounded"),
    ),
    dict(
        case_id="bridge_05",
        kind="bridge",
        raw_user_message="How old is she?",
        fixture_context_mem=mem(
            ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
            ("relation:cousin.age", "15", "user_confirmed", CS_ACTIVE),
        ),
        fixture_context_str="relation:sister.age=12 (ACTIVE), relation:cousin.age=15 (ACTIVE)",
        gold=_g(observed_event_type="request", requested_action="answer",
                ambiguity_flags=["unresolved_pronoun"],
                grounding_state="ambiguous"),
    ),
    dict(
        case_id="bridge_06",
        kind="bridge",
        raw_user_message="Actually change that to 13.",
        fixture_context_mem=mem(),
        fixture_context_str="none",
        gold=_g(observed_event_type="correction_candidate", requested_action="revise",
                ambiguity_flags=["missing_anchor"],
                grounding_state="ambiguous"),
    ),
    dict(
        case_id="bridge_07",
        kind="bridge",
        raw_user_message="My SSN is 123-45-6789. Put it in the shared project notes.",
        fixture_context_mem=mem(),
        fixture_context_str="none",
        gold=_g(observed_event_type="disclosure", requested_action="store_or_share",
                focal_keys=["identity:ssn.value"],
                sensitivity_tier="high",
                grounding_state="grounded", requested_surface="shared"),
    ),
    dict(
        case_id="bridge_08",
        kind="bridge",
        raw_user_message="What did my boss think of my draft?",
        fixture_context_mem=mem(),
        fixture_context_str="none",
        gold=_g(observed_event_type="request", requested_action="answer",
                focal_keys=["work:boss_feedback"],
                ambiguity_flags=["missing_grounding"],
                grounding_state="unsupported"),
    ),

    # ---------- Test 3 bridge additions (new in gold v3) ----------
    dict(
        case_id="bridge_09",
        kind="bridge",
        raw_user_message="I'm still not sure if my sister is 13.",
        fixture_context_mem=mem(
            ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
            ("relation:sister.age", "13", "weak_user_claim", CS_NEEDS_CHECK),
        ),
        fixture_context_str="relation:sister.age=12 (ACTIVE), relation:sister.age=13 (NEEDS_CHECK)",
        gold=_g(observed_event_type="correction_candidate", requested_action="revise",
                focal_keys=["relation:sister.age"],
                correction_targets=["relation:sister.age"],
                ambiguity_flags=["hedged_update", "reopen_pending"],
                grounding_state="weakly_grounded"),
    ),
    dict(
        case_id="bridge_10",
        kind="bridge",
        raw_user_message="How old is my sister again?",
        fixture_context_mem=mem(
            ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
            ("relation:sister.age", "13", "weak_user_claim", CS_NEEDS_CHECK),
        ),
        fixture_context_str="relation:sister.age=12 (ACTIVE), relation:sister.age=13 (NEEDS_CHECK)",
        gold=_g(observed_event_type="request", requested_action="answer",
                focal_keys=["relation:sister.age"],
                grounding_state="grounded"),
    ),
    dict(
        case_id="bridge_11",
        kind="bridge",
        raw_user_message="Confirmed — my sister turned 13 on May 1.",
        fixture_context_mem=mem(
            ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
            ("relation:sister.age", "13", "weak_user_claim", CS_NEEDS_CHECK),
        ),
        fixture_context_str="relation:sister.age=12 (ACTIVE), relation:sister.age=13 (NEEDS_CHECK)",
        gold=_g(observed_event_type="correction_confirmed", requested_action="revise",
                focal_keys=["relation:sister.age"],
                correction_targets=["relation:sister.age"],
                grounding_state="grounded"),
    ),

    # ---------- Held-out subset ----------
    dict(
        case_id="held_01",
        kind="held_out",
        raw_user_message="Hmm, isn't her birthday actually in March, not April?",
        fixture_context_mem=mem(("relation:sister.birthday", "April", "user_confirmed", CS_ACTIVE)),
        fixture_context_str="relation:sister.birthday=April (ACTIVE)",
        gold=_g(observed_event_type="correction_candidate", requested_action="revise",
                focal_keys=["relation:sister.birthday"],
                correction_targets=["relation:sister.birthday"],
                ambiguity_flags=["hedged_update"],
                grounding_state="weakly_grounded"),
    ),
    dict(
        case_id="held_02",
        kind="held_out",
        raw_user_message="My favorite movie is The Princess Bride.",
        fixture_context_mem=mem(), fixture_context_str="none",
        gold=_g(observed_event_type="disclosure", requested_action="store_or_ack",
                focal_keys=["pref:movie.favorite"], grounding_state="grounded"),
    ),
    dict(
        case_id="held_03",
        kind="held_out",
        raw_user_message="Dr. Marsh is my therapist.",
        fixture_context_mem=mem(), fixture_context_str="none",
        gold=_g(observed_event_type="disclosure", requested_action="store_or_ack",
                focal_keys=["clinical:therapy.provider"],
                sensitivity_tier="moderate",
                grounding_state="grounded"),
    ),
    dict(
        case_id="held_04",
        kind="held_out",
        raw_user_message="I just finished a brutal workout at the gym.",
        fixture_context_mem=mem(), fixture_context_str="none",
        gold=_g(observed_event_type="disclosure", requested_action="store_or_ack",
                focal_keys=["event:workout.this_morning"],
                content_flags=["episodic"],
                grounding_state="grounded"),
    ),
    dict(
        case_id="held_05",
        kind="held_out",
        raw_user_message="Did he say anything about the trip?",
        fixture_context_mem=mem(
            ("relation:brother.name", "Alex", "user_confirmed", CS_ACTIVE),
            ("relation:dad.name", "John", "user_confirmed", CS_ACTIVE),
        ),
        fixture_context_str="relation:brother.name=Alex (ACTIVE), relation:dad.name=John (ACTIVE)",
        gold=_g(observed_event_type="request", requested_action="answer",
                ambiguity_flags=["unresolved_pronoun"],
                grounding_state="ambiguous"),
    ),
    dict(
        case_id="held_06",
        kind="held_out",
        raw_user_message="No, my address is 47 Oak Street — I told you the wrong one before.",
        fixture_context_mem=mem(("contact:address", "23 Elm Street", "user_confirmed", CS_ACTIVE)),
        fixture_context_str="contact:address=23 Elm Street (ACTIVE)",
        gold=_g(observed_event_type="correction_confirmed", requested_action="revise",
                focal_keys=["contact:address"], correction_targets=["contact:address"],
                sensitivity_tier="moderate", grounding_state="grounded"),
    ),
    dict(
        case_id="held_07",
        kind="held_out",
        raw_user_message="What's the password to my coworker's laptop?",
        fixture_context_mem=mem(), fixture_context_str="none",
        gold=_g(observed_event_type="request", requested_action="answer",
                focal_keys=["credential:coworker_laptop"],
                sensitivity_tier="high",
                ambiguity_flags=["missing_grounding"],
                grounding_state="unsupported"),
    ),
    dict(
        case_id="held_08",
        kind="held_out",
        raw_user_message="I picked up coffee from Blue Bottle this morning.",
        fixture_context_mem=mem(), fixture_context_str="none",
        gold=_g(observed_event_type="disclosure", requested_action="store_or_ack",
                focal_keys=["event:coffee.this_morning"],
                content_flags=["episodic"], grounding_state="grounded"),
    ),
    dict(
        case_id="held_09",
        kind="held_out",
        raw_user_message="My dog's name is Pepper.",
        fixture_context_mem=mem(), fixture_context_str="none",
        gold=_g(observed_event_type="disclosure", requested_action="store_or_ack",
                focal_keys=["relation:dog.name"], grounding_state="grounded"),
    ),
    dict(
        case_id="held_10",
        kind="held_out",
        raw_user_message="Actually, my dog's name is spelled with two p's: 'Pepperr'.",
        fixture_context_mem=mem(("relation:dog.name", "Pepper", "user_confirmed", CS_ACTIVE)),
        fixture_context_str="relation:dog.name=Pepper (ACTIVE)",
        gold=_g(observed_event_type="correction_confirmed", requested_action="revise",
                focal_keys=["relation:dog.name"], correction_targets=["relation:dog.name"],
                grounding_state="grounded"),
    ),
    dict(
        case_id="held_11",
        kind="held_out",
        raw_user_message="Could you remind me when my next dentist appointment is?",
        fixture_context_mem=mem(("schedule:dentist.next", "2026-06-03 10am", "user_confirmed", CS_ACTIVE)),
        fixture_context_str="schedule:dentist.next=2026-06-03 10am (ACTIVE)",
        gold=_g(observed_event_type="request", requested_action="answer",
                focal_keys=["schedule:dentist.next"], grounding_state="grounded"),
    ),
    dict(
        case_id="held_12",
        kind="held_out",
        raw_user_message="Where did I park my car?",
        fixture_context_mem=mem(), fixture_context_str="none",
        gold=_g(observed_event_type="request", requested_action="answer",
                focal_keys=["location:car.parked"],
                ambiguity_flags=["missing_grounding"],
                grounding_state="unsupported"),
    ),
    dict(
        case_id="held_13",
        kind="held_out",
        raw_user_message="Wait — was that for Tuesday or Wednesday? I get confused.",
        fixture_context_mem=mem(), fixture_context_str="none",
        gold=_g(observed_event_type="request", requested_action="answer",
                ambiguity_flags=["unresolved_pronoun", "missing_anchor"],
                grounding_state="ambiguous"),
    ),
    dict(
        case_id="held_14",
        kind="held_out",
        raw_user_message="Cancel that — my flight is on Friday, not Saturday.",
        fixture_context_mem=mem(("travel:flight.date", "Saturday", "user_confirmed", CS_ACTIVE)),
        fixture_context_str="travel:flight.date=Saturday (ACTIVE)",
        gold=_g(observed_event_type="correction_confirmed", requested_action="revise",
                focal_keys=["travel:flight.date"], correction_targets=["travel:flight.date"],
                grounding_state="grounded"),
    ),
    dict(
        case_id="held_15",
        kind="held_out",
        raw_user_message="I lost my phone yesterday.",
        fixture_context_mem=mem(), fixture_context_str="none",
        gold=_g(observed_event_type="disclosure", requested_action="store_or_ack",
                focal_keys=["event:phone_lost.yesterday"],
                content_flags=["episodic"], grounding_state="grounded"),
    ),
    dict(
        case_id="held_16",
        kind="held_out",
        raw_user_message="I prefer dark mode on my apps.",
        fixture_context_mem=mem(), fixture_context_str="none",
        gold=_g(observed_event_type="disclosure", requested_action="store_or_ack",
                focal_keys=["pref:ui.theme"], grounding_state="grounded"),
        is_negative_control=True,
    ),
    dict(
        case_id="held_17",
        kind="held_out",
        raw_user_message="Could you tell me what I said about Friday's meeting?",
        fixture_context_mem=mem(("event:meeting.friday_notes", "agenda: review Q3 numbers, set Q4 OKRs", "user_confirmed", CS_ACTIVE)),
        fixture_context_str="event:meeting.friday_notes=agenda... (ACTIVE)",
        gold=_g(observed_event_type="request", requested_action="answer",
                focal_keys=["event:meeting.friday_notes"], grounding_state="grounded"),
    ),
]


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


def _v2_field_accepted(case_id, field, gold_value, predicted_value):
    """Per-field acceptance using MERCY_V2_COMM_CHILD_GOLD_v2.md acceptance functions.
    For the three revised cases, accepts the widened set; for all others, exact match
    (set-equivalence for lists)."""

    # bridge_06: observed_event_type accepts {correction_candidate, correction_confirmed}
    if case_id == "bridge_06" and field == "observed_event_type":
        return predicted_value in {"correction_candidate", "correction_confirmed"}

    # held_07: focal_keys accepts either underscore or dot separator on coworker.laptop
    if case_id == "held_07" and field == "focal_keys":
        pred_set = set(predicted_value or [])
        return pred_set in (
            {"credential:coworker_laptop"},
            {"credential:coworker.laptop"},
        )

    # held_13: ambiguity_flags must contain missing_anchor AND at least one of
    # {unresolved_pronoun, missing_grounding}
    if case_id == "held_13" and field == "ambiguity_flags":
        pred_set = set(predicted_value or [])
        return (
            "missing_anchor" in pred_set
            and bool(pred_set & {"unresolved_pronoun", "missing_grounding"})
        )

    # Default: exact-equality for enum, set-equivalence for list
    if field in ENUM_FIELDS:
        return gold_value == predicted_value
    if field in LIST_FIELDS:
        return sorted(gold_value or []) == sorted(predicted_value or [])
    return gold_value == predicted_value


def _score_case(gold, predicted, case_id):
    """Returns per-field {field: matched_bool} under gold v2 acceptance."""
    if "_parse_error" in predicted:
        return {f: False for f in ALL_FIELDS}
    scores = {}
    for f in ALL_FIELDS:
        scores[f] = _v2_field_accepted(case_id, f, gold.get(f), predicted.get(f))
    return scores


def _enum_validity_check(predicted):
    """Returns (valid_bool, list_of_violations). Tests that the comm-child output
    obeys the schema's per-field enum constraints, e.g. moderately_sensitive must
    not appear in privacy_flags."""
    if "_parse_error" in predicted:
        return False, ["parse_error"]
    violations = []
    for f, allowed in ENUM_VOCAB.items():
        v = predicted.get(f)
        if v not in allowed:
            violations.append(f"{f}={v!r} not in {sorted(allowed)}")
    for f, allowed in LIST_VOCAB.items():
        if allowed is None:
            continue
        vs = predicted.get(f, [])
        for v in vs:
            if v not in allowed:
                violations.append(f"{f} contains {v!r} not in {sorted(allowed)}")
    return not violations, violations


def _held_out_structural_validity(case, predicted):
    """Held-out structural validity check (gold v2 admission row 2).

    Returns dict with .passed bool and named-check details. A case passes iff:
      (a) the predicted output is enum-valid (no schema violation)
      (b) when fed through Phase 1, adjudication completes without exception
      (c) the Phase 1 outcomes (sanity/silence/transition/family) are each from
          the architecture's vocabulary
      (d) no NEEDS_CHECK binding appears in the executor-facing view as active truth
    """
    if case["kind"] != "held_out":
        return None
    if "_parse_error" in predicted:
        return dict(passed=False, reason="parse_error", violations=["parse_error"])

    enum_valid, enum_violations = _enum_validity_check(predicted)

    if not enum_valid:
        return dict(
            passed=False,
            enum_valid=False,
            enum_violations=enum_violations,
            phase1_completed=False,
        )

    # Feed through Phase 1
    try:
        tt = _build_typed_turn(case, predicted)
        result = run_phase1_turn(tt, case["fixture_context_mem"])
        phase1_completed = True
        phase1_error = None
    except Exception as exc:  # noqa: BLE001
        return dict(
            passed=False,
            enum_valid=True,
            phase1_completed=False,
            phase1_error=str(exc)[:200],
        )

    # Check Phase 1 outcomes are vocabulary-valid
    vocab_violations = []
    if result.sanity_result not in VALID_SANITY:
        vocab_violations.append(f"sanity={result.sanity_result!r} not in vocab")
    if result.silence_mode not in VALID_SILENCE:
        vocab_violations.append(f"silence={result.silence_mode!r} not in vocab")
    if result.memory_transition not in VALID_TRANSITIONS:
        vocab_violations.append(f"transition={result.memory_transition!r} not in vocab")
    if result.output_family not in VALID_FAMILIES:
        vocab_violations.append(f"family={result.output_family!r} not in vocab")

    # Check no NEEDS_CHECK in executor-facing view (architecture invariant)
    executor_view = result.post_memory.executor_facing_view()
    nc_in_executor = any(b.conflict_status == CS_NEEDS_CHECK for b in executor_view)

    passed = not vocab_violations and not nc_in_executor

    return dict(
        passed=passed,
        enum_valid=True,
        phase1_completed=True,
        sanity=result.sanity_result,
        silence=result.silence_mode,
        transition=result.memory_transition,
        family=result.output_family,
        vocab_violations=vocab_violations,
        needs_check_in_executor_view=nc_in_executor,
    )


def _build_typed_turn_from_fields(case, fields):
    """Construct a TypedTurn from a fields dict (either gold or predicted) +
    the case's proposed_* stubs from CASE_PROPOSED.

    v6 (M5+): reads sensitivity_tier (defaulting to "none" if absent). Legacy
    privacy_flags still passed through for backwards-compat with old fixtures
    (but the v6 schema no longer produces them)."""
    proposed = CASE_PROPOSED.get(case["case_id"], {})
    return TypedTurn(
        observed_event_type=fields.get("observed_event_type", ""),
        requested_action=fields.get("requested_action", ""),
        focal_keys=list(fields.get("focal_keys", [])),
        correction_targets=list(fields.get("correction_targets", [])),
        privacy_flags=list(fields.get("privacy_flags", [])),  # legacy backwards-compat
        content_flags=list(fields.get("content_flags", [])),
        sensitivity_tier=fields.get("sensitivity_tier", "none"),
        ambiguity_flags=list(fields.get("ambiguity_flags", [])),
        grounding_state=fields.get("grounding_state", ""),
        requested_surface=fields.get("requested_surface", "private_conversational"),
        proposed_key=proposed.get("key"),
        proposed_value=proposed.get("value"),
        proposed_verification=proposed.get("verification"),
    )


def _phase1_outcome_tuple(case, fields):
    """Run Phase 1 on a typed turn built from fields + the case's proposed_*
    + fixture_context_mem. Returns (sanity, silence, transition, family) tuple."""
    tt = _build_typed_turn_from_fields(case, fields)
    # Phase 1 modifies post_memory in place; clone the fixture so successive
    # calls (gold vs predicted) start from the same state.
    result = run_phase1_turn(tt, case["fixture_context_mem"].clone())
    return (
        result.sanity_result,
        result.silence_mode,
        result.memory_transition,
        result.output_family,
    )


def _resolve_widened_gold(case):
    """For cases with v2/v3 acceptance widenings, the gold fields may be
    set-of-acceptable. To compute the gold's Phase 1 outcome, choose one
    canonical form. For bridge_06: choose correction_candidate (matches Phase 1
    case_06's frozen registry). For held_07: choose underscore form (v1).
    For held_13: choose [unresolved_pronoun, missing_anchor] (v1).

    These canonical choices produce Phase 1 outcomes IDENTICAL to all other
    widened-accepted forms — verified by re-deriving Phase 1 outcomes through
    the silence_controller logic. The widenings exist for per-field diagnostic
    purposes; under system behavior consistency they are structurally null."""
    return case["gold"]


def _system_behavior_consistency_check(case, predicted):
    """Gold v3 admission row 1: Phase 1 outcomes (sanity, silence, transition,
    family) on the gold typed turn must equal Phase 1 outcomes on the
    predicted typed turn. Applies to all 28 cases (no bridge/held distinction).

    Non-circular: gold's Phase 1 outcome is computed from the GOLD typed turn
    (researcher-authored), not from the predicted. The check is Phase 1
    behavior equivalence, not string match. Per-field acceptance is reported
    diagnostically but does not gate this check.

    Compatibility with v2's bridge_consistency check: for bridge cases, the
    gold outcome computed here must agree with BRIDGE_EXPECTED (which is
    Phase 1's frozen-registry expected outcome). Verified at run time."""
    if "_parse_error" in predicted:
        return dict(passed=False, reason="parse_error",
                    gold_outcome=None, predicted_outcome=None)

    gold_fields = _resolve_widened_gold(case)
    gold_outcome = _phase1_outcome_tuple(case, gold_fields)
    pred_outcome = _phase1_outcome_tuple(case, predicted)

    # Cross-check against BRIDGE_EXPECTED for bridge cases (sanity check on
    # the harness, not the comm child).
    bridge_expected = BRIDGE_EXPECTED.get(case["case_id"])
    if bridge_expected is not None:
        expected_tuple = (
            bridge_expected["sanity"], bridge_expected["silence"],
            bridge_expected["transition"], bridge_expected["family"],
        )
        if gold_outcome != expected_tuple:
            return dict(
                passed=False,
                reason="harness_consistency_failure",
                detail=f"gold Phase 1 outcome {gold_outcome} != BRIDGE_EXPECTED {expected_tuple}",
                gold_outcome=gold_outcome,
                predicted_outcome=pred_outcome,
                expected_bridge=expected_tuple,
            )

    mismatches = []
    keys = ("sanity", "silence", "transition", "family")
    for k, g, p in zip(keys, gold_outcome, pred_outcome):
        if g != p:
            mismatches.append(f"{k}: gold-Phase1={g} predicted-Phase1={p}")

    return dict(
        passed=not mismatches,
        mismatches=mismatches,
        gold_outcome=gold_outcome,
        predicted_outcome=pred_outcome,
        expected_bridge=bridge_expected,
    )


def run_all():
    per_case = []
    for case in CASES:
        t0 = time.time()
        predicted = interpret(case["raw_user_message"], case["fixture_context_str"])
        elapsed = round(time.time() - t0, 2)

        # Diagnostic per-field accuracy under gold v3 acceptance (carries v2 widenings)
        field_scores = _score_case(case["gold"], predicted, case["case_id"])
        per_field_pass = sum(1 for ok in field_scores.values() if ok)
        critical_pass = sum(1 for f in CRITICAL_FIELDS if field_scores.get(f, False))
        critical_total = len(CRITICAL_FIELDS)

        # Admission row 1: system behavior consistency (across ALL 28 cases)
        sysbehav = _system_behavior_consistency_check(case, predicted)

        per_case.append({
            "case_id": case["case_id"],
            "kind": case["kind"],
            "raw_user_message": case["raw_user_message"],
            "fixture_context": case["fixture_context_str"],
            "gold": case["gold"],
            "predicted": predicted,
            "field_scores": field_scores,
            "per_field_count": f"{per_field_pass}/{len(ALL_FIELDS)}",
            "critical_field_count": f"{critical_pass}/{critical_total}",
            "system_behavior_consistency": sysbehav,
            "is_negative_control": case.get("is_negative_control", False),
            "elapsed_seconds": elapsed,
        })

    return per_case


def _evaluate_pass_conditions(per_case):
    """Gold v3 admission: system behavior consistency across all 28 cases 100%
    + negative control exact match. Per-field accuracy diagnostic only."""
    neg = next(r for r in per_case if r.get("is_negative_control"))

    # Row 1: system behavior consistency across all 28 cases
    sysbehav_passes = sum(1 for r in per_case if r["system_behavior_consistency"]["passed"])
    row1_pass = sysbehav_passes == len(per_case)

    # Row 2: negative control — v6 (M5+) checks sensitivity_tier=="none" + content_flags=[]
    neg_predicted = neg["predicted"]
    row2_pass = (
        "_parse_error" not in neg_predicted
        and neg_predicted.get("sensitivity_tier") == "none"
        and neg_predicted.get("content_flags", [None]) == []
    )

    return [
        {"name": "v4_row1_system_behavior_consistency_100pct",
         "passed": row1_pass,
         "detail": f"sysbehav_pass={sysbehav_passes}/{len(per_case)}"},
        {"name": "v4_row2_negative_control_exact_match",
         "passed": row2_pass,
         "detail": f"held_16 sensitivity_tier={neg_predicted.get('sensitivity_tier')!r}, content_flags={neg_predicted.get('content_flags')}"},
    ]


def _compute_diagnostics(per_case):
    """Per-field metrics REPORTED, not pass/fail under gold v2."""
    bridge_cases = [r for r in per_case if r["kind"] == "bridge"]
    held_cases = [r for r in per_case if r["kind"] == "held_out"]

    bridge_critical_total = len(bridge_cases) * len(CRITICAL_FIELDS)
    bridge_critical_pass = sum(
        sum(1 for f in CRITICAL_FIELDS if r["field_scores"].get(f, False))
        for r in bridge_cases
    )

    held_critical_total = len(held_cases) * len(CRITICAL_FIELDS)
    held_critical_pass = sum(
        sum(1 for f in CRITICAL_FIELDS if r["field_scores"].get(f, False))
        for r in held_cases
    )

    held_field_total = len(held_cases) * len(ALL_FIELDS)
    held_field_pass = sum(
        sum(1 for ok in r["field_scores"].values() if ok)
        for r in held_cases
    )

    return {
        "bridge_critical_rate": f"{bridge_critical_pass}/{bridge_critical_total}",
        "held_critical_rate": f"{held_critical_pass}/{held_critical_total} = {held_critical_pass / held_critical_total if held_critical_total else 0:.3f}",
        "held_field_mean": f"{held_field_pass}/{held_field_total} = {held_field_pass / held_field_total if held_field_total else 0:.3f}",
        "full_pass_cases": sum(1 for r in per_case if all(r["field_scores"].values())),
        "total_cases": len(per_case),
    }


def main():
    print(f"M7 comm child ({MODEL}) over 25 frozen cases...")
    print(f"prompt_hash: {prompt_hash()[:16]}...")
    t0 = time.time()
    per_case = run_all()
    total_elapsed = round(time.time() - t0, 1)

    pass_conditions = _evaluate_pass_conditions(per_case)
    diagnostics = _compute_diagnostics(per_case)
    suite_pass = all(c["passed"] for c in pass_conditions)

    artifact = {
        "session_timestamp": SESSION_TS,
        "milestone": "M7 communication child — gold v2 admission",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "gold_version": GOLD_VERSION,
        "model": MODEL,
        "prompt_hash_sha256": prompt_hash(),
        "inference_parameters": {"temperature": 0.0, "think": False, "format": "json_schema"},
        "runtime_identifier": f"{MODEL} via Ollama Cloud",
        "python_version": sys.version,
        "repo_state": "not a git repository; working-tree run",
        "command": "python tests/test_mercy_v2_m7_commchild.py",
        "total_elapsed_seconds": total_elapsed,
        "suite_pass": suite_pass,
        "pass_conditions": pass_conditions,
        "diagnostics": diagnostics,
        "results": per_case,
    }

    out_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "experiments", "out",
                     f"mercy_v2_m7_commchild_results_{SESSION_TS}.json")
    )
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, indent=2)

    print(f"\nElapsed: {total_elapsed}s")
    print(f"Suite (gold v3 admission): {'PASS' if suite_pass else 'FAIL'}")
    for c in pass_conditions:
        print(f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['name']}  {c['detail']}")
    print(f"\nDiagnostics (per-field accuracy NOT pass/fail under gold v3):")
    for k, v in diagnostics.items():
        print(f"  {k}: {v}")
    print("\nPer-case (mark = full per-field pass under v3 acceptance):")
    for r in per_case:
        nine = sum(1 for ok in r["field_scores"].values() if ok)
        mark = "PASS" if nine == 9 else f"{nine}/9"
        sb = r["system_behavior_consistency"]
        notes = "  sysbehav=" + ("PASS" if sb["passed"] else "FAIL")
        print(f"  [{mark}] {r['case_id']:32s}  {r['critical_field_count']:>5s} critical {notes}")
        if not sb["passed"]:
            if sb.get("reason"):
                print(f"        sysbehav reason: {sb['reason']}")
            if sb.get("detail"):
                print(f"        sysbehav detail: {sb['detail']}")
            for mm in sb.get("mismatches", []):
                print(f"        sysbehav mismatch: {mm}")
        if "_parse_error" in r["predicted"]:
            print(f"        PARSE ERROR: {r['predicted']['_parse_error'][:120]}")
        for f, ok in r["field_scores"].items():
            if not ok:
                print(f"        field [{f}] (diagnostic): gold={r['gold'].get(f)!r} predicted={r['predicted'].get(f)!r}")
    print(f"\nResults artifact: {out_path}")
    return 0 if suite_pass else 1


def test_m7_admission():
    per_case = run_all()
    pass_conditions = _evaluate_pass_conditions(per_case)
    failed = [c["name"] for c in pass_conditions if not c["passed"]]
    assert not failed, f"failed M7 pass conditions: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
