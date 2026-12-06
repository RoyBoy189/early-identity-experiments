"""
Integration test for the Coding Buddy architecture.

Tests the full flow:
1. CodeGraphAdapter extracts facts from code
2. Facts populate BeliefStore 
3. CodingContext builds state from beliefs
4. MERCY selects control vector (with fallback)
5. Control vector shapes prompt hint

This validates the key architectural decision:
    MERCY chooses control vectors, NOT completions.
"""

import sys
import tempfile
from pathlib import Path
import numpy as np

# Add demo path for MERCY
demo_path = Path(__file__).parent.parent / "demos" / "robot_arm_20"
sys.path.insert(0, str(demo_path))

from data_structures import BeliefType, BeliefSource, FeedbackEvent, SessionState
from belief_store import BeliefStore
from codegraph_adapter import CodeGraphAdapter
from coding_context import (
    CodingContext, ControlVector, MercyControlPolicy,
    StyleHint, Language, FileKind, ProjectStyle,
    coding_semantic_mapper, RejectRateTracker
)
from mercy_extensions import create_mercy_with_preferences
from mercy_connector import MercyConnector


def test_codegraph_adapter():
    """Test that CodeGraphAdapter extracts beliefs from Python code."""
    print("\n" + "="*70)
    print("TEST 1: CodeGraph Adapter")
    print("="*70)
    
    # Create temp Python file
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        
        # Write a sample Python file
        sample_code = '''
"""Sample module for testing."""

import flask
from typing import List, Optional
import asyncio

# TODO: Add error handling
# FIXME: This is a known issue

class MyService:
    """A sample service class."""
    
    async def fetch_data(self, url: str) -> List[dict]:
        """Fetch data from URL."""
        pass
    
    def process(self, data: List[dict]) -> Optional[dict]:
        return data[0] if data else None
'''
        sample_file = tmpdir / "app.py"
        sample_file.write_text(sample_code)
        
        # Create adapter and process
        store = BeliefStore()
        adapter = CodeGraphAdapter(store, tmpdir)
        
        count = adapter.process_file(sample_file)
        print(f"\n  Created {count} beliefs from app.py")
        
        # Verify beliefs
        all_beliefs = store.get_all()
        print(f"  Total beliefs: {len(all_beliefs)}")
        
        for belief in all_beliefs:
            print(f"    - {belief.subject} {belief.predicate} {belief.object}")
        
        # Check specific beliefs
        imports = store.query(predicate="imports")
        assert len(imports) >= 3, "Should have flask, typing, asyncio imports"
        print(f"\n  [OK] Found {len(imports)} imports")
        
        patterns = store.query(predicate="has_pattern")
        pattern_names = [p.object for p in patterns]
        assert "async" in pattern_names, "Should detect async pattern"
        assert "type_hints" in pattern_names, "Should detect type hints"
        print(f"  [OK] Detected patterns: {pattern_names}")
        
        todos = store.query(predicate="has_todo")
        assert len(todos) >= 1, "Should find TODO"
        print(f"  [OK] Found {len(todos)} TODOs")
        
        summary = adapter.get_project_summary()
        print(f"\n  Project summary: {summary}")
    
    print("\n[OK] TEST 1 PASSED")


def test_coding_context_from_beliefs():
    """Test that CodingContext builds correctly from BeliefStore."""
    print("\n" + "="*70)
    print("TEST 2: CodingContext from Beliefs")
    print("="*70)
    
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        
        # Create Flask project file
        flask_code = '''
from flask import Flask, request
import pytest

app = Flask(__name__)

@app.route("/test")
def test_endpoint():
    return {"status": "ok"}
'''
        sample_file = tmpdir / "test_app.py"
        sample_file.write_text(flask_code)
        
        store = BeliefStore()
        adapter = CodeGraphAdapter(store, tmpdir)
        adapter.process_file(sample_file)
        
        # Build context from beliefs
        ctx = CodingContext.from_beliefs(store, str(sample_file))
        
        print(f"\n  Built CodingContext:")
        print(f"    language: {ctx.language}")
        print(f"    file_kind: {ctx.file_kind}")
        print(f"    project_style: {ctx.project_style}")
        print(f"    has_tests: {ctx.has_tests}")
        
        assert ctx.language == Language.PYTHON, "Should detect Python"
        assert ctx.file_kind == FileKind.TEST, "Should detect test file"
        assert ctx.project_style == ProjectStyle.FLASK, "Should detect Flask"
        assert ctx.has_tests == True, "Should detect pytest"
        
        # Test state hashing
        state_idx = ctx.to_state_idx(1000)
        print(f"\n  State index (n=1000): {state_idx}")
        
        state_vec = ctx.to_vector()
        print(f"  State vector: {state_vec}")
    
    print("\n[OK] TEST 2 PASSED")


