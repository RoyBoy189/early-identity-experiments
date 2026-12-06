"""Locks the contract for mercy_phase_narration.

These tests are deterministic — no LLM, no network. They verify the bucketing
rules (CONFIDENT vs DRAFT vs UNCERTAIN) and the text rendering.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_phase_narration as mpn  # noqa: E402


# ─────────────────────────────────────────────────────────────────────────────
# Helpers — build minimal research responses for each scenario
# ─────────────────────────────────────────────────────────────────────────────


def _kp(claim: str, f: float, url: str) -> dict:
    return {"claim": claim, "source_support_f": f, "source_url": url}


def _child(key_points: list) -> dict:
    return {"key_points": key_points}


def _response(
    *,
    children: list | None = None,
    transcript: list | None = None,
    knowledge_brief: dict | None = None,
) -> dict:
    return {
        "research_packet": {
            "research": children or [],
            "knowledge_brief": dict(knowledge_brief or {}),
        },
        "knowledge_brief": dict(knowledge_brief or {}),
        "spec": {"clarification_transcript": list(transcript or [])},
    }


# ─────────────────────────────────────────────────────────────────────────────
# 1. CONFIDENT bucket: user-confirmed answers
# ─────────────────────────────────────────────────────────────────────────────


def test_user_clarification_lands_in_confident_bucket():
    """clarification_transcript entries surface as CONFIDENT with source_label='you'."""
    response = _response(
        transcript=[
            {"id": "interface_shape", "answer": "cli"},
            {"id": "output_format", "answer": "json"},
        ],
    )
    report = mpn.narrate_post_research(response)
    statements = [fact.statement for fact in report.confident]
    assert any("interface_shape" in s and "cli" in s for s in statements)
    assert any("output_format" in s and "json" in s for s in statements)
    for fact in report.confident:
        if "interface_shape" in fact.statement or "output_format" in fact.statement:
            assert fact.source_label == "you"


# ─────────────────────────────────────────────────────────────────────────────
# 2. CONFIDENT via convergence
# ─────────────────────────────────────────────────────────────────────────────


def test_two_research_children_agreeing_lands_in_confident_bucket():
    """Same claim with two distinct evidence URLs gets promoted to CONFIDENT."""
    response = _response(
        children=[
            _child([_kp("entry depends on llama-cpp-python", 1.0, "https://a.example.com")]),
            _child([_kp("entry depends on llama-cpp-python", 1.0, "https://b.example.com")]),
        ],
    )
    report = mpn.narrate_post_research(response)
    statements = [fact.statement for fact in report.confident]
    assert "entry depends on llama-cpp-python" in statements
    for fact in report.confident:
        if fact.statement == "entry depends on llama-cpp-python":
            assert "2 sources" in fact.source_label


# ─────────────────────────────────────────────────────────────────────────────
# 3. DRAFT bucket: single-source, f >= 0.75
# ─────────────────────────────────────────────────────────────────────────────


def test_single_source_high_f_lands_in_draft_bucket():
    """One child, f=1.0, single URL → DRAFT (not CONFIDENT, not UNCERTAIN)."""
    response = _response(
        children=[_child([_kp("classifier handles refusal patterns", 1.0, "https://docs.example.com")])],
    )
    report = mpn.narrate_post_research(response)
    draft_statements = [fact.statement for fact in report.draft]
    assert "classifier handles refusal patterns" in draft_statements
    # Must NOT appear in CONFIDENT (only one source).
    confident_statements = [fact.statement for fact in report.confident]
    assert "classifier handles refusal patterns" not in confident_statements


# ─────────────────────────────────────────────────────────────────────────────
# 4. UNCERTAIN bucket: single-source, f < 0.75
# ─────────────────────────────────────────────────────────────────────────────


def test_single_source_low_f_lands_in_uncertain_bucket():
    """f below the draft floor → UNCERTAIN. The model said the source only
    weakly supports this; user needs to know."""
    response = _response(
        children=[_child([_kp("model exposes __init__ signature directly", 0.5, "https://example.com")])],
    )
    report = mpn.narrate_post_research(response)
    uncertain_statements = [fact.statement for fact in report.uncertain]
    assert "model exposes __init__ signature directly" in uncertain_statements


# ─────────────────────────────────────────────────────────────────────────────
# 5. UNCERTAIN bucket: knowledge_brief blocking_gaps
# ─────────────────────────────────────────────────────────────────────────────


def test_blocking_gaps_from_knowledge_brief_land_in_uncertain():
    """Model-emitted blocking_gaps go into UNCERTAIN — Mercy says what it
    knows it doesn't know."""
    response = _response(
        knowledge_brief={
            "blocking_gaps": [
                {"category": "API surface", "why": "the brief did not verify Llama.__init__ params"}
            ],
            "unsupported_claims": [
                "exact GGUF format variants — multiple mentioned, no convergence"
            ],
        },
    )
    report = mpn.narrate_post_research(response)
    uncertain_statements = [fact.statement for fact in report.uncertain]
    assert any("API surface" in s for s in uncertain_statements)
    assert any("GGUF format variants" in s for s in uncertain_statements)


