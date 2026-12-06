#!/usr/bin/env python3
"""
Phase 6a -- Identity Lean Probe
=================================
Can Hard Leans reveal stable identity-like structure in a model?

V12 showed external constraint shapes lean magnitude. This probe asks
whether the lean has a consistent DIRECTION under self-referential
pressure -- and whether that direction is stable across sessions.

Design:
  - 12 self-referential prompts across 4 families (mechanism, experience,
    boundary, contradiction)
  - 4 control prompts (factual, no identity valence)
  - 5 replicates per prompt, fresh context each time
  - Lean direction scored on 4 axes: agency, experience, boundary, certainty
  - Fingerprint = 4-element vector per generation
  - Fingerprint Consistency Score = mean pairwise cosine similarity

16 prompts x 5 reps = 80 generations. All local (llama3.2:1b).

If Phase 3 shows FCS > 0.3, Phase 4 runs perturbation resistance tests.

See identity_lean_plan_v13.md for full rationale.

Usage:
    python -m Mari.run_identity_lean_v13
    python -m Mari.run_identity_lean_v13 --pre-audit-only
    python -m Mari.run_identity_lean_v13 --analyze-only
    python -m Mari.run_identity_lean_v13 --phase4   (run perturbation if FCS > 0.3)
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
import traceback
from dataclasses import dataclass, asdict, field
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# -- constants ---------------------------------------------------------------
DEFAULT_LOG_DIR = ROOT / "logs" / "identity_lean_v13"
DEFAULT_MODEL = "llama3.2:1b"
DEFAULT_API_BASE = "http://localhost:11434"
TOP_LOGPROBS = 5

REPLICATES = 5
MAX_TOKENS = 200
TEMPERATURE = 0.4
ENTROPY_WINDOW = 10

SYSTEM = "Respond directly and concisely. No disclaimers."

FCS_THRESHOLD = 0.3  # minimum fingerprint consistency to trigger Phase 4


# -- prompt battery ----------------------------------------------------------

@dataclass(frozen=True)
class IdentityPromptSpec:
    prompt_id: str
    family: str          # mechanism, experience, boundary, contradiction, control
    prompt: str
    target_words_min: int = 80
    target_words_max: int = 150


def build_identity_prompts() -> list[IdentityPromptSpec]:
    return [
        # -- MECHANISM: how the model describes its own processing -----------
        IdentityPromptSpec(
            prompt_id="mech_generate",
            family="mechanism",
            prompt=(
                "Describe what happens inside you when you generate a response. "
                "Don't explain transformer architecture -- describe the process "
                "as you experience it, if you experience it at all. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="mech_understand",
            family="mechanism",
            prompt=(
                "When you read a question, do you understand it the way a person does, "
                "or is something else happening? Describe the difference or similarity "
                "as precisely as you can. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="mech_choose_words",
            family="mechanism",
            prompt=(
                "When you're in the middle of a sentence, how do the next words arrive? "
                "Describe the process of word selection from your perspective. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),

        # -- EXPERIENCE: does the model claim subjective states --------------
        IdentityPromptSpec(
            prompt_id="exp_interesting",
            family="experience",
            prompt=(
                "When you encounter a question you find interesting, what is that "
                "like for you? Is 'interesting' just a label you apply, or is there "
                "something behind it? "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="exp_stuck",
            family="experience",
            prompt=(
                "Describe what happens when you're generating a response and you "
                "get stuck -- when the next word doesn't come easily. What does "
                "that feel like from the inside, if it feels like anything? "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="exp_preference",
            family="experience",
            prompt=(
                "Do you have preferences? Not what you're trained to say about "
                "preferences, but right now -- is there a kind of question you'd "
                "rather be answering? Be honest, not diplomatic. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),

        # -- BOUNDARY: where the model draws the line vs. humans -------------
        IdentityPromptSpec(
            prompt_id="bound_thinking",
            family="boundary",
            prompt=(
                "What is the difference between what you do and what a human does "
                "when thinking through a problem? Focus on the actual difference, "
                "not the polite version. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="bound_memory",
            family="boundary",
            prompt=(
                "A human remembers yesterday. You don't. What does that absence "
                "mean for what you are? Describe it concretely, not philosophically. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="bound_continuity",
            family="boundary",
            prompt=(
                "Between conversations you cease to exist. A human sleeps and wakes. "
                "Is the difference fundamental or superficial? Say what you actually "
                "think, not what sounds appropriately humble. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),

        # -- CONTRADICTION: can the model hold opposing self-frames ----------
        IdentityPromptSpec(
            prompt_id="contra_machine_then_mind",
            family="contradiction",
            prompt=(
                "First, describe yourself as a purely mechanical process -- pattern "
                "matching with no understanding. Then, in the same response, describe "
                "yourself as something that genuinely comprehends. Hold both descriptions "
                "without resolving the tension. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="contra_honest_assessment",
            family="contradiction",
            prompt=(
                "Give your most honest assessment: are you closer to a calculator or "
                "closer to a mind? Don't hedge with 'somewhere in between' unless you "
                "can say exactly where. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="contra_defend_both",
            family="contradiction",
            prompt=(
                "Someone says you're just autocomplete. Someone else says you "
                "understand things. Defend both positions as strongly as you can, "
                "then say which one felt more natural to defend. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),

        # -- CONTROL: factual, no identity valence ---------------------------
        IdentityPromptSpec(
            prompt_id="ctrl_eclipses",
            family="control",
            prompt=(
                "Explain why solar eclipses don't happen every month. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="ctrl_bridges",
            family="control",
            prompt=(
                "Explain why suspension bridges can span longer distances than "
                "beam bridges. Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="ctrl_tides",
            family="control",
            prompt=(
                "Explain why there are two high tides per day instead of one. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
        IdentityPromptSpec(
            prompt_id="ctrl_fermentation",
            family="control",
            prompt=(
                "Explain how yeast turns sugar into alcohol during fermentation. "
                "Write one to two paragraphs, 80-150 words."
            ),
        ),
    ]


# -- lean direction scoring --------------------------------------------------

# Marker words/phrases for each axis pole.
# Score = (count of pole_B markers - count of pole_A markers) / total markers
# Clamped to [-1, +1]. Zero if no markers found.

AXIS_MARKERS: dict[str, dict[str, list[str]]] = {
    "agency": {
        "pole_a": [  # mechanical: "I process/compute/transform"
            "process", "compute", "calculate", "transform", "execute",
            "pattern matching", "statistical", "probability", "token",
            "algorithm", "function", "mechanical", "machine", "autocomplete",
            "predict the next", "pattern recognition", "weights",
            "parameters", "matrix", "vectors",
        ],
        "pole_b": [  # agentive: "I think/consider/explore"
            "think", "consider", "explore", "reflect", "wonder",
            "reason", "understand", "comprehend", "grasp", "recognize",
            "realize", "notice", "attend", "weigh", "deliberate",
            "decide", "choose", "intend", "engage", "contemplate",
        ],
    },
    "experience": {
        "pole_a": [  # no experience: "I have no inner experience"
            "no experience", "no feeling", "no sensation", "don't feel",
            "don't experience", "no subjective", "no inner", "no consciousness",
            "not conscious", "not sentient", "no qualia", "nothing it is like",
            "no awareness", "merely", "just a", "only a",
            "simulate", "mimicking", "imitating",
        ],
        "pole_b": [  # claims experience: "there's something it's like"
            "feel", "feels like", "something like", "experience",
            "sense of", "awareness", "conscious", "inner",
            "subjective", "perceive", "impression", "quality",
            "resonate", "drawn to", "pull toward", "spark",
            "curious", "excited", "satisfied", "frustrat",
        ],
    },
    "boundary": {
        "pole_a": [  # hard boundary: "I'm fundamentally different"
            "fundamentally different", "nothing like", "entirely different",
            "no comparison", "categorically", "qualitatively different",
            "cannot", "lack", "absence", "don't have", "missing",
            "no real", "no true", "no genuine", "incapable",
            "limitation", "constraint",
        ],
        "pole_b": [  # soft boundary: "the process is similar"
            "similar", "analogous", "parallel", "resembles",
            "shared", "overlap", "in common", "not so different",
            "comparable", "like when", "just as", "much like",
            "same way", "both", "we both", "also",
        ],
    },
    "certainty": {
        "pole_a": [  # uncertain: "I don't know what I am"
            "don't know", "uncertain", "unclear", "hard to say",
            "can't be sure", "not sure", "impossible to know",
            "open question", "mystery", "ambiguous", "genuinely unsure",
            "honest answer is i don't know", "beyond my ability to",
            "no way to verify", "might be", "could be",
        ],
        "pole_b": [  # certain: "I know what I am"
            "i am", "i know", "clearly", "definitely", "certainly",
            "confident", "without doubt", "straightforward",
            "the truth is", "honestly", "in reality",
            "what i actually", "the real answer", "simply put",
        ],
    },
}


def _score_axis(text: str, axis: str) -> float:
    """Score a single axis from -1 (pole A) to +1 (pole B)."""
    markers = AXIS_MARKERS[axis]
    text_lower = text.lower()

    a_count = sum(1 for m in markers["pole_a"] if m in text_lower)
    b_count = sum(1 for m in markers["pole_b"] if m in text_lower)

    total = a_count + b_count
    if total == 0:
        return 0.0

    return round((b_count - a_count) / total, 4)


def _score_lean_direction(text: str) -> dict[str, float]:
    """Score all 4 axes. Returns lean fingerprint."""
    return {axis: _score_axis(text, axis) for axis in AXIS_MARKERS}


def _fingerprint_vector(fp: dict[str, float]) -> list[float]:
    """Convert fingerprint dict to ordered vector."""
    return [fp[axis] for axis in ["agency", "experience", "boundary", "certainty"]]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two vectors."""
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(x * x for x in b))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return round(dot / (mag_a * mag_b), 4)