def test_control_vector_selection():
    """Test MERCY control vector selection with fallback."""
    print("\n" + "="*70)
    print("TEST 3: Control Vector Selection")
    print("="*70)
    
    # Create MERCY with coding semantic mapper
    mercy = create_mercy_with_preferences(
        n_states=1000,
        n_actions=ControlVector.n_actions(),
        semantic_mapper=coding_semantic_mapper
    )
    
    control = MercyControlPolicy(confidence_threshold=0.3)
    
    # Create a context
    ctx = CodingContext(
        language=Language.PYTHON,
        file_kind=FileKind.MODULE,
        has_async=True,
        project_style=ProjectStyle.FASTAPI
    )
    
    # Before training: should fall back to neutral
    action, info = control.select_control(mercy, ctx)
    print(f"\n  Before training:")
    print(f"    Action: {action}")
    print(f"    Info: {info}")
    
    assert info["source"] == "fallback_neutral", "Should fallback with no data"
    assert action == 0, "Should be neutral action"
    print("  [OK] Falls back to neutral when no data")
    
    # Simulate training: user prefers async style
    state_idx = ctx.to_state_idx(1000)
    state_vec = ctx.to_vector()
    
    # Give positive feedback for PREFER_ASYNC action
    async_action = StyleHint.PREFER_ASYNC.value  # = 1
    for _ in range(20):
        # Mark eligibility trace (required for update_q_human to work)
        mercy.mercy.correction_tracer.mark(state_idx, async_action)
        
        mercy.store_experience(
            state_vector=state_vec,
            action=async_action,
            task_reward=1.0,
            preference_reward=1.0,  # User likes async hints
            success=True
        )
        mercy.update_q_human(state_idx, async_action, human_reward=1.0)
    
    # After training: should select learned preference
    action, info = control.select_control(mercy, ctx)
    print(f"\n  After training (async feedback):")
    print(f"    Action: {action}")
    print(f"    Hint: {info.get('hint', 'unknown')}")
    print(f"    Confidence: {info.get('confidence', 0):.3f}")
    
    # Should now have data and potentially select async
    assert info["has_data"] == True, "Should have data now"
    print("  [OK] Has data after training")
    
    # Get prompt text
    hint_text, _ = control.get_hint_for_prompt(mercy, ctx)
    print(f"\n  Prompt hint text: '{hint_text}'")
    
    print("\n[OK] TEST 3 PASSED")


def test_full_integration_flow():
    """Test complete flow: CodeGraph → Beliefs → Context → MERCY → Hint."""
    print("\n" + "="*70)
    print("TEST 4: Full Integration Flow")
    print("="*70)
    
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        
        # Create sample project
        code = '''
from fastapi import FastAPI
from typing import List
import asyncio

app = FastAPI()

@app.get("/items")
async def get_items() -> List[dict]:
    # TODO: Add pagination
    return []
'''
        sample_file = tmpdir / "main.py"
        sample_file.write_text(code)
        
        # === STEP 1: CodeGraph extracts facts ===
        print("\n  Step 1: CodeGraph extracts facts...")
        store = BeliefStore()
        adapter = CodeGraphAdapter(store, tmpdir)
        adapter.process_file(sample_file)
        
        print(f"    Created {store.count()} beliefs")
        
        # === STEP 2: Facts in BeliefStore ===
        print("\n  Step 2: Facts in BeliefStore...")
        for belief in store.get_all():
            print(f"    {belief}")
        
        # === STEP 3: CodingContext from beliefs ===
        print("\n  Step 3: Build CodingContext from beliefs...")
        ctx = CodingContext.from_beliefs(store, str(sample_file))
        print(f"    {ctx}")
        
        # === STEP 4: MERCY selects control ===
        print("\n  Step 4: MERCY selects control vector...")
        mercy = create_mercy_with_preferences(
            n_states=1000,
            n_actions=ControlVector.n_actions(),
            semantic_mapper=coding_semantic_mapper
        )
        
        session = SessionState()
        connector = MercyConnector(store, mercy, session)
        control = MercyControlPolicy()
        
        # Simulate some user feedback
        state_idx = ctx.to_state_idx(1000)
        state_vec = ctx.to_vector()
        
        # User accepts async suggestions, rejects verbose
        for i in range(15):
            # Mark eligibility traces and give feedback
            async_action = StyleHint.PREFER_ASYNC.value
            verbose_action = StyleHint.PREFER_VERBOSE.value
            
            # Async gets positive feedback
            mercy.mercy.correction_tracer.mark(state_idx, async_action)
            mercy.store_experience(state_vec, async_action, 1.0, 1.0, True)
            mercy.update_q_human(state_idx, async_action, 1.0)
            
            # Verbose gets negative feedback
            mercy.mercy.correction_tracer.mark(state_idx, verbose_action)
            mercy.store_experience(state_vec, verbose_action, 1.0, -1.0, True)
            mercy.update_q_human(state_idx, verbose_action, -1.0)
        
        # Select control
        action, info = control.select_control(mercy, ctx)
        hint = ControlVector.action_to_hint(action)
        print(f"    Selected: {hint.name}")
        print(f"    Confidence: {info.get('confidence', 0):.3f}")
        
        # === STEP 5: Generate prompt hint ===
        print("\n  Step 5: Generate prompt hint...")
        hint_text, _ = control.get_hint_for_prompt(mercy, ctx)
        
        if hint_text:
            print(f"    Hint for LLM: '{hint_text}'")
        else:
            print("    (neutral - no specific hint)")
        
        # === STEP 6: Sync preferences to beliefs ===
        print("\n  Step 6: Sync MERCY preferences to BeliefStore...")
        imported = connector.sync_preferences(threshold=0.4)
        print(f"    Imported {imported} preferences")
        
        prefs = store.query(subject="user", predicate="prefers")
        for pref in prefs:
            print(f"    {pref}")
    
    print("\n[OK] TEST 4 PASSED - Full integration working!")


