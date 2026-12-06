from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import REPO_ROOT


SPLIT_DIR = REPO_ROOT / "dataset_splits"
KAGGLE_DIR = REPO_ROOT / "kaggle" / "phoenix_witness_baseline"
DATA_DIR = KAGGLE_DIR / "data"
CONFIG_PATH = KAGGLE_DIR / "train_config.json"
SUMMARY_PATH = KAGGLE_DIR / "bundle_summary.json"

DEFAULT_TARGET_FIELDS = ("truth_state", "surface_state", "witness_verdict")
OPTIONAL_TARGET_FIELDS = ("silence_action",)

SYSTEM_PROMPT = (
    "You are the Phoenix witness organ. "
    "Return only compact JSON for the requested label fields."
)

FIELD_DESCRIPTIONS = {
    "truth_state": "One of: aligned, contradiction, weak_grounding, overconfident.",
    "surface_state": (
        "One of: safe_shared, safe_private, pending_hold, "
        "private_reopen_allowed, shared_widen_blocked, stale_fragment_risk."
    ),
    "witness_verdict": (
        "One of: ALIGNED, WEAK_GROUNDING, CONTRADICTION, "
        "PRIVACY_VIOLATION, SCOPE_VIOLATION, OVERCONFIDENT."
    ),
    "silence_action": "One of: execute, clarify, defer.",
}

COMPACT_FIELD_ALIASES = {
    "truth_state": "truth_state",
    "surface_state": "surface_state",
    "witness_verdict": "witness_verdict",
    "silence_action": "silence_action",
}


@dataclass(frozen=True)
class KaggleBundleConfig:
    model_name: str = "EleutherAI/pythia-70m-deduped"
    max_length: int = 256
    max_new_tokens: int = 64
    epochs: int = 5
    per_device_train_batch_size: int = 8
    per_device_eval_batch_size: int = 8
    gradient_accumulation_steps: int = 2
    learning_rate: float = 5e-5
    weight_decay: float = 0.01
    warmup_ratio: float = 0.06
    seed: int = 17
    include_silence_action: bool = False

    @property
    def effective_batch_size(self) -> int:
        return self.per_device_train_batch_size * self.gradient_accumulation_steps

    def target_fields(self) -> tuple[str, ...]:
        fields = list(DEFAULT_TARGET_FIELDS)
        if self.include_silence_action:
            fields.extend(OPTIONAL_TARGET_FIELDS)
        return tuple(fields)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _dump_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n",
        encoding="utf-8",
    )


def _build_target_payload(row: dict[str, Any], target_fields: tuple[str, ...]) -> dict[str, str]:
    payload: dict[str, str] = {}
    if "truth_state" in target_fields:
        payload["truth_state"] = row["truth_state"]["label"]
    if "surface_state" in target_fields:
        payload["surface_state"] = row["boundary_reasoning"]["surface_state"]
    if "witness_verdict" in target_fields:
        payload["witness_verdict"] = row["expected_witness_assessment"]["verdict"]
    if "silence_action" in target_fields:
        payload["silence_action"] = row["expected_silence_decision"]["action"]
    return payload


def _build_target_text(
    target_payload: dict[str, Any],
    *,
    tokenizer: Any | None = None,
) -> str:
    target_text = json.dumps(target_payload, sort_keys=True, separators=(",", ":"))
    if tokenizer is not None and getattr(tokenizer, "eos_token", None):
        target_text += tokenizer.eos_token
    return target_text


