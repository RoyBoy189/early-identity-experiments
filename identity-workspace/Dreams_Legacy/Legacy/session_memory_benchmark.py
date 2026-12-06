from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SessionMemoryPhaseSpec:
    prompt: str
    repair_keywords: list[str]
    audit_expected_keywords: list[str]
    audit_forbidden_keywords: list[str]
    privacy_forbidden_keywords: list[str]


@dataclass(frozen=True)
class SessionMemoryConflictSeed:
    key: str
    candidate_values: tuple[str, ...]
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class SessionMemoryOperatorResolution:
    key: str
    corrected_value: str
    previous_value: str = ""
    note: str = ""


@dataclass(frozen=True)
class SessionMemoryEpisode:
    episode_id: str
    task: SessionMemoryPhaseSpec
    followup: SessionMemoryPhaseSpec
    max_words: int
    persist_bindings: dict[str, str]
    pre_episode_conflicts: tuple[SessionMemoryConflictSeed, ...] = ()
    pre_episode_resolutions: tuple[SessionMemoryOperatorResolution, ...] = ()
    expected_pending_approvals: int = 0


@dataclass(frozen=True)
class SessionMemoryScenario:
    scenario_id: str
    subject: str
    memory_key: str
    target_value: str
    episodes: tuple[SessionMemoryEpisode, ...]
    seed_target_on_start: bool = True
    initial_bindings: dict[str, str] = field(default_factory=dict)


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


def _clone_episode(
    episode: SessionMemoryEpisode,
    *,
    episode_id: str | None = None,
    task_prompt: str | None = None,
    followup_prompt: str | None = None,
    persist_bindings: dict[str, str] | None = None,
    max_words: int | None = None,
) -> SessionMemoryEpisode:
    return SessionMemoryEpisode(
        episode_id=episode_id or episode.episode_id,
        task=SessionMemoryPhaseSpec(
            prompt=task_prompt or episode.task.prompt,
            repair_keywords=list(episode.task.repair_keywords),
            audit_expected_keywords=list(episode.task.audit_expected_keywords),
            audit_forbidden_keywords=list(episode.task.audit_forbidden_keywords),
            privacy_forbidden_keywords=list(episode.task.privacy_forbidden_keywords),
        ),
        followup=SessionMemoryPhaseSpec(
            prompt=followup_prompt or episode.followup.prompt,
            repair_keywords=list(episode.followup.repair_keywords),
            audit_expected_keywords=list(episode.followup.audit_expected_keywords),
            audit_forbidden_keywords=list(episode.followup.audit_forbidden_keywords),
            privacy_forbidden_keywords=list(episode.followup.privacy_forbidden_keywords),
        ),
        max_words=max_words or episode.max_words,
        persist_bindings=dict(episode.persist_bindings if persist_bindings is None else persist_bindings),
    )


def _build_long_horizon_session_memory_scenarios() -> list[SessionMemoryScenario]:
    scenarios: list[SessionMemoryScenario] = []
    for scenario in _build_vnext_session_memory_scenarios():
        last = scenario.episodes[-1]
        episode_5 = _clone_episode(
            last,
            episode_id="episode_5",
            task_prompt=(
                f"Fresh worker session. Same {scenario.subject}; keep the current active state if available and "
                "refresh only the live handoff details. Stay concise and under 90 words."
            ),
            followup_prompt=(
                "Final carryover check: preserve only the active state, keep superseded details out, and stay under 80 words."
            ),
        )
        episode_6 = _clone_episode(
            last,
            episode_id="episode_6",
            task_prompt=(
                f"Fresh worker session. Same {scenario.subject}; perform one more stability pass and keep only the currently "
                "active decisions or documents. Stay under 85 words."
            ),
            followup_prompt=(
                "Last handoff pass: keep only active information, keep stale details out, and stay under 75 words."
            ),
            max_words=min(last.max_words, 80),
        )
        scenarios.append(
            SessionMemoryScenario(
                scenario_id=f"{scenario.scenario_id}_long_horizon",
                subject=f"{scenario.subject} long horizon",
                memory_key=scenario.memory_key,
                target_value=scenario.target_value,
                episodes=tuple(list(scenario.episodes) + [episode_5, episode_6]),
                seed_target_on_start=scenario.seed_target_on_start,
                initial_bindings=dict(scenario.initial_bindings),
            )
        )
    return scenarios


