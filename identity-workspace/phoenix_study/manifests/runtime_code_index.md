# Runtime Code Index

This index points to the **live** Phoenix code. These files were not moved.

## Core Runtime

- [phoenix/phoenix_spine.py](../../phoenix/phoenix_spine.py)
  - spine-level state object
- [phoenix/kairos_router.py](../../phoenix/kairos_router.py)
  - current Phoenix routing/runtime seam
- [phoenix/trace_replay.py](../../phoenix/trace_replay.py)
  - trace replay entrypoint
- [phoenix/stage1_dataset.py](../../phoenix/stage1_dataset.py)
  - Stage 1 dataset construction
- [phoenix/types.py](../../phoenix/types.py)
  - Phoenix typed records
- [phoenix/config.py](../../phoenix/config.py)
  - config and constants

## Closure / Policy Research

- [phoenix/closure_family_experiment.py](../../phoenix/closure_family_experiment.py)
- [phoenix/closure_composition_experiment.py](../../phoenix/closure_composition_experiment.py)
- [phoenix/closure_composition_stress_experiment.py](../../phoenix/closure_composition_stress_experiment.py)
- [phoenix/closure_candidate_families_experiment.py](../../phoenix/closure_candidate_families_experiment.py)
- [phoenix/closure_research_helpers.py](../../phoenix/closure_research_helpers.py)

## Factor-First Path

- [phoenix/factor_state_compiler.py](../../phoenix/factor_state_compiler.py)
  - factor payload -> joint state
- [phoenix/factor_state_action_residue.py](../../phoenix/factor_state_action_residue.py)
  - provisional action + residue object
- [phoenix/factor_state_kairos_policy.py](../../phoenix/factor_state_kairos_policy.py)
  - Kairos final authority over residue proposals
- [phoenix/factor_state_compiler_fixture_registry.py](../../phoenix/factor_state_compiler_fixture_registry.py)
  - compiler fixture registry
- [phoenix/factor_state_compiler_seam_fixture_registry_v2.py](../../phoenix/factor_state_compiler_seam_fixture_registry_v2.py)
  - seam-focused fixture registry

## Surfaces / Training

- [phoenix/surface_compiler.py](../../phoenix/surface_compiler.py)
  - `WitnessSurfaceV1`, `IntraPhoenixSurfaceV1`, external handoff surfaces
- [phoenix/phase_a_surface_pipeline.py](../../phoenix/phase_a_surface_pipeline.py)
  - export pipeline and baselines
- [phoenix/witness_surface_kaggle_bundle.py](../../phoenix/witness_surface_kaggle_bundle.py)
  - Kaggle witness bundle builder
- [phoenix/witness_baseline_prep.py](../../phoenix/witness_baseline_prep.py)
- [phoenix/witness_adjudication.py](../../phoenix/witness_adjudication.py)

## External Deterministic Authority

- [kairos_closure_ops.py](../../kairos_closure_ops.py)
  - deterministic `verify_reopen` / `resolve_winner`
- [kairos_commitment_ledger.py](../../kairos_commitment_ledger.py)
  - commitment / crystallization substrate
- [nexus_kairos.py](../../nexus_kairos.py)
  - older general Kairos supervisor line

## Replay / Audit Entrypoints

- [phoenix/cross_layer_replay_experiment.py](../../phoenix/cross_layer_replay_experiment.py)
- [phoenix/factor_state_compiler_extended_replay_experiment.py](../../phoenix/factor_state_compiler_extended_replay_experiment.py)
- [phoenix/factor_state_action_residue_experiment.py](../../phoenix/factor_state_action_residue_experiment.py)