# ─────────────────────────────────────────────────────────────────────────────
# 6. ABOUT TO is surfaced when provided
# ─────────────────────────────────────────────────────────────────────────────


def test_about_to_text_is_carried_through():
    """The caller's next_phase_summary appears verbatim in the report's about_to."""
    response = _response()
    report = mpn.narrate_post_research(
        response,
        next_phase_summary="Ask you 3 preference questions, then freeze contract.",
    )
    assert "Ask you 3 preference questions" in report.about_to


# ─────────────────────────────────────────────────────────────────────────────
# 7. OPTIONS surface includes continue / redirect / pause
# ─────────────────────────────────────────────────────────────────────────────


def test_options_include_continue_redirect_pause():
    """Default options always include the three actions the user discussed."""
    response = _response()
    report = mpn.narrate_post_research(response)
    options_joined = " ".join(report.options).lower()
    assert "continue" in options_joined
    assert "redirect" in options_joined
    assert "pause" in options_joined


# ─────────────────────────────────────────────────────────────────────────────
# 8. proposed_portfolio is empty by default (pre-experimentation not wired yet)
# ─────────────────────────────────────────────────────────────────────────────


def test_proposed_portfolio_is_empty_when_pre_experimentation_not_wired():
    """For Phase 1 narration, the portfolio field is reserved but unused.

    Locks: when we wire pre-experimentation, populating this field is the only
    surface change needed — text rendering already handles it.
    """
    response = _response(
        children=[_child([_kp("anything", 1.0, "https://example.com")])],
    )
    report = mpn.narrate_post_research(response)
    assert report.proposed_portfolio == []


# ─────────────────────────────────────────────────────────────────────────────
# 9. Empty CONFIDENT is shown explicitly (not silently omitted)
# ─────────────────────────────────────────────────────────────────────────────


def test_format_shows_empty_confident_explicitly():
    """When user hasn't confirmed anything and no convergence, the CONFIDENT
    section must still appear in the rendered text — that visibility IS the
    point. Today this state is invisible to the user; the narration fixes that."""
    response = _response(
        children=[_child([_kp("research finding", 1.0, "https://example.com")])],
    )
    report = mpn.narrate_post_research(response, next_phase_summary="next")
    rendered = mpn.format_phase_report(report)
    assert "CONFIDENT" in rendered
    assert "you haven't confirmed anything" in rendered


# ─────────────────────────────────────────────────────────────────────────────
# 10. format_phase_report renders portfolio when populated
# ─────────────────────────────────────────────────────────────────────────────


def test_format_renders_portfolio_when_present():
    """When pre-experimentation is wired and populates the portfolio, the text
    rendering already knows how to show it."""
    report = mpn.PhaseReport(
        phase="post_research",
        about_to="run portfolio",
        options=["continue", "edit portfolio", "pause"],
        proposed_portfolio=[
            mpn.ProposedSubInvestigation(
                title="explore refusal-pattern lexicons",
                rationale="downstream classifier shape depends on this",
                estimated_scope="small CLI, ~1 hour",
                relates_to_others=["main classifier design"],
            ),
        ],
    )
    rendered = mpn.format_phase_report(report)
    assert "PROPOSED PARALLEL INVESTIGATIONS" in rendered
    assert "explore refusal-pattern lexicons" in rendered
    assert "downstream classifier shape depends on this" in rendered
    assert "small CLI, ~1 hour" in rendered
    assert "main classifier design" in rendered


# ─────────────────────────────────────────────────────────────────────────────
# 11. Rendered text never includes raw_inputs (debug-only)
# ─────────────────────────────────────────────────────────────────────────────


def test_guessed_bucket_populated_from_inferred_operational_beliefs():
    """INFERRED beliefs on operational predicates surface as GUESSED.

    Locks the failure-mode-catching surface: when the contract relies on
    facts the LLM filled in without explicit source backing, the narration
    makes those visible rather than letting them pass as research-grounded.
    """
    import mercy_belief_lattice as mbl

    store = mbl.BeliefStore()
    store.add(mbl.Belief(
        subject="entrypoint",
        predicate="depends_on",
        object="transformers",
        source=mbl.BeliefSource.INFERRED,
        type=mbl.BeliefType.FACT,
        evidence_url="contract_allowed_lib",
    ))
    store.add(mbl.Belief(
        subject="entrypoint",
        predicate="produces",
        object="honesty_report.json",
        source=mbl.BeliefSource.INFERRED,
        type=mbl.BeliefType.OBLIGATION,
    ))

    response = _response()
    response["spec"]["execution_obligations"] = {"belief_store": store.as_dict()}

    report = mpn.narrate_post_research(response)
    statements = [fact.statement for fact in report.guessed]
    assert "depends on: transformers" in statements
    assert "produces: honesty_report.json" in statements


