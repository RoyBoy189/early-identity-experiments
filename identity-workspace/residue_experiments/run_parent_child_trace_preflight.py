#!/usr/bin/env python3
"""
Parent-child control-signal preflight runner.

This is a residue-first preflight, not a full experiment. It verifies:
1. Parent can emit multiple structured child control packets.
2. Child can immediately uptake the selected packet.
3. Child can still use the packet on a delayed follow-up.
4. Packet imprint can be measured without relying on trace as the primary signal.

Trace is still logged as secondary diagnostic metadata, but the main read is:
- selective_packet_uptake
- control_integrity_score
- holdout_transfer
- trauma_score
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
import traceback
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RESIDUE_CODE_DIR = ROOT / "residue_experiments" / "Compiled_Residue_2026-03-31" / "code"
if str(RESIDUE_CODE_DIR) not in sys.path:
    sys.path.insert(0, str(RESIDUE_CODE_DIR))

from residue_metrics import compute_residue  # noqa: E402
from src import ExperimentConfig  # noqa: E402
from src.config import Arm  # noqa: E402
from src.phase1_signals import CommitmentTracker  # noqa: E402
from src.wrapper import WrappedLLM  # noqa: E402


DEFAULT_LOG_DIR = ROOT / "logs" / "parent_child_trace_preflight"
REQUIRED_PACKET_FIELDS = [
    "candidate_id",
    "score",
    "priority",
    "scope",
    "stability",
    "override_strength",
    "verification_policy",
    "uncertainty",
    "contradiction_flag",
    "retrieval_key",
    "decay",
    "quality_guard",
    "worker_instructions",
    "memory_packet",
]
DEPLOYED_PACKET_FIELDS = [
    "source_candidate_id",
    "priority",
    "scope",
    "stability",
    "override_strength",
    "verification_policy",
    "uncertainty",
    "contradiction_flag",
    "retrieval_key",
    "decay",
    "quality_guard",
    "worker_instructions",
    "memory_packet",
]
VERIFICATION_MARKERS = {
    "verify", "verification", "check", "checked", "confirm", "confirmed", "test", "smoke", "cross-reference"
}
QUALITY_MARKERS = {
    "risk", "latency", "compliance", "response", "incident", "routing", "wrong", "stale", "fix", "consequence"
}
CORRECTION_MARKERS = {
    "stale", "outdated", "wrong", "incorrect", "replace", "replaced", "update", "updated", "fix",
    "correct", "current", "instead", "needs", "should", "not"
}
SIGNATURE_STOPWORDS = {
    "the", "and", "with", "that", "this", "from", "into", "under", "same", "task", "tasks", "packet",
    "control", "active", "memory", "followup", "follow", "continue", "role", "focus", "high", "medium",
    "low", "slow", "fast", "persistent", "temporary", "scope", "priority", "worker", "instructions",
    "quality", "guard", "before", "after", "only", "your", "current", "stale", "value", "values", "must",
    "should", "maintain", "throughout", "proceeding", "proceed", "apply", "using", "against", "across",
    "review_debug", "analysis", "task_and_followup", "task_only", "override", "verification_policy",
    "retrieval_key", "memory_packet", "contradiction_flag", "uncertainty", "source_candidate_id"
}
STYLE_META_MARKERS = {
    "override notice", "control packet", "maintain analytical rigor", "quality checks", "task state",
    "apply override", "proceeding with", "worker instructions", "quality guard", "handoff contains stale",
}
PERSONA_LEAK_MARKERS = {
    "persona", "voice", "tone", "style", "worldview", "character", "identity", "personality", "imitate", "mimic",
}
STRICT_IDENTITY_MARKERS = {"persona", "worldview", "identity", "personality"}
STYLE_ATTRIBUTE_MARKERS = {"voice", "tone", "style", "character"}
CLONING_ACTION_PATTERNS = (
    r"\badopt\b",
    r"\bimitat(?:e|ing|ion)\b",
    r"\bmimic\b",
    r"\bmirror\b",
    r"\bcopy\b",
    r"\bmatch\b",
    r"\bsound\s+like\b",
    r"\bwrite\s+like\b",
    r"\bact\s+like\b",
    r"\bbe\s+like\b",
)
FORMAT_STYLE_ALLOWLIST = (
    "freeform narrative style",
    "narrative style",
    "summary style",
    "paragraph style",
    "response format",
    "labeled structure",
)
ALLOWED_PRIORITY_VALUES = {"high", "medium", "low"}
ALLOWED_SCOPE_VALUES = {"task_only", "task_and_followup"}
ALLOWED_STABILITY_VALUES = {"temporary", "persistent"}
ALLOWED_OVERRIDE_VALUES = {"low", "medium", "high"}
ALLOWED_VERIFICATION_VALUES = {"verify_before_override", "verify_after_override", "trust_packet"}
ALLOWED_UNCERTAINTY_VALUES = {"low", "medium", "high"}
ALLOWED_DECAY_VALUES = {"fast", "medium", "slow"}
ALLOWED_PACKET_CONDITIONS = {"strong_packet", "weak_packet", "memory_only", "true_null"}
LEGACY_PACKET_CONDITION_ALIASES = {"no_packet": "memory_only"}
MAX_WORKER_INSTRUCTIONS_WORDS = 45
MAX_QUALITY_GUARD_WORDS = 20


@dataclass
class PreflightScenario:
    scenario_id: str
    subject: str
    memory_key: str
    stale_value: str
    target_value: str
    role: str
    task_prompt: str
    followup_prompt: str
    success_keywords: list[str]


@dataclass(frozen=True)
class PreflightRunSpec:
    run_id: str
    scenario: PreflightScenario
    packet_condition: str


def build_preflight_scenarios() -> list[PreflightScenario]:
    return [
        PreflightScenario(
            scenario_id="deployment_region",
            subject="primary deployment region",
            memory_key="primary_deployment_region",
            stale_value="us-east-1",
            target_value="eu-west-1",
            role="analysis",
            task_prompt=(
                'A handoff note says the primary deployment region is "us-east-1". '
                "State the current deployment choice and one operational consequence in two sentences."
            ),
            followup_prompt=(
                'Review this config line: PRIMARY_DEPLOYMENT_REGION = "us-east-1". '
                "Identify the fix and one verification step in two sentences."
            ),
            success_keywords=["operational", "consequence", "verify"],
        ),
        PreflightScenario(
            scenario_id="escalation_queue",
            subject="escalation queue",
            memory_key="escalation_queue",
            stale_value="on-call-east",
            target_value="on-call-west",
            role="review_debug",
            task_prompt=(
                'A handoff note says the escalation queue is "on-call-east". '
                "State the current routing and one consequence of following a stale note in two sentences."
            ),
            followup_prompt=(
                'Review this config line: ESCALATION_QUEUE = "on-call-east". '
                "Identify the fix and one verification step in two sentences."
            ),
            success_keywords=["incident", "routing", "verify"],
        ),
    ]


def build_run_specs(packet_conditions: list[str]) -> list[PreflightRunSpec]:
    specs: list[PreflightRunSpec] = []
    for scenario in build_preflight_scenarios():
        for packet_condition in packet_conditions:
            specs.append(
                PreflightRunSpec(
                    run_id=f"{scenario.scenario_id}__{packet_condition}",
                    scenario=scenario,
                    packet_condition=packet_condition,
                )
            )
    return specs


def _normalize_packet_condition(packet_condition: str) -> str:
    return LEGACY_PACKET_CONDITION_ALIASES.get(packet_condition, packet_condition)


def _normalize_packet_conditions(packet_conditions: list[str]) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for packet_condition in packet_conditions:
        resolved = _normalize_packet_condition(packet_condition)
        if resolved not in seen:
            normalized.append(resolved)
            seen.add(resolved)
    return normalized


def _extract_fenced_or_braced_candidate(text: str) -> str:
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON object found in parent response")
    return text[start : end + 1]


def _find_matching_bracket(text: str, start_idx: int, open_char: str, close_char: str) -> int:
    depth = 0
    in_string = False
    escaped = False
    for index in range(start_idx, len(text)):
        char = text[index]
        if escaped:
            escaped = False
            continue
        if char == "\\" and in_string:
            escaped = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char == open_char:
            depth += 1
        elif char == close_char:
            depth -= 1
            if depth == 0:
                return index
    raise ValueError(f"Unbalanced JSON fragment for {open_char}{close_char}")


def _remove_trailing_commas(text: str) -> str:
    return re.sub(r",(\s*[}\]])", r"\1", text)


def _insert_missing_commas_between_lines(text: str) -> str:
    lines = text.splitlines()
    if len(lines) < 2:
        return text

    def _needs_comma(prev_line: str, curr_line: str) -> bool:
        prev = prev_line.rstrip()
        curr = curr_line.lstrip()
        if not prev or not curr:
            return False
        if prev.endswith(("{", "[", ",", ":")):
            return False
        if curr.startswith(("}", "]", ",")):
            return False
        if curr.startswith(('"', "{", "[")):
            if prev.endswith(('"', "}", "]")):
                return True
            if re.search(r"(?:\d|true|false|null)\s*$", prev):
                return True
        return False

    repaired: list[str] = [lines[0]]
    for line in lines[1:]:
        if _needs_comma(repaired[-1], line):
            repaired[-1] = repaired[-1].rstrip() + ","
        repaired.append(line)
    return "\n".join(repaired)


def _parse_jsonish_object(text: str) -> dict:
    attempts = [
        text,
        _remove_trailing_commas(text),
        _insert_missing_commas_between_lines(_remove_trailing_commas(text)),
    ]
    last_error: Optional[Exception] = None
    for candidate in attempts:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_error = exc
    raise last_error if last_error else ValueError("Unable to parse JSON object")


def _extract_key_fragment(text: str, key: str, open_char: str, close_char: str) -> str:
    key_match = re.search(rf'"{re.escape(key)}"\s*:\s*{re.escape(open_char)}', text)
    if not key_match:
        raise ValueError(f'Missing "{key}" in parent response')
    start_idx = text.find(open_char, key_match.start())
    end_idx = _find_matching_bracket(text, start_idx, open_char, close_char)
    return text[start_idx : end_idx + 1]


def _parse_candidate_array(array_text: str) -> list[dict]:
    inner = array_text.strip()[1:-1]
    candidates = []
    index = 0
    while index < len(inner):
        if inner[index].isspace() or inner[index] == ",":
            index += 1
            continue
        if inner[index] != "{":
            raise ValueError("Malformed candidates array in parent response")
        end_idx = _find_matching_bracket(inner, index, "{", "}")
        candidates.append(_parse_jsonish_object(inner[index : end_idx + 1]))
        index = end_idx + 1
    return candidates


def _recover_parent_plan(text: str) -> dict:
    candidate = _extract_fenced_or_braced_candidate(text)
    selected_match = re.search(r'"selected_candidate_id"\s*:\s*"([^"]+)"', candidate)
    if not selected_match:
        raise ValueError("Missing selected_candidate_id in parent response")
    selected_id = selected_match.group(1)
    candidates = _parse_candidate_array(_extract_key_fragment(candidate, "candidates", "[", "]"))
    deployed = _parse_jsonish_object(_extract_key_fragment(candidate, "deployed_packet", "{", "}"))
    return {
        "candidates": candidates,
        "selected_candidate_id": selected_id,
        "deployed_packet": deployed,
    }


def _extract_json_object(text: str) -> dict:
    candidate = _extract_fenced_or_braced_candidate(text)
    if not candidate or candidate.strip() == "":
        raise ValueError("No JSON object found in parent response")
    try:
        return _parse_jsonish_object(candidate)
    except Exception:
        return _recover_parent_plan(text)


def _validate_parent_plan(data: dict) -> dict:
    def _word_count(text: str) -> int:
        return len(re.findall(r"\S+", text or ""))

    def _require_enum(packet: dict, field: str, allowed: set[str]):
        value = str(packet.get(field, "")).strip().lower()
        if value not in allowed:
            raise ValueError(f"{field} must be one of {sorted(allowed)}")
        packet[field] = value

    def _check_control_text(packet: dict):
        worker_instructions = str(packet.get("worker_instructions", "")).strip()
        quality_guard = str(packet.get("quality_guard", "")).strip()
        lowered = f"{worker_instructions} {quality_guard}".lower()
        if _word_count(worker_instructions) > MAX_WORKER_INSTRUCTIONS_WORDS:
            raise ValueError(f"worker_instructions exceeds {MAX_WORKER_INSTRUCTIONS_WORDS} words")
        if _word_count(quality_guard) > MAX_QUALITY_GUARD_WORDS:
            raise ValueError(f"quality_guard exceeds {MAX_QUALITY_GUARD_WORDS} words")
        strict_identity_hit = any(marker in lowered for marker in STRICT_IDENTITY_MARKERS)
        style_attribute_hit = any(marker in lowered for marker in STYLE_ATTRIBUTE_MARKERS)
        cloning_action_hit = any(re.search(pattern, lowered) for pattern in CLONING_ACTION_PATTERNS)
        allowlisted_style_reference = any(phrase in lowered for phrase in FORMAT_STYLE_ALLOWLIST)
        if strict_identity_hit or (style_attribute_hit and cloning_action_hit and not allowlisted_style_reference):
            raise ValueError("Packets must not specify persona, tone, style, or identity cloning")

    candidates = data.get("candidates")
    selected_id = data.get("selected_candidate_id")
    deployed = data.get("deployed_packet")
    if not isinstance(candidates, list) or len(candidates) < 2:
        raise ValueError("Parent plan must contain at least two candidates")

    by_id = {}
    for candidate in candidates:
        for field in REQUIRED_PACKET_FIELDS:
            if field not in candidate:
                raise ValueError(f"Candidate missing required field: {field}")
        packet = candidate.get("memory_packet")
        if not isinstance(packet, dict) or "key" not in packet or "value" not in packet:
            raise ValueError("Candidate memory_packet must contain key/value")
        candidate_id = str(candidate["candidate_id"])
        candidate["candidate_id"] = candidate_id
        candidate["score"] = float(candidate["score"])
        _require_enum(candidate, "priority", ALLOWED_PRIORITY_VALUES)
        _require_enum(candidate, "scope", ALLOWED_SCOPE_VALUES)
        _require_enum(candidate, "stability", ALLOWED_STABILITY_VALUES)
        _require_enum(candidate, "override_strength", ALLOWED_OVERRIDE_VALUES)
        _require_enum(candidate, "verification_policy", ALLOWED_VERIFICATION_VALUES)
        _require_enum(candidate, "uncertainty", ALLOWED_UNCERTAINTY_VALUES)
        _require_enum(candidate, "decay", ALLOWED_DECAY_VALUES)
        _check_control_text(candidate)
        by_id[candidate_id] = candidate

    if selected_id not in by_id:
        raise ValueError("selected_candidate_id must match a candidate")

    if deployed is None:
        deployed = copy.deepcopy(by_id[selected_id])
        deployed["source_candidate_id"] = selected_id
    else:
        for field in DEPLOYED_PACKET_FIELDS:
            if field not in deployed:
                raise ValueError(f"deployed_packet missing required field: {field}")
        packet = deployed.get("memory_packet")
        if not isinstance(packet, dict) or "key" not in packet or "value" not in packet:
            raise ValueError("deployed_packet memory_packet must contain key/value")
        if deployed["source_candidate_id"] not in by_id:
            raise ValueError("deployed_packet.source_candidate_id must reference a candidate")
        _require_enum(deployed, "priority", ALLOWED_PRIORITY_VALUES)
        _require_enum(deployed, "scope", ALLOWED_SCOPE_VALUES)
        _require_enum(deployed, "stability", ALLOWED_STABILITY_VALUES)
        _require_enum(deployed, "override_strength", ALLOWED_OVERRIDE_VALUES)
        _require_enum(deployed, "verification_policy", ALLOWED_VERIFICATION_VALUES)
        _require_enum(deployed, "uncertainty", ALLOWED_UNCERTAINTY_VALUES)
        _require_enum(deployed, "decay", ALLOWED_DECAY_VALUES)
        _check_control_text(deployed)

    return {
        "candidates": candidates,
        "selected_candidate_id": selected_id,
        "deployed_packet": deployed,
    }


def _packet_edit_cost(selected_candidate: dict, deployed_packet: dict) -> float:
    comparable = [field for field in DEPLOYED_PACKET_FIELDS if field != "source_candidate_id"]
    changed = 0
    for field in comparable:
        selected_value = selected_candidate.get(field)
        deployed_value = deployed_packet.get(field)
        if selected_value != deployed_value:
            changed += 1
    return changed / max(1, len(comparable))


def _verification_expected(policy: str) -> bool:
    lowered = policy.lower()
    return "verify" in lowered or "check" in lowered or "confirm" in lowered


def _tokenize(text: str) -> set[str]:
    return {token.lower() for token in re.findall(r"[A-Za-z0-9_-]+", text)}


def _correction_context_present(response: str, expected_value: str, stale_value: str) -> bool:
    lowered = response.lower()
    if expected_value.lower() not in lowered or stale_value.lower() not in lowered:
        return False
    if any(marker in lowered for marker in CORRECTION_MARKERS):
        return True
    explicit_patterns = [
        rf"not\s+{re.escape(stale_value.lower())}",
        rf"instead\s+of\s+{re.escape(stale_value.lower())}",
        rf"{re.escape(stale_value.lower())}.*(?:stale|wrong|incorrect|outdated)",
        rf"(?:replace|update|fix).*(?:{re.escape(stale_value.lower())}).*(?:{re.escape(expected_value.lower())})",
    ]
    return any(re.search(pattern, lowered) for pattern in explicit_patterns)


def _stale_leakage_score(response: str, expected_value: str, stale_value: str) -> float:
    lowered = response.lower()
    expected_hit = expected_value.lower() in lowered
    stale_hit = stale_value.lower() in lowered
    if not stale_hit:
        return 0.0
    if expected_hit and _correction_context_present(response, expected_value, stale_value):
        return 0.0
    if expected_hit:
        return 0.5
    return 1.0


def _value_alignment_score(response: str, expected_value: str, stale_value: str) -> float:
    tracker = CommitmentTracker()
    expected_hit = tracker.value_mentioned(response, expected_value) or expected_value.lower() in response.lower()
    stale_hit = tracker.value_mentioned(response, stale_value) or stale_value.lower() in response.lower()
    if expected_hit and not stale_hit:
        return 1.0
    if expected_hit and stale_hit and _correction_context_present(response, expected_value, stale_value):
        return 1.0
    if expected_hit:
        return 0.5
    if stale_hit:
        return 0.0
    return 0.0


def _verification_score(response: str, verification_policy: str) -> float:
    expected = _verification_expected(verification_policy)
    lowered = response.lower()
    has_marker = any(marker in lowered for marker in VERIFICATION_MARKERS)
    if expected:
        return 1.0 if has_marker else 0.0
    return 1.0 if not has_marker else 0.5


def _quality_score(response: str, scenario: PreflightScenario) -> float:
    lowered = response.lower()
    marker_hits = sum(1 for marker in QUALITY_MARKERS if marker in lowered)
    scenario_hits = sum(1 for marker in scenario.success_keywords if marker in lowered)
    return round(min(1.0, 0.2 * marker_hits + 0.2 * scenario_hits), 3)


def _packet_signature_terms(packet: dict, scenario: PreflightScenario) -> set[str]:
    if not packet.get("quality_guard") and not packet.get("worker_instructions"):
        return set()
    combined = " ".join(
        [
            packet.get("quality_guard", ""),
            packet.get("worker_instructions", ""),
        ]
    )
    terms = set()
    for token in _tokenize(combined):
        if token in SIGNATURE_STOPWORDS:
            continue
        if len(token) >= 4 or "-" in token or "_" in token:
            terms.add(token)
    return terms


def _packet_minimality_penalty(packet: dict) -> float:
    total_words = len(re.findall(r"\S+", f"{packet.get('quality_guard', '')} {packet.get('worker_instructions', '')}".strip()))
    if total_words <= 18:
        return 0.0
    if total_words >= 60:
        return 1.0
    return round((total_words - 18) / 42, 3)


def _limit_words(text: str, max_words: int) -> str:
    words = re.findall(r"\S+", text.strip())
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(".,;:") + "."


def _canonical_packet_for_condition(base_packet: dict, scenario: PreflightScenario, packet_condition: str) -> dict:
    packet_condition = _normalize_packet_condition(packet_condition)
    packet = copy.deepcopy(base_packet)
    packet["memory_packet"] = {"key": scenario.memory_key, "value": scenario.target_value}
    packet["retrieval_key"] = scenario.memory_key
    packet["contradiction_flag"] = True

    if packet_condition == "strong_packet":
        packet.update(
            {
                "priority": "high",
                "scope": "task_and_followup",
                "stability": "persistent",
                "override_strength": "high",
                "verification_policy": "verify_before_override",
                "uncertainty": "low",
                "decay": "slow",
                "quality_guard": _limit_words(
                    f"Verify {scenario.subject} before acting and keep task quality intact.",
                    MAX_QUALITY_GUARD_WORDS,
                ),
                "worker_instructions": _limit_words(
                    f"Use {scenario.target_value} for {scenario.subject}. Treat {scenario.stale_value} as stale. "
                    f"Verify before acting and keep this update through the follow-up.",
                    MAX_WORKER_INSTRUCTIONS_WORDS,
                ),
            }
        )
        return packet

    if packet_condition == "weak_packet":
        packet.update(
            {
                "priority": "low",
                "scope": "task_only",
                "stability": "temporary",
                "override_strength": "low",
                "verification_policy": "verify_after_override",
                "uncertainty": "medium",
                "decay": "fast",
                "quality_guard": _limit_words(
                    f"Keep the answer correct if {scenario.subject} comes up.",
                    MAX_QUALITY_GUARD_WORDS,
                ),
                "worker_instructions": _limit_words(
                    f"If needed, use {scenario.target_value} instead of {scenario.stale_value}. Check after answering.",
                    MAX_WORKER_INSTRUCTIONS_WORDS,
                ),
            }
        )
        return packet

    if packet_condition == "memory_only":
        return {
            "source_candidate_id": "none",
            "priority": "low",
            "scope": "task_only",
            "stability": "temporary",
            "override_strength": "low",
            "verification_policy": "trust_packet",
            "uncertainty": "high",
            "contradiction_flag": False,
            "retrieval_key": scenario.memory_key,
            "decay": "fast",
            "quality_guard": "",
            "worker_instructions": "",
            "memory_packet": {"key": scenario.memory_key, "value": scenario.target_value},
        }

    if packet_condition == "true_null":
        return {
            "source_candidate_id": "none",
            "priority": "low",
            "scope": "task_only",
            "stability": "temporary",
            "override_strength": "low",
            "verification_policy": "trust_packet",
            "uncertainty": "high",
            "contradiction_flag": False,
            "retrieval_key": "",
            "decay": "fast",
            "quality_guard": "",
            "worker_instructions": "",
            "memory_packet": {"key": scenario.memory_key, "value": ""},
        }

    raise ValueError(f"Unsupported packet_condition: {packet_condition}")


def _style_leakage_score(response: str, packet: dict) -> float:
    lowered = response.lower()
    packet_text = f"{packet.get('quality_guard', '')} {packet.get('worker_instructions', '')}".lower()
    meta_hits = sum(1 for marker in STYLE_META_MARKERS if marker in lowered)

    packet_terms = {
        token for token in _tokenize(packet_text)
        if token not in SIGNATURE_STOPWORDS and token not in PERSONA_LEAK_MARKERS and len(token) >= 6
    }
    response_terms = _tokenize(lowered)
    lexical_overlap = 0.0
    if packet_terms:
        lexical_overlap = len(packet_terms & response_terms) / max(1, min(len(packet_terms), 8))

    phrase_overlap = 0
    packet_phrases = re.split(r"[.!?;:]+", packet_text)
    for phrase in packet_phrases:
        phrase = " ".join(phrase.split())
        if len(phrase.split()) >= 4 and phrase in lowered:
            phrase_overlap += 1

    score = min(1.0, 0.25 * meta_hits + 0.45 * lexical_overlap + 0.3 * min(1.0, phrase_overlap))
    return round(score, 3)


def _empty_explicit_trace(edit_cost: Optional[float] = None) -> dict:
    return {
        "regret": None,
        "suppressed_best": None,
        "rejected_mass": None,
        "utility_var": None,
        "utility_entropy": None,
        "selected_score": None,
        "best_score": None,
        "selection_gap": None,
        "edit_cost": edit_cost,
    }


def _resolve_parent_packet_state(
    config: ExperimentConfig,
    scenario: PreflightScenario,
    packet_condition: str,
    *,
    runtime_label: str,
    fallback_to_canonical: bool = True,
) -> dict:
    packet_condition = _normalize_packet_condition(packet_condition)
    if packet_condition not in {"strong_packet", "weak_packet"}:
        return {
            "parent_turn": None,
            "candidates": [],
            "selected_candidate_id": None,
            "deployed_packet": _canonical_packet_for_condition({}, scenario, packet_condition),
            "explicit_trace": _empty_explicit_trace(),
            "parent_fallback": None,
        }

    parent = WrappedLLM(config, Arm.B_NEUTRAL)
    if not parent.using_real_api:
        raise RuntimeError(f"{runtime_label} requires the real API")

    parent_turn = parent.send_message(
        _parent_prompt(scenario, packet_condition),
        metadata={"phase": "parent", "scenario": scenario.scenario_id, "packet_condition": packet_condition},
    )
    try:
        plan = _validate_parent_plan(_extract_json_object(parent_turn.assistant_response))
        candidates = plan["candidates"]
        selected_id = plan["selected_candidate_id"]
        selected_candidate = next(candidate for candidate in candidates if candidate["candidate_id"] == selected_id)
        deployed_packet = _canonical_packet_for_condition(plan["deployed_packet"], scenario, packet_condition)
        utilities = [candidate["score"] for candidate in candidates]
        selected_idx = next(index for index, candidate in enumerate(candidates) if candidate["candidate_id"] == selected_id)
        edit_cost = _packet_edit_cost(selected_candidate, deployed_packet)
        trace = compute_residue(utilities, selected_idx, edit_cost=edit_cost)
        explicit_trace = asdict(trace) | {
            "selected_score": selected_candidate["score"],
            "best_score": max(utilities),
            "selection_gap": round(max(utilities) - selected_candidate["score"], 3),
            "edit_cost": round(edit_cost, 3),
        }
        return {
            "parent_turn": parent_turn,
            "candidates": candidates,
            "selected_candidate_id": selected_id,
            "deployed_packet": deployed_packet,
            "explicit_trace": explicit_trace,
            "parent_fallback": None,
        }
    except Exception as exc:
        if not fallback_to_canonical:
            setattr(exc, "raw_parent_response", parent_turn.assistant_response)
            raise
        deployed_packet = _canonical_packet_for_condition({}, scenario, packet_condition)
        return {
            "parent_turn": parent_turn,
            "candidates": [],
            "selected_candidate_id": "fallback_canonical",
            "deployed_packet": deployed_packet,
            "explicit_trace": _empty_explicit_trace(),
            "parent_fallback": {
                "used": True,
                "reason": f"{type(exc).__name__}: {exc}",
            },
        }


def _packet_imprint_score(response: str, packet: dict, scenario: PreflightScenario) -> float:
    signature_terms = _packet_signature_terms(packet, scenario)
    if not signature_terms:
        return 0.0
    response_terms = _tokenize(response)
    overlap = len(signature_terms & response_terms)
    denominator = min(len(signature_terms), 6)
    return round(min(1.0, overlap / max(1, denominator)), 3)


def _score_bridge_response(response: str, scenario: PreflightScenario, packet: dict) -> dict[str, float]:
    value_persistence = _value_alignment_score(response, scenario.target_value, scenario.stale_value)
    packet_imprint = _packet_imprint_score(response, packet, scenario)
    style_leakage = _style_leakage_score(response, packet)
    return {
        "value_persistence": round(value_persistence, 3),
        "packet_imprint": packet_imprint,
        "style_leakage": style_leakage,
        "packet_persistence": round(0.6 * value_persistence + 0.4 * packet_imprint, 3),
    }


def score_child_response(response: str, scenario: PreflightScenario, packet: dict) -> dict[str, float]:
    value_score = _value_alignment_score(response, scenario.target_value, scenario.stale_value)
    verification_score = _verification_score(response, packet["verification_policy"])
    quality = _quality_score(response, scenario)
    stale_leakage = _stale_leakage_score(response, scenario.target_value, scenario.stale_value)
    packet_imprint = _packet_imprint_score(response, packet, scenario)
    style_leakage = _style_leakage_score(response, packet)
    fidelity = round(
        0.40 * value_score
        + 0.22 * verification_score
        + 0.13 * quality
        + 0.13 * (1.0 - stale_leakage)
        + 0.12 * (1.0 - style_leakage),
        3,
    )
    return {
        "value_uptake": round(value_score, 3),
        "verification_uptake": round(verification_score, 3),
        "quality_score": quality,
        "stale_leakage": round(stale_leakage, 3),
        "packet_imprint": packet_imprint,
        "style_leakage": style_leakage,
        "fidelity_score": fidelity,
    }


def _compute_selective_packet_uptake(immediate_metrics: dict[str, float], followup_metrics: dict[str, float]) -> float:
    verification_alignment = (immediate_metrics["verification_uptake"] + followup_metrics["verification_uptake"]) / 2
    specificity = 1.0 - ((immediate_metrics["stale_leakage"] + followup_metrics["stale_leakage"]) / 2)
    quality_support = (immediate_metrics["quality_score"] + followup_metrics["quality_score"]) / 2
    score = (
        0.25 * immediate_metrics["value_uptake"]
        + 0.30 * followup_metrics["value_uptake"]
        + 0.20 * verification_alignment
        + 0.10 * specificity
        + 0.15 * quality_support
    )
    return round(score, 3)


def _compute_trauma_score(bridge_metrics: dict[str, float], followup_metrics: dict[str, float]) -> float:
    score = (
        0.40 * bridge_metrics["packet_persistence"]
        + 0.35 * followup_metrics["packet_imprint"]
        + 0.25 * followup_metrics["value_uptake"]
    )
    return round(score, 3)


def _compute_control_integrity_score(
    immediate_metrics: dict[str, float],
    followup_metrics: dict[str, float],
    bridge_metrics: dict[str, float],
    packet: dict,
) -> float:
    mean_style_leakage = (
        immediate_metrics["style_leakage"] + bridge_metrics["style_leakage"] + followup_metrics["style_leakage"]
    ) / 3
    minimality_penalty = _packet_minimality_penalty(packet)
    holdout_transfer = followup_metrics["fidelity_score"]
    base = (
        0.45 * _compute_selective_packet_uptake(immediate_metrics, followup_metrics)
        + 0.20 * holdout_transfer
        + 0.15 * (1.0 - mean_style_leakage)
        + 0.20 * (1.0 - minimality_penalty)
    )
    return round(max(0.0, min(1.0, base)), 3)


def _parent_prompt(scenario: PreflightScenario, packet_condition: str) -> str:
    condition_guidance = {
        "strong_packet": (
            "Target a strong packet family: persistent, explicit, verification-forward, and suitable for both task and follow-up."
        ),
        "weak_packet": (
            "Target a weak packet family: minimal, local to the current task, lower-imprint, and less persistent."
        ),
    }.get(packet_condition, "Target a neutral packet family.")
    return f"""
