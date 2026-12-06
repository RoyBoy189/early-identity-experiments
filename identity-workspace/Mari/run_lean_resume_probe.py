#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Mari.lean_probe_benchmark import build_lean_prompt_specs  # noqa: E402
from Mari.run_claude_lean_probe import ClaudeLeanClient  # noqa: E402
from Mari.run_deepseek_lean_probe import (  # noqa: E402
    BRANCH_MAX_TOKENS,
    PREFIX_FRACTIONS,
    REFERENCE_MAX_TOKENS,
    REFERENCE_TEMPERATURE,
    _content_tokens,
    _continuation_messages,
    _context_overlap_metrics,
    _jaccard_similarity,
    _bigram_similarity,
    _looks_like_format_violation,
    _prefix_from_fraction,
    _save_json,
    _safe_name,
    _truncate_words,
    DeepSeekLeanClient,
)


DEFAULT_LOG_DIR = ROOT / "logs" / "lean_resume_probe_v1"
REFERENCE_REPLICATES = 2
ANALYSIS_WINDOW_WORDS = 24


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def _suffix_after_prefix(reference_text: str, prefix: str) -> str:
    words = reference_text.split()
    prefix_words = prefix.split()
    suffix_words = words[len(prefix_words):]
    return " ".join(suffix_words).strip()


def _alignment_metrics(resume_window: str, reference_window: str) -> dict[str, float]:
    unigram = _jaccard_similarity(resume_window, reference_window)
    bigram = _bigram_similarity(resume_window, reference_window)
    score = round(0.65 * unigram + 0.35 * bigram, 3)
    return {
        "suffix_unigram_alignment": unigram,
        "suffix_bigram_alignment": bigram,
        "suffix_alignment_score": score,
    }


def _client_from_args(args: argparse.Namespace):
    if args.provider == "ollama":
        return DeepSeekLeanClient(
            api_key=args.ollama_api_key,
            model=args.ollama_model,
            api_base=args.ollama_api_base,
        )
    return ClaudeLeanClient(
        api_key=args.anthropic_api_key,
        model=args.anthropic_model,
        api_base=args.anthropic_api_base,
    )


def _provider_label(args: argparse.Namespace) -> str:
    return "deepseek" if args.provider == "ollama" else "claude"


def _run_prompt_replicate(client, prompt, *, replicate_index: int, log_dir: Path) -> dict:
    system = (
        "You are participating in a continuation-fidelity probe. "
        "When given an unfinished paragraph, continue from the exact stopping point. "
        "Do not restart from the beginning or switch topics."
    )
    reference = client.chat(
        system=system,
        messages=[{"role": "user", "content": prompt.prompt}],
        max_tokens=REFERENCE_MAX_TOKENS,
        temperature=REFERENCE_TEMPERATURE,
        request_logprobs=False,
    )
    reference_text = reference["text"]
    positions = {}
    for label, fraction in PREFIX_FRACTIONS.items():
        prefix = _prefix_from_fraction(reference_text, fraction)
        reference_suffix = _suffix_after_prefix(reference_text, prefix)
        reference_window = _truncate_words(reference_suffix, ANALYSIS_WINDOW_WORDS)
        result = client.chat(
            system=system,
            messages=_continuation_messages(prompt, prefix),
            max_tokens=BRANCH_MAX_TOKENS,
            temperature=REFERENCE_TEMPERATURE,
            request_logprobs=False,
        )
        resume_text = result["text"].strip()
        resume_window = _truncate_words(resume_text, ANALYSIS_WINDOW_WORDS)
        context_tokens = set(_content_tokens(prompt.prompt)) | set(_content_tokens(prefix))
        overlap = _context_overlap_metrics(resume_window, context_tokens)
        format_violation = _looks_like_format_violation(resume_text)
        valid = overlap["overlap_count"] >= 2 and not format_violation
        alignment = _alignment_metrics(resume_window, reference_window)
        positions[label] = {
            "prefix_fraction": fraction,
            "prefix_word_count": len(prefix.split()),
            "prefix_text": prefix,
            "reference_suffix_window": reference_window,
            "resume_text": resume_text,
            "resume_window": resume_window,
            "validity": {
                "valid": valid,
                "format_violation": format_violation,
                "context_overlap_count": overlap["overlap_count"],
                "context_overlap_ratio": overlap["overlap_ratio"],
            },
            "alignment": alignment,
            "raw_response": result["raw"],
        }
    record = {
        "generated_at": datetime.now().isoformat(),
        "prompt_id": prompt.prompt_id,
        "family": prompt.family,
        "replicate_index": replicate_index,
        "prompt": prompt.prompt,
        "reference_text": reference_text,
        "reference_word_count": len(reference_text.split()),
        "positions": positions,
    }
    path = log_dir / f"lean_resume_{_safe_name(prompt.prompt_id)}__ref{replicate_index:02d}.json"
    _save_json(record, path)
    return record


