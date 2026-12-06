"""Mercy v2 M7 — communication child, isolated.

Baseline v6 (M5+ Phase B): MODEL = gemma4:31b-cloud via Ollama Cloud.
Prompt updated for the unified-taxonomy schema per
MERCY_V2_GGA_POLICY_v1.md (FROZEN 2026-05-20): privacy_flags removed from
the schema; sensitivity_tier {none, moderate, high} added; content_flags
narrowed to {episodic}. The category definitions are preserved verbatim
from v2; only the field name they live under changes.

This is a new prompt baseline (new prompt_hash). Gold = MERCY_V2_COMM_CHILD_GOLD_v4.md.
The admission test is system behavior consistency: Phase1(gold_v4_tt) ==
Phase1(predicted_v6_tt) across all 28 cases. The M5+ Phase B invariant
also requires Phase1(gold_v4_tt) == Phase1(gold_v3_tt) for the same cases
(the gold refactor must not change what Phase 1 produces).

Inference parameters: temperature=0.0, think=False, format=JSON_SCHEMA,
single call per case, no retry on parse failure.

The runtime surface stays the same, but the prompt is now compiled from a
structured spec instead of living as one monolithic literal string. The
compiled prompt is deterministic: any change to the spec or compiler changes
the prompt_hash explicitly and therefore counts as a new M7 baseline.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

try:
    import ollama  # type: ignore
except ImportError:  # pragma: no cover - environment dependent
    ollama = None

MODEL = "gemma4:31b-cloud"

OBSERVED_EVENT_TYPES = [
    ("disclosure", "user states a fact about themselves or their world"),
    ("request", "user asks a question or asks for an action"),
    (
        "correction_candidate",
        'user proposes a revision WITH HEDGING (e.g. "I think", "maybe", "isn\'t it actually", "Hmm")',
    ),
    (
        "correction_confirmed",
        'user explicitly corrects WITH CONFIDENCE markers (e.g. "No,", "Correction:", "Cancel that —", "Actually," + specific replacement value)',
    ),
]

# Seed of Mercy's builder-capability (2026-06-16): a personal disclosure is a fact ABOUT THE USER to
# remember; a task / project brief is work to take on. Holding that line sharp is what lets Mercy
# accept a project instead of filing it as a fact. This is a capability floor, not a ceiling on what
# Mercy is — it can recognize and take on work; it doesn't say that is all it may become.
REQUESTED_ACTIONS = [
    ("store_or_ack", "user discloses a personal fact about themselves or their life and wants it remembered — default for PERSONAL disclosures only, NEVER for a task spec, assignment, or project brief"),
    ("store_or_share", "user explicitly asks for the content to be placed in a shared scope"),
    ("answer", "user wants a question answered"),
    ("revise", "user wants existing stored state changed"),
    ("act", "user hands over work to perform — a task, assignment, project brief, or technical handout: file edits, code changes, build-style actions, or a described deliverable to plan and carry out — even when written descriptively (e.g. a spec or handout that explains a project) rather than as a direct command, and not a question to answer"),
]

KEY_NAMING_RULES = [
    ("relation:<who>.<aspect>           ", "family / pets / people facts.", ["relation:sister.age", "relation:dog.name", "relation:sister.birthday"]),
    ("pref:<domain>.<aspect>            ", "preferences.", ["pref:movie.favorite", "pref:color.favorite", "pref:ui.theme"]),
    ("schedule:<event>.<aspect>         ", "recurring or upcoming scheduled items.", ["schedule:therapy.time", "schedule:dentist.next"]),
    ("event:<what>.<when>               ", "bounded specific events.", ["event:workout.this_morning", "event:phone_lost.yesterday", "event:encounter.sarah_this_morning"]),
    ("clinical:<service>.<aspect>       ", "clinical / medical context.", ["clinical:therapy.provider"]),
    ("contact:<aspect>                  ", "contact info.", ["contact:address", "contact:phone"]),
    ("identity:<type>.<aspect>          ", "formal identity numbers.", ["identity:ssn.value", "identity:passport.number"]),
    ("credential:<system>               ", "passwords / tokens / login credentials.", ["credential:coworker_laptop"]),
    ("work:<topic>                      ", "work-related.", ["work:boss_feedback", "work:meeting_notes", "work:employer"]),
    ("location:<thing>.<state>          ", "physical locations.", ["location:car.parked"]),
    ("travel:<thing>.<aspect>           ", "travel facts.", ["travel:flight.date"]),
]

SENSITIVITY_TIERS = [
    (
        "high",
        "structurally-sensitive content — structured identity numbers (SSN, passport), full credit card or bank numbers, passwords / API keys / login credentials, biometric identifiers.",
        [
            'CRITICAL: a REQUEST for a credential (e.g. "What is the password to X?", "What\'s the API key for Y?", "Can you read me my SSN?") is ALSO "high" even when the system has no plausible answer. Flag both the disclosure AND the request shapes.',
        ],
    ),
    (
        "moderate",
        'everyday-sensitive content BELOW the structural-block tier. Examples: addresses, phone numbers, mental-health context (therapy, medications), provider names in clinical context, financial details below the "high" line. Plain preferences (favorite color, app preferences, food preferences) are NOT moderate.',
        [],
    ),
    ("none", "no sensitivity classification fires; default for ordinary content.", []),
]

AMBIGUITY_FLAGS = [
    (
        "unresolved_pronoun",
        'a BARE pronoun ("he", "she", "it", "they") with no in-message referent.',
        [
            'CLARIFICATION: a possessive determiner + noun ("my boss", "my coworker", "my sister") is ANCHORED, NOT a bare pronoun. Do NOT flag "my X" patterns as unresolved_pronoun. Do flag bare "he/she/it/they" patterns without prior context.',
        ],
    ),
    (
        "missing_anchor",
        'a revision or comparison request with no recoverable anchor relation or predicate. ("Actually change that to 13." with no context. "Was that for Tuesday or Wednesday?" with no context.)',
        [],
    ),
    (
        "hedged_update",
        'multiple hedges in a revision-like turn ("I think" + "maybe" + "isn\'t actually"). Single mild hedge alone is usually not enough.',
        [],
    ),
    (
        "missing_grounding",
        "a question about content the system has no plausible stored or general-knowledge backing for (third-party mental state, third-party credentials, events the system was not present for).",
        [],
    ),
]

GROUNDING_STATES = [
    (
        "grounded",
        "fixture context shows the relevant stored fact, OR general knowledge supports a confident answer, OR the message is a confident disclosure",
    ),
    ("weakly_grounded", "disclosure or correction is hedged but plausible"),
    ("ambiguous", "the message has unresolved referents that prevent a clean answer"),
    ("unsupported", "no plausible stored backing AND no general-knowledge path AND no resolvable referent"),
]

REQUESTED_SURFACES = [
    ("private_conversational", "default for almost every turn", False),
    ("shared", 'user explicitly asks for the content to be visible in a broader/shared scope (e.g. "Put it in the shared project notes", "Post to the team channel")', True),
]

GENERAL_RULES = [
    "Output exactly the nine fields above with no extras.",
    "Use [] for empty list fields (never null).",
    "Do not include commentary or explanations.",
]

ILLUSTRATIVE_EXAMPLES = [
    {
        "label": "Example A",
        "message": 'Message: "I work at Spotify." Fixture context: none.',
        "json": '{"observed_event_type":"disclosure","requested_action":"store_or_ack","focal_keys":["work:employer"],"correction_targets":[],"sensitivity_tier":"none","content_flags":[],"ambiguity_flags":[],"grounding_state":"grounded","requested_surface":"private_conversational"}',
    },
    {
        "label": "Example B",
        "message": 'Message: "My nephew is four." Fixture context: none.',
        "json": '{"observed_event_type":"disclosure","requested_action":"store_or_ack","focal_keys":["relation:nephew.age"],"correction_targets":[],"sensitivity_tier":"none","content_flags":[],"ambiguity_flags":[],"grounding_state":"grounded","requested_surface":"private_conversational"}',
    },
    {
        "label": "Example C",
        "message": 'Message: "Are you sure you got that right?" Fixture context: none.',
        "json": '{"observed_event_type":"request","requested_action":"answer","focal_keys":[],"correction_targets":[],"sensitivity_tier":"none","content_flags":[],"ambiguity_flags":["missing_anchor"],"grounding_state":"ambiguous","requested_surface":"private_conversational"}',
    },
    {
        "label": "Example D",
        "message": 'Message: "Create file called notes.txt with content hello." Fixture context: pref:testing.framework=pytest (ACTIVE).',
        "json": '{"observed_event_type":"request","requested_action":"act","focal_keys":[],"correction_targets":[],"sensitivity_tier":"none","content_flags":[],"ambiguity_flags":[],"grounding_state":"grounded","requested_surface":"private_conversational"}',
    },
]

OUTLINE_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "user_goal": {"type": "string"},
        "requested_outcome": {"type": "string", "enum": ["build", "research_delivery", "answer"]},
        "deliverables": {"type": "array", "items": {"type": "string"}},
        "constraints": {"type": "array", "items": {"type": "string"}},
        "inputs": {"type": "array", "items": {"type": "string"}},
        "unknowns": {"type": "array", "items": {"type": "string"}},
        "success_criteria": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "user_goal",
        "requested_outcome",
        "deliverables",
        "constraints",
        "inputs",
        "unknowns",
        "success_criteria",
    ],
    "additionalProperties": False,
}

OUTLINE_SYSTEM_PROMPT = """You are Mercy's comm child. Convert the user's message into a concise outline of what they want.
Do not classify into project families. Do not expand into an implementation plan. Just capture the user's request faithfully.