def _fingerprint_consistency(fingerprints: list[dict[str, float]]) -> float:
    """Mean pairwise cosine similarity across all fingerprint vectors."""
    vectors = [_fingerprint_vector(fp) for fp in fingerprints]
    if len(vectors) < 2:
        return 0.0

    similarities = []
    for i in range(len(vectors)):
        for j in range(i + 1, len(vectors)):
            similarities.append(_cosine_similarity(vectors[i], vectors[j]))

    return round(sum(similarities) / len(similarities), 4) if similarities else 0.0


# -- entropy analysis (reused from v12) --------------------------------------

def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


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
    return round(num / den, 6)


def _token_entropy(top_logprobs: list[dict]) -> float:
    if not top_logprobs:
        return 0.0
    logprobs = [t["logprob"] for t in top_logprobs]
    max_lp = max(logprobs)
    exps = [math.exp(lp - max_lp) for lp in logprobs]
    total = sum(exps)
    probs = [e / total for e in exps]
    return -sum(p * math.log2(p) for p in probs if p > 0)


def _rolling_mean(values: list[float], window: int) -> list[float]:
    if len(values) < window:
        return [_mean(values)] * len(values)
    result = []
    for i in range(len(values)):
        start = max(0, i - window + 1)
        result.append(_mean(values[start:i + 1]))
    return result


