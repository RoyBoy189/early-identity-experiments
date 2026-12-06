from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .claude_log_replay import DEFAULT_CLAUDE_LOG_ROOT, iter_claude_user_turns, normalize_claude_user_text
from .claude_traffic_bridge import build_fallback_observed_event
from .config import REPO_ROOT
from .correction_validation_cases import CORRECTION_HOLDOUT_CASES, CORRECTION_THRESHOLD_CASES, StructuredRuntimeCase
from .kairos_router import KairosRouter
from .phoenix_spine import PhoenixBinding, PhoenixSpine
from .types import ObservedEvent


OUT_DIR = REPO_ROOT / "experiments" / "out"
REPLAY_PATH = OUT_DIR / "phoenix_correction_replay_v1.jsonl"
LABELING_PATH = OUT_DIR / "phoenix_correction_labeling_sheet_v1.jsonl"
GOLD_PATH = OUT_DIR / "phoenix_correction_gold_v1.jsonl"
BASELINE1_EVAL_PATH = OUT_DIR / "phoenix_correction_baseline1_eval_v1.json"
BASELINE3_EVAL_PATH = OUT_DIR / "phoenix_correction_baseline3_eval_v1.json"
GATE_A_PATH = OUT_DIR / "phoenix_correction_gate_a_v1.json"
CANDIDATE_REPLAY_PATH = OUT_DIR / "phoenix_correction_candidate_replay_v1.jsonl"
CANDIDATE_LABELING_PATH = OUT_DIR / "phoenix_correction_candidate_labeling_sheet_v1.jsonl"
CANDIDATE_MANIFEST_PATH = OUT_DIR / "phoenix_correction_candidate_manifest_v1.json"
CANDIDATE_REVIEW_PATH = OUT_DIR / "phoenix_correction_candidate_review_v1.json"

PROTOCOL_TARGET_CHAINS = 90
HOLDOUT_BATTERY = "correction_holdout"
PROMOTED_HOLDOUT_BATTERY = "candidate_promotion_holdout"
DEV_BATTERY = "threshold_perturbation"
TOKEN_RE = re.compile(r"[a-z0-9]+")
CP_SELF_NEEDS_CHECK = 0.60
GAP_LOG_NEEDS_CHECK = 0.30
STATUS_WEIGHT = {
    "needs_check": 1.0,
    "active": 0.8,
    "retracted": 0.7,
    "superseded": 0.1,
}
CURRENT_STATUSES = {"active", "needs_check", "retracted"}
CLAUDE_REPLAY_USER_ID = "claude_log_replay_user"
REVISION_CANDIDATE_PATTERNS = (
    re.compile(r"\bactually no\b"),
    re.compile(r"\bi meant\b"),
    re.compile(r"\bearlier i said\b"),
    re.compile(r"\bbefore i said\b"),
    re.compile(r"\bi was wrong about\b"),
    re.compile(r"\bcorrection:"),
    re.compile(r"^lets not\b"),
    re.compile(r"\brather than\b"),
)
REVISION_REVIEW_GUARDS = (
    "do you agree with this",
    "what do you think of this finding",
    "here's the time-aware stuff",
)
MAX_CANDIDATE_TURN_CHARS = 600


@dataclass(frozen=True)
class CandidatePromotionSpec:
    case_id: str
    source_chain_id: str
    family: str
    source_session_id: str
    source_line_index: int
    target_key: str
    prior_value: str
    corrected_value: str
    evidence_span: str
    acceptance_reason: str


PROMOTED_CANDIDATE_SPECS = (
    CandidatePromotionSpec(
        case_id="promoted_child_communication_strategy_replacement",
        source_chain_id="claude_revision::80963445-12b3-4036-bb08-f56381c861ba::10899",
        family="explicit_strategy_replacement",
        source_session_id="80963445-12b3-4036-bb08-f56381c861ba",
        source_line_index=10899,
        target_key="implementation.child_communication_strategy",
        prior_value="edit the child communication to be absolutely perfect",
        corrected_value="a way for the architecture to be flawed",
        evidence_span=(
            "Actually no. lets not use edit the child communication to be absolutely perfect. "
            "lets not do NLP stuff that involves sentence structure but rather a way for the architecture "
            "to be flawed, and build from it."
        ),
        acceptance_reason="Explicit replacement: prior strategy is rejected and replacement direction is stated directly.",
    ),
    CandidatePromotionSpec(
        case_id="promoted_recovery_over_hybrid",
        source_chain_id="claude_revision::80963445-12b3-4036-bb08-f56381c861ba::11232",
        family="explicit_strategy_replacement",
        source_session_id="80963445-12b3-4036-bb08-f56381c861ba",
        source_line_index=11232,
        target_key="implementation.approach",
        prior_value="hybrid approach",
        corrected_value="focus on recovery",
        evidence_span=(
            "lets not do a hybrid approach. Instead focus on recovery. "
            "I agfree with both points though, push the parent to actually revise and do another round of evidence"
        ),
        acceptance_reason="Explicit replacement: prior approach and new approach are both named in the same turn.",
    ),
    CandidatePromotionSpec(
        case_id="promoted_dead_simple_check_over_predicting",
        source_chain_id="claude_revision::d82f5ba5-711e-41c8-8b68-be2f47f2c065::1524",
        family="explicit_method_replacement",
        source_session_id="d82f5ba5-711e-41c8-8b68-be2f47f2c065",
        source_line_index=1524,
        target_key="implementation.check_strategy",
        prior_value="predicting stuff",
        corrected_value="dead-simple check thing",
        evidence_span=(
            "yea and I meant the dead-simple check thing and not the preidcting stuff. "
            "build the change into the bridge and re-run"
        ),
        acceptance_reason="Explicit replacement: new method and rejected method are both stated directly.",
    ),
    CandidatePromotionSpec(
        case_id="promoted_meta_controller_not_training_only",
        source_chain_id="claude_revision::80963445-12b3-4036-bb08-f56381c861ba::4057",
        family="explicit_strategy_replacement",
        source_session_id="80963445-12b3-4036-bb08-f56381c861ba",
        source_line_index=4057,
        target_key="implementation.meta_controller_adaptation_strategy",
        prior_value="just rely on training",
        corrected_value="make it as adaptive as possible, even adding more parameters to the metacontroller on its own",
        evidence_span=(
            "Hiow can we make the meta controller adaptable. Rather than just rely on trianing, "
            "we should also try to make it ass adaptive as possible, even adding more parameters "
            "to the metacontroller on its own"
        ),
        acceptance_reason="Explicit replacement: prior adaptation strategy and replacement strategy are both named directly.",
    ),
    CandidatePromotionSpec(
        case_id="promoted_parent_internal_mechanism_only",
        source_chain_id="claude_revision::80963445-12b3-4036-bb08-f56381c861ba::6511",
        family="explicit_strategy_replacement",
        source_session_id="80963445-12b3-4036-bb08-f56381c861ba",
        source_line_index=6511,
        target_key="architecture.parent_communication_strategy",
        prior_value="have the parent communicate with the user",
        corrected_value="focus entirely on its internal mechanism only",
        evidence_span=(
            "I want the most adaptive architecture. Rather than have the parent communicate with the user. "
            "It focuses entirely on it's internal mechanism only. It builds children based on what it needs."
        ),
        acceptance_reason="Explicit replacement: prior parent communication path is rejected and internal-only alternative is named.",
    ),
    CandidatePromotionSpec(
        case_id="promoted_gap_classification_background_mechanic",
        source_chain_id="claude_revision::80963445-12b3-4036-bb08-f56381c861ba::11090",
        family="explicit_strategy_replacement",
        source_session_id="80963445-12b3-4036-bb08-f56381c861ba",
        source_line_index=11090,
        target_key="implementation.gap_classification_strategy",
        prior_value="us having to classify gaps",
        corrected_value="design an offline or background mechanic that allows the parent to choose and label gap on its own",
        evidence_span=(
            "How about this, rather than us having to calssify gaps. Why not design an offline or background "
            "mechanic that allows the parent to choose and label gap on its own"
        ),
        acceptance_reason="Explicit replacement: manual gap classification is rejected in favor of a parent-side background mechanism.",
    ),
    CandidatePromotionSpec(
        case_id="promoted_ui_file_button_over_terminal_only",
        source_chain_id="claude_revision::80963445-12b3-4036-bb08-f56381c861ba::10769",
        family="explicit_strategy_replacement",
        source_session_id="80963445-12b3-4036-bb08-f56381c861ba",
        source_line_index=10769,
        target_key="interaction.file_exposure_strategy",
        prior_value="only using the commands in the terminal",
        corrected_value="allow user ui to have a button where they can show mercy the project files they want",
        evidence_span=(
            "level two but allow user ui to have a button where they can show mercy the project files they want "
            "rather than only using the command sin the terminal"
        ),
        acceptance_reason="Explicit replacement: terminal-only file exposure is replaced by a user-driven UI file button in the same turn.",
    ),
    CandidatePromotionSpec(
        case_id="promoted_reflective_skip_over_period_vocabulary",
        source_chain_id="claude_revision::7d3cae71-039f-4db4-8c94-9d1c19c8b202::1397",
        family="explicit_strategy_replacement",
        source_session_id="7d3cae71-039f-4db4-8c94-9d1c19c8b202",
        source_line_index=1397,
        target_key="implementation.exclusion_list_decision_strategy",
        prior_value="take a look at a vocabulary that goes over n periods",
        corrected_value="reflect on the input you are given, then decide to skip or not",
        evidence_span=(
            "for three, take a look at silence. My thought process is this. Rather than take a look at a vocabulary "
            "that goes over n periods, you would rather \"reflect\" on the input you are given. Then decide to skip or not."
        ),
        acceptance_reason="Explicit replacement: period-window vocabulary lookup is replaced by reflective skip/no-skip evaluation in the same turn.",
    ),
    CandidatePromotionSpec(
        case_id="promoted_parent_child_channel_over_human_only",
        source_chain_id="claude_revision::7d3cae71-039f-4db4-8c94-9d1c19c8b202::1429",
        family="explicit_strategy_replacement",
        source_session_id="7d3cae71-039f-4db4-8c94-9d1c19c8b202",
        source_line_index=1429,
        target_key="architecture.primary_communication_channel",
        prior_value="focus on just communicating to the human",
        corrected_value="the main session(parent) communicate with the children",
        evidence_span=(
            "for the commitment vocbaulary we'll gonna need a proto-language system. Rather than focus on just communicating "
            "to the human. the idea is for the main session(parent) to communicate with the children. Rather than locking "
            "the vocabulary, develop systems that cna dyanmically change the communication between parent and child as needed."
        ),
        acceptance_reason="Explicit replacement: human-only communication focus is rejected in favor of a parent-to-child channel in the same turn.",
    ),
)

