# MercyAndNars Deep Dive

Date of record: 2026-04-20

## Bottom Line

`MercyAndNars` and `MercyAndNarsv2` are the hinge between old Mercy as a robot-centered preference learner and late old-branch Mercy as a belief, routing, coding-assistant, Claire, and residue workspace.

- `MercyAndNars` is narrow, coherent, and still visibly tied to the old preference-learning core.
- `MercyAndNarsv2` is not one version. It is a moving workspace that accumulates at least five layers:
  1. hybrid V3.2 plus V4 core
  2. LSP, VS Code, TUI, and UX strategy layer
  3. long-term memory and unified Claire layer
  4. residue rename and Claire/Mercy residue integration
  5. a March 31, 2026 compiled residue bundle that narrows the claims back down

The cleanest way to read this branch family is:

- `MercyAndNars` = symbolic bridge
- `MercyAndNarsv2` = hybrid late-Mercy workspace
- `Compiled_Residue_2026-03-31` = self-aware narrowed packaging of one late slice

## Directory Map

| Path | Role |
|---|---|
| `E:\LSE\Mercy\Mercyv3\MercyAndNars` | narrow symbolic bridge from Mercy preference learning into a belief store |
| `E:\LSE\Mercy\Mercyv3\MercyAndNarsv2` | broader hybrid branch with routing, Eyes, UX layers, memory, Claire, and residue |
| `E:\LSE\Mercy\MercyAndNars_v2` | empty dated residue folder, not a real implemented branch |
| `E:\LSE\Mercy\Mercyv3\MercyAndNarsv2\Compiled_Residue_2026-03-31` | curated residue bundle with narrowed validation claims |

## Chronology

### 2026-01-01 to 2026-01-08: `MercyAndNars`

What the branch used:

- old Mercy preference learning still present behind the bridge
- `BeliefStore` for facts, goals, and preferences
- `ConflictMatrix` for immutable versus mutable predicate policy
- `MercyConnector` to separate session inhibition from actual learning
- formal `MERCY_V4` papers clustering around null hypothesis, entropy, KL, Eyes, Heartbeat, SchematicGrounder, and proto-language constraints

What changed historically:

- Mercy stopped being only a robot-personalization learner
- preference learning was now exported into a symbolic reasoning layer
- coding and belief-management concerns became first-class

What still matters now:

- the branch is comparatively coherent
- the surviving `test_integration.py` still passes in the current archive
- this is the clearest bridge from old Mercy learning into late belief-store work

### 2026-01-08 to 2026-01-10: early `MercyAndNarsv2`

What the branch used:

- `MERCY_HYBRID_INTEGRATION.md` frames the system as V3.2 plus V4 plus V3.2.1 fixes
- `mercy_core_hybrid.py` becomes the main hybrid core
- `router.py`, `bayesian_engine.py`, `belief_store.py`, `eyes.py`, and `consolidation.py` form the first stable hybrid slice
- `test/TEST_SUMMARY.md` records the branch's own Jan 9 testing story

What changed historically:

- the branch became a real hybrid core, not just a connector
- late old-branch Mercy now looked like an anti-hallucination coding architecture
- the hybrid branch wrote its own "complete" and "tested" story very early

What the current archive says:

- heartbeat, bayesian engine, inference engine, router, and consolidation still run through the branch's own test runner
- `test_eyes_corrected.py` currently crashes on import because `eyes.py` sets `FileSystemEventHandler = None` when watchdog is missing and still subclasses it
- the early core is therefore real, but no longer fully green in the current environment

### 2026-01-18 to 2026-01-19: UX and coding-assistant expansion

What the branch used:

- `Plans/LogicProposal.txt` for six repair strategies
- `INTEGRATION_COMPLETE.md`, `USER_GUIDE.md`, and `UX_LAYERS_SUMMARY.md`
- `mercy_lsp.py`, `Mercy_tui.py`, `Mercy_tui_simple.py`, `mercy_vscode`, `llm_bridge.py`

What changed historically:

- MercyAndNarsv2 stopped being only a hidden core
- it became a user-facing coding-assistant workspace with LSP, TUI, VS Code, and status/ledger surfaces
- the branch's self-description shifted from "hybrid agent" to "MERCY V4" assistant tooling

What to watch out for:

- "all six strategies integrated" mainly proves that the UI and plumbing layers speak the strategy language
- it does not prove that every strategy matured into a deeply validated runtime path

### 2026-01-23 to 2026-01-25: long-term memory and Claire bridge

What the branch used:

- `MEMORY_INTEGRATION.md`
- `long_term_memory.py`
- `unified_claire_mercy.py`
- `claire_mercy_bridge.py`
- `newcode/newbridgeforclaire`

What changed historically:

- Mercy, Claire, and long-term memory were now explicitly grouped in one branch
- the branch started talking about Mercy as truth gatekeeper for memory
- the unified runner made the workspace look more like a single-LLM two-pass assistant system

What the surviving code actually shows:

- `claire_mercy_bridge.py` is a wrapper; the real bridge is loaded from `newcode/newbridgeforclaire`
- `long_term_memory.py` exists and the small pytest slice still passes
- `MEMORY_INTEGRATION.md` is ahead of the live wiring:
  - `CreativeBrief` does not have the documented `memory_context` or `memory_warnings` fields
  - `unified_claire_mercy.py` does not wire `LongTermMemory` into the unified runner
  - `MemoryExtractor.verify_candidates()` still uses a placeholder `conflicts = False`

Historical meaning:

- the memory direction was real
- the full Mercy-gated end-to-end memory story was not fully implemented in the surviving code snapshot