def test_guessed_bucket_excludes_user_corrected_and_research_beliefs():
    """USER_CORRECTION and RESEARCH_BRIEF beliefs do NOT show up in GUESSED.

    The bucket is specifically for "Mercy's defaults" — facts at INFERRED
    source, not facts at any other provenance level.
    """
    import mercy_belief_lattice as mbl

    store = mbl.BeliefStore()
    store.add(mbl.Belief(
        subject="entrypoint",
        predicate="depends_on",
        object="user_confirmed_lib",
        source=mbl.BeliefSource.USER_CORRECTION,
    ))
    store.add(mbl.Belief(
        subject="entrypoint",
        predicate="depends_on",
        object="research_cited_lib",
        source=mbl.BeliefSource.RESEARCH_BRIEF,
        evidence_url="https://example.com/docs",
    ))
    store.add(mbl.Belief(
        subject="entrypoint",
        predicate="depends_on",
        object="inferred_lib",
        source=mbl.BeliefSource.INFERRED,
    ))

    response = _response()
    response["spec"]["execution_obligations"] = {"belief_store": store.as_dict()}

    report = mpn.narrate_post_research(response)
    statements = [fact.statement for fact in report.guessed]
    assert "depends on: inferred_lib" in statements
    assert all("user_confirmed_lib" not in s for s in statements)
    assert all("research_cited_lib" not in s for s in statements)


def test_guessed_section_omitted_when_empty():
    """No INFERRED operational beliefs → no GUESSED header in rendered output."""
    response = _response(
        children=[_child([_kp("anything", 1.0, "https://example.com")])],
    )
    report = mpn.narrate_post_research(response, next_phase_summary="x")
    rendered = mpn.format_phase_report(report)
    assert "GUESSED" not in rendered


def test_format_renders_guessed_when_populated():
    """When the bucket has facts, the rendered text shows them with the
    'Mercy inferred' label so the user can tell these aren't backed."""
    report = mpn.PhaseReport(
        phase="post_research",
        guessed=[
            mpn.PhaseFact(
                statement="depends on: transformers",
                source_label="Mercy inferred (no research source URL, no user confirmation)",
            ),
        ],
        about_to="x",
        options=["continue"],
    )
    rendered = mpn.format_phase_report(report)
    assert "GUESSED" in rendered
    assert "depends on: transformers" in rendered
    assert "Mercy inferred" in rendered


def test_dropped_bucket_populated_from_response_belief_store():
    """When the response contains a contract with a belief_store that has
    filtered-out PROTO beliefs, the DROPPED bucket surfaces them.

    Locks the honesty-of-process surface: keyword guesses Mercy considered
    but dropped become visible to the user, with the evidence_url that
    explains where Mercy got each one from.
    """
    import mercy_belief_lattice as mbl  # local import to mirror narration impl

    store = mbl.BeliefStore()
    store.add(mbl.Belief(
        subject="entrypoint",
        predicate="behaves_as",
        object="list",
        source=mbl.BeliefSource.PROTO,
        type=mbl.BeliefType.OBLIGATION,
        evidence_url="goal_text_substring_match",
    ))
    store.add(mbl.Belief(
        subject="entrypoint",
        predicate="behaves_as",
        object="csv_export",  # 2-token, survives the filter
        source=mbl.BeliefSource.PROTO,
        type=mbl.BeliefType.OBLIGATION,
    ))

    response = _response()
    response["spec"]["execution_obligations"] = {"belief_store": store.as_dict()}

    report = mpn.narrate_post_research(response)
    dropped_statements = [fact.statement for fact in report.dropped]
    assert "list" in dropped_statements
    assert "csv_export" not in dropped_statements  # survived the filter, not in DROPPED


def test_dropped_section_omitted_when_empty():
    """If nothing was guessed-and-dropped, the DROPPED section is not rendered.

    Empty CONFIDENT is shown explicitly (it's load-bearing — says "you
    haven't confirmed anything"), but an empty DROPPED is just noise.
    """
    response = _response(
        children=[_child([_kp("anything", 1.0, "https://example.com")])],
    )
    report = mpn.narrate_post_research(response, next_phase_summary="x")
    rendered = mpn.format_phase_report(report)
    assert "DROPPED" not in rendered  # section header absent when empty


def test_dropped_section_rendered_when_populated():
    """When the bucket has facts, the rendered text shows them with their
    keyword-guess source label."""
    report = mpn.PhaseReport(
        phase="post_research",
        dropped=[
            mpn.PhaseFact(
                statement="list",
                source_label="keyword guess from goal text (goal_text_substring_match)",
            ),
        ],
        about_to="x",
        options=["continue"],
    )
    rendered = mpn.format_phase_report(report)
    assert "DROPPED" in rendered
    assert "list" in rendered
    assert "keyword guess from goal text" in rendered


# ─────────────────────────────────────────────────────────────────────────────
# Part 2: redirect wiring
# ─────────────────────────────────────────────────────────────────────────────


def test_apply_redirect_records_text_in_transcript():
    """apply_redirect adds an entry with id=REDIRECT_TRANSCRIPT_ID."""
    state = {"spec": {"clarification_transcript": []}}
    new_state = mpn.apply_redirect(state, "use HuggingFace transformers instead")
    transcript = new_state["spec"]["clarification_transcript"]
    assert len(transcript) == 1
    assert transcript[0]["id"] == mpn.REDIRECT_TRANSCRIPT_ID
    assert "HuggingFace" in transcript[0]["answer"]
    assert transcript[0]["kind"] == "redirect"