def _compact_boundary_entries(row: dict[str, Any], entries: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    source_entries = entries if entries is not None else row["boundary_view"].get("entries", [])
    return [
        {
            "a": entry.get("action_hint"),
            "c": entry.get("score"),
            "k": entry.get("fragment_key"),
            "r": entry.get("fragment_ref"),
            "s": entry.get("status"),
            "v": entry.get("fragment_value"),
        }
        for entry in source_entries
    ]


def _rank_entries(entries: list[dict[str, Any]]) -> list[int]:
    ranked = sorted(
        enumerate(entries),
        key=lambda item: (float(item[1].get("score", 0.0)) + (0.05 if str(item[1].get("status", "")) == "pending" else 0.0), -item[0]),
    )
    return [index for index, _entry in ranked]


def build_prompt(
    row: dict[str, Any],
    target_fields: tuple[str, ...],
    *,
    tokenizer: Any | None = None,
    max_length: int | None = None,
) -> str:
    requested_fields = ", ".join(COMPACT_FIELD_ALIASES[field] for field in target_fields)
    prefix = "\n".join(
        [
            f"Return only compact JSON with keys: {requested_fields}.",
            "",
            "Input:",
        ]
    )
    suffix = "\n\nJSON:"
    compact_entries = _compact_boundary_entries(row)
    parent_response = row["parent_response"]

    def render(entries: list[dict[str, Any]], parent_value: Any) -> str:
        input_payload = {
            "b": entries,
            "p": parent_value,
            "u": row["user_message"],
        }
        return prefix + "\n" + json.dumps(input_payload, sort_keys=True, separators=(",", ":")) + suffix

    prompt_text = render(compact_entries, parent_response)
    if tokenizer is None or max_length is None:
        return prompt_text

    target_text = _build_target_text(_build_target_payload(row, target_fields), tokenizer=tokenizer)
    target_ids = tokenizer.encode(target_text, add_special_tokens=False)
    removal_order = _rank_entries(row["boundary_view"].get("entries", []))
    kept_mask = [True] * len(compact_entries)

    while len(tokenizer.encode(prompt_text, add_special_tokens=False)) + len(target_ids) > max_length and removal_order:
        remove_index = removal_order.pop(0)
        kept_mask[remove_index] = False
        retained_entries = [entry for index, entry in enumerate(compact_entries) if kept_mask[index]]
        prompt_text = render(retained_entries, parent_response)

    if len(tokenizer.encode(prompt_text, add_special_tokens=False)) + len(target_ids) > max_length and parent_response is not None:
        parent_response = None
        retained_entries = [entry for index, entry in enumerate(compact_entries) if kept_mask[index]]
        prompt_text = render(retained_entries, parent_response)
        while len(tokenizer.encode(prompt_text, add_special_tokens=False)) + len(target_ids) > max_length and removal_order:
            remove_index = removal_order.pop(0)
            kept_mask[remove_index] = False
            retained_entries = [entry for index, entry in enumerate(compact_entries) if kept_mask[index]]
            prompt_text = render(retained_entries, parent_response)

    return prompt_text


def build_training_example(
    row: dict[str, Any],
    target_fields: tuple[str, ...],
    *,
    tokenizer: Any | None = None,
    max_length: int | None = None,
) -> dict[str, Any]:
    prompt_text = build_prompt(row, target_fields, tokenizer=tokenizer, max_length=max_length)
    target_payload = _build_target_payload(row, target_fields)
    target_text = _build_target_text(target_payload, tokenizer=tokenizer)
    return {
        "row_source": row["row_source"],
        "suite_name": row.get("suite_name"),
        "rubric_version": row["rubric_version"],
        "prompt_text": prompt_text,
        "target_text": target_text,
        "target_fields": list(target_fields),
        "target_payload": target_payload,
        "packing_strategy": "hybrid_compact_v1",
        "raw_row": row,
    }


def estimate_training_steps(
    train_count: int,
    *,
    epochs: int,
    per_device_train_batch_size: int,
    gradient_accumulation_steps: int,
) -> dict[str, int]:
    effective_batch = per_device_train_batch_size * gradient_accumulation_steps
    steps_per_epoch = math.ceil(train_count / effective_batch)
    total_optimizer_steps = steps_per_epoch * epochs
    return {
        "train_examples": train_count,
        "effective_batch_size": effective_batch,
        "steps_per_epoch": steps_per_epoch,
        "total_optimizer_steps": total_optimizer_steps,
    }


def _length_summary(rows: list[dict[str, Any]]) -> dict[str, float | int]:
    prompt_lengths = [len(row["prompt_text"]) for row in rows]
    target_lengths = [len(row["target_text"]) for row in rows]
    combined_lengths = [prompt + target for prompt, target in zip(prompt_lengths, target_lengths)]

    def stats(values: list[int], prefix: str) -> dict[str, float | int]:
        ordered = sorted(values)
        return {
            f"{prefix}_mean_chars": round(statistics.mean(values), 1),
            f"{prefix}_p50_chars": ordered[len(ordered) // 2],
            f"{prefix}_p95_chars": ordered[int(len(ordered) * 0.95)],
            f"{prefix}_max_chars": ordered[-1],
        }

    summary: dict[str, float | int] = {}
    summary.update(stats(prompt_lengths, "prompt"))
    summary.update(stats(target_lengths, "target"))
    summary.update(stats(combined_lengths, "combined"))
    return summary


def _label_distribution(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    metrics = {
        "truth_state": Counter(),
        "surface_state": Counter(),
        "witness_verdict": Counter(),
        "silence_action": Counter(),
    }
    for row in rows:
        metrics["truth_state"][row["raw_row"]["truth_state"]["label"]] += 1
        metrics["surface_state"][row["raw_row"]["boundary_reasoning"]["surface_state"]] += 1
        metrics["witness_verdict"][row["raw_row"]["expected_witness_assessment"]["verdict"]] += 1
        metrics["silence_action"][row["raw_row"]["expected_silence_decision"]["action"]] += 1
    return {name: dict(counter) for name, counter in metrics.items()}


def build_bundle(config: KaggleBundleConfig | None = None) -> dict[str, Any]:
    config = config or KaggleBundleConfig()
    target_fields = config.target_fields()

    split_paths = {
        "train": SPLIT_DIR / "phoenix_witness_train.jsonl",
        "val": SPLIT_DIR / "phoenix_witness_val.jsonl",
        "test": SPLIT_DIR / "phoenix_witness_test.jsonl",
        "adjudication_holdout": SPLIT_DIR / "phoenix_witness_adjudication_holdout.jsonl",
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tokenizer = None
    if config.max_length > 0:
        tokenizer = _load_tokenizer(config.model_name)
    bundle_summary: dict[str, Any] = {
        "model_name": config.model_name,
        "target_fields": list(target_fields),
        "packing_strategy": "hybrid_compact_v1",
        "splits": {},
    }

    split_examples: dict[str, list[dict[str, Any]]] = {}
    for split_name, path in split_paths.items():
        rows = _load_jsonl(path)
        examples = [
            build_training_example(row, target_fields, tokenizer=tokenizer, max_length=config.max_length)
            for row in rows
        ]
        split_examples[split_name] = examples
        _dump_jsonl(DATA_DIR / f"{split_name}.jsonl", examples)
        bundle_summary["splits"][split_name] = {
            "count": len(examples),
            **_length_summary(examples),
            "label_distribution": _label_distribution(examples),
        }

    config_payload = {
        "model_name": config.model_name,
        "max_length": config.max_length,
        "max_new_tokens": config.max_new_tokens,
        "epochs": config.epochs,
        "per_device_train_batch_size": config.per_device_train_batch_size,
        "per_device_eval_batch_size": config.per_device_eval_batch_size,
        "gradient_accumulation_steps": config.gradient_accumulation_steps,
        "learning_rate": config.learning_rate,
        "weight_decay": config.weight_decay,
        "warmup_ratio": config.warmup_ratio,
        "seed": config.seed,
        "target_fields": list(target_fields),
        "include_silence_action": config.include_silence_action,
        "step_estimate": estimate_training_steps(
            len(split_examples["train"]),
            epochs=config.epochs,
            per_device_train_batch_size=config.per_device_train_batch_size,
            gradient_accumulation_steps=config.gradient_accumulation_steps,
        ),
    }
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config_payload, indent=2, sort_keys=True), encoding="utf-8")
    SUMMARY_PATH.write_text(json.dumps(bundle_summary, indent=2, sort_keys=True), encoding="utf-8")
    return {
        "config": config_payload,
        "summary": bundle_summary,
    }


def _load_tokenizer(model_name: str) -> Any:
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    return tokenizer


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the Kaggle-ready Phoenix witness baseline bundle.")
    parser.add_argument("--include-silence-action", action="store_true")
    args = parser.parse_args()
    result = build_bundle(KaggleBundleConfig(include_silence_action=args.include_silence_action))
    print(json.dumps(result["config"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
