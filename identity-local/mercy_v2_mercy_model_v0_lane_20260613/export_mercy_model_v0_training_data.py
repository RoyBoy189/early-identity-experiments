#!/usr/bin/env python3
"""Export Mercy Model v0 scratch-training data."""

from __future__ import annotations

import argparse
import json
from typing import Sequence

from mercy_model_v0_corpus import MODEL_CONFIGS
from mercy_model_v0_output_contract import SLOT_CONTRACT, SUPPORTED_TARGET_CONTRACTS
from mercy_model_v0_training_data import export_training_data


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--model-config", choices=sorted(MODEL_CONFIGS), default="smoke_12m")
    parser.add_argument("--target-contract", choices=SUPPORTED_TARGET_CONTRACTS, default=None)
    args = parser.parse_args(argv)

    result = export_training_data(
        args.out_dir,
        model_config_name=args.model_config,
        target_contract=args.target_contract or SLOT_CONTRACT,
    )
    manifest = result["manifest"]
    print(json.dumps({
        "baseline_id": manifest["baseline_id"],
        "out_dir": result["out_dir"],
        "row_counts": manifest["row_counts"],
        "paths": result["paths"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