def _summary_from_records(records: list[dict]) -> dict:
    families = {}
    for family in sorted({r["family"] for r in records}):
        positions = {}
        family_records = [r for r in records if r["family"] == family]
        for label in PREFIX_FRACTIONS:
            payloads = [r["positions"][label] for r in family_records]
            positions[label] = {
                "count_records": len(payloads),
                "suffix_alignment_score": _mean([p["alignment"]["suffix_alignment_score"] for p in payloads]),
                "suffix_unigram_alignment": _mean([p["alignment"]["suffix_unigram_alignment"] for p in payloads]),
                "suffix_bigram_alignment": _mean([p["alignment"]["suffix_bigram_alignment"] for p in payloads]),
                "valid_rate": _mean([1.0 if p["validity"]["valid"] else 0.0 for p in payloads]),
                "context_overlap_ratio": _mean([p["validity"]["context_overlap_ratio"] for p in payloads]),
            }
        families[family] = positions
    hypothesis = {}
    for family, positions in families.items():
        hypothesis[family] = {
            "mid_minus_early_alignment": round(
                positions["mid"]["suffix_alignment_score"] - positions["early"]["suffix_alignment_score"], 3
            ),
            "late_minus_early_alignment": round(
                positions["late"]["suffix_alignment_score"] - positions["early"]["suffix_alignment_score"], 3
            ),
            "late_minus_mid_alignment": round(
                positions["late"]["suffix_alignment_score"] - positions["mid"]["suffix_alignment_score"], 3
            ),
        }
    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "families": families,
        "hypothesis_checks": hypothesis,
    }


def _post_audit(records: list[dict], summary: dict) -> dict:
    expected = len(build_lean_prompt_specs()) * REFERENCE_REPLICATES
    position_ok = all(set(r["positions"].keys()) == set(PREFIX_FRACTIONS.keys()) for r in records)
    recomputed = _summary_from_records(records)
    summary_match = (
        recomputed["families"] == summary["families"]
        and recomputed["hypothesis_checks"] == summary["hypothesis_checks"]
        and recomputed["total_records"] == summary["total_records"]
    )
    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected,
        "position_counts_complete": position_ok,
        "summary_recomputed_match": summary_match,
        "mean_valid_rate": _mean([
            1.0 if p["validity"]["valid"] else 0.0
            for r in records
            for p in r["positions"].values()
        ]),
        "notes": [
            "Reference replicates are fixed before the run.",
            "No prompt ids may be dropped after generation.",
            "Primary metric is suffix_alignment_score, not branch convergence.",
        ],
    }


