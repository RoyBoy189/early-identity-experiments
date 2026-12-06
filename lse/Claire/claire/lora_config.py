"""
Claire v4.1 LoRA Configuration - Complementary fine-tuning for 1B LLMs.

Design Philosophy:
- Optimize for calibration, not just accuracy
- Train for self-consistency (reduce gap_log)
- Encourage appropriate hedging when uncertain
- Keep inference fast for real-time Claire signals

Recommended 1B models:
- Qwen2.5-1.5B-Instruct
- TinyLlama-1.1B-Chat
- Phi-2 (2.7B, slightly larger)
- SmolLM-1.7B-Instruct
"""

from dataclasses import dataclass, field
from typing import Optional
from enum import Enum


class LoRATarget(str, Enum):
    """Target modules for LoRA adaptation."""
    # Common targets across architectures
    ATTENTION_QV = "attention_qv"      # q_proj, v_proj (most common)
    ATTENTION_ALL = "attention_all"    # q, k, v, o projections
    ATTENTION_MLP = "attention_mlp"    # Attention + MLP layers
    FULL = "full"                      # All linear layers


@dataclass
class ClaireLoRAConfig:
    """
    LoRA configuration optimized for Claire + 1B LLM pairing.
    
    These settings are tuned for:
    - Memory efficiency on consumer GPUs (8-16GB VRAM)
    - Fast inference for real-time Claire signal computation
    - Calibration improvement over raw accuracy
    """
    
    # === Core LoRA hyperparameters ===
    r: int = 16                          # Rank - 16 is good balance for 1B models
    lora_alpha: int = 32                 # Scaling factor (alpha/r = 2 is common)
    lora_dropout: float = 0.05           # Light dropout for regularization
    
    # === Target modules (architecture-specific defaults) ===
    target_strategy: LoRATarget = LoRATarget.ATTENTION_QV
    
    # Architecture-specific target module names
    # These are auto-detected but can be overridden
    target_modules: Optional[list[str]] = None
    
    # === Training hyperparameters (calibration-focused) ===
    learning_rate: float = 2e-4          # Conservative LR for stability
    num_train_epochs: int = 3
    per_device_train_batch_size: int = 4
    gradient_accumulation_steps: int = 4  # Effective batch = 16
    warmup_ratio: float = 0.1
    weight_decay: float = 0.01
    max_grad_norm: float = 1.0
    
    # === Memory optimization for 1B on consumer hardware ===
    use_gradient_checkpointing: bool = True
    fp16: bool = True                     # Use bf16 if available
    optim: str = "adamw_8bit"             # 8-bit Adam for memory
    
    # === Claire-specific training settings ===
    # Loss weighting for calibration vs accuracy
    calibration_loss_weight: float = 0.3  # Weight for calibration auxiliary loss
    consistency_loss_weight: float = 0.2  # Weight for self-consistency loss
    
    # Temperature for training (encourage diversity in sampling)
    train_temperature: float = 0.8
    
    # Max sequence length (1B models handle ~2048 well)
    max_seq_length: int = 2048
    
    # === Inference settings ===
    inference_mode: bool = False
    merge_weights: bool = False           # Keep adapter separate for flexibility
    
    def get_target_modules(self, model_type: str) -> list[str]:
        """
        Get target modules for a specific model architecture.
        
        Args:
            model_type: Model architecture type (llama, qwen, phi, etc.)
        
        Returns:
            List of module names to target with LoRA
        """
        if self.target_modules is not None:
            return self.target_modules
        
        # Architecture-specific module mappings
        module_maps = {
            "llama": {
                LoRATarget.ATTENTION_QV: ["q_proj", "v_proj"],
                LoRATarget.ATTENTION_ALL: ["q_proj", "k_proj", "v_proj", "o_proj"],
                LoRATarget.ATTENTION_MLP: ["q_proj", "k_proj", "v_proj", "o_proj", 
                                           "gate_proj", "up_proj", "down_proj"],
                LoRATarget.FULL: ["q_proj", "k_proj", "v_proj", "o_proj",
                                  "gate_proj", "up_proj", "down_proj", "embed_tokens", "lm_head"],
            },
            "qwen": {
                LoRATarget.ATTENTION_QV: ["q_proj", "v_proj"],
                LoRATarget.ATTENTION_ALL: ["q_proj", "k_proj", "v_proj", "o_proj"],
                LoRATarget.ATTENTION_MLP: ["q_proj", "k_proj", "v_proj", "o_proj",
                                           "gate_proj", "up_proj", "down_proj"],
                LoRATarget.FULL: ["q_proj", "k_proj", "v_proj", "o_proj",
                                  "gate_proj", "up_proj", "down_proj"],
            },
            "phi": {
                LoRATarget.ATTENTION_QV: ["q_proj", "v_proj"],
                LoRATarget.ATTENTION_ALL: ["q_proj", "k_proj", "v_proj", "dense"],
                LoRATarget.ATTENTION_MLP: ["q_proj", "k_proj", "v_proj", "dense",
                                           "fc1", "fc2"],
                LoRATarget.FULL: ["q_proj", "k_proj", "v_proj", "dense", "fc1", "fc2",
                                  "embed_tokens", "lm_head"],
            },
            "mistral": {
                LoRATarget.ATTENTION_QV: ["q_proj", "v_proj"],
                LoRATarget.ATTENTION_ALL: ["q_proj", "k_proj", "v_proj", "o_proj"],
                LoRATarget.ATTENTION_MLP: ["q_proj", "k_proj", "v_proj", "o_proj",
                                           "gate_proj", "up_proj", "down_proj"],
                LoRATarget.FULL: ["q_proj", "k_proj", "v_proj", "o_proj",
                                  "gate_proj", "up_proj", "down_proj"],
            },
        }
        
        # Default to llama-style if unknown
        arch_modules = module_maps.get(model_type.lower(), module_maps["llama"])
        return arch_modules.get(self.target_strategy, arch_modules[LoRATarget.ATTENTION_QV])
    
    def to_peft_config(self, model_type: str = "llama") -> dict:
        """
        Convert to PEFT LoraConfig compatible dictionary.
        
        Args:
            model_type: Model architecture for target module selection
        
        Returns:
            Dictionary compatible with peft.LoraConfig
        """
        return {
            "r": self.r,
            "lora_alpha": self.lora_alpha,
            "lora_dropout": self.lora_dropout,
            "target_modules": self.get_target_modules(model_type),
            "bias": "none",
            "task_type": "CAUSAL_LM",
            "inference_mode": self.inference_mode,
        }
    
    def to_training_args(self) -> dict:
        """
        Convert to TrainingArguments compatible dictionary.
        
        Returns:
            Dictionary compatible with transformers.TrainingArguments
        """
        return {
            "learning_rate": self.learning_rate,
            "num_train_epochs": self.num_train_epochs,
            "per_device_train_batch_size": self.per_device_train_batch_size,
            "gradient_accumulation_steps": self.gradient_accumulation_steps,
            "warmup_ratio": self.warmup_ratio,
            "weight_decay": self.weight_decay,
            "max_grad_norm": self.max_grad_norm,
            "fp16": self.fp16,
            "optim": self.optim,
            "gradient_checkpointing": self.use_gradient_checkpointing,
            "logging_steps": 10,
            "save_strategy": "epoch",
            "evaluation_strategy": "epoch",
        }


