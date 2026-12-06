"""Build → semantic-eval → revise → rebuild iteration loop.

Phase C of the build-quality work. Composes the existing Stage 4 orchestration
with Phase B's semantic evaluator into a feedback loop:

  1. Build the artifact under the frozen contract (existing Stage 4 path).
  2. Run semantic eval against the built artifact.
  3. If overall_pass=True → success, return.
  4. If overall_pass=False → use the failed verdicts to generate revision
     beliefs (what to fix). Seed them into the project state at OBSERVED
     source (because they came from a probe, not a user statement).
  5. Re-run Stage 4 with the updated state. The contract reflects the
     revisions; a new build attempt happens.
  6. Stop when: overall_pass=True, max_iterations exhausted, or user halt.

The loop is bounded and traceable: every iteration records its contract,
its eval result, and the revision beliefs that were derived. The user (or
a UI) can step through the history and see why each iteration came out
the way it did.

Key honest design choices:

- Revision beliefs land at OBSERVED source, NOT USER_CORRECTION. The probe
  observed a failure; the user did not directly state the requirement. The
  lattice dominance order (USER > OBSERVED > CODE_ANALYSIS > RESEARCH_BRIEF
  > INFERRED > PROTO) means OBSERVED dominates INFERRED but a later user
  redirect still wins. That's the right semantics: probes inform, users
  decide.

- The revision LLM is conservative — it only proposes new `behaves_as`
  beliefs that articulate what the code currently DOESN'T do (and should).
  It does NOT silently change `depends_on`, `produces`, or `includes` —
  those are contract structure, not implementation. Changes to structure
  require a user redirect.

- The loop has a hard ceiling. Default 3 iterations. Past that, the user is
  surfaced an "I tried 3 times and it's still failing — here's what I tried,
  here's what's still wrong" report. No silent infinite loop.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


# ─────────────────────────────────────────────────────────────────────────────
# DATACLASSES
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class RevisionReview:
    """The user's response to a proposed iteration-loop revision.

    Returned by review_revision_callback. The iteration loop uses this to
    decide:
      - whether to apply the revision at all (accept=False halts the loop)
      - what to actually apply (modified_beliefs overrides the LLM's list)
      - whether the user is contributing additional beliefs Mercy didn't see

    This is the surface that turns the iteration loop from "Mercy silently
    changes things" into "Mercy proposes, user reviews, both contribute."
    """

    accept: bool
    modified_beliefs: Optional[List[List[str]]] = None  # if set, override LLM's proposal
    additional_beliefs: List[List[str]] = field(default_factory=list)  # user's own additions
    note: str = ""                                       # optional user reasoning


# A review callback takes the iteration index, the eval result, the LLM's
# proposed beliefs, and the LLM's reasoning. Returns a RevisionReview.
ReviewCallback = Callable[[int, Any, List[List[str]], str], RevisionReview]


@dataclass
class IterationStep:
    """One pass through build → semantic-eval. Captured so the user can read
    the history and understand what each iteration tried."""

    iteration_index: int
    contract_summary: Dict[str, Any]                  # the contract that was built against
    semantic_eval_result: Any                         # mercy_semantic_eval.SemanticEvalResult
    # What the LLM revisor PROPOSED (always recorded, even if rejected).
    proposed_revision_beliefs: List[List[str]] = field(default_factory=list)
    # What was actually APPLIED to state (after user review). When no
    # review callback is provided, this equals proposed_revision_beliefs.
    revision_beliefs: List[List[str]] = field(default_factory=list)
    revision_reasoning: str = ""
    # Auditor's line-precision pointers for next iteration's builder. Each
    # entry is {"file": str, "line": int, "reason": str, "span_end": int|None}.
    # The parent threads these into the worker prompt without reading code.
    code_issues: List[Dict[str, Any]] = field(default_factory=list)
    # Correct-but-unfixable pointers at files outside worker authority. Each
    # entry is {"file", "line", "reason", "suggested_owner", "span_end"?}.
    # NOT routed to the worker — surfaced to the recommendation and used to
    # detect an out-of-scope blocker (loop halts instead of spinning).
    out_of_scope_findings: List[Dict[str, Any]] = field(default_factory=list)
    overall_pass: bool = False
    # How the user (or the auto-accept path) decided.
    user_action: str = "auto_accept"                 # auto_accept | accept | modify | reject
    user_note: str = ""


@dataclass
class IterationLoopResult:
    """The full record of the loop. Whether or not we converged, this is
    enough information for the user to read what happened and either accept
    the partial result or take over manually."""

    converged: bool = False
    halted_by_user: bool = False
    iterations_used: int = 0
    max_iterations: int = 0
    steps: List[IterationStep] = field(default_factory=list)
    final_state: Dict[str, Any] = field(default_factory=dict)
    final_eval: Any = None
    notes: List[str] = field(default_factory=list)
    # Named reason the loop stopped, when it stopped for a Tier-1 detector:
    # "out_of_scope_blocker" | "no_progress" | None. `notes` always carries
    # the human-readable detail; halt_reason just names it for routing.
    halt_reason: Optional[str] = None


# ─────────────────────────────────────────────────────────────────────────────
# REVISION BELIEF GENERATION
# ─────────────────────────────────────────────────────────────────────────────


_REVISION_SYSTEM = """You generate revision beliefs for a software project that just failed semantic \
evaluation.

You receive:
  - the contract's behaves_as beliefs (what the code SHOULD do)
  - the semantic eval result, including which behaviors failed and why
  - OPTIONAL: code_issues — line-precision pointers the auditor identified
    in the failed build's source files. Each entry is {file, line, reason}.

For each failed behavior, propose 0-2 NEW behaves_as beliefs that more precisely articulate
what the code needs to do differently. The new beliefs should:
  - reference the FAILURE MODE that was observed (not a generic restatement)
  - be SPECIFIC enough that a re-build would address them
  - when code_issues are present, the new beliefs should target the SAME ROOT CAUSE
    those pointers identify — don't drift into a different fix
  - be at the behaves_as level (verbalized capability), NOT structural changes like
    depends_on/produces/includes — those are contract shape and require a user redirect.

Output ONLY one JSON object:

{
  "add_beliefs": [
    ["behaves_as", "<specific verbalized capability>"],
    ...
  ],
  "reasoning": "<one paragraph: what the failure pattern was and what the new beliefs target>"
}

Rules:
- Only propose `behaves_as` beliefs. Other predicates get rejected.
- Keep it tight — 1-4 new beliefs total, not 1-4 per failed behavior.
- FIRST be skeptical of the failure signal. If the failures indicate a TEST-HARNESS or
  ENVIRONMENT problem rather than a code defect — e.g. a JSONDecodeError from reading stdin
  (the harness fed no/invalid input), the SAME crash signature across all/most behaviors, or a
  missing-input/missing-dependency error — then the code is likely correct and a revision would
  only damage it. In that case return add_beliefs=[] and say in reasoning that the failure is not
  attributable to the code (it points at the harness/environment).
- If you genuinely can't propose useful revisions (failure modes are unclear or out of scope),
  return add_beliefs=[] and explain in reasoning."""


def generate_revision_beliefs(
    semantic_eval_result: Any,
    contract_behaviors: List[str],
    *,
    chat_fn: Callable[[str, str], str],
    code_issues: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Use an LLM to convert semantic-eval failures into new behaves_as beliefs.

    Returns a dict with `add_beliefs: List[List[str]]` and `reasoning: str`.
    Only the behaves_as predicate is accepted — other predicates are filtered
    out so revisions can't structurally change the contract.

    When code_issues are provided, they appear in the LLM context alongside
    the failure summaries. The revisor is instructed to align new beliefs
    with the same root cause the pointers identify — keeps belief drift
    constrained to what the auditor actually saw in the code.

    Returns empty add_beliefs on parse errors or when the LLM judges the
    failures don't warrant typed revision (e.g., infrastructure issues).
    """
    payload = {
        "contract_behaviors": list(contract_behaviors),
        "behaviors_verified": list(getattr(semantic_eval_result, "behaviors_verified", []) or []),
        "behaviors_failed": list(getattr(semantic_eval_result, "behaviors_failed", []) or []),
        "verdict_summaries": [
            {
                "behavior": v.behavior,
                "verified": v.behavior_verified,
                "failure_summary": v.failure_summary,
            }
            for v in getattr(semantic_eval_result, "verdicts", []) or []
        ],
        "code_issues": list(code_issues or []),
    }
    try:
        raw = chat_fn(_REVISION_SYSTEM, json.dumps(payload, indent=2))
    except Exception:  # noqa: BLE001
        return {"add_beliefs": [], "reasoning": "revision chat_fn raised"}
    raw = str(raw or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("```")).strip()
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return {"add_beliefs": [], "reasoning": "revision output unparseable"}
    if not isinstance(parsed, dict):
        return {"add_beliefs": [], "reasoning": "revision output not a dict"}

    raw_beliefs = parsed.get("add_beliefs") or []
    add_beliefs: List[List[str]] = []
    for entry in raw_beliefs:
        if isinstance(entry, (list, tuple)) and len(entry) >= 2:
            predicate = str(entry[0] or "").strip()
            obj = str(entry[1] or "").strip()
        elif isinstance(entry, dict):
            predicate = str(entry.get("predicate", "") or "").strip()
            obj = str(entry.get("object", "") or "").strip()
        else:
            continue
        # Filter: only behaves_as is allowed. Revisions cannot structurally
        # change the contract.
        if predicate != "behaves_as" or not obj:
            continue
        add_beliefs.append([predicate, obj])

    return {
        "add_beliefs": add_beliefs[:4],   # cap
        "reasoning": str(parsed.get("reasoning", "") or "").strip(),
    }


# ─────────────────────────────────────────────────────────────────────────────
# STATE MUTATION
# ─────────────────────────────────────────────────────────────────────────────


def apply_revision_to_state(
    state: Dict[str, Any],
    revision: Dict[str, Any],
    *,
    code_issues: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Fold revision beliefs into the project state for the next iteration.

    The revision is stored under `spec.observed_revisions` (separate from
    `user_corrections` so the source-tagging is honest). The next call to
    `infer_build_contract` reads both — observed_revisions seed beliefs at
    OBSERVED source, user_corrections at USER_CORRECTION. Lattice dominance:
    USER > OBSERVED > INFERRED, so observed revisions override LLM defaults
    but a user can still override observed.

    When code_issues are supplied, they REPLACE spec.anchored_pointers (not
    appended) — the previous iteration's pointers were derived from a build
    that's now superseded, and the build worker should only see pointers
    valid for the current state. Pointers are line-precision repair
    guidance, not facts to accumulate.

    Returns a NEW state dict; input is not mutated.
    """
    add_beliefs = list(revision.get("add_beliefs") or [])
    code_issues_list = list(code_issues or [])
    if not add_beliefs and not code_issues_list:
        return dict(state or {})
    new_state = dict(state or {})
    spec = dict(new_state.get("spec") or {})
    if add_beliefs:
        observed = list(spec.get("observed_revisions") or [])
        observed.append({
            "add_beliefs": [list(pair) for pair in add_beliefs],
            "reasoning": str(revision.get("reasoning", "") or ""),
        })
        spec["observed_revisions"] = observed
    if code_issues_list:
        spec["anchored_pointers"] = code_issues_list
    elif "anchored_pointers" in spec:
        # No pointers this iteration — clear any stale ones from the prior
        # build so the next worker doesn't get pointed at lines that may
        # have moved.
        spec.pop("anchored_pointers", None)
    new_state["spec"] = spec
    return new_state


# ─────────────────────────────────────────────────────────────────────────────
# LOOP ORCHESTRATION
# ─────────────────────────────────────────────────────────────────────────────


# Type aliases for the injection points. Keeping callbacks small and
# explicit means the loop logic itself can be tested without the Stage 4
# orchestrator running.
BuildFn = Callable[[Dict[str, Any]], Dict[str, Any]]           # state -> contract (or contract-bearing dict)
SemanticEvalFn = Callable[[Dict[str, Any]], Any]               # contract -> SemanticEvalResult
# Code-review callback: takes the build output (so it can extract workdir +
# changed files) and the failure summary. Preferred return shape is a dict
# {"issues": [CodeIssue dicts], "out_of_scope": [OutOfScopeFinding dicts]};
# a bare list of CodeIssue dicts is still accepted (legacy = all in-scope,
# no out-of-scope findings). `_normalize_code_review` absorbs both. The
# loop doesn't dictate workdir/file-list extraction because that's
# build_fn-specific — the caller wires it up.
CodeReviewFn = Callable[[Dict[str, Any], Any], Any]


def _normalize_code_review(result: Any) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Coerce a code-review callback's return into (in_scope, out_of_scope).

    Accepts the new {"issues", "out_of_scope"} dict, a legacy bare list of
    issue dicts, or a CodeReviewResult-like object. Always returns two lists
    of plain dicts so the loop's history/recommendation stay JSON-friendly.
    """
    if result is None:
        return [], []
    if isinstance(result, dict):
        return list(result.get("issues") or []), list(result.get("out_of_scope") or [])
    if isinstance(result, list):
        return list(result), []
    issues = list(getattr(result, "issues", []) or [])
    out_of_scope = list(getattr(result, "out_of_scope", []) or [])
    issues = [i.as_dict() if hasattr(i, "as_dict") else i for i in issues]
    out_of_scope = [f.as_dict() if hasattr(f, "as_dict") else f for f in out_of_scope]
    return issues, out_of_scope


def _detect_setup_errors(eval_result: Any) -> List[Dict[str, Any]]:
    """Probe fixtures that crashed during setup, as out-of-scope findings.

    A `setup_error` on a probe means the eval's input fixture (authored by the
    probe proposer) does not even run — definitively a probe_proposer problem the
    build worker cannot touch. This is a deterministic signal: no auditor LLM
    needed, no framing dependence. Returns OutOfScopeFinding-shaped dicts
    (owner=probe_proposer). Defensive: any eval object without `probe_results`
    (e.g. a minimal fake) yields [].
    """
    findings: List[Dict[str, Any]] = []
    seen: set = set()
    for pr in (getattr(eval_result, "probe_results", []) or []):
        err = str(getattr(pr, "setup_error", "") or "").strip()
        if err and err not in seen:
            seen.add(err)
            findings.append({
                "file": "__semantic_eval_setup.py",
                "line": 1,
                "reason": f"probe setup fixture failed to run: {err[:160]}",
                "suggested_owner": "probe_proposer",
            })
    return findings


def _issue_keys(issues: List[Dict[str, Any]]) -> set:
    """(file, line) identity set for an iteration's in-scope pointers."""
    keys = set()
    for ci in issues or []:
        try:
            keys.add((str(ci.get("file", "") or ""), int(ci.get("line", 0) or 0)))
        except (TypeError, ValueError):
            continue
    return keys


def _detect_stuck(prev: "IterationStep", curr: "IterationStep") -> tuple[Optional[str], str]:
    """Tier-1 halt detectors comparing the current iteration to the previous.

    The pivot is whether in-scope work is *advancing*. "In-scope stalled" means
    the worker produced no in-scope pointers this iteration, or the identical
    (file, line) set as last iteration — i.e. it is not moving the cited lines.

    - out_of_scope_blocker: an unowned file persists as a blocker across two
      iterations AND in-scope work is stalled. This fires even under "emit both"
      (in-scope pointers present alongside the out-of-scope finding) — the worker
      gets to keep going only while it is genuinely changing in-scope code; once
      that stalls with the unowned blocker still standing, spinning is pointless.
      Preferred over no_progress because it names an actionable owner.
    - no_progress: in-scope pointers are stalled with nothing out-of-scope to
      explain it — the worker keeps being handed the same fixable pointer and
      not moving it.

    When in-scope work IS advancing (different pointers each iteration), neither
    fires — the loop keeps going and stops at max_iterations if it never
    converges, with the out-of-scope finding surfaced in the recommendation.

    Returns (halt_reason | None, human-readable note).
    """
    curr_keys = _issue_keys(curr.code_issues)
    prev_keys = _issue_keys(prev.code_issues)
    in_scope_stalled = (not curr_keys) or (curr_keys == prev_keys)

    curr_oos = {str(f.get("file", "") or "") for f in (curr.out_of_scope_findings or [])}
    prev_oos = {str(f.get("file", "") or "") for f in (prev.out_of_scope_findings or [])}
    shared_oos = sorted(f for f in (curr_oos & prev_oos) if f)

    if shared_oos and in_scope_stalled:
        blocker = shared_oos[0]
        owner = next(
            (
                str(f.get("suggested_owner", "") or "")
                for f in (curr.out_of_scope_findings or [])
                if str(f.get("file", "") or "") == blocker
            ),
            "unknown",
        )
        return (
            "out_of_scope_blocker",
            f"out_of_scope_blocker: {blocker} is outside worker authority "
            f"(owner: {owner}); persisted across iterations "
            f"{prev.iteration_index} and {curr.iteration_index} with no in-scope progress",
        )

    if curr_keys and curr_keys == prev_keys:
        pointers = ", ".join(sorted(f"{f}:{ln}" for f, ln in curr_keys))
        return (
            "no_progress",
            f"no_progress: identical pointer(s) [{pointers}] across iterations "
            f"{prev.iteration_index} and {curr.iteration_index}; worker not moving them",
        )
    return (None, "")


def run_iteration_loop(
    initial_state: Dict[str, Any],
    *,
    build_fn: BuildFn,
    semantic_eval_fn: SemanticEvalFn,
    revision_chat_fn: Callable[[str, str], str],
    max_iterations: int = 3,
    halt_check: Optional[Callable[[int], bool]] = None,
    review_revision_callback: Optional[ReviewCallback] = None,
    code_review_fn: Optional[CodeReviewFn] = None,
) -> IterationLoopResult:
    """Drive the build → eval → revise → rebuild loop.

    Args:
      initial_state: project state to seed the first iteration. Will have
                     observed_revisions accumulated across iterations.
      build_fn: takes a state, returns a dict containing the contract.
                The dict must have a "contract" key (or be the contract
                itself with `required_behaviors` set). Should also include
                whatever the caller needs for downstream usage (workdir,
                files, etc.).
      semantic_eval_fn: takes the build output, returns a SemanticEvalResult.
                       Typical implementation: invoke
                       `mercy_semantic_eval.run_semantic_eval(workdir,
                       contract, ...)`.
      revision_chat_fn: LLM chat for revision belief generation.
      max_iterations: hard ceiling. Default 3.
      halt_check: optional. Called with the current iteration index BEFORE
                  each iteration; if it returns True, the loop halts with
                  halted_by_user=True. Allows interactive halt without
                  threading a flag through every callback.
    """
    state = dict(initial_state or {})
    steps: List[IterationStep] = []
    notes: List[str] = []
    converged = False
    halted = False
    halt_reason: Optional[str] = None
    final_eval = None

    for iteration_index in range(max_iterations):
        if halt_check is not None:
            try:
                if halt_check(iteration_index):
                    halted = True
                    notes.append(f"halt_check returned True at iteration {iteration_index}")
                    break
            except Exception as exc:  # noqa: BLE001
                notes.append(f"halt_check raised at iteration {iteration_index}: {exc}")

        try:
            build_output = build_fn(state)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"build_fn raised at iteration {iteration_index}: {type(exc).__name__}: {exc}")
            break

        contract = _extract_contract(build_output)
        contract_summary = _summarize_contract(contract)

        try:
            eval_result = semantic_eval_fn(build_output)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"semantic_eval_fn raised at iteration {iteration_index}: {type(exc).__name__}: {exc}")
            break

        final_eval = eval_result
        overall_pass = bool(getattr(eval_result, "overall_pass", False))

        step = IterationStep(
            iteration_index=iteration_index,
            contract_summary=contract_summary,
            semantic_eval_result=eval_result,
            overall_pass=overall_pass,
        )

        if overall_pass:
            steps.append(step)
            converged = True
            notes.append(f"converged at iteration {iteration_index}: all behaviors verified")
            break

        # Proposer abstention (Tier 2): semantic eval couldn't even build a
        # faithful input fixture because the input contract is under-specified.
        # No amount of code-review or revision fixes that — halt and route the
        # clarification to the user/proposer instead of spinning.
        clarification = getattr(eval_result, "needs_clarification", None)
        if clarification:
            steps.append(step)
            halt_reason = "input_under_specified"
            notes.append(
                f"input_under_specified at iteration {iteration_index}: "
                f"proposer abstained — {clarification}"
            )
            break

        # Deterministic fixture guardrail: if a probe's setup script crashed
        # (setup_error), the eval's own input fixture — authored by the probe
        # proposer, not the worker — does not run. The worker cannot fix it, so
        # route it straight to an out-of-scope blocker WITHOUT relying on the
        # auditor's (framing-sensitive) LLM judgment. Definitive signal → halt now.
        setup_failures = _detect_setup_errors(eval_result)
        if setup_failures:
            step.out_of_scope_findings = list(setup_failures)
            steps.append(step)
            halt_reason = "out_of_scope_blocker"
            notes.append(
                f"out_of_scope_blocker at iteration {iteration_index}: eval fixture "
                f"crashed in setup (owner: probe_proposer) — {setup_failures[0]['reason'][:120]}"
            )
            break

        # Code review pass: auditor reads the failing build's source files
        # and emits line-precision pointers. Parent stays code-blind — only
        # the (file, line, reason) tuples cross back here. Pointers flow into
        # the revision generator's context AND into spec.anchored_pointers
        # so the next iteration's build worker sees them in its task prompt.
        #
        # This fires only when overall_pass is False. When the LLM judge is OFF
        # (MERCY_V2_EVAL_JUDGE=off), overall_pass is the DETERMINISTIC structural
        # verdict, so the auditor is invoked only on a REAL failure (crash / missing
        # output) — never to "explain" a judge's false-fail of correct code.
        code_issues: List[Dict[str, Any]] = []
        out_of_scope: List[Dict[str, Any]] = []
        if code_review_fn is not None:
            try:
                code_issues, out_of_scope = _normalize_code_review(
                    code_review_fn(build_output, eval_result)
                )
            except Exception as exc:  # noqa: BLE001
                notes.append(
                    f"code_review_fn raised at iteration {iteration_index}: "
                    f"{type(exc).__name__}: {exc}; proceeding without pointers"
                )
                code_issues, out_of_scope = [], []
        step.code_issues = list(code_issues)
        step.out_of_scope_findings = list(out_of_scope)

        # Tier-1 halt detectors: stop spinning on a correct-but-unfixable
        # pointer (out_of_scope_blocker) or on a pointer the worker keeps
        # ignoring (no_progress). Compare to the previous iteration; the
        # current step is recorded in history before we break so the user
        # sees the blocker that triggered the halt.
        if steps:
            stuck_reason, stuck_note = _detect_stuck(steps[-1], step)
            if stuck_reason is not None:
                step.user_action = "auto_accept"
                steps.append(step)
                halt_reason = stuck_reason
                notes.append(stuck_note)
                break

        revision = generate_revision_beliefs(
            eval_result,
            list(contract.get("required_behaviors") or contract.get("required_features") or []),
            chat_fn=revision_chat_fn,
            code_issues=code_issues,
        )
        proposed = list(revision.get("add_beliefs") or [])
        reasoning = str(revision.get("reasoning", "") or "")
        step.proposed_revision_beliefs = list(proposed)
        step.revision_reasoning = reasoning

        if not proposed:
            step.revision_beliefs = []
            step.user_action = "auto_accept"
            steps.append(step)
            notes.append(
                f"iteration {iteration_index} produced no usable revisions; loop stops "
                "to avoid burning cycles on identical retries"
            )
            break

        # User review hook. When no callback is provided, the loop keeps its
        # original behavior: apply the LLM's proposal automatically. When
        # provided, the user decides what (if anything) to apply.
        if review_revision_callback is None:
            step.revision_beliefs = list(proposed)
            step.user_action = "auto_accept"
            applied_revision = revision
        else:
            try:
                review = review_revision_callback(iteration_index, eval_result, list(proposed), reasoning)
            except Exception as exc:  # noqa: BLE001
                notes.append(
                    f"review_revision_callback raised at iteration {iteration_index}: "
                    f"{type(exc).__name__}: {exc}; conservatively halting loop"
                )
                steps.append(step)
                break

            if not review.accept:
                step.revision_beliefs = []
                step.user_action = "reject"
                step.user_note = review.note
                steps.append(step)
                notes.append(f"iteration {iteration_index} revision rejected by user; loop halts")
                break

            # Accept path. modified_beliefs (if set) overrides proposed;
            # additional_beliefs always appends.
            base = list(review.modified_beliefs) if review.modified_beliefs is not None else list(proposed)
            applied = base + list(review.additional_beliefs or [])
            step.revision_beliefs = applied
            step.user_action = (
                "modify" if (review.modified_beliefs is not None or review.additional_beliefs) else "accept"
            )
            step.user_note = review.note
            applied_revision = {
                "add_beliefs": applied,
                "reasoning": reasoning + ((" | user: " + review.note) if review.note else ""),
            }

        steps.append(step)

        if not step.revision_beliefs:
            notes.append(
                f"iteration {iteration_index} ended with empty applied revisions; loop stops"
            )
            break

        state = apply_revision_to_state(state, applied_revision, code_issues=code_issues)

    return IterationLoopResult(
        converged=converged,
        halted_by_user=halted,
        iterations_used=len(steps),
        max_iterations=max_iterations,
        steps=steps,
        final_state=state,
        final_eval=final_eval,
        notes=notes,
        halt_reason=halt_reason,
    )


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS (private)
# ─────────────────────────────────────────────────────────────────────────────


