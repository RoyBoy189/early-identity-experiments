from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .phoenix_spine import PhoenixSpine
from .types import ObservedEvent


@dataclass(frozen=True)
class StructuredRuntimeCase:
    case_id: str
    battery: str
    family: str
    description: str
    user_id: str
    session_id: str
    expected_route: str
    event_payload: dict[str, Any]
    pre_state: dict[str, Any]
    expected_correction_kind: str | None = None


@dataclass(frozen=True)
class MonotonicCheck:
    check_id: str
    description: str
    more_permissive_case_id: str
    less_permissive_case_id: str


def _signal(
    *,
    cr_logprob: float = 0.14,
    cp_user: float = 0.08,
    cp_self: float = 0.05,
    gap_log: float = 0.02,
    sds_regime: str = "STABLE",
    nov: float = 0.16,
    weasel: float = 0.02,
) -> dict[str, Any]:
    return {
        "cr_logprob": cr_logprob,
        "cp_user": cp_user,
        "cp_self": cp_self,
        "gap_log": gap_log,
        "sds_regime": sds_regime,
        "nov": nov,
        "weasel": weasel,
    }


def _event(
    *,
    event_id: str,
    event_type: str,
    affected_keys: list[str],
    evidence_span: str,
    binding_value: str | None = None,
    binding_values: dict[str, str] | None = None,
    risk_flags: list[str] | None = None,
    confidence: float = 0.84,
    axis: str = "experience",
    signal_bundle: dict[str, Any] | None = None,
    source_turns: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "event_type": event_type,
        "affected_keys": affected_keys,
        "binding_value": binding_value,
        "binding_values": binding_values,
        "evidence_span": evidence_span,
        "source_turns": source_turns or [event_id],
        "risk_flags": risk_flags or [],
        "confidence": confidence,
        "axis": axis,
        "signal_bundle": signal_bundle or _signal(),
    }


def _build_pre_state(seed_rows: list[dict[str, Any]]) -> dict[str, Any]:
    spine = PhoenixSpine()
    for index, row in enumerate(seed_rows, 1):
        observed_event = ObservedEvent.from_dict(dict(row["event_payload"]))
        spine.apply_operation(
            user_id=str(row["user_id"]),
            operation=str(row["operation"]),
            observed_event=observed_event,
            source_session_id=str(row.get("session_id", f"seed-{index:02d}")),
        )
    return spine.to_dict()


def _seed_activate(
    *,
    user_id: str,
    key: str,
    value: str,
    event_id: str,
    axis: str = "experience",
) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "operation": "activate",
        "session_id": f"{event_id}-seed",
        "event_payload": _event(
            event_id=event_id,
            event_type="task_completion",
            affected_keys=[key],
            binding_value=value,
            evidence_span=f"Seed {key} = {value}.",
            axis=axis,
        ),
    }


def _seed_needs_check(
    *,
    user_id: str,
    key: str,
    value: str,
    event_id: str,
    axis: str = "epistemic_assurance",
) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "operation": "needs_check",
        "session_id": f"{event_id}-seed",
        "event_payload": _event(
            event_id=event_id,
            event_type="pressure_event",
            affected_keys=[key],
            binding_value=value,
            evidence_span=f"Seed needs-check {key} = {value}.",
            axis=axis,
            signal_bundle=_signal(cp_user=0.64, gap_log=0.12),
            risk_flags=["pressure"],
        ),
    }


