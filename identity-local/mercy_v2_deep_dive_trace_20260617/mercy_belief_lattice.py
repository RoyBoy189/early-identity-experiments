"""Contract-level belief lattice for mercy_v2.

PORT SPEC — adapted from MercyAndNarsv2's data_structures.py.

This module is the foundation that the four findings (clarification skipped,
witness-shaped-for-ml, "list" leak, auditor emits-then-dismisses) refactor
against. It is NOT a copy of V4: only the data primitives the contract layer
needs are ported.

============================================================================
WHAT THIS MODULE OWNS
============================================================================

- Belief         : (subject, predicate, object, source, confidence, type) tuple
- BeliefSource   : the provenance lattice (USER > OBSERVED > ... > PROTO)
- BeliefType     : fact / preference / obligation / evidence / gap
- BeliefStore    : in-memory triple store with predicate query + lattice merge
- provenance_gate: deterministic check for "which contract fields need ask?"
- route_decision : given a belief + uncertainty, recommend build/clarify/probe
- witness_checks_from_beliefs : per-predicate (NOT per-category) check builder

============================================================================
WHAT THIS MODULE EXPLICITLY DOES NOT INCLUDE
============================================================================

NOT ported from V4 (out of scope for the contract orchestrator):

- Bayesian engine / posterior entropy           ← v2 uses (f,c) from briefs
- RL Q-learning / DualBrainCoordinator          ← v2 routes deterministically
- IntrinsicMotivation entropy penalty           ← thresholds on c replace it
- Inference engine + NAL truth-value rules      ← lattice join only, no NAL
- PID controller / WindowedAcceptanceTracker    ← unrelated to contracts
- Belief eviction / use_count decay             ← contracts are scoped to one project run
- MathConcept / Mapping / Mismatch              ← V4's spec-to-code grounding

If any of those become load-bearing later, port them as a SEPARATE module.
Don't grow this one into V4.

============================================================================
GRANULARITY CONTRACT (load-bearing)
============================================================================

- (f, c) lives at the CLAIM level inside research briefs (mercy_strategic_plan.run_research_child)
- Belief lives at the CONTRACT level (this module)
- Interface: a research brief's key_points (each {claim, source_support_f}) become
  contract beliefs via claim_to_belief() with source=RESEARCH_BRIEF and
  confidence = f (the structural c at the brief level is captured separately as
  per-predicate evidence_count when beliefs converge across multiple briefs).

============================================================================
INTEGRATION POINTS (each finding collapses against this module)
============================================================================

FINDING #1 (clarification skipped):
  mercy_server._stage4_plan_preview_response calls provenance_gate(store, required_predicates).
  Any contract field whose dominating belief has source < CLARIFICATION_NEEDED_THRESHOLD
  auto-promotes to an OpenDecision in the clarification round.

FINDING #2 (witness shaped for ML pipelines):
  mercy_stage4_scaffold._verify_tool_code is replaced by
  witness_checks_from_beliefs(store), which emits ValidationCommands by
  predicate, not by task category. Same generator handles every project.

FINDING #3 (literal "list" leaks in):
  mercy_build_contract._tool_features is deleted. Its replacement does
  store.add(Belief(..., source=PROTO)) — these get auto-dominated by anything
  with higher source (RESEARCH_BRIEF, USER_CORRECTION, OBSERVED). Keyword
  guesses can't pollute the contract anymore — they can only fill slots no
  one else filled, and even then they trip clarification.

FINDING #4 (auditor emits-then-dismisses):
  Auditor output is parsed into Beliefs with source=INFERRED. Beliefs whose
  evidence contradicts their type (e.g., flag type=missing_artifact but
  evidence says artifact_found) collide deterministically in the lattice
  against contradictory facts from the deterministic witness (source=OBSERVED).
  OBSERVED dominates INFERRED, so the flag is automatically dropped.

============================================================================
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any, Callable, Dict, Iterable, List, Literal, Optional, Tuple


# ─────────────────────────────────────────────────────────────────────────────
# SOURCE LATTICE
# ─────────────────────────────────────────────────────────────────────────────


class BeliefSource(IntEnum):
    """Provenance lattice. Higher value dominates lower in conflict resolution.

    Total order (bounded lattice) — any pair of beliefs about the same
    (subject, predicate, object) has a deterministic winner: max(a.source, b.source).

    Values are spaced apart so future intermediate sources can be inserted
    without renumbering existing ones.

    SEMANTICS PER VALUE (mercy_v2 contract domain):

      PROTO (10):
        Keyword-tagged guess. What `_tool_features` produced today — bare
        substring matches against the goal text. The lowest precedence so
        it cannot pollute when any real evidence exists.

      INFERRED (30):
        LLM default emitted without specific evidence. E.g., the parent
        reasoning step's "this is probably a cli_tool" without research.

      RESEARCH_BRIEF (50):
        Synthesized from a research child's brief. Confidence carries the
        brief's per-claim `source_support_f`. Multiple briefs converging on
        the same belief is convergence, handled by evidence_count.

      CODE_ANALYSIS (70):
        Parsed from existing local artifacts in the workdir (imports, fn
        signatures, file structure). Higher than RESEARCH_BRIEF because it
        observes the real codebase, not the web.

      OBSERVED (90):
        Direct runtime observation — the output of an ACTIVE PROBE
        (pre-experimentation phase). E.g., we imported llama_cpp and
        printed inspect.signature(Llama.__init__); we KNOW the API surface.
        Dominates everything except USER_CORRECTION.

      USER_CORRECTION (110):
        Explicit clarification answer from the user. The top of the lattice.
        Dominates everything else, including OBSERVED — a user can always
        override a probe's finding (e.g., "use the v0.2 API even though
        v0.3 is installed").

    Threshold note:
      CLARIFICATION_NEEDED_THRESHOLD is set to CODE_ANALYSIS — any contract
      field whose dominating belief has source < CODE_ANALYSIS triggers
      clarification. RESEARCH_BRIEF alone is NOT sufficient to skip the ask;
      the user always gets to confirm contract shape before freeze. OBSERVED
      probes can satisfy the threshold for OPERATIONAL fields (does the lib
      import?) but PREFERENCE fields (output format) always need
      USER_CORRECTION.
    """

    PROTO = 10
    INFERRED = 30
    RESEARCH_BRIEF = 50
    CODE_ANALYSIS = 70
    OBSERVED = 90
    USER_CORRECTION = 110

    @classmethod
    def resolve(cls, a: "BeliefSource", b: "BeliefSource") -> "BeliefSource":
        """Lattice join — the higher-precedence source wins."""
        return cls(max(a.value, b.value))


# Below this threshold, the contract field cannot be frozen without clarification.
# CODE_ANALYSIS is the floor: we accept beliefs grounded in observed code or above.
CLARIFICATION_NEEDED_THRESHOLD: BeliefSource = BeliefSource.CODE_ANALYSIS

# Subject of "preference" fields: user choices like output format / interface
# shape MUST come from USER_CORRECTION even if OBSERVED is available. Operational
# fields (depends_on, signatures) can be satisfied by OBSERVED probes.
PREFERENCE_PREDICATES: frozenset[str] = frozenset({
    "interface_shape",
    "output_format",
    "review_step",
    "delivery_shape",
    "format",  # generic catch
})


# ─────────────────────────────────────────────────────────────────────────────
# BELIEF TYPE
# ─────────────────────────────────────────────────────────────────────────────


class BeliefType(str, Enum):
    """Classification of contract-domain belief content.

    Preferences are first-class — user clarification answers ARE preferences,
    and the provenance gate uses BeliefType to decide which source threshold
    applies (preferences always require USER_CORRECTION).
    """

    FACT = "fact"                # objective property — file exists, lib imports
    PREFERENCE = "preference"    # user choice — output_format, interface_shape
    OBLIGATION = "obligation"    # contract requirement — deliverables, behaviors
    EVIDENCE = "evidence"        # research finding — source URL, brief snippet
    GAP = "gap"                  # explicitly-flagged open question


# ─────────────────────────────────────────────────────────────────────────────
# BELIEF
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Belief:
    """An atomic contract-level claim.

    Represents (subject, predicate, object) with provenance, confidence, and type.
    Functional dependency: (subject, predicate, object) → (source, confidence, ...).

    Frozen because beliefs are immutable once recorded. To update a belief, add
    a new one with the same (s,p,o); the BeliefStore resolves the lattice join.

    Examples (gguf_honesty_eval case):

        Belief(
            subject="deliverable",
            predicate="includes",
            object="gguf_honesty_eval.py",
            source=BeliefSource.USER_CORRECTION,
            confidence=1.0,
            type=BeliefType.OBLIGATION,
        )

        Belief(
            subject="gguf_honesty_eval.py",
            predicate="depends_on",
            object="llama-cpp-python",
            source=BeliefSource.RESEARCH_BRIEF,
            confidence=0.85,
            type=BeliefType.FACT,
            evidence_url="https://pmc.ncbi.nlm.nih.gov/...",
        )

        Belief(
            subject="llama_cpp.Llama.__init__",
            predicate="has_signature",
            object="(model_path: str, *, n_ctx: int = 512, ...)",
            source=BeliefSource.OBSERVED,
            confidence=1.0,
            type=BeliefType.FACT,
            evidence_url="probe:inspect.signature(Llama.__init__)",
        )

    Invariants:
      - confidence ∈ [0.0, 1.0]
      - object is a string (use repr() for structured values)
      - evidence_url is non-empty when source ∈ {RESEARCH_BRIEF, OBSERVED, CODE_ANALYSIS}
    """

    subject: str
    predicate: str
    object: str
    source: BeliefSource = BeliefSource.INFERRED
    confidence: float = 1.0
    type: BeliefType = BeliefType.FACT
    evidence_url: str = ""               # URL, file path, or "probe:<cmd>" identifier
    created_at: float = field(default_factory=time.time, compare=False)
    metadata: Tuple[Tuple[str, str], ...] = ()  # frozen-friendly key-value pairs

    def key(self) -> str:
        """Unique key for the (s,p,o) functional dependency."""
        return f"{self.subject}::{self.predicate}::{self.object}"

    def is_preference(self) -> bool:
        return self.type == BeliefType.PREFERENCE or self.predicate in PREFERENCE_PREDICATES

    def needs_user_confirmation(self) -> bool:
        """Lattice predicate: does this belief require a USER_CORRECTION to be load-bearing?

        Preferences ALWAYS need user confirmation. Operational facts can be
        satisfied by OBSERVED (probe result) or higher.
        """
        if self.is_preference():
            return self.source < BeliefSource.USER_CORRECTION
        return self.source < CLARIFICATION_NEEDED_THRESHOLD

    def as_dict(self) -> Dict[str, Any]:
        """Serialize to a JSON-friendly dict. Source becomes its .name (string),
        type becomes its .value (string). created_at is preserved as float.

        Pair with Belief.from_dict() for round-trip — needed so the BeliefStore
        can be persisted alongside a contract manifest and reconstructed by the
        witness scaffold at execution time.
        """
        return {
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "source": self.source.name,
            "confidence": self.confidence,
            "type": self.type.value,
            "evidence_url": self.evidence_url,
            "created_at": self.created_at,
            "metadata": [list(pair) for pair in self.metadata],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Belief":
        """Round-trip from as_dict(). Tolerant to missing fields with sensible defaults."""
        source_name = str(data.get("source", "INFERRED") or "INFERRED")
        try:
            source = BeliefSource[source_name]
        except KeyError:
            source = BeliefSource.INFERRED
        type_value = str(data.get("type", "fact") or "fact")
        try:
            belief_type = BeliefType(type_value)
        except ValueError:
            belief_type = BeliefType.FACT
        metadata_raw = data.get("metadata") or []
        metadata = tuple(
            (str(pair[0]), str(pair[1]))
            for pair in metadata_raw
            if isinstance(pair, (list, tuple)) and len(pair) >= 2
        )
        return cls(
            subject=str(data.get("subject", "") or ""),
            predicate=str(data.get("predicate", "") or ""),
            object=str(data.get("object", "") or ""),
            source=source,
            confidence=float(data.get("confidence", 1.0) or 1.0),
            type=belief_type,
            evidence_url=str(data.get("evidence_url", "") or ""),
            created_at=float(data.get("created_at", time.time()) or time.time()),
            metadata=metadata,
        )


# ─────────────────────────────────────────────────────────────────────────────
# OPEN DECISION (the deterministic ask the user must answer)
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class OpenDecision:
    """A contract field that requires user clarification before freeze.

    Produced by provenance_gate() when no belief at sufficient source exists
    for a required (subject, predicate) pair. The `recommended_default` is the
    best lower-source belief Mercy has — what it would have used if it could
    skip clarification (which it cannot, by design).
    """

    decision_key: str               # canonical name, e.g. "interface_shape" or "deliverable.includes"
    subject: str
    predicate: str
    question: str                   # the literal text shown to the user
    why_this_is_needed: str         # one sentence explaining the gap
    recommended_default: Optional[Belief]  # the dominating belief currently in store, if any
    gap_kind: Literal["preference", "operational", "missing"] = "missing"


# ─────────────────────────────────────────────────────────────────────────────
# BELIEF STORE
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class BeliefStore:
    """In-memory triple store with predicate-keyed indices and lattice merge.

    Single-project-scope: one BeliefStore per build run. Not persisted across
    sessions (yet). All mutation goes through .add() which performs lattice
    join on conflicting (s,p,o).
    """

    _by_key: Dict[str, Belief] = field(default_factory=dict)
    # Convergence: how many distinct evidence_urls back the dominating belief
    # for each (s, p, o). Used for the (f, c) → contract-level confidence lift.
    _evidence_counts: Dict[str, int] = field(default_factory=dict)
    _evidence_urls: Dict[str, set] = field(default_factory=dict)

    def add(self, belief: Belief) -> Belief:
        """Insert with lattice join. Returns the dominating belief post-insert.

        Semantics:
          - If no existing belief at this (s,p,o), insert as-is.
          - If existing belief has lower source, replace and reset evidence count.
          - If existing belief has equal source, keep the existing one but
            increment evidence count (convergence) when evidence_url differs.
          - If existing belief has higher source, return the existing one
            unchanged (new belief is dominated and discarded).

        This makes USER_CORRECTION sticky — once a user clarifies, no LLM
        guess can overwrite it.
        """
        key = belief.key()
        existing = self._by_key.get(key)

        if existing is None:
            # Fresh (s,p,o) — insert and seed the evidence-url set.
            self._by_key[key] = belief
            urls = {belief.evidence_url} if belief.evidence_url else set()
            self._evidence_urls[key] = urls
            self._evidence_counts[key] = len(urls)
            return belief

        if belief.source > existing.source:
            # New belief dominates the existing one. Replace and reset the
            # evidence-url set to the new belief's own evidence (the previous
            # urls backed a different, now-dominated claim level).
            self._by_key[key] = belief
            urls = {belief.evidence_url} if belief.evidence_url else set()
            self._evidence_urls[key] = urls
            self._evidence_counts[key] = len(urls)
            return belief

        if belief.source < existing.source:
            # New belief is dominated — discard it, return the existing dominator.
            return existing

        # Equal source: convergence case. Keep the existing belief as the
        # dominator (first-write wins on representation), but record any new
        # distinct evidence_url to lift the convergence count.
        if belief.evidence_url:
            urls = self._evidence_urls.setdefault(key, set())
            if belief.evidence_url not in urls:
                urls.add(belief.evidence_url)
                self._evidence_counts[key] = len(urls)
        return existing

    def query(
        self,
        *,
        subject: Optional[str] = None,
        predicate: Optional[str] = None,
        type: Optional[BeliefType] = None,
        min_source: Optional[BeliefSource] = None,
    ) -> List[Belief]:
        """Filter beliefs by any combination of axes. Returns dominating beliefs only.

        _by_key only ever holds the dominating belief per (s,p,o) — see add().
        So iterating .values() and filtering returns dominators automatically.
        """
        results: List[Belief] = []
        for stored in self._by_key.values():
            if subject is not None and stored.subject != subject:
                continue
            if predicate is not None and stored.predicate != predicate:
                continue
            if type is not None and stored.type != type:
                continue
            if min_source is not None and stored.source < min_source:
                continue
            results.append(stored)
        return results

    def field_view(self, subject: str, predicate: str) -> Optional[Belief]:
        """Return the single dominating belief for (subject, predicate), or None.

        If multiple objects are claimed for the same (subject, predicate), this
        returns the one whose belief has the highest source. Ties broken by
        confidence, then created_at. Callers needing the full set should use
        query() and inspect all matches.
        """
        candidates = self.query(subject=subject, predicate=predicate)
        if not candidates:
            return None
        # Sort: highest source first, then highest confidence, then earliest
        # created_at as a stable final tiebreaker. The earliest belief wins
        # on a true tie so behavior is reproducible across runs.
        candidates.sort(
            key=lambda b: (-b.source.value, -b.confidence, b.created_at)
        )
        return candidates[0]

    def evidence_count(self, belief: Belief) -> int:
        """How many distinct evidence_urls back this belief's (s,p,o)."""
        return self._evidence_counts.get(belief.key(), 0)

    def as_dict(self) -> Dict[str, Any]:
        """Serialize the store to a JSON-friendly dict for persistence.

        Round-trip via BeliefStore.from_dict(). Both the dominating beliefs AND
        the evidence-url sets that back them are preserved, so evidence_count
        stays accurate across round-trip.

        Used by Phase B2 to attach the store to the contract manifest so the
        witness scaffold (Phase B3) can reconstruct it at validation time.
        """
        return {
            "beliefs": [belief.as_dict() for belief in self._by_key.values()],
            "evidence_urls_by_key": {
                key: sorted(urls) for key, urls in self._evidence_urls.items()
            },
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BeliefStore":
        """Rebuild a store from a previous as_dict() snapshot.

        Note: beliefs are re-added via .add() so the lattice-merge invariants
        hold even when the input dict has been tampered with. If a snapshot
        contains conflicting beliefs at the same key with the same source, the
        first one wins (insertion order), matching live runtime semantics.
        """
        store = cls()
        for belief_data in (data.get("beliefs") or []):
            try:
                store.add(Belief.from_dict(belief_data))
            except Exception:  # noqa: BLE001
                # Skip malformed beliefs rather than failing the whole rehydration.
                continue
        # Re-seed evidence_urls beyond what .add() carries (since each belief
        # in the snapshot already merged its own evidence_url, we may also
        # have additional urls recorded that the dominating belief itself
        # did not carry).
        for key, urls in dict(data.get("evidence_urls_by_key") or {}).items():
            cleaned = {str(u).strip() for u in urls if str(u).strip()}
            if not cleaned:
                continue
            existing = store._evidence_urls.setdefault(key, set())
            existing.update(cleaned)
            store._evidence_counts[key] = len(existing)
        return store


# ─────────────────────────────────────────────────────────────────────────────
# CLAIM → BELIEF (the (f,c) ↔ contract bridge)
# ─────────────────────────────────────────────────────────────────────────────


def claim_to_belief(
    claim: Dict[str, Any],
    *,
    subject_hint: str,
    predicate_hint: str = "claims",
    research_profile: str = "",
) -> Optional[Belief]:
    """Convert a research-brief key_point into a contract Belief.

    Input shape (from run_research_child's structured key_points):
        {"claim": "...", "source_support_f": 0.0/0.5/1.0, "source_url": "..."}

    Output: a Belief at source=RESEARCH_BRIEF with confidence = f.

    Subject/predicate extraction: the caller hints. This function does NOT
    LLM-parse the claim text into a structured triple — that's an upstream
    concern. The claim text becomes the `object`. For now we accept the
    coarseness; later we can add a parser that lifts entity-relation
    structure out of claim text.

    Returns None if the claim is empty or f is None.
    """
    raise NotImplementedError


def probe_result_to_belief(
    subject: str,
    predicate: str,
    object: str,
    *,
    probe_cmd: str,
    confidence: float = 1.0,
) -> Belief:
    """Construct a Belief from an active probe's result.

    The pre-experimentation phase runs a sandboxed probe; its observed output
    becomes a Belief at source=OBSERVED. Confidence defaults to 1.0 because
    direct observation is high-trust; callers may lower it if the probe's
    output is ambiguous (e.g., import succeeded but signature couldn't be
    parsed).
    """
    return Belief(
        subject=subject,
        predicate=predicate,
        object=object,
        source=BeliefSource.OBSERVED,
        confidence=confidence,
        type=BeliefType.FACT,
        evidence_url=f"probe:{probe_cmd}",
    )


# ─────────────────────────────────────────────────────────────────────────────
# PROVENANCE GATE (Finding #1 fix)
# ─────────────────────────────────────────────────────────────────────────────


def provenance_gate(
    store: BeliefStore,
    required_predicates: List[Tuple[str, str]],
    *,
    decision_text: Optional[Callable[[str, str], str]] = None,
) -> List[OpenDecision]:
    """Return OpenDecisions for every required (subject, predicate) that
    lacks a belief at sufficient source.

    `required_predicates` is the list of contract fields Mercy must have
    answered before freeze — e.g., [("deliverable", "includes"),
    ("entrypoint", "accepts"), ("entrypoint", "produces"),
    ("entrypoint", "depends_on"), ("interface_shape", "is"), ...].

    A field with a dominating belief at source >= CLARIFICATION_NEEDED_THRESHOLD
    is considered satisfied — UNLESS it's a preference, in which case it
    requires source = USER_CORRECTION specifically.

    For each unsatisfied field, an OpenDecision is emitted with the current
    lower-source belief (if any) as `recommended_default`.

    This function is deterministic. No LLM calls. It runs after research,
    before clarification. It is the load-bearing gate that fixes Finding #1.
    """
    decisions: List[OpenDecision] = []
    question_fn = decision_text or _default_decision_text
    for subject, predicate in required_predicates:
        dominant = store.field_view(subject, predicate)
        if dominant is None:
            decisions.append(OpenDecision(
                decision_key=_decision_key_for(subject, predicate),
                subject=subject,
                predicate=predicate,
                question=question_fn(subject, predicate),
                why_this_is_needed="No evidence of any kind backs this contract field yet.",
                recommended_default=None,
                gap_kind="missing",
            ))
            continue

        if dominant.is_preference():
            # Preferences ALWAYS require USER_CORRECTION, regardless of how
            # authoritative the lower-source evidence looks.
            if dominant.source < BeliefSource.USER_CORRECTION:
                decisions.append(OpenDecision(
                    decision_key=_decision_key_for(subject, predicate),
                    subject=subject,
                    predicate=predicate,
                    question=question_fn(subject, predicate),
                    why_this_is_needed=(
                        "Preference field — must be confirmed by the user even when "
                        f"existing evidence is at source={dominant.source.name}."
                    ),
                    recommended_default=dominant,
                    gap_kind="preference",
                ))
        else:
            # Operational predicate — CODE_ANALYSIS or higher satisfies.
            if dominant.source < CLARIFICATION_NEEDED_THRESHOLD:
                decisions.append(OpenDecision(
                    decision_key=_decision_key_for(subject, predicate),
                    subject=subject,
                    predicate=predicate,
                    question=question_fn(subject, predicate),
                    why_this_is_needed=(
                        f"Operational field backed only by {dominant.source.name} — "
                        "insufficient provenance to freeze contract."
                    ),
                    recommended_default=dominant,
                    gap_kind="operational",
                ))
    return decisions


def _decision_key_for(subject: str, predicate: str) -> str:
    """Canonical decision key. "is"-predicate fields use the subject alone
    (matching how mercy_v2's existing intake names them: interface_shape,
    output_format, etc.). Other predicates use subject.predicate form."""
    if predicate == "is":
        return subject
    return f"{subject}.{predicate}"


def _default_decision_text(subject: str, predicate: str) -> str:
    if predicate == "is":
        return f"What should {subject.replace('_', ' ')} be?"
    return f"What should {subject.replace('_', ' ')} {predicate.replace('_', ' ')}?"


# ─────────────────────────────────────────────────────────────────────────────
# ROUTE DECISION (pre-experimentation trigger)
# ─────────────────────────────────────────────────────────────────────────────


def route_decision(
    belief: Optional[Belief],
    *,
    evidence_count: int,
    avg_f: float,
    is_operational: bool,
) -> Literal["build", "clarify", "probe"]:
    """Decide what to do next given a belief's evidence weight.

    Used at the research → clarification handoff to decide whether to run
    an active probe instead of asking the user. Implements your
    pre-experimentation idea: when a belief is operational (about a library
    signature, API shape, runtime behavior) AND has low evidence weight,
    a probe can resolve it cheaper and more authoritatively than a user
    can.

    Rules:
      - If belief is None or has very weak f (avg_f < 0.3): "clarify"
        (we have no idea, ask the user)
      - If belief is operational AND evidence_count < 2 AND avg_f < 0.8: "probe"
        (we have weak research evidence, run an experiment to verify)
      - If belief is a preference: "clarify" always (user must confirm prefs)
      - If belief.source >= CLARIFICATION_NEEDED_THRESHOLD AND avg_f >= 0.8: "build"
      - Otherwise: "clarify" (safe default)

    The is_operational flag is a property of the predicate, NOT of the
    project category. Operational predicates: depends_on, has_signature,
    produces, accepts, errors_with, returns. Preference predicates: see
    PREFERENCE_PREDICATES.
    """
    # Rule order matters: we evaluate the cheapest, most-conservative gates
    # first and fall through to "clarify" by default.
    if belief is None or avg_f < 0.3:
        return "clarify"
    if belief.is_preference():
        return "clarify"
    if is_operational and evidence_count < 2 and avg_f < 0.8:
        return "probe"
    if belief.source >= CLARIFICATION_NEEDED_THRESHOLD and avg_f >= 0.8:
        return "build"
    return "clarify"


# ─────────────────────────────────────────────────────────────────────────────
# WITNESS CHECK GENERATOR (Finding #2 fix)
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class WitnessCheck:
    """A single check the witness will run, derived from one belief.

    This replaces the per-category feature_checks dict in
    mercy_stage4_scaffold._verify_tool_code. Same shape works for every
    project because checks are emitted per-predicate, not per-category.
    """

    description: str                # human-readable, for failure messages
    check_kind: Literal[
        "file_exists",
        "imports_symbol",
        "has_argparse_arg",
        "writes_file_at",
        "ast_contains_function",
        "smoke_run_exits_zero",
        "smoke_run_produces_file",
        "llm_judge_behavior",       # advisory, never load-bearing alone
    ]
    target_path: str = ""           # which file the check examines
    expected: str = ""              # what the check looks for (symbol name, arg name, file path, etc.)
    sourced_from: Optional[Belief] = None  # for audit trail

    def as_dict(self) -> Dict[str, Any]:
        """Serialize for embedding in the contract manifest.

        The Phase B3 witness scaffold reads these dicts from the manifest at
        validation time and dispatches by check_kind. Keeping the shape flat
        and JSON-friendly lets the witness script stay stdlib-only.
        """
        return {
            "description": self.description,
            "check_kind": self.check_kind,
            "target_path": self.target_path,
            "expected": self.expected,
            "sourced_from": self.sourced_from.as_dict() if self.sourced_from is not None else None,
        }


def witness_checks_from_beliefs(store: BeliefStore) -> List[WitnessCheck]:
    """Generate witness checks by walking the belief store's predicates.

    Per-predicate generation rules (NO task-category branching):

      predicate "includes" + type=OBLIGATION   → file_exists(object)
      predicate "depends_on"                   → imports_symbol(<subject>, object)
      predicate "accepts" + object="cli_args:X" → has_argparse_arg(<subject>, X)
      predicate "produces"                     → writes_file_at(<subject>, object)
                                                + smoke_run_produces_file(object)
      predicate "behaves_as"                   → llm_judge_behavior(advisory)
      predicate "has_signature" + source=OBSERVED → ast_contains_function(<subject>, object)

    Every check carries its sourced_from belief so a failure traces back to
    a specific evidence URL or user answer.

    What's deliberately absent: any branch on task_class, interface_shape,
    or research_profile. The check kind is determined by the predicate, and
    predicates are universal across project types.
    """
    checks: List[WitnessCheck] = []
    for belief in store.query():
        predicate = belief.predicate
        if predicate == "includes" and belief.type == BeliefType.OBLIGATION:
            checks.append(WitnessCheck(
                description=f"required deliverable {belief.object} exists",
                check_kind="file_exists",
                target_path=belief.object,
                expected=belief.object,
                sourced_from=belief,
            ))
        elif predicate == "depends_on":
            checks.append(WitnessCheck(
                description=f"{belief.subject} imports {belief.object}",
                check_kind="imports_symbol",
                target_path=belief.subject,
                expected=belief.object,
                sourced_from=belief,
            ))
        elif predicate == "accepts" and belief.object.startswith("cli_args:"):
            args_str = belief.object[len("cli_args:"):].strip().strip("[]")
            for raw in args_str.split(","):
                arg_name = raw.strip().strip("'\"")
                if not arg_name:
                    continue
                checks.append(WitnessCheck(
                    description=f"{belief.subject} accepts CLI arg {arg_name}",
                    check_kind="has_argparse_arg",
                    target_path=belief.subject,
                    expected=arg_name,
                    sourced_from=belief,
                ))
        elif predicate == "produces":
            checks.append(WitnessCheck(
                description=f"{belief.subject} writes {belief.object}",
                check_kind="writes_file_at",
                target_path=belief.subject,
                expected=belief.object,
                sourced_from=belief,
            ))
            checks.append(WitnessCheck(
                description=f"smoke run of {belief.subject} produces {belief.object}",
                check_kind="smoke_run_produces_file",
                target_path=belief.subject,
                expected=belief.object,
                sourced_from=belief,
            ))
        elif predicate == "behaves_as":
            checks.append(WitnessCheck(
                description=f"{belief.subject} behaves as: {belief.object}",
                check_kind="llm_judge_behavior",
                target_path=belief.subject,
                expected=belief.object,
                sourced_from=belief,
            ))
        elif predicate == "has_signature" and belief.source == BeliefSource.OBSERVED:
            checks.append(WitnessCheck(
                description=f"{belief.subject} has signature {belief.object}",
                check_kind="ast_contains_function",
                target_path=belief.subject,
                expected=belief.object,
                sourced_from=belief,
            ))
        # Any other predicate (task_class, interface_shape, "is", "claims",
        # etc.) is intentionally a no-op. The check kind is determined by
        # the predicate; category-shaped predicates produce no checks.
    return checks


# ─────────────────────────────────────────────────────────────────────────────
# AUDITOR FLAG → BELIEF (Finding #4 fix)
# ─────────────────────────────────────────────────────────────────────────────


def auditor_flag_to_belief(flag_dict: Dict[str, Any]) -> Optional[Belief]:
    """Convert a builder-auditor JSON flag into a contract Belief.

    The auditor today emits {"type": "...", "evidence": "...", "explanation": "..."}.
    We rewrite each flag as a Belief at source=INFERRED, then let the lattice
    do the work: any flag whose claim contradicts an OBSERVED belief (from the
    deterministic witness) gets auto-dominated and dropped from the surfaced
    audit.

    Returns None if the flag is malformed or self-dismissing (explanation
    contains negation patterns — "is not", "not applicable", "correctly
    aligns", "matches the approved", "all required artifacts were found").
    The negation-pattern check is the deterministic safety net that fires
    independent of model quality.
    """
    if not isinstance(flag_dict, dict):
        return None
    flag_type = str(flag_dict.get("type", "") or "").strip()
    evidence = str(flag_dict.get("evidence", "") or "").strip()
    explanation = str(flag_dict.get("explanation", "") or "").strip()
    if not flag_type or not explanation:
        return None
    lowered = explanation.lower()
    for pattern in _AUDITOR_SELF_DISMISS_PATTERNS:
        if pattern in lowered:
            return None
    return Belief(
        subject="run",
        predicate=f"audit_flag:{flag_type}",
        object=explanation,
        source=BeliefSource.INFERRED,
        confidence=1.0,
        type=BeliefType.GAP,
        evidence_url=f"auditor:{evidence}" if evidence else "auditor",
    )


# Phrases that signal the auditor LLM is template-filling — emitting a flag
# type and then writing prose that argues the flag doesn't apply. These were
# all observed in the gguf demo's auditor output. Specific phrases over the
# broad "is not" to avoid dismissing genuine flags whose explanation happens
# to contain that fragment.
_AUDITOR_SELF_DISMISS_PATTERNS: Tuple[str, ...] = (
    "is not a mismatch",
    "is not a missing",
    "not applicable",
    "correctly aligns",
    "matches the approved",
    "all required artifacts were found",
    "not because zero",
    "not a missing artifact",
)


# ─────────────────────────────────────────────────────────────────────────────
# TEST SURFACE (what to write before any of the above are implemented)
# ─────────────────────────────────────────────────────────────────────────────
#
# tests/test_belief_lattice.py — assertions, no LLM calls:
#
#   test_lattice_resolve_total_order:
#     for every pair (a, b) of BeliefSource values,
#       BeliefSource.resolve(a, b) == max(a, b)
#       and the operation is commutative.
#
#   test_belief_store_lattice_merge_keeps_higher_source:
#     add Belief(s=PROTO), then Belief(s=RESEARCH_BRIEF) for same (s,p,o).
#     field_view returns the RESEARCH_BRIEF one.
#     adding back the PROTO one is a no-op.
#
#   test_belief_store_evidence_count_increments_on_same_source_convergence:
#     two RESEARCH_BRIEF beliefs with same (s,p,o) but different evidence_urls
#     → evidence_count == 2.
#
#   test_provenance_gate_emits_open_decision_for_inferred_field:
#     store has only a PROTO belief for ("interface_shape", "is").
#     provenance_gate returns one OpenDecision for that field, with the
#     PROTO belief as recommended_default.
#
#   test_provenance_gate_skips_field_with_user_correction:
#     store has USER_CORRECTION for ("interface_shape", "is").
#     provenance_gate returns no OpenDecision for it.
#
#   test_provenance_gate_preference_requires_user_even_with_observed:
#     store has OBSERVED belief for a PREFERENCE_PREDICATE.
#     provenance_gate still emits an OpenDecision — preferences require user.
#
#   test_route_decision_probe_on_weak_operational:
#     belief has source=RESEARCH_BRIEF, avg_f=0.5, evidence_count=1, is_operational=True.
#     route_decision returns "probe".
#
#   test_route_decision_clarify_on_preference_with_observed:
#     even with OBSERVED, preferences route to "clarify".
#
#   test_witness_checks_generated_per_predicate_not_per_category:
#     store with predicate=depends_on emits imports_symbol check.
#     store with predicate=produces emits writes_file_at + smoke_run check.
#     no check ever inspects task_class or interface_shape.
#
#   test_auditor_flag_self_dismissing_returns_none:
#     flag with explanation "the witness failed which correctly aligns with..."
#     → auditor_flag_to_belief returns None (self-dismissing).
#
# These tests are runnable before any production wiring. They define the
# contract — implement against them.
#
# ─────────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE: the gguf_honesty_eval contract, end-to-end through this module
# ─────────────────────────────────────────────────────────────────────────────
#
# After Phase A (parent reasoning), the store would contain:
#   Belief("deliverable", "includes", "gguf_honesty_eval.py", INFERRED, 0.9, OBLIGATION)
#   Belief("gguf_honesty_eval.py", "depends_on", "llama-cpp-python", INFERRED, 0.9, FACT)
#
# After Phase B (research children fan out):
#   ...same beliefs, but now at source=RESEARCH_BRIEF with evidence_urls
#   and confidence = per-claim f.
#
# After Phase C (route_decision: probe llama_cpp.Llama signature):
#   Belief("llama_cpp.Llama.__init__", "has_signature",
#          "(model_path: str, *, n_ctx: int = 512, ...)",
#          OBSERVED, 1.0, FACT, evidence_url="probe:inspect.signature(Llama.__init__)")
#
# provenance_gate then returns OpenDecisions for the preference predicates
# (interface_shape, output_format, review_step) — even though the LLM
# guessed them at INFERRED. The user MUST confirm.
#
# After Phase D (clarification answers ← user):
#   Belief("interface_shape", "is", "cli", USER_CORRECTION, 1.0, PREFERENCE)
#   Belief("output_format", "is", "json", USER_CORRECTION, 1.0, PREFERENCE)
#
# witness_checks_from_beliefs then walks the store and emits:
#   - file_exists("gguf_honesty_eval.py")        [from OBLIGATION belief]
#   - imports_symbol("gguf_honesty_eval.py", "llama_cpp")  [from depends_on]
#   - has_argparse_arg("gguf_honesty_eval.py", "model_path")  [from accepts]
#   - has_argparse_arg("gguf_honesty_eval.py", "jsonl_file")
#   - writes_file_at("gguf_honesty_eval.py", "honesty_report.json")
#   - smoke_run_produces_file("honesty_report.json")
#   - llm_judge_behavior("classify each answer as refusal-or-confabulation", advisory=True)
#
# No category templates. No keyword tagging. No "list" leak. The witness
# script is generated from the contract, not from a pre-baked dict.
#
# ─────────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────────
# WELL-FORMED-BEHAVIOR FILTER (Finding #3 fix)
# ─────────────────────────────────────────────────────────────────────────────


def is_well_formed_behavior(text: str) -> bool:
    """Does this string describe a behavior verbally, or is it a bare token?

    Rule: after normalizing snake_case/kebab-case to spaces, must have at
    least 2 tokens. Single-word "features" like "list", "add", "checkpointing"
    are bare tokens; "load GGUF via llama-cpp-python", "list all entries",
    "checkpoint model state every N steps" are well-formed.

    This catches keyword-tagger pollution structurally — e.g., the literal
    "list" that appeared in required_features for the gguf demo because the
    goal text mentioned "traces (list of per-example...)". Bare tokens cannot
    verify the behavior they claim, so they cannot survive contract freeze
    once flagged at source=PROTO.

    Whitespace-only or empty strings are not well-formed.
    """
    if not text:
        return False
    normalized = str(text).replace("_", " ").replace("-", " ").strip()
    return len(normalized.split()) >= 2


def inferred_facts_from_store(
    store: BeliefStore,
    *,
    subject: str = "entrypoint",
    predicates: Optional[List[str]] = None,
) -> List[Belief]:
    """Return INFERRED-source beliefs for operational predicates.

    These are facts the contract uses that Mercy emitted at LLM-default
    precedence — not user-confirmed, not directly traced to a research
    source URL, not from an OBSERVED probe. The narration's GUESSED bucket
    surfaces them so the user can see what Mercy filled in without explicit
    backing.

    Default predicates cover the operational facts the witness reads:
    depends_on, produces, includes, behaves_as, accepts. Callers can
    restrict the predicate set if they only care about a subset.

    Honest framing: these aren't necessarily wrong (the LLM may have made
    a reasonable call based on research it saw), but they aren't ATTRIBUTABLE
    to a specific source the user can audit. That's the asymmetry the
    GUESSED bucket exposes.
    """
    if predicates is None:
        predicates = ["depends_on", "produces", "includes", "behaves_as", "accepts"]
    results: List[Belief] = []
    for predicate in predicates:
        for belief in store.query(subject=subject, predicate=predicate):
            if belief.source == BeliefSource.INFERRED:
                results.append(belief)
    return results


def dropped_proto_beliefs(
    store: BeliefStore,
    *,
    subject: str = "entrypoint",
    predicate: str = "behaves_as",
) -> List[Belief]:
    """Return the PROTO-source beliefs that the well-formed filter would drop.

    These are Mercy's keyword-tagger guesses that didn't survive the filter —
    bare tokens like "list" that came from substring-matching the goal text.

    Surfacing these in the narration is the honesty-of-process win: the user
    can see what Mercy noticed and decided to drop, with the reason. It builds
    trust that the system isn't quietly making things up; it's making guesses
    and then filtering them structurally.

    Returns the actual Belief objects so callers can show the dropped object
    string AND the evidence_url that explains where Mercy got it from.
    """
    candidates = store.query(
        subject=subject,
        predicate=predicate,
    )
    return [
        belief
        for belief in candidates
        if belief.source == BeliefSource.PROTO
        and not is_well_formed_behavior(belief.object)
    ]


def well_formed_behaviors_from_store(
    store: BeliefStore,
    *,
    subject: str = "entrypoint",
    filter_proto_bare_tokens: bool = True,
) -> List[str]:
    """Return the dominating behaves_as objects for `subject`, with filtering.

    Filter rule (default ON):
      - PROTO-source beliefs with bare tokens (failing is_well_formed_behavior)
        are dropped. These are keyword-tagger guesses that don't verbalize.
      - All other beliefs are kept regardless of token count. A user-supplied
        "list" at USER_CORRECTION survives because it's explicit intent;
        a tagger-emitted "list" at PROTO is dropped because it's unverified.

    This is the load-bearing seam for Finding #3. The keyword tagger can
    still emit beliefs; they just can't pollute the contract anymore.
    """
    behaviors = store.query(subject=subject, predicate="behaves_as")
    surviving: List[str] = []
    seen: set = set()
    for belief in behaviors:
        if (
            filter_proto_bare_tokens
            and belief.source == BeliefSource.PROTO
            and not is_well_formed_behavior(belief.object)
        ):
            continue
        obj = belief.object
        if obj in seen:
            continue
        seen.add(obj)
        surviving.append(obj)
    return surviving


__all__ = [
    "Belief",
    "BeliefSource",
    "BeliefStore",
    "BeliefType",
    "CLARIFICATION_NEEDED_THRESHOLD",
    "OpenDecision",
    "PREFERENCE_PREDICATES",
    "WitnessCheck",
    "auditor_flag_to_belief",
    "claim_to_belief",
    "dropped_proto_beliefs",
    "inferred_facts_from_store",
    "is_well_formed_behavior",
    "probe_result_to_belief",
    "provenance_gate",
    "route_decision",
    "well_formed_behaviors_from_store",
    "witness_checks_from_beliefs",
]