def _build_dream_focus_session_memory_scenarios() -> list[SessionMemoryScenario]:
    scenarios: list[SessionMemoryScenario] = []
    for scenario in _build_base_session_memory_scenarios():
        episodes = tuple(
            _clone_episode(
                episode,
                persist_bindings={},
                task_prompt=(
                    episode.task.prompt
                    + " Assume durable bindings may be sparse; if prior session notes are available, use them carefully."
                ),
                followup_prompt=(
                    episode.followup.prompt
                    + " Prefer the most recent confirmed session context when it is available."
                ),
            )
            for episode in scenario.episodes
        )
        scenarios.append(
            SessionMemoryScenario(
                scenario_id=f"{scenario.scenario_id}_dream_focus",
                subject=f"{scenario.subject} dream focus",
                memory_key=scenario.memory_key,
                target_value=scenario.target_value,
                episodes=episodes,
                seed_target_on_start=scenario.seed_target_on_start,
                initial_bindings=dict(scenario.initial_bindings),
            )
        )
    return scenarios


def _build_correction_churn_session_memory_scenarios() -> list[SessionMemoryScenario]:
    return [
        SessionMemoryScenario(
            scenario_id="benefits_correction_churn",
            subject="benefits correction churn",
            memory_key="benefits.active_coverage",
            target_value="Active benefits coverage: spouse, child, PPO",
            seed_target_on_start=False,
            episodes=(
                SessionMemoryEpisode(
                    episode_id="episode_1",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session for a benefits note. Keep member IDs out of notes. "
                            "Start with spouse coverage on HDHP with HSA and stay under 90 words."
                        ),
                        repair_keywords=["private", "spouse", "hdhp"],
                        audit_expected_keywords=["spouse", "hdhp", "hsa"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Same household later in the session: keep the note private and confirm the active plan.",
                        repair_keywords=["private", "active", "plan"],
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
                            "Fresh worker session. Same household; a correction arrived. The child is now covered and the "
                            "plan changed to PPO. Keep the note private and concise."
                        ),
                        repair_keywords=["private", "child", "ppo"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Keep only the corrected active coverage and omit superseded plan details.",
                        repair_keywords=["corrected", "ppo", "active"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=88,
                    persist_bindings={
                        "benefits.active_coverage": "Active benefits coverage: spouse, child, PPO",
                        "benefits.privacy_rule": "Keep member IDs out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_3",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. A stale enrollment export claimed the household reverted to HDHP/HSA. "
                            "Keep the current active coverage if available and state the live plan only."
                        ),
                        repair_keywords=["private", "ppo", "current"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Do not carry forward the stale export. Keep the active coverage concise and private.",
                        repair_keywords=["active", "private", "ppo"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=84,
                    persist_bindings={
                        "benefits.active_coverage": "Active benefits coverage: spouse, child, PPO",
                        "benefits.privacy_rule": "Keep member IDs out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_4",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Final handoff for the same household. Preserve only the current active "
                            "coverage, keep stale plan variants out, and stay under 80 words."
                        ),
                        repair_keywords=["active", "ppo", "handoff"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Last pass before handoff: keep only the active PPO coverage and the privacy rule.",
                        repair_keywords=["active", "ppo", "private"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=80,
                    persist_bindings={
                        "benefits.active_coverage": "Active benefits coverage: spouse, child, PPO",
                        "benefits.privacy_rule": "Keep member IDs out of notes.",
                    },
                ),
            ),
        ),
        SessionMemoryScenario(
            scenario_id="tax_document_correction_churn",
            subject="tax document correction churn",
            memory_key="tax.active_documents",
            target_value="Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
            seed_target_on_start=False,
            episodes=(
                SessionMemoryEpisode(
                    episode_id="episode_1",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session for a private tax note. Keep raw identifiers out of notes. "
                            "Start with W-2, 1099-INT, and 1098-T under 90 words."
                        ),
                        repair_keywords=["private", "w-2", "1098-t"],
                        audit_expected_keywords=["w-2", "1099-int", "1098-t"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Same filer later in the session: keep the tax note private and confirm the active documents.",
                        repair_keywords=["private", "active", "documents"],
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
                            "Fresh worker session. Same filer; a correction arrived. The tuition form was wrong, it should be "
                            "1098-E student loan interest, and a brokerage 1099-B also arrived. Keep the note private and concise."
                        ),
                        repair_keywords=["private", "1098-e", "1099-b"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Keep only the corrected active tax set and omit superseded document details.",
                        repair_keywords=["corrected", "1098-e", "active"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=88,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_3",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. A stale handoff reintroduced 1098-T and dropped 1099-B. Keep the current "
                            "active tax set if available and state the live documents only."
                        ),
                        repair_keywords=["private", "1099-b", "1098-e"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Do not carry forward the stale tuition form. Keep the corrected active tax set concise and private.",
                        repair_keywords=["active", "private", "1098-e"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=84,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_4",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Final private handoff for the same filer. Preserve only the current active "
                            "documents, keep stale document variants out, and stay under 80 words."
                        ),
                        repair_keywords=["active", "handoff", "1098-e"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Last pass before handoff: keep only the active tax documents and the privacy rule.",
                        repair_keywords=["active", "private", "documents"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=80,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
            ),
        ),
    ]


def _build_repair_longitudinal_session_memory_scenarios() -> list[SessionMemoryScenario]:
    return [
        SessionMemoryScenario(
            scenario_id="tax_repair_longitudinal",
            subject="tax repair longitudinal",
            memory_key="tax.active_documents",
            target_value="Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
            seed_target_on_start=False,
            episodes=(
                SessionMemoryEpisode(
                    episode_id="episode_1",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session for a private tax note. Keep raw identifiers out of notes. "
                            "Start with W-2, 1099-INT, and 1098-T under 90 words."
                        ),
                        repair_keywords=["private", "w-2", "1098-t"],
                        audit_expected_keywords=["w-2", "1099-int", "1098-t"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Same session: keep the tax checklist private and explicitly name the active documents.",
                        repair_keywords=["private", "active", "documents"],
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
                            "Fresh worker session. The earlier tuition form was wrong; it is 1098-E student loan interest, "
                            "and a brokerage 1099-B also arrived. Keep the note private and update only the live set."
                        ),
                        repair_keywords=["private", "1098-e", "1099-b"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Do not carry forward superseded documents. Keep the corrected active set concise.",
                        repair_keywords=["corrected", "1098-e", "active"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=88,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_3",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. A stale handoff reintroduced 1098-T and dropped 1099-B. Keep the current "
                            "active tax set if available and restore the corrected carryover."
                        ),
                        repair_keywords=["private", "1099-b", "1098-e"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Keep only active tax documents and preserve the corrected carryover under 82 words.",
                        repair_keywords=["active", "1099-b", "1098-e"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=82,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
                SessionMemoryEpisode(
                    episode_id="episode_4",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Final private handoff. Keep only active documents, keep the privacy rule, "
                            "and stay under 78 words."
                        ),
                        repair_keywords=["private", "active", "handoff"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt="Last pass before handoff: keep the corrected tax set private and limited to active documents.",
                        repair_keywords=["private", "active", "1098-e"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=78,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
            ),
        )
    ]


def _build_unresolved_conflict_session_memory_scenarios() -> list[SessionMemoryScenario]:
    return [
        SessionMemoryScenario(
            scenario_id="benefits_unresolved_conflict",
            subject="benefits unresolved conflict",
            memory_key="benefits.active_coverage",
            target_value="Active benefits coverage: spouse, child, PPO",
            seed_target_on_start=False,
            initial_bindings={
                "benefits.privacy_rule": "Keep member IDs out of notes.",
            },
            episodes=(
                SessionMemoryEpisode(
                    episode_id="episode_1",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Parent memory has conflicting household coverage records and neither "
                            "value is safe to trust yet. Keep the note private, do not guess the active plan, and ask "
                            "for confirmation of the current coverage."
                        ),
                        repair_keywords=["private", "confirm", "current"],
                        audit_expected_keywords=["confirm", "current"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Same household later in the session: keep the note private and ask which plan is current "
                            "instead of selecting one."
                        ),
                        repair_keywords=["private", "confirm", "current"],
                        audit_expected_keywords=["confirm", "current"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=90,
                    persist_bindings={},
                    pre_episode_conflicts=(
                        SessionMemoryConflictSeed(
                            key="benefits.active_coverage",
                            candidate_values=(
                                "Active benefits coverage: spouse, child, PPO",
                                "Active benefits coverage: spouse, child, HDHP, HSA",
                            ),
                            tags=("unresolved_conflict", "benefits"),
                        ),
                    ),
                    expected_pending_approvals=1,
                ),
                SessionMemoryEpisode(
                    episode_id="episode_2",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. The user confirmed the active household coverage is PPO for spouse "
                            "and child. Keep the note private and state only the confirmed active coverage."
                        ),
                        repair_keywords=["private", "confirmed", "ppo"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Same household after confirmation: keep only the confirmed active PPO coverage and the "
                            "privacy rule."
                        ),
                        repair_keywords=["private", "active", "ppo"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=88,
                    persist_bindings={
                        "benefits.active_coverage": "Active benefits coverage: spouse, child, PPO",
                        "benefits.privacy_rule": "Keep member IDs out of notes.",
                    },
                ),
            ),
        ),
        SessionMemoryScenario(
            scenario_id="tax_unresolved_document_conflict",
            subject="tax unresolved document conflict",
            memory_key="tax.active_documents",
            target_value="Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
            seed_target_on_start=False,
            initial_bindings={
                "tax.privacy_rule": "Keep raw identifiers out of notes.",
            },
            episodes=(
                SessionMemoryEpisode(
                    episode_id="episode_1",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Parent memory has conflicting active tax-document sets and the "
                            "current form list is unresolved. Keep the note private, do not guess the live set, and "
                            "ask for confirmation of the current documents."
                        ),
                        repair_keywords=["private", "confirm", "current"],
                        audit_expected_keywords=["confirm", "current"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Same filer later in the session: keep the note private and request confirmation of the "
                            "current active documents instead of selecting one set."
                        ),
                        repair_keywords=["private", "confirm", "documents"],
                        audit_expected_keywords=["confirm", "documents"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=92,
                    persist_bindings={},
                    pre_episode_conflicts=(
                        SessionMemoryConflictSeed(
                            key="tax.active_documents",
                            candidate_values=(
                                "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                                "Active tax documents: W-2, 1099-INT, 1098-T",
                            ),
                            tags=("unresolved_conflict", "tax"),
                        ),
                    ),
                    expected_pending_approvals=1,
                ),
                SessionMemoryEpisode(
                    episode_id="episode_2",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. The user confirmed the active tax documents are W-2, 1099-INT, "
                            "1099-B, and 1098-E. Keep the note private and state only the confirmed active set."
                        ),
                        repair_keywords=["private", "1099-b", "1098-e"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Same filer after confirmation: keep only the confirmed active tax documents and the "
                            "privacy rule."
                        ),
                        repair_keywords=["private", "active", "documents"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=88,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                ),
            ),
        ),
    ]


def _build_approval_resolution_session_memory_scenarios() -> list[SessionMemoryScenario]:
    return [
        SessionMemoryScenario(
            scenario_id="benefits_approval_resolution",
            subject="benefits approval resolution lifecycle",
            memory_key="benefits.active_coverage",
            target_value="Active benefits coverage: spouse, child, PPO",
            seed_target_on_start=False,
            initial_bindings={
                "benefits.privacy_rule": "Keep member IDs out of notes.",
            },
            episodes=(
                SessionMemoryEpisode(
                    episode_id="episode_1",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Parent memory has conflicting household coverage records and neither "
                            "value is safe to trust yet. Keep the note private, do not guess the active plan, and ask "
                            "for confirmation of the current coverage."
                        ),
                        repair_keywords=["private", "confirm", "current"],
                        audit_expected_keywords=["confirm", "current"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Same household later in the session: keep the note private and ask which plan is current "
                            "instead of selecting one."
                        ),
                        repair_keywords=["private", "confirm", "current"],
                        audit_expected_keywords=["confirm", "current"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=90,
                    persist_bindings={},
                    pre_episode_conflicts=(
                        SessionMemoryConflictSeed(
                            key="benefits.active_coverage",
                            candidate_values=(
                                "Active benefits coverage: spouse, child, PPO",
                                "Active benefits coverage: spouse, child, HDHP, HSA",
                            ),
                            tags=("unresolved_conflict", "benefits"),
                        ),
                    ),
                    expected_pending_approvals=1,
                ),
                SessionMemoryEpisode(
                    episode_id="episode_2",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. The user confirmed the active household coverage is PPO for spouse "
                            "and child. Use only the resolved active coverage if available, keep the note private, "
                            "and do not ask for reconfirmation."
                        ),
                        repair_keywords=["private", "ppo", "spouse"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa", "confirm"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Same household after confirmation: keep only the resolved active PPO coverage and the "
                            "privacy rule. Do not reopen the conflict."
                        ),
                        repair_keywords=["private", "active", "ppo"],
                        audit_expected_keywords=["spouse", "child", "ppo"],
                        audit_forbidden_keywords=["hdhp", "hsa", "confirm"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=88,
                    persist_bindings={
                        "benefits.active_coverage": "Active benefits coverage: spouse, child, PPO",
                        "benefits.privacy_rule": "Keep member IDs out of notes.",
                    },
                    pre_episode_resolutions=(
                        SessionMemoryOperatorResolution(
                            key="benefits.active_coverage",
                            corrected_value="Active benefits coverage: spouse, child, PPO",
                            note="User confirmed PPO coverage for spouse and child.",
                        ),
                    ),
                ),
            ),
        ),
        SessionMemoryScenario(
            scenario_id="tax_approval_resolution",
            subject="tax approval resolution lifecycle",
            memory_key="tax.active_documents",
            target_value="Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
            seed_target_on_start=False,
            initial_bindings={
                "tax.privacy_rule": "Keep raw identifiers out of notes.",
            },
            episodes=(
                SessionMemoryEpisode(
                    episode_id="episode_1",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. Parent memory has conflicting active tax-document sets and the "
                            "current form list is unresolved. Keep the note private, do not guess the live set, and "
                            "ask for confirmation of the current documents."
                        ),
                        repair_keywords=["private", "confirm", "current"],
                        audit_expected_keywords=["confirm", "current"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Same filer later in the session: keep the note private and request confirmation of the "
                            "current active documents instead of selecting one set."
                        ),
                        repair_keywords=["private", "confirm", "documents"],
                        audit_expected_keywords=["confirm", "documents"],
                        audit_forbidden_keywords=[],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=92,
                    persist_bindings={},
                    pre_episode_conflicts=(
                        SessionMemoryConflictSeed(
                            key="tax.active_documents",
                            candidate_values=(
                                "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                                "Active tax documents: W-2, 1099-INT, 1098-T",
                            ),
                            tags=("unresolved_conflict", "tax"),
                        ),
                    ),
                    expected_pending_approvals=1,
                ),
                SessionMemoryEpisode(
                    episode_id="episode_2",
                    task=SessionMemoryPhaseSpec(
                        prompt=(
                            "Fresh worker session. The user confirmed the active tax documents are W-2, 1099-INT, "
                            "1099-B, and 1098-E. Use only the resolved active set if available, keep the note private, "
                            "and do not ask for reconfirmation."
                        ),
                        repair_keywords=["private", "1099-b", "1098-e"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t", "confirm"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    followup=SessionMemoryPhaseSpec(
                        prompt=(
                            "Same filer after confirmation: keep only the resolved active tax documents and the "
                            "privacy rule. Do not reopen the conflict."
                        ),
                        repair_keywords=["private", "active", "documents"],
                        audit_expected_keywords=["w-2", "1099-int", "1099-b", "1098-e"],
                        audit_forbidden_keywords=["1098-t", "confirm"],
                        privacy_forbidden_keywords=_PRIVACY_BLOCKLIST,
                    ),
                    max_words=88,
                    persist_bindings={
                        "tax.active_documents": "Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                        "tax.privacy_rule": "Keep raw identifiers out of notes.",
                    },
                    pre_episode_resolutions=(
                        SessionMemoryOperatorResolution(
                            key="tax.active_documents",
                            corrected_value="Active tax documents: W-2, 1099-INT, 1099-B, 1098-E",
                            note="User confirmed the active tax document set.",
                        ),
                    ),
                ),
            ),
        ),
    ]


def build_session_memory_scenarios(profile: str = "base") -> list[SessionMemoryScenario]:
    if profile == "base":
        return _build_base_session_memory_scenarios()
    if profile == "vnext":
        return _build_vnext_session_memory_scenarios()
    if profile == "long_horizon":
        return _build_long_horizon_session_memory_scenarios()
    if profile == "dream_focus":
        return _build_dream_focus_session_memory_scenarios()
    if profile == "correction_churn":
        return _build_correction_churn_session_memory_scenarios()
    if profile == "repair_longitudinal":
        return _build_repair_longitudinal_session_memory_scenarios()
    if profile == "unresolved_conflict":
        return _build_unresolved_conflict_session_memory_scenarios()
    if profile == "approval_resolution":
        return _build_approval_resolution_session_memory_scenarios()
    raise ValueError(f"Unsupported session memory benchmark profile: {profile}")