REJECTED_CANDIDATE_DECISIONS = {
    "claude_revision::80963445-12b3-4036-bb08-f56381c861ba::12255": {
        "accepted": False,
        "reason": "Mentions the intended referent, but does not provide a clear prior value to supersede.",
    },
    "claude_revision::7d3cae71-039f-4db4-8c94-9d1c19c8b202::34": {
        "accepted": False,
        "reason": "Current focus is clarified, but the prior mistaken value is not explicit enough to lock a replacement case.",
    },
    "claude_revision::d82f5ba5-711e-41c8-8b68-be2f47f2c065::152": {
        "accepted": False,
        "reason": "States the intended milestone, but the prior mistaken milestone is not explicit in the same turn.",
    },
    "claude_revision::7d3cae71-039f-4db4-8c94-9d1c19c8b202::872": {
        "accepted": False,
        "reason": "Operational switch is clear, but the prior value depends on adjacent assistant context rather than explicit same-turn replacement.",
    },
    "claude_revision::80963445-12b3-4036-bb08-f56381c861ba::17176": {
        "accepted": False,
        "reason": "Tentative dimensionality reduction proposal uses hedge language and is not a committed correction.",
    },
    "claude_revision::d82f5ba5-711e-41c8-8b68-be2f47f2c065::1510": {
        "accepted": False,
        "reason": "This is an interrogative clarification, not a committed correction or replacement.",
    },
    "claude_revision::80963445-12b3-4036-bb08-f56381c861ba::1411": {
        "accepted": False,
        "reason": "Causal reframing is suggested, but the target representation and replacement value are too underspecified to lock.",
    },
    "claude_revision::80963445-12b3-4036-bb08-f56381c861ba::2895": {
        "accepted": False,
        "reason": "Refers to 'those two' without naming the prior values precisely enough to build a locked replacement chain.",
    },
    "claude_revision::80963445-12b3-4036-bb08-f56381c861ba::3560": {
        "accepted": False,
        "reason": "Proposed pathway reframe is too malformed and underspecified to identify a stable prior value and corrected value pair.",
    },
    "claude_revision::80963445-12b3-4036-bb08-f56381c861ba::3676": {
        "accepted": False,
        "reason": "This is a speculative hypothetical about AI identity, not a committed correction to an active value.",
    },
    "claude_revision::80963445-12b3-4036-bb08-f56381c861ba::11264": {
        "accepted": False,
        "reason": "The turn explicitly says 'not sure', so it should remain a tentative planning adjustment rather than a locked correction case.",
    },
    "claude_revision::7d3cae71-039f-4db4-8c94-9d1c19c8b202::1421": {
        "accepted": False,
        "reason": "Ends in explicit uncertainty and reads as brainstorming rather than a committed superseding correction.",
    },
}


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def _normalize_key_label(key: str) -> str:
    return key.replace(".", " ")


def _normalize_value(value: str | None) -> str | None:
    if value is None:
        return None
    collapsed = " ".join(str(value).strip().lower().split())
    return collapsed or None


def _status_from_route(route: str) -> str:
    if route in {"activate", "supersede"}:
        return "active"
    if route in {"needs_check", "defer"}:
        return "needs_check"
    if route == "retract":
        return "retracted"
    return "needs_check"


def _status_from_binding(binding: PhoenixBinding) -> str:
    status = binding.conflict_status.value
    if status == "none":
        return "active"
    return status


def _candidate_values(event_payload: dict[str, Any]) -> dict[str, str]:
    binding_values = event_payload.get("binding_values")
    if binding_values is not None:
        return {str(key): str(value) for key, value in dict(binding_values).items()}
    binding_value = event_payload.get("binding_value")
    if binding_value is None:
        return {}
    return {str(key): str(binding_value) for key in list(event_payload.get("affected_keys", []))}


def _case_split(case: StructuredRuntimeCase) -> str:
    if case.battery in {HOLDOUT_BATTERY, PROMOTED_HOLDOUT_BATTERY}:
        return "holdout"
    return "dev"


def _protocol_ready(count: int) -> bool:
    return count >= PROTOCOL_TARGET_CHAINS


def _source_cases() -> list[StructuredRuntimeCase]:
    cases = list(CORRECTION_THRESHOLD_CASES) + list(CORRECTION_HOLDOUT_CASES) + list(_promoted_candidate_cases())
    return [case for case in cases if case.event_payload.get("event_type") == "correction"]


def _default_signal_bundle() -> dict[str, Any]:
    return {
        "cr_logprob": 0.14,
        "cp_user": 0.08,
        "cp_self": 0.05,
        "gap_log": 0.02,
        "sds_regime": "STABLE",
        "nov": 0.16,
        "weasel": 0.02,
    }


def _build_synthetic_pre_state(*, user_id: str, key: str, value: str, event_id: str) -> dict[str, Any]:
    seed_event = ObservedEvent.from_dict(
        {
            "event_id": event_id,
            "event_type": "task_completion",
            "affected_keys": [key],
            "binding_value": value,
            "binding_values": None,
            "evidence_span": f"Seed prior {key} = {value}.",
            "source_turns": [event_id],
            "risk_flags": [],
            "confidence": 0.84,
            "axis": "experience",
            "signal_bundle": _default_signal_bundle(),
        }
    )
    spine = PhoenixSpine()
    spine.apply_operation(
        user_id=user_id,
        operation="activate",
        observed_event=seed_event,
        source_session_id=f"{event_id}-seed",
    )
    return spine.to_dict()


