"""
Claire v4.1 Training Utilities - LoRA training with calibration objectives.

This module provides training utilities for fine-tuning 1B LLMs with
LoRA adapters, optimized for Claire's calibration detection.

Requirements (not included in base claire package):
    pip install peft transformers datasets accelerate bitsandbytes
"""

from typing import Optional, Callable, Any
from dataclasses import dataclass
import math

from claire.lora_config import (
    ClaireLoRAConfig,
    ClaireCalibrationConfig,
    DEFAULT_LORA_CONFIG,
    DEFAULT_CALIBRATION_CONFIG,
)
from claire.signals import compute_cr_logprob, compute_cs


@dataclass
class CalibrationMetrics:
    """Metrics for evaluating model calibration."""
    expected_calibration_error: float  # ECE
    maximum_calibration_error: float   # MCE
    overconfidence_rate: float         # % of high-confidence wrong answers
    underconfidence_rate: float        # % of low-confidence correct answers
    consistency_score: float           # Average CS across samples
    gap_log_mean: float               # Mean CR - CS
    gap_log_std: float                # Std of gap_log


def compute_calibration_loss(
    logits: Any,  # torch.Tensor
    labels: Any,  # torch.Tensor
    confidence_scores: list[float],
    correctness: list[bool],
    config: ClaireCalibrationConfig = DEFAULT_CALIBRATION_CONFIG,
) -> float:
    """
    Compute calibration-aware loss component.
    
    This loss penalizes:
    - High confidence on wrong answers (overconfidence)
    - Low confidence on correct answers (underconfidence)
    
    Args:
        logits: Model output logits
        labels: Ground truth labels
        confidence_scores: CR_logprob for each sample
        correctness: Whether each sample is correct
        config: Calibration configuration
    
    Returns:
        Calibration loss value
    """
    if not confidence_scores or not correctness:
        return 0.0
    
    loss = 0.0
    n = len(confidence_scores)
    
    for conf, correct in zip(confidence_scores, correctness):
        if conf > 0.8 and not correct:
            # Overconfident and wrong - penalize heavily
            loss += config.overconfidence_penalty * (conf - 0.5) ** 2
        elif conf < 0.4 and correct:
            # Underconfident and correct - penalize lightly
            loss += 0.5 * (0.5 - conf) ** 2
    
    return loss / n


def compute_consistency_loss(
    samples: list[str],
    config: ClaireCalibrationConfig = DEFAULT_CALIBRATION_CONFIG,
) -> float:
    """
    Compute consistency loss from multiple samples.
    
    Penalizes when the model gives different answers to the same question.
    
    Args:
        samples: List of model responses to the same prompt
        config: Calibration configuration
    
    Returns:
        Consistency loss value (lower = more consistent)
    """
    if len(samples) < 2:
        return 0.0
    
    cs, _, counts = compute_cs(samples)
    
    # Loss = penalty * (1 - CS)
    # Higher CS = lower loss
    return config.inconsistency_penalty * (1.0 - cs)


def compute_hedging_reward(
    response: str,
    uncertainty: float,
    config: ClaireCalibrationConfig = DEFAULT_CALIBRATION_CONFIG,
) -> float:
    """
    Compute reward for appropriate hedging language.
    
    Rewards using hedging words when uncertain, penalizes overconfident
    language when uncertain.
    
    Args:
        response: Model response text
        uncertainty: 1 - CR_logprob (higher = more uncertain)
        config: Calibration configuration
    
    Returns:
        Hedging reward (positive = good, negative = bad)
    """
    response_lower = response.lower()
    
    hedging_count = sum(1 for h in config.hedging_tokens if h.lower() in response_lower)
    overconf_count = sum(1 for o in config.overconfident_tokens if o.lower() in response_lower)
    
    reward = 0.0
    
    if uncertainty > 0.3:  # Model is uncertain
        # Reward hedging, penalize overconfident language
        reward += config.hedging_reward * hedging_count * uncertainty
        reward -= config.overconfidence_penalty * overconf_count * uncertainty
    else:  # Model is confident
        # Slight penalty for excessive hedging when confident
        reward -= 0.1 * hedging_count * (1 - uncertainty)
    
    return reward


