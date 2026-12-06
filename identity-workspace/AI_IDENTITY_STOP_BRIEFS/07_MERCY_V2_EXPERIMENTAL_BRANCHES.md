# Stop 7: Mercy v2 Experimental Branches

## Original Thesis

The experimental branches ask whether model-side helpers can support Mercy without taking authority from deterministic governance. Dave, Claire Jr, and Mercy Model v0 are not the same project: they test bounded honesty routing, packet translation, and governance interpretation respectively.

The key identity question is whether Mercy Model v0 is the smallest learnable layer of the old thesis.

## Actual Mechanism

Primary roots:

- `C:\Users\roypo\OneDrive\Desktop\IdenityExperiments\mercy_v2_experimental_copy_20260606_143139`
- `C:\Users\roypo\Desktop\IdenityExperiments_local\mercy_v2_experimental_copy_local_20260607_120000`
- `C:\Users\roypo\Desktop\IdenityExperiments_local\mercy_v2_claire_jr_lane_20260612`
- `C:\Users\roypo\Desktop\IdenityExperiments_local\mercy_v2_mercy_model_v0_lane_20260613`

Observed Mercy Model v0 surfaces:

- `docs\MERCY_MODEL_V0_PROTOCOL.md`
- `mercy_model_v0_corpus.py`
- `mercy_model_v0_output_contract.py`
- `mercy_model_v0_training_data.py`
- `mercy_model_v0_lexical_fields.py`
- `mercy_model_v0_torch.py`
- `run_mercy_model_v0_*`
- preserved semantic interference artifacts under `experiments\out`

The protocol defines Mercy Model v0 as a governance interpreter: it predicts a typed turn, proposed binding, and governance preview, then deterministic Mercy replays the proposal. The model does not decide runtime behavior.

## Evidence Found

Evidence label: `mixed`.

Validated or artifact-backed pieces:

- The protocol exists and keeps deterministic Mercy authoritative.
- The slot/value-contract path exists.
- The local semantic interference study completed and preserved artifacts.
- The study result reports `complete=true`, with 10 passed and 24 failed gates.
- Single-row controls passed for 9 of 10 generated families, but `shared_high_surface_conflict` failed even at 1 row.

Current model status from artifacts:

- Syntax/contract generation has been made reliable in the strict-lines path.
- The blocker is semantic grounding and copy/key/value binding, not just JSON validity.
- The latest local study classified failure as `trainer_masking_alignment_or_family_specific_copy_bug`.
- Mixed-family runs degrade quickly: exact target match is 0.75 at mixed-family 4, 0.0 at mixed-family 8/16/33 in the inspected study artifact.

Architectural pieces:

- Mercy Model v0 may be the smallest learnable governance layer, but it has not yet earned runtime admission.
- Claire Jr and Dave are bounded side projects, not identity-model admission paths.

## Failures And Overclaims

- Do not call Mercy Model v0 an identity model yet. It is a governance interpreter training spike.
- Do not treat valid output contracts as semantic success.
- Do not tune from dev/shadow or held-out results.
- Do not use Claire/Dave evidence as Mercy Model v0 evidence.

## Identity Contribution

Mercy Model v0 makes the old identity thesis experimentally small:

- Can a small scratch model learn "what kind of turn is this?"
- Can it extract proposed memory bindings?
- Can it respect correction, ambiguity, shared-sensitive boundaries, and no-write cases?
- Can it produce proposals that deterministic Mercy can replay and reject if needed?

This is not identity by itself, but it is a minimal learnable interface to governed identity behavior.

## Concepts That Survived Forward

- Deterministic parent remains authoritative.
- Model output is proposal, not verdict.
- Exact schema/contract validation.
- Evidence bucket separation.
- Blind/held-out discipline.
- Lexical diagnostics as microscope, not authority.
- Semantic interference studies before new Kaggle claims.

## Next Verification Pass

Finish the local semantic-interference diagnosis before any more evidence-focused Kaggle run. The immediate suspect is not output syntax; it is family-specific binding failure, especially shared-sensitive surface conflict.
