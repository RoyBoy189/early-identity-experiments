import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from Dreams_Legacy.Legacy import (  # noqa: E402
    ActionProposal,
    CandidateMemory,
    LegacyCandidateMemoryStore,
    LegacyCommitEngine,
    LegacyDreamService,
    LegacyEventIngestor,
    LegacyEventType,
    LegacyExecutionBroker,
    LegacyExecutionMode,
    LegacyGoal,
    LegacyGoalType,
    LegacyPlanner,
    LegacyPolicyEngine,
    LegacySupervisor,
    ParentMemoryKind,
    ParentMemoryPrivacy,
    ParentMemorySpine,
    ParentMemoryVerification,
    ThinHybridRuntime,
)


class TestLegacySupervisor(unittest.TestCase):
    def _make_workspace_json_path(self) -> Path:
        path = ROOT / "logs" / f"legacy_supervisor_test_{uuid.uuid4().hex[:8]}.json"
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        self.addCleanup(lambda: Path(f"{path}.bak").unlink(missing_ok=True))
        self.addCleanup(lambda: Path(f"{path}.tmp").unlink(missing_ok=True))
        return path

    def test_ingestor_creates_binding_and_summary_candidates(self):
        ingestor = LegacyEventIngestor()

        result = ingestor.ingest_turn_completion(
            user_id="user-1",
            session_id="sess-1",
            candidate_bindings={"tax_mode": "private"},
            session_summary="Handled a tax privacy review.",
            tags=["tax"],
        )

        self.assertEqual(result.event.event_type, LegacyEventType.TURN_COMPLETED)
        self.assertEqual(len(result.candidate_memories), 2)
        self.assertEqual(result.candidate_memories[0].kind, ParentMemoryKind.BINDING)
        self.assertEqual(result.candidate_memories[1].kind, ParentMemoryKind.SESSION_SUMMARY)

    def test_policy_engine_requires_approval_for_repair_failure(self):
        ingestor = LegacyEventIngestor()
        planner = LegacyPlanner()
        policy = LegacyPolicyEngine()

        result = ingestor.ingest_repair_failure(
            user_id="user-1",
            issue="Repair could not restore missing tax privacy language.",
            memory_keys=["tax_mode"],
        )
        proposals = planner.propose_from_event(result.event)
        decision = policy.evaluate_proposal(proposals[0])

        self.assertFalse(decision.allowed)
        self.assertTrue(decision.approval_required)
        self.assertIn("approval_required", decision.reasons)

    def test_commit_engine_dedupes_existing_binding(self):
        spine = ParentMemorySpine(storage_path=self._make_workspace_json_path())
        existing = spine.upsert_binding(
            user_id="user-1",
            key="tax_mode",
            value="private",
            verification=ParentMemoryVerification.USER_CONFIRMED,
            confidence=0.95,
        )
        store = LegacyCandidateMemoryStore()
        engine = LegacyCommitEngine(spine, store)
        candidate = CandidateMemory.create(
            user_id="user-1",
            kind=ParentMemoryKind.BINDING,
            key="tax_mode",
            value="private",
            confidence=0.9,
        )
        store.stage(candidate)

        item_id, reason = engine.commit_candidate(candidate)

        self.assertEqual(item_id, existing.id)
        self.assertIsNone(reason)
        self.assertEqual(store.get(candidate.candidate_id).resolution_reason, "matched_existing_binding")

    def test_commit_engine_suppresses_conflicting_inferred_candidate(self):
        spine = ParentMemorySpine(storage_path=self._make_workspace_json_path())
        spine.upsert_binding(
            user_id="user-1",
            key="tax_mode",
            value="private",
            verification=ParentMemoryVerification.USER_CONFIRMED,
            confidence=0.95,
        )
        store = LegacyCandidateMemoryStore()
        engine = LegacyCommitEngine(spine, store)
        candidate = CandidateMemory.create(
            user_id="user-1",
            kind=ParentMemoryKind.BINDING,
            key="tax_mode",
            value="shared",
            confidence=0.8,
            verification_status=ParentMemoryVerification.INFERRED,
        )
        store.stage(candidate)

        item_id, reason = engine.commit_candidate(candidate)

        self.assertIsNone(item_id)
        self.assertEqual(reason, "conflicts_with_verified_binding")
        self.assertEqual(store.get(candidate.candidate_id).status.value, "suppressed")

    def test_broker_executes_bound_child_run_and_closes_session(self):
        spine = ParentMemorySpine(storage_path=self._make_workspace_json_path())
        runtime = ThinHybridRuntime(spine)
        runtime.seed_binding(user_id="user-1", key="tax_mode", value="private")
        broker = LegacyExecutionBroker(runtime)
        goal = LegacyGoal.create(
            goal_type=LegacyGoalType.RESOLVE_MEMORY_CONFLICT,
            user_id="user-1",
            summary="Resolve tax memory conflict",
            priority=90,
            source_event_id="evt-1",
            required_memory_keys=["tax_mode"],
        )
        proposal = ActionProposal.create(
            goal=goal,
            trigger_event_ids=["evt-1"],
            reason="Conflict needs bounded review.",
            priority=90,
            execution_mode=LegacyExecutionMode.MAINTENANCE_CHILD_RUN,
            required_memory_keys=["tax_mode"],
            privacy_scope=ParentMemoryPrivacy.PRIVATE,
        )

        record = broker.execute_proposal(
            proposal,
            stable_bindings={"recent_resolution": "kept tax work private"},
            session_summary="Reviewed the tax conflict and kept the workflow private.",
        )

        self.assertEqual(record.status.value, "executed")
        self.assertEqual(spine.active_session_count, 0)
        self.assertIn("recent_resolution", spine.get_user_memory_snapshot("user-1"))

    def test_dream_service_merges_duplicates_and_commits_once(self):
        spine = ParentMemorySpine(storage_path=self._make_workspace_json_path())
        store = LegacyCandidateMemoryStore()
        engine = LegacyCommitEngine(spine, store)
        dream = LegacyDreamService(store, engine)
        for _ in range(3):
            store.stage(
                CandidateMemory.create(
                    user_id="user-1",
                    kind=ParentMemoryKind.BINDING,
                    key="tax_mode",
                    value="private",
                    confidence=0.85,
                )
            )

        result = dream.run_once(user_id="user-1", now=2000.0)

        self.assertTrue(result.executed)
        self.assertEqual(len(result.commit_result.committed_item_ids), 1)
        self.assertEqual(
            len(result.commit_result.suppressed_candidate_ids),
            2,
        )
        self.assertEqual(spine.get_user_memory_snapshot("user-1"), {"tax_mode": "private"})

    def test_supervisor_plans_allowed_dream_proposal_from_scheduled_tick(self):
        spine = ParentMemorySpine(storage_path=self._make_workspace_json_path())
        supervisor = LegacySupervisor(runtime=ThinHybridRuntime(spine))
        for index in range(3):
            supervisor.candidate_store.stage(
                CandidateMemory.create(
                    user_id="user-1",
                    kind=ParentMemoryKind.BINDING,
                    key=f"pref_{index}",
                    value=f"value_{index}",
                    confidence=0.9,
                )
            )
        tick = supervisor.ingestor.ingest_scheduled_tick(
            user_id="user-1",
            payload={"kind": "dream", "dream_due": True},
        )

        decision = supervisor.evaluate_event(tick.event)

        self.assertEqual(len(decision.proposals), 1)
        self.assertEqual(decision.proposals[0].goal.goal_type, LegacyGoalType.CONSOLIDATE_MEMORY)


if __name__ == "__main__":
    unittest.main()
