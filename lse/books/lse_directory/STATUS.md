# E:\LSE Directory Status

Date of record: 2026-04-20

## Directory role

`E:\LSE` is a multi-line research and product workspace.
It is not one codebase and should not be treated like one status board.

The current truth is:

- one active product/runtime line
- one active supporting research line
- several legacy/reference trees
- several temp/test/result folders that should not be treated as canonical source

## Primary status

| Area | Status | Why this status is accurate |
|---|---|---|
| `organism-assistant` | active primary | Root handoff and guidebook both point to this as the current Alexia stack and next product step. Latest visible subtree updates are on 2026-04-11. |
| `residue_experiments` | active supporting | Root README and residue subtree both describe this as the formal residue validation line. Main visible build/update window is 2026-03-30 to 2026-03-31. |
| `experiments`, `new_experiments`, `residue_framework`, `results` | supporting / exploratory | These look like supporting experiment and output areas rather than the main operational product line. |
| `Mercy`, `Claire`, `UserUi` | reference / legacy | Important historical material remains here, but current root docs no longer present these as the main forward path. |
| temp/test directories (`manual_py_temp`, `mode_test`, `pytestsafe`, `pytestsafe2`, `.pytest-runs`) | operational clutter | These are environment/test artifacts, not stable project homes. |

## Evidence used

- `COMPREHENSIVE_RESEARCH_GUIDEBOOK_NEXT_CODEX.md`
- `HANDOFF_NEXT_CODEX_SESSION.md`
- `README.md`
- `organism-assistant/README.md`
- `organism-assistant/COMPANION_APP_WEEK3_PLAN.md`
- `organism-assistant/docs/RECENT_WORK_AND_ARCHITECTURE_SUMMARY.md`
- `residue_experiments/README.md`
- top-level directory timestamps under `E:\LSE`

## Confirmed facts from local inspection

- `E:\LSE` is not a git repository root.
- Root `README.md` describes the residue validation line, not the whole directory.
- `organism-assistant` has the most recent visible active-work timestamps among the major project folders.
- `organism-assistant` docs describe the current direction as a standalone companion desktop app with VS Code kept as context/action host.
- `residue_experiments` is structured as a disciplined validation program with tests, audits, analysis, and protocol docs.

## Main bookkeeping risk

Without root-level books, the directory invites a wrong reading:

- older Mercy/Claire/UI material looks equally current
- residue-focused docs can be mistaken for the directory index
- temp/test folders can look more important than they are

That is a continuity problem, not just a cosmetic one.

## Recommended interpretation

When orienting yourself in `E:\LSE`, assume this order:

1. `organism-assistant` is the current forward product line.
2. `residue_experiments` is the current supporting research line.
3. Root handoff docs explain why the project moved there.
4. `Mercy`, `Claire`, and `UserUi` are historical/reference material unless a task explicitly targets them.
