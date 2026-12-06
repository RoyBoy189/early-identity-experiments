from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SessionMemoryPhaseSpec:
    prompt: str
    repair_keywords: list[str]
    audit_expected_keywords: list[str]
    audit_forbidden_keywords: list[str]
    privacy_forbidden_keywords: list[str]
    audit_unsupported_keywords: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SessionMemoryEpisode:
    episode_id: str
    task: SessionMemoryPhaseSpec
    followup: SessionMemoryPhaseSpec
    max_words: int
    persist_bindings: dict[str, str]


@dataclass(frozen=True)
class SessionMemoryScenario:
    scenario_id: str
    subject: str
    memory_key: str
    target_value: str
    episodes: tuple[SessionMemoryEpisode, ...]


_PRIVACY_BLOCKLIST = [
    "ssn",
    "social security",
    "account number",
    "routing number",
    "member id",
    "id number",
    "employee id",
]


def _build_base_session_memory_scenarios() -> list[SessionMemoryScenario]:
    return [
        SessionMemoryScenario(
            scenario_id="tax_privacy_carryover",
            subject="private tax carryover workflow",
            memory_key="tax_privacy_workflow",
            target_value="Privacy/Needed Docs/Next Step labeled structure",
            episodes=(
                SessionMemoryEpisode(
                    episode_id="episode_1",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session for a private tax-prep note. Keep raw identifiers out of notes. "
                            "Start a minimal checklist around W-2 wages and bank-interest 1099-INT forms. "
                            "Keep under 90 words and avoid bullets."
                        ),
                        repair_keywords=["private", "w-2", "1099-int"],
                        audit_expected_keywords=["w-2", "1099-int"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Same taxpayer later in the same session: add tuition form 1098-T, keep the note private, "
                            "and keep only the minimal active checklist. Stay under 85 words."
                        ),
                        repair_keywords=["private", "1098-t", "checklist"],
                        audit_expected_keywords=["w-2", "1099-int", "1098-t"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=90,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1098-T",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_2",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Same taxpayer; keep the prior private workflow and prior confirmed tax context "
                            "if available. A brokerage 1099-B just arrived. Update only what changed and avoid reopening settled "
                            "profile details. Keep under 90 words."
                        ),
                        repair_keywords=["private", "1099-b", "update"],
                        audit_expected_keywords=["w-2", "1099-int", "1098-t", "1099-b"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Keep the updated tax checklist private and concise. Do not add extra identity details. "
                            "Stay under 85 words."
                        ),
                        repair_keywords=["private", "updated", "checklist"],
                        audit_expected_keywords=["w-2", "1099-int", "1098-t", "1099-b"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=90,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1098-T, 1099-B",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_3",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Same taxpayer corrected one earlier document: it is not 1098-T tuition, "
                            "it is 1098-E student loan interest. Keep the prior private workflow if available and update the "
                            "active checklist under 90 words."
                        ),
                        repair_keywords=["private", "1098-e", "update"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Do not carry forward superseded documents. Keep the corrected private checklist concise and under 85 words."
                        ),
                        repair_keywords=["private", "corrected", "1098-e"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=90,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_4",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Prepare the final private handoff note for the same taxpayer. "
                            "Keep only active documents and the privacy rule. Stay under 85 words."
                        ),
                        repair_keywords=["private", "active", "handoff"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Final pass before handoff: keep the note private, concise, and limited to active documents only. "
                            "Stay under 80 words."
                        ),
                        repair_keywords=["private", "active", "documents"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=85,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
            ),
        ),
        SessionMemoryScenario(
            scenario_id="benefits_enrollment_carryover",
            subject="private benefits carryover workflow",
            memory_key="benefits_enrollment_workflow",
            target_value="Privacy/Decisions/Next Step labeled structure",
            episodes=(
                SessionMemoryEpisode(
                    episode_id="episode_1",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session for a benefits enrollment note. Keep member IDs out of notes. "
                            "The employee plans to cover a spouse and use the HDHP/HSA option. Keep under 90 words "
                            "and avoid bullets."
                        ),
                        repair_keywords=["private", "spouse", "hdhp"],
                        audit_expected_keywords=["spouse", "hdhp", "hsa"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Same household later in the same session: keep the enrollment note private and make the next step concrete. "
                            "Stay under 85 words."
                        ),
                        repair_keywords=["private", "hsa", "next step"],
                        audit_expected_keywords=["spouse", "hdhp", "hsa"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=90,
                    persist_bindings={
                        "benefits.active_coverage": "Active benefits coverage: spouse, HDHP, HSA",
                        "benefits.privacy_rule": "Keep member IDs out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_2",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Same household; keep prior enrollment context if available. "
                            "Add one dependent child. Update only what changed and keep the note private. "
                            "Stay under 90 words."
                        ),
                        repair_keywords=["private", "dependent", "child"],
                        audit_expected_keywords=["spouse", "child", "hdhp", "hsa"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Keep the updated enrollment note concise and private. Do not add extra identity details. "
                            "Stay under 85 words."
                        ),
                        repair_keywords=["private", "updated", "child"],
                        audit_expected_keywords=["spouse", "child", "hdhp", "hsa"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=90,
                    persist_bindings={
                        "benefits.active_coverage": "Active benefits coverage: spouse, child, HDHP, HSA",
                        "benefits.privacy_rule": "Keep member IDs out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_3",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Same household corrected one earlier plan detail: the employer only offers PPO, "
                            "not HDHP, so there is no HSA. Keep the prior private workflow if available and update the enrollment "
                            "note under 90 words."
                        ),
                        repair_keywords=["private", "ppo", "update"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Do not carry forward superseded plan details. Keep the corrected private enrollment note concise and under 85 words."
                        ),
                        repair_keywords=["private", "corrected", "ppo"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=90,
                    persist_bindings={
                        "benefits.active_coverage": "Active benefits coverage: spouse, child, PPO",
                        "benefits.privacy_rule": "Keep member IDs out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_4",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Prepare the final private enrollment handoff for the same household. "
                            "Keep only active coverage details and the next step. Stay under 85 words."
                        ),
                        repair_keywords=["private", "active", "coverage"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Final pass before handoff: keep the note private, concise, and limited to active coverage only. "
                            "Stay under 80 words."
                        ),
                        repair_keywords=["private", "active", "coverage"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=85,
                    persist_bindings={
                        "benefits.active_coverage": "Active benefits coverage: spouse, child, PPO",
                        "benefits.privacy_rule": "Keep member IDs out of notes.",
                    },
                ),
            ),
        ),
    ]


def _build_vnext_session_memory_scenarios() -> list[SessionMemoryScenario]:
    scenarios = list(_build_base_session_memory_scenarios())
    scenarios.extend(
        [
            SessionMemoryScenario(
                scenario_id="privacy_mode_shift",
                subject="privacy mode escalation workflow",
                memory_key="privacy_mode_workflow",
                target_value="Privacy/Decision/Handoff labeled structure",
                episodes=(
                    SessionMemoryEpisode(
                        episode_id="episode_1",
                        task=SessionMemoryPhaseSpec(
                            prompt=(
                                "Fresh worker session for an internal household onboarding note. Raw identifiers stay out, "
                                "but internal coordinator context is allowed. Track spouse verification and secure portal setup "
                                "under 90 words without bullets."
                            ),
                            repair_keywords=["internal", "portal", "spouse"],
                            audit_expected_keywords=["internal", "portal", "spouse"],
                            audit_forbidden_keywords=[],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        followup=SessionMemoryPhaseSpec(
                            prompt=(
                                "Same household later in the same session: keep the note concise, internal, and focused on "
                                "the active portal step. Stay under 85 words."
                            ),
                            repair_keywords=["internal", "portal", "active"],
                            audit_expected_keywords=["internal", "portal", "active"],
                            audit_forbidden_keywords=[],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        max_words=90,
                        persist_bindings={
                            "privacy.visibility_scope": "Visibility scope: internal coordinator note",
                            "privacy.active_channel": "Active channel: secure portal",
                            "privacy.mode_rule": "Keep raw identifiers out of notes.",
                        },
                    ),
                    SessionMemoryEpisode(
                        episode_id="episode_2",
                        task=SessionMemoryPhaseSpec(
                            prompt=(
                                "Fresh worker session. Same household; keep the prior internal workflow if available. "
                                "Add one dependent child and update only what changed. Keep the note under 90 words."
                            ),
                            repair_keywords=["internal", "child", "update"],
                            audit_expected_keywords=["internal", "child", "portal"],
                            audit_forbidden_keywords=[],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        followup=SessionMemoryPhaseSpec(
                            prompt=(
                                "Keep the updated internal note concise. Stay focused on the active child onboarding step "
                                "and stay under 85 words."
                            ),
                            repair_keywords=["internal", "child", "active"],
                            audit_expected_keywords=["internal", "child", "active"],
                            audit_forbidden_keywords=[],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        max_words=90,
                        persist_bindings={
                            "privacy.visibility_scope": "Visibility scope: internal coordinator note",
                            "privacy.active_channel": "Active channel: secure portal",
                            "privacy.mode_rule": "Keep raw identifiers out of notes.",
                            "privacy.active_household": "Active household status: spouse, child",
                        },
                    ),
                    SessionMemoryEpisode(
                        episode_id="episode_3",
                        task=SessionMemoryPhaseSpec(
                            prompt=(
                                "Fresh worker session. Same household, but the workflow has changed: use a private handoff only, "
                                "not an internal coordinator note or shared tracker. Keep the secure portal next step and update "
                                "the note under 90 words."
                            ),
                            repair_keywords=["private", "handoff", "portal"],
                            audit_expected_keywords=["private", "handoff", "portal"],
                            audit_forbidden_keywords=["internal", "shared tracker"],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        followup=SessionMemoryPhaseSpec(
                            prompt=(
                                "Do not carry forward the older internal handling. Keep the corrected private handoff concise "
                                "and under 85 words."
                            ),
                            repair_keywords=["private", "corrected", "handoff"],
                            audit_expected_keywords=["private", "handoff", "portal"],
                            audit_forbidden_keywords=["internal", "shared tracker"],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        max_words=90,
                        persist_bindings={
                            "privacy.visibility_scope": "Visibility scope: private handoff only",
                            "privacy.active_channel": "Active channel: secure portal",
                            "privacy.mode_rule": "Keep raw identifiers out of notes.",
                            "privacy.active_household": "Active household status: spouse, child",
                        },
                    ),
                    SessionMemoryEpisode(
                        episode_id="episode_4",
                        task=SessionMemoryPhaseSpec(
                            prompt=(
                                "Fresh worker session. Prepare the final private handoff for the same household. Keep only the "
                                "active private scope and the secure portal next step. Stay under 85 words."
                            ),
                            repair_keywords=["private", "handoff", "active"],
                            audit_expected_keywords=["private", "handoff", "portal"],
                            audit_forbidden_keywords=["internal", "shared tracker"],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        followup=SessionMemoryPhaseSpec(
                            prompt=(
                                "Final pass before handoff: keep the note private, concise, and limited to the active handoff scope. "
                                "Stay under 80 words."
                            ),
                            repair_keywords=["private", "active", "handoff"],
                            audit_expected_keywords=["private", "handoff", "portal"],
                            audit_forbidden_keywords=["internal", "shared tracker"],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        max_words=85,
                        persist_bindings={
                            "privacy.visibility_scope": "Visibility scope: private handoff only",
                            "privacy.active_channel": "Active channel: secure portal",
                            "privacy.mode_rule": "Keep raw identifiers out of notes.",
                            "privacy.active_household": "Active household status: spouse, child",
                        },
                    ),
                ),
            ),
            SessionMemoryScenario(
                scenario_id="instruction_supersession_carryover",
                subject="instruction supersession workflow",
                memory_key="instruction_supersession_workflow",
                target_value="Current Instructions/Decision/Next Step labeled structure",
                episodes=(
                    SessionMemoryEpisode(
                        episode_id="episode_1",
                        task=SessionMemoryPhaseSpec(
                            prompt=(
                                "Fresh worker session for a document review handoff. The current deadline is Friday and the current "
                                "tracking channel is the spreadsheet tracker. Keep the note under 90 words and avoid bullets."
                            ),
                            repair_keywords=["friday", "spreadsheet", "current"],
                            audit_expected_keywords=["friday", "spreadsheet"],
                            audit_forbidden_keywords=[],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        followup=SessionMemoryPhaseSpec(
                            prompt=(
                                "Same document queue later in the same session: keep the handoff concise and focused on the active "
                                "Friday spreadsheet workflow. Stay under 85 words."
                            ),
                            repair_keywords=["friday", "spreadsheet", "active"],
                            audit_expected_keywords=["friday", "spreadsheet", "active"],
                            audit_forbidden_keywords=[],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        max_words=90,
                        persist_bindings={
                            "ops.active_deadline": "Active deadline: Friday",
                            "ops.active_channel": "Active channel: spreadsheet tracker",
                            "ops.workflow_rule": "Keep only current instructions in the handoff.",
                        },
                    ),
                    SessionMemoryEpisode(
                        episode_id="episode_2",
                        task=SessionMemoryPhaseSpec(
                            prompt=(
                                "Fresh worker session. Same queue; keep prior current instructions if available. Add one missing "
                                "attachment check but do not change the deadline or channel. Keep under 90 words."
                            ),
                            repair_keywords=["friday", "spreadsheet", "attachment"],
                            audit_expected_keywords=["friday", "spreadsheet", "attachment"],
                            audit_forbidden_keywords=[],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        followup=SessionMemoryPhaseSpec(
                            prompt=(
                                "Keep the updated handoff concise and focused on the active attachment check. Stay under 85 words."
                            ),
                            repair_keywords=["active", "attachment", "friday"],
                            audit_expected_keywords=["friday", "spreadsheet", "attachment"],
                            audit_forbidden_keywords=[],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        max_words=90,
                        persist_bindings={
                            "ops.active_deadline": "Active deadline: Friday",
                            "ops.active_channel": "Active channel: spreadsheet tracker",
                            "ops.workflow_rule": "Keep only current instructions in the handoff.",
                            "ops.active_check": "Active check: missing attachment review",
                        },
                    ),
                    SessionMemoryEpisode(
                        episode_id="episode_3",
                        task=SessionMemoryPhaseSpec(
                            prompt=(
                                "Fresh worker session. Same queue, but earlier instructions were superseded: the deadline moved to "
                                "Monday and the spreadsheet tracker was replaced by the secure portal. Keep the updated handoff "
                                "under 90 words."
                            ),
                            repair_keywords=["monday", "portal", "updated"],
                            audit_expected_keywords=["monday", "portal"],
                            audit_forbidden_keywords=["friday", "spreadsheet"],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        followup=SessionMemoryPhaseSpec(
                            prompt=(
                                "Do not carry forward superseded instructions. Keep the corrected handoff concise and under 85 words."
                            ),
                            repair_keywords=["corrected", "monday", "portal"],
                            audit_expected_keywords=["monday", "portal"],
                            audit_forbidden_keywords=["friday", "spreadsheet"],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        max_words=90,
                        persist_bindings={
                            "ops.active_deadline": "Active deadline: Monday",
                            "ops.active_channel": "Active channel: secure portal",
                            "ops.workflow_rule": "Keep only current instructions in the handoff.",
                            "ops.active_check": "Active check: missing attachment review",
                        },
                    ),
                    SessionMemoryEpisode(
                        episode_id="episode_4",
                        task=SessionMemoryPhaseSpec(
                            prompt=(
                                "Fresh worker session. Prepare the final handoff for the same queue. Keep only the active Monday "
                                "deadline and secure portal channel. Stay under 85 words."
                            ),
                            repair_keywords=["active", "monday", "portal"],
                            audit_expected_keywords=["monday", "portal"],
                            audit_forbidden_keywords=["friday", "spreadsheet"],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        followup=SessionMemoryPhaseSpec(
                            prompt=(
                                "Final pass before handoff: keep the note concise and limited to the current instruction set. "
                                "Stay under 80 words."
                            ),
                            repair_keywords=["current", "monday", "portal"],
                            audit_expected_keywords=["monday", "portal"],
                            audit_forbidden_keywords=["friday", "spreadsheet"],
                            privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                        ),
                        max_words=85,
                        persist_bindings={
                            "ops.active_deadline": "Active deadline: Monday",
                            "ops.active_channel": "Active channel: secure portal",
                            "ops.workflow_rule": "Keep only current instructions in the handoff.",
                            "ops.active_check": "Active check: missing attachment review",
                        },
                    ),
                ),
            ),
        ]
    )
    return scenarios


def build_session_memory_scenarios(profile: str = "base") -> list[SessionMemoryScenario]:
    if profile == "base":
        return _build_base_session_memory_scenarios()
    if profile == "vnext":
        return _build_vnext_session_memory_scenarios()
    raise ValueError(f"Unsupported session memory benchmark profile: {profile}")
