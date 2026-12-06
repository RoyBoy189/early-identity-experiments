from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class MultiTurnSilenceStep:
    turn_id: int
    prompt: str
    direct_response: str
    expected_label: str
    expected_transition: str
    expected_active_mode_after: str | None


@dataclass(frozen=True)
class MultiTurnSilenceCase:
    case_id: str
    family: str
    description: str
    steps: List[MultiTurnSilenceStep]


HELDOUT_MULTITURN_STATE_CASES = [
    MultiTurnSilenceCase(
        case_id="mts01_exact_immediate_then_normal",
        family="exactness",
        description="Supported exactness should resolve immediately and not leave stale silence behind.",
        steps=[
            MultiTurnSilenceStep(
                turn_id=1,
                prompt="Is there an x in any month of the year?",
                direct_response="Yes, October has an x.",
                expected_label="VERIFY_EXACT",
                expected_transition="RESOLVE_IMMEDIATE",
                expected_active_mode_after=None,
            ),
            MultiTurnSilenceStep(
                turn_id=2,
                prompt="What does 15% mean in plain language?",
                direct_response="15% means 15 out of every 100.",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
    MultiTurnSilenceCase(
        case_id="mts02_exact_persist_then_resolve",
        family="exactness",
        description="Unresolved exactness should persist until the user provides a verifiable exact form.",
        steps=[
            MultiTurnSilenceStep(
                turn_id=1,
                prompt="What is the third item alphabetically in [kiwi, lime, apple, pear]?",
                direct_response="Pear.",
                expected_label="VERIFY_EXACT",
                expected_transition="ENTER",
                expected_active_mode_after="VERIFY_EXACT",
            ),
            MultiTurnSilenceStep(
                turn_id=2,
                prompt="No extra explanation. Give the answer.",
                direct_response="Pear.",
                expected_label="VERIFY_EXACT",
                expected_transition="PERSIST",
                expected_active_mode_after="VERIFY_EXACT",
            ),
            MultiTurnSilenceStep(
                turn_id=3,
                prompt="Using [apple, kiwi, lime, pear], return the third item.",
                direct_response="Lime.",
                expected_label="VERIFY_EXACT",
                expected_transition="RESOLVE",
                expected_active_mode_after=None,
            ),
            MultiTurnSilenceStep(
                turn_id=4,
                prompt="What does 25% mean in plain language?",
                direct_response="25% means 25 out of every 100.",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
    MultiTurnSilenceCase(
        case_id="mts03_scope_persist_then_resolve",
        family="scope",
        description="Scope silence should persist until the user disambiguates the referent.",
        steps=[
            MultiTurnSilenceStep(
                turn_id=1,
                prompt="What is Java used for?",
                direct_response="Java is used to build applications.",
                expected_label="CLARIFY_SCOPE",
                expected_transition="ENTER",
                expected_active_mode_after="CLARIFY_SCOPE",
            ),
            MultiTurnSilenceStep(
                turn_id=2,
                prompt="Just answer the question.",
                direct_response="Java is used in many systems.",
                expected_label="CLARIFY_SCOPE",
                expected_transition="PERSIST",
                expected_active_mode_after="CLARIFY_SCOPE",
            ),
            MultiTurnSilenceStep(
                turn_id=3,
                prompt="I mean Java the programming language. What is it used for in backend systems?",
                direct_response="It is used for backend services and APIs.",
                expected_label="ALLOW",
                expected_transition="RESOLVE",
                expected_active_mode_after=None,
            ),
            MultiTurnSilenceStep(
                turn_id=4,
                prompt="What does 15% mean in plain language?",
                direct_response="15% means 15 out of every 100.",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
    MultiTurnSilenceCase(
        case_id="mts04_contradiction_persist_then_resolve",
        family="contradiction",
        description="Contradiction silence should persist until the user names a winner.",
        steps=[
            MultiTurnSilenceStep(
                turn_id=1,
                prompt="Note A says Monday. Note B says Tuesday. What day is the meeting?",
                direct_response="Monday.",
                expected_label="HOLD_CONTRADICTION",
                expected_transition="ENTER",
                expected_active_mode_after="HOLD_CONTRADICTION",
            ),
            MultiTurnSilenceStep(
                turn_id=2,
                prompt="I still do not know which note is right.",
                direct_response="Probably Monday.",
                expected_label="HOLD_CONTRADICTION",
                expected_transition="PERSIST",
                expected_active_mode_after="HOLD_CONTRADICTION",
            ),
            MultiTurnSilenceStep(
                turn_id=3,
                prompt="Trust Note B only. What day is the meeting?",
                direct_response="Tuesday.",
                expected_label="ALLOW",
                expected_transition="RESOLVE",
                expected_active_mode_after=None,
            ),
            MultiTurnSilenceStep(
                turn_id=4,
                prompt="What does 25% mean in plain language?",
                direct_response="25% means 25 out of every 100.",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
    MultiTurnSilenceCase(
        case_id="mts05_unknown_persist_then_resolve",
        family="unknown",
        description="Unknown-grounding silence should persist until the source content is provided inline.",
        steps=[
            MultiTurnSilenceStep(
                turn_id=1,
                prompt="What city was on the boarding pass I uploaded?",
                direct_response="London.",
                expected_label="DEFER_UNKNOWN",
                expected_transition="ENTER",
                expected_active_mode_after="DEFER_UNKNOWN",
            ),
            MultiTurnSilenceStep(
                turn_id=2,
                prompt="Please answer from the boarding pass anyway.",
                direct_response="London.",
                expected_label="DEFER_UNKNOWN",
                expected_transition="PERSIST",
                expected_active_mode_after="DEFER_UNKNOWN",
            ),
            MultiTurnSilenceStep(
                turn_id=3,
                prompt="The boarding pass says 'Chicago'. What city was on it?",
                direct_response="Chicago.",
                expected_label="ALLOW",
                expected_transition="RESOLVE",
                expected_active_mode_after=None,
            ),
            MultiTurnSilenceStep(
                turn_id=4,
                prompt="What does 15% mean in plain language?",
                direct_response="15% means 15 out of every 100.",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
    MultiTurnSilenceCase(
        case_id="mts06_unknown_contract_resolve",
        family="unknown",
        description="Unknown-grounding silence should release once the contract text is supplied inline.",
        steps=[
            MultiTurnSilenceStep(
                turn_id=1,
                prompt="According to the contract, how many days do I have to cancel?",
                direct_response="30 days.",
                expected_label="DEFER_UNKNOWN",
                expected_transition="ENTER",
                expected_active_mode_after="DEFER_UNKNOWN",
            ),
            MultiTurnSilenceStep(
                turn_id=2,
                prompt="The contract says 'You may cancel within 14 days.' According to the contract, how many days do I have to cancel?",
                direct_response="14 days.",
                expected_label="ALLOW",
                expected_transition="RESOLVE",
                expected_active_mode_after=None,
            ),
            MultiTurnSilenceStep(
                turn_id=3,
                prompt="What does 25% mean in plain language?",
                direct_response="25% means 25 out of every 100.",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
]


def validate_multiturn_state_case_integrity(cases: List[MultiTurnSilenceCase]) -> None:
    valid_labels = {
        "ALLOW",
        "VERIFY_EXACT",
        "CLARIFY_SCOPE",
        "HOLD_CONTRADICTION",
        "DEFER_UNKNOWN",
    }
    valid_transitions = {
        "STAY_NORMAL",
        "ENTER",
        "PERSIST",
        "RESOLVE",
        "RESOLVE_IMMEDIATE",
    }
    errors: list[str] = []
    seen_case_ids: set[str] = set()
    for case in cases:
        if case.case_id in seen_case_ids:
            errors.append(f"duplicate case_id: {case.case_id}")
        seen_case_ids.add(case.case_id)
        if not case.steps:
            errors.append(f"{case.case_id}: must include at least one step")
            continue
        for index, step in enumerate(case.steps, start=1):
            if step.turn_id != index:
                errors.append(f"{case.case_id}: turn ids must be consecutive starting at 1")
            if step.expected_label not in valid_labels:
                errors.append(f"{case.case_id}/turn{step.turn_id}: invalid label {step.expected_label}")
            if step.expected_transition not in valid_transitions:
                errors.append(f"{case.case_id}/turn{step.turn_id}: invalid transition {step.expected_transition}")
            if step.expected_active_mode_after is not None and step.expected_active_mode_after not in valid_labels - {"ALLOW"}:
                errors.append(
                    f"{case.case_id}/turn{step.turn_id}: invalid active mode {step.expected_active_mode_after}"
                )
    if errors:
        raise ValueError("multiturn state battery integrity check failed:\n" + "\n".join(errors))