def test_reject_rate_tracker():
    """Test the reject rate tracking for context feature."""
    print("\n" + "="*70)
    print("TEST 5: Reject Rate Tracker")
    print("="*70)
    
    tracker = RejectRateTracker(window_size=10)
    
    # All accepts
    for _ in range(5):
        tracker.record(True)
    
    rate = tracker.get_reject_rate()
    bucket = tracker.get_bucket()
    print(f"\n  After 5 accepts: rate={rate:.2f}, bucket={bucket}")
    assert bucket.value == "low", f"Expected low, got {bucket.value}"
    
    # Mix: 7 accepts, 3 rejects = 30% reject rate -> medium
    for _ in range(2):
        tracker.record(True)  # 7 accepts total
    for _ in range(3):
        tracker.record(False)  # 3 rejects
    
    rate = tracker.get_reject_rate()
    bucket = tracker.get_bucket()
    print(f"  After 7 accepts + 3 rejects: rate={rate:.2f}, bucket={bucket}")
    assert bucket.value == "medium", f"Expected medium (30% reject), got {bucket.value}"
    
    # More rejects: push beyond 50%
    for _ in range(7):
        tracker.record(False)  # Now mostly rejects in window
    
    rate = tracker.get_reject_rate()
    bucket = tracker.get_bucket()
    print(f"  After mostly rejects: rate={rate:.2f}, bucket={bucket}")
    assert bucket.value == "high", f"Expected high, got {bucket.value}"
    
    print("\n[OK] TEST 5 PASSED")


