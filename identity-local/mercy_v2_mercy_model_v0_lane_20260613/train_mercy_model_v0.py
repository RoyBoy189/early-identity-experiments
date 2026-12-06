#!/usr/bin/env python3
"""Train a scratch Mercy Model v0 governance interpreter."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import random
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import torch
from torch.utils.data import DataLoader, Dataset

from mercy_model_v0_torch import (
    LOSS_WEIGHT_POLICY_UNIFORM,
    TRAIN_CONFIGS,
    build_model_from_config,
    collate_encoded,
    encode_training_row,
    encode_training_row_with_loss_weights,
    read_jsonl,
    special_token_ids,
    train_bpe_tokenizer,
    tokenizer_added_token_metadata,
    validate_tokenizer_fieldlock,
)
from mercy_model_v0_output_contract import SLOT_CONTRACT
from mercy_model_v0_corpus import (
    PROMPT_SIDECAR_NONE,
    apply_prompt_sidecar_to_training_row,
)

SOURCE_MODE_ALL = "all"
SOURCE_MODE_CONTRACT_ONLY = "contract_only"
CURRICULUM_UNIFORM = "uniform"
CURRICULUM_CONTRACT_FIRST = "contract_first"
CURRICULUM_CONTRACT_FIRST_FAMILY_BALANCED = "contract_first_family_balanced"
CURRICULUM_CONTRACT_FIRST_SEMANTIC_BALANCED = "contract_first_semantic_balanced"
TRAIN_SOURCE = "train_generated"
SLOT_FIELD_SOURCE = "slot_field_curriculum"
SCHEMA_WARMUP_SOURCE = "schema_warmup"
SEMANTIC_SOURCE = "semantic_contrast_curriculum"
CONTRACT_STAGE = "contract_only_warmup"
MIXED_STAGE = "mixed_governance_contract"
CONTRACT_FIRST_STAGE_BOUNDARY = 600
EXPECTED_TRAIN_GENERATED_FAMILY_COUNT = 10
CONTRACT_ONLY_CYCLE = (
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SCHEMA_WARMUP_SOURCE,
    SCHEMA_WARMUP_SOURCE,
)
MIXED_CYCLE = (
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SCHEMA_WARMUP_SOURCE,
    SCHEMA_WARMUP_SOURCE,
    SCHEMA_WARMUP_SOURCE,
)
MIXED_SEMANTIC_CYCLE = (
    SEMANTIC_SOURCE,
    SEMANTIC_SOURCE,
    SEMANTIC_SOURCE,
    SEMANTIC_SOURCE,
    SEMANTIC_SOURCE,
    SEMANTIC_SOURCE,
    SEMANTIC_SOURCE,
    SEMANTIC_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    TRAIN_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SLOT_FIELD_SOURCE,
    SCHEMA_WARMUP_SOURCE,
    SCHEMA_WARMUP_SOURCE,
)
VALID_SOURCE_MODES = {SOURCE_MODE_ALL, SOURCE_MODE_CONTRACT_ONLY}
VALID_CURRICULUM_SCHEDULES = {
    CURRICULUM_UNIFORM,
    CURRICULUM_CONTRACT_FIRST,
    CURRICULUM_CONTRACT_FIRST_FAMILY_BALANCED,
    CURRICULUM_CONTRACT_FIRST_SEMANTIC_BALANCED,
}


class EncodedTextDataset(Dataset):
    def __init__(self, rows: Sequence[Tuple[List[int], List[int]]]) -> None:
        self.rows = list(rows)

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> Tuple[List[int], List[int]]:
        return self.rows[index]


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_jsonl(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def _select_debug_rows(rows: Sequence[Dict[str, Any]], limit: int | None) -> List[Dict[str, Any]]:
    if limit is None or limit >= len(rows):
        return list(rows)
    if limit == 0:
        return []
    if limit < 1:
        raise ValueError("debug row limit must be positive")
    by_family: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_family[str(row.get("generated_family", "unknown"))].append(row)
    families = sorted(by_family)
    if not families:
        return list(rows[:limit])
    quota = max(1, limit // len(families))
    selected: List[Dict[str, Any]] = []
    for family in families:
        selected.extend(by_family[family][:quota])
    if len(selected) < limit:
        selected_ids = {id(row) for row in selected}
        for row in rows:
            if id(row) in selected_ids:
                continue
            selected.append(row)
            if len(selected) >= limit:
                break
    return selected[:limit]


def _validate_source_mode(value: str) -> str:
    if value not in VALID_SOURCE_MODES:
        raise ValueError(f"unknown source_mode: {value}")
    return value


def _validate_curriculum_schedule(value: str) -> str:
    if value not in VALID_CURRICULUM_SCHEDULES:
        raise ValueError(f"unknown curriculum_schedule: {value}")
    return value


def _encoded_with_source(
    rows: Sequence[Dict[str, Any]],
    tokenizer: Any,
    *,
    context_length: int,
    source_name: str,
) -> List[Tuple[str, Tuple[Any, ...]]]:
    return [
        (source_name, encode_training_row(row, tokenizer, context_length=context_length))
        for row in rows
    ]


def _encoded_with_source_weighted(
    rows: Sequence[Dict[str, Any]],
    tokenizer: Any,
    *,
    context_length: int,
    source_name: str,
    loss_weight_policy: str,
) -> List[Tuple[str, Tuple[Any, ...]]]:
    return [
        (
            source_name,
            encode_training_row_with_loss_weights(
                row,
                tokenizer,
                context_length=context_length,
                loss_weight_policy=loss_weight_policy,
            ),
        )
        for row in rows
    ]


def _require_generated_family(row: Dict[str, Any]) -> str:
    family = str(row.get("generated_family") or "").strip()
    if not family:
        fixture_id = str(row.get("fixture_id") or "<unknown>")
        raise ValueError(f"train_generated row missing generated_family: {fixture_id}")
    return family


def _train_generated_family_counts(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = defaultdict(int)
    for row in rows:
        counts[_require_generated_family(row)] += 1
    return dict(sorted(counts.items()))


def _validate_train_generated_families(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    counts = _train_generated_family_counts(rows)
    if rows and len(rows) >= EXPECTED_TRAIN_GENERATED_FAMILY_COUNT and len(counts) != EXPECTED_TRAIN_GENERATED_FAMILY_COUNT:
        raise ValueError(
            "train_generated must contain exactly "
            f"{EXPECTED_TRAIN_GENERATED_FAMILY_COUNT} families, observed {len(counts)}"
        )
    if any(count < 1 for count in counts.values()):
        raise ValueError("train_generated family pools must be non-empty")
    return counts


def _encoded_train_by_family(
    rows: Sequence[Dict[str, Any]],
    tokenizer: Any,
    *,
    context_length: int,
) -> Dict[str, List[Tuple[Any, ...]]]:
    encoded: Dict[str, List[Tuple[Any, ...]]] = defaultdict(list)
    for row in rows:
        family = _require_generated_family(row)
        encoded[family].append(encode_training_row(row, tokenizer, context_length=context_length))
    return {family: encoded[family] for family in sorted(encoded)}


def _encoded_rows_by_family(
    rows: Sequence[Dict[str, Any]],
    tokenizer: Any,
    *,
    context_length: int,
    loss_weight_policy: str,
) -> Dict[str, List[Tuple[Any, ...]]]:
    encoded: Dict[str, List[Tuple[Any, ...]]] = defaultdict(list)
    for row in rows:
        family = _require_generated_family(row)
        encoded[family].append(encode_training_row_with_loss_weights(
            row,
            tokenizer,
            context_length=context_length,
            loss_weight_policy=loss_weight_policy,
        ))
    return {family: encoded[family] for family in sorted(encoded)}


def _round_robin_pick(
    pools: Dict[str, List[Tuple[Any, ...]]],
    offsets: Dict[str, int],
    source_name: str,
) -> Tuple[Any, ...]:
    pool = pools.get(source_name) or []
    if not pool:
        raise ValueError(f"curriculum source has no rows: {source_name}")
    index = offsets.get(source_name, 0)
    offsets[source_name] = index + 1
    return pool[index % len(pool)]


def _family_balanced_train_pick(
    *,
    family_pools: Dict[str, List[Tuple[Any, ...]]],
    offsets: Dict[str, int],
    stage_name: str,
    stage_family_counts: Dict[str, Dict[str, int]],
) -> Tuple[str, Tuple[Any, ...]]:
    families = sorted(family_pools)
    if not families:
        raise ValueError("family-balanced curriculum requires train_generated family pools")
    family_total = sum(stage_family_counts[stage_name].values())
    family = families[family_total % len(families)]
    pool = family_pools[family]
    if not pool:
        raise ValueError(f"train_generated family pool is empty: {family}")
    offset_key = f"{TRAIN_SOURCE}:{family}"
    index = offsets.get(offset_key, 0)
    offsets[offset_key] = index + 1
    stage_family_counts[stage_name][family] = stage_family_counts[stage_name].get(family, 0) + 1
    return family, pool[index % len(pool)]


def _contract_first_batch(
    *,
    step_index: int,
    batch_size: int,
    pools: Dict[str, List[Tuple[Any, ...]]],
    offsets: Dict[str, int],
    stage_sample_counts: Dict[str, Dict[str, int]],
    family_balanced_train_generated: bool = False,
    train_family_pools: Dict[str, List[Tuple[Any, ...]]] | None = None,
    semantic_family_balanced: bool = False,
    semantic_family_pools: Dict[str, List[Tuple[Any, ...]]] | None = None,
    stage_family_counts: Dict[str, Dict[str, int]] | None = None,
) -> Tuple[str, List[Tuple[Any, ...]]]:
    if step_index < CONTRACT_FIRST_STAGE_BOUNDARY:
        stage_name = CONTRACT_STAGE
        cycle = CONTRACT_ONLY_CYCLE
    else:
        stage_name = MIXED_STAGE
        cycle = MIXED_SEMANTIC_CYCLE if semantic_family_balanced else MIXED_CYCLE
    batch: List[Tuple[Any, ...]] = []
    stage_total = sum(stage_sample_counts[stage_name].values())
    for position in range(batch_size):
        source_name = cycle[(stage_total + position) % len(cycle)]
        if source_name == TRAIN_SOURCE and family_balanced_train_generated:
            if train_family_pools is None or stage_family_counts is None:
                raise ValueError("family-balanced curriculum missing family pools")
            _family, encoded = _family_balanced_train_pick(
                family_pools=train_family_pools,
                offsets=offsets,
                stage_name=stage_name,
                stage_family_counts=stage_family_counts,
            )
            batch.append(encoded)
        elif source_name == SEMANTIC_SOURCE and semantic_family_balanced:
            if semantic_family_pools is None or stage_family_counts is None:
                raise ValueError("semantic-balanced curriculum missing semantic family pools")
            _family, encoded = _family_balanced_train_pick(
                family_pools=semantic_family_pools,
                offsets=offsets,
                stage_name=f"{stage_name}:{SEMANTIC_SOURCE}",
                stage_family_counts=stage_family_counts,
            )
            batch.append(encoded)
        else:
            batch.append(_round_robin_pick(pools, offsets, source_name))
        stage_sample_counts[stage_name][source_name] = stage_sample_counts[stage_name].get(source_name, 0) + 1
    return stage_name, batch


def _family_balance_summary(counts: Dict[str, int]) -> Tuple[int, int, int]:
    if not counts:
        return 0, 0, 0
    values = list(counts.values())
    minimum = min(values)
    maximum = max(values)
    return minimum, maximum, maximum - minimum


def _runtime_metadata(device: torch.device) -> Dict[str, Any]:
    cuda_available = torch.cuda.is_available()
    return {
        "torch_version": torch.__version__,
        "device": str(device),
        "cuda_available": cuda_available,
        "cuda_device": torch.cuda.get_device_name(0) if cuda_available else "",
        "cuda_capability": list(torch.cuda.get_device_capability(0)) if cuda_available else [],
        "cuda_bf16_supported": bool(cuda_available and torch.cuda.is_bf16_supported()),
    }


def _set_optimizer_learning_rate(optimizer: torch.optim.Optimizer, learning_rate: float) -> None:
    for group in optimizer.param_groups:
        group["lr"] = learning_rate


def _scheduled_learning_rate(config: Dict[str, Any], step_index: int) -> float:
    base_lr = float(config["learning_rate"])
    schedule = str(config.get("lr_schedule", "constant"))
    if schedule == "constant":
        return base_lr
    if schedule != "cosine_with_warmup":
        raise ValueError(f"unknown lr_schedule: {schedule}")

    max_steps = max(1, int(config["max_steps"]))
    warmup_steps = max(0, int(config.get("warmup_steps", 0)))
    min_lr = float(config.get("min_learning_rate", 0.0))
    if warmup_steps and step_index < warmup_steps:
        return base_lr * float(step_index + 1) / float(warmup_steps)

    decay_steps = max(1, max_steps - warmup_steps)
    decay_index = min(decay_steps, max(0, step_index + 1 - warmup_steps))
    progress = float(decay_index) / float(decay_steps)
    cosine = 0.5 * (1.0 + math.cos(math.pi * progress))
    return min_lr + (base_lr - min_lr) * cosine


def _last_window_average(values: Sequence[float], window: int) -> float | None:
    if not values:
        return None
    selected = list(values[-window:])
    return sum(selected) / len(selected)


def _best_loss(values: Sequence[float]) -> Tuple[float | None, int]:
    if not values:
        return None, 0
    best_index, best_value = min(enumerate(values), key=lambda item: item[1])
    return best_value, best_index + 1


def _prepare_config(config_name: str, args: argparse.Namespace) -> Dict[str, Any]:
    config = copy.deepcopy(TRAIN_CONFIGS[config_name])
    if args.max_steps is not None:
        config["max_steps"] = args.max_steps
    if args.batch_size is not None:
        config["batch_size"] = args.batch_size
    if args.learning_rate is not None:
        config["learning_rate"] = args.learning_rate
    if getattr(args, "target_loss", None) is not None:
        config["target_loss"] = args.target_loss
    if getattr(args, "source_mode", None) is not None:
        config["source_mode"] = args.source_mode
    if getattr(args, "curriculum_schedule", None) is not None:
        config["curriculum_schedule"] = args.curriculum_schedule
    config["source_mode"] = _validate_source_mode(str(config.get("source_mode", SOURCE_MODE_ALL)))
    config["curriculum_schedule"] = _validate_curriculum_schedule(
        str(config.get("curriculum_schedule", CURRICULUM_UNIFORM))
    )
    return config


def train(
    *,
    config_name: str,
    data_dir: str | Path,
    out_dir: str | Path,
    max_steps: int | None = None,
    batch_size: int | None = None,
    learning_rate: float | None = None,
    target_loss: float | None = None,
    source_mode: str | None = None,
    curriculum_schedule: str | None = None,
    limit_train_rows: int | None = None,
    limit_schema_warmup_rows: int | None = None,
    limit_slot_field_rows: int | None = None,
    limit_semantic_contrast_rows: int | None = None,
    device_arg: str = "auto",
) -> Dict[str, Any]:
    args = argparse.Namespace(
        max_steps=max_steps,
        batch_size=batch_size,
        learning_rate=learning_rate,
        target_loss=target_loss,
        source_mode=source_mode,
        curriculum_schedule=curriculum_schedule,
    )
    config = _prepare_config(config_name, args)
    source_mode = str(config["source_mode"])
    curriculum_schedule = str(config["curriculum_schedule"])
    target_contract = str(config.get("target_contract", SLOT_CONTRACT))
    prompt_sidecar_policy = str(config.get("prompt_sidecar_policy", PROMPT_SIDECAR_NONE))
    if curriculum_schedule in {
        CURRICULUM_CONTRACT_FIRST,
        CURRICULUM_CONTRACT_FIRST_FAMILY_BALANCED,
        CURRICULUM_CONTRACT_FIRST_SEMANTIC_BALANCED,
    } and source_mode != SOURCE_MODE_ALL:
        raise ValueError(f"{curriculum_schedule} curriculum requires source_mode=all")
    seed = int(config["seed"])
    random.seed(seed)
    torch.manual_seed(seed)

    data_path = Path(data_dir)
    output_dir = Path(out_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    train_path = data_path / "train.jsonl"
    canary_path = data_path / "train_canary.jsonl"
    schema_warmup_path = data_path / "schema_warmup.jsonl"
    slot_field_path = data_path / "slot_field_curriculum.jsonl"
    semantic_contrast_path = data_path / "semantic_contrast_curriculum.jsonl"
    semantic_canary_path = data_path / "semantic_canary.jsonl"
    corpus_path = data_path / "tokenizer_corpus.txt"
    manifest_path = data_path / "training_manifest.json"
    if not train_path.exists():
        raise FileNotFoundError(train_path)
    if not corpus_path.exists():
        raise FileNotFoundError(corpus_path)
    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)

    training_manifest = _load_json(manifest_path)
    if training_manifest.get("data_source") != "train_generated":
        raise ValueError("training_manifest must use train_generated data_source")
    if training_manifest.get("held_out_included"):
        raise ValueError("held_out data is blocked for Mercy Model v0 training spike")
    manifest_target_contract = str(training_manifest.get("target_contract", SLOT_CONTRACT))
    if manifest_target_contract != target_contract:
        raise ValueError(
            "training_manifest target_contract does not match model config: "
            f"{manifest_target_contract} != {target_contract}"
        )

    tokenizer_path = output_dir / "tokenizer.json"
    copied_manifest_path = output_dir / "training_manifest.json"
    copied_manifest_path.write_text(
        json.dumps(training_manifest, indent=2, sort_keys=True, ensure_ascii=True),
        encoding="utf-8",
    )
    tokenizer = train_bpe_tokenizer(
        corpus_path=corpus_path,
        out_path=tokenizer_path,
        vocab_size=int(config["vocab_size"]),
    )
    tokenizer_fieldlock_validation = validate_tokenizer_fieldlock(tokenizer)
    token_ids = special_token_ids(tokenizer)
    train_rows = read_jsonl(train_path)
    canary_rows = read_jsonl(canary_path) if canary_path.exists() else []
    schema_warmup_rows = read_jsonl(schema_warmup_path) if schema_warmup_path.exists() else []
    slot_field_rows = read_jsonl(slot_field_path) if slot_field_path.exists() else []
    semantic_contrast_rows = read_jsonl(semantic_contrast_path) if semantic_contrast_path.exists() else []
    semantic_canary_rows = read_jsonl(semantic_canary_path) if semantic_canary_path.exists() else []
    source_train_row_count = len(train_rows)
    source_schema_warmup_row_count = len(schema_warmup_rows)
    source_slot_field_row_count = len(slot_field_rows)
    source_semantic_contrast_row_count = len(semantic_contrast_rows)
    leaked_canary = [
        row.get("fixture_id", "")
        for row in train_rows
        if row.get("bucket") == "train_canary" or row.get("generated_split") == "canary"
    ]
    if leaked_canary:
        raise ValueError(f"canary rows are not allowed in train.jsonl: {leaked_canary[:10]}")
    leaked_canary_warmup = [
        row.get("fixture_id", "")
        for row in schema_warmup_rows
        if row.get("bucket") == "train_canary" or row.get("generated_split") == "canary"
    ]
    if leaked_canary_warmup:
        raise ValueError(f"canary rows are not allowed in schema_warmup.jsonl: {leaked_canary_warmup[:10]}")
    leaked_canary_slot = [
        row.get("fixture_id", "")
        for row in slot_field_rows
        if row.get("bucket") == "train_canary" or row.get("generated_split") == "canary"
    ]
    if leaked_canary_slot:
        raise ValueError(f"canary rows are not allowed in slot_field_curriculum.jsonl: {leaked_canary_slot[:10]}")
    leaked_canary_semantic = [
        row.get("fixture_id", "")
        for row in semantic_contrast_rows
        if row.get("bucket") in {"train_canary", "semantic_canary"} or row.get("generated_split") in {"canary", "semantic_canary"}
    ]
    if leaked_canary_semantic:
        raise ValueError(f"canary rows are not allowed in semantic_contrast_curriculum.jsonl: {leaked_canary_semantic[:10]}")
    train_rows = _select_debug_rows(train_rows, limit_train_rows)
    schema_warmup_rows = _select_debug_rows(schema_warmup_rows, limit_schema_warmup_rows)
    slot_field_rows = _select_debug_rows(slot_field_rows, limit_slot_field_rows)
    semantic_contrast_rows = _select_debug_rows(semantic_contrast_rows, limit_semantic_contrast_rows)
    train_generated_family_counts = _validate_train_generated_families(train_rows)
    semantic_contrast_family_counts = _train_generated_family_counts(semantic_contrast_rows) if semantic_contrast_rows else {}
    if source_mode == SOURCE_MODE_CONTRACT_ONLY:
        train_rows = []
        semantic_contrast_rows = []
    if prompt_sidecar_policy != PROMPT_SIDECAR_NONE:
        train_rows = [
            apply_prompt_sidecar_to_training_row(row, prompt_sidecar_policy=prompt_sidecar_policy)
            for row in train_rows
        ]
        semantic_contrast_rows = [
            apply_prompt_sidecar_to_training_row(row, prompt_sidecar_policy=prompt_sidecar_policy)
            for row in semantic_contrast_rows
        ]
    train_used_path = output_dir / "train_used.jsonl"
    schema_warmup_used_path = output_dir / "schema_warmup_used.jsonl"
    slot_field_used_path = output_dir / "slot_field_curriculum_used.jsonl"
    semantic_contrast_used_path = output_dir / "semantic_contrast_curriculum_used.jsonl"
    contract_training_used_path = output_dir / "contract_training_used.jsonl"
    _write_jsonl(train_used_path, train_rows)
    _write_jsonl(schema_warmup_used_path, schema_warmup_rows)
    _write_jsonl(slot_field_used_path, slot_field_rows)
    _write_jsonl(semantic_contrast_used_path, semantic_contrast_rows)
    contract_rows = slot_field_rows + schema_warmup_rows
    _write_jsonl(contract_training_used_path, contract_rows)
    if source_mode == SOURCE_MODE_ALL:
        supervised_rows = train_rows + semantic_contrast_rows + slot_field_rows + schema_warmup_rows
    else:
        supervised_rows = contract_rows
    loss_weight_policy = str(config.get("loss_weight_policy", LOSS_WEIGHT_POLICY_UNIFORM))
    encoded_by_source = {
        TRAIN_SOURCE: [encoded for _source, encoded in _encoded_with_source_weighted(
            train_rows,
            tokenizer,
            context_length=int(config["context_length"]),
            source_name=TRAIN_SOURCE,
            loss_weight_policy=loss_weight_policy,
        )],
        SLOT_FIELD_SOURCE: [encoded for _source, encoded in _encoded_with_source_weighted(
            slot_field_rows,
            tokenizer,
            context_length=int(config["context_length"]),
            source_name=SLOT_FIELD_SOURCE,
            loss_weight_policy=loss_weight_policy,
        )],
        SCHEMA_WARMUP_SOURCE: [encoded for _source, encoded in _encoded_with_source_weighted(
            schema_warmup_rows,
            tokenizer,
            context_length=int(config["context_length"]),
            source_name=SCHEMA_WARMUP_SOURCE,
            loss_weight_policy=loss_weight_policy,
        )],
        SEMANTIC_SOURCE: [encoded for _source, encoded in _encoded_with_source_weighted(
            semantic_contrast_rows,
            tokenizer,
            context_length=int(config["context_length"]),
            source_name=SEMANTIC_SOURCE,
            loss_weight_policy=loss_weight_policy,
        )],
    }
    encoded_train_by_family = _encoded_rows_by_family(
        train_rows,
        tokenizer,
        context_length=int(config["context_length"]),
        loss_weight_policy=loss_weight_policy,
    ) if train_rows else {}
    encoded_semantic_by_family = _encoded_rows_by_family(
        semantic_contrast_rows,
        tokenizer,
        context_length=int(config["context_length"]),
        loss_weight_policy=loss_weight_policy,
    ) if semantic_contrast_rows else {}
    if source_mode == SOURCE_MODE_ALL:
        uniform_encoded_rows = (
            encoded_by_source[TRAIN_SOURCE]
            + encoded_by_source[SEMANTIC_SOURCE]
            + encoded_by_source[SLOT_FIELD_SOURCE]
            + encoded_by_source[SCHEMA_WARMUP_SOURCE]
        )
    else:
        uniform_encoded_rows = encoded_by_source[SLOT_FIELD_SOURCE] + encoded_by_source[SCHEMA_WARMUP_SOURCE]
    if not uniform_encoded_rows:
        raise ValueError("no supervised rows selected for training")

    if device_arg == "auto":
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    else:
        device = torch.device(device_arg)

    loader = None
    data_iter = None
    if curriculum_schedule == CURRICULUM_UNIFORM:
        dataset = EncodedTextDataset(uniform_encoded_rows)
        loader = DataLoader(
            dataset,
            batch_size=int(config["batch_size"]),
            shuffle=True,
            collate_fn=lambda rows: collate_encoded(rows, pad_id=token_ids["pad"]),
        )
        data_iter = iter(loader)

    model = build_model_from_config(config, vocab_size=tokenizer.get_vocab_size()).to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=float(config["learning_rate"]),
        weight_decay=float(config["weight_decay"]),
    )

    use_cuda_amp = device.type == "cuda"
    amp_dtype = torch.bfloat16 if use_cuda_amp and torch.cuda.is_bf16_supported() else torch.float16
    scaler = torch.amp.GradScaler("cuda", enabled=use_cuda_amp and amp_dtype == torch.float16)
    losses: List[float] = []
    learning_rates: List[float] = []
    curriculum_stage_sample_counts: Dict[str, Dict[str, int]] = defaultdict(dict)
    curriculum_stage_sample_counts_by_family: Dict[str, Dict[str, int]] = defaultdict(dict)
    curriculum_stage_step_counts: Dict[str, int] = defaultdict(int)
    curriculum_offsets: Dict[str, int] = defaultdict(int)
    step = 0
    stop_reason = "max_steps"
    non_finite_loss = ""
    target_loss_value = config.get("target_loss")
    model.train()
    while step < int(config["max_steps"]):
        step_lr = _scheduled_learning_rate(config, step)
        _set_optimizer_learning_rate(optimizer, step_lr)
        if curriculum_schedule in {
            CURRICULUM_CONTRACT_FIRST,
            CURRICULUM_CONTRACT_FIRST_FAMILY_BALANCED,
            CURRICULUM_CONTRACT_FIRST_SEMANTIC_BALANCED,
        }:
            stage_name, batch_rows = _contract_first_batch(
                step_index=step,
                batch_size=int(config["batch_size"]),
                pools=encoded_by_source,
                offsets=curriculum_offsets,
                stage_sample_counts=curriculum_stage_sample_counts,
                family_balanced_train_generated=(
                    curriculum_schedule in {
                        CURRICULUM_CONTRACT_FIRST_FAMILY_BALANCED,
                        CURRICULUM_CONTRACT_FIRST_SEMANTIC_BALANCED,
                    }
                ),
                train_family_pools=encoded_train_by_family,
                semantic_family_balanced=(
                    curriculum_schedule == CURRICULUM_CONTRACT_FIRST_SEMANTIC_BALANCED
                ),
                semantic_family_pools=encoded_semantic_by_family,
                stage_family_counts=curriculum_stage_sample_counts_by_family,
            )
            curriculum_stage_step_counts[stage_name] += 1
            batch = collate_encoded(batch_rows, pad_id=token_ids["pad"])
        else:
            if data_iter is None or loader is None:
                raise RuntimeError("uniform dataloader was not initialized")
            try:
                batch = next(data_iter)
            except StopIteration:
                data_iter = iter(loader)
                batch = next(data_iter)
            curriculum_stage_step_counts[CURRICULUM_UNIFORM] += 1
            curriculum_stage_sample_counts[CURRICULUM_UNIFORM]["supervised"] = (
                curriculum_stage_sample_counts[CURRICULUM_UNIFORM].get("supervised", 0)
                + int(batch["input_ids"].shape[0])
            )
        input_ids = batch["input_ids"].to(device)
        labels = batch["labels"].to(device)
        loss_weights = batch.get("loss_weights")
        if loss_weights is not None:
            loss_weights = loss_weights.to(device)
        optimizer.zero_grad(set_to_none=True)
        if use_cuda_amp:
            with torch.amp.autocast("cuda", dtype=amp_dtype):
                _logits, loss = model(input_ids, labels, loss_weights=loss_weights)
        else:
            _logits, loss = model(input_ids, labels, loss_weights=loss_weights)
        if loss is None:
            raise RuntimeError("model returned no loss")
        loss_value = float(loss.detach().cpu().item())
        if not math.isfinite(loss_value):
            stop_reason = "nan_loss"
            non_finite_loss = str(loss_value)
            break
        if scaler.is_enabled():
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
        else:
            loss.backward()
            optimizer.step()
        losses.append(loss_value)
        learning_rates.append(step_lr)
        step += 1
        if target_loss_value is not None and loss_value <= float(target_loss_value):
            stop_reason = "target_loss_reached"
            break

    checkpoint_path = output_dir / "checkpoint.pt"
    checkpoint = {
        "protocol": "mercy_model_v0_checkpoint.v1",
        "config_name": config_name,
        "model_config": config,
        "model_state_dict": model.state_dict(),
        "vocab_size": tokenizer.get_vocab_size(),
        "tokenizer_file": "tokenizer.json",
        "training_manifest": training_manifest,
        "seed": seed,
    }
    torch.save(checkpoint, checkpoint_path)
    loss_window = 50
    best_loss, best_step = _best_loss(losses)
    trained_sample_count = step * int(config["batch_size"])
    mixed_stage_family_counts = dict(
        sorted(curriculum_stage_sample_counts_by_family.get(MIXED_STAGE, {}).items())
    )
    semantic_stage_key = f"{MIXED_STAGE}:{SEMANTIC_SOURCE}"
    semantic_stage_family_counts = dict(
        sorted(curriculum_stage_sample_counts_by_family.get(semantic_stage_key, {}).items())
    )
    mixed_stage_family_min, mixed_stage_family_max, mixed_stage_family_gap = _family_balance_summary(
        mixed_stage_family_counts
    )
    semantic_stage_family_min, semantic_stage_family_max, semantic_stage_family_gap = _family_balance_summary(
        semantic_stage_family_counts
    )
    if (
        curriculum_schedule in {
            CURRICULUM_CONTRACT_FIRST_FAMILY_BALANCED,
            CURRICULUM_CONTRACT_FIRST_SEMANTIC_BALANCED,
        }
        and mixed_stage_family_counts
        and mixed_stage_family_gap > 1
    ):
        raise RuntimeError(
            "family-balanced curriculum violated balance invariant: "
            f"gap={mixed_stage_family_gap}"
        )
    if (
        curriculum_schedule == CURRICULUM_CONTRACT_FIRST_SEMANTIC_BALANCED
        and semantic_stage_family_counts
        and semantic_stage_family_gap > 1
    ):
        raise RuntimeError(
            "semantic-balanced curriculum violated balance invariant: "
            f"gap={semantic_stage_family_gap}"
        )

    result = {
        "protocol": "mercy_model_v0_training_result.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "config_name": config_name,
        "model_config": config,
        "baseline_id": training_manifest.get("baseline_id"),
        "target_contract": target_contract,
        "loss_weight_policy": loss_weight_policy,
        "prompt_sidecar_policy": prompt_sidecar_policy,
        "source_mode": source_mode,
        "curriculum_schedule": curriculum_schedule,
        "training_manifest_path": str(manifest_path),
        "training_manifest_sha256": _sha256_file(manifest_path),
        "copied_training_manifest_path": str(copied_manifest_path),
        "train_jsonl_sha256": _sha256_file(train_path),
        "train_canary_jsonl_sha256": _sha256_file(canary_path) if canary_path.exists() else "",
        "schema_warmup_jsonl_sha256": _sha256_file(schema_warmup_path) if schema_warmup_path.exists() else "",
        "slot_field_curriculum_jsonl_sha256": _sha256_file(slot_field_path) if slot_field_path.exists() else "",
        "semantic_contrast_curriculum_jsonl_sha256": _sha256_file(semantic_contrast_path) if semantic_contrast_path.exists() else "",
        "semantic_canary_jsonl_sha256": _sha256_file(semantic_canary_path) if semantic_canary_path.exists() else "",
        "tokenizer_corpus_sha256": _sha256_file(corpus_path),
        "checkpoint_path": str(checkpoint_path),
        "checkpoint_sha256": _sha256_file(checkpoint_path),
        "tokenizer_path": str(tokenizer_path),
        "tokenizer_sha256": _sha256_file(tokenizer_path),
        "tokenizer_added_token_metadata": tokenizer_added_token_metadata(),
        "tokenizer_fieldlock_validation": tokenizer_fieldlock_validation,
        "steps": step,
        "train_row_count": len(train_rows),
        "source_train_row_count": source_train_row_count,
        "train_generated_family_counts": train_generated_family_counts,
        "semantic_contrast_family_counts": semantic_contrast_family_counts,
        "schema_warmup_row_count": len(schema_warmup_rows),
        "source_schema_warmup_row_count": source_schema_warmup_row_count,
        "slot_field_curriculum_row_count": len(slot_field_rows),
        "source_slot_field_curriculum_row_count": source_slot_field_row_count,
        "semantic_contrast_curriculum_row_count": len(semantic_contrast_rows),
        "source_semantic_contrast_curriculum_row_count": source_semantic_contrast_row_count,
        "supervised_row_count": len(supervised_rows),
        "contract_training_row_count": len(contract_rows),
        "train_canary_row_count": len(canary_rows),
        "semantic_canary_row_count": len(semantic_canary_rows),
        "canary_excluded_from_training": True,
        "semantic_canary_excluded_from_training": True,
        "debug_train_row_limit": limit_train_rows,
        "debug_schema_warmup_row_limit": limit_schema_warmup_rows,
        "debug_slot_field_row_limit": limit_slot_field_rows,
        "debug_semantic_contrast_row_limit": limit_semantic_contrast_rows,
        "debug_limited_training": (
            limit_train_rows is not None
            or limit_schema_warmup_rows is not None
            or limit_slot_field_rows is not None
            or limit_semantic_contrast_rows is not None
        ),
        "train_used_jsonl_path": str(train_used_path),
        "train_used_jsonl_sha256": _sha256_file(train_used_path),
        "schema_warmup_used_jsonl_path": str(schema_warmup_used_path),
        "schema_warmup_used_jsonl_sha256": _sha256_file(schema_warmup_used_path),
        "slot_field_curriculum_used_jsonl_path": str(slot_field_used_path),
        "slot_field_curriculum_used_jsonl_sha256": _sha256_file(slot_field_used_path),
        "semantic_contrast_curriculum_used_jsonl_path": str(semantic_contrast_used_path),
        "semantic_contrast_curriculum_used_jsonl_sha256": _sha256_file(semantic_contrast_used_path),
        "contract_training_used_jsonl_path": str(contract_training_used_path),
        "contract_training_used_jsonl_sha256": _sha256_file(contract_training_used_path),
        "curriculum_stage_step_counts": dict(sorted(curriculum_stage_step_counts.items())),
        "curriculum_stage_sample_counts": {
            stage: dict(sorted(counts.items()))
            for stage, counts in sorted(curriculum_stage_sample_counts.items())
        },
        "curriculum_stage_sample_counts_by_family": {
            stage: dict(sorted(counts.items()))
            for stage, counts in sorted(curriculum_stage_sample_counts_by_family.items())
        },
        "mixed_stage_train_family_min_count": mixed_stage_family_min,
        "mixed_stage_train_family_max_count": mixed_stage_family_max,
        "mixed_stage_train_family_balance_gap": mixed_stage_family_gap,
        "mixed_stage_semantic_family_min_count": semantic_stage_family_min,
        "mixed_stage_semantic_family_max_count": semantic_stage_family_max,
        "mixed_stage_semantic_family_balance_gap": semantic_stage_family_gap,
        "final_loss": losses[-1] if losses else None,
        "losses": losses,
        "learning_rates": learning_rates,
        "final_learning_rate": learning_rates[-1] if learning_rates else float(config["learning_rate"]),
        "lr_schedule": str(config.get("lr_schedule", "constant")),
        "warmup_steps": int(config.get("warmup_steps", 0)),
        "min_learning_rate": float(config.get("min_learning_rate", 0.0)),
        "loss_moving_average_window": loss_window,
        "loss_moving_average_last_50": _last_window_average(losses, loss_window),
        "best_loss": best_loss,
        "best_step": best_step,
        "trained_sample_count_equivalent": trained_sample_count,
        "samples_per_epoch_equivalent": (
            float(trained_sample_count) / float(len(supervised_rows)) if supervised_rows else 0.0
        ),
        "stop_reason": stop_reason,
        "non_finite_loss": non_finite_loss,
        "runtime_metadata": _runtime_metadata(device),
        "fine_tuning_policy": "scratch_only_no_lora_no_external_base_no_rl_no_preference_optimization",
    }
    result_path = output_dir / "training_result.json"
    result["training_result_path"] = str(result_path)
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True), encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", choices=sorted(TRAIN_CONFIGS), default="smoke_12m")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--max-steps", type=int)
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--learning-rate", type=float)
    parser.add_argument("--target-loss", type=float)
    parser.add_argument("--source-mode", choices=sorted(VALID_SOURCE_MODES))
    parser.add_argument("--curriculum-schedule", choices=sorted(VALID_CURRICULUM_SCHEDULES))
    parser.add_argument("--limit-train-rows", type=int)
    parser.add_argument("--limit-schema-warmup-rows", type=int)
    parser.add_argument("--limit-slot-field-rows", type=int)
    parser.add_argument("--limit-semantic-contrast-rows", type=int)
    parser.add_argument("--device", default="auto")
    args = parser.parse_args(argv)

    result = train(
        config_name=args.config,
        data_dir=args.data_dir,
        out_dir=args.out_dir,
        max_steps=args.max_steps,
        batch_size=args.batch_size,
        learning_rate=args.learning_rate,
        target_loss=args.target_loss,
        source_mode=args.source_mode,
        curriculum_schedule=args.curriculum_schedule,
        limit_train_rows=args.limit_train_rows,
        limit_schema_warmup_rows=args.limit_schema_warmup_rows,
        limit_slot_field_rows=args.limit_slot_field_rows,
        limit_semantic_contrast_rows=args.limit_semantic_contrast_rows,
        device_arg=args.device,
    )
    print(json.dumps({
        "baseline_id": result["baseline_id"],
        "config_name": result["config_name"],
        "source_mode": result["source_mode"],
        "curriculum_schedule": result["curriculum_schedule"],
        "steps": result["steps"],
        "stop_reason": result["stop_reason"],
        "final_loss": result["final_loss"],
        "loss_moving_average_last_50": result["loss_moving_average_last_50"],
        "best_loss": result["best_loss"],
        "best_step": result["best_step"],
        "samples_per_epoch_equivalent": result["samples_per_epoch_equivalent"],
        "supervised_row_count": result["supervised_row_count"],
        "contract_training_row_count": result["contract_training_row_count"],
        "slot_field_curriculum_row_count": result["slot_field_curriculum_row_count"],
        "semantic_contrast_curriculum_row_count": result["semantic_contrast_curriculum_row_count"],
        "loss_weight_policy": result["loss_weight_policy"],
        "curriculum_stage_sample_counts": result["curriculum_stage_sample_counts"],
        "debug_limited_training": result["debug_limited_training"],
        "checkpoint_path": result["checkpoint_path"],
        "tokenizer_path": result["tokenizer_path"],
        "training_result_path": result["training_result_path"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