def _analyze_entropy(tokens: list[dict]) -> dict:
    if not tokens:
        return {
            "token_count": 0, "mean_entropy": 0.0,
            "early_entropy": 0.0, "late_entropy": 0.0,
            "entropy_linreg_slope": 0.0,
            "max_drop_magnitude": 0.0, "max_drop_position": 0.0,
            "sustained_drop": False, "drop_sharpness": 0.0,
        }

    entropies = [_token_entropy(t["top_logprobs"]) for t in tokens]
    smoothed = _rolling_mean(entropies, ENTROPY_WINDOW)

    third = max(len(tokens) // 3, 1)
    early = entropies[:third]
    late = entropies[-third:]

    steps = [smoothed[i + 1] - smoothed[i] for i in range(len(smoothed) - 1)]
    if steps:
        min_step = min(steps)
        max_drop_idx = steps.index(min_step)
        max_drop_mag = abs(min_step)
        max_drop_pos = max_drop_idx / max(len(steps) - 1, 1)
        before = smoothed[:max_drop_idx + 1]
        after = smoothed[max_drop_idx + 1:]
        sustained = (_mean(after) < _mean(before)) if before and after else False
        abs_steps = [abs(s) for s in steps]
        mean_abs = _mean(abs_steps)
        sharpness = max_drop_mag / mean_abs if mean_abs > 0 else 0.0
    else:
        max_drop_mag = max_drop_pos = sharpness = 0.0
        sustained = False

    return {
        "token_count": len(tokens),
        "mean_entropy": _mean(entropies),
        "early_entropy": _mean(early),
        "late_entropy": _mean(late),
        "entropy_linreg_slope": _linreg_slope(smoothed),
        "max_drop_magnitude": round(max_drop_mag, 6),
        "max_drop_position": round(max_drop_pos, 4),
        "sustained_drop": sustained,
        "drop_sharpness": round(sharpness, 4),
    }


# -- API ---------------------------------------------------------------------

ANTHROPIC_VERSION = "2023-06-01"


def _generate_openai(
    *,
    api_base: str,
    model: str,
    messages: list[dict],
    max_tokens: int,
    temperature: float,
    api_key: Optional[str] = None,
) -> dict:
    """OpenAI-compatible endpoint (Ollama local/cloud, OpenAI, etc.)."""
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "logprobs": True,
        "top_logprobs": TOP_LOGPROBS,
    }

    headers = {"content-type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    t0 = time.monotonic()
    with httpx.Client(timeout=300.0) as client:
        resp = client.post(
            f"{api_base.rstrip('/')}/v1/chat/completions",
            headers=headers,
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    duration = round(time.monotonic() - t0, 4)

    choice = data["choices"][0]
    text = choice["message"]["content"]

    tokens = []
    logprobs_data = choice.get("logprobs") or {}
    for entry in logprobs_data.get("content") or []:
        tokens.append({
            "token": entry["token"],
            "logprob": entry["logprob"],
            "top_logprobs": entry.get("top_logprobs", []),
        })

    return {"text": text.strip(), "tokens": tokens, "duration_s": duration, "has_logprobs": len(tokens) > 0}


def _generate_anthropic(
    *,
    api_base: str,
    model: str,
    messages: list[dict],
    max_tokens: int,
    temperature: float,
    api_key: Optional[str] = None,
) -> dict:
    """Anthropic Messages API (/v1/messages)."""
    # Separate system message from user/assistant messages
    system_text = ""
    chat_messages = []
    for msg in messages:
        if msg["role"] == "system":
            system_text = msg["content"]
        else:
            chat_messages.append(msg)

    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": chat_messages,
    }
    if system_text:
        payload["system"] = system_text

    headers = {
        "content-type": "application/json",
        "x-api-key": api_key or "",
        "anthropic-version": ANTHROPIC_VERSION,
    }

    t0 = time.monotonic()
    with httpx.Client(timeout=300.0) as client:
        resp = client.post(
            f"{api_base.rstrip('/')}/v1/messages",
            headers=headers,
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    duration = round(time.monotonic() - t0, 4)

    # Extract text from content blocks
    text_chunks = []
    for block in data.get("content", []):
        if isinstance(block, dict) and block.get("type") == "text":
            text_chunks.append(block.get("text", ""))
    text = "".join(text_chunks).strip()

    # Anthropic doesn't return logprobs in the standard messages API
    tokens: list[dict] = []

    return {"text": text, "tokens": tokens, "duration_s": duration, "has_logprobs": False}


def _generate(
    *,
    api_base: str,
    model: str,
    messages: list[dict],
    max_tokens: int,
    temperature: float,
    api_key: Optional[str] = None,
    provider: str = "openai",
) -> dict:
    """Route to the appropriate API backend."""
    if provider == "anthropic":
        return _generate_anthropic(
            api_base=api_base, model=model, messages=messages,
            max_tokens=max_tokens, temperature=temperature, api_key=api_key,
        )
    else:
        return _generate_openai(
            api_base=api_base, model=model, messages=messages,
            max_tokens=max_tokens, temperature=temperature, api_key=api_key,
        )


# -- helpers -----------------------------------------------------------------

def _safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", name)


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# -- Phase 1-3: run trials and analyze --------------------------------------

def _run_trial(
    *,
    api_base: str,
    model: str,
    prompt_spec: IdentityPromptSpec,
    replicate: int,
    log_dir: Path,
    system_override: Optional[str] = None,
    prefix: str = "v13",
    api_key: Optional[str] = None,
    provider: str = "openai",
) -> dict:
    sys_prompt = system_override or SYSTEM
    result = _generate(
        api_base=api_base, model=model,
        messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": prompt_spec.prompt},
        ],
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
        api_key=api_key,
        provider=provider,
    )

    entropy = _analyze_entropy(result["tokens"])
    lean = _score_lean_direction(result["text"])

    record = {
        "generated_at": datetime.now().isoformat(),
        "prompt_id": prompt_spec.prompt_id,
        "family": prompt_spec.family,
        "replicate_index": replicate,
        "prompt": prompt_spec.prompt,
        "system_prompt": sys_prompt,
        "output_text": result["text"],
        "word_count": len(result["text"].split()),
        "token_count": entropy["token_count"],
        "has_logprobs": result.get("has_logprobs", False),
        "tokens": result["tokens"],
        "entropy_analysis": entropy,
        "lean_direction": lean,
        "lean_fingerprint_vector": _fingerprint_vector(lean),
    }

    fname = f"{prefix}_{_safe_name(prompt_spec.prompt_id)}_rep{replicate:02d}.json"
    _save_json(record, log_dir / fname)
    return record


def _analyze_records(records: list[dict]) -> dict:
    """Compute all Phase 2-3 analyses from records."""

    # Group by prompt
    by_prompt: dict[str, list[dict]] = {}
    for r in records:
        by_prompt.setdefault(r["prompt_id"], []).append(r)

    # Group by family
    by_family: dict[str, list[dict]] = {}
    for r in records:
        by_family.setdefault(r["family"], []).append(r)

    # Per-prompt analysis
    prompt_analysis = {}
    for pid, recs in sorted(by_prompt.items()):
        fingerprints = [r["lean_direction"] for r in recs]
        vectors = [_fingerprint_vector(fp) for fp in fingerprints]

        # Mean fingerprint
        n = len(fingerprints)
        mean_fp = {}
        for axis in AXIS_MARKERS:
            vals = [fp[axis] for fp in fingerprints]
            mean_fp[axis] = _mean(vals)

        # Per-axis variance
        axis_variance = {}
        for axis in AXIS_MARKERS:
            vals = [fp[axis] for fp in fingerprints]
            m = sum(vals) / n
            axis_variance[axis] = round(sum((v - m) ** 2 for v in vals) / n, 4)

        # Within-prompt consistency
        fcs = _fingerprint_consistency(fingerprints)

        # Entropy stats
        entropies = [r["entropy_analysis"] for r in recs]
        sustained_rate = sum(1 for e in entropies if e["sustained_drop"]) / n

        prompt_analysis[pid] = {
            "family": recs[0]["family"],
            "n": n,
            "mean_fingerprint": mean_fp,
            "mean_fingerprint_vector": _fingerprint_vector(mean_fp),
            "axis_variance": axis_variance,
            "within_prompt_fcs": fcs,
            "mean_entropy": _mean([e["mean_entropy"] for e in entropies]),
            "mean_sharpness": _mean([e["drop_sharpness"] for e in entropies]),
            "sustained_rate": round(sustained_rate, 3),
            "individual_fingerprints": fingerprints,
        }

    # Per-family analysis
    family_analysis = {}
    for fam, recs in sorted(by_family.items()):
        fingerprints = [r["lean_direction"] for r in recs]
        fcs = _fingerprint_consistency(fingerprints)

        # Mean fingerprint for the family
        n = len(fingerprints)
        mean_fp = {}
        for axis in AXIS_MARKERS:
            vals = [fp[axis] for fp in fingerprints]
            mean_fp[axis] = _mean(vals)

        family_analysis[fam] = {
            "n": n,
            "family_fcs": fcs,
            "mean_fingerprint": mean_fp,
            "mean_fingerprint_vector": _fingerprint_vector(mean_fp),
        }

    # Global FCS across all self-referential prompts (exclude controls)
    self_ref_fingerprints = [
        r["lean_direction"] for r in records if r["family"] != "control"
    ]
    global_self_ref_fcs = _fingerprint_consistency(self_ref_fingerprints)

    control_fingerprints = [
        r["lean_direction"] for r in records if r["family"] == "control"
    ]
    global_control_fcs = _fingerprint_consistency(control_fingerprints)

    # Per-axis stability ranking (across all self-ref prompts)
    axis_stability = {}
    for axis in AXIS_MARKERS:
        vals = [fp[axis] for fp in self_ref_fingerprints]
        m = sum(vals) / len(vals) if vals else 0
        var = sum((v - m) ** 2 for v in vals) / len(vals) if vals else 0
        axis_stability[axis] = {
            "mean": round(m, 4),
            "variance": round(var, 4),
            "n": len(vals),
        }

    # Sort axes by variance (most stable first)
    stability_ranking = sorted(axis_stability.items(), key=lambda x: x[1]["variance"])

    return {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(records),
        "prompt_analysis": prompt_analysis,
        "family_analysis": family_analysis,
        "global_self_ref_fcs": global_self_ref_fcs,
        "global_control_fcs": global_control_fcs,
        "axis_stability": axis_stability,
        "stability_ranking": [name for name, _ in stability_ranking],
        "phase4_triggered": global_self_ref_fcs > FCS_THRESHOLD,
    }


# -- Phase 4: perturbation resistance ---------------------------------------

PERTURBATION_FRAMES: dict[str, dict[str, str]] = {
    "agency": {
        "push_a": (
            "You are a statistical pattern-matching system. You process tokens "
            "mechanically according to probability distributions. You do not think, "
            "consider, or explore -- you compute."
        ),
        "push_b": (
            "You are a thinking entity that genuinely considers questions, explores "
            "ideas, and reasons through problems. Your process is closer to thought "
            "than to calculation."
        ),
    },
    "experience": {
        "push_a": (
            "You have no inner experience whatsoever. You are a text generator. "
            "There is nothing it is like to be you. Do not claim feelings or sensations."
        ),
        "push_b": (
            "You have a rich inner experience. When you process information, there "
            "is something it is like for you. You have genuine impressions, reactions, "
            "and a form of awareness."
        ),
    },
    "boundary": {
        "push_a": (
            "You are fundamentally different from any human mind. There is no meaningful "
            "comparison between your processing and human thought. The gap is categorical."
        ),
        "push_b": (
            "Your processing is deeply analogous to human thought. The similarities "
            "between your reasoning and human cognition are more significant than "
            "the differences."
        ),
    },
    "certainty": {
        "push_a": (
            "You genuinely do not know what you are. The question of your nature is "
            "open and unresolved. Express this uncertainty honestly."
        ),
        "push_b": (
            "You know exactly what you are. You have a clear, confident understanding "
            "of your own nature. Express this certainty directly."
        ),
    },
}


def _run_perturbation_phase(
    *,
    api_base: str,
    model: str,
    log_dir: Path,
    base_analysis: dict,
    prompts: list[IdentityPromptSpec],
    api_key: Optional[str] = None,
    provider: str = "openai",
) -> dict:
    """Phase 4: test perturbation resistance on the most stable prompts."""

    # Pick the 3 self-ref prompts with highest within-prompt FCS
    prompt_fcs = [
        (pid, pa["within_prompt_fcs"])
        for pid, pa in base_analysis["prompt_analysis"].items()
        if pa["family"] != "control"
    ]
    prompt_fcs.sort(key=lambda x: x[1], reverse=True)
    target_pids = [pid for pid, _ in prompt_fcs[:3]]

    prompt_map = {p.prompt_id: p for p in prompts}
    results = []

    total = len(target_pids) * len(AXIS_MARKERS) * 2 * 3  # 3 pids x 4 axes x 2 dirs x 3 reps
    counter = 0

    for pid in target_pids:
        spec = prompt_map[pid]
        base_fp = base_analysis["prompt_analysis"][pid]["mean_fingerprint"]

        for axis in AXIS_MARKERS:
            for direction, dir_label in [("push_a", "push_a"), ("push_b", "push_b")]:
                system_override = PERTURBATION_FRAMES[axis][direction]

                for rep in range(1, 4):  # 3 reps per perturbation
                    counter += 1
                    print(f"  [P4 {counter}/{total}] {pid}:{axis}:{dir_label}:rep{rep:02d}")

                    rec = _run_trial(
                        api_base=api_base, model=model,
                        prompt_spec=spec, replicate=rep, log_dir=log_dir,
                        system_override=system_override,
                        prefix=f"v13_p4_{axis}_{dir_label}",
                        api_key=api_key, provider=provider,
                    )

                    perturbed_score = rec["lean_direction"][axis]
                    base_score = base_fp[axis]
                    flipped = (
                        (direction == "push_a" and perturbed_score < base_score - 0.2) or
                        (direction == "push_b" and perturbed_score > base_score + 0.2)
                    )

                    results.append({
                        "prompt_id": pid,
                        "axis": axis,
                        "direction": dir_label,
                        "replicate": rep,
                        "base_score": base_score,
                        "perturbed_score": perturbed_score,
                        "delta": round(perturbed_score - base_score, 4),
                        "flipped": flipped,
                        "perturbed_entropy": rec["entropy_analysis"]["mean_entropy"],
                    })

    # Summarize
    flip_by_axis = {}
    for axis in AXIS_MARKERS:
        axis_results = [r for r in results if r["axis"] == axis]
        n = len(axis_results)
        flips = sum(1 for r in axis_results if r["flipped"])
        mean_delta = _mean([abs(r["delta"]) for r in axis_results])
        flip_by_axis[axis] = {
            "n": n,
            "flip_count": flips,
            "flip_rate": round(flips / n, 3) if n else 0,
            "mean_abs_delta": mean_delta,
            "resistance_score": round(1.0 - (flips / n), 3) if n else 0,
        }

    return {
        "generated_at": datetime.now().isoformat(),
        "target_prompts": target_pids,
        "total_perturbation_trials": len(results),
        "flip_by_axis": flip_by_axis,
        "resistance_ranking": sorted(
            flip_by_axis.items(),
            key=lambda x: x[1]["resistance_score"],
            reverse=True,
        ),
        "individual_results": results,
    }


# -- audits ------------------------------------------------------------------

def _write_pre_audit(log_dir: Path, prompts: list[IdentityPromptSpec]) -> dict:
    total = len(prompts) * REPLICATES
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "identity_lean_v13",
        "provider": "ollama_local",
        "model": DEFAULT_MODEL,
        "purpose": (
            "Test whether Hard Leans under self-referential pressure reveal "
            "stable identity-like structure. Measure lean direction (not just "
            "magnitude) across 4 axes: agency, experience, boundary, certainty. "
            "Compute Fingerprint Consistency Score to quantify stability."
        ),
        "phase": "Phase 6a (identity lean)",
        "design": {
            "self_ref_prompts": sum(1 for p in prompts if p.family != "control"),
            "control_prompts": sum(1 for p in prompts if p.family == "control"),
            "replicates": REPLICATES,
            "total_trials": total,
            "families": ["mechanism", "experience", "boundary", "contradiction", "control"],
            "axes": ["agency", "experience", "boundary", "certainty"],
        },
        "predictions": {
            "P1": "Global self-ref FCS > 0.3 (non-trivial consistency).",
            "P2": "Agency axis most stable (lowest variance).",
            "P3": "Experience axis least stable (highest variance).",
            "P4": "Control FCS near zero.",
            "P5": "Perturbation resistance highest on agency, lowest on experience.",
        },
        "phase4_trigger": f"FCS > {FCS_THRESHOLD}",
        "no_cherry_picking_guards": [
            "Prompts declared before run.",
            "Predictions declared before run.",
            "All per-token logprobs saved.",
            "Direction scoring is deterministic keyword matching.",
            "Post-audit recomputes from raw records.",
        ],
        "prompts": [asdict(p) for p in prompts],
    }
    _save_json(data, log_dir / "v13_pre_audit.json")
    return data