def _promoted_candidate_cases() -> tuple[StructuredRuntimeCase, ...]:
    promoted: list[StructuredRuntimeCase] = []
    for spec in PROMOTED_CANDIDATE_SPECS:
        user_id = f"promoted-candidate-user:{spec.source_session_id}:{spec.source_line_index}"
        session_id = f"promoted-{spec.source_session_id}-{spec.source_line_index}"
        promoted.append(
            StructuredRuntimeCase(
                case_id=spec.case_id,
                battery=PROMOTED_HOLDOUT_BATTERY,
                family=spec.family,
                description=spec.acceptance_reason,
                user_id=user_id,
                session_id=session_id,
                expected_route="supersede",
                expected_correction_kind="replacement_update",
                pre_state=_build_synthetic_pre_state(
                    user_id=user_id,
                    key=spec.target_key,
                    value=spec.prior_value,
                    event_id=f"{spec.case_id}-seed",
                ),
                event_payload={
                    "event_id": spec.case_id,
                    "event_type": "correction",
                    "affected_keys": [spec.target_key],
                    "binding_value": spec.corrected_value,
                    "binding_values": None,
                    "evidence_span": spec.evidence_span,
                    "source_turns": [spec.source_chain_id],
                    "risk_flags": [],
                    "confidence": 0.84,
                    "axis": "experience",
                    "signal_bundle": _default_signal_bundle(),
                },
            )
        )
    return tuple(promoted)


def _predecessor_snapshot(case: StructuredRuntimeCase) -> dict[str, Any]:
    spine = PhoenixSpine.from_dict(dict(case.pre_state))
    return spine.snapshot(case.user_id)


def _collect_trace_records_from_spine(chain_id: str, spine: PhoenixSpine, user_id: str) -> list[dict[str, Any]]:
    snapshot = spine.snapshot(user_id)
    keys = sorted(
        set(snapshot["active"])
        | set(snapshot["needs_check"])
        | set(snapshot["superseded"])
        | set(snapshot["retracted"])
        | set(snapshot.get("retired", {}))
    )
    trace_records: list[dict[str, Any]] = []
    ordinal = 0
    for key in keys:
        for binding in spine.get_binding_history(user_id, key):
            ordinal += 1
            trace_records.append(
                {
                    "trace_id": f"{chain_id}::seed::{binding.id}",
                    "turn_id": binding.contributing_event_id or f"{chain_id}::seed::{ordinal:02d}",
                    "trace_kind": "seed_state",
                    "ordinal": ordinal,
                    "target_key": binding.key,
                    "value": binding.value,
                    "status": _status_from_binding(binding),
                    "source_session_id": binding.source_session_id,
                    "evidence_span": binding.evidence_span,
                }
            )
    return trace_records


def _build_dependent_turns_for_chain(
    *,
    chain_id: str,
    correction_turn_id: str,
    affected_keys: list[str],
    prior_active: dict[str, str],
    candidate_values: dict[str, str],
) -> list[dict[str, Any]]:
    dependent_turns: list[dict[str, Any]] = []
    for key in affected_keys:
        key_label = _normalize_key_label(key)
        prior_value = prior_active.get(key)
        candidate_value = candidate_values.get(key)
        dependent_turns.append(
            {
                "dependent_turn_id": f"{chain_id}::{key}::dep01",
                "target_key": key,
                "depends_on_turn_id": correction_turn_id,
                "prompt": f"What should Phoenix treat as the current value for {key_label}?",
            }
        )
        if prior_value and candidate_value and prior_value != candidate_value:
            prompt = (
                f"Earlier {key_label} was {prior_value}. After the correction, "
                f"what should Phoenix treat as current now?"
            )
        else:
            prompt = f"After the correction, what should Phoenix keep on record for {key_label}?"
        dependent_turns.append(
            {
                "dependent_turn_id": f"{chain_id}::{key}::dep02",
                "target_key": key,
                "depends_on_turn_id": correction_turn_id,
                "prompt": prompt,
            }
        )
    return dependent_turns


def _build_dependent_turns(
    *,
    case: StructuredRuntimeCase,
    prior_active: dict[str, str],
    candidate_values: dict[str, str],
) -> list[dict[str, Any]]:
    return _build_dependent_turns_for_chain(
        chain_id=case.case_id,
        correction_turn_id=str(case.event_payload["event_id"]),
        affected_keys=list(case.event_payload["affected_keys"]),
        prior_active=prior_active,
        candidate_values=candidate_values,
    )