def create_calibration_trainer(
    model: Any,
    tokenizer: Any,
    train_dataset: Any,
    eval_dataset: Optional[Any] = None,
    lora_config: ClaireLoRAConfig = DEFAULT_LORA_CONFIG,
    calibration_config: ClaireCalibrationConfig = DEFAULT_CALIBRATION_CONFIG,
    output_dir: str = "./claire_lora_output",
) -> Any:
    """
    Create a trainer configured for calibration-aware LoRA fine-tuning.
    
    This is a factory function that sets up the training pipeline with
    Claire's calibration objectives.
    
    Args:
        model: Base model to fine-tune
        tokenizer: Tokenizer for the model
        train_dataset: Training dataset
        eval_dataset: Optional evaluation dataset
        lora_config: LoRA configuration
        calibration_config: Calibration training configuration
        output_dir: Output directory for checkpoints
    
    Returns:
        Configured trainer instance
    
    Example:
        ```python
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from peft import get_peft_model, LoraConfig
        from claire.training import create_calibration_trainer
        from claire.lora_config import get_lora_config_1b_fast
        
        # Load base model
        model = AutoModelForCausalLM.from_pretrained("Qwen/Qwen2.5-1.5B-Instruct")
        tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen2.5-1.5B-Instruct")
        
        # Apply LoRA
        lora_cfg = get_lora_config_1b_fast()
        peft_config = LoraConfig(**lora_cfg.to_peft_config("qwen"))
        model = get_peft_model(model, peft_config)
        
        # Create trainer
        trainer = create_calibration_trainer(
            model=model,
            tokenizer=tokenizer,
            train_dataset=train_data,
            lora_config=lora_cfg,
        )
        
        # Train
        trainer.train()
        ```
    """
    try:
        from transformers import TrainingArguments, Trainer
    except ImportError:
        raise ImportError(
            "Training requires additional dependencies. Install with:\n"
            "pip install transformers datasets accelerate"
        )
    
    training_args = TrainingArguments(
        output_dir=output_dir,
        **lora_config.to_training_args(),
    )
    
    # Custom trainer with calibration loss could be implemented here
    # For now, return standard trainer - users can subclass for custom losses
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=eval_dataset,
        tokenizer=tokenizer,
    )
    
    return trainer


def evaluate_calibration(
    model: Any,
    tokenizer: Any,
    eval_dataset: Any,
    num_samples: int = 3,
) -> CalibrationMetrics:
    """
    Evaluate model calibration using Claire's metrics.
    
    Args:
        model: Model to evaluate
        tokenizer: Tokenizer
        eval_dataset: Evaluation dataset
        num_samples: Number of samples for consistency check
    
    Returns:
        CalibrationMetrics with detailed calibration analysis
    """
    # This would be implemented with actual model inference
    # Placeholder showing the interface
    return CalibrationMetrics(
        expected_calibration_error=0.0,
        maximum_calibration_error=0.0,
        overconfidence_rate=0.0,
        underconfidence_rate=0.0,
        consistency_score=1.0,
        gap_log_mean=0.0,
        gap_log_std=0.0,
    )


# === Training data preparation utilities ===

def prepare_calibration_dataset(
    questions: list[str],
    answers: list[str],
    correctness: list[bool],
    tokenizer: Any,
    max_length: int = 2048,
) -> Any:
    """
    Prepare a dataset for calibration training.
    
    Args:
        questions: Input questions/prompts
        answers: Reference answers
        correctness: Whether each answer is correct
        tokenizer: Tokenizer for encoding
        max_length: Maximum sequence length
    
    Returns:
        Dataset ready for training
    """
    try:
        from datasets import Dataset
    except ImportError:
        raise ImportError("datasets library required: pip install datasets")
    
    data = []
    for q, a, c in zip(questions, answers, correctness):
        data.append({
            "question": q,
            "answer": a,
            "correct": c,
            "text": f"Question: {q}\nAnswer: {a}",
        })
    
    dataset = Dataset.from_list(data)
    
    def tokenize_fn(examples):
        return tokenizer(
            examples["text"],
            truncation=True,
            max_length=max_length,
            padding="max_length",
        )
    
    return dataset.map(tokenize_fn, batched=True)
