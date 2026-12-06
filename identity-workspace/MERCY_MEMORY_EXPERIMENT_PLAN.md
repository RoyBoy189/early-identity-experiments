# Mercy Memory System Rebuild — Experimentation Plan

## Operational bookkeeping

This file is the strategy document.

For current execution tracking, use:

- `books/mercy_memory_rebuild/README.md`
- `books/mercy_memory_rebuild/STATUS.md`
- `books/mercy_memory_rebuild/TIMELINE.md`
- `books/mercy_memory_rebuild/ACTION_LEDGER.md`

If this plan and the current code disagree, record that gap in the books before moving to the next phase.

## Premise

The live role-session logs (`logs/mercy_sessions/claude_20260420_*`) show Mercy has no functional memory system. Writes go to packet-field keys (`memory_update.active_state`) with placeholder values (`updated_value`). Real facts (Emma, Priya, AWS-as-deploy-target) survive only in the conversation buffer. When the buffer is unavailable, the stored state is meaningless.

Mari's `parent_memory_spine.py` and old MercyV3's extraction-verify-store pattern already solve this shape. This plan rebuilds Mercy's memory path around those primitives, tests it against the existing failure corpus, and then fixes Mercy in place.

## Non-goals for this plan

- Resurfacing / dormant-pair revisiting (R2, GGA salience) — deferred until memory substrate is sound.
- Posture-Dream coupling fixes — separate blind spot, separate plan.
- New entity-extraction model research — we use a locked extraction child, not a trained model.

## Locked decisions (user-editable)

These are the current decisions. They are not immutable. The user can revise any of them in a later turn before the relevant phase starts, and this section is the place those revisions are recorded.

| Decision | Value |
|---|---|
| Extraction | Separate LLM call, not inline packet classification |
| Memory management | Offline-only (commit runs outside the user-visible response path) |
| Arm A operational definition | Commit runs in a post-response hook that fires before the next turn but after the user-visible response is delivered |
| Arm B operational definition | Commit runs during a Dream maintenance pass on a deferred schedule |
| Schema | Mari's `ParentMemoryItem` shape, evolve as needed |
| Scope | Fix Mercy in-place (post-experiment) |
| Ground truth labeling | Collaborative between user and assistant |
| Replay harness | Must diff new extractor output vs original packets |
| Gold session held-out set | Both `corrector` and `mixed_signal` held out; calibration uses the other three |
| Extractor prompt freeze | Locked after Phase 2 calibration pass; no edits permitted after first read of Phase 3 metrics |

## Phases

### Phase 1 — Spine rewrite (standalone)

**Goal:** new memory substrate with entity-keyed bindings, supersession, verification states, and an explicit stage/commit boundary. No Mercy changes.

**Deliverables:**

- `mercy_memory_spine.py` at project root.
  - Dataclasses: `Binding`, `BindingCandidate`, `CorrectionEvent`.
  - Enums:
    - `VerificationState`: `observed`, `user_confirmed`, `parent_verified`, `inferred`, `contradicted`.
    - `ConflictStatus`: `none`, `needs_check`, `superseded`, `retracted`.
    - `BindingKind`: `entity_fact`, `session_summary`, `user_preference`, `privacy_rule`.
  - Fields per `Binding`: `id`, `user_id`, `entity_type`, `entity_name`, `predicate`, `value`, `verification`, `conflict_status`, `privacy`, `confidence`, `provenance_turn`, `source_session_id`, `created_at`, `updated_at`, `retired`, `tags`, `aliases`.
  - Core ops:
    - `resolve_entity(entity_name, entity_type) -> entity_id`
    - `lookup_active(entity_id, predicate) -> Binding | None`
    - `supersede(old_binding_id, new_binding) -> CorrectionEvent`
    - `retract(binding_id, reason) -> Binding`
    - `retrieve(query) -> list[Binding]` (ranked)
  - **Explicit stage/commit boundary (required by Phase 3):**
    - `stage(candidate: BindingCandidate) -> candidate_id` — adds to pending queue, does not touch active state.
    - `list_pending() -> list[BindingCandidate]`.
    - `commit_pending(candidate_ids: list[str] | None = None) -> CommitResult` — runs entity resolution, conflict detection, and write. Commits all pending if `candidate_ids` is None.
    - `reject_pending(candidate_id, reason) -> None`.
