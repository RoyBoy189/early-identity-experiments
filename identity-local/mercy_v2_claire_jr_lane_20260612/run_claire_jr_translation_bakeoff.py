from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Sequence

from claire_jr_translation_bakeoff_lib import (
    FLOOR_MODEL,
    assert_dev_shadow_green,
    baseline_id,
    build_bakeoff_payload,
    deterministic_runner,
    evaluate_mode,
    load_bakeoff_payload,
    markdown_report,
    sidecar_runner,
)
from claire_jr_translation_corpus import (
    BUCKET_ALL,
    BUCKET_DEV,
    BUCKET_HELD_OUT,
    BUCKET_SHADOW_REVIEWED,
    fixtures_by_bucket,
)

HERE = Path(__file__).resolve().parent


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bucket",
        default=BUCKET_ALL,
        choices=(BUCKET_ALL, BUCKET_DEV, BUCKET_SHADOW_REVIEWED, BUCKET_HELD_OUT),
    )
    parser.add_argument("--sidecar-model", default=FLOOR_MODEL)
    parser.add_argument("--held-out-jsonl", default="")
    parser.add_argument("--local-baseline-json", default="")
    return parser.parse_args(list(argv))


def _ollama_chat(system: str, user: str, model: str) -> str:
    import ollama  # noqa: PLC0415

    client = ollama.Client(timeout=120)
    reply = client.chat(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        think=False,
        format="json",
        options={"temperature": 0.0, "num_predict": 200},
    )
    return str((reply.get("message") or {}).get("content") or "")


def _require_fixed_local_model(model: str) -> str:
    chosen = str(model or "").strip()
    if chosen != FLOOR_MODEL:
        raise RuntimeError(f"Local Claire Jr evidence hardening is pinned to {FLOOR_MODEL!r}, got {chosen!r}")
    return chosen


def _load_local_gate_payload(path: str) -> Dict[str, object]:
    if not str(path or "").strip():
        raise RuntimeError("held_out requires --local-baseline-json from a dev+shadow local baseline run")
    payload = load_bakeoff_payload(path)
    if str(payload.get("baseline_id", "") or "") != baseline_id():
        raise RuntimeError(f"held_out baseline mismatch: expected {baseline_id()!r}, got {payload.get('baseline_id')!r}")
    assert_dev_shadow_green(payload)
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    sidecar_model = _require_fixed_local_model(args.sidecar_model)

    gate_payload: Dict[str, object] | None = None
    if args.bucket == BUCKET_HELD_OUT:
        gate_payload = _load_local_gate_payload(args.local_baseline_json)
    bucket_map = fixtures_by_bucket(
        args.bucket,
        held_out_path=(args.held_out_jsonl or "") if args.bucket == BUCKET_HELD_OUT else None,
    )

    mode_results_by_bucket: Dict[str, Dict[str, Dict[str, object]]] = {}
    for bucket_name, fixtures in bucket_map.items():
        mode_results_by_bucket[bucket_name] = {
            "deterministic-only": evaluate_mode("deterministic-only", fixtures, runner_fn=deterministic_runner),
            sidecar_model: evaluate_mode(
                sidecar_model,
                fixtures,
                runner_fn=lambda fixture: sidecar_runner(
                    fixture,
                    sidecar_model=sidecar_model,
                    sidecar_chat_fn=lambda system, user: _ollama_chat(system, user, sidecar_model),
                ),
            ),
        }

    payload = build_bakeoff_payload(
        bucket=args.bucket,
        fixtures_by_bucket_map=bucket_map,
        mode_results_by_bucket=mode_results_by_bucket,
        runtime={
            "source": "local",
            "sidecar_backend": "ollama",
            "sidecar_model": sidecar_model,
            "held_out_jsonl": str(args.held_out_jsonl or ""),
        },
        source="local",
        imported_local_baseline_json=str(args.local_baseline_json or ""),
        supplemental_bucket_reports=(
            {
                bucket_name: dict(report)
                for bucket_name, report in dict(gate_payload.get("bucket_reports") or {}).items()
                if bucket_name in {BUCKET_DEV, BUCKET_SHADOW_REVIEWED}
            }
            if gate_payload
            else None
        ),
    )
    if not payload["audit_result"]["passed"]:
        raise RuntimeError(f"Local bakeoff audit failed: {json.dumps(payload['audit_result'], indent=2)}")

    out_dir = HERE / "experiments" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = f"claire_jr_translation_bakeoff_{args.bucket}_{stamp}"
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(
        markdown_report(
            title="Claire Jr Translation Bakeoff",
            payload=payload,
            extra_lines=[
                f"- Local sidecar mode: `{sidecar_model}`",
                "- This local baseline reports only dev and shadow_reviewed evidence in this phase.",
                "- Kaggle must import this JSON to add the preregistered 7B comparison mode.",
            ],
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "json": str(json_path),
                "markdown": str(md_path),
                "baseline_id": payload["baseline_id"],
                "comparison_complete": payload["comparison_complete"],
                "missing_modes": payload["missing_modes"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
