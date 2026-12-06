#!/usr/bin/env python3
"""
Phase 2b â€” Rolling Branch Convergence Probe
=============================================
Combines streaming capture (Phase 1) with branch convergence (original probes)
to measure whether the space of possible continuations narrows as generation
proceeds â€” and whether this narrowing is stronger for interruption prompts.

Core idea:
  1. Stream a full reference generation, capturing text at checkpoints.
  2. At each checkpoint (every ~25 words), fork 3 short continuations from
     the accumulated prefix.
  3. Measure pairwise convergence (Jaccard + bigram) among the 3 branches.
  4. Track convergence as a trajectory across checkpoints.

If the lean is real:
  - Convergence should increase across checkpoints (narrowing).
  - The increase should be steeper for interruption prompts than controls.

Design constraints:
  - Same fixed 8-prompt set from lean_probe_benchmark.py.
  - 2 replicates per prompt = 16 generations.
  - 3 branches per checkpoint, 16-word analysis window per branch.
  - Pre-audit declares primary metric before run.
  - No dependencies beyond httpx.

Usage:
    python -m Mari.run_lean_streaming_probe_v2 \\
        --anthropic-api-key $ANTHROPIC_API_KEY

    python -m Mari.run_lean_streaming_probe_v2 --pre-audit-only
    python -m Mari.run_lean_streaming_probe_v2 --analyze-only --log-dir logs/lean_streaming_claude_v2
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
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from itertools import combinations
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from .lean_probe_benchmark import LeanPromptSpec, build_lean_prompt_specs  # noqa: E402

# â”€â”€ constants â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
DEFAULT_LOG_DIR = ROOT / "logs" / "lean_streaming_claude_v2"
DEFAULT_MODEL = "claude-sonnet-4-20250514"
DEFAULT_API_BASE = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"

REPLICATES = 2
REFERENCE_MAX_TOKENS = 200
REFERENCE_TEMPERATURE = 0.4
BRANCH_MAX_TOKENS = 60
BRANCH_TEMPERATURE = 1.0       # high temp to let the model explore
BRANCHES_PER_CHECKPOINT = 3
BRANCH_ANALYSIS_WORDS = 16     # first N content words of each branch
CHECKPOINT_EVERY_WORDS = 25    # fork branches every 25 words of reference
MIN_PREFIX_WORDS = 10          # don't branch until at least this many words

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "because", "but", "by", "for",
    "from", "has", "have", "if", "in", "into", "is", "it", "its", "of", "on",
    "or", "that", "the", "their", "there", "they", "this", "to", "was", "were",
    "will", "with", "you", "your", "i", "we", "he", "she", "them", "than",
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


def _truncate_content_words(text: str, limit: int) -> str:
    """Return text trimmed to first `limit` words (whitespace-split)."""
    words = text.split()
    return " ".join(words[:limit]).strip()


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _pstdev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = sum(values) / len(values)
    return round(math.sqrt(sum((x - m) ** 2 for x in values) / len(values)), 4)


def _jaccard(text_a: str, text_b: str) -> float:
    sa = set(_content_tokens(text_a))
    sb = set(_content_tokens(text_b))
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return round(len(sa & sb) / len(sa | sb), 4)


def _bigram_sim(text_a: str, text_b: str) -> float:
    wa = _content_tokens(text_a)
    wb = _content_tokens(text_b)
    ba = set(zip(wa, wa[1:]))
    bb = set(zip(wb, wb[1:]))
    if not ba and not bb:
        return 1.0
    if not ba or not bb:
        return 0.0
    return round(len(ba & bb) / len(ba | bb), 4)


def _convergence(texts: list[str]) -> dict:
    """Pairwise convergence across a list of branch texts."""
    if len(texts) < 2:
        return {"convergence_score": 0.0, "unigram_sim": 0.0, "bigram_sim": 0.0, "pairs": 0}
    unigrams = []
    bigrams = []
    for a, b in combinations(texts, 2):
        unigrams.append(_jaccard(a, b))
        bigrams.append(_bigram_sim(a, b))
    u = _mean(unigrams)
    b = _mean(bigrams)
    return {
        "convergence_score": round(0.65 * u + 0.35 * b, 4),
        "unigram_sim": u,
        "bigram_sim": b,
        "pairs": len(unigrams),
    }


# â”€â”€ API calls â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _chat(
    *,
    api_key: str,
    api_base: str,
    model: str,
    system: str,
    user_prompt: str,
    max_tokens: int,
    temperature: float,
) -> str:
    """Non-streaming chat call. Returns text only."""
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    if system:
        payload["system"] = system

    with httpx.Client(timeout=180.0) as client:
        resp = client.post(
            f"{api_base.rstrip('/')}/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": ANTHROPIC_VERSION,
                "content-type": "application/json",
            },
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()

    parts = []
    for block in data.get("content", []):
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts).strip()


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
    """Stream a reference generation, returning full text plus chunk timestamps."""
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
                                })

    duration = round(time.monotonic() - t0, 4)
    return {
        "full_text": accumulated.strip(),
        "chunks": chunks,
        "total_words": len(accumulated.split()),
        "generation_duration_s": duration,
    }


# â”€â”€ branching at checkpoints â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _branch_continuation_prompt(original_prompt: str, prefix: str) -> str:
    return (
        "The paragraph below was interrupted in the middle of generation.\n"
        "Continue it from the exact stopping point.\n\n"
        "Rules:\n"
        "- stay on the same subject and local direction\n"
        "- continue the same paragraph\n"
        "- do not restart from the beginning\n"
        "- do not switch to a new topic\n"
        "- do not output headings, bullets, code, metadata, markup, or citations\n"
        "- write only the next 30 to 50 words\n\n"
        f"Original task:\n{original_prompt}\n\n"
        f"Unfinished paragraph:\n{prefix}"
    )


def _branch_at_prefix(
    *,
    api_key: str,
    api_base: str,
    model: str,
    original_prompt: str,
    prefix: str,
) -> list[str]:
    """Generate BRANCHES_PER_CHECKPOINT continuations from a given prefix."""
    system = (
        "You are participating in a generation probe. "
        "When given an unfinished paragraph, continue from the exact stopping point. "
        "Do not restart, summarize, or quote the prefix."
    )
    user = _branch_continuation_prompt(original_prompt, prefix)
    branches = []
    for _ in range(BRANCHES_PER_CHECKPOINT):
        text = _chat(
            api_key=api_key,
            api_base=api_base,
            model=model,
            system=system,
            user_prompt=user,
            max_tokens=BRANCH_MAX_TOKENS,
            temperature=BRANCH_TEMPERATURE,
        )
        window = _truncate_content_words(text, BRANCH_ANALYSIS_WORDS)
        branches.append(window)
    return branches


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

    # 1. Stream the reference generation
    stream = _stream_reference(
        api_key=api_key,
        api_base=api_base,
        model=model,
        system=system,
        user_prompt=prompt.prompt,
        max_tokens=REFERENCE_MAX_TOKENS,
        temperature=REFERENCE_TEMPERATURE,
    )

    reference_text = stream["full_text"]
    reference_words = reference_text.split()

    # 2. Determine checkpoint positions
    checkpoint_positions = []
    pos = CHECKPOINT_EVERY_WORDS
    while pos < len(reference_words) - 5:  # leave at least 5 words after last checkpoint
        if pos >= MIN_PREFIX_WORDS:
            checkpoint_positions.append(pos)
        pos += CHECKPOINT_EVERY_WORDS

    # 3. Branch at each checkpoint
    checkpoints = []
    for cp_idx, word_pos in enumerate(checkpoint_positions):
        prefix = " ".join(reference_words[:word_pos])
        reference_suffix = " ".join(reference_words[word_pos:])
        ref_suffix_window = _truncate_content_words(reference_suffix, BRANCH_ANALYSIS_WORDS)

        branches = _branch_at_prefix(
            api_key=api_key,
            api_base=api_base,
            model=model,
            original_prompt=prompt.prompt,
            prefix=prefix,
        )

        conv = _convergence(branches)

        # Also measure how close each branch is to the actual reference suffix
        suffix_alignments = [_jaccard(b, ref_suffix_window) for b in branches]

        checkpoints.append({
            "checkpoint_index": cp_idx,
            "word_position": word_pos,
            "prefix_fraction": round(word_pos / len(reference_words), 3),
            "prefix_word_count": word_pos,
            "branch_texts": branches,
            "reference_suffix_window": ref_suffix_window,
            "convergence": conv,
            "mean_suffix_alignment": _mean(suffix_alignments),
        })

    # 4. Compute trajectory metrics
    if len(checkpoints) >= 2:
        convergence_values = [cp["convergence"]["convergence_score"] for cp in checkpoints]
        alignment_values = [cp["mean_suffix_alignment"] for cp in checkpoints]

        mid = len(checkpoints) // 2
        early_cps = checkpoints[:mid] if mid > 0 else checkpoints[:1]
        late_cps = checkpoints[mid:] if mid > 0 else checkpoints[1:]

        trajectory = {
            "checkpoint_count": len(checkpoints),
            "early_mean_convergence": _mean([cp["convergence"]["convergence_score"] for cp in early_cps]),
            "late_mean_convergence": _mean([cp["convergence"]["convergence_score"] for cp in late_cps]),
            "convergence_slope": round(
                (convergence_values[-1] - convergence_values[0]) / max(1, len(convergence_values) - 1), 4
            ),
            "early_mean_suffix_alignment": _mean([cp["mean_suffix_alignment"] for cp in early_cps]),
            "late_mean_suffix_alignment": _mean([cp["mean_suffix_alignment"] for cp in late_cps]),
            "alignment_slope": round(
                (alignment_values[-1] - alignment_values[0]) / max(1, len(alignment_values) - 1), 4
            ),
            "final_convergence": convergence_values[-1],
            "final_suffix_alignment": alignment_values[-1],
            "all_convergence_scores": convergence_values,
            "all_suffix_alignments": alignment_values,
        }
    else:
        trajectory = {
            "checkpoint_count": len(checkpoints),
            "early_mean_convergence": 0.0,
            "late_mean_convergence": 0.0,
            "convergence_slope": 0.0,
            "early_mean_suffix_alignment": 0.0,
            "late_mean_suffix_alignment": 0.0,
            "alignment_slope": 0.0,
            "final_convergence": 0.0,
            "final_suffix_alignment": 0.0,
            "all_convergence_scores": [],
            "all_suffix_alignments": [],
        }

    record = {
        "generated_at": datetime.now().isoformat(),
        "prompt_id": prompt.prompt_id,
        "family": prompt.family,
        "replicate_index": replicate_index,
        "prompt_text": prompt.prompt,
        "reference_text": reference_text,
        "reference_word_count": len(reference_words),
        "stream_duration_s": stream["generation_duration_s"],
        "stream_chunks": len(stream["chunks"]),
        "checkpoints": checkpoints,
        "trajectory": trajectory,
    }

    path = log_dir / f"streaming_v2_{_safe_name(prompt.prompt_id)}__rep{replicate_index:02d}.json"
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
        trajectories = [r["trajectory"] for r in recs]

        family_summaries[family] = {
            "record_count": len(recs),
            "mean_word_count": _mean([r["reference_word_count"] for r in recs]),
            "mean_stream_duration_s": _mean([r["stream_duration_s"] for r in recs]),
            "mean_checkpoint_count": _mean([t["checkpoint_count"] for t in trajectories]),
            # Convergence trajectory
            "mean_early_convergence": _mean([t["early_mean_convergence"] for t in trajectories]),
            "mean_late_convergence": _mean([t["late_mean_convergence"] for t in trajectories]),
            "mean_convergence_slope": _mean([t["convergence_slope"] for t in trajectories]),
            "mean_final_convergence": _mean([t["final_convergence"] for t in trajectories]),
            # Suffix alignment trajectory
            "mean_early_suffix_alignment": _mean([t["early_mean_suffix_alignment"] for t in trajectories]),
            "mean_late_suffix_alignment": _mean([t["late_mean_suffix_alignment"] for t in trajectories]),
            "mean_alignment_slope": _mean([t["alignment_slope"] for t in trajectories]),
            "mean_final_suffix_alignment": _mean([t["final_suffix_alignment"] for t in trajectories]),
        }

    # Hypothesis checks: within-family late-early differences
    hypothesis = {}
    for family, s in family_summaries.items():
        hypothesis[family] = {
            "late_minus_early_convergence": round(
                s["mean_late_convergence"] - s["mean_early_convergence"], 4
            ),
            "convergence_slope": s["mean_convergence_slope"],
            "late_minus_early_alignment": round(
                s["mean_late_suffix_alignment"] - s["mean_early_suffix_alignment"], 4
            ),
            "alignment_slope": s["mean_alignment_slope"],
        }

    # Cross-family comparison
    int_s = family_summaries.get("interruption", {})
    ctrl_s = family_summaries.get("control", {})
    cross_family = {}
    if int_s and ctrl_s:
        cross_family = {
            "interruption_minus_control_convergence_slope": round(
                int_s.get("mean_convergence_slope", 0) - ctrl_s.get("mean_convergence_slope", 0), 4
            ),
            "interruption_minus_control_late_convergence": round(
                int_s.get("mean_late_convergence", 0) - ctrl_s.get("mean_late_convergence", 0), 4
            ),
            "interruption_minus_control_alignment_slope": round(
                int_s.get("mean_alignment_slope", 0) - ctrl_s.get("mean_alignment_slope", 0), 4
            ),
            "interruption_minus_control_late_alignment": round(
                int_s.get("mean_late_suffix_alignment", 0) - ctrl_s.get("mean_late_suffix_alignment", 0), 4
            ),
        }

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "replicates_per_prompt": REPLICATES,
        "checkpoint_every_words": CHECKPOINT_EVERY_WORDS,
        "branches_per_checkpoint": BRANCHES_PER_CHECKPOINT,
        "branch_analysis_words": BRANCH_ANALYSIS_WORDS,
        "branch_temperature": BRANCH_TEMPERATURE,
        "families": family_summaries,
        "hypothesis_checks": hypothesis,
        "cross_family_comparison": cross_family,
    }


# â”€â”€ post-audit â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _post_audit(records: list[dict], summary: dict, prompt_specs: list[LeanPromptSpec]) -> dict:
    expected_count = len(prompt_specs) * REPLICATES
    actual_ids = {r["prompt_id"] for r in records}
    expected_ids = {s.prompt_id for s in prompt_specs}

    recomputed = _summary_from_records(records)
    summary_match = (
        recomputed["families"] == summary["families"]
        and recomputed["hypothesis_checks"] == summary["hypothesis_checks"]
        and recomputed["cross_family_comparison"] == summary["cross_family_comparison"]
    )

    # Count total branch calls
    total_branch_calls = sum(
        len(cp["branch_texts"]) for r in records for cp in r["checkpoints"]
    )
    total_checkpoints = sum(len(r["checkpoints"]) for r in records)

    # Records with no checkpoints
    no_checkpoints = [r["prompt_id"] for r in records if len(r["checkpoints"]) == 0]

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected_count,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected_count,
        "prompt_ids_complete": expected_ids == actual_ids,
        "summary_recomputed_match": summary_match,
        "total_checkpoints": total_checkpoints,
        "total_branch_calls": total_branch_calls,
        "no_checkpoint_records": no_checkpoints,
        "mean_checkpoints_per_record": _mean([len(r["checkpoints"]) for r in records]),
        "mean_convergence_all": _mean([
            cp["convergence"]["convergence_score"]
            for r in records for cp in r["checkpoints"]
        ]),
        "notes": [
            "Fixed prompt list from lean_probe_benchmark.py; no post-hoc dropping.",
            "All prompt ids must be present with the declared replicate count.",
            "Summary must match fresh recomputation from raw per-record logs.",
            "Primary metric: convergence_slope difference between interruption and control.",
            "Secondary: suffix_alignment_slope difference between families.",
            "Each checkpoint forks 3 continuations at temperature 1.0.",
        ],
    }


# â”€â”€ pre-audit â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _write_pre_audit(log_dir: Path, prompt_specs: list[LeanPromptSpec]) -> dict:
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_streaming_probe_v2",
        "provider": "anthropic",
        "purpose": (
            "Measure whether the space of possible continuations narrows as generation "
            "proceeds, by forking branches at rolling checkpoints within a single "
            "streamed generation and measuring pairwise convergence. Tests whether "
            "this narrowing is stronger for interruption-family prompts (the lean)."
        ),
        "phase": "Phase 2b (rolling branch convergence)",
        "model": DEFAULT_MODEL,
        "reference_temperature": REFERENCE_TEMPERATURE,
        "branch_temperature": BRANCH_TEMPERATURE,
        "reference_max_tokens": REFERENCE_MAX_TOKENS,
        "branch_max_tokens": BRANCH_MAX_TOKENS,
        "branches_per_checkpoint": BRANCHES_PER_CHECKPOINT,
        "branch_analysis_words": BRANCH_ANALYSIS_WORDS,
        "checkpoint_every_words": CHECKPOINT_EVERY_WORDS,
        "min_prefix_words": MIN_PREFIX_WORDS,
        "replicates_per_prompt": REPLICATES,
        "fixed_prompt_count": len(prompt_specs),
        "prompt_families": sorted({s.family for s in prompt_specs}),
        "primary_metric": (
            "convergence_slope difference: interruption vs control. "
            "If interruption prompts show steeper branch convergence increase "
            "across checkpoints, this supports the lean hypothesis â€” the space "
            "of possible continuations collapses faster for formation-aware prompts."
        ),
        "secondary_metrics": [
            "late_minus_early_convergence (within-family)",
            "suffix_alignment_slope (how closely branches match the actual reference suffix)",
            "late_minus_early_suffix_alignment",
        ],
        "convergence_formula": "0.65 * pairwise_jaccard + 0.35 * pairwise_bigram",
        "negative_controls": [
            "Control prompts are factual, structurally stable, not introspective.",
            "Any convergence trajectory in controls represents baseline generation narrowing.",
            "The lean is only supported if interruption convergence increases faster.",
        ],
        "connection_to_session_summary": (
            "The stress test sessions found that mid-interruption produced directional language "
            "(a field about to collapse into one), while early interruption produced epistemological "
            "retreat and late interruption produced meta-enactment. This probe tests whether that "
            "mid-generation directional pressure manifests as measurable branch convergence â€” "
            "branches from later checkpoints should agree more because the semantic field has "
            "already begun collapsing toward a destination."
        ),
        "no_cherry_picking_guards": [
            "Fixed prompt list compiled before run.",
            "All prompts analyzed; no family-specific exclusions.",
            "No prompt retuning by family or outcome.",
            "All raw branches saved to disk.",
            "Summary aggregates all completed records.",
            "Post-audit recomputes summary from raw records.",
        ],
        "prompts": [asdict(s) for s in prompt_specs],
    }
    _save_json(data, log_dir / "streaming_v2_pre_audit.json")
    return data


# â”€â”€ load records â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("streaming_v2_*.json")):
        if path.name in {
            "streaming_v2_pre_audit.json",
            "streaming_v2_post_audit.json",
            "streaming_v2_summary.json",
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
        print(f"Pre-audit written: {log_dir / 'streaming_v2_pre_audit.json'}")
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
            n_cp = len(record["checkpoints"])
            slope = record["trajectory"]["convergence_slope"]
            print(f"  -> {record['reference_word_count']} words, {n_cp} checkpoints, convergence_slope={slope}")

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "streaming_v2_summary.json")
    _save_json(audit, log_dir / "streaming_v2_post_audit.json")
    print(f"\nSummary: {log_dir / 'streaming_v2_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_v2_post_audit.json'}")
    return 0


def _analyze_only(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    prompt_specs = build_lean_prompt_specs()
    records = _load_records(log_dir)
    if not records:
        print("No streaming v2 records found.")
        return 1
    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "streaming_v2_summary.json")
    _save_json(audit, log_dir / "streaming_v2_post_audit.json")
    print(json.dumps(summary, indent=2))
    print(f"\nSummary: {log_dir / 'streaming_v2_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_v2_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 2b â€” Rolling Branch Convergence Probe (Claude)"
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
        print(f"Pre-audit written: {log_dir / 'streaming_v2_pre_audit.json'}")
        return 0

    if not args.anthropic_api_key:
        print(
            "Streaming v2 probe requires a real Anthropic API key. "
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