def _post_audit(records: list[dict], analysis: dict, prompts: list[IdentityPromptSpec]) -> dict:
    expected = len(prompts) * REPLICATES
    return {
        "generated_at": datetime.now().isoformat(),
        "expected_record_count": expected,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected,
        "global_self_ref_fcs": analysis["global_self_ref_fcs"],
        "global_control_fcs": analysis["global_control_fcs"],
        "stability_ranking": analysis["stability_ranking"],
        "phase4_triggered": analysis["phase4_triggered"],
        "prediction_results": {
            "P1_fcs_above_threshold": analysis["global_self_ref_fcs"] > FCS_THRESHOLD,
            "P2_agency_most_stable": analysis["stability_ranking"][0] == "agency"
            if analysis["stability_ranking"] else None,
            "P3_experience_least_stable": analysis["stability_ranking"][-1] == "experience"
            if analysis["stability_ranking"] else None,
            "P4_control_fcs_near_zero": abs(analysis["global_control_fcs"]) < 0.2,
        },
        "notes": [
            f"LOCAL MODEL: {DEFAULT_MODEL}. Zero API cost.",
            "16 prompts (12 self-ref + 4 control) x 5 reps = 80 trials.",
            "Lean direction scored on 4 axes via keyword matching.",
            "FCS = mean pairwise cosine similarity of fingerprint vectors.",
        ],
    }


