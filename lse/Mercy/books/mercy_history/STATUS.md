# Mercy History Status

Date of record: 2026-04-20

## Bottom Line

Mercy is best understood as five major eras:

| Era | Rough span | Core shape |
|---|---|---|
| Tabula-rasa motorcycle Mercy | Jul 2025 to Sep 2025 | Scar memory, ASE, state encoder, early RL, central hub |
| Virtue / habituation Mercy | Oct 2025 | Fixed essence, Thomistic habits, tether, physics-grounded learning |
| Collaborative contradiction Mercy | Oct 2025 | Contradiction preservation, gap surfacing, collaborative memory, v1 gap-learning |
| Identity-centered preference Mercy | Nov 2025 to Jan 2026 | Dual Q-learning, Bayesian belief tracking, LAP, sparse human feedback, planner split, later Nars and Claire side branches |
| Current runtime Mercy | Apr 2026 | Communication child, GGA parent, Kairos, native memory constitution, Dream, memory rebuild |

## Best Historical Anchor

If someone needs the strongest old Mercy thesis anchor inside `E:\LSE\Mercy`, it is the implemented `v3` preference-learning line after the oracle-feedback bug was fixed.

That is still not the same thing as "Mercy was cleanly production-ready."

Its real status is:

- strongest evidence base in the old branch
- strongest explicit before/after bug accounting
- still bounded by toy environments, tabular assumptions, planner dependence, and logging/test harness residue

## MercyV3 Bottom-Line Read

`Mercyv3` should be read as four distinct layers, not one version:

1. implementation burst around November 20, 2025
2. validation and handoff infrastructure around November 23, 2025
3. bug-fix and revalidation wave around November 24 to December 19, 2025
4. redesign and side-branch expansion from late November 2025 into January 2026

The strongest valid `v3` claims come from the post-fix preference-learning experiments, not from the raw robot-validation packaging docs by themselves.

## Nars Branch Bottom-Line Read

`MercyAndNars` and `MercyAndNarsv2` are the hinge between late old Mercy and the later coding-assistant and memory-truthfulness concerns.

- `MercyAndNars` is the narrow symbolic bridge and still has a surviving passing integration script.
- `MercyAndNarsv2` is a layered workspace, not one frozen version:
  1. hybrid V3.2 plus V4 core
  2. LSP, TUI, VS Code, and UX strategy layer
  3. memory and unified Claire layer
  4. residue rename and integration layer
  5. March 31 compiled residue bundle
- the strongest validated parts are the early hybrid core slices and the late narrow residue slice
- the biggest drift inside `MercyAndNarsv2` is memory and residue bookkeeping: the docs are often broader than the live code path

## Main Historical Hazards

1. Git history is incomplete.
   The `E:\LSE\Mercy` git log only covers a thin slice from October 4, 2025, while many major folders and documents are untracked.

2. Internal document dates are not always trustworthy.
   Some documents use stale or placeholder dates, and some internal dates disagree with file timestamps.

3. Validation language often outran validation maturity.
   Several eras declared readiness or completeness before later bug-fix docs exposed broken learning, broken logging, or weak tests.

4. Mercy reused names and aliases.
   `Mercy v4` is not one thing. January 2026 uses a formal old-branch `MERCY_V4` spec, while April 2026 uses `Mercy` as the renamed `Nexus` parent-child runtime. Late `trace` can also mean either Bayesian eligibility trace or the later Claire residue alias.

## Confidence By Source Type

| Confidence | Use |
|---|---|
| High | explicit before/after bug docs, surviving code, passing targeted tests, current runtime docs |
| Medium | retrospective library docs like `library/VERSION_POSTMORTEMS.md` |
| Low | patent-style claims, "production-ready" claims without later corroboration, packaging mirrors, incomplete git history |

## Most Important Findings

1. The early Mercy line was real, but it repeatedly confused component existence with validated behavior.
2. The v0.04, v1.01, and v3 bug-fix phases are the clearest places where the project explicitly admitted earlier breakage.
3. The v2.05 to v3 transition contains the single clearest invalidated-learning event: oracle feedback was present in experiments but not recognized by the code path that should have updated `q_human`.
4. `MercyAndNars` and `MercyAndNarsv2` are not minor appendices; they are the hinge where old Mercy turns into a belief, routing, coding-assistant, Claire, and residue workspace.
5. `MercyAndNarsv2` repeatedly documents more integration than the surviving code actually wires, especially for long-term memory and full residue theory.
6. The current April 2026 Mercy line is a different architectural regime. Its central failure is memory truthfulness and ingestion integrity, not the old tabular preference-learning bug class.

## Current Recommendation

When looking back later:

- use `TIMELINE.md` for sequence
- use `SPEC_MATRIX.md` for "what this version thought it was"
- use `FAILURES_AND_FALSE_RESULTS.md` before trusting any performance claim
- use `MERCYV3_DEEP_DIVE.md` whenever the question is specifically about `Mercyv3`
- use `MERCY_NARS_BRANCHES_DEEP_DIVE.md` whenever the question is specifically about `MercyAndNars`, `MercyAndNarsv2`, Claire bridging, or residue history

Do not treat any single Mercy README as the whole story.
