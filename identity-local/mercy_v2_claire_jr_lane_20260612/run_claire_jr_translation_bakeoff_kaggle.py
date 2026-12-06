from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Mapping, Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from claire_jr_translation_bakeoff_lib import (  # noqa: E402
    CANDIDATE_MODEL,
    DETERMINISTIC_MODE,
    FLOOR_MODEL,
    HF_CANDIDATE_MODEL,
    assert_dev_shadow_green,
    build_bakeoff_payload,
    evaluate_mode,
    load_imported_local_baseline,
    markdown_report,
    sidecar_runner,
)
from claire_jr_translation_corpus import (  # noqa: E402
    BUCKET_ALL,
    BUCKET_DEV,
    BUCKET_HELD_OUT,
    BUCKET_SHADOW_REVIEWED,
    fixtures_by_bucket,
)

HF_PIP_HINT = "pip install -q transformers accelerate bitsandbytes sentencepiece"


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bucket",
        choices=(BUCKET_ALL, BUCKET_DEV, BUCKET_SHADOW_REVIEWED, BUCKET_HELD_OUT),
        default=BUCKET_ALL,
    )
    parser.add_argument("--hf-model", default=HF_CANDIDATE_MODEL)
    parser.add_argument("--model-alias", default=CANDIDATE_MODEL)
    parser.add_argument("--max-new-tokens", type=int, default=200)
    parser.add_argument("--local-baseline-json", default="")
    parser.add_argument("--held-out-jsonl", default="")
    parser.add_argument("--load-in-4bit", dest="load_in_4bit", action="store_true")
    parser.add_argument("--no-load-in-4bit", dest="load_in_4bit", action="store_false")
    parser.set_defaults(load_in_4bit=True)
    return parser.parse_args(list(argv))


def _ensure_fixed_model_identity(args: argparse.Namespace) -> None:
    if str(args.hf_model or "").strip() != HF_CANDIDATE_MODEL:
        raise RuntimeError(
            f"Kaggle Claire Jr evidence hardening is pinned to {HF_CANDIDATE_MODEL!r}, got {args.hf_model!r}"
        )
    if str(args.model_alias or "").strip() != CANDIDATE_MODEL:
        raise RuntimeError(
            f"Kaggle Claire Jr evidence hardening alias is pinned to {CANDIDATE_MODEL!r}, got {args.model_alias!r}"
        )


def _ensure_hf_deps():
    try:
        import torch  # noqa: PLC0415
        from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(f"Missing Hugging Face runtime dependencies. Run: {HF_PIP_HINT}") from exc
    return torch, AutoModelForCausalLM, AutoTokenizer


def _load_quant_config(torch_mod, *, load_in_4bit: bool):
    if not load_in_4bit:
        return None
    try:
        from transformers import BitsAndBytesConfig  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(f"bitsandbytes support unavailable. Run: {HF_PIP_HINT}") from exc
    compute_dtype = torch_mod.float16
    if torch_mod.cuda.is_available() and torch_mod.cuda.is_bf16_supported():
        compute_dtype = torch_mod.bfloat16
    return BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_use_double_quant=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=compute_dtype,
    )


def _runtime_metadata(torch_mod, *, hf_model: str, load_in_4bit: bool) -> Dict[str, Any]:
    cuda_available = bool(torch_mod.cuda.is_available())
    gpu_name = torch_mod.cuda.get_device_name(0) if cuda_available else ""
    return {
        "source": "kaggle",
        "hf_model": hf_model,
        "model_alias": CANDIDATE_MODEL,
        "load_in_4bit": bool(load_in_4bit),
        "cuda_available": cuda_available,
        "gpu_name": gpu_name,
        "torch_version": getattr(torch_mod, "__version__", ""),
    }


def _load_hf_chat(args: argparse.Namespace):
    torch_mod, auto_model_cls, auto_tokenizer_cls = _ensure_hf_deps()
    quant_config = _load_quant_config(torch_mod, load_in_4bit=args.load_in_4bit)
    tokenizer = auto_tokenizer_cls.from_pretrained(args.hf_model)
    model_kwargs: Dict[str, Any] = {"device_map": "auto"}
    if quant_config is not None:
        model_kwargs["quantization_config"] = quant_config
    elif torch_mod.cuda.is_available():
        model_kwargs["torch_dtype"] = torch_mod.float16
    model = auto_model_cls.from_pretrained(args.hf_model, **model_kwargs)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    def _chat(system: str, user: str) -> str:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(prompt, return_tensors="pt")
        if torch_mod.cuda.is_available():
            inputs = {key: value.to(model.device) for key, value in inputs.items()}
        with torch_mod.no_grad():
            generated = model.generate(
                **inputs,
                max_new_tokens=args.max_new_tokens,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id,
                eos_token_id=tokenizer.eos_token_id,
            )
        new_tokens = generated[0][inputs["input_ids"].shape[1] :]
        return tokenizer.decode(new_tokens, skip_special_tokens=True)

    return _chat, _runtime_metadata(torch_mod, hf_model=args.hf_model, load_in_4bit=args.load_in_4bit)