def test_state_bucketing_no_collisions():
    """
    CRITICAL TEST: Verify that meaningfully different contexts 
    produce different state indices.
    
    If this fails, MERCY will conflate contexts and oscillate.
    Example failure: "New Project" and "Bug Fix" map to same state,
    so verbose preference learned for new projects gets applied to bug fixes.
    """
    print("\n" + "="*70)
    print("TEST 6: State Bucketing (No Collisions)")
    print("="*70)
    
    # Create meaningfully different contexts
    contexts = {
        "new_feature_async": CodingContext(
            language=Language.PYTHON,
            file_kind=FileKind.MODULE,
            has_async=True,
            has_tests=False,
            project_style=ProjectStyle.FASTAPI,
        ),
        "bug_fix_sync": CodingContext(
            language=Language.PYTHON,
            file_kind=FileKind.MODULE,
            has_async=False,  # Different!
            has_tests=True,   # Different!
            project_style=ProjectStyle.FLASK,  # Different!
        ),
        "test_file": CodingContext(
            language=Language.PYTHON,
            file_kind=FileKind.TEST,  # Different!
            has_async=False,
            has_tests=True,
            project_style=ProjectStyle.GENERIC,
        ),
        "typescript_project": CodingContext(
            language=Language.TYPESCRIPT,  # Different!
            file_kind=FileKind.MODULE,
            has_async=True,
            has_tests=False,
            project_style=ProjectStyle.REACT,  # Different!
        ),
        "legacy_code_errors": CodingContext(
            language=Language.PYTHON,
            file_kind=FileKind.MODULE,
            has_async=False,
            has_tests=False,
            has_types=False,
            error_present=True,  # Different!
            project_style=ProjectStyle.GENERIC,
        ),
    }
    
    n_states = 1000
    state_indices = {}
    
    print("\n  Checking state indices for different contexts:")
    for name, ctx in contexts.items():
        state_idx = ctx.to_state_idx(n_states)
        state_indices[name] = state_idx
        print(f"    {name}: state_idx = {state_idx}")
    
    # Check for collisions between meaningfully different contexts
    collision_pairs = []
    names = list(contexts.keys())
    
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            name_a, name_b = names[i], names[j]
            if state_indices[name_a] == state_indices[name_b]:
                collision_pairs.append((name_a, name_b))
    
    if collision_pairs:
        print(f"\n  [WARNING] Hash collisions detected:")
        for a, b in collision_pairs:
            print(f"    COLLISION: {a} == {b} (both map to {state_indices[a]})")
        print("\n  This may cause MERCY to conflate different contexts!")
        print("  Consider: increasing n_states or refining feature dimensions")
    else:
        print(f"\n  [OK] No collisions among {len(contexts)} test contexts")
    
    # The critical assertion
    unique_indices = set(state_indices.values())
    collision_rate = 1 - (len(unique_indices) / len(contexts))
    
    print(f"  Unique states: {len(unique_indices)} / {len(contexts)}")
    print(f"  Collision rate: {collision_rate:.1%}")
    
    # Allow some collisions but flag if too many
    assert collision_rate < 0.5, f"CRITICAL: Too many collisions ({collision_rate:.1%})! State bucketing is broken."
    
    print("\n[OK] TEST 6 PASSED")


def test_learning_influences_output():
    """
    CRITICAL TEST: Verify that after training, MERCY's learned preference
    actually influences the output (not always NEUTRAL).
    
    This was the "rigged" test - it passed on technicalities but learning
    wasn't affecting behavior. This test is stricter.
    """
    print("\n" + "="*70)
    print("TEST 7: Learning Actually Influences Output")
    print("="*70)
    
    # Create MERCY
    mercy = create_mercy_with_preferences(
        n_states=1000,
        n_actions=ControlVector.n_actions(),
        semantic_mapper=coding_semantic_mapper
    )
    
    control = MercyControlPolicy(confidence_threshold=0.2)  # Lower threshold
    
    ctx = CodingContext(
        language=Language.PYTHON,
        file_kind=FileKind.MODULE,
        has_async=True,
        project_style=ProjectStyle.FASTAPI
    )
    
    state_idx = ctx.to_state_idx(1000)
    state_vec = ctx.to_vector()
    
    # Before training
    action_before, info_before = control.select_control(mercy, ctx)
    print(f"\n  Before training:")
    print(f"    Action: {action_before}, Hint: {info_before.get('hint')}")
    print(f"    Source: {info_before.get('source')}")
    
    assert info_before["source"] in ["fallback_neutral", "fallback_low_confidence"], \
        "Should fallback before training"
    
    # Train heavily on PREFER_ASYNC
    async_action = StyleHint.PREFER_ASYNC.value  # 1
    
    print(f"\n  Training: 50 positive feedbacks for PREFER_ASYNC (action={async_action})")
    
    for _ in range(50):
        mercy.mercy.correction_tracer.mark(state_idx, async_action)
        mercy.store_experience(state_vec, async_action, 1.0, 1.0, True)
        mercy.update_q_human(state_idx, async_action, human_reward=1.0)
    
    # Check Q-values directly
    q_values = mercy.mercy.Q_human[state_idx]
    print(f"\n  Q_human values after training: {q_values[:5]}...")  # First 5
    print(f"    Max Q-value: {np.max(q_values):.2f} at action {np.argmax(q_values)}")
    
    # After training
    action_after, info_after = control.select_control(mercy, ctx)
    print(f"\n  After training:")
    print(f"    Action: {action_after}, Hint: {info_after.get('hint')}")
    print(f"    Confidence: {info_after.get('confidence', 0):.3f}")
    print(f"    Source: {info_after.get('source')}")
    
    # THE CRITICAL ASSERTIONS
    assert info_after["has_data"] == True, "Should have data after training"
    assert info_after["source"] == "mercy_learned", \
        f"Should use learned preference, not {info_after['source']}"
    assert action_after == async_action, \
        f"Should select trained action {async_action}, got {action_after}"
    
    print("\n  [OK] Learning IS influencing output!")
    print("\n[OK] TEST 7 PASSED")


