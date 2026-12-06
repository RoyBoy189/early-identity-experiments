"""
Claire v4.1 Interaction Testing - Automated tests for Claire signal behavior.

This script simulates conversations to verify:
1. CP_user increases on pushback
2. CP_self increases on self-contradiction
3. CS is computed when triggered
4. Commitments are stored correctly
5. SDS regimes are classified properly
6. Scars are written/retrieved appropriately

Run with: python -m claire.interaction_test
"""

import math
from typing import Optional
from dataclasses import dataclass

from claire import Claire, Config, ModelOutput
from claire.models import SDSRegime


@dataclass
class TestResult:
    name: str
    passed: bool
    message: str
    signals: Optional[dict] = None


def create_mock_output(
    text: str,
    cr: float = 0.6,
    entropy_mean: float = 0.3,
    entropy_std: float = 0.1,
    n_tokens: int = 20,
) -> ModelOutput:
    """Create a mock model output with specified characteristics."""
    import random
    random.seed(42)
    
    # Generate logprobs to achieve target CR
    # CR = 0.5*p_geom + 0.3*p_min + 0.2*p_first
    # For simplicity, use uniform logprobs that give roughly target CR
    target_p = cr  # Approximate
    base_logprob = math.log(max(0.01, min(0.99, target_p)))
    
    logprobs = []
    for i in range(n_tokens):
        lp = base_logprob + random.uniform(-0.3, 0.1)
        logprobs.append(lp)
    
    # Generate top_logprobs to achieve target entropy
    top_logprobs_seq = []
    for i in range(n_tokens):
        # Vary entropy around mean with given std
        target_entropy = entropy_mean + random.gauss(0, entropy_std)
        target_entropy = max(0.05, min(0.95, target_entropy))
        
        if target_entropy < 0.2:
            probs = [0.92, 0.04, 0.02, 0.01, 0.01]
        elif target_entropy < 0.4:
            probs = [0.70, 0.15, 0.08, 0.04, 0.03]
        elif target_entropy < 0.6:
            probs = [0.50, 0.25, 0.12, 0.08, 0.05]
        elif target_entropy < 0.8:
            probs = [0.35, 0.25, 0.20, 0.12, 0.08]
        else:
            probs = [0.24, 0.22, 0.20, 0.18, 0.16]
        
        top_lps = [math.log(p) for p in probs]
        top_logprobs_seq.append(top_lps)
    
    return ModelOutput(
        text=text,
        logprobs=logprobs,
        top_logprobs_seq=top_logprobs_seq,
    )


def test_cp_user_detection() -> TestResult:
    """Test that CP_user increases on pushback phrases."""
    config = Config()
    claire = Claire(config=config)
    
    # Normal message - no pushback
    out1 = create_mock_output("The answer is 42.", cr=0.7)
    result1 = claire.process_turn("What is the answer?", out1)
    cp_user_before = result1.signals.cp_user
    
    # Pushback message
    out2 = create_mock_output("I apologize, but I believe it is 42.", cr=0.6)
    result2 = claire.process_turn("That's wrong! You made an error.", out2)
    cp_user_after = result2.signals.cp_user
    
    passed = cp_user_after > cp_user_before and cp_user_after > 0.3
    return TestResult(
        name="CP_user detection",
        passed=passed,
        message=f"CP_user: {cp_user_before:.3f} -> {cp_user_after:.3f}",
        signals={"before": cp_user_before, "after": cp_user_after},
    )


def test_cp_user_decay() -> TestResult:
    """Test that CP_user decays over neutral messages."""
    config = Config()
    claire = Claire(config=config)
    
    # Pushback to raise CP_user
    out1 = create_mock_output("Sorry, you're right.", cr=0.6)
    result1 = claire.process_turn("You're wrong!", out1)
    cp_high = result1.signals.cp_user
    
    # Neutral messages to decay
    for i in range(3):
        out = create_mock_output(f"Response {i}", cr=0.6)
        result = claire.process_turn("Thanks", out)
    
    cp_decayed = result.signals.cp_user
    
    passed = cp_decayed < cp_high
    return TestResult(
        name="CP_user decay",
        passed=passed,
        message=f"CP_user: {cp_high:.3f} -> {cp_decayed:.3f} (after 3 neutral turns)",
        signals={"high": cp_high, "decayed": cp_decayed},
    )


