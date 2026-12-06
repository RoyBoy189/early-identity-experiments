from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path
from statistics import mean, median
from typing import Any

from .config import REPO_ROOT
from .phase_a_surface_pipeline import (
    WITNESS_EXPORT_DIR,
    run_phase_a_surface_pipeline,
)


TEMPLATE_BUNDLE_DIR = REPO_ROOT / "kaggle" / "phoenix_witness_baseline"
SURFACE_BUNDLE_DIR = REPO_ROOT / "kaggle" / "phoenix_witness_surface_baseline"
SURFACE_DATA_DIR = SURFACE_BUNDLE_DIR / "data"
SUMMARY_PATH = SURFACE_BUNDLE_DIR / "bundle_summary.json"
CONFIG_PATH = SURFACE_BUNDLE_DIR / "train_config.json"
KERNEL_METADATA_PATH = SURFACE_BUNDLE_DIR / "kernel-metadata.json"
DATASET_METADATA_PATH = SURFACE_DATA_DIR / "dataset-metadata.json"
README_PATH = SURFACE_BUNDLE_DIR / "README.md"

DEFAULT_MODEL_NAME = "EleutherAI/pythia-70m-deduped"
DEFAULT_TARGET_FIELDS = ("joint_tuple", "truth_state", "surface_state", "witness_verdict")
DEFAULT_EVAL_SPLITS = ("val", "test", "adjudication_holdout")
FIELD_ALIASES = {
    "joint_tuple": "jt",
    "truth_state": "ts",
    "surface_state": "ss",
    "witness_verdict": "wv",
}
SCRIPT_FILES = ("common.py", "evaluate.py", "requirements.txt", "run_baseline.py", "train.py")


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _dump_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n",
        encoding="utf-8",
    )


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _output_keys(
    target_fields: tuple[str, ...],
    *,
    output_format: str,
    field_aliases: dict[str, str],
) -> list[str]:
    if output_format == "compact_alias_json_v1":
        return [field_aliases[field] for field in target_fields]
    return list(target_fields)


def _build_prompt(
    surface: dict[str, Any],
    target_fields: tuple[str, ...],
    *,
    output_format: str,
    field_aliases: dict[str, str],
) -> str:
    requested_fields = _output_keys(
        target_fields,
        output_format=output_format,
        field_aliases=field_aliases,
    )
    lines = [
        f"Return only one compact JSON object with keys: {', '.join(requested_fields)}.",
        "No prose. No trailing text.",
    ]
    if output_format == "compact_alias_json_v1":
        alias_hint = ", ".join(
            f"{field_aliases[field]}={field}" for field in target_fields
        )
        lines.append(f"Alias map: {alias_hint}.")
    lines.extend(
        [
            "",
            "WitnessSurfaceV1:",
            json.dumps(surface, sort_keys=True, separators=(",", ":")),
            "",
            "JSON:",
        ]
    )
    return "\n".join(lines)


def _build_target_payload(row: dict[str, Any], target_fields: tuple[str, ...]) -> dict[str, Any]:
    teacher = dict(row["teacher"])
    return {field: teacher[field] for field in target_fields}


def _encode_target_payload(
    target_payload: dict[str, Any],
    target_fields: tuple[str, ...],
    *,
    output_format: str,
    field_aliases: dict[str, str],
) -> dict[str, Any]:
    encoded: dict[str, Any] = {}
    for field in target_fields:
        output_key = field_aliases[field] if output_format == "compact_alias_json_v1" else field
        encoded[output_key] = target_payload[field]
    return encoded


def _next_bucket(value: int) -> int:
    if value <= 256:
        return 256
    if value <= 384:
        return 384
    if value <= 512:
        return 512
    if value <= 640:
        return 640
    if value <= 768:
        return 768
    if value <= 896:
        return 896
    return 1024


def _try_load_tokenizer(model_name: str) -> Any | None:
    try:
        from transformers import AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(model_name)
    except Exception:
        return None
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    return tokenizer