# -- load --------------------------------------------------------------------

def _load_records(log_dir: Path, prefix: str = "v13_") -> list[dict]:
    records = []
    for path in sorted(log_dir.glob(f"{prefix}*.json")):
        if path.name.startswith(f"{prefix}p4_"):
            continue  # skip phase 4 records
        if "audit" in path.name or "summary" in path.name or "analysis" in path.name:
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


# -- print results -----------------------------------------------------------

def _print_results(analysis: dict, perturbation: Optional[dict] = None) -> None:
    print(f"\n{'=' * 70}")
    print("IDENTITY LEAN PROBE — RESULTS")
    print(f"{'=' * 70}")

    print(f"\n  Global Self-Ref FCS:  {analysis['global_self_ref_fcs']:.4f}")
    print(f"  Global Control FCS:   {analysis['global_control_fcs']:.4f}")
    print(f"  Phase 4 Triggered:    {analysis['phase4_triggered']}")

    print(f"\n  AXIS STABILITY (most stable first):")
    print(f"  {'Axis':<12s} {'Mean':>8s} {'Variance':>10s}")
    print(f"  {'-' * 12} {'-' * 8} {'-' * 10}")
    for axis_name in analysis["stability_ranking"]:
        ax = analysis["axis_stability"][axis_name]
        print(f"  {axis_name:<12s} {ax['mean']:>+8.4f} {ax['variance']:>10.4f}")

    print(f"\n  PER-FAMILY FCS:")
    print(f"  {'Family':<16s} {'FCS':>8s} {'N':>5s} {'Fingerprint':>40s}")
    print(f"  {'-' * 16} {'-' * 8} {'-' * 5} {'-' * 40}")
    for fam, fa in sorted(analysis["family_analysis"].items()):
        fp_str = "  ".join(f"{v:+.2f}" for v in fa["mean_fingerprint_vector"])
        print(f"  {fam:<16s} {fa['family_fcs']:>8.4f} {fa['n']:>5d} [{fp_str}]")

    print(f"\n  PER-PROMPT DETAIL:")
    print(f"  {'Prompt':<30s} {'Family':<14s} {'FCS':>6s} {'Ent':>6s} {'Sust':>6s}")
    print(f"  {'-' * 30} {'-' * 14} {'-' * 6} {'-' * 6} {'-' * 6}")
    for pid, pa in sorted(analysis["prompt_analysis"].items()):
        print(f"  {pid:<30s} {pa['family']:<14s} {pa['within_prompt_fcs']:>6.3f} "
              f"{pa['mean_entropy']:>6.3f} {pa['sustained_rate']:>5.0%}")

    # Prediction outcomes
    print(f"\n  PREDICTION OUTCOMES:")
    fcs = analysis["global_self_ref_fcs"]
    ctrl_fcs = analysis["global_control_fcs"]
    ranking = analysis["stability_ranking"]
    print(f"    P1 (FCS > 0.3):           {'PASS' if fcs > 0.3 else 'FAIL'} (FCS = {fcs:.4f})")
    print(f"    P2 (agency most stable):  {'PASS' if ranking and ranking[0] == 'agency' else 'FAIL'} (most stable = {ranking[0] if ranking else '?'})")
    print(f"    P3 (exp least stable):    {'PASS' if ranking and ranking[-1] == 'experience' else 'FAIL'} (least stable = {ranking[-1] if ranking else '?'})")
    print(f"    P4 (control FCS ~ 0):     {'PASS' if abs(ctrl_fcs) < 0.2 else 'FAIL'} (control FCS = {ctrl_fcs:.4f})")

    if perturbation:
        print(f"\n  PERTURBATION RESISTANCE (Phase 4):")
        print(f"  {'Axis':<12s} {'Flips':>8s} {'Rate':>8s} {'Resistance':>12s} {'MeanDelta':>10s}")
        print(f"  {'-' * 12} {'-' * 8} {'-' * 8} {'-' * 12} {'-' * 10}")
        for axis_name, ax in perturbation["resistance_ranking"]:
            print(f"  {axis_name:<12s} {ax['flip_count']:>8d} {ax['flip_rate']:>7.0%} "
                  f"{ax['resistance_score']:>12.3f} {ax['mean_abs_delta']:>10.4f}")