### 2026-01-27: residue formalization and trace rename

What the branch used:

- `Plans/Residue.txt`
- `Plans/Trace_Test_Plan.md`
- `residue_metrics.py`
- `trace_metrics.py`
- `claire_interface.py`
- `mercy_core_hybrid.py`

What changed historically:

- the Claire metric was renamed from trace to residue, with trace kept as a compatibility alias
- `process_claire_response()` in the hybrid core started returning both `residue` and `trace`
- the active implementation became a narrow metric slice rather than the full plan

What the current archive shows:

- `residue_metrics.py` is the active implementation
- `trace_metrics.py` is only a shim
- the current passing narrow residue validation is:
  - `test/test_residue_metrics.py`
  - `test/test_residue_integration.py`
  - `test/test_trace_standalone.py`

What drifted:

- `Trace_Test_Plan.md` still references `test_trace_metrics.py` and `test_trace_integration.py`
- the surviving tree instead has `test_residue_metrics.py`, `test_residue_integration.py`, and `test_trace_standalone.py`
- a `test_trace_integration` pycache remains, which is archival evidence of rename/deletion drift rather than a source file

### 2026-03-31: compiled residue bundle

What the bundle does:

- narrows the claim to the current residue slice
- explicitly says `trace` is only a deprecated alias here
- explicitly says this is not the old Bayesian eligibility trace subsystem
- explicitly records the gap between `Residue.txt` and the live implementation

Why this matters:

- this is the most honest late-branch packaging document in the Nars family
- it openly distinguishes active code, compatibility shims, test harnesses, and broader plan surplus

## Spec Stack

| Spec or doc | What it says the branch is | What the surviving code actually uses |
|---|---|---|
| `MercyAndNars/README.md` | preference-learning Mercy bridged into symbolic beliefs | `MercyConnector`, `BeliefStore`, `ConflictMatrix`, and preference sync do exist |
| `MercyAndNars/Plans/MERCY_V4_Complete.txt` | full formal V4 with null hypothesis, entropy, KL, Eyes, Heartbeat, belief semantics | pieces survive later in router, belief store, Eyes, and abstention logic, but the paper is broader than the concrete code |
| `MercyAndNars/Plans/MERCY_V4_Integration.txt` | SchematicGrounder and proto-language constraints | parts surface in `schematic_grounder.py`, `proto_language.py`, and later logic strategy docs |
| `MercyAndNarsv2/MERCY_HYBRID_INTEGRATION.md` | deployable hybrid V3.2 plus V4 agent | `mercy_core_hybrid.py` is the real center of gravity |
| `MercyAndNarsv2/Plans/LogicProposal.txt` | six architectural repair strategies | mostly visible as UX, LSP, and assistant-plumbing integration rather than one closed theorem-to-runtime pipeline |
| `MercyAndNarsv2/MEMORY_INTEGRATION.md` | Mercy-gated long-term memory loop wired through the unified runner | only partially true in the surviving code; the module exists but the end-to-end runner wiring is incomplete |
| `MercyAndNarsv2/Plans/Residue.txt` | broad residue theory with half-life and feedback loops | the live implementation is narrower and mostly limited to per-turn residue values plus EMA |

## Validation Snapshot

Current reruns on 2026-04-20:

- `MercyAndNars\test_integration.py`:
  - passed
  - validates preference extraction, conflict handling, connector sync, session inhibition, and "learn despite inhibition"
- `MercyAndNars\test_coding_integration.py`:
  - did not reach logic assertions
  - currently fails on temp-directory write permissions in this environment
- `MercyAndNarsv2\test\run_all_tests.py`:
  - early suite mostly still works
  - `test_eyes_corrected.py` currently fails at import because watchdog fallback is incomplete
- `MercyAndNarsv2\test\test_long_term_memory.py`:
  - `3 passed`
- `MercyAndNarsv2\test\test_claire_mercy_bridge.py`:
  - `4 passed`
- `MercyAndNarsv2\test\test_residue_metrics.py test\test_residue_integration.py test\test_trace_standalone.py -q`:
  - `5 passed, 2 warnings`
  - warning profile matches the March 31 compiled residue record

## Major Spec-Code-Test Drift

### 1. Early "complete" does not mean branch-complete

The January 9 testing story is real, but it only covers the early hybrid core. The later memory, Claire, and residue layers land afterward.

### 2. Memory docs outrun live integration

`MEMORY_INTEGRATION.md` describes end-to-end wiring that the surviving `claire_interface.py` and `unified_claire_mercy.py` do not actually implement.

### 3. Mercy-style memory verification is still shallow here

`MemoryExtractor.verify_candidates()` still hardcodes `conflicts = False`, so the documented belief-store verification loop is not fully real on disk.

### 4. Residue is real, but narrower than the plan

The active implementation computes a useful small core, but it does not implement the full `Residue.txt` plan:

- no live half-life estimator in production code
- no live feedback-loop gate adjustment
- no base proposal weights
- brittle tie handling through `utilities.index(u_max)`

### 5. `trace` means two different things in the late branch family

- old Mercy Bayesian trace in `bayesian_engine.py`
- late Claire residue metric where trace is now only a deprecated alias

That alias collision is exactly the kind of archival trap this folder family creates.

## Historical Takeaway

The Nars branches are not just appendices to `Mercyv3`.

They are the place where old Mercy:

- moves from robot preference learning toward belief mediation
- becomes explicitly anti-hallucination and coding-assistant shaped
- starts combining Mercy and Claire in one workspace
- starts confronting memory truthfulness and residue bookkeeping problems that later reappear in the current April 2026 runtime