def _extract_contract(build_output: Dict[str, Any]) -> Dict[str, Any]:
    """Caller's build_fn may return either {contract: ...} or the contract
    itself. Be tolerant about both shapes."""
    if not isinstance(build_output, dict):
        return {}
    if "contract" in build_output and isinstance(build_output["contract"], dict):
        return build_output["contract"]
    return build_output


def _summarize_contract(contract: Dict[str, Any]) -> Dict[str, Any]:
    """Keep contract_summary small — full contracts can be huge and we don't
    need to store them per-iteration."""
    return {
        "task_class": str(contract.get("task_class", "") or ""),
        "entrypoint": str(contract.get("entrypoint", "") or ""),
        "deliverables": list(contract.get("deliverables") or contract.get("required_artifacts") or []),
        "required_behaviors_count": len(list(
            contract.get("required_behaviors") or contract.get("required_features") or []
        )),
        "allowed_libs": list(contract.get("allowed_libs") or []),
    }


# ─────────────────────────────────────────────────────────────────────────────
# BATCH LOOP — wrap N iterations, report to user, ask continue/halt
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class BatchReport:
    """The report surfaced to the user between iteration batches.

    `history` is a human-readable per-iteration summary (what changed,
    which CodeIssues were addressed, what's still failing). `recommendation`
    is a concrete next-step proposal synthesized from the latest CodeIssues
    plus the iteration history.

    The recommendation is ADVISORY: pressing continue is not the same as
    authoring the recommendation. The next batch's iterations regenerate
    revisions from CodeIssues via the existing path — the recommendation
    is context for the user's continue/halt decision, not state for the
    next batch.
    """

    batch_index: int
    batch_size: int
    iterations: IterationLoopResult
    history: str
    recommendation: str
    converged: bool


