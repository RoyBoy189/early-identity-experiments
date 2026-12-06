# Slot identity study

Start with [REPORT.md](REPORT.md). This folder is an isolated, model-free prototype,
authorized by the user's audit-and-prototype plan. It imports the existing Mercy core
read-only and uses pytest temporary files for restart tests. There are no live
Agent/Speaker consumers, cloud calls, schema changes or production-state migrations.

## Reproduce

From the workspace root, using the existing Python environment:

```powershell
py -3 slot_identity_study/audit.py
py -3 slot_identity_study/annotate.py
py -3 slot_identity_study/verify.py prototype
py -3 slot_identity_study/verify.py core
py -3 slot_identity_study/verify.py evaluation
py -3 slot_identity_study/verify.py lint
py -3 slot_identity_study/capture.py after
```

Audit and annotation commands regenerate the named study artifacts. Verification archives
previous named output/receipt files before replacing them. `capture.py after` updates the
after/preservation receipts. Copy the study folder first if preserving every historical
artifact is required. `capture.py before` and `freeze_challenge.py` were one-time setup
steps and refuse to overwrite their original files; do not rerun them as part of validation.

`annotations.json` is generated from the explicit analyst descriptions and group judgments
in `annotate.py`. Changing those judgments or `catalog.json` constitutes a new evaluated
version, not a correction to a frozen result. `challenge.json` remains frozen.

## Experimental interfaces

- `Catalog.from_dict(...)` validates versioned explicit rules. A null target means context
  is required; it never denotes a new slot. Each non-null target must map to itself.
- `resolve_slot(raw_key, catalog)` is pure and returns an immutable `Resolution`.
- `SlotAdapter(layer, catalog)` exposes `tell`, `correct`, `what_is`, `why`, and `retract`.
  Resolved methods return a structured result plus the resolution receipt. Unresolved
  methods return `status=clarification_needed` without calling the layer.
- Restart uses `BeliefLayer.save/load` with a disposable path, the same explicit user
  subject, and the same external catalog version. The adapter does not modify saved schemas.

These modules are script-local prototype interfaces, not a new installed package or a
production API. See [test_study.py](test_study.py) for complete examples against the real core.
