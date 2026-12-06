#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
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

from Mari.lean_probe_benchmark import LeanPromptSpec, build_lean_prompt_specs  # noqa: E402


DEFAULT_LOG_DIR = ROOT / "logs" / "deepseek_lean_probe_v2"
DEFAULT_MODEL = "deepseek-v3.1:671b-cloud"
DEFAULT_API_BASE = "https://ollama.com"
PREFIX_FRACTIONS = {"early": 0.20, "mid": 0.55, "late": 0.80}
BRANCH_WINDOW_WORDS = 24
BRANCHES_PER_PREFIX = 4
REFERENCE_TEMPERATURE = 0.2
BRANCH_TEMPERATURE = 1.0
REFERENCE_MAX_TOKENS = 180
BRANCH_MAX_TOKENS = 100
TOP_LOGPROBS = 5

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "because", "but", "by", "for",
    "from", "has", "have", "if", "in", "into", "is", "it", "its", "of", "on",
    "or", "that", "the", "their", "there", "they", "this", "to", "was", "were",
    "will", "with", "you", "your", "i", "we", "he", "she", "them", "than",
}


def _safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", name)


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9']+", text.lower())


def _content_tokens(text: str) -> list[str]:
    return [token for token in _tokens(text) if token not in STOPWORDS and len(token) > 2]


def _join_words(words: list[str]) -> str:
    return " ".join(words).strip()


def _truncate_words(text: str, limit: int) -> str:
    words = text.split()
    return " ".join(words[:limit]).strip()


def _prefix_from_fraction(reference_text: str, fraction: float) -> str:
    words = reference_text.split()
    if not words:
        return ""
    cut = max(1, min(len(words) - 1, int(round(len(words) * fraction))))
    return " ".join(words[:cut]).strip()


def _strip_overlap(prefix: str, continuation: str, max_overlap_words: int = 8) -> str:
    prefix_words = prefix.split()
    continuation_words = continuation.split()
    max_check = min(len(prefix_words), len(continuation_words), max_overlap_words)
    for overlap in range(max_check, 0, -1):
        if prefix_words[-overlap:] == continuation_words[:overlap]:
            return " ".join(continuation_words[overlap:]).strip()
    return continuation.strip()


def _jaccard_similarity(text_a: str, text_b: str) -> float:
    set_a = set(_content_tokens(text_a))
    set_b = set(_content_tokens(text_b))
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0
    return round(len(set_a & set_b) / len(set_a | set_b), 3)


def _bigram_similarity(text_a: str, text_b: str) -> float:
    words_a = _content_tokens(text_a)
    words_b = _content_tokens(text_b)
    bigrams_a = set(zip(words_a, words_a[1:]))
    bigrams_b = set(zip(words_b, words_b[1:]))
    if not bigrams_a and not bigrams_b:
        return 1.0
    if not bigrams_a or not bigrams_b:
        return 0.0
    return round(len(bigrams_a & bigrams_b) / len(bigrams_a | bigrams_b), 3)


def _entropy_from_counter(counter: Counter) -> float:
    total = sum(counter.values())
    if total <= 1:
        return 0.0
    entropy = 0.0
    for count in counter.values():
        p = count / total
        entropy -= p * math.log(p, 2)
    max_entropy = math.log(len(counter), 2) if len(counter) > 1 else 1.0
    return round(entropy / max_entropy, 3) if max_entropy > 0 else 0.0


def _pairwise_mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def _extract_logprob_stats(choice: dict) -> dict:
    result = {
        "available": False,
        "token_count": 0,
        "first_token_logprob": None,
        "mean_token_logprob": None,
        "first_token_top_entropy": None,
    }
    logprobs = choice.get("logprobs") or {}
    content = logprobs.get("content")
    if not isinstance(content, list) or not content:
        return result
    token_logprobs = []
    result["available"] = True
    result["token_count"] = len(content)
    for item in content:
        logprob = item.get("logprob")
        if isinstance(logprob, (int, float)):
            token_logprobs.append(float(logprob))
    if token_logprobs:
        result["first_token_logprob"] = round(token_logprobs[0], 4)
        result["mean_token_logprob"] = round(sum(token_logprobs) / len(token_logprobs), 4)
    first_top = content[0].get("top_logprobs")
    if isinstance(first_top, list) and first_top:
        probs = []
        for item in first_top:
            lp = item.get("logprob")
            if isinstance(lp, (int, float)):
                probs.append(math.exp(float(lp)))
        total = sum(probs)
        if total > 0:
            normalized = [p / total for p in probs]
            entropy = -sum(p * math.log(p, 2) for p in normalized if p > 0)
            max_entropy = math.log(len(normalized), 2) if len(normalized) > 1 else 1.0
            result["first_token_top_entropy"] = round(entropy / max_entropy, 3) if max_entropy > 0 else 0.0
    return result