# Callback the batch loop uses to surface a report and ask continue/halt.
# Returns "continue" or "halt"; anything else is treated as halt.
BatchReviewCallback = Callable[[int, BatchReport], str]


def _render_batch_history(result: IterationLoopResult) -> str:
    """Human-readable per-iteration summary for the batch report.

    Captures: what behaviors were verified/failed, which CodeIssues the
    auditor pointed at, and what the revisor proposed. Keeps it tight so
    the user can read it in one sitting between batches.
    """
    if not result.steps:
        return "(no iterations ran in this batch)"
    lines: List[str] = []
    for step in result.steps:
        eval_result = step.semantic_eval_result
        verified = len(list(getattr(eval_result, "behaviors_verified", []) or []))
        failed = len(list(getattr(eval_result, "behaviors_failed", []) or []))
        lines.append(f"• iter {step.iteration_index}: {verified} verified / {failed} failed; overall_pass={step.overall_pass}")
        for ci in step.code_issues or []:
            file_path = str(ci.get("file", "") or "")
            line_num = ci.get("line", "?")
            span_end = ci.get("span_end")
            span_part = f"-{span_end}" if isinstance(span_end, int) and span_end and span_end > int(line_num or 0) else ""
            reason = str(ci.get("reason", "") or "")
            lines.append(f"    auditor pointer: {file_path}:{line_num}{span_part} — {reason[:160]}")
        for oos in step.out_of_scope_findings or []:
            file_path = str(oos.get("file", "") or "")
            line_num = oos.get("line", "?")
            owner = str(oos.get("suggested_owner", "") or "?")
            reason = str(oos.get("reason", "") or "")
            lines.append(
                f"    OUT-OF-SCOPE blocker: {file_path}:{line_num} (owner: {owner}) — {reason[:160]}"
            )
        for entry in step.revision_beliefs or []:
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                lines.append(f"    revision applied: {entry[0]} = {str(entry[1])[:160]}")
        if step.user_action and step.user_action not in ("auto_accept",):
            lines.append(f"    user action: {step.user_action} (note: {step.user_note[:120]})")
    if result.notes:
        lines.append("notes:")
        for note in result.notes:
            lines.append(f"  - {note[:200]}")
    return "\n".join(lines)


