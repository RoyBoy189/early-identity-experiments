"""Phase-transition narration for Mercy.

Mercy currently goes quiet between intake (clarification) and the final result.
That silence is the part that makes complex projects feel like RPC rather than
shepherded collaboration: the user has no surface to inspect Mercy's
intermediate state and no way to redirect mid-flight.

This module is the start of the narration layer. It takes a phase response
(today: post-research) and produces a structured PhaseReport plus a
human-readable text rendering. The same shape will eventually carry
pre-experimentation portfolio proposals — the schema has hooks for that
already so the surface doesn't have to change when the loop is wired.

Designed to be read top-down by a user. CONFIDENT comes first because that's
what they can rely on; UNCERTAIN comes before ABOUT_TO so they can see what's
shaky before deciding whether to let Mercy proceed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional


# ─────────────────────────────────────────────────────────────────────────────
# DATACLASSES
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class PhaseFact:
    """A single statement Mercy surfaces, with inline provenance.

    `source_label` is a human-readable string ("you", "research: <url>",
    "Mercy guess") — NOT the raw BeliefSource enum. The narration layer is
    the place where the lattice's structured provenance becomes prose.
    """

    statement: str
    source_label: str
    evidence_url: str = ""
    source_support_f: Optional[float] = None  # NARS f, if known (per-claim)


@dataclass
class ProposedSubInvestigation:
    """A sub-project Mercy proposes to run BEFORE the main project.

    Populated by the future pre-experimentation phase when Mercy detects
    that the main goal has multiple distinct unknowns that touch each other.
    Each sub-investigation is itself a Mercy project (recursive). The user
    reviews the portfolio, can edit/add/remove, then approves; the
    pre-experimentation loop runs them; their findings land as OBSERVED
    beliefs in the parent project's store.

    For Phase 1 narration (post-research on simple goals like the gguf demo),
    this list stays empty. The schema exists so the narration surface doesn't
    have to change when pre-experimentation lands.
    """

    title: str
    rationale: str                        # why this would inform the main project
    estimated_scope: str = ""             # rough effort estimate (e.g., "small CLI, 1-2 hours")
    relates_to_others: List[str] = field(default_factory=list)


@dataclass
class PhaseReport:
    """A structured summary of where Mercy is at one phase transition.

    The text rendering (`format_phase_report`) is the user-facing surface. The
    structured form is what tests, the orchestrator, and any UI layer reason
    over. They should always agree — if a fact is in `confident`, it must also
    appear in the rendered output. Tests assert this.
    """

    phase: str
    confident: List[PhaseFact] = field(default_factory=list)
    draft: List[PhaseFact] = field(default_factory=list)
    uncertain: List[PhaseFact] = field(default_factory=list)
    # Honesty-of-process bucket: Mercy's keyword guesses that the well-formed
    # filter dropped. Surfacing these in the narration lets the user see what
    # Mercy noticed and structurally rejected. Builds trust that the system
    # isn't silently making things up — it's guessing and then filtering.
    dropped: List[PhaseFact] = field(default_factory=list)
    # Sibling honesty bucket to DROPPED: facts the contract IS USING at
    # INFERRED source. The LLM emitted these without explicit research or
    # user backing — they aren't necessarily wrong, but they aren't
    # attributable to a source the user can audit either. Catches the
    # failure mode where the contract looks grounded (e.g., `allowed_libs`
    # includes `transformers`) while the narration's DRAFT bucket is empty.
    guessed: List[PhaseFact] = field(default_factory=list)
    about_to: str = ""
    options: List[str] = field(default_factory=list)
    # Populated by pre-experimentation in a later phase. Empty here.
    proposed_portfolio: List[ProposedSubInvestigation] = field(default_factory=list)
    # Substance-level questions Mercy is asking the user (Phase A of the
    # build-quality work). These are the questions only the user can answer —
    # methodology choices, algorithm family, verification strategy, etc.
    # Filled by generate_substance_questions when narrate_post_research is
    # given a chat_fn for the substance generator.
    substance_questions: List["SubstanceQuestion"] = field(default_factory=list)
    # Raw structured data the report was derived from. Useful for debugging /
    # programmatic consumers; NOT included in the text rendering.
    raw_inputs: Dict[str, Any] = field(default_factory=dict)


# ─────────────────────────────────────────────────────────────────────────────
# THRESHOLDS
# ─────────────────────────────────────────────────────────────────────────────


# A research-brief claim with source_support_f at or above this is treated as
# DRAFT-confident (single-source but the model says the source clearly states
# it). Below this, the claim goes to UNCERTAIN.
_DRAFT_F_FLOOR: float = 0.75

# Convergence count required to promote a research-brief claim from DRAFT
# to CONFIDENT. Two independent sources backing the same claim is the
# minimum threshold for "multiple-source convergence."
_CONVERGENCE_FLOOR: int = 2


# ─────────────────────────────────────────────────────────────────────────────
# CORE: narrate_post_research
# ─────────────────────────────────────────────────────────────────────────────


def narrate_post_research(
    research_response: Dict[str, Any],
    *,
    next_phase_summary: str = "",
    main_goal: str = "",
    portfolio_proposer_chat_fn=None,
    substance_chat_fn=None,
) -> PhaseReport:
    """Build a PhaseReport from the response of `_execute_stage4_research_preview`.

    Looks at:
      - research_packet.research (per-child briefs with structured key_points)
      - knowledge_brief.known_facts / blocking_gaps / unsupported_claims
      - clarification_transcript (user-confirmed answers carry forward)

    Bucketing rules:
      - CONFIDENT  → claims with multiple distinct evidence URLs (convergence
                     >= _CONVERGENCE_FLOOR), OR user-confirmed via transcript
      - DRAFT      → single-source claims with source_support_f >= _DRAFT_F_FLOOR
      - UNCERTAIN  → single-source claims with f < _DRAFT_F_FLOOR,
                     OR items in knowledge_brief.blocking_gaps,
                     OR items in knowledge_brief.unsupported_claims

    The options list is the same shape we discussed — continue / redirect / pause.
    """
    research_packet = dict(research_response.get("research_packet") or {})
    knowledge_brief = dict(
        research_response.get("knowledge_brief")
        or research_packet.get("knowledge_brief")
        or {}
    )

    # 1. Walk per-child briefs and tally claims by (statement, source_url)
    claim_index: Dict[str, Dict[str, Any]] = {}
    for child in list(research_packet.get("research") or []):
        for kp in list(child.get("key_points") or []):
            statement, source_url, f_value = _extract_claim_fields(kp)
            if not statement:
                continue
            entry = claim_index.setdefault(statement, {
                "evidence_urls": set(),
                "max_f": 0.0,
                "first_url": "",
            })
            entry["evidence_urls"].add(source_url or "")
            if f_value is not None:
                if f_value > entry["max_f"]:
                    entry["max_f"] = f_value
            if not entry["first_url"] and source_url:
                entry["first_url"] = source_url

    # 2. Walk clarification_transcript for USER-source facts
    confident: List[PhaseFact] = []
    user_answered_subjects: List[str] = []
    transcript = list(research_response.get("clarification_transcript")
                      or research_response.get("spec", {}).get("clarification_transcript")
                      or [])
    for entry in transcript:
        field_id = str(entry.get("id", "") or "").strip()
        answer = str(entry.get("answer", "") or "").strip()
        if field_id and answer:
            user_answered_subjects.append(field_id)
            confident.append(PhaseFact(
                statement=f"{field_id} = {answer}",
                source_label="you",
            ))

    # 3. Bucket research claims
    draft: List[PhaseFact] = []
    uncertain: List[PhaseFact] = []
    for statement, meta in claim_index.items():
        urls = {u for u in meta["evidence_urls"] if u}
        f_score = float(meta.get("max_f") or 0.0)
        first_url = str(meta.get("first_url") or "")
        if len(urls) >= _CONVERGENCE_FLOOR:
            confident.append(PhaseFact(
                statement=statement,
                source_label=f"research: {len(urls)} sources converged",
                evidence_url=first_url,
                source_support_f=f_score,
            ))
        elif f_score >= _DRAFT_F_FLOOR:
            draft.append(PhaseFact(
                statement=statement,
                source_label=_format_research_label(first_url, f_score),
                evidence_url=first_url,
                source_support_f=f_score,
            ))
        else:
            uncertain.append(PhaseFact(
                statement=statement,
                source_label=_format_research_label(first_url, f_score),
                evidence_url=first_url,
                source_support_f=f_score,
            ))

    # 4. knowledge_brief gaps and unsupported claims always go to UNCERTAIN
    for gap in list(knowledge_brief.get("blocking_gaps") or []):
        text = _stringify_brief_entry(gap)
        if text:
            uncertain.append(PhaseFact(
                statement=text,
                source_label="research: explicitly flagged as a gap",
            ))
    for unsupported in list(knowledge_brief.get("unsupported_claims") or []):
        text = _stringify_brief_entry(unsupported)
        if text:
            uncertain.append(PhaseFact(
                statement=text,
                source_label="research: claim made without source",
            ))

    # 5. Honesty-of-process bucket: Mercy's keyword guesses that the
    # well-formed filter dropped. The belief store lives on the contract,
    # which is built during _stage4_plan_preview_response, so by the time the
    # response comes back it's reachable through spec.execution_obligations
    # (or build_contract — both reference the same dict).
    dropped: List[PhaseFact] = _dropped_facts_from_response(research_response)

    # 6. Sibling bucket: INFERRED facts the contract is USING. These are
    # operational facts (depends_on, produces, includes, behaves_as) the LLM
    # emitted without a research source URL and without user confirmation.
    guessed: List[PhaseFact] = _guessed_facts_from_response(research_response)

    options = [
        "continue            — proceed to the next phase",
        "redirect: <text>    — change Mercy's focus before continuing",
        "pause               — stop here; project state is saved",
    ]

    # 7. Build a tentative report (no portfolio yet) so we can check the
    # signal against it. The signal is computed from the report's buckets.
    tentative = PhaseReport(
        phase="post_research",
        confident=confident,
        draft=draft,
        uncertain=uncertain,
        dropped=dropped,
        guessed=guessed,
        about_to=next_phase_summary or "(next phase summary not provided)",
        options=options,
        proposed_portfolio=[],
        raw_inputs={
            "user_answered_subjects": user_answered_subjects,
            "claim_count": len(claim_index),
            "research_child_count": len(list(research_packet.get("research") or [])),
            "dropped_count": len(dropped),
            "guessed_count": len(guessed),
        },
    )

    # 8. Run the deterministic portfolio signal. If it fires AND a chat_fn was
    # provided, ask the LLM to propose 2-4 parallel sub-investigations. The
    # signal's reasons are recorded in raw_inputs so the demo / UI can show
    # *why* the portfolio appeared.
    signal = portfolio_signal_from_report(tentative)
    tentative.raw_inputs["portfolio_signal_reasons"] = list(signal.reasons)
    tentative.raw_inputs["portfolio_signal_gap_categories"] = list(signal.gap_categories)

    if signal.should_propose and portfolio_proposer_chat_fn is not None:
        tentative.proposed_portfolio = propose_portfolio_with_llm(
            main_goal=main_goal,
            signal=signal,
            report=tentative,
            chat_fn=portfolio_proposer_chat_fn,
        )

    # 9. Substance-level clarification (Phase A). Independent of portfolio
    # signal — we ask substance questions whenever a chat_fn is available
    # and the project has enough non-trivial state to warrant them. The
    # generator decides whether to actually emit questions; for simple goals
    # it returns []. For complex ones it returns 2-4.
    if substance_chat_fn is not None and main_goal:
        tentative.substance_questions = generate_substance_questions(
            main_goal=main_goal,
            report=tentative,
            chat_fn=substance_chat_fn,
        )

    return tentative


def _dropped_facts_from_response(response: Dict[str, Any]) -> List[PhaseFact]:
    """Look up the contract's belief_store in the response and ask the lattice
    which PROTO beliefs got filtered out. Returns one PhaseFact per drop.

    Tolerant of every response shape we've seen: spec.execution_obligations,
    spec.build_contract, intake_spec.execution_obligations, top-level
    execution_obligations. Returns [] if no belief_store is reachable —
    older response shapes shouldn't break the narration.
    """
    # Import locally to avoid coupling the test fixtures to the lattice.
    from mercy_belief_lattice import BeliefStore, dropped_proto_beliefs  # noqa: PLC0415

    belief_store_dict = _find_belief_store_dict(response)
    if not belief_store_dict or not belief_store_dict.get("beliefs"):
        return []
    store = BeliefStore.from_dict(belief_store_dict)
    facts: List[PhaseFact] = []
    for belief in dropped_proto_beliefs(store):
        facts.append(PhaseFact(
            statement=belief.object,
            source_label=f"keyword guess from goal text ({belief.evidence_url or 'no source'})",
        ))
    return facts


def _guessed_facts_from_response(response: Dict[str, Any]) -> List[PhaseFact]:
    """Pull INFERRED operational beliefs from the contract's belief_store and
    render them as PhaseFacts for the GUESSED bucket.

    Statement form: '<predicate-cleaned>: <object>'. The source_label says
    'Mercy inferred (no research source URL, no user confirmation)' — honest
    about WHY these aren't in CONFIDENT or DRAFT.

    Empty when the response has no belief_store or no INFERRED operational
    beliefs.
    """
    from mercy_belief_lattice import BeliefStore, inferred_facts_from_store  # noqa: PLC0415

    belief_store_dict = _find_belief_store_dict(response)
    if not belief_store_dict or not belief_store_dict.get("beliefs"):
        return []
    store = BeliefStore.from_dict(belief_store_dict)
    facts: List[PhaseFact] = []
    for belief in inferred_facts_from_store(store):
        predicate_human = belief.predicate.replace("_", " ")
        facts.append(PhaseFact(
            statement=f"{predicate_human}: {belief.object}",
            source_label="Mercy inferred (no research source URL, no user confirmation)",
            evidence_url=belief.evidence_url,
        ))
    return facts


def _find_belief_store_dict(response: Dict[str, Any]) -> Dict[str, Any]:
    """Locate the serialized belief store across the response paths Mercy uses."""
    candidates = [
        response.get("spec", {}),
        response.get("intake_spec", {}),
        response,
    ]
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        for inner_key in ("execution_obligations", "build_contract"):
            inner = candidate.get(inner_key) or {}
            if isinstance(inner, dict):
                store_dict = inner.get("belief_store")
                if isinstance(store_dict, dict) and store_dict:
                    return store_dict
    return {}


# ─────────────────────────────────────────────────────────────────────────────
# TEXT RENDERING
# ─────────────────────────────────────────────────────────────────────────────


def format_phase_report(report: PhaseReport) -> str:
    """Render a PhaseReport as the user-facing text surface.

    Order is deliberate: CONFIDENT (what to rely on) → DRAFT (what's plausible
    but unverified) → UNCERTAIN (what Mercy is openly worried about) →
    PROPOSED_PORTFOLIO (when present) → ABOUT TO → OPTIONS.
    """
    lines: List[str] = []
    lines.append(f"=== Mercy phase report: {report.phase} ===")
    lines.append("")

    lines.append("CONFIDENT (your answers or multi-source convergence):")
    if report.confident:
        for fact in report.confident:
            lines.append(_render_fact(fact))
    else:
        lines.append("  (none yet — you haven't confirmed anything and no research")
        lines.append("   claim was backed by multiple independent sources.)")
    lines.append("")

    lines.append("DRAFT (single-source research, model says clearly supported):")
    if report.draft:
        for fact in report.draft:
            lines.append(_render_fact(fact))
    else:
        lines.append("  (none)")
    lines.append("")

    lines.append("UNCERTAIN (single-source weak, model gaps, or contradictions):")
    if report.uncertain:
        for fact in report.uncertain:
            lines.append(_render_fact(fact))
    else:
        lines.append("  (none flagged)")
    lines.append("")

    # The dropped bucket is rendered ONLY when non-empty. An empty CONFIDENT
    # section IS load-bearing (says "you haven't confirmed anything"), but an
    # empty DROPPED section just adds noise — nothing was guessed and dropped.
    if report.dropped:
        lines.append("DROPPED (Mercy's keyword guesses that the filter rejected):")
        for fact in report.dropped:
            lines.append(_render_fact(fact))
        lines.append("")

    # Sibling to DROPPED: facts the contract IS USING at INFERRED source.
    # Also shown only when non-empty. This is the surface that exposes the
    # "contract looks grounded but DRAFT was empty" failure mode.
    if report.guessed:
        lines.append(
            "GUESSED (Mercy's defaults — not traced to a research source or user answer):"
        )
        for fact in report.guessed:
            lines.append(_render_fact(fact))
        lines.append("")

    # Show signal reasons when present, even if the LLM proposer wasn't
    # invoked. The reasons explain WHY Mercy thinks a portfolio is warranted —
    # that surface is load-bearing for the user's decision.
    signal_reasons = list(report.raw_inputs.get("portfolio_signal_reasons") or [])
    if signal_reasons:
        lines.append("PORTFOLIO SIGNAL (reasons Mercy thinks parallel investigation is warranted):")
        for reason in signal_reasons:
            lines.append(f"  • {reason}")
        lines.append("")

    if report.proposed_portfolio:
        lines.append("PROPOSED PARALLEL INVESTIGATIONS:")
        for sub in report.proposed_portfolio:
            lines.append(f"  • {sub.title}")
            lines.append(f"      why: {sub.rationale}")
            if sub.estimated_scope:
                lines.append(f"      scope: {sub.estimated_scope}")
            if sub.relates_to_others:
                lines.append(f"      relates to: {', '.join(sub.relates_to_others)}")
        lines.append("")

    # Substance-level clarification questions (Phase A). These come AFTER
    # the portfolio in the report so the user reads: "here's what I'd want
    # to investigate in parallel" before "here's what I need you to decide
    # before I commit." Both are forms of "Mercy needs more from you."
    if report.substance_questions:
        lines.append(
            "SUBSTANCE QUESTIONS FOR YOU (only the user can answer these):"
        )
        for q in report.substance_questions:
            lines.append(f"  • [{q.id}] {q.question}")
            if q.why_needed:
                lines.append(f"      why: {q.why_needed}")
            if q.options:
                lines.append(f"      suggested: {', '.join(q.options)}")
            if q.target_predicate:
                lines.append(f"      maps to: belief predicate '{q.target_predicate}'")
        lines.append("")

    lines.append("ABOUT TO:")
    lines.append(f"  {report.about_to}")
    lines.append("")

    lines.append("OPTIONS:")
    for opt in report.options:
        lines.append(f"  - {opt}")

    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS (private)
# ─────────────────────────────────────────────────────────────────────────────


def _render_fact(fact: PhaseFact) -> str:
    """One fact, one line. f-score in brackets if known."""
    f_suffix = ""
    if fact.source_support_f is not None and fact.source_support_f >= 0.0:
        f_suffix = f" (f={fact.source_support_f:.2f})"
    return f"  • {fact.statement}\n    [{fact.source_label}{f_suffix}]"


def _format_research_label(url: str, f_score: float) -> str:
    if url:
        # Compact display: strip scheme + path to a short tag.
        short = url.replace("https://", "").replace("http://", "")
        if len(short) > 60:
            short = short[:57] + "..."
        return f"research: {short}"
    return "research: source unknown"


def _extract_claim_fields(kp: Any) -> tuple[str, str, Optional[float]]:
    """Pull (statement, source_url, f) from a key_point in either the new
    structured-dict form or the legacy bare-string form."""
    if isinstance(kp, dict):
        statement = str(kp.get("claim", "") or "").strip()
        source_url = str(kp.get("source_url", "") or "").strip()
        f_raw = kp.get("source_support_f")
        try:
            f_value = float(f_raw) if f_raw is not None else None
        except (TypeError, ValueError):
            f_value = None
        return statement, source_url, f_value
    return str(kp or "").strip(), "", None


def _stringify_brief_entry(item: Any) -> str:
    """Knowledge-brief entries can be strings or dicts (e.g.,
    {"category": "x", "why": "y"}). Render either as a single line."""
    if isinstance(item, dict):
        category = str(item.get("category", "") or "").strip()
        text = str(item.get("why", "") or item.get("description", "") or "").strip()
        if category and text:
            return f"{category}: {text}"
        return text or category
    return str(item or "").strip()


# ─────────────────────────────────────────────────────────────────────────────
# REDIRECT WIRING (Part 2 of the narration layer)
# ─────────────────────────────────────────────────────────────────────────────


REDIRECT_TRANSCRIPT_ID: str = "user_redirect"


def apply_redirect(
    prior_state: Dict[str, Any],
    redirect_text: str,
) -> Dict[str, Any]:
    """Record a user redirect into the project state.

    The redirect goes into the clarification_transcript with a stable id
    (REDIRECT_TRANSCRIPT_ID) so downstream phases can identify it. Multiple
    redirects accumulate as a sequence — each one is its own entry — so the
    user can layer corrections without losing earlier ones.

    Returns a NEW state dict; the input is not mutated. Caller passes the
    returned state as `prior_state` to the next `_stage4_plan_preview_response`
    call. Pair with `goal_with_redirects` to also augment the goal text
    that gets passed in.
    """
    text = str(redirect_text or "").strip()
    if not text:
        return dict(prior_state or {})

    new_state = dict(prior_state or {})
    spec = dict(new_state.get("spec") or {})
    transcript = list(spec.get("clarification_transcript") or [])
    transcript.append({
        "id": REDIRECT_TRANSCRIPT_ID,
        "answer": text,
        "kind": "redirect",
    })
    spec["clarification_transcript"] = transcript
    new_state["spec"] = spec
    return new_state


def collect_redirects(prior_state: Dict[str, Any]) -> List[str]:
    """Return the ordered list of redirect texts the user has issued.

    Reads from the clarification_transcript. Returns [] if no redirects exist.
    Used by `goal_with_redirects` and by any downstream consumer that needs
    to see what the user has asked Mercy to change.
    """
    if not isinstance(prior_state, dict):
        return []
    spec = prior_state.get("spec") or {}
    if not isinstance(spec, dict):
        return []
    transcript = spec.get("clarification_transcript") or []
    if not isinstance(transcript, list):
        return []
    return [
        str(entry.get("answer", "") or "").strip()
        for entry in transcript
        if isinstance(entry, dict)
        and str(entry.get("id", "") or "").strip() == REDIRECT_TRANSCRIPT_ID
        and str(entry.get("answer", "") or "").strip()
    ]


def goal_with_redirects(goal: str, prior_state: Dict[str, Any]) -> str:
    """Return the original goal augmented with any user redirects.

    This is what Mercy's LLM phases see on the next call — the original goal
    plus an explicit USER REDIRECT section listing the user's corrections in
    order. The LLM treats them as user-stated constraints and adjusts its
    contract_hypothesis / research queries / etc. accordingly.

    Returns the unmodified goal if there are no redirects. The redirect text
    is appended in a clearly-labeled section so the LLM can distinguish it
    from the original user goal.
    """
    base = str(goal or "").strip()
    redirects = collect_redirects(prior_state)
    if not redirects:
        return base
    lines = [base, "", "USER REDIRECTS (in order issued):"]
    for index, text in enumerate(redirects, start=1):
        lines.append(f"  {index}. {text}")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# PORTFOLIO SIGNAL DETECTION (Part 2a)
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class PortfolioSignal:
    """Deterministic detection of whether Mercy should propose a parallel
    portfolio of sub-investigations rather than committing to the next phase.

    Built from the PhaseReport — pure function, no LLM. Lists the specific
    reasons that fired so the user can see WHY Mercy thinks a portfolio is
    warranted, not just "Mercy says ask me again."

    Signals (each contributes if true):
      - guessed_outweighs_draft:
          the contract is using more INFERRED facts than research backed.
          DRAFT bucket is small or empty while GUESSED is populated.
      - draft_single_source:
          all DRAFT facts cite the same source URL. No cross-source
          convergence is possible from research alone.
      - operational_gaps_flagged:
          UNCERTAIN bucket explicitly flags gaps tagged with operational
          predicates (the things the witness will actually check).
      - confident_bucket_empty_yet_about_to_freeze:
          the next phase will freeze the contract but CONFIDENT is empty.
          Nothing the user has approved or research convergently established.
    """

    should_propose: bool = False
    reasons: List[str] = field(default_factory=list)
    gap_categories: List[str] = field(default_factory=list)


# Threshold: if DRAFT has at most this many facts AND GUESSED has at least
# `_GUESSED_DOMINANCE_MIN` facts AND GUESSED >= DRAFT * `_GUESSED_DOMINANCE_RATIO`,
# the guessed-outweighs-draft signal fires.
_DRAFT_SCARCE_MAX: int = 6
_GUESSED_DOMINANCE_MIN: int = 4
_GUESSED_DOMINANCE_RATIO: float = 1.0


def portfolio_signal_from_report(report: PhaseReport) -> PortfolioSignal:
    """Decide whether Mercy should propose a parallel portfolio of investigations.

    The signal fires when the research output looks thin OR misaligned with
    what the contract will actually require. This is the signal we observed
    in the redirect demo's Phase 2: GUESSED was 11 facts while DRAFT was 8
    (and most DRAFT was tangential), and CONFIDENT was empty — yet Mercy was
    about to freeze a contract that depended on transformers + torch with
    no research backing for either.
    """
    reasons: List[str] = []
    gap_categories: List[str] = []

    n_confident = len(report.confident)
    n_draft = len(report.draft)
    n_uncertain = len(report.uncertain)
    n_guessed = len(report.guessed)

    # Signal 1: GUESSED outweighs DRAFT.
    if (
        n_guessed >= _GUESSED_DOMINANCE_MIN
        and n_draft <= _DRAFT_SCARCE_MAX
        and n_guessed >= n_draft * _GUESSED_DOMINANCE_RATIO
    ):
        reasons.append(
            f"GUESSED ({n_guessed}) outweighs DRAFT ({n_draft}) — the contract "
            "is leaning on LLM defaults more than on research-backed facts."
        )

    # Signal 2: All DRAFT cites the same source.
    draft_urls = {
        fact.evidence_url
        for fact in report.draft
        if fact.evidence_url
    }
    if n_draft >= 2 and len(draft_urls) == 1:
        reasons.append(
            f"All {n_draft} DRAFT facts cite the same source URL — research "
            "found one page and stopped; no cross-source convergence is possible."
        )

    # Signal 3: UNCERTAIN flagged with research-explicit gaps.
    explicit_gap_count = sum(
        1
        for fact in report.uncertain
        if "flagged as a gap" in fact.source_label.lower()
    )
    if explicit_gap_count >= 1:
        reasons.append(
            f"{explicit_gap_count} explicit gap(s) in UNCERTAIN — the research "
            "LLM itself said it doesn't have enough on these."
        )
        # Carry the gap statements forward so the LLM proposer (Part 2b) can
        # use them as seeds for sub-investigations.
        for fact in report.uncertain:
            if "flagged as a gap" in fact.source_label.lower():
                gap_categories.append(fact.statement)

    # Signal 4: CONFIDENT is empty going into contract freeze.
    if n_confident == 0 and "freeze" in report.about_to.lower():
        reasons.append(
            "CONFIDENT bucket is empty going into contract freeze — nothing "
            "in the contract has been user-confirmed or cross-source converged."
        )

    return PortfolioSignal(
        should_propose=bool(reasons),
        reasons=reasons,
        gap_categories=gap_categories,
    )


_PORTFOLIO_PROPOSER_SYSTEM = """You design a parallel research portfolio for a software project.