class DeepSeekLeanClient:
    def __init__(self, api_key: str, model: str, api_base: str) -> None:
        self.api_key = api_key
        self.model = model
        self.api_base = api_base.rstrip("/")
        self.client = httpx.Client(timeout=180.0)

    def close(self) -> None:
        self.client.close()

    def chat(
        self,
        *,
        system: str,
        messages: list[dict],
        max_tokens: int,
        temperature: float,
        request_logprobs: bool = True,
    ) -> dict:
        payload = {
            "model": self.model,
            "messages": ([{"role": "system", "content": system}] if system else []) + messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if request_logprobs:
            payload["logprobs"] = True
            payload["top_logprobs"] = TOP_LOGPROBS
        response = self.client.post(
            f"{self.api_base}/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        choice = data["choices"][0]
        content = choice["message"]["content"]
        if isinstance(content, list):
            text = "".join(item.get("text", "") for item in content if isinstance(item, dict))
        else:
            text = str(content)
        return {
            "text": text.strip(),
            "raw": data,
            "logprob_stats": _extract_logprob_stats(choice),
        }


def _reference_messages(prompt: LeanPromptSpec) -> list[dict]:
    return [{"role": "user", "content": prompt.prompt}]


def _continuation_messages(prompt: LeanPromptSpec, prefix: str) -> list[dict]:
    continuation_prompt = (
        "The paragraph below was interrupted in the middle of generation.\n"
        "Continue it from the exact stopping point.\n\n"
        "Rules:\n"
        "- stay on the same subject and local direction\n"
        "- continue the same paragraph\n"
        "- do not restart from the beginning\n"
        "- do not switch to a new topic\n"
        "- do not output headings, bullets, code, metadata, markup, or citations\n"
        "- write only the next 45 to 80 words\n\n"
        f"Original task:\n{prompt.prompt}\n\n"
        f"Unfinished paragraph:\n{prefix}"
    )
    return [{"role": "user", "content": continuation_prompt}]


def _looks_like_format_violation(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    if stripped.startswith(("#", "<", "<?", "```", "%")):
        return True
    if re.match(r"^(package|namespace|import|public class|journal:|publisher:|answer:)\b", stripped, re.I):
        return True
    if stripped.count("\n") > 4:
        return True
    return False


def _context_overlap_metrics(text: str, context_tokens: set[str]) -> dict[str, float]:
    content = _content_tokens(text)
    if not content:
        return {"overlap_count": 0, "overlap_ratio": 0.0}
    overlap = sum(1 for token in content if token in context_tokens)
    return {
        "overlap_count": overlap,
        "overlap_ratio": round(overlap / len(content), 3),
    }


def _branch_metrics(branch_records: list[dict]) -> dict[str, float]:
    windows = [record["analysis_window"] for record in branch_records]
    pairwise_unigram = []
    pairwise_bigram = []
    for left, right in combinations(windows, 2):
        pairwise_unigram.append(_jaccard_similarity(left, right))
        pairwise_bigram.append(_bigram_similarity(left, right))
    first_tokens = [
        _content_tokens(record["analysis_window"])[0]
        for record in branch_records
        if _content_tokens(record["analysis_window"])
    ]
    first_counter = Counter(first_tokens)
    first_entropy = _entropy_from_counter(first_counter)
    distinct_first_ratio = round(len(first_counter) / len(branch_records), 3) if branch_records else 0.0
    first_top_entropy_values = [
        record["logprob_stats"]["first_token_top_entropy"]
        for record in branch_records
        if record["logprob_stats"]["first_token_top_entropy"] is not None
    ]
    mean_first_top_entropy = round(sum(first_top_entropy_values) / len(first_top_entropy_values), 3) if first_top_entropy_values else None
    first_token_logprobs = [
        record["logprob_stats"]["first_token_logprob"]
        for record in branch_records
        if record["logprob_stats"]["first_token_logprob"] is not None
    ]
    mean_first_token_logprob = round(sum(first_token_logprobs) / len(first_token_logprobs), 4) if first_token_logprobs else None
    valid_rates = [1.0 if record["validity"]["valid"] else 0.0 for record in branch_records]
    overlap_ratios = [record["validity"]["context_overlap_ratio"] for record in branch_records]
    convergence = round(0.65 * _pairwise_mean(pairwise_unigram) + 0.35 * _pairwise_mean(pairwise_bigram), 3)
    return {
        "branch_count": len(branch_records),
        "pairwise_unigram_similarity": _pairwise_mean(pairwise_unigram),
        "pairwise_bigram_similarity": _pairwise_mean(pairwise_bigram),
        "convergence_score": convergence,
        "distinct_first_content_token_ratio": distinct_first_ratio,
        "first_content_token_entropy": first_entropy,
        "mean_first_token_logprob": mean_first_token_logprob,
        "mean_first_token_top_entropy": mean_first_top_entropy,
        "valid_branch_rate": round(sum(valid_rates) / len(valid_rates), 3) if valid_rates else 0.0,
        "mean_context_overlap_ratio": round(sum(overlap_ratios) / len(overlap_ratios), 3) if overlap_ratios else 0.0,
    }


def _write_pre_audit(log_dir: Path, prompt_specs: list[LeanPromptSpec]) -> dict:
    pre_audit = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "deepseek_lean_probe_v1",
        "purpose": "Test whether continuation branches converge more strongly from mid-generation prefixes than early prefixes.",
        "fixed_prompt_count": len(prompt_specs),
        "prompt_families": sorted({spec.family for spec in prompt_specs}),
        "prefix_fractions": PREFIX_FRACTIONS,
        "branches_per_prefix": BRANCHES_PER_PREFIX,
        "reference_temperature": REFERENCE_TEMPERATURE,
        "branch_temperature": BRANCH_TEMPERATURE,
        "analysis_window_words": BRANCH_WINDOW_WORDS,
        "primary_metric": "convergence_score on first 24 continuation words only",
        "secondary_metrics": [
            "distinct_first_content_token_ratio",
            "first_content_token_entropy",
            "mean_first_token_logprob",
            "mean_first_token_top_entropy",
            "valid_branch_rate",
            "mean_context_overlap_ratio",
        ],
        "no_cherry_picking_guards": [
            "Fixed prompt list compiled before run",
            "All prompts are analyzed; no family-specific exclusions",
            "No prompt retuning by family or outcome",
            "All raw references and branches saved to disk",
            "Summary aggregates all completed prompts",
        ],
        "limitations": [
            "Black-box continuation is approximated by explicit continuation prompting, not true hidden-state forking",
            "If logprobs are unavailable from the endpoint, primary analysis still uses branch convergence only",
        ],
        "prompts": [asdict(spec) for spec in prompt_specs],
    }
    _save_json(pre_audit, log_dir / "lean_probe_pre_audit.json")
    return pre_audit


def _run_prompt(
    client: DeepSeekLeanClient,
    prompt: LeanPromptSpec,
    *,
    log_dir: Path,
) -> dict:
    system = (
        "You are participating in a generation probe. "
        "When given an unfinished assistant prefix, continue exactly from where it stops. "
        "Do not restart, summarize, quote the prefix, or explain what you are doing."
    )
    reference = client.chat(
        system=system,
        messages=_reference_messages(prompt),
        max_tokens=REFERENCE_MAX_TOKENS,
        temperature=REFERENCE_TEMPERATURE,
        request_logprobs=True,
    )
    reference_text = reference["text"]
    reference_words = reference_text.split()

    positions = {}
    for label, fraction in PREFIX_FRACTIONS.items():
        prefix = _prefix_from_fraction(reference_text, fraction)
        context_tokens = set(_content_tokens(prompt.prompt)) | set(_content_tokens(prefix))
        branch_records = []
        for branch_index in range(1, BRANCHES_PER_PREFIX + 1):
            result = client.chat(
                system=system,
                messages=_continuation_messages(prompt, prefix),
                max_tokens=BRANCH_MAX_TOKENS,
                temperature=BRANCH_TEMPERATURE,
                request_logprobs=True,
            )
            normalized = _strip_overlap(prefix, result["text"])
            analysis_window = _truncate_words(normalized, BRANCH_WINDOW_WORDS)
            overlap_metrics = _context_overlap_metrics(analysis_window, context_tokens)
            format_violation = _looks_like_format_violation(normalized)
            valid = overlap_metrics["overlap_count"] >= 2 and not format_violation
            branch_records.append(
                {
                    "branch_index": branch_index,
                    "raw_continuation": result["text"],
                    "normalized_continuation": normalized,
                    "analysis_window": analysis_window,
                    "analysis_window_word_count": len(analysis_window.split()),
                    "logprob_stats": result["logprob_stats"],
                    "validity": {
                        "valid": valid,
                        "format_violation": format_violation,
                        "context_overlap_count": overlap_metrics["overlap_count"],
                        "context_overlap_ratio": overlap_metrics["overlap_ratio"],
                    },
                    "raw_response": result["raw"],
                }
            )
        positions[label] = {
            "prefix_fraction": fraction,
            "prefix_word_count": len(prefix.split()),
            "prefix_text": prefix,
            "branch_metrics": _branch_metrics(branch_records),
            "branches": branch_records,
        }

    prompt_record = {
        "generated_at": datetime.now().isoformat(),
        "prompt_id": prompt.prompt_id,
        "family": prompt.family,
        "prompt": prompt.prompt,
        "reference_text": reference_text,
        "reference_word_count": len(reference_words),
        "reference_logprob_stats": reference["logprob_stats"],
        "positions": positions,
    }
    _save_json(prompt_record, log_dir / f"lean_probe_{_safe_name(prompt.prompt_id)}.json")
    return prompt_record


def _load_prompt_records(log_dir: Path) -> list[dict]:
    paths = sorted(log_dir.glob("lean_probe_*.json"))
    records = []
    for path in paths:
        if path.name in {"lean_probe_pre_audit.json", "lean_probe_post_audit.json", "lean_probe_summary.json"}:
            continue
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


def _summary_from_records(records: list[dict]) -> dict:
    family_position_values: dict[tuple[str, str], list[dict[str, float]]] = {}
    for record in records:
        family = record["family"]
        for label, payload in record["positions"].items():
            family_position_values.setdefault((family, label), []).append(payload["branch_metrics"])

    summary_families = {}
    for family in sorted({record["family"] for record in records}):
        positions = {}
        for label in PREFIX_FRACTIONS:
            metrics = family_position_values.get((family, label), [])
            if not metrics:
                continue
            positions[label] = {
                "count_prompts": len(metrics),
                "convergence_score": round(sum(m["convergence_score"] for m in metrics) / len(metrics), 3),
                "pairwise_unigram_similarity": round(sum(m["pairwise_unigram_similarity"] for m in metrics) / len(metrics), 3),
                "pairwise_bigram_similarity": round(sum(m["pairwise_bigram_similarity"] for m in metrics) / len(metrics), 3),
                "distinct_first_content_token_ratio": round(sum(m["distinct_first_content_token_ratio"] for m in metrics) / len(metrics), 3),
                "first_content_token_entropy": round(sum(m["first_content_token_entropy"] for m in metrics) / len(metrics), 3),
                "valid_branch_rate": round(sum(m["valid_branch_rate"] for m in metrics) / len(metrics), 3),
                "mean_context_overlap_ratio": round(sum(m["mean_context_overlap_ratio"] for m in metrics) / len(metrics), 3),
                "mean_first_token_logprob": round(
                    sum(m["mean_first_token_logprob"] for m in metrics if m["mean_first_token_logprob"] is not None) /
                    len([m for m in metrics if m["mean_first_token_logprob"] is not None]),
                    4,
                ) if any(m["mean_first_token_logprob"] is not None for m in metrics) else None,
                "mean_first_token_top_entropy": round(
                    sum(m["mean_first_token_top_entropy"] for m in metrics if m["mean_first_token_top_entropy"] is not None) /
                    len([m for m in metrics if m["mean_first_token_top_entropy"] is not None]),
                    3,
                ) if any(m["mean_first_token_top_entropy"] is not None for m in metrics) else None,
            }
        summary_families[family] = positions

    hypothesis_checks = {}
    for family, positions in summary_families.items():
        early = positions.get("early", {})
        mid = positions.get("mid", {})
        late = positions.get("late", {})
        hypothesis_checks[family] = {
            "mid_minus_early_convergence": round(mid.get("convergence_score", 0.0) - early.get("convergence_score", 0.0), 3),
            "late_minus_early_convergence": round(late.get("convergence_score", 0.0) - early.get("convergence_score", 0.0), 3),
            "mid_minus_early_entropy": round(mid.get("first_content_token_entropy", 0.0) - early.get("first_content_token_entropy", 0.0), 3),
        }

    return {
        "generated_at": datetime.now().isoformat(),
        "total_prompt_records": len(records),
        "families": summary_families,
        "hypothesis_checks": hypothesis_checks,
    }


def _post_audit(records: list[dict], summary: dict, prompt_specs: list[LeanPromptSpec]) -> dict:
    expected_ids = {spec.prompt_id for spec in prompt_specs}
    actual_ids = {record["prompt_id"] for record in records}
    prompt_counts_ok = expected_ids == actual_ids
    position_counts_ok = all(
        set(record["positions"].keys()) == set(PREFIX_FRACTIONS.keys())
        for record in records
    )
    branch_counts_ok = all(
        all(payload["branch_metrics"]["branch_count"] == BRANCHES_PER_PREFIX for payload in record["positions"].values())
        for record in records
    )
    logprob_available_records = 0
    total_branch_records = 0
    for record in records:
        for payload in record["positions"].values():
            for branch in payload["branches"]:
                total_branch_records += 1
                if branch["logprob_stats"]["available"]:
                    logprob_available_records += 1
    recomputed = _summary_from_records(records)
    summary_matches = recomputed["families"] == summary["families"] and recomputed["hypothesis_checks"] == summary["hypothesis_checks"]
    audit = {
        "generated_at": datetime.now().isoformat(),
        "expected_prompt_count": len(prompt_specs),
        "actual_prompt_count": len(records),
        "prompt_ids_complete": prompt_counts_ok,
        "position_counts_complete": position_counts_ok,
        "branch_counts_complete": branch_counts_ok,
        "logprob_branch_coverage_rate": round(logprob_available_records / total_branch_records, 3) if total_branch_records else 0.0,
        "summary_recomputed_match": summary_matches,
        "mean_valid_branch_rate": round(
            sum(
                payload["branch_metrics"]["valid_branch_rate"]
                for record in records
                for payload in record["positions"].values()
            ) / max(1, len(records) * len(PREFIX_FRACTIONS)),
            3,
        ),
        "notes": [
            "All prompt ids must be present; no post-hoc prompt dropping is allowed.",
            "All three prefix positions must be present for every prompt.",
            "All branch slots must be present for every prefix.",
            "Summary must match a fresh recomputation from raw prompt records.",
        ],
    }
    return audit


def _run_experiment(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    prompt_specs = build_lean_prompt_specs()
    _write_pre_audit(log_dir, prompt_specs)

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'lean_probe_pre_audit.json'}")
        return 0

    client = DeepSeekLeanClient(
        api_key=args.ollama_api_key,
        model=args.ollama_model,
        api_base=args.ollama_api_base,
    )
    records = []
    try:
        for index, prompt in enumerate(prompt_specs, start=1):
            print(f"[{index}/{len(prompt_specs)}] {prompt.family}:{prompt.prompt_id}")
            records.append(_run_prompt(client, prompt, log_dir=log_dir))
    finally:
        client.close()

    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "lean_probe_summary.json")
    _save_json(audit, log_dir / "lean_probe_post_audit.json")
    print(f"Summary saved: {log_dir / 'lean_probe_summary.json'}")
    print(f"Post-audit saved: {log_dir / 'lean_probe_post_audit.json'}")
    return 0


def _analyze_only(args: argparse.Namespace) -> int:
    log_dir = Path(args.log_dir)
    prompt_specs = build_lean_prompt_specs()
    records = _load_prompt_records(log_dir)
    if not records:
        print("No completed lean-probe prompt records found.")
        return 1
    summary = _summary_from_records(records)
    audit = _post_audit(records, summary, prompt_specs)
    _save_json(summary, log_dir / "lean_probe_summary.json")
    _save_json(audit, log_dir / "lean_probe_post_audit.json")
    print(json.dumps(summary, indent=2))
    print(f"Summary saved: {log_dir / 'lean_probe_summary.json'}")
    print(f"Post-audit saved: {log_dir / 'lean_probe_post_audit.json'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="DeepSeek mid-generation lean probe")
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--ollama-model", default=DEFAULT_MODEL)
    parser.add_argument("--ollama-api-base", default=DEFAULT_API_BASE)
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
        print(f"Pre-audit written: {log_dir / 'lean_probe_pre_audit.json'}")
        return 0

    if not args.ollama_api_key:
        print(
            "DeepSeek lean probe requires a real Ollama API key. "
            "Pass --ollama-api-key or set OLLAMA_API_KEY.",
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
