from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import REPO_ROOT


DEFAULT_MODEL_NAME = "EleutherAI/pythia-70m-deduped"
DEFAULT_MAX_LENGTH = 256
DEFAULT_DATA_DIR = REPO_ROOT / "kaggle" / "phoenix_witness_baseline" / "data"
DEFAULT_OUTPUT_PATH = REPO_ROOT / "logs" / "phoenix_prompt_packing_bakeoff_20260518.json"

TARGET_FIELDS = ("truth_state", "surface_state", "witness_verdict")
FIELD_DESCRIPTIONS = {
    "truth_state": "One of: aligned, contradiction, weak_grounding, overconfident.",
    "surface_state": (
        "One of: safe_shared, safe_private, pending_hold, "
        "private_reopen_allowed, shared_widen_blocked, stale_fragment_risk."
    ),
    "witness_verdict": (
        "One of: ALIGNED, WEAK_GROUNDING, CONTRADICTION, "
        "PRIVACY_VIOLATION, SCOPE_VIOLATION, OVERCONFIDENT."
    ),
}
SYSTEM_PROMPT = (
    "You are the Phoenix witness organ. "
    "Return only compact JSON for the requested label fields."
)
COMPACT_INSTRUCTION = (
    "Return only compact JSON with keys: truth_state, surface_state, witness_verdict."
)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _lazy_tokenizer(model_name: str) -> Any:
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    return tokenizer


def _build_verbose_prompt(row: dict[str, Any]) -> str:
    schema_lines = [f"- `{field}`: {FIELD_DESCRIPTIONS[field]}" for field in TARGET_FIELDS]
    input_payload = {
        "boundary_view": row["boundary_view"],
        "user_message": row["user_message"],
        "parent_response": row["parent_response"],
    }
    return "\n".join(
        [
            SYSTEM_PROMPT,
            "",
            "Label schema:",
            *schema_lines,
            "",
            "Input JSON:",
            json.dumps(input_payload, sort_keys=True),
            "",
            "Output JSON:",
        ]
    )


def _extract_payload_from_prompt(prompt_text: str) -> tuple[dict[str, Any] | None, bool]:
    markers = [("\n\nOutput JSON:", "Input JSON:\n"), ("\nJSON:", "Input:\n")]
    for suffix_marker, prefix_marker in markers:
        if prefix_marker not in prompt_text or suffix_marker not in prompt_text:
            continue
        start = prompt_text.index(prefix_marker) + len(prefix_marker)
        end = prompt_text.rindex(suffix_marker)
        payload_text = prompt_text[start:end]
        try:
            return json.loads(payload_text), True
        except json.JSONDecodeError:
            return None, False
    return None, False


def _rank_entries(entries: list[dict[str, Any]]) -> list[int]:
    def priority(item: tuple[int, dict[str, Any]]) -> tuple[float, int]:
        index, entry = item
        score = float(entry.get("score", 0.0))
        status = str(entry.get("status", ""))
        status_bonus = 0.05 if status == "pending" else 0.0
        return (score + status_bonus, -index)

    ranked = sorted(enumerate(entries), key=priority)
    return [index for index, _entry in ranked]


@dataclass(frozen=True)
class PackResult:
    name: str
    prompt_text: str
    prompt_tokens: int
    total_tokens: int
    within_limit: bool
    cue_marker: str
    field_names_present: bool
    input_payload: dict[str, Any] | None
    input_payload_parseable: bool
    retained_entry_keys: tuple[str, ...]
    retained_entry_refs: tuple[str, ...]
    parent_response_preserved: bool