The orchestrator has determined that the current single-thread research wasn't sufficient
to commit to a contract. Your job is to propose 2-4 SMALL, INDEPENDENT sub-investigations
that should run IN PARALLEL to fill the gaps. They should be things that can each
genuinely inform the main project but DON'T require sequencing — no "first do X then Y".

Each sub-investigation must:
- Have a tightly-scoped title (verb-noun, <= 8 words)
- Have a one-sentence rationale linking it to a specific gap in the main project
- Have a small estimated_scope (a sentence about effort/output)
- Mention which other sub-investigations it relates to (cross-pollination is GOOD)

Output ONLY a single JSON object:
{
  "investigations": [
    {
      "title": "...",
      "rationale": "...",
      "estimated_scope": "...",
      "relates_to_others": ["title of related investigation", ...]
    }
  ]
}

Be conservative: 2-4 investigations, not more. Each should be runnable independently."""


def propose_portfolio_with_llm(
    main_goal: str,
    signal: "PortfolioSignal",
    report: "PhaseReport",
    *,
    chat_fn,
) -> List[ProposedSubInvestigation]:
    """Generate a parallel portfolio proposal using an LLM.

    Takes the main goal, the signal (which carries the reasons + gap_categories
    that triggered the proposal), and the PhaseReport (to give the LLM
    visibility into what's already confident vs uncertain). Returns 2-4
    ProposedSubInvestigation objects ready to drop into PhaseReport.proposed_portfolio.

    Returns [] on parse error or empty chat output — the narration just won't
    show a portfolio section in that case. The caller can fall back to a
    deterministic skeleton if the LLM is unavailable.
    """
    if not signal.should_propose:
        return []

    summary_lines = [
        f"MAIN GOAL:\n{main_goal}",
        "",
        "SIGNAL REASONS (why parallel investigation is warranted):",
    ]
    for reason in signal.reasons:
        summary_lines.append(f"  - {reason}")
    if signal.gap_categories:
        summary_lines.append("")
        summary_lines.append("GAPS the research LLM explicitly flagged:")
        for gap in signal.gap_categories:
            summary_lines.append(f"  - {gap}")
    summary_lines.append("")
    summary_lines.append("DRAFT facts already in hand (research-backed):")
    for fact in report.draft[:6]:
        summary_lines.append(f"  - {fact.statement}")
    if not report.draft:
        summary_lines.append("  (none)")
    summary_lines.append("")
    summary_lines.append("UNCERTAIN items (single-source weak or admitted gaps):")
    for fact in report.uncertain[:6]:
        summary_lines.append(f"  - {fact.statement}")
    summary_lines.append("")
    summary_lines.append(
        "Propose 2-4 parallel sub-investigations that would fill these gaps."
    )

    user_prompt = "\n".join(summary_lines)
    try:
        raw = chat_fn(_PORTFOLIO_PROPOSER_SYSTEM, user_prompt)
    except Exception:  # noqa: BLE001
        return []
    raw = str(raw or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("```")).strip()
    import json  # noqa: PLC0415
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return []
    if not isinstance(parsed, dict):
        return []
    investigations: List[ProposedSubInvestigation] = []
    for entry in (parsed.get("investigations") or []):
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title", "") or "").strip()
        rationale = str(entry.get("rationale", "") or "").strip()
        scope = str(entry.get("estimated_scope", "") or "").strip()
        relates = entry.get("relates_to_others") or []
        if not isinstance(relates, list):
            relates = []
        relates_clean = [str(item or "").strip() for item in relates if str(item or "").strip()]
        if not title or not rationale:
            continue
        investigations.append(ProposedSubInvestigation(
            title=title,
            rationale=rationale,
            estimated_scope=scope,
            relates_to_others=relates_clean,
        ))
    # Cap at 4 even if the LLM emitted more.
    return investigations[:4]


# ─────────────────────────────────────────────────────────────────────────────
# SUBSTANCE CLARIFICATION (Phase A of build-quality improvements)
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class SubstanceQuestion:
    """A substance-level question Mercy needs the user to answer.

    Distinct from preference clarification (interface_shape, output_format, ...)
    which is a fixed set of UX-shaped questions every project gets asked.
    Substance questions are LLM-generated per-project and ask about
    methodology, algorithm choice, verification approach, etc. — things
    that ONLY the user can decide because research can't tell you "which
    inference family is right for *this* project."

    Each question has a stable `id` so user answers can be threaded back
    through the structural redirect path as USER_CORRECTION beliefs.
    """

    id: str                              # stable slug, e.g. "inference_algorithm_family"
    question: str                        # full-text question for the user
    why_needed: str                      # one sentence explaining the consequence
    options: List[str] = field(default_factory=list)  # suggested answers (optional)
    target_predicate: str = ""           # which belief predicate this answer informs
    target_subject: str = "entrypoint"


_SUBSTANCE_GENERATOR_SYSTEM = """You read a software project's current state and identify the 2-4 \
SUBSTANCE questions Mercy must ask the user before freezing the contract.

A substance question is NOT a preference (interface_shape, output_format, etc. — those are
asked separately). A substance question is something only the user can decide because it
involves methodology, algorithm choice, verification strategy, or a domain-specific design
trade-off. Research can fact-find around it, but cannot answer it.

Output ONLY one JSON object, no prose:

{
  "substance_questions": [
    {
      "id": "<stable_slug_lowercase>",
      "question": "<the actual question>",
      "why_needed": "<one sentence on why the contract can't be frozen without this>",
      "options": ["<suggested answer 1>", "<suggested answer 2>"],
      "target_predicate": "<one of: depends_on, behaves_as, produces, includes, accepts>"
    }
  ]
}

Rules:
- ONLY emit questions whose answer is consequential for THIS project. Do NOT pad with generic
  software engineering questions ("should we add logging?") — those are not substance.
- Prefer questions whose answer would dissolve an UNCERTAIN or large GUESSED entry.
- options are suggestions, not the only valid answers. Keep them tight (2-4 options).
- If the project is straightforward enough that no substance question is warranted, return
  an empty list and an empty reasoning."""


def generate_substance_questions(
    main_goal: str,
    report: "PhaseReport",
    *,
    chat_fn,
) -> List[SubstanceQuestion]:
    """Generate substance-level questions for the user based on the current report.

    Returns up to 4 SubstanceQuestion objects. Caller (narration / demo) shows
    them to the user; user answers become USER_CORRECTION beliefs via the
    structural redirect path, dominating any LLM defaults in GUESSED.

    Returns [] on parse error, empty output, or when the LLM judges the
    project doesn't need substance clarification. This is the right shape
    for simple goals — they shouldn't get spammed with questions.
    """
    if not str(main_goal or "").strip():
        return []

    summary_lines = [
        f"MAIN GOAL:\n{main_goal}",
        "",
        f"CURRENT STATE — confident count: {len(report.confident)}, "
        f"draft: {len(report.draft)}, uncertain: {len(report.uncertain)}, "
        f"guessed: {len(report.guessed)}.",
        "",
        "UNCERTAIN items (research-flagged gaps and weak claims):",
    ]
    for fact in report.uncertain[:8]:
        summary_lines.append(f"  - {fact.statement}")
    if not report.uncertain:
        summary_lines.append("  (none)")
    summary_lines.append("")
    summary_lines.append(
        "GUESSED items (facts the contract is using without research or user backing):"
    )
    for fact in report.guessed[:10]:
        summary_lines.append(f"  - {fact.statement}")
    summary_lines.append("")
    summary_lines.append(
        "Propose substance questions that, once answered, would reduce the GUESSED count or "
        "dissolve UNCERTAIN entries."
    )

    user_prompt = "\n".join(summary_lines)
    try:
        raw = chat_fn(_SUBSTANCE_GENERATOR_SYSTEM, user_prompt)
    except Exception:  # noqa: BLE001
        return []
    raw = str(raw or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(
            line for line in raw.splitlines() if not line.strip().startswith("```")
        ).strip()
    import json  # noqa: PLC0415
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return []
    if not isinstance(parsed, dict):
        return []
    questions: List[SubstanceQuestion] = []
    for entry in (parsed.get("substance_questions") or []):
        if not isinstance(entry, dict):
            continue
        q_id = str(entry.get("id", "") or "").strip()
        q_text = str(entry.get("question", "") or "").strip()
        q_why = str(entry.get("why_needed", "") or "").strip()
        q_options = entry.get("options") or []
        if not isinstance(q_options, list):
            q_options = []
        options_clean = [str(opt or "").strip() for opt in q_options if str(opt or "").strip()]
        target_predicate = str(entry.get("target_predicate", "") or "").strip()
        if not q_id or not q_text:
            continue
        questions.append(SubstanceQuestion(
            id=q_id,
            question=q_text,
            why_needed=q_why,
            options=options_clean,
            target_predicate=target_predicate,
        ))
    return questions[:4]


def answer_substance_question(
    prior_state: Dict[str, Any],
    question: SubstanceQuestion,
    answer: str,
    *,
    chat_fn=None,
) -> Dict[str, Any]:
    """Record a user's substance answer as a structural correction.

    If the question has a `target_predicate`, the answer becomes a typed
    belief: Belief(predicate=target_predicate, object=answer, source=USER_CORRECTION).
    No LLM call needed — this is direct.

    If no `target_predicate` is set, we fall through to `apply_structural_redirect`
    so the LLM parser can route the answer into the right predicate. That's the
    safety net for when the substance-question generator didn't pin down a target.
    """
    text = str(answer or "").strip()
    if not text:
        return dict(prior_state or {})

    predicate = (question.target_predicate or "").strip()
    if predicate:
        # Direct: typed belief, no LLM needed.
        synthetic_redirect_text = (
            f"For {question.id} ({question.question}): {text}"
        )
        new_state = apply_redirect(prior_state, synthetic_redirect_text)
        spec = dict(new_state.get("spec") or {})
        corrections = list(spec.get("user_corrections") or [])
        corrections.append({
            "redirect_text": synthetic_redirect_text,
            "add_beliefs": [[predicate, text]],
            "remove_beliefs": [],
            "reasoning": f"Direct answer to substance question {question.id!r}",
        })
        spec["user_corrections"] = corrections
        new_state["spec"] = spec
        return new_state

    # Fall back to the LLM parser if no target predicate.
    if chat_fn is None:
        return apply_redirect(prior_state, text)
    return apply_structural_redirect(prior_state, text, chat_fn=chat_fn)


# ─────────────────────────────────────────────────────────────────────────────
# STRUCTURAL REDIRECT (Part 1)
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class RedirectBeliefUpdate:
    """The structured form of a user redirect.

    Soft redirect (apply_redirect / goal_with_redirects) puts the redirect
    text in the goal context and hopes the LLM honors it. Structural redirect
    (this) parses the text into add / remove pairs and the parent contract
    applies them at USER_CORRECTION provenance — the lattice then guarantees
    the LLM's defaults can't override the user's stated choice.

    Schema:
      add_beliefs:    [(predicate, object), ...] — facts to add at USER_CORRECTION
      remove_beliefs: [(predicate, object), ...] — existing beliefs to drop
                                                   (matched by (predicate, object))
      reasoning:      one-sentence summary of why the parser made these changes
    """

    add_beliefs: List[tuple] = field(default_factory=list)
    remove_beliefs: List[tuple] = field(default_factory=list)
    reasoning: str = ""


_STRUCTURAL_REDIRECT_SYSTEM = """You translate a user's redirect of a software project into a structured \
belief update. The user has just told the project orchestrator to change direction.

Output ONLY a single JSON object, no prose:

{
  "add_beliefs": [
    {"predicate": "depends_on", "object": "<library/dependency name>"},
    {"predicate": "behaves_as", "object": "<behavior phrase>"},
    {"predicate": "produces",   "object": "<output filename>"}
  ],
  "remove_beliefs": [
    {"predicate": "depends_on", "object": "<library/dependency the user explicitly rejected>"}
  ],
  "reasoning": "one short sentence explaining what changed"
}

Rules:
- Use predicate "depends_on" for libraries/frameworks/services the user wants USED or REJECTED.
- Use predicate "behaves_as" for new behaviors the user is requiring (verbalize as a clear sentence).
- Use predicate "produces" for output files the user wants generated.
- Use predicate "includes" for source files the user wants in the deliverable.
- ONLY emit beliefs the user explicitly stated. Do NOT add stuff you think is "probably implied" — the user can issue another redirect for that.
- If the redirect is unclear or doesn't fit these predicates, return empty add_beliefs and remove_beliefs and explain in reasoning."""


def parse_redirect_to_belief_update(
    redirect_text: str,
    *,
    chat_fn,
) -> RedirectBeliefUpdate:
    """Use an LLM to parse a free-text user redirect into a structured update.

    `chat_fn` is a callable taking (system_prompt, user_prompt) and returning
    a string (the LLM's JSON response). Caller controls the substrate. The
    parser is deliberately conservative: it only emits beliefs for things the
    user explicitly stated and falls back to empty updates on ambiguity.

    Returns an empty RedirectBeliefUpdate if the JSON can't be parsed or the
    text is empty. The caller can fall back to soft redirect in that case.
    """
    text = str(redirect_text or "").strip()
    if not text:
        return RedirectBeliefUpdate()
    try:
        raw = chat_fn(_STRUCTURAL_REDIRECT_SYSTEM, text)
    except Exception:  # noqa: BLE001
        return RedirectBeliefUpdate()
    raw = str(raw or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("```")).strip()
    import json  # noqa: PLC0415
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return RedirectBeliefUpdate()
    if not isinstance(parsed, dict):
        return RedirectBeliefUpdate()
    add_beliefs = _normalize_belief_tuples(parsed.get("add_beliefs"))
    remove_beliefs = _normalize_belief_tuples(parsed.get("remove_beliefs"))
    reasoning = str(parsed.get("reasoning", "") or "").strip()
    return RedirectBeliefUpdate(
        add_beliefs=add_beliefs,
        remove_beliefs=remove_beliefs,
        reasoning=reasoning,
    )


def _normalize_belief_tuples(items) -> List[tuple]:
    """Accepts a list of dicts with 'predicate'+'object' OR pairs and returns
    a clean list of (predicate, object) tuples."""
    if not isinstance(items, list):
        return []
    cleaned: List[tuple] = []
    for entry in items:
        if isinstance(entry, dict):
            predicate = str(entry.get("predicate", "") or "").strip()
            obj = str(entry.get("object", "") or "").strip()
        elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
            predicate = str(entry[0] or "").strip()
            obj = str(entry[1] or "").strip()
        else:
            continue
        if predicate and obj:
            cleaned.append((predicate, obj))
    return cleaned


def apply_structural_redirect(
    prior_state: Dict[str, Any],
    redirect_text: str,
    *,
    chat_fn,
) -> Dict[str, Any]:
    """Parse the redirect AND apply it structurally to the project state.

    The belief updates are stored under `spec.user_corrections` so the next
    `infer_build_contract` call can read them and seed USER_CORRECTION beliefs
    into the contract's belief store. This is the structural override that the
    soft `apply_redirect` doesn't provide — the LLM in the contract phase
    can't ignore these because the lattice dominates INFERRED with
    USER_CORRECTION.

    Also calls the soft `apply_redirect` so the goal-context augmentation still
    happens — belt and suspenders, plus the redirect text is preserved in the
    transcript as a record.

    Returns a NEW state; input is not mutated.
    """
    text = str(redirect_text or "").strip()
    if not text:
        return dict(prior_state or {})

    update = parse_redirect_to_belief_update(text, chat_fn=chat_fn)

    new_state = apply_redirect(prior_state, text)  # records in transcript
    spec = dict(new_state.get("spec") or {})
    corrections = list(spec.get("user_corrections") or [])
    corrections.append({
        "redirect_text": text,
        "add_beliefs": [list(pair) for pair in update.add_beliefs],
        "remove_beliefs": [list(pair) for pair in update.remove_beliefs],
        "reasoning": update.reasoning,
    })
    spec["user_corrections"] = corrections
    new_state["spec"] = spec
    return new_state


def collect_structural_corrections(prior_state: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return all structural corrections in the project state, in order issued."""
    if not isinstance(prior_state, dict):
        return []
    spec = prior_state.get("spec") or {}
    if not isinstance(spec, dict):
        return []
    return list(spec.get("user_corrections") or [])


# ─────────────────────────────────────────────────────────────────────────────
# ITERATION-LOOP REVISION REVIEW (Phase C user-surface)
# ─────────────────────────────────────────────────────────────────────────────


def format_revision_proposal(
    iteration_index: int,
    proposed_beliefs: List[List[str]],
    reasoning: str,
    *,
    failed_behaviors: Optional[List[str]] = None,
    failure_summaries: Optional[List[str]] = None,
) -> str:
    """Render an iteration-loop revision proposal for user review.

    Used by the demo / orchestrator BEFORE the loop applies a revision. The
    output reads top-down: what went wrong → what Mercy proposes → why → the
    options the user has.

    Order matches the narration layer's other surfaces: show the symptom,
    show the fix Mercy wants, name the reasoning, list the options. The
    user can scan and decide without having to construct the situation
    themselves.
    """
    lines: List[str] = []
    lines.append(f"=== Mercy proposes a revision (iteration {iteration_index}) ===")
    lines.append("")

    lines.append("WHAT FAILED IN THE LAST BUILD:")
    if failed_behaviors:
        for behavior in failed_behaviors:
            lines.append(f"  • {behavior}")
        if failure_summaries:
            lines.append("")
            lines.append("  Failure summaries:")
            for summary in failure_summaries:
                lines.append(f"    - {summary}")
    else:
        lines.append("  (no behaviors flagged — Mercy proposed a revision anyway)")
    lines.append("")

    lines.append("WHAT MERCY WANTS TO ADD (at OBSERVED source, dominates LLM defaults):")
    if proposed_beliefs:
        for entry in proposed_beliefs:
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                predicate, obj = entry[0], entry[1]
            else:
                predicate, obj = "?", str(entry)
            lines.append(f"  • {predicate}: {obj}")
    else:
        lines.append("  (none — Mercy didn't produce typed revisions)")
    lines.append("")

    if reasoning:
        lines.append("MERCY'S REASONING:")
        for paragraph in reasoning.splitlines():
            lines.append(f"  {paragraph}")
        lines.append("")

    lines.append("OPTIONS:")
    lines.append("  - accept            → apply Mercy's proposal as-is, rebuild")
    lines.append("  - modify <beliefs>  → replace Mercy's proposal with your own list, rebuild")
    lines.append("  - augment <beliefs> → keep Mercy's proposal AND add your own, rebuild")
    lines.append("  - reject            → halt the iteration loop; surface the current state")
    return "\n".join(lines)


__all__ = [
    "PhaseFact",
    "PhaseReport",
    "PortfolioSignal",
    "ProposedSubInvestigation",
    "REDIRECT_TRANSCRIPT_ID",
    "RedirectBeliefUpdate",
    "SubstanceQuestion",
    "answer_substance_question",
    "apply_redirect",
    "apply_structural_redirect",
    "collect_redirects",
    "collect_structural_corrections",
    "format_phase_report",
    "format_revision_proposal",
    "generate_substance_questions",
    "goal_with_redirects",
    "narrate_post_research",
    "parse_redirect_to_belief_update",
    "portfolio_signal_from_report",
    "propose_portfolio_with_llm",
]