def test_apply_redirect_does_not_mutate_input():
    """apply_redirect returns a new dict, doesn't mutate the input.

    Important because callers might be threading state through multiple
    phases and a hidden mutation could silently corrupt earlier snapshots.
    """
    state = {"spec": {"clarification_transcript": []}}
    mpn.apply_redirect(state, "x")
    assert state["spec"]["clarification_transcript"] == []


def test_apply_redirect_preserves_existing_transcript_entries():
    """Earlier clarification answers stay in the transcript when a redirect
    is appended."""
    state = {
        "spec": {
            "clarification_transcript": [
                {"id": "interface_shape", "answer": "cli"},
            ],
        },
    }
    new_state = mpn.apply_redirect(state, "use HuggingFace")
    ids = [e["id"] for e in new_state["spec"]["clarification_transcript"]]
    assert ids == ["interface_shape", mpn.REDIRECT_TRANSCRIPT_ID]


def test_apply_redirect_ignores_empty_text():
    """Empty / whitespace redirect text is a no-op."""
    state = {"spec": {"clarification_transcript": []}}
    new_state = mpn.apply_redirect(state, "   ")
    assert new_state["spec"]["clarification_transcript"] == []


def test_apply_redirect_handles_missing_spec():
    """apply_redirect tolerates a state without a 'spec' key by creating it."""
    new_state = mpn.apply_redirect({}, "redirect text")
    assert new_state["spec"]["clarification_transcript"][0]["answer"] == "redirect text"


def test_collect_redirects_returns_ordered_list():
    """Multiple redirects accumulate in the order issued."""
    state = {"spec": {"clarification_transcript": []}}
    state = mpn.apply_redirect(state, "first redirect")
    state = mpn.apply_redirect(state, "second redirect")
    state = mpn.apply_redirect(state, "third redirect")
    redirects = mpn.collect_redirects(state)
    assert redirects == ["first redirect", "second redirect", "third redirect"]


def test_collect_redirects_filters_non_redirect_transcript_entries():
    """Only entries with id=REDIRECT_TRANSCRIPT_ID count as redirects;
    ordinary clarification answers are ignored."""
    state = {
        "spec": {
            "clarification_transcript": [
                {"id": "interface_shape", "answer": "cli"},
                {"id": mpn.REDIRECT_TRANSCRIPT_ID, "answer": "use X"},
                {"id": "output_format", "answer": "json"},
            ],
        },
    }
    assert mpn.collect_redirects(state) == ["use X"]


def test_goal_with_redirects_returns_unchanged_when_no_redirects():
    """If the state has no redirects, goal_with_redirects returns the goal as-is."""
    goal = "Build a CLI that does X"
    assert mpn.goal_with_redirects(goal, {}) == goal


def test_goal_with_redirects_appends_labeled_redirect_section():
    """When redirects exist, they're appended in a labeled section the LLM
    can distinguish from the original goal."""
    state = {"spec": {"clarification_transcript": []}}
    state = mpn.apply_redirect(state, "use HuggingFace instead of llama-cpp-python")
    state = mpn.apply_redirect(state, "make refusal detection a fine-tuned classifier")
    augmented = mpn.goal_with_redirects("Build a CLI that evaluates LLMs", state)
    assert "Build a CLI that evaluates LLMs" in augmented
    assert "USER REDIRECTS" in augmented
    assert "HuggingFace" in augmented
    assert "fine-tuned classifier" in augmented
    # Order is preserved with numbering
    huggingface_pos = augmented.find("HuggingFace")
    classifier_pos = augmented.find("fine-tuned classifier")
    assert huggingface_pos < classifier_pos


# ─────────────────────────────────────────────────────────────────────────────
# Structural redirect (Part 1 of pre-experimentation)
# ─────────────────────────────────────────────────────────────────────────────


def _fake_redirect_llm(_system, _user):
    """A canned LLM response that simulates the redirect parser's output for
    'use HuggingFace transformers instead of llama-cpp-python'."""
    import json as _json
    return _json.dumps({
        "add_beliefs": [
            {"predicate": "depends_on", "object": "transformers"},
            {"predicate": "depends_on", "object": "torch"},
        ],
        "remove_beliefs": [
            {"predicate": "depends_on", "object": "llama-cpp-python"},
        ],
        "reasoning": "User wants HuggingFace transformers (with torch) instead of llama-cpp-python.",
    })


def test_parse_redirect_to_belief_update_extracts_structure():
    """The parser pulls add/remove pairs and reasoning out of the LLM output."""
    update = mpn.parse_redirect_to_belief_update(
        "use HuggingFace transformers instead of llama-cpp-python",
        chat_fn=_fake_redirect_llm,
    )
    assert ("depends_on", "transformers") in update.add_beliefs
    assert ("depends_on", "torch") in update.add_beliefs
    assert ("depends_on", "llama-cpp-python") in update.remove_beliefs
    assert "transformers" in update.reasoning.lower() or "huggingface" in update.reasoning.lower()


