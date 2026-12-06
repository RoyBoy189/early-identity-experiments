"""
Mercy v0.04 Configuration System

This module contains all configuration parameters for Mercy v0.04,
including the recommended starting values from the implementation plan.
"""

from dataclasses import dataclass
from typing import Dict, Any
import json


@dataclass
class RelationalConsistencyConfig:
    """Configuration for the Relational Consistency Engine"""
    similarity_threshold: float = 0.7  # Lowered from 0.8 - allow more reinforcement
    consolidation_threshold: float = 0.4  # Lowered from 0.6 - enable more merging
    stability_decay: float = 0.99
    merge_window: int = 20  # Reduced from 50 - more frequent consolidation
    context_dimension: int = 16
    max_patterns: int = 1000
    pattern_decay_rate: float = 0.95


@dataclass
class BoundedInfluencePPOConfig:
    """Configuration for Bounded Influence PPO"""
    base_learning_rate: float = 0.0003
    base_entropy_coef: float = 0.01
    max_lr_change: float = 0.2
    max_entropy_change: float = 0.3
    parameter_adjustment_rate: float = 0.05
    min_lr_multiplier: float = 0.5
    max_lr_multiplier: float = 1.5
    min_entropy_multiplier: float = 0.1
    max_entropy_multiplier: float = 2.0
    hidden_size: int = 128
    num_layers: int = 2


@dataclass
class SilenceEngineConfig:
    """Configuration for Silence Engine v0.04"""
    stability_threshold: float = 0.2    # Activate when stability drops below this
    reinforcement_cycles: int = 50      # How long to reinforce during silence
    cooldown_period: int = 100          # Reduced cooldown for more responsive activation
    stability_history_window: int = 50  # Smaller window for faster response


@dataclass
class StateEncoderConfig:
    """Configuration for State Encoder"""
    environment_dim: int = 15
    normalization_rate: float = 0.01
    stability_threshold: float = 0.1
    min_std_value: float = 0.1
    observation_count_threshold: int = 10


@dataclass
class ScarMemoryConfig:
    """Configuration for Simplified Scar Memory"""
    max_scars: int = 5000
    relevance_threshold: float = 0.3
    max_results: int = 10
    decay_rate: float = 0.98
    min_confidence: float = 0.1


@dataclass
class SystemConfig:
    """Configuration for System Coordination"""
    update_frequency: int = 1
    logging_interval: int = 100
    checkpoint_frequency: int = 1000
    max_cycles: int = 10000
    enable_silence: bool = True
    enable_parameter_modulation: bool = True