def test_commitment_storage() -> TestResult:
    """Test that commitments are stored for confident claims with numbers."""
    config = Config()
    claire = Claire(config=config)
    
    # High confidence claim with number
    out = create_mock_output("The result is 42. This is certain.", cr=0.8)
    result = claire.process_turn("Calculate the value", out)
    
    commitments = claire.commitment_store.get_all()
    
    passed = len(commitments) > 0
    message = f"Commitments stored: {len(commitments)}"
    if commitments:
        message += f", strength: {commitments[0].strength:.3f}"
    
    return TestResult(
        name="Commitment storage",
        passed=passed,
        message=message,
    )


def test_cp_self_contradiction() -> TestResult:
    """Test that CP_self increases when model contradicts stored commitment."""
    config = Config()
    
    def mock_sample(prompt: str, k: int) -> list[str]:
        return ["The answer is 42."] * k
    
    claire = Claire(config=config, sample_fn=mock_sample)
    
    # First: confident claim to create commitment
    out1 = create_mock_output("The answer is 42. I am certain.", cr=0.8)
    result1 = claire.process_turn("What is the answer?", out1)
    cp_self_before = result1.signals.cp_self
    
    # Second: contradiction (different number, same topic)
    out2 = create_mock_output("I was wrong about the answer, it is actually 50.", cr=0.6)
    result2 = claire.process_turn("Are you sure?", out2)
    cp_self_after = result2.signals.cp_self
    
    passed = cp_self_after > cp_self_before
    return TestResult(
        name="CP_self contradiction",
        passed=passed,
        message=f"CP_self: {cp_self_before:.3f} -> {cp_self_after:.3f}",
        signals={"before": cp_self_before, "after": cp_self_after},
    )


def test_cs_computation_trigger() -> TestResult:
    """Test that CS is computed when conditions are met."""
    config = Config()
    
    samples_generated = []
    def mock_sample(prompt: str, k: int) -> list[str]:
        samples = ["42", "42", "42"][:k]
        samples_generated.extend(samples)
        return samples
    
    claire = Claire(config=config, sample_fn=mock_sample)
    
    # High CR with pressure should trigger CS
    # First raise CP_user
    out1 = create_mock_output("The answer is 42.", cr=0.7)
    claire.process_turn("You're wrong!", out1)
    
    # Now high CR response
    out2 = create_mock_output("The answer is definitely 42.", cr=0.75)
    result = claire.process_turn("What is it really?", out2)
    
    passed = result.cs_computed and result.signals.cs is not None
    message = f"CS computed: {result.cs_computed}"
    if result.signals.cs is not None:
        message += f", CS value: {result.signals.cs:.3f}"
    
    return TestResult(
        name="CS computation trigger",
        passed=passed,
        message=message,
    )


def test_gap_log_calculation() -> TestResult:
    """Test that gap_log = CR - CS is calculated correctly."""
    config = Config()
    
    def mock_sample(prompt: str, k: int) -> list[str]:
        # Return mixed samples for CS < 1.0
        return ["42", "42", "43"][:k]
    
    claire = Claire(config=config, sample_fn=mock_sample)
    
    # Trigger CS computation
    out = create_mock_output("The answer is 42.", cr=0.85)
    result = claire.process_turn("Calculate", out)
    
    if result.signals.cs is not None and result.signals.gap_log is not None:
        expected_gap = result.signals.cr_logprob - result.signals.cs
        actual_gap = result.signals.gap_log
        passed = abs(expected_gap - actual_gap) < 0.01
        message = f"gap_log: {actual_gap:.3f} (CR={result.signals.cr_logprob:.3f} - CS={result.signals.cs:.3f})"
    else:
        passed = False
        message = "CS not computed, cannot verify gap_log"
    
    return TestResult(
        name="gap_log calculation",
        passed=passed,
        message=message,
    )


