# Mercy v2

A parent-child runtime where a **parent-owned memory constitution**, a **silence licensing layer**, and a **narrow governor** decide what a disposable child worker may see, say, and commit to memory. The point is to stop the common LLM failure: *hear something fuzzy → guess → answer confidently → silently store the guess.*

This folder is the whole thing in one place. It is self-contained: the only external dependency is `ollama` (for the communication child). Everything else is plain Python.

---

## Read in this order (≈ an evening)

1. **`docs/MERCY_V2_ARCHITECTURE_DESIGN.md`** — what the system is and why. The "System Laws" section (Laws 1–8) is the spine; everything in the code enforces one of them.
2. **`mercy_v2_phase1.py`** — the core. ~400 lines of readable Python: the memory store, the sanity pass, the silence controller, the memory constitution. If you understand this file, you understand 70% of the system. **Start breaking it here** — change a rule, run the tests, watch what fails.
3. **`tests/test_mercy_v2_phase1_registry.py`** — the 11 frozen cases + 3 mutations that pin Phase 1's behavior. Reading the cases next to the code shows you exactly what each rule is for.
4. **`mercy_v2_m4_kairos.py`** then **`m5_gga.py`** then **`m6_dream.py`** — routing, the exposure governor, and dream maintenance. Each is small and builds on Phase 1.
5. **`mercy_v2_m7_commchild.py`** — the only piece that calls a real LLM (turns raw user text into a typed turn). This is where reality enters, and where it failed three times before passing under a reframed test (see the audits).
6. **`mercy_memory_spine.py`** — the durable Mercy-specific memory authority for the canonical bridge path.
7. **`mercy_bridge.py`** — the canonical live backend (M8). Wires the proven core to the VS Code extension's stdio-JSON protocol, persists through the spine, and gates a real executor child on `EXECUTE` only.
8. **`comm_child_corpus.py`** — the machine-readable anchor corpus, deterministic variants, and shadow-promotion tooling for comm-child evidence.
9. **`audit_tools.py`** — deterministic completion audits for the canonical path.
10. **`docs/MERCY_V2_BUILD_ROADMAP.md`** — how it was built milestone by milestone, and what's left.

---

## Folder map

```
mercy_v2/
  README.md                 ← you are here
  mercy_v2_phase1.py         ← CORE: memory store, sanity pass, silence, memory constitution (start here)
  mercy_v2_m4_kairos.py      ← M4: routing (EXECUTE / CLARIFY / HOLD / DEFER), pure fn of (sanity, silence)
  mercy_v2_m5_gga.py         ← M5: narrow governor — carryover exposure narrowing (sensitivity / episodic)
  mercy_v2_m6_dream.py       ← M6: maintenance — quiet inactive NEEDS_CHECK without deleting it
  mercy_v2_m7_commchild.py   ← M7: communication child — raw text → typed turn (the one LLM call)
  mercy_memory_spine.py      ← durable parent memory authority for the bridge path
  mercy_executor_child.py    ← real executor child process; receives only Mercy-scoped state
  mercy_bridge.py            ← canonical live backend (stdio-JSON for the mercy-vscode extension)
  comm_child_corpus.py       ← machine-readable anchor corpus + deterministic variant/shadow tooling
  audit_tools.py             ← deterministic completion audits

  tests/                     ← deterministic harnesses; each replays a frozen registry
  docs/                      ← architecture, contract, roadmap, handoff, taxonomy note
  registries/                ← the frozen eval surfaces (fixtures), gold sets, and the policy file
    drafts/                  ← pre-freeze draft proposals (audit trail of how the gold was authored)
  experiments/out/           ← the experiment trail: preregistrations, results JSON, reports, audits
```

---

## The one-turn pipeline

```
raw user text
  → comm child (M7, Ollama)        → TypedTurn (observed_event_type, sensitivity_tier, grounding_state, ...)
  → parent sanity pass (Phase 1)   → pass | requires_clarification | surface_conflict
  → silence controller (Phase 1)   → ALLOW | VERIFY_EXACT | CLARIFY_SCOPE | HOLD_CONTRADICTION | DEFER_UNKNOWN
  → memory constitution (Phase 1)  → commit_active_new | no_write | create_needs_check_preserve_active | supersede | ...
  → Kairos routing (M4)            → EXECUTE | CLARIFY | HOLD | DEFER
  → narrow governor (M5)           → exposure: narrow (excluded from cross-session carryover) | static
  → [EXECUTE only] executor child  → response + file ops
  → dream maintenance (M6)         → between turns: quiet inactive NEEDS_CHECK (existence preserved)
  → Mercy memory spine             → durable state + bridge/session/shadow audit trail
```