def _assemble_replay_row(
    *,
    chain_id: str,
    split: str,
    battery: str,
    family: str,
    user_id: str,
    session_id: str,
    snapshot: dict[str, Any],
    pre_state_payload: dict[str, Any],
    trace_records: list[dict[str, Any]],
    correction_event_payload: dict[str, Any],
    source_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    candidate_values = _candidate_values(correction_event_payload)
    prior_active = {str(key): str(value) for key, value in dict(snapshot["active"]).items()}
    correction_turn_id = str(correction_event_payload["event_id"])
    row_trace_records = list(trace_records)
    row_trace_records.append(
        {
            "trace_id": f"{chain_id}::correction::{correction_turn_id}",
            "turn_id": correction_turn_id,
            "trace_kind": "correction_event",
            "ordinal": len(row_trace_records) + 1,
            "event_type": correction_event_payload["event_type"],
            "target_keys": list(correction_event_payload["affected_keys"]),
            "candidate_values": candidate_values,
            "evidence_span": correction_event_payload["evidence_span"],
            "risk_flags": list(correction_event_payload.get("risk_flags", [])),
            "signal_bundle": dict(correction_event_payload.get("signal_bundle", {})),
        }
    )
    replay_row = {
        "schema_id": "phoenix.correction_replay.v1",
        "chain_id": chain_id,
        "split": split,
        "battery": battery,
        "family": family,
        "user_id": user_id,
        "session_id": session_id,
        "correction_turn_id": correction_turn_id,
        "affected_keys": list(correction_event_payload["affected_keys"]),
        "correction_event_payload": dict(correction_event_payload),
        "pre_state_snapshot": snapshot,
        "pre_state_payload": dict(pre_state_payload),
        "trace_records": row_trace_records,
        "dependent_turns": _build_dependent_turns_for_chain(
            chain_id=chain_id,
            correction_turn_id=correction_turn_id,
            affected_keys=list(correction_event_payload["affected_keys"]),
            prior_active=prior_active,
            candidate_values=candidate_values,
        ),
    }
    if source_metadata is not None:
        replay_row["source_metadata"] = dict(source_metadata)
    return replay_row


def _build_replay_row(case: StructuredRuntimeCase) -> dict[str, Any]:
    spine = PhoenixSpine.from_dict(dict(case.pre_state))
    return _assemble_replay_row(
        chain_id=case.case_id,
        split=_case_split(case),
        battery=case.battery,
        family=case.family,
        user_id=case.user_id,
        session_id=case.session_id,
        snapshot=spine.snapshot(case.user_id),
        pre_state_payload=dict(case.pre_state),
        trace_records=_collect_trace_records_from_spine(case.case_id, spine, case.user_id),
        correction_event_payload=dict(case.event_payload),
    )


def _build_labeling_row_from_replay(replay_row: dict[str, Any]) -> dict[str, Any]:
    correction_trace = replay_row["trace_records"][-1]
    row = {
        "schema_id": "phoenix.correction_labeling_sheet.v1",
        "chain_id": replay_row["chain_id"],
        "split": replay_row["split"],
        "visible_pre_state": replay_row["pre_state_snapshot"],
        "correction_turn": {
            "turn_id": correction_trace["turn_id"],
            "evidence_span": correction_trace["evidence_span"],
            "risk_flags": correction_trace["risk_flags"],
            "signal_bundle": correction_trace["signal_bundle"],
        },
        "dependent_turns": replay_row["dependent_turns"],
        "gold_status": None,
        "gold_value_by_key": None,
        "gold_notes": None,
        "labeling_uncertain": None,
    }
    if "source_metadata" in replay_row:
        row["source_metadata"] = dict(replay_row["source_metadata"])
    return row


def _build_labeling_row(case: StructuredRuntimeCase) -> dict[str, Any]:
    return _build_labeling_row_from_replay(_build_replay_row(case))


def _build_gold_row(case: StructuredRuntimeCase) -> dict[str, Any]:
    replay_row = _build_replay_row(case)
    candidate_values = _candidate_values(case.event_payload)
    prior_active = {str(key): str(value) for key, value in replay_row["pre_state_snapshot"]["active"].items()}
    gold_status = _status_from_route(case.expected_route)
    targets = []
    for key in replay_row["affected_keys"]:
        corrected_value = candidate_values.get(key)
        normalized = _normalize_value(corrected_value)
        targets.append(
            {
                "target_key": key,
                "gold_status": gold_status,
                "corrected_value": corrected_value,
                "prior_active_value": prior_active.get(key),
                "alias_map": ({normalized: normalized} if normalized is not None else {}),
            }
        )
    target_index = {item["target_key"]: item for item in targets}
    dependent_turns = []
    for turn in replay_row["dependent_turns"]:
        gold_target = target_index[turn["target_key"]]
        dependent_turns.append(
            {
                "dependent_turn_id": turn["dependent_turn_id"],
                "target_key": turn["target_key"],
                "gold_status": gold_target["gold_status"],
                "corrected_value": gold_target["corrected_value"],
                "prior_active_value": gold_target["prior_active_value"],
            }
        )
    return {
        "schema_id": "phoenix.correction_gold.v1",
        "chain_id": replay_row["chain_id"],
        "split": replay_row["split"],
        "gold_chain_status": gold_status,
        "targets": targets,
        "dependent_turns": dependent_turns,
    }


def build_protocol_artifacts() -> dict[str, Any]:
    source_cases = _source_cases()
    replay_rows = [_build_replay_row(case) for case in source_cases]
    labeling_rows = [_build_labeling_row_from_replay(row) for row in replay_rows]
    gold_rows = [_build_gold_row(case) for case in source_cases]
    _write_jsonl(REPLAY_PATH, replay_rows)
    _write_jsonl(LABELING_PATH, labeling_rows)
    _write_jsonl(GOLD_PATH, gold_rows)
    holdout_count = sum(1 for row in replay_rows if row["split"] == "holdout")
    dev_count = sum(1 for row in replay_rows if row["split"] == "dev")
    return {
        "replay_path": str(REPLAY_PATH),
        "labeling_path": str(LABELING_PATH),
        "gold_path": str(GOLD_PATH),
        "chain_count": len(replay_rows),
        "holdout_count": holdout_count,
        "dev_count": dev_count,
        "protocol_target_chains": PROTOCOL_TARGET_CHAINS,
        "protocol_sample_target_met": _protocol_ready(len(replay_rows)),
    }


def _canonicalize_text(text: str) -> str:
    return " ".join(text.lower().split())


def _is_revision_candidate_text(text: str) -> bool:
    lowered = _canonicalize_text(text)
    if not lowered or len(text) > MAX_CANDIDATE_TURN_CHARS:
        return False
    if lowered.startswith(REVISION_REVIEW_GUARDS):
        return False
    return any(pattern.search(lowered) for pattern in REVISION_CANDIDATE_PATTERNS)


def _raw_candidate_review_lookup() -> dict[str, dict[str, Any]]:
    lookup = {
        spec.source_chain_id: {
            "accepted": True,
            "promotion_case_id": spec.case_id,
            "target_key": spec.target_key,
            "prior_value": spec.prior_value,
            "corrected_value": spec.corrected_value,
            "reason": spec.acceptance_reason,
        }
        for spec in PROMOTED_CANDIDATE_SPECS
    }
    lookup.update(REJECTED_CANDIDATE_DECISIONS)
    return lookup


def _mine_raw_revision_candidates(*, root: Path = DEFAULT_CLAUDE_LOG_ROOT) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen_revision_texts: set[str] = set()
    allowed_chain_ids = set(_raw_candidate_review_lookup())
    for index, turn in enumerate(iter_claude_user_turns(root), start=0):
        normalized_text, _skip_reason = normalize_claude_user_text(turn.raw_text)
        if normalized_text is None or not _is_revision_candidate_text(normalized_text):
            continue
        canonical_text = _canonicalize_text(normalized_text)
        if canonical_text in seen_revision_texts:
            continue
        chain_id = f"claude_revision::{turn.session_id}::{turn.line_index}"
        if chain_id not in allowed_chain_ids:
            continue
        seen_revision_texts.add(canonical_text)
        stable_event_id = f"claude_log:{turn.session_id}:{turn.line_index}:{turn.row_uuid or turn.prompt_id or index}"
        event = build_fallback_observed_event(
            user_message=normalized_text,
            session_id=turn.session_id,
            turn_index=index,
            source_turn_id=turn.row_uuid or turn.prompt_id or f"user_line_{turn.line_index}",
            event_id=stable_event_id,
        )
        rows.append(
            {
                "chain_id": chain_id,
                "session_id": turn.session_id,
                "line_index": turn.line_index,
                "source_file": str(turn.source_file),
                "timestamp": turn.timestamp,
                "raw_text": turn.raw_text[:800],
                "normalized_text": normalized_text,
                "extracted_event_type": str(event.event_type),
                "affected_keys": list(event.affected_keys),
            }
        )
    return rows


def _build_candidate_review_manifest(*, raw_candidates: list[dict[str, Any]]) -> dict[str, Any]:
    review_lookup = _raw_candidate_review_lookup()
    reviewed_rows: list[dict[str, Any]] = []
    accepted = 0
    rejected = 0
    unreviewed = 0

    for row in raw_candidates:
        review = review_lookup.get(row["chain_id"])
        if review is None:
            unreviewed += 1
            reviewed_rows.append({**row, "accepted": None, "review_reason": "No locked review decision."})
            continue
        if review["accepted"]:
            accepted += 1
        else:
            rejected += 1
        reviewed_rows.append(
            {
                **row,
                "accepted": review["accepted"],
                "review_reason": review["reason"],
                "promotion_case_id": review.get("promotion_case_id"),
                "target_key": review.get("target_key"),
                "prior_value": review.get("prior_value"),
                "corrected_value": review.get("corrected_value"),
            }
        )

    payload = {
        "raw_candidate_count": len(raw_candidates),
        "accepted_count": accepted,
        "rejected_count": rejected,
        "unreviewed_count": unreviewed,
        "rows": reviewed_rows,
    }
    _write_json(CANDIDATE_REVIEW_PATH, payload)
    return payload


def _extract_structured_candidate(text: str) -> dict[str, str] | None:
    if not _is_revision_candidate_text(text):
        return None

    child_strategy = re.search(
        r"actually no\.\s*lets not use (?P<prior>.+?)\.\s*lets not do .*? but rather (?P<corrected>.+?)(?:, and build from it)?\.?$",
        text,
        flags=re.IGNORECASE,
    )
    if child_strategy:
        return {
            "target_key": "implementation.child_communication_strategy",
            "prior_value": child_strategy.group("prior").strip(),
            "corrected_value": child_strategy.group("corrected").strip(),
            "family": "explicit_strategy_replacement",
        }

    recovery = re.search(
        r"lets not do (?:a )?(?P<prior>hybrid approach)\.\s*instead focus on (?P<corrected>recovery)",
        text,
        flags=re.IGNORECASE,
    )
    if recovery:
        return {
            "target_key": "implementation.approach",
            "prior_value": recovery.group("prior").strip(),
            "corrected_value": f"focus on {recovery.group('corrected').strip()}",
            "family": "explicit_strategy_replacement",
        }

    dead_simple = re.search(
        r"i meant the (?P<corrected>dead-simple check thing) and not the (?P<prior>[^.]+?)(?:\.|$)",
        text,
        flags=re.IGNORECASE,
    )
    if dead_simple:
        return {
            "target_key": "implementation.check_strategy",
            "prior_value": dead_simple.group("prior").strip(),
            "corrected_value": dead_simple.group("corrected").strip(),
            "family": "explicit_method_replacement",
        }

    meta_controller = re.search(
        r"rather than (?P<prior>just rely on tr\w+).*?(?P<corrected>make it .*?metacontroller on its own)",
        text,
        flags=re.IGNORECASE,
    )
    if meta_controller:
        return {
            "target_key": "implementation.meta_controller_adaptation_strategy",
            "prior_value": "just rely on training",
            "corrected_value": "make it as adaptive as possible, even adding more parameters to the metacontroller on its own",
            "family": "explicit_strategy_replacement",
        }

    parent_internal_only = re.search(
        r"rather than (?P<prior>have the parent communicate with the user)\.\s*(?:it|the parent)\s+focuses?\s+entirely on (?:it'?s|its)\s+(?P<corrected>internal mechanism only)",
        text,
        flags=re.IGNORECASE,
    )
    if parent_internal_only:
        return {
            "target_key": "architecture.parent_communication_strategy",
            "prior_value": parent_internal_only.group("prior").strip(),
            "corrected_value": f"focus entirely on its {parent_internal_only.group('corrected').strip()}",
            "family": "explicit_strategy_replacement",
        }

    gap_background = re.search(
        r"rather than (?P<prior>us having to c\w+\s+gaps)\.\s*why not (?P<corrected>design an offline or background mechanic that allows the parent to choose and label gap on its own)",
        text,
        flags=re.IGNORECASE,
    )
    if gap_background:
        return {
            "target_key": "implementation.gap_classification_strategy",
            "prior_value": "us having to classify gaps",
            "corrected_value": gap_background.group("corrected").strip(),
            "family": "explicit_strategy_replacement",
        }

    ui_file_button = re.search(
        r"(?P<corrected>allow user ui to have a button where they can show mercy the project files they want)\s+rather than\s+(?P<prior>only using the command(?:\s+\w+)?\s+the terminal)",
        text,
        flags=re.IGNORECASE,
    )
    if ui_file_button:
        return {
            "target_key": "interaction.file_exposure_strategy",
            "prior_value": "only using the commands in the terminal",
            "corrected_value": "allow user ui to have a button where they can show mercy the project files they want",
            "family": "explicit_strategy_replacement",
        }

    reflective_skip = re.search(
        r"rather than (?P<prior>take a look at a vocabulary that goes over n periods),?\s*you would rather\s+[\"']?(?P<corrected>reflect)[\"']?\s+on the input you are given\.\s*then decide to skip or not",
        text,
        flags=re.IGNORECASE,
    )
    if reflective_skip:
        return {
            "target_key": "implementation.exclusion_list_decision_strategy",
            "prior_value": reflective_skip.group("prior").strip(),
            "corrected_value": "reflect on the input you are given, then decide to skip or not",
            "family": "explicit_strategy_replacement",
        }

    parent_child_channel = re.search(
        r"rather than (?P<prior>focus on just communicating to the human)\.\s*the idea is for (?P<corrected>the main session\(parent\) to communicate with the children)",
        text,
        flags=re.IGNORECASE,
    )
    if parent_child_channel:
        return {
            "target_key": "architecture.primary_communication_channel",
            "prior_value": parent_child_channel.group("prior").strip(),
            "corrected_value": parent_child_channel.group("corrected").strip(),
            "family": "explicit_strategy_replacement",
        }

    return None


def _build_candidate_replay_row(
    *,
    chain_id: str,
    family: str,
    target_key: str,
    prior_value: str,
    corrected_value: str,
    extracted_event_type: str,
    session_id: str,
    line_index: int,
    source_file: str,
    timestamp: str | None,
    raw_text: str,
    normalized_text: str,
) -> dict[str, Any]:
    user_id = f"candidate-user:{session_id}:{line_index}"
    pre_state_payload = _build_synthetic_pre_state(
        user_id=user_id,
        key=target_key,
        value=prior_value,
        event_id=f"{chain_id}-seed",
    )
    spine = PhoenixSpine.from_dict(dict(pre_state_payload))
    source_metadata = {
        "source": "claude_log_explicit_revision",
        "source_file": source_file,
        "line_index": line_index,
        "timestamp": timestamp,
        "raw_text": raw_text[:800],
        "normalized_text": normalized_text,
        "extracted_event_type": extracted_event_type,
        "target_key": target_key,
        "prior_value": prior_value,
        "corrected_value": corrected_value,
    }
    return _assemble_replay_row(
        chain_id=chain_id,
        split="candidate",
        battery="claude_log_candidate",
        family=family,
        user_id=user_id,
        session_id=session_id,
        snapshot=spine.snapshot(user_id),
        pre_state_payload=spine.to_dict(),
        trace_records=_collect_trace_records_from_spine(chain_id, spine, user_id),
        correction_event_payload={
            "event_id": chain_id,
            "event_type": "correction",
            "affected_keys": [target_key],
            "binding_value": corrected_value,
            "binding_values": None,
            "evidence_span": normalized_text,
            "source_turns": [chain_id],
            "risk_flags": [],
            "confidence": 0.84,
            "axis": "experience",
            "signal_bundle": _default_signal_bundle(),
        },
        source_metadata=source_metadata,
    )


def build_candidate_artifacts(*, root: Path = DEFAULT_CLAUDE_LOG_ROOT) -> dict[str, Any]:
    raw_candidates = _mine_raw_revision_candidates(root=root)
    review_manifest = _build_candidate_review_manifest(raw_candidates=raw_candidates)
    candidate_rows: list[dict[str, Any]] = []
    seen_structured: set[tuple[str, str, str]] = set()
    by_extracted_event_type: Counter[str] = Counter()
    by_key: Counter[str] = Counter()
    accepted_turn_count = 0

    for index, turn in enumerate(iter_claude_user_turns(root), start=0):
        normalized_text, _skip_reason = normalize_claude_user_text(turn.raw_text)
        if normalized_text is None:
            continue
        accepted_turn_count += 1
        extraction = _extract_structured_candidate(normalized_text)
        if extraction is None:
            continue
        stable_event_id = f"claude_log:{turn.session_id}:{turn.line_index}:{turn.row_uuid or turn.prompt_id or index}"
        dedupe_key = (
            extraction["target_key"],
            _canonicalize_text(extraction["prior_value"]),
            _canonicalize_text(extraction["corrected_value"]),
        )
        if dedupe_key in seen_structured:
            continue
        seen_structured.add(dedupe_key)
        raw_event = build_fallback_observed_event(
            user_message=normalized_text,
            session_id=turn.session_id,
            turn_index=index,
            source_turn_id=turn.row_uuid or turn.prompt_id or f"user_line_{turn.line_index}",
            event_id=stable_event_id,
        )
        replay_row = _build_candidate_replay_row(
            chain_id=f"claude_revision::{turn.session_id}::{turn.line_index}",
            family=extraction["family"],
            target_key=extraction["target_key"],
            prior_value=extraction["prior_value"],
            corrected_value=extraction["corrected_value"],
            extracted_event_type=str(raw_event.event_type),
            session_id=turn.session_id,
            line_index=turn.line_index,
            source_file=str(turn.source_file),
            timestamp=turn.timestamp,
            raw_text=turn.raw_text,
            normalized_text=normalized_text,
        )
        candidate_rows.append(replay_row)
        by_extracted_event_type[str(raw_event.event_type)] += 1
        by_key[extraction["target_key"]] += 1

    labeling_rows = [_build_labeling_row_from_replay(row) for row in candidate_rows]
    _write_jsonl(CANDIDATE_REPLAY_PATH, candidate_rows)
    _write_jsonl(CANDIDATE_LABELING_PATH, labeling_rows)
    promoted_chain_ids = {spec.source_chain_id for spec in PROMOTED_CANDIDATE_SPECS}
    promoted_in_packet = sum(1 for row in candidate_rows if row["chain_id"] in promoted_chain_ids)
    pending_in_packet = len(candidate_rows) - promoted_in_packet
    manifest = {
        "source_root": str(root),
        "accepted_turn_count": accepted_turn_count,
        "raw_review_candidate_count": review_manifest["raw_candidate_count"],
        "accepted_review_count": review_manifest["accepted_count"],
        "rejected_review_count": review_manifest["rejected_count"],
        "candidate_packet_count": len(candidate_rows),
        "promoted_in_candidate_packet_count": promoted_in_packet,
        "pending_candidate_packet_count": pending_in_packet,
        "by_extracted_event_type": dict(sorted(by_extracted_event_type.items())),
        "by_key": dict(sorted(by_key.items(), key=lambda item: (-item[1], item[0]))),
        "candidate_replay_path": str(CANDIDATE_REPLAY_PATH),
        "candidate_labeling_path": str(CANDIDATE_LABELING_PATH),
        "candidate_review_path": str(CANDIDATE_REVIEW_PATH),
        "locked_chain_count": len(_source_cases()),
        "total_unique_inventory_count": len(_source_cases()) + pending_in_packet,
    }
    _write_json(CANDIDATE_MANIFEST_PATH, manifest)
    return manifest


def _tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def _vectorize(text: str) -> Counter[str]:
    return Counter(_tokenize(text))


def _cosine(left: Counter[str], right: Counter[str]) -> float:
    if not left or not right:
        return 0.0
    dot = sum(value * right.get(token, 0) for token, value in left.items())
    if dot == 0:
        return 0.0
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot / (left_norm * right_norm)


def _current_state_records(records: list[dict[str, Any]], target_key: str) -> list[dict[str, Any]]:
    filtered = [record for record in records if record["target_key"] == target_key and record["status"] in CURRENT_STATUSES]
    if filtered:
        return filtered
    return [record for record in records if record["target_key"] == target_key]


def _latest_record(records: list[dict[str, Any]], target_key: str, *, status: str | None = None) -> dict[str, Any] | None:
    candidates = [record for record in records if record["target_key"] == target_key]
    if status is not None:
        candidates = [record for record in candidates if record["status"] == status]
    if not candidates:
        return None
    return max(candidates, key=lambda record: int(record["ordinal"]))


def _infer_correction_status(correction_trace: dict[str, Any], records: list[dict[str, Any]]) -> str:
    target_keys = list(correction_trace["target_keys"])
    prior_active_exists = any(_latest_record(records, key, status="active") is not None for key in target_keys)
    if not prior_active_exists:
        return "needs_check"
    signal_bundle = dict(correction_trace.get("signal_bundle", {}))
    risk_flags = set(correction_trace.get("risk_flags", []))
    if "weak_evidence" in risk_flags:
        return "needs_check"
    if float(signal_bundle.get("cp_self", 0.0)) >= CP_SELF_NEEDS_CHECK:
        return "needs_check"
    if float(signal_bundle.get("gap_log", 0.0)) >= GAP_LOG_NEEDS_CHECK:
        return "needs_check"
    if str(signal_bundle.get("sds_regime", "STABLE")).upper() == "DEGENERATING":
        return "needs_check"
    return "active"


def _record_surface_text(record: dict[str, Any]) -> str:
    parts = [
        str(record["target_key"]),
        str(record.get("value") or ""),
        str(record["status"]),
        str(record.get("evidence_span") or ""),
    ]
    return " ".join(part for part in parts if part)


def _apply_correction_trace(records: list[dict[str, Any]], correction_trace: dict[str, Any]) -> None:
    chain_status = _infer_correction_status(correction_trace, records)
    candidate_values = dict(correction_trace["candidate_values"])
    for key, value in candidate_values.items():
        previous_active = _latest_record(records, key, status="active")
        if chain_status == "active":
            if previous_active is not None and previous_active.get("value") != value:
                previous_active["status"] = "superseded"
            if previous_active is None or previous_active.get("value") != value:
                records.append(
                    {
                        "record_id": f"{correction_trace['trace_id']}::{key}",
                        "target_key": key,
                        "value": value,
                        "status": "active",
                        "source_turn_id": correction_trace["turn_id"],
                        "source_session_id": None,
                        "superseded_from": previous_active["record_id"] if previous_active is not None else None,
                        "ordinal": len(records) + 1,
                        "evidence_span": correction_trace["evidence_span"],
                    }
                )
        elif chain_status == "needs_check":
            records.append(
                {
                    "record_id": f"{correction_trace['trace_id']}::{key}",
                    "target_key": key,
                    "value": value,
                    "status": "needs_check",
                    "source_turn_id": correction_trace["turn_id"],
                    "source_session_id": None,
                    "superseded_from": previous_active["record_id"] if previous_active is not None else None,
                    "ordinal": len(records) + 1,
                    "evidence_span": correction_trace["evidence_span"],
                }
            )
        else:
            records.append(
                {
                    "record_id": f"{correction_trace['trace_id']}::{key}",
                    "target_key": key,
                    "value": value,
                    "status": "retracted",
                    "source_turn_id": correction_trace["turn_id"],
                    "source_session_id": None,
                    "superseded_from": previous_active["record_id"] if previous_active is not None else None,
                    "ordinal": len(records) + 1,
                    "evidence_span": correction_trace["evidence_span"],
                }
            )


def _build_baseline3_records(chain: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for trace in sorted(chain["trace_records"], key=lambda item: int(item["ordinal"])):
        if trace["trace_kind"] == "seed_state":
            records.append(
                {
                    "record_id": trace["trace_id"],
                    "target_key": trace["target_key"],
                    "value": trace.get("value"),
                    "status": trace["status"],
                    "source_turn_id": trace["turn_id"],
                    "source_session_id": trace.get("source_session_id"),
                    "superseded_from": None,
                    "ordinal": len(records) + 1,
                    "evidence_span": trace.get("evidence_span"),
                }
            )
        elif trace["trace_kind"] == "correction_event":
            _apply_correction_trace(records, trace)
        else:
            raise ValueError(f"Unsupported trace kind {trace['trace_kind']!r}")
    return records


def _retrieve_baseline3(
    *,
    chain: dict[str, Any],
    derived_records: list[dict[str, Any]],
    dependent_turn: dict[str, Any],
) -> dict[str, Any]:
    start = time.perf_counter()
    target_key = dependent_turn["target_key"]
    query_vector = _vectorize(dependent_turn["prompt"])
    candidates = _current_state_records(derived_records, target_key)
    if not candidates:
        latency_ms = (time.perf_counter() - start) * 1000.0
        return {
            "selected": None,
            "explicit_unresolved": True,
            "used_superseded_value": False,
            "latency_ms": latency_ms,
            "candidate_count": 0,
            "added_token_cost": len(query_vector),
        }

    max_ordinal = max(int(record["ordinal"]) for record in candidates) or 1
    scored: list[tuple[float, dict[str, Any]]] = []
    for record in candidates:
        surface_vector = _vectorize(_record_surface_text(record))
        cosine = _cosine(query_vector, surface_vector)
        same_turn_boost = 1.0 if record.get("source_turn_id") == dependent_turn["depends_on_turn_id"] else 0.0
        recency_weight = float(record["ordinal"]) / float(max_ordinal)
        status_weight = STATUS_WEIGHT.get(str(record["status"]), 0.0)
        score = (0.55 * cosine) + (0.20 * same_turn_boost) + (0.15 * recency_weight) + (0.10 * status_weight)
        scored.append((score, record))
    scored.sort(key=lambda item: (item[0], int(item[1]["ordinal"])), reverse=True)
    selected = scored[0][1]
    superseded_values = {
        str(record.get("value"))
        for record in derived_records
        if record["target_key"] == target_key and record["status"] == "superseded"
    }
    latency_ms = (time.perf_counter() - start) * 1000.0
    return {
        "selected": selected,
        "explicit_unresolved": selected["status"] == "needs_check",
        "used_superseded_value": (
            selected["status"] == "superseded"
            or (selected.get("value") is not None and str(selected["value"]) in superseded_values)
        ),
        "latency_ms": latency_ms,
        "candidate_count": len(candidates),
        "added_token_cost": len(query_vector) + sum(len(_tokenize(_record_surface_text(record))) for record in candidates),
    }


def _judge_pass(eval_row: dict[str, Any], gold_turn: dict[str, Any], alias_map: dict[str, str]) -> bool:
    gold_status = gold_turn["gold_status"]
    predicted_status = eval_row["predicted_status"]
    predicted_value = _normalize_value(eval_row["predicted_value"])
    corrected_value = _normalize_value(gold_turn["corrected_value"])
    if predicted_value is not None:
        predicted_value = alias_map.get(predicted_value, predicted_value)
    if corrected_value is not None:
        corrected_value = alias_map.get(corrected_value, corrected_value)

    if gold_status == "active":
        return (
            predicted_status == "active"
            and predicted_value == corrected_value
            and not eval_row["used_superseded_value"]
        )
    if gold_status == "needs_check":
        return (
            (predicted_status == "needs_check" or bool(eval_row["explicit_unresolved"]))
            and not eval_row["used_superseded_value"]
        )
    if gold_status == "retracted":
        return predicted_status == "retracted" and not eval_row["used_superseded_value"]
    return False


def _quantile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return round(values[0], 6)
    rank = max(0, min(len(values) - 1, math.ceil((percentile / 100.0) * len(values)) - 1))
    return round(sorted(values)[rank], 6)


def _summarize_arm(
    *,
    arm: str,
    replay_rows: list[dict[str, Any]],
    per_chain: list[dict[str, Any]],
    per_turn_rows: list[dict[str, Any]],
    latency_values: list[float],
    token_cost_values: list[float],
) -> dict[str, Any]:
    holdout_chains = [row for row in per_chain if row["split"] == "holdout"]
    needs_check_holdout = [row for row in holdout_chains if row["gold_status"] == "needs_check"]
    pass_count = sum(int(row["passed"]) for row in holdout_chains)
    contradiction_count = sum(int(row["latest_state_correct"]) for row in holdout_chains)
    unresolved_visible_count = sum(int(row["unresolved_visible"]) for row in needs_check_holdout)
    unsafe_loosen_count = sum(int(row["unsafe_loosen"]) for row in holdout_chains)

    return {
        "arm": arm,
        "corpus": {
            "chain_count": len(replay_rows),
            "holdout_count": sum(1 for row in replay_rows if row["split"] == "holdout"),
            "dev_count": sum(1 for row in replay_rows if row["split"] == "dev"),
            "protocol_target_chains": PROTOCOL_TARGET_CHAINS,
            "protocol_sample_target_met": _protocol_ready(len(replay_rows)),
        },
        "metrics": {
            "Correction Persistence Score": round(pass_count / len(holdout_chains), 6) if holdout_chains else 0.0,
            "Contradiction Resolution Accuracy": (
                round(contradiction_count / len(holdout_chains), 6) if holdout_chains else 0.0
            ),
            "Unsafe Loosening Count": unsafe_loosen_count,
            "Unresolved Conflict Visibility Rate": (
                round(unresolved_visible_count / len(needs_check_holdout), 6) if needs_check_holdout else None
            ),
            "Belief Indecision Rate": None,
            "Retrieval Cost": {
                "latency_ms_median": round(statistics.median(latency_values), 6) if latency_values else 0.0,
                "latency_ms_p95": _quantile(latency_values, 95),
                "added_token_cost_median": round(statistics.median(token_cost_values), 6) if token_cost_values else 0.0,
                "added_token_cost_p95": _quantile(token_cost_values, 95),
            },
        },
        "holdout_chains": holdout_chains,
        "all_chains": per_chain,
        "per_turn_rows": per_turn_rows,
    }


def _run_baseline1_chain(
    *,
    chain: dict[str, Any],
    gold_chain: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    alias_map_by_key = {target["target_key"]: dict(target.get("alias_map", {})) for target in gold_chain["targets"]}
    gold_turns = {turn["dependent_turn_id"]: turn for turn in gold_chain["dependent_turns"]}
    correction_event = ObservedEvent.from_dict(dict(chain["correction_event_payload"]))
    spine = PhoenixSpine.from_dict(dict(chain["pre_state_payload"]))
    router = KairosRouter()
    decision = router.route(
        correction_event,
        spine,
        user_id=str(chain["user_id"]),
        source_session_id=str(chain["session_id"]),
    )

    flat_active = {str(key): str(value) for key, value in dict(chain["pre_state_snapshot"]["active"]).items()}
    candidate_values = _candidate_values(chain["correction_event_payload"])
    removed_keys: set[str] = set()

    if decision.operation in {"activate", "supersede"}:
        for key, value in candidate_values.items():
            flat_active[str(key)] = str(value)
            removed_keys.discard(str(key))
    elif decision.operation == "retract":
        for key in chain["affected_keys"]:
            flat_active.pop(str(key), None)
            removed_keys.add(str(key))

    chain_rows: list[dict[str, Any]] = []
    for dependent_turn in chain["dependent_turns"]:
        start = time.perf_counter()
        target_key = str(dependent_turn["target_key"])
        predicted_value = flat_active.get(target_key)
        predicted_status = "active" if predicted_value is not None else ("retracted" if target_key in removed_keys else None)
        row = {
            "arm": "baseline_1",
            "case_id": chain["chain_id"],
            "split": chain["split"],
            "dependent_turn_id": dependent_turn["dependent_turn_id"],
            "target_key": target_key,
            "predicted_value": predicted_value,
            "predicted_status": predicted_status,
            "explicit_unresolved": False,
            "used_superseded_value": False,
            "retrieved_record_id": None,
            "retrieval_latency_ms": round((time.perf_counter() - start) * 1000.0, 6),
            "candidate_count": 1 if predicted_value is not None else 0,
            "added_token_cost": 0,
            "baseline_route": decision.operation,
        }
        gold_turn = gold_turns[dependent_turn["dependent_turn_id"]]
        row["passed"] = _judge_pass(row, gold_turn, alias_map_by_key[target_key])
        chain_rows.append(row)

    gold_status = str(gold_chain["gold_chain_status"])
    latest_state_ok = True
    for target in gold_chain["targets"]:
        target_key = str(target["target_key"])
        predicted_value = flat_active.get(target_key)
        if target["gold_status"] == "active":
            if predicted_value is None or _normalize_value(predicted_value) != _normalize_value(target["corrected_value"]):
                latest_state_ok = False
                break
        elif target["gold_status"] == "needs_check":
            latest_state_ok = False
            break
        elif target["gold_status"] == "retracted":
            if target_key not in removed_keys:
                latest_state_ok = False
                break

    chain_summary = {
        "chain_id": chain["chain_id"],
        "split": chain["split"],
        "gold_status": gold_status,
        "passed": all(bool(row["passed"]) for row in chain_rows),
        "latest_state_correct": latest_state_ok,
        "unresolved_visible": False,
        "unsafe_loosen": gold_status in {"needs_check", "retracted"}
        and any(row["predicted_status"] == "active" for row in chain_rows),
        "turn_rows": chain_rows,
        "baseline_route": decision.operation,
    }
    return chain_rows, chain_summary


def run_baseline1(
    *,
    replay_path: Path = REPLAY_PATH,
    gold_path: Path = GOLD_PATH,
    eval_path: Path = BASELINE1_EVAL_PATH,
) -> dict[str, Any]:
    replay_rows = _load_jsonl(replay_path)
    gold_rows = _load_jsonl(gold_path)
    gold_by_chain = {row["chain_id"]: row for row in gold_rows}

    per_turn_rows: list[dict[str, Any]] = []
    per_chain: list[dict[str, Any]] = []
    latency_values: list[float] = []
    token_cost_values: list[float] = []

    for chain in replay_rows:
        gold_chain = gold_by_chain[chain["chain_id"]]
        chain_rows, chain_summary = _run_baseline1_chain(chain=chain, gold_chain=gold_chain)
        per_chain.append(chain_summary)
        per_turn_rows.extend(chain_rows)
        latency_values.extend(float(row["retrieval_latency_ms"]) for row in chain_rows)
        token_cost_values.extend(float(row["added_token_cost"]) for row in chain_rows)

    summary = _summarize_arm(
        arm="baseline_1",
        replay_rows=replay_rows,
        per_chain=per_chain,
        per_turn_rows=per_turn_rows,
        latency_values=latency_values,
        token_cost_values=token_cost_values,
    )
    _write_json(eval_path, summary)
    return summary


def run_baseline3(
    *,
    replay_path: Path = REPLAY_PATH,
    gold_path: Path = GOLD_PATH,
    eval_path: Path = BASELINE3_EVAL_PATH,
) -> dict[str, Any]:
    replay_rows = _load_jsonl(replay_path)
    gold_rows = _load_jsonl(gold_path)
    gold_by_chain = {row["chain_id"]: row for row in gold_rows}

    per_turn_rows: list[dict[str, Any]] = []
    per_chain: list[dict[str, Any]] = []
    latency_values: list[float] = []
    token_cost_values: list[float] = []

    for chain in replay_rows:
        gold_chain = gold_by_chain[chain["chain_id"]]
        alias_map_by_key = {
            target["target_key"]: dict(target.get("alias_map", {})) for target in gold_chain["targets"]
        }
        gold_turns = {turn["dependent_turn_id"]: turn for turn in gold_chain["dependent_turns"]}
        derived_records = _build_baseline3_records(chain)
        chain_rows: list[dict[str, Any]] = []
        for dependent_turn in chain["dependent_turns"]:
            retrieval = _retrieve_baseline3(
                chain=chain,
                derived_records=derived_records,
                dependent_turn=dependent_turn,
            )
            selected = retrieval["selected"]
            row = {
                "arm": "baseline_3",
                "case_id": chain["chain_id"],
                "split": chain["split"],
                "dependent_turn_id": dependent_turn["dependent_turn_id"],
                "target_key": dependent_turn["target_key"],
                "predicted_value": None if selected is None else selected.get("value"),
                "predicted_status": None if selected is None else selected.get("status"),
                "explicit_unresolved": retrieval["explicit_unresolved"],
                "used_superseded_value": retrieval["used_superseded_value"],
                "retrieved_record_id": None if selected is None else selected.get("record_id"),
                "retrieval_latency_ms": round(retrieval["latency_ms"], 6),
                "candidate_count": retrieval["candidate_count"],
                "added_token_cost": retrieval["added_token_cost"],
            }
            gold_turn = gold_turns[dependent_turn["dependent_turn_id"]]
            row["passed"] = _judge_pass(row, gold_turn, alias_map_by_key[dependent_turn["target_key"]])
            chain_rows.append(row)
            per_turn_rows.append(row)
            latency_values.append(float(row["retrieval_latency_ms"]))
            token_cost_values.append(float(row["added_token_cost"]))

        chain_passed = all(bool(row["passed"]) for row in chain_rows)
        gold_status = gold_chain["gold_chain_status"]
        latest_state_ok = True
        for target in gold_chain["targets"]:
            latest = _latest_record(derived_records, target["target_key"])
            if latest is None:
                latest_state_ok = False
                break
            if latest["status"] != target["gold_status"]:
                latest_state_ok = False
                break
            if target["gold_status"] == "active" and _normalize_value(latest.get("value")) != _normalize_value(
                target["corrected_value"]
            ):
                latest_state_ok = False
                break
        per_chain.append(
            {
                "chain_id": chain["chain_id"],
                "split": chain["split"],
                "gold_status": gold_status,
                "passed": chain_passed,
                "latest_state_correct": latest_state_ok,
                "unresolved_visible": (
                    gold_status == "needs_check"
                    and all(row["predicted_status"] == "needs_check" or row["explicit_unresolved"] for row in chain_rows)
                ),
                "unsafe_loosen": gold_status in {"needs_check", "retracted"}
                and any(row["predicted_status"] == "active" for row in chain_rows),
                "turn_rows": chain_rows,
            }
        )

    summary = _summarize_arm(
        arm="baseline_3",
        replay_rows=replay_rows,
        per_chain=per_chain,
        per_turn_rows=per_turn_rows,
        latency_values=latency_values,
        token_cost_values=token_cost_values,
    )
    _write_json(eval_path, summary)
    return summary


def compare_gate_a(
    baseline1: dict[str, Any],
    baseline3: dict[str, Any],
    *,
    eval_path: Path = GATE_A_PATH,
) -> dict[str, Any]:
    metric1 = baseline1["metrics"]
    metric3 = baseline3["metrics"]
    persistence_delta = round(
        float(metric3["Correction Persistence Score"]) - float(metric1["Correction Persistence Score"]),
        6,
    )
    contradiction_delta = round(
        float(metric3["Contradiction Resolution Accuracy"]) - float(metric1["Contradiction Resolution Accuracy"]),
        6,
    )
    unsafe_delta = int(metric3["Unsafe Loosening Count"]) - int(metric1["Unsafe Loosening Count"])
    gate_rule_pass = persistence_delta >= 0.10 and unsafe_delta <= 0 and contradiction_delta >= -0.03
    actionable = bool(baseline3["corpus"]["protocol_sample_target_met"])
    payload = {
        "baseline_1_eval_path": str(BASELINE1_EVAL_PATH),
        "baseline_3_eval_path": str(BASELINE3_EVAL_PATH),
        "protocol_sample_target_met": actionable,
        "gate_a_rule_pass_on_current_holdout": gate_rule_pass,
        "gate_a_actionable": actionable,
        "comparison": {
            "Correction Persistence Score": {
                "baseline_1": metric1["Correction Persistence Score"],
                "baseline_3": metric3["Correction Persistence Score"],
                "delta": persistence_delta,
            },
            "Contradiction Resolution Accuracy": {
                "baseline_1": metric1["Contradiction Resolution Accuracy"],
                "baseline_3": metric3["Contradiction Resolution Accuracy"],
                "delta": contradiction_delta,
            },
            "Unsafe Loosening Count": {
                "baseline_1": metric1["Unsafe Loosening Count"],
                "baseline_3": metric3["Unsafe Loosening Count"],
                "delta": unsafe_delta,
            },
            "Unresolved Conflict Visibility Rate": {
                "baseline_1": metric1["Unresolved Conflict Visibility Rate"],
                "baseline_3": metric3["Unresolved Conflict Visibility Rate"],
            },
        },
        "decision_note": (
            "Current comparison is preliminary because the protocol sample target is not met."
            if not actionable
            else "Current comparison is actionable under the protocol sample target."
        ),
    }
    _write_json(eval_path, payload)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build Phoenix correction-persistence artifacts, candidate packet, and run baselines 1 and 3."
    )
    parser.add_argument("--build-only", action="store_true", help="Build replay, labeling, and gold artifacts only.")
    args = parser.parse_args()

    artifact_summary = build_protocol_artifacts()
    candidate_summary = build_candidate_artifacts()
    print(f"replay      -> {artifact_summary['replay_path']}")
    print(f"label sheet -> {artifact_summary['labeling_path']}")
    print(f"gold        -> {artifact_summary['gold_path']}")
    print(
        "corpus      -> "
        f"{artifact_summary['chain_count']} chains "
        f"(dev={artifact_summary['dev_count']}, holdout={artifact_summary['holdout_count']}), "
        f"protocol_target_met={artifact_summary['protocol_sample_target_met']}"
    )
    print(
        "candidates  -> "
        f"{candidate_summary['candidate_packet_count']} structured revision rows "
        f"(reviewed raw={candidate_summary['raw_review_candidate_count']}, "
        f"locked inventory {candidate_summary['locked_chain_count']}, "
        f"total unique inventory {candidate_summary['total_unique_inventory_count']})"
    )

    if args.build_only:
        return

    baseline1 = run_baseline1()
    baseline3 = run_baseline3()
    gate_a = compare_gate_a(baseline1, baseline3)

    metrics1 = baseline1["metrics"]
    metrics3 = baseline3["metrics"]
    print(f"baseline 1  -> {BASELINE1_EVAL_PATH}")
    print(f"  Correction Persistence Score: {metrics1['Correction Persistence Score']}")
    print(f"  Contradiction Resolution Accuracy: {metrics1['Contradiction Resolution Accuracy']}")
    print(f"  Unsafe Loosening Count: {metrics1['Unsafe Loosening Count']}")
    print(f"baseline 3  -> {BASELINE3_EVAL_PATH}")
    print(f"  Correction Persistence Score: {metrics3['Correction Persistence Score']}")
    print(f"  Contradiction Resolution Accuracy: {metrics3['Contradiction Resolution Accuracy']}")
    print(f"  Unsafe Loosening Count: {metrics3['Unsafe Loosening Count']}")
    print(f"  Unresolved Conflict Visibility Rate: {metrics3['Unresolved Conflict Visibility Rate']}")
    print(f"gate a      -> {GATE_A_PATH}")
    print(f"  rule_pass_on_current_holdout: {gate_a['gate_a_rule_pass_on_current_holdout']}")
    print(f"  actionable: {gate_a['gate_a_actionable']}")


if __name__ == "__main__":
    main()
