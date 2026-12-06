# Dave PacketAuditor Kaggle Runbook

Use this path when you want to evaluate `qwen2.5-coder:7b` without pulling it onto the local machine.

## What This Does

- runs the Dave PacketAuditor held-out bakeoff on Kaggle with a Hugging Face local model
- keeps the exact Mercy packet corpus and scoring logic
- optionally compares the Kaggle candidate against a previously exported strong-baseline JSON
- can be launched directly from this machine through the Kaggle CLI/API

## Remote Launch From This Machine

Dry-run bundle build:

```powershell
python mercy_v2/run_dave_packet_auditor_kaggle_remote.py --dry-run
```

Submit and wait for the remote run:

```powershell
python mercy_v2/run_dave_packet_auditor_kaggle_remote.py `
  --bucket held_out `
  --accelerator NvidiaTeslaT4
```

Submit with imported strong baseline:

```powershell
python mercy_v2/run_dave_packet_auditor_kaggle_remote.py `
  --bucket held_out `
  --accelerator NvidiaTeslaT4 `
  --strong-baseline-json mercy_v2/experiments/out/dave_packet_auditor_bakeoff_held_out_YYYYMMDD_HHMMSS.json `
  --strong-baseline-model gemma4:31b-cloud
```

The remote launcher:

- builds a minimal temporary Kaggle kernel bundle
- pushes it with GPU + internet enabled
- waits for completion unless `--no-wait` is used
- downloads the result artifacts to `mercy_v2/experiments/out/kaggle_remote/...`

## Files To Upload

Upload the `mercy_v2/` folder to the Kaggle notebook working directory or as a Kaggle dataset.

Optional:

- upload a prior local strong-baseline JSON from `run_dave_packet_auditor_bakeoff.py`
- pass it with `--strong-baseline-json` if you want a final admission decision

## Kaggle Setup

1. Turn on GPU.
2. Turn on internet if the model is not already cached.
3. Install runtime packages:

```python
!pip install -q transformers accelerate bitsandbytes sentencepiece
```

## Run

Candidate-only run:

```python
!python mercy_v2/run_dave_packet_auditor_bakeoff_kaggle.py \
  --bucket held_out \
  --hf-model Qwen/Qwen2.5-Coder-7B-Instruct \
  --model-alias qwen2.5-coder:7b
```

Candidate plus imported strong baseline:

```python
!python mercy_v2/run_dave_packet_auditor_bakeoff_kaggle.py \
  --bucket held_out \
  --hf-model Qwen/Qwen2.5-Coder-7B-Instruct \
  --model-alias qwen2.5-coder:7b \
  --strong-baseline-json /kaggle/input/dave-baselines/dave_packet_auditor_bakeoff_held_out_YYYYMMDD_HHMMSS.json \
  --strong-baseline-model gemma4:31b-cloud
```

## Output

The script writes:

- `mercy_v2/experiments/out/dave_packet_auditor_kaggle_<bucket>_<timestamp>.json`
- `mercy_v2/experiments/out/dave_packet_auditor_kaggle_<bucket>_<timestamp>.md`

The JSON includes:

- candidate metrics
- optional imported strong baseline metrics
- admission status
- runtime metadata including GPU name and whether 4-bit quantization was used

## Notes

- Without `--strong-baseline-json`, admission stays pending with reason `strong_baseline_json_missing`.
- The Kaggle path is intentionally Hugging Face based. It does not require Ollama on Kaggle.
- Default mode uses 4-bit quantization to reduce VRAM pressure on free GPUs.