The whole value is in the gates: a contradiction becomes a visible `NEEDS_CHECK` instead of a silent overwrite; an ambiguous turn gets `CLARIFY` instead of a guess; an unsupported request gets `DEFER` instead of a hallucination; a secret headed for a shared surface gets blocked.

---

## How to run the tests

From this folder:

```bash
python tests/test_mercy_v2_phase1_registry.py     # 14/14 — core governance
python tests/test_mercy_v2_m4_kairos.py           # 14/14 — routing invariants
python tests/test_mercy_v2_m5_gga.py              # 9/9   — exposure governor
python tests/test_mercy_v2_m5_gga_v2.py           # 4/4   — taxonomy refactor equivalence
python tests/test_mercy_v2_m6_dream.py            # 12/12 — dream maintenance
python tests/test_mercy_v2_m8_shadow_parity.py    # 14/14 — bridge wraps core unchanged
python tests/test_mercy_memory_spine.py           # 5/5   — durable spine + reconciliation rules
python tests/test_bridge_spine_parity.py          # 1/1   — spine-backed bridge preserves frozen outcomes
python tests/test_bridge_contract.py              # 1/1   — stdio protocol coverage, positive + negative
python tests/test_comm_child_corpus.py            # 3/3   — anchor corpus, variants, shadow schema
python tests/test_audit_tools.py                  # 3/3   — completion audit helpers
python tests/test_mercy_v2_m7_commchild.py        # 28/28 — comm child (LIVE LLM, slow ~2min, needs Ollama)
```

All but the last are deterministic and fast. The last makes 28 real Ollama calls.

Live bridge smoke test:
```bash
printf '%s\n' '{"type":"get_status"}' | python mercy_bridge.py
```

---

## Honest status (read this with the architecture, not instead of it)

| Component | Status | What that means |
|---|---|---|
| Phase 1 (sanity/silence/memory) | PASS | logic does what its 14 frozen cases specify |
| M4 routing | PASS | routing is a pure, verified function of (sanity, silence) |
| M5 narrow governor | PASS | exposure-axis only; route/bias NOT established |
| M6 dream maintenance | PASS | quiet-without-delete verified on 6 multi-turn cases |
| M5+ taxonomy cleanup | PASS | unified sensitivity_tier; equivalence-under-refactor verified |
| M7 comm child | PASS (under a reframed admission) | failed v1/v2/v3; passes system-behavior consistency on gemma. See audits. |
| M8 live app | Completion pass | canonical bridge uses a durable Mercy spine, a real executor child seam, and completion audits |

**What is genuinely established:** the code implements the design and enforces the laws on the (small) frozen fixtures, with real documented failures along the way (not declared wins).

**What is NOT established** (see `experiments/out/mercy_v2_m7_audit_v2_*.md`):
- The work was implemented, gold-drafted, tested, and audited largely by one AI. That closed loop is the main credibility risk; it needs an independent reviewer.
- The tests prove the *wiring*, not the *thesis* — "the logic passes its cases" is not "this makes a real coding agent meaningfully more honest." That requires M8 doing real work.
- Everything is still narrow. The executor child is real and gated, but the coding surface is intentionally modest until further live dogfood and independent audit.

The fastest way to make this *yours* rather than a black box: read `mercy_v2_phase1.py`, change a rule, and run `tests/test_mercy_v2_phase1_registry.py` to see exactly what you broke. It's small enough to hold in your head.

---

## The experiment trail (`experiments/out/`)

Every milestone left: a **preregistration** (committed before running), a **results JSON** (the raw run), a **failure-first report**, and where relevant an **audit**. Naming: `mercy_v2_<milestone>_<kind>_<timestamp>.<ext>`. The two audits (`mercy_v2_m7_audit_*.md`) are the most honest documents about what this is and isn't — read them if you want the unvarnished version.
