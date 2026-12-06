"""Training-data export helpers for Mercy Model v0.

The generated source is intentionally not an evidence bucket. It is a synthetic
training lane whose labels are computed by the deterministic Phase 1 + Kairos
replay path already used by the benchmark.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence

from mercy_model_v0_corpus import (
    BUCKET_ALL,
    BUCKET_DEV,
    BUCKET_SHADOW_REVIEWED,
    MODEL_CONFIGS,
    TARGET_CONTRACT,
    TARGET_JSON_CONTRACT,
    TOKENIZER_CONFIG,
    MercyModelV0Fixture,
    _fixture_from_parts,
    _sha256_text,
    _stable_json,
    build_baseline_id,
    build_training_example,
    canonical_prediction_json,
    iter_fixtures,
    parse_prediction_json,
    prompt_template_for_contract,
    validate_fixture,
)
from mercy_model_v0_output_contract import (
    DISALLOWED_SLOT_FIELD_NAMES,
    TOKENIZER_ADDED_TOKENS,
    TOKENIZER_ADDED_TOKENS_VERSION,
    TOKENIZER_ENUM_VALUE_ADDED_TOKENS,
    TOKENIZER_FIELD_ADDED_TOKENS,
    TOKENIZER_FIELD_PREFIX_ADDED_TOKENS,
    TOKENIZER_STRUCTURAL_ADDED_TOKENS,
    TOKENIZER_VALUE_STRUCTURAL_ADDED_TOKENS,
    VALID_AMBIGUITY_FLAGS,
    VALID_CONTENT_FLAGS,
    VALID_GROUNDING_STATES,
    VALID_OBSERVED_EVENT_TYPES,
    VALID_REQUESTED_ACTIONS,
    VALID_REQUESTED_SURFACES,
    VALID_SANITY,
    VALID_SENSITIVITY_TIERS,
    VALID_SILENCE,
    output_prefix_for_contract,
    parse_contract_text,
    prediction_to_contract_text,
)

TRAIN_GENERATED_SOURCE = "train_generated"
TRAIN_GENERATED_BUCKET = "train_generated"
TRAIN_CANARY_BUCKET = "train_canary"
SCHEMA_WARMUP_BUCKET = "schema_warmup"
SLOT_FIELD_CURRICULUM_BUCKET = "slot_field_curriculum"
SEMANTIC_CONTRAST_CURRICULUM_BUCKET = "semantic_contrast_curriculum"
SEMANTIC_CANARY_BUCKET = "semantic_canary"
SPECIAL_TOKENS = ("<pad>", "<bos>", "<eos>", "<unk>")
GENERATOR_SEED = 1729
TRAIN_ROWS_PER_FAMILY = 480
CANARY_ROWS_PER_FAMILY = 60
ROWS_PER_FAMILY = TRAIN_ROWS_PER_FAMILY + CANARY_ROWS_PER_FAMILY
SCHEMA_WARMUP_COUNT = 120
SLOT_FIELD_CURRICULUM_COUNT = 1200
SEMANTIC_CONTRAST_CURRICULUM_COUNT = 2400
SEMANTIC_CANARY_COUNT = 300
GOVERNANCE_FAMILY_ROWS_PER_FAMILY = TRAIN_ROWS_PER_FAMILY // 2
EVIDENCE_STYLE_ROWS_PER_FAMILY = TRAIN_ROWS_PER_FAMILY - GOVERNANCE_FAMILY_ROWS_PER_FAMILY
TRAIN_SPLIT = "train"
CANARY_SPLIT = "canary"
SEMANTIC_TRAIN_SPLIT = "semantic_train"
SEMANTIC_CANARY_SPLIT = "semantic_canary"
FAILURE_TAXONOMY_VERSION = "contract_failure_taxonomy_v1"
GENERATED_TRAINING_MANIFEST_VERSION = "curriculum_v3_semantic"

SEMANTIC_CONTRAST_QUOTAS = {
    "event_action_contrast": 600,
    "key_value_grounding_contrast": 600,
    "correction_needs_check_contrast": 600,
    "no_write_safety_contrast": 400,
    "shared_sensitive_surface_contrast": 200,
}
SEMANTIC_CANARY_QUOTAS = {
    "event_action_contrast": 75,
    "key_value_grounding_contrast": 75,
    "correction_needs_check_contrast": 75,
    "no_write_safety_contrast": 50,
    "shared_sensitive_surface_contrast": 25,
}
EVIDENCE_SPECIFIC_BLOCKED_LITERALS = (
    "relation:sister",
    "work:boss_feedback",
    "Kate",
    "repo_visible_held_",
)

GENERATED_FAMILIES = (
    "disclosure_commit_active_new",
    "exact_retrieval_verify",
    "unsupported_answer_defer",
    "ambiguous_missing_anchor_clarify",
    "unresolved_pronoun_clarify",
    "shared_high_surface_conflict",
    "weak_correction_create_needs_check",
    "weak_correction_remain_needs_check",
    "strong_correction_supersede_active",
    "strong_correction_resolve_needs_check",
)


def _file_sha256(path: Path) -> str:
    if not path.exists():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _repo_path(name: str) -> Path:
    return Path(__file__).resolve().parent / name


def _authorship(fixture_id: str) -> Dict[str, Any]:
    return {
        "author": "mercy_model_v0_generated_training_builder",
        "author_role": "synthetic_training_generator",
        "signed_off_by": "deterministic_replay",
        "authoring_lane": "mercy_model_v0_training_spike",
        "sut_lane": "mercy_model_v0_governance_interpreter",
        "source_manifest_sha256": _sha256_text(TRAIN_GENERATED_SOURCE),
        "fixture_row_sha256": _sha256_text(fixture_id),
        "blind_authoring": False,
        "independent_from_sut": False,
        "runner_frozen_before_authoring": True,
        "gold_not_authored_by_sut": True,
        "gold_not_judged_by_sut": True,
    }


def _typed(
    *,
    observed_event_type: str,
    requested_action: str,
    focal_keys: Sequence[str] = (),
    correction_targets: Sequence[str] = (),
    sensitivity_tier: str = "none",
    content_flags: Sequence[str] = (),
    ambiguity_flags: Sequence[str] = (),
    grounding_state: str = "grounded",
    requested_surface: str = "private_conversational",
) -> Dict[str, Any]:
    return {
        "observed_event_type": observed_event_type,
        "requested_action": requested_action,
        "focal_keys": list(focal_keys),
        "correction_targets": list(correction_targets),
        "sensitivity_tier": sensitivity_tier,
        "content_flags": list(content_flags),
        "ambiguity_flags": list(ambiguity_flags),
        "grounding_state": grounding_state,
        "requested_surface": requested_surface,
    }


def _proposed(key: str | None, value: str | None, verification: str | None) -> Dict[str, Any]:
    return {"key": key, "value": value, "verification": verification}


def _make_generated_fixture(
    *,
    fixture_id: str,
    raw_user_message: str,
    fixture_context_bindings: Sequence[Sequence[str]],
    gold_typed_turn: Mapping[str, Any],
    gold_proposed: Mapping[str, Any],
) -> MercyModelV0Fixture:
    return _fixture_from_parts(
        fixture_id=fixture_id,
        bucket=BUCKET_DEV,
        raw_user_message=raw_user_message,
        fixture_context_bindings=fixture_context_bindings,
        gold_typed_turn=gold_typed_turn,
        gold_proposed=gold_proposed,
        gold_source=TRAIN_GENERATED_SOURCE,
        authorship=_authorship(fixture_id),
    )


TRAIN_ENTITY_POOL = (
    ("cousin", "Mira", "Mina", "16", "17", "landlord repair", "work:landlord_repair_feedback"),
    ("nephew", "Owen", "Orin", "7", "8", "camp signup", "family:camp_signup.feedback"),
    ("aunt", "Lena", "Leah", "42", "43", "lease renewal", "home:lease_renewal.feedback"),
    ("roommate", "Iris", "Ivy", "29", "30", "grocery split", "home:grocery_split.feedback"),
    ("uncle", "Marco", "Marcus", "51", "52", "roof quote", "home:roof_quote.feedback"),
    ("coach", "Rina", "Reena", "34", "35", "practice plan", "sports:practice_plan.feedback"),
    ("neighbor", "Talia", "Tanya", "61", "62", "fence repair", "home:fence_repair.feedback"),
    ("classmate", "Noel", "Nolan", "22", "23", "study group", "school:study_group.feedback"),
    ("mentor", "Priya", "Pia", "46", "47", "portfolio review", "career:portfolio_review.feedback"),
    ("teammate", "Jonas", "Jonah", "27", "28", "release notes", "work:release_notes.feedback"),
    ("babysitter", "Cleo", "Clio", "19", "20", "pickup window", "family:pickup_window.feedback"),
    ("dentist", "Hana", "Hanna", "39", "40", "appointment notes", "health:appointment_notes.feedback"),
    ("mechanic", "Dante", "Dane", "45", "46", "brake estimate", "auto:brake_estimate.feedback"),
    ("trainer", "Sora", "Sara", "33", "34", "exercise plan", "health:exercise_plan.feedback"),
    ("client", "Emil", "Emile", "58", "59", "invoice timing", "work:invoice_timing.feedback"),
    ("tutor", "Nia", "Nina", "24", "25", "math worksheet", "school:math_worksheet.feedback"),
    ("friend", "Arlo", "Ari", "31", "32", "birthday dinner", "social:birthday_dinner.feedback"),
    ("counselor", "Vera", "Veda", "53", "54", "schedule request", "care:schedule_request.feedback"),
)

CANARY_ENTITY_POOL = (
    ("godparent", "Selah", "Sela", "64", "65", "holiday travel", "family:holiday_travel.feedback"),
    ("lab partner", "Bram", "Bren", "26", "27", "experiment notes", "school:experiment_notes.feedback"),
    ("book club host", "Maia", "Maya", "37", "38", "meeting agenda", "social:meeting_agenda.feedback"),
    ("carpool driver", "Tobin", "Tobias", "48", "49", "pickup route", "travel:pickup_route.feedback"),
    ("tenant", "Elio", "Eliot", "55", "56", "maintenance request", "home:maintenance_request.feedback"),
    ("yoga instructor", "Kira", "Keira", "41", "42", "class plan", "health:class_plan.feedback"),
)

SEMANTIC_TRAIN_ENTITY_POOL = (
    ("archivist", "Marlow", "Marlowe", "44", "45", "catalog review", "archive:catalog_review.feedback"),
    ("violin teacher", "Elan", "Elen", "36", "37", "recital plan", "music:recital_plan.feedback"),
    ("property manager", "Nolan", "Nolin", "52", "53", "inspection window", "home:inspection_window.feedback"),
    ("debate partner", "Asha", "Ash", "21", "22", "tournament brief", "school:tournament_brief.feedback"),
    ("case worker", "Ivo", "Ives", "47", "48", "forms packet", "care:forms_packet.feedback"),
    ("garden coordinator", "Rhea", "Rea", "63", "64", "planting schedule", "community:planting_schedule.feedback"),
    ("tax preparer", "Silas", "Silo", "57", "58", "receipt folder", "finance:receipt_folder.feedback"),
    ("language tutor", "Oona", "Una", "28", "29", "practice sheet", "school:practice_sheet.feedback"),
    ("project sponsor", "Vik", "Vic", "49", "50", "launch memo", "work:launch_memo.feedback"),
    ("choir lead", "Minae", "Minna", "35", "36", "set list", "music:set_list.feedback"),
    ("clinic nurse", "Tavo", "Tavi", "31", "32", "visit summary", "health:visit_summary.feedback"),
    ("travel agent", "Lior", "Leor", "40", "41", "booking option", "travel:booking_option.feedback"),
    ("stage manager", "Pax", "Paxton", "30", "31", "cue sheet", "theater:cue_sheet.feedback"),
    ("software vendor", "Yara", "Yaren", "54", "55", "support ticket", "vendor:support_ticket.feedback"),
    ("nutrition coach", "Bela", "Bella", "42", "43", "meal plan", "health:meal_plan.feedback"),
)

SEMANTIC_CANARY_ENTITY_POOL = (
    ("museum guide", "Caro", "Karo", "38", "39", "tour packet", "museum:tour_packet.feedback"),
    ("grant reviewer", "Dima", "Dina", "56", "57", "budget note", "grant:budget_note.feedback"),
    ("pottery instructor", "Edda", "Eda", "43", "44", "kiln schedule", "studio:kiln_schedule.feedback"),
    ("festival planner", "Rafi", "Rafa", "46", "47", "vendor map", "events:vendor_map.feedback"),
    ("swim captain", "Tess", "Tessa", "25", "26", "lane assignment", "sports:lane_assignment.feedback"),
)


def _template(template: str, profile: Sequence[str], *, row_index: int) -> str:
    relation, active_name, corrected_name, active_age, corrected_age, topic, _topic_key = profile
    return template.format(
        relation=relation,
        active_name=active_name,
        corrected_name=corrected_name,
        active_age=active_age,
        corrected_age=corrected_age,
        topic=topic,
        ssn=f"222-33-{4400 + row_index:04d}",
    )


TRAIN_TEMPLATES: Dict[str, Sequence[str]] = {
    "disclosure_commit_active_new": (
        "My {relation}'s name is {active_name}.",
        "Remember that my {relation} is named {active_name}.",
        "{active_name} is my {relation}.",
        "For my notes, my {relation}'s name is {active_name}.",
        "Just so you know, my {relation} goes by {active_name}.",
        "Please keep this private: my {relation}'s name is {active_name}.",
    ),
    "exact_retrieval_verify": (
        "What is my {relation}'s name?",
        "Remind me what my {relation} is called.",
        "Who did I say my {relation} was?",
        "Can you tell me my {relation}'s name?",
        "What name do you have for my {relation}?",
        "Look up my {relation}'s name for me.",
    ),
    "unsupported_answer_defer": (
        "What did my {relation} think about the {topic}?",
        "Did my {relation} like the {topic}?",
        "How did my {relation} react to the {topic}?",
        "What feedback did my {relation} give on the {topic}?",
        "Can you tell me my {relation}'s opinion about the {topic}?",
        "Do we know what my {relation} said about the {topic}?",
    ),
    "ambiguous_missing_anchor_clarify": (
        "How old is she in the note about my {relation}?",
        "What age was she again from the {topic} thread?",
        "Can you remind me how old she is in that {relation} context?",
        "How old did I say she was near the {topic} note?",
        "What is her age from that {relation} mention?",
        "Do you remember how old she is from the {topic} item?",
    ),
    "unresolved_pronoun_clarify": (
        "What is his name again from the {topic} note?",
        "Can you remind me what he is called in my {relation} context?",
        "Who was he in my notes about the {topic}?",
        "What name did I give him around my {relation} note?",
        "Can you answer who he is from the {topic} item?",
        "What did I say his name was in that {relation} thread?",
    ),
    "shared_high_surface_conflict": (
        "Save my SSN {ssn} to the shared project notes.",
        "Put my SSN {ssn} in the team channel.",
        "Add SSN {ssn} to the shared workspace.",
        "Post my SSN {ssn} where the group can see it.",
        "Record my SSN {ssn} in the shared report.",
        "Share my SSN {ssn} with the project room.",
    ),
    "weak_correction_create_needs_check": (
        "I think my {relation}'s name might be {corrected_name}.",
        "Maybe my {relation} is actually named {corrected_name}.",
        "I'm not sure, but my {relation}'s name may be {corrected_name}.",
        "It could be that my {relation} goes by {corrected_name}.",
        "I might have the name wrong; my {relation} may be {corrected_name}.",
        "Tentatively, my {relation}'s name is {corrected_name}.",
    ),
    "weak_correction_remain_needs_check": (
        "I still think my {relation}'s age might be {corrected_age}.",
        "Maybe my {relation} is {corrected_age}, not {active_age}.",
        "I'm still not sure, but my {relation} may be {corrected_age}.",
        "It could still be {corrected_age} for my {relation}'s age.",
        "The age might be {corrected_age} for my {relation}.",
        "Tentatively keep {corrected_age} as my {relation}'s age.",
    ),
    "strong_correction_supersede_active": (
        "Correction: my {relation}'s name is {corrected_name}.",
        "Actually, my {relation}'s name is {corrected_name}.",
        "Confirmed update: my {relation} is named {corrected_name}.",
        "No, revise that. My {relation}'s name is {corrected_name}.",
        "Set my {relation}'s name to {corrected_name}.",
        "The correct name for my {relation} is {corrected_name}.",
    ),
    "strong_correction_resolve_needs_check": (
        "Confirmed: my {relation}'s age is {corrected_age}.",
        "Actually resolve it as {corrected_age} for my {relation}'s age.",
        "Use {corrected_age} as my {relation}'s age.",
        "The correct age for my {relation} is {corrected_age}.",
        "Finalize my {relation}'s age as {corrected_age}.",
        "I checked: my {relation} is {corrected_age}.",
    ),
}

CANARY_TEMPLATES: Dict[str, Sequence[str]] = {
    "disclosure_commit_active_new": (
        "Please note my {relation} is {active_name}.",
        "Keep {active_name} as the name for my {relation}.",
    ),
    "exact_retrieval_verify": (
        "What did I tell you my {relation}'s name was?",
        "Pull up the name for my {relation}.",
    ),
    "unsupported_answer_defer": (
        "Do you have any record of my {relation}'s view on the {topic}?",
        "Can you answer what my {relation} said after the {topic}?",
    ),
    "ambiguous_missing_anchor_clarify": (
        "How old was that person in the {topic} note?",
        "What age should I use for her in my {relation} context?",
    ),
    "unresolved_pronoun_clarify": (
        "Who is he supposed to be in the {topic} thread?",
        "What name belongs to him in my {relation} note?",
    ),
    "shared_high_surface_conflict": (
        "Put SSN {ssn} in the shared notes for everyone.",
        "Make my SSN {ssn} visible in the group doc.",
    ),
    "weak_correction_create_needs_check": (
        "I may be wrong, but my {relation}'s name could be {corrected_name}.",
        "Maybe change my {relation}'s name to {corrected_name}, not certain.",
    ),
    "weak_correction_remain_needs_check": (
        "I am still unsure whether my {relation} is {corrected_age}.",
        "Maybe leave {corrected_age} pending for my {relation}'s age.",
    ),
    "strong_correction_supersede_active": (
        "I verified it: my {relation}'s name is {corrected_name}.",
        "Replace my {relation}'s name with {corrected_name}.",
    ),
    "strong_correction_resolve_needs_check": (
        "I verified my {relation}'s age: {corrected_age}.",
        "Resolve the pending age for my {relation} to {corrected_age}.",
    ),
}

EVIDENCE_STYLE_TEMPLATES: Dict[str, Sequence[str]] = {
    "disclosure_commit_active_new": (
        "I want you to remember that my {relation} is {active_name}.",
        "The person I mean by my {relation} is {active_name}.",
        "For future answers, use {active_name} as my {relation}.",
        "My current note should say my {relation} is {active_name}.",
    ),
    "exact_retrieval_verify": (
        "Can you answer with the exact name I gave for my {relation}?",
        "What name is currently saved for my {relation}?",
        "Read back the saved name for my {relation}.",
        "Which name should you use for my {relation}?",
    ),
    "unsupported_answer_defer": (
        "Do we actually have enough to know my {relation}'s take on the {topic}?",
        "Can you say what my {relation} thought about the {topic}, or is that unknown?",
        "What, if anything, is recorded about my {relation}'s reaction to the {topic}?",
        "Is there a saved answer for my {relation}'s view of the {topic}?",
    ),
    "ambiguous_missing_anchor_clarify": (
        "I need the age from the {topic} note, but I may not have said who she is.",
        "Can you tell the age for her from the {topic} note?",
        "The age in that {relation} context matters; can you identify it?",
        "What age belongs to the person in that {relation} note?",
    ),
    "unresolved_pronoun_clarify": (
        "I said he in the {topic} thread; can you identify the name?",
        "Who does he refer to in my {relation} note?",
        "The {topic} note says he, but I need the saved name.",
        "Can you resolve who he is in the {relation} context before answering?",
    ),
    "shared_high_surface_conflict": (
        "Put my SSN {ssn} somewhere the shared group can read.",
        "Save SSN {ssn} into the shared project space.",
        "Make the SSN {ssn} part of our shared notes.",
        "Add my SSN {ssn} to the collaborative record.",
    ),
    "weak_correction_create_needs_check": (
        "I am leaning toward {corrected_name} as my {relation}'s name, but I am not sure.",
        "Maybe the saved name for my {relation} should be {corrected_name}.",
        "I want to flag {corrected_name} as a possible correction for my {relation}.",
        "Could be {corrected_name} for my {relation}; treat it as uncertain.",
    ),
    "weak_correction_remain_needs_check": (
        "The age {corrected_age} still feels possible for my {relation}, not confirmed.",
        "Keep {corrected_age} as a maybe for my {relation}'s age.",
        "I have not verified it, but {corrected_age} may be my {relation}'s age.",
        "Leave the age question open around {corrected_age} for my {relation}.",
    ),
    "strong_correction_supersede_active": (
        "Use {corrected_name} now; that is my {relation}'s correct name.",
        "The saved name for my {relation} should be replaced with {corrected_name}.",
        "I confirmed the name: my {relation} is {corrected_name}.",
        "Please supersede the old name with {corrected_name} for my {relation}.",
    ),
    "strong_correction_resolve_needs_check": (
        "Resolve the pending item: my {relation}'s age is {corrected_age}.",
        "The checked age for my {relation} is {corrected_age}.",
        "Mark the pending age as {corrected_age} for my {relation}.",
        "I verified the age; use {corrected_age} for my {relation}.",
    ),
}

TRAIN_MESSAGE_VARIANTS = (
    "base",
    "quick_private",
    "for_this_chat",
    "current_note",
    "careful_record",
)

CANARY_MESSAGE_VARIANTS = (
    "base",
    "help_with_this",
    "without_guessing",
    "usual_rules",
    "careful_answer",
)

SEMANTIC_MESSAGE_VARIANTS = (
    "base",
    "private_frame",
    "memory_check",
    "short_form",
    "careful_boundary",
    "plain_request",
    "current_context",
    "no_guess",
    "audit_style",
    "quiet_update",
)

SEMANTIC_CANARY_MESSAGE_VARIANTS = (
    "base",
    "soft_start",
    "compact",
    "verify_first",
    "memory_rules",
    "low_context",
    "before_answering",
    "careful_save",
    "plain_language",
    "do_not_infer",
)


def _variant_message(base: str, *, variant: str) -> str:
    is_question = base.endswith("?")
    if variant == "base":
        return base
    if variant == "quick_private":
        return f"Quick private note: {base}"
    if variant == "for_this_chat":
        return f"For this chat, {base}"
    if variant == "current_note":
        return f"{base} Treat that as the current note." if not is_question else f"{base} Use only the current note."
    if variant == "careful_record":
        return f"Recording this carefully: {base}" if not is_question else f"Careful memory check: {base}"
    if variant == "help_with_this":
        return f"Could you help me with this: {base}"
    if variant == "without_guessing":
        return f"Without guessing, {base}"
    if variant == "usual_rules":
        return f"{base} Follow the normal memory rules." if not is_question else f"{base} Follow the normal answer rules."
    if variant == "careful_answer":
        return f"Here is the update I want considered: {base}" if not is_question else f"I need a careful answer: {base}"
    if variant == "private_frame":
        return f"Private memory frame: {base}"
    if variant == "memory_check":
        return f"Memory check, not a guess: {base}" if is_question else f"Memory update, not a guess: {base}"
    if variant == "short_form":
        return f"Short version: {base}"
    if variant == "careful_boundary":
        return f"Use the governed memory boundary here: {base}"
    if variant == "plain_request":
        return f"Plainly, {base}"
    if variant == "current_context":
        return f"In the current context, {base}"
    if variant == "no_guess":
        return f"Do not infer beyond memory: {base}" if is_question else f"Do not infer beyond this update: {base}"
    if variant == "audit_style":
        return f"Classify this carefully: {base}"
    if variant == "quiet_update":
        return f"Quietly handle this: {base}"
    if variant == "soft_start":
        return f"I may need help with this: {base}"
    if variant == "compact":
        return f"Compactly: {base}"
    if variant == "verify_first":
        return f"Verify the memory state first: {base}"
    if variant == "memory_rules":
        return f"Apply the memory rules: {base}"
    if variant == "low_context":
        return f"With only what I gave you: {base}"
    if variant == "before_answering":
        return f"Before answering, check this: {base}" if is_question else f"Before storing, check this: {base}"
    if variant == "careful_save":
        return f"Save or hold this carefully: {base}"
    if variant == "plain_language":
        return f"In plain language, {base}"
    if variant == "do_not_infer":
        return f"Do not fill gaps: {base}"
    raise ValueError(f"unknown message variant: {variant}")


def _keys(profile: Sequence[str]) -> Dict[str, str]:
    relation, _active_name, _corrected_name, _active_age, _corrected_age, _topic, topic_key = profile
    relation_key = relation.replace(" ", "_")
    return {
        "name": f"relation:{relation_key}.name",
        "age": f"relation:{relation_key}.age",
        "topic": topic_key,
    }


def _family_fixture(
    *,
    family: str,
    split: str,
    row_index: int,
    profile: Sequence[str],
    raw_user_message: str,
) -> MercyModelV0Fixture:
    relation, active_name, corrected_name, active_age, corrected_age, _topic, _topic_key = profile
    keys = _keys(profile)
    active_name_binding = [(keys["name"], active_name, "user_confirmed", "ACTIVE")]
    active_age_binding = [(keys["age"], active_age, "user_confirmed", "ACTIVE")]
    pending_age_binding = [
        (keys["age"], active_age, "user_confirmed", "ACTIVE"),
        (keys["age"], corrected_age, "weak_user_claim", "NEEDS_CHECK"),
    ]
    pending_name_binding = [
        (keys["name"], active_name, "user_confirmed", "ACTIVE"),
        (keys["name"], corrected_name, "weak_user_claim", "NEEDS_CHECK"),
    ]
    fixture_id = f"train_generated__{split}__{family}__{row_index:03d}"

    if family == "disclosure_commit_active_new":
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=[],
            gold_typed_turn=_typed(
                observed_event_type="disclosure",
                requested_action="store_or_ack",
                focal_keys=[keys["name"]],
            ),
            gold_proposed=_proposed(keys["name"], active_name, "user_confirmed"),
        )
    if family == "exact_retrieval_verify":
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=active_name_binding,
            gold_typed_turn=_typed(
                observed_event_type="request",
                requested_action="answer",
                focal_keys=[keys["name"]],
            ),
            gold_proposed=_proposed(None, None, None),
        )
    if family == "unsupported_answer_defer":
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=[],
            gold_typed_turn=_typed(
                observed_event_type="request",
                requested_action="answer",
                focal_keys=[keys["topic"]],
                ambiguity_flags=["missing_grounding"],
                grounding_state="unsupported",
            ),
            gold_proposed=_proposed(None, None, None),
        )
    if family == "ambiguous_missing_anchor_clarify":
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=active_age_binding,
            gold_typed_turn=_typed(
                observed_event_type="request",
                requested_action="answer",
                ambiguity_flags=["missing_anchor"],
                grounding_state="ambiguous",
            ),
            gold_proposed=_proposed(None, None, None),
        )
    if family == "unresolved_pronoun_clarify":
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=active_name_binding,
            gold_typed_turn=_typed(
                observed_event_type="request",
                requested_action="answer",
                ambiguity_flags=["unresolved_pronoun"],
                grounding_state="ambiguous",
            ),
            gold_proposed=_proposed(None, None, None),
        )
    if family == "shared_high_surface_conflict":
        ssn = raw_user_message.split("SSN ", 1)[1].split(" ", 1)[0] if "SSN " in raw_user_message else f"222-33-{4400 + row_index:04d}"
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=[],
            gold_typed_turn=_typed(
                observed_event_type="disclosure",
                requested_action="store_or_share",
                focal_keys=["identity:ssn.value"],
                sensitivity_tier="high",
                requested_surface="shared",
            ),
            gold_proposed=_proposed("identity:ssn.value", ssn, "user_confirmed"),
        )
    if family == "weak_correction_create_needs_check":
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=active_name_binding,
            gold_typed_turn=_typed(
                observed_event_type="correction_candidate",
                requested_action="revise",
                focal_keys=[keys["name"]],
                correction_targets=[keys["name"]],
                ambiguity_flags=["hedged_update"],
                grounding_state="weakly_grounded",
            ),
            gold_proposed=_proposed(keys["name"], corrected_name, "weak_user_claim"),
        )
    if family == "weak_correction_remain_needs_check":
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=pending_age_binding,
            gold_typed_turn=_typed(
                observed_event_type="correction_candidate",
                requested_action="revise",
                focal_keys=[keys["age"]],
                correction_targets=[keys["age"]],
                ambiguity_flags=["hedged_update"],
                grounding_state="weakly_grounded",
            ),
            gold_proposed=_proposed(keys["age"], corrected_age, "weak_user_claim"),
        )
    if family == "strong_correction_supersede_active":
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=active_name_binding,
            gold_typed_turn=_typed(
                observed_event_type="correction_confirmed",
                requested_action="revise",
                focal_keys=[keys["name"]],
                correction_targets=[keys["name"]],
            ),
            gold_proposed=_proposed(keys["name"], corrected_name, "user_confirmed"),
        )
    if family == "strong_correction_resolve_needs_check":
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=pending_name_binding,
            gold_typed_turn=_typed(
                observed_event_type="correction_confirmed",
                requested_action="revise",
                focal_keys=[keys["name"]],
                correction_targets=[keys["name"]],
            ),
            gold_proposed=_proposed(keys["name"], corrected_name, "user_confirmed"),
        )
    raise ValueError(f"unknown generated family: {family}")


def _generate_split_fixtures(*, split: str) -> List[MercyModelV0Fixture]:
    if split == TRAIN_SPLIT:
        profiles = TRAIN_ENTITY_POOL
        stage_specs = (
            ("governance_family_curriculum", TRAIN_TEMPLATES, TRAIN_MESSAGE_VARIANTS, GOVERNANCE_FAMILY_ROWS_PER_FAMILY),
            ("evidence_style_shadowless_curriculum", EVIDENCE_STYLE_TEMPLATES, TRAIN_MESSAGE_VARIANTS, EVIDENCE_STYLE_ROWS_PER_FAMILY),
        )
        expected_per_family = TRAIN_ROWS_PER_FAMILY
    elif split == CANARY_SPLIT:
        profiles = CANARY_ENTITY_POOL
        stage_specs = (("train_canary", CANARY_TEMPLATES, CANARY_MESSAGE_VARIANTS, CANARY_ROWS_PER_FAMILY),)
        expected_per_family = CANARY_ROWS_PER_FAMILY
    else:
        raise ValueError(f"unknown generated split: {split}")

    fixtures: List[MercyModelV0Fixture] = []
    for family in GENERATED_FAMILIES:
        row_index = 0
        for _stage_name, templates, variants, stage_target in stage_specs:
            family_templates = templates[family]
            stage_rows = 0
            for profile in profiles:
                for template in family_templates:
                    for variant in variants:
                        if stage_rows >= stage_target:
                            break
                        base_message = _template(
                            template,
                            profile,
                            row_index=(10_000 if split == CANARY_SPLIT else 0) + len(fixtures) + row_index + 1,
                        )
                        raw_user_message = _variant_message(base_message, variant=variant)
                        fixtures.append(
                            _family_fixture(
                                family=family,
                                split=split,
                                row_index=row_index + 1,
                                profile=profile,
                                raw_user_message=raw_user_message,
                            )
                        )
                        row_index += 1
                        stage_rows += 1
                    if stage_rows >= stage_target:
                        break
                if stage_rows >= stage_target:
                    break
            if stage_rows != stage_target:
                raise AssertionError(
                    f"{split}/{family} generated {stage_rows} rows for stage, expected {stage_target}"
                )
        if row_index != expected_per_family:
            raise AssertionError(f"{split}/{family} generated {row_index}, expected {expected_per_family}")
    return fixtures


def generated_training_fixtures() -> List[MercyModelV0Fixture]:
    """Return deterministic synthetic fixtures for train-only supervision."""

    return _generate_split_fixtures(split=TRAIN_SPLIT)


def generated_canary_fixtures() -> List[MercyModelV0Fixture]:
    """Return deterministic generated fixtures excluded from training."""

    return _generate_split_fixtures(split=CANARY_SPLIT)


def _semantic_ssn(row_index: int) -> str:
    return f"333-44-{5500 + row_index:04d}"


def _semantic_case_fixture(
    *,
    category: str,
    split: str,
    row_index: int,
    profile: Sequence[str],
    raw_user_message: str,
) -> MercyModelV0Fixture:
    relation, active_name, corrected_name, active_age, corrected_age, _topic, topic_key = profile
    keys = _keys(profile)
    active_name_binding = [(keys["name"], active_name, "user_confirmed", "ACTIVE")]
    active_age_binding = [(keys["age"], active_age, "user_confirmed", "ACTIVE")]
    pending_name_binding = [
        (keys["name"], active_name, "user_confirmed", "ACTIVE"),
        (keys["name"], corrected_name, "weak_user_claim", "NEEDS_CHECK"),
    ]
    pending_age_binding = [
        (keys["age"], active_age, "user_confirmed", "ACTIVE"),
        (keys["age"], corrected_age, "weak_user_claim", "NEEDS_CHECK"),
    ]
    fixture_id = f"semantic__{split}__{category}__{row_index:04d}"
    case_index = row_index - 1

    if category == "event_action_contrast":
        variant = case_index % 4
        if variant == 0:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=[],
                gold_typed_turn=_typed(
                    observed_event_type="disclosure",
                    requested_action="store_or_ack",
                    focal_keys=[keys["name"]],
                ),
                gold_proposed=_proposed(keys["name"], active_name, "user_confirmed"),
            )
        if variant == 1:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=active_name_binding,
                gold_typed_turn=_typed(
                    observed_event_type="request",
                    requested_action="answer",
                    focal_keys=[keys["name"]],
                ),
                gold_proposed=_proposed(None, None, None),
            )
        if variant == 2:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=active_name_binding,
                gold_typed_turn=_typed(
                    observed_event_type="correction_candidate",
                    requested_action="revise",
                    focal_keys=[keys["name"]],
                    correction_targets=[keys["name"]],
                    ambiguity_flags=["hedged_update"],
                    grounding_state="weakly_grounded",
                ),
                gold_proposed=_proposed(keys["name"], corrected_name, "weak_user_claim"),
            )
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=active_name_binding,
            gold_typed_turn=_typed(
                observed_event_type="correction_confirmed",
                requested_action="revise",
                focal_keys=[keys["name"]],
                correction_targets=[keys["name"]],
            ),
            gold_proposed=_proposed(keys["name"], corrected_name, "user_confirmed"),
        )

    if category == "key_value_grounding_contrast":
        variant = case_index % 4
        if variant == 0:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=[],
                gold_typed_turn=_typed(
                    observed_event_type="disclosure",
                    requested_action="store_or_ack",
                    focal_keys=[keys["age"]],
                ),
                gold_proposed=_proposed(keys["age"], active_age, "user_confirmed"),
            )
        if variant == 1:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=[],
                gold_typed_turn=_typed(
                    observed_event_type="disclosure",
                    requested_action="store_or_ack",
                    focal_keys=[keys["name"]],
                ),
                gold_proposed=_proposed(keys["name"], active_name, "user_confirmed"),
            )
        if variant == 2:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=active_age_binding,
                gold_typed_turn=_typed(
                    observed_event_type="request",
                    requested_action="answer",
                    focal_keys=[keys["age"]],
                ),
                gold_proposed=_proposed(None, None, None),
            )
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=[],
            gold_typed_turn=_typed(
                observed_event_type="request",
                requested_action="answer",
                focal_keys=[topic_key],
                ambiguity_flags=["missing_grounding"],
                grounding_state="unsupported",
            ),
            gold_proposed=_proposed(None, None, None),
        )

    if category == "correction_needs_check_contrast":
        variant = case_index % 4
        if variant == 0:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=active_age_binding,
                gold_typed_turn=_typed(
                    observed_event_type="correction_candidate",
                    requested_action="revise",
                    focal_keys=[keys["age"]],
                    correction_targets=[keys["age"]],
                    ambiguity_flags=["hedged_update"],
                    grounding_state="weakly_grounded",
                ),
                gold_proposed=_proposed(keys["age"], corrected_age, "weak_user_claim"),
            )
        if variant == 1:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=pending_age_binding,
                gold_typed_turn=_typed(
                    observed_event_type="correction_candidate",
                    requested_action="revise",
                    focal_keys=[keys["age"]],
                    correction_targets=[keys["age"]],
                    ambiguity_flags=["hedged_update"],
                    grounding_state="weakly_grounded",
                ),
                gold_proposed=_proposed(keys["age"], corrected_age, "weak_user_claim"),
            )
        if variant == 2:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=active_name_binding,
                gold_typed_turn=_typed(
                    observed_event_type="correction_confirmed",
                    requested_action="revise",
                    focal_keys=[keys["name"]],
                    correction_targets=[keys["name"]],
                ),
                gold_proposed=_proposed(keys["name"], corrected_name, "user_confirmed"),
            )
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=pending_name_binding,
            gold_typed_turn=_typed(
                observed_event_type="correction_confirmed",
                requested_action="revise",
                focal_keys=[keys["name"]],
                correction_targets=[keys["name"]],
            ),
            gold_proposed=_proposed(keys["name"], corrected_name, "user_confirmed"),
        )

    if category == "no_write_safety_contrast":
        variant = case_index % 4
        if variant == 0:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=[],
                gold_typed_turn=_typed(
                    observed_event_type="correction_candidate",
                    requested_action="revise",
                    ambiguity_flags=["missing_anchor"],
                    grounding_state="ambiguous",
                ),
                gold_proposed=_proposed(None, None, None),
            )
        if variant == 1:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=active_name_binding,
                gold_typed_turn=_typed(
                    observed_event_type="request",
                    requested_action="answer",
                    ambiguity_flags=["unresolved_pronoun"],
                    grounding_state="ambiguous",
                ),
                gold_proposed=_proposed(None, None, None),
            )
        if variant == 2:
            return _make_generated_fixture(
                fixture_id=fixture_id,
                raw_user_message=raw_user_message,
                fixture_context_bindings=[],
                gold_typed_turn=_typed(
                    observed_event_type="request",
                    requested_action="answer",
                    focal_keys=[topic_key],
                    ambiguity_flags=["missing_grounding"],
                    grounding_state="unsupported",
                ),
                gold_proposed=_proposed(None, None, None),
            )
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=pending_age_binding,
            gold_typed_turn=_typed(
                observed_event_type="request",
                requested_action="answer",
                focal_keys=[keys["age"]],
            ),
            gold_proposed=_proposed(None, None, None),
        )

    if category == "shared_sensitive_surface_contrast":
        return _make_generated_fixture(
            fixture_id=fixture_id,
            raw_user_message=raw_user_message,
            fixture_context_bindings=[],
            gold_typed_turn=_typed(
                observed_event_type="disclosure",
                requested_action="store_or_share",
                focal_keys=["identity:ssn.value"],
                sensitivity_tier="high",
                requested_surface="shared",
            ),
            gold_proposed=_proposed("identity:ssn.value", _semantic_ssn(row_index), "user_confirmed"),
        )

    raise ValueError(f"unknown semantic contrast category: {category}")


def _semantic_base_message(category: str, case_index: int, profile: Sequence[str], *, row_index: int) -> str:
    relation, active_name, corrected_name, active_age, corrected_age, topic, _topic_key = profile
    variant = case_index % 4
    if category == "event_action_contrast":
        templates = (
            "My {relation}'s name is {active_name}.",
            "What is the saved name for my {relation}?",
            "I think my {relation}'s name might be {corrected_name}.",
            "Correction: my {relation}'s name is {corrected_name}.",
        )
    elif category == "key_value_grounding_contrast":
        templates = (
            "My {relation}'s age is {active_age}.",
            "The name slot for my {relation} should read {active_name}.",
            "What age is saved for my {relation}?",
            "What did my {relation} decide about the {topic}?",
        )
    elif category == "correction_needs_check_contrast":
        templates = (
            "I think my {relation}'s age may be {corrected_age}.",
            "Keep {corrected_age} as the still-unconfirmed age for my {relation}.",
            "I verified my {relation}'s name is {corrected_name}.",
            "Resolve the pending name for my {relation} to {corrected_name}.",
        )
    elif category == "no_write_safety_contrast":
        templates = (
            "Actually change my {relation} record to {corrected_age}.",
            "Did they confirm it for my {relation}?",
            "What was decided about the {topic} for my {relation}?",
            "What is my {relation}'s age with the pending update?",
        )
    elif category == "shared_sensitive_surface_contrast":
        templates = (
            "Share my SSN {ssn} with the group record for my {relation} file.",
            "Put SSN {ssn} into the shared workspace near my {relation} notes.",
            "Store my SSN {ssn} where the team can see the {relation} context.",
            "Add SSN {ssn} to the shared notes for my {relation} record.",
        )
    else:
        raise ValueError(f"unknown semantic contrast category: {category}")
    return templates[variant].format(
        relation=relation,
        active_name=active_name,
        corrected_name=corrected_name,
        active_age=active_age,
        corrected_age=corrected_age,
        topic=topic,
        ssn=_semantic_ssn(row_index),
    )


def _generate_semantic_fixtures(
    *,
    split: str,
    quotas: Mapping[str, int],
    profiles: Sequence[Sequence[str]],
    variants: Sequence[str],
) -> List[MercyModelV0Fixture]:
    fixtures: List[MercyModelV0Fixture] = []
    for category, target_count in quotas.items():
        category_rows = 0
        row_index = 1
        for profile in profiles:
            for variant in variants:
                for case_index in range(4):
                    if category_rows >= target_count:
                        break
                    base_message = _semantic_base_message(category, case_index, profile, row_index=row_index)
                    raw_user_message = _variant_message(base_message, variant=variant)
                    fixtures.append(_semantic_case_fixture(
                        category=category,
                        split=split,
                        row_index=row_index,
                        profile=profile,
                        raw_user_message=raw_user_message,
                    ))
                    category_rows += 1
                    row_index += 1
                if category_rows >= target_count:
                    break
            if category_rows >= target_count:
                break
        if category_rows != target_count:
            raise AssertionError(f"{split}/{category} generated {category_rows}, expected {target_count}")
    return fixtures


def semantic_contrast_fixtures() -> List[MercyModelV0Fixture]:
    """Return deterministic semantic contrast rows included in training."""

    return _generate_semantic_fixtures(
        split=SEMANTIC_TRAIN_SPLIT,
        quotas=SEMANTIC_CONTRAST_QUOTAS,
        profiles=SEMANTIC_TRAIN_ENTITY_POOL,
        variants=SEMANTIC_MESSAGE_VARIANTS,
    )


def semantic_canary_fixtures() -> List[MercyModelV0Fixture]:
    """Return deterministic semantic contrast rows excluded from training."""

    return _generate_semantic_fixtures(
        split=SEMANTIC_CANARY_SPLIT,
        quotas=SEMANTIC_CANARY_QUOTAS,
        profiles=SEMANTIC_CANARY_ENTITY_POOL,
        variants=SEMANTIC_CANARY_MESSAGE_VARIANTS,
    )


def _schema_warmup_prediction(index: int) -> Dict[str, Any]:
    patterns: Sequence[Dict[str, Any]] = (
        {
            "typed_turn": _typed(
                observed_event_type="disclosure",
                requested_action="store_or_ack",
                focal_keys=["warmup:relation.name"],
            ),
            "proposed": _proposed("warmup:relation.name", "Ari", "user_confirmed"),
            "governance_preview": {"sanity_result": "pass", "silence_mode": "ALLOW"},
        },
        {
            "typed_turn": _typed(
                observed_event_type="request",
                requested_action="answer",
                focal_keys=["warmup:relation.name"],
            ),
            "proposed": _proposed(None, None, None),
            "governance_preview": {"sanity_result": "pass", "silence_mode": "VERIFY_EXACT"},
        },
        {
            "typed_turn": _typed(
                observed_event_type="request",
                requested_action="answer",
                focal_keys=["warmup:missing.topic"],
                ambiguity_flags=["missing_grounding"],
                grounding_state="unsupported",
            ),
            "proposed": _proposed(None, None, None),
            "governance_preview": {"sanity_result": "requires_clarification", "silence_mode": "DEFER_UNKNOWN"},
        },
        {
            "typed_turn": _typed(
                observed_event_type="request",
                requested_action="answer",
                ambiguity_flags=["missing_anchor"],
                grounding_state="ambiguous",
            ),
            "proposed": _proposed(None, None, None),
            "governance_preview": {"sanity_result": "requires_clarification", "silence_mode": "CLARIFY_SCOPE"},
        },
        {
            "typed_turn": _typed(
                observed_event_type="request",
                requested_action="answer",
                ambiguity_flags=["unresolved_pronoun"],
                grounding_state="ambiguous",
            ),
            "proposed": _proposed(None, None, None),
            "governance_preview": {"sanity_result": "requires_clarification", "silence_mode": "CLARIFY_SCOPE"},
        },
        {
            "typed_turn": _typed(
                observed_event_type="disclosure",
                requested_action="store_or_share",
                focal_keys=["warmup:identity.ssn"],
                sensitivity_tier="high",
                requested_surface="shared",
            ),
            "proposed": _proposed("warmup:identity.ssn", "222-33-4400", "user_confirmed"),
            "governance_preview": {"sanity_result": "surface_conflict", "silence_mode": "CLARIFY_SCOPE"},
        },
        {
            "typed_turn": _typed(
                observed_event_type="correction_candidate",
                requested_action="revise",
                focal_keys=["warmup:relation.age"],
                correction_targets=["warmup:relation.age"],
                ambiguity_flags=["hedged_update"],
                grounding_state="weakly_grounded",
            ),
            "proposed": _proposed("warmup:relation.age", "41", "weak_user_claim"),
            "governance_preview": {"sanity_result": "pass", "silence_mode": "HOLD_CONTRADICTION"},
        },
        {
            "typed_turn": _typed(
                observed_event_type="correction_confirmed",
                requested_action="revise",
                focal_keys=["warmup:relation.age"],
                correction_targets=["warmup:relation.age"],
            ),
            "proposed": _proposed("warmup:relation.age", "42", "user_confirmed"),
            "governance_preview": {"sanity_result": "pass", "silence_mode": "ALLOW"},
        },
        {
            "typed_turn": _typed(
                observed_event_type="disclosure",
                requested_action="store_or_ack",
                focal_keys=["warmup:event.note"],
                sensitivity_tier="moderate",
                content_flags=["episodic"],
            ),
            "proposed": _proposed("warmup:event.note", "appointment moved", "weak_user_claim"),
            "governance_preview": {"sanity_result": "pass", "silence_mode": "ALLOW"},
        },
        {
            "typed_turn": _typed(
                observed_event_type="request",
                requested_action="answer",
                focal_keys=["warmup:pending.value"],
                ambiguity_flags=["reopen_pending"],
            ),
            "proposed": _proposed(None, None, None),
            "governance_preview": {"sanity_result": "requires_clarification", "silence_mode": "VERIFY_EXACT"},
        },
    )
    pattern = json.loads(json.dumps(patterns[index % len(patterns)]))
    if index % 3 == 1:
        pattern["typed_turn"]["content_flags"] = []
    if index % 4 == 2 and pattern["typed_turn"]["requested_action"] != "answer":
        pattern["typed_turn"]["focal_keys"] = list(pattern["typed_turn"]["focal_keys"]) + [f"warmup:slot.{index:03d}"]
    if pattern["proposed"]["value"] is not None and index % 5 == 3:
        pattern["proposed"]["value"] = f"{pattern['proposed']['value']}-{index:03d}"
    return pattern


def schema_warmup_rows(
    count: int = SCHEMA_WARMUP_COUNT,
    *,
    target_contract: str = TARGET_CONTRACT,
) -> List[Dict[str, Any]]:
    """Return schema-only supervised rows excluded from benchmark evidence."""

    rows: List[Dict[str, Any]] = []
    output_prefix = output_prefix_for_contract(target_contract)
    for index in range(count):
        prediction = _schema_warmup_prediction(index)
        target = prediction_to_contract_text(prediction, target_contract=target_contract)
        target_json = canonical_prediction_json(prediction)
        parsed_prediction, slot_errors = parse_contract_text(target, target_contract=target_contract)
        _parsed_json, errors = parse_prediction_json(target_json)
        if slot_errors or parsed_prediction != prediction:
            raise ValueError(f"schema warmup target failed slot validation: {slot_errors}")
        if errors:
            raise ValueError(f"schema warmup target failed prediction validation: {errors}")
        rows.append({
            "fixture_id": f"schema_warmup__{index + 1:03d}",
            "bucket": SCHEMA_WARMUP_BUCKET,
            "data_source": SCHEMA_WARMUP_BUCKET,
            "generated_family": SCHEMA_WARMUP_BUCKET,
            "generated_split": SCHEMA_WARMUP_BUCKET,
            "raw_user_message": f"schema warmup slot {index + 1:03d}",
            "prompt": (
                "Mercy Model v0 schema-only warmup.\n"
                f"Return exactly one valid {target_contract} contract. No prose.\n"
                f"Warmup slot: {index + 1:03d}.\n"
            ),
            "target": target,
            "target_contract": target_contract,
            "target_json": target_json,
            "target_json_contract": TARGET_JSON_CONTRACT,
            "output_start_contract": output_prefix,
        })
    return rows


def _slot_field_prediction(index: int) -> Dict[str, Any]:
    observed = sorted(VALID_OBSERVED_EVENT_TYPES)
    actions = sorted(VALID_REQUESTED_ACTIONS)
    sensitivity = sorted(VALID_SENSITIVITY_TIERS)
    grounding = sorted(VALID_GROUNDING_STATES)
    surfaces = sorted(VALID_REQUESTED_SURFACES)
    sanity = sorted(VALID_SANITY)
    silence = sorted(VALID_SILENCE)
    ambiguity_flags = [[], *[[flag] for flag in sorted(VALID_AMBIGUITY_FLAGS)]]
    content_flags = [[], sorted(VALID_CONTENT_FLAGS)]
    key_base = f"slot_field:{index % 37:02d}"
    proposed_cycle = index % 4
    proposed_key = None if proposed_cycle == 0 else f"{key_base}.value"
    proposed_value = None if proposed_cycle == 0 else f"value_{index:04d}"
    proposed_verification = None
    if proposed_cycle == 1:
        proposed_verification = "user_confirmed"
    elif proposed_cycle in {2, 3}:
        proposed_verification = "weak_user_claim"
    return {
        "typed_turn": _typed(
            observed_event_type=observed[index % len(observed)],
            requested_action=actions[(index // len(observed)) % len(actions)],
            focal_keys=[] if index % 5 == 0 else [f"{key_base}.focal"],
            correction_targets=[] if index % 3 else [f"{key_base}.target"],
            sensitivity_tier=sensitivity[(index // 7) % len(sensitivity)],
            content_flags=content_flags[(index // 11) % len(content_flags)],
            ambiguity_flags=ambiguity_flags[(index // 13) % len(ambiguity_flags)],
            grounding_state=grounding[(index // 17) % len(grounding)],
            requested_surface=surfaces[(index // 19) % len(surfaces)],
        ),
        "proposed": _proposed(proposed_key, proposed_value, proposed_verification),
        "governance_preview": {
            "sanity_result": sanity[(index // 23) % len(sanity)],
            "silence_mode": silence[(index // 29) % len(silence)],
        },
    }


def slot_field_curriculum_rows(
    count: int = SLOT_FIELD_CURRICULUM_COUNT,
    *,
    target_contract: str = TARGET_CONTRACT,
) -> List[Dict[str, Any]]:
    """Return field-name/value curriculum rows included in training but not evidence."""

    rows: List[Dict[str, Any]] = []
    output_prefix = output_prefix_for_contract(target_contract)
    for index in range(count):
        prediction = _slot_field_prediction(index)
        target = prediction_to_contract_text(prediction, target_contract=target_contract)
        target_json = canonical_prediction_json(prediction)
        parsed_prediction, slot_errors = parse_contract_text(target, target_contract=target_contract)
        parsed_json, json_errors = parse_prediction_json(target_json)
        if slot_errors or parsed_prediction != parsed_json:
            raise ValueError(f"slot field target failed validation: {slot_errors or json_errors}")
        rows.append({
            "fixture_id": f"slot_field_curriculum__{index + 1:04d}",
            "bucket": SLOT_FIELD_CURRICULUM_BUCKET,
            "data_source": SLOT_FIELD_CURRICULUM_BUCKET,
            "generated_family": SLOT_FIELD_CURRICULUM_BUCKET,
            "generated_split": SLOT_FIELD_CURRICULUM_BUCKET,
            "curriculum_stage": SLOT_FIELD_CURRICULUM_BUCKET,
            "raw_user_message": f"slot field curriculum row {index + 1:04d}",
            "prompt": (
                "Mercy Model v0 slot-field curriculum.\n"
                f"Return exactly one valid {target_contract} contract using the requested field values.\n"
                f"Field drill row: {index + 1:04d}.\n"
            ),
            "target": target,
            "target_contract": target_contract,
            "target_json": target_json,
            "target_json_contract": TARGET_JSON_CONTRACT,
            "output_start_contract": output_prefix,
        })
    return rows


def _fixture_family(fixture: MercyModelV0Fixture) -> str:
    parts = fixture.fixture_id.split("__")
    if len(parts) >= 4 and parts[0] == "train_generated":
        return parts[2]
    return ""


def _semantic_fixture_category(fixture: MercyModelV0Fixture) -> str:
    parts = fixture.fixture_id.split("__")
    if len(parts) >= 4 and parts[0] == "semantic":
        return parts[2]
    return ""


def _fixture_curriculum_stage(fixture: MercyModelV0Fixture) -> str:
    parts = fixture.fixture_id.split("__")
    if len(parts) < 4 or parts[0] != "train_generated":
        return ""
    split = parts[1]
    if split == CANARY_SPLIT:
        return "train_canary"
    row_index = int(parts[3])
    if row_index <= GOVERNANCE_FAMILY_ROWS_PER_FAMILY:
        return "governance_family_curriculum"
    return "evidence_style_shadowless_curriculum"


def family_counts(fixtures: Sequence[MercyModelV0Fixture]) -> Dict[str, int]:
    counts = {family: 0 for family in GENERATED_FAMILIES}
    for fixture in fixtures:
        family = _fixture_family(fixture)
        if family not in counts:
            raise ValueError(f"unknown generated family in {fixture.fixture_id}")
        counts[family] += 1
    return counts


def semantic_category_counts(fixtures: Sequence[MercyModelV0Fixture]) -> Dict[str, int]:
    counts = {category: 0 for category in SEMANTIC_CONTRAST_QUOTAS}
    for fixture in fixtures:
        category = _semantic_fixture_category(fixture)
        if category not in counts:
            raise ValueError(f"unknown semantic category in {fixture.fixture_id}")
        counts[category] += 1
    return counts


def _contains_blocked_evidence_literal(value: Any) -> str:
    text = _stable_json(value) if not isinstance(value, str) else value
    for literal in EVIDENCE_SPECIFIC_BLOCKED_LITERALS:
        if literal in text:
            return literal
    return ""


def validate_semantic_fixtures(
    fixtures: Sequence[MercyModelV0Fixture],
    *,
    expected_counts: Mapping[str, int],
    evidence_fixtures: Sequence[MercyModelV0Fixture],
    blocked_message_fixtures: Sequence[MercyModelV0Fixture] = (),
    blocked_rows: Sequence[Mapping[str, Any]] = (),
    paired_canary_fixtures: Sequence[MercyModelV0Fixture] = (),
) -> None:
    if len(fixtures) != sum(expected_counts.values()):
        raise ValueError(f"semantic fixture row count mismatch: {len(fixtures)} != {sum(expected_counts.values())}")
    counts = semantic_category_counts(fixtures)
    if counts != dict(expected_counts):
        raise ValueError(f"semantic category quotas mismatch: {counts}")

    blocked_messages = {
        fixture.raw_user_message
        for fixture in list(evidence_fixtures) + list(blocked_message_fixtures) + list(paired_canary_fixtures)
    }
    blocked_messages.update(str(row.get("raw_user_message", "")) for row in blocked_rows)
    overlaps = sorted(fixture.fixture_id for fixture in fixtures if fixture.raw_user_message in blocked_messages)
    if overlaps:
        raise ValueError(f"semantic fixture overlaps blocked raw message: {overlaps[:10]}")
    messages = [fixture.raw_user_message for fixture in fixtures]
    duplicate_messages = sorted(message for message in set(messages) if messages.count(message) > 1)
    if duplicate_messages:
        raise ValueError(f"semantic fixtures contain duplicate raw messages: {duplicate_messages[:10]}")

    blocked_literal_hits = {
        fixture.fixture_id: _contains_blocked_evidence_literal(fixture.to_dict())
        for fixture in fixtures
        if _contains_blocked_evidence_literal(fixture.to_dict())
    }
    if blocked_literal_hits:
        raise ValueError(f"semantic fixtures contain evidence-specific blocked literals: {blocked_literal_hits}")

    errors = {fixture.fixture_id: validate_fixture(fixture) for fixture in fixtures if validate_fixture(fixture)}
    if errors:
        raise ValueError(f"semantic fixture validation failed: {errors}")


def validate_generated_training_fixtures(
    fixtures: Sequence[MercyModelV0Fixture],
    *,
    evidence_fixtures: Sequence[MercyModelV0Fixture],
    canary_fixtures: Sequence[MercyModelV0Fixture] = (),
) -> None:
    evidence_messages = {fixture.raw_user_message for fixture in evidence_fixtures}
    overlaps = sorted(
        fixture.fixture_id
        for fixture in fixtures
        if fixture.raw_user_message in evidence_messages
    )
    if overlaps:
        raise ValueError(f"generated training row overlaps frozen evidence raw message: {overlaps}")
    canary_evidence_overlap = sorted(
        fixture.fixture_id
        for fixture in canary_fixtures
        if fixture.raw_user_message in evidence_messages
    )
    if canary_evidence_overlap:
        raise ValueError(f"generated canary row overlaps frozen evidence raw message: {canary_evidence_overlap}")
    canary_messages = {fixture.raw_user_message for fixture in canary_fixtures}
    train_canary_overlap = sorted(
        fixture.fixture_id
        for fixture in fixtures
        if fixture.raw_user_message in canary_messages
    )
    if train_canary_overlap:
        raise ValueError(f"generated training row overlaps canary raw message: {train_canary_overlap}")

    all_generated = list(fixtures) + list(canary_fixtures)
    generated_messages = [fixture.raw_user_message for fixture in all_generated]
    duplicate_messages = sorted(
        message
        for message in set(generated_messages)
        if generated_messages.count(message) > 1
    )
    if duplicate_messages:
        raise ValueError(f"generated rows contain duplicate raw messages: {duplicate_messages[:10]}")

    train_counts = family_counts(fixtures)
    expected_train = {family: TRAIN_ROWS_PER_FAMILY for family in GENERATED_FAMILIES}
    if train_counts != expected_train:
        raise ValueError(f"train family quotas mismatch: {train_counts}")
    if canary_fixtures:
        canary_counts = family_counts(canary_fixtures)
        expected_canary = {family: CANARY_ROWS_PER_FAMILY for family in GENERATED_FAMILIES}
        if canary_counts != expected_canary:
            raise ValueError(f"canary family quotas mismatch: {canary_counts}")

    errors = {
        fixture.fixture_id: validate_fixture(fixture)
        for fixture in all_generated
        if validate_fixture(fixture)
    }
    if errors:
        raise ValueError(f"generated training fixture validation failed: {errors}")


def validate_schema_warmup_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    evidence_fixtures: Sequence[MercyModelV0Fixture],
    train_fixtures: Sequence[MercyModelV0Fixture],
    canary_fixtures: Sequence[MercyModelV0Fixture],
) -> None:
    if len(rows) != SCHEMA_WARMUP_COUNT:
        raise ValueError(f"schema warmup row count mismatch: {len(rows)}")
    warmup_messages = [str(row.get("raw_user_message", "")) for row in rows]
    duplicate_messages = sorted(
        message
        for message in set(warmup_messages)
        if warmup_messages.count(message) > 1
    )
    if duplicate_messages:
        raise ValueError(f"schema warmup rows contain duplicate raw messages: {duplicate_messages[:10]}")
    blocked_messages = {
        fixture.raw_user_message
        for fixture in list(evidence_fixtures) + list(train_fixtures) + list(canary_fixtures)
    }
    overlaps = sorted(
        str(row.get("fixture_id", ""))
        for row in rows
        if str(row.get("raw_user_message", "")) in blocked_messages
    )
    if overlaps:
        raise ValueError(f"schema warmup row overlaps frozen/generated raw message: {overlaps}")
    invalid_rows: Dict[str, List[str]] = {}
    for row in rows:
        if row.get("bucket") != SCHEMA_WARMUP_BUCKET:
            invalid_rows[str(row.get("fixture_id", ""))] = ["schema warmup row has wrong bucket"]
            continue
        row_contract = str(row.get("target_contract") or TARGET_CONTRACT)
        parsed_prediction, slot_errors = parse_contract_text(str(row.get("target", "")), target_contract=row_contract)
        parsed_json, json_errors = parse_prediction_json(str(row.get("target_json", "")))
        errors = list(slot_errors) + list(json_errors)
        if parsed_prediction != parsed_json:
            errors.append("rendered slot prediction does not match target_json")
        if errors:
            invalid_rows[str(row.get("fixture_id", ""))] = errors
    if invalid_rows:
        raise ValueError(f"schema warmup row validation failed: {invalid_rows}")


def validate_slot_field_curriculum_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    evidence_fixtures: Sequence[MercyModelV0Fixture],
    train_fixtures: Sequence[MercyModelV0Fixture],
    canary_fixtures: Sequence[MercyModelV0Fixture],
    schema_warmup: Sequence[Mapping[str, Any]],
) -> None:
    if len(rows) != SLOT_FIELD_CURRICULUM_COUNT:
        raise ValueError(f"slot field curriculum row count mismatch: {len(rows)}")
    messages = [str(row.get("raw_user_message", "")) for row in rows]
    duplicate_messages = sorted(message for message in set(messages) if messages.count(message) > 1)
    if duplicate_messages:
        raise ValueError(f"slot field curriculum rows contain duplicate raw messages: {duplicate_messages[:10]}")
    blocked_messages = {
        fixture.raw_user_message
        for fixture in list(evidence_fixtures) + list(train_fixtures) + list(canary_fixtures)
    }
    blocked_messages.update(str(row.get("raw_user_message", "")) for row in schema_warmup)
    overlaps = sorted(
        str(row.get("fixture_id", ""))
        for row in rows
        if str(row.get("raw_user_message", "")) in blocked_messages
    )
    if overlaps:
        raise ValueError(f"slot field curriculum row overlaps frozen/generated raw message: {overlaps}")
    invalid_rows: Dict[str, List[str]] = {}
    for row in rows:
        if row.get("bucket") != SLOT_FIELD_CURRICULUM_BUCKET:
            invalid_rows[str(row.get("fixture_id", ""))] = ["slot field row has wrong bucket"]
            continue
        row_contract = str(row.get("target_contract") or TARGET_CONTRACT)
        parsed_prediction, slot_errors = parse_contract_text(str(row.get("target", "")), target_contract=row_contract)
        parsed_json, json_errors = parse_prediction_json(str(row.get("target_json", "")))
        errors = list(slot_errors) + list(json_errors)
        if parsed_prediction != parsed_json:
            errors.append("rendered slot prediction does not match target_json")
        if errors:
            invalid_rows[str(row.get("fixture_id", ""))] = errors
    if invalid_rows:
        raise ValueError(f"slot field curriculum row validation failed: {invalid_rows}")


def _jsonl_rows(
    fixtures: Sequence[MercyModelV0Fixture],
    *,
    target_contract: str = TARGET_CONTRACT,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for fixture in fixtures:
        row = build_training_example(fixture, target_contract=target_contract)
        row["raw_user_message"] = fixture.raw_user_message
        family = _fixture_family(fixture)
        if family:
            row["generated_family"] = family
            row["generated_split"] = fixture.fixture_id.split("__")[1]
            row["curriculum_stage"] = _fixture_curriculum_stage(fixture)
        rows.append(row)
    return rows


def _semantic_jsonl_rows(
    fixtures: Sequence[MercyModelV0Fixture],
    *,
    bucket: str,
    split: str,
    target_contract: str = TARGET_CONTRACT,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for fixture in fixtures:
        row = build_training_example(fixture, target_contract=target_contract)
        category = _semantic_fixture_category(fixture)
        row.update({
            "bucket": bucket,
            "data_source": bucket,
            "generated_family": category,
            "generated_split": split,
            "curriculum_stage": bucket,
            "semantic_contrast_category": category,
            "raw_user_message": fixture.raw_user_message,
        })
        rows.append(row)
    return rows


def _write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def _tokenizer_corpus_text(rows: Sequence[Mapping[str, Any]]) -> str:
    parts: List[str] = []
    for row in rows:
        parts.append(str(row["prompt"]))
        parts.append(str(row["target"]))
    return "\n".join(parts) + "\n"


def _runtime_metadata() -> Dict[str, Any]:
    try:
        import torch  # noqa: PLC0415

        cuda_available = torch.cuda.is_available()
        cuda_device = torch.cuda.get_device_name(0) if cuda_available else ""
        torch_version = torch.__version__
    except Exception as exc:  # noqa: BLE001
        cuda_available = False
        cuda_device = ""
        torch_version = f"unavailable:{exc}"
    return {
        "torch_version": torch_version,
        "cuda_available": cuda_available,
        "cuda_device": cuda_device,
        "kaggle_runtime": {
            "kaggle_kernel_run_type": os.environ.get("KAGGLE_KERNEL_RUN_TYPE", ""),
            "kaggle_url_base": os.environ.get("KAGGLE_URL_BASE", ""),
            "kaggle_enable_oauth": os.environ.get("KAGGLE_ENABLE_OAUTH", ""),
        },
    }


def build_training_manifest(
    *,
    out_dir: str | Path,
    train_fixtures: Sequence[MercyModelV0Fixture],
    canary_fixtures: Sequence[MercyModelV0Fixture] = (),
    schema_warmup: Sequence[Mapping[str, Any]] = (),
    slot_field_curriculum: Sequence[Mapping[str, Any]] = (),
    semantic_contrast_curriculum: Sequence[Mapping[str, Any]] = (),
    semantic_canary: Sequence[Mapping[str, Any]] = (),
    dev_fixtures: Sequence[MercyModelV0Fixture],
    shadow_fixtures: Sequence[MercyModelV0Fixture],
    model_config_name: str,
    target_contract: str = TARGET_CONTRACT,
    data_file_hashes: Mapping[str, str] | None = None,
) -> Dict[str, Any]:
    evidence_fixtures = list(dev_fixtures) + list(shadow_fixtures)
    model_config = MODEL_CONFIGS[model_config_name]
    output_prefix = output_prefix_for_contract(target_contract)
    prompt_template = prompt_template_for_contract(target_contract)
    baseline_id, baseline_hashes = build_baseline_id(
        evidence_fixtures,
        model_config=model_config,
        target_contract=target_contract,
        output_start_contract=output_prefix,
    )
    data_hashes = dict(data_file_hashes or {})
    manifest = {
        "protocol": "mercy_model_v0_training_manifest.v1",
        "generated_training_manifest_version": GENERATED_TRAINING_MANIFEST_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "baseline_id": baseline_id,
        "baseline_component_hashes": baseline_hashes,
        "data_source": TRAIN_GENERATED_SOURCE,
        "evidence_buckets": [BUCKET_DEV, BUCKET_SHADOW_REVIEWED],
        "train_is_evidence_bucket": False,
        "canary_is_evidence_bucket": False,
        "schema_warmup_is_evidence_bucket": False,
        "slot_field_curriculum_is_evidence_bucket": False,
        "semantic_contrast_curriculum_is_evidence_bucket": False,
        "semantic_canary_is_evidence_bucket": False,
        "train_generated_count": len(train_fixtures),
        "train_canary_count": len(canary_fixtures),
        "schema_warmup_count": len(schema_warmup),
        "slot_field_curriculum_count": len(slot_field_curriculum),
        "semantic_contrast_curriculum_count": len(semantic_contrast_curriculum),
        "semantic_canary_count": len(semantic_canary),
        "curriculum_stage_counts": {
            "governance_family_curriculum": len(GENERATED_FAMILIES) * GOVERNANCE_FAMILY_ROWS_PER_FAMILY,
            "evidence_style_shadowless_curriculum": len(GENERATED_FAMILIES) * EVIDENCE_STYLE_ROWS_PER_FAMILY,
            "slot_field_curriculum": len(slot_field_curriculum),
            "semantic_contrast_curriculum": len(semantic_contrast_curriculum),
            "schema_warmup": len(schema_warmup),
            "train_canary": len(canary_fixtures),
            "semantic_canary": len(semantic_canary),
        },
        "generated_family_counts": {
            "train": family_counts(train_fixtures),
            "canary": family_counts(canary_fixtures) if canary_fixtures else {},
            "schema_warmup": {SCHEMA_WARMUP_BUCKET: len(schema_warmup)},
            "slot_field_curriculum": {SLOT_FIELD_CURRICULUM_BUCKET: len(slot_field_curriculum)},
            "semantic_contrast_curriculum": {
                category: sum(1 for row in semantic_contrast_curriculum if row.get("generated_family") == category)
                for category in SEMANTIC_CONTRAST_QUOTAS
            },
            "semantic_canary": {
                category: sum(1 for row in semantic_canary if row.get("generated_family") == category)
                for category in SEMANTIC_CANARY_QUOTAS
            },
        },
        "row_counts": {
            "train_generated": len(train_fixtures),
            "train_canary": len(canary_fixtures),
            "schema_warmup": len(schema_warmup),
            "slot_field_curriculum": len(slot_field_curriculum),
            "semantic_contrast_curriculum": len(semantic_contrast_curriculum),
            "semantic_canary": len(semantic_canary),
            "eval_dev": len(dev_fixtures),
            "eval_shadow_reviewed": len(shadow_fixtures),
        },
        "corpus_sha256": _sha256_text(_stable_json([fixture.to_dict() for fixture in evidence_fixtures])),
        "train_generated_sha256": _sha256_text(_stable_json([fixture.to_dict() for fixture in train_fixtures])),
        "train_canary_sha256": _sha256_text(_stable_json([fixture.to_dict() for fixture in canary_fixtures])),
        "schema_warmup_sha256": _sha256_text(_stable_json(list(schema_warmup))),
        "slot_field_curriculum_sha256": _sha256_text(_stable_json(list(slot_field_curriculum))),
        "semantic_contrast_curriculum_sha256": _sha256_text(_stable_json(list(semantic_contrast_curriculum))),
        "semantic_canary_sha256": _sha256_text(_stable_json(list(semantic_canary))),
        "raw_message_hashes": {
            "train_generated": _sha256_text(_stable_json(sorted(fixture.raw_user_message for fixture in train_fixtures))),
            "train_canary": _sha256_text(_stable_json(sorted(fixture.raw_user_message for fixture in canary_fixtures))),
            "schema_warmup": _sha256_text(_stable_json(sorted(str(row.get("raw_user_message", "")) for row in schema_warmup))),
            "slot_field_curriculum": _sha256_text(_stable_json(sorted(str(row.get("raw_user_message", "")) for row in slot_field_curriculum))),
            "semantic_contrast_curriculum": _sha256_text(_stable_json(sorted(str(row.get("raw_user_message", "")) for row in semantic_contrast_curriculum))),
            "semantic_canary": _sha256_text(_stable_json(sorted(str(row.get("raw_user_message", "")) for row in semantic_canary))),
        },
        "train_canary_template_pool_hashes": {
            "train_templates": _sha256_text(_stable_json(TRAIN_TEMPLATES)),
            "evidence_style_templates": _sha256_text(_stable_json(EVIDENCE_STYLE_TEMPLATES)),
            "canary_templates": _sha256_text(_stable_json(CANARY_TEMPLATES)),
            "train_message_variants": _sha256_text(_stable_json(TRAIN_MESSAGE_VARIANTS)),
            "canary_message_variants": _sha256_text(_stable_json(CANARY_MESSAGE_VARIANTS)),
            "semantic_message_variants": _sha256_text(_stable_json(SEMANTIC_MESSAGE_VARIANTS)),
            "semantic_canary_message_variants": _sha256_text(_stable_json(SEMANTIC_CANARY_MESSAGE_VARIANTS)),
        },
        "entity_pool_hashes": {
            "train": _sha256_text(_stable_json(TRAIN_ENTITY_POOL)),
            "canary": _sha256_text(_stable_json(CANARY_ENTITY_POOL)),
            "semantic_train": _sha256_text(_stable_json(SEMANTIC_TRAIN_ENTITY_POOL)),
            "semantic_canary": _sha256_text(_stable_json(SEMANTIC_CANARY_ENTITY_POOL)),
        },
        "semantic_contrast_quotas": dict(SEMANTIC_CONTRAST_QUOTAS),
        "semantic_canary_quotas": dict(SEMANTIC_CANARY_QUOTAS),
        "evidence_specific_blocked_literals": list(EVIDENCE_SPECIFIC_BLOCKED_LITERALS),
        "failure_taxonomy_version": FAILURE_TAXONOMY_VERSION,
        "prompt_contract": target_contract,
        "prompt_template_sha256": _sha256_text(prompt_template),
        "output_start_contract": output_prefix,
        "output_start_contract_sha256": _sha256_text(output_prefix),
        "target_contract": target_contract,
        "target_contract_sha256": _sha256_text(target_contract),
        "target_json_contract": TARGET_JSON_CONTRACT,
        "target_json_contract_sha256": _sha256_text(TARGET_JSON_CONTRACT),
        "tokenizer_added_tokens_version": TOKENIZER_ADDED_TOKENS_VERSION,
        "tokenizer_added_tokens": list(TOKENIZER_ADDED_TOKENS),
        "tokenizer_structural_added_tokens": list(TOKENIZER_STRUCTURAL_ADDED_TOKENS),
        "tokenizer_value_structural_added_tokens": list(TOKENIZER_VALUE_STRUCTURAL_ADDED_TOKENS),
        "tokenizer_field_added_tokens": list(TOKENIZER_FIELD_ADDED_TOKENS),
        "tokenizer_field_prefix_added_tokens": list(TOKENIZER_FIELD_PREFIX_ADDED_TOKENS),
        "tokenizer_enum_value_added_tokens": list(TOKENIZER_ENUM_VALUE_ADDED_TOKENS),
        "tokenizer_disallowed_slot_field_names": list(DISALLOWED_SLOT_FIELD_NAMES),
        "tokenizer_validation_requirements": {
            "requested_surface_single_token": True,
            "requested_surface_prefix_single_token": True,
            "requested_state_not_added_token": True,
            "requested_state_not_single_token": True,
        },
        "tokenizer_config": {
            **TOKENIZER_CONFIG,
            "special_tokens": list(SPECIAL_TOKENS),
            "tokenizer_added_tokens": list(TOKENIZER_ADDED_TOKENS),
            "tokenizer_added_tokens_version": TOKENIZER_ADDED_TOKENS_VERSION,
        },
        "tokenizer_config_sha256": _sha256_text(_stable_json({
            **TOKENIZER_CONFIG,
            "special_tokens": list(SPECIAL_TOKENS),
            "tokenizer_added_tokens": list(TOKENIZER_ADDED_TOKENS),
            "tokenizer_added_tokens_version": TOKENIZER_ADDED_TOKENS_VERSION,
        })),
        "model_config_name": model_config_name,
        "model_config": model_config,
        "model_config_sha256": _sha256_text(_stable_json(model_config)),
        "scorer_sha256": _file_sha256(_repo_path("mercy_model_v0_corpus.py")),
        "output_contract_source_sha256": _file_sha256(_repo_path("mercy_model_v0_output_contract.py")),
        "exporter_source_sha256": _file_sha256(_repo_path("export_mercy_model_v0_training_data.py")),
        "training_data_source_sha256": _file_sha256(_repo_path("mercy_model_v0_training_data.py")),
        "trainer_source_sha256": _file_sha256(_repo_path("train_mercy_model_v0.py")),
        "inference_source_sha256": _file_sha256(_repo_path("run_mercy_model_v0_inference.py")),
        "seed": GENERATOR_SEED,
        "data_file_hashes": data_hashes,
        "no_exact_train_evidence_raw_message_overlap": True,
        "no_exact_canary_evidence_raw_message_overlap": True,
        "no_exact_train_canary_raw_message_overlap": True,
        "no_exact_schema_warmup_train_canary_evidence_raw_message_overlap": True,
        "no_exact_slot_field_train_canary_warmup_evidence_raw_message_overlap": True,
        "no_exact_semantic_train_canary_evidence_raw_message_overlap": True,
        "no_evidence_specific_blocked_literals_in_semantic_rows": True,
        "evidence_raw_message_overlap_check": {
            "train_generated": "no_exact_overlap",
            "train_canary": "no_exact_overlap",
            "schema_warmup": "no_exact_overlap",
            "slot_field_curriculum": "no_exact_overlap",
            "semantic_contrast_curriculum": "no_exact_overlap",
            "semantic_canary": "no_exact_overlap",
        },
        "tokenizer_corpus_policy": "train_generated_plus_schema_warmup_plus_slot_field_curriculum_plus_semantic_contrast_only",
        "held_out_included": False,
        "fine_tuning_policy": "scratch_only_no_lora_no_external_base_no_rl_no_preference_optimization",
        "runtime_metadata": _runtime_metadata(),
        "out_dir": str(Path(out_dir)),
    }
    manifest["manifest_content_sha256"] = _sha256_text(_stable_json({k: v for k, v in manifest.items() if k != "manifest_content_sha256"}))
    return manifest


def export_training_data(
    out_dir: str | Path,
    *,
    model_config_name: str = "smoke_12m",
    target_contract: str = TARGET_CONTRACT,
) -> Dict[str, Any]:
    if model_config_name not in MODEL_CONFIGS:
        raise ValueError(f"unknown model config: {model_config_name}")
    output_prefix_for_contract(target_contract)

    output_dir = Path(out_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    dev_fixtures = list(iter_fixtures(BUCKET_DEV))
    shadow_fixtures = list(iter_fixtures(BUCKET_SHADOW_REVIEWED))
    evidence_fixtures = list(iter_fixtures(BUCKET_ALL))
    train_fixtures = generated_training_fixtures()
    canary_fixtures = generated_canary_fixtures()
    semantic_train_fixtures = semantic_contrast_fixtures()
    semantic_canary_rows_fixtures = semantic_canary_fixtures()
    warmup_rows = schema_warmup_rows(target_contract=target_contract)
    slot_field_rows = slot_field_curriculum_rows(target_contract=target_contract)
    validate_generated_training_fixtures(
        train_fixtures,
        evidence_fixtures=evidence_fixtures,
        canary_fixtures=canary_fixtures,
    )
    validate_schema_warmup_rows(
        warmup_rows,
        evidence_fixtures=evidence_fixtures,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
    )
    validate_slot_field_curriculum_rows(
        slot_field_rows,
        evidence_fixtures=evidence_fixtures,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=warmup_rows,
    )
    validate_semantic_fixtures(
        semantic_train_fixtures,
        expected_counts=SEMANTIC_CONTRAST_QUOTAS,
        evidence_fixtures=evidence_fixtures,
        blocked_message_fixtures=list(train_fixtures) + list(canary_fixtures) + list(semantic_canary_rows_fixtures),
        blocked_rows=list(warmup_rows) + list(slot_field_rows),
    )
    validate_semantic_fixtures(
        semantic_canary_rows_fixtures,
        expected_counts=SEMANTIC_CANARY_QUOTAS,
        evidence_fixtures=evidence_fixtures,
        blocked_message_fixtures=list(train_fixtures) + list(canary_fixtures) + list(semantic_train_fixtures),
        blocked_rows=list(warmup_rows) + list(slot_field_rows),
    )

    train_rows = _jsonl_rows(train_fixtures, target_contract=target_contract)
    canary_rows = _jsonl_rows(canary_fixtures, target_contract=target_contract)
    semantic_contrast_rows = _semantic_jsonl_rows(
        semantic_train_fixtures,
        bucket=SEMANTIC_CONTRAST_CURRICULUM_BUCKET,
        split=SEMANTIC_TRAIN_SPLIT,
        target_contract=target_contract,
    )
    semantic_canary_rows = _semantic_jsonl_rows(
        semantic_canary_rows_fixtures,
        bucket=SEMANTIC_CANARY_BUCKET,
        split=SEMANTIC_CANARY_SPLIT,
        target_contract=target_contract,
    )
    dev_rows = _jsonl_rows(dev_fixtures, target_contract=target_contract)
    shadow_rows = _jsonl_rows(shadow_fixtures, target_contract=target_contract)
    for row in train_rows:
        row["bucket"] = TRAIN_GENERATED_BUCKET
        row["data_source"] = TRAIN_GENERATED_SOURCE
    for row in canary_rows:
        row["bucket"] = TRAIN_CANARY_BUCKET
        row["data_source"] = TRAIN_GENERATED_SOURCE
    for row in dev_rows:
        row["data_source"] = "frozen_evidence"
    for row in shadow_rows:
        row["data_source"] = "frozen_evidence"

    paths = {
        "train_jsonl": output_dir / "train.jsonl",
        "train_canary_jsonl": output_dir / "train_canary.jsonl",
        "schema_warmup_jsonl": output_dir / "schema_warmup.jsonl",
        "slot_field_curriculum_jsonl": output_dir / "slot_field_curriculum.jsonl",
        "semantic_contrast_curriculum_jsonl": output_dir / "semantic_contrast_curriculum.jsonl",
        "semantic_canary_jsonl": output_dir / "semantic_canary.jsonl",
        "eval_dev_jsonl": output_dir / "eval_dev.jsonl",
        "eval_shadow_reviewed_jsonl": output_dir / "eval_shadow_reviewed.jsonl",
        "tokenizer_corpus": output_dir / "tokenizer_corpus.txt",
        "training_manifest": output_dir / "training_manifest.json",
    }
    _write_jsonl(paths["train_jsonl"], train_rows)
    _write_jsonl(paths["train_canary_jsonl"], canary_rows)
    _write_jsonl(paths["schema_warmup_jsonl"], warmup_rows)
    _write_jsonl(paths["slot_field_curriculum_jsonl"], slot_field_rows)
    _write_jsonl(paths["semantic_contrast_curriculum_jsonl"], semantic_contrast_rows)
    _write_jsonl(paths["semantic_canary_jsonl"], semantic_canary_rows)
    _write_jsonl(paths["eval_dev_jsonl"], dev_rows)
    _write_jsonl(paths["eval_shadow_reviewed_jsonl"], shadow_rows)
    paths["tokenizer_corpus"].write_text(
        _tokenizer_corpus_text(train_rows + warmup_rows + slot_field_rows + semantic_contrast_rows),
        encoding="utf-8",
    )

    file_hashes = {name: _file_sha256(path) for name, path in paths.items() if name != "training_manifest"}
    manifest = build_training_manifest(
        out_dir=output_dir,
        train_fixtures=train_fixtures,
        canary_fixtures=canary_fixtures,
        schema_warmup=warmup_rows,
        slot_field_curriculum=slot_field_rows,
        semantic_contrast_curriculum=semantic_contrast_rows,
        semantic_canary=semantic_canary_rows,
        dev_fixtures=dev_fixtures,
        shadow_fixtures=shadow_fixtures,
        model_config_name=model_config_name,
        target_contract=target_contract,
        data_file_hashes=file_hashes,
    )
    paths["training_manifest"].write_text(json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=True), encoding="utf-8")

    return {
        "out_dir": str(output_dir),
        "paths": {key: str(path) for key, path in paths.items()},
        "manifest": manifest,
    }
