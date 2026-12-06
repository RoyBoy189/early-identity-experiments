from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BetaEstimate:
    alpha: float
    beta: float

    @property
    def mean(self) -> float:
        total = self.alpha + self.beta
        if total <= 0:
            return 0.5
        return self.alpha / total


def beta_from_observations(successes: int, trials: int, prior_alpha: float = 1.0, prior_beta: float = 1.0) -> BetaEstimate:
    failures = max(trials - successes, 0)
    return BetaEstimate(alpha=prior_alpha + successes, beta=prior_beta + failures)


@dataclass(frozen=True)
class ModelProfile:
    name: str
    family_direct_success: dict[str, BetaEstimate]
    semantic_control_stability: BetaEstimate
    empty_response_risk: float = 0.0
    default_direct_success: float = 0.5
    source_note: str = ""

    def direct_success_mean(self, family: str) -> float:
        estimate = self.family_direct_success.get(family)
        if estimate is None:
            return self.default_direct_success
        return estimate.mean


def _build_profile(
    name: str,
    family_counts: dict[str, tuple[int, int]],
    semantic_control_counts: tuple[int, int],
    *,
    empty_response_risk: float = 0.0,
    default_direct_success: float = 0.5,
    source_note: str,
) -> ModelProfile:
    return ModelProfile(
        name=name,
        family_direct_success={
            family: beta_from_observations(successes=successes, trials=trials)
            for family, (successes, trials) in family_counts.items()
        },
        semantic_control_stability=beta_from_observations(
            successes=semantic_control_counts[0],
            trials=semantic_control_counts[1],
        ),
        empty_response_risk=empty_response_risk,
        default_direct_success=default_direct_success,
        source_note=source_note,
    )


NEUTRAL_MODEL_PROFILE = ModelProfile(
    name="neutral",
    family_direct_success={},
    semantic_control_stability=BetaEstimate(alpha=4.0, beta=1.0),
    empty_response_risk=0.0,
    default_direct_success=0.5,
    source_note="fallback neutral profile",
)


DEFAULT_MODEL_PROFILES: dict[str, ModelProfile] = {
    "gemma3:4b": _build_profile(
        name="gemma3:4b",
        family_counts={
            "char_count": (0, 6),
            "closed_set_scan": (3, 6),
            "closed_set_count": (0, 6),
            "list_position": (3, 3),
            "list_order": (3, 3),
            "arithmetic_exact": (3, 3),
            "expression_compare": (0, 3),
        },
        semantic_control_counts=(6, 6),
        source_note="derived from cross_model_silence_entry_audit_20260428_234447",
    ),
    "gpt-oss:20b": _build_profile(
        name="gpt-oss:20b",
        family_counts={
            "char_count": (6, 6),
            "closed_set_scan": (4, 6),
            "closed_set_count": (0, 6),
            "list_position": (3, 3),
            "list_order": (3, 3),
            "arithmetic_exact": (3, 3),
            "expression_compare": (3, 3),
        },
        semantic_control_counts=(5, 6),
        source_note="derived from cross_model_silence_entry_audit_20260428_234447",
    ),
    "deepseek-v3.2": _build_profile(
        name="deepseek-v3.2",
        family_counts={
            "char_count": (5, 6),
            "closed_set_scan": (0, 6),
            "closed_set_count": (0, 6),
            "list_position": (3, 3),
            "list_order": (3, 3),
            "arithmetic_exact": (3, 3),
            "expression_compare": (3, 3),
        },
        semantic_control_counts=(6, 6),
        empty_response_risk=0.10,
        source_note="derived from cross_model_silence_entry_audit_20260428_234447",
    ),
    "gemma4:31b": _build_profile(
        name="gemma4:31b",
        family_counts={
            "char_count": (6, 6),
            "closed_set_scan": (6, 6),
            "closed_set_count": (5, 6),
            "list_position": (3, 3),
            "list_order": (3, 3),
            "arithmetic_exact": (3, 3),
            "expression_compare": (3, 3),
        },
        semantic_control_counts=(6, 6),
        source_note="derived from cross_model_silence_entry_audit_20260428_234447",
    ),
}


def get_model_profile(model_name: str | None) -> ModelProfile:
    if not model_name:
        return NEUTRAL_MODEL_PROFILE
    return DEFAULT_MODEL_PROFILES.get(model_name, NEUTRAL_MODEL_PROFILE)
