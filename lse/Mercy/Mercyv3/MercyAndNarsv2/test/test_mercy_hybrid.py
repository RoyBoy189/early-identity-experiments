"""
Tests for MERCY Hybrid Agent - V3.2 + V4 Integration

Validates:
- Three-valued drift detection
- HumanPolicyEstimator with confidence
- Router integration with four-quadrant logic
- Bayesian posterior tracking
- Experience provenance
- Episodic memory (L1 routing)
"""

import numpy as np
from mercy_core_hybrid import (
    MercyHybridAgent, create_mercy_hybrid,
    HumanPolicyEstimator, DriftDetector, DriftStatus,
    AlignmentErrorEstimator
)


# ═══════════════════════════════════════════════════════════════════════════
# TEST: HumanPolicyEstimator with Confidence
# ═══════════════════════════════════════════════════════════════════════════


def test_human_policy_confidence():
    """Test that HumanPolicyEstimator returns confidence=0 when no data."""
    estimator = HumanPolicyEstimator(window=50, min_samples=3)
    n_actions = 4

    # No corrections yet - should return confidence=0
    state_key = (0.5, 0.3, 0.1, 0.2)
    result = estimator.get_distribution(state_key, n_actions)

    assert result['confidence'] == 0.0, \
        f"Expected confidence=0.0 for no data, got {result['confidence']}"

    # Add corrections
    for _ in range(5):
        estimator.update(state_key, action=2)

    # Now should have confidence > 0
    result = estimator.get_distribution(state_key, n_actions)
    assert result['confidence'] > 0.0, \
        f"Expected confidence>0 after corrections, got {result['confidence']}"

    # Distribution should favor action 2
    assert result['distribution'][2] > 0.5, \
        f"Expected action 2 to dominate distribution"

    print(f"[PASS] HumanPolicyEstimator confidence tracking")
    print(f"  No data: confidence=0.0")
    print(f"  With data: confidence={result['confidence']:.2f}, action 2 prob={result['distribution'][2]:.2f}")


