# Phoenix Study Folder

This folder is a study workspace for Phoenix.

I did **not** move the live runtime code out of its original paths, because that would break imports, tests, and Kaggle/training paths. Instead, this folder gives you:

- copied architecture and experiment notes
- copied background context documents
- indexed links into the live code, tests, logs, and training assets

## What Phoenix Currently Is

The cleanest current picture is:

1. `WitnessSurfaceV1` compiles structured answer-time state.
2. The witness emits typed factors instead of one brittle combined class.
3. `factor_state_compiler.py` compiles those factors into `JointStateV1`.
4. `factor_state_action_residue.py` adds a provisional action plus residue.
5. `factor_state_kairos_policy.py` lets Kairos use that proposal without giving up deterministic authority.
6. Closure ops, commitment ledger, and Dream stay external to the witness.

The main unresolved issue is still the **action seam**:

- when should Phoenix `ALLOW_COMMIT`
- when should it `HOLD_CLARIFY`
- when should it `DEFER`
- when should it require stronger external authority for `reopen` / `revise`

## Best Reading Order

If you want the shortest path to understanding the architecture, read in this order:

1. [foundational_theorems_reference.md.pdf](context/foundational_theorems_reference.md.pdf)
2. [phoenix_working_notes_v1.md](docs/root_notes/phoenix_working_notes_v1.md)
3. [phoenix_closure_table_v1.md](docs/experiments_out/phoenix_closure_table_v1.md)
4. [phoenix_witness_wrapper_contract_v3.md](docs/experiments_out/phoenix_witness_wrapper_contract_v3.md)
5. [phoenix_typed_structural_surfaces_v2.md](docs/experiments_out/phoenix_typed_structural_surfaces_v2.md)
6. [phoenix_factor_state_compiler_v1.md](docs/experiments_out/phoenix_factor_state_compiler_v1.md)
7. [phoenix_theorem_alignment_audit_v1.md](docs/experiments_out/phoenix_theorem_alignment_audit_v1.md)
8. [phoenix_factor_state_compiler_extended_replay_experiment_2026-05-20.md](docs/experiments_out/phoenix_factor_state_compiler_extended_replay_experiment_2026-05-20.md)
9. [phoenix_factor_state_action_residue_experiment_2026-05-20.md](docs/experiments_out/phoenix_factor_state_action_residue_experiment_2026-05-20.md)
10. [runtime_code_index.md](manifests/runtime_code_index.md)

## Folder Layout

- `docs/experiments_out/`
  - copied Phoenix experiment and design notes from `experiments/out`
- `docs/root_notes/`
  - copied root-level Phoenix notes
- `context/`
  - copied background documents that matter for Phoenix
- `manifests/`
  - live indexes into code, tests, logs, and training assets

## Start Here If You Want The Code Fast

- [runtime_code_index.md](manifests/runtime_code_index.md)
- [tests_index.md](manifests/tests_index.md)
- [logs_and_runs_index.md](manifests/logs_and_runs_index.md)
- [training_index.md](manifests/training_index.md)

## One Honest Warning

Phoenix has enough real structure now that it is worth studying seriously.

But the architecture is also dense enough that it can turn into a maze if you read everything in chronological order. Read the surfaces and compiler docs first, then the replay/audit material, then the runtime code.