@dataclass
class MercyV04Config:
    """Main configuration class for Mercy v0.04"""
    relational: RelationalConsistencyConfig
    ppo: BoundedInfluencePPOConfig
    silence: SilenceEngineConfig
    state_encoder: StateEncoderConfig
    scar_memory: ScarMemoryConfig
    system: SystemConfig
    
    def __init__(self):
        self.relational = RelationalConsistencyConfig()
        self.ppo = BoundedInfluencePPOConfig()
        self.silence = SilenceEngineConfig()
        self.state_encoder = StateEncoderConfig()
        self.scar_memory = ScarMemoryConfig()
        self.system = SystemConfig()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary"""
        return {
            'relational': {
                'similarity_threshold': self.relational.similarity_threshold,
                'consolidation_threshold': self.relational.consolidation_threshold,
                'stability_decay': self.relational.stability_decay,
                'merge_window': self.relational.merge_window,
                'context_dimension': self.relational.context_dimension,
                'max_patterns': self.relational.max_patterns,
                'pattern_decay_rate': self.relational.pattern_decay_rate
            },
            'ppo': {
                'base_learning_rate': self.ppo.base_learning_rate,
                'base_entropy_coef': self.ppo.base_entropy_coef,
                'max_lr_change': self.ppo.max_lr_change,
                'max_entropy_change': self.ppo.max_entropy_change,
                'parameter_adjustment_rate': self.ppo.parameter_adjustment_rate,
                'min_lr_multiplier': self.ppo.min_lr_multiplier,
                'max_lr_multiplier': self.ppo.max_lr_multiplier,
                'min_entropy_multiplier': self.ppo.min_entropy_multiplier,
                'max_entropy_multiplier': self.ppo.max_entropy_multiplier,
                'hidden_size': self.ppo.hidden_size,
                'num_layers': self.ppo.num_layers
            },
            'silence': {
                'degradation_threshold': self.silence.degradation_threshold,
                'correction_threshold': self.silence.correction_threshold,
                'consolidation_cycles': self.silence.consolidation_cycles,
                'cooldown_period': self.silence.cooldown_period,
                'stability_history_window': self.silence.stability_history_window,
                'pattern_merge_threshold': self.silence.pattern_merge_threshold,
                'weak_pattern_threshold': self.silence.weak_pattern_threshold
            },
            'state_encoder': {
                'environment_dim': self.state_encoder.environment_dim,
                'normalization_rate': self.state_encoder.normalization_rate,
                'stability_threshold': self.state_encoder.stability_threshold,
                'min_std_value': self.state_encoder.min_std_value,
                'observation_count_threshold': self.state_encoder.observation_count_threshold
            },
            'scar_memory': {
                'max_scars': self.scar_memory.max_scars,
                'relevance_threshold': self.scar_memory.relevance_threshold,
                'max_results': self.scar_memory.max_results,
                'decay_rate': self.scar_memory.decay_rate,
                'min_confidence': self.scar_memory.min_confidence
            },
            'system': {
                'update_frequency': self.system.update_frequency,
                'logging_interval': self.system.logging_interval,
                'checkpoint_frequency': self.system.checkpoint_frequency,
                'max_cycles': self.system.max_cycles,
                'enable_silence': self.system.enable_silence,
                'enable_parameter_modulation': self.system.enable_parameter_modulation
            }
        }
    
    def save_config(self, filepath: str):
        """Save configuration to JSON file"""
        with open(filepath, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)
    
    @classmethod
    def load_config(cls, filepath: str) -> 'MercyV04Config':
        """Load configuration from JSON file"""
        with open(filepath, 'r') as f:
            config_dict = json.load(f)
        
        config = cls()
        
        # Update relational config
        if 'relational' in config_dict:
            for key, value in config_dict['relational'].items():
                if hasattr(config.relational, key):
                    setattr(config.relational, key, value)
        
        # Update ppo config
        if 'ppo' in config_dict:
            for key, value in config_dict['ppo'].items():
                if hasattr(config.ppo, key):
                    setattr(config.ppo, key, value)
        
        # Update silence config
        if 'silence' in config_dict:
            for key, value in config_dict['silence'].items():
                if hasattr(config.silence, key):
                    setattr(config.silence, key, value)
        
        # Update state_encoder config
        if 'state_encoder' in config_dict:
            for key, value in config_dict['state_encoder'].items():
                if hasattr(config.state_encoder, key):
                    setattr(config.state_encoder, key, value)
        
        # Update scar_memory config
        if 'scar_memory' in config_dict:
            for key, value in config_dict['scar_memory'].items():
                if hasattr(config.scar_memory, key):
                    setattr(config.scar_memory, key, value)
        
        # Update system config
        if 'system' in config_dict:
            for key, value in config_dict['system'].items():
                if hasattr(config.system, key):
                    setattr(config.system, key, value)
        
        return config


def create_default_config() -> MercyV04Config:
    """Create default Mercy v0.04 configuration"""
    return MercyV04Config()


if __name__ == "__main__":
    # Create and save default configuration
    config = create_default_config()
    config.save_config("mercy_v0_04_default_config.json")
    print("Default Mercy v0.04 configuration saved to mercy_v0_04_default_config.json")
