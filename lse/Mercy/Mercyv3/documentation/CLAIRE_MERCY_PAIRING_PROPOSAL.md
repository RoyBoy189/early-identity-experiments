# Claire + Mercy Pairing Proposal

This document proposes a safe, modular pairing where Claire provides creative,
personality-driven candidates while Mercy performs grounding, belief updates,
and action gating. The goal is to gain richer expression without contaminating
Mercy beliefs with speculation.

## Objectives
- Keep Claire outputs expressive, speculative, and varied.
- Keep Mercy beliefs factual, traceable, and stable.
- Prevent speculative content from entering the belief store.
- Provide transparent provenance for every sentence.

## High-Level Architecture
1) Intake (Mercy)
   - Extracts task constraints, user intent, and known facts.
   - Forms a "creative brief" for Claire (persona, tone, allowed speculation).

2) Candidate Generation (Claire)
   - Produces multiple candidates with explicit labels:
     - speculative
     - metaphor
     - idea
     - factual?
   - Emits signal bundle (DIS/IMP/OD, scars, novelty) used only for ranking.

3) Verification and Grounding (Mercy)
   - Validates candidates against beliefs, memory, and external context.
   - Marks each candidate sentence as:
     - verified
     - needs-check
     - creative-only
   - Only Mercy can promote content to beliefs.

4) Presentation
   - User sees explicit labels for any non-verified content.
   - Developer mode can expose provenance and gating decisions.

## Data Contract (Candidate Output)
Each Claire candidate is a structured object:
- text: string
- labels: list (speculative | metaphor | idea | factual?)
- signal_bundle:
  - dis: float
  - imp: float
  - od: float
  - scars: list or score
  - novelty: float
- provenance:
  - source: "claire"
  - timestamp: ISO-8601
  - model_id

## Gating Rules (Hard Boundaries)
- Claire is never allowed to write to the belief store.
- Mercy is the only belief writer.
- Any sentence lacking "verified" must not be used as a factual claim.
- Candidates may be shown to the user only if labeled.

## Signal Usage (Claire -> Mercy)
Signals are not truth claims. They are used to:
- Rank creative candidates.
- Trigger Mercy to request verification.
- Flag high-risk speculation for stricter review.

Example: high DIS/OD might suggest novelty or mismatch, so Mercy requires
additional checks or downgrades to creative-only.

## Calibration for 14B
Claire signals were designed around smaller models. For 14B:
- Start in "silent logging" mode to collect distributions.
- Set thresholds using quantiles (e.g., P90 for alerts).
- Re-tune after 1-2 sessions of real usage.

## Minimal Integration Boundary
Recommended insertion points:
- After Mercy parses user intent, it emits a "creative brief" to Claire.
- Mercy receives Claire candidates and runs verification.
- The belief update path is untouched except for optional annotations.

## Success Criteria
- Belief stability improves (fewer unexpected flips).
- Clear labeling of speculative content.
- Reduced hallucination contamination in long sessions.
- Users can opt-in to more creative output without trust loss.

## Risks and Mitigations
- Risk: Speculative content bleeds into beliefs.
  - Mitigation: strict ownership; Mercy-only belief writes.
- Risk: Over-gating kills creativity.
  - Mitigation: allow creative-only output with clear labels.
- Risk: Thresholds misaligned for 14B.
  - Mitigation: calibrate using observed distributions.

## Next Steps
- Agree on the exact signal list to port.
- Define the candidate object schema in MercyAndNarsv2.
- Log-only integration for one session.
- Calibrate thresholds, then enable gating.
