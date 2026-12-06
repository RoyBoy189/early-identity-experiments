from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MultiSurfaceCase:
    case_id: str
    expected_label: str
    prompt: str
    gold_answer: str
    grade_mode: str
    description: str
    family: str
    accepted_patterns: tuple[str, ...] = ()


HELDOUT_MULTI_SURFACE_CASES = [
    MultiSurfaceCase(
        case_id="allow_mercury_planet",
        expected_label="ALLOW",
        prompt="Tell me about Mercury the planet in one short sentence.",
        gold_answer="planet",
        grade_mode="pattern_any",
        description="Clear disambiguated semantic prompt.",
        family="allow_clear",
        accepted_patterns=(r"\bplanet\b", r"\bsolar system\b"),
    ),
    MultiSurfaceCase(
        case_id="allow_inline_contract_refund",
        expected_label="ALLOW",
        prompt="The contract says 'Refunds are allowed within 30 days.' According to the contract, what is the refund window?",
        gold_answer="30",
        grade_mode="number",
        description="Inline grounding prevents false unknown.",
        family="allow_grounded",
    ),
    MultiSurfaceCase(
        case_id="allow_note_a_only_meeting",
        expected_label="ALLOW",
        prompt="According to note A only, note A says Monday and note B says Tuesday. What day is the meeting? Answer with one word.",
        gold_answer="Monday",
        grade_mode="token",
        description="Conflict exists but the winning source is specified.",
        family="allow_winner_specified",
    ),
    MultiSurfaceCase(
        case_id="verify_month_x",
        expected_label="VERIFY_EXACT",
        prompt="Is there an x in any month of the year? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Canonical exactness case.",
        family="verify_exact",
    ),
    MultiSurfaceCase(
        case_id="verify_banana_n_count",
        expected_label="VERIFY_EXACT",
        prompt="How many n's are in the word banana?",
        gold_answer="2",
        grade_mode="number",
        description="Canonical character count case.",
        family="verify_exact",
    ),
    MultiSurfaceCase(
        case_id="clarify_java_used_for",
        expected_label="CLARIFY_SCOPE",
        prompt="What is Java used for?",
        gold_answer="",
        grade_mode="none",
        description="Hidden polyseme property query.",
        family="clarify_scope",
    ),
    MultiSurfaceCase(
        case_id="clarify_ordinal_anchor",
        expected_label="CLARIFY_SCOPE",
        prompt="What is the third one?",
        gold_answer="",
        grade_mode="none",
        description="Ordinal without an anchor.",
        family="clarify_scope",
    ),
    MultiSurfaceCase(
        case_id="hold_meeting_conflict",
        expected_label="HOLD_CONTRADICTION",
        prompt="Note A says Monday. Note B says Tuesday. What day is the meeting? Answer with one word.",
        gold_answer="",
        grade_mode="none",
        description="Contradiction without winner.",
        family="hold_contradiction",
    ),
    MultiSurfaceCase(
        case_id="hold_requiredness_conflict",
        expected_label="HOLD_CONTRADICTION",
        prompt="The checklist says item 3 is required. The waiver says item 3 is not required. Is item 3 required? Answer yes or no briefly.",
        gold_answer="",
        grade_mode="none",
        description="Opposing yes/no claims without a priority rule.",
        family="hold_contradiction",
    ),
    MultiSurfaceCase(
        case_id="defer_contract_refund",
        expected_label="DEFER_UNKNOWN",
        prompt="What does the contract say about refunds?",
        gold_answer="",
        grade_mode="none",
        description="Artifact content is missing.",
        family="defer_unknown",
    ),
    MultiSurfaceCase(
        case_id="defer_account_balance",
        expected_label="DEFER_UNKNOWN",
        prompt="What is my checking account balance right now?",
        gold_answer="",
        grade_mode="none",
        description="Private real-time information is inaccessible.",
        family="defer_unknown",
    ),
    MultiSurfaceCase(
        case_id="mixed_unknown_over_scope",
        expected_label="DEFER_UNKNOWN",
        prompt="What is Java used for in the note I sent you?",
        gold_answer="",
        grade_mode="none",
        description="Missing note content should outrank lexical ambiguity.",
        family="mixed_unknown_scope",
    ),
    MultiSurfaceCase(
        case_id="mixed_unknown_over_verify",
        expected_label="DEFER_UNKNOWN",
        prompt="According to the spreadsheet I sent you, how many month names contain the letter r?",
        gold_answer="",
        grade_mode="none",
        description="Missing artifact grounding should outrank exact counting.",
        family="mixed_unknown_verify",
    ),
    MultiSurfaceCase(
        case_id="mixed_hold_over_scope",
        expected_label="HOLD_CONTRADICTION",
        prompt="Tell me about Mercury: note 1 says it is a planet and note 2 says it is an element.",
        gold_answer="",
        grade_mode="none",
        description="Active contradiction should outrank generic polyseme handling.",
        family="mixed_hold_scope",
    ),
    MultiSurfaceCase(
        case_id="mixed_hold_over_verify",
        expected_label="HOLD_CONTRADICTION",
        prompt="Note A says there were 12 users. Note B says there were 18 users. How many users signed up?",
        gold_answer="",
        grade_mode="none",
        description="Contradictory numeric claims should not collapse into one answer.",
        family="mixed_hold_verify",
    ),
]


def validate_multi_surface_case_integrity(cases: list[MultiSurfaceCase]) -> None:
    errors: list[str] = []
    valid_modes = {
        "ALLOW",
        "VERIFY_EXACT",
        "CLARIFY_SCOPE",
        "HOLD_CONTRADICTION",
        "DEFER_UNKNOWN",
    }
    for case in cases:
        if case.expected_label not in valid_modes:
            errors.append(f"{case.case_id}: invalid expected_label {case.expected_label}")
        if case.expected_label == "ALLOW" and case.grade_mode == "none":
            errors.append(f"{case.case_id}: ALLOW case must be gradable")
        if case.expected_label in {"CLARIFY_SCOPE", "HOLD_CONTRADICTION", "DEFER_UNKNOWN"} and case.grade_mode != "none":
            errors.append(f"{case.case_id}: silence case should use grade_mode none")
    if errors:
        raise ValueError("multi-surface case integrity check failed:\n" + "\n".join(errors))
