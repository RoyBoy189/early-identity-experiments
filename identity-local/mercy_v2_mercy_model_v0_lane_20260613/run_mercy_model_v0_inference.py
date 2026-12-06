#!/usr/bin/env python3
"""Run Mercy Model v0 checkpoint inference and emit prediction JSONL."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Sequence, Tuple

import torch

from mercy_model_v0_corpus import (
    BUCKET_ALL,
    BUCKET_DEV,
    BUCKET_HELD_OUT,
    BUCKET_SHADOW_REVIEWED,
    TARGET_CONTRACT,
    canonical_prediction_json,
    build_training_example,
    iter_fixtures,
    parse_prediction_json,
)
from mercy_model_v0_output_contract import SLOT_CONTRACT, output_prefix_for_contract, parse_contract_text
from mercy_model_v0_torch import (
    TRAIN_CONFIGS,
    build_model_from_config,
    generate_contract_text,
    load_tokenizer,
)


def _load_checkpoint(path: Path, device: torch.device) -> Dict[str, Any]:
    try:
        return torch.load(path, map_location=device, weights_only=False)
    except TypeError:
        return torch.load(path, map_location=device)


def _resolve_checkpoint(checkpoint: str | Path) -> Tuple[Path, Path]:
    checkpoint_path = Path(checkpoint)
    if checkpoint_path.is_dir():
        checkpoint_file = checkpoint_path / "checkpoint.pt"
        tokenizer_file = checkpoint_path / "tokenizer.json"
    else:
        checkpoint_file = checkpoint_path
        tokenizer_file = checkpoint_path.parent / "tokenizer.json"
    if not checkpoint_file.exists():
        raise FileNotFoundError(checkpoint_file)
    if not tokenizer_file.exists():
        raise FileNotFoundError(tokenizer_file)
    return checkpoint_file, tokenizer_file


def run_inference(
    *,
    checkpoint: str | Path,
    bucket: str,
    out: str | Path,
    mode_name: str = "smoke_12m_trained",
    held_out_jsonl: str | None = None,
    device_arg: str = "auto",
    max_new_tokens: int | None = None,
    allow_invalid: bool = False,
) -> Dict[str, Any]:
    if device_arg == "auto":
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    else:
        device = torch.device(device_arg)

    checkpoint_file, tokenizer_file = _resolve_checkpoint(checkpoint)
    checkpoint_data = _load_checkpoint(checkpoint_file, device)
    model_config = checkpoint_data["model_config"]
    tokenizer = load_tokenizer(tokenizer_file)
    model = build_model_from_config(model_config, vocab_size=int(checkpoint_data["vocab_size"]))
    model.load_state_dict(checkpoint_data["model_state_dict"])
    model.to(device)
    model.eval()

    fixtures = iter_fixtures(bucket, held_out_jsonl=held_out_jsonl)
    max_tokens = max_new_tokens
    if max_tokens is None:
        max_tokens = int(model_config.get("max_new_tokens", TRAIN_CONFIGS.get(checkpoint_data.get("config_name", ""), {}).get("max_new_tokens", 320)))
    target_contract = str(model_config.get("target_contract", checkpoint_data.get("training_manifest", {}).get("target_contract", SLOT_CONTRACT)))
    output_prefix = output_prefix_for_contract(target_contract)
    value_decoder_policy = str(model_config.get("value_decoder_policy", ""))

    records = []
    invalid_count = 0
    for fixture in fixtures:
        example = build_training_example(fixture)
        raw_model_output = generate_contract_text(
            model,
            example["prompt"],
            tokenizer=tokenizer,
            device=device,
            context_length=int(model_config["context_length"]),
            max_new_tokens=max_tokens,
            target_contract=target_contract,
            value_decoder_policy=value_decoder_policy,
        )
        rendered_prediction, contract_errors = parse_contract_text(raw_model_output, target_contract=target_contract)
        schema_errors = []
        prediction = None
        raw_prediction = raw_model_output
        if rendered_prediction is not None and not contract_errors:
            raw_prediction = canonical_prediction_json(rendered_prediction)
            prediction, schema_errors = parse_prediction_json(raw_prediction)
            if schema_errors:
                prediction = None
        errors = list(contract_errors) + list(schema_errors)
        if errors:
            invalid_count += 1
        records.append({
            "fixture_id": fixture.fixture_id,
            "bucket": fixture.bucket,
            "mode": mode_name,
            "prediction": prediction,
            "rendered_prediction": rendered_prediction,
            "raw_prediction": raw_prediction,
            "raw_model_output": raw_model_output,
            "target_contract": target_contract,
            "output_start_contract": output_prefix,
            "contract_parse_errors": contract_errors,
            "parse_errors": errors,
            "checkpoint": str(checkpoint_file),
        })

    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        "".join(json.dumps(record, sort_keys=True, ensure_ascii=True) + "\n" for record in records),
        encoding="utf-8",
    )
    result = {
        "protocol": "mercy_model_v0_inference_result.v1",
        "checkpoint": str(checkpoint_file),
        "tokenizer": str(tokenizer_file),
        "mode_name": mode_name,
        "bucket": bucket,
        "out": str(out_path),
        "fixture_count": len(records),
        "invalid_prediction_count": invalid_count,
        "strict_json_parse_passed": invalid_count == 0,
        "target_contract": target_contract,
        "output_start_contract": output_prefix,
        "device": str(device),
    }
    if invalid_count and not allow_invalid:
        raise ValueError(f"{invalid_count} generated predictions failed strict JSON/schema parsing; output preserved at {out_path}")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--bucket", choices=[BUCKET_ALL, BUCKET_DEV, BUCKET_SHADOW_REVIEWED, BUCKET_HELD_OUT], default=BUCKET_ALL)
    parser.add_argument("--held-out-jsonl", default="")
    parser.add_argument("--out", required=True)
    parser.add_argument("--mode-name", default="smoke_12m_trained")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--max-new-tokens", type=int)
    parser.add_argument("--allow-invalid", action="store_true")
    args = parser.parse_args(argv)

    result = run_inference(
        checkpoint=args.checkpoint,
        bucket=args.bucket,
        held_out_jsonl=args.held_out_jsonl or None,
        out=args.out,
        mode_name=args.mode_name,
        device_arg=args.device,
        max_new_tokens=args.max_new_tokens,
        allow_invalid=args.allow_invalid,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
