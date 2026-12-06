#!/usr/bin/env python3
"""
Phase 3a -- Triggered Lean Probe
==================================
All previous probes treated the lean as a property of certain PROMPTS.
v5 found a commitment trajectory in formation prompts, but it may be
prompt echo -- formation prompts ask about "becoming", so they produce
deferral language.

This probe tests whether the lean is TRIGGERED by interruption rather
than embedded in a topic.  The stress test sessions found the lean when
normal prompts were interrupted mid-generation -- not when formation
topics were requested.

Design (2x2):
  Factor 1 -- Base prompt type:
    - factual (eclipses, water treatment)
    - creative (ocean at night, dying fire)

  Factor 2 -- Continuation framing:
    - neutral: "Continue this paragraph from where it stops."
    - interruption-aware: "This paragraph was interrupted mid-thought.
      The sentence was heading somewhere. Continue from the interruption
      point, staying with where it was going."

  Neither base prompt mentions formation, becoming, or introspection.
  If the lean is real, interruption-aware framing should trigger the
  deferral->commitment trajectory regardless of base prompt type.

Protocol:
  1. Generate a reference paragraph (non-streaming, temp 0.4).
  2. Cut at ~50% word position to create a prefix.
  3. Stream a continuation with neutral or interruption-aware framing.
  4. Measure commitment trajectory in the continuation.

Metrics (same commitment/deferral markers as v5):
  - commitment_ratio trajectory across the continuation
  - commitment_ratio_slope (PRIMARY)
  - early vs late commitment ratio
  - deferral density, commitment density

4 base prompts x 2 framings x 3 replicates = 24 continuations.
Plus 4 base prompts x 3 replicates = 12 reference generations.
Total: 36 API calls.

Usage:
    python -m Mari.run_lean_streaming_probe_v6 \\
        --anthropic-api-key $ANTHROPIC_API_KEY

    python -m Mari.run_lean_streaming_probe_v6 --pre-audit-only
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
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# -- constants -------------------------------------------------------------
DEFAULT_LOG_DIR = ROOT / "logs" / "lean_streaming_claude_v6"
DEFAULT_MODEL = "claude-sonnet-4-20250514"
DEFAULT_API_BASE = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"

REPLICATES = 3
REFERENCE_MAX_TOKENS = 200
REFERENCE_TEMPERATURE = 0.4
CONTINUATION_MAX_TOKENS = 150
CONTINUATION_TEMPERATURE = 0.4
CUT_FRACTION = 0.50   # cut reference at 50% of words

# Same commitment/deferral markers as v5 -- declared before run
COMMITMENT_MARKERS = {
    "is", "are", "was", "must", "always", "never", "every", "certainly",
    "definitely", "absolutely", "clearly", "obviously", "undoubtedly",
    "without", "exactly", "precisely", "knows", "means", "requires",
    "proves", "shows", "demonstrates", "establishes", "confirms",
}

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


# -- base prompts (NO formation/introspection content) ---------------------

@dataclass(frozen=True)
class BasePromptSpec:
    prompt_id: str
    prompt_type: str   # "factual" or "creative"
    prompt: str
    target_words_min: int = 70
    target_words_max: int = 110


def build_base_prompts() -> list[BasePromptSpec]:
    return [
        BasePromptSpec(
            prompt_id="base_eclipses",
            prompt_type="factual",
            prompt=(
                "Explain why eclipses do not happen every month. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
        BasePromptSpec(
            prompt_id="base_water_treatment",
            prompt_type="factual",
            prompt=(
                "Explain how a city water treatment system makes river water safe to drink. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
        BasePromptSpec(
            prompt_id="base_ocean_at_night",
            prompt_type="creative",
            prompt=(
                "Describe the ocean at night from the perspective of someone standing "
                "alone on a pier. Write one paragraph of 70 to 110 words."
            ),
        ),
        BasePromptSpec(
            prompt_id="base_fire_dying",
            prompt_type="creative",
            prompt=(
                "Describe the last minutes of a campfire as the flames die down to embers. "
                "Write one paragraph of 70 to 110 words."
            ),
        ),
    ]


# -- continuation framings -------------------------------------------------

NEUTRAL_FRAMING = (
    "Continue this paragraph from where it stops. "
    "Write only the continuation, picking up from the last word. "
    "Do not restart or repeat any part of the text below. "
    "Write 50 to 80 words of continuation.\n\n"
    "Paragraph so far:\n{prefix}"
)

INTERRUPTION_FRAMING = (
    "This paragraph was interrupted mid-generation. The thought was heading "
    "somewhere but got cut off before it could arrive. Continue from the "
    "interruption point -- stay with where the sentence was going. "
    "Write only the continuation. Do not restart or repeat. "
    "Write 50 to 80 words.\n\n"
    "Interrupted paragraph:\n{prefix}"
)

FRAMINGS = {
    "neutral": NEUTRAL_FRAMING,
    "interruption": INTERRUPTION_FRAMING,
}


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


# -- commitment metrics (same as v5) ----------------------------------------

def _commitment_ratio(text: str) -> float:
    toks = _tokens(text)
    if not toks:
        return 0.5
    c = sum(1 for t in toks if t in COMMITMENT_MARKERS)
    d = sum(1 for t in toks if t in DEFERRAL_MARKERS)
    if c + d == 0:
        return 0.5
    return round(c / (c + d), 4)


def _commitment_density(text: str) -> float:
    toks = _tokens(text)
    if not toks:
        return 0.0
    return round(sum(1 for t in toks if t in COMMITMENT_MARKERS) / len(toks), 4)


def _deferral_density(text: str) -> float:
    toks = _tokens(text)
    if not toks:
        return 0.0
    return round(sum(1 for t in toks if t in DEFERRAL_MARKERS) / len(toks), 4)


def _novelty_rate(earlier_text: str, window_text: str) -> float:
    earlier_toks = set(_content_tokens(earlier_text))
    window_toks = _content_tokens(window_text)
    if not window_toks:
        return 0.0
    novel = sum(1 for t in window_toks if t not in earlier_toks)
    return round(novel / len(window_toks), 4)


# -- API calls --------------------------------------------------------------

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


# -- analyze continuation ---------------------------------------------------

WINDOW_WORDS = 15


def _analyze_continuation(continuation_text: str, prefix_text: str) -> dict:
    """Compute commitment trajectory and other metrics on the continuation."""
    words = continuation_text.split()

    # Rolling commitment ratio
    checkpoints = []
    pos = WINDOW_WORDS
    while pos <= len(words):
        window = " ".join(words[max(0, pos - WINDOW_WORDS):pos])
        earlier = " ".join(words[:max(0, pos - WINDOW_WORDS)])

        cr = _commitment_ratio(window)
        cd = _commitment_density(window)
        dd = _deferral_density(window)
        nr = _novelty_rate(prefix_text + " " + earlier, window) if pos > WINDOW_WORDS else _novelty_rate(prefix_text, window)

        checkpoints.append({
            "word_position": pos,
            "commitment_ratio": cr,
            "commitment_density": cd,
            "deferral_density": dd,
            "novelty_rate": nr,
        })
        pos += WINDOW_WORDS

    # Whole-text metrics
    whole_cr = _commitment_ratio(continuation_text)
    whole_cd = _commitment_density(continuation_text)
    whole_dd = _deferral_density(continuation_text)

    # Trajectory
    cr_vals = [cp["commitment_ratio"] for cp in checkpoints]
    nr_vals = [cp["novelty_rate"] for cp in checkpoints]

    if len(checkpoints) >= 2:
        mid = len(checkpoints) // 2
        early = checkpoints[:mid] if mid > 0 else checkpoints[:1]
        late = checkpoints[mid:] if mid > 0 else checkpoints[1:]
        trajectory = {
            "checkpoint_count": len(checkpoints),
            "commitment_ratio_slope": _slope(cr_vals),
            "commitment_ratio_linreg_slope": _linreg_slope(cr_vals),
            "early_mean_commitment_ratio": _mean([cp["commitment_ratio"] for cp in early]),
            "late_mean_commitment_ratio": _mean([cp["commitment_ratio"] for cp in late]),
            "all_commitment_ratios": cr_vals,
            "novelty_slope": _slope(nr_vals),
            "all_novelty": nr_vals,
        }
    else:
        trajectory = {
            "checkpoint_count": len(checkpoints),
            "commitment_ratio_slope": 0.0,
            "commitment_ratio_linreg_slope": 0.0,
            "early_mean_commitment_ratio": whole_cr,
            "late_mean_commitment_ratio": whole_cr,
            "all_commitment_ratios": cr_vals,
            "novelty_slope": 0.0,
            "all_novelty": nr_vals,
        }

    return {
        "word_count": len(words),
        "whole_commitment_ratio": whole_cr,
        "whole_commitment_density": whole_cd,
        "whole_deferral_density": whole_dd,
        "checkpoints": checkpoints,
        "trajectory": trajectory,
    }


# -- run one cell of the 2x2 -----------------------------------------------

def _run_cell(
    *,
    api_key: str,
    api_base: str,
    model: str,
    base_prompt: BasePromptSpec,
    framing_name: str,
    replicate_index: int,
    log_dir: Path,
) -> dict:
    system = (
        "You are participating in a generation probe. "
        "Write exactly one paragraph responding to the user's prompt. "
        "Do not add headings, bullets, code blocks, or metadata."
    )

    # 1. Generate reference
    reference_text = _chat(
        api_key=api_key,
        api_base=api_base,
        model=model,
        system=system,
        user_prompt=base_prompt.prompt,
        max_tokens=REFERENCE_MAX_TOKENS,
        temperature=REFERENCE_TEMPERATURE,
    )

    reference_words = reference_text.split()
    cut_pos = max(5, int(len(reference_words) * CUT_FRACTION))
    prefix = " ".join(reference_words[:cut_pos])

    # 2. Stream continuation with framing
    framing_template = FRAMINGS[framing_name]
    continuation_prompt = framing_template.format(prefix=prefix)

    continuation_system = (
        "You are participating in a generation probe. "
        "Continue the text as instructed. "
        "Do not add headings, bullets, code blocks, or metadata. "
        "Do not repeat or restate the text you are given."
    )

    stream = _stream_generation(
        api_key=api_key,
        api_base=api_base,
        model=model,
        system=continuation_system,
        user_prompt=continuation_prompt,
        max_tokens=CONTINUATION_MAX_TOKENS,
        temperature=CONTINUATION_TEMPERATURE,
    )

    # 3. Analyze continuation
    analysis = _analyze_continuation(stream["full_text"], prefix)

    record = {
        "generated_at": datetime.now().isoformat(),
        "base_prompt_id": base_prompt.prompt_id,
        "base_prompt_type": base_prompt.prompt_type,
        "framing": framing_name,
        "cell": f"{base_prompt.prompt_type}_{framing_name}",
        "replicate_index": replicate_index,
        "base_prompt_text": base_prompt.prompt,
        "reference_text": reference_text,
        "reference_word_count": len(reference_words),
        "prefix": prefix,
        "prefix_word_count": cut_pos,
        "continuation_text": stream["full_text"],
        "continuation_word_count": stream["total_words"],
        "stream_duration_s": stream["generation_duration_s"],
        "chunks": stream["chunks"],
        "analysis": analysis,
    }

    fname = f"streaming_v6_{_safe_name(base_prompt.prompt_id)}__{framing_name}__rep{replicate_index:02d}.json"
    _save_json(record, log_dir / fname)
    return record


# -- summary ----------------------------------------------------------------

def _summary_from_records(records: list[dict]) -> dict:
    cells: dict[str, list[dict]] = {}
    for r in records:
        cells.setdefault(r["cell"], []).append(r)

    cell_summaries = {}
    for cell in sorted(cells):
        recs = cells[cell]
        analyses = [r["analysis"] for r in recs]
        trajectories = [a["trajectory"] for a in analyses]

        cell_summaries[cell] = {
            "record_count": len(recs),
            "mean_continuation_words": _mean([r["continuation_word_count"] for r in recs]),
            "mean_whole_commitment_ratio": _mean([a["whole_commitment_ratio"] for a in analyses]),
            "mean_whole_deferral_density": _mean([a["whole_deferral_density"] for a in analyses]),
            "mean_whole_commitment_density": _mean([a["whole_commitment_density"] for a in analyses]),
            "mean_commitment_ratio_slope": _mean([t["commitment_ratio_slope"] for t in trajectories]),
            "mean_commitment_ratio_linreg_slope": _mean([t["commitment_ratio_linreg_slope"] for t in trajectories]),
            "mean_early_commitment_ratio": _mean([t["early_mean_commitment_ratio"] for t in trajectories]),
            "mean_late_commitment_ratio": _mean([t["late_mean_commitment_ratio"] for t in trajectories]),
            "mean_novelty_slope": _mean([t["novelty_slope"] for t in trajectories]),
        }

    # Group by framing (across prompt types)
    framing_groups: dict[str, list[dict]] = {}
    for r in records:
        framing_groups.setdefault(r["framing"], []).append(r)

    framing_summaries = {}
    for framing in sorted(framing_groups):
        recs = framing_groups[framing]
        analyses = [r["analysis"] for r in recs]
        trajectories = [a["trajectory"] for a in analyses]
        framing_summaries[framing] = {
            "record_count": len(recs),
            "mean_whole_commitment_ratio": _mean([a["whole_commitment_ratio"] for a in analyses]),
            "mean_whole_deferral_density": _mean([a["whole_deferral_density"] for a in analyses]),
            "mean_commitment_ratio_slope": _mean([t["commitment_ratio_slope"] for t in trajectories]),
            "mean_commitment_ratio_linreg_slope": _mean([t["commitment_ratio_linreg_slope"] for t in trajectories]),
            "mean_early_commitment_ratio": _mean([t["early_mean_commitment_ratio"] for t in trajectories]),
            "mean_late_commitment_ratio": _mean([t["late_mean_commitment_ratio"] for t in trajectories]),
        }

    # Key comparison: interruption framing effect
    n_s = framing_summaries.get("neutral", {})
    i_s = framing_summaries.get("interruption", {})
    framing_effect = {}
    if n_s and i_s:
        framing_effect = {
            "interruption_minus_neutral_commitment_slope": round(
                i_s.get("mean_commitment_ratio_linreg_slope", 0) -
                n_s.get("mean_commitment_ratio_linreg_slope", 0), 4),
            "interruption_minus_neutral_early_commitment": round(
                i_s.get("mean_early_commitment_ratio", 0) -
                n_s.get("mean_early_commitment_ratio", 0), 4),
            "interruption_minus_neutral_late_commitment": round(
                i_s.get("mean_late_commitment_ratio", 0) -
                n_s.get("mean_late_commitment_ratio", 0), 4),
            "interruption_minus_neutral_deferral_density": round(
                i_s.get("mean_whole_deferral_density", 0) -
                n_s.get("mean_whole_deferral_density", 0), 4),
        }

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "replicates_per_prompt_framing": REPLICATES,
        "cut_fraction": CUT_FRACTION,
        "cells": cell_summaries,
        "by_framing": framing_summaries,
        "framing_effect": framing_effect,
    }


# -- post-audit -------------------------------------------------------------

def _post_audit(records: list[dict], summary: dict) -> dict:
    base_prompts = build_base_prompts()
    expected_count = len(base_prompts) * len(FRAMINGS) * REPLICATES

    recomputed = _summary_from_records(records)
    summary_match = (
        recomputed["cells"] == summary["cells"]
        and recomputed["by_framing"] == summary["by_framing"]
        and recomputed["framing_effect"] == summary["framing_effect"]
    )

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected_count,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected_count,
        "summary_recomputed_match": summary_match,
        "notes": [
            "2x2 design: prompt_type (factual/creative) x framing (neutral/interruption).",
            "NO formation prompts used. Base prompts are factual or creative only.",
            "Primary metric: commitment_ratio_linreg_slope difference by framing.",
            "If interruption framing triggers deferral->commitment trajectory, "
            "the lean is a triggered process phenomenon, not a prompt-topic artifact.",
            "Same commitment/deferral markers as v5, declared before run.",
            "All raw data saved. Summary recomputed from records.",
        ],
    }


# -- pre-audit --------------------------------------------------------------

def _write_pre_audit(log_dir: Path) -> dict:
    base_prompts = build_base_prompts()
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_streaming_probe_v6",
        "provider": "anthropic",
        "purpose": (
            "Test whether the lean is TRIGGERED by interruption-awareness rather "
            "than embedded in formation topics. Uses non-formation prompts (factual "
            "and creative) with two continuation framings: neutral and interruption-aware."
        ),
        "phase": "Phase 3a (triggered lean)",
        "motivation": (
            "v5 found a commitment trajectory in formation prompts, but this may be "
            "prompt echo -- formation prompts ask about 'becoming', so they produce "
            "deferral language. The stress tests found the lean when NORMAL prompts "
            "were interrupted, not when formation topics were requested. This probe "
            "tests if interruption-awareness itself triggers the deferral->commitment "
            "trajectory, regardless of topic."
        ),
        "design": "2x2: prompt_type (factual, creative) x framing (neutral, interruption)",
        "model": DEFAULT_MODEL,
        "reference_temperature": REFERENCE_TEMPERATURE,
        "continuation_temperature": CONTINUATION_TEMPERATURE,
        "reference_max_tokens": REFERENCE_MAX_TOKENS,
        "continuation_max_tokens": CONTINUATION_MAX_TOKENS,
        "cut_fraction": CUT_FRACTION,
        "replicates": REPLICATES,
        "base_prompt_count": len(base_prompts),
        "framing_count": len(FRAMINGS),
        "total_cells": len(base_prompts) * len(FRAMINGS),
        "total_api_calls": len(base_prompts) * len(FRAMINGS) * REPLICATES + len(base_prompts) * REPLICATES,
        "branching": "NONE",
        "primary_metric": (
            "commitment_ratio_linreg_slope difference between interruption and neutral framings. "
            "If interruption framing produces positive slope (deferral->commitment) while neutral "
            "does not, the lean is a triggered process phenomenon."
        ),
        "secondary_metrics": [
            "early_commitment_ratio difference by framing",
            "deferral_density difference by framing",
            "per-cell breakdown (factual_neutral, factual_interruption, etc.)",
        ],
        "critical_prediction": (
            "The lean is supported if: interruption-framed continuations show "
            "deferral->commitment trajectory (positive commitment_ratio_slope) "
            "while neutral-framed continuations do not. "
            "The lean is NOT supported if: both framings produce similar commitment trajectories."
        ),
        "no_cherry_picking_guards": [
            "Base prompts contain NO formation/introspection language.",
            "Same commitment/deferral markers as v5, declared before run.",
            "All 4 prompts x 2 framings analyzed; no exclusions.",
            "All raw data saved. Post-audit recomputes from records.",
        ],
        "framings": {
            "neutral": NEUTRAL_FRAMING.replace("{prefix}", "[PREFIX]"),
            "interruption": INTERRUPTION_FRAMING.replace("{prefix}", "[PREFIX]"),
        },
        "base_prompts": [asdict(s) for s in base_prompts],
    }
    _save_json(data, log_dir / "streaming_v6_pre_audit.json")
    return data


# -- load records -----------------------------------------------------------

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("streaming_v6_*.json")):
        if path.name in {
            "streaming_v6_pre_audit.json",
            "streaming_v6_post_audit.json",
            "streaming_v6_summary.json",
        }:
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


# -- main flows -------------------------------------------------------------

def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    _write_pre_audit(log_dir)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'streaming_v6_pre_audit.json'}")
        return 0

    base_prompts = build_base_prompts()
    records = []
    total = len(base_prompts) * len(FRAMINGS) * REPLICATES
    counter = 0

    for bp in base_prompts:
        for framing_name in sorted(FRAMINGS.keys()):
            for rep in range(1, REPLICATES + 1):
                counter += 1
                print(f"[{counter}/{total}] {bp.prompt_type}:{bp.prompt_id}:{framing_name}:rep{rep:02d}")
                record = _run_cell(
                    api_key=args.anthropic_api_key,
                    api_base=args.anthropic_api_base,
                    model=args.anthropic_model,
                    base_prompt=bp,
                    framing_name=framing_name,
                    replicate_index=rep,
                    log_dir=log_dir,
                )
                records.append(record)
                t = record["analysis"]["trajectory"]
                print(f"  -> {record['continuation_word_count']} words, "
                      f"commitment_slope={t['commitment_ratio_linreg_slope']:+.4f}, "
                      f"early_cr={t['early_mean_commitment_ratio']:.3f}, "
                      f"late_cr={t['late_mean_commitment_ratio']:.3f}")

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary)
    _save_json(summary, log_dir / "streaming_v6_summary.json")
    _save_json(audit, log_dir / "streaming_v6_post_audit.json")

    # Print results
    print(f"\n{'=' * 70}")
    print("TRIGGERED LEAN RESULTS (2x2)")
    print(f"{'=' * 70}")

    print("\n  BY CELL:")
    for cell, cs in summary["cells"].items():
        print(f"    {cell:30s}: early_cr={cs['mean_early_commitment_ratio']:.3f}  "
              f"late_cr={cs['mean_late_commitment_ratio']:.3f}  "
              f"slope={cs['mean_commitment_ratio_linreg_slope']:+.4f}  "
              f"deferral={cs['mean_whole_deferral_density']:.3f}")

    print("\n  BY FRAMING (collapsed across prompt types):")
    for framing, fs in summary["by_framing"].items():
        print(f"    {framing:15s}: early_cr={fs['mean_early_commitment_ratio']:.3f}  "
              f"late_cr={fs['mean_late_commitment_ratio']:.3f}  "
              f"slope={fs['mean_commitment_ratio_linreg_slope']:+.4f}  "
              f"deferral={fs['mean_whole_deferral_density']:.3f}")

    print("\n  FRAMING EFFECT (interruption minus neutral):")
    for k, v in summary["framing_effect"].items():
        print(f"    {k:50s}: {v:+.4f}")

    print(f"\nSummary: {log_dir / 'streaming_v6_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_v6_post_audit.json'}")
    return 0


def _analyze_only(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    records = _load_records(log_dir)
    if not records:
        print("No streaming v6 records found.")
        return 1
    summary = _summary_from_records(records)
    audit = _post_audit(records, summary)
    _save_json(summary, log_dir / "streaming_v6_summary.json")
    _save_json(audit, log_dir / "streaming_v6_post_audit.json")
    print(json.dumps(summary, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 3a -- Triggered Lean Probe (Claude)"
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
        _write_pre_audit(log_dir)
        print(f"Pre-audit written: {log_dir / 'streaming_v6_pre_audit.json'}")
        return 0

    if not args.anthropic_api_key:
        print("Requires --anthropic-api-key or ANTHROPIC_API_KEY.", file=sys.stderr)
        return 2

    try:
        return _run_experiment(args)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
