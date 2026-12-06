# Mercy History Books

This book set reconstructs Mercy as a long, multi-era research line rather than a single stable codebase.

It is meant to answer:

- what each Mercy era was trying to build
- which design spec each era used
- which parts actually worked
- where results were misleading, weakly validated, or later invalidated
- how the old Mercy line relates to the current April 2026 Mercy runtime

## Read Order

1. `STATUS.md` for the bottom-line read.
2. `TIMELINE.md` for the dated reconstruction.
3. `SPEC_MATRIX.md` for version-by-version design intent.
4. `FAILURES_AND_FALSE_RESULTS.md` for broken paths, fake-looking wins, and code/spec drift.
5. `MERCYV3_DEEP_DIVE.md` for the dense November 2025 to January 2026 reconstruction.
6. `MERCY_NARS_BRANCHES_DEEP_DIVE.md` for the January to March 2026 Nars, Claire, and residue branch family.

## Scope

Primary source trees used for this reconstruction:

- `E:\LSE\Mercy` as the canonical historical source
- `E:\LSE\UserUi\kaggle_payload\Mercyv3` as a packaging mirror that still preserves some late-era docs
- `C:\Users\roypo\OneDrive\Desktop\IdenityExperiments` for the current Mercy runtime and memory rebuild phase

## Current Mercy v2 Note

For the current June 2026 Mercy v2 runtime, read
`books/mercy_v2_codebase/ARCHITECTURE_RESEARCH_2026-06-25.md`. This history book remains
lineage context; it should not be used to override current `mercy_v2/` code or tests.

## Canonical Source Rule

Use `E:\LSE\Mercy` as the primary historical tree.

Treat these as mirrors or side packaging, not the canonical thesis source:

- `E:\LSE\UserUi\Mercy`
- `E:\LSE\UserUi\kaggle_payload\Mercyv3`

Treat the current `IdenityExperiments` Mercy as the latest runtime era, not as a direct drop-in continuation of every older Mercy spec.

## Confidence Rule

Mercy's git history is not complete enough to reconstruct the project by commits alone.

This archive therefore prioritizes:

1. source files and docs in `E:\LSE\Mercy`
2. explicit before/after bug notes
3. surviving code that still shows the relevant paths
4. file timestamps and internal document dates, with timestamp order preferred when internal dates are clearly stale or placeholder text

## Main Takeaway

Mercy did not evolve along one clean axis.

The strongest cross-era pattern is:

- early Mercy repeatedly generated compelling architecture
- middle Mercy repeatedly discovered that learning signals were not yet changing behavior
- later Mercy produced stronger experimental discipline, but still suffered from validation drift, logging bugs, naming collisions, and branch fragmentation
- current Mercy has moved into a different parent-child runtime era where the main problem is no longer "can it answer?" but "can it ingest and remember truthfully?"

## Important Additions

The late `Mercyv3` era is dense enough that it should not be treated as one flat line item.

Use `MERCYV3_DEEP_DIVE.md` when you need to know:

- which `v3` document was planning, implementation, repair, or post-fix packaging
- which results are strongest
- which tests or summaries were misleading
- which code paths still do not match the surrounding docs

Use `MERCY_NARS_BRANCHES_DEEP_DIVE.md` when you need to know:

- how `MercyAndNars` differs from `MercyAndNarsv2`
- which January 2026 `MERCY_V4` ideas became live code versus staying formal spec
- where the memory, Claire bridge, and residue docs outran the surviving implementation