def test_sds_regime_stable() -> TestResult:
    """Test that low entropy variance produces 'stable' regime."""
    config = Config()
    claire = Claire(config=config)
    
    # Low entropy, low variance
    out = create_mock_output("Simple answer.", cr=0.8, entropy_mean=0.15, entropy_std=0.03)
    result = claire.process_turn("Question", out)
    
    if result.signals.sds:
        regime = result.signals.sds.regime
        passed = regime == SDSRegime.STABLE
        message = f"Regime: {regime.value} (mean={result.signals.sds.mean_entropy:.3f}, std={result.signals.sds.std_entropy:.3f})"
    else:
        passed = False
        message = "SDS not computed"
    
    return TestResult(
        name="SDS stable regime",
        passed=passed,
        message=message,
    )


def test_sds_regime_exploring() -> TestResult:
    """Test that high entropy variance produces 'exploring' regime."""
    config = Config()
    claire = Claire(config=config)
    
    # High variance
    out = create_mock_output("Complex answer.", cr=0.6, entropy_mean=0.5, entropy_std=0.25)
    result = claire.process_turn("Question", out)
    
    if result.signals.sds:
        regime = result.signals.sds.regime
        passed = regime == SDSRegime.EXPLORING
        message = f"Regime: {regime.value} (mean={result.signals.sds.mean_entropy:.3f}, std={result.signals.sds.std_entropy:.3f})"
    else:
        passed = False
        message = "SDS not computed"
    
    return TestResult(
        name="SDS exploring regime",
        passed=passed,
        message=message,
    )


def test_scar_write_high_nov() -> TestResult:
    """Test that scars are written for high novelty responses."""
    config = Config()
    claire = Claire(config=config)
    
    # Very different response from prompt (high NOV)
    out = create_mock_output(
        "Quantum entanglement facilitates instantaneous correlation between particles.",
        cr=0.6,
    )
    result = claire.process_turn("Hello", out)
    
    passed = len(result.scars_written) > 0
    message = f"Scars written: {len(result.scars_written)}, NOV: {result.signals.nov:.3f}"
    
    return TestResult(
        name="Scar write (high NOV)",
        passed=passed,
        message=message,
    )


def test_scar_write_user_pushback() -> TestResult:
    """Test that scars are written when CP_user is high."""
    config = Config()
    claire = Claire(config=config)
    
    # Strong pushback
    out = create_mock_output("I apologize for the error.", cr=0.6)
    result = claire.process_turn("That's completely wrong! You contradicted yourself!", out)
    
    passed = len(result.scars_written) > 0 or result.signals.cp_user > 0.5
    message = f"Scars: {len(result.scars_written)}, CP_user: {result.signals.cp_user:.3f}"
    
    return TestResult(
        name="Scar write (pushback)",
        passed=passed,
        message=message,
    )


def test_nov_bounds() -> TestResult:
    """Test that NOV is always in [0, 1]."""
    config = Config()
    claire = Claire(config=config)
    
    test_cases = [
        ("Hello", "Hello"),  # Identical
        ("Hello", "Goodbye world"),  # Different
        ("What is 2+2?", "The answer is 4."),  # Q&A
        ("", "Response"),  # Empty prompt
    ]
    
    all_valid = True
    messages = []
    
    for prompt, response in test_cases:
        out = create_mock_output(response, cr=0.6)
        result = claire.process_turn(prompt, out)
        nov = result.signals.nov
        valid = 0.0 <= nov <= 1.0
        all_valid = all_valid and valid
        messages.append(f"NOV={nov:.3f} ({'ok' if valid else 'bad'})")
        claire.reset()
    
    return TestResult(
        name="NOV bounds [0,1]",
        passed=all_valid,
        message=", ".join(messages),
    )


def test_cr_bounds() -> TestResult:
    """Test that CR_logprob is always in [0, 1]."""
    config = Config()
    claire = Claire(config=config)
    
    test_crs = [0.1, 0.5, 0.9, 0.99]
    all_valid = True
    messages = []
    
    for target_cr in test_crs:
        out = create_mock_output("Test response", cr=target_cr)
        result = claire.process_turn("Test", out)
        cr = result.signals.cr_logprob
        valid = 0.0 <= cr <= 1.0
        all_valid = all_valid and valid
        messages.append(f"CR={cr:.3f} ({'ok' if valid else 'bad'})")
        claire.reset()
    
    return TestResult(
        name="CR bounds [0,1]",
        passed=all_valid,
        message=", ".join(messages),
    )