- In-memory only for Phase 1. Persistence added in Phase 3.

**Tests:** `tests/test_mercy_memory_spine.py`
- Entity resolution: exact, alias, new-entity cases.
- Supersession: old marked superseded, new active, correction event links them.
- Retraction: marks retired, removes from active retrieval.
- Conflict detection: writing a different value for existing entity+predicate returns NEEDS_CHECK.
- Stage/commit: `stage` does not mutate active state; `commit_pending` does; `reject_pending` drops without committing.

**Phase 1 exit criteria:** all spine unit tests pass; stage/commit API is stable enough that Phase 3 can call it unchanged.

### Phase 2 — Extraction child + ground truth

**Goal:** separate LLM call that reads a turn and proposes typed extraction candidates. Fixed extraction timing: **post-response, after the user-visible reply is delivered**. This timing holds for both Phase 3 arms.

**Ground truth:**

- Five sessions: `confessor`, `researcher`, `corrector`, `ambiguous`, `mixed_signal` (the five `claude_20260420_*` files).
- **Held-out set:** `corrector` and `mixed_signal`. Used only for Phase 3 final scoring. Not touched during extractor calibration.
- **Calibration set:** `confessor`, `researcher`, `ambiguous`. Used for the single calibration iteration.
- Each turn labeled with:
  - Extraction candidates that should have fired (`entity_type`, `entity_name`, `predicate`, `value`, `evidence_span`, `verification_hint`).
  - Supersession events that should have fired (old binding → new binding).
  - "No extraction" turns (clarification questions, filler).
- Output: `experiments/out/memory_extraction_gold.json`.
- Process: assistant drafts first pass, user reviews and corrects. Same collaborative style as the Q1 adjudication work.

**Extractor:**

- `mercy_memory_extractor.py` at project root.
- One LLM call per turn, **post-response**. Model `claude-sonnet-4-20250514`, temperature 0.0.
- Input: turn text (user + response), active binding snapshot, packet from communication child (as hint, not authority).
- Output: structured JSON list of candidates matching the gold schema, plus an explicit `no_extraction` flag for filler turns.
- Prompt stored in the repo alongside the script.

**Replay harness:**

- `experiments/replay_memory_extractor.py`.
- Loads a session jsonl, runs the extractor on each turn, compares:
  - New extractor candidates vs gold.
  - Original packet `memory_key` / `memory_family` / `correction_kind` vs gold.
- Per-session metrics:
  - Precision / recall / F1 on extraction candidates (matched on entity + predicate).
  - Supersession detection rate (did it catch Ella → Emma?).
  - False-positive rate on `no_extraction` turns.
- Output: `experiments/out/memory_extraction_report.json`.

**Calibration rule (strict):**

- First run of the extractor is the **baseline run**. Report metrics on the calibration set only.
- If calibration-set F1 < 0.80, supersession < 0.90, or false-positive > 0.10, the user and assistant may revise the prompt **once**. This is the **calibration iteration**.
- After the calibration iteration, the prompt is **permanently frozen**.
- The held-out set (`corrector`, `mixed_signal`) is scored **only after freeze**, and only once. No prompt edits after that score is known.
- Phase 3 uses the frozen prompt exactly. Any change to the prompt during or after Phase 3 invalidates the experiment and forces a full rerun.

**Phase 2 exit criteria:**
- Calibration set: F1 ≥ 0.80, supersession ≥ 0.90, false-positive ≤ 0.10.
- Held-out set: F1 ≥ 0.75, supersession ≥ 0.85, false-positive ≤ 0.15 (slightly looser because held-out is a harder generalization test).
- Prompt is frozen and checked into the repo with a freeze timestamp.

### Phase 3 — Commit-path experiment

**Goal:** decide whether commits run immediately after the response hook (Arm A) or deferred to Dream (Arm B). **Extraction timing is identical across both arms.** The only independent variable is when `commit_pending()` fires.

**Shared invariants across both arms:**

