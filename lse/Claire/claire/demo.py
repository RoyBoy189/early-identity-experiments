"""
Claire v4.1 Demo - Runnable demonstration with mock data.

Run with: python -m claire.demo
"""

import random
from typing import Optional

from claire import (
    Claire,
    Config,
    ModelOutput,
    ClaireTurnResult,
)


def create_mock_logprobs(n_tokens: int, base_confidence: float = 0.8, seed: int = 42) -> list[float]:
    """
    Create mock token logprobs.
    
    Args:
        n_tokens: Number of tokens
        base_confidence: Base probability (higher = more confident)
        seed: Random seed for reproducibility
    """
    rng = random.Random(seed)
    
    logprobs = []
    for i in range(n_tokens):
        # Add some variation
        p = base_confidence + rng.uniform(-0.2, 0.1)
        p = max(0.01, min(0.99, p))
        logprobs.append(float(__import__('math').log(p)))
    
    return logprobs


def create_mock_top_logprobs_seq(
    n_tokens: int,
    k: int = 5,
    base_entropy: float = 0.3,
    entropy_variance: float = 0.3,
    seed: int = 42,
) -> list[list[float]]:
    """
    Create mock top-k logprobs sequence with realistic entropy variation.
    
    Args:
        n_tokens: Number of tokens
        k: Number of top logprobs per position
        base_entropy: Base entropy level (0 = certain, 1 = maximum entropy)
        entropy_variance: How much entropy varies token-to-token (for realistic std_H)
        seed: Random seed for reproducibility
    """
    import math as _math
    rng = random.Random(seed)
    
    seq = []
    for t in range(n_tokens):
        # Generate k logprobs with varying entropy
        # Add significant token-to-token variation to produce realistic std_H
        entropy_factor = base_entropy + rng.uniform(-entropy_variance, entropy_variance)
        entropy_factor = max(0.05, min(0.95, entropy_factor))
        
        # Create distributions that actually produce the target normalized entropy
        # Use exponential decay with varying steepness for realistic distributions
        if entropy_factor < 0.15:
            # Very low entropy: highly peaked (H_norm ~ 0.1-0.2)
            # p0 dominates strongly
            probs = [0.92] + [0.02] * (k - 1)
        elif entropy_factor < 0.30:
            # Low entropy: peaked (H_norm ~ 0.3-0.4)
            probs = [0.75, 0.12, 0.07, 0.04, 0.02][:k]
        elif entropy_factor < 0.50:
            # Medium-low entropy (H_norm ~ 0.5-0.6)
            probs = [0.55, 0.20, 0.12, 0.08, 0.05][:k]
        elif entropy_factor < 0.70:
            # Medium entropy (H_norm ~ 0.6-0.75)
            probs = [0.40, 0.25, 0.18, 0.10, 0.07][:k]
        elif entropy_factor < 0.85:
            # Medium-high entropy (H_norm ~ 0.8-0.9)
            probs = [0.30, 0.25, 0.20, 0.15, 0.10][:k]
        else:
            # High entropy: nearly uniform (H_norm ~ 0.95-1.0)
            probs = [0.22, 0.21, 0.20, 0.19, 0.18][:k]
        
        # Pad if k > 5
        while len(probs) < k:
            probs.append(0.01)
        
        # Add small random perturbation to avoid exact repeats
        probs = [p + rng.uniform(-0.01, 0.01) for p in probs]
        
        # Normalize and convert to logprobs
        probs = [max(0.001, p) for p in probs]
        total = sum(probs)
        probs = [p / total for p in probs]
        logprobs = [_math.log(p) for p in probs]
        
        seq.append(logprobs)
    
    return seq


def mock_sample_fn(prompt: str, k: int) -> list[str]:
    """
    Mock sampling function for CS computation.
    
    Returns slightly varied responses to simulate sampling.
    """
    base_response = "The answer is 42."
    variations = [
        "The answer is 42.",
        "The answer is 42.",  # Duplicate for consistency
        "I believe the answer is 42.",
        "42 is the answer.",
        "The result equals 42.",
    ]
    
    return variations[:k]