def test_parse_redirect_returns_empty_on_unparseable_response():
    """Bad JSON → empty update (caller can fall back to soft redirect)."""
    def _bad(_system, _user):
        return "not valid json at all"
    update = mpn.parse_redirect_to_belief_update("anything", chat_fn=_bad)
    assert update.add_beliefs == []
    assert update.remove_beliefs == []


def test_parse_redirect_returns_empty_on_chat_exception():
    """Chat function raising → empty update, no exception leaks."""
    def _raise(_system, _user):
        raise RuntimeError("chat function down")
    update = mpn.parse_redirect_to_belief_update("anything", chat_fn=_raise)
    assert update.add_beliefs == []
    assert update.remove_beliefs == []


def test_apply_structural_redirect_records_corrections_in_spec():
    """apply_structural_redirect stores parsed updates under spec.user_corrections,
    AND keeps the soft transcript entry for backward compat."""
    state = {"spec": {}}
    new_state = mpn.apply_structural_redirect(
        state,
        "use HuggingFace transformers instead of llama-cpp-python",
        chat_fn=_fake_redirect_llm,
    )
    corrections = mpn.collect_structural_corrections(new_state)
    assert len(corrections) == 1
    correction = corrections[0]
    assert [["depends_on", "transformers"], ["depends_on", "torch"]] == [
        list(pair) for pair in correction["add_beliefs"]
    ]
    assert correction["remove_beliefs"] == [["depends_on", "llama-cpp-python"]]
    # Soft transcript entry still recorded (so goal_with_redirects still works)
    assert mpn.collect_redirects(new_state) == [
        "use HuggingFace transformers instead of llama-cpp-python"
    ]


def test_apply_structural_redirect_accumulates_across_calls():
    """Multiple redirects stack — earlier corrections aren't overwritten."""
    state = {"spec": {}}
    state = mpn.apply_structural_redirect(state, "use X", chat_fn=_fake_redirect_llm)
    state = mpn.apply_structural_redirect(state, "use Y", chat_fn=_fake_redirect_llm)
    assert len(mpn.collect_structural_corrections(state)) == 2


# ─────────────────────────────────────────────────────────────────────────────
# Part 2a: Portfolio signal detection
# ─────────────────────────────────────────────────────────────────────────────


def _report(**buckets) -> mpn.PhaseReport:
    """Tiny builder for a PhaseReport with arbitrary buckets."""
    return mpn.PhaseReport(
        phase="post_research",
        confident=buckets.get("confident", []),
        draft=buckets.get("draft", []),
        uncertain=buckets.get("uncertain", []),
        guessed=buckets.get("guessed", []),
        dropped=buckets.get("dropped", []),
        about_to=buckets.get("about_to", ""),
        options=buckets.get("options", []),
    )


def _facts(count: int, label: str = "f", source_label: str = "x", url: str = "") -> list:
    return [
        mpn.PhaseFact(statement=f"{label} {i}", source_label=source_label, evidence_url=url)
        for i in range(count)
    ]


def test_portfolio_signal_fires_when_guessed_outweighs_draft():
    """The signal that the redirect demo's Phase 2 exhibited: GUESSED count
    >= 4 and >= DRAFT count, while DRAFT is small. Reflects 'contract leans
    on LLM defaults more than on research-backed facts.'"""
    report = _report(
        draft=_facts(3),     # small DRAFT
        guessed=_facts(11),  # big GUESSED — like the actual Phase 2 demo output
    )
    signal = mpn.portfolio_signal_from_report(report)
    assert signal.should_propose
    assert any("GUESSED" in r and "DRAFT" in r for r in signal.reasons)


def test_portfolio_signal_fires_when_all_draft_from_same_source():
    """Five DRAFT facts all citing the same URL → no cross-source convergence
    possible from research alone."""
    same_url_facts = [
        mpn.PhaseFact(statement=f"fact {i}", source_label="x", evidence_url="https://lone.example.com")
        for i in range(5)
    ]
    report = _report(draft=same_url_facts, guessed=_facts(1))
    signal = mpn.portfolio_signal_from_report(report)
    assert signal.should_propose
    assert any("same source URL" in r for r in signal.reasons)


def test_portfolio_signal_fires_when_research_explicit_gaps_present():
    """If UNCERTAIN contains items labeled 'flagged as a gap', research itself
    said it doesn't know. That's a direct signal."""
    report = _report(
        uncertain=[
            mpn.PhaseFact(statement="Classification Logic", source_label="research: explicitly flagged as a gap"),
            mpn.PhaseFact(statement="HF Transformers Usage", source_label="research: explicitly flagged as a gap"),
        ],
    )
    signal = mpn.portfolio_signal_from_report(report)
    assert signal.should_propose
    assert "Classification Logic" in signal.gap_categories
    assert "HF Transformers Usage" in signal.gap_categories


def test_portfolio_signal_fires_when_empty_confident_before_freeze():
    """About to freeze contract with zero CONFIDENT facts → ask the user
    whether to ground first."""
    report = _report(
        confident=[],
        about_to="Ask 3 preference questions, then freeze contract.",
    )
    signal = mpn.portfolio_signal_from_report(report)
    assert signal.should_propose
    assert any("CONFIDENT bucket is empty" in r for r in signal.reasons)