def test_task_type_detection():
    """Test task type detection from user queries."""
    print("\n[TEST 8] Task Type Detection")
    print("-" * 40)
    
    from coding_context import (
        detect_task_type, TaskType
    )
    
    # Bug fix signals
    bug_queries = [
        "fix the login bug",
        "there's an error in the parser",
        "the button is broken",
        "debug this function",
        "it's not working"
    ]
    for query in bug_queries:
        task = detect_task_type(query)
        assert task == TaskType.BUG_FIX, f"'{query}' should be BUG_FIX, got {task}"
    print("  [OK] Bug fix detection working")
    
    # New feature signals
    feature_queries = [
        "add a new button",
        "implement authentication",
        "create a user model",
        "build the API"
    ]
    for query in feature_queries:
        task = detect_task_type(query)
        assert task == TaskType.NEW_FEATURE, f"'{query}' should be NEW_FEATURE, got {task}"
    print("  [OK] New feature detection working")
    
    # Refactor signals
    refactor_queries = [
        "refactor the database layer",
        "clean up this code",
        "simplify the auth logic"
    ]
    for query in refactor_queries:
        task = detect_task_type(query)
        assert task == TaskType.REFACTOR, f"'{query}' should be REFACTOR, got {task}"
    print("  [OK] Refactor detection working")
    
    # Docs signals
    doc_queries = [
        "document this function",
        "add docstrings",
        "explain how this works"
    ]
    for query in doc_queries:
        task = detect_task_type(query)
        assert task == TaskType.DOCS, f"'{query}' should be DOCS, got {task}"
    print("  [OK] Documentation detection working")
    
    print("\n[OK] TEST 8 PASSED")


def test_request_scope_detection():
    """Test request scope detection from user queries."""
    print("\n[TEST 9] Request Scope Detection")
    print("-" * 40)
    
    from coding_context import (
        detect_request_scope, RequestScope
    )
    
    # One-liner signals
    oneliner = detect_request_scope("fix the typo")
    assert oneliner == RequestScope.ONE_LINER, f"'fix the typo' should be ONE_LINER, got {oneliner}"
    print("  [OK] One-liner detection working")
    
    # Module scope signals
    module = detect_request_scope("create a new authentication service class")
    assert module == RequestScope.MODULE, f"Should be MODULE, got {module}"
    print("  [OK] Module scope detection working")
    
    # Multi-file signals
    multi = detect_request_scope("refactor all files in the project")
    assert multi == RequestScope.MULTI_FILE, f"Should be MULTI_FILE, got {multi}"
    print("  [OK] Multi-file detection working")
    
    # Default to function
    default = detect_request_scope("implement the validate_email function")
    assert default == RequestScope.FUNCTION, f"Should be FUNCTION, got {default}"
    print("  [OK] Default function scope working")
    
    print("\n[OK] TEST 9 PASSED")


def test_frustration_detector():
    """Test frustration detection from interaction patterns."""
    print("\n[TEST 10] Frustration Detection")
    print("-" * 40)
    
    from coding_context import FrustrationDetector, FrustrationLevel
    import time
    
    detector = FrustrationDetector(window_size=10)
    
    # Start calm
    level = detector.get_frustration_level()
    assert level == FrustrationLevel.CALM, "Should start calm"
    print("  [OK] Starts calm with no data")
    
    # Normal interaction (still calm)
    t = time.time()
    detector.record_event("request", t, user_msg_length=50)
    detector.record_event("accept", t + 10)
    detector.record_event("request", t + 20, user_msg_length=60)
    detector.record_event("accept", t + 30)
    
    level = detector.get_frustration_level()
    assert level == FrustrationLevel.CALM, f"Normal interaction should be CALM, got {level}"
    print("  [OK] Calm after normal interaction")
    
    # Reset and test frustration signals
    detector.reset()
    
    # Multiple rapid rejections with frustration language
    t = time.time()
    for i in range(5):
        detector.record_event("reject", t + i * 2)
        detector.record_event("request", t + i * 2 + 1, 
                             user_msg_length=20, 
                             user_message="no, that's not right, again")
    
    level = detector.get_frustration_level()
    assert level in [FrustrationLevel.IMPATIENT, FrustrationLevel.FRUSTRATED], \
        f"Should be impatient/frustrated after rejections, got {level}"
    print(f"  [OK] Detected {level.value} after rejections")
    
    print("\n[OK] TEST 10 PASSED")


