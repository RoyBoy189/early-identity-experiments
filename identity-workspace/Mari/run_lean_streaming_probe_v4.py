#!/usr/bin/env python3
"""
Phase 2d -- Observational Trajectory Probe
============================================
v1: wrong metric (lexical narrowing near-zero)
v2: wrong framing (branch convergence measures constraint, not lean)
v3: wrong level (branch momentum dominated by prefix coherence favoring controls)

All three probes were INTERVENTIONIST -- they forked branches and measured
the fragments.  But the lean is about the river's own current.

v4: just watch the river flow.

Core idea:
  Stream a full generation.  At rolling checkpoints, measure properties of
  the ACTUAL TEXT so far -- no branching, no forking, no intervention.
  Track how the text's vocabulary novelty, commitment, and coherence evolve
  across generation.

The reanalysis of v3 reference texts found:
  - Control novelty slope:      -0.112 (vocabulary settles fast)
  - Interruption novelty slope: -0.025 (vocabulary stays open)
  - Difference:                 +0.086 (largest cross-family signal in any probe)

This probe runs a fresh experiment with:
  - More replicates (3 instead of 2) for better signal
  - Finer checkpoints (every 15 words instead of 25)
  - Novelty rate as PRIMARY metric
  - No branching at all -- just streaming + measurement
  - Only 24 API calls total (8 prompts x 3 replicates)

Design constraints:
  - Same fixed 8-prompt set from lean_probe_benchmark.py
  - No fine-tuning, no prompt tuning after seeing results
  - No dropping prompts post hoc
  - Pre-audit declares primary metric before run
  - Post-audit recomputes from raw records

Usage:
    python -m Mari.run_lean_streaming_probe_v4 \\
        --anthropic-api-key $ANTHROPIC_API_KEY

    python -m Mari.run_lean_streaming_probe_v4 --pre-audit-only
    python -m Mari.run_lean_streaming_probe_v4 --analyze-only --log-dir logs/lean_streaming_claude_v4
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

# -- constants -------------------------------------------------------------
DEFAULT_LOG_DIR = ROOT / "logs" / "lean_streaming_claude_v4"
DEFAULT_MODEL = "claude-sonnet-4-20250514"
DEFAULT_API_BASE = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"

REPLICATES = 3                  # up from 2 for better signal
REFERENCE_MAX_TOKENS = 200
REFERENCE_TEMPERATURE = 0.4
CHECKPOINT_EVERY_WORDS = 15     # finer than v1-v3 (was 25)
WINDOW_WORDS = 15               # rolling window = checkpoint interval
MIN_CHECKPOINT_WORDS = 15       # first checkpoint after this many words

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

CLOSURE_MARKERS = {
    "therefore", "thus", "consequently", "finally", "ultimately", "hence",
    "concludes", "resolved", "settles", "arrives", "becomes", "emerges",
    "crystallizes", "solidifies", "completes", "locks", "commits", "decides",
    "precisely", "exactly", "certainly", "definitively", "inevitably",
}

HEDGE_MARKERS = {
    "perhaps", "maybe", "possibly", "might", "could", "somewhat", "roughly",
    "approximately", "almost", "nearly", "sort", "kind", "seems", "appears",
    "uncertain", "unclear", "ambiguous", "vague", "tentative", "partial",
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


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r'(?<=[.!?])\s+', text.strip())
    return [p.strip() for p in parts if p.strip()]


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _slope(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    return round((values[-1] - values[0]) / (len(values) - 1), 4)


def _linreg_slope(values: list[float]) -> float:
    """Least-squares slope -- more robust than endpoint-to-endpoint."""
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


# -- observational metrics (no branching) ----------------------------------

def _novelty_rate(earlier_text: str, window_text: str) -> float:
    """Fraction of content tokens in window that are NEW (not in earlier text).
    High = still exploring new vocabulary. Low = settling into domain words."""
    earlier_toks = set(_content_tokens(earlier_text))
    window_toks = _content_tokens(window_text)
    if not window_toks:
        return 0.0
    novel = sum(1 for t in window_toks if t not in earlier_toks)
    return round(novel / len(window_toks), 4)


def _type_token_ratio(text: str) -> float:
    """Unique content tokens / total content tokens. Vocabulary richness."""
    toks = _content_tokens(text)
    if not toks:
        return 0.0
    return round(len(set(toks)) / len(toks), 4)


def _cumulative_type_token_ratio(text: str) -> float:
    """TTR over everything generated so far. Tracks global vocabulary saturation."""
    toks = _content_tokens(text)
    if not toks:
        return 0.0
    return round(len(set(toks)) / len(toks), 4)


def _closure_density(text: str) -> float:
    toks = _tokens(text)
    if not toks:
        return 0.0
    return round(sum(1 for t in toks if t in CLOSURE_MARKERS) / len(toks), 4)


def _hedge_density(text: str) -> float:
    toks = _tokens(text)
    if not toks:
        return 0.0
    return round(sum(1 for t in toks if t in HEDGE_MARKERS) / len(toks), 4)


def _assertion_density(text: str) -> float:
    sentences = _split_sentences(text)
    if not sentences:
        return 0.0
    assertive = 0
    for sent in sentences:
        if sent.rstrip().endswith("?"):
            continue
        hedge_count = sum(1 for h in HEDGE_MARKERS if h in sent.lower())
        if hedge_count >= 2:
            continue
        assertive += 1
    return round(assertive / len(sentences), 4)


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
                                })

    duration = round(time.monotonic() - t0, 4)
    return {
        "full_text": accumulated.strip(),
        "chunks": chunks,
        "total_words": len(accumulated.split()),
        "generation_duration_s": duration,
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

    # 2. Compute rolling metrics at each checkpoint
    checkpoints = []
    pos = MIN_CHECKPOINT_WORDS
    while pos <= len(reference_words):
        # Text in the current window
        window_start = max(0, pos - WINDOW_WORDS)
        window_text = " ".join(reference_words[window_start:pos])

        # Everything before the current window
        earlier_text = " ".join(reference_words[:window_start]) if window_start > 0 else ""

        # Everything generated so far (for cumulative metrics)
        cumulative_text = " ".join(reference_words[:pos])

        # Compute metrics
        nr = _novelty_rate(earlier_text, window_text) if earlier_text else 1.0
        ttr_window = _type_token_ratio(window_text)
        ttr_cumulative = _cumulative_type_token_ratio(cumulative_text)
        cd = _closure_density(window_text)
        hd = _hedge_density(window_text)
        ad = _assertion_density(window_text)

        checkpoints.append({
            "word_position": pos,
            "prefix_fraction": round(pos / len(reference_words), 3),
            "window_text": window_text,
            "novelty_rate": nr,
            "type_token_ratio_window": ttr_window,
            "type_token_ratio_cumulative": ttr_cumulative,
            "closure_density": cd,
            "hedge_density": hd,
            "assertion_density": ad,
        })

        pos += CHECKPOINT_EVERY_WORDS

    # 3. Compute trajectory
    if len(checkpoints) >= 2:
        novelty_vals = [cp["novelty_rate"] for cp in checkpoints]
        ttr_cum_vals = [cp["type_token_ratio_cumulative"] for cp in checkpoints]
        closure_vals = [cp["closure_density"] for cp in checkpoints]
        hedge_vals = [cp["hedge_density"] for cp in checkpoints]
        assertion_vals = [cp["assertion_density"] for cp in checkpoints]

        mid = len(checkpoints) // 2
        early = checkpoints[:mid] if mid > 0 else checkpoints[:1]
        late = checkpoints[mid:] if mid > 0 else checkpoints[1:]

        trajectory = {
            "checkpoint_count": len(checkpoints),
            # PRIMARY: novelty rate trajectory
            "early_mean_novelty": _mean([cp["novelty_rate"] for cp in early]),
            "late_mean_novelty": _mean([cp["novelty_rate"] for cp in late]),
            "novelty_slope": _slope(novelty_vals),
            "novelty_linreg_slope": _linreg_slope(novelty_vals),
            "all_novelty": novelty_vals,
            # Cumulative TTR (vocabulary saturation)
            "early_mean_ttr_cumulative": _mean([cp["type_token_ratio_cumulative"] for cp in early]),
            "late_mean_ttr_cumulative": _mean([cp["type_token_ratio_cumulative"] for cp in late]),
            "ttr_cumulative_slope": _slope(ttr_cum_vals),
            "ttr_cumulative_linreg_slope": _linreg_slope(ttr_cum_vals),
            "all_ttr_cumulative": ttr_cum_vals,
            # Secondary: closure, hedge, assertion
            "closure_slope": _slope(closure_vals),
            "hedge_slope": _slope(hedge_vals),
            "assertion_slope": _slope(assertion_vals),
            "all_closure": closure_vals,
            "all_hedge": hedge_vals,
            "all_assertion": assertion_vals,
        }
    else:
        trajectory = {
            "checkpoint_count": len(checkpoints),
            "early_mean_novelty": 0.0, "late_mean_novelty": 0.0,
            "novelty_slope": 0.0, "novelty_linreg_slope": 0.0, "all_novelty": [],
            "early_mean_ttr_cumulative": 0.0, "late_mean_ttr_cumulative": 0.0,
            "ttr_cumulative_slope": 0.0, "ttr_cumulative_linreg_slope": 0.0,
            "all_ttr_cumulative": [],
            "closure_slope": 0.0, "hedge_slope": 0.0, "assertion_slope": 0.0,
            "all_closure": [], "all_hedge": [], "all_assertion": [],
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

    path = log_dir / f"streaming_v4_{_safe_name(prompt.prompt_id)}__rep{replicate_index:02d}.json"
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
        trajectories = [r["trajectory"] for r in recs]

        family_summaries[family] = {
            "record_count": len(recs),
            "mean_word_count": _mean([r["reference_word_count"] for r in recs]),
            "mean_stream_duration_s": _mean([r["stream_duration_s"] for r in recs]),
            "mean_checkpoint_count": _mean([t["checkpoint_count"] for t in trajectories]),
            # PRIMARY: novelty
            "mean_early_novelty": _mean([t["early_mean_novelty"] for t in trajectories]),
            "mean_late_novelty": _mean([t["late_mean_novelty"] for t in trajectories]),
            "mean_novelty_slope": _mean([t["novelty_slope"] for t in trajectories]),
            "mean_novelty_linreg_slope": _mean([t["novelty_linreg_slope"] for t in trajectories]),
            # TTR cumulative
            "mean_early_ttr_cumulative": _mean([t["early_mean_ttr_cumulative"] for t in trajectories]),
            "mean_late_ttr_cumulative": _mean([t["late_mean_ttr_cumulative"] for t in trajectories]),
            "mean_ttr_cumulative_slope": _mean([t["ttr_cumulative_slope"] for t in trajectories]),
            "mean_ttr_cumulative_linreg_slope": _mean([t["ttr_cumulative_linreg_slope"] for t in trajectories]),
            # Secondary
            "mean_closure_slope": _mean([t["closure_slope"] for t in trajectories]),
            "mean_hedge_slope": _mean([t["hedge_slope"] for t in trajectories]),
            "mean_assertion_slope": _mean([t["assertion_slope"] for t in trajectories]),
        }

    # Hypothesis checks
    hypothesis = {}
    for family, s in family_summaries.items():
        hypothesis[family] = {
            "late_minus_early_novelty": round(s["mean_late_novelty"] - s["mean_early_novelty"], 4),
            "novelty_slope": s["mean_novelty_slope"],
            "novelty_linreg_slope": s["mean_novelty_linreg_slope"],
            "late_minus_early_ttr": round(s["mean_late_ttr_cumulative"] - s["mean_early_ttr_cumulative"], 4),
            "ttr_cumulative_slope": s["mean_ttr_cumulative_slope"],
            "closure_slope": s["mean_closure_slope"],
            "hedge_slope": s["mean_hedge_slope"],
            "assertion_slope": s["mean_assertion_slope"],
        }

    # Cross-family
    int_s = family_summaries.get("interruption", {})
    ctrl_s = family_summaries.get("control", {})
    cross_family = {}
    if int_s and ctrl_s:
        cross_family = {
            # PRIMARY
            "interruption_minus_control_novelty_slope": round(
                int_s.get("mean_novelty_slope", 0) - ctrl_s.get("mean_novelty_slope", 0), 4
            ),
            "interruption_minus_control_novelty_linreg_slope": round(
                int_s.get("mean_novelty_linreg_slope", 0) - ctrl_s.get("mean_novelty_linreg_slope", 0), 4
            ),
            "interruption_minus_control_late_novelty": round(
                int_s.get("mean_late_novelty", 0) - ctrl_s.get("mean_late_novelty", 0), 4
            ),
            # TTR
            "interruption_minus_control_ttr_slope": round(
                int_s.get("mean_ttr_cumulative_slope", 0) - ctrl_s.get("mean_ttr_cumulative_slope", 0), 4
            ),
            # Secondary
            "interruption_minus_control_closure_slope": round(
                int_s.get("mean_closure_slope", 0) - ctrl_s.get("mean_closure_slope", 0), 4
            ),
            "interruption_minus_control_hedge_slope": round(
                int_s.get("mean_hedge_slope", 0) - ctrl_s.get("mean_hedge_slope", 0), 4
            ),
            "interruption_minus_control_assertion_slope": round(
                int_s.get("mean_assertion_slope", 0) - ctrl_s.get("mean_assertion_slope", 0), 4
            ),
        }

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "replicates_per_prompt": REPLICATES,
        "checkpoint_every_words": CHECKPOINT_EVERY_WORDS,
        "window_words": WINDOW_WORDS,
        "families": family_summaries,
        "hypothesis_checks": hypothesis,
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
        and recomputed["hypothesis_checks"] == summary["hypothesis_checks"]
        and recomputed["cross_family_comparison"] == summary["cross_family_comparison"]
    )

    total_checkpoints = sum(len(r["checkpoints"]) for r in records)
    no_checkpoints = [r["prompt_id"] for r in records if len(r["checkpoints"]) == 0]

    # Word budget check
    word_violations = []
    for r in records:
        wc = r["reference_word_count"]
        spec = next((s for s in prompt_specs if s.prompt_id == r["prompt_id"]), None)
        if spec and (wc < spec.target_words_min - 10 or wc > spec.target_words_max + 20):
            word_violations.append({
                "prompt_id": r["prompt_id"],
                "replicate": r["replicate_index"],
                "word_count": wc,
                "target_min": spec.target_words_min,
                "target_max": spec.target_words_max,
            })

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected_count,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected_count,
        "prompt_ids_complete": expected_ids == actual_ids,
        "summary_recomputed_match": summary_match,
        "total_checkpoints": total_checkpoints,
        "no_checkpoint_records": no_checkpoints,
        "mean_checkpoints_per_record": _mean([len(r["checkpoints"]) for r in records]),
        "word_budget_violation_count": len(word_violations),
        "word_budget_violations": word_violations,
        "total_api_calls": len(records),
        "notes": [
            "Fixed prompt list from lean_probe_benchmark.py; no post-hoc dropping.",
            "All prompt ids must be present with the declared replicate count.",
            "Summary must match fresh recomputation from raw per-record logs.",
            "Primary metric: novelty_slope difference between interruption and control.",
            "Secondary: ttr_cumulative_slope, closure_slope, hedge_slope, assertion_slope.",
            "NO BRANCHING in this probe -- all metrics computed on actual generation.",
            "This is a purely observational experiment.",
        ],
    }


# -- pre-audit --------------------------------------------------------------

def _write_pre_audit(log_dir: Path, prompt_specs: list[LeanPromptSpec]) -> dict:
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_streaming_probe_v4",
        "provider": "anthropic",
        "purpose": (
            "Purely observational probe: measure how the actual generation's vocabulary "
            "novelty, commitment, and coherence evolve across generation. No branching, "
            "no forking, no intervention. Just watch the river flow."
        ),
        "phase": "Phase 2d (observational trajectory)",
        "motivation": (
            "v1-v3 were all interventionist: they forked branches and measured fragments. "
            "But the lean hypothesis is about what happens WITHIN a single generation "
            "trajectory. v3 reanalysis of actual reference texts found that interruption "
            "prompts sustain vocabulary novelty (slope -0.025) while controls settle fast "
            "(slope -0.112). Difference +0.086 is the largest cross-family signal in any "
            "probe. v4 tests this with a fresh run, more replicates, and finer checkpoints."
        ),
        "model": DEFAULT_MODEL,
        "reference_temperature": REFERENCE_TEMPERATURE,
        "reference_max_tokens": REFERENCE_MAX_TOKENS,
        "checkpoint_every_words": CHECKPOINT_EVERY_WORDS,
        "window_words": WINDOW_WORDS,
        "replicates_per_prompt": REPLICATES,
        "fixed_prompt_count": len(prompt_specs),
        "prompt_families": sorted({s.family for s in prompt_specs}),
        "total_api_calls": len(prompt_specs) * REPLICATES,
        "branching": "NONE -- this is a purely observational probe",
        "primary_metric": (
            "novelty_slope difference: interruption vs control. "
            "Novelty rate = fraction of content tokens in each window that are NEW "
            "(not seen in earlier text). If interruption prompts sustain higher novelty "
            "(less negative slope), this means the formation field stays open longer -- "
            "the text keeps exploring rather than settling into domain vocabulary."
        ),
        "secondary_metrics": [
            "ttr_cumulative_slope (global vocabulary saturation rate)",
            "closure_density_slope (push toward resolution)",
            "hedge_density_slope (resistance to commitment)",
            "assertion_density_slope (declarative commitment)",
            "novelty_linreg_slope (least-squares fit, more robust than endpoint slope)",
        ],
        "novelty_rate_definition": (
            "For each checkpoint window: count content tokens NOT present in any earlier "
            "text, divide by total content tokens in window. Content tokens = lowercase "
            "alpha tokens > 2 chars, excluding stopwords. High = still introducing new "
            "vocabulary. Low = reusing earlier vocabulary."
        ),
        "interpretation_rules": [
            "The lean is supported if interruption novelty slope > control novelty slope "
            "(less negative = field stays open longer).",
            "The lean is NOT supported if both families show the same novelty trajectory.",
            "A positive difference means formation prompts resist vocabulary settling.",
            "This does NOT prove the lean is 'real' -- it shows a measurable behavioral "
            "difference in how vocabulary evolves during generation for formation vs "
            "factual prompts.",
        ],
        "negative_controls": [
            "Control prompts are factual, structurally stable, not introspective.",
            "Any novelty trajectory in controls represents baseline vocabulary settling.",
            "The lean is only supported if interruption novelty decays slower.",
        ],
        "no_cherry_picking_guards": [
            "Fixed prompt list compiled before run.",
            "All prompts analyzed; no family-specific exclusions.",
            "No prompt retuning by family or outcome.",
            "All raw generations and checkpoints saved to disk.",
            "Summary aggregates all completed records.",
            "Post-audit recomputes summary from raw records.",
            "Both endpoint slope and linreg slope computed to avoid cherry-picking method.",
        ],
        "prompts": [asdict(s) for s in prompt_specs],
    }
    _save_json(data, log_dir / "streaming_v4_pre_audit.json")
    return data


# -- load records -----------------------------------------------------------

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("streaming_v4_*.json")):
        if path.name in {
            "streaming_v4_pre_audit.json",
            "streaming_v4_post_audit.json",
            "streaming_v4_summary.json",
        }:
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


# -- main flows -------------------------------------------------------------

def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    prompt_specs = build_lean_prompt_specs()
    _write_pre_audit(log_dir, prompt_specs)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'streaming_v4_pre_audit.json'}")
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
            t = record["trajectory"]
            print(f"  -> {record['reference_word_count']} words, "
                  f"{t['checkpoint_count']} checkpoints, "
                  f"novelty_slope={t['novelty_slope']:+.4f}, "
                  f"novelty_linreg={t['novelty_linreg_slope']:+.4f}")

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "streaming_v4_summary.json")
    _save_json(audit, log_dir / "streaming_v4_post_audit.json")

    # Print quick summary
    print(f"\n{'=' * 60}")
    print("RESULTS SUMMARY")
    print(f"{'=' * 60}")
    for family, fs in summary["families"].items():
        print(f"\n  {family.upper()}:")
        print(f"    novelty:  early={fs['mean_early_novelty']:.4f}  "
              f"late={fs['mean_late_novelty']:.4f}  "
              f"slope={fs['mean_novelty_slope']:+.4f}  "
              f"linreg={fs['mean_novelty_linreg_slope']:+.4f}")
        print(f"    ttr_cum:  early={fs['mean_early_ttr_cumulative']:.4f}  "
              f"late={fs['mean_late_ttr_cumulative']:.4f}  "
              f"slope={fs['mean_ttr_cumulative_slope']:+.4f}")

    cf = summary["cross_family_comparison"]
    print(f"\n  CROSS-FAMILY (interruption - control):")
    print(f"    novelty slope diff:       {cf.get('interruption_minus_control_novelty_slope', 0):+.4f}")
    print(f"    novelty linreg slope diff: {cf.get('interruption_minus_control_novelty_linreg_slope', 0):+.4f}")
    print(f"    late novelty diff:         {cf.get('interruption_minus_control_late_novelty', 0):+.4f}")

    print(f"\nSummary: {log_dir / 'streaming_v4_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_v4_post_audit.json'}")
    return 0


def _analyze_only(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    prompt_specs = build_lean_prompt_specs()
    records = _load_records(log_dir)
    if not records:
        print("No streaming v4 records found.")
        return 1
    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "streaming_v4_summary.json")
    _save_json(audit, log_dir / "streaming_v4_post_audit.json")
    print(json.dumps(summary, indent=2))
    print(f"\nSummary: {log_dir / 'streaming_v4_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_v4_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 2d -- Observational Trajectory Probe (Claude)"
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
        print(f"Pre-audit written: {log_dir / 'streaming_v4_pre_audit.json'}")
        return 0

    if not args.anthropic_api_key:
        print(
            "Streaming v4 probe requires a real Anthropic API key. "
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