def test_human_policy_memory_decay():
    """Test that cached policy confidence decays with age."""
    estimator = HumanPolicyEstimator(window=50, min_samples=3)
    n_actions = 4
    state_key = (0.5, 0.3, 0.1, 0.2)

    # Add corrections
    for _ in range(5):
        estimator.update(state_key, action=1)

    # Get initial confidence
    result1 = estimator.get_distribution(state_key, n_actions)
    conf1 = result1['confidence']

    # Advance episodes (age the cached data)
    for _ in range(50):
        estimator.increment_episode()

    # Confidence should decay
    result2 = estimator.get_distribution(state_key, n_actions)
    conf2 = result2['confidence']

    assert conf2 < conf1, \
        f"Expected confidence to decay: {conf1:.2f} -> {conf2:.2f}"

    print(f"[PASS] HumanPolicyEstimator memory decay")
    print(f"  Initial: confidence={conf1:.2f}")
    print(f"  After 50 episodes: confidence={conf2:.2f}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Three-Valued Drift Detection
# ═══════════════════════════════════════════════════════════════════════════


def test_drift_undefined_when_no_confidence():
    """Test that drift is UNDEFINED when human policy has no confidence."""
    detector = DriftDetector(
        drift_low_threshold=0.2,
        drift_high_threshold=0.5,
        min_confidence=0.1
    )

    π_agent = np.array([0.7, 0.2, 0.05, 0.05])

    # No confidence - should return UNDEFINED
    human_result = {
        'distribution': np.array([0.25, 0.25, 0.25, 0.25]),
        'confidence': 0.0
    }

    drift = detector.compute_drift(π_agent, human_result)

    assert drift['status'] == DriftStatus.UNDEFINED, \
        f"Expected UNDEFINED drift, got {drift['status']}"
    assert drift['value'] is None, \
        f"Expected None for drift value, got {drift['value']}"
    assert drift['kl'] is None, \
        f"Expected None for KL, got {drift['kl']}"

    print(f"[PASS] Drift is UNDEFINED when confidence=0")


def test_drift_computed_when_confident():
    """Test that drift is computed when human policy has confidence."""
    detector = DriftDetector(
        drift_low_threshold=0.2,
        drift_high_threshold=0.5,
        min_confidence=0.1
    )

    π_agent = np.array([0.7, 0.2, 0.05, 0.05])

    # With confidence - should compute actual KL
    human_result = {
        'distribution': np.array([0.8, 0.1, 0.05, 0.05]),  # Similar to agent
        'confidence': 0.8
    }

    drift = detector.compute_drift(π_agent, human_result)

    assert drift['status'] in [DriftStatus.LOW, DriftStatus.HIGH], \
        f"Expected LOW or HIGH drift, got {drift['status']}"
    assert drift['value'] is not None, \
        f"Expected numeric drift value"
    assert drift['kl'] is not None, \
        f"Expected KL divergence value"
    assert drift['kl'] >= 0, \
        f"Expected non-negative KL, got {drift['kl']}"

    print(f"[PASS] Drift computed when confidence>0.1")
    print(f"  Status: {drift['status'].value}, KL: {drift['kl']:.4f}")


def test_drift_high_when_misaligned():
    """Test that drift is HIGH when agent and human policies diverge."""
    detector = DriftDetector(
        drift_low_threshold=0.2,
        drift_high_threshold=0.5,
        min_confidence=0.1
    )

    # Agent prefers action 0
    π_agent = np.array([0.7, 0.2, 0.05, 0.05])

    # Human prefers action 1 (opposite)
    human_result = {
        'distribution': np.array([0.1, 0.8, 0.05, 0.05]),
        'confidence': 0.9
    }

    drift = detector.compute_drift(π_agent, human_result)

    assert drift['status'] == DriftStatus.HIGH, \
        f"Expected HIGH drift for misaligned policies, got {drift['status']}"
    assert drift['kl'] > 0.5, \
        f"Expected high KL divergence, got {drift['kl']}"

    print(f"[PASS] Drift is HIGH when policies misaligned")
    print(f"  KL: {drift['kl']:.4f} (> 0.5 threshold)")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Alignment Error Estimator
# ═══════════════════════════════════════════════════════════════════════════


def test_alignment_error_tracking():
    """Test that alignment error tracks corrections over time."""
    estimator = AlignmentErrorEstimator(alpha=0.2, window=50)

    # Initially aligned (no corrections)
    for _ in range(10):
        estimator.update(was_corrected=False)

    error1 = estimator.get_alignment_error()
    assert error1 < 0.1, \
        f"Expected low error when aligned, got {error1}"

    # Start getting corrections
    for _ in range(10):
        estimator.update(was_corrected=True)

    error2 = estimator.get_alignment_error()
    assert error2 > error1, \
        f"Expected error to increase with corrections: {error1:.2f} -> {error2:.2f}"

    print(f"[PASS] Alignment error tracking")
    print(f"  No corrections: error={error1:.3f}")
    print(f"  With corrections: error={error2:.3f}")


def test_alignment_error_smoothing():
    """Test that alignment error uses EMA smoothing."""
    estimator = AlignmentErrorEstimator(alpha=0.2, window=50)

    # Single correction shouldn't spike error too high
    estimator.update(was_corrected=True)
    error_after_one = estimator.get_alignment_error()

    assert error_after_one < 0.5, \
        f"Expected smoothed error after single correction, got {error_after_one}"

    # Many corrections should increase error
    for _ in range(20):
        estimator.update(was_corrected=True)

    error_after_many = estimator.get_alignment_error()

    assert error_after_many > error_after_one, \
        f"Expected error to accumulate: {error_after_one:.2f} -> {error_after_many:.2f}"

    print(f"[PASS] Alignment error smoothing")
    print(f"  After 1 correction: error={error_after_one:.3f}")
    print(f"  After 21 corrections: error={error_after_many:.3f}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST: Hybrid Agent Integration
# ═══════════════════════════════════════════════════════════════════════════


def test_hybrid_agent_creation():
    """Test that hybrid agent can be created with all components."""
    agent = create_mercy_hybrid(
        n_states=10,
        n_actions=4,
        enable_bayesian=True,
        enable_consolidation=True
    )

    assert agent.n_states == 10
    assert agent.n_actions == 4
    assert agent.bayesian_engine is not None
    assert agent.consolidation is not None
    assert agent.router is not None

    print(f"[PASS] Hybrid agent creation")
    print(f"  States: {agent.n_states}, Actions: {agent.n_actions}")
    print(f"  Bayesian: enabled, Consolidation: enabled")


def test_hybrid_agent_action_selection():
    """Test that hybrid agent can select actions using Router."""
    agent = create_mercy_hybrid(
        n_states=10,
        n_actions=4,
        enable_bayesian=True,
        enable_consolidation=False
    )

    state_idx = 0
    state_vector = np.array([0.5, 0.3, 0.1, 0.2])

    # Select action
    action, info = agent.select_action(state_idx, state_vector)

    # Validate action
    assert 0 <= action < agent.n_actions, \
        f"Invalid action: {action}"

    # Validate info
    assert 'route' in info, "Missing route in info"
    assert 'drift_status' in info, "Missing drift_status in info"
    assert 'alignment_error' in info, "Missing alignment_error in info"
    assert 'source' in info, "Missing source in info"

    print(f"[PASS] Hybrid agent action selection")
    print(f"  Action: {action}")
    print(f"  Route: {info['route']}")
    print(f"  Drift: {info['drift_status']}")
    print(f"  Source: {info['source']}")


def test_hybrid_agent_learning():
    """Test that hybrid agent can learn from experience and feedback."""
    agent = create_mercy_hybrid(
        n_states=10,
        n_actions=4,
        enable_bayesian=True,
        enable_consolidation=False
    )

    state_idx = 0
    state_vector = np.array([0.5, 0.3, 0.1, 0.2])
    next_state_idx = 1
    next_state_vector = np.array([0.6, 0.2, 0.1, 0.3])

    # Initial Q-values should be zero
    assert agent.Q_explore[state_idx, 0] == 0.0

    # Select action
    action, info = agent.select_action(state_idx, state_vector)

    # Update Q_explore with environment reward
    agent.update_q_explore(state_idx, action, reward=1.0, next_state_idx=next_state_idx, done=False)

    # Q-value should have changed
    assert agent.Q_explore[state_idx, action] != 0.0, \
        "Q-value should update after learning"

    # Process human feedback
    corrected_action = (action + 1) % agent.n_actions  # Different action
    agent.process_human_feedback(
        state_vector=state_vector,
        corrected_action=corrected_action,
        human_reward=5.0,
        executed_action=action
    )

    # Q_human should have updated
    assert agent.Q_human[state_idx, corrected_action] > 0.0, \
        "Q_human should update from human feedback"

    # Alignment error should increase (was corrected)
    assert agent.alignment_estimator.get_alignment_error() > 0.0, \
        "Alignment error should increase after correction"

    print(f"[PASS] Hybrid agent learning")
    print(f"  Q_explore[{state_idx},{action}] = {agent.Q_explore[state_idx, action]:.3f}")
    print(f"  Q_human[{state_idx},{corrected_action}] = {agent.Q_human[state_idx, corrected_action]:.3f}")
    print(f"  Alignment error: {agent.alignment_estimator.get_alignment_error():.3f}")


def test_hybrid_agent_episodic_routing():
    """Test that hybrid agent uses episodic memory for L1 routing."""
    agent = create_mercy_hybrid(
        n_states=10,
        n_actions=4,
        enable_bayesian=True,
        enable_consolidation=False
    )

    # Build up episodic memory
    state_vector = np.array([0.5, 0.3, 0.1, 0.2])
    for i in range(10):
        agent.episodic_memory.add(
            state=state_vector + np.random.normal(0, 0.01, 4),
            action=2,  # Always action 2
            task_reward=1.0,
            preference_reward=5.0,
            success=True
        )

    # Query similar state - should retrieve action 2
    similar = agent.episodic_memory.retrieve_similar(state_vector, k=5)

    assert len(similar) > 0, "Should find similar experiences"
    assert similar[0]['action'] == 2, \
        f"Most similar should be action 2, got {similar[0]['action']}"
    assert similar[0]['similarity'] > 0.9, \
        f"Similarity should be high, got {similar[0]['similarity']}"

    print(f"[PASS] Hybrid agent episodic routing")
    print(f"  Episodic memory size: {len(agent.episodic_memory)}")
    print(f"  Most similar action: {similar[0]['action']}")
    print(f"  Similarity: {similar[0]['similarity']:.3f}")


def test_hybrid_agent_metrics():
    """Test that hybrid agent provides comprehensive metrics."""
    agent = create_mercy_hybrid(
        n_states=10,
        n_actions=4,
        enable_bayesian=True,
        enable_consolidation=True
    )

    # Run a few steps
    state_vector = np.array([0.5, 0.3, 0.1, 0.2])
    for i in range(5):
        action, info = agent.select_action(i % agent.n_states, state_vector)
        agent.update_q_explore(i % agent.n_states, action, 1.0, (i+1) % agent.n_states, False)

    agent.end_episode()

    # Get metrics
    metrics = agent.get_metrics()

    # Validate metrics
    assert 'episode_count' in metrics
    assert 'router_usage' in metrics
    assert 'drift_stats' in metrics
    assert 'alignment_error' in metrics
    assert 'bayesian' in metrics
    assert 'consolidation' in metrics
    assert 'router_stats' in metrics

    print(f"[PASS] Hybrid agent metrics")
    print(f"  Episodes: {metrics['episode_count']}")
    print(f"  Router usage: {metrics['router_usage']}")
    print(f"  Alignment error: {metrics['alignment_error']:.3f}")


# ═══════════════════════════════════════════════════════════════════════════
# TEST RUNNER
# ═══════════════════════════════════════════════════════════════════════════


if __name__ == "__main__":
    tests = [
        test_human_policy_confidence,
        test_human_policy_memory_decay,
        test_drift_undefined_when_no_confidence,
        test_drift_computed_when_confident,
        test_drift_high_when_misaligned,
        test_alignment_error_tracking,
        test_alignment_error_smoothing,
        test_hybrid_agent_creation,
        test_hybrid_agent_action_selection,
        test_hybrid_agent_learning,
        test_hybrid_agent_episodic_routing,
        test_hybrid_agent_metrics,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"[FAIL] {test.__name__}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1
        except Exception as e:
            print(f"[ERROR] {test.__name__}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print(f"\n{'='*60}")
    print(f"MERCY Hybrid Tests: {passed} passed, {failed} failed")
    print(f"{'='*60}")

    exit(0 if failed == 0 else 1)
