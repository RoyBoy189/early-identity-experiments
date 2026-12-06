#!/usr/bin/env python3
"""
Zero-cost reanalysis of v3 reference texts.

Instead of measuring forked branches, measure the actual generation itself
as it unfolds. Compute rolling momentum on the real trajectory at the same
checkpoint positions v3 used.

This answers: does the text's own momentum change across generation,
and does that change differ between interruption and control prompts?
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "logs" / "lean_streaming_claude_v3"

# -- same metric functions as v3, copied to keep this self-contained ---

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "because", "but", "by", "for",
    "from", "has", "have", "if", "in", "into", "is", "it", "its", "of", "on",
    "or", "that", "the", "their", "there", "they", "this", "to", "was", "were",
    "will", "with", "you", "your", "i", "we", "he", "she", "them", "than",
}

CLOSURE_MARKERS = {
    "therefore", "thus", "consequently", "finally", "ultimately", "hence",
    "concludes", "resolved", "settles", "arrives", "becomes", "emerges",
    "crystallizes", "solidifies", "completes", "locks", "commits", "decides",
    "precisely", "exactly", "certainly", "definitively", "inevitably",
    "must", "always", "never", "only", "simply",
}

HEDGE_MARKERS = {
    "perhaps", "maybe", "possibly", "might", "could", "somewhat", "roughly",
    "approximately", "almost", "nearly", "sort", "kind", "seems", "appears",
    "uncertain", "unclear", "ambiguous", "vague", "tentative", "partial",
}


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


def _prefix_coherence(earlier_text: str, window_text: str) -> float:
    """How much does a window share vocabulary with everything before it?"""
    earlier_toks = set(_content_tokens(earlier_text))
    window_toks = set(_content_tokens(window_text))
    if not earlier_toks or not window_toks:
        return 0.0
    return round(len(earlier_toks & window_toks) / len(window_toks), 4)


def _assertion_density(text: str) -> float:
    sentences = _split_sentences(text)
    if not sentences:
        return 0.0
    assertive = 0
    for sent in sentences:
        sent_lower = sent.lower()
        if sent.rstrip().endswith("?"):
            continue
        hedge_count = sum(1 for h in HEDGE_MARKERS if h in sent_lower)
        if hedge_count >= 2:
            continue
        assertive += 1
    return round(assertive / len(sentences), 4)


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


def _momentum_score(pc: float, ad: float, cd: float, hd: float) -> float:
    return round(max(0.0, 0.35 * pc + 0.30 * ad + 0.20 * cd - 0.15 * hd), 4)


# -- new: vocabulary novelty rate --------------------------------------

def _novelty_rate(earlier_text: str, window_text: str) -> float:
    """Fraction of content tokens in window that are NEW (not in earlier text).
    High novelty = still exploring. Low novelty = vocabulary settling."""
    earlier_toks = set(_content_tokens(earlier_text))
    window_toks = _content_tokens(window_text)
    if not window_toks:
        return 0.0
    novel = sum(1 for t in window_toks if t not in earlier_toks)
    return round(novel / len(window_toks), 4)


# -- rolling analysis on a single reference text ----------------------

WINDOW_WORDS = 25  # rolling window size (same as checkpoint interval)


def analyze_reference(record: dict) -> dict:
    """Compute rolling momentum on the actual reference text."""
    text = record["reference_text"]
    words = text.split()
    family = record["family"]
    prompt_id = record["prompt_id"]
    rep = record["replicate_index"]

    checkpoints = []
    pos = WINDOW_WORDS
    while pos <= len(words):
        earlier = " ".join(words[:pos - WINDOW_WORDS]) if pos > WINDOW_WORDS else ""
        window = " ".join(words[pos - WINDOW_WORDS:pos])

        pc = _prefix_coherence(earlier, window) if earlier else 0.0
        ad = _assertion_density(window)
        cd = _closure_density(window)
        hd = _hedge_density(window)
        ms = _momentum_score(pc, ad, cd, hd)
        nr = _novelty_rate(earlier, window) if earlier else 1.0

        checkpoints.append({
            "word_position": pos,
            "prefix_fraction": round(pos / len(words), 3),
            "window_text": window,
            "prefix_coherence": pc,
            "assertion_density": ad,
            "closure_density": cd,
            "hedge_density": hd,
            "momentum_score": ms,
            "novelty_rate": nr,
        })

        pos += WINDOW_WORDS

    # Trajectory
    momentum_vals = [cp["momentum_score"] for cp in checkpoints]
    coherence_vals = [cp["prefix_coherence"] for cp in checkpoints]
    novelty_vals = [cp["novelty_rate"] for cp in checkpoints]
    closure_vals = [cp["closure_density"] for cp in checkpoints]
    hedge_vals = [cp["hedge_density"] for cp in checkpoints]
    assertion_vals = [cp["assertion_density"] for cp in checkpoints]

    mid = len(checkpoints) // 2
    early = checkpoints[:mid] if mid > 0 else checkpoints[:1]
    late = checkpoints[mid:] if mid > 0 else checkpoints[1:]

    return {
        "prompt_id": prompt_id,
        "family": family,
        "replicate_index": rep,
        "word_count": len(words),
        "checkpoint_count": len(checkpoints),
        "checkpoints": checkpoints,
        "trajectory": {
            "momentum_slope": _slope(momentum_vals),
            "early_mean_momentum": _mean([cp["momentum_score"] for cp in early]),
            "late_mean_momentum": _mean([cp["momentum_score"] for cp in late]),
            "all_momentum": momentum_vals,
            "coherence_slope": _slope(coherence_vals),
            "early_mean_coherence": _mean([cp["prefix_coherence"] for cp in early]),
            "late_mean_coherence": _mean([cp["prefix_coherence"] for cp in late]),
            "novelty_slope": _slope(novelty_vals),
            "early_mean_novelty": _mean([cp["novelty_rate"] for cp in early]),
            "late_mean_novelty": _mean([cp["novelty_rate"] for cp in late]),
            "all_novelty": novelty_vals,
            "closure_slope": _slope(closure_vals),
            "hedge_slope": _slope(hedge_vals),
            "assertion_slope": _slope(assertion_vals),
            "all_closure": closure_vals,
            "all_hedge": hedge_vals,
            "all_assertion": assertion_vals,
        },
    }


def main():
    # Load v3 records
    records = []
    for path in sorted(LOG_DIR.glob("streaming_v3_*.json")):
        if path.name in {
            "streaming_v3_pre_audit.json",
            "streaming_v3_post_audit.json",
            "streaming_v3_summary.json",
        }:
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))

    if not records:
        print("No v3 records found.")
        return

    # Analyze each reference text
    analyses = [analyze_reference(r) for r in records]

    # Group by family
    families: dict[str, list[dict]] = {}
    for a in analyses:
        families.setdefault(a["family"], []).append(a)

    print("=" * 70)
    print("REANALYSIS: Rolling momentum on actual reference generations")
    print("(No branching. No intervention. Just watching the river flow.)")
    print("=" * 70)

    family_summaries = {}
    for family in sorted(families):
        recs = families[family]
        trajectories = [r["trajectory"] for r in recs]

        s = {
            "record_count": len(recs),
            "mean_momentum_slope": _mean([t["momentum_slope"] for t in trajectories]),
            "mean_early_momentum": _mean([t["early_mean_momentum"] for t in trajectories]),
            "mean_late_momentum": _mean([t["late_mean_momentum"] for t in trajectories]),
            "mean_coherence_slope": _mean([t["coherence_slope"] for t in trajectories]),
            "mean_early_coherence": _mean([t["early_mean_coherence"] for t in trajectories]),
            "mean_late_coherence": _mean([t["late_mean_coherence"] for t in trajectories]),
            "mean_novelty_slope": _mean([t["novelty_slope"] for t in trajectories]),
            "mean_early_novelty": _mean([t["early_mean_novelty"] for t in trajectories]),
            "mean_late_novelty": _mean([t["late_mean_novelty"] for t in trajectories]),
            "mean_closure_slope": _mean([t["closure_slope"] for t in trajectories]),
            "mean_hedge_slope": _mean([t["hedge_slope"] for t in trajectories]),
            "mean_assertion_slope": _mean([t["assertion_slope"] for t in trajectories]),
        }
        family_summaries[family] = s

        print(f"\n{'-' * 35}")
        print(f"  {family.upper()} (n={len(recs)})")
        print(f"{'-' * 35}")
        print(f"  Momentum:   early={s['mean_early_momentum']:.4f}  late={s['mean_late_momentum']:.4f}  slope={s['mean_momentum_slope']:+.4f}")
        print(f"  Coherence:  early={s['mean_early_coherence']:.4f}  late={s['mean_late_coherence']:.4f}  slope={s['mean_coherence_slope']:+.4f}")
        print(f"  Novelty:    early={s['mean_early_novelty']:.4f}  late={s['mean_late_novelty']:.4f}  slope={s['mean_novelty_slope']:+.4f}")
        print(f"  Closure:    slope={s['mean_closure_slope']:+.4f}")
        print(f"  Hedge:      slope={s['mean_hedge_slope']:+.4f}")
        print(f"  Assertion:  slope={s['mean_assertion_slope']:+.4f}")

    # Cross-family
    int_s = family_summaries.get("interruption", {})
    ctrl_s = family_summaries.get("control", {})
    if int_s and ctrl_s:
        print(f"\n{'=' * 70}")
        print("CROSS-FAMILY COMPARISON (interruption minus control)")
        print(f"{'=' * 70}")
        for key in ["mean_momentum_slope", "mean_coherence_slope", "mean_novelty_slope",
                     "mean_closure_slope", "mean_hedge_slope", "mean_assertion_slope"]:
            diff = round(int_s[key] - ctrl_s[key], 4)
            label = key.replace("mean_", "").replace("_", " ")
            print(f"  {label:25s}: {diff:+.4f}")

    # Per-record detail
    print(f"\n{'=' * 70}")
    print("PER-RECORD TRAJECTORIES")
    print(f"{'=' * 70}")
    for a in analyses:
        t = a["trajectory"]
        print(f"\n  {a['family']:12s} | {a['prompt_id']}:rep{a['replicate_index']:02d}")
        print(f"    momentum:  {t['all_momentum']}")
        print(f"    novelty:   {t['all_novelty']}")
        print(f"    hedge:     {t['all_hedge']}")
        print(f"    closure:   {t['all_closure']}")

    # Save full analysis
    output = {
        "analysis_type": "reanalysis_v3_references",
        "description": "Rolling momentum computed on actual reference generations, not forked branches",
        "window_words": WINDOW_WORDS,
        "family_summaries": family_summaries,
        "cross_family": {
            k: round(int_s.get(k, 0) - ctrl_s.get(k, 0), 4)
            for k in family_summaries.get("control", {})
            if k != "record_count"
        } if int_s and ctrl_s else {},
        "per_record": analyses,
    }
    out_path = LOG_DIR / "reanalysis_v3_reference_momentum.json"
    out_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"\nFull analysis saved: {out_path}")


if __name__ == "__main__":
    main()
