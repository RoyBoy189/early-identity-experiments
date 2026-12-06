# Parallel sub-Mercy deployment — design sketch

Companion to `mercy_phase_narration.PortfolioSignal` /
`propose_portfolio_with_llm` / `PhaseReport.proposed_portfolio`.

The narration layer can now *detect* when Mercy should propose parallel
investigations and *generate* a portfolio of 2–4 sub-investigations. What
it can't do yet is actually **deploy them**. This doc lays out what's
missing, what's already there, and the smallest concrete next step.

---

## 1. The misperception we corrected

The current Stage 4 architecture has been described (including by me) as
"sequential" because `_run_wave` collects workers in a `for` loop. That's
inaccurate at the OS level. Looking at the code:

- `_launch_worker` calls `subprocess.Popen(...)` — a **non-blocking** spawn.
  The subprocess starts immediately and runs concurrently.
- `_spawn_wave` calls `_launch_worker` in a tight loop, so multiple
  subprocesses are launched within milliseconds.
- `_run_wave` then calls `_collect_worker(active)` for each, which calls
  `process.communicate(timeout=...)`. That blocks **per worker**, but the
  workers were already running concurrently from the launch loop. Total
  wall time is dominated by the longest worker, not the sum.

So **worker-level parallelism already works**. The actual gap for parallel
portfolio investigations is one level up: spawning whole **sub-Mercy
projects** (each with their own research → contract → build), not just
in-project code-writing workers.

---

## 2. What a sub-Mercy investigation needs

Each entry in `PhaseReport.proposed_portfolio` is a `ProposedSubInvestigation`
with `title`, `rationale`, `estimated_scope`, `relates_to_others`. To
*deploy* one, the runtime needs:

| Need | Where it comes from today |
|---|---|
| A goal text | `ProposedSubInvestigation.title + rationale` (formattable) |
| A workdir | New temp dir per sub-investigation |
| A project session | New `ProjectSessionStore` entry per sub |
| A way to fire the orchestration | `mercy_server._stage4_plan_preview_response` |
| A way to collect results | The final response dict + the workdir's files |
| A way to merge findings back | **MISSING** — the integration step |

The first five exist. The sixth is the architecture gap.

---

## 3. The integration step (the actual new work)

When a sub-Mercy completes, its findings need to flow back into the parent
project's belief store as `OBSERVED`-source beliefs. That's the cross-
pollination piece — what makes the portfolio useful instead of just
producing four disconnected sub-projects.

The lattice already supports this directly:

```python
# Pseudocode for the integration step.
parent_store = BeliefStore.from_dict(parent_contract["belief_store"])
for sub_result in completed_sub_investigations:
    sub_findings = extract_findings_from_subresult(sub_result)
    for finding in sub_findings:
        parent_store.add(Belief(
            subject=finding.subject,
            predicate=finding.predicate,
            object=finding.object,
            source=BeliefSource.OBSERVED,  # higher than RESEARCH_BRIEF and INFERRED
            confidence=finding.confidence,
            type=finding.type,
            evidence_url=f"sub_investigation:{sub_result.title}",
        ))
```

The lattice's source dominance does the rest:
`OBSERVED` (90) > `RESEARCH_BRIEF` (50) > `INFERRED` (30), so a sub-
investigation's finding overrides anything the parent's main research
or its LLM defaults thought.

**What's missing is `extract_findings_from_subresult` — a function that
walks the sub-investigation's output and emits parent-relevant beliefs.**
This is itself a small LLM task: read the sub-project's deliverable
and write down "things we now know we didn't before."

---

## 4. Concrete deployment shape (the smallest version)

```python
# mercy_portfolio_runner.py — sketch only

def run_portfolio(
    parent_goal: str,
    parent_state: dict,
    proposed: list[ProposedSubInvestigation],
    *,
    max_parallel: int = 3,
    timeout_per_sub_sec: int = 300,
) -> dict:
    """Run all proposed sub-investigations in parallel, return their outputs.

    Returns a dict keyed by sub-investigation title with the final preview
    response from each. Caller (next phase of parent) is responsible for
    extracting findings and seeding them into the parent's belief store.

    Concurrency is bounded by max_parallel. Each sub-investigation runs in
    its own subprocess via the same machinery Stage 4 already uses for
    workers — no new concurrency primitive needed.
    """
    # 1. For each proposed sub, build a Stage4Case-like payload:
    #    - goal: f"{sub.title}\n\nRATIONALE: {sub.rationale}\n\nMAIN PROJECT CONTEXT: {parent_goal}"
    #    - workdir: tempfile.mkdtemp(...)
    #    - project_session_id: PROJECT_SESSIONS.create_session(...)
    #
    # 2. Use concurrent.futures.ProcessPoolExecutor(max_workers=max_parallel)
    #    to submit `_run_sub_investigation(payload)` for each.
    #
    # 3. Collect results with .result(timeout=timeout_per_sub_sec). Failures
    #    don't kill the others — each gets a status-quo result dict with
    #    an error field.
    #
    # 4. Return {sub.title: result_dict}.
    ...


def _run_sub_investigation(payload: dict) -> dict:
    """Worker for one sub-investigation. Runs in its own subprocess via the
    executor. Drives a mini-Mercy through research -> clarification ->
    contract -> build. Returns the final preview response.

    Sub-investigations have a depth limit baked in: they MAY NOT propose
    their own portfolio. The PortfolioSignal still computes — but the runner
    forces signal.should_propose=False for sub-Mercies to prevent infinite
    recursion. The user only sees a portfolio proposal at the top level.
    """
    ...
```