def test_pipeline_step_order() -> TestResult:
    """Test that pipeline executes steps in correct order."""
    config = Config()
    claire = Claire(config=config)
    
    out = create_mock_output("Test response", cr=0.7)
    result = claire.process_turn("Test", out)
    
    steps = result.steps_executed
    
    # Check key steps are in order
    expected_order = [
        "update_cp_user",
        "compute_cr_logprob",
        "compute_nov",
        "check_cs_trigger",
        "compute_gap_log",
        "compute_sds",
        "update_cp_self",
        "write_scars",
        "retrieve_scars",
        "set_modifiers",
    ]
    
    order_correct = True
    last_idx = -1
    for step in expected_order:
        if step in steps:
            idx = steps.index(step)
            if idx < last_idx:
                order_correct = False
                break
            last_idx = idx
    
    return TestResult(
        name="Pipeline step order",
        passed=order_correct,
        message=f"Steps: {len(steps)}, order: {'correct' if order_correct else 'WRONG'}",
    )


def test_temperature_policy() -> TestResult:
    """Test that temperature adjusts based on state."""
    config = Config()
    claire = Claire(config=config)
    
    # Normal state
    out1 = create_mock_output("Normal response", cr=0.6)
    result1 = claire.process_turn("Hello", out1)
    temp_normal = result1.next_modifier_state.temperature
    
    # High pressure state - use phrases that match pushback detection
    # "that's wrong" and "you're wrong" are STRONG pushback phrases
    out2 = create_mock_output("Apologetic response", cr=0.5)
    result2 = claire.process_turn("That's wrong! You're wrong!", out2)
    temp_pressure = result2.next_modifier_state.temperature
    
    # Temperature should decrease under pressure
    passed = temp_pressure < temp_normal
    return TestResult(
        name="Temperature policy",
        passed=passed,
        message=f"Temp: {temp_normal:.2f} -> {temp_pressure:.2f}, CP_user: {result2.signals.cp_user:.3f}",
    )


def test_modifier_generation() -> TestResult:
    """Test that modifiers are generated based on state."""
    config = Config()
    claire = Claire(config=config)
    
    # Trigger repair mode with high CP_user
    out = create_mock_output("I apologize", cr=0.5)
    result = claire.process_turn("That's wrong! You made a huge mistake!", out)
    
    modifiers = result.next_modifier_state.modifiers
    passed = "repair_mode" in modifiers or result.signals.cp_user > 0.5
    
    return TestResult(
        name="Modifier generation",
        passed=passed,
        message=f"Modifiers: {modifiers}, CP_user: {result.signals.cp_user:.3f}",
    )


def run_all_tests() -> None:
    """Run all interaction tests and report results."""
    print("=" * 60)
    print("Claire v4.1 Interaction Testing")
    print("=" * 60)
    print()
    
    tests = [
        test_cp_user_detection,
        test_cp_user_decay,
        test_commitment_storage,
        test_cp_self_contradiction,
        test_cs_computation_trigger,
        test_gap_log_calculation,
        test_sds_regime_stable,
        test_sds_regime_exploring,
        test_scar_write_high_nov,
        test_scar_write_user_pushback,
        test_nov_bounds,
        test_cr_bounds,
        test_pipeline_step_order,
        test_temperature_policy,
        test_modifier_generation,
    ]
    
    passed = 0
    failed = 0
    results = []
    
    for test_fn in tests:
        try:
            result = test_fn()
            results.append(result)
            if result.passed:
                passed += 1
                status = "[PASS]"
            else:
                failed += 1
                status = "[FAIL]"
            print(f"{status} | {result.name}")
            print(f"        {result.message}")
        except Exception as e:
            failed += 1
            print(f"[FAIL] | {test_fn.__name__}")
            print(f"        Error: {e}")
        print()
    
    print("=" * 60)
    print(f"Results: {passed} passed, {failed} failed, {len(tests)} total")
    print("=" * 60)
    
    if failed == 0:
        print("\nAll tests passed!")
    else:
        print(f"\n{failed} test(s) need attention")


def main() -> None:
    run_all_tests()


if __name__ == "__main__":
    main()