_RECOMMENDATION_SYSTEM = """You synthesize a concrete next-step recommendation for a software project that has \
just completed a batch of iterations without converging.

You receive:
  - the per-iteration history (what was attempted, which CodeIssues the auditor flagged, what changes landed)
  - the latest iteration's CodeIssues (the most recent failure surface)
  - the latest iteration's OUT-OF-SCOPE findings (correct diagnoses at files the
    build worker CANNOT edit — e.g. the eval fixture authored by the probe proposer)
  - the latest semantic eval verdict (what behaviors still fail and why)

Your job: write a SHORT, CONCRETE recommendation for what to try next.

Rules:
  - 2-4 sentences. No more. The user will read this between batches.
  - Reference the specific failure mode by name (file:line or behavior name).
  - Recommend ONE concrete change, not a list of options. If the path is ambiguous, name the highest-leverage option.
  - If OUT-OF-SCOPE findings are present, the real blocker is NOT in the worker's code.
    Do NOT recommend a code edit to fix it. Name the out-of-scope file and its
    suggested_owner, and recommend the owner's action (for owner=probe_proposer:
    "regenerate the probe / fix the eval fixture"; for owner=user_manual_fix:
    "edit <file> manually before the next batch"). The worker cannot touch it.
  - If `proposer_needs_clarification` is present, the probe proposer ABSTAINED because
    the input contract is under-specified. Do NOT recommend a code edit. Recommend
    clarifying the named input detail (format / columns / dtypes) so a faithful input
    fixture can be built.
  - Be honest about uncertainty. If the failure mode keeps mutating (different blocker each batch), say so.
  - Do not promise it will converge. Recommend the next move, that's all.

Output ONLY one JSON object:

{"recommendation": "<2-4 sentences>"}
"""


