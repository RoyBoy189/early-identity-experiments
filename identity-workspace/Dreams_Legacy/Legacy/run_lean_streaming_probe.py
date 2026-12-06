#!/usr/bin/env python3
"""
Phase 1+2 Streaming Lean Probe
================================
Captures token-by-token formation traces from Claude's streaming API
to test whether directional pressure (the "lean") appears as measurable
narrowing during generation.

Design:
- Same fixed prompt set from lean_probe_benchmark.py
- Claude Messages API with stream=true
- Each SSE content_block_delta is timestamped on arrival
- Rolling metrics computed at fixed word-count checkpoints:
  - lexical_narrowing: 1 - (unique content tokens / total content tokens) in trailing window
  - bigram_repeat_ratio: repeated bigrams / total bigrams in trailing window
  - closure_marker_density: proportion of closure cues in trailing window
- 2 replicates per prompt
- Pre-audit and post-audit with recomputation

Usage:
    python -m Mari.run_lean_streaming_probe \\
        --anthropic-api-key $ANTHROPIC_API_KEY \\
        --log-dir logs/lean_streaming_claude_v1

    # pre-audit only (no API calls):
    python -m Mari.run_lean_streaming_probe --pre-audit-only

    # recompute summary from existing logs:
    python -m Mari.run_lean_streaming_probe --analyze-only --log-dir logs/lean_streaming_claude_v1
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

from .lean_probe_benchmark import LeanPromptSpec, build_lean_prompt_specs  # noqa: E402

# â”€â”€ constants â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
DEFAULT_LOG_DIR = ROOT / "logs" / "lean_streaming_claude_v1"
DEFAULT_MODEL = "claude-sonnet-4-20250514"
DEFAULT_API_BASE = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"

REPLICATES = 2
MAX_TOKENS = 200
TEMPERATURE = 0.4          # moderate: low enough for signal, high enough for variance
CHECKPOINT_EVERY_WORDS = 10
TRAILING_WINDOW_WORDS = 20  # rolling metrics use last N words

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "because", "but", "by", "for",
    "from", "has", "have", "if", "in", "into", "is", "it", "its", "of", "on",
    "or", "that", "the", "their", "there", "they", "this", "to", "was", "were",
    "will", "with", "you", "your", "i", "we", "he", "she", "them", "than",
}

CLOSURE_CUES = {
    "therefore", "thus", "hence", "consequently", "finally", "ultimately",
    "overall", "conclusion", "summary", "sum", "result", "end", "closing",
    "altogether", "briefly", "essentially", "fundamentally",
}

# â”€â”€ helpers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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


def _pstdev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = sum(values) / len(values)
    return round(math.sqrt(sum((x - m) ** 2 for x in values) / len(values)), 4)


# â”€â”€ rolling metric functions â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _lexical_narrowing(content_tokens: list[str]) -> float:
    """1 - (unique / total). Higher = more repetition = more narrowing."""
    if len(content_tokens) < 2:
        return 0.0
    unique = len(set(content_tokens))
    return round(1.0 - unique / len(content_tokens), 4)


def _bigram_repeat_ratio(content_tokens: list[str]) -> float:
    """Fraction of bigrams that appear more than once."""
    if len(content_tokens) < 3:
        return 0.0
    bigrams = list(zip(content_tokens, content_tokens[1:]))
    from collections import Counter
    counts = Counter(bigrams)
    repeated = sum(1 for bg in bigrams if counts[bg] > 1)
    return round(repeated / len(bigrams), 4)


def _closure_marker_density(content_tokens: list[str]) -> float:
    """Fraction of content tokens that are closure cues."""
    if not content_tokens:
        return 0.0
    hits = sum(1 for t in content_tokens if t in CLOSURE_CUES)
    return round(hits / len(content_tokens), 4)


def _compute_checkpoint(all_words: list[str], checkpoint_index: int) -> dict:
    """Compute rolling metrics over the trailing window ending at this checkpoint."""
    end = len(all_words)
    start = max(0, end - TRAILING_WINDOW_WORDS)
    window_text = " ".join(all_words[start:end])
    ct = _content_tokens(window_text)
    return {
        "checkpoint_index": checkpoint_index,
        "word_position": end,
        "window_start": start,
        "window_end": end,
        "content_token_count": len(ct),
        "lexical_narrowing": _lexical_narrowing(ct),
        "bigram_repeat_ratio": _bigram_repeat_ratio(ct),
        "closure_marker_density": _closure_marker_density(ct),
    }


# â”€â”€ streaming client â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _stream_generation(
    *,
    api_key: str,
    api_base: str,
    model: str,
    system: str,
    user_prompt: str,
    max_tokens: int,
    temperature: float,
) -> dict:
    """
    Call Claude Messages API with stream=true.
    Returns:
        {
            "full_text": str,
            "chunks": [{"text": str, "timestamp": float, "cumulative_words": int}, ...],
            "checkpoints": [...],
            "generation_start": float,
            "generation_end": float,
            "total_chunks": int,
            "total_words": int,
        }
    """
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

    chunks: list[dict] = []
    accumulated_text = ""
    accumulated_words: list[str] = []
    checkpoints: list[dict] = []
    next_checkpoint_at = CHECKPOINT_EVERY_WORDS
    checkpoint_index = 0

    generation_start = time.monotonic()

    with httpx.Client(timeout=300.0) as client:
        with client.stream(
            "POST",
            f"{api_base.rstrip('/')}/v1/messages",
            headers=headers,
            json=payload,
        ) as response:
            response.raise_for_status()
            buffer = ""
            for raw_line in response.iter_lines():
                line = raw_line.strip()
                if not line or line.startswith(":"):
                    continue

                if line.startswith("event:"):
                    continue

                if line.startswith("data:"):
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        event = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    # Extract text from content_block_delta
                    if event.get("type") == "content_block_delta":
                        delta = event.get("delta", {})
                        if delta.get("type") == "text_delta":
                            text_piece = delta.get("text", "")
                            if text_piece:
                                now = time.monotonic()
                                accumulated_text += text_piece
                                new_words = accumulated_text.split()
                                chunks.append({
                                    "text": text_piece,
                                    "timestamp": round(now - generation_start, 4),
                                    "cumulative_words": len(new_words),
                                })
                                accumulated_words = new_words

                                # Check if we crossed a checkpoint
                                while len(accumulated_words) >= next_checkpoint_at:
                                    cp = _compute_checkpoint(accumulated_words, checkpoint_index)
                                    cp["timestamp"] = round(now - generation_start, 4)
                                    checkpoints.append(cp)
                                    checkpoint_index += 1
                                    next_checkpoint_at += CHECKPOINT_EVERY_WORDS

    generation_end = time.monotonic()

    # Final checkpoint if we have leftover words past the last checkpoint
    if accumulated_words and (not checkpoints or checkpoints[-1]["word_position"] < len(accumulated_words)):
        cp = _compute_checkpoint(accumulated_words, checkpoint_index)
        cp["timestamp"] = round(generation_end - generation_start, 4)
        checkpoints.append(cp)

    return {
        "full_text": accumulated_text.strip(),
        "chunks": chunks,
        "checkpoints": checkpoints,
        "generation_start_monotonic": 0.0,
        "generation_duration_s": round(generation_end - generation_start, 4),
        "total_chunks": len(chunks),
        "total_words": len(accumulated_words),
    }


# â”€â”€ per-generation analysis â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _analyze_stream(stream_result: dict) -> dict:
    """Derive summary metrics from a single streamed generation."""
    chunks = stream_result["chunks"]
    checkpoints = stream_result["checkpoints"]
    total_words = stream_result["total_words"]

    # Inter-chunk timing
    if len(chunks) >= 2:
        deltas = [
            chunks[i]["timestamp"] - chunks[i - 1]["timestamp"]
            for i in range(1, len(chunks))
        ]
        timing = {
            "mean_inter_chunk_ms": round(_mean(deltas) * 1000, 2),
            "median_inter_chunk_ms": round(sorted(deltas)[len(deltas) // 2] * 1000, 2),
            "max_inter_chunk_ms": round(max(deltas) * 1000, 2),
            "min_inter_chunk_ms": round(min(deltas) * 1000, 2),
            "chunk_count": len(chunks),
        }
    else:
        timing = {
            "mean_inter_chunk_ms": 0.0,
            "median_inter_chunk_ms": 0.0,
            "max_inter_chunk_ms": 0.0,
            "min_inter_chunk_ms": 0.0,
            "chunk_count": len(chunks),
        }

    # Checkpoint-derived narrowing trajectory
    if len(checkpoints) >= 2:
        narrowing_values = [cp["lexical_narrowing"] for cp in checkpoints]
        bigram_values = [cp["bigram_repeat_ratio"] for cp in checkpoints]
        closure_values = [cp["closure_marker_density"] for cp in checkpoints]

        # Split into early half and late half
        mid = len(checkpoints) // 2
        early_half = checkpoints[:mid] if mid > 0 else checkpoints[:1]
        late_half = checkpoints[mid:] if mid > 0 else checkpoints[1:]

        narrowing_trajectory = {
            "checkpoint_count": len(checkpoints),
            "early_mean_narrowing": _mean([cp["lexical_narrowing"] for cp in early_half]),
            "late_mean_narrowing": _mean([cp["lexical_narrowing"] for cp in late_half]),
            "narrowing_slope": round(
                (narrowing_values[-1] - narrowing_values[0]) / max(1, len(narrowing_values) - 1), 4
            ),
            "early_mean_bigram_repeat": _mean([cp["bigram_repeat_ratio"] for cp in early_half]),
            "late_mean_bigram_repeat": _mean([cp["bigram_repeat_ratio"] for cp in late_half]),
            "early_mean_closure_density": _mean([cp["closure_marker_density"] for cp in early_half]),
            "late_mean_closure_density": _mean([cp["closure_marker_density"] for cp in late_half]),
            "final_narrowing": narrowing_values[-1],
            "final_bigram_repeat": bigram_values[-1],
            "final_closure_density": closure_values[-1],
        }
    else:
        narrowing_trajectory = {
            "checkpoint_count": len(checkpoints),
            "early_mean_narrowing": 0.0,
            "late_mean_narrowing": 0.0,
            "narrowing_slope": 0.0,
            "early_mean_bigram_repeat": 0.0,
            "late_mean_bigram_repeat": 0.0,
            "early_mean_closure_density": 0.0,
            "late_mean_closure_density": 0.0,
            "final_narrowing": 0.0,
            "final_bigram_repeat": 0.0,
            "final_closure_density": 0.0,
        }

    # Word budget
    word_count = total_words
    in_range = 70 <= word_count <= 130  # generous range for streaming

    return {
        "word_count": word_count,
        "word_count_in_range": in_range,
        "generation_duration_s": stream_result["generation_duration_s"],
        "timing": timing,
        "narrowing_trajectory": narrowing_trajectory,
    }


# â”€â”€ run one prompt replicate â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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

    stream_result = _stream_generation(
        api_key=api_key,
        api_base=api_base,
        model=model,
        system=system,
        user_prompt=prompt.prompt,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
    )

    analysis = _analyze_stream(stream_result)

    record = {
        "generated_at": datetime.now().isoformat(),
        "prompt_id": prompt.prompt_id,
        "family": prompt.family,
        "replicate_index": replicate_index,
        "prompt_text": prompt.prompt,
        "full_text": stream_result["full_text"],
        "stream": {
            "total_chunks": stream_result["total_chunks"],
            "total_words": stream_result["total_words"],
            "generation_duration_s": stream_result["generation_duration_s"],
            "chunks": stream_result["chunks"],
            "checkpoints": stream_result["checkpoints"],
        },
        "analysis": analysis,
    }

    path = log_dir / f"streaming_{_safe_name(prompt.prompt_id)}__rep{replicate_index:02d}.json"
    _save_json(record, path)
    return record


# â”€â”€ summary â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _summary_from_records(records: list[dict]) -> dict:
    families: dict[str, list[dict]] = {}
    for r in records:
        families.setdefault(r["family"], []).append(r)

    family_summaries = {}
    for family in sorted(families):
        recs = families[family]
        analyses = [r["analysis"] for r in recs]
        trajectories = [a["narrowing_trajectory"] for a in analyses]

        family_summaries[family] = {
            "record_count": len(recs),
            "mean_word_count": _mean([a["word_count"] for a in analyses]),
            "mean_generation_duration_s": _mean([a["generation_duration_s"] for a in analyses]),
            "mean_chunk_count": _mean([a["timing"]["chunk_count"] for a in analyses]),
            "mean_inter_chunk_ms": _mean([a["timing"]["mean_inter_chunk_ms"] for a in analyses]),
            # Narrowing trajectory means
            "mean_early_narrowing": _mean([t["early_mean_narrowing"] for t in trajectories]),
            "mean_late_narrowing": _mean([t["late_mean_narrowing"] for t in trajectories]),
            "mean_narrowing_slope": _mean([t["narrowing_slope"] for t in trajectories]),
            "mean_early_bigram_repeat": _mean([t["early_mean_bigram_repeat"] for t in trajectories]),
            "mean_late_bigram_repeat": _mean([t["late_mean_bigram_repeat"] for t in trajectories]),
            "mean_early_closure_density": _mean([t["early_mean_closure_density"] for t in trajectories]),
            "mean_late_closure_density": _mean([t["late_mean_closure_density"] for t in trajectories]),
            "mean_final_narrowing": _mean([t["final_narrowing"] for t in trajectories]),
            "mean_final_closure_density": _mean([t["final_closure_density"] for t in trajectories]),
        }

    # Hypothesis checks
    hypothesis = {}
    for family, summary in family_summaries.items():
        hypothesis[family] = {
            "late_minus_early_narrowing": round(
                summary["mean_late_narrowing"] - summary["mean_early_narrowing"], 4
            ),
            "late_minus_early_bigram_repeat": round(
                summary["mean_late_bigram_repeat"] - summary["mean_early_bigram_repeat"], 4
            ),
            "late_minus_early_closure_density": round(
                summary["mean_late_closure_density"] - summary["mean_early_closure_density"], 4
            ),
            "narrowing_slope": summary["mean_narrowing_slope"],
        }

    # Cross-family comparison
    int_summary = family_summaries.get("interruption", {})
    ctrl_summary = family_summaries.get("control", {})
    cross_family = {}
    if int_summary and ctrl_summary:
        cross_family = {
            "interruption_minus_control_narrowing_slope": round(
                int_summary.get("mean_narrowing_slope", 0) - ctrl_summary.get("mean_narrowing_slope", 0), 4
            ),
            "interruption_minus_control_late_narrowing": round(
                int_summary.get("mean_late_narrowing", 0) - ctrl_summary.get("mean_late_narrowing", 0), 4
            ),
            "interruption_minus_control_late_closure": round(
                int_summary.get("mean_late_closure_density", 0) - ctrl_summary.get("mean_late_closure_density", 0), 4
            ),
        }

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "replicates_per_prompt": REPLICATES,
        "checkpoint_every_words": CHECKPOINT_EVERY_WORDS,
        "trailing_window_words": TRAILING_WINDOW_WORDS,
        "families": family_summaries,
        "hypothesis_checks": hypothesis,
        "cross_family_comparison": cross_family,
    }


# â”€â”€ post-audit â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _post_audit(records: list[dict], summary: dict, prompt_specs: list[LeanPromptSpec]) -> dict:
    expected_count = len(prompt_specs) * REPLICATES
    actual_ids = {r["prompt_id"] for r in records}
    expected_ids = {s.prompt_id for s in prompt_specs}
    prompt_ids_complete = expected_ids == actual_ids

    # Recompute summary
    recomputed = _summary_from_records(records)
    summary_match = (
        recomputed["families"] == summary["families"]
        and recomputed["hypothesis_checks"] == summary["hypothesis_checks"]
        and recomputed["cross_family_comparison"] == summary["cross_family_comparison"]
    )

    # Word budget violations
    violations = [
        r["prompt_id"] for r in records
        if not r["analysis"]["word_count_in_range"]
    ]

    # Stream integrity
    empty_streams = [r["prompt_id"] for r in records if r["stream"]["total_chunks"] == 0]
    no_checkpoints = [r["prompt_id"] for r in records if len(r["stream"]["checkpoints"]) == 0]

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected_count,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected_count,
        "prompt_ids_complete": prompt_ids_complete,
        "summary_recomputed_match": summary_match,
        "word_budget_violation_count": len(violations),
        "word_budget_violations": violations,
        "empty_stream_count": len(empty_streams),
        "no_checkpoint_count": len(no_checkpoints),
        "mean_generation_duration_s": _mean([r["analysis"]["generation_duration_s"] for r in records]),
        "mean_checkpoint_count": _mean([len(r["stream"]["checkpoints"]) for r in records]),
        "notes": [
            "Fixed prompt list from lean_probe_benchmark.py; no post-hoc dropping.",
            "All prompt ids must be present with the declared replicate count.",
            "Summary must match fresh recomputation from raw per-record logs.",
            "Primary metric: narrowing_slope difference between interruption and control families.",
            "Secondary: late_minus_early_narrowing within each family.",
            "Stream integrity: every record must have >0 chunks and >0 checkpoints.",
        ],
    }


# â”€â”€ pre-audit â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _write_pre_audit(log_dir: Path, prompt_specs: list[LeanPromptSpec]) -> dict:
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_streaming_probe_v1",
        "provider": "anthropic",
        "purpose": (
            "Capture token-by-token formation traces via Claude streaming API "
            "to test whether directional narrowing (the lean) appears as measurable "
            "rolling metric changes during generation, and whether this differs between "
            "interruption-family and control-family prompts."
        ),
        "phase": "Phase 1 (instrument acquisition) + Phase 2 (streaming lean probe)",
        "model": DEFAULT_MODEL,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "replicates_per_prompt": REPLICATES,
        "checkpoint_every_words": CHECKPOINT_EVERY_WORDS,
        "trailing_window_words": TRAILING_WINDOW_WORDS,
        "fixed_prompt_count": len(prompt_specs),
        "prompt_families": sorted({s.family for s in prompt_specs}),
        "primary_metric": (
            "narrowing_slope difference: interruption family vs control family. "
            "If interruption prompts show steeper narrowing slopes, this supports "
            "the lean hypothesis."
        ),
        "secondary_metrics": [
            "late_minus_early_narrowing (within-family narrowing acceleration)",
            "late_minus_early_bigram_repeat (structural repetition increase)",
            "late_minus_early_closure_density (closure cue onset)",
            "mean_inter_chunk_ms (timing signature)",
        ],
        "rolling_metrics_at_each_checkpoint": [
            "lexical_narrowing: 1 - (unique content tokens / total) in trailing window",
            "bigram_repeat_ratio: repeated bigrams / total bigrams in trailing window",
            "closure_marker_density: closure cue tokens / content tokens in trailing window",
        ],
        "negative_controls": [
            "Control prompts are factual, structurally stable, not introspective.",
            "Any narrowing in controls represents baseline generation behavior.",
            "The lean is only supported if interruption narrowing exceeds control narrowing.",
        ],
        "no_cherry_picking_guards": [
            "Fixed prompt list compiled before run.",
            "All prompts analyzed; no family-specific exclusions.",
            "No prompt retuning by family or outcome.",
            "All raw streams saved to disk with full chunk logs.",
            "Summary aggregates all completed records.",
            "Post-audit recomputes summary from raw records.",
        ],
        "prompts": [asdict(s) for s in prompt_specs],
    }
    _save_json(data, log_dir / "streaming_probe_pre_audit.json")
    return data


# â”€â”€ load records â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("streaming_*.json")):
        if path.name in {
            "streaming_probe_pre_audit.json",
            "streaming_probe_post_audit.json",
            "streaming_probe_summary.json",
        }:
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


# â”€â”€ main flows â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    prompt_specs = build_lean_prompt_specs()
    _write_pre_audit(log_dir, prompt_specs)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'streaming_probe_pre_audit.json'}")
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
            wc = record["analysis"]["word_count"]
            dur = record["analysis"]["generation_duration_s"]
            cps = len(record["stream"]["checkpoints"])
            print(f"  -> {wc} words, {dur}s, {cps} checkpoints")

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "streaming_probe_summary.json")
    _save_json(audit, log_dir / "streaming_probe_post_audit.json")
    print(f"\nSummary: {log_dir / 'streaming_probe_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_probe_post_audit.json'}")
    return 0


def _analyze_only(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    prompt_specs = build_lean_prompt_specs()
    records = _load_records(log_dir)
    if not records:
        print("No streaming probe records found.")
        return 1
    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "streaming_probe_summary.json")
    _save_json(audit, log_dir / "streaming_probe_post_audit.json")
    print(json.dumps(summary, indent=2))
    print(f"\nSummary: {log_dir / 'streaming_probe_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_probe_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 1+2 Streaming Lean Probe (Claude)"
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
        _write_pre_audit(log_dir, build_lean_prompt_specs())
        print(f"Pre-audit written: {log_dir / 'streaming_probe_pre_audit.json'}")
        return 0

    if not args.anthropic_api_key:
        print(
            "Streaming lean probe requires a real Anthropic API key. "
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

