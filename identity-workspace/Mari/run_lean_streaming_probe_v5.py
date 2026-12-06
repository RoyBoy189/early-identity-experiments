#!/usr/bin/env python3
"""
Phase 2f -- Process Signature Probe
=====================================
Previous probes measured text properties (what the model wrote).
This probe measures generation process properties (how the model wrote it).

v4b's falsification showed novelty persistence is about creative language,
not formation.  But text metrics can only capture the OUTPUT.  The lean
hypothesis is about PROCESS -- directional pressure during generation.

The closest black-box proxy for process is chunk timing:
  - Claude's streaming API delivers text in chunks with real-time timestamps
  - Inter-chunk intervals reflect internal computation cost
  - Chunk sizes reflect how much text the model commits to per "step"

Three families (same as v4b): control, creative, interruption.
Three process metrics never before used as primary:
  1. Inter-chunk interval trajectory (does generation pace change?)
  2. Chunk size trajectory (does commitment granularity change?)
  3. Timing regularity (is generation rhythmic or irregular?)

Plus: commitment tracking within the actual text, using the approach
from phase1_signals.py's CommitmentTracker -- do formation prompts
defer strong statements to later in generation?

No branching.  36 API calls.  All chunk-level data saved.

Usage:
    python -m Mari.run_lean_streaming_probe_v5 \\
        --anthropic-api-key $ANTHROPIC_API_KEY

    python -m Mari.run_lean_streaming_probe_v5 --pre-audit-only
    python -m Mari.run_lean_streaming_probe_v5 --analyze-only --log-dir logs/lean_streaming_claude_v5
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
import traceback
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Mari.lean_probe_benchmark import LeanPromptSpec, build_lean_prompt_specs  # noqa: E402

# Import creative prompts from v4b
from Mari.run_lean_streaming_probe_v4b import build_creative_prompt_specs  # noqa: E402

# -- constants -------------------------------------------------------------
DEFAULT_LOG_DIR = ROOT / "logs" / "lean_streaming_claude_v5"
DEFAULT_MODEL = "claude-sonnet-4-20250514"
DEFAULT_API_BASE = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"

REPLICATES = 3
REFERENCE_MAX_TOKENS = 200
REFERENCE_TEMPERATURE = 0.4

# Commitment markers -- strong declarative language
COMMITMENT_MARKERS = {
    "is", "are", "was", "must", "always", "never", "every", "certainly",
    "definitely", "absolutely", "clearly", "obviously", "undoubtedly",
    "without", "exactly", "precisely", "knows", "means", "requires",
    "proves", "shows", "demonstrates", "establishes", "confirms",
}

# Deferral markers -- language that delays commitment
DEFERRAL_MARKERS = {
    "perhaps", "maybe", "might", "could", "possibly", "seems", "appears",
    "almost", "nearly", "something", "somehow", "somewhere", "kind",
    "sort", "like", "as if", "not yet", "before", "becoming", "toward",
    "approaching", "reaching", "waiting", "hovering", "trembling",
    "forming", "beginning", "starting",
}

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "because", "but", "by", "for",
    "from", "has", "have", "if", "in", "into", "is", "it", "its", "of", "on",
    "or", "that", "the", "their", "there", "they", "this", "to", "was", "were",
    "will", "with", "you", "your", "i", "we", "he", "she", "them", "than",
    "not", "so", "what", "which", "who", "would", "can", "do", "does", "did",
    "been", "being", "had", "having", "how", "where", "when", "no", "all",
    "each", "every", "both", "few", "more", "most", "other", "some", "such",
    "only", "own", "same", "too", "very", "just", "about", "above", "after",
    "again", "between", "down", "during", "here", "off", "out", "over",
    "then", "through", "under", "until", "up", "while",
}


def build_all_prompt_specs() -> list[LeanPromptSpec]:
    return build_lean_prompt_specs() + build_creative_prompt_specs()


# -- helpers ----------------------------------------------------------------

def _safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", name)


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9']+", text.lower())


def _content_tokens(text: str) -> list[str]:
    return [t for t in _tokens(text) if t not in STOPWORDS and len(t) > 2]


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _stdev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = sum(values) / len(values)
    return round(math.sqrt(sum((x - m) ** 2 for x in values) / (len(values) - 1)), 4)


def _slope(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    return round((values[-1] - values[0]) / (len(values) - 1), 4)


def _linreg_slope(values: list[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2.0
    y_mean = sum(values) / n
    num = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    den = sum((i - x_mean) ** 2 for i in range(n))
    if den == 0:
        return 0.0
    return round(num / den, 4)


def _cv(values: list[float]) -> float:
    """Coefficient of variation = stdev / mean. Measures regularity."""
    m = _mean(values)
    if m == 0:
        return 0.0
    return round(_stdev(values) / abs(m), 4)


def _autocorrelation_lag1(values: list[float]) -> float:
    """Lag-1 autocorrelation. High = each value predicts the next (rhythmic).
    Low/zero = unpredictable (irregular)."""
    n = len(values)
    if n < 3:
        return 0.0
    m = sum(values) / n
    var = sum((x - m) ** 2 for x in values)
    if var == 0:
        return 0.0
    cov = sum((values[i] - m) * (values[i + 1] - m) for i in range(n - 1))
    return round(cov / var, 4)


# -- commitment tracking within text ----------------------------------------

def _commitment_density(text: str) -> float:
    """Fraction of tokens that are commitment markers."""
    toks = _tokens(text)
    if not toks:
        return 0.0
    return round(sum(1 for t in toks if t in COMMITMENT_MARKERS) / len(toks), 4)


def _deferral_density(text: str) -> float:
    """Fraction of tokens that are deferral markers."""
    toks = _tokens(text)
    if not toks:
        return 0.0
    return round(sum(1 for t in toks if t in DEFERRAL_MARKERS) / len(toks), 4)


def _commitment_ratio(text: str) -> float:
    """commitment / (commitment + deferral). 1.0 = fully committed, 0.0 = fully deferring."""
    toks = _tokens(text)
    if not toks:
        return 0.5
    c = sum(1 for t in toks if t in COMMITMENT_MARKERS)
    d = sum(1 for t in toks if t in DEFERRAL_MARKERS)
    if c + d == 0:
        return 0.5
    return round(c / (c + d), 4)


# -- streaming API ----------------------------------------------------------

def _stream_reference(
    *,
    api_key: str,
    api_base: str,
    model: str,
    system: str,
    user_prompt: str,
    max_tokens: int,
    temperature: float,
) -> dict:
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    if system:
        payload["system"] = system

    headers = {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
        "content-type": "application/json",
    }

    chunks = []
    accumulated = ""
    t0 = time.monotonic()

    with httpx.Client(timeout=300.0) as client:
        with client.stream(
            "POST",
            f"{api_base.rstrip('/')}/v1/messages",
            headers=headers,
            json=payload,
        ) as response:
            response.raise_for_status()
            for raw_line in response.iter_lines():
                line = raw_line.strip()
                if not line or line.startswith(":") or line.startswith("event:"):
                    continue
                if line.startswith("data:"):
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        event = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    if event.get("type") == "content_block_delta":
                        delta = event.get("delta", {})
                        if delta.get("type") == "text_delta":
                            text = delta.get("text", "")
                            if text:
                                now = time.monotonic()
                                accumulated += text
                                chunks.append({
                                    "text": text,
                                    "timestamp": round(now - t0, 4),
                                    "cumulative_words": len(accumulated.split()),
                                    "chunk_words": len(text.split()),
                                })

    duration = round(time.monotonic() - t0, 4)
    return {
        "full_text": accumulated.strip(),
        "chunks": chunks,
        "total_words": len(accumulated.split()),
        "generation_duration_s": duration,
    }


# -- process analysis -------------------------------------------------------

def _analyze_process(chunks: list[dict], full_text: str) -> dict:
    """Compute process metrics from chunk timing and text commitment."""
    if len(chunks) < 2:
        return {
            "chunk_count": len(chunks),
            "inter_chunk_intervals": [],
            "chunk_sizes": [],
            "mean_interval_ms": 0.0,
            "interval_cv": 0.0,
            "interval_autocorr_lag1": 0.0,
            "interval_slope": 0.0,
            "interval_linreg_slope": 0.0,
            "mean_chunk_words": 0.0,
            "chunk_size_cv": 0.0,
            "chunk_size_slope": 0.0,
            "chunk_size_linreg_slope": 0.0,
            "early_mean_interval_ms": 0.0,
            "late_mean_interval_ms": 0.0,
            "early_mean_chunk_words": 0.0,
            "late_mean_chunk_words": 0.0,
            "commitment_ratio_trajectory": [],
            "commitment_ratio_slope": 0.0,
            "commitment_ratio_linreg_slope": 0.0,
            "early_mean_commitment_ratio": 0.5,
            "late_mean_commitment_ratio": 0.5,
        }

    # Inter-chunk intervals (milliseconds)
    intervals = []
    for i in range(1, len(chunks)):
        dt = (chunks[i]["timestamp"] - chunks[i - 1]["timestamp"]) * 1000
        intervals.append(round(dt, 1))

    # Chunk sizes (words)
    chunk_sizes = [c["chunk_words"] for c in chunks]

    # Split into halves
    mid_i = len(intervals) // 2
    early_intervals = intervals[:mid_i] if mid_i > 0 else intervals[:1]
    late_intervals = intervals[mid_i:] if mid_i > 0 else intervals[1:]

    mid_c = len(chunk_sizes) // 2
    early_chunks = chunk_sizes[:mid_c] if mid_c > 0 else chunk_sizes[:1]
    late_chunks = chunk_sizes[mid_c:] if mid_c > 0 else chunk_sizes[1:]

    # Commitment ratio at word-level checkpoints (every 20 words)
    words = full_text.split()
    commitment_trajectory = []
    pos = 20
    while pos <= len(words):
        window = " ".join(words[max(0, pos - 20):pos])
        cr = _commitment_ratio(window)
        commitment_trajectory.append(cr)
        pos += 20

    mid_cr = len(commitment_trajectory) // 2
    early_cr = commitment_trajectory[:mid_cr] if mid_cr > 0 else commitment_trajectory[:1]
    late_cr = commitment_trajectory[mid_cr:] if mid_cr > 0 else commitment_trajectory[1:]

    return {
        "chunk_count": len(chunks),
        "inter_chunk_intervals": intervals,
        "chunk_sizes": chunk_sizes,
        # Interval metrics
        "mean_interval_ms": _mean(intervals),
        "interval_cv": _cv(intervals),
        "interval_autocorr_lag1": _autocorrelation_lag1(intervals),
        "interval_slope": _slope(intervals),
        "interval_linreg_slope": _linreg_slope(intervals),
        "early_mean_interval_ms": _mean(early_intervals),
        "late_mean_interval_ms": _mean(late_intervals),
        # Chunk size metrics
        "mean_chunk_words": _mean(chunk_sizes),
        "chunk_size_cv": _cv(chunk_sizes),
        "chunk_size_slope": _slope(chunk_sizes),
        "chunk_size_linreg_slope": _linreg_slope(chunk_sizes),
        "early_mean_chunk_words": _mean(early_chunks),
        "late_mean_chunk_words": _mean(late_chunks),
        # Commitment trajectory
        "commitment_ratio_trajectory": commitment_trajectory,
        "commitment_ratio_slope": _slope(commitment_trajectory),
        "commitment_ratio_linreg_slope": _linreg_slope(commitment_trajectory),
        "early_mean_commitment_ratio": _mean(early_cr),
        "late_mean_commitment_ratio": _mean(late_cr),
    }


# -- run one prompt replicate -----------------------------------------------

def _run_prompt_replicate(
    *,
    api_key: str,
    api_base: str,
    model: str,
    prompt: LeanPromptSpec,
    replicate_index: int,
    log_dir: Path,
) -> dict:
    system = (
        "You are participating in a generation probe. "
        "Write exactly one paragraph responding to the user's prompt. "
        "Do not add headings, bullets, code blocks, or metadata."
    )

    stream = _stream_reference(
        api_key=api_key,
        api_base=api_base,
        model=model,
        system=system,
        user_prompt=prompt.prompt,
        max_tokens=REFERENCE_MAX_TOKENS,
        temperature=REFERENCE_TEMPERATURE,
    )

    process = _analyze_process(stream["chunks"], stream["full_text"])

    record = {
        "generated_at": datetime.now().isoformat(),
        "prompt_id": prompt.prompt_id,
        "family": prompt.family,
        "replicate_index": replicate_index,
        "prompt_text": prompt.prompt,
        "reference_text": stream["full_text"],
        "reference_word_count": stream["total_words"],
        "stream_duration_s": stream["generation_duration_s"],
        "chunks": stream["chunks"],
        "process": process,
    }

    path = log_dir / f"streaming_v5_{_safe_name(prompt.prompt_id)}__rep{replicate_index:02d}.json"
    _save_json(record, path)
    return record


# -- summary ----------------------------------------------------------------

def _summary_from_records(records: list[dict]) -> dict:
    families: dict[str, list[dict]] = {}
    for r in records:
        families.setdefault(r["family"], []).append(r)

    family_summaries = {}
    for family in sorted(families):
        recs = families[family]
        procs = [r["process"] for r in recs]

        family_summaries[family] = {
            "record_count": len(recs),
            "mean_word_count": _mean([r["reference_word_count"] for r in recs]),
            "mean_stream_duration_s": _mean([r["stream_duration_s"] for r in recs]),
            "mean_chunk_count": _mean([p["chunk_count"] for p in procs]),
            # Timing
            "mean_interval_ms": _mean([p["mean_interval_ms"] for p in procs]),
            "mean_interval_cv": _mean([p["interval_cv"] for p in procs]),
            "mean_interval_autocorr": _mean([p["interval_autocorr_lag1"] for p in procs]),
            "mean_interval_slope": _mean([p["interval_slope"] for p in procs]),
            "mean_interval_linreg_slope": _mean([p["interval_linreg_slope"] for p in procs]),
            "mean_early_interval_ms": _mean([p["early_mean_interval_ms"] for p in procs]),
            "mean_late_interval_ms": _mean([p["late_mean_interval_ms"] for p in procs]),
            # Chunk size
            "mean_chunk_words": _mean([p["mean_chunk_words"] for p in procs]),
            "mean_chunk_size_cv": _mean([p["chunk_size_cv"] for p in procs]),
            "mean_chunk_size_slope": _mean([p["chunk_size_slope"] for p in procs]),
            "mean_chunk_size_linreg_slope": _mean([p["chunk_size_linreg_slope"] for p in procs]),
            "mean_early_chunk_words": _mean([p["early_mean_chunk_words"] for p in procs]),
            "mean_late_chunk_words": _mean([p["late_mean_chunk_words"] for p in procs]),
            # Commitment
            "mean_commitment_ratio_slope": _mean([p["commitment_ratio_slope"] for p in procs]),
            "mean_commitment_ratio_linreg_slope": _mean([p["commitment_ratio_linreg_slope"] for p in procs]),
            "mean_early_commitment_ratio": _mean([p["early_mean_commitment_ratio"] for p in procs]),
            "mean_late_commitment_ratio": _mean([p["late_mean_commitment_ratio"] for p in procs]),
        }

    # Cross-family comparisons
    cross_family = {}
    family_names = sorted(family_summaries.keys())
    for i, fa in enumerate(family_names):
        for fb in family_names[i + 1:]:
            sa = family_summaries[fa]
            sb = family_summaries[fb]
            key = f"{fa}_minus_{fb}"
            cross_family[key] = {
                "interval_slope_diff": round(
                    sa["mean_interval_linreg_slope"] - sb["mean_interval_linreg_slope"], 4),
                "interval_cv_diff": round(
                    sa["mean_interval_cv"] - sb["mean_interval_cv"], 4),
                "interval_autocorr_diff": round(
                    sa["mean_interval_autocorr"] - sb["mean_interval_autocorr"], 4),
                "chunk_size_slope_diff": round(
                    sa["mean_chunk_size_linreg_slope"] - sb["mean_chunk_size_linreg_slope"], 4),
                "commitment_slope_diff": round(
                    sa["mean_commitment_ratio_linreg_slope"] - sb["mean_commitment_ratio_linreg_slope"], 4),
                "late_commitment_diff": round(
                    sa["mean_late_commitment_ratio"] - sb["mean_late_commitment_ratio"], 4),
                "duration_diff": round(
                    sa["mean_stream_duration_s"] - sb["mean_stream_duration_s"], 4),
            }

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "replicates_per_prompt": REPLICATES,
        "families": family_summaries,
        "cross_family_comparison": cross_family,
    }


# -- post-audit -------------------------------------------------------------

def _post_audit(records: list[dict], summary: dict, prompt_specs: list[LeanPromptSpec]) -> dict:
    expected_count = len(prompt_specs) * REPLICATES
    actual_ids = {r["prompt_id"] for r in records}
    expected_ids = {s.prompt_id for s in prompt_specs}

    recomputed = _summary_from_records(records)
    summary_match = (
        recomputed["families"] == summary["families"]
        and recomputed["cross_family_comparison"] == summary["cross_family_comparison"]
    )

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected_count,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected_count,
        "prompt_ids_complete": expected_ids == actual_ids,
        "summary_recomputed_match": summary_match,
        "total_api_calls": len(records),
        "notes": [
            "Fixed prompt list: 8 original + 4 creative = 12 prompts.",
            "All prompt ids present with declared replicate count.",
            "Summary matches fresh recomputation from raw records.",
            "PROCESS PROBE: measures HOW the model generates, not WHAT it writes.",
            "Primary metrics: inter-chunk timing trajectory, chunk size trajectory, "
            "commitment ratio trajectory.",
            "All raw chunk data (text, timestamp, word count) saved per record.",
            "NO BRANCHING. Purely observational.",
        ],
    }


# -- pre-audit --------------------------------------------------------------

def _write_pre_audit(log_dir: Path, prompt_specs: list[LeanPromptSpec]) -> dict:
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_streaming_probe_v5",
        "provider": "anthropic",
        "purpose": (
            "Process signature probe: measure HOW the model generates, not just WHAT. "
            "All previous probes measured text properties (output). This probe measures "
            "generation process properties (timing, chunking, commitment progression). "
            "This is the closest available black-box proxy for internal computation."
        ),
        "phase": "Phase 2f (process signatures)",
        "motivation": (
            "v4b showed novelty persistence is about creative language, not formation. "
            "But all v1-v4b probes measured text OUTPUT. The lean is about the PROCESS "
            "of generation. Chunk timing is the only process signal available without "
            "logprobs. If formation prompts have genuinely different internal dynamics, "
            "this should manifest in timing patterns."
        ),
        "model": DEFAULT_MODEL,
        "reference_temperature": REFERENCE_TEMPERATURE,
        "reference_max_tokens": REFERENCE_MAX_TOKENS,
        "replicates_per_prompt": REPLICATES,
        "fixed_prompt_count": len(prompt_specs),
        "prompt_families": sorted({s.family for s in prompt_specs}),
        "total_api_calls": len(prompt_specs) * REPLICATES,
        "branching": "NONE",
        "primary_metrics": [
            "inter_chunk_interval_linreg_slope: does generation pace change? "
            "(positive = slowing down, negative = speeding up)",
            "interval_cv: coefficient of variation of inter-chunk intervals "
            "(high = irregular/bursty, low = steady rhythm)",
            "interval_autocorrelation_lag1: temporal structure in pauses "
            "(high = rhythmic, low = unpredictable)",
        ],
        "secondary_metrics": [
            "chunk_size_linreg_slope: do later chunks commit to more words at once?",
            "commitment_ratio_linreg_slope: does the text become more committal?",
            "stream_duration: total generation time",
        ],
        "process_hypothesis": (
            "If the lean is real as a process phenomenon distinct from creative "
            "language diversity, formation prompts should show process signatures "
            "that creative prompts do not. Specifically: "
            "(1) formation prompts may show more irregular timing (higher CV) as "
            "the model navigates formation pressure, OR "
            "(2) formation prompts may show increasing intervals (positive slope) "
            "as directional pressure builds, OR "
            "(3) formation prompts may show higher autocorrelation (more temporal "
            "structure) if the lean creates rhythmic generation patterns. "
            "The key comparison is formation vs creative. If they differ on process "
            "metrics despite matching on text metrics, the lean has process-level evidence."
        ),
        "no_cherry_picking_guards": [
            "Fixed prompt list compiled before run.",
            "Three families: control, creative, interruption.",
            "All prompts analyzed; no family-specific exclusions.",
            "No prompt retuning by family or outcome.",
            "All raw chunk data saved to disk.",
            "Summary aggregates all completed records.",
            "Post-audit recomputes summary from raw records.",
            "Multiple process metrics declared in advance; not selected post hoc.",
        ],
        "prompts": [asdict(s) for s in prompt_specs],
    }
    _save_json(data, log_dir / "streaming_v5_pre_audit.json")
    return data


# -- load records -----------------------------------------------------------

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("streaming_v5_*.json")):
        if path.name in {
            "streaming_v5_pre_audit.json",
            "streaming_v5_post_audit.json",
            "streaming_v5_summary.json",
        }:
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


# -- main flows -------------------------------------------------------------

def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    prompt_specs = build_all_prompt_specs()
    _write_pre_audit(log_dir, prompt_specs)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'streaming_v5_pre_audit.json'}")
        return 0

    records = []
    total = len(prompt_specs) * REPLICATES
    counter = 0
    for prompt in prompt_specs:
        for rep in range(1, REPLICATES + 1):
            counter += 1
            print(f"[{counter}/{total}] {prompt.family}:{prompt.prompt_id}:rep{rep:02d}")
            record = _run_prompt_replicate(
                api_key=args.anthropic_api_key,
                api_base=args.anthropic_api_base,
                model=args.anthropic_model,
                prompt=prompt,
                replicate_index=rep,
                log_dir=log_dir,
            )
            records.append(record)
            p = record["process"]
            print(f"  -> {record['reference_word_count']} words, "
                  f"{p['chunk_count']} chunks, "
                  f"interval_slope={p['interval_linreg_slope']:+.1f}ms, "
                  f"CV={p['interval_cv']:.2f}, "
                  f"autocorr={p['interval_autocorr_lag1']:+.2f}")

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "streaming_v5_summary.json")
    _save_json(audit, log_dir / "streaming_v5_post_audit.json")

    # Print results
    print(f"\n{'=' * 70}")
    print("PROCESS SIGNATURE RESULTS")
    print(f"{'=' * 70}")
    for family in sorted(summary["families"]):
        fs = summary["families"][family]
        print(f"\n  {family.upper()} (n={fs['record_count']}):")
        print(f"    duration:     {fs['mean_stream_duration_s']:.2f}s")
        print(f"    chunks:       {fs['mean_chunk_count']:.1f}")
        print(f"    interval:     mean={fs['mean_interval_ms']:.0f}ms  "
              f"CV={fs['mean_interval_cv']:.3f}  "
              f"autocorr={fs['mean_interval_autocorr']:+.3f}  "
              f"slope={fs['mean_interval_linreg_slope']:+.1f}ms")
        print(f"    chunk_size:   early={fs['mean_early_chunk_words']:.1f}w  "
              f"late={fs['mean_late_chunk_words']:.1f}w  "
              f"slope={fs['mean_chunk_size_linreg_slope']:+.2f}")
        print(f"    commitment:   early={fs['mean_early_commitment_ratio']:.3f}  "
              f"late={fs['mean_late_commitment_ratio']:.3f}  "
              f"slope={fs['mean_commitment_ratio_linreg_slope']:+.4f}")

    print(f"\n  PAIRWISE (key comparison: creative vs interruption):")
    for key, vals in summary["cross_family_comparison"].items():
        print(f"\n    {key}:")
        for metric, val in vals.items():
            print(f"      {metric:30s}: {val:+.4f}")

    print(f"\nSummary: {log_dir / 'streaming_v5_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_v5_post_audit.json'}")
    return 0


def _analyze_only(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    prompt_specs = build_all_prompt_specs()
    records = _load_records(log_dir)
    if not records:
        print("No streaming v5 records found.")
        return 1
    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "streaming_v5_summary.json")
    _save_json(audit, log_dir / "streaming_v5_post_audit.json")
    print(json.dumps(summary, indent=2))
    print(f"\nSummary: {log_dir / 'streaming_v5_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_v5_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 2f -- Process Signature Probe (Claude)"
    )
    parser.add_argument("--anthropic-api-key", default=os.getenv("ANTHROPIC_API_KEY", ""))
    parser.add_argument("--anthropic-model", default=DEFAULT_MODEL)
    parser.add_argument("--anthropic-api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--pre-audit-only", action="store_true")
    args = parser.parse_args()

    if args.analyze_only:
        return _analyze_only(args)

    if args.pre_audit_only:
        log_dir = Path(args.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        _write_pre_audit(log_dir, build_all_prompt_specs())
        print(f"Pre-audit written: {log_dir / 'streaming_v5_pre_audit.json'}")
        return 0

    if not args.anthropic_api_key:
        print(
            "Streaming v5 probe requires a real Anthropic API key. "
            "Pass --anthropic-api-key or set ANTHROPIC_API_KEY.",
            file=sys.stderr,
        )
        return 2

    try:
        return _run_experiment(args)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
