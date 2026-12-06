# Intake Parser Version-String Smell — Handoff

Date: 2026-06-03
Status: bug identified, ~15-minute fix
Audience: a future AI session picking this up cold

## Purpose

The Stage 4 intake parser
([mercy_v2/mercy_stage4_intake.py:extract_stage4_spec](../mercy_stage4_intake.py))
extracts deliverable filenames from the user's goal text. When the goal
mentions a library version constraint like `Polars (>=0.20)`, the parser
treats `0.20` as a deliverable. The build worker then dutifully creates a
file named `0.20` and ships it.

This is a small, localized bug with a clean fix. The honest reason it
exists is the deliverable-extraction step doesn't distinguish version
strings from filenames — they both contain a dot and a digit.

## Concrete Evidence — the polars scenario, iter 0

Run: [runtime_state/polars_anomaly_validation_runs/20260604_001046_iter_0/](../runtime_state/polars_anomaly_validation_runs/)

The polars scenario goal includes the phrase `Use Polars (>=0.20)`. After
intake, the plan included:

```
parent will spawn 1 child(ren) across 1 wave(s):
  wave 1: tool_builder
=== SPAWNING CHILDREN ===
  -- wave 1/1 --
     [write] polars_anomaly_cli.py
     [write] anomalies.parquet
     [write] summary.json
     [write] 0.20
```

The literal string `0.20` ended up in `required_artifacts`. The build worker
created an empty file named `0.20` in the workdir.

The auditor caught it in iter 0's CodeIssue list:

> `polars_anomaly_cli.py:109-110` — Creates an unrelated file named '0.20',
> which the GOAL explicitly forbids; remove these three lines.

Mercy's iteration loop then fixed the CLI to stop writing `0.20`, but the
INTAKE PARSER still emits it as a deliverable on every fresh run. The
artifact is created by both the intake and the worker; the loop catches
the worker side but not the intake side.

## Where the Code Lives

Primary suspect: [mercy_stage4_intake.py:extract_stage4_spec](../mercy_stage4_intake.py).

The exact extraction path needs reading. Two likely shapes:

1. **An LLM-driven extraction prompt** (likely Claude or an internal
   parent_chat) that's asked to list deliverable filenames from the goal.
   The LLM sees `Polars (>=0.20)` and "helpfully" extracts the `0.20` as
   a filename because the parens look like a filename hint.

2. **A regex/heuristic pass** that scans the goal for tokens matching
   filename-like patterns (`*.py`, `*.json`, etc.) AND for tokens that
   look like bare names. The bare-name path picks up `0.20`.

Grep for `required_artifacts` and `deliverables` in
[mercy_stage4_intake.py](../mercy_stage4_intake.py) and trace upward to the
extractor.

## Fix Options

### A) Extension whitelist (recommended)

After extraction, filter `required_artifacts` and `deliverables`:

- Keep entries whose extension is in a known set:
  `.py`, `.json`, `.csv`, `.parquet`, `.md`, `.html`, `.ipynb`, `.yaml`,
  `.yml`, `.txt`, `.xlsx`, `.sql`, `.toml`, `.lock`, `.cfg`, `.ini`, ...
- Drop entries with no extension or with an unrecognized one.

`0.20` has extension `.20`, which is not in the whitelist. Filtered.

**Pros:** deterministic, easy to test, easy to extend. Won't regress on
real filenames. No LLM-prompt tuning needed.

**Cons:** version strings with `.lock` or `.txt`-like patterns would slip
through (e.g. `2.0.txt` if any tool used that). The set has to be
maintained, but it changes slowly.

**Where to put the filter:** ideally at the end of `extract_stage4_spec`,
applied to both `required_artifacts` and `deliverables`. Single-source-of-
truth helper would be cleaner than two parallel filters.

### B) Numeric-prefix filter

Reject deliverables that start with a digit AND have no recognized file
extension.

**Pros:** catches version strings specifically.

**Cons:** edge cases. What about `2024_report.md`? Starts with a digit but
is a real filename. The extension check would save it, but only if the
extension whitelist is also in place — at which point you have option A.

### C) Smarter extraction prompt

If the extractor is LLM-driven, tighten the prompt to explicitly say
"do not extract version strings like `1.0`, `>=0.20`, etc. as filenames."

**Pros:** addresses the root cause.

**Cons:** less reliable than a deterministic filter. LLM may still
occasionally misclassify. Prompt becomes longer and harder to audit.

**My lean:** combine with A. Tighten the prompt AND have the deterministic
filter as a safety net.

### D) Belief lattice well-formed filter

The codebase already has belief lattice work: see
[mercy_belief_lattice.py:is_well_formed_behavior](../mercy_belief_lattice.py)
and `well_formed_behaviors_from_store`. The well-formed filter currently
operates on behavior strings but the same idea (drop bare PROTO tokens that
look like noise) could be extended to deliverables.

**Pros:** unifies the "drop bare tokens" discipline across the system.

**Cons:** requires understanding the belief lattice's source dominance
rules. Possibly out of proportion to the size of this bug. Better suited
to a separate "tighten belief filters" task.

**My lean:** out of scope for this fix. Note it as a future possibility.

## Open Questions

1. **Is the extraction LLM-driven or rule-based?**
   - Need to read `extract_stage4_spec` and `mercy_build_contract.py` to
     find out. The fix lands differently in each case.

2. **Should version constraints be retained somewhere ELSE in the contract
   (not as deliverables, but as e.g. `allowed_libs` with a version pin)?**
   - The current `allowed_libs` field is a list of bare library names. If
     we want version pinning, that's a separate schema change.
   - For this fix: just drop the version string from deliverables. Don't
     try to repurpose it.

3. **What other patterns currently slip through?**
   - "requires Python 3.11+" — does `3.11` get extracted?
   - "pandas==2.0" — does `2.0` get extracted?
   - Quick test: feed each pattern to `extract_stage4_spec` and check.

## Test Plan

In [tests/](../tests/), add tests verifying:

- Goal `"Use Polars (>=0.20)"` → `required_artifacts` does NOT contain `0.20`.
- Goal `"requires Python 3.11"` → `required_artifacts` does NOT contain `3.11`.
- Goal `"pandas==2.0 and numpy>=1.24"` → no `2.0` or `1.24` in artifacts.
- Goal `"output report.md"` → `report.md` IS in artifacts (extension is
  whitelisted; positive control to make sure we didn't break the happy path).
- Goal `"emit 2024_summary.md"` → `2024_summary.md` IS retained (starts
  with digit but has `.md` extension).
- Goal explicitly mentioning a deliverable named e.g. `data.bin` — decide:
  is `.bin` whitelisted, or do we expect the user to spell it out
  differently? Probably whitelisted; flag for review.

## Out of Scope for This Fix

- Version pinning in `allowed_libs`. Separate task.
- Belief-lattice integration. Separate task.
- General intake LLM prompt tuning. Separate task.
- Multi-language version strings (e.g. `node@18`). Separate task. The
  current extraction is Python-focused; broaden if/when the project supports
  more languages.

## Bottom Line

Add an extension whitelist filter at the end of `extract_stage4_spec`. Test
against the polars goal and the other patterns listed above. Ship.

Estimated effort: 15 minutes including tests if the extraction path is
already understood; 30 minutes if reading the code is needed first.