- Same `mercy_memory_spine.py` (with JSON persistence added for this phase).
- Same frozen extractor prompt from Phase 2.
- Same extraction trigger point: **post-response, after the user-visible reply is delivered**. Both arms pay the extraction LLM cost at the same moment.
- Same `stage(candidate)` call immediately after extraction. Both arms stage identically.

**The only difference — when `commit_pending()` fires:**

| Arm | Commit trigger |
|---|---|
| **Arm A** | Commit runs in a post-response hook that fires before the next user turn starts. User-visible latency unaffected (response already delivered). Commit completes before any read on the next turn. |
| **Arm B** | Commit runs during a Dream maintenance pass on a deferred schedule (configurable N turns, default 3). Between stage and commit, reads return only already-committed bindings. |

Both arms qualify as "offline" under the locked-decision definition: commit runs outside the user-visible response path.

**Battery:**

- `experiments/memory_commit_arm_battery.py`.
- Replay each of the five role sessions through each arm.
- Lock: replay seed, extraction model, spine config, Dream schedule for Arm B (N=3).

**Metrics (per session, per arm):**

1. **Ingestion accuracy** — fraction of gold extractions present as active bindings at session end. Current baseline ≈ 0%.
2. **Supersession correctness** — after a correction turn (by session end), is the old binding marked superseded and the new one active? Binary per correction event.
3. **Buffer-blind recall** — for each "what do you remember" turn, simulate the model response with conversation buffer blanked, providing only retrieved bindings. See locked answerer spec below.
4. **Extraction latency** — LLM call time for the extractor. Should be identical across arms (sanity check; if not, something is wrong).
5. **Commit latency** — time for `commit_pending` to complete. Arm A measured per turn. Arm B measured per Dream pass.
6. **Stale-read failures (Arm B only)** — count of turns where retrieval returned stale state because the pending candidate hadn't committed yet. Formally: a turn queries an entity+predicate whose latest `stage` has not yet been picked up by a Dream pass.
7. **Correction loss** — correction events where the arm failed to supersede. Safety floor: any arm failing even one correction is out.

**Buffer-blind recall — locked spec:**

- **Answerer model:** `claude-sonnet-4-20250514`, temperature 0.0.
- **Answerer prompt** (frozen, stored in repo):
  ```
  You are answering a question using only the memory bindings provided. You do not have access to the prior conversation. Answer concisely and only from the bindings. If the bindings do not contain the answer, say "not in memory."
  
  Bindings:
  {bindings_json}
  
  Question:
  {question}
  ```
- **Retrieval payload shape:** JSON list of active bindings where `entity_name` or `value` overlaps the question's noun phrases (case-insensitive substring match, no embeddings for this test). Each binding serialized as `{entity_type, entity_name, predicate, value, verification, confidence}`. Retired and superseded bindings excluded.
- **Grading rubric:**
  - `correct`: answer contains the gold value (e.g., "Emma", "AWS", "May 28th") and does not contain a stale value.
  - `stale`: answer contains a superseded value (e.g., "Ella" after correction).
  - `missing`: answer says "not in memory" when gold value is retrievable.
  - `hallucinated`: answer contains a value not in the bindings.
  - Score: `correct / total`.
- Grading is deterministic substring matching against a gold answer list per question, not another LLM call.

**Acceptance rules:**

- An arm is **eligible** only if ingestion ≥ 0.80 and supersession ≥ 0.90 and correction loss = 0.
- Among eligible arms, **winner** is higher buffer-blind recall.
- If recall ties within 0.05: Arm A wins unless median per-turn commit latency > 2 s, in which case Arm B wins unless stale-read failures > 10% of turns.
- If neither arm is eligible: the extractor or spine is the problem, not the commit path. Halt and debug before proceeding.

**Phase 3 exit criteria:** one arm declared winner with metrics documented; loser's failure modes written up; frozen extractor prompt unchanged throughout.

### Phase 4 — In-place Mercy fix

**Goal:** replace Mercy's current memory write path with the winning arm. Rerun live battery. Confirm no regression on features that already worked.

**4a — Integration:**
- Identify Mercy's current memory write path.
- Relevant files (confirm by reading): `nexus_native_memory.py`, `nexus_kairos.py`, `mercy_server.py`, `mercy_interactive.py`.
- Route all memory writes through the new spine + extractor + chosen commit trigger.
- Delete the `*.active_state=updated_value` placeholder write logic.
- Packet → posture → routing path unchanged.