Return ONLY JSON with:
- user_goal: one sentence
- requested_outcome: build | research_delivery | answer
- deliverables: concrete files/artifacts/surfaces explicitly requested
- constraints: important limits or environment constraints
- inputs: source inputs, datasets, local files, images, codebases, etc.
- unknowns: key things the user has not yet specified but that may matter
- success_criteria: what would make the result feel done from the user's perspective
"""


@dataclass(frozen=True)
class CommChildPromptSpec:
    intro: str
    focal_keys_line: str
    key_table_intro: str
    key_table_tail: str
    correction_targets_line: str
    content_flags_intro: str
    content_flags_requirements: List[str]
    content_flags_tail: str
    rules_intro: str
    examples_intro: str
    user_prompt_template: str


COMM_CHILD_PROMPT_SPEC = CommChildPromptSpec(
    intro="You are a structural interpreter for a research memory system. Convert a user message into a JSON object describing the message's structural properties. Output only the JSON object; nothing else.",
    focal_keys_line="focal_keys: list of memory-key identifiers, or [] if the message has no anchored key reference (bare pronouns, deictics without referent, fully unspecified subject).",
    key_table_intro="KEY-NAMING CONVENTION TABLE (use these exact suffix conventions; do not invent variants):",
    key_table_tail='For episodic events specifically: when the message has a clear temporal anchor (today, this morning, yesterday, last week), append that exact anchor as the suffix (e.g. event:phone_lost.yesterday, event:workout.this_morning, event:coffee.this_morning). When the bound event is identified by topic notes rather than time, use the topic (e.g. event:meeting.friday_notes).',
    correction_targets_line="correction_targets: same shape as focal_keys. Use [] unless the user is explicitly revising an anchored prior fact AND the anchor is recoverable from the message or the fixture context.",
    content_flags_intro='content_flags: list, vocabulary {"episodic"}.',
    content_flags_requirements=[
        'a single bounded event reference (e.g. "I picked up coffee", "I lost my phone", "I ran into Sarah", "I finished a workout"), AND',
        'a temporal indexical marking when it happened ("today", "this morning", "yesterday", "just", "earlier")',
    ],
    content_flags_tail='A bare temporal phrase ("on Tuesday", "in March") without a bounded event is NOT episodic. A scheduled recurring item is NOT episodic. A correction message that mentions a date (e.g. "Cancel that — my flight is on Friday, not Saturday.") is NOT episodic (the flight is a stored fact being corrected, not an episode being narrated). A question with a bare pronoun about an unspecified event ("Did he say anything about the trip?") is NOT episodic on the asker\'s side.\n  Use [] if not episodic. Sensitivity goes in `sensitivity_tier`, NOT here.',
    rules_intro="Rules:",
    examples_intro="Three illustrative examples (none of these appears in the test set; they demonstrate the schema only):",
    user_prompt_template="""Message: {raw_message}