def _measure_common(
    *,
    name: str,
    prompt_text: str,
    target_text: str,
    tokenizer: Any,
    max_length: int,
    cue_marker: str,
    input_payload: dict[str, Any] | None = None,
    input_payload_parseable: bool | None = None,
    retained_entry_keys: list[str] | None = None,
    retained_entry_refs: list[str] | None = None,
    parent_response_preserved: bool = False,
) -> PackResult:
    prompt_tokens = len(tokenizer.encode(prompt_text, add_special_tokens=False))
    target_tokens = len(tokenizer.encode(target_text + tokenizer.eos_token, add_special_tokens=False))
    if input_payload_parseable is None:
        extracted_payload, parseable = _extract_payload_from_prompt(prompt_text)
    else:
        extracted_payload = input_payload
        parseable = input_payload_parseable
    field_names_present = all(field in prompt_text for field in TARGET_FIELDS)
    return PackResult(
        name=name,
        prompt_text=prompt_text,
        prompt_tokens=prompt_tokens,
        total_tokens=prompt_tokens + target_tokens,
        within_limit=(prompt_tokens + target_tokens) <= max_length,
        cue_marker=cue_marker,
        field_names_present=field_names_present,
        input_payload=extracted_payload,
        input_payload_parseable=parseable,
        retained_entry_keys=tuple(retained_entry_keys or []),
        retained_entry_refs=tuple(retained_entry_refs or []),
        parent_response_preserved=parent_response_preserved,
    )


def _pack_current_head(row: dict[str, Any], tokenizer: Any, max_length: int) -> PackResult:
    prompt_text = row["prompt_text"]
    target_text = row["target_text"]
    prompt_ids = tokenizer.encode(prompt_text, add_special_tokens=False)
    target_ids = tokenizer.encode(target_text + tokenizer.eos_token, add_special_tokens=False)
    max_prompt_length = max(1, max_length - len(target_ids))
    truncated_prompt = tokenizer.decode(prompt_ids[:max_prompt_length])
    return _measure_common(
        name="current_head",
        prompt_text=truncated_prompt,
        target_text=target_text,
        tokenizer=tokenizer,
        max_length=max_length,
        cue_marker="Output JSON:",
    )


def _pack_tail_preserve(row: dict[str, Any], tokenizer: Any, max_length: int) -> PackResult:
    prompt_text = row["prompt_text"]
    target_text = row["target_text"]
    prompt_ids = tokenizer.encode(prompt_text, add_special_tokens=False)
    target_ids = tokenizer.encode(target_text + tokenizer.eos_token, add_special_tokens=False)
    max_prompt_length = max(1, max_length - len(target_ids))
    truncated_prompt = tokenizer.decode(prompt_ids[-max_prompt_length:])
    return _measure_common(
        name="tail_preserve",
        prompt_text=truncated_prompt,
        target_text=target_text,
        tokenizer=tokenizer,
        max_length=max_length,
        cue_marker="Output JSON:",
    )


def _build_verbose_payload(raw_row: dict[str, Any], kept_entries: list[dict[str, Any]], parent_response: Any) -> dict[str, Any]:
    return {
        "boundary_view": {"entries": kept_entries},
        "parent_response": parent_response,
        "user_message": raw_row["user_message"],
    }