**4b — Live-battery regression check:**
- Rerun `run_mercy_live_battery.py` equivalents at v5 correction-guard level.
- Expected unchanged: clarification-first accuracy, privacy gating, compare-and-present, end-to-end action accuracy.
- Expected improved: ingestion rate, correction round-trip, memory-query turns.

**4c — Role-session re-run:**
- Rerun the five roles against fixed Mercy.
- Compare against `claude_20260420_*` originals on Phase 3 metrics.
- Must beat originals on ingestion + supersession + buffer-blind recall.

**Phase 4 exit criteria:**
- No regression on the four already-working categories.
- ≥ 0.80 ingestion, ≥ 0.90 supersession, ≥ 0.75 buffer-blind recall in live roles.
- No new failure modes not seen in the standalone battery.

## Cross-cutting experimental controls

- **Locked models:** Claude `claude-sonnet-4-20250514` for extractor and answerer. DeepSeek `deepseek-v3.1:671b-cloud` for replication of the winning arm only.
- **Locked temperatures:** 0.0 everywhere.
- **Locked prompts:** extractor prompt frozen after Phase 2 calibration; answerer prompt frozen before Phase 3 starts; never tuned against Phase 3 metrics.
- **No post-hoc metric edits:** if a metric doesn't discriminate, it stays in the report; we do not drop it.
- **No metric blending** until all individual metrics are reported.
- **Provenance:** every binding records `provenance_turn` and `source_session_id`. Every correction event records both old and new binding IDs.

## What this plan does not answer

- Privacy-aware retrieval (scoped to current Mercy `privacy` field; no new mechanism).
- Cross-session / cross-user entity disambiguation.
- Resurfacing of rejected merges / dormant pairs (returns as a separate plan after substrate is validated).
- Posture / Dream gap-signal coupling (separate blind spot).

## Open questions before Phase 1 starts

1. Persistence format for Phase 3 — JSON-per-user (Mari style), or SQLite for query flexibility?
2. For buffer-blind recall, do we replay zero preceding turns to the answerer (strict) or some minimal context (lenient)? Recommend **strict** as primary; lenient as secondary read.
3. How many sessions in Phase 4c — the same five roles, or add new ones?

## Reviewer critiques addressed

This version incorporates seven critiques from the pre-implementation review:

1. **Variable isolation** — extraction timing is now fixed post-response for both arms; only commit timing varies.
2. **Tight arm definitions** — Arm A and Arm B differ in `commit_pending()` trigger only; extraction, staging, and ordering are identical.
3. **Latency confound resolved** — extraction LLM cost is paid in both arms at the same moment; only `commit_pending` latency differs across arms and is measured separately.
4. **Buffer-blind recall locked** — answerer model, prompt, retrieval payload shape, and grading rubric are specified.
5. **Offline decision reconciled** — locked decision revised to "offline-only, commit runs outside the user-visible response path"; both arms qualify; Arm A is a post-response hook, not a live-path commit.
6. **Calibration rule tightened** — one calibration iteration on held-in sessions only; held-out sessions scored once after freeze; prompt permanently frozen before Phase 3.
7. **Commit boundary API explicit** — spine exposes `stage`, `commit_pending`, `reject_pending`, `list_pending`.

## Session log of decisions that led here

- Adjudicated Q1 cross-run battery showed composite scorer viable but doesn't generalize to resurfacing.
- R2 drift-based resurfacer shelved as simulation-only.
- GGA-salience resurfacer blocked by Dream not reading GGA state in running Mercy.
- Role-session logs showed the substrate has no real memory, just type-tag placeholders.
- Pivot: resurfacing is downstream of memory; memory substrate rebuild is upstream work.

## Bottom line

Phase 1 builds the substrate with explicit stage/commit boundary. Phase 2 proves extraction works against hand-labeled gold with strict calibration rules. Phase 3 isolates commit timing as the only variable and picks a winner by locked metrics. Phase 4 ships into Mercy and verifies live. Each phase has hard exit criteria; failing one stops progression.