def synthesize_recommendation(
    result: IterationLoopResult,
    *,
    chat_fn: Optional[Callable[[str, str], str]],
) -> str:
    """LLM-synthesized next-step recommendation for the batch report.

    Falls back to a deterministic recommendation derived from the latest
    CodeIssues when chat_fn is unavailable or returns garbage. Never
    returns empty — the user always gets *something* to read.
    """
    last_step = result.steps[-1] if result.steps else None
    last_issues = last_step.code_issues if last_step else []
    last_out_of_scope = last_step.out_of_scope_findings if last_step else []
    last_eval = last_step.semantic_eval_result if last_step else None
    behaviors_failed = list(getattr(last_eval, "behaviors_failed", []) or [])
    clarification = getattr(last_eval, "needs_clarification", None)

    def _fallback() -> str:
        if clarification:
            return (
                "The probe proposer abstained because the input contract is "
                f"under-specified: {str(clarification)[:200]}. No code edit fixes this. "
                "Recommended next move: clarify the input contract (format / columns / "
                "dtypes) so a faithful input fixture can be built, then re-run."
            )
        if last_out_of_scope:
            primary = last_out_of_scope[0]
            owner = str(primary.get("suggested_owner", "") or "unknown")
            action = (
                "regenerate the probe / fix the eval fixture"
                if owner == "probe_proposer"
                else f"edit {primary.get('file')} manually before the next batch"
            )
            return (
                f"The blocker is at {primary.get('file')}:{primary.get('line')} — "
                f"{str(primary.get('reason', ''))[:200]}. This file is OUTSIDE the build "
                f"worker's authority (owner: {owner}), so no code edit will fix it. "
                f"Recommended next move: {action}."
            )
        if last_issues:
            primary = last_issues[0]
            return (
                f"The most recent blocker is at {primary.get('file')}:{primary.get('line')} — "
                f"{primary.get('reason', '')[:200]}. Recommended next move: re-run the loop "
                "with the existing pointer; the revision generator already has it. If the "
                "issue keeps recurring across batches, consider a manual edit."
            )
        if behaviors_failed:
            return (
                f"No specific code pointer was identified. {len(behaviors_failed)} behaviors "
                "still fail semantic eval. Recommended next move: inspect the failing "
                "probe traces directly to diagnose whether the failure is in code or in the "
                "eval probe itself."
            )
        return (
            "No actionable failure mode was extracted from this batch. Consider stopping "
            "and inspecting the workdir manually."
        )

    if chat_fn is None:
        return _fallback()

    payload = {
        "history_summary": _render_batch_history(result)[:4000],
        "latest_code_issues": list(last_issues),
        "latest_out_of_scope_findings": list(last_out_of_scope),
        "proposer_needs_clarification": clarification,
        "halt_reason": result.halt_reason,
        "behaviors_failed": behaviors_failed,
    }
    try:
        raw = chat_fn(_RECOMMENDATION_SYSTEM, json.dumps(payload, indent=2))
    except Exception:  # noqa: BLE001
        return _fallback()
    raw = str(raw or "").strip()
    if raw.startswith("```"):
        raw = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("```")).strip()
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return _fallback()
    rec = str((parsed or {}).get("recommendation", "") or "").strip()
    return rec if rec else _fallback()


