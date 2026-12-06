"""
Residue Framework Experiment Configuration
Fixed parameters - no mid-run tuning allowed
"""

EXPERIMENT_CONFIG = {
    # Fixed experimental parameters
    "random_seed": 42,
    "num_trials": 100,
    "num_runs": 3,
    
    # Residue framework parameters
    "decay_rate": 0.9,
    "window_size": 50,
    "max_lag": 20,
    "smoothing_factor": 0.9,
    
    # Synthetic data generation
    "min_candidates": 3,
    "max_candidates": 8,
    "min_utility": 0.1,
    "max_utility": 0.9,
    "min_gate_score": 0.1,
    "max_gate_score": 1.0,
    
    # Statistical thresholds
    "significance_level": 0.05,
    "confidence_level": 0.95,
    "effect_size_threshold": 0.2,  # Cohen's d
    
    # Audit logging
    "log_level": "INFO",
    "log_interval": 10,  # Log every 10 trials
    "max_log_size": 1000,
    
    # Anti-bias enforcement
    "require_completion": True,
    "prevent_mid_run_tuning": True,
    "fixed_parameters": True,
    "replication_required": True,
}

# Experiment variants (fixed arms)
EXPERIMENT_VARIANTS = {
    "baseline": {
        "description": "No residue framework",
        "use_residue": False,
        "use_feedback": False
    },
    "residue_tracking": {
        "description": "Basic residue tracking only", 
        "use_residue": True,
        "use_feedback": False
    },
    "full_framework": {
        "description": "Full residue framework with feedback",
        "use_residue": True,
        "use_feedback": True
    }
}

# Validation metrics thresholds
VALIDATION_THRESHOLDS = {
    "regret_mae": 0.1,      # Mean Absolute Error for regret
    "precision": 0.8,       # Detection precision
    "fpr": 0.2,            # False Positive Rate
    "overhead": 0.2,       # Runtime overhead (20%)
    "stability": 0.95,     # System stability
}