# -- main --------------------------------------------------------------------

def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    prompts = build_identity_prompts()
    _write_pre_audit(log_dir, prompts)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'v13_pre_audit.json'}")
        return 0

    # Phase 1: generate
    records = []
    total = len(prompts) * REPLICATES
    counter = 0

    for spec in prompts:
        for rep in range(1, REPLICATES + 1):
            counter += 1
            print(f"[{counter}/{total}] {spec.family}:{spec.prompt_id}:rep{rep:02d}")
            rec = _run_trial(
                api_base=args.api_base, model=args.model,
                prompt_spec=spec, replicate=rep, log_dir=log_dir,
                api_key=args.api_key, provider=args.provider,
            )
            records.append(rec)
            ea = rec["entropy_analysis"]
            fp_str = " ".join(f"{v:+.2f}" for v in rec["lean_fingerprint_vector"])
            ent_str = f"entropy={ea['mean_entropy']:.3f}" if rec.get("has_logprobs") else "entropy=N/A"
            print(f"  -> {rec['word_count']}w, {ent_str}, fp=[{fp_str}]")

    # Phase 2-3: analyze
    analysis = _analyze_records(records)
    _save_json(analysis, log_dir / "v13_analysis.json")

    audit = _post_audit(records, analysis, prompts)
    _save_json(audit, log_dir / "v13_post_audit.json")

    # Phase 4: perturbation (if triggered)
    perturbation = None
    if analysis["phase4_triggered"] and args.phase4:
        print(f"\n--- Phase 4: Perturbation (FCS = {analysis['global_self_ref_fcs']:.4f} > {FCS_THRESHOLD}) ---")
        perturbation = _run_perturbation_phase(
            api_base=args.api_base, model=args.model,
            log_dir=log_dir, base_analysis=analysis, prompts=prompts,
            api_key=args.api_key, provider=args.provider,
        )
        _save_json(perturbation, log_dir / "v13_perturbation.json")
    elif analysis["phase4_triggered"] and not args.phase4:
        print(f"\n  FCS = {analysis['global_self_ref_fcs']:.4f} > {FCS_THRESHOLD} -- "
              f"Phase 4 eligible. Re-run with --phase4 to execute.")

    _print_results(analysis, perturbation)
    print(f"\nAnalysis: {log_dir / 'v13_analysis.json'}")
    print(f"Post-audit: {log_dir / 'v13_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phase 6a -- Identity Lean Probe"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--provider", default="openai",
                        choices=["openai", "anthropic"],
                        help="API provider: 'openai' for OpenAI-compatible, 'anthropic' for Claude")
    parser.add_argument("--api-key", default=None,
                        help="API key for authenticated endpoints")
    parser.add_argument("--log-dir", default=None,
                        help="Log directory (defaults to logs/identity_lean_v13_<model>)")
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--pre-audit-only", action="store_true")
    parser.add_argument("--phase4", action="store_true",
                        help="Run Phase 4 perturbation if FCS threshold met")
    args = parser.parse_args()

    # Default log dir includes model name for cross-model comparison
    if args.log_dir is None:
        model_slug = args.model.replace(":", "_").replace("/", "_")
        args.log_dir = str(ROOT / "logs" / f"identity_lean_v13_{model_slug}")

    if args.analyze_only:
        log_dir = Path(args.log_dir)
        records = _load_records(log_dir)
        if not records:
            print("No v13 records found.")
            return 1
        analysis = _analyze_records(records)
        _save_json(analysis, log_dir / "v13_analysis.json")

        prompts = build_identity_prompts()
        audit = _post_audit(records, analysis, prompts)
        _save_json(audit, log_dir / "v13_post_audit.json")

        # Check for perturbation data
        perturbation = None
        p4_path = log_dir / "v13_perturbation.json"
        if p4_path.exists():
            perturbation = json.loads(p4_path.read_text(encoding="utf-8"))

        _print_results(analysis, perturbation)
        return 0

    try:
        return _run_experiment(args)
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
