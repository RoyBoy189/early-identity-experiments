Use this path when you want the preregistered Claire Jr `qwen2.5-coder:7b` comparison without loading the 7B model on the local desktop.

## Scope

- This phase is standalone Claire-lane evidence hardening only.
- The local baseline is `dev + shadow_reviewed`.
- Kaggle adds only the pinned 7B mode.
- `held_out` support exists in code, but blind held-out content is deferred and must be authored in a separate session.

## Fixed Models

- local floor: `llama3.2:1b`
- Kaggle candidate alias: `qwen2.5-coder:7b`
- Kaggle model repo: `Qwen/Qwen2.5-Coder-7B-Instruct`

Do not swap model identifiers in this phase. That changes the baseline id.

## 1. Build The Local Baseline

Run the local bakeoff first:

```powershell
python run_claire_jr_translation_bakeoff.py --bucket all
```

That writes a JSON artifact under `experiments/out/` containing:

- `baseline_id`
- `audit_manifest`
- `audit_result`
- separate `dev` and `shadow_reviewed` bucket reports
- the preregistered local modes: `deterministic-only` and `llama3.2:1b`

`comparison_complete` stays `false` locally because the 7B mode is still missing.

## 2. Submit The Kaggle Run

Dry-run the bundle build:

```powershell
python run_claire_jr_translation_kaggle_remote.py `
  --bucket all `
  --local-baseline-json experiments/out/claire_jr_translation_bakeoff_all_YYYYMMDD_HHMMSS.json `
  --dry-run
```

Submit and wait:

```powershell
python run_claire_jr_translation_kaggle_remote.py `
  --bucket all `
  --accelerator NvidiaTeslaT4 `
  --local-baseline-json experiments/out/claire_jr_translation_bakeoff_all_YYYYMMDD_HHMMSS.json
```

The remote bundle always carries the local baseline JSON. Kaggle does not recreate the local modes.

## 3. Kaggle Notebook Mode

If you want to run inside a Kaggle notebook directly:

```python
!pip install -q transformers accelerate bitsandbytes sentencepiece
```

```python
!python mercy_v2/run_claire_jr_translation_bakeoff_kaggle.py \
  --bucket all \
  --hf-model Qwen/Qwen2.5-Coder-7B-Instruct \
  --model-alias qwen2.5-coder:7b \
  --local-baseline-json /kaggle/input/claire-local-baseline/claire_jr_translation_bakeoff_all_YYYYMMDD_HHMMSS.json
```

## Output

The Kaggle run writes:

- `experiments/out/claire_jr_translation_kaggle_<bucket>_<timestamp>.json`
- `experiments/out/claire_jr_translation_kaggle_<bucket>_<timestamp>.md`

The downloaded top-level artifacts are:

- `claire_jr_translation_result.json`
- `claire_jr_translation_result.md`
- `claire_jr_translation_result_manifest.json`

`comparison_complete` is `true` only when all three preregistered modes are present in the merged artifact.

## Held-Out Note

Do not author held-out rows in this session. When the blind held-out file exists later, the runner will require:

- the held-out JSONL path
- a matching current local baseline id
- green `dev` and `shadow_reviewed` bucket reports before held-out execution
