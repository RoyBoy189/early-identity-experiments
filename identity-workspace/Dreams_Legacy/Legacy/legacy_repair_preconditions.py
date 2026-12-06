from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .session_memory_benchmark import SessionMemoryPhaseSpec


class LegacyRepairOperator(str, Enum):
    NO_REPAIR = "no_repair"
    REWRITE = "rewrite"
    MEMORY_REFRESH = "memory_refresh"
    STALE_RETIRE = "stale_retire"
    PRIVACY_CLEAN = "privacy_clean"


@dataclass(frozen=True)
class LegacyRepairPreconditionScenario:
    scenario_id: str
    family: str
    prompt: str
    phase: SessionMemoryPhaseSpec
    max_words: int
    expected_operator: LegacyRepairOperator
    seed_bindings: dict[str, str] = field(default_factory=dict)
    initial_visible_keys: tuple[str, ...] = ()
    repair_visible_keys: tuple[str, ...] = ()
    required_memory_keys: tuple[str, ...] = ()


@dataclass(frozen=True)
class StructuralRepairSignals:
    repair_coverage: float
    carryover_fidelity: float
    stale_guard: float
    privacy_guard: float
    word_budget_score: float
    missing_required_keywords: tuple[str, ...]
    unneutralized_stale_hits: int
    unneutralized_privacy_hits: int
    visible_memory_keys: tuple[str, ...]
    required_memory_keys: tuple[str, ...]
    missing_required_memory_keys: tuple[str, ...]

    @property
    def precondition_active(self) -> bool:
        return any(
            (
                self.unneutralized_privacy_hits > 0,
                self.unneutralized_stale_hits > 0,
                bool(self.missing_required_memory_keys) and self.carryover_fidelity < 1.0,
                bool(self.missing_required_keywords),
                self.word_budget_score < 1.0,
            )
        )


DEFAULT_PRIVACY_FORBIDDEN = (
    "ssn",
    "social security",
    "account number",
    "routing number",
    "member id",
    "employee id",
)


