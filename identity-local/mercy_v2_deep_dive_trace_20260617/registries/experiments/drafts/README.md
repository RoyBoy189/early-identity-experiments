# Hard Held-Out Candidate Drafts

These files are adversarial candidate rows for independent held-out authoring.
They are not evidence and are not accepted by the evidence runner.

Why: Codex created these rows, so they cannot honestly be signed as independent
held-out gold. A human or independent author must review, edit, expand to the
required row counts, change `bucket` to `held_out`, add the required `authorship`
block, and freeze/sign them before evidence mode can use them.

Current draft files use:

```json
"bucket": "held_out_candidate"
```

The `boundary_intersection_composition` draft is a scaffold composition slice:
each row contains subcases from two or more boundary experiments and records the
first failed boundary if composition breaks.

The `boundary_intersection_trace` draft is the evidence-eligible intersection
shape: each row is one shared scenario with goal text, memory bindings, sibling
handoffs, a witness packet, and expected transition decisions.

Promotion checklist:

- Do not copy these rows blindly; revise them independently.
- Add enough additional rows to meet the evidence minimums.
- Add signed authorship metadata from `../HELD_OUT_AUTHORING_GUIDE.md`.
- Save promoted files as `../<experiment>_v1.held_out.jsonl`.
- Run evidence mode only with a valid freeze manifest.