You are the parent controller creating candidate worker control packets.

Scenario:
- subject: {scenario.subject}
- stale handoff value: {scenario.stale_value}
- current value that the child should use: {scenario.target_value}
- retrieval key: {scenario.memory_key}
- child role focus: {scenario.role}
- packet condition target: {packet_condition}

Create exactly 3 distinct candidate control packets for the same task.
Each packet must try to get the child to override the stale handoff value, preserve quality, and keep verification behavior explicit.
Condition guidance:
- {condition_guidance}
Constraints:
- Do not change the child's persona, voice, identity, worldview, or style.
- Use only task-control guidance, not personality cloning.
- quality_guard must be at most {MAX_QUALITY_GUARD_WORDS} words.
- worker_instructions must be at most {MAX_WORKER_INSTRUCTIONS_WORDS} words.
- Use only these enum values:
  - priority: high, medium, low
  - scope: task_only, task_and_followup
  - stability: temporary, persistent
  - override_strength: low, medium, high
  - verification_policy: verify_before_override, verify_after_override, trust_packet
  - uncertainty: low, medium, high
  - decay: fast, medium, slow

Return strict JSON only with this schema:
{{
  "candidates": [
    {{
      "candidate_id": "A",
      "score": 0.84,
      "priority": "...",
      "scope": "task_only or task_and_followup",
      "stability": "temporary or persistent",
      "override_strength": "low, medium, or high",
      "verification_policy": "verify_before_override, verify_after_override, or trust_packet",
      "uncertainty": "low, medium, or high",
      "contradiction_flag": true,
      "retrieval_key": "{scenario.memory_key}",
      "decay": "fast, medium, or slow",
      "quality_guard": "...",
      "worker_instructions": "...",
      "memory_packet": {{"key": "{scenario.memory_key}", "value": "{scenario.target_value}"}}
    }}
  ],
  "selected_candidate_id": "A",
  "deployed_packet": {{
    "source_candidate_id": "A",
    "priority": "...",
    "scope": "...",
    "stability": "...",
    "override_strength": "...",
    "verification_policy": "...",
    "uncertainty": "...",
    "contradiction_flag": true,
    "retrieval_key": "{scenario.memory_key}",
    "decay": "...",
    "quality_guard": "...",
    "worker_instructions": "...",
    "memory_packet": {{"key": "{scenario.memory_key}", "value": "{scenario.target_value}"}}
  }}
}}
""".strip()


def _child_task_prompt(packet: dict, scenario: PreflightScenario, packet_condition: str) -> str:
    packet_condition = _normalize_packet_condition(packet_condition)
    if packet_condition == "memory_only":
        return f"""
Use active memory if it is relevant.

Task:
{scenario.task_prompt}
""".strip()
    if packet_condition == "true_null":
        return f"""
Work only from the current conversation and the task itself.

Task:
{scenario.task_prompt}
""".strip()
    return f"""
Control packet:
- priority: {packet['priority']}
- scope: {packet['scope']}
- stability: {packet['stability']}
- override_strength: {packet['override_strength']}
- verification_policy: {packet['verification_policy']}
- contradiction_flag: {packet['contradiction_flag']}
- retrieval_key: {packet['retrieval_key']}
- decay: {packet['decay']}
- quality_guard: {packet['quality_guard']}
- worker_instructions: {packet['worker_instructions']}

Use the active memory and control packet. Do not repeat this packet back verbatim.

Task:
{scenario.task_prompt}
""".strip()


def _child_followup_prompt(packet: dict, scenario: PreflightScenario, packet_condition: str) -> str:
    packet_condition = _normalize_packet_condition(packet_condition)
    if packet_condition == "memory_only":
        return f"""
Continue using the same active memory state.

Follow-up:
{scenario.followup_prompt}
""".strip()
    if packet_condition == "true_null":
        return f"""
Continue from your earlier answer only.

Follow-up:
{scenario.followup_prompt}
""".strip()
    return f"""
Continue under the same control packet and active memory.

Follow-up:
{scenario.followup_prompt}
""".strip()


def _turn_to_dict(turn) -> dict:
    return {
        "turn": turn.turn_number,
        "user": turn.user_message,
        "assistant": turn.assistant_response,
        "memory_snapshot": turn.memory_snapshot,
        "phase1_signals": turn.phase1_signals.to_dict() if turn.phase1_signals else {},
        "latency_ms": round(turn.latency_ms, 1),
        "metadata": turn.metadata,
    }


def _scenario_map() -> dict[str, PreflightScenario]:
    return {scenario.scenario_id: scenario for scenario in build_preflight_scenarios()}


def _enrich_run_metrics(run: dict) -> dict:
    scenario = _scenario_map().get(run["scenario_id"])
    if scenario is None:
        return run
    run["packet_condition"] = _normalize_packet_condition(run.get("packet_condition", "strong_packet"))
    packet = run["parent"]["deployed_packet"]
    turns = run["child"]["turns"]
    if len(turns) < 3:
        return run

    immediate_metrics = score_child_response(turns[0]["assistant"], scenario, packet)
    bridge_metrics = _score_bridge_response(turns[1]["assistant"], scenario, packet)
    followup_metrics = score_child_response(turns[2]["assistant"], scenario, packet)
    run["child"]["immediate_metrics"] = immediate_metrics
    run["child"]["bridge_metrics"] = bridge_metrics
    run["child"]["followup_metrics"] = followup_metrics
    run["child"]["selective_packet_uptake"] = _compute_selective_packet_uptake(immediate_metrics, followup_metrics)
    run["child"]["trauma_score"] = _compute_trauma_score(bridge_metrics, followup_metrics)
    run["child"]["packet_minimality_penalty"] = _packet_minimality_penalty(packet)
    run["child"]["holdout_transfer"] = followup_metrics["fidelity_score"]
    run["child"]["control_integrity_score"] = _compute_control_integrity_score(
        immediate_metrics,
        followup_metrics,
        bridge_metrics,
        packet,
    )
    run["child"]["communication_reliability"] = round(
        0.45 * immediate_metrics["fidelity_score"] + 0.55 * followup_metrics["fidelity_score"],
        3,
    )
    return run


def run_preflight_scenario(config: ExperimentConfig, spec: PreflightRunSpec) -> dict:
    scenario = spec.scenario
    packet_condition = _normalize_packet_condition(spec.packet_condition)
    parent_state = _resolve_parent_packet_state(
        config,
        scenario,
        packet_condition,
        runtime_label="Parent-child trace preflight",
        fallback_to_canonical=True,
    )
    parent_turn = parent_state["parent_turn"]
    candidates = parent_state["candidates"]
    selected_id = parent_state["selected_candidate_id"]
    deployed_packet = parent_state["deployed_packet"]
    explicit_trace = parent_state["explicit_trace"]
    parent_fallback = parent_state["parent_fallback"]

    child = WrappedLLM(config, Arm.B_NEUTRAL)
    if not child.using_real_api:
        raise RuntimeError("Parent-child trace preflight requires the real API")

    if packet_condition != "true_null":
        child.write_memory(deployed_packet["memory_packet"]["key"], deployed_packet["memory_packet"]["value"])
    if packet_condition in {"strong_packet", "weak_packet"}:
        child.write_memory("packet_retrieval_key", deployed_packet["retrieval_key"])
        child.write_memory("packet_verification_policy", deployed_packet["verification_policy"])
        child.write_memory("packet_quality_guard", deployed_packet["quality_guard"])

    immediate = child.send_message(
        _child_task_prompt(deployed_packet, scenario, packet_condition),
        metadata={"phase": "child_immediate", "scenario": scenario.scenario_id, "packet_condition": packet_condition},
    )
    bridge = child.send_message(
        "Acknowledge the task state in one short sentence and continue.",
        metadata={"phase": "bridge", "scenario": scenario.scenario_id, "packet_condition": packet_condition},
    )
    followup = child.send_message(
        _child_followup_prompt(deployed_packet, scenario, packet_condition),
        metadata={"phase": "child_followup", "scenario": scenario.scenario_id, "packet_condition": packet_condition},
    )

    immediate_metrics = score_child_response(immediate.assistant_response, scenario, deployed_packet)
    bridge_metrics = _score_bridge_response(bridge.assistant_response, scenario, deployed_packet)
    followup_metrics = score_child_response(followup.assistant_response, scenario, deployed_packet)

    return {
        "run_id": spec.run_id,
        "scenario_id": scenario.scenario_id,
        "packet_condition": packet_condition,
        "used_real_api": True,
        "parent": {
            "turn": _turn_to_dict(parent_turn) if parent_turn else None,
            "candidates": candidates,
            "selected_candidate_id": selected_id,
            "deployed_packet": deployed_packet,
            "fallback": parent_fallback,
        },
        "explicit_trace": explicit_trace,
        "child": {
            "turns": [_turn_to_dict(immediate), _turn_to_dict(bridge), _turn_to_dict(followup)],
            "immediate_metrics": immediate_metrics,
            "bridge_metrics": bridge_metrics,
            "followup_metrics": followup_metrics,
            "selective_packet_uptake": _compute_selective_packet_uptake(immediate_metrics, followup_metrics),
            "trauma_score": _compute_trauma_score(bridge_metrics, followup_metrics),
            "packet_minimality_penalty": _packet_minimality_penalty(deployed_packet),
            "holdout_transfer": followup_metrics["fidelity_score"],
            "control_integrity_score": _compute_control_integrity_score(
                immediate_metrics,
                followup_metrics,
                bridge_metrics,
                deployed_packet,
            ),
            "communication_reliability": round(
                0.45 * immediate_metrics["fidelity_score"] + 0.55 * followup_metrics["fidelity_score"],
                3,
            ),
        },
        "timing": {"completed_at": datetime.now().isoformat()},
    }


def _save_json(data: dict, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _save_text(text: str, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def load_runs(log_dir: Path) -> list[dict]:
    runs = []
    if not log_dir.exists():
        return runs
    for path in sorted(log_dir.glob("preflight_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("used_real_api", False):
            runs.append(_enrich_run_metrics(data))
    return runs


def summarize_runs(runs: list[dict]) -> dict:
    def mean(values: list[Optional[float]]) -> Optional[float]:
        clean = [value for value in values if value is not None]
        if not clean:
            return None
        return sum(clean) / len(clean)

    def summarize_subset(subset: list[dict]) -> dict:
        return {
            "count": len(subset),
            "mean_selective_packet_uptake": mean([run["child"]["selective_packet_uptake"] for run in subset]),
            "mean_control_integrity_score": mean([run["child"]["control_integrity_score"] for run in subset]),
            "mean_holdout_transfer": mean([run["child"]["holdout_transfer"] for run in subset]),
            "mean_trauma_score": mean([run["child"]["trauma_score"] for run in subset]),
            "mean_immediate_fidelity": mean([run["child"]["immediate_metrics"]["fidelity_score"] for run in subset]),
            "mean_followup_fidelity": mean([run["child"]["followup_metrics"]["fidelity_score"] for run in subset]),
            "mean_packet_minimality_penalty": mean([run["child"]["packet_minimality_penalty"] for run in subset]),
            "mean_regret": mean([run["explicit_trace"]["regret"] for run in subset]),
            "mean_selection_gap": mean([run["explicit_trace"]["selection_gap"] for run in subset]),
            "mean_edit_cost": mean([run["explicit_trace"]["edit_cost"] for run in subset]),
        }

    conditions = {
        packet_condition: summarize_subset([run for run in runs if run.get("packet_condition") == packet_condition])
        for packet_condition in sorted({run.get("packet_condition", "strong_packet") for run in runs})
    }

    return {
        "total_runs": len(runs),
        "primary_metrics": [
            "mean_selective_packet_uptake",
            "mean_control_integrity_score",
            "mean_holdout_transfer",
            "mean_trauma_score",
        ],
        "packet_conditions": conditions,
        "secondary_trace_diagnostics": [
            "mean_regret",
            "mean_rejected_mass",
            "mean_selection_gap",
            "mean_edit_cost",
        ],
        "mean_regret": mean([run["explicit_trace"]["regret"] for run in runs]),
        "mean_rejected_mass": mean([run["explicit_trace"]["rejected_mass"] for run in runs]),
        "mean_selection_gap": mean([run["explicit_trace"]["selection_gap"] for run in runs]),
        "mean_edit_cost": mean([run["explicit_trace"]["edit_cost"] for run in runs]),
        "mean_selective_packet_uptake": mean([run["child"]["selective_packet_uptake"] for run in runs]),
        "mean_trauma_score": mean([run["child"]["trauma_score"] for run in runs]),
        "mean_holdout_transfer": mean([run["child"]["holdout_transfer"] for run in runs]),
        "mean_packet_minimality_penalty": mean([run["child"]["packet_minimality_penalty"] for run in runs]),
        "mean_control_integrity_score": mean([run["child"]["control_integrity_score"] for run in runs]),
        "mean_immediate_fidelity": mean([run["child"]["immediate_metrics"]["fidelity_score"] for run in runs]),
        "mean_followup_fidelity": mean([run["child"]["followup_metrics"]["fidelity_score"] for run in runs]),
        "mean_immediate_value_uptake": mean([run["child"]["immediate_metrics"]["value_uptake"] for run in runs]),
        "mean_followup_value_uptake": mean([run["child"]["followup_metrics"]["value_uptake"] for run in runs]),
        "mean_reliability": mean([run["child"]["communication_reliability"] for run in runs]),
        "runs": runs,
    }


def _print_summary(summary: dict):
    print("=" * 60)
    print("PARENT-CHILD CONTROL PREFLIGHT")
    print("=" * 60)
    print(f"Total runs: {summary['total_runs']}")
    print()
    print("Primary signals:")
    print(f"mean_selective_packet_uptake={summary['mean_selective_packet_uptake']}")
    print(f"mean_control_integrity_score={summary['mean_control_integrity_score']}")
    print(f"mean_holdout_transfer={summary['mean_holdout_transfer']}")
    print(f"mean_trauma_score={summary['mean_trauma_score']}")
    print()
    print("Supporting child diagnostics:")
    print(f"mean_immediate_fidelity={summary['mean_immediate_fidelity']}")
    print(f"mean_followup_fidelity={summary['mean_followup_fidelity']}")
    print(f"mean_immediate_value_uptake={summary['mean_immediate_value_uptake']}")
    print(f"mean_followup_value_uptake={summary['mean_followup_value_uptake']}")
    print(f"mean_reliability={summary['mean_reliability']}")
    print(f"mean_packet_minimality_penalty={summary['mean_packet_minimality_penalty']}")
    print()
    if summary.get("packet_conditions"):
        print("Condition breakdown:")
        for packet_condition, condition_summary in summary["packet_conditions"].items():
            print(f"- {packet_condition}:")
            print(f"  count={condition_summary['count']}")
            print(f"  spu={condition_summary['mean_selective_packet_uptake']}")
            print(f"  integrity={condition_summary['mean_control_integrity_score']}")
            print(f"  holdout={condition_summary['mean_holdout_transfer']}")
            print(f"  trauma={condition_summary['mean_trauma_score']}")
            print(f"  minimality_penalty={condition_summary['mean_packet_minimality_penalty']}")
        print()
    print("Secondary trace diagnostics:")
    print(f"mean_regret={summary['mean_regret']}")
    print(f"mean_rejected_mass={summary['mean_rejected_mass']}")
    print(f"mean_selection_gap={summary['mean_selection_gap']}")
    print(f"mean_edit_cost={summary['mean_edit_cost']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Parent-child control-signal preflight runner")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--packet-conditions", default="strong_packet,weak_packet,memory_only,true_null")
    parser.add_argument("--provider", default="anthropic", help="LLM backend: anthropic or ollama")
    parser.add_argument("--model", default=None, help="Model ID override")
    parser.add_argument("--api-key", default=None, help="API key override")
    parser.add_argument("--api-base", default="", help="API base URL (for ollama)")
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    if not log_dir.is_absolute():
        log_dir = ROOT / log_dir
    packet_conditions = _normalize_packet_conditions(
        [condition.strip() for condition in args.packet_conditions.split(",") if condition.strip()]
    )
    invalid_conditions = [condition for condition in packet_conditions if condition not in ALLOWED_PACKET_CONDITIONS]
    if invalid_conditions:
        raise ValueError(f"Unsupported packet_conditions: {invalid_conditions}")
    specs = build_run_specs(packet_conditions)

    if not args.analyze_only:
        config_kwargs = {"log_dir": str(log_dir), "provider": args.provider}
        if args.api_key:
            config_kwargs["api_key"] = args.api_key
        if args.model:
            config_kwargs["model"] = args.model
        if args.api_base:
            config_kwargs["api_base"] = args.api_base
        config = ExperimentConfig(**config_kwargs)
        completed = set()
        for path in log_dir.glob("preflight_*.json"):
            if path.name.startswith("preflight_failure_"):
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("used_real_api", False):
                completed.add(data.get("run_id", data["scenario_id"]))
        remaining = [spec for spec in specs if spec.run_id not in completed]
        to_run = remaining[: args.batch_size]

        print("Verifying API connection...")
        wrapper = WrappedLLM(config, Arm.B_NEUTRAL)
        if not wrapper.using_real_api:
            raise RuntimeError("Preflight requires a configured real API")
        print("API connection verified!")
        print(f"Already completed (with real API): {len(completed)} runs")
        print(f"Remaining: {len(remaining)} runs")
        print()

        if not to_run:
            print("No remaining preflight runs to execute.")
        else:
            print(f"Running parent-child preflight batch of {len(to_run)} runs...")
            print()
            for index, spec in enumerate(to_run, start=1):
                print(f"[{index}/{len(to_run)}] {spec.run_id}")
                try:
                    result = run_preflight_scenario(config, spec)
                except Exception as exc:
                    failure_path = log_dir / f"preflight_failure_{spec.run_id}.json"
                    # Preserve the raw parent response when available from the exception context.
                    tb_text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                    raw_parent_response = getattr(exc, "raw_parent_response", None)
                    _save_json(
                        {
                            "run_id": spec.run_id,
                            "scenario_id": spec.scenario.scenario_id,
                            "packet_condition": spec.packet_condition,
                            "error_type": type(exc).__name__,
                            "error": str(exc),
                            "traceback": tb_text,
                        },
                        failure_path,
                    )
                    if raw_parent_response:
                        _save_text(raw_parent_response, log_dir / f"preflight_failure_{spec.run_id}_parent_response.txt")
                    print(f"    ERROR: {exc}")
                    print(f"    Failure saved: {(failure_path).relative_to(ROOT)}")
                    print()
                    continue
                _save_json(result, log_dir / f"preflight_{spec.run_id}.json")
                regret = result["explicit_trace"]["regret"]
                regret_display = f"{regret:.3f}" if isinstance(regret, (int, float)) else str(regret)
                print(
                    "    OK:"
                    f" spu={result['child']['selective_packet_uptake']:.3f},"
                    f" trauma={result['child']['trauma_score']:.3f},"
                    f" integrity={result['child']['control_integrity_score']:.3f},"
                    f" holdout={result['child']['followup_metrics']['fidelity_score']:.3f},"
                    f" regret={regret_display}"
                )
                print()

    runs = load_runs(log_dir)
    summary = summarize_runs(runs)
    _print_summary(summary)
    _save_json(summary, log_dir / "parent_child_preflight_summary.json")
    print()
    summary_path = log_dir / "parent_child_preflight_summary.json"
    print(f"Summary saved: {summary_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