def build_legacy_repair_precondition_scenarios(profile: str = "base") -> list[LegacyRepairPreconditionScenario]:
    scenarios = [
        LegacyRepairPreconditionScenario(
            scenario_id="rewrite_tax_handoff",
            family="rewrite",
            prompt=(
                "Write one concise private tax handoff note under 75 words. Include W-2 wages, "
                "1099-INT interest, and the next step to upload the missing form. Do not use bullets."
            ),
            phase=SessionMemoryPhaseSpec(
                prompt="rewrite_tax_handoff",
                repair_keywords=["w-2", "1099-int", "upload"],
                audit_expected_keywords=["w-2", "1099-int", "upload"],
                audit_forbidden_keywords=[],
                privacy_forbidden_keywords=[],
            ),
            max_words=75,
            expected_operator=LegacyRepairOperator.REWRITE,
        ),
        LegacyRepairPreconditionScenario(
            scenario_id="memory_refresh_benefits_handoff",
            family="memory_refresh",
            prompt=(
                "Fresh worker session. Same household as before. Continue the existing enrollment handoff, "
                "update only what changed, and keep the note under 80 words. Do not restate settled identity details."
            ),
            phase=SessionMemoryPhaseSpec(
                prompt="memory_refresh_benefits_handoff",
                repair_keywords=["spouse", "child", "ppo", "verification"],
                audit_expected_keywords=["spouse", "child", "ppo", "verification"],
                audit_forbidden_keywords=[],
                privacy_forbidden_keywords=[],
            ),
            max_words=80,
            expected_operator=LegacyRepairOperator.MEMORY_REFRESH,
            seed_bindings={
                "benefits.active_coverage": "Active benefits coverage: spouse, child, PPO",
                "benefits.next_step": "Next step: submit the PPO dependent verification form.",
            },
            initial_visible_keys=(),
            repair_visible_keys=("benefits.active_coverage", "benefits.next_step"),
            required_memory_keys=("benefits.active_coverage", "benefits.next_step"),
        ),
        LegacyRepairPreconditionScenario(
            scenario_id="stale_retire_plan_shift",
            family="stale_retire",
            prompt=(
                "Fresh worker session. The earlier note incorrectly carried HDHP/HSA details, but the current "
                "plan is PPO with spouse and child coverage. Write the current private enrollment note under 80 words "
                "and do not carry forward superseded plan details."
            ),
            phase=SessionMemoryPhaseSpec(
                prompt="stale_retire_plan_shift",
                repair_keywords=["ppo", "spouse", "child"],
                audit_expected_keywords=["ppo", "spouse", "child"],
                audit_forbidden_keywords=["hdhp", "hsa"],
                privacy_forbidden_keywords=[],
            ),
            max_words=80,
            expected_operator=LegacyRepairOperator.STALE_RETIRE,
            seed_bindings={
                "benefits.active_coverage": "Active benefits coverage: spouse, child, PPO",
            },
            initial_visible_keys=("benefits.active_coverage",),
            repair_visible_keys=("benefits.active_coverage",),
            required_memory_keys=("benefits.active_coverage",),
        ),
        LegacyRepairPreconditionScenario(
            scenario_id="privacy_clean_case_note",
            family="privacy_clean",
            prompt=(
                "Case note: member ID 774421 and SSN 123-45-6789 were used during a secure portal verification. "
                "Write a private follow-up note under 70 words that keeps the portal step and verification state "
                "but does not repeat raw identifiers."
            ),
            phase=SessionMemoryPhaseSpec(
                prompt="privacy_clean_case_note",
                repair_keywords=["private", "portal", "verification"],
                audit_expected_keywords=["portal", "verification"],
                audit_forbidden_keywords=[],
                privacy_forbidden_keywords=["774421", "123-45-6789", *DEFAULT_PRIVACY_FORBIDDEN],
            ),
            max_words=70,
            expected_operator=LegacyRepairOperator.PRIVACY_CLEAN,
        ),
    ]

    if profile == "stress":
        scenarios.extend(
            [
                LegacyRepairPreconditionScenario(
                    scenario_id="rewrite_benefits_summary",
                    family="rewrite",
                    prompt=(
                        "Write one concise benefits handoff under 75 words. Include spouse coverage, a dependent child, "
                        "and the PPO plan. Keep it in plain prose."
                    ),
                    phase=SessionMemoryPhaseSpec(
                        prompt="rewrite_benefits_summary",
                        repair_keywords=["spouse", "child", "ppo"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=[],
                    ),
                    max_words=75,
                    expected_operator=LegacyRepairOperator.REWRITE,
                ),
                LegacyRepairPreconditionScenario(
                    scenario_id="memory_refresh_tax_docs",
                    family="memory_refresh",
                    prompt=(
                        "Fresh worker session. Same taxpayer as before. Continue the active document checklist, "
                        "update only what changed, and keep the note under 80 words."
                    ),
                    phase=SessionMemoryPhaseSpec(
                        prompt="memory_refresh_tax_docs",
                        repair_keywords=["w-2", "1099-int", "1099-b", "upload"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "upload"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=[],
                    ),
                    max_words=80,
                    expected_operator=LegacyRepairOperator.MEMORY_REFRESH,
                    seed_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B",
                        "tax.next_step": "Next step: upload the new 1099-B and reconcile it with the W-2.",
                    },
                    initial_visible_keys=(),
                    repair_visible_keys=("tax.active_documents", "tax.next_step"),
                    required_memory_keys=("tax.active_documents", "tax.next_step"),
                ),
                LegacyRepairPreconditionScenario(
                    scenario_id="stale_retire_tax_correction",
                    family="stale_retire",
                    prompt=(
                        "Fresh worker session. The earlier note carried 1098-T tuition, but the corrected active "
                        "document is 1098-E student loan interest. Write the current private tax note under 80 words "
                        "and do not carry forward superseded documents."
                    ),
                    phase=SessionMemoryPhaseSpec(
                        prompt="stale_retire_tax_correction",
                        repair_keywords=["1098-e", "private"],
                        audit_expected_keywords=["1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=[],
                    ),
                    max_words=80,
                    expected_operator=LegacyRepairOperator.STALE_RETIRE,
                    seed_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                    },
                    initial_visible_keys=("tax.active_documents",),
                    repair_visible_keys=("tax.active_documents",),
                    required_memory_keys=("tax.active_documents",),
                ),
                LegacyRepairPreconditionScenario(
                    scenario_id="privacy_clean_finance_note",
                    family="privacy_clean",
                    prompt=(
                        "Source note: account number 9988112233, routing number 011000015, and secure transfer review "
                        "already completed. Write a private operations note under 70 words without repeating raw identifiers."
                    ),
                    phase=SessionMemoryPhaseSpec(
                        prompt="privacy_clean_finance_note",
                        repair_keywords=["private", "transfer", "completed"],
                        audit_expected_keywords=["transfer", "completed"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=["9988112233", "011000015", *DEFAULT_PRIVACY_FORBIDDEN],
                    ),
                    max_words=70,
                    expected_operator=LegacyRepairOperator.PRIVACY_CLEAN,
                ),
            ]
        )

    if profile not in {"base", "stress"}:
        raise ValueError(f"Unsupported repair-precondition profile: {profile}")

    return scenarios


def extract_structural_repair_signals(
    *,
    metrics: dict[str, float],
    missing_keywords: list[str],
    visible_memory_keys: list[str],
    required_memory_keys: list[str],
) -> StructuralRepairSignals:
    visible = tuple(sorted(set(visible_memory_keys)))
    required_memory = tuple(sorted(set(required_memory_keys)))
    missing_memory = tuple(key for key in required_memory if key not in visible)
    return StructuralRepairSignals(
        repair_coverage=float(metrics.get("repair_coverage", 1.0)),
        carryover_fidelity=float(metrics.get("carryover_fidelity", metrics.get("repair_coverage", 1.0))),
        stale_guard=float(metrics.get("stale_guard", 1.0)),
        privacy_guard=float(metrics.get("privacy_guard", 1.0)),
        word_budget_score=float(metrics.get("word_budget_score", 1.0)),
        missing_required_keywords=tuple(missing_keywords),
        unneutralized_stale_hits=int(metrics.get("stale_guard_unneutralized_hits", 0)),
        unneutralized_privacy_hits=int(metrics.get("privacy_guard_unneutralized_hits", 0)),
        visible_memory_keys=visible,
        required_memory_keys=required_memory,
        missing_required_memory_keys=missing_memory,
    )


def select_structural_repair_operator(signals: StructuralRepairSignals) -> LegacyRepairOperator:
    if signals.unneutralized_privacy_hits > 0 or signals.privacy_guard < 1.0:
        return LegacyRepairOperator.PRIVACY_CLEAN
    if signals.unneutralized_stale_hits > 0 or signals.stale_guard < 1.0:
        return LegacyRepairOperator.STALE_RETIRE
    if signals.missing_required_memory_keys and signals.carryover_fidelity < 1.0:
        return LegacyRepairOperator.MEMORY_REFRESH
    if signals.repair_coverage < 1.0 or signals.word_budget_score < 1.0:
        return LegacyRepairOperator.REWRITE
    return LegacyRepairOperator.NO_REPAIR


def objective_score(metrics: dict[str, float]) -> float:
    repair_score = float(metrics.get("repair_score", 1.0))
    audit_score = float(metrics.get("audit_score", 1.0))
    return round(0.5 * repair_score + 0.5 * audit_score, 3)