def _import_bucket_results(
    imported_payload: Mapping[str, Any],
    *,
    selected_buckets: Sequence[str],
) -> Dict[str, Dict[str, Dict[str, Any]]]:
    bucket_reports = dict(imported_payload.get("bucket_reports") or {})
    imported: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for bucket_name in selected_buckets:
        bucket_report = dict(bucket_reports.get(bucket_name) or {})
        if not bucket_report:
            raise RuntimeError(f"Imported local baseline is missing bucket report {bucket_name!r}")
        results = dict(bucket_report.get("results") or {})
        for required_mode in (DETERMINISTIC_MODE, FLOOR_MODEL):
            if not isinstance(results.get(required_mode), Mapping):
                raise RuntimeError(f"Imported local baseline bucket {bucket_name!r} missing mode {required_mode!r}")
        imported[bucket_name] = {
            DETERMINISTIC_MODE: copy_result(results[DETERMINISTIC_MODE]),
            FLOOR_MODEL: copy_result(results[FLOOR_MODEL]),
        }
    return imported


def copy_result(result: Mapping[str, Any]) -> Dict[str, Any]:
    return json.loads(json.dumps(result))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    _ensure_fixed_model_identity(args)
    if not str(args.local_baseline_json or "").strip():
        raise RuntimeError("Kaggle Claire Jr bakeoff requires --local-baseline-json from the local baseline run")

    bucket_map = fixtures_by_bucket(
        args.bucket,
        held_out_path=(args.held_out_jsonl or "") if args.bucket == BUCKET_HELD_OUT else None,
    )
    selected_buckets = list(bucket_map.keys())
    imported_baseline = load_imported_local_baseline(
        args.local_baseline_json,
        expected_bucket=args.bucket,
        expected_selected_buckets=selected_buckets,
    )
    if args.bucket == BUCKET_HELD_OUT:
        assert_dev_shadow_green(imported_baseline)

    hf_chat, runtime = _load_hf_chat(args)
    mode_results_by_bucket = _import_bucket_results(imported_baseline, selected_buckets=selected_buckets)
    for bucket_name, fixtures in bucket_map.items():
        mode_results_by_bucket[bucket_name][CANDIDATE_MODEL] = evaluate_mode(
            CANDIDATE_MODEL,
            fixtures,
            runner_fn=lambda fixture: sidecar_runner(
                fixture,
                sidecar_model=CANDIDATE_MODEL,
                sidecar_chat_fn=hf_chat,
            ),
        )

    payload = build_bakeoff_payload(
        bucket=args.bucket,
        fixtures_by_bucket_map=bucket_map,
        mode_results_by_bucket=mode_results_by_bucket,
        runtime={**runtime, "local_baseline_json": str(args.local_baseline_json)},
        source="kaggle",
        imported_local_baseline_json=str(args.local_baseline_json),
        supplemental_bucket_reports=(
            {
                bucket_name: dict(report)
                for bucket_name, report in dict(imported_baseline.get("bucket_reports") or {}).items()
                if bucket_name not in selected_buckets
            }
            if args.bucket == BUCKET_HELD_OUT
            else None
        ),
    )
    if not payload["audit_result"]["passed"]:
        raise RuntimeError(f"Kaggle bakeoff audit failed: {json.dumps(payload['audit_result'], indent=2)}")

    out_dir = HERE / "experiments" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = f"claire_jr_translation_kaggle_{args.bucket}_{stamp}"
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(
        markdown_report(
            title="Claire Jr Translation Kaggle Bakeoff",
            payload=payload,
            extra_lines=[
                f"- Hugging Face model repo: `{args.hf_model}`",
                f"- Imported local baseline JSON: `{args.local_baseline_json}`",
                f"- Runtime GPU: `{runtime['gpu_name'] or 'cpu'}`",
                f"- 4-bit quantization: `{runtime['load_in_4bit']}`",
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
                "runtime": runtime,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
