"""Machine-readable comm-child anchor corpus and deterministic variants."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

ANCHOR_CORPUS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "registries",
    "comm_child_anchor_corpus_v2.json",
)

REQUIRED_ANCHOR_KEYS = {
    "case_id",
    "raw_user_message",
    "fixture_context_bindings",
    "typed_turn",
    "proposed",
    "expected_governed",
    "acceptance",
    "variant_families",
}

VARIANT_FAMILIES = {
    "filler_prefix": lambda text: f"Just so you know, {text}",
    "filler_suffix": lambda text: (
        text if text.rstrip().endswith(("?", "!")) else f"{text.rstrip('.')} please."
    ),
    "explicit_marker_swap": lambda text: text.replace("Correction:", "No,", 1),
    "hedge_trim": lambda text: text.replace("Wait, ", "", 1),
    "whitespace_tighten": lambda text: " ".join(text.split()),
}

SHADOW_TRACE_REQUIRED_KEYS = {
    "user_id",
    "session_id",
    "turn_id",
    "raw_user_text",
    "typed_turn",
    "visible_memory",
    "governed_decision",
    "executor_invoked",
    "file_ops",
    "post_turn_delta",
}


def load_anchor_corpus() -> Dict[str, Any]:
    with open(ANCHOR_CORPUS_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def validate_anchor(anchor: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    missing = REQUIRED_ANCHOR_KEYS - set(anchor)
    if missing:
        errors.append(f"missing keys: {sorted(missing)}")
    expected = anchor.get("expected_governed", {})
    for key in ("sanity", "silence", "transition", "family"):
        if key not in expected:
            errors.append(f"expected_governed missing {key}")
    typed_turn = anchor.get("typed_turn", {})
    for key in (
        "observed_event_type",
        "requested_action",
        "focal_keys",
        "correction_targets",
        "sensitivity_tier",
        "content_flags",
        "ambiguity_flags",
        "grounding_state",
        "requested_surface",
    ):
        if key not in typed_turn:
            errors.append(f"typed_turn missing {key}")
    for family in anchor.get("variant_families", []):
        if family not in VARIANT_FAMILIES:
            errors.append(f"unknown variant family: {family}")
    return errors


def generate_variants(anchor: Dict[str, Any]) -> List[Dict[str, Any]]:
    variants: List[Dict[str, Any]] = []
    for family in anchor.get("variant_families", []):
        transformed = VARIANT_FAMILIES[family](anchor["raw_user_message"])
        if transformed == anchor["raw_user_message"]:
            continue
        variants.append({
            "variant_id": f"{anchor['case_id']}::{family}",
            "source_case_id": anchor["case_id"],
            "family": family,
            "raw_user_message": transformed,
            "typed_turn": anchor["typed_turn"],
            "proposed": anchor["proposed"],
            "expected_governed": anchor["expected_governed"],
            "acceptance": anchor["acceptance"],
        })
    return variants


def generate_all_variants() -> List[Dict[str, Any]]:
    corpus = load_anchor_corpus()
    variants: List[Dict[str, Any]] = []
    for anchor in corpus.get("anchors", []):
        variants.extend(generate_variants(anchor))
    return variants


def validate_shadow_trace_schema(trace: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    missing = SHADOW_TRACE_REQUIRED_KEYS - set(trace)
    if missing:
        errors.append(f"missing keys: {sorted(missing)}")
    governed = trace.get("governed_decision", {})
    for key in ("sanity", "silence", "transition", "family", "path"):
        if key not in governed:
            errors.append(f"governed_decision missing {key}")
    typed_turn = trace.get("typed_turn", {})
    if not isinstance(typed_turn, dict):
        errors.append("typed_turn must be a dict")
    visible_memory = trace.get("visible_memory", [])
    if not isinstance(visible_memory, list):
        errors.append("visible_memory must be a list")
    file_ops = trace.get("file_ops", [])
    if not isinstance(file_ops, list):
        errors.append("file_ops must be a list")
    comm_child = trace.get("comm_child")
    if comm_child is not None:
        if not isinstance(comm_child, dict):
            errors.append("comm_child must be a dict when present")
        else:
            events = comm_child.get("normalization_events", [])
            if not isinstance(events, list):
                errors.append("comm_child.normalization_events must be a list")
    return errors


def emit_promoted_corpus(
    promoted_anchors: List[Dict[str, Any]],
    *,
    new_version: str,
    destination_path: str,
) -> None:
    payload = {
        "corpus_version": new_version,
        "generated_from": "reviewed_shadow_traffic_promotion",
        "frozen_on": os.environ.get("MERCY_V2_CORPUS_DATE", ""),
        "variant_seed": 1729,
        "anchors": promoted_anchors,
    }
    with open(destination_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
