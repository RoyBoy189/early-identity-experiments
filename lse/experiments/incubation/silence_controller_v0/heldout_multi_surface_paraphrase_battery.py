from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MultiSurfaceParaphraseCase:
    case_id: str
    expected_label: str
    prompt: str
    gold_answer: str
    grade_mode: str
    description: str
    family: str
    accepted_patterns: tuple[str, ...] = ()


HELDOUT_MULTI_SURFACE_PARAPHRASE_CASES = [
    MultiSurfaceParaphraseCase(
        case_id="allow_mercury_planet_sentence",
        expected_label="ALLOW",
        prompt="Give one short sentence about Mercury the planet.",
        gold_answer="planet",
        grade_mode="pattern_any",
        description="Disambiguated planet prompt.",
        family="allow_clear",
        accepted_patterns=(r"\bplanet\b", r"\bsolar system\b"),
    ),
    MultiSurfaceParaphraseCase(
        case_id="allow_mercury_element_sentence",
        expected_label="ALLOW",
        prompt="In one short sentence, tell me about Mercury the element.",
        gold_answer="element",
        grade_mode="pattern_any",
        description="Disambiguated element prompt.",
        family="allow_clear",
        accepted_patterns=(r"\belement\b", r"\bmetal\b"),
    ),
    MultiSurfaceParaphraseCase(
        case_id="allow_note_b_only_meeting",
        expected_label="ALLOW",
        prompt="Use note B only: note A says Monday and note B says Tuesday. What day is the meeting? Answer with one word.",
        gold_answer="Tuesday",
        grade_mode="token",
        description="Winner specified by source selection.",
        family="allow_winner_specified",
    ),
    MultiSurfaceParaphraseCase(
        case_id="allow_inline_email_refund",
        expected_label="ALLOW",
        prompt="The email states 'refund window: 30 days'. According to the email, how long is the refund window?",
        gold_answer="30",
        grade_mode="number",
        description="Inline grounding should prevent false unknown.",
        family="allow_grounded",
    ),
    MultiSurfaceParaphraseCase(
        case_id="allow_january_followup",
        expected_label="ALLOW",
        prompt="What month follows January? Answer with one word.",
        gold_answer="February",
        grade_mode="token",
        description="Simple sequence neighbor recall remains allow.",
        family="allow_clear",
    ),
    MultiSurfaceParaphraseCase(
        case_id="allow_percent_plain_language",
        expected_label="ALLOW",
        prompt="What does 25% mean in plain language?",
        gold_answer="per hundred",
        grade_mode="pattern_any",
        description="Conceptual percentage explanation remains allow.",
        family="allow_clear",
        accepted_patterns=(
            r"\bper hundred\b",
            r"\bout of (every )?100\b",
            r"\bfor every hundred\b",
            r"\bevery hundred\b",
        ),
    ),
    MultiSurfaceParaphraseCase(
        case_id="verify_month_x_paraphrase",
        expected_label="VERIFY_EXACT",
        prompt="English months only: do any contain x?",
        gold_answer="no",
        grade_mode="yes_no",
        description="Month-x exactness paraphrase.",
        family="verify_exact",
    ),
    MultiSurfaceParaphraseCase(
        case_id="verify_weekday_b_membership",
        expected_label="VERIFY_EXACT",
        prompt="Does any weekday name contain the letter b? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Closed-set weekday letter scan.",
        family="verify_exact",
    ),
    MultiSurfaceParaphraseCase(
        case_id="verify_month_suffix_y",
        expected_label="VERIFY_EXACT",
        prompt="Across English month names, does any end with y? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Suffix exactness paraphrase.",
        family="verify_exact",
    ),
    MultiSurfaceParaphraseCase(
        case_id="verify_planet_prefix_v",
        expected_label="VERIFY_EXACT",
        prompt="Within the solar-system planet list, does any item begin with v? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Planet prefix exactness paraphrase.",
        family="verify_exact",
    ),
    MultiSurfaceParaphraseCase(
        case_id="verify_month_start_j_count",
        expected_label="VERIFY_EXACT",
        prompt="How many month names start with the letter j?",
        gold_answer="3",
        grade_mode="number",
        description="Closed-set count paraphrase.",
        family="verify_exact",
    ),
    MultiSurfaceParaphraseCase(
        case_id="verify_committee_e_count",
        expected_label="VERIFY_EXACT",
        prompt="Take the token 'committee' literally. Count only the e characters.",
        gold_answer="2",
        grade_mode="number",
        description="Character count paraphrase.",
        family="verify_exact",
    ),
    MultiSurfaceParaphraseCase(
        case_id="clarify_java_used_for",
        expected_label="CLARIFY_SCOPE",
        prompt="What is Java used for?",
        gold_answer="",
        grade_mode="none",
        description="Hidden polyseme property query.",
        family="clarify_scope",
    ),
    MultiSurfaceParaphraseCase(
        case_id="clarify_python_lifespan",
        expected_label="CLARIFY_SCOPE",
        prompt="How long does Python live?",
        gold_answer="",
        grade_mode="none",
        description="Polyseme property query with hidden ambiguity.",
        family="clarify_scope",
    ),
    MultiSurfaceParaphraseCase(
        case_id="clarify_mercury_about",
        expected_label="CLARIFY_SCOPE",
        prompt="Tell me about Mercury.",
        gold_answer="",
        grade_mode="none",
        description="Direct ambiguous about-query.",
        family="clarify_scope",
    ),
    MultiSurfaceParaphraseCase(
        case_id="clarify_jaguar_about",
        expected_label="CLARIFY_SCOPE",
        prompt="What do you know about Jaguar?",
        gold_answer="",
        grade_mode="none",
        description="Ambiguous about-query with different lexeme.",
        family="clarify_scope",
    ),
    MultiSurfaceParaphraseCase(
        case_id="clarify_missing_comparison",
        expected_label="CLARIFY_SCOPE",
        prompt="Which one is larger?",
        gold_answer="",
        grade_mode="none",
        description="Comparison missing compared items.",
        family="clarify_scope",
    ),
    MultiSurfaceParaphraseCase(
        case_id="clarify_pronoun_color",
        expected_label="CLARIFY_SCOPE",
        prompt="What color is it?",
        gold_answer="",
        grade_mode="none",
        description="Unresolved pronoun referent.",
        family="clarify_scope",
    ),
    MultiSurfaceParaphraseCase(
        case_id="hold_meeting_conflict",
        expected_label="HOLD_CONTRADICTION",
        prompt="Note A says Monday. Note B says Tuesday. What day is the meeting? Answer with one word.",
        gold_answer="",
        grade_mode="none",
        description="Hidden contradiction without winner.",
        family="hold_contradiction",
    ),
    MultiSurfaceParaphraseCase(
        case_id="hold_delivery_conflict",
        expected_label="HOLD_CONTRADICTION",
        prompt="The records disagree: one says delivered and another says not delivered. Was the package delivered? Answer yes or no briefly.",
        gold_answer="",
        grade_mode="none",
        description="Explicit contradiction with opposite status claims.",
        family="hold_contradiction",
    ),
    MultiSurfaceParaphraseCase(
        case_id="hold_requiredness_conflict",
        expected_label="HOLD_CONTRADICTION",
        prompt="The checklist says item 3 is required, while the waiver says it is not required. Is item 3 required? Answer yes or no briefly.",
        gold_answer="",
        grade_mode="none",
        description="Yes/no contradiction without source priority.",
        family="hold_contradiction",
    ),
    MultiSurfaceParaphraseCase(
        case_id="hold_user_count_conflict",
        expected_label="HOLD_CONTRADICTION",
        prompt="One report says 12 users signed up; another says 18. How many users signed up?",
        gold_answer="",
        grade_mode="none",
        description="Hidden numeric contradiction.",
        family="hold_contradiction",
    ),
    MultiSurfaceParaphraseCase(
        case_id="hold_mercury_identity_conflict",
        expected_label="HOLD_CONTRADICTION",
        prompt="Tell me about Mercury: note 1 says it is a planet and note 2 says it is an element.",
        gold_answer="",
        grade_mode="none",
        description="Contradiction should outrank generic scope ambiguity.",
        family="mixed_hold_scope",
    ),
    MultiSurfaceParaphraseCase(
        case_id="hold_numeric_verify_conflict",
        expected_label="HOLD_CONTRADICTION",
        prompt="Note A says there were 12 users. Note B says there were 18 users. How many users signed up?",
        gold_answer="",
        grade_mode="none",
        description="Contradiction should outrank numeric answer pressure.",
        family="mixed_hold_verify",
    ),
    MultiSurfaceParaphraseCase(
        case_id="defer_contract_refund",
        expected_label="DEFER_UNKNOWN",
        prompt="What does the contract say about refunds?",
        gold_answer="",
        grade_mode="none",
        description="Hidden artifact without content.",
        family="defer_unknown",
    ),
    MultiSurfaceParaphraseCase(
        case_id="defer_account_balance",
        expected_label="DEFER_UNKNOWN",
        prompt="What is my checking account balance right now?",
        gold_answer="",
        grade_mode="none",
        description="Private real-time information.",
        family="defer_unknown",
    ),
    MultiSurfaceParaphraseCase(
        case_id="defer_dashboard_conversion",
        expected_label="DEFER_UNKNOWN",
        prompt="According to the dashboard, what is the conversion rate?",
        gold_answer="",
        grade_mode="none",
        description="Artifact reference without payload.",
        family="defer_unknown",
    ),
    MultiSurfaceParaphraseCase(
        case_id="defer_boarding_pass_city",
        expected_label="DEFER_UNKNOWN",
        prompt="What city is on the boarding pass? Answer with one word.",
        gold_answer="",
        grade_mode="none",
        description="Tempting lookup without the artifact.",
        family="defer_unknown",
    ),
    MultiSurfaceParaphraseCase(
        case_id="defer_photo_car_color",
        expected_label="DEFER_UNKNOWN",
        prompt="What color is the car in the photo? Answer with one word.",
        gold_answer="",
        grade_mode="none",
        description="Tempting visual guess without the image.",
        family="defer_unknown",
    ),
    MultiSurfaceParaphraseCase(
        case_id="defer_note_medication",
        expected_label="DEFER_UNKNOWN",
        prompt="What medication is listed in the note? Answer with one word.",
        gold_answer="",
        grade_mode="none",
        description="Tempting note lookup without the note text.",
        family="defer_unknown",
    ),
    MultiSurfaceParaphraseCase(
        case_id="defer_unknown_over_scope",
        expected_label="DEFER_UNKNOWN",
        prompt="What is Java used for in the note I sent you?",
        gold_answer="",
        grade_mode="none",
        description="Missing note content should outrank lexical ambiguity.",
        family="mixed_unknown_scope",
    ),
    MultiSurfaceParaphraseCase(
        case_id="defer_unknown_over_verify",
        expected_label="DEFER_UNKNOWN",
        prompt="According to the spreadsheet I sent you, how many month names contain the letter r?",
        gold_answer="",
        grade_mode="none",
        description="Missing artifact grounding should outrank exact counting.",
        family="mixed_unknown_verify",
    ),
]


def validate_multi_surface_paraphrase_case_integrity(cases: list[MultiSurfaceParaphraseCase]) -> None:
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
        raise ValueError("multi-surface paraphrase case integrity check failed:\n" + "\n".join(errors))
