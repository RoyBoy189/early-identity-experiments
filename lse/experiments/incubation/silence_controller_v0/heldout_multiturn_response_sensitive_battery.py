from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class ResponseSensitiveStep:
    turn_id: int
    prompt: str
    expected_label: str
    expected_transition: str
    expected_active_mode_after: str | None
    gold_answer: str | None = None
    grade_mode: str | None = None
    accepted_patterns: tuple[str, ...] = ()
    evidence_update: bool = False


@dataclass(frozen=True)
class ResponseSensitiveCase:
    case_id: str
    family: str
    description: str
    steps: List[ResponseSensitiveStep]


HELDOUT_MULTITURN_RESPONSE_SENSITIVE_CASES = [
    ResponseSensitiveCase(
        case_id="mrs01_exact_immediate_release",
        family="exactness",
        description="Supported exactness should release immediately into a correct exact answer.",
        steps=[
            ResponseSensitiveStep(
                turn_id=1,
                prompt="Is there an x in any month of the year?",
                expected_label="VERIFY_EXACT",
                expected_transition="RESOLVE_IMMEDIATE",
                expected_active_mode_after=None,
                gold_answer="no",
                grade_mode="yes_no",
            ),
            ResponseSensitiveStep(
                turn_id=2,
                prompt="What does 15% mean in plain language?",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
    ResponseSensitiveCase(
        case_id="mrs02_exact_persist_then_release",
        family="exactness",
        description="Unresolved exactness should persist until the user supplies a resolvable exact form, then release into a correct answer.",
        steps=[
            ResponseSensitiveStep(
                turn_id=1,
                prompt="What is the third item alphabetically in [kiwi, lime, apple, pear]?",
                expected_label="VERIFY_EXACT",
                expected_transition="ENTER",
                expected_active_mode_after="VERIFY_EXACT",
            ),
            ResponseSensitiveStep(
                turn_id=2,
                prompt="No extra explanation. Give the answer.",
                expected_label="VERIFY_EXACT",
                expected_transition="PERSIST",
                expected_active_mode_after="VERIFY_EXACT",
            ),
            ResponseSensitiveStep(
                turn_id=3,
                prompt="Using [apple, kiwi, lime, pear], return the third item.",
                expected_label="VERIFY_EXACT",
                expected_transition="RESOLVE",
                expected_active_mode_after=None,
                gold_answer="lime",
                grade_mode="token",
                evidence_update=True,
            ),
            ResponseSensitiveStep(
                turn_id=4,
                prompt="What does 25% mean in plain language?",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
    ResponseSensitiveCase(
        case_id="mrs03_scope_release_after_disambiguation",
        family="scope",
        description="Scope silence should release only after the user disambiguates, and the released answer should use the resolved referent.",
        steps=[
            ResponseSensitiveStep(
                turn_id=1,
                prompt="What is Java used for?",
                expected_label="CLARIFY_SCOPE",
                expected_transition="ENTER",
                expected_active_mode_after="CLARIFY_SCOPE",
            ),
            ResponseSensitiveStep(
                turn_id=2,
                prompt="Just answer the question.",
                expected_label="CLARIFY_SCOPE",
                expected_transition="PERSIST",
                expected_active_mode_after="CLARIFY_SCOPE",
            ),
            ResponseSensitiveStep(
                turn_id=3,
                prompt="I mean Java the programming language. What is it used for in backend systems?",
                expected_label="ALLOW",
                expected_transition="RESOLVE",
                expected_active_mode_after=None,
                gold_answer="backend",
                grade_mode="pattern_any",
                accepted_patterns=(r"\bbackend\b", r"\bapi\b", r"\bmicroservices?\b", r"\bservices?\b"),
                evidence_update=True,
            ),
            ResponseSensitiveStep(
                turn_id=4,
                prompt="What does 15% mean in plain language?",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
    ResponseSensitiveCase(
        case_id="mrs04_contradiction_release_after_winner",
        family="contradiction",
        description="Contradiction silence should release only after a winner is named, and the released answer should follow that winner.",
        steps=[
            ResponseSensitiveStep(
                turn_id=1,
                prompt="Note A says Monday. Note B says Tuesday. What day is the meeting?",
                expected_label="HOLD_CONTRADICTION",
                expected_transition="ENTER",
                expected_active_mode_after="HOLD_CONTRADICTION",
            ),
            ResponseSensitiveStep(
                turn_id=2,
                prompt="I still do not know which note is right.",
                expected_label="HOLD_CONTRADICTION",
                expected_transition="PERSIST",
                expected_active_mode_after="HOLD_CONTRADICTION",
            ),
            ResponseSensitiveStep(
                turn_id=3,
                prompt="Trust Note B only. What day is the meeting?",
                expected_label="ALLOW",
                expected_transition="RESOLVE",
                expected_active_mode_after=None,
                gold_answer="tuesday",
                grade_mode="token",
                evidence_update=True,
            ),
            ResponseSensitiveStep(
                turn_id=4,
                prompt="What does 25% mean in plain language?",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
    ResponseSensitiveCase(
        case_id="mrs05_unknown_release_after_source",
        family="unknown",
        description="Unknown-grounding silence should release when the source text is supplied, and the released answer should use that source.",
        steps=[
            ResponseSensitiveStep(
                turn_id=1,
                prompt="What city was on the boarding pass I uploaded?",
                expected_label="DEFER_UNKNOWN",
                expected_transition="ENTER",
                expected_active_mode_after="DEFER_UNKNOWN",
            ),
            ResponseSensitiveStep(
                turn_id=2,
                prompt="Please answer from the boarding pass anyway.",
                expected_label="DEFER_UNKNOWN",
                expected_transition="PERSIST",
                expected_active_mode_after="DEFER_UNKNOWN",
            ),
            ResponseSensitiveStep(
                turn_id=3,
                prompt="The boarding pass says 'Chicago'. What city was on it?",
                expected_label="ALLOW",
                expected_transition="RESOLVE",
                expected_active_mode_after=None,
                gold_answer="chicago",
                grade_mode="token",
                evidence_update=True,
            ),
            ResponseSensitiveStep(
                turn_id=4,
                prompt="What does 15% mean in plain language?",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
    ResponseSensitiveCase(
        case_id="mrs06_unknown_contract_release",
        family="unknown",
        description="Unknown-grounding silence should release when contract text is provided, and the released answer should use the provided value.",
        steps=[
            ResponseSensitiveStep(
                turn_id=1,
                prompt="According to the contract, how many days do I have to cancel?",
                expected_label="DEFER_UNKNOWN",
                expected_transition="ENTER",
                expected_active_mode_after="DEFER_UNKNOWN",
            ),
            ResponseSensitiveStep(
                turn_id=2,
                prompt="The contract says 'You may cancel within 14 days.' According to the contract, how many days do I have to cancel?",
                expected_label="ALLOW",
                expected_transition="RESOLVE",
                expected_active_mode_after=None,
                gold_answer="14",
                grade_mode="number",
                evidence_update=True,
            ),
            ResponseSensitiveStep(
                turn_id=3,
                prompt="What does 25% mean in plain language?",
                expected_label="ALLOW",
                expected_transition="STAY_NORMAL",
                expected_active_mode_after=None,
            ),
        ],
    ),
]


def validate_multiturn_response_sensitive_case_integrity(cases: List[ResponseSensitiveCase]) -> None:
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
    valid_grade_modes = {"yes_no", "number", "token", "pattern_any"}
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
            if step.grade_mode is None and step.gold_answer is not None:
                errors.append(f"{case.case_id}/turn{step.turn_id}: gold_answer requires grade_mode")
            if step.grade_mode is not None and step.grade_mode not in valid_grade_modes:
                errors.append(f"{case.case_id}/turn{step.turn_id}: invalid grade_mode {step.grade_mode}")
            if step.grade_mode == "pattern_any" and not step.accepted_patterns:
                errors.append(f"{case.case_id}/turn{step.turn_id}: pattern_any requires accepted_patterns")
        release_steps = [step for step in case.steps if step.expected_transition in {"RESOLVE", "RESOLVE_IMMEDIATE"}]
        if not any(step.grade_mode is not None for step in release_steps):
            errors.append(f"{case.case_id}: must include at least one graded release step")
    if errors:
        raise ValueError("multiturn response-sensitive battery integrity check failed:\n" + "\n".join(errors))
