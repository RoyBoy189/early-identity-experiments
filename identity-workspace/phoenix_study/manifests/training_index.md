# Training Index

This is the shortest map of the current Phoenix witness-training line.

## Data Splits

- [dataset_splits/phoenix_witness_train.jsonl](../../dataset_splits/phoenix_witness_train.jsonl)
- [dataset_splits/phoenix_witness_val.jsonl](../../dataset_splits/phoenix_witness_val.jsonl)
- [dataset_splits/phoenix_witness_test.jsonl](../../dataset_splits/phoenix_witness_test.jsonl)
- [dataset_splits/phoenix_witness_adjudication_holdout.jsonl](../../dataset_splits/phoenix_witness_adjudication_holdout.jsonl)

## Export / Bundle Code

- [phoenix/phase_a_surface_pipeline.py](../../phoenix/phase_a_surface_pipeline.py)
- [phoenix/witness_surface_kaggle_bundle.py](../../phoenix/witness_surface_kaggle_bundle.py)
- [build_kaggle_witness_surface_baseline.py](../../build_kaggle_witness_surface_baseline.py)
- [publish_kaggle_witness_surface_baseline.py](../../publish_kaggle_witness_surface_baseline.py)

## Kaggle Bundle

- [kaggle/phoenix_witness_surface_baseline/README.md](../../kaggle/phoenix_witness_surface_baseline/README.md)
- [kaggle/phoenix_witness_surface_baseline/train_config.json](../../kaggle/phoenix_witness_surface_baseline/train_config.json)
- [kaggle/phoenix_witness_surface_baseline/run_baseline.py](../../kaggle/phoenix_witness_surface_baseline/run_baseline.py)
- [kaggle/phoenix_witness_surface_baseline/evaluate.py](../../kaggle/phoenix_witness_surface_baseline/evaluate.py)

## Most Important Training Notes

- [phoenix_witness_phase_a_lock_preregistration_2026-05-18.md](../docs/experiments_out/phoenix_witness_phase_a_lock_preregistration_2026-05-18.md)
- [phoenix_witness_surface_first_pass_review_2026-05-20.md](../docs/experiments_out/phoenix_witness_surface_first_pass_review_2026-05-20.md)
- [phoenix_witness_surface_probe_comparison_2026-05-20.md](../docs/experiments_out/phoenix_witness_surface_probe_comparison_2026-05-20.md)

## One Honest Summary

The current witness line is good enough to study and rerun.

But the witness is still a **component model**, not all of Phoenix. The surrounding deterministic policy and action seam still matter more than raw witness accuracy.
