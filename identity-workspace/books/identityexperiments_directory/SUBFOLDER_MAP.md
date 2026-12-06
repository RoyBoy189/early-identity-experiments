# IdenityExperiments Subfolder Map

This map is about purpose, not just contents. The same idea may appear in more than one place, but each folder still has a main role.

## Primary Research And Implementation Folders

### `Mari`

Purpose:

- main April 2026 implementation branch for structural wrappers, parent-owned memory, workflow-backed runtime control, and internal demos

What stands out:

- richest implementation subtree in the workspace
- contains architecture docs, runtime modules, workflow system, UI prototypes, and benchmark runners
- should be read as the successor line after the structural-wrapper reset in `Dreams_Legacy`

### `Dreams_Legacy`

Purpose:

- archival and reset branch for the structural-wrapper / legacy supervisor line

What stands out:

- `Dreams_Legacy/Legacy/` holds the transition from earlier runtime modules into the legacy supervisor architecture
- overlaps with `Mari`, but is historically prior and more explicitly transitional

### `residue_experiments`

Purpose:

- controlled anti-bias validation branch for residue / trace framework questions

What stands out:

- strongest measurement-discipline subtree
- clearly organized by synthetic tests, integration tests, audits, configs, and compiled output

### `Mutastionexperiments`

Purpose:

- side branch focused on mutation memory and cross-role transfer after the phase-signal work

What stands out:

- narrower than `Mari` or `residue_experiments`
- useful mainly as a March 2026 branch in the workspace chronology

### `TheLeaning`

Purpose:

- bounded side-track for the lean hypothesis

What stands out:

- only one plan file at the top level
- the actual probe code for this question is spread through `Dreams_Legacy/Legacy/` and `Mari/`

### `src`

Purpose:

- reusable core modules for the March phase-signal and early wrapper experiments

What stands out:

- this is the local core-library layer for the early experiment harnesses
- later lines partly supersede it, but it remains important for the March root history

### `tests`

Purpose:

- mixed validation folder spanning legacy, mutation, Mari, Nexus, and current Mercy work

What stands out:

- not purely current tests
- contains old and new lines together
- `tests/current/` is the clearest current slice
- `tests/Do not Touch Please/` mirrors the quarantine Nexus runners

### `experiments`

Purpose:

- current root experiment harness folder

What stands out:

- `experiments/current/` is tied to the current Mercy memory rebuild
- this is newer than the March `residue_experiments` subtree and should not be conflated with it

## Support, Artifact, And Prototype Folders

### `books`

Purpose:

- local bookkeeping products written inside this workspace

What stands out:

- contains Mercy history and Mercy memory rebuild passes
- contains explicit lineage notes for residue / trace, lean -> GGA, and silence
- now also sits alongside this directory-wide book set

### `logs`

Purpose:

- run artifacts, audit outputs, and experiment records

What stands out:

- high-volume artifact directory
- essential for verification, but not a research branch by itself

### `mercy_pwa`

Purpose:

- small interface prototype for Mercy

What stands out:

- narrow UI branch, not the main architecture center

### `introspection`

Purpose:

- old Mercy pseudo-code and introspection materials

What stands out:

- includes the oldest local file in the workspace (`Silence_Engine_Integration_Summary.txt`, August 2025)
- useful as background, not as the active code path
- should be read together with `books/identityexperiments_directory/SILENCE_LINEAGE.md` so the old silence material is not mistaken for a validated current subsystem

## Placeholder, Quarantine, And Scratch Folders

### `Do not Touch Please`

Purpose:

- quarantine runners and locked battery scripts

What stands out:

- mostly April 16-17, 2026 Nexus-related runners
- should be treated as isolated execution slices, not as mainline code

### `temp_mercyandnars`

Purpose:

- temporary scratch area

What stands out:

- not a stable research subtree

### `alexia_books_staging`

Purpose:

- temporary staging copy created during external bookkeeping work

What stands out:

- not native research content for this workspace

### `.claude`, `.pytest_cache`, `__pycache__`

Purpose:

- tool state and caches

What stands out:

- bookkeeping should ignore them as historical branches

### `tmp611dxxph`, `tmphsw2c9hs`, `tmpi571lkrp`, `tmptu7ruug6`

Purpose:

- temporary directories left over from runs

What stands out:

- artifact residue only

## Empty Or Near-Empty Placeholders

### `data`

- currently empty placeholder

### `episodes`

- currently empty placeholder
