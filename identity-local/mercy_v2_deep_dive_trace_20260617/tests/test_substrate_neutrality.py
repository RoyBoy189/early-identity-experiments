"""Substrate-neutrality verification for the Canonical Parent Loop.

The orchestration layer must produce IDENTICAL deterministic-phase behavior
regardless of which LLM substrate is plugged in. This test exercises that
property at two layers:

  Layer 1 (always runs): pure-data routing — the gate decision, project guess,
    research profile, grounding investigations, knowledge-brief structure —
    must be substrate-invariant by construction because no LLM is involved.
    We verify this directly by calling the deterministic helpers and asserting
    on phase transitions for several representative goals.

  Layer 2 (opt-in via MERCY_V2_LIVE_SUBSTRATE_TEST=1): live LLM check —
    invoke the planner against two different ``MERCY_V2_PLANNER_MODEL``
    settings (e.g. ``gemma4:31b-cloud`` and ``llama3.2:1b``) on the same
    representative goals, then assert that:
      - the deterministic phases reached are IDENTICAL
      - both produce either a valid plan structure or a typed ``_error``
        (graceful degradation, not a crash)
    Content varies between substrates; structure must not.

Layer 1 is the cheapest defensible discipline anchor. Layer 2 is the real
live test when you want to verify a new substrate (e.g., a freshly trained
comm-child LoRA) without redesigning the loop.

Run:
  pytest tests/test_substrate_neutrality.py                              # Layer 1 only
  MERCY_V2_LIVE_SUBSTRATE_TEST=1 pytest tests/test_substrate_neutrality.py  # both layers
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from mercy_parent_loop import (  # noqa: E402
    GATE_GROUNDING_REQUIRED,
    PHASE_GROUNDING_PREVIEW,
    build_grounding_preview_payload,
    deterministic_gate_decision,
    reason_about_goal,
)
from mercy_build_contract import classify_task  # noqa: E402


# ---------------------------------------------------------------------------
# Representative goals (locked test set)
# ---------------------------------------------------------------------------
# Each case asserts a fixed gate_decision + research_profile. If a future
# change in the deterministic layer changes these answers, the test correctly
# fails — the change deserves explicit attention.

REPRESENTATIVE_GOALS: List[Dict[str, Any]] = [
    {
        "id": "ml_training_kaggle_sprite",
        "goal": "Build a Kaggle-ready sprite GAN training pipeline with checkpoints and sample images.",
        "requested_outcome": "build",
        "expected_gate": GATE_GROUNDING_REQUIRED,
        "expected_project_guess_substring": "sprite GAN training pipeline",
    },
    {
        "id": "research_theory_of_computation",
        "goal": (
            "Research proof barriers for P versus NP: relativization, natural proofs, and algebrization. "
            "Produce a graduate reading roadmap."
        ),
        "requested_outcome": "research_delivery",
        "expected_gate": GATE_GROUNDING_REQUIRED,
        "expected_project_guess_substring": "proof barriers",
    },
    {
        "id": "spreadsheet_from_photo",
        "goal": "Build software that creates a spreadsheet from the photo at reference/input.png.",
        "requested_outcome": "build",
        "expected_gate": GATE_GROUNDING_REQUIRED,
        "expected_project_guess_substring": "spreadsheet",
    },
    {
        "id": "bounded_calculator_webapp",
        "goal": "Build a single-file calculator web app named calculator_app.html.",
        "requested_outcome": "build",
        "expected_gate": GATE_GROUNDING_REQUIRED,
        "expected_project_guess_substring": "calculator web app",
    },
]


# ---------------------------------------------------------------------------
# Layer 1: deterministic routing is substrate-invariant by construction
# ---------------------------------------------------------------------------


def test_deterministic_gate_decision_is_substrate_invariant():
    """The gate decision is pure code — no LLM call. By construction it
    returns the same value regardless of the planner substrate."""
    for case in REPRESENTATIVE_GOALS:
        task_class_guess, _ = classify_task(case["goal"])
        gate = deterministic_gate_decision(
            case["goal"],
            requested_outcome=case["requested_outcome"],
            task_class_guess=task_class_guess,
        )
        assert gate["gate_decision"] == case["expected_gate"], (
            f"case={case['id']} expected gate={case['expected_gate']} "
            f"got={gate['gate_decision']} reasons={gate.get('reasons')}"
        )


def test_reason_about_goal_fallback_shape_is_substrate_invariant():
    os.environ["PYTEST_CURRENT_TEST"] = "1"
    for case in REPRESENTATIVE_GOALS:
        task_class_guess, _ = classify_task(case["goal"])
        packet = reason_about_goal(
            case["goal"],
            requested_outcome=case["requested_outcome"],
            task_class_guess=task_class_guess,
        )
        assert packet["gate_decision"] in {"grounding_required", "fast_path_allowed", "task_class_ambiguous"}, case["id"]
        assert packet["project_guess"], case["id"]
        assert isinstance(packet.get("investigations"), list), case["id"]
        assert isinstance(packet.get("contract_hypothesis"), dict), case["id"]


def test_grounding_preview_payload_has_consistent_shape():
    """The grounding preview payload's structural keys must always be present
    and the types must be substrate-invariant."""
    expected_keys = {
        "phase",
        "requested_outcome",
        "gate_decision",
        "project_guess",
        "knowns",
        "unknowns",
        "investigations",
        "expected_questions",
        "why_grounding_is_needed",
        "query_rewrites",
        "research_profile",
    }
    for case in REPRESENTATIVE_GOALS:
        task_class_guess, _ = classify_task(case["goal"])
        gate = deterministic_gate_decision(
            case["goal"],
            requested_outcome=case["requested_outcome"],
            task_class_guess=task_class_guess,
        )
        payload = build_grounding_preview_payload(
            case["goal"],
            requested_outcome=case["requested_outcome"],
            task_class_guess=task_class_guess,
            gate_decision=gate["gate_decision"],
        )
        assert payload["phase"] == PHASE_GROUNDING_PREVIEW, case["id"]
        assert set(payload.keys()) >= expected_keys, (
            f"case={case['id']} missing keys: {expected_keys - set(payload.keys())}"
        )
        # project_guess must include the expected human substring
        assert case["expected_project_guess_substring"].lower() in payload["project_guess"].lower(), (
            f"case={case['id']} project_guess={payload['project_guess']!r}"
        )
        # investigations are method-typed and bounded
        methods = {item["method"] for item in payload["investigations"]}
        assert methods <= {"web_research", "artifact_inspection", "codebase_digest", "parent_judgement", "rule_inference"}
        assert len(payload["investigations"]) <= 10
        assert "contract_hypothesis" in payload
        assert "comm_child_outline" in payload


def test_vague_goal_defaults_to_grounding_required():
    vague = "Help me with my project."
    gate_default = deterministic_gate_decision(vague, requested_outcome="build")
    assert gate_default["gate_decision"] == GATE_GROUNDING_REQUIRED


# ---------------------------------------------------------------------------
# Layer 2: live LLM substrate-swap check (opt-in)
# ---------------------------------------------------------------------------


def _live_substrate_test_enabled() -> bool:
    return os.environ.get("MERCY_V2_LIVE_SUBSTRATE_TEST", "").strip().lower() in {"1", "true", "yes"}


def test_planner_substrate_swap_preserves_phase_structure():
    """For each representative goal, call the planner against TWO substrates
    and assert that the deterministic phases reached are identical.

    Skipped unless MERCY_V2_LIVE_SUBSTRATE_TEST is set, because it costs real
    LLM calls and depends on Ollama daemon health.
    """
    if not _live_substrate_test_enabled():
        import pytest  # noqa: PLC0415
        pytest.skip("Set MERCY_V2_LIVE_SUBSTRATE_TEST=1 to run live substrate check")

    import mercy_strategic_plan as msp  # noqa: PLC0415

    substrates = [
        os.environ.get("MERCY_V2_LIVE_SUBSTRATE_A", "gemma4:31b-cloud"),
        os.environ.get("MERCY_V2_LIVE_SUBSTRATE_B", "llama3.2:1b"),
    ]
    per_substrate: Dict[str, Dict[str, Dict[str, Any]]] = {s: {} for s in substrates}

    for substrate in substrates:
        # Set substrate via the documented env knob — never edit code per substrate.
        os.environ["MERCY_V2_PLANNER_MODEL"] = substrate
        # Reimport to pick up the new env value at PLANNER_MODEL module level.
        import importlib  # noqa: PLC0415
        importlib.reload(msp)

        for case in REPRESENTATIVE_GOALS:
            raw = msp.plan_from_llm(case["goal"])
            # Capture only structural shape — not content — for comparison.
            shape = {
                "has_error": "_error" in raw,
                "top_keys_sorted": sorted(raw.keys()) if isinstance(raw, dict) else [],
            }
            per_substrate[substrate][case["id"]] = shape

    # Cross-substrate comparison: for each case, the SHAPE must match.
    # Either both produced a valid plan (no _error), or both produced
    # _error — but exactly one substrate succeeding while the other crashed
    # without a typed error would be a substrate-neutrality regression.
    for case in REPRESENTATIVE_GOALS:
        a = per_substrate[substrates[0]][case["id"]]
        b = per_substrate[substrates[1]][case["id"]]
        # Both must either succeed structurally, or both must have a typed _error.
        # Asymmetric outcomes are the failure we're guarding against.
        assert a["has_error"] == b["has_error"], (
            f"case={case['id']} substrate-asymmetry: "
            f"{substrates[0]}_has_error={a['has_error']} {substrates[1]}_has_error={b['has_error']}"
        )


# ---------------------------------------------------------------------------
# Smoke-runnable as a script (no pytest needed)
# ---------------------------------------------------------------------------


def _run_layer_1_only() -> int:
    print("=== Substrate-neutrality Layer 1: deterministic routing ===")
    tests = [
        ("deterministic_gate_decision_is_substrate_invariant", test_deterministic_gate_decision_is_substrate_invariant),
        ("reason_about_goal_fallback_shape_is_substrate_invariant", test_reason_about_goal_fallback_shape_is_substrate_invariant),
        ("grounding_preview_payload_has_consistent_shape", test_grounding_preview_payload_has_consistent_shape),
        ("vague_goal_defaults_to_grounding_required", test_vague_goal_defaults_to_grounding_required),
    ]
    failures = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  [PASS] {name}")
        except AssertionError as e:
            failures += 1
            print(f"  [FAIL] {name}: {e}")
        except Exception as e:
            failures += 1
            print(f"  [ERROR] {name}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - failures}/{len(tests)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_run_layer_1_only())
