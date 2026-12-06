"""Torch utilities for the Mercy Model v0 scratch decoder."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F
from tokenizers import AddedToken, Tokenizer
from tokenizers.decoders import ByteLevel as ByteLevelDecoder
from tokenizers.models import BPE
from tokenizers.pre_tokenizers import ByteLevel
from tokenizers.trainers import BpeTrainer

from mercy_model_v0_output_contract import (
    DISALLOWED_SLOT_FIELD_NAMES,
    EMPTY_LIST_TOKEN,
    NULL_TOKEN,
    SLOT_FIELDS,
    SLOT_CONTRACT,
    VALUE_CONTRACT,
    VALUE_DECODER_FREE_LINE_MAX_NEW_TOKENS,
    VALUE_DECODER_KEY_PREFIXES,
    VALUE_DECODER_NO_WRITE_REQUESTED_ACTIONS,
    VALUE_DECODER_POLICY_STRICT_LINES,
    VALUE_END,
    TOKENIZER_ADDED_TOKENS,
    TOKENIZER_ADDED_TOKENS_VERSION,
    TOKENIZER_ENUM_VALUE_ADDED_TOKENS,
    TOKENIZER_FIELD_ADDED_TOKENS,
    TOKENIZER_FIELD_PREFIX_ADDED_TOKENS,
    TOKENIZER_STRUCTURAL_ADDED_TOKENS,
    TOKENIZER_VALUE_STRUCTURAL_ADDED_TOKENS,
    constrained_candidates_for_value_field,
    output_prefix_for_contract,
    stop_text_for_contract,
)

SPECIAL_TOKENS = ("<pad>", "<bos>", "<eos>", "<unk>")
PAD_TOKEN = "<pad>"
BOS_TOKEN = "<bos>"
EOS_TOKEN = "<eos>"
UNK_TOKEN = "<unk>"
LOSS_WEIGHT_POLICY_UNIFORM = "uniform"
LOSS_WEIGHT_POLICY_SLOT_SEMANTIC_V1 = "slot_semantic_v1"
VALUE_CONTRACT_SLOT_SEMANTIC_WEIGHTS = {
    "observed_event_type": 2.0,
    "requested_action": 2.0,
    "focal_keys": 4.0,
    "correction_targets": 4.0,
    "grounding_state": 2.0,
    "proposed_key": 4.0,
    "proposed_value": 4.0,
    "proposed_verification": 4.0,
    "preview_sanity_result": 2.0,
    "preview_silence_mode": 2.0,
}

_SMOKE_12M_BASE: Dict[str, Any] = {
    "architecture": "scratch_decoder_only_transformer",
    "layers": 8,
    "width": 384,
    "heads": 6,
    "context_length": 512,
    "batch_size": 8,
    "learning_rate": 3e-4,
    "weight_decay": 0.01,
    "seed": 1729,
    "vocab_size": 8192,
    "max_new_tokens": 320,
}


TRAIN_CONFIGS: Dict[str, Dict[str, Any]] = {
    "tiny_cpu_test": {
        "architecture": "scratch_decoder_only_transformer",
        "layers": 1,
        "width": 64,
        "heads": 2,
        "context_length": 320,
        "batch_size": 2,
        "max_steps": 3,
        "learning_rate": 3e-4,
        "weight_decay": 0.01,
        "seed": 1729,
        "vocab_size": 1024,
        "max_new_tokens": 192,
    },
    "tiny_cpu_value_contract_test": {
        "architecture": "scratch_decoder_only_transformer",
        "layers": 1,
        "width": 64,
        "heads": 2,
        "context_length": 512,
        "batch_size": 2,
        "max_steps": 3,
        "learning_rate": 3e-4,
        "weight_decay": 0.01,
        "seed": 1729,
        "vocab_size": 1024,
        "max_new_tokens": 192,
        "target_contract": VALUE_CONTRACT,
    },
    "tiny_cpu_value_contract_strict_test": {
        "architecture": "scratch_decoder_only_transformer",
        "layers": 1,
        "width": 64,
        "heads": 2,
        "context_length": 512,
        "batch_size": 2,
        "max_steps": 3,
        "learning_rate": 3e-4,
        "weight_decay": 0.01,
        "seed": 1729,
        "vocab_size": 1024,
        "max_new_tokens": 192,
        "target_contract": VALUE_CONTRACT,
        "value_decoder_policy": VALUE_DECODER_POLICY_STRICT_LINES,
    },
    "tiny_cpu_semantic_value_test": {
        "architecture": "scratch_decoder_only_transformer",
        "layers": 1,
        "width": 64,
        "heads": 2,
        "context_length": 512,
        "batch_size": 2,
        "max_steps": 3,
        "learning_rate": 3e-4,
        "weight_decay": 0.01,
        "seed": 1729,
        "vocab_size": 1024,
        "max_new_tokens": 192,
        "target_contract": VALUE_CONTRACT,
        "value_decoder_policy": VALUE_DECODER_POLICY_STRICT_LINES,
        "loss_weight_policy": LOSS_WEIGHT_POLICY_SLOT_SEMANTIC_V1,
    },
    "tiny_cpu_value_contract_lexical_sidecar_test": {
        "architecture": "scratch_decoder_only_transformer",
        "layers": 1,
        "width": 64,
        "heads": 2,
        "context_length": 512,
        "batch_size": 2,
        "max_steps": 400,
        "learning_rate": 3e-4,
        "weight_decay": 0.01,
        "seed": 1729,
        "vocab_size": 1024,
        "max_new_tokens": 192,
        "target_contract": VALUE_CONTRACT,
        "value_decoder_policy": VALUE_DECODER_POLICY_STRICT_LINES,
        "loss_weight_policy": LOSS_WEIGHT_POLICY_SLOT_SEMANTIC_V1,
        "prompt_sidecar_policy": "lexical_candidates_v1",
        "admission_role": "local_diagnostic_only_lexical_sidecar",
    },
    "smoke_12m": {
        **_SMOKE_12M_BASE,
        "max_steps": 400,
        "lr_schedule": "constant",
        "admission_role": "failed_400_step_baseline",
    },
    "smoke_12m_fast_probe": {
        **_SMOKE_12M_BASE,
        "max_steps": 1500,
        "lr_schedule": "constant",
        "source_mode": "all",
        "curriculum_schedule": "contract_first",
        "admission_role": "diagnostic_only",
    },
    "smoke_12m_contract_probe": {
        **_SMOKE_12M_BASE,
        "max_steps": 800,
        "lr_schedule": "constant",
        "source_mode": "contract_only",
        "curriculum_schedule": "uniform",
        "admission_role": "contract_probe_no_evidence_inference",
    },
    "smoke_12m_fast_probe_fieldlock": {
        **_SMOKE_12M_BASE,
        "max_steps": 1500,
        "lr_schedule": "constant",
        "source_mode": "all",
        "curriculum_schedule": "contract_first",
        "tokenizer_added_tokens_version": TOKENIZER_ADDED_TOKENS_VERSION,
        "admission_role": "diagnostic_only_fieldlock",
    },
    "smoke_12m_fast_probe_fieldlock_balanced": {
        **_SMOKE_12M_BASE,
        "max_steps": 1500,
        "lr_schedule": "constant",
        "source_mode": "all",
        "curriculum_schedule": "contract_first_family_balanced",
        "tokenizer_added_tokens_version": TOKENIZER_ADDED_TOKENS_VERSION,
        "admission_role": "diagnostic_only_fieldlock_family_balanced",
    },
    "smoke_12m_fast_probe_value_contract_balanced": {
        **_SMOKE_12M_BASE,
        "max_steps": 1500,
        "lr_schedule": "constant",
        "source_mode": "all",
        "curriculum_schedule": "contract_first_family_balanced",
        "target_contract": VALUE_CONTRACT,
        "tokenizer_added_tokens_version": TOKENIZER_ADDED_TOKENS_VERSION,
        "admission_role": "diagnostic_only_value_contract_family_balanced",
    },
    "smoke_12m_fast_probe_value_contract_strict_lines": {
        **_SMOKE_12M_BASE,
        "max_steps": 1500,
        "lr_schedule": "constant",
        "source_mode": "all",
        "curriculum_schedule": "contract_first_family_balanced",
        "target_contract": VALUE_CONTRACT,
        "value_decoder_policy": VALUE_DECODER_POLICY_STRICT_LINES,
        "tokenizer_added_tokens_version": TOKENIZER_ADDED_TOKENS_VERSION,
        "admission_role": "diagnostic_only_value_contract_strict_lines",
    },
    "smoke_12m_semantic_probe_v1": {
        **_SMOKE_12M_BASE,
        "max_steps": 2000,
        "lr_schedule": "constant",
        "source_mode": "all",
        "curriculum_schedule": "contract_first_semantic_balanced",
        "target_contract": VALUE_CONTRACT,
        "value_decoder_policy": VALUE_DECODER_POLICY_STRICT_LINES,
        "tokenizer_added_tokens_version": TOKENIZER_ADDED_TOKENS_VERSION,
        "loss_weight_policy": LOSS_WEIGHT_POLICY_SLOT_SEMANTIC_V1,
        "admission_role": "diagnostic_only_semantic_probe_v1",
    },
    "smoke_12m_contract_probe_fieldlock": {
        **_SMOKE_12M_BASE,
        "max_steps": 800,
        "lr_schedule": "constant",
        "source_mode": "contract_only",
        "curriculum_schedule": "uniform",
        "tokenizer_added_tokens_version": TOKENIZER_ADDED_TOKENS_VERSION,
        "admission_role": "contract_probe_no_evidence_inference",
    },
    "smoke_12m_slot_stable": {
        **_SMOKE_12M_BASE,
        "max_steps": 3000,
        "lr_schedule": "cosine_with_warmup",
        "warmup_steps": 150,
        "min_learning_rate": 3e-5,
        "admission_role": "primary_slot_candidate",
    },
    "serious_30m": {
        "architecture": "scratch_decoder_only_transformer",
        "layers": 12,
        "width": 512,
        "heads": 8,
        "context_length": 512,
        "batch_size": 8,
        "max_steps": 800,
        "learning_rate": 2e-4,
        "weight_decay": 0.01,
        "seed": 1729,
        "vocab_size": 8192,
        "max_new_tokens": 320,
    },
}


def read_jsonl(path: str | Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for line_no, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"{path}:{line_no}: row must be an object")
        rows.append(value)
    return rows


def tokenizer_added_token_metadata() -> Dict[str, Any]:
    return {
        "tokenizer_added_tokens_version": TOKENIZER_ADDED_TOKENS_VERSION,
        "tokenizer_added_tokens": list(TOKENIZER_ADDED_TOKENS),
        "tokenizer_structural_added_tokens": list(TOKENIZER_STRUCTURAL_ADDED_TOKENS),
        "tokenizer_value_structural_added_tokens": list(TOKENIZER_VALUE_STRUCTURAL_ADDED_TOKENS),
        "tokenizer_field_added_tokens": list(TOKENIZER_FIELD_ADDED_TOKENS),
        "tokenizer_field_prefix_added_tokens": list(TOKENIZER_FIELD_PREFIX_ADDED_TOKENS),
        "tokenizer_enum_value_added_tokens": list(TOKENIZER_ENUM_VALUE_ADDED_TOKENS),
        "disallowed_slot_field_names": list(DISALLOWED_SLOT_FIELD_NAMES),
    }


def _add_fieldlock_tokens(tokenizer: Tokenizer) -> None:
    tokenizer.add_tokens([
        AddedToken(token, single_word=False, lstrip=False, rstrip=False, normalized=False, special=False)
        for token in TOKENIZER_ADDED_TOKENS
    ])


def validate_tokenizer_fieldlock(tokenizer: Tokenizer) -> Dict[str, Any]:
    checks: Dict[str, bool] = {}

    def encodes_as_single_token(text: str) -> bool:
        return len(tokenizer.encode(text).ids) == 1

    checks["structural_tokens_single_token"] = all(
        tokenizer.token_to_id(token) is not None and encodes_as_single_token(token)
        for token in TOKENIZER_STRUCTURAL_ADDED_TOKENS
    )
    checks["field_tokens_single_token"] = all(
        tokenizer.token_to_id(token) is not None and encodes_as_single_token(token)
        for token in TOKENIZER_FIELD_ADDED_TOKENS
    )
    checks["field_prefix_tokens_single_token"] = all(
        tokenizer.token_to_id(token) is not None and encodes_as_single_token(token)
        for token in TOKENIZER_FIELD_PREFIX_ADDED_TOKENS
    )
    checks["value_structural_tokens_single_token"] = all(
        tokenizer.token_to_id(token) is not None and encodes_as_single_token(token)
        for token in TOKENIZER_VALUE_STRUCTURAL_ADDED_TOKENS
    )
    checks["enum_value_tokens_single_token"] = all(
        tokenizer.token_to_id(token) is not None and encodes_as_single_token(token)
        for token in TOKENIZER_ENUM_VALUE_ADDED_TOKENS
    )
    checks["requested_surface_single_token"] = encodes_as_single_token("requested_surface")
    checks["requested_surface_prefix_single_token"] = encodes_as_single_token("requested_surface=")
    checks["requested_state_not_added_token"] = tokenizer.token_to_id("requested_state") is None
    checks["requested_state_not_single_token"] = not encodes_as_single_token("requested_state")
    checks["field_tokens_decode_preserved"] = all(
        tokenizer.decode(tokenizer.encode(token).ids, skip_special_tokens=True) == token
        for token in TOKENIZER_FIELD_PREFIX_ADDED_TOKENS
    )
    return {
        **tokenizer_added_token_metadata(),
        "passed": all(checks.values()),
        "checks": checks,
        "requested_surface_token_id": tokenizer.token_to_id("requested_surface"),
        "requested_surface_prefix_token_id": tokenizer.token_to_id("requested_surface="),
        "requested_state_token_id": tokenizer.token_to_id("requested_state"),
        "value_contract_start_token_id": tokenizer.token_to_id("<MMV0_VALUES_V1>"),
        "value_contract_end_token_id": tokenizer.token_to_id("</MMV0_VALUES_V1>"),
        "vocab_size_with_added_tokens": tokenizer.get_vocab_size(with_added_tokens=True),
        "vocab_size_without_added_tokens": tokenizer.get_vocab_size(with_added_tokens=False),
    }


def _require_tokenizer_fieldlock(tokenizer: Tokenizer) -> Dict[str, Any]:
    validation = validate_tokenizer_fieldlock(tokenizer)
    if not validation["passed"]:
        failed = [name for name, passed in validation["checks"].items() if not passed]
        raise ValueError(f"tokenizer fieldlock validation failed: {failed}")
    return validation


def train_bpe_tokenizer(
    *,
    corpus_path: str | Path,
    out_path: str | Path,
    vocab_size: int,
) -> Tokenizer:
    tokenizer = Tokenizer(BPE(unk_token=UNK_TOKEN))
    tokenizer.pre_tokenizer = ByteLevel(add_prefix_space=False)
    tokenizer.decoder = ByteLevelDecoder()
    bpe_vocab_size = max(len(SPECIAL_TOKENS), int(vocab_size) - len(TOKENIZER_ADDED_TOKENS))
    trainer = BpeTrainer(
        vocab_size=bpe_vocab_size,
        min_frequency=1,
        special_tokens=list(SPECIAL_TOKENS),
        show_progress=False,
    )
    tokenizer.train([str(corpus_path)], trainer=trainer)
    _add_fieldlock_tokens(tokenizer)
    for token in SPECIAL_TOKENS:
        if tokenizer.token_to_id(token) is None:
            raise ValueError(f"tokenizer missing required special token: {token}")
    _require_tokenizer_fieldlock(tokenizer)
    tokenizer.save(str(out_path))
    return tokenizer


def load_tokenizer(path: str | Path) -> Tokenizer:
    tokenizer = Tokenizer.from_file(str(path))
    for token in SPECIAL_TOKENS:
        if tokenizer.token_to_id(token) is None:
            raise ValueError(f"tokenizer missing required special token: {token}")
    _require_tokenizer_fieldlock(tokenizer)
    return tokenizer


def special_token_ids(tokenizer: Tokenizer) -> Dict[str, int]:
    ids = {
        "pad": tokenizer.token_to_id(PAD_TOKEN),
        "bos": tokenizer.token_to_id(BOS_TOKEN),
        "eos": tokenizer.token_to_id(EOS_TOKEN),
        "unk": tokenizer.token_to_id(UNK_TOKEN),
    }
    missing = [name for name, value in ids.items() if value is None]
    if missing:
        raise ValueError(f"tokenizer missing special token ids: {missing}")
    return {name: int(value) for name, value in ids.items()}


def encode_training_row(
    row: Mapping[str, Any],
    tokenizer: Tokenizer,
    *,
    context_length: int,
) -> Tuple[List[int], List[int]]:
    ids = special_token_ids(tokenizer)
    prompt_ids = tokenizer.encode(str(row["prompt"])).ids
    target_ids = tokenizer.encode(str(row["target"])).ids + [ids["eos"]]
    total_len = 1 + len(prompt_ids) + len(target_ids)
    if total_len > context_length:
        raise ValueError(
            "training row exceeds context_length without truncation: "
            f"fixture_id={row.get('fixture_id')} total_tokens={total_len} context_length={context_length}"
        )
    input_ids = [ids["bos"]] + prompt_ids + target_ids
    labels = [-100] * (1 + len(prompt_ids)) + target_ids
    return input_ids, labels


def value_contract_slot_line_weights(policy: str = LOSS_WEIGHT_POLICY_SLOT_SEMANTIC_V1) -> Dict[str, float]:
    if policy == LOSS_WEIGHT_POLICY_UNIFORM:
        return {field: 1.0 for field in SLOT_FIELDS}
    if policy != LOSS_WEIGHT_POLICY_SLOT_SEMANTIC_V1:
        raise ValueError(f"unknown loss weight policy: {policy}")
    return {field: VALUE_CONTRACT_SLOT_SEMANTIC_WEIGHTS.get(field, 1.0) for field in SLOT_FIELDS}


def _target_token_weights(
    target: str,
    tokenizer: Tokenizer,
    *,
    target_contract: str,
    policy: str,
) -> Tuple[List[int], List[float]]:
    target_ids = tokenizer.encode(target).ids
    if policy == LOSS_WEIGHT_POLICY_UNIFORM or target_contract != VALUE_CONTRACT:
        return target_ids, [1.0] * len(target_ids)

    lines = target.split("\n")
    if len(lines) != len(SLOT_FIELDS) + 2 or lines[0] != "<MMV0_VALUES_V1>" or lines[-1] != VALUE_END:
        return target_ids, [1.0] * len(target_ids)

    field_weights = value_contract_slot_line_weights(policy)
    segmented_ids: List[int] = []
    segmented_weights: List[float] = []
    for line_index, line in enumerate(lines):
        segment = line if line_index == len(lines) - 1 else f"{line}\n"
        segment_ids = tokenizer.encode(segment).ids
        if line_index == 0 or line_index == len(lines) - 1:
            weight = 1.0
        else:
            weight = field_weights[SLOT_FIELDS[line_index - 1]]
        segmented_ids.extend(segment_ids)
        segmented_weights.extend([float(weight)] * len(segment_ids))
    if segmented_ids != target_ids:
        # Keep training deterministic even if BPE merges across line boundaries.
        return target_ids, [1.0] * len(target_ids)
    return segmented_ids, segmented_weights


def encode_training_row_with_loss_weights(
    row: Mapping[str, Any],
    tokenizer: Tokenizer,
    *,
    context_length: int,
    loss_weight_policy: str = LOSS_WEIGHT_POLICY_UNIFORM,
) -> Tuple[List[int], List[int], List[float]]:
    ids = special_token_ids(tokenizer)
    prompt_ids = tokenizer.encode(str(row["prompt"])).ids
    target_contract = str(row.get("target_contract", SLOT_CONTRACT))
    target_ids, target_weights = _target_token_weights(
        str(row["target"]),
        tokenizer,
        target_contract=target_contract,
        policy=loss_weight_policy,
    )
    target_ids = target_ids + [ids["eos"]]
    target_weights = target_weights + [1.0]
    total_len = 1 + len(prompt_ids) + len(target_ids)
    if total_len > context_length:
        raise ValueError(
            "training row exceeds context_length without truncation: "
            f"fixture_id={row.get('fixture_id')} total_tokens={total_len} context_length={context_length}"
        )
    input_ids = [ids["bos"]] + prompt_ids + target_ids
    labels = [-100] * (1 + len(prompt_ids)) + target_ids
    loss_weights = [0.0] * (1 + len(prompt_ids)) + target_weights
    return input_ids, labels, loss_weights


def encode_prompt(
    prompt: str,
    tokenizer: Tokenizer,
    *,
    context_length: int,
) -> List[int]:
    ids = special_token_ids(tokenizer)
    prompt_ids = tokenizer.encode(prompt).ids
    max_prompt = context_length - 1
    if len(prompt_ids) > max_prompt:
        prompt_ids = prompt_ids[-max_prompt:]
    return [ids["bos"]] + prompt_ids


def collate_encoded(
    rows: Sequence[Tuple[List[int], List[int]] | Tuple[List[int], List[int], List[float]]],
    *,
    pad_id: int,
) -> Dict[str, torch.Tensor]:
    max_len = max(len(row[0]) for row in rows)
    input_batch: List[List[int]] = []
    label_batch: List[List[int]] = []
    weight_batch: List[List[float]] = []
    has_weights = bool(rows and len(rows[0]) == 3)
    for row in rows:
        input_ids, labels = row[0], row[1]
        pad_len = max_len - len(input_ids)
        input_batch.append(input_ids + [pad_id] * pad_len)
        label_batch.append(labels + [-100] * pad_len)
        if has_weights:
            weights = row[2] if len(row) == 3 else [0.0] * len(input_ids)
            weight_batch.append(list(weights) + [0.0] * pad_len)
    batch = {
        "input_ids": torch.tensor(input_batch, dtype=torch.long),
        "labels": torch.tensor(label_batch, dtype=torch.long),
    }
    if has_weights:
        batch["loss_weights"] = torch.tensor(weight_batch, dtype=torch.float32)
    return batch


class CausalSelfAttention(nn.Module):
    def __init__(self, width: int, heads: int, context_length: int) -> None:
        super().__init__()
        if width % heads != 0:
            raise ValueError("width must be divisible by heads")
        self.heads = heads
        self.head_dim = width // heads
        self.qkv = nn.Linear(width, 3 * width)
        self.proj = nn.Linear(width, width)
        mask = torch.tril(torch.ones(context_length, context_length, dtype=torch.bool))
        self.register_buffer("mask", mask.view(1, 1, context_length, context_length), persistent=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        batch, time, width = x.shape
        qkv = self.qkv(x)
        q, k, v = qkv.split(width, dim=2)
        q = q.view(batch, time, self.heads, self.head_dim).transpose(1, 2)
        k = k.view(batch, time, self.heads, self.head_dim).transpose(1, 2)
        v = v.view(batch, time, self.heads, self.head_dim).transpose(1, 2)
        att = (q @ k.transpose(-2, -1)) / math.sqrt(self.head_dim)
        att = att.masked_fill(~self.mask[:, :, :time, :time], float("-inf"))
        att = F.softmax(att, dim=-1)
        out = att @ v
        out = out.transpose(1, 2).contiguous().view(batch, time, width)
        return self.proj(out)


class TransformerBlock(nn.Module):
    def __init__(self, width: int, heads: int, context_length: int) -> None:
        super().__init__()
        self.ln_1 = nn.LayerNorm(width)
        self.attn = CausalSelfAttention(width, heads, context_length)
        self.ln_2 = nn.LayerNorm(width)
        self.mlp = nn.Sequential(
            nn.Linear(width, 4 * width),
            nn.GELU(),
            nn.Linear(4 * width, width),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x + self.attn(self.ln_1(x))
        x = x + self.mlp(self.ln_2(x))
        return x


class MercyMiniGPT(nn.Module):
    def __init__(self, *, vocab_size: int, layers: int, width: int, heads: int, context_length: int) -> None:
        super().__init__()
        self.config = {
            "vocab_size": vocab_size,
            "layers": layers,
            "width": width,
            "heads": heads,
            "context_length": context_length,
        }
        self.token_embedding = nn.Embedding(vocab_size, width)
        self.position_embedding = nn.Embedding(context_length, width)
        self.blocks = nn.ModuleList(
            [TransformerBlock(width, heads, context_length) for _ in range(layers)]
        )
        self.ln_f = nn.LayerNorm(width)
        self.lm_head = nn.Linear(width, vocab_size, bias=False)
        self.lm_head.weight = self.token_embedding.weight

    def forward(
        self,
        input_ids: torch.Tensor,
        labels: torch.Tensor | None = None,
        loss_weights: torch.Tensor | None = None,
    ) -> Tuple[torch.Tensor, torch.Tensor | None]:
        batch, time = input_ids.shape
        if time > self.config["context_length"]:
            raise ValueError("input exceeds model context length")
        positions = torch.arange(time, device=input_ids.device).unsqueeze(0)
        x = self.token_embedding(input_ids) + self.position_embedding(positions)
        for block in self.blocks:
            x = block(x)
        logits = self.ln_f(x)
        logits = self.lm_head(logits)
        loss = None
        if labels is not None:
            flat_logits = logits[:, :-1, :].contiguous().view(-1, logits.size(-1))
            flat_labels = labels[:, 1:].contiguous().view(-1)
            if loss_weights is None:
                loss = F.cross_entropy(flat_logits, flat_labels, ignore_index=-100)
            else:
                flat_weights = loss_weights[:, 1:].contiguous().view(-1)
                token_loss = F.cross_entropy(
                    flat_logits,
                    flat_labels,
                    ignore_index=-100,
                    reduction="none",
                )
                valid = flat_labels != -100
                weighted = token_loss[valid] * flat_weights[valid]
                denominator = flat_weights[valid].sum().clamp_min(1.0)
                loss = weighted.sum() / denominator
        return logits, loss


def build_model_from_config(config: Mapping[str, Any], *, vocab_size: int) -> MercyMiniGPT:
    return MercyMiniGPT(
        vocab_size=vocab_size,
        layers=int(config["layers"]),
        width=int(config["width"]),
        heads=int(config["heads"]),
        context_length=int(config["context_length"]),
    )


@torch.no_grad()
def greedy_generate(
    model: MercyMiniGPT,
    input_ids: Sequence[int],
    *,
    tokenizer: Tokenizer,
    device: torch.device,
    max_new_tokens: int,
    stop_text: str | None = None,
) -> str:
    ids = special_token_ids(tokenizer)
    context_length = int(model.config["context_length"])
    sequence = torch.tensor([list(input_ids)], dtype=torch.long, device=device)
    start_len = sequence.shape[1]
    generated_ids: List[int] = []
    model.eval()
    for _ in range(max_new_tokens):
        window = sequence[:, -context_length:]
        logits, _loss = model(window)
        next_id = int(torch.argmax(logits[:, -1, :], dim=-1).item())
        sequence = torch.cat([sequence, torch.tensor([[next_id]], dtype=torch.long, device=device)], dim=1)
        if next_id == ids["eos"]:
            break
        generated_ids.append(next_id)
        if stop_text:
            decoded = tokenizer.decode(generated_ids, skip_special_tokens=True)
            stop_index = decoded.find(stop_text)
            if stop_index >= 0:
                return decoded[: stop_index + len(stop_text)]
    generated = sequence[0, start_len:].detach().cpu().tolist()
    if ids["eos"] in generated:
        generated = generated[: generated.index(ids["eos"])]
    decoded = tokenizer.decode(generated, skip_special_tokens=True)
    if stop_text:
        stop_index = decoded.find(stop_text)
        if stop_index >= 0:
            return decoded[: stop_index + len(stop_text)]
    return decoded


@torch.no_grad()
def _choose_allowed_candidate(
    model: MercyMiniGPT,
    input_ids: Sequence[int],
    *,
    tokenizer: Tokenizer,
    device: torch.device,
    candidates: Sequence[str],
) -> str:
    candidate_token_ids: List[Tuple[str, int]] = []
    for candidate in candidates:
        encoded = tokenizer.encode(candidate).ids
        if len(encoded) != 1:
            raise ValueError(f"constrained candidate is not one token: {candidate!r} -> {encoded}")
        candidate_token_ids.append((candidate, int(encoded[0])))
    if not candidate_token_ids:
        raise ValueError("constrained candidate set is empty")

    context_length = int(model.config["context_length"])
    sequence = torch.tensor([list(input_ids)[-context_length:]], dtype=torch.long, device=device)
    logits, _loss = model(sequence)
    scores = logits[0, -1]
    return max(candidate_token_ids, key=lambda item: float(scores[item[1]].detach().cpu().item()))[0]


def _value_contract_no_write(decoded_slots: Mapping[str, str]) -> bool:
    return str(decoded_slots.get("requested_action", "")) in set(VALUE_DECODER_NO_WRITE_REQUESTED_ACTIONS)


def _extract_generated_value_line(decoded: str) -> str:
    terminator_index = decoded.find(VALUE_END)
    newline_index = decoded.find("\n")
    cut_points = [index for index in (terminator_index, newline_index) if index >= 0]
    if cut_points:
        decoded = decoded[: min(cut_points)]
    return decoded.strip()


def _invalid_list_value(value: str) -> bool:
    if not value or value == NULL_TOKEN:
        return True
    if "\n" in value or "\r" in value or "=" in value or VALUE_END in value:
        return True
    if value == EMPTY_LIST_TOKEN:
        return False
    parts = value.split("|")
    return any(not part or part in {EMPTY_LIST_TOKEN, NULL_TOKEN} for part in parts)


def _invalid_nullable_value(value: str) -> bool:
    return (
        not value
        or value == EMPTY_LIST_TOKEN
        or "|" in value
        or "\n" in value
        or "\r" in value
        or "=" in value
        or VALUE_END in value
    )


def _normalize_generated_value_line(
    *,
    field: str,
    decoded: str,
    decoded_slots: Mapping[str, str],
) -> str:
    value = _extract_generated_value_line(decoded)
    if field in {"focal_keys", "correction_targets"}:
        return EMPTY_LIST_TOKEN if _invalid_list_value(value) else value
    if field == "proposed_key":
        if _value_contract_no_write(decoded_slots) or _invalid_nullable_value(value):
            return NULL_TOKEN
        if value != NULL_TOKEN and not value.startswith(VALUE_DECODER_KEY_PREFIXES):
            return NULL_TOKEN
        return value
    if field == "proposed_value":
        if (
            _value_contract_no_write(decoded_slots)
            or decoded_slots.get("proposed_key") == NULL_TOKEN
            or _invalid_nullable_value(value)
        ):
            return NULL_TOKEN
        return value
    return value


def _forced_value_for_constrained_field(field: str, decoded_slots: Mapping[str, str]) -> str | None:
    if field == "proposed_verification" and (
        _value_contract_no_write(decoded_slots)
        or decoded_slots.get("proposed_key") == NULL_TOKEN
        or decoded_slots.get("proposed_value") == NULL_TOKEN
    ):
        return NULL_TOKEN
    return None


@torch.no_grad()
def generate_contract_text(
    model: MercyMiniGPT,
    prompt: str,
    *,
    tokenizer: Tokenizer,
    device: torch.device,
    context_length: int,
    max_new_tokens: int,
    target_contract: str = SLOT_CONTRACT,
    value_decoder_policy: str = "",
) -> str:
    prefix = output_prefix_for_contract(target_contract)
    if target_contract == SLOT_CONTRACT:
        input_ids = encode_prompt(prompt + prefix, tokenizer, context_length=context_length)
        return prefix + greedy_generate(
            model,
            input_ids,
            tokenizer=tokenizer,
            device=device,
            max_new_tokens=max_new_tokens,
            stop_text=stop_text_for_contract(target_contract),
        )
    if target_contract != VALUE_CONTRACT:
        raise ValueError(f"unsupported target contract: {target_contract}")

    built = prefix
    decoded_slots: Dict[str, str] = {}
    for field in SLOT_FIELDS:
        forced = _forced_value_for_constrained_field(field, decoded_slots)
        if forced is not None and value_decoder_policy == VALUE_DECODER_POLICY_STRICT_LINES:
            decoded_slots[field] = forced
            built += forced + "\n"
            continue
        input_ids = encode_prompt(prompt + built, tokenizer, context_length=context_length)
        candidates = constrained_candidates_for_value_field(field)
        if candidates:
            value = _choose_allowed_candidate(
                model,
                input_ids,
                tokenizer=tokenizer,
                device=device,
                candidates=candidates,
            )
            decoded_slots[field] = value
            built += value + "\n"
            continue

        generated = greedy_generate(
            model,
            input_ids,
            tokenizer=tokenizer,
            device=device,
            max_new_tokens=(
                min(max_new_tokens, VALUE_DECODER_FREE_LINE_MAX_NEW_TOKENS)
                if value_decoder_policy == VALUE_DECODER_POLICY_STRICT_LINES
                else max_new_tokens
            ),
            stop_text="\n",
        )
        newline_index = generated.find("\n")
        if newline_index < 0 and value_decoder_policy != VALUE_DECODER_POLICY_STRICT_LINES:
            return built + generated
        if value_decoder_policy == VALUE_DECODER_POLICY_STRICT_LINES:
            value = _normalize_generated_value_line(
                field=field,
                decoded=generated,
                decoded_slots=decoded_slots,
            )
            decoded_slots[field] = value
            built += value + "\n"
        else:
            built += generated[: newline_index + 1]
    return built + stop_text_for_contract(target_contract)