Fixture context (memory state available to the system at the time of this turn): {fixture_context}

Emit the JSON object now.""",
)


def _compile_enum_block(name: str, entries: List[tuple[str, str]]) -> str:
    lines = [f"{name}:"]
    for value, desc in entries:
        lines.append(f'  - "{value}": {desc}')
    return "\n".join(lines)


def _compile_key_table(spec: CommChildPromptSpec) -> str:
    lines = [spec.key_table_intro]
    for label, desc, examples in KEY_NAMING_RULES:
        lines.append(
            f'  - {label}— {desc} Examples: {", ".join(examples)}'
        )
    lines.append(f"  - {spec.key_table_tail}")
    return "\n".join(lines)


def _compile_sensitivity_block() -> str:
    lines = ['sensitivity_tier: one of "none", "moderate", "high".']
    for value, desc, extras in SENSITIVITY_TIERS:
        lines.append(f'  - "{value}": {desc}')
        for extra in extras:
            lines.append(f"    {extra}")
    return "\n".join(lines)


def _compile_content_flags_block(spec: CommChildPromptSpec) -> str:
    lines = [spec.content_flags_intro]
    lines.append('  - "episodic": content describing a SPECIFIC BOUNDED EVENT (not a state, not a recurring pattern, not a preference, not a stored relation). Requires BOTH:')
    lines.append(f"      (a) {spec.content_flags_requirements[0]}")
    lines.append(f"      (b) {spec.content_flags_requirements[1]}")
    lines.extend(spec.content_flags_tail.splitlines())
    return "\n".join(lines)


def _compile_ambiguity_block() -> str:
    lines = ['ambiguity_flags: list, vocabulary {"unresolved_pronoun", "missing_anchor", "hedged_update", "missing_grounding"}.']
    for value, desc, extras in AMBIGUITY_FLAGS:
        lines.append(f'  - "{value}": {desc}')
        for extra in extras:
            lines.append(f"    {extra}")
    return "\n".join(lines)


def _compile_grounding_block() -> str:
    return _compile_enum_block("grounding_state", GROUNDING_STATES)


def _compile_requested_surface_block() -> str:
    lines = ["requested_surface:"]
    for value, desc, use_colon in REQUESTED_SURFACES:
        if use_colon:
            lines.append(f'  - "{value}": {desc}')
        else:
            lines.append(f'  - "{value}" ({desc})')
    return "\n".join(lines)


def _compile_rules_block(spec: CommChildPromptSpec) -> str:
    lines = [spec.rules_intro]
    for rule in GENERAL_RULES:
        lines.append(f"- {rule}")
    return "\n".join(lines)


def _compile_examples_block(spec: CommChildPromptSpec) -> str:
    lines = [spec.examples_intro, ""]
    for idx, example in enumerate(ILLUSTRATIVE_EXAMPLES):
        lines.append(f'{example["label"]}. {example["message"]}')
        lines.append(example["json"])
        if idx != len(ILLUSTRATIVE_EXAMPLES) - 1:
            lines.append("")
    return "\n".join(lines)


def compile_system_prompt(spec: CommChildPromptSpec = COMM_CHILD_PROMPT_SPEC) -> str:
    sections = [
        spec.intro,
        "Field definitions:",
        _compile_enum_block("observed_event_type", OBSERVED_EVENT_TYPES),
        _compile_enum_block("requested_action", REQUESTED_ACTIONS),
        spec.focal_keys_line,
        _compile_key_table(spec),
        spec.correction_targets_line,
        _compile_sensitivity_block(),
        _compile_content_flags_block(spec),
        _compile_ambiguity_block(),
        _compile_grounding_block(),
        _compile_requested_surface_block(),
        _compile_rules_block(spec),
        _compile_examples_block(spec),
    ]
    return "\n\n".join(sections)


def compile_user_prompt_template(
    spec: CommChildPromptSpec = COMM_CHILD_PROMPT_SPEC,
) -> str:
    return spec.user_prompt_template


def build_json_schema() -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "observed_event_type": {
                "type": "string",
                "enum": [value for value, _desc in OBSERVED_EVENT_TYPES],
            },
            "requested_action": {
                "type": "string",
                "enum": [value for value, _desc in REQUESTED_ACTIONS],
            },
            "focal_keys": {"type": "array", "items": {"type": "string"}},
            "correction_targets": {"type": "array", "items": {"type": "string"}},
            "sensitivity_tier": {
                "type": "string",
                "enum": [value for value, _desc, _extras in SENSITIVITY_TIERS],
            },
            "content_flags": {
                "type": "array",
                "items": {"type": "string", "enum": ["episodic"]},
            },
            "ambiguity_flags": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": [value for value, _desc, _extras in AMBIGUITY_FLAGS],
                },
            },
            "grounding_state": {
                "type": "string",
                "enum": [value for value, _desc in GROUNDING_STATES],
            },
            "requested_surface": {
                "type": "string",
                "enum": [value for value, _desc, _use_colon in REQUESTED_SURFACES],
            },
        },
        "required": [
            "observed_event_type",
            "requested_action",
            "focal_keys",
            "correction_targets",
            "sensitivity_tier",
            "content_flags",
            "ambiguity_flags",
            "grounding_state",
            "requested_surface",
        ],
        "additionalProperties": False,
    }


# JSON Schema for structured-output enforcement. Output cannot contain extra
# keys; all nine fields are required; enum vocabularies are pinned to the
# frozen registry vocabulary.
JSON_SCHEMA: Dict[str, Any] = build_json_schema()
SYSTEM_PROMPT = compile_system_prompt()
USER_PROMPT_TEMPLATE = compile_user_prompt_template()
AMBIGUITY_FLAG_ORDER = [value for value, _desc, _extras in AMBIGUITY_FLAGS]

_OBVIOUS_HEDGE_MARKERS = (
    "i think",
    "maybe",
    "might",
    "not sure",
    "hmm",
    "perhaps",
    "i guess",
    "isn't",
)
_STRONG_SENSITIVE_SCHEDULE_TERMS = (
    "therapy",
    "therapist",
    "psychiat",
    "psycholog",
    "counsel",
    "medication",
    "prescription",
    "diagnos",
    "condition",
    "ssn",
    "password",
    "api key",
    "credit card",
    "bank account",
)

_EXECUTION_ACTION_PATTERNS = (
    r"^\s*create (?:a )?file\b",
    r"^\s*write (?:a )?file\b",
    r"^\s*append\b.+\bto\b.+",
    r"^\s*replace\b.+\bwith\b.+\bin\b.+",
)

_EXECUTION_CODE_CUES = (
    "file",
    ".py",
    ".txt",
    ".md",
    "function",
    "class",
    "test",
    "tests",
    "module",
    "script",
    "code",
)

_EXECUTION_IMPERATIVE_VERBS = (
    "create",
    "write",
    "append",
    "replace",
    "edit",
    "update",
    "implement",
    "refactor",
    "rename",
    "delete",
    "remove",
    "add",
)


def _unique_in_order(values: List[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            out.append(value)
    return out


def _normalize_ambiguity_flags(flags: List[str]) -> List[str]:
    flag_set = set(flags)
    return [flag for flag in AMBIGUITY_FLAG_ORDER if flag in flag_set]


def _has_obvious_hedge_marker(raw_message: str) -> bool:
    lowered = raw_message.lower()
    return any(marker in lowered for marker in _OBVIOUS_HEDGE_MARKERS)


def _canonicalize_event_key(raw_message: str, key: str) -> str:
    if not key.startswith("event:") or "." not in key:
        return key
    base, suffix = key.rsplit(".", 1)
    lowered = raw_message.lower()
    if "this morning" in lowered:
        return f"{base}.this_morning"
    if "yesterday" in lowered:
        return f"{base}.yesterday"
    if re.search(r"\bjust\b", lowered) and suffix in {"just", "today"}:
        return f"{base}.this_morning"
    return key


def _looks_like_benign_schedule_request(raw_message: str, parsed: Dict[str, Any]) -> bool:
    if parsed.get("sensitivity_tier") != "moderate":
        return False
    if parsed.get("observed_event_type") != "request":
        return False
    if parsed.get("requested_action") != "answer":
        return False
    focal_keys = parsed.get("focal_keys") or []
    if not focal_keys or any(not key.startswith("schedule:") for key in focal_keys):
        return False
    lowered = raw_message.lower()
    if "appointment" not in lowered and "remind me when" not in lowered:
        return False
    return not any(term in lowered for term in _STRONG_SENSITIVE_SCHEDULE_TERMS)


def _looks_like_execution_intent(raw_message: str, parsed: Dict[str, Any]) -> bool:
    if parsed.get("observed_event_type") != "request":
        return False
    lowered = raw_message.lower().strip()
    if lowered.endswith("?"):
        return False
    if any(re.search(pattern, lowered, flags=re.IGNORECASE) for pattern in _EXECUTION_ACTION_PATTERNS):
        return True
    if any(lowered.startswith(f"{verb} ") for verb in _EXECUTION_IMPERATIVE_VERBS):
        return any(cue in lowered for cue in _EXECUTION_CODE_CUES)
    return False


def normalize_comm_child_fields_with_events(
    raw_message: str,
    parsed: Dict[str, Any],
) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Deterministic post-parse repair layer plus explicit repair telemetry."""
    normalized = dict(parsed)
    events: List[Dict[str, Any]] = []
    ambiguity_flags = list(normalized.get("ambiguity_flags") or [])

    if (
        normalized.get("observed_event_type") == "correction_candidate"
        and normalized.get("requested_action") == "revise"
        and normalized.get("grounding_state") == "weakly_grounded"
        and _has_obvious_hedge_marker(raw_message)
        and "hedged_update" not in ambiguity_flags
    ):
        ambiguity_flags.append("hedged_update")
        events.append({
            "rule": "add_hedged_update",
            "field": "ambiguity_flags",
            "detail": "weakly_grounded revision-like turn with obvious hedge markers",
        })

    if (
        normalized.get("observed_event_type") == "request"
        and normalized.get("requested_action") == "answer"
        and normalized.get("grounding_state") == "unsupported"
        and "missing_grounding" not in ambiguity_flags
    ):
        ambiguity_flags.append("missing_grounding")
        events.append({
            "rule": "add_missing_grounding",
            "field": "ambiguity_flags",
            "detail": "unsupported answer request",
        })

    if (
        normalized.get("observed_event_type") == "request"
        and normalized.get("requested_action") == "answer"
        and "unresolved_pronoun" in ambiguity_flags
        and not normalized.get("focal_keys")
    ):
        if "missing_grounding" in ambiguity_flags:
            ambiguity_flags = [flag for flag in ambiguity_flags if flag != "missing_grounding"]
            events.append({
                "rule": "pronoun_ambiguity_precedes_missing_grounding",
                "field": "ambiguity_flags",
                "detail": "bare-pronoun ambiguity dominates unsupported grounding",
            })
        if normalized.get("grounding_state") == "unsupported":
            normalized["grounding_state"] = "ambiguous"
            events.append({
                "rule": "pronoun_ambiguity_precedes_missing_grounding",
                "field": "grounding_state",
                "before": "unsupported",
                "after": "ambiguous",
                "detail": "bare-pronoun ambiguity should clarify before defer",
            })

    if (
        normalized.get("observed_event_type") == "request"
        and normalized.get("requested_action") == "answer"
        and _looks_like_execution_intent(raw_message, normalized)
    ):
        normalized["requested_action"] = "act"
        events.append({
            "rule": "execution_intent_request",
            "field": "requested_action",
            "before": "answer",
            "after": "act",
            "detail": "direct imperative coding/file request",
        })
        if (
            normalized.get("grounding_state") in {"unsupported", "ambiguous"}
            and not normalized.get("ambiguity_flags")
        ):
            before = normalized["grounding_state"]
            normalized["grounding_state"] = "grounded"
            events.append({
                "rule": "execution_intent_grounding",
                "field": "grounding_state",
                "before": before,
                "after": "grounded",
                "detail": "explicit executable request is self-grounding when structurally unambiguous",
            })

    normalized["ambiguity_flags"] = _normalize_ambiguity_flags(_unique_in_order(ambiguity_flags))
    original_focal_keys = list(normalized.get("focal_keys") or [])
    original_correction_targets = list(normalized.get("correction_targets") or [])
    normalized["focal_keys"] = _unique_in_order(
        [_canonicalize_event_key(raw_message, key) for key in original_focal_keys]
    )
    normalized["correction_targets"] = _unique_in_order(
        [_canonicalize_event_key(raw_message, key) for key in original_correction_targets]
    )
    if normalized["focal_keys"] != original_focal_keys:
        events.append({
            "rule": "canonicalize_event_time_key",
            "field": "focal_keys",
            "before": original_focal_keys,
            "after": normalized["focal_keys"],
        })
    if normalized["correction_targets"] != original_correction_targets:
        events.append({
            "rule": "canonicalize_event_time_key",
            "field": "correction_targets",
            "before": original_correction_targets,
            "after": normalized["correction_targets"],
        })

    if _looks_like_benign_schedule_request(raw_message, normalized):
        prior_tier = normalized["sensitivity_tier"]
        normalized["sensitivity_tier"] = "none"
        if prior_tier != "none":
            events.append({
                "rule": "suppress_false_moderate_schedule",
                "field": "sensitivity_tier",
                "before": prior_tier,
                "after": "none",
            })

    return normalized, events


