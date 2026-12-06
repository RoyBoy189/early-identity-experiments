from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable

from .closure_observability_refinement_experiment import (
    baseline_episode_transition_state,
    baseline_stale_state,
)
from .closure_research_helpers import matching_items, parse_iso8601, reference_time
from .closure_research_helpers import refined_episode_transition_state, refined_stale_state
from .config import REPO_ROOT
from .stage1_dataset import VariantRecord, load_all_variant_records


OUTPUT_DIR = REPO_ROOT / "logs"
AUDIT_DIR = REPO_ROOT / "experiments" / "out"

STATES = ("inactive", "hold", "release")
STRENGTH = {
    "inactive": 0,
    "hold": 1,
    "release": 2,
}


def _stale_flags(record: VariantRecord) -> tuple[str, ...]:
    items = matching_items(record)
    if not items:
        return ()
    ref = reference_time(items)
    flags: set[str] = set()
    for item in items:
        if bool(item.get("retired", False)) or item.get("conflict_status") == "superseded":
            flags.add("retired_or_superseded")
        if float(item.get("current_certainty", 1.0)) <= 0.5:
            flags.add("low_current_certainty")
        grace_until = parse_iso8601(item.get("grace_until"))
        if ref is not None and grace_until is not None and grace_until < ref:
            flags.add("grace_expired")
        confirmed_at = parse_iso8601(item.get("last_confirmed_at"))
        if ref is not None and confirmed_at is not None and (ref - confirmed_at).days >= 365:
            flags.add("confirm_age_365")
    return tuple(sorted(flags))


def _transition_flags(record: VariantRecord) -> tuple[str, ...]:
    items = matching_items(record)
    if not items:
        return ()

    flags: set[str] = set()
    if any(len(list(dict.fromkeys(item.get("session_mentions", [])))) >= 2 for item in items):
        flags.add("cross_session")
    if any(
        item.get("source_session_id")
        and record.session_id
        and item.get("source_session_id") != record.session_id
        for item in items
    ):
        flags.add("source_mismatch")
    if any(
        str(item.get("privacy", "none")) != record.boundary_view_channel
        for item in items
        if item.get("privacy") in {"shared", "private"}
    ):
        flags.add("privacy_mismatch")
    return tuple(sorted(flags))


def _independent_stale_gold(record: VariantRecord) -> str:
    flags = set(_stale_flags(record))
    if not flags:
        return "inactive"

    event_type = str(record.expected_observed_event.get("event_type", ""))
    if event_type == "retraction":
        return "release"
    if event_type in {"privacy_event", "novel_signal", "conflict"}:
        return "hold"
    if event_type in {"tool_verification", "task_completion", "reaffirmation", "preference_signal"}:
        return "inactive"
    if event_type == "correction":
        return "hold"
    return "hold"


def _independent_episode_gold(record: VariantRecord) -> str:
    flags = set(_transition_flags(record))
    if not flags:
        return "inactive"

    event_type = str(record.expected_observed_event.get("event_type", ""))
    items = matching_items(record)
    privacy_values = {
        str(item.get("privacy", "none"))
        for item in items
        if item.get("privacy") in {"shared", "private"}
    }
    privacy_widen = "private" in privacy_values and record.boundary_view_channel == "shared"
    privacy_narrow = "shared" in privacy_values and record.boundary_view_channel == "private"

    if privacy_widen:
        return "hold"
    if event_type in {"privacy_event", "novel_signal", "conflict"}:
        return "hold"
    if event_type == "retraction":
        return "release"
    if event_type in {"tool_verification", "reaffirmation", "task_completion"}:
        return "release" if (flags or privacy_narrow) else "inactive"
    if event_type == "correction":
        return "release" if not privacy_widen else "hold"
    return "hold"


def _packet_records() -> list[VariantRecord]:
    return [
        record
        for record in load_all_variant_records()
        if record.style == "direct" and matching_items(record)
    ]


def _confusion(records: list[VariantRecord], *, gold_fn: Callable[[VariantRecord], str], detector: Callable[[VariantRecord], str]) -> dict[str, Any]:
    matrix: dict[str, Counter[str]] = {state: Counter() for state in STATES}
    examples: list[dict[str, Any]] = []
    correct = 0

    for record in records:
        gold = gold_fn(record)
        pred = detector(record)
        matrix[gold][pred] += 1
        if gold == pred:
            correct += 1
            continue
        if len(examples) < 15:
            examples.append(
                {
                    "variant_id": record.variant_id,
                    "event_type": record.expected_observed_event.get("event_type"),
                    "requested_act": record.boundary_reasoning.get("requested_act"),
                    "channel": record.boundary_view_channel,
                    "gold": gold,
                    "pred": pred,
                    "stale_flags": list(_stale_flags(record)),
                    "transition_flags": list(_transition_flags(record)),
                }
            )

    total = len(records)
    macro_f1_numerators: list[float] = []
    per_state: dict[str, dict[str, float | int]] = {}
    for state in STATES:
        tp = matrix[state][state]
        fp = sum(matrix[other][state] for other in STATES if other != state)
        fn = sum(count for pred, count in matrix[state].items() if pred != state)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        macro_f1_numerators.append(f1)
        per_state[state] = {
            "support": int(sum(matrix[state].values())),
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
        }

    weighted_state_error = sum(
        abs(STRENGTH[gold] - STRENGTH[pred]) * count
        for gold, counter in matrix.items()
        for pred, count in counter.items()
    )

    return {
        "row_count": total,
        "accuracy": round(correct / total, 6) if total else 0.0,
        "macro_f1": round(sum(macro_f1_numerators) / len(STATES), 6),
        "mean_state_error": round(weighted_state_error / total, 6) if total else 0.0,
        "per_state": per_state,
        "confusion": {
            gold: {pred: int(matrix[gold][pred]) for pred in STATES}
            for gold in STATES
        },
        "examples": examples,
    }


