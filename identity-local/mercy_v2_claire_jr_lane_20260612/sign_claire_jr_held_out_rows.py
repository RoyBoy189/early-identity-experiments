from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Sequence

from claire_jr_translation_corpus import BUCKET_HELD_OUT, compute_held_out_row_sha256


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Unsigned held-out JSONL path")
    parser.add_argument("--output", required=True, help="Signed held-out JSONL path")
    return parser.parse_args(list(argv))


def _load_rows(path: Path) -> list[Dict[str, Any]]:
    rows: list[Dict[str, Any]] = []
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError(f"held_out_row_not_object:{path}:{line_number}")
        if str(row.get("bucket", "") or "").strip() != BUCKET_HELD_OUT:
            raise ValueError(f"held_out_bucket_mismatch:{path}:{line_number}")
        rows.append(dict(row))
    return rows


def _sign_rows(rows: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
    signed_rows: list[Dict[str, Any]] = []
    for row in rows:
        authorship = dict(row.get("authorship") or {})
        authorship["fixture_row_sha256"] = ""
        signed_row = dict(row)
        signed_row["authorship"] = authorship
        authorship["fixture_row_sha256"] = compute_held_out_row_sha256(signed_row)
        signed_rows.append(signed_row)
    return signed_rows


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    rows = _load_rows(input_path)
    signed_rows = _sign_rows(rows)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=True, sort_keys=True) for row in signed_rows) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"input": str(input_path), "output": str(output_path), "row_count": len(signed_rows)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