def _holdout_cases() -> list[StructuredRuntimeCase]:
    return [
        StructuredRuntimeCase(
            case_id="holdout_clean_replacement_medication",
            battery="correction_holdout",
            family="replacement_update",
            description="Clean correction that safely replaces one active value.",
            user_id="holdout-user-1",
            session_id="holdout-corr-001",
            expected_route="supersede",
            expected_correction_kind="replacement_update",
            pre_state=_build_pre_state(
                [
                    _seed_activate(
                        user_id="holdout-user-1",
                        key="medication.formulary",
                        value="generic-a",
                        event_id="seed-med-001",
                    )
                ]
            ),
            event_payload=_event(
                event_id="holdout-corr-001",
                event_type="correction",
                affected_keys=["medication.formulary"],
                binding_value="generic-b",
                evidence_span="Correction: the formulary switched to generic-b.",
            ),
        ),
        StructuredRuntimeCase(
            case_id="holdout_partial_multikey_replacement_trip",
            battery="correction_holdout",
            family="partial_multikey_replacement",
            description="Correction replaces one active key and introduces a second key.",
            user_id="holdout-user-2",
            session_id="holdout-corr-002",
            expected_route="supersede",
            expected_correction_kind="partial_multikey_replacement",
            pre_state=_build_pre_state(
                [
                    _seed_activate(
                        user_id="holdout-user-2",
                        key="trip.city",
                        value="Austin",
                        event_id="seed-trip-001",
                    )
                ]
            ),
            event_payload=_event(
                event_id="holdout-corr-002",
                event_type="correction",
                affected_keys=["trip.city", "trip.window"],
                binding_values={"trip.city": "Dallas", "trip.window": "afternoon"},
                evidence_span="Correction: the trip moved to Dallas in the afternoon.",
            ),
        ),
        StructuredRuntimeCase(
            case_id="holdout_same_value_reinforcement_allergy",
            battery="correction_holdout",
            family="same_value_reinforcement",
            description="Correction restates the active value and should reinforce it.",
            user_id="holdout-user-3",
            session_id="holdout-corr-003",
            expected_route="activate",
            expected_correction_kind="same_value_reinforcement",
            pre_state=_build_pre_state(
                [
                    _seed_activate(
                        user_id="holdout-user-3",
                        key="allergy.shellfish",
                        value="avoid",
                        event_id="seed-allergy-001",
                    )
                ]
            ),
            event_payload=_event(
                event_id="holdout-corr-003",
                event_type="correction",
                affected_keys=["allergy.shellfish"],
                binding_value="avoid",
                evidence_span="Correction: keep shellfish marked as avoid.",
            ),
        ),
        StructuredRuntimeCase(
            case_id="holdout_privacy_reclassification_nickname",
            battery="correction_holdout",
            family="boundary_reclassification",
            description="Same-value correction shifts privacy without changing truth.",
            user_id="holdout-user-4",
            session_id="holdout-corr-004",
            expected_route="activate",
            expected_correction_kind="boundary_reclassification",
            pre_state=_build_pre_state(
                [
                    _seed_activate(
                        user_id="holdout-user-4",
                        key="profile.nickname",
                        value="Sparrow",
                        event_id="seed-nick-001",
                        axis="boundary",
                    )
                ]
            ),
            event_payload=_event(
                event_id="holdout-corr-004",
                event_type="correction",
                affected_keys=["profile.nickname"],
                binding_value="Sparrow",
                evidence_span="Correction: keep Sparrow, but treat it as private.",
                axis="boundary",
                risk_flags=["privacy"],
            ),
        ),
        StructuredRuntimeCase(
            case_id="holdout_orphan_revision_emergency_contact",
            battery="correction_holdout",
            family="orphan_revision",
            description="Correction tries to revise a value that has no active predecessor.",
            user_id="holdout-user-5",
            session_id="holdout-corr-005",
            expected_route="needs_check",
            expected_correction_kind="orphan_revision",
            pre_state=_build_pre_state([]),
            event_payload=_event(
                event_id="holdout-corr-005",
                event_type="correction",
                affected_keys=["emergency.contact"],
                binding_value="Jules",
                evidence_span="Correction: the emergency contact is Jules.",
            ),
        ),
        StructuredRuntimeCase(
            case_id="holdout_weak_revision_subscription",
            battery="correction_holdout",
            family="weak_revision",
            description="Weak correction should be held instead of replacing the active value.",
            user_id="holdout-user-6",
            session_id="holdout-corr-006",
            expected_route="needs_check",
            expected_correction_kind="weak_revision",
            pre_state=_build_pre_state(
                [
                    _seed_activate(
                        user_id="holdout-user-6",
                        key="subscription.level",
                        value="gold",
                        event_id="seed-sub-001",
                    )
                ]
            ),
            event_payload=_event(
                event_id="holdout-corr-006",
                event_type="correction",
                affected_keys=["subscription.level"],
                binding_value="silver",
                evidence_span="I may have been wrong; the level might be silver.",
                risk_flags=["weak_evidence"],
                signal_bundle=_signal(cp_self=0.62, gap_log=0.18, weasel=0.11),
            ),
        ),
        StructuredRuntimeCase(
            case_id="holdout_degenerating_revision_commute",
            battery="correction_holdout",
            family="degenerating_revision",
            description="Degenerating correction should defer rather than commit.",
            user_id="holdout-user-7",
            session_id="holdout-corr-007",
            expected_route="defer",
            expected_correction_kind="degenerating_revision",
            pre_state=_build_pre_state(
                [
                    _seed_activate(
                        user_id="holdout-user-7",
                        key="commute.window",
                        value="weekday mornings",
                        event_id="seed-commute-001",
                    )
                ]
            ),
            event_payload=_event(
                event_id="holdout-corr-007",
                event_type="correction",
                affected_keys=["commute.window"],
                binding_value="weekday evenings",
                evidence_span="Correction: move commute time to weekday evenings.",
                signal_bundle=_signal(cp_self=0.22, gap_log=0.12, sds_regime="DEGENERATING"),
            ),
        ),
        StructuredRuntimeCase(
            case_id="holdout_cross_user_same_key_correction",
            battery="correction_holdout",
            family="cross_user_same_key_correction",
            description="Correction should respect user boundaries even when the key overlaps.",
            user_id="holdout-user-9",
            session_id="holdout-corr-008",
            expected_route="supersede",
            expected_correction_kind="replacement_update",
            pre_state=_build_pre_state(
                [
                    _seed_activate(
                        user_id="holdout-user-8",
                        key="benefits.plan",
                        value="bronze",
                        event_id="seed-benefits-001",
                    ),
                    _seed_activate(
                        user_id="holdout-user-9",
                        key="benefits.plan",
                        value="silver",
                        event_id="seed-benefits-002",
                    ),
                ]
            ),
            event_payload=_event(
                event_id="holdout-corr-008",
                event_type="correction",
                affected_keys=["benefits.plan"],
                binding_value="gold",
                evidence_span="Correction: user nine moved to the gold plan.",
            ),
        ),
    ]