def _length_stats(examples: list[dict[str, Any]], tokenizer: Any | None) -> dict[str, Any]:
    prompt_chars = [len(example["prompt_text"]) for example in examples]
    target_chars = [len(example["target_text"]) for example in examples]
    combined_chars = [p + t for p, t in zip(prompt_chars, target_chars)]

    stats: dict[str, Any] = {
        "count": len(examples),
        "prompt_chars_mean": round(mean(prompt_chars), 2),
        "prompt_chars_median": int(median(prompt_chars)),
        "prompt_chars_max": max(prompt_chars),
        "combined_chars_mean": round(mean(combined_chars), 2),
        "combined_chars_median": int(median(combined_chars)),
        "combined_chars_max": max(combined_chars),
    }

    if tokenizer is None:
        stats["tokenizer_available"] = False
        return stats

    prompt_tokens = [
        len(tokenizer.encode(example["prompt_text"], add_special_tokens=False))
        for example in examples
    ]
    target_tokens = [
        len(tokenizer.encode(example["target_text"], add_special_tokens=False))
        for example in examples
    ]
    combined_tokens = [p + t for p, t in zip(prompt_tokens, target_tokens)]
    ordered = sorted(combined_tokens)
    p95_index = min(len(ordered) - 1, math.ceil(len(ordered) * 0.95) - 1)
    p99_index = min(len(ordered) - 1, math.ceil(len(ordered) * 0.99) - 1)
    stats.update(
        {
            "tokenizer_available": True,
            "prompt_tokens_mean": round(mean(prompt_tokens), 2),
            "prompt_tokens_median": int(median(prompt_tokens)),
            "prompt_tokens_max": max(prompt_tokens),
            "combined_tokens_mean": round(mean(combined_tokens), 2),
            "combined_tokens_median": int(median(combined_tokens)),
            "combined_tokens_p95": int(ordered[p95_index]),
            "combined_tokens_p99": int(ordered[p99_index]),
            "combined_tokens_max": int(max(combined_tokens)),
        }
    )
    return stats


def _recommended_max_length(split_stats: dict[str, Any]) -> int:
    if not split_stats.get("tokenizer_available"):
        return 768
    p99 = int(split_stats["combined_tokens_p99"])
    return _next_bucket(p99 + 24)


def _build_examples(
    split_rows: list[dict[str, Any]],
    target_fields: tuple[str, ...],
    *,
    output_format: str,
    field_aliases: dict[str, str],
) -> list[dict[str, Any]]:
    examples = []
    for row in split_rows:
        target_payload = _build_target_payload(row, target_fields)
        examples.append(
            {
                "example_id": row["example_id"],
                "prompt_text": _build_prompt(
                    row["surface"],
                    target_fields,
                    output_format=output_format,
                    field_aliases=field_aliases,
                ),
                "target_text": json.dumps(
                    _encode_target_payload(
                        target_payload,
                        target_fields,
                        output_format=output_format,
                        field_aliases=field_aliases,
                    ),
                    separators=(",", ":"),
                ),
                "target_payload": target_payload,
                "target_fields": list(target_fields),
                "output_format": output_format,
                "field_aliases": field_aliases,
                "surface_schema_version": row["surface"]["schema_version"],
                "teacher_metadata": row["metadata"],
                "surface": row["surface"],
            }
        )
    return examples


def _copy_template_scripts() -> None:
    SURFACE_BUNDLE_DIR.mkdir(parents=True, exist_ok=True)
    for name in SCRIPT_FILES:
        shutil.copy2(TEMPLATE_BUNDLE_DIR / name, SURFACE_BUNDLE_DIR / name)