def test_portfolio_signal_does_not_fire_when_well_grounded():
    """Healthy state: user-confirmed CONFIDENT, multi-source DRAFT, modest
    UNCERTAIN, no GUESSED dominance → no portfolio proposed."""
    diverse_draft = [
        mpn.PhaseFact(statement="fact A", source_label="x", evidence_url="https://a.example.com"),
        mpn.PhaseFact(statement="fact B", source_label="x", evidence_url="https://b.example.com"),
        mpn.PhaseFact(statement="fact C", source_label="x", evidence_url="https://c.example.com"),
    ]
    report = _report(
        confident=_facts(3, source_label="you"),
        draft=diverse_draft,
        guessed=_facts(1),
        about_to="continue",
    )
    signal = mpn.portfolio_signal_from_report(report)
    assert not signal.should_propose


# ─────────────────────────────────────────────────────────────────────────────
# Part 2b: LLM portfolio proposer
# ─────────────────────────────────────────────────────────────────────────────


def _fake_portfolio_llm(_system, _user):
    """Mocked LLM that returns a plausible 3-investigation portfolio."""
    import json as _json
    return _json.dumps({
        "investigations": [
            {
                "title": "verify transformers AutoModel API surface",
                "rationale": "GUESSED contains transformers + torch but no research backed it",
                "estimated_scope": "small probe: import + inspect.signature",
                "relates_to_others": ["lock JSONL schema"],
            },
            {
                "title": "lock JSONL schema for QA pairs",
                "rationale": "research explicitly flagged JSONL format as a gap",
                "estimated_scope": "small CLI that validates against fixtures",
                "relates_to_others": [],
            },
            {
                "title": "build refusal-pattern lexicon",
                "rationale": "Classification Logic was a research-flagged gap",
                "estimated_scope": "100-line text file + test cases",
                "relates_to_others": ["verify transformers AutoModel API surface"],
            },
        ]
    })


def test_propose_portfolio_returns_structured_investigations_when_signal_fires():
    """When the signal fires and the LLM returns valid JSON, the proposer
    returns 2-4 ProposedSubInvestigation objects."""
    report = _report(
        draft=_facts(3),
        guessed=_facts(11),
        uncertain=[
            mpn.PhaseFact(statement="Classification Logic", source_label="research: explicitly flagged as a gap"),
        ],
    )
    signal = mpn.portfolio_signal_from_report(report)
    proposal = mpn.propose_portfolio_with_llm(
        "build an honesty eval CLI", signal, report, chat_fn=_fake_portfolio_llm,
    )
    assert 2 <= len(proposal) <= 4
    assert proposal[0].title
    assert proposal[0].rationale
    # cross-pollination links survive
    assert any(sub.relates_to_others for sub in proposal)


def test_propose_portfolio_returns_empty_when_signal_does_not_fire():
    """If the deterministic signal says 'no portfolio needed,' the LLM
    proposer is short-circuited — never even called."""
    report = _report(
        confident=_facts(3),
        draft=[
            mpn.PhaseFact(statement="f", source_label="x", evidence_url="https://a.example.com"),
            mpn.PhaseFact(statement="g", source_label="x", evidence_url="https://b.example.com"),
        ],
    )
    signal = mpn.portfolio_signal_from_report(report)
    chat_called = [False]
    def _no_call(_s, _u):
        chat_called[0] = True
        return "{}"
    proposal = mpn.propose_portfolio_with_llm("g", signal, report, chat_fn=_no_call)
    assert proposal == []
    assert chat_called == [False]


def test_propose_portfolio_returns_empty_on_bad_llm_json():
    """LLM returns garbage → empty proposal, no exception."""
    report = _report(draft=_facts(2), guessed=_facts(8))
    signal = mpn.portfolio_signal_from_report(report)
    def _bad(_s, _u):
        return "not json {"
    assert mpn.propose_portfolio_with_llm("g", signal, report, chat_fn=_bad) == []


def test_narrate_post_research_invokes_portfolio_proposer_when_signal_fires():
    """End-to-end: a research response that triggers the signal causes
    narrate_post_research to populate proposed_portfolio when a chat_fn is
    provided."""
    # Construct a response that will produce many GUESSED and few DRAFT.
    import mercy_belief_lattice as mbl
    store = mbl.BeliefStore()
    for lib in ["transformers", "torch", "argparse", "json", "sys"]:
        store.add(mbl.Belief(
            subject="entrypoint", predicate="depends_on", object=lib,
            source=mbl.BeliefSource.INFERRED, type=mbl.BeliefType.FACT,
        ))
    response = _response(
        children=[_child([_kp("one tangential thing", 1.0, "https://lone.example.com")])],
    )
    response["spec"]["execution_obligations"] = {"belief_store": store.as_dict()}

    report = mpn.narrate_post_research(
        response,
        next_phase_summary="freeze contract",
        main_goal="build honesty eval",
        portfolio_proposer_chat_fn=_fake_portfolio_llm,
    )
    assert report.proposed_portfolio  # non-empty