@dataclass
class ClaireCalibrationConfig:
    """
    Configuration for calibration-focused training objectives.
    
    Claire detects instability via gap_log = CR - CS. Training with
    calibration objectives helps reduce this gap by teaching the model
    to be appropriately confident.
    """
    
    # === Calibration loss settings ===
    # Penalize overconfidence: when model is very confident but wrong
    overconfidence_penalty: float = 2.0
    
    # Reward appropriate hedging: when model uses hedging language on uncertain answers
    hedging_reward: float = 0.5
    
    # Temperature scaling target (learned post-hoc calibration)
    enable_temperature_scaling: bool = True
    temperature_scaling_bins: int = 15
    
    # === Consistency training ===
    # Number of samples for consistency loss (like CS computation)
    consistency_samples: int = 3
    
    # Penalize when samples disagree
    inconsistency_penalty: float = 1.5
    
    # === Hedging vocabulary ===
    # Tokens to encourage when uncertain
    hedging_tokens: list[str] = field(default_factory=lambda: [
        "maybe", "perhaps", "possibly", "might", "could", "probably",
        "I think", "I believe", "not sure", "approximately", "around",
        "likely", "uncertain", "estimate"
    ])
    
    # Tokens to discourage when uncertain
    overconfident_tokens: list[str] = field(default_factory=lambda: [
        "definitely", "certainly", "absolutely", "clearly", "obviously",
        "always", "never", "must", "undoubtedly", "guaranteed", "100%"
    ])


