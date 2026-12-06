# Residue Framework Experimental Protocol

## ?? Strict Anti-Bias Rules (From Research Guidebook)

1. **No Cherry-Picking**: All experiments run to completion, no selective reporting
2. **No Fine-Tuning Mid-Run**: Fixed parameters before each experiment run  
3. **Fixed Arms**: Pre-defined experimental conditions
4. **Replication**: Multiple runs with different seeds
5. **Adversarial Testing**: Stress scenarios to test robustness
6. **Audit Scripts**: First-class artifacts for validation

## Experimental Phases

### Phase 1: Synthetic Validation
- Validate residue mathematics in controlled environment
- Synthetic candidate generation with known ground truth
- Metrics: Regret accuracy, trace vector fidelity, half-life estimation

### Phase 2: Integration Testing  
- Test residue integration with existing Organism runtime
- Controlled conversation scenarios with known censorship patterns
- Metrics: Detection accuracy, false positive/negative rates

### Phase 3: Real-world Validation
- Validate in realistic conversation scenarios
- Structured conversation templates with varied censorship profiles
- Metrics: Precision, recall, F1-score, system stability