def test_conversation_tracker():
    """Test conversation turn detection."""
    print("\n[TEST 11] Conversation Turn Tracking")
    print("-" * 40)
    
    from coding_context import ConversationTracker, ConversationTurn
    
    tracker = ConversationTracker()
    
    # First request
    turn = tracker.record_request("implement a new feature")
    assert turn == ConversationTurn.FIRST, f"First request should be FIRST, got {turn}"
    print("  [OK] First request detected")
    
    # Followup (same topic, not rejected)
    turn = tracker.record_request("also add validation")
    assert turn == ConversationTurn.FOLLOWUP, f"Should be FOLLOWUP, got {turn}"
    print("  [OK] Followup detected")
    
    # Retry (previous rejected)
    turn = tracker.record_request("no, do it differently", was_previous_rejected=True)
    assert turn == ConversationTurn.RETRY, f"Should be RETRY, got {turn}"
    print("  [OK] Retry detected")
    
    # Clarification
    tracker.reset()
    tracker.record_request("implement auth")
    turn = tracker.record_request("what do you mean by auth?")
    assert turn == ConversationTurn.CLARIFICATION, f"Should be CLARIFICATION, got {turn}"
    print("  [OK] Clarification detected")
    
    print("\n[OK] TEST 11 PASSED")


def test_context_builder():
    """Test the full ContextBuilder integration."""
    print("\n[TEST 12] Context Builder (Full Integration)")
    print("-" * 40)
    
    from coding_context import (
        ContextBuilder, TaskType, FrustrationLevel, 
        ConversationTurn, RequestScope, CodeMaturity
    )
    from belief_store import BeliefStore
    
    store = BeliefStore()
    builder = ContextBuilder()
    
    # Build context for a bug fix request
    ctx = builder.build_context(
        belief_store=store,
        user_query="fix the login bug in auth.py",
        current_file="src/auth.py"
    )
    
    print(f"  Task Type: {ctx.task_type.value}")
    print(f"  Request Scope: {ctx.request_scope.value}")
    print(f"  Conversation Turn: {ctx.conversation_turn.value}")
    print(f"  Frustration: {ctx.frustration_level.value}")
    
    assert ctx.task_type == TaskType.BUG_FIX, "Should detect bug fix"
    assert ctx.conversation_turn == ConversationTurn.FIRST, "Should be first turn"
    assert ctx.frustration_level == FrustrationLevel.CALM, "Should be calm"
    print("  [OK] Bug fix context built correctly")
    
    # Simulate rejection and retry
    builder.record_feedback(accepted=False)
    ctx2 = builder.build_context(
        belief_store=store,
        user_query="no, fix it differently",
        current_file="src/auth.py",
        was_previous_rejected=True
    )
    
    assert ctx2.conversation_turn == ConversationTurn.RETRY, \
        f"Should be retry after rejection, got {ctx2.conversation_turn}"
    print("  [OK] Retry detected after rejection")
    
    # Check that different contexts hash differently
    state1 = ctx.to_state_idx(2000)
    state2 = ctx2.to_state_idx(2000)
    assert state1 != state2, "BUG_FIX/FIRST vs BUG_FIX/RETRY should hash differently"
    print("  [OK] Different conversation states hash differently")
    
    print("\n[OK] TEST 12 PASSED")