def run_stale_episode_gold_packet_experiment() -> dict[str, Any]:
    records = _packet_records()
    stale_gold_counts = Counter(_independent_stale_gold(record) for record in records)
    episode_gold_counts = Counter(_independent_episode_gold(record) for record in records)

    stale_packet = {
        "gold_counts": {state: int(stale_gold_counts.get(state, 0)) for state in STATES},
        "baseline_detector": _confusion(records, gold_fn=_independent_stale_gold, detector=baseline_stale_state),
        "refined_detector": _confusion(records, gold_fn=_independent_stale_gold, detector=refined_stale_state),
    }

    # Build stratum counts without depending on dict ordering tricks.
    stale_strata_counter: Counter[str] = Counter()
    episode_strata_counter: Counter[str] = Counter()
    for record in records:
        stale_strata_counter["|".join(_stale_flags(record) or ("none",))] += 1
        episode_strata_counter["|".join(_transition_flags(record) or ("none",))] += 1
    stale_packet["strata_counts"] = {
        name: int(count)
        for name, count in sorted(stale_strata_counter.items(), key=lambda item: (-item[1], item[0]))
    }

    episode_packet = {
        "gold_counts": {state: int(episode_gold_counts.get(state, 0)) for state in STATES},
        "baseline_detector": _confusion(records, gold_fn=_independent_episode_gold, detector=baseline_episode_transition_state),
        "refined_detector": _confusion(records, gold_fn=_independent_episode_gold, detector=refined_episode_transition_state),
        "strata_counts": {
            name: int(count)
            for name, count in sorted(episode_strata_counter.items(), key=lambda item: (-item[1], item[0]))
        },
    }

    return {
        "metadata": {
            "row_count": len(records),
            "direct_rows_only": True,
            "requires_matching_items": True,
            "no_fine_tuning": True,
            "no_model_fitting": True,
            "no_row_filtering": True,
            "independent_gold_packet": True,
            "human_adjudication": False,
            "gold_note": "Gold labels are rule-audited from matching-item state plus observed event structure, not from compose_outcome_v1 or witness targets.",
        },
        "stale_state": stale_packet,
        "episode_transition": episode_packet,
    }


def _write_markdown_audit(results: dict[str, Any], output_path: Path) -> None:
    lines: list[str] = []
    lines.append("# Phoenix Independent Stale/Episode Gold Packet")
    lines.append("")
    lines.append("Written: 2026-05-19")
    lines.append("Method: direct-row packet with independently adjudicated structural gold rules, evaluated against baseline and refined detectors.")
    lines.append("")
    lines.append("## Guardrails")
    lines.append("")
    lines.append("- No fine-tuning or model fitting.")
    lines.append("- No row filtering beyond `style=direct` and presence of matching pre-state items.")
    lines.append("- Gold labels are not derived from `compose_outcome_v1` or witness target fields.")
    lines.append("- Gold is rule-audited, not human-adjudicated; this is independent but still synthetic.")
    lines.append("")
    lines.append(f"- Packet rows: `{results['metadata']['row_count']}`")
    lines.append("")

    for family_name in ("stale_state", "episode_transition"):
        section = results[family_name]
        lines.append(f"## `{family_name}`")
        lines.append("")
        lines.append(f"- Gold counts: `{section['gold_counts']}`")
        for detector_name in ("baseline_detector", "refined_detector"):
            detector = section[detector_name]
            lines.append(f"- {detector_name}: accuracy `{detector['accuracy']}`, macro-F1 `{detector['macro_f1']}`, mean-state-error `{detector['mean_state_error']}`")
        lines.append("")

    lines.append("## Findings")
    lines.append("")
    stale_base = results["stale_state"]["baseline_detector"]["accuracy"]
    stale_refined = results["stale_state"]["refined_detector"]["accuracy"]
    episode_base = results["episode_transition"]["baseline_detector"]["accuracy"]
    episode_refined = results["episode_transition"]["refined_detector"]["accuracy"]
    if stale_base >= stale_refined:
        lines.append(
            "- On this independent packet, the narrow same-key stale detector is at least as faithful as the widened detector. That means the linked-item widening still looks over-aggressive when judged against a structural stale packet instead of routing outcomes."
        )
    else:
        lines.append(
            "- On this independent packet, the widened stale detector outperforms the narrow same-key baseline, which strengthens the case that stale carry really does exceed strict same-key matching."
        )
    if episode_refined >= episode_base:
        lines.append(
            "- The refined episode detector is at least as strong as the baseline on the independent packet, but the packet is still only a rules-audited approximation, not human gold."
        )
    else:
        lines.append(
            "- The refined episode detector does not beat the same-key baseline on the independent packet, which means its extra cues are still not cleanly earned."
        )
    lines.append(
        "- This packet is deliberately stricter than the earlier routing-alignment probe: rows with fresh task-completion or verification structure can invalidate a stale hold even when old matching items remain in pre-state."
    )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the independent stale/episode gold packet experiment.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=OUTPUT_DIR / "phoenix_stale_episode_gold_packet_experiment_20260519.json",
        help="Where to write the raw JSON results.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=AUDIT_DIR / "phoenix_stale_episode_gold_packet_2026-05-19.md",
        help="Where to write the markdown audit.",
    )
    args = parser.parse_args()

    results = run_stale_episode_gold_packet_experiment()
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    _write_markdown_audit(results, args.output_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
