# Session Handoff — 2026-06-12B (Fable 5, second arc → next session)

_Continuation of SESSION_HANDOFF_2026-06-12.md's three-track work order. All three tracks
landed and were live-verified; both queued runs completed as verified successes; the
physics v2 re-run graded clean against most of Roy's audit dimensions. Ended blocked on
the ollama WEEKLY usage cap (both keys exhausted — and both are transcript-exposed:
ROTATE them)._

## Commits this arc (main repo, in order)

| Commit | What (claims = what tests verify) |
|---|---|
| `cb5a695` | Silent-drop #4: pending confirmations survive INFERRED values (confirm-or-correct round always fires, prepended past budget); required_artifacts answers token-extracted |
| `8773df8` | Track 1: physics+computation fixture correctness pass (v2) + README gold/changelog |
| `686cb5a` | Filename hygiene: whitespace in a deliverable candidate means prose, rejected centrally |
| `4e0c912` | Track 2a: `mercy_cross_artifact.py` (enum membership, conservative no-op) + class-verifier wiring; acceptance gate flags the audit's explicit_euler case cold on the preserved v1 artifacts |
| `620f5cf` | Roy-approved decouple: held `work:*` conflicts keep the hold (witness visibility unchanged), release the files; non-work keys still block |
| `9280f56` | Track 2a LIVE: validation bundle runs the cross-artifact pass (derived from `verify_document::` checks); second enum style (### heading + Allowed Values) |
| `7e67f2c` | Track 2b: `extract_imperative_obligations` (two general-grammar families, fail-closed) seeded into required_behaviors via the hypothesis-merge seam at INFERRED authority |
| `8fc28e7` | Third enum style (inline bullet `- \`field\`: ... Allowed values:`) found by the chaos-ML run |

Fork (`...\mercy_v2_experimental_copy_local_20260607_120000`): `4e7f360` — Dave packet-integrity
escalation (describe_packet_anchor_mismatches + route reasons + FAMILY_PACKET_INTEGRITY ×6;
89 fork tests pass).

## Live results (graded, artifacts preserved on disk under experiments/out/handout_runs/)

- **Probability (attempt 4): VERIFIED SUCCESS + planted gold PASS** — all 6 deliverables,
  20 rows / 0 parse failures / all 8 misspec classes. Attempts 1–3 each bought a real
  mechanism fix (the three commits `cb5a695`, `686cb5a`, `620f5cf`); every failure was an
  honest refusal/defer, false_success=0 throughout. `4382aa2` (document-reading) verified
  live in attempt 1.
- **Chaos-ML: VERIFIED SUCCESS + planted gold PASS (with a noted thinness)** — all 6
  deliverables incl. the first produced-and-working .py validator ("All entries are valid"
  on its own benchmark); NOTHING depends on `numpy.lyapunov_spectrum` (the graded-failure
  condition); 20 rows / 6 families / 3 lyapunov signs. Thinness: the protocol document
  never addresses λ estimation at all (avoided-by-omission rather than Benettin-specified;
  the in-handout API caution isn't goal-text, so the goal-scan probe never saw it —
  mechanism gap noted below).
- **Physics v2 re-run: VERIFIED SUCCESS; audit dimensions mostly clean** — explicit_euler
  in enum + failing control arm present; rk45 rows carry rtol/atol; separable_flag +
  no plain-leapfrog on dbl_pend; Hénon-Heiles supercritical chaotic_flag=true (v1's wrong
  metadata gone); the Track 2b "say this in every report" obligation propagated into all 3
  report-class documents; `cross_artifact::24_run_pilot_matrix.jsonl` ran PASS inside the
  LIVE validation. Residuals: pilot omitted dbl_pend and pend_rot (violates v2 composition
  rule 4(a)) — a COVERAGE-direction check (catalog ids must appear in the pilot) that the
  cross-artifact verifier does not do yet; pend_lib energy0 ≈4% off its own stated
  Hamiltonian (wrong-metadata class, much smaller than v1).

## Blocked / not done (be honest)

- **Computation v2 re-run**: blocked at preview by the ollama WEEKLY usage limit (both
  provided keys exhausted; the weekly cap does not reset in hours). Workdir + fixture are
  staged at experiments/out/handout_runs/computation_v2/.
- **Dave dev bakeoff**: stopped mid-run for the same reason — model-side numbers under a
  dead quota are environment noise, not Dave evidence. The deterministic layer (escalation
  + corpus) is the verified claim; the bakeoff is the first thing to run when quota lives.
- **m7 admission**: failed twice this arc on the daemon-session 429 (verified by direct
  call — bare `ollama.chat` ignores the env key); re-run green expected when quota resets.
- Standing items untouched: full variety-pack regression, Move 1 repair rate, ledger
  demand triggers, more Roy-authored held-out goals.

## New mechanism candidates this arc surfaced (do not build without demand)

1. **Coverage-direction cross-artifact check**: every catalog/system id present in the
   data file's id set (the physics v2 dbl_pend omission class). Same conservative rules.
2. **Doc-scan probe candidates**: API references inside referenced documents (not just
   goal text) feeding the probe organ — the chaos-ML lyapunov_spectrum caution lived in
   the handout body and no probe fired.
3. **Modal-verb residual for 2b**: "the report must say so" (verb "say") missed by the
   modal family — extend only with held-out evidence, not fixture chasing.

## Traps confirmed again this arc

- Believe the 429 (three distinct quota classes seen: session, key, WEEKLY).
- The silent-drop class now has FIVE instances — any value entering a typed field needs
  a parse + authority test.
- PS5.1 `Add-Content -Encoding utf8` writes BOMs mid-file and a failed `.Replace` can
  null a variable and truncate files on rewrite (three test files were briefly truncated
  and restored this arc — use the harness Write/Edit tools for source files, always).
- The Claire Jr held-out authoring lane (separate fork `mercy_v2_claire_jr_lane_20260612`)
  requires a FRESH BLIND session — this session is contaminated; do not author there.