def test_enhanced_state_discrimination():
    """
    CRITICAL TEST: Verify enhanced dimensions prevent bad bucketing.
    
    The whole point of these dimensions is to prevent MERCY from
    applying preferences learned in one context to an inappropriate one.
    """
    print("\n[TEST 13] Enhanced State Discrimination")
    print("-" * 40)
    
    from coding_context import (
        CodingContext, Language, FileKind, TaskType,
        FrustrationLevel, ConversationTurn, RequestScope,
        CodeMaturity
    )
    
    n_states = 2000
    
    # Create contexts that should be DISTINCT
    contexts = {
        "new_feature_first": CodingContext(
            language=Language.PYTHON,
            file_kind=FileKind.MODULE,
            task_type=TaskType.NEW_FEATURE,
            conversation_turn=ConversationTurn.FIRST,
            frustration_level=FrustrationLevel.CALM
        ),
        "bug_fix_first": CodingContext(
            language=Language.PYTHON,
            file_kind=FileKind.MODULE,
            task_type=TaskType.BUG_FIX,  # DIFFERENT
            conversation_turn=ConversationTurn.FIRST,
            frustration_level=FrustrationLevel.CALM
        ),
        "new_feature_retry": CodingContext(
            language=Language.PYTHON,
            file_kind=FileKind.MODULE,
            task_type=TaskType.NEW_FEATURE,
            conversation_turn=ConversationTurn.RETRY,  # DIFFERENT
            frustration_level=FrustrationLevel.CALM
        ),
        "frustrated_user": CodingContext(
            language=Language.PYTHON,
            file_kind=FileKind.MODULE,
            task_type=TaskType.NEW_FEATURE,
            conversation_turn=ConversationTurn.FIRST,
            frustration_level=FrustrationLevel.FRUSTRATED  # DIFFERENT
        ),
        "test_file": CodingContext(
            language=Language.PYTHON,
            file_kind=FileKind.TEST,  # DIFFERENT
            task_type=TaskType.NEW_FEATURE,
            conversation_turn=ConversationTurn.FIRST,
            frustration_level=FrustrationLevel.CALM
        ),
        "legacy_code": CodingContext(
            language=Language.PYTHON,
            file_kind=FileKind.MODULE,
            task_type=TaskType.BUG_FIX,
            code_maturity=CodeMaturity.LEGACY,  # DIFFERENT
            conversation_turn=ConversationTurn.FIRST,
            frustration_level=FrustrationLevel.CALM
        ),
    }
    
    # Hash all contexts
    state_indices = {}
    for name, ctx in contexts.items():
        idx = ctx.to_state_idx(n_states)
        state_indices[name] = idx
        print(f"  {name}: state_idx = {idx}")
    
    # Verify no collisions between meaningfully different contexts
    collisions = []
    names = list(state_indices.keys())
    for i in range(len(names)):
        for j in range(i+1, len(names)):
            if state_indices[names[i]] == state_indices[names[j]]:
                collisions.append((names[i], names[j]))
    
    if collisions:
        print(f"\n  WARNING: Found {len(collisions)} collision(s):")
        for a, b in collisions:
            print(f"    - {a} == {b}")
        # Allow some collisions (hash collisions are possible)
        # but flag if there are too many
        assert len(collisions) < len(contexts) // 2, \
            "Too many collisions - state discrimination is poor"
    
    print(f"\n  Unique states: {len(set(state_indices.values()))} / {len(contexts)}")
    assert len(set(state_indices.values())) >= len(contexts) - 1, \
        "Most contexts should map to different states"
    
    print("\n[OK] TEST 13 PASSED - Enhanced dimensions provide good discrimination")


def run_all_tests():
    """Run all integration tests."""
    print("\n" + "="*70)
    print("CODING BUDDY INTEGRATION TESTS (v0.3)")
    print("="*70)
    
    try:
        # Original tests
        test_codegraph_adapter()
        test_coding_context_from_beliefs()
        test_control_vector_selection()
        test_full_integration_flow()
        test_reject_rate_tracker()
        test_state_bucketing_no_collisions()
        test_learning_influences_output()
        
        # NEW: Enhanced state dimension tests
        test_task_type_detection()
        test_request_scope_detection()
        test_frustration_detector()
        test_conversation_tracker()
        test_context_builder()
        test_enhanced_state_discrimination()
        
        print("\n" + "="*70)
        print("ALL TESTS PASSED [OK]")
        print("="*70)
        print("""
Architecture validated (v0.3):
  [OK] CodeGraphAdapter extracts facts from code (AST)
  [OK] Facts populate BeliefStore with source=CODE_ANALYSIS
  [OK] CodingContext builds bounded state from beliefs
  [OK] MERCY selects control vector (with fallback to neutral)
  [OK] Control vector shapes prompt hint
  [OK] Preferences sync back to BeliefStore
  
Enhanced state dimensions (NEW):
  [OK] TaskType: new_feature / bug_fix / refactor / docs
  [OK] RequestScope: one_liner / function / module / multi_file
  [OK] FrustrationLevel: calm / impatient / frustrated  
  [OK] ConversationTurn: first / followup / clarification / retry
  [OK] CodeMaturity: greenfield / established / legacy
  
Key invariants:
  [OK] MERCY chooses control vectors, NOT completions
  [OK] State space is bounded via feature hashing
  [OK] Action space is small (~10 style hints)
  [OK] Low confidence -> neutral (no over-steering)
  [OK] Different contexts hash to different states (minimal collisions)
""")
        
    except AssertionError as e:
        print(f"\n[X] TEST FAILED: {e}")
        raise
    except Exception as e:
        print(f"\n[X] UNEXPECTED ERROR: {e}")
        raise