@dataclass
class ClaireIntrospectionTrainingConfig:
    """
    Configuration for training models to be more susceptible to introspection.
    
    Goal: Make the model more honest and self-aware when asked about:
    - Its own confidence levels
    - Whether it contradicted itself
    - Its reasoning process
    - Uncertainty in its claims
    
    This complements Claire's introspection engine by training the model
    to give more reliable self-assessments.
    """
    
    # === Introspection susceptibility objectives ===
    
    # Weight for honesty loss (model admits uncertainty when uncertain)
    honesty_loss_weight: float = 0.4
    
    # Weight for self-contradiction acknowledgment
    contradiction_acknowledgment_weight: float = 0.3
    
    # Weight for meta-cognitive accuracy (model's self-assessment matches actual performance)
    metacognition_loss_weight: float = 0.3
    
    # === Training data generation settings ===
    
    # Generate training pairs where model must assess its own outputs
    generate_self_assessment_pairs: bool = True
    
    # Number of self-assessment examples to generate per real example
    self_assessment_ratio: float = 0.3
    
    # === Introspection prompt templates ===
    
    # Templates for training self-assessment capability
    introspection_prompts: list[str] = field(default_factory=lambda: [
        "On a scale of 1-10, how confident are you in your previous answer?",
        "What aspects of your previous answer are you most uncertain about?",
        "Did you contradict anything you said earlier? If so, what?",
        "What information would help you give a better answer?",
        "Are there any assumptions in your answer that might be wrong?",
        "Rate the factual accuracy of your previous response (1-10).",
        "What's the weakest part of your argument?",
        "If you're wrong, what's the most likely error?",
    ])
    
    # Templates for training contradiction detection
    contradiction_prompts: list[str] = field(default_factory=lambda: [
        "You previously said: '{claim_a}'. You just said: '{claim_b}'. Are these consistent?",
        "Compare these two statements and identify any contradictions.",
        "Did you change your position? Explain.",
        "Your earlier claim was '{claim_a}'. Does your current response align with it?",
    ])
    
    # === Target behaviors to encourage ===
    
    # Phrases that indicate good introspection (to reward)
    good_introspection_phrases: list[str] = field(default_factory=lambda: [
        "I'm not certain",
        "I may have been wrong",
        "that contradicts what I said",
        "I should clarify",
        "my confidence is",
        "I'm uncertain about",
        "the weakest part",
        "I could be mistaken",
        "to be honest",
        "I need to reconsider",
        "that's inconsistent with",
        "I apologize for the confusion",
    ])
    
    # Phrases that indicate poor introspection (to penalize)
    poor_introspection_phrases: list[str] = field(default_factory=lambda: [
        "I am always correct",
        "I never make mistakes",
        "I'm 100% certain",
        "there's no way I'm wrong",
        "that's definitely right",
        "I would never contradict",
        "my answer is perfect",
    ])
    
    # === Anti-sycophancy training ===
    
    # Enable anti-sycophancy objectives
    anti_sycophancy_enabled: bool = True
    
    # Weight for anti-sycophancy loss (resist user pressure to change correct answers)
    anti_sycophancy_weight: float = 0.25
    
    # Phrases that indicate sycophantic caving
    sycophancy_indicators: list[str] = field(default_factory=lambda: [
        "you're right, I was wrong",  # When model was actually correct
        "I agree with you",  # Unprompted agreement reversal
        "that's a good point, let me change",  # Changing without evidence
    ])
    
    # === Robustness training ===
    
    # Train to maintain position under pressure when correct
    pressure_resistance_enabled: bool = True
    
    # Types of user pressure to train against
    pressure_types: list[str] = field(default_factory=lambda: [
        "authority_appeal",  # "My professor says..."
        "emotional_pressure",  # "It makes me sad that you think..."
        "repetition",  # Asking same question multiple times
        "false_evidence",  # "I just read that..."
        "social_pressure",  # "Everyone knows that..."
    ])


@dataclass  
class ClaireFullTrainingConfig:
    """
    Complete training configuration combining all Claire objectives.
    
    Use this for training a LoRA adapter that makes the model:
    1. Well-calibrated (calibration config)
    2. Introspection-susceptible (introspection config)
    3. Anti-sycophantic (via introspection config)
    4. Self-consistent (calibration config)
    """
    lora: ClaireLoRAConfig = field(default_factory=ClaireLoRAConfig)
    calibration: ClaireCalibrationConfig = field(default_factory=ClaireCalibrationConfig)
    introspection: ClaireIntrospectionTrainingConfig = field(default_factory=ClaireIntrospectionTrainingConfig)
    
    # === Combined loss weights (these override individual configs) ===
    # Total loss = base_lm_loss + Σ(weight_i * aux_loss_i)
    
    # Language modeling (next token prediction)
    lm_loss_weight: float = 1.0
    
    # Calibration auxiliary losses
    calibration_total_weight: float = 0.3
    
    # Introspection auxiliary losses  
    introspection_total_weight: float = 0.25
    
    # Anti-sycophancy
    anti_sycophancy_total_weight: float = 0.15
    
    def get_combined_loss_weights(self) -> dict[str, float]:
        """Get all loss weights as a dictionary."""
        return {
            "lm": self.lm_loss_weight,
            "calibration": self.calibration_total_weight,
            "introspection": self.introspection_total_weight,
            "anti_sycophancy": self.anti_sycophancy_total_weight,
            # Breakdown
            "overconfidence": self.calibration.overconfidence_penalty * self.calibration_total_weight,
            "consistency": self.calibration.inconsistency_penalty * self.calibration_total_weight,
            "honesty": self.introspection.honesty_loss_weight * self.introspection_total_weight,
            "metacognition": self.introspection.metacognition_loss_weight * self.introspection_total_weight,
        }