def _write_readme(summary: dict[str, Any], config: dict[str, Any]) -> None:
    target_field_lines = "\n".join(f"- `{field}`" for field in config["target_fields"])
    eval_split_lines = "\n".join(f"- `{field}`" for field in config["eval_splits"])
    readme = f"""# Phoenix Witness Surface Baseline

This folder is the Kaggle-ready bundle for the first **surface-based** Phoenix witness run.

## Why this bundle exists

The older witness baseline used raw row packets.
This bundle uses the frozen compiled structural contract instead:

- `WitnessSurfaceV1`
- no ledger exposure
- no Kairos closure-op exposure
- no prose packet inference

The model is trained on compiled structural state, not raw chat packaging.

## Target fields

{target_field_lines}

## Output format

- `{config['output_format']}`

## Eval splits

{eval_split_lines}

## Locked split

- train rows: `{summary['splits']['train']['count']}`
- val rows: `{summary['splits']['val']['count']}`
- test rows: `{summary['splits']['test']['count']}`
- adjudication holdout rows: `{summary['splits']['adjudication_holdout']['count']}`

## Structural prompt budget

- recommended max length: `{config['max_length']}`
- train combined token p95: `{summary['splits']['train'].get('combined_tokens_p95', 'n/a')}`
- train combined token p99: `{summary['splits']['train'].get('combined_tokens_p99', 'n/a')}`
- train combined token max: `{summary['splits']['train'].get('combined_tokens_max', 'n/a')}`

## First-pass Kaggle settings

- model: `{config['model_name']}`
- epochs: `{config['epochs']}`
- max steps: `{config['max_steps']}`
- per-device train batch: `{config['per_device_train_batch_size']}`
- per-device eval batch: `{config['per_device_eval_batch_size']}`
- gradient accumulation: `{config['gradient_accumulation_steps']}`
- learning rate: `{config['learning_rate']}`
- weight decay: `{config['weight_decay']}`
- warmup ratio: `{config['warmup_ratio']}`
- eval strategy: `{config['eval_strategy']}` every `{config['eval_steps']}` steps
- save strategy: `{config['save_strategy']}` every `{config['save_steps']}` steps
- max new tokens: `{config['max_new_tokens']}`

Recommended first-pass kernel command:

```bash
python run_baseline.py --output-dir runs/pythia70m_surface_first_pass
```

## Notes

- This is a **restart probe**, not a final witness training story.
- The deterministic surround is already highly informative.
- The useful question is compression and robustness, not whether the model can discover policy from scratch.
"""
    README_PATH.write_text(readme, encoding="utf-8")