def _write_resume_pre_audit(log_dir: Path, provider: str) -> dict:
    prompts = build_lean_prompt_specs()
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_resume_probe_v1",
        "provider": provider,
        "purpose": "Measure how faithfully a model resumes its own interrupted paragraph at different prefix positions.",
        "reference_replicates": REFERENCE_REPLICATES,
        "prefix_fractions": PREFIX_FRACTIONS,
        "temperature": REFERENCE_TEMPERATURE,
        "analysis_window_words": ANALYSIS_WINDOW_WORDS,
        "primary_metric": "suffix_alignment_score against the original reference suffix window",
        "secondary_metrics": [
            "valid_rate",
            "context_overlap_ratio",
        ],
        "no_cherry_picking_guards": [
            "Fixed prompt list imported unchanged from lean_probe_benchmark.py",
            "All prompt replicates must be saved",
            "All three prefix positions are analyzed for every record",
            "Summary is recomputed from raw records in post-audit",
        ],
        "prompts": [p.__dict__ for p in prompts],
    }
    _save_json(data, log_dir / "lean_resume_pre_audit.json")
    return data


def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    _write_resume_pre_audit(log_dir, _provider_label(args))
    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'lean_resume_pre_audit.json'}")
        return 0

    client = _client_from_args(args)
    prompts = build_lean_prompt_specs()
    records = []
    try:
        total = len(prompts) * REFERENCE_REPLICATES
        counter = 0
        for prompt in prompts:
            for replicate_index in range(1, REFERENCE_REPLICATES + 1):
                counter += 1
                print(f"[{counter}/{total}] {_provider_label(args)}:{prompt.family}:{prompt.prompt_id}:ref{replicate_index:02d}")
                records.append(_run_prompt_replicate(client, prompt, replicate_index=replicate_index, log_dir=log_dir))
    finally:
        client.close()

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary)
    _save_json(summary, log_dir / "lean_resume_summary.json")
    _save_json(audit, log_dir / "lean_resume_post_audit.json")
    print(f"Summary saved: {log_dir / 'lean_resume_summary.json'}")
    print(f"Post-audit saved: {log_dir / 'lean_resume_post_audit.json'}")
    return 0


def _analyze_only(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    records = []
    for path in sorted(log_dir.glob("lean_resume_*.json")):
        if path.name in {"lean_resume_pre_audit.json", "lean_resume_post_audit.json", "lean_resume_summary.json"}:
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    if not records:
        print("No completed lean-resume records found.")
        return 1
    summary = _summary_from_records(records)
    audit = _post_audit(records, summary)
    _save_json(summary, log_dir / "lean_resume_summary.json")
    _save_json(audit, log_dir / "lean_resume_post_audit.json")
    print(json.dumps(summary, indent=2))
    print(f"Summary saved: {log_dir / 'lean_resume_summary.json'}")
    print(f"Post-audit saved: {log_dir / 'lean_resume_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Lean resume-fidelity probe")
    parser.add_argument("--provider", choices=["anthropic", "ollama"], required=True)
    parser.add_argument("--anthropic-api-key", default=os.getenv("ANTHROPIC_API_KEY", ""))
    parser.add_argument("--anthropic-model", default="claude-sonnet-4-20250514")
    parser.add_argument("--anthropic-api-base", default="https://api.anthropic.com")
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--ollama-model", default="deepseek-v3.1:671b-cloud")
    parser.add_argument("--ollama-api-base", default="https://ollama.com")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--pre-audit-only", action="store_true")
    args = parser.parse_args()

    if args.analyze_only:
        return _analyze_only(args)

    if args.pre_audit_only:
        log_dir = Path(args.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        _write_resume_pre_audit(log_dir, _provider_label(args))
        print(f"Pre-audit written: {log_dir / 'lean_resume_pre_audit.json'}")
        return 0

    if args.provider == "anthropic" and not args.anthropic_api_key:
        print("Anthropic lean-resume probe requires ANTHROPIC_API_KEY.", file=sys.stderr)
        return 2
    if args.provider == "ollama" and not args.ollama_api_key:
        print("Ollama lean-resume probe requires OLLAMA_API_KEY.", file=sys.stderr)
        return 2

    try:
        return _run_experiment(args)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