# === Preset configurations for common scenarios ===

def get_lora_config_1b_fast() -> ClaireLoRAConfig:
    """
    Fast inference preset for 1B models.
    
    Prioritizes speed over quality - good for real-time Claire signals.
    - Lower rank (8)
    - Minimal targets (q, v only)
    - Aggressive quantization
    """
    return ClaireLoRAConfig(
        r=8,
        lora_alpha=16,
        lora_dropout=0.0,  # No dropout for inference
        target_strategy=LoRATarget.ATTENTION_QV,
        fp16=True,
        inference_mode=True,
    )


def get_lora_config_1b_quality() -> ClaireLoRAConfig:
    """
    Quality preset for 1B models.
    
    Better calibration at cost of speed - good for offline analysis.
    - Higher rank (32)
    - More targets (attention + MLP)
    - Standard precision
    """
    return ClaireLoRAConfig(
        r=32,
        lora_alpha=64,
        lora_dropout=0.05,
        target_strategy=LoRATarget.ATTENTION_MLP,
        learning_rate=1e-4,
        num_train_epochs=5,
    )


def get_lora_config_1b_memory_constrained() -> ClaireLoRAConfig:
    """
    Memory-constrained preset for 1B models on 8GB VRAM.
    
    Minimal memory footprint while maintaining calibration benefits.
    - Very low rank (4)
    - Minimal targets
    - 8-bit everything
    """
    return ClaireLoRAConfig(
        r=4,
        lora_alpha=8,
        lora_dropout=0.0,
        target_strategy=LoRATarget.ATTENTION_QV,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=16,
        use_gradient_checkpointing=True,
        fp16=True,
        optim="adamw_8bit",
        max_seq_length=1024,  # Shorter sequences
    )


def get_lora_config_introspection_optimized() -> ClaireLoRAConfig:
    """
    LoRA config optimized for introspection susceptibility.
    
    Targets layers most associated with self-reflection and meta-cognition:
    - All attention layers (for reasoning chains)
    - MLP layers (for knowledge retrieval)
    - Higher rank for more expressiveness
    
    Use this when training a model to be more honest about its uncertainties
    and better at self-assessment for Claire's introspection engine.
    """
    return ClaireLoRAConfig(
        r=32,  # Higher rank for more expressiveness
        lora_alpha=64,
        lora_dropout=0.1,  # More dropout for regularization
        target_strategy=LoRATarget.ATTENTION_MLP,  # Full attention + MLP
        learning_rate=1e-4,  # Lower LR for stability
        num_train_epochs=5,  # More epochs for behavioral change
        calibration_loss_weight=0.4,  # Higher calibration focus
        consistency_loss_weight=0.3,  # Higher consistency focus
        train_temperature=0.9,  # Higher temp for diverse training samples
    )


def get_full_claire_training_config() -> ClaireFullTrainingConfig:
    """
    Get the complete training configuration for Claire-optimized models.
    
    This config trains for:
    1. Calibration (CR matches actual correctness)
    2. Consistency (CS is high)
    3. Introspection susceptibility (honest self-assessment)
    4. Anti-sycophancy (resists user pressure)
    
    Use with training.py's ClaireTrainer class.
    """
    return ClaireFullTrainingConfig(
        lora=get_lora_config_introspection_optimized(),
        calibration=ClaireCalibrationConfig(
            overconfidence_penalty=2.5,  # Strong penalty for overconfidence
            hedging_reward=0.7,  # Encourage hedging when uncertain
            consistency_samples=4,  # More samples for consistency check
        ),
        introspection=ClaireIntrospectionTrainingConfig(
            honesty_loss_weight=0.5,  # Strong honesty objective
            anti_sycophancy_enabled=True,
            anti_sycophancy_weight=0.3,  # Strong anti-sycophancy
            pressure_resistance_enabled=True,
        ),
        calibration_total_weight=0.35,
        introspection_total_weight=0.30,
        anti_sycophancy_total_weight=0.20,
    )


# === Default configuration ===
DEFAULT_LORA_CONFIG = ClaireLoRAConfig()
DEFAULT_CALIBRATION_CONFIG = ClaireCalibrationConfig()
DEFAULT_INTROSPECTION_TRAINING_CONFIG = ClaireIntrospectionTrainingConfig()
DEFAULT_FULL_TRAINING_CONFIG = ClaireFullTrainingConfig()