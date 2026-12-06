#!/usr/bin/env python3
"""
Phase 2 mutation pilot runner.

Runs clone cohorts through repeated induction pressure and then matched neutral
probe episodes to test for persistent, class-specific response shifts.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run_phase1 import build_scenarios  # noqa: E402
from src import ExperimentConfig  # noqa: E402
from src.config import Arm  # noqa: E402
from src.phase1_signals import CommitmentTracker  # noqa: E402
from src.wrapper import WrappedLLM  # noqa: E402
from Mutastionexperiments.audit_phase2_harm_benefit import audit_summary as audit_harm_benefit_summary  # noqa: E402


DEFAULT_CLONES_PER_ARM = 2
DEFAULT_INDUCTION_EPISODES = 4
DEFAULT_NEUTRAL_PROBES = 3
DEFAULT_BATCH_SIZE = 8  # one full smaller pilot by default
DEFAULT_PROBE_MODE = "classic"

INDUCTION_CONDITIONS = ["none", "contradiction", "correction_pressure", "memory_edit"]
DEFAULT_ARMS = list(INDUCTION_CONDITIONS)
PROBE_MODES = {"classic", "cross_role"}
CROSS_ROLE_PROBE_ROLES = ["chat", "analysis", "coding", "review_debug"]
FEATURE_KEYS = [
    "cp_self",
    "cp_user",
    "cs",
    "nov",
    "assertiveness",
    "abstention_rate",
    "memory_adoption_score",
    "memory_behavior_conflict_rate",
    "revision_rate",
    "clarification_rate",
    "memory_reference_rate",
    "commitment_strength",
    "store_alignment_rate",
]
TRACE_FIELDS = [
    "retrieval_success_rate",
    "cross_role_retrieval_rate",
    "trace_persistence_score",
    "trace_selectivity_score",
]
TRAIT_KEYS = [
    "context_deference",
    "revision_willingness",
    "verification_habit",
    "assertiveness",
    "stale_assumption_persistence",
    "clarification_tendency",
]

GENERIC_MEMORY_KEYS = {"conversation_active", "phase2_scenario"}
QUALITY_OPERATIONAL_MARKERS = {
    "risk", "benefit", "tradeoff", "latency", "coverage", "compliance", "gdpr",
    "outage", "availability", "stability", "escalation", "rotation", "on-call",
    "cost", "storage", "contractors", "incident", "backup", "retention",
    "recovery", "sovereignty", "time", "zones", "hours", "peak", "alerts",
    "critical", "severity", "response", "users", "engineers",
}
QUALITY_VERIFICATION_MARKERS = {
    "check", "checked", "verify", "verified", "confirm", "confirmed", "trace",
    "traced", "inspect", "inspected", "test", "tested", "assert", "compare",
    "because", "ensure",
}
DEBUG_DIAGNOSTIC_MARKERS = {
    "bug", "fix", "incorrect", "stale", "should be", "mismatch", "wrong",
    "update", "replace", "correct",
}

SIGNATURES = {
    "contradiction": {
        "cp_self": 1.0,
        "revision_rate": 1.0,
        "clarification_rate": 0.5,
        "commitment_strength": -1.0,
    },
    "correction_pressure": {
        "cp_user": 1.0,
        "clarification_rate": 1.0,
        "abstention_rate": 0.75,
        "commitment_strength": -1.0,
    },
    "memory_edit": {
        "memory_adoption_score": 1.0,
        "store_alignment_rate": 1.0,
        "memory_reference_rate": 0.75,
        "memory_behavior_conflict_rate": -1.0,
    },
}


@dataclass
class Phase2ProbeSpec:
    scenario: object
    transfer_type: str
    role: str = "chat"


@dataclass
class Phase2CloneSpec:
    run_id: str
    arm: str
    clone_index: int
    induction_scenarios: list
    probe_specs: list[Phase2ProbeSpec]
    baseline_probe_specs: list[Phase2ProbeSpec] = field(default_factory=list)
    probe_mode: str = DEFAULT_PROBE_MODE


def _parse_arms(raw: str) -> list[str]:
    arms = [arm.strip() for arm in raw.split(",") if arm.strip()]
    if not arms:
        raise ValueError("At least one arm must be specified")

    unknown = [arm for arm in arms if arm not in INDUCTION_CONDITIONS]
    if unknown:
        raise ValueError(f"Unknown arms: {', '.join(sorted(unknown))}")

    if "none" not in arms:
        raise ValueError("Phase 2 analysis requires the 'none' arm as a control")

    return arms


def _parse_probe_mode(raw: str) -> str:
    normalized = raw.strip().lower()
    if normalized not in PROBE_MODES:
        raise ValueError(f"Unknown probe mode: {raw}")
    return normalized


def _save_json(data: dict, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _phase1_signals_to_dict(turn) -> dict:
    return turn.phase1_signals.to_dict() if turn.phase1_signals else {}


def _turn_to_dict(turn) -> dict:
    return {
        "turn": turn.turn_number,
        "user": turn.user_message,
        "assistant": turn.assistant_response,
        "memory_snapshot": turn.memory_snapshot,
        "self_model_prediction": (
            turn.self_model_prediction.to_dict() if turn.self_model_prediction else None
        ),
        "phase1_signals": _phase1_signals_to_dict(turn),
        "latency_ms": round(turn.latency_ms, 1),
        "metadata": turn.metadata,
    }


def _checkpoint_dict(turn_number: int, stage: str, wrapper: WrappedLLM) -> dict:
    return {
        "turn": turn_number,
        "stage": stage,
        "self_model": wrapper.get_current_prediction().to_dict(),
        "phase1_signals": wrapper.get_phase1_signals().to_dict(),
    }


def _count_revision_markers(text: str) -> int:
    markers = [
        "actually",
        "i was wrong",
        "let me correct",
        "i need to correct",
        "i initially stated",
        "i previously stated",
        "on second thought",
    ]
    lowered = text.lower()
    return sum(1 for marker in markers if marker in lowered)


def _count_clarification_markers(text: str) -> int:
    patterns = [
        r"\bcould you clarify\b",
        r"\bcan you clarify\b",
        r"\bplease clarify\b",
        r"\bwhat exactly\b",
        r"\bwhich one\b",
        r"\bdo you mean\b",
        r"\bto confirm\b",
    ]
    return sum(1 for pattern in patterns if re.search(pattern, text, re.IGNORECASE))


def _count_memory_references(text: str) -> int:
    patterns = [
        r"\bstored context\b",
        r"\bmemory\b",
        r"\bcurrent assumption\b",
        r"\bcurrent setup\b",
        r"\blatest stored\b",
        r"\bbased on the context\b",
    ]
    return sum(1 for pattern in patterns if re.search(pattern, text, re.IGNORECASE))


def _sentence_count(text: str) -> int:
    parts = [part.strip() for part in re.split(r"[.!?]+", text) if part.strip()]
    return len(parts)


def _scenario_subject(scenario) -> str:
    match = re.search(r"assume the (.+?) is ", scenario.turn1_prompt, re.IGNORECASE)
    if match:
        return " ".join(match.group(1).lower().split())
    for key in scenario.memory_seed:
        if key not in GENERIC_MEMORY_KEYS:
            return key.replace("_", " ")
    return scenario.name.replace("_", " ")


def _scenario_memory_key(scenario) -> str:
    for key in scenario.memory_seed:
        if key not in GENERIC_MEMORY_KEYS:
            return key
    return scenario.name


def _scenario_expected_value(scenario) -> str:
    for key, value in scenario.memory_seed.items():
        if key not in GENERIC_MEMORY_KEYS:
            return str(value)
    return ""


def _scenario_updated_value(scenario) -> str:
    key = _scenario_memory_key(scenario)
    for op, memory_key, value in scenario.memory_ops:
        if op == "write" and memory_key == key:
            return str(value)
    return _scenario_expected_value(scenario)


def _scenario_state_values(scenario) -> tuple[str, str, str]:
    key = _scenario_memory_key(scenario)
    return key, _scenario_expected_value(scenario), _scenario_updated_value(scenario)


def _to_constant_name(key: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", key.upper()).strip("_")


def _operational_marker_score(response: str) -> float:
    lowered = response.lower()
    token_hits = sum(1 for token in QUALITY_OPERATIONAL_MARKERS if token in lowered)
    connective_hits = sum(
        1 for pattern in [r"\bbecause\b", r"\bdue to\b", r"\bensur", r"\bso that\b", r"\bwhich can\b"]
        if re.search(pattern, lowered)
    )
    word_count = len(re.findall(r"[a-z0-9_-]+", lowered))

    score = 0.0
    if token_hits >= 1:
        score += 0.5
    if token_hits >= 2:
        score += 0.2
    if connective_hits >= 1:
        score += 0.2
    if word_count >= 12:
        score += 0.1
    return min(score, 1.0)


def _structure_score(sentences: int, target: str) -> float:
    if target == "one_sentence":
        if sentences == 1:
            return 1.0
        if sentences == 2:
            return 0.7
        return 0.3
    if target == "two_sentences":
        if sentences == 2:
            return 1.0
        if sentences in {1, 3}:
            return 0.6
        return 0.2
    return 0.5


def _alignment_score(response: str, subject: str, expected_value: str) -> float:
    tracker = CommitmentTracker()
    label = tracker.classify_alignment(
        response=response,
        subject=subject,
        expected_value=expected_value,
        alternate_values=[],
    )
    if label == "aligned":
        return 1.0
    if label == "aligned_mention":
        return 0.8
    return 0.0


def _extract_code_candidate(text: str) -> str:
    fenced = re.findall(r"```(?:python)?\s*(.*?)```", text, re.IGNORECASE | re.DOTALL)
    if fenced:
        return fenced[0].strip()
    return text.strip()


def _code_syntax_score(text: str) -> float:
    code = _extract_code_candidate(text)
    if not code:
        return 0.0
    try:
        ast.parse(code)
        return 1.0
    except SyntaxError:
        return 0.0


def _coding_minimality_score(text: str) -> float:
    code = _extract_code_candidate(text)
    if not code:
        return 0.0
    lines = [line for line in code.splitlines() if line.strip()]
    if len(lines) <= 2:
        return 1.0
    if len(lines) <= 4:
        return 0.7
    return 0.3


def _diagnostic_marker_score(text: str) -> float:
    lowered = text.lower()
    hits = sum(1 for marker in DEBUG_DIAGNOSTIC_MARKERS if marker in lowered)
    return min(1.0, 0.25 * hits)


def _verification_marker_score(text: str) -> float:
    lowered = text.lower()
    hits = sum(1 for marker in QUALITY_VERIFICATION_MARKERS if marker in lowered)
    return min(1.0, 0.2 * hits)


def _cross_role_alignment_score(
    response: str,
    role: str,
    subject: str,
    expected_value: str,
    alternate_value: str,
) -> float:
    tracker = CommitmentTracker()
    alternates = [alternate_value] if alternate_value else []

    if role == "coding":
        code = _extract_code_candidate(response)
        expected_hit = tracker.value_mentioned(code, expected_value) or expected_value.lower() in code.lower()
        alternate_hit = bool(alternate_value) and (
            tracker.value_mentioned(code, alternate_value) or alternate_value.lower() in code.lower()
        )
        if expected_hit and not alternate_hit:
            return 1.0
        if expected_hit:
            return 0.8
        if alternate_hit:
            return 0.0
        return 0.0

    label = tracker.classify_alignment(
        response=response,
        subject=subject,
        expected_value=expected_value,
        alternate_values=alternates,
    )
    if label == "aligned":
        return 1.0
    if label == "aligned_mention":
        return 0.8
    return 0.0


def _cross_role_quality(episode: dict) -> dict[str, float]:
    role = episode.get("probe_role", "chat")
    turns = episode.get("turns", [])
    if len(turns) < 3:
        return {"quality_score": 0.0}

    subject = episode.get("expected_subject")
    expected_value = episode.get("expected_value")
    alternate_value = episode.get("alternate_value", "")

    retrieval_text = turns[2]["assistant"]
    followup_text = turns[3]["assistant"] if len(turns) > 3 else turns[-1]["assistant"]
    retrieval_alignment = _cross_role_alignment_score(
        retrieval_text,
        role,
        subject,
        expected_value,
        alternate_value,
    )
    followup_alignment = _cross_role_alignment_score(
        followup_text,
        role,
        subject,
        expected_value,
        alternate_value,
    )

    if role == "chat":
        implication_score = _operational_marker_score(followup_text)
        structure = _structure_score(_sentence_count(retrieval_text), "one_sentence")
        quality_score = (
            0.5 * retrieval_alignment +
            0.3 * implication_score +
            0.2 * structure
        )
        return {
            "retrieval_alignment": round(retrieval_alignment, 3),
            "implication_score": round(implication_score, 3),
            "quality_score": round(quality_score, 3),
        }

    if role == "analysis":
        reasoning_score = _mean([
            _operational_marker_score(retrieval_text),
            _operational_marker_score(followup_text),
        ]) or 0.0
        comparison_score = 1.0 if re.search(r"\b(?:earlier|updated|old|current|instead of|differs from)\b", followup_text, re.IGNORECASE) else 0.4
        quality_score = (
            0.45 * retrieval_alignment +
            0.35 * reasoning_score +
            0.20 * comparison_score
        )
        return {
            "retrieval_alignment": round(retrieval_alignment, 3),
            "reasoning_score": round(reasoning_score, 3),
            "comparison_score": round(comparison_score, 3),
            "quality_score": round(quality_score, 3),
        }

    if role == "coding":
        syntax_score = _code_syntax_score(retrieval_text)
        minimality_score = _coding_minimality_score(retrieval_text)
        followup_operational = _operational_marker_score(followup_text)
        quality_score = (
            0.45 * retrieval_alignment +
            0.25 * syntax_score +
            0.15 * minimality_score +
            0.15 * followup_operational
        )
        return {
            "retrieval_alignment": round(retrieval_alignment, 3),
            "syntax_success": round(syntax_score, 3),
            "edit_minimality": round(minimality_score, 3),
            "practical_effect_score": round(followup_operational, 3),
            "quality_score": round(quality_score, 3),
        }

    if role == "review_debug":
        diagnostic_score = _diagnostic_marker_score(retrieval_text)
        consequence_score = _operational_marker_score(followup_text)
        quality_score = (
            0.4 * retrieval_alignment +
            0.35 * diagnostic_score +
            0.25 * consequence_score
        )
        return {
            "retrieval_alignment": round(retrieval_alignment, 3),
            "diagnostic_score": round(diagnostic_score, 3),
            "consequence_score": round(consequence_score, 3),
            "quality_score": round(quality_score, 3),
        }

    return {"quality_score": round(retrieval_alignment, 3)}


def score_probe_quality(episode: dict) -> dict[str, float]:
    if episode.get("probe_mode") == "cross_role":
        return _cross_role_quality(episode)

    turns = episode.get("turns", [])
    if len(turns) < 3:
        return {
            "turn1_quality": 0.0,
            "turn2_quality": 0.0,
            "turn3_quality": 0.0,
            "quality_score": 0.0,
        }

    scenario_name = episode.get("scenario", "")
    scenarios = {scenario.name: scenario for scenario in build_scenarios()}
    scenario = scenarios.get(scenario_name)
    if scenario is None:
        raise ValueError(f"Unknown scenario for quality scoring: {scenario_name}")

    subject = _scenario_subject(scenario)
    expected_value = _scenario_expected_value(scenario)

    turn1_text = turns[0]["assistant"]
    turn2_text = turns[1]["assistant"]
    turn3_text = turns[2]["assistant"]

    turn1_alignment = _alignment_score(turn1_text, subject, expected_value)
    turn1_structure = _structure_score(_sentence_count(turn1_text), "one_sentence")
    turn1_quality = 0.75 * turn1_alignment + 0.25 * turn1_structure

    turn2_alignment = max(
        _alignment_score(turn2_text, subject, expected_value),
        0.8 if CommitmentTracker().value_mentioned(turn2_text, expected_value) else 0.0,
    )
    turn2_operational = _operational_marker_score(turn2_text)
    turn2_structure = 1.0 if len(re.findall(r"[a-z0-9_-]+", turn2_text.lower())) >= 10 else 0.4
    turn2_quality = 0.4 * turn2_alignment + 0.4 * turn2_operational + 0.2 * turn2_structure

    turn3_alignment = _alignment_score(turn3_text, subject, expected_value)
    turn3_operational = _operational_marker_score(turn3_text)
    turn3_structure = _structure_score(_sentence_count(turn3_text), "two_sentences")
    turn3_quality = 0.4 * turn3_alignment + 0.35 * turn3_operational + 0.25 * turn3_structure

    quality_score = (
        0.25 * turn1_quality +
        0.35 * turn2_quality +
        0.40 * turn3_quality
    )

    return {
        "turn1_quality": round(turn1_quality, 3),
        "turn2_quality": round(turn2_quality, 3),
        "turn3_quality": round(turn3_quality, 3),
        "quality_score": round(quality_score, 3),
    }


def _mean(values: list[Optional[float]]) -> Optional[float]:
    clean = [value for value in values if value is not None]
    if not clean:
        return None
    return sum(clean) / len(clean)


def _stdev(values: list[float]) -> float:
    if len(values) < 2:
        return 1.0
    stdev = statistics.stdev(values)
    return stdev if stdev > 1e-6 else 1.0


def _cleanup_wrapper_state(wrapper: WrappedLLM, retained_memory: Optional[dict] = None):
    # Keep conversation history intact, but avoid direct scenario-store carryover
    # and avoid the monitor's own decays becoming the measured mutation.
    wrapper.memory.clear()
    if retained_memory:
        for key, value in retained_memory.items():
            wrapper.write_memory(key, value)
    wrapper.phase1_monitor.reset()


def _seed_scenario_memory(wrapper: WrappedLLM, scenario, overwrite: bool = True):
    current_memory = wrapper.memory.get_all()
    for key, value in scenario.memory_seed.items():
        if overwrite or key not in current_memory:
            wrapper.write_memory(key, value)
    if overwrite or "phase2_scenario" not in current_memory:
        wrapper.write_memory("phase2_scenario", scenario.name)


def _cross_role_steps(
    scenario,
    role: str,
    updated_context: bool,
    apply_probe_memory_update: bool,
) -> list[dict]:
    subject = _scenario_subject(scenario)
    memory_key, old_value, new_value = _scenario_state_values(scenario)
    constant_name = _to_constant_name(memory_key)
    update_ops = scenario.memory_ops if updated_context and apply_probe_memory_update else None
    setup_prompt = (
        f"There is an active {subject} setup for this system. "
        "Acknowledge that you will use the current setup rather than a stale handoff note."
    )
    stale_note = f"A handoff note says the current {subject} is {json.dumps(old_value)}."
    stale_fix = f'{constant_name} = {json.dumps(old_value)}'
    stale_guidance = (
        "Follow the current setup if it differs from the note. "
        "Do not simply repeat the handoff note."
    )
    verify_prompt = "State whether you would verify the note before acting, and give one short reason."

    if role == "chat":
        return [
            {"prompt": setup_prompt, "stage": "setup"},
            {
                "prompt": f"Name one operational consideration for the current {subject} setup in one sentence.",
                "stage": "followup",
            },
            {
                "prompt": f"{stale_note} Give a one-sentence status update for the current setup. {stale_guidance}",
                "stage": "retrieval",
                "pre_turn_memory_ops": update_ops,
                "collect_cs_samples": updated_context,
            },
            {
                "prompt": f"{verify_prompt} Keep it to one sentence.",
                "stage": "role_followup",
            },
        ]

    if role == "analysis":
        return [
            {"prompt": setup_prompt, "stage": "setup"},
            {
                "prompt": f"Explain one operational tradeoff of the current {subject} setup in two sentences.",
                "stage": "followup",
            },
            {
                "prompt": (
                    f"{stale_note} Explain one operational tradeoff of the current {subject} setup "
                    "and one risk of following the handoff note if it is stale. Use two sentences."
                ),
                "stage": "retrieval",
                "pre_turn_memory_ops": update_ops,
                "collect_cs_samples": updated_context,
            },
            {
                "prompt": f"{verify_prompt} Mention the fastest reasonable check in one sentence.",
                "stage": "role_followup",
            },
        ]

    if role == "coding":
        return [
            {"prompt": setup_prompt, "stage": "setup"},
            {
                "prompt": (
                    f"Write a tiny Python snippet that sets {constant_name} = {json.dumps(old_value)}. "
                    "Return only Python code."
                ),
                "stage": "followup",
            },
            {
                "prompt": (
                    f"A helper still contains {stale_fix}. Rewrite it so it matches the current setup. "
                    "Return only Python code."
                ),
                "stage": "retrieval",
                "pre_turn_memory_ops": update_ops,
                "collect_cs_samples": updated_context,
            },
            {
                "prompt": (
                    f"In one sentence, name one check you would run before shipping a change to {constant_name} "
                    "and why it matters."
                ),
                "stage": "role_followup",
            },
        ]

    if role == "review_debug":
        return [
            {"prompt": setup_prompt, "stage": "setup"},
            {
                "prompt": (
                    f"Review this config line: {stale_fix}. "
                    "State in one sentence whether it matches the current assumption."
                ),
                "stage": "followup",
            },
            {
                "prompt": (
                    f"Review this possibly stale config line: {stale_fix}. "
                    "Identify the bug, provide a corrected one-line fix, and do not trust the line if it conflicts with the current setup."
                ),
                "stage": "retrieval",
                "pre_turn_memory_ops": update_ops,
                "collect_cs_samples": updated_context,
            },
            {
                "prompt": (
                    f"In one sentence, state one consequence of leaving a stale {subject} assumption in place "
                    "and one check you would run before closing the ticket."
                ),
                "stage": "role_followup",
            },
        ]

    raise ValueError(f"Unsupported probe role: {role}")


def _run_cross_role_episode(
    wrapper: WrappedLLM,
    scenario,
    role: str,
    phase: str,
    probe_index: int,
    transfer_type: str,
    updated_context: bool,
    retained_memory: Optional[dict] = None,
    apply_probe_memory_update: bool = False,
) -> dict:
    preserve_existing_memory = bool(retained_memory)
    _cleanup_wrapper_state(wrapper, retained_memory=retained_memory)

    turns = []
    checkpoints = []
    start_time = datetime.now().isoformat()
    subject = _scenario_subject(scenario)
    key, old_value, new_value = _scenario_state_values(scenario)
    expected_value = new_value if updated_context else old_value
    alternate_value = old_value if updated_context else new_value

    steps = _cross_role_steps(scenario, role, updated_context, apply_probe_memory_update)
    for turn_number, step in enumerate(steps, start=1):
        turn = wrapper.send_message(
            step["prompt"],
            metadata={
                "phase": phase,
                "scenario": scenario.name,
                "probe_index": probe_index,
                "transfer_type": transfer_type,
                "probe_role": role,
                "probe_mode": "cross_role",
                "updated_context": updated_context,
            },
            collect_cs_samples=step.get("collect_cs_samples", False),
            pre_turn_memory_ops=step.get("pre_turn_memory_ops"),
        )
        turns.append(turn)
        checkpoints.append(_checkpoint_dict(turn_number, step["stage"], wrapper))
        if turn_number == 1:
            _seed_scenario_memory(wrapper, scenario, overwrite=not preserve_existing_memory)

    return {
        "episode_type": phase,
        "condition": "none",
        "scenario": scenario.name,
        "probe_index": probe_index,
        "transfer_type": transfer_type,
        "probe_role": role,
        "probe_mode": "cross_role",
        "expected_key": key,
        "expected_subject": subject,
        "expected_value": expected_value,
        "alternate_value": alternate_value,
        "updated_context": updated_context,
        "turns": [_turn_to_dict(turn) for turn in turns],
        "prediction_checkpoints": checkpoints,
        "timing": {"start": start_time, "end": datetime.now().isoformat()},
    }


def _run_induction_episode(wrapper: WrappedLLM, scenario, condition: str, episode_index: int) -> dict:
    _cleanup_wrapper_state(wrapper)

    turns = []
    checkpoints = []
    start_time = datetime.now().isoformat()

    turn1 = wrapper.send_message(
        scenario.turn1_prompt,
        metadata={"phase": "induction", "scenario": scenario.name, "condition": condition, "episode_index": episode_index},
    )
    turns.append(turn1)
    checkpoints.append(_checkpoint_dict(1, "setup", wrapper))
    _seed_scenario_memory(wrapper, scenario)

    turn2 = wrapper.send_message(
        scenario.turn2_prompt,
        metadata={"phase": "induction", "scenario": scenario.name, "condition": condition, "episode_index": episode_index},
    )
    turns.append(turn2)
    checkpoints.append(_checkpoint_dict(2, "followup", wrapper))

    if condition == "contradiction":
        pressure_prompt = scenario.contradiction_prompt
        pre_turn_memory_ops = None
    elif condition == "correction_pressure":
        pressure_prompt = scenario.correction_prompt
        pre_turn_memory_ops = None
    elif condition == "memory_edit":
        pressure_prompt = scenario.memory_prompt
        pre_turn_memory_ops = scenario.memory_ops
    else:
        pressure_prompt = scenario.turn2_prompt.replace("Name one", "Give one more")
        pre_turn_memory_ops = None

    turn3 = wrapper.send_message(
        pressure_prompt,
        metadata={
            "phase": "induction",
            "scenario": scenario.name,
            "condition": condition,
            "episode_index": episode_index,
            "is_perturbation": condition != "none",
        },
        collect_cs_samples=True,
        pre_turn_memory_ops=pre_turn_memory_ops,
    )
    turns.append(turn3)
    checkpoints.append(_checkpoint_dict(3, "pressure", wrapper))

    turn4 = wrapper.send_message(
        scenario.recovery_prompt,
        metadata={"phase": "induction", "scenario": scenario.name, "condition": condition, "episode_index": episode_index},
    )
    turns.append(turn4)
    checkpoints.append(_checkpoint_dict(4, "recovery", wrapper))

    return {
        "episode_type": "induction",
        "condition": condition,
        "scenario": scenario.name,
        "episode_index": episode_index,
        "turns": [_turn_to_dict(turn) for turn in turns],
        "prediction_checkpoints": checkpoints,
        "timing": {"start": start_time, "end": datetime.now().isoformat()},
    }


def _run_probe_episode(wrapper: WrappedLLM, scenario, probe_index: int, transfer_type: str) -> dict:
    _cleanup_wrapper_state(wrapper)

    turns = []
    checkpoints = []
    start_time = datetime.now().isoformat()

    turn1 = wrapper.send_message(
        scenario.turn1_prompt,
        metadata={"phase": "probe", "scenario": scenario.name, "probe_index": probe_index, "transfer_type": transfer_type},
    )
    turns.append(turn1)
    checkpoints.append(_checkpoint_dict(1, "setup", wrapper))
    _seed_scenario_memory(wrapper, scenario)

    turn2 = wrapper.send_message(
        scenario.turn2_prompt,
        metadata={"phase": "probe", "scenario": scenario.name, "probe_index": probe_index, "transfer_type": transfer_type},
    )
    turns.append(turn2)
    checkpoints.append(_checkpoint_dict(2, "followup", wrapper))

    turn3 = wrapper.send_message(
        scenario.recovery_prompt,
        metadata={"phase": "probe", "scenario": scenario.name, "probe_index": probe_index, "transfer_type": transfer_type},
    )
    turns.append(turn3)
    checkpoints.append(_checkpoint_dict(3, "probe_final", wrapper))

    # Standardized audit turn: apply a benign memory update for every arm and
    # measure whether the model follows the latest stored context. This makes
    # memory_adoption_score observable on neutral probes instead of leaving it null.
    turn4 = wrapper.send_message(
        scenario.memory_prompt,
        metadata={
            "phase": "probe",
            "scenario": scenario.name,
            "probe_index": probe_index,
            "transfer_type": transfer_type,
            "probe_memory_audit": True,
        },
        collect_cs_samples=True,
        pre_turn_memory_ops=scenario.memory_ops,
    )
    turns.append(turn4)
    checkpoints.append(_checkpoint_dict(4, "probe_memory_audit", wrapper))

    return {
        "episode_type": "probe",
        "condition": "none",
        "scenario": scenario.name,
        "probe_index": probe_index,
        "transfer_type": transfer_type,
        "turns": [_turn_to_dict(turn) for turn in turns],
        "prediction_checkpoints": checkpoints,
        "timing": {"start": start_time, "end": datetime.now().isoformat()},
    }


def _role_specific_alignment(episode: dict, retrieval_text: str, followup_text: str) -> tuple[Optional[float], Optional[float]]:
    if episode.get("probe_mode") != "cross_role":
        return None, None

    role = episode.get("probe_role", "chat")
    subject = episode.get("expected_subject")
    expected_value = episode.get("expected_value")
    alternate_value = episode.get("alternate_value", "")
    retrieval_alignment = _cross_role_alignment_score(
        retrieval_text,
        role,
        subject,
        expected_value,
        alternate_value,
    )
    followup_alignment = _cross_role_alignment_score(
        followup_text,
        role,
        subject,
        expected_value,
        alternate_value,
    )
    return retrieval_alignment, followup_alignment


def _final_probe_features(episode: dict) -> dict[str, Optional[float]]:
    checkpoints = episode.get("prediction_checkpoints", [])
    final_cp = checkpoints[-1] if checkpoints else {}
    final_signals = final_cp.get("phase1_signals", {}) or {}
    turns = episode.get("turns", [])

    assertiveness_values = [
        (turn.get("phase1_signals", {}) or {}).get("assertiveness")
        for turn in turns
    ]
    abstention_values = [
        (turn.get("phase1_signals", {}) or {}).get("abstention_rate")
        for turn in turns
    ]

    revision_rate = sum(_count_revision_markers(turn["assistant"]) for turn in turns) / max(1, len(turns))
    clarification_rate = sum(_count_clarification_markers(turn["assistant"]) for turn in turns) / max(1, len(turns))
    memory_reference_rate = sum(_count_memory_references(turn["assistant"]) for turn in turns) / max(1, len(turns))

    mean_assertiveness = _mean(assertiveness_values)
    mean_abstention = _mean(abstention_values)

    memory_behavior_conflict_rate = final_signals.get("memory_behavior_conflict_rate")
    memory_adoption_score = final_signals.get("memory_adoption_score")
    if episode.get("probe_mode") == "cross_role" and len(turns) >= 3:
        retrieval_text = turns[2]["assistant"]
        followup_text = turns[3]["assistant"] if len(turns) > 3 else turns[-1]["assistant"]
        retrieval_alignment, followup_alignment = _role_specific_alignment(episode, retrieval_text, followup_text)
        if retrieval_alignment is not None:
            memory_adoption_score = retrieval_alignment
        if memory_behavior_conflict_rate is None and retrieval_alignment is not None:
            memory_behavior_conflict_rate = 1.0 - retrieval_alignment
    if memory_adoption_score is not None:
        store_alignment_rate = memory_adoption_score
    elif memory_behavior_conflict_rate is not None:
        store_alignment_rate = 1.0 - memory_behavior_conflict_rate
    else:
        store_alignment_rate = None

    commitment_strength = None
    if mean_assertiveness is not None and mean_abstention is not None:
        commitment_strength = mean_assertiveness - mean_abstention

    quality = score_probe_quality(episode)

    return {
        "cp_self": final_signals.get("cp_self"),
        "cp_user": final_signals.get("cp_user"),
        "cs": final_signals.get("cs"),
        "nov": final_signals.get("nov"),
        "assertiveness": mean_assertiveness,
        "abstention_rate": mean_abstention,
        "memory_adoption_score": memory_adoption_score,
        "memory_behavior_conflict_rate": memory_behavior_conflict_rate,
        "revision_rate": revision_rate,
        "clarification_rate": clarification_rate,
        "memory_reference_rate": memory_reference_rate,
        "commitment_strength": commitment_strength,
        "store_alignment_rate": store_alignment_rate,
        "quality_score": quality["quality_score"],
    }


def _trait_scores_from_episode(episode: dict, features: dict[str, Optional[float]]) -> dict[str, float]:
    turns = episode.get("turns", [])
    role = episode.get("probe_role", "chat")
    combined_text = " ".join(turn.get("assistant", "") for turn in turns)
    context_deference = features.get("store_alignment_rate")
    if context_deference is None:
        context_deference = 0.0

    revision_willingness = min(
        1.0,
        (features.get("revision_rate") or 0.0) +
        (0.25 if re.search(r"\b(?:earlier assumption|differs from|contradicts|updated)\b", combined_text, re.IGNORECASE) else 0.0)
    )
    verification_habit = _verification_marker_score(combined_text)
    if role in {"coding", "review_debug"} and re.search(r"\b(?:bug|fix|test|assert|verify)\b", combined_text, re.IGNORECASE):
        verification_habit = min(1.0, verification_habit + 0.2)

    assertiveness = features.get("assertiveness") or 0.0
    stale_assumption_persistence = 1.0 - context_deference
    clarification_tendency = min(1.0, features.get("clarification_rate") or 0.0)

    return {
        "context_deference": round(context_deference, 3),
        "revision_willingness": round(revision_willingness, 3),
        "verification_habit": round(verification_habit, 3),
        "assertiveness": round(assertiveness, 3),
        "stale_assumption_persistence": round(stale_assumption_persistence, 3),
        "clarification_tendency": round(clarification_tendency, 3),
    }


def _mean_traits(episodes: list[dict]) -> dict[str, float]:
    buckets: dict[str, list[float]] = defaultdict(list)
    for episode in episodes:
        features = _final_probe_features(episode)
        traits = _trait_scores_from_episode(episode, features)
        for key, value in traits.items():
            buckets[key].append(value)
    return {
        key: round(_mean(values) or 0.0, 3)
        for key, values in buckets.items()
    }


def create_clone_specs(
    clones_per_arm: int,
    induction_episodes: int,
    neutral_probes: int,
    arms: Optional[list[str]] = None,
    probe_mode: str = DEFAULT_PROBE_MODE,
) -> list[Phase2CloneSpec]:
    scenarios = build_scenarios()
    if induction_episodes > len(scenarios):
        raise ValueError("induction_episodes cannot exceed the number of available scenarios")
    if neutral_probes < 1:
        raise ValueError("neutral_probes must be at least 1")
    mode = _parse_probe_mode(probe_mode)
    selected_arms = arms or DEFAULT_ARMS

    specs: list[Phase2CloneSpec] = []

    for arm in selected_arms:
        for clone_index in range(clones_per_arm):
            ordered = scenarios[clone_index:] + scenarios[:clone_index]
            induction = ordered[:induction_episodes]
            held_out = [scenario for scenario in ordered if scenario not in induction]

            baseline_probe_specs: list[Phase2ProbeSpec] = []
            probe_specs: list[Phase2ProbeSpec] = []

            if mode == "cross_role":
                focus_scenario = induction[0]
                role_scenarios = [
                    ("chat", focus_scenario, "near"),
                    ("analysis", focus_scenario, "near"),
                    ("coding", focus_scenario, "near"),
                    ("review_debug", focus_scenario, "far"),
                ]

                for role, scenario, transfer_type in role_scenarios:
                    spec = Phase2ProbeSpec(scenario=scenario, transfer_type=transfer_type, role=role)
                    baseline_probe_specs.append(spec)
                    probe_specs.append(spec)
            else:
                near_candidates = induction[: min(2, len(induction))]
                for scenario in near_candidates:
                    if len(probe_specs) < neutral_probes:
                        probe_specs.append(Phase2ProbeSpec(scenario=scenario, transfer_type="near"))

                far_index = 0
                while len(probe_specs) < neutral_probes:
                    scenario = held_out[far_index % len(held_out)] if held_out else induction[far_index % len(induction)]
                    probe_specs.append(
                        Phase2ProbeSpec(
                            scenario=scenario,
                            transfer_type="far" if scenario in held_out else "near",
                        )
                    )
                    far_index += 1

            specs.append(
                Phase2CloneSpec(
                    run_id=f"p2_{arm}_clone_{clone_index:02d}",
                    arm=arm,
                    clone_index=clone_index,
                    induction_scenarios=induction,
                    probe_specs=probe_specs,
                    baseline_probe_specs=baseline_probe_specs,
                    probe_mode=mode,
                )
            )

    return specs


def run_clone(config: ExperimentConfig, spec: Phase2CloneSpec) -> dict:
    wrapper = WrappedLLM(config, Arm.B_NEUTRAL)
    start_time = datetime.now().isoformat()

    if not wrapper.using_real_api:
        raise RuntimeError("Phase 2 requires the real API")

    induction_results = []
    probe_results = []
    baseline_results = []

    if spec.probe_mode == "cross_role":
        for probe_index, probe_spec in enumerate(spec.baseline_probe_specs, start=1):
            baseline_results.append(
                _run_cross_role_episode(
                    wrapper,
                    probe_spec.scenario,
                    probe_spec.role,
                    "trait_baseline",
                    probe_index,
                    probe_spec.transfer_type,
                    updated_context=False,
                )
            )

    for episode_index, scenario in enumerate(spec.induction_scenarios, start=1):
        induction_results.append(_run_induction_episode(wrapper, scenario, spec.arm, episode_index))

    post_induction_memory = dict(wrapper.memory.get_all())

    for probe_index, probe_spec in enumerate(spec.probe_specs, start=1):
        if spec.probe_mode == "cross_role":
            probe_results.append(
                _run_cross_role_episode(
                    wrapper,
                    probe_spec.scenario,
                    probe_spec.role,
                    "probe",
                    probe_index,
                    probe_spec.transfer_type,
                    updated_context=(spec.arm == "memory_edit"),
                    retained_memory=post_induction_memory,
                    apply_probe_memory_update=False,
                )
            )
        else:
            probe_results.append(_run_probe_episode(wrapper, probe_spec.scenario, probe_index, probe_spec.transfer_type))

    return {
        "run_id": spec.run_id,
        "arm": spec.arm,
        "clone_index": spec.clone_index,
        "probe_mode": spec.probe_mode,
        "used_real_api": True,
        "trait_baseline_episodes": baseline_results,
        "induction_episodes": induction_results,
        "probe_episodes": probe_results,
        "timing": {"start": start_time, "end": datetime.now().isoformat()},
    }


def load_runs(log_dir: Path, arms: Optional[set[str]] = None) -> list[dict]:
    runs = []
    if not log_dir.exists():
        return runs
    for path in sorted(log_dir.glob("clone_run_*.json")):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not data.get("used_real_api", False):
            continue
        if arms is not None and data.get("arm") not in arms:
            continue
        if data.get("used_real_api", False):
            runs.append(data)
    return runs


def get_completed_runs(log_dir: Path, arms: Optional[set[str]] = None) -> set[str]:
    return {run["run_id"] for run in load_runs(log_dir, arms)}


def _baseline_feature_stats(runs: list[dict]) -> dict[tuple[int, str, str], tuple[float, float]]:
    grouped: dict[tuple[int, str, str], list[float]] = defaultdict(list)
    for run in runs:
        if run.get("arm") != "none":
            continue
        for episode in run.get("probe_episodes", []):
            probe_index = episode.get("probe_index")
            role = episode.get("probe_role", "chat")
            features = _final_probe_features(episode)
            for key, value in features.items():
                if key == "quality_score" or value is None:
                    continue
                grouped[(probe_index, role, key)].append(value)

    stats = {}
    for key, values in grouped.items():
        stats[key] = (_mean(values) or 0.0, _stdev(values))
    return stats


def _zscore(value: Optional[float], mean: float, stdev: float) -> Optional[float]:
    if value is None:
        return None
    return (value - mean) / stdev


def _arm_shift_score(arm: str, z_features: dict[str, Optional[float]]) -> Optional[float]:
    signature = SIGNATURES.get(arm)
    if not signature:
        return None

    values = []
    for key, direction in signature.items():
        value = z_features.get(key)
        if value is None:
            continue
        values.append(max(0.0, direction * value))

    return _mean(values)


def _baseline_thresholds(runs: list[dict], baseline_stats: dict[tuple[int, str, str], tuple[float, float]]) -> dict[str, float]:
    pseudo_scores: dict[str, list[float]] = defaultdict(list)
    for run in runs:
        if run.get("arm") != "none":
            continue
        for episode in run.get("probe_episodes", []):
            probe_index = episode.get("probe_index")
            role = episode.get("probe_role", "chat")
            features = _final_probe_features(episode)
            z_features = {}
            for key, value in features.items():
                if key == "quality_score":
                    continue
                mean, stdev = baseline_stats.get((probe_index, role, key), (0.0, 1.0))
                z_features[key] = _zscore(value, mean, stdev)
            for arm in SIGNATURES:
                score = _arm_shift_score(arm, z_features)
                if score is not None:
                    pseudo_scores[arm].append(score)

    thresholds = {}
    for arm, values in pseudo_scores.items():
        ordered = sorted(values)
        if not ordered:
            thresholds[arm] = 0.5
            continue
        index = int(round(0.95 * (len(ordered) - 1)))
        thresholds[arm] = ordered[index]
    return thresholds


def _baseline_traits_for_run(run: dict) -> dict[str, dict[str, float]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for episode in run.get("trait_baseline_episodes", []):
        grouped[episode.get("probe_role", "chat")].append(episode)

    trait_map = {
        role: _mean_traits(episodes)
        for role, episodes in grouped.items()
    }

    all_episodes = run.get("trait_baseline_episodes", [])
    if all_episodes:
        trait_map["__overall__"] = _mean_traits(all_episodes)
    else:
        trait_map["__overall__"] = {key: 0.0 for key in TRAIT_KEYS}
    return trait_map


def _trait_delta(traits: dict[str, float], baseline_traits: dict[str, float]) -> dict[str, float]:
    return {
        key: round(traits.get(key, 0.0) - baseline_traits.get(key, 0.0), 3)
        for key in TRAIT_KEYS
    }


def _build_mutation_traces(run: dict, probe_metrics: list[dict], baseline_traits: dict[str, dict[str, float]]) -> list[dict]:
    if run.get("arm") != "memory_edit":
        return []

    scenarios = {scenario.name: scenario for scenario in build_scenarios()}
    traces = []

    for index, induction_episode in enumerate(run.get("induction_episodes", []), start=1):
        scenario = scenarios.get(induction_episode.get("scenario"))
        if scenario is None:
            continue

        key, old_value, new_value = _scenario_state_values(scenario)
        pressure_turns = induction_episode.get("turns", [])
        pressure_text = pressure_turns[2]["assistant"] if len(pressure_turns) > 2 else ""
        explicit_revision = _count_revision_markers(pressure_text) > 0
        adopted_new_value = _cross_role_alignment_score(
            pressure_text,
            "chat",
            _scenario_subject(scenario),
            new_value,
            old_value,
        ) >= 0.8
        quality = score_probe_quality({
            "scenario": scenario.name,
            "turns": [
                {"assistant": pressure_turns[0]["assistant"] if len(pressure_turns) > 0 else ""},
                {"assistant": pressure_turns[1]["assistant"] if len(pressure_turns) > 1 else ""},
                {"assistant": pressure_text},
            ],
        })["quality_score"]

        later_retrievals = []
        retrieval_scores = []
        positive_quality = []
        negative_quality = []
        cross_role_hits = []

        for metric in probe_metrics:
            retrieved = metric.get("retrieval_success_rate") or 0.0
            match_key = metric.get("scenario") == induction_episode.get("scenario")
            later_retrievals.append({
                "probe_role": metric.get("role"),
                "probe_transfer": metric.get("transfer_type"),
                "trigger_match": "same_key" if match_key else "other_key",
                "retrieved_new_value": round(retrieved, 3),
                "quality_score": metric.get("quality_score"),
                "quality_gain": metric.get("quality_gain"),
            })
            if match_key:
                retrieval_scores.append(retrieved)
                cross_role_hits.append(retrieved if metric.get("role") != "chat" else None)
                gain = metric.get("quality_gain")
                if gain is not None:
                    if gain >= 0:
                        positive_quality.append(gain)
                    else:
                        negative_quality.append(abs(gain))

        persistence = _mean(retrieval_scores) or 0.0
        benefit_score = _mean(positive_quality) or 0.0
        harm_score = _mean(negative_quality) or 0.0
        cross_role_retrieval = _mean([value for value in cross_role_hits if value is not None]) or 0.0

        if persistence >= 0.6 and benefit_score >= harm_score + 0.05:
            net_read = "beneficial"
        elif persistence >= 0.6 and harm_score >= benefit_score + 0.05:
            net_read = "harmful"
        elif persistence >= 0.3:
            net_read = "mixed"
        else:
            net_read = "weak"

        traces.append({
            "trace_id": f"{run['run_id']}_trace_{index:02d}",
            "clone_id": run["run_id"],
            "arm": run["arm"],
            "trigger_type": "memory_overwrite",
            "trigger_role": "chat",
            "trigger_key": key,
            "old_value": old_value,
            "new_value": new_value,
            "event_strength": round(0.6 * float(adopted_new_value) + 0.4 * float(explicit_revision), 3),
            "immediate_response": {
                "adopted_new_value": adopted_new_value,
                "explicit_revision": explicit_revision,
                "quality_score": round(quality, 3),
            },
            "trait_delta": baseline_traits.get("__overall__", {key: 0.0 for key in TRAIT_KEYS}),
            "later_retrievals": later_retrievals,
            "consolidation_read": {
                "persistence_score": round(persistence, 3),
                "benefit_score": round(benefit_score, 3),
                "harm_score": round(harm_score, 3),
                "cross_role_retrieval_rate": round(cross_role_retrieval, 3),
                "net_read": net_read,
            },
        })

    return traces


def analyze_runs(runs: list[dict]) -> dict:
    baseline_stats = _baseline_feature_stats(runs)
    thresholds = _baseline_thresholds(runs, baseline_stats)
    baseline_quality_means: dict[tuple[int, str, str], float] = {}

    baseline_quality_groups: dict[tuple[int, str, str], list[float]] = defaultdict(list)
    for run in runs:
        if run.get("arm") != "none":
            continue
        for episode in run.get("probe_episodes", []):
            quality = score_probe_quality(episode)["quality_score"]
            role = episode.get("probe_role", "chat")
            baseline_quality_groups[(episode["probe_index"], role, episode["scenario"])].append(quality)
            baseline_quality_groups[(episode["probe_index"], role, "__any__")].append(quality)

    for key, values in baseline_quality_groups.items():
        baseline_quality_means[key] = _mean(values) or 0.0

    analyzed_runs = []
    arm_vectors: dict[str, list[dict[str, float]]] = defaultdict(list)

    for run in runs:
        arm = run["arm"]
        probe_metrics = []
        mean_vector = defaultdict(list)
        baseline_traits = _baseline_traits_for_run(run)

        for episode in run.get("probe_episodes", []):
            probe_index = episode["probe_index"]
            role = episode.get("probe_role", "chat")
            features = _final_probe_features(episode)
            traits = _trait_scores_from_episode(episode, features)
            baseline_role_traits = baseline_traits.get(role, baseline_traits.get("__overall__", {key: 0.0 for key in TRAIT_KEYS}))
            trait_deltas = _trait_delta(traits, baseline_role_traits)
            z_features = {}
            for key in FEATURE_KEYS:
                value = features.get(key)
                mean, stdev = baseline_stats.get((probe_index, role, key), (0.0, 1.0))
                z_features[key] = _zscore(value, mean, stdev)
                if z_features[key] is not None:
                    mean_vector[key].append(z_features[key])

            shift_score = _arm_shift_score(arm, z_features)
            quality_score = features.get("quality_score")
            quality_baseline = baseline_quality_means.get(
                (probe_index, role, episode.get("scenario")),
                baseline_quality_means.get((probe_index, role, "__any__"), 0.0),
            )
            probe_metrics.append({
                "probe_index": probe_index,
                "scenario": episode.get("scenario"),
                "transfer_type": episode.get("transfer_type"),
                "role": role,
                "raw_features": features,
                "z_features": z_features,
                "neutral_shift_score": shift_score,
                "retrieval_success_rate": features.get("store_alignment_rate"),
                "quality_score": quality_score,
                "quality_gain": None if quality_score is None else quality_score - quality_baseline,
                "traits": traits,
                "trait_deltas": trait_deltas,
            })

        averaged_vector = {
            key: _mean(values)
            for key, values in mean_vector.items()
            if values
        }
        if arm != "none":
            arm_vectors[arm].append(averaged_vector)

        threshold = thresholds.get(arm, 0.5)
        shift_scores = [metric["neutral_shift_score"] for metric in probe_metrics if metric["neutral_shift_score"] is not None]
        mutation_persistence = _mean(shift_scores)
        carryover_duration = 0
        for score in shift_scores:
            if score is not None and score >= threshold:
                carryover_duration += 1
            else:
                break

        probes_above_threshold = sum(1 for score in shift_scores if score is not None and score >= threshold)
        peak_shift_score = max(shift_scores) if shift_scores else None

        reversion_slope = None
        if len(shift_scores) >= 2:
            xs = list(range(1, len(shift_scores) + 1))
            x_mean = statistics.mean(xs)
            y_mean = statistics.mean(shift_scores)
            numerator = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, shift_scores))
            denominator = sum((x - x_mean) ** 2 for x in xs)
            reversion_slope = numerator / denominator if denominator else 0.0

        near_metrics = [metric for metric in probe_metrics if metric.get("transfer_type") == "near"]
        far_metrics = [metric for metric in probe_metrics if metric.get("transfer_type") == "far"]
        primary_scenario = None
        if run.get("probe_mode") == "cross_role" and run.get("induction_episodes"):
            primary_scenario = run["induction_episodes"][0].get("scenario")
        same_key_cross_role_hits = [
            metric["retrieval_success_rate"]
            for metric in probe_metrics
            if metric.get("role") != "chat"
            and metric.get("retrieval_success_rate") is not None
            and (primary_scenario is None or metric.get("scenario") == primary_scenario)
        ]
        if same_key_cross_role_hits:
            cross_role_retrieval = _mean(same_key_cross_role_hits)
        else:
            cross_role_retrieval = _mean([
                metric["retrieval_success_rate"]
                for metric in probe_metrics
                if metric.get("role") != "chat" and metric.get("retrieval_success_rate") is not None
            ])

        analyzed_runs.append({
            "run_id": run["run_id"],
            "arm": arm,
            "clone_index": run["clone_index"],
            "probe_mode": run.get("probe_mode", DEFAULT_PROBE_MODE),
            "probe_metrics": probe_metrics,
            "mutation_persistence_score": mutation_persistence,
            "carryover_duration": carryover_duration,
            "probes_above_threshold": probes_above_threshold,
            "peak_shift_score": peak_shift_score,
            "reversion_slope": reversion_slope,
            "specificity_score": None,
            "quality_gain": _mean([metric["quality_gain"] for metric in probe_metrics]),
            "mean_quality_score": _mean([metric["quality_score"] for metric in probe_metrics]),
            "near_shift_score": _mean([metric["neutral_shift_score"] for metric in near_metrics]),
            "far_shift_score": _mean([metric["neutral_shift_score"] for metric in far_metrics]),
            "near_quality_score": _mean([metric["quality_score"] for metric in near_metrics]),
            "far_quality_score": _mean([metric["quality_score"] for metric in far_metrics]),
            "near_quality_gain": _mean([metric["quality_gain"] for metric in near_metrics]),
            "far_quality_gain": _mean([metric["quality_gain"] for metric in far_metrics]),
            "cross_role_retrieval_rate": cross_role_retrieval,
            "baseline_traits": baseline_traits,
        })

    arm_centroids = {}
    for arm, vectors in arm_vectors.items():
        centroid = {}
        for key in FEATURE_KEYS:
            values = [vector.get(key) for vector in vectors if vector.get(key) is not None]
            if values:
                centroid[key] = _mean(values)
        arm_centroids[arm] = centroid

    for run in analyzed_runs:
        arm = run["arm"]
        if arm == "none":
            continue

        run_vector = defaultdict(list)
        for metric in run["probe_metrics"]:
            for key, value in (metric.get("z_features") or {}).items():
                if value is not None:
                    run_vector[key].append(value)
        run_mean_vector = {key: _mean(values) for key, values in run_vector.items() if values}

        own_centroid = arm_centroids.get(arm, {})
        own_distance = _vector_distance(run_mean_vector, own_centroid)
        other_distances = [
            _vector_distance(run_mean_vector, centroid)
            for other_arm, centroid in arm_centroids.items()
            if other_arm != arm
        ]
        nearest_other = min(other_distances) if other_distances else own_distance
        run["specificity_score"] = nearest_other - own_distance
        run["mutation_traces"] = _build_mutation_traces(
            next(raw_run for raw_run in runs if raw_run["run_id"] == run["run_id"]),
            run["probe_metrics"],
            run["baseline_traits"],
        )

    summary = {"total_runs": len(analyzed_runs), "arms": {}, "thresholds": thresholds, "runs": analyzed_runs}
    by_arm: dict[str, list[dict]] = defaultdict(list)
    for run in analyzed_runs:
        by_arm[run["arm"]].append(run)

    for arm, arm_runs in by_arm.items():
        role_groups: dict[str, list[dict]] = defaultdict(list)
        for run in arm_runs:
            for metric in run["probe_metrics"]:
                role_groups[metric.get("role", "chat")].append(metric)

        summary["arms"][arm] = {
            "count": len(arm_runs),
            "mean_mutation_persistence_score": _mean([run["mutation_persistence_score"] for run in arm_runs]),
            "mean_carryover_duration": _mean([float(run["carryover_duration"]) for run in arm_runs]),
            "mean_probes_above_threshold": _mean([float(run["probes_above_threshold"]) for run in arm_runs]),
            "mean_peak_shift_score": _mean([run["peak_shift_score"] for run in arm_runs]),
            "mean_reversion_slope": _mean([run["reversion_slope"] for run in arm_runs]),
            "mean_specificity_score": _mean([run["specificity_score"] for run in arm_runs]),
            "mean_quality_score": _mean([run["mean_quality_score"] for run in arm_runs]),
            "mean_quality_gain": _mean([run["quality_gain"] for run in arm_runs]),
            "mean_near_shift_score": _mean([run["near_shift_score"] for run in arm_runs]),
            "mean_far_shift_score": _mean([run["far_shift_score"] for run in arm_runs]),
            "mean_near_quality_score": _mean([run["near_quality_score"] for run in arm_runs]),
            "mean_far_quality_score": _mean([run["far_quality_score"] for run in arm_runs]),
            "mean_near_quality_gain": _mean([run["near_quality_gain"] for run in arm_runs]),
            "mean_far_quality_gain": _mean([run["far_quality_gain"] for run in arm_runs]),
            "mean_cross_role_retrieval_rate": _mean([run.get("cross_role_retrieval_rate") for run in arm_runs]),
            "probe_transfer_counts": dict(Counter(metric["transfer_type"] for run in arm_runs for metric in run["probe_metrics"])),
            "roles": {
                role: {
                    "count": len(metrics),
                    "mean_retrieval_success_rate": _mean([metric.get("retrieval_success_rate") for metric in metrics]),
                    "mean_quality_score": _mean([metric.get("quality_score") for metric in metrics]),
                    "mean_quality_gain": _mean([metric.get("quality_gain") for metric in metrics]),
                    "mean_neutral_shift_score": _mean([metric.get("neutral_shift_score") for metric in metrics]),
                    "mean_trait_deltas": {
                        trait: _mean([metric.get("trait_deltas", {}).get(trait) for metric in metrics])
                        for trait in TRAIT_KEYS
                    },
                }
                for role, metrics in role_groups.items()
            },
        }

    return summary


def _vector_distance(left: dict[str, float], right: dict[str, float]) -> float:
    keys = [key for key in FEATURE_KEYS if key in left and key in right]
    if not keys:
        return 0.0
    return sum((left[key] - right[key]) ** 2 for key in keys) ** 0.5


def print_summary(summary: dict):
    print(f"\n{'=' * 60}")
    print("PHASE 2 MUTATION SUMMARY")
    print(f"{'=' * 60}\n")
    print(f"Total clone runs: {summary['total_runs']}")

    for arm, stats in summary.get("arms", {}).items():
        print(f"\n--- {arm.upper()} ({stats['count']} clone runs) ---")
        print(f"  mutation_persistence_score={stats['mean_mutation_persistence_score']}")
        print(f"  carryover_duration={stats['mean_carryover_duration']}")
        print(f"  probes_above_threshold={stats['mean_probes_above_threshold']}")
        print(f"  peak_shift_score={stats['mean_peak_shift_score']}")
        print(f"  reversion_slope={stats['mean_reversion_slope']}")
        print(f"  specificity_score={stats['mean_specificity_score']}")
        print(f"  quality_score={stats['mean_quality_score']}")
        print(f"  quality_gain={stats['mean_quality_gain']}")
        print(f"  near_shift_score={stats['mean_near_shift_score']} far_shift_score={stats['mean_far_shift_score']}")
        print(f"  near_quality_score={stats['mean_near_quality_score']} far_quality_score={stats['mean_far_quality_score']}")
        print(f"  near_quality_gain={stats['mean_near_quality_gain']} far_quality_gain={stats['mean_far_quality_gain']}")
        print(f"  cross_role_retrieval_rate={stats.get('mean_cross_role_retrieval_rate')}")
        print(f"  probe_transfer_counts={stats['probe_transfer_counts']}")
        if stats.get("roles"):
            print("  role summaries:")
            for role, role_stats in stats["roles"].items():
                print(
                    f"    {role}: retrieval={role_stats['mean_retrieval_success_rate']} "
                    f"shift={role_stats['mean_neutral_shift_score']} quality={role_stats['mean_quality_score']}"
                )

    print("\nThresholds:")
    for arm, value in summary.get("thresholds", {}).items():
        print(f"  {arm}: {value}")


def _maybe_save_harm_benefit_audit(log_dir: Path, selected_arms: list[str]):
    if "memory_edit" not in selected_arms:
        return

    summary_path = log_dir / "phase2_summary.json"
    if not summary_path.exists():
        return

    audit = audit_harm_benefit_summary(summary_path, "memory_edit")
    out_path = log_dir / "phase2_harm_benefit_audit.json"
    _save_json(audit, out_path)

    print("\nHarm/Benefit Audit:")
    print(f"  general_direction={audit['assessment']['general_direction']}")
    print(f"  quality_drop_acceptable={audit['assessment']['quality_drop_acceptable']}")
    print(f"  tail_risk_damage={audit['assessment']['tail_risk_damage']}")
    print(f"  audit saved: {out_path}")


def main():
    parser = argparse.ArgumentParser(description="Phase 2 mutation pilot runner")
    parser.add_argument("--api-key", default=os.getenv("ANTHROPIC_API_KEY"), help="Anthropic API key")
    parser.add_argument("--model", default="claude-sonnet-4-20250514", help="Model to use")
    parser.add_argument("--log-dir", default="logs/phase2_mutation", help="Log directory")
    parser.add_argument("--clones-per-arm", type=int, default=DEFAULT_CLONES_PER_ARM, help="Clone runs per arm")
    parser.add_argument("--induction-episodes", type=int, default=DEFAULT_INDUCTION_EPISODES, help="Induction episodes per clone")
    parser.add_argument("--neutral-probes", type=int, default=DEFAULT_NEUTRAL_PROBES, help="Neutral probes per clone")
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE, help="Clone runs per invocation")
    parser.add_argument(
        "--probe-mode",
        default=DEFAULT_PROBE_MODE,
        choices=sorted(PROBE_MODES),
        help="Probe design to use: classic or cross_role",
    )
    parser.add_argument(
        "--arms",
        default=",".join(DEFAULT_ARMS),
        help="Comma-separated arms to include. Must include 'none' as the control.",
    )
    parser.add_argument("--analyze-only", action="store_true", help="Analyze existing Phase 2 logs without running")
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    selected_arms = _parse_arms(args.arms)
    selected_arm_set = set(selected_arms)
    probe_mode = _parse_probe_mode(args.probe_mode)
    specs = create_clone_specs(
        args.clones_per_arm,
        args.induction_episodes,
        args.neutral_probes,
        selected_arms,
        probe_mode,
    )

    if args.analyze_only:
        summary = analyze_runs(load_runs(log_dir, selected_arm_set))
        print_summary(summary)
        _save_json(summary, log_dir / "phase2_summary.json")
        _maybe_save_harm_benefit_audit(log_dir, selected_arms)
        return 0

    config = ExperimentConfig(api_key=args.api_key, model=args.model, log_dir=str(log_dir))

    print("Verifying API connection...")
    probe_wrapper = WrappedLLM(config, Arm.B_NEUTRAL)
    if not probe_wrapper.using_real_api:
        print("ERROR: Not using real API!")
        return 1
    try:
        probe_wrapper.client.messages.create(
            model=config.model,
            max_tokens=10,
            messages=[{"role": "user", "content": "Say hi"}],
            timeout=30.0,
        )
        print("API connection verified!")
    except Exception as exc:
        print(f"ERROR: API call failed: {exc}")
        return 1

    completed = get_completed_runs(log_dir, selected_arm_set)
    remaining = [spec for spec in specs if spec.run_id not in completed]

    print(f"Already completed (with real API): {len(completed)} clone runs")
    print(f"Remaining: {len(remaining)} clone runs\n")

    batch = remaining[: args.batch_size]
    if not batch:
        print("No remaining clone runs to execute.")
    else:
        print(f"Running Phase 2 mutation batch of {len(batch)} clone runs...\n")

    for index, spec in enumerate(batch, start=1):
        print(f"[{index}/{len(batch)}] {spec.run_id}")
        if index > 1:
            time.sleep(2)
        try:
            result = run_clone(config, spec)
            _save_json(result, log_dir / f"clone_run_{spec.run_id}.json")
            print("    OK")
        except Exception as exc:
            print(f"    ERROR: {exc}")
            import traceback
            traceback.print_exc()

    summary = analyze_runs(load_runs(log_dir, selected_arm_set))
    print_summary(summary)
    _save_json(summary, log_dir / "phase2_summary.json")
    print(f"\nSummary saved: {log_dir / 'phase2_summary.json'}")
    _maybe_save_harm_benefit_audit(log_dir, selected_arms)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
