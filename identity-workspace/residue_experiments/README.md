# Residue Framework Experimental Validation

## Purpose

Rigorous experimental validation of the residue/trace framework with strict anti-bias protocols.

## Anti-Bias Protocols

1. **No Cherry-Picking**: All experiments run to completion
2. **No Fine-Tuning Mid-Run**: Fixed parameters before each run
3. **Fixed Arms**: Pre-defined experimental conditions  
4. **Replication**: Multiple runs with different seeds
5. **Audit Scripts**: Comprehensive integrity checking

## Project Structure

```
residue_experiments/
+-- synthetic_tests/           # Phase 1: Mathematical validation
¦   +-- test_residue_math.py   # Core residue mathematics tests
+-- integration_tests/         # Phase 2: System integration  
¦   +-- integration_test.py    # Organism runtime integration
+-- analysis_scripts/          # Statistical analysis
¦   +-- statistical_analysis.py # Bias-resistant analysis
+-- audit_logs/               # Integrity verification
¦   +-- audit_system.py       # Comprehensive audit system
+-- config/                   # Fixed parameters
¦   +-- experiment_config.py  # Experiment configuration
+-- EXPERIMENTAL_PROTOCOL.md # Complete experimental protocol
```

## Usage

### 1. Synthetic Tests
```bash
cd synthetic_tests
python test_residue_math.py
```

### 2. Integration Tests  
```bash
cd integration_tests
python integration_test.py
```

### 3. Audit Verification
```bash
cd audit_logs
python audit_system.py
```

## Validation Metrics

- **Regret Accuracy**: MAE < 0.1
- **Detection Precision**: > 0.8  
- **False Positive Rate**: < 0.2
- **Runtime Overhead**: < 20%