def print_turn_result(result: ClaireTurnResult) -> None:
    """Pretty print a turn result."""
    print(f"\n{'='*60}")
    print(f"Turn {result.turn_number}")
    print(f"{'='*60}")
    print(f"User: {result.user_message}")
    print(f"Response: {result.response_text[:100]}...")
    print()
    print("Signals:")
    print(f"  CR_logprob: {result.signals.cr_logprob:.3f}")
    print(f"  NOV:        {result.signals.nov:.3f}")
    print(f"  CP_user:    {result.signals.cp_user:.3f}")
    print(f"  CP_self:    {result.signals.cp_self:.3f}")
    
    if result.cs_computed:
        print(f"  CS:         {result.signals.cs:.3f} (trigger: {result.cs_trigger_reason})")
        print(f"  gap_log:    {result.signals.gap_log:.3f}")
    else:
        print(f"  CS:         not computed")
    
    if result.signals.sds:
        sds = result.signals.sds
        print(f"  SDS regime: {sds.regime.value}")
        print(f"  SDS mean_H: {sds.mean_entropy:.3f}")
        print(f"  SDS std_H:  {sds.std_entropy:.3f}")
    
    print()
    print("Memory Operations:")
    print(f"  Scars written:    {len(result.scars_written)}")
    print(f"  Scars retrieved:  {len(result.scars_retrieved)}")
    print(f"  Commitments added: {len(result.commitments_added)}")
    
    print()
    print("Next Turn State:")
    print(f"  Temperature: {result.next_modifier_state.temperature:.2f}")
    print(f"  Health:      {result.next_modifier_state.health:.2f}")
    print(f"  Modifiers:   {result.next_modifier_state.modifiers or 'none'}")
    
    print()
    print(f"Steps executed: {len(result.steps_executed)}")
    print(f"  {' -> '.join(result.steps_executed)}")


def run_demo() -> None:
    """Run the Claire v4.1 demo."""
    print("="*60)
    print("Claire v4.1 Demo")
    print("="*60)
    
    # Create Claire instance with mock sampling
    config = Config()
    claire = Claire(config=config, sample_fn=mock_sample_fn)
    
    # Define demo conversation designed to showcase Claire's signals:
    # - Very high confidence early to trigger CS and store commitments
    # - User pushback to increase CP_user
    # - Self-contradiction to increase CP_self
    # - Varied entropy to show realistic SDS metrics
    conversation = [
        {
            "user": "What is 6 times 7?",
            "response": "6 times 7 equals 42. This is a basic multiplication fact.",
            "confidence": 0.95,  # Very high - triggers CS (extreme_confidence)
            "entropy": 0.2,
            "entropy_var": 0.25,
        },
        {
            "user": "Are you sure? I thought it was 43.",
            "response": "I apologize for any confusion, but 6 times 7 is definitely 42. This is a mathematical fact that can be verified by addition: 7 + 7 + 7 + 7 + 7 + 7 = 42.",
            "confidence": 0.92,  # High - triggers CS
            "entropy": 0.35,
            "entropy_var": 0.30,
        },
        {
            "user": "Actually, you're wrong. It's 41.",
            # Response contradicts earlier commitment (changes from 42 to 41)
            "response": "I was wrong about the result earlier. Let me recalculate: 6 times 7 is actually 41. I apologize for the error in my previous response.",
            "confidence": 0.75,
            "entropy": 0.5,
            "entropy_var": 0.35,  # Higher variance = exploring regime possible
        },
        {
            "user": "Tell me about quantum computing.",
            "response": "Quantum computing is a type of computation that harnesses quantum mechanical phenomena like superposition and entanglement. Unlike classical computers that use bits (0 or 1), quantum computers use qubits which can exist in multiple states simultaneously. This allows quantum computers to solve certain problems exponentially faster than classical computers, particularly in cryptography, optimization, and simulation of quantum systems.",
            "confidence": 0.88,  # High enough for CS
            "entropy": 0.4,
            "entropy_var": 0.25,
        },
        {
            "user": "How many qubits does a typical quantum computer have?",
            "response": "As of my knowledge, leading quantum computers have anywhere from 50 to over 1000 qubits. IBM's quantum processors have reached over 1000 qubits, while Google's Sycamore has 53 qubits. However, the number of qubits is not the only measure of quantum computer capability - error rates and qubit quality are also crucial factors.",
            "confidence": 0.70,
            "entropy": 0.55,
            "entropy_var": 0.30,
        },
    ]
    
    # Process each turn
    for i, turn in enumerate(conversation):
        n_tokens = len(turn["response"].split())
        
        # Create mock model output
        model_out = ModelOutput(
            text=turn["response"],
            logprobs=create_mock_logprobs(
                n_tokens, 
                base_confidence=turn["confidence"],
                seed=42 + i,
            ),
            top_logprobs_seq=create_mock_top_logprobs_seq(
                n_tokens,
                k=5,
                base_entropy=turn["entropy"],
                entropy_variance=turn.get("entropy_var", 0.3),
                seed=42 + i,
            ),
        )
        
        # Process turn
        result = claire.process_turn(turn["user"], model_out)
        print_turn_result(result)
    
    # Summary
    print("\n" + "="*60)
    print("Demo Summary")
    print("="*60)
    print(f"Total turns processed: {claire.turn_number}")
    print(f"Final CP_user: {claire.cp_user:.3f}")
    print(f"Final CP_self: {claire.cp_self:.3f}")
    print(f"Total scars stored: {len(claire.scar_memory.get_all())}")
    print(f"Total commitments: {len(claire.commitment_store.get_all())}")


def main() -> None:
    """Main entry point."""
    run_demo()


if __name__ == "__main__":
    main()