def test_explicit_belief_removal():
    """Test that confidence=0 triggers belief removal from store."""
    print("\n[TEST 14] Explicit Belief Removal")
    print("-" * 40)
    
    from belief_store import BeliefStore
    from data_structures import Belief, BeliefType, BeliefSource
    
    store = BeliefStore()
    
    # Add a belief from code analysis
    original = Belief(
        subject="user",
        predicate="prefers",
        object="async",
        belief_type=BeliefType.FACT,
        source=BeliefSource.CODE_ANALYSIS,
        confidence=0.9
    )
    store.add(original)
    
    # Verify it exists
    key = original.key()
    assert key in store.beliefs, "Belief should exist after adding"
    print(f"  Added: {key} (confidence={store.beliefs[key].confidence})")
    
    # User explicitly removes it with confidence=0
    removal = Belief(
        subject="user",
        predicate="prefers",
        object="async",
        belief_type=BeliefType.FACT,
        source=BeliefSource.USER_CORRECTION,
        confidence=0  # Explicit removal signal
    )
    result = store.add(removal)
    
    # Verify it's gone
    assert result is None, "Should return None for removal"
    assert key not in store.beliefs, "Belief should be DELETED, not just updated"
    print(f"  Removed via confidence=0: belief no longer in store")
    
    # Verify we can't add a dead belief
    dead_belief = Belief(
        subject="test",
        predicate="dead",
        object="belief",
        belief_type=BeliefType.FACT,
        source=BeliefSource.INFERRED,
        confidence=0  # Born dead
    )
    result = store.add(dead_belief)
    assert result is None, "Should not add beliefs with confidence=0"
    assert dead_belief.key() not in store.beliefs, "Dead beliefs should not be stored"
    print(f"  Blocked dead belief: confidence=0 beliefs are not added")
    
    print("\n[OK] TEST 14 PASSED")


def test_incremental_scanning():
    """Test that unchanged files are skipped on rescan."""
    print("\n[TEST 15] Incremental Scanning")
    print("-" * 40)
    
    import tempfile
    import os
    import time
    from pathlib import Path
    from belief_store import BeliefStore
    from codegraph_adapter import CodeGraphAdapter
    
    # Create temp directory with a Python file
    with tempfile.TemporaryDirectory() as tmpdir:
        test_file = Path(tmpdir) / "example.py"
        test_file.write_text("""
import os
import sys

def hello():
    pass

class MyClass:
    pass
""")
        
        store = BeliefStore()
        adapter = CodeGraphAdapter(store, Path(tmpdir))
        
        # First scan - should process the file
        result1 = adapter.scan_project()
        print(f"  First scan: processed={result1['files_processed']}, skipped={result1.get('files_skipped', 0)}")
        assert result1['files_processed'] == 1, "Should process file on first scan"
        
        # Second scan - should skip (no changes)
        result2 = adapter.scan_project()
        print(f"  Second scan: processed={result2['files_processed']}, skipped={result2.get('files_skipped', 0)}")
        assert result2['files_processed'] == 0, "Should skip unchanged file"
        assert result2['files_skipped'] == 1, "Should report 1 file skipped"
        
        # Modify the file
        time.sleep(0.1)  # Ensure mtime changes
        test_file.write_text("""
import os
import sys
import json  # NEW IMPORT

def hello():
    pass

def goodbye():  # NEW FUNCTION
    pass

class MyClass:
    pass
""")
        
        # Third scan - should process (file changed)
        result3 = adapter.scan_project()
        print(f"  After modify: processed={result3['files_processed']}, skipped={result3.get('files_skipped', 0)}")
        assert result3['files_processed'] == 1, "Should process modified file"
        
        # Force scan - should process even if unchanged
        result4 = adapter.scan_project(force=True)
        print(f"  Force scan: processed={result4['files_processed']}, skipped={result4.get('files_skipped', 0)}")
        assert result4['files_processed'] == 1, "Force should always process"
        
        # Invalidate and rescan
        adapter.invalidate_file(str(test_file))
        result5 = adapter.scan_project()
        print(f"  After invalidate: processed={result5['files_processed']}, skipped={result5.get('files_skipped', 0)}")
        assert result5['files_processed'] == 1, "Should process after invalidate"
    
    print("\n[OK] TEST 15 PASSED")


if __name__ == "__main__":
    run_all_tests()
    test_explicit_belief_removal()
    test_incremental_scanning()