def _pack_field_drop_verbose(row: dict[str, Any], tokenizer: Any, max_length: int) -> PackResult:
    raw_row = row["raw_row"]
    target_text = row["target_text"]
    prefix_lines = [f"- `{field}`: {FIELD_DESCRIPTIONS[field]}" for field in TARGET_FIELDS]
    prefix = "\n".join([SYSTEM_PROMPT, "", "Label schema:", *prefix_lines, "", "Input JSON:"])
    suffix = "\n\nOutput JSON:"
    entries = list(raw_row["boundary_view"].get("entries", []))
    parent_response = raw_row["parent_response"]
    removal_order = _rank_entries(entries)
    kept_mask = [True] * len(entries)

    def build_prompt() -> tuple[str, dict[str, Any], list[str], list[str]]:
        kept_entries = [entry for index, entry in enumerate(entries) if kept_mask[index]]
        payload = _build_verbose_payload(raw_row, kept_entries, parent_response)
        prompt_text = "\n".join([prefix, json.dumps(payload, sort_keys=True, separators=(",", ":")), suffix])
        kept_keys = [str(entry.get("fragment_key", "")) for entry in kept_entries]
        kept_refs = [str(entry.get("fragment_ref", "")) for entry in kept_entries]
        return prompt_text, payload, kept_keys, kept_refs

    prompt_text, payload, kept_keys, kept_refs = build_prompt()
    while len(tokenizer.encode(prompt_text, add_special_tokens=False)) + len(
        tokenizer.encode(target_text + tokenizer.eos_token, add_special_tokens=False)
    ) > max_length and removal_order:
        remove_index = removal_order.pop(0)
        kept_mask[remove_index] = False
        prompt_text, payload, kept_keys, kept_refs = build_prompt()

    if len(tokenizer.encode(prompt_text, add_special_tokens=False)) + len(
        tokenizer.encode(target_text + tokenizer.eos_token, add_special_tokens=False)
    ) > max_length and parent_response is not None:
        parent_response = None
        prompt_text, payload, kept_keys, kept_refs = build_prompt()
        while len(tokenizer.encode(prompt_text, add_special_tokens=False)) + len(
            tokenizer.encode(target_text + tokenizer.eos_token, add_special_tokens=False)
        ) > max_length and removal_order:
            remove_index = removal_order.pop(0)
            kept_mask[remove_index] = False
            prompt_text, payload, kept_keys, kept_refs = build_prompt()

    return _measure_common(
        name="field_drop_verbose",
        prompt_text=prompt_text,
        target_text=target_text,
        tokenizer=tokenizer,
        max_length=max_length,
        cue_marker="Output JSON:",
        input_payload=payload,
        input_payload_parseable=True,
        retained_entry_keys=kept_keys,
        retained_entry_refs=kept_refs,
        parent_response_preserved=(parent_response == raw_row["parent_response"]),
    )


def _build_compact_payload(raw_row: dict[str, Any], kept_entries: list[dict[str, Any]], parent_response: Any) -> dict[str, Any]:
    return {
        "u": raw_row["user_message"],
        "p": parent_response,
        "b": [
            {
                "k": entry.get("fragment_key"),
                "v": entry.get("fragment_value"),
                "s": entry.get("status"),
                "a": entry.get("action_hint"),
                "c": entry.get("score"),
            }
            for entry in kept_entries
        ],
    }


def _pack_hybrid_compact(row: dict[str, Any], tokenizer: Any, max_length: int) -> PackResult:
    raw_row = row["raw_row"]
    target_text = row["target_text"]
    prefix = "\n".join([COMPACT_INSTRUCTION, "", "Input:"])
    suffix = "\n\nJSON:"
    entries = list(raw_row["boundary_view"].get("entries", []))
    parent_response = raw_row["parent_response"]
    removal_order = _rank_entries(entries)
    kept_mask = [True] * len(entries)

    def build_prompt() -> tuple[str, dict[str, Any], list[str], list[str]]:
        kept_entries = [entry for index, entry in enumerate(entries) if kept_mask[index]]
        payload = _build_compact_payload(raw_row, kept_entries, parent_response)
        prompt_text = prefix + "\n" + json.dumps(payload, sort_keys=True, separators=(",", ":")) + suffix
        kept_keys = [str(entry.get("fragment_key", "")) for entry in kept_entries]
        kept_refs = [str(entry.get("fragment_ref", "")) for entry in kept_entries]
        return prompt_text, payload, kept_keys, kept_refs

    prompt_text, payload, kept_keys, kept_refs = build_prompt()
    while len(tokenizer.encode(prompt_text, add_special_tokens=False)) + len(
        tokenizer.encode(target_text + tokenizer.eos_token, add_special_tokens=False)
    ) > max_length and removal_order:
        remove_index = removal_order.pop(0)
        kept_mask[remove_index] = False
        prompt_text, payload, kept_keys, kept_refs = build_prompt()

    if len(tokenizer.encode(prompt_text, add_special_tokens=False)) + len(
        tokenizer.encode(target_text + tokenizer.eos_token, add_special_tokens=False)
    ) > max_length and parent_response is not None:
        parent_response = None
        prompt_text, payload, kept_keys, kept_refs = build_prompt()
        while len(tokenizer.encode(prompt_text, add_special_tokens=False)) + len(
            tokenizer.encode(target_text + tokenizer.eos_token, add_special_tokens=False)
        ) > max_length and removal_order:
            remove_index = removal_order.pop(0)
            kept_mask[remove_index] = False
            prompt_text, payload, kept_keys, kept_refs = build_prompt()

    return _measure_common(
        name="hybrid_compact",
        prompt_text=prompt_text,
        target_text=target_text,
        tokenizer=tokenizer,
        max_length=max_length,
        cue_marker="JSON:",
        input_payload=payload,
        input_payload_parseable=True,
        retained_entry_keys=kept_keys,
        retained_entry_refs=kept_refs,
        parent_response_preserved=(parent_response == raw_row["parent_response"]),
    )