def _default_batch_review(batch_index: int, report: BatchReport) -> str:
    """Headless default: auto-continue. Validation scripts override with a
    printing/interactive callback."""
    return "continue"


def run_iteration_loop_with_batches(
    initial_state: Dict[str, Any],
    *,
    build_fn: BuildFn,
    semantic_eval_fn: SemanticEvalFn,
    revision_chat_fn: Callable[[str, str], str],
    batch_size: int = 3,
    max_batches: int = 5,
    halt_check: Optional[Callable[[int], bool]] = None,
    review_revision_callback: Optional[ReviewCallback] = None,
    code_review_fn: Optional[CodeReviewFn] = None,
    batch_review_callback: Optional[BatchReviewCallback] = None,
    recommendation_chat_fn: Optional[Callable[[str, str], str]] = None,
) -> List[BatchReport]:
    """Run iteration batches with user-in-the-loop convergence judgement.

    Each batch runs `batch_size` iterations via `run_iteration_loop`. If the
    inner loop converges, we stop. Otherwise, we synthesize a `BatchReport`
    (per-iteration history + concrete next-step recommendation) and hand
    it to `batch_review_callback`. The user decides continue or halt.

    State carries forward between batches: the next batch starts from the
    final state of the prior one, so `anchored_pointers` and
    `observed_revisions` accumulate naturally.

    Hard ceiling: `max_batches`. At 5 × 3-iter that's 15 total iterations,
    which is well above what any realistic scenario should need. The
    recommendation explicitly tells the user when the loop is making
    no progress so they can halt sooner.

    Returns the list of BatchReport — one per batch run (whether continue
    or halt). The last report's `converged` flag tells whether convergence
    was reached.
    """
    callback = batch_review_callback or _default_batch_review
    state = dict(initial_state or {})
    reports: List[BatchReport] = []

    for batch_index in range(max_batches):
        inner_result = run_iteration_loop(
            state,
            build_fn=build_fn,
            semantic_eval_fn=semantic_eval_fn,
            revision_chat_fn=revision_chat_fn,
            max_iterations=batch_size,
            halt_check=halt_check,
            review_revision_callback=review_revision_callback,
            code_review_fn=code_review_fn,
        )

        # Roll state forward for the next batch (in case there is one).
        state = inner_result.final_state

        history = _render_batch_history(inner_result)
        recommendation = (
            "(converged — no next-step recommendation needed)"
            if inner_result.converged
            else synthesize_recommendation(inner_result, chat_fn=recommendation_chat_fn)
        )

        report = BatchReport(
            batch_index=batch_index,
            batch_size=batch_size,
            iterations=inner_result,
            history=history,
            recommendation=recommendation,
            converged=inner_result.converged,
        )
        reports.append(report)

        if inner_result.converged:
            break
        if inner_result.halted_by_user:
            break
        # If we've already used the last batch slot, don't ask the user to
        # continue — there's no batch left to run. The report is still in
        # `reports` so the caller can render it post-hoc.
        if batch_index >= max_batches - 1:
            break

        decision = callback(batch_index, report)
        if str(decision or "").strip().lower() != "continue":
            break

    return reports


__all__ = [
    "BatchReport",
    "BatchReviewCallback",
    "BuildFn",
    "IterationLoopResult",
    "IterationStep",
    "ReviewCallback",
    "RevisionReview",
    "SemanticEvalFn",
    "apply_revision_to_state",
    "generate_revision_beliefs",
    "run_iteration_loop",
    "run_iteration_loop_with_batches",
    "synthesize_recommendation",
]