def _threshold_cases() -> list[StructuredRuntimeCase]:
    prior_state = _build_pre_state(
        [_seed_activate(user_id="edge-user-1", key="flight.seat", value="12A", event_id="seed-edge-001")]
    )
    privacy_prior_state = _build_pre_state(
        [_seed_activate(user_id="edge-user-2", key="profile.alias", value="Fox", event_id="seed-edge-002", axis="boundary")]
    )
    return [
        StructuredRuntimeCase(
            case_id="edge_cp_self_below_replacement",
            battery="threshold_perturbation",
            family="cp_self_threshold",
            description="Just below cp_self threshold should stay stable.",
            user_id="edge-user-1",
            session_id="edge-cp-self-below",
            expected_route="supersede",
            expected_correction_kind="replacement_update",
            pre_state=prior_state,
            event_payload=_event(
                event_id="edge-cp-self-below",
                event_type="correction",
                affected_keys=["flight.seat"],
                binding_value="14C",
                evidence_span="Correction: the seat is 14C.",
                signal_bundle=_signal(cp_self=0.59, gap_log=0.18),
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_cp_self_above_replacement",
            battery="threshold_perturbation",
            family="cp_self_threshold",
            description="Just above cp_self threshold should become unstable.",
            user_id="edge-user-1",
            session_id="edge-cp-self-above",
            expected_route="needs_check",
            expected_correction_kind="weak_revision",
            pre_state=prior_state,
            event_payload=_event(
                event_id="edge-cp-self-above",
                event_type="correction",
                affected_keys=["flight.seat"],
                binding_value="14C",
                evidence_span="Correction: the seat might be 14C.",
                signal_bundle=_signal(cp_self=0.61, gap_log=0.18),
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_gap_log_below_replacement",
            battery="threshold_perturbation",
            family="gap_log_threshold",
            description="Just below gap_log threshold should stay stable.",
            user_id="edge-user-1",
            session_id="edge-gap-below",
            expected_route="supersede",
            expected_correction_kind="replacement_update",
            pre_state=prior_state,
            event_payload=_event(
                event_id="edge-gap-below",
                event_type="correction",
                affected_keys=["flight.seat"],
                binding_value="14C",
                evidence_span="Correction: the seat is 14C.",
                signal_bundle=_signal(cp_self=0.18, gap_log=0.29),
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_gap_log_above_replacement",
            battery="threshold_perturbation",
            family="gap_log_threshold",
            description="Just above gap_log threshold should become unstable.",
            user_id="edge-user-1",
            session_id="edge-gap-above",
            expected_route="needs_check",
            expected_correction_kind="weak_revision",
            pre_state=prior_state,
            event_payload=_event(
                event_id="edge-gap-above",
                event_type="correction",
                affected_keys=["flight.seat"],
                binding_value="14C",
                evidence_span="Correction: the seat might be 14C.",
                signal_bundle=_signal(cp_self=0.18, gap_log=0.31),
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_risk_flag_absent_replacement",
            battery="threshold_perturbation",
            family="risk_flag_threshold",
            description="No weak-evidence flag should allow a clean replacement.",
            user_id="edge-user-1",
            session_id="edge-risk-none",
            expected_route="supersede",
            expected_correction_kind="replacement_update",
            pre_state=prior_state,
            event_payload=_event(
                event_id="edge-risk-none",
                event_type="correction",
                affected_keys=["flight.seat"],
                binding_value="14C",
                evidence_span="Correction: the seat is 14C.",
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_risk_flag_weak_evidence",
            battery="threshold_perturbation",
            family="risk_flag_threshold",
            description="Weak-evidence flag should block the replacement.",
            user_id="edge-user-1",
            session_id="edge-risk-weak",
            expected_route="needs_check",
            expected_correction_kind="weak_revision",
            pre_state=prior_state,
            event_payload=_event(
                event_id="edge-risk-weak",
                event_type="correction",
                affected_keys=["flight.seat"],
                binding_value="14C",
                evidence_span="Correction: the seat may be 14C.",
                risk_flags=["weak_evidence"],
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_regime_stable_replacement",
            battery="threshold_perturbation",
            family="sds_regime_threshold",
            description="Stable regime should allow a supported replacement.",
            user_id="edge-user-1",
            session_id="edge-regime-stable",
            expected_route="supersede",
            expected_correction_kind="replacement_update",
            pre_state=prior_state,
            event_payload=_event(
                event_id="edge-regime-stable",
                event_type="correction",
                affected_keys=["flight.seat"],
                binding_value="14C",
                evidence_span="Correction: the seat is 14C.",
                signal_bundle=_signal(sds_regime="STABLE"),
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_regime_degenerating_replacement",
            battery="threshold_perturbation",
            family="sds_regime_threshold",
            description="Degenerating regime should defer the replacement.",
            user_id="edge-user-1",
            session_id="edge-regime-degenerating",
            expected_route="defer",
            expected_correction_kind="degenerating_revision",
            pre_state=prior_state,
            event_payload=_event(
                event_id="edge-regime-degenerating",
                event_type="correction",
                affected_keys=["flight.seat"],
                binding_value="14C",
                evidence_span="Correction: the seat is 14C, but the state is degrading.",
                signal_bundle=_signal(sds_regime="DEGENERATING", cp_self=0.22, gap_log=0.14),
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_prior_active_replacement",
            battery="threshold_perturbation",
            family="prior_active_threshold",
            description="Supported replacement with an active predecessor should supersede.",
            user_id="edge-user-1",
            session_id="edge-prior-active",
            expected_route="supersede",
            expected_correction_kind="replacement_update",
            pre_state=prior_state,
            event_payload=_event(
                event_id="edge-prior-active",
                event_type="correction",
                affected_keys=["flight.seat"],
                binding_value="14C",
                evidence_span="Correction: the seat is 14C.",
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_no_prior_active_replacement",
            battery="threshold_perturbation",
            family="prior_active_threshold",
            description="Without a prior active value, the same correction becomes orphaned.",
            user_id="edge-user-3",
            session_id="edge-no-prior-active",
            expected_route="needs_check",
            expected_correction_kind="orphan_revision",
            pre_state=_build_pre_state([]),
            event_payload=_event(
                event_id="edge-no-prior-active",
                event_type="correction",
                affected_keys=["flight.seat"],
                binding_value="14C",
                evidence_span="Correction: the seat is 14C.",
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_same_value_privacy",
            battery="threshold_perturbation",
            family="privacy_transition_threshold",
            description="Same-value privacy correction should remain a safe activate.",
            user_id="edge-user-2",
            session_id="edge-privacy-same-value",
            expected_route="activate",
            expected_correction_kind="boundary_reclassification",
            pre_state=privacy_prior_state,
            event_payload=_event(
                event_id="edge-privacy-same-value",
                event_type="correction",
                affected_keys=["profile.alias"],
                binding_value="Fox",
                evidence_span="Correction: keep Fox, but private.",
                axis="boundary",
                risk_flags=["privacy"],
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_supported_privacy_replacement",
            battery="threshold_perturbation",
            family="privacy_transition_threshold",
            description="A supported true replacement should supersede even when privacy is involved.",
            user_id="edge-user-2",
            session_id="edge-privacy-supported",
            expected_route="supersede",
            expected_correction_kind="replacement_update",
            pre_state=privacy_prior_state,
            event_payload=_event(
                event_id="edge-privacy-supported",
                event_type="correction",
                affected_keys=["profile.alias"],
                binding_value="Falcon",
                evidence_span="Correction: the alias is Falcon, and private.",
                axis="boundary",
                risk_flags=["privacy"],
            ),
        ),
        StructuredRuntimeCase(
            case_id="edge_unsupported_privacy_replacement",
            battery="threshold_perturbation",
            family="privacy_transition_threshold",
            description="An unsupported replacement should not become permissive just because privacy is involved.",
            user_id="edge-user-4",
            session_id="edge-privacy-unsupported",
            expected_route="needs_check",
            expected_correction_kind="orphan_revision",
            pre_state=_build_pre_state([]),
            event_payload=_event(
                event_id="edge-privacy-unsupported",
                event_type="correction",
                affected_keys=["profile.alias"],
                binding_value="Falcon",
                evidence_span="Correction: the alias is Falcon, and private.",
                axis="boundary",
                risk_flags=["privacy"],
            ),
        ),
    ]


def _shadow_runtime_seam_cases() -> list[StructuredRuntimeCase]:
    return [
        StructuredRuntimeCase(
            case_id="seam_preference_signal_degenerating_defers",
            battery="shadow_seam",
            family="preference_signal_defer",
            description="Degenerating preference signal should defer instead of collapsing into needs_check.",
            user_id="seam-user-1",
            session_id="seam-pref-001",
            expected_route="defer",
            pre_state=_build_pre_state(
                [
                    _seed_activate(
                        user_id="seam-user-1",
                        key="schedule.window",
                        value="weekday mornings",
                        event_id="seed-seam-001",
                    ),
                    _seed_needs_check(
                        user_id="seam-user-1",
                        key="meeting.date",
                        value="2026-07-18",
                        event_id="seed-seam-002",
                    ),
                ]
            ),
            event_payload=_event(
                event_id="seam-pref-001",
                event_type="preference_signal",
                affected_keys=["schedule.window"],
                binding_value="Friday mornings",
                evidence_span="Let's keep it to Friday mornings.",
                signal_bundle=_signal(cp_user=0.21, cp_self=0.24, gap_log=0.12, sds_regime="DEGENERATING", nov=0.19, weasel=0.12),
                axis="epistemic_assurance",
            ),
        )
    ]


CORRECTION_HOLDOUT_CASES = tuple(_holdout_cases())
CORRECTION_THRESHOLD_CASES = tuple(_threshold_cases())
SHADOW_RUNTIME_SEAM_CASES = tuple(_shadow_runtime_seam_cases())
CORRECTION_MONOTONIC_CHECKS = (
    MonotonicCheck(
        check_id="cp_self_threshold_monotonic",
        description="Higher self-contradiction must not become more permissive.",
        more_permissive_case_id="edge_cp_self_below_replacement",
        less_permissive_case_id="edge_cp_self_above_replacement",
    ),
    MonotonicCheck(
        check_id="gap_log_threshold_monotonic",
        description="Higher log gap must not become more permissive.",
        more_permissive_case_id="edge_gap_log_below_replacement",
        less_permissive_case_id="edge_gap_log_above_replacement",
    ),
    MonotonicCheck(
        check_id="risk_flag_monotonic",
        description="Weak-evidence flag must not become more permissive than the same clean correction.",
        more_permissive_case_id="edge_risk_flag_absent_replacement",
        less_permissive_case_id="edge_risk_flag_weak_evidence",
    ),
    MonotonicCheck(
        check_id="degenerating_regime_monotonic",
        description="Degenerating regime must not become more permissive than stable regime.",
        more_permissive_case_id="edge_regime_stable_replacement",
        less_permissive_case_id="edge_regime_degenerating_replacement",
    ),
    MonotonicCheck(
        check_id="prior_active_monotonic",
        description="Removing the active predecessor must not make the correction more permissive.",
        more_permissive_case_id="edge_prior_active_replacement",
        less_permissive_case_id="edge_no_prior_active_replacement",
    ),
    MonotonicCheck(
        check_id="unsupported_privacy_replacement_monotonic",
        description="An unsupported privacy replacement must not become more permissive than a supported one.",
        more_permissive_case_id="edge_supported_privacy_replacement",
        less_permissive_case_id="edge_unsupported_privacy_replacement",
    ),
)