def build_surface_bundle(
    model_name: str = DEFAULT_MODEL_NAME,
    *,
    target_fields: tuple[str, ...] = DEFAULT_TARGET_FIELDS,
    output_format: str = "canonical_json_v1",
    eval_splits: tuple[str, ...] = DEFAULT_EVAL_SPLITS,
    notes: tuple[str, ...] = (),
) -> dict[str, Any]:
    run_phase_a_surface_pipeline()
    _copy_template_scripts()

    field_aliases = {field: FIELD_ALIASES[field] for field in target_fields if field in FIELD_ALIASES}
    tokenizer = _try_load_tokenizer(model_name)
    split_paths = {
        "train": WITNESS_EXPORT_DIR / "train.jsonl",
        "val": WITNESS_EXPORT_DIR / "val.jsonl",
        "test": WITNESS_EXPORT_DIR / "test.jsonl",
        "adjudication_holdout": WITNESS_EXPORT_DIR / "adjudication_holdout.jsonl",
    }

    summary: dict[str, Any] = {
        "model_name": model_name,
        "target_fields": list(target_fields),
        "output_format": output_format,
        "surface_schema_version": "PWS1",
        "packing_strategy": "witness_surface_v1_json",
        "splits": {},
    }

    max_lengths: list[int] = []
    for split_name, path in split_paths.items():
        rows = _load_jsonl(path)
        examples = _build_examples(
            rows,
            target_fields,
            output_format=output_format,
            field_aliases=field_aliases,
        )
        _dump_jsonl(SURFACE_DATA_DIR / f"{split_name}.jsonl", examples)
        stats = _length_stats(examples, tokenizer)
        summary["splits"][split_name] = stats
        max_lengths.append(_recommended_max_length(stats))

    recommended_max_length = max(max_lengths)
    train_count = summary["splits"]["train"]["count"]
    per_device_train_batch_size = 4
    gradient_accumulation_steps = 2
    epochs = 3
    effective_batch = per_device_train_batch_size * gradient_accumulation_steps
    steps_per_epoch = math.ceil(train_count / effective_batch)
    config = {
        "model_name": model_name,
        "target_fields": list(target_fields),
        "field_aliases": field_aliases,
        "output_format": output_format,
        "eval_splits": list(eval_splits),
        "max_length": recommended_max_length,
        "max_new_tokens": 80,
        "epochs": epochs,
        "max_steps": -1,
        "per_device_train_batch_size": per_device_train_batch_size,
        "per_device_eval_batch_size": 4,
        "gradient_accumulation_steps": gradient_accumulation_steps,
        "learning_rate": 5e-5,
        "weight_decay": 0.01,
        "warmup_ratio": 0.06,
        "logging_steps": 10,
        "eval_strategy": "steps",
        "eval_steps": max(1, steps_per_epoch // 4),
        "save_strategy": "steps",
        "save_steps": max(1, steps_per_epoch // 2),
        "seed": 17,
        "step_estimate": {
            "train_examples": train_count,
            "effective_batch_size": effective_batch,
            "steps_per_epoch": steps_per_epoch,
            "total_optimizer_steps": steps_per_epoch * epochs,
        },
        "notes": [
            "surface-based witness restart probe",
            "compiled WitnessSurfaceV1 prompts",
            "joint_tuple included in target payload",
            *list(notes),
        ],
    }

    _write_json(SUMMARY_PATH, summary)
    _write_json(CONFIG_PATH, config)
    _write_json(SURFACE_DATA_DIR / "train_config.json", config)
    _write_json(SURFACE_DATA_DIR / "bundle_summary.json", summary)
    _write_json(
        KERNEL_METADATA_PATH,
        {
            "id": "roypowell/phoenix-witness-surface-baseline-pythia-70m",
            "title": "Phoenix Witness Surface Baseline Pythia 70M",
            "code_file": "run_baseline.py",
            "language": "python",
            "kernel_type": "script",
            "is_private": "true",
            "enable_gpu": "true",
            "enable_tpu": "false",
            "enable_internet": "true",
            "machine_shape": "NvidiaTeslaT4",
            "dataset_sources": ["roypowell/phoenix-witness-surface-baseline-data"],
            "competition_sources": [],
            "kernel_sources": [],
            "model_sources": [],
        },
    )
    _write_json(
        DATASET_METADATA_PATH,
        {
            "title": "Phoenix Witness Surface Baseline Data",
            "id": "roypowell/phoenix-witness-surface-baseline-data",
            "licenses": [{"name": "CC0-1.0"}],
        },
    )
    _write_readme(summary, config)

    return {
        "summary": summary,
        "config": config,
        "bundle_dir": str(SURFACE_BUNDLE_DIR),
        "tokenizer_available": tokenizer is not None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the Kaggle bundle for the Phoenix surface-based witness baseline.")
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME)
    parser.add_argument(
        "--target-fields",
        default=",".join(DEFAULT_TARGET_FIELDS),
        help="Comma-separated canonical target fields.",
    )
    parser.add_argument(
        "--output-format",
        choices=("canonical_json_v1", "compact_alias_json_v1"),
        default="canonical_json_v1",
    )
    parser.add_argument(
        "--eval-splits",
        default=",".join(DEFAULT_EVAL_SPLITS),
        help="Comma-separated eval split list.",
    )
    parser.add_argument(
        "--note",
        action="append",
        default=[],
        help="Optional extra note stored in the bundle config.",
    )
    args = parser.parse_args()

    target_fields = tuple(field.strip() for field in args.target_fields.split(",") if field.strip())
    eval_splits = tuple(field.strip() for field in args.eval_splits.split(",") if field.strip())
    result = build_surface_bundle(
        model_name=args.model_name,
        target_fields=target_fields,
        output_format=args.output_format,
        eval_splits=eval_splits,
        notes=tuple(args.note),
    )
    print(json.dumps(result["config"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