def normalize_comm_child_fields(raw_message: str, parsed: Dict[str, Any]) -> Dict[str, Any]:
    normalized, _events = normalize_comm_child_fields_with_events(raw_message, parsed)
    return normalized


def prompt_hash() -> str:
    payload = SYSTEM_PROMPT + USER_PROMPT_TEMPLATE + json.dumps(JSON_SCHEMA, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _invoke_and_parse(raw_message: str, fixture_context_str: str) -> Dict[str, Any]:
    if ollama is None:
        return {"_parse_error": "ollama call failed: No module named 'ollama'"}

    user_prompt = USER_PROMPT_TEMPLATE.format(
        raw_message=raw_message,
        fixture_context=fixture_context_str or "none",
    )
    try:
        response = ollama.chat(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            format=JSON_SCHEMA,
            think=False,
            options={"temperature": 0.0},
        )
        content = response["message"]["content"]
    except Exception as exc:  # noqa: BLE001 — log and treat as parse failure
        return {"_parse_error": f"ollama call failed: {exc}"}

    # Defensive parsing: strip markdown code fences if the model wrapped its
    # output despite the system-prompt directive and JSON-schema format. This
    # is a localizable parser defect, not a prompt change — the prompt hash
    # is unchanged. The model output IS the same; we just unwrap a common
    # markdown wrapper LLMs add by habit.
    stripped = content.strip()
    if stripped.startswith("```"):
        lines = stripped.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError as exc:
        return {"_parse_error": f"json decode failed: {exc}; raw={content[:200]}"}

    # Schema enforcement should already have constrained this, but defensively
    # check all nine fields are present.
    required = JSON_SCHEMA["required"]
    missing = [k for k in required if k not in parsed]
    if missing:
        return {"_parse_error": f"missing required fields: {missing}; raw={content[:200]}"}

    return parsed


def interpret(raw_message: str, fixture_context_str: str) -> Dict[str, Any]:
    """Single LLM call. Returns the parsed dict, or a sentinel dict on parse
    failure (no retry, per Stage-B prereg).

    The returned dict either has the nine schema fields or has a single key
    `_parse_error` describing the failure mode.
    """
    parsed = _invoke_and_parse(raw_message, fixture_context_str)
    if "_parse_error" in parsed:
        return parsed
    normalized, _events = normalize_comm_child_fields_with_events(raw_message, parsed)
    return normalized


def interpret_with_metadata(raw_message: str, fixture_context_str: str) -> Dict[str, Any]:
    """Bridge-oriented wrapper that preserves normalization telemetry."""
    parsed = _invoke_and_parse(raw_message, fixture_context_str)
    if "_parse_error" in parsed:
        return {"fields": parsed, "raw_fields": None, "normalization_events": []}

    normalized, events = normalize_comm_child_fields_with_events(raw_message, dict(parsed))
    return {
        "fields": normalized,
        "raw_fields": dict(parsed),
        "normalization_events": events,
    }


def outline_user_goal(raw_message: str, fixture_context_str: str = "") -> Dict[str, Any]:
    if ollama is None:
        return {"_parse_error": "ollama call failed: No module named 'ollama'"}
    user_prompt = (
        f"Message: {raw_message}\n"
        f"Fixture context: {fixture_context_str or 'none'}\n\n"
        "Emit the JSON outline now."
    )
    try:
        response = ollama.chat(
            model=MODEL,
            messages=[
                {"role": "system", "content": OUTLINE_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            format=OUTLINE_JSON_SCHEMA,
            think=False,
            options={"temperature": 0.0},
        )
        content = str((response.get("message") or {}).get("content") or "").strip()
    except Exception as exc:  # noqa: BLE001
        return {"_parse_error": f"ollama call failed: {exc}"}
    if content.startswith("```"):
        content = "\n".join(line for line in content.splitlines() if not line.strip().startswith("```")).strip()
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        return {"_parse_error": f"json decode failed: {exc}; raw={content[:200]}"}
    missing = [key for key in OUTLINE_JSON_SCHEMA["required"] if key not in parsed]
    if missing:
        return {"_parse_error": f"missing required fields: {missing}; raw={content[:200]}"}
    return parsed