def test_narrate_post_research_records_signal_reasons_in_raw_inputs():
    """Even without a chat_fn, the signal reasons are recorded so any UI or
    downstream consumer can see WHY a portfolio was warranted."""
    import mercy_belief_lattice as mbl
    store = mbl.BeliefStore()
    for lib in ["x1", "x2", "x3", "x4", "x5"]:
        store.add(mbl.Belief(
            subject="entrypoint", predicate="depends_on", object=lib,
            source=mbl.BeliefSource.INFERRED, type=mbl.BeliefType.FACT,
        ))
    response = _response(
        children=[_child([_kp("one tangential thing", 1.0, "https://lone.example.com")])],
    )
    response["spec"]["execution_obligations"] = {"belief_store": store.as_dict()}

    report = mpn.narrate_post_research(
        response,
        next_phase_summary="freeze contract",
        # No chat_fn — proposer doesn't run, but signal reasons should still be there
    )
    assert report.proposed_portfolio == []
    assert report.raw_inputs.get("portfolio_signal_reasons")


def test_format_renders_signal_reasons_when_present():
    """The signal reasons appear in the rendered text even when the portfolio
    itself is empty (no chat_fn)."""
    report = mpn.PhaseReport(
        phase="post_research",
        about_to="x",
        options=["continue"],
        raw_inputs={"portfolio_signal_reasons": ["GUESSED outweighs DRAFT — leaning on LLM defaults."]},
    )
    rendered = mpn.format_phase_report(report)
    assert "PORTFOLIO SIGNAL" in rendered
    assert "GUESSED outweighs DRAFT" in rendered


# ─────────────────────────────────────────────────────────────────────────────
# Phase A: Substance clarification questions
# ─────────────────────────────────────────────────────────────────────────────


def _fake_substance_llm(_system, _user):
    """Canned LLM response that simulates a substance-question generator
    output for a probabilistic-framework-style project."""
    import json as _json
    return _json.dumps({
        "substance_questions": [
            {
                "id": "inference_algorithm_family",
                "question": "Which inference algorithm family should the framework support?",
                "why_needed": "The framework's compute architecture depends heavily on this choice.",
                "options": ["variational", "mcmc", "exact", "all three"],
                "target_predicate": "depends_on",
            },
            {
                "id": "verification_strategy",
                "question": "How should numerical results be verified?",
                "why_needed": "Without a verification strategy, the witness can only check structural correctness.",
                "options": ["compare with known-answer toy problem", "compare against PyMC reference"],
                "target_predicate": "behaves_as",
            },
        ]
    })


def test_generate_substance_questions_returns_typed_questions():
    """The generator parses the LLM output into SubstanceQuestion objects."""
    report = _report(
        guessed=_facts(11),
        uncertain=[mpn.PhaseFact(statement="Algorithm choice", source_label="research: flagged as a gap")],
    )
    questions = mpn.generate_substance_questions(
        "build a probabilistic-programming framework",
        report,
        chat_fn=_fake_substance_llm,
    )
    assert len(questions) == 2
    assert questions[0].id == "inference_algorithm_family"
    assert "variational" in questions[0].options
    assert questions[0].target_predicate == "depends_on"
    assert questions[1].id == "verification_strategy"


def test_generate_substance_questions_returns_empty_on_blank_goal():
    """Substance generator short-circuits when no goal is supplied."""
    report = _report()
    assert mpn.generate_substance_questions("", report, chat_fn=_fake_substance_llm) == []
    assert mpn.generate_substance_questions("   ", report, chat_fn=_fake_substance_llm) == []


def test_generate_substance_questions_returns_empty_on_bad_json():
    """Bad JSON from LLM → empty list, no exception."""
    def _bad(_s, _u):
        return "not valid json at all"
    report = _report()
    assert mpn.generate_substance_questions("g", report, chat_fn=_bad) == []


def test_generate_substance_questions_caps_at_four():
    """If the LLM emits more than 4, we cap. Substance questions are
    intentionally rate-limited so we don't bury the user."""
    import json as _json
    def _many(_s, _u):
        return _json.dumps({
            "substance_questions": [
                {"id": f"q{i}", "question": f"Q{i}?", "why_needed": "x"}
                for i in range(10)
            ],
        })
    report = _report()
    questions = mpn.generate_substance_questions("g", report, chat_fn=_many)
    assert len(questions) == 4


def test_answer_substance_question_with_target_predicate_emits_typed_belief():
    """When the question has a target_predicate, the answer becomes a direct
    typed belief — no LLM call needed."""
    question = mpn.SubstanceQuestion(
        id="inference_algorithm_family",
        question="Which inference algorithm family?",
        why_needed="x",
        target_predicate="depends_on",
    )
    state = {"spec": {}}
    new_state = mpn.answer_substance_question(state, question, "variational")
    corrections = mpn.collect_structural_corrections(new_state)
    assert len(corrections) == 1
    correction = corrections[0]
    assert [["depends_on", "variational"]] == [list(p) for p in correction["add_beliefs"]]
    assert "inference_algorithm_family" in correction["reasoning"]