Total new code: roughly 150-200 lines including process management,
timeouts, error handling, and the depth-limit guard.

---

## 5. Cross-pollination: when one finding dissolves another's uncertainty

The user's framing — "I researched Silence, user coupling, GGA v5, and
Mercy v2 in parallel because they informed each other" — implies sub-
investigations shouldn't run in pure isolation. A finding from one might
resolve an uncertainty in another mid-flight.

Two ways to handle this:

**A. Shared belief store with locking.** All sub-investigations read+write
the parent's belief store, with a lock around modifications. Cheap to wire
but introduces a synchronization point that defeats the parallelism for
write-heavy investigations.

**B. Batched cross-pollination at boundaries.** Sub-investigations run
isolated. After each one completes, its findings are merged into a
**shared post-portfolio belief store**. Sub-investigations that are still
running don't see in-flight findings, but the next phase (parent's
post-portfolio narration) does. Simpler, no locks, slower convergence.

**Recommendation: start with (B).** The user's own example was actually
asynchronous cross-pollination — Silence findings informed Mercy v2 weeks
later, not minutes later. The batched version captures that without the
complexity of (A). Add (A) only if real use shows the parallelism is
producing redundant work.

---

## 6. What goes in the next phase report

After the portfolio runs, the parent enters a new phase:
`PHASE_POST_PORTFOLIO`. Its narration uses the same `PhaseReport` shape
as `narrate_post_research`, but with an added bucket:

```
RESOLVED (sub-investigation findings that closed earlier uncertainty):
  • depends_on: transformers
    [from: 'verify transformers AutoModel API surface' sub-investigation]
    [evidence: import + inspect.signature returned 'model_path, *, ...']
  • behaves_as: classify refusal via fixed-lexicon match
    [from: 'build refusal-pattern lexicon' sub-investigation]
    [evidence: 47 patterns + 12 test cases passed]
```

`RESOLVED` is `CONFIDENT` for a sub-investigation finding. The provenance
label is the sub-investigation that produced it. This is the surface that
makes the parent's CONFIDENT bucket finally populate — and it's the signal
that "we've learned enough, let's now attempt the main project."

---

## 7. Stopping condition (when does the portfolio end)

Three exits, in priority order:

1. **User exit.** At any point, user says "enough, attempt the main project
   now." Mercy returns from the portfolio loop with whatever findings have
   converged so far.

2. **Convergence exit.** Compute `portfolio_signal_from_report` on the
   parent's post-portfolio report. If `should_propose=False`, the gaps
   that triggered the portfolio have been filled. Proceed to contract
   freeze on the main project.

3. **Depth/budget exit.** Maximum 1 portfolio cycle by default (you can
   layer more, but each adds cost). If `should_propose` is still true after
   the first cycle, surface that explicitly: "Mercy still thinks parallel
   investigation is warranted. Specifically: [reasons]. Do you want to
   propose another portfolio, or override and continue anyway?"

Same shape as our current shepherding — user can interrupt at any cycle
boundary, see the state, redirect or proceed.

---

## 8. Why this is the right next move

The deployment piece is small (~200 lines). The architectural
substrate already exists:

- Parallel processes: `subprocess.Popen` from the existing orchestrator
- Belief integration: the lattice's source dominance
- Per-sub-Mercy intake: `_stage4_plan_preview_response` already takes
  goal + workdir + project_session_id and drives the full loop
- Narration of results: `narrate_post_research` extended with a
  `RESOLVED` bucket

What we'd add is the orchestration loop (run + collect + integrate) plus
the depth-limit guard and the convergence check. That's it.

The harder remaining work is **the `extract_findings_from_subresult`
function** — how do we read a built sub-project and decide what beliefs
it taught us? That's another LLM call with its own prompt structure,
similar to `propose_portfolio_with_llm` but reading code/files instead of
narration buckets.

---

## 9. Open questions worth flagging before building

- **Sub-investigation goals.** When the LLM proposes "verify transformers
  AutoModel API surface," is that a research wave + tiny probe script, or
  a full Stage 4 build with its own contract? Probably the former for
  most sub-investigations, but we'd want a clear signal in the proposal
  ("scope: small probe" vs "scope: small CLI"). Currently `estimated_scope`
  is free text — we may need to formalize it.

- **Per-sub-investigation budget caps.** A runaway sub-Mercy could consume
  all the cycles. Probably need: max LLM calls per sub, max wall time,
  max output bytes. These tie into the `timeout_per_sub_sec` parameter
  above.

- **User visibility during the portfolio run.** Each sub-Mercy will fire
  its own clarification gates (provenance gate from Finding #1 still
  applies recursively). Do we let each sub interrupt for clarification,
  or do we auto-supply parent preferences? Probably auto-supply for sub-
  investigations because the user has already been asked at the parent
  level — re-asking would be annoying.

- **Failure handling.** If 2 of 4 sub-investigations error out, do we
  still attempt the main project with the 2 successful findings, or do
  we surface the failure to the user? Probably the latter — partial
  portfolio results that you didn't see fail can silently corrupt the
  next phase.

---

## 10. TL;DR

The parallelism is already there at the OS level. What's missing is the
**sub-Mercy spawner** (one new module, ~200 LOC) and the **belief
integration step** (a function that reads sub-project outputs and emits
parent beliefs at `OBSERVED` source). Stopping conditions, depth limit,
and the next phase's narration with a `RESOLVED` bucket complete the
loop. Everything composes onto the lattice + project session machinery
that's already there.
