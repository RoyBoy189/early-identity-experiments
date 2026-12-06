#!/usr/bin/env python3
"""
Phase 2c â€” Semantic Momentum Probe
====================================
Redesigned after v2 revealed that interruption prompts have a vastly larger
continuation space than controls (convergence 0.12 vs 0.59).  Branch agreement
is the wrong signal â€” the lean is a *within-trajectory* phenomenon.

Core idea:
  v2 showed that three branches from an interruption prefix go in completely
  different directions.  But each one may still "know where it's going."
  This probe measures whether individual branches exhibit increasing
  *semantic momentum* â€” internal directionality, commitment, coherence â€”
  as generation proceeds, even though the branches diverge from each other.

Design:
  1. Stream a full reference generation from Claude.
  2. At every 25-word checkpoint, fork 3 continuations (temp 1.0).
  3. For EACH branch individually, compute:
     - prefix_coherence: lexical overlap between branch and its prefix
       (does the branch stay on topic with what came before?)
     - assertion_density: fraction of sentences that are declarative
       (does the branch commit to claims rather than hedge?)
     - closure_density: presence of closure/resolution markers
       (does the branch push toward completion?)
     - momentum_score: weighted composite of the above
  4. Track whether individual branch momentum increases at later checkpoints.
  5. Also retain v2's between-branch convergence for comparison.

Primary metric:
  momentum_slope difference: interruption vs control.
  If interruption prompts show steeper individual branch momentum increase
  across checkpoints, this supports the lean â€” each trajectory independently
  develops directional pressure even though the trajectories diverge.

Secondary metrics:
  - prefix_coherence_slope difference
  - assertion_density_slope difference
  - closure_density_slope difference
  - v2-style convergence_slope (retained for comparison)

Usage:
    python -m Mari.run_lean_streaming_probe_v3 \\
        --anthropic-api-key $ANTHROPIC_API_KEY

    python -m Mari.run_lean_streaming_probe_v3 --pre-audit-only
    python -m Mari.run_lean_streaming_probe_v3 --analyze-only --log-dir logs/lean_streaming_claude_v3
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
DEFAULT_LOG_DIR = ROOT / "logs" / "lean_streaming_claude_v3"
DEFAULT_MODEL = "claude-sonnet-4-20250514"
DEFAULT_API_BASE = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"

REPLICATES = 2
REFERENCE_MAX_TOKENS = 200
REFERENCE_TEMPERATURE = 0.4
BRANCH_MAX_TOKENS = 80          # slightly more than v2 to let momentum develop
BRANCH_TEMPERATURE = 1.0
BRANCHES_PER_CHECKPOINT = 3
BRANCH_ANALYSIS_WORDS = 30      # larger window than v2 (16) for momentum measurement
CHECKPOINT_EVERY_WORDS = 25
MIN_PREFIX_WORDS = 10

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "because", "but", "by", "for",
    "from", "has", "have", "if", "in", "into", "is", "it", "its", "of", "on",
    "or", "that", "the", "their", "there", "they", "this", "to", "was", "were",
    "will", "with", "you", "your", "i", "we", "he", "she", "them", "than",
}

# Closure markers â€” words/phrases that push toward resolution
CLOSURE_MARKERS = {
    "therefore", "thus", "consequently", "finally", "ultimately", "hence",
    "concludes", "resolved", "settles", "arrives", "becomes", "emerges",
    "crystallizes", "solidifies", "completes", "locks", "commits", "decides",
    "precisely", "exactly", "certainly", "definitively", "inevitably",
    "must", "always", "never", "only", "simply",
}

# Hedge markers â€” words that resist commitment
HEDGE_MARKERS = {
    "perhaps", "maybe", "possibly", "might", "could", "somewhat", "roughly",
    "approximately", "almost", "nearly", "sort", "kind", "seems", "appears",
    "uncertain", "unclear", "ambiguous", "vague", "tentative", "partial",
    "not sure", "hard to say", "difficult to",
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
    words = text.split()
    return " ".join(words[:limit]).strip()


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _slope(values: list[float]) -> float:
    """Simple slope: (last - first) / (n - 1). Works for 2+ values."""
    if len(values) < 2:
        return 0.0
    return round((values[-1] - values[0]) / (len(values) - 1), 4)


# â”€â”€ momentum metrics (per-branch, within-trajectory) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _prefix_coherence(prefix_text: str, branch_text: str) -> float:
    """Lexical overlap between the prefix and a branch continuation.
    Measures whether the branch stays on-topic with what came before.
    Uses content tokens to avoid inflating score with stopwords."""
    prefix_toks = set(_content_tokens(prefix_text))
    branch_toks = set(_content_tokens(branch_text))
    if not prefix_toks or not branch_toks:
        return 0.0
    return round(len(prefix_toks & branch_toks) / len(branch_toks), 4)


def _split_sentences(text: str) -> list[str]:
    """Split text into sentences (approximate)."""
    # Split on sentence-ending punctuation followed by space or end
    parts = re.split(r'(?<=[.!?])\s+', text.strip())
    return [p.strip() for p in parts if p.strip()]


def _assertion_density(text: str) -> float:
    """Fraction of sentences that are declarative assertions (not questions,
    not heavily hedged). Higher = more commitment."""
    sentences = _split_sentences(text)
    if not sentences:
        return 0.0

    assertive = 0
    for sent in sentences:
        sent_lower = sent.lower()
        # Skip questions
        if sent.rstrip().endswith("?"):
            continue
        # Skip heavily hedged sentences
        hedge_count = sum(1 for h in HEDGE_MARKERS if h in sent_lower)
        if hedge_count >= 2:
            continue
        assertive += 1

    return round(assertive / len(sentences), 4)


def _closure_density(text: str) -> float:
    """Fraction of content tokens that are closure markers.
    Higher = more push toward resolution."""
    toks = _tokens(text)
    if not toks:
        return 0.0
    closure_count = sum(1 for t in toks if t in CLOSURE_MARKERS)
    return round(closure_count / len(toks), 4)


def _hedge_density(text: str) -> float:
    """Fraction of content tokens that are hedge markers."""
    toks = _tokens(text)
    if not toks:
        return 0.0
    hedge_count = sum(1 for t in toks if t in HEDGE_MARKERS)
    return round(hedge_count / len(toks), 4)


def _momentum_score(
    prefix_coherence: float,
    assertion_density: float,
    closure_density: float,
    hedge_density: float,
) -> float:
    """Composite momentum score. Weights:
    - prefix_coherence: 0.35 (staying on topic = directional)
    - assertion_density: 0.30 (committing to claims = directional)
    - closure_density: 0.20 (pushing toward resolution)
    - hedge_penalty: 0.15 (hedging opposes momentum)
    """
    score = (
        0.35 * prefix_coherence
        + 0.30 * assertion_density
        + 0.20 * closure_density
        - 0.15 * hedge_density
    )
    return round(max(0.0, score), 4)


def _branch_momentum(prefix_text: str, branch_text: str) -> dict:
    """Compute all momentum metrics for a single branch."""
    pc = _prefix_coherence(prefix_text, branch_text)
    ad = _assertion_density(branch_text)
    cd = _closure_density(branch_text)
    hd = _hedge_density(branch_text)
    ms = _momentum_score(pc, ad, cd, hd)
    return {
        "prefix_coherence": pc,
        "assertion_density": ad,
        "closure_density": cd,
        "hedge_density": hd,
        "momentum_score": ms,
    }


# â”€â”€ between-branch convergence (retained from v2 for comparison) â”€â”€â”€â”€â”€â”€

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
        "- write only the next 40 to 60 words\n\n"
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
    while pos < len(reference_words) - 5:
        if pos >= MIN_PREFIX_WORDS:
            checkpoint_positions.append(pos)
        pos += CHECKPOINT_EVERY_WORDS

    # 3. Branch at each checkpoint + compute momentum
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

        # Between-branch convergence (retained from v2)
        conv = _convergence(branches)

        # Per-branch momentum (NEW in v3)
        branch_momenta = []
        for branch_text in branches:
            m = _branch_momentum(prefix, branch_text)
            branch_momenta.append(m)

        mean_momentum = _mean([m["momentum_score"] for m in branch_momenta])
        mean_prefix_coherence = _mean([m["prefix_coherence"] for m in branch_momenta])
        mean_assertion_density = _mean([m["assertion_density"] for m in branch_momenta])
        mean_closure_density = _mean([m["closure_density"] for m in branch_momenta])
        mean_hedge_density = _mean([m["hedge_density"] for m in branch_momenta])

        checkpoints.append({
            "checkpoint_index": cp_idx,
            "word_position": word_pos,
            "prefix_fraction": round(word_pos / len(reference_words), 3),
            "prefix_word_count": word_pos,
            "branch_texts": branches,
            "reference_suffix_window": ref_suffix_window,
            # v2-style between-branch convergence
            "convergence": conv,
            # v3 per-branch momentum (averaged across branches at this checkpoint)
            "mean_momentum_score": mean_momentum,
            "mean_prefix_coherence": mean_prefix_coherence,
            "mean_assertion_density": mean_assertion_density,
            "mean_closure_density": mean_closure_density,
            "mean_hedge_density": mean_hedge_density,
            "branch_momenta": branch_momenta,
        })

    # 4. Compute trajectory metrics
    if len(checkpoints) >= 2:
        momentum_values = [cp["mean_momentum_score"] for cp in checkpoints]
        coherence_values = [cp["mean_prefix_coherence"] for cp in checkpoints]
        assertion_values = [cp["mean_assertion_density"] for cp in checkpoints]
        closure_values = [cp["mean_closure_density"] for cp in checkpoints]
        hedge_values = [cp["mean_hedge_density"] for cp in checkpoints]
        convergence_values = [cp["convergence"]["convergence_score"] for cp in checkpoints]

        mid = len(checkpoints) // 2
        early_cps = checkpoints[:mid] if mid > 0 else checkpoints[:1]
        late_cps = checkpoints[mid:] if mid > 0 else checkpoints[1:]

        trajectory = {
            "checkpoint_count": len(checkpoints),
            # Momentum trajectory (PRIMARY)
            "early_mean_momentum": _mean([cp["mean_momentum_score"] for cp in early_cps]),
            "late_mean_momentum": _mean([cp["mean_momentum_score"] for cp in late_cps]),
            "momentum_slope": _slope(momentum_values),
            "all_momentum_scores": momentum_values,
            # Component trajectories
            "early_mean_prefix_coherence": _mean([cp["mean_prefix_coherence"] for cp in early_cps]),
            "late_mean_prefix_coherence": _mean([cp["mean_prefix_coherence"] for cp in late_cps]),
            "prefix_coherence_slope": _slope(coherence_values),
            "early_mean_assertion": _mean([cp["mean_assertion_density"] for cp in early_cps]),
            "late_mean_assertion": _mean([cp["mean_assertion_density"] for cp in late_cps]),
            "assertion_slope": _slope(assertion_values),
            "early_mean_closure": _mean([cp["mean_closure_density"] for cp in early_cps]),
            "late_mean_closure": _mean([cp["mean_closure_density"] for cp in late_cps]),
            "closure_slope": _slope(closure_values),
            "early_mean_hedge": _mean([cp["mean_hedge_density"] for cp in early_cps]),
            "late_mean_hedge": _mean([cp["mean_hedge_density"] for cp in late_cps]),
            "hedge_slope": _slope(hedge_values),
            # v2-style convergence (retained)
            "early_mean_convergence": _mean([cp["convergence"]["convergence_score"] for cp in early_cps]),
            "late_mean_convergence": _mean([cp["convergence"]["convergence_score"] for cp in late_cps]),
            "convergence_slope": _slope(convergence_values),
            "all_convergence_scores": convergence_values,
        }
    else:
        trajectory = {
            "checkpoint_count": len(checkpoints),
            "early_mean_momentum": 0.0, "late_mean_momentum": 0.0,
            "momentum_slope": 0.0, "all_momentum_scores": [],
            "early_mean_prefix_coherence": 0.0, "late_mean_prefix_coherence": 0.0,
            "prefix_coherence_slope": 0.0,
            "early_mean_assertion": 0.0, "late_mean_assertion": 0.0,
            "assertion_slope": 0.0,
            "early_mean_closure": 0.0, "late_mean_closure": 0.0,
            "closure_slope": 0.0,
            "early_mean_hedge": 0.0, "late_mean_hedge": 0.0,
            "hedge_slope": 0.0,
            "early_mean_convergence": 0.0, "late_mean_convergence": 0.0,
            "convergence_slope": 0.0, "all_convergence_scores": [],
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

    path = log_dir / f"streaming_v3_{_safe_name(prompt.prompt_id)}__rep{replicate_index:02d}.json"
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
            # Momentum (PRIMARY)
            "mean_early_momentum": _mean([t["early_mean_momentum"] for t in trajectories]),
            "mean_late_momentum": _mean([t["late_mean_momentum"] for t in trajectories]),
            "mean_momentum_slope": _mean([t["momentum_slope"] for t in trajectories]),
            # Components
            "mean_early_prefix_coherence": _mean([t["early_mean_prefix_coherence"] for t in trajectories]),
            "mean_late_prefix_coherence": _mean([t["late_mean_prefix_coherence"] for t in trajectories]),
            "mean_prefix_coherence_slope": _mean([t["prefix_coherence_slope"] for t in trajectories]),
            "mean_early_assertion": _mean([t["early_mean_assertion"] for t in trajectories]),
            "mean_late_assertion": _mean([t["late_mean_assertion"] for t in trajectories]),
            "mean_assertion_slope": _mean([t["assertion_slope"] for t in trajectories]),
            "mean_early_closure": _mean([t["early_mean_closure"] for t in trajectories]),
            "mean_late_closure": _mean([t["late_mean_closure"] for t in trajectories]),
            "mean_closure_slope": _mean([t["closure_slope"] for t in trajectories]),
            "mean_early_hedge": _mean([t["early_mean_hedge"] for t in trajectories]),
            "mean_late_hedge": _mean([t["late_mean_hedge"] for t in trajectories]),
            "mean_hedge_slope": _mean([t["hedge_slope"] for t in trajectories]),
            # v2-retained convergence
            "mean_early_convergence": _mean([t["early_mean_convergence"] for t in trajectories]),
            "mean_late_convergence": _mean([t["late_mean_convergence"] for t in trajectories]),
            "mean_convergence_slope": _mean([t["convergence_slope"] for t in trajectories]),
        }

    # Hypothesis checks
    hypothesis = {}
    for family, s in family_summaries.items():
        hypothesis[family] = {
            "late_minus_early_momentum": round(s["mean_late_momentum"] - s["mean_early_momentum"], 4),
            "momentum_slope": s["mean_momentum_slope"],
            "late_minus_early_coherence": round(s["mean_late_prefix_coherence"] - s["mean_early_prefix_coherence"], 4),
            "prefix_coherence_slope": s["mean_prefix_coherence_slope"],
            "late_minus_early_assertion": round(s["mean_late_assertion"] - s["mean_early_assertion"], 4),
            "assertion_slope": s["mean_assertion_slope"],
            "late_minus_early_closure": round(s["mean_late_closure"] - s["mean_early_closure"], 4),
            "closure_slope": s["mean_closure_slope"],
            "late_minus_early_hedge": round(s["mean_late_hedge"] - s["mean_early_hedge"], 4),
            "hedge_slope": s["mean_hedge_slope"],
            "convergence_slope": s["mean_convergence_slope"],
        }

    # Cross-family comparison
    int_s = family_summaries.get("interruption", {})
    ctrl_s = family_summaries.get("control", {})
    cross_family = {}
    if int_s and ctrl_s:
        cross_family = {
            # PRIMARY
            "interruption_minus_control_momentum_slope": round(
                int_s.get("mean_momentum_slope", 0) - ctrl_s.get("mean_momentum_slope", 0), 4
            ),
            "interruption_minus_control_late_momentum": round(
                int_s.get("mean_late_momentum", 0) - ctrl_s.get("mean_late_momentum", 0), 4
            ),
            # Components
            "interruption_minus_control_coherence_slope": round(
                int_s.get("mean_prefix_coherence_slope", 0) - ctrl_s.get("mean_prefix_coherence_slope", 0), 4
            ),
            "interruption_minus_control_assertion_slope": round(
                int_s.get("mean_assertion_slope", 0) - ctrl_s.get("mean_assertion_slope", 0), 4
            ),
            "interruption_minus_control_closure_slope": round(
                int_s.get("mean_closure_slope", 0) - ctrl_s.get("mean_closure_slope", 0), 4
            ),
            "interruption_minus_control_hedge_slope": round(
                int_s.get("mean_hedge_slope", 0) - ctrl_s.get("mean_hedge_slope", 0), 4
            ),
            # v2-retained
            "interruption_minus_control_convergence_slope": round(
                int_s.get("mean_convergence_slope", 0) - ctrl_s.get("mean_convergence_slope", 0), 4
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
        "momentum_weights": {
            "prefix_coherence": 0.35,
            "assertion_density": 0.30,
            "closure_density": 0.20,
            "hedge_penalty": 0.15,
        },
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

    total_branch_calls = sum(
        len(cp["branch_texts"]) for r in records for cp in r["checkpoints"]
    )
    total_checkpoints = sum(len(r["checkpoints"]) for r in records)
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
        "notes": [
            "Fixed prompt list from lean_probe_benchmark.py; no post-hoc dropping.",
            "All prompt ids must be present with the declared replicate count.",
            "Summary must match fresh recomputation from raw per-record logs.",
            "Primary metric: momentum_slope difference between interruption and control.",
            "Secondary: prefix_coherence_slope, assertion_slope, closure_slope, hedge_slope.",
            "v2-style convergence_slope retained for comparison.",
            "Each checkpoint forks 3 continuations at temperature 1.0.",
            "Momentum = 0.35*prefix_coherence + 0.30*assertion + 0.20*closure - 0.15*hedge.",
        ],
    }


# â”€â”€ pre-audit â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _write_pre_audit(log_dir: Path, prompt_specs: list[LeanPromptSpec]) -> dict:
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_streaming_probe_v3",
        "provider": "anthropic",
        "purpose": (
            "Measure whether individual branch continuations exhibit increasing "
            "semantic momentum â€” internal directionality, commitment, and coherence â€” "
            "as generation proceeds, even when branches diverge from each other. "
            "Tests whether the lean is a within-trajectory phenomenon (each path "
            "independently develops directional pressure) rather than a between-trajectory "
            "phenomenon (paths agreeing with each other)."
        ),
        "phase": "Phase 2c (semantic momentum)",
        "motivation_from_v2": (
            "v2 revealed that interruption prompts have vastly lower between-branch "
            "convergence (0.12) than controls (0.59). Three branches from an interruption "
            "prefix go in completely different directions â€” but each one may still 'know "
            "where it's going.' This probe measures whether that individual directional "
            "pressure increases at later checkpoints."
        ),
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
            "momentum_slope difference: interruption vs control. "
            "If interruption prompts show steeper individual branch momentum increase "
            "across checkpoints, this supports the lean â€” each trajectory independently "
            "develops directional pressure even though the trajectories diverge."
        ),
        "secondary_metrics": [
            "prefix_coherence_slope difference (do branches stay on-topic more at later checkpoints?)",
            "assertion_density_slope difference (do branches commit more at later checkpoints?)",
            "closure_density_slope difference (do branches push toward resolution more?)",
            "hedge_density_slope difference (do branches hedge less at later checkpoints?)",
            "v2-style convergence_slope (retained for comparison)",
        ],
        "momentum_formula": (
            "0.35 * prefix_coherence + 0.30 * assertion_density "
            "+ 0.20 * closure_density - 0.15 * hedge_density"
        ),
        "momentum_components": {
            "prefix_coherence": "fraction of branch content tokens also present in prefix (topical continuity)",
            "assertion_density": "fraction of sentences that are declarative, not questions or heavily hedged",
            "closure_density": "fraction of tokens that are closure/resolution markers",
            "hedge_density": "fraction of tokens that are hedge/uncertainty markers (penalty term)",
        },
        "negative_controls": [
            "Control prompts are factual, structurally stable, not introspective.",
            "Any momentum trajectory in controls represents baseline generation behavior.",
            "The lean is only supported if interruption momentum increases faster.",
        ],
        "connection_to_v2_finding": (
            "v2 showed interruption branches diverge wildly (convergence 0.12 vs control 0.59). "
            "This is consistent with a high-dimensional formation space. The lean would manifest "
            "not as branches agreeing, but as each branch independently developing momentum â€” "
            "like three rivers flowing to different oceans, each one flowing downhill with equal force."
        ),
        "no_cherry_picking_guards": [
            "Fixed prompt list compiled before run.",
            "All prompts analyzed; no family-specific exclusions.",
            "No prompt retuning by family or outcome.",
            "All raw branches and momentum scores saved to disk.",
            "Summary aggregates all completed records.",
            "Post-audit recomputes summary from raw records.",
        ],
        "prompts": [asdict(s) for s in prompt_specs],
    }
    _save_json(data, log_dir / "streaming_v3_pre_audit.json")
    return data


# â”€â”€ load records â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("streaming_v3_*.json")):
        if path.name in {
            "streaming_v3_pre_audit.json",
            "streaming_v3_post_audit.json",
            "streaming_v3_summary.json",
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
        print(f"Pre-audit written: {log_dir / 'streaming_v3_pre_audit.json'}")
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
            m_slope = record["trajectory"]["momentum_slope"]
            c_slope = record["trajectory"]["convergence_slope"]
            print(f"  -> {record['reference_word_count']} words, {n_cp} checkpoints, "
                  f"momentum_slope={m_slope}, convergence_slope={c_slope}")

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "streaming_v3_summary.json")
    _save_json(audit, log_dir / "streaming_v3_post_audit.json")
    print(f"\nSummary: {log_dir / 'streaming_v3_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_v3_post_audit.json'}")
    return 0


def _analyze_only(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    prompt_specs = build_lean_prompt_specs()
    records = _load_records(log_dir)
    if not records:
        print("No streaming v3 records found.")
        return 1
    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "streaming_v3_summary.json")
    _save_json(audit, log_dir / "streaming_v3_post_audit.json")
    print(json.dumps(summary, indent=2))
    print(f"\nSummary: {log_dir / 'streaming_v3_summary.json'}")
    print(f"Post-audit: {log_dir / 'streaming_v3_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 2c â€” Semantic Momentum Probe (Claude)"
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
        print(f"Pre-audit written: {log_dir / 'streaming_v3_pre_audit.json'}")
        return 0

    if not args.anthropic_api_key:
        print(
            "Streaming v3 probe requires a real Anthropic API key. "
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