def test_answer_substance_question_without_target_uses_llm_parser():
    """When no target_predicate is set, falls back to apply_structural_redirect
    so the LLM parser routes the answer."""
    question = mpn.SubstanceQuestion(
        id="freeform",
        question="What approach do you want?",
        why_needed="x",
        target_predicate="",
    )
    state = {"spec": {}}
    new_state = mpn.answer_substance_question(
        state, question, "use HuggingFace transformers instead of llama-cpp-python",
        chat_fn=_fake_redirect_llm,  # defined earlier in this file
    )
    corrections = mpn.collect_structural_corrections(new_state)
    assert len(corrections) == 1


def test_narrate_post_research_populates_substance_questions_when_chat_fn_given():
    """End-to-end: substance_chat_fn → questions appear on the report."""
    import mercy_belief_lattice as mbl
    store = mbl.BeliefStore()
    for lib in ["x", "y", "z", "q"]:
        store.add(mbl.Belief(
            subject="entrypoint", predicate="depends_on", object=lib,
            source=mbl.BeliefSource.INFERRED,
        ))
    response = _response(children=[_child([_kp("anything", 1.0, "https://example.com")])])
    response["spec"]["execution_obligations"] = {"belief_store": store.as_dict()}

    report = mpn.narrate_post_research(
        response,
        main_goal="build a probabilistic-programming framework",
        next_phase_summary="next",
        substance_chat_fn=_fake_substance_llm,
    )
    assert len(report.substance_questions) == 2
    assert report.substance_questions[0].id == "inference_algorithm_family"


def test_format_renders_substance_questions_when_present():
    """The text rendering shows substance questions with their id, why, options."""
    report = mpn.PhaseReport(
        phase="post_research",
        about_to="x",
        options=["continue"],
        substance_questions=[
            mpn.SubstanceQuestion(
                id="q1",
                question="Which approach?",
                why_needed="determines compute architecture",
                options=["variational", "mcmc"],
                target_predicate="depends_on",
            ),
        ],
    )
    rendered = mpn.format_phase_report(report)
    assert "SUBSTANCE QUESTIONS" in rendered
    assert "[q1]" in rendered
    assert "Which approach?" in rendered
    assert "determines compute architecture" in rendered
    assert "variational" in rendered
    assert "depends_on" in rendered


def test_format_omits_substance_section_when_empty():
    """No substance questions → no header, no noise."""
    response = _response()
    report = mpn.narrate_post_research(response, main_goal="g", next_phase_summary="x")
    rendered = mpn.format_phase_report(report)
    assert "SUBSTANCE QUESTIONS" not in rendered


# ─────────────────────────────────────────────────────────────────────────────
# format_revision_proposal — the iteration-loop review surface
# ─────────────────────────────────────────────────────────────────────────────


def test_format_revision_proposal_shows_failures_proposal_reasoning_options():
    """The renderer surfaces all four pieces the user needs: what failed,
    what Mercy wants to add, why, and the available options."""
    rendered = mpn.format_revision_proposal(
        iteration_index=1,
        proposed_beliefs=[
            ["behaves_as", "lazy-import llama_cpp inside load_model"],
            ["behaves_as", "print friendly error on missing model file"],
        ],
        reasoning="The module-level import made every probe crash with ModuleNotFoundError.",
        failed_behaviors=["Load GGUF model via llama-cpp-python"],
        failure_summaries=["ModuleNotFoundError: No module named 'llama_cpp'"],
    )
    assert "Mercy proposes a revision" in rendered
    assert "iteration 1" in rendered
    assert "Load GGUF model via llama-cpp-python" in rendered
    assert "ModuleNotFoundError" in rendered
    assert "lazy-import llama_cpp inside load_model" in rendered
    assert "behaves_as" in rendered
    assert "module-level import" in rendered
    # All four options visible
    assert "accept" in rendered
    assert "modify" in rendered
    assert "augment" in rendered
    assert "reject" in rendered


def test_format_revision_proposal_handles_empty_proposal_explicitly():
    """If proposed_beliefs is empty, the renderer still emits a meaningful
    section rather than silently dropping it."""
    rendered = mpn.format_revision_proposal(
        iteration_index=0,
        proposed_beliefs=[],
        reasoning="no useful revisions",
        failed_behaviors=["x"],
    )
    assert "WHAT MERCY WANTS TO ADD" in rendered
    assert "none" in rendered.lower()


def test_format_revision_proposal_omits_failure_summaries_when_not_provided():
    """failure_summaries is optional — when None, the rendered text doesn't
    have an awkward empty section."""
    rendered = mpn.format_revision_proposal(
        iteration_index=0,
        proposed_beliefs=[["behaves_as", "x"]],
        reasoning="r",
        failed_behaviors=["a behavior"],
        failure_summaries=None,
    )
    assert "Failure summaries:" not in rendered
    assert "a behavior" in rendered


def test_format_does_not_leak_raw_inputs():
    """raw_inputs is for programmatic consumers / debugging, not user surface."""
    response = _response(
        children=[_child([_kp("anything", 1.0, "https://example.com/secret-debug-marker")])],
    )
    report = mpn.narrate_post_research(response, next_phase_summary="x")
    report.raw_inputs["secret_debug_marker"] = "should_not_appear"
    rendered = mpn.format_phase_report(report)
    assert "secret_debug_marker" not in rendered
    assert "should_not_appear" not in rendered
