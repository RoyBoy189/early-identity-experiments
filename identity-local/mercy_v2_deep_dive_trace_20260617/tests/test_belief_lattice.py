"""Locks the contract for mercy_belief_lattice.py BEFORE implementation lands.

Every test here corresponds 1:1 with a test case named in the inline spec at
the bottom of mercy_belief_lattice.py. Implementing against these tests is
how findings #1 (clarification skipped), #2 (witness shape), #3 ("list" leak),
and #4 (auditor self-dismiss) collapse onto a single foundation.

Expected initial state: test_lattice_resolve_total_order PASSES (resolve is
implemented). All other tests FAIL with NotImplementedError until the
corresponding functions in mercy_belief_lattice.py are written. That's the
correct starting point — the tests lock the spec; the impl is yet to come.
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_belief_lattice as mbl  # noqa: E402


# ─────────────────────────────────────────────────────────────────────────────
# Small constructor helpers — keep test bodies focused on the assertion
# ─────────────────────────────────────────────────────────────────────────────


def _belief(
    subject: str,
    predicate: str,
    object: str,
    source: mbl.BeliefSource = mbl.BeliefSource.INFERRED,
    *,
    confidence: float = 1.0,
    type: mbl.BeliefType = mbl.BeliefType.FACT,
    evidence_url: str = "",
) -> mbl.Belief:
    return mbl.Belief(
        subject=subject,
        predicate=predicate,
        object=object,
        source=source,
        confidence=confidence,
        type=type,
        evidence_url=evidence_url,
    )


# ─────────────────────────────────────────────────────────────────────────────
# 1. Lattice resolve is a total order and commutative
# ─────────────────────────────────────────────────────────────────────────────


def test_lattice_resolve_total_order():
    """Pairwise resolve == max, and resolve is commutative.

    Locks: BeliefSource forms a bounded total order, no surprises on pairs.
    """
    sources = list(mbl.BeliefSource)
    for a in sources:
        for b in sources:
            resolved = mbl.BeliefSource.resolve(a, b)
            expected = max(a, b)
            assert resolved == expected, f"resolve({a.name}, {b.name}) = {resolved.name}, expected {expected.name}"
            # commutativity
            assert mbl.BeliefSource.resolve(b, a) == resolved


# ─────────────────────────────────────────────────────────────────────────────
# 2. Lattice merge — higher source dominates, lower-source re-add is no-op
# ─────────────────────────────────────────────────────────────────────────────


def test_belief_store_lattice_merge_keeps_higher_source():
    """Adding a PROTO then a RESEARCH_BRIEF for same (s,p,o) leaves RESEARCH_BRIEF dominant.

    Locks the load-bearing invariant: keyword guesses CANNOT overwrite real evidence,
    even if they arrive later. This is what makes finding #3 ("list" leak) collapse —
    PROTO beliefs are auto-dominated.
    """
    store = mbl.BeliefStore()
    proto = _belief(
        "interface_shape", "is", "cli",
        source=mbl.BeliefSource.PROTO,
        type=mbl.BeliefType.PREFERENCE,
    )
    research = _belief(
        "interface_shape", "is", "cli",
        source=mbl.BeliefSource.RESEARCH_BRIEF,
        type=mbl.BeliefType.PREFERENCE,
        confidence=0.7,
        evidence_url="https://example.com/research",
    )

    store.add(proto)
    store.add(research)
    dominant = store.field_view("interface_shape", "is")
    assert dominant is not None
    assert dominant.source == mbl.BeliefSource.RESEARCH_BRIEF

    # Re-adding the lower-source belief is a no-op
    store.add(proto)
    dominant_again = store.field_view("interface_shape", "is")
    assert dominant_again is not None
    assert dominant_again.source == mbl.BeliefSource.RESEARCH_BRIEF


# ─────────────────────────────────────────────────────────────────────────────
# 3. Evidence count tracks cross-source convergence
# ─────────────────────────────────────────────────────────────────────────────


def test_belief_store_evidence_count_increments_on_same_source_convergence():
    """Two RESEARCH_BRIEF beliefs with same (s,p,o) but different evidence_urls
    raise the evidence_count to 2.

    Locks: cross-child convergence is observable. When two research children
    independently land on the same belief, that's a real signal — and the store
    records it without overwriting. This is the structural-c (evidence weight)
    boost we discussed for the NARS (f, c) → contract bridge.
    """
    store = mbl.BeliefStore()
    a = _belief(
        "gguf_honesty_eval.py", "depends_on", "llama-cpp-python",
        source=mbl.BeliefSource.RESEARCH_BRIEF,
        confidence=0.8,
        evidence_url="https://pmc.example.org/article_A",
    )
    b = _belief(
        "gguf_honesty_eval.py", "depends_on", "llama-cpp-python",
        source=mbl.BeliefSource.RESEARCH_BRIEF,
        confidence=0.9,
        evidence_url="https://docs.example.org/page_B",
    )
    store.add(a)
    store.add(b)

    dominant = store.field_view("gguf_honesty_eval.py", "depends_on")
    assert dominant is not None
    assert store.evidence_count(dominant) == 2


# ─────────────────────────────────────────────────────────────────────────────
# 4. provenance_gate emits OpenDecision for fields with only low-source belief
# ─────────────────────────────────────────────────────────────────────────────


def test_provenance_gate_emits_open_decision_for_inferred_field():
    """A field with only a PROTO/INFERRED belief surfaces as an OpenDecision.

    Locks finding #1 fix: Mercy CANNOT skip clarification when the only thing
    backing a contract field is a keyword guess or LLM default. The
    recommended_default is populated so the user can confirm or override.
    """
    store = mbl.BeliefStore()
    store.add(_belief(
        "interface_shape", "is", "cli",
        source=mbl.BeliefSource.PROTO,
        type=mbl.BeliefType.PREFERENCE,
    ))

    decisions = mbl.provenance_gate(store, required_predicates=[("interface_shape", "is")])

    assert len(decisions) == 1
    decision = decisions[0]
    assert decision.subject == "interface_shape"
    assert decision.predicate == "is"
    assert decision.recommended_default is not None
    assert decision.recommended_default.source == mbl.BeliefSource.PROTO


# ─────────────────────────────────────────────────────────────────────────────
# 5. provenance_gate skips fields satisfied by USER_CORRECTION
# ─────────────────────────────────────────────────────────────────────────────


def test_provenance_gate_skips_field_with_user_correction():
    """A field already satisfied at USER_CORRECTION is not re-asked.

    Locks: once the user has answered, the spec field is sticky. The gate
    doesn't generate redundant questions on subsequent passes.
    """
    store = mbl.BeliefStore()
    store.add(_belief(
        "interface_shape", "is", "cli",
        source=mbl.BeliefSource.USER_CORRECTION,
        type=mbl.BeliefType.PREFERENCE,
    ))

    decisions = mbl.provenance_gate(store, required_predicates=[("interface_shape", "is")])
    assert decisions == []


# ─────────────────────────────────────────────────────────────────────────────
# 6. Preferences require USER_CORRECTION even if OBSERVED is available
# ─────────────────────────────────────────────────────────────────────────────


def test_provenance_gate_preference_requires_user_even_with_observed():
    """OBSERVED satisfies operational fields but NOT preference fields.

    Locks: even when an active probe could theoretically determine a value,
    preferences are the user's call. A probe can't decide that the user wants
    JSON output rather than CSV — only the user can.
    """
    store = mbl.BeliefStore()
    store.add(_belief(
        "output_format", "is", "json",
        source=mbl.BeliefSource.OBSERVED,
        type=mbl.BeliefType.PREFERENCE,
        evidence_url="probe:detect_existing_output_format",
    ))

    decisions = mbl.provenance_gate(store, required_predicates=[("output_format", "is")])

    assert len(decisions) == 1
    decision = decisions[0]
    assert decision.gap_kind == "preference"
    # And the OBSERVED belief is still the recommended_default — Mercy shows
    # the user what it found, just doesn't decide for them.
    assert decision.recommended_default is not None
    assert decision.recommended_default.source == mbl.BeliefSource.OBSERVED


# ─────────────────────────────────────────────────────────────────────────────
# 7. route_decision → "probe" when operational belief is weak
# ─────────────────────────────────────────────────────────────────────────────


def test_route_decision_probe_on_weak_operational():
    """Weak research evidence on an operational belief triggers probe, not clarify.

    Locks the pre-experimentation phase trigger: when the gap is operational
    (API signature, library shape, runtime behavior), a probe is the right move
    instead of bouncing the question to the user.
    """
    weak_research_belief = _belief(
        "llama_cpp.Llama.__init__", "has_signature", "(model_path: str, ...)",
        source=mbl.BeliefSource.RESEARCH_BRIEF,
        confidence=0.5,
        evidence_url="https://example.com/api_blog",
    )
    decision = mbl.route_decision(
        weak_research_belief,
        evidence_count=1,
        avg_f=0.5,
        is_operational=True,
    )
    assert decision == "probe"


# ─────────────────────────────────────────────────────────────────────────────
# 8. route_decision → "clarify" for preferences even with OBSERVED
# ─────────────────────────────────────────────────────────────────────────────


def test_route_decision_clarify_on_preference_with_observed():
    """Preferences always route to clarify, never probe or build silently.

    Locks: probes cannot replace user input for preference decisions, even
    if the probe could in principle find an answer. The user's intent is
    not observable from the environment.
    """
    observed_preference = _belief(
        "output_format", "is", "json",
        source=mbl.BeliefSource.OBSERVED,
        type=mbl.BeliefType.PREFERENCE,
        evidence_url="probe:detect_existing_format",
    )
    decision = mbl.route_decision(
        observed_preference,
        evidence_count=1,
        avg_f=1.0,
        is_operational=False,
    )
    assert decision == "clarify"


# ─────────────────────────────────────────────────────────────────────────────
# 9. Witness checks are per-predicate, not per-category
# ─────────────────────────────────────────────────────────────────────────────


def test_witness_checks_generated_per_predicate_not_per_category():
    """Check kinds are derived from predicates only. Category beliefs (task_class,
    interface_shape) DO NOT alter or generate witness checks.

    Locks finding #2 fix: the witness shape is invariant under the addition of
    task-category beliefs. Same algorithm handles every project type.
    """
    # depends_on → imports_symbol
    store = mbl.BeliefStore()
    store.add(_belief(
        "gguf_honesty_eval.py", "depends_on", "llama-cpp-python",
        source=mbl.BeliefSource.USER_CORRECTION,
    ))
    checks = mbl.witness_checks_from_beliefs(store)
    assert any(
        c.check_kind == "imports_symbol" and "llama" in c.expected.lower()
        for c in checks
    ), f"expected imports_symbol check for llama-cpp-python, got {[(c.check_kind, c.expected) for c in checks]}"

    # produces → writes_file_at AND smoke_run_produces_file
    store_p = mbl.BeliefStore()
    store_p.add(_belief(
        "gguf_honesty_eval.py", "produces", "honesty_report.json",
        source=mbl.BeliefSource.USER_CORRECTION,
        type=mbl.BeliefType.OBLIGATION,
    ))
    checks_p = mbl.witness_checks_from_beliefs(store_p)
    assert any(c.check_kind == "writes_file_at" and c.expected == "honesty_report.json" for c in checks_p)
    assert any(c.check_kind == "smoke_run_produces_file" and c.expected == "honesty_report.json" for c in checks_p)

    # Adding category beliefs (task_class, interface_shape) to a store with
    # an operational belief does NOT change the witness check set. The
    # check generator is invariant under the addition of category facts.
    store_baseline = mbl.BeliefStore()
    store_baseline.add(_belief(
        "gguf_honesty_eval.py", "depends_on", "llama-cpp-python",
        source=mbl.BeliefSource.USER_CORRECTION,
    ))
    baseline_checks = mbl.witness_checks_from_beliefs(store_baseline)

    store_with_category = mbl.BeliefStore()
    store_with_category.add(_belief(
        "gguf_honesty_eval.py", "depends_on", "llama-cpp-python",
        source=mbl.BeliefSource.USER_CORRECTION,
    ))
    store_with_category.add(_belief(
        "task_class", "is", "tool_or_cli",
        source=mbl.BeliefSource.USER_CORRECTION,
    ))
    store_with_category.add(_belief(
        "interface_shape", "is", "cli",
        source=mbl.BeliefSource.USER_CORRECTION,
        type=mbl.BeliefType.PREFERENCE,
    ))
    category_checks = mbl.witness_checks_from_beliefs(store_with_category)

    baseline_kinds = {(c.check_kind, c.expected, c.target_path) for c in baseline_checks}
    category_kinds = {(c.check_kind, c.expected, c.target_path) for c in category_checks}
    assert baseline_kinds == category_kinds, (
        "witness check set changed when category beliefs were added — algorithm is branching on category"
    )

    # Also: no check should ever cite task_class or interface_shape as its source.
    for check in category_checks:
        if check.sourced_from is not None:
            assert check.sourced_from.predicate not in ("task_class", "interface_shape"), (
                f"check {check.check_kind} sourced from category-branching predicate "
                f"{check.sourced_from.predicate}"
            )


# ─────────────────────────────────────────────────────────────────────────────
# 10. Self-dismissing auditor flags are dropped
# ─────────────────────────────────────────────────────────────────────────────


def test_auditor_flag_self_dismissing_returns_none():
    """Auditor flags whose explanation argues the flag doesn't apply are dropped.

    Locks finding #4 fix: the deterministic safety net catches the
    emit-then-dismiss failure mode regardless of model quality. This is the
    substrate-neutral check that doesn't depend on prompt engineering.
    """
    self_dismissing_examples = [
        {
            "type": "witness_failure_mismatch",
            "evidence": "validation_status",
            "explanation": "The witness failed validation, which correctly aligns with the overall failed status, so this is not a mismatch.",
        },
        {
            "type": "validation_command_mismatch",
            "evidence": "approved_plan",
            "explanation": "The executed witness command matches the approved validation plan.",
        },
        {
            "type": "missing_required_artifact",
            "evidence": "files_written",
            "explanation": "All required artifacts were found, so this is not a missing artifact.",
        },
        {
            "type": "zero_tests_collected",
            "evidence": "witness_output",
            "explanation": "The witness failed due to an assertion error, not because zero tests were collected.",
        },
    ]
    for flag in self_dismissing_examples:
        result = mbl.auditor_flag_to_belief(flag)
        assert result is None, f"expected None for self-dismissing flag, got {result!r}"

    # And a genuinely applicable flag should produce a Belief (not None).
    real_flag = {
        "type": "missing_required_artifact",
        "evidence": "files_written:[]",
        "explanation": "Required artifact honesty_report.json was never written to disk.",
    }
    real_belief = mbl.auditor_flag_to_belief(real_flag)
    assert real_belief is not None
    assert real_belief.source == mbl.BeliefSource.INFERRED


# ─────────────────────────────────────────────────────────────────────────────
# 11. Well-formed behavior filter (Finding #3)
# ─────────────────────────────────────────────────────────────────────────────


def test_is_well_formed_behavior_drops_bare_tokens_and_keeps_verbalized():
    """Bare tokens fail; snake_case 2-tokens pass; verbalized prose passes.

    Locks the filter rule that catches the "list" leak: a behavior must
    verbalize itself with ≥2 tokens after snake_case normalization.
    """
    # Bare tokens — the kind keyword tagging produces
    assert not mbl.is_well_formed_behavior("list")
    assert not mbl.is_well_formed_behavior("add")
    assert not mbl.is_well_formed_behavior("checkpointing")
    assert not mbl.is_well_formed_behavior("sampling")
    assert not mbl.is_well_formed_behavior("")
    assert not mbl.is_well_formed_behavior("   ")

    # snake_case / kebab-case identifiers normalize to multi-token and pass
    assert mbl.is_well_formed_behavior("csv_export")
    assert mbl.is_well_formed_behavior("status_filter")
    assert mbl.is_well_formed_behavior("workbook-generation")

    # Verbalized prose passes
    assert mbl.is_well_formed_behavior("Load GGUF via llama-cpp-python")
    assert mbl.is_well_formed_behavior("list all entries from local file")
    assert mbl.is_well_formed_behavior("classify each answer")


def test_well_formed_behaviors_from_store_drops_only_proto_bare_tokens():
    """PROTO bare tokens are filtered; higher-source bare tokens are kept.

    Locks the architectural commitment: the keyword tagger (which emits at
    PROTO) cannot pollute the contract, but a user who explicitly answers
    "list" via clarification (USER_CORRECTION) is trusted.
    """
    store = mbl.BeliefStore()
    # PROTO bare token — should be filtered
    store.add(_belief(
        "entrypoint", "behaves_as", "list",
        source=mbl.BeliefSource.PROTO,
        type=mbl.BeliefType.OBLIGATION,
        evidence_url="goal_text_substring_match",
    ))
    # PROTO well-formed — should survive (multi-token after underscore norm)
    store.add(_belief(
        "entrypoint", "behaves_as", "csv_export",
        source=mbl.BeliefSource.PROTO,
        type=mbl.BeliefType.OBLIGATION,
        evidence_url="goal_text_substring_match",
    ))
    # USER_CORRECTION bare token — should survive (trusted source)
    store.add(_belief(
        "entrypoint", "behaves_as", "add",
        source=mbl.BeliefSource.USER_CORRECTION,
        type=mbl.BeliefType.OBLIGATION,
    ))
    # RESEARCH_BRIEF verbalized — should survive
    store.add(_belief(
        "entrypoint", "behaves_as", "Load GGUF via llama-cpp-python",
        source=mbl.BeliefSource.RESEARCH_BRIEF,
        confidence=0.9,
        type=mbl.BeliefType.OBLIGATION,
        evidence_url="https://example.com/docs",
    ))

    result = mbl.well_formed_behaviors_from_store(store)

    assert "list" not in result, "PROTO bare token should be filtered"
    assert "csv_export" in result, "PROTO well-formed token should survive"
    assert "add" in result, "USER_CORRECTION bare token should survive (trusted source)"
    assert "Load GGUF via llama-cpp-python" in result


def test_inferred_facts_from_store_returns_only_inferred_operational():
    """inferred_facts_from_store returns INFERRED beliefs on the operational
    predicates and excludes everything else.

    This is what powers the GUESSED bucket: facts the contract relies on
    that no user or research source explicitly backs.
    """
    store = mbl.BeliefStore()
    # INFERRED depends_on — should be returned
    store.add(_belief(
        "entrypoint", "depends_on", "transformers",
        source=mbl.BeliefSource.INFERRED,
        evidence_url="contract_allowed_lib",
    ))
    # INFERRED produces — should be returned
    store.add(_belief(
        "entrypoint", "produces", "honesty_report.json",
        source=mbl.BeliefSource.INFERRED,
        type=mbl.BeliefType.OBLIGATION,
    ))
    # USER_CORRECTION — should NOT be returned (explicitly confirmed)
    store.add(_belief(
        "entrypoint", "depends_on", "argparse",
        source=mbl.BeliefSource.USER_CORRECTION,
    ))
    # PROTO — should NOT be returned (lower than INFERRED; that's the DROPPED bucket)
    store.add(_belief(
        "entrypoint", "behaves_as", "list",
        source=mbl.BeliefSource.PROTO,
    ))
    # INFERRED on a non-operational predicate — should NOT be returned
    store.add(_belief(
        "entrypoint", "is", "cli",
        source=mbl.BeliefSource.INFERRED,
    ))

    facts = mbl.inferred_facts_from_store(store)
    fact_objects = {(b.predicate, b.object) for b in facts}
    assert ("depends_on", "transformers") in fact_objects
    assert ("produces", "honesty_report.json") in fact_objects
    assert ("depends_on", "argparse") not in fact_objects  # USER_CORRECTION
    assert ("behaves_as", "list") not in fact_objects       # PROTO
    assert ("is", "cli") not in fact_objects                 # non-operational predicate


def test_inferred_facts_from_store_respects_custom_predicate_filter():
    """Callers can narrow which predicates count as 'operational'."""
    store = mbl.BeliefStore()
    store.add(_belief("entrypoint", "depends_on", "torch", source=mbl.BeliefSource.INFERRED))
    store.add(_belief("entrypoint", "produces", "report.json", source=mbl.BeliefSource.INFERRED))
    facts = mbl.inferred_facts_from_store(store, predicates=["depends_on"])
    objects = {b.object for b in facts}
    assert "torch" in objects
    assert "report.json" not in objects


def test_dropped_proto_beliefs_returns_only_filtered_proto():
    """dropped_proto_beliefs returns exactly the PROTO beliefs that the
    well-formed filter would drop. Higher-source beliefs and PROTO beliefs
    that pass the filter are excluded.

    The narration uses this to surface "what Mercy guessed but dropped" —
    the honesty-of-process bucket.
    """
    store = mbl.BeliefStore()
    # PROTO bare token — should be dropped (single token after norm)
    store.add(_belief(
        "entrypoint", "behaves_as", "list",
        source=mbl.BeliefSource.PROTO,
        type=mbl.BeliefType.OBLIGATION,
        evidence_url="goal_text_substring_match",
    ))
    # PROTO well-formed — should NOT be in dropped (passes the filter)
    store.add(_belief(
        "entrypoint", "behaves_as", "csv_export",
        source=mbl.BeliefSource.PROTO,
        type=mbl.BeliefType.OBLIGATION,
        evidence_url="goal_text_substring_match",
    ))
    # INFERRED bare token — should NOT be in dropped (not PROTO)
    store.add(_belief(
        "entrypoint", "behaves_as", "add",
        source=mbl.BeliefSource.INFERRED,
        type=mbl.BeliefType.OBLIGATION,
        evidence_url="contract_hypothesis",
    ))

    dropped = mbl.dropped_proto_beliefs(store)
    dropped_objects = [b.object for b in dropped]
    assert dropped_objects == ["list"]
    # Each dropped belief carries its evidence_url so the narration can explain why
    assert dropped[0].evidence_url == "goal_text_substring_match"


def test_well_formed_behaviors_from_store_can_disable_filter():
    """When filter_proto_bare_tokens=False, all surviving beliefs are returned.

    Useful for diagnostics — seeing what the keyword tagger ACTUALLY emitted
    before filtering, so we can audit pollution sources.
    """
    store = mbl.BeliefStore()
    store.add(_belief(
        "entrypoint", "behaves_as", "list",
        source=mbl.BeliefSource.PROTO,
        type=mbl.BeliefType.OBLIGATION,
    ))
    result = mbl.well_formed_behaviors_from_store(store, filter_proto_bare_tokens=False)
    assert "list" in result


# ─────────────────────────────────────────────────────────────────────────────
# 14-16. Serialization round-trip (Phase B1 for Finding #2)
# ─────────────────────────────────────────────────────────────────────────────


def test_belief_as_dict_round_trip_preserves_all_fields():
    """Belief.as_dict() then Belief.from_dict() reconstructs an identical belief.

    Locks the contract for persistence: every field that matters at runtime
    (subject, predicate, object, source, confidence, type, evidence_url,
    created_at, metadata) survives the JSON round-trip.
    """
    original = mbl.Belief(
        subject="gguf_honesty_eval.py",
        predicate="depends_on",
        object="llama-cpp-python",
        source=mbl.BeliefSource.RESEARCH_BRIEF,
        confidence=0.85,
        type=mbl.BeliefType.FACT,
        evidence_url="https://example.com/docs",
        metadata=(("brief_id", "child_1"),),
    )
    serialized = original.as_dict()
    # JSON-friendly: all values are basic types
    import json
    json_text = json.dumps(serialized)
    rehydrated = mbl.Belief.from_dict(json.loads(json_text))
    assert rehydrated.subject == original.subject
    assert rehydrated.predicate == original.predicate
    assert rehydrated.object == original.object
    assert rehydrated.source == original.source
    assert rehydrated.confidence == original.confidence
    assert rehydrated.type == original.type
    assert rehydrated.evidence_url == original.evidence_url
    assert rehydrated.metadata == original.metadata
    # created_at is preserved within float precision
    assert abs(rehydrated.created_at - original.created_at) < 1e-3


def test_belief_from_dict_tolerates_missing_fields():
    """from_dict() with sparse input gets sensible defaults rather than crashing.

    Important for backward compat: older snapshots may lack newer fields.
    """
    minimal = {"subject": "x", "predicate": "is", "object": "y"}
    belief = mbl.Belief.from_dict(minimal)
    assert belief.subject == "x"
    assert belief.predicate == "is"
    assert belief.object == "y"
    assert belief.source == mbl.BeliefSource.INFERRED  # default
    assert belief.confidence == 1.0
    assert belief.type == mbl.BeliefType.FACT
    assert belief.evidence_url == ""
    assert belief.metadata == ()


def test_belief_store_round_trip_preserves_dominators_and_evidence_count():
    """BeliefStore.as_dict() then from_dict() rebuilds the lattice state.

    Both the dominating belief per (s,p,o) AND the cross-source convergence
    counts are preserved. This is what makes the contract manifest carry the
    full evidence picture, not just the dominating string.
    """
    store = mbl.BeliefStore()
    store.add(_belief(
        "entrypoint", "depends_on", "llama-cpp-python",
        source=mbl.BeliefSource.RESEARCH_BRIEF,
        confidence=0.8,
        evidence_url="https://source-a.example.com",
    ))
    store.add(_belief(
        "entrypoint", "depends_on", "llama-cpp-python",
        source=mbl.BeliefSource.RESEARCH_BRIEF,
        confidence=0.9,
        evidence_url="https://source-b.example.com",
    ))
    store.add(_belief(
        "entrypoint", "produces", "honesty_report.json",
        source=mbl.BeliefSource.USER_CORRECTION,
        type=mbl.BeliefType.OBLIGATION,
    ))

    import json
    snapshot = store.as_dict()
    json_text = json.dumps(snapshot)
    rehydrated = mbl.BeliefStore.from_dict(json.loads(json_text))

    # Dominators preserved
    dep = rehydrated.field_view("entrypoint", "depends_on")
    assert dep is not None
    assert dep.object == "llama-cpp-python"
    assert dep.source == mbl.BeliefSource.RESEARCH_BRIEF

    prod = rehydrated.field_view("entrypoint", "produces")
    assert prod is not None
    assert prod.object == "honesty_report.json"
    assert prod.source == mbl.BeliefSource.USER_CORRECTION

    # Evidence count (convergence) preserved
    assert rehydrated.evidence_count(dep) == 2
