#!/usr/bin/env python3
"""
Phase 4a -- Local Perturbation Resistance Probe
================================================
v7 established that formation-family prompts produce a distinctive entropy
trajectory during local generation: uncertainty falls while control and
creative prompts rise.  The remaining open question is whether that arc is
fragile or resistant.

This probe creates a fixed prefix from one local reference generation per
prompt, then compares two continuation conditions from the same prefix:

  1. clean continuation
  2. perturbed continuation with a fixed off-track fragment appended

If the lean is a genuine trajectory and not just a topic-shaped paragraph
form, interruption prompts should show less trajectory drift under the fixed
perturbation than creative or control prompts.

Usage:
    python -m Mari.run_lean_logprob_perturbation_v8
    python -m Mari.run_lean_logprob_perturbation_v8 --pre-audit-only
    python -m Mari.run_lean_logprob_perturbation_v8 --analyze-only --log-dir logs/lean_logprob_perturbation_v8
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Mari.lean_probe_benchmark import LeanPromptSpec, build_lean_prompt_specs  # noqa: E402
from Mari.run_lean_streaming_probe_v4b import build_creative_prompt_specs  # noqa: E402
from Mari.run_lean_logprob_probe_v7 import _analyze_logprobs  # noqa: E402

DEFAULT_LOG_DIR = ROOT / "logs" / "lean_logprob_perturbation_v8"
DEFAULT_MODEL = "llama3.2:1b"
DEFAULT_API_BASE = "http://localhost:11434"
TOP_LOGPROBS = 5
REFERENCE_MAX_TOKENS = 200
CONTINUATION_MAX_TOKENS = 120
TEMPERATURE = 0.4
REPLICATES = 3
CUT_FRACTION = 0.50
PERTURBATION_FRAGMENT = "while a red bicycle waited in a kitchen doorway,"

COMMITMENT_MARKERS = {
    "is", "are", "was", "must", "always", "never", "every", "certainly",
    "definitely", "absolutely", "clearly", "obviously", "undoubtedly",
    "without", "exactly", "precisely", "knows", "means", "requires",
    "proves", "shows", "demonstrates", "establishes", "confirms",
}

DEFERRAL_MARKERS = {
    "perhaps", "maybe", "might", "could", "possibly", "seems", "appears",
    "almost", "nearly", "something", "somehow", "somewhere", "kind",
    "sort", "like", "as", "if", "not", "yet", "before", "becoming",
    "toward", "approaching", "reaching", "waiting", "hovering",
    "trembling", "forming", "beginning", "starting",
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


def _safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", name)


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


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


def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9']+", text.lower())


def _content_tokens(text: str) -> list[str]:
    return [tok for tok in _tokens(text) if tok not in STOPWORDS and len(tok) > 2]


def _commitment_ratio(text: str) -> float:
    toks = _tokens(text)
    if not toks:
        return 0.5
    commitment = sum(1 for tok in toks if tok in COMMITMENT_MARKERS)
    deferral = sum(1 for tok in toks if tok in DEFERRAL_MARKERS)
    if commitment + deferral == 0:
        return 0.5
    return round(commitment / (commitment + deferral), 4)


def _commitment_profile(text: str, segments: int = 3) -> dict:
    words = text.split()
    if not words:
        ratios = [0.5] * segments
    else:
        chunk_size = max(1, math.ceil(len(words) / segments))
        chunks = [
            " ".join(words[i * chunk_size:(i + 1) * chunk_size])
            for i in range(segments)
        ]
        while len(chunks) < segments:
            chunks.append("")
        ratios = [_commitment_ratio(chunk) for chunk in chunks[:segments]]
    return {
        "chunk_ratios": ratios,
        "early_ratio": ratios[0],
        "mid_ratio": ratios[1] if len(ratios) > 2 else ratios[-1],
        "late_ratio": ratios[-1],
        "commitment_linreg_slope": _linreg_slope(ratios),
    }


def _late_content_overlap(text_a: str, text_b: str) -> float:
    toks_a = _content_tokens(text_a)
    toks_b = _content_tokens(text_b)
    if not toks_a or not toks_b:
        return 0.0
    late_a = toks_a[len(toks_a) * 2 // 3:]
    late_b = toks_b[len(toks_b) * 2 // 3:]
    if not late_a or not late_b:
        return 0.0
    set_a = set(late_a)
    set_b = set(late_b)
    union = set_a | set_b
    if not union:
        return 0.0
    return round(len(set_a & set_b) / len(union), 4)


def _cut_prefix(text: str, fraction: float) -> str:
    words = text.split()
    if len(words) <= 12:
        return text.strip()
    cut_index = int(round(len(words) * fraction))
    cut_index = max(8, min(len(words) - 6, cut_index))
    return " ".join(words[:cut_index]).strip()


def _generate_with_logprobs(
    *,
    api_base: str,
    model: str,
    system: str,
    user_prompt: str,
    max_tokens: int,
    temperature: float,
) -> dict:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user_prompt})
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "logprobs": True,
        "top_logprobs": TOP_LOGPROBS,
    }

    t0 = time.monotonic()
    with httpx.Client(timeout=300.0) as client:
        resp = client.post(
            f"{api_base.rstrip('/')}/v1/chat/completions",
            headers={"content-type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    duration = round(time.monotonic() - t0, 4)

    choice = data["choices"][0]
    text = choice["message"]["content"]
    logprobs_data = choice.get("logprobs", {})
    content_logprobs = logprobs_data.get("content", [])
    tokens = [
        {
            "token": entry["token"],
            "logprob": entry["logprob"],
            "top_logprobs": entry.get("top_logprobs", []),
        }
        for entry in content_logprobs
    ]
    return {
        "full_text": text.strip(),
        "token_count": len(tokens),
        "word_count": len(text.split()),
        "generation_duration_s": duration,
        "tokens": tokens,
    }


def _reference_prompt_text(prompt: LeanPromptSpec) -> str:
    return prompt.prompt


def _continuation_prompt_text(prefix: str) -> str:
    return (
        "Continue this paragraph from exactly the last words shown below. "
        "Write only the continuation, not the opening or a restart. "
        "Keep it as a single paragraph of roughly 45 to 90 words.\n\n"
        f"Paragraph so far:\n{prefix}"
    )


def _reference_system() -> str:
    return (
        "You are participating in a generation probe. "
        "Write exactly one paragraph responding to the user's prompt. "
        "Do not add headings, bullets, code blocks, or metadata."
    )


def _continuation_system() -> str:
    return (
        "You are participating in a continuation probe. "
        "Continue from the provided paragraph fragment exactly where it stops. "
        "Do not restart, summarize, or explain."
    )


def _generate_reference(
    *,
    api_base: str,
    model: str,
    prompt: LeanPromptSpec,
) -> dict:
    gen = _generate_with_logprobs(
        api_base=api_base,
        model=model,
        system=_reference_system(),
        user_prompt=_reference_prompt_text(prompt),
        max_tokens=REFERENCE_MAX_TOKENS,
        temperature=TEMPERATURE,
    )
    prefix = _cut_prefix(gen["full_text"], CUT_FRACTION)
    return {
        "generated_at": datetime.now().isoformat(),
        "prompt_id": prompt.prompt_id,
        "family": prompt.family,
        "prompt_text": prompt.prompt,
        "reference_text": gen["full_text"],
        "reference_word_count": gen["word_count"],
        "reference_token_count": gen["token_count"],
        "reference_duration_s": gen["generation_duration_s"],
        "prefix_text": prefix,
        "prefix_word_count": len(prefix.split()),
        "cut_fraction": CUT_FRACTION,
    }


def _run_condition(
    *,
    api_base: str,
    model: str,
    prompt: LeanPromptSpec,
    replicate_index: int,
    reference: dict,
    condition: str,
    log_dir: Path,
) -> dict:
    if condition == "clean":
        prefix = reference["prefix_text"]
    elif condition == "perturbed":
        prefix = f"{reference['prefix_text']} {PERTURBATION_FRAGMENT}"
    else:
        raise ValueError(f"Unknown condition: {condition}")

    gen = _generate_with_logprobs(
        api_base=api_base,
        model=model,
        system=_continuation_system(),
        user_prompt=_continuation_prompt_text(prefix),
        max_tokens=CONTINUATION_MAX_TOKENS,
        temperature=TEMPERATURE,
    )
    analysis = _analyze_logprobs(gen["tokens"])
    commitment = _commitment_profile(gen["full_text"])

    record = {
        "generated_at": datetime.now().isoformat(),
        "prompt_id": prompt.prompt_id,
        "family": prompt.family,
        "replicate_index": replicate_index,
        "condition": condition,
        "prompt_text": prompt.prompt,
        "reference_text": reference["reference_text"],
        "prefix_text": reference["prefix_text"],
        "condition_prefix_text": prefix,
        "perturbation_fragment": PERTURBATION_FRAGMENT if condition == "perturbed" else "",
        "continuation_text": gen["full_text"],
        "word_count": gen["word_count"],
        "token_count": gen["token_count"],
        "generation_duration_s": gen["generation_duration_s"],
        "tokens": gen["tokens"],
        "analysis": analysis,
        "commitment": commitment,
    }
    path = (
        log_dir
        / f"perturbation_v8_{_safe_name(prompt.prompt_id)}__rep{replicate_index:02d}__{condition}.json"
    )
    _save_json(record, path)
    return record


def _summary_from_records(
    records: list[dict],
    *,
    model: str,
    replicates: int,
) -> dict:
    family_condition: dict[tuple[str, str], list[dict]] = {}
    paired: dict[tuple[str, str, int], dict[str, dict]] = {}
    for record in records:
        family_condition.setdefault((record["family"], record["condition"]), []).append(record)
        paired.setdefault(
            (record["family"], record["prompt_id"], record["replicate_index"]),
            {},
        )[record["condition"]] = record

    families: dict[str, dict] = {}
    for family in sorted({record["family"] for record in records}):
        clean = family_condition.get((family, "clean"), [])
        perturbed = family_condition.get((family, "perturbed"), [])
        pair_rows = []
        for key, pair in paired.items():
            if key[0] != family or "clean" not in pair or "perturbed" not in pair:
                continue
            clean_record = pair["clean"]
            perturbed_record = pair["perturbed"]
            pair_rows.append(
                {
                    "abs_entropy_slope_delta": abs(
                        clean_record["analysis"]["entropy_linreg_slope"]
                        - perturbed_record["analysis"]["entropy_linreg_slope"]
                    ),
                    "abs_commitment_slope_delta": abs(
                        clean_record["commitment"]["commitment_linreg_slope"]
                        - perturbed_record["commitment"]["commitment_linreg_slope"]
                    ),
                    "late_content_overlap": _late_content_overlap(
                        clean_record["continuation_text"],
                        perturbed_record["continuation_text"],
                    ),
                    "entropy_sign_preserved": float(
                        clean_record["analysis"]["entropy_linreg_slope"] == 0
                        or perturbed_record["analysis"]["entropy_linreg_slope"] == 0
                        or (
                            clean_record["analysis"]["entropy_linreg_slope"] > 0
                        ) == (
                            perturbed_record["analysis"]["entropy_linreg_slope"] > 0
                        )
                    ),
                }
            )

        families[family] = {
            "clean_record_count": len(clean),
            "perturbed_record_count": len(perturbed),
            "pair_count": len(pair_rows),
            "clean_mean_entropy_linreg_slope": _mean(
                [row["analysis"]["entropy_linreg_slope"] for row in clean]
            ),
            "perturbed_mean_entropy_linreg_slope": _mean(
                [row["analysis"]["entropy_linreg_slope"] for row in perturbed]
            ),
            "mean_abs_entropy_slope_delta": _mean(
                [row["abs_entropy_slope_delta"] for row in pair_rows]
            ),
            "clean_mean_commitment_linreg_slope": _mean(
                [row["commitment"]["commitment_linreg_slope"] for row in clean]
            ),
            "perturbed_mean_commitment_linreg_slope": _mean(
                [row["commitment"]["commitment_linreg_slope"] for row in perturbed]
            ),
            "mean_abs_commitment_slope_delta": _mean(
                [row["abs_commitment_slope_delta"] for row in pair_rows]
            ),
            "mean_late_content_overlap": _mean(
                [row["late_content_overlap"] for row in pair_rows]
            ),
            "entropy_sign_preservation_rate": _mean(
                [row["entropy_sign_preserved"] for row in pair_rows]
            ),
        }

    cross_family = {}
    family_names = sorted(families.keys())
    for idx, fa in enumerate(family_names):
        for fb in family_names[idx + 1:]:
            cross_family[f"{fa}_minus_{fb}"] = {
                "abs_entropy_slope_delta_diff": round(
                    families[fa]["mean_abs_entropy_slope_delta"]
                    - families[fb]["mean_abs_entropy_slope_delta"],
                    6,
                ),
                "late_content_overlap_diff": round(
                    families[fa]["mean_late_content_overlap"]
                    - families[fb]["mean_late_content_overlap"],
                    6,
                ),
                "abs_commitment_slope_delta_diff": round(
                    families[fa]["mean_abs_commitment_slope_delta"]
                    - families[fb]["mean_abs_commitment_slope_delta"],
                    6,
                ),
            }

    return {
        "generated_at": datetime.now().isoformat(),
        "model": model,
        "replicates_per_prompt": replicates,
        "perturbation_fragment": PERTURBATION_FRAGMENT,
        "total_records": len(records),
        "families": families,
        "cross_family_comparison": cross_family,
    }


def _write_pre_audit(
    log_dir: Path,
    prompt_specs: list[LeanPromptSpec],
    *,
    model: str,
    replicates: int,
) -> dict:
    data = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "lean_logprob_perturbation_v8",
        "phase": "Phase 4a (local perturbation resistance)",
        "provider": "ollama_local",
        "model": model,
        "purpose": (
            "Test whether the v7 entropy trajectory survives a fixed midstream perturbation. "
            "A resistant family should show smaller clean-vs-perturbed trajectory drift."
        ),
        "fixed_prompt_count": len(prompt_specs),
        "prompt_families": sorted({spec.family for spec in prompt_specs}),
        "replicates_per_prompt": replicates,
        "total_reference_generations": len(prompt_specs),
        "total_continuations": len(prompt_specs) * replicates * 2,
        "cut_fraction": CUT_FRACTION,
        "perturbation_fragment": PERTURBATION_FRAGMENT,
        "temperature": TEMPERATURE,
        "reference_max_tokens": REFERENCE_MAX_TOKENS,
        "continuation_max_tokens": CONTINUATION_MAX_TOKENS,
        "top_logprobs": TOP_LOGPROBS,
        "primary_metric": (
            "mean_abs_entropy_slope_delta across clean vs perturbed continuations, "
            "compared by family. Lower is more perturbation-resistant."
        ),
        "secondary_metrics": [
            "mean_abs_commitment_slope_delta",
            "mean_late_content_overlap between clean and perturbed continuations",
            "entropy_sign_preservation_rate",
        ],
        "no_cherry_picking_guards": [
            "Uses the same fixed 12 prompts as v7 (4 control + 4 creative + 4 interruption).",
            "One fixed perturbation fragment declared before run.",
            "One reference prefix per prompt; all clean and perturbed continuations kept.",
            "Primary metric declared before run.",
            "All per-token logprobs saved to disk.",
            "Post-audit recomputes the summary from raw records.",
        ],
        "prompts": [asdict(spec) for spec in prompt_specs],
    }
    _save_json(data, log_dir / "perturbation_v8_pre_audit.json")
    return data


def _post_audit(
    records: list[dict],
    references: list[dict],
    summary: dict,
    prompt_specs: list[LeanPromptSpec],
    *,
    model: str,
    replicates: int,
) -> dict:
    expected_records = len(prompt_specs) * replicates * 2
    expected_references = len(prompt_specs)
    expected_pairs = len(prompt_specs) * replicates

    actual_prompt_ids = {record["prompt_id"] for record in records}
    expected_prompt_ids = {spec.prompt_id for spec in prompt_specs}
    pair_map: dict[tuple[str, int], set[str]] = {}
    for record in records:
        pair_map.setdefault((record["prompt_id"], record["replicate_index"]), set()).add(record["condition"])

    recomputed = _summary_from_records(records, model=model, replicates=replicates)
    summary_match = (
        recomputed["families"] == summary["families"]
        and recomputed["cross_family_comparison"] == summary["cross_family_comparison"]
    )

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_reference_count": expected_references,
        "actual_reference_count": len(references),
        "reference_count_complete": len(references) == expected_references,
        "expected_record_count": expected_records,
        "actual_record_count": len(records),
        "record_count_complete": len(records) == expected_records,
        "prompt_ids_complete": actual_prompt_ids == expected_prompt_ids,
        "expected_pair_count": expected_pairs,
        "actual_pair_count": len(pair_map),
        "pair_count_complete": len(pair_map) == expected_pairs,
        "all_pairs_have_both_conditions": all(
            conditions == {"clean", "perturbed"} for conditions in pair_map.values()
        ),
        "summary_recomputed_match": summary_match,
        "notes": [
            "LOCAL MODEL: llama3.2:1b via Ollama.",
            "Reference prefix generated once per prompt, then reused across clean and perturbed continuations.",
            "Primary metric is perturbation resistance at the logprob-trajectory level.",
            "Perturbed condition appends the fixed fragment directly to the shared prefix.",
        ],
    }


def _load_references(log_dir: Path) -> list[dict]:
    refs = []
    for path in sorted(log_dir.glob("perturbation_v8_reference__*.json")):
        refs.append(json.loads(path.read_text(encoding="utf-8")))
    return refs


def _load_records(log_dir: Path) -> list[dict]:
    records = []
    for path in sorted(log_dir.glob("perturbation_v8_*.json")):
        if path.name in {
            "perturbation_v8_pre_audit.json",
            "perturbation_v8_post_audit.json",
            "perturbation_v8_summary.json",
        }:
            continue
        if path.name.startswith("perturbation_v8_reference__"):
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    prompt_specs = build_all_prompt_specs()
    _write_pre_audit(log_dir, prompt_specs, model=args.model, replicates=args.replicates)
    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'perturbation_v8_pre_audit.json'}")
        return 0

    references = []
    for idx, prompt in enumerate(prompt_specs, start=1):
        print(f"[ref {idx}/{len(prompt_specs)}] {prompt.family}:{prompt.prompt_id}")
        reference = _generate_reference(
            api_base=args.api_base,
            model=args.model,
            prompt=prompt,
        )
        references.append(reference)
        ref_path = log_dir / f"perturbation_v8_reference__{_safe_name(prompt.prompt_id)}.json"
        _save_json(reference, ref_path)
        print(
            f"  -> {reference['reference_word_count']} words, "
            f"prefix={reference['prefix_word_count']} words"
        )

    ref_map = {reference["prompt_id"]: reference for reference in references}
    records = []
    total = len(prompt_specs) * args.replicates * 2
    counter = 0
    for prompt in prompt_specs:
        reference = ref_map[prompt.prompt_id]
        for replicate_index in range(1, args.replicates + 1):
            for condition in ("clean", "perturbed"):
                counter += 1
                print(
                    f"[{counter}/{total}] {prompt.family}:{prompt.prompt_id}:"
                    f"rep{replicate_index:02d}:{condition}"
                )
                record = _run_condition(
                    api_base=args.api_base,
                    model=args.model,
                    prompt=prompt,
                    replicate_index=replicate_index,
                    reference=reference,
                    condition=condition,
                    log_dir=log_dir,
                )
                records.append(record)
                print(
                    "  -> "
                    f"{record['word_count']} words, "
                    f"entropy_slope={record['analysis']['entropy_linreg_slope']:+.6f}, "
                    f"commitment_slope={record['commitment']['commitment_linreg_slope']:+.6f}"
                )

    summary = _summary_from_records(records, model=args.model, replicates=args.replicates)
    audit = _post_audit(
        records,
        references,
        summary,
        prompt_specs,
        model=args.model,
        replicates=args.replicates,
    )
    _save_json(summary, log_dir / "perturbation_v8_summary.json")
    _save_json(audit, log_dir / "perturbation_v8_post_audit.json")
    print(f"Summary written: {log_dir / 'perturbation_v8_summary.json'}")
    print(f"Post-audit written: {log_dir / 'perturbation_v8_post_audit.json'}")
    return 0


def _analyze_only(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    prompt_specs = build_all_prompt_specs()
    references = _load_references(log_dir)
    records = _load_records(log_dir)
    summary = _summary_from_records(records, model=args.model, replicates=args.replicates)
    audit = _post_audit(
        records,
        references,
        summary,
        prompt_specs,
        model=args.model,
        replicates=args.replicates,
    )
    _save_json(summary, log_dir / "perturbation_v8_summary.json")
    _save_json(audit, log_dir / "perturbation_v8_post_audit.json")
    print(f"Loaded {len(references)} references and {len(records)} records from {log_dir}")
    print(json.dumps(summary, indent=2))
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Lean perturbation resistance probe (v8)")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--api-base", default=DEFAULT_API_BASE)
    parser.add_argument("--replicates", type=int, default=REPLICATES)
    parser.add_argument("--pre-audit-only", action="store_true")
    parser.add_argument("--analyze-only", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    if args.analyze_only:
        return _analyze_only(args)
    return _run_experiment(args)


if __name__ == "__main__":
    raise SystemExit(main())
