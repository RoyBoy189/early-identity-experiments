"""Held-out bakeoff for the bounded Dave PacketAuditor program."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from dave_packet_auditor_bakeoff_lib import (  # noqa: E402
    CANDIDATE_MODEL,
    DEFAULT_BUILDER_MODEL,
    FLOOR_MODEL,
    admission_summary,
    evaluate_model_with_runner,
    markdown_report,
    unique_models,
)
from dave_packet_auditor_corpus import (  # noqa: E402
    BUCKET_DEV,
    BUCKET_HELD_OUT,
    BUCKET_SHADOW_REVIEWED,
    DavePacketFixture,
    corpus_seed_summary,
    iter_fixtures,
)
from mercy_stage4_builder_auditor import DEFAULT_MODEL, FALLBACK_MODEL, audit_build_validation  # noqa: E402


def _default_models() -> List[str]:
    return unique_models([FLOOR_MODEL, DEFAULT_MODEL, FALLBACK_MODEL, CANDIDATE_MODEL])


def _evaluate_model(
    model: str,
    fixtures: Sequence[DavePacketFixture],
    *,
    backend: str,
    builder_model: str,
) -> Dict[str, Any]:
    def _runner(chosen_model: str, fixture: DavePacketFixture) -> tuple[Dict[str, Any], float]:
        started = time.perf_counter()
        report = audit_build_validation(
            fixture.record,
            builder_model=builder_model,
            backend=backend,
            preferred_models=[chosen_model],
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        return report.as_dict(), latency_ms

    return evaluate_model_with_runner(model, fixtures, runner_fn=_runner)


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bucket",
        choices=("all", BUCKET_DEV, BUCKET_HELD_OUT, BUCKET_SHADOW_REVIEWED),
        default=BUCKET_HELD_OUT,
        help="Which corpus bucket to evaluate.",
    )
    parser.add_argument(
        "--models",
        nargs="*",
        default=None,
        help="Explicit model list. Defaults to floor + current budget + strong baseline + qwen2.5-coder:7b.",
    )
    parser.add_argument("--backend", default="ollama", help="Auditor backend request.")
    parser.add_argument("--builder-model", default=DEFAULT_BUILDER_MODEL, help="Builder model name for audit exclusion logic.")
    return parser.parse_args(list(argv))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    if args.bucket == "all":
        fixtures = iter_fixtures()
        bucket_name = "all"
    else:
        fixtures = iter_fixtures(args.bucket)
        bucket_name = args.bucket

    models = unique_models(args.models or _default_models())
    results: Dict[str, Dict[str, Any]] = {}
    for model in models:
        print(f"[bakeoff] evaluating {model} on {len(fixtures)} fixtures")
        results[model] = _evaluate_model(
            model,
            fixtures,
            backend=args.backend,
            builder_model=args.builder_model,
        )

    strong_baseline_model = FALLBACK_MODEL if FALLBACK_MODEL in results else models[-1]
    admission = admission_summary(
        results,
        candidate_model=CANDIDATE_MODEL,
        strong_baseline_model=strong_baseline_model,
    )

    corpus_info = corpus_seed_summary(fixtures)
    payload = {
        "bucket": bucket_name,
        "backend": args.backend,
        "builder_model": args.builder_model,
        "models": models,
        "corpus_summary": corpus_info,
        "results": results,
        "admission": admission,
    }

    out_dir = HERE / "experiments" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = f"dave_packet_auditor_bakeoff_{bucket_name}_{stamp}"
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(
        markdown_report(
            title="Dave PacketAuditor Bakeoff",
            bucket=bucket_name,
            backend=args.backend,
            builder_model=args.builder_model,
            corpus_summary_data=corpus_info,
            model_results=results,
            admission=admission,
        ),
        encoding="utf-8",
    )

    print(json.dumps({"json": str(json_path), "markdown": str(md_path), "admission": admission}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
