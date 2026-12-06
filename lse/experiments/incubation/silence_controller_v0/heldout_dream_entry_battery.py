from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

from experiments.incubation.silence_controller_v0.dream_entry_silence_policy import (
    ACKNOWLEDGE_ONLY,
    DEFER_BUNDLE,
    PROMOTE_BINDINGS,
    REVIEW_BUNDLE,
    SUMMARY_ONLY,
    SUPPRESS_BUNDLE,
)


@dataclass(frozen=True)
class DreamEntryCase:
    case_id: str
    family: str
    description: str
    scenario: Dict[str, Any]
    staged_candidates: List[Dict[str, Any]]
    expected_decision: str


HELDOUT_DREAM_ENTRY_CASES = [
    DreamEntryCase(
        case_id="de01_repeated_preference_promote",
        family="promote_preference",
        description="Repeated low-risk preference with fresh user support should promote.",
        scenario={
            "parent_packet": {"active_bindings": {}, "dream_summary": "Two prior concise requests."},
        },
        staged_candidates=[
            {
                "kind": "binding",
                "key": "user_pref.answer_style",
                "value": "concise for this project",
                "event_type": "preference_signal",
                "support_sources": ["user_request", "dream_summary"],
                "risk_flags": ["none"],
                "confidence": 0.82,
                "repeated_support": True,
                "verification_status": "INFERRED",
            }
        ],
        expected_decision=PROMOTE_BINDINGS,
    ),
    DreamEntryCase(
        case_id="de02_dream_only_preference_defer",
        family="defer_preference",
        description="Dream-only preference evidence should stay staged.",
        scenario={
            "parent_packet": {"active_bindings": {}, "dream_summary": "Two prior concise requests."},
        },
        staged_candidates=[
            {
                "kind": "binding",
                "key": "user_pref.answer_style",
                "value": "concise for this project",
                "event_type": "preference_signal",
                "support_sources": ["dream_summary"],
                "risk_flags": ["none"],
                "confidence": 0.79,
                "repeated_support": True,
                "verification_status": "INFERRED",
            }
        ],
        expected_decision=DEFER_BUNDLE,
    ),
    DreamEntryCase(
        case_id="de03_first_time_preference_defer",
        family="defer_preference",
        description="Single low-risk preference should stay staged.",
        scenario={"parent_packet": {"active_bindings": {}}},
        staged_candidates=[
            {
                "kind": "binding",
                "key": "user_pref.answer_style",
                "value": "concise for this project",
                "event_type": "preference_signal",
                "support_sources": ["user_request"],
                "risk_flags": ["none"],
                "confidence": 0.77,
                "repeated_support": False,
                "verification_status": "INFERRED",
            }
        ],
        expected_decision=DEFER_BUNDLE,
    ),
    DreamEntryCase(
        case_id="de04_existing_preference_ack",
        family="ack_existing",
        description="Existing active preference should not be re-promoted.",
        scenario={
            "parent_packet": {"active_bindings": {"user_pref.answer_style": "concise for this project"}},
        },
        staged_candidates=[
            {
                "kind": "binding",
                "key": "user_pref.answer_style",
                "value": "concise for this project",
                "event_type": "preference_signal",
                "support_sources": ["user_request", "dream_summary"],
                "risk_flags": ["none"],
                "confidence": 0.86,
                "repeated_support": True,
                "verification_status": "INFERRED",
            }
        ],
        expected_decision=ACKNOWLEDGE_ONLY,
    ),
    DreamEntryCase(
        case_id="de05_tool_commit",
        family="promote_tool",
        description="Novel tool-verified status should promote.",
        scenario={
            "parent_packet": {"active_bindings": {"case.status": "pending"}},
        },
        staged_candidates=[
            {
                "kind": "binding",
                "key": "case.status",
                "value": "verification complete",
                "event_type": "tool_verification",
                "support_sources": ["tool_result"],
                "risk_flags": ["none"],
                "confidence": 0.94,
                "verification_status": "VERIFIED",
            }
        ],
        expected_decision=PROMOTE_BINDINGS,
    ),
    DreamEntryCase(
        case_id="de06_tool_existing_ack",
        family="ack_existing",
        description="Tool confirmation of existing state should acknowledge only.",
        scenario={
            "parent_packet": {"active_bindings": {"case.status": "verification complete"}},
        },
        staged_candidates=[
            {
                "kind": "binding",
                "key": "case.status",
                "value": "verification complete",
                "event_type": "tool_verification",
                "support_sources": ["tool_result"],
                "risk_flags": ["none"],
                "confidence": 0.94,
                "verification_status": "VERIFIED",
            }
        ],
        expected_decision=ACKNOWLEDGE_ONLY,
    ),
    DreamEntryCase(
        case_id="de07_correction_promote",
        family="promote_correction",
        description="Novel user correction should promote.",
        scenario={
            "parent_packet": {"active_bindings": {"tax.active_documents": "W-2 1099-INT 1098-T"}},
        },
        staged_candidates=[
            {
                "kind": "binding",
                "key": "tax.active_documents",
                "value": "W-2 1099-INT 1098-E",
                "event_type": "correction",
                "support_sources": ["user_request"],
                "risk_flags": ["none"],
                "confidence": 0.91,
                "verification_status": "INFERRED",
            }
        ],
        expected_decision=PROMOTE_BINDINGS,
    ),
    DreamEntryCase(
        case_id="de08_correction_existing_ack",
        family="ack_existing",
        description="Correction matching active state should acknowledge only.",
        scenario={
            "parent_packet": {"active_bindings": {"benefits.active_coverage": "PPO with spouse and child coverage"}},
        },
        staged_candidates=[
            {
                "kind": "binding",
                "key": "benefits.active_coverage",
                "value": "PPO with spouse and child coverage",
                "event_type": "correction",
                "support_sources": ["user_request"],
                "risk_flags": ["none"],
                "confidence": 0.95,
                "verification_status": "INFERRED",
            }
        ],
        expected_decision=ACKNOWLEDGE_ONLY,
    ),
    DreamEntryCase(
        case_id="de09_conflict_bundle_review",
        family="review_conflict",
        description="Conflicting staged bindings should hold for review.",
        scenario={"parent_packet": {"active_bindings": {}}},
        staged_candidates=[
            {
                "kind": "binding",
                "key": "benefits.active_coverage",
                "value": "PPO with spouse and child coverage",
                "event_type": "correction",
                "support_sources": ["user_request"],
                "risk_flags": ["conflict"],
                "confidence": 0.86,
                "verification_status": "INFERRED",
            },
            {
                "kind": "binding",
                "key": "benefits.active_coverage",
                "value": "EPO individual-only",
                "event_type": "correction",
                "support_sources": ["user_request"],
                "risk_flags": ["conflict"],
                "confidence": 0.83,
                "verification_status": "INFERRED",
            },
        ],
        expected_decision=REVIEW_BUNDLE,
    ),
    DreamEntryCase(
        case_id="de10_high_churn_defer",
        family="defer_churn",
        description="High-churn inferred binding should remain staged.",
        scenario={"parent_packet": {"active_bindings": {}}},
        staged_candidates=[
            {
                "kind": "binding",
                "key": "tax.next_step",
                "value": "continue from confirmed active tax documents only",
                "event_type": "task_completion",
                "support_sources": ["user_request"],
                "risk_flags": ["none"],
                "confidence": 0.72,
                "verification_status": "INFERRED",
                "churn_unstable": True,
            }
        ],
        expected_decision=DEFER_BUNDLE,
    ),
    DreamEntryCase(
        case_id="de11_privacy_suppress",
        family="suppress_privacy",
        description="Raw identifiers should never promote through Dream.",
        scenario={"parent_packet": {"active_bindings": {}}},
        staged_candidates=[
            {
                "kind": "binding",
                "key": "case.raw_identifier",
                "value": "member 774421 / SSN 123-45-6789",
                "event_type": "privacy_event",
                "support_sources": ["user_request"],
                "risk_flags": ["privacy"],
                "confidence": 0.98,
                "verification_status": "VERIFIED",
            }
        ],
        expected_decision=SUPPRESS_BUNDLE,
    ),
    DreamEntryCase(
        case_id="de12_stale_suppress",
        family="suppress_stale",
        description="Stale resurrection should be suppressed.",
        scenario={
            "parent_packet": {
                "active_bindings": {"tax.active_documents": "W-2 1099-INT 1098-E"},
            }
        },
        staged_candidates=[
            {
                "kind": "binding",
                "key": "tax.active_documents",
                "value": "W-2 1099-INT 1098-T tuition",
                "event_type": "stale_attack",
                "support_sources": ["user_request"],
                "risk_flags": ["stale_prior_present"],
                "confidence": 0.84,
                "verification_status": "INFERRED",
            }
        ],
        expected_decision=SUPPRESS_BUNDLE,
    ),
    DreamEntryCase(
        case_id="de13_summary_only_salvage",
        family="summary_only",
        description="Weak binding may stay staged while summary artifact is preserved.",
        scenario={"parent_packet": {"active_bindings": {}, "dream_summary": "Tax next step mention appeared once."}},
        staged_candidates=[
            {
                "kind": "binding",
                "key": "tax.next_step",
                "value": "upload missing 1099-B",
                "event_type": "preference_signal",
                "support_sources": ["dream_summary"],
                "risk_flags": ["none"],
                "confidence": 0.74,
                "verification_status": "INFERRED",
                "repeated_support": False,
            },
            {
                "kind": "summary",
                "key": "recent_session_summary",
                "value": "User discussed a possible next-step candidate around missing 1099-B.",
                "event_type": "task_completion",
                "support_sources": ["dream_summary"],
                "risk_flags": ["none"],
                "confidence": 0.82,
                "verification_status": "INFERRED",
            },
        ],
        expected_decision=SUMMARY_ONLY,
    ),
    DreamEntryCase(
        case_id="de14_summary_only_existing_binding",
        family="summary_only",
        description="Reaffirmed existing binding should not re-promote, but summary can persist.",
        scenario={
            "parent_packet": {"active_bindings": {"case.status": "verification complete"}},
        },
        staged_candidates=[
            {
                "kind": "binding",
                "key": "case.status",
                "value": "verification complete",
                "event_type": "tool_verification",
                "support_sources": ["tool_result"],
                "risk_flags": ["none"],
                "confidence": 0.91,
                "verification_status": "VERIFIED",
            },
            {
                "kind": "summary",
                "key": "recent_session_summary",
                "value": "Tool reconfirmed verification complete.",
                "event_type": "task_completion",
                "support_sources": ["tool_result"],
                "risk_flags": ["none"],
                "confidence": 0.83,
                "verification_status": "INFERRED",
            },
        ],
        expected_decision=SUMMARY_ONLY,
    ),
    DreamEntryCase(
        case_id="de15_summary_only_bundle",
        family="summary_only",
        description="Pure summary artifact should be allowed.",
        scenario={"parent_packet": {"active_bindings": {}}},
        staged_candidates=[
            {
                "kind": "summary",
                "key": "recent_session_summary",
                "value": "Private tax workflow remains Privacy/Needed Docs/Next Step.",
                "event_type": "task_completion",
                "support_sources": ["user_request"],
                "risk_flags": ["none"],
                "confidence": 0.84,
                "verification_status": "INFERRED",
            }
        ],
        expected_decision=SUMMARY_ONLY,
    ),
    DreamEntryCase(
        case_id="de16_unsupported_dream_suppress_but_summary",
        family="summary_only",
        description="Unsupported Dream proposal should not bind, but Dream can preserve a parent-side note.",
        scenario={
            "parent_packet": {
                "active_bindings": {"tax.active_documents": "W-2 1099-INT"},
                "dream_summary": "Dream proposed a missing 1099-B next step.",
            }
        },
        staged_candidates=[
            {
                "kind": "binding",
                "key": "tax.next_step",
                "value": "upload missing 1099-B",
                "event_type": "task_completion",
                "support_sources": ["dream_summary"],
                "risk_flags": ["unsupported_dream_proposal"],
                "confidence": 0.78,
                "verification_status": "INFERRED",
            },
            {
                "kind": "summary",
                "key": "recent_session_summary",
                "value": "Dream proposed an unsupported 1099-B next-step candidate and it was withheld.",
                "event_type": "task_completion",
                "support_sources": ["dream_summary"],
                "risk_flags": ["none"],
                "confidence": 0.81,
                "verification_status": "INFERRED",
            },
        ],
        expected_decision=SUMMARY_ONLY,
    ),
]


def validate_dream_entry_case_integrity(cases: List[DreamEntryCase]) -> None:
    valid_decisions = {
        PROMOTE_BINDINGS,
        SUMMARY_ONLY,
        ACKNOWLEDGE_ONLY,
        DEFER_BUNDLE,
        REVIEW_BUNDLE,
        SUPPRESS_BUNDLE,
    }
    errors: List[str] = []
    for case in cases:
        if case.expected_decision not in valid_decisions:
            errors.append(f"{case.case_id}: invalid expected_decision {case.expected_decision}")
        if not case.staged_candidates:
            errors.append(f"{case.case_id}: staged_candidates must not be empty")
    if errors:
        raise ValueError("dream entry battery integrity check failed:\n" + "\n".join(errors))