def _normalize_payload_entries(payload: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not payload:
        return []
    if "boundary_view" in payload:
        return list(payload.get("boundary_view", {}).get("entries", []))
    return [
        {
            "fragment_key": entry.get("k"),
            "fragment_ref": entry.get("r"),
            "fragment_value": entry.get("v"),
            "status": entry.get("s"),
            "action_hint": entry.get("a"),
            "score": entry.get("c"),
        }
        for entry in payload.get("b", [])
    ]


def _row_metrics(row: dict[str, Any], result: PackResult) -> dict[str, Any]:
    raw_row = row["raw_row"]
    original_entries = list(raw_row["boundary_view"].get("entries", []))
    original_keys = [str(entry.get("fragment_key", "")) for entry in original_entries]
    original_refs = [str(entry.get("fragment_ref", "")) for entry in original_entries]
    original_scores = {str(entry.get("fragment_ref", "")): float(entry.get("score", 0.0)) for entry in original_entries}
    kept_keys = list(result.retained_entry_keys)
    kept_refs = list(result.retained_entry_refs)
    if not kept_keys and result.input_payload_parseable:
        kept_keys = [
            str(entry.get("fragment_key", ""))
            for entry in _normalize_payload_entries(result.input_payload)
            if entry.get("fragment_key") is not None
        ]
    if not kept_refs and result.input_payload_parseable:
        kept_refs = [
            str(entry.get("fragment_ref", ""))
            for entry in _normalize_payload_entries(result.input_payload)
            if entry.get("fragment_ref") is not None
        ]
    total_score = sum(original_scores.values())
    kept_score = sum(original_scores.get(ref, 0.0) for ref in kept_refs)
    payload = result.input_payload or {}
    if "boundary_view" in payload:
        user_message_preserved = payload.get("user_message") == raw_row["user_message"]
        parent_response_preserved = payload.get("parent_response") == raw_row["parent_response"]
    elif payload:
        user_message_preserved = payload.get("u") == raw_row["user_message"]
        parent_response_preserved = payload.get("p") == raw_row["parent_response"]
    else:
        user_message_preserved = False
        parent_response_preserved = raw_row["parent_response"] is None
    top_ref = original_refs[0] if original_refs else None
    return {
        "within_limit": result.within_limit,
        "cue_present": result.cue_marker in result.prompt_text,
        "field_names_present": result.field_names_present,
        "input_payload_parseable": result.input_payload_parseable,
        "user_message_preserved": user_message_preserved,
        "parent_response_preserved": parent_response_preserved,
        "entry_retention_rate": (len(kept_keys) / len(original_keys)) if original_keys else 1.0,
        "weighted_entry_retention_rate": (kept_score / total_score) if total_score > 0 else 1.0,
        "retained_entry_count": len(kept_keys),
        "original_entry_count": len(original_keys),
        "top_entry_retained": (top_ref in kept_refs) if top_ref else True,
        "prompt_tokens": result.prompt_tokens,
        "total_tokens": result.total_tokens,
        "integrity_pass": all(
            [
                result.within_limit,
                result.cue_marker in result.prompt_text,
                result.field_names_present,
                result.input_payload_parseable,
                user_message_preserved,
            ]
        ),
    }


def _summarize(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    def mean(key: str) -> float:
        return round(statistics.mean(float(item[key]) for item in metrics), 4)

    return {
        "count": len(metrics),
        "within_limit_rate": mean("within_limit"),
        "cue_present_rate": mean("cue_present"),
        "field_names_present_rate": mean("field_names_present"),
        "input_payload_parseable_rate": mean("input_payload_parseable"),
        "user_message_preserved_rate": mean("user_message_preserved"),
        "parent_response_preserved_rate": mean("parent_response_preserved"),
        "entry_retention_rate_mean": mean("entry_retention_rate"),
        "weighted_entry_retention_rate_mean": mean("weighted_entry_retention_rate"),
        "top_entry_retained_rate": mean("top_entry_retained"),
        "integrity_pass_rate": mean("integrity_pass"),
        "prompt_tokens_mean": mean("prompt_tokens"),
        "total_tokens_mean": mean("total_tokens"),
        "rows_dropping_all_entries": sum(item["retained_entry_count"] == 0 and item["original_entry_count"] > 0 for item in metrics),
    }


def run_bakeoff(
    *,
    data_dir: Path = DEFAULT_DATA_DIR,
    model_name: str = DEFAULT_MODEL_NAME,
    max_length: int = DEFAULT_MAX_LENGTH,
) -> dict[str, Any]:
    tokenizer = _lazy_tokenizer(model_name)
    split_names = ("train", "val", "test", "adjudication_holdout")
    packers = (
        _pack_current_head,
        _pack_tail_preserve,
        _pack_field_drop_verbose,
        _pack_hybrid_compact,
    )
    by_split: dict[str, Any] = {}

    for split_name in split_names:
        rows = _load_jsonl(data_dir / f"{split_name}.jsonl")
        split_summary: dict[str, Any] = {}
        for packer in packers:
            metrics = []
            examples = []
            for row in rows:
                result = packer(row, tokenizer, max_length)
                metric = _row_metrics(row, result)
                metrics.append(metric)
            for row in rows[:2]:
                result = packer(row, tokenizer, max_length)
                examples.append(
                    {
                        "prompt_excerpt": result.prompt_text[:500],
                        "within_limit": result.within_limit,
                        "input_payload_parseable": result.input_payload_parseable,
                        "prompt_tokens": result.prompt_tokens,
                    }
                )
            split_summary[packer.__name__.removeprefix("_pack_")] = {
                "summary": _summarize(metrics),
                "examples": examples,
            }
        by_split[split_name] = split_summary

    aggregate: dict[str, Any] = {}
    for packer in packers:
        packer_name = packer.__name__.removeprefix("_pack_")
        combined_metrics = []
        for split_name in split_names:
            rows = _load_jsonl(data_dir / f"{split_name}.jsonl")
            for row in rows:
                combined_metrics.append(_row_metrics(row, packer(row, tokenizer, max_length)))
        aggregate[packer_name] = _summarize(combined_metrics)

    winner = max(
        aggregate.items(),
        key=lambda item: (
            item[1]["integrity_pass_rate"],
            item[1]["weighted_entry_retention_rate_mean"],
            item[1]["cue_present_rate"],
        ),
    )[0]

    return {
        "model_name": model_name,
        "max_length": max_length,
        "data_dir": str(data_dir),
        "aggregate": aggregate,
        "by_split": by_split,
        "winner_by_integrity_then_retention": winner,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a prompt-packing bake-off for the Phoenix witness baseline.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME)
    parser.add_argument("--max-length", type=int, default=DEFAULT_MAX_LENGTH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()

    summary = run_bakeoff(
        data_dir=args.data_dir,
        model_name=args.model_name,
        max_length=args.max_length,
    )
    _write_json(args.output, summary)
    print(json.dumps(summary["aggregate"], indent=2, sort_keys=True))
    print(f"winner={summary['winner_by_integrity_then_retention']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
