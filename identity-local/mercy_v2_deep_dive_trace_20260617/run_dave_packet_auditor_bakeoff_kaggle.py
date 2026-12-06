"""Kaggle-ready Dave PacketAuditor bakeoff using a Hugging Face local model."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Mapping, Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from dave_packet_auditor_bakeoff_lib import (  # noqa: E402
    CANDIDATE_MODEL,
    DEFAULT_BUILDER_MODEL,
    admission_summary,
    evaluate_model_with_runner,
    load_bakeoff_payload,
    markdown_report,
)
from dave_packet_auditor_corpus import BUCKET_DEV, BUCKET_HELD_OUT, BUCKET_SHADOW_REVIEWED, corpus_seed_summary, iter_fixtures  # noqa: E402
from mercy_stage4_builder_auditor import AUDITOR_SYSTEM, parse_and_normalize_report  # noqa: E402

HF_DEFAULT_MODEL = "Qwen/Qwen2.5-Coder-7B-Instruct"
HF_DEFAULT_ALIAS = CANDIDATE_MODEL
HF_PIP_HINT = "pip install -q transformers accelerate bitsandbytes sentencepiece"


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bucket",
        choices=("all", BUCKET_DEV, BUCKET_HELD_OUT, BUCKET_SHADOW_REVIEWED),
        default=BUCKET_HELD_OUT,
        help="Which corpus bucket to evaluate.",
    )
    parser.add_argument("--hf-model", default=HF_DEFAULT_MODEL, help="Hugging Face model repo to load on Kaggle.")
    parser.add_argument("--model-alias", default=HF_DEFAULT_ALIAS, help="Result key used in reports and admission logic.")
    parser.add_argument("--backend-label", default="huggingface", help="Backend label recorded in parsed reports.")
    parser.add_argument("--builder-model", default=DEFAULT_BUILDER_MODEL, help="Builder model name for report metadata.")
    parser.add_argument("--max-new-tokens", type=int, default=900, help="Max new tokens for each audit response.")
    parser.add_argument("--strong-baseline-json", default="", help="Optional JSON output from the local/strong bakeoff for admission comparison.")
    parser.add_argument("--strong-baseline-model", default="gemma4:31b-cloud", help="Model key inside the strong baseline JSON to compare against.")
    parser.add_argument("--load-in-4bit", dest="load_in_4bit", action="store_true", help="Use 4-bit quantization for the HF model.")
    parser.add_argument("--no-load-in-4bit", dest="load_in_4bit", action="store_false", help="Disable 4-bit quantization.")
    parser.set_defaults(load_in_4bit=True)
    return parser.parse_args(list(argv))


def _ensure_hf_deps():
    try:
        import torch  # noqa: PLC0415
        from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - dependency availability depends on runtime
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
        "hf_model": hf_model,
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


def _load_optional_strong_baseline(args: argparse.Namespace) -> Dict[str, Dict[str, Any]]:
    baseline_path = str(args.strong_baseline_json or "").strip()
    if not baseline_path:
        return {}
    target = Path(baseline_path)
    if not target.is_absolute():
        candidate = HERE / target
        if candidate.exists():
            target = candidate
    payload = load_bakeoff_payload(target)
    results = payload.get("results") or {}
    if not isinstance(results, Mapping):
        raise RuntimeError(f"Strong baseline JSON has no results map: {target}")
    chosen = results.get(args.strong_baseline_model)
    if not isinstance(chosen, Mapping):
        available = ", ".join(sorted(str(key) for key in results.keys()))
        raise RuntimeError(
            f"Strong baseline model {args.strong_baseline_model!r} not found in {target}. Available: {available}"
        )
    return {args.strong_baseline_model: dict(chosen)}


def _pending_admission(candidate_model: str, strong_baseline_model: str, reason: str) -> Dict[str, Any]:
    return {
        "candidate_model": candidate_model,
        "strong_baseline_model": strong_baseline_model,
        "admitted": False,
        "reasons": [reason],
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    if args.bucket == "all":
        fixtures = iter_fixtures()
        bucket_name = "all"
    else:
        fixtures = iter_fixtures(args.bucket)
        bucket_name = args.bucket

    hf_chat, runtime = _load_hf_chat(args)

    def _runner(model_alias: str, fixture) -> tuple[Dict[str, Any], float]:
        started = time.perf_counter()
        raw = hf_chat(
            AUDITOR_SYSTEM,
            "BUILD VALIDATION EVIDENCE:\n" + json.dumps(fixture.record, ensure_ascii=True, indent=2) + "\n\nEmit the flags JSON now.",
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        return (
            parse_and_normalize_report(
                raw,
                record=fixture.record,
                model=model_alias,
                backend=args.backend_label,
            ).as_dict(),
            latency_ms,
        )

    results = {
        args.model_alias: evaluate_model_with_runner(args.model_alias, fixtures, runner_fn=_runner),
    }
    imported_baseline = _load_optional_strong_baseline(args)
    results.update(imported_baseline)

    if imported_baseline:
        admission = admission_summary(
            results,
            candidate_model=args.model_alias,
            strong_baseline_model=args.strong_baseline_model,
        )
    else:
        admission = _pending_admission(args.model_alias, args.strong_baseline_model, "strong_baseline_json_missing")

    corpus_info = corpus_seed_summary(fixtures)
    payload = {
        "bucket": bucket_name,
        "backend": args.backend_label,
        "builder_model": args.builder_model,
        "models": list(results.keys()),
        "corpus_summary": corpus_info,
        "results": results,
        "admission": admission,
        "runtime": runtime,
        "hf_model_repo": args.hf_model,
    }

    out_dir = HERE / "experiments" / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = f"dave_packet_auditor_kaggle_{bucket_name}_{stamp}"
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(
        markdown_report(
            title="Dave PacketAuditor Kaggle Bakeoff",
            bucket=bucket_name,
            backend=args.backend_label,
            builder_model=args.builder_model,
            corpus_summary_data=corpus_info,
            model_results=results,
            admission=admission,
            extra_lines=[
                f"- Hugging Face model repo: `{args.hf_model}`",
                f"- Runtime GPU: `{runtime['gpu_name'] or 'cpu'}`",
                f"- 4-bit quantization: `{runtime['load_in_4bit']}`",
                f"- Strong baseline JSON: `{args.strong_baseline_json or 'not provided'}`",
            ],
        ),
        encoding="utf-8",
    )

    print(json.dumps({"json": str(json_path), "markdown": str(md_path), "admission": admission, "runtime": runtime}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
