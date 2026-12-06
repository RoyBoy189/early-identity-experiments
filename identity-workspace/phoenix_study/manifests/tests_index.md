# Tests Index

These are the most useful live tests if you want to understand what Phoenix is actually claiming.

## Runtime / Replay

- [tests/test_phoenix_trace_replay.py](../../tests/test_phoenix_trace_replay.py)
- [tests/test_phoenix_trace_adversarial.py](../../tests/test_phoenix_trace_adversarial.py)
- [tests/test_phoenix_cross_layer_replay_experiment.py](../../tests/test_phoenix_cross_layer_replay_experiment.py)

## Surfaces / Training

- [tests/test_phoenix_surface_compiler.py](../../tests/test_phoenix_surface_compiler.py)
- [tests/test_phoenix_phase_a_surface_pipeline.py](../../tests/test_phoenix_phase_a_surface_pipeline.py)
- [tests/test_phoenix_witness_surface_kaggle_bundle.py](../../tests/test_phoenix_witness_surface_kaggle_bundle.py)
- [tests/test_phoenix_witness_baseline_prep.py](../../tests/test_phoenix_witness_baseline_prep.py)
- [tests/test_phoenix_witness_adjudication.py](../../tests/test_phoenix_witness_adjudication.py)

## Closure / Counterfeit / Persistence

- [tests/test_phoenix_closure_family_experiment.py](../../tests/test_phoenix_closure_family_experiment.py)
- [tests/test_phoenix_closure_composition_experiment.py](../../tests/test_phoenix_closure_composition_experiment.py)
- [tests/test_phoenix_closure_composition_stress_experiment.py](../../tests/test_phoenix_closure_composition_stress_experiment.py)
- [tests/test_phoenix_counterfeit_closure_experiment.py](../../tests/test_phoenix_counterfeit_closure_experiment.py)
- [tests/test_phoenix_structured_counterfeit_closure_experiment.py](../../tests/test_phoenix_structured_counterfeit_closure_experiment.py)
- [tests/test_phoenix_pressure_coherence_release_experiment.py](../../tests/test_phoenix_pressure_coherence_release_experiment.py)
- [tests/test_phoenix_pressure_release_extended_experiment.py](../../tests/test_phoenix_pressure_release_extended_experiment.py)

## Factor-First / Residue

- [tests/test_phoenix_factor_state_compiler_registry.py](../../tests/test_phoenix_factor_state_compiler_registry.py)
- [tests/test_phoenix_factor_state_compiler_replay_experiment.py](../../tests/test_phoenix_factor_state_compiler_replay_experiment.py)
- [tests/test_phoenix_factor_state_compiler_extended_replay_experiment.py](../../tests/test_phoenix_factor_state_compiler_extended_replay_experiment.py)
- [tests/test_phoenix_factor_state_compiler_seam_fixture_registry_v2.py](../../tests/test_phoenix_factor_state_compiler_seam_fixture_registry_v2.py)
- [tests/test_phoenix_factor_state_action_residue.py](../../tests/test_phoenix_factor_state_action_residue.py)

## Ledger / Kairos Ops

- [tests/test_kairos_closure_ops.py](../../tests/test_kairos_closure_ops.py)
- [tests/test_kairos_commitment_ledger_runtime.py](../../tests/test_kairos_commitment_ledger_runtime.py)

## Suggested Test Reading Order

1. `test_phoenix_surface_compiler.py`
2. `test_phoenix_trace_replay.py`
3. `test_phoenix_factor_state_compiler_registry.py`
4. `test_phoenix_factor_state_compiler_extended_replay_experiment.py`
5. `test_phoenix_factor_state_action_residue.py`
