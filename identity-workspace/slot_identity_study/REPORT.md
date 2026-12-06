# Stable slot identity: audit and prototype results

The isolated `coffee-slots@1` resolver combines three explicitly approved coffee-venue
keys while preserving unfamiliar and distinct attributes. All 44 prototype tests and
76 selected existing Mercy tests pass. No Agent, Speaker, parser, store, persistence,
or generator implementation was edited.

The evidence supports a small alias boundary, not general semantic canonicalization.
The corpus also exposes admission and extraction problems that aliases cannot fix.

## Corpus accounting and audit

[Baseline receipt](receipts/baseline.json), [complete replay](receipts/replay.jsonl),
[inventory](inventory.json), and [annotations](annotations.json) contain the evidence.
Each replay record retains the complete source row and unchanged parser operation.
Every one of the 199 admitted occurrences has an analyst review; all 93 keys have
descriptions, rationale, uncertainty, and candidate-group/near-neighbor links.

| Measurement | Result |
|---|---:|
| Unique source turns | 2,079 |
| Fact-labeled / chat-labeled turns | 999 / 1,080 |
| Observations from fact / chat labels | 196 / 3 |
| All observations / distinct observation keys | 199 / 93 |
| Singleton observation keys | 54 |
| Fact-labeled admission as an observation | 196/999 = 19.62% |
| Fact-labeled explicit parser abstentions | 793/999 = 79.38% |
| Fact-labeled turns producing any non-observation | 803/999 = 80.38% |

The comparison baseline reproduced exactly. Admission is not accuracy: ten fact-labeled
turns produce other operations, and the source labels themselves are model-generated.
The historical generator harness groups all non-observation outcomes as abstentions;
this report retains that distinction. The original corpus canonical JSON hash matches
its receipt. Its raw file-byte hash differs because serialization is different; both
hashes are recorded, not treated as a corpus change.

The analyst reviewed 18 candidate groups as whole groups. Two are labeled equivalent:
the three coffee-venue names and the two dive-location names. Only the coffee group is
enabled. These labels identify three potentially redundant key strings across the two
groups; they do not establish how many real concepts the entire corpus contains.
Context-dependent groups remain distinct. For example:

- `favorite flower`, `favorite flower for the bees`, and `favorite flower to grow`
  can have different answers despite all three mentioning lavender here.
- `current vessel`, `current home`, and `current base` can share a ship without
  expressing the same relationship.
- `favorite spot` includes the Mariana Trench and a waterfront, so it is not a
  general synonym for a coffee venue.

**46 admitted occurrences have semantic-review concerns**, not independently validated
error labels. Examples include 25 residence descriptions placed under `city`, a nested
oven assertion attached to `bakery`, loss of the quantifier in “One of my cats…”, an
unfinished suit qualification, and a question about thesis breadth admitted as a fact.
`knees ache whenever a storm` is a malformed attribute extracted from a conditional
sentence. Do not interpret 46/199 as an accuracy estimate; unflagged records are not
certified correct, and unadmitted turns were not semantically adjudicated.

## Resolver and paired experiment

[Resolver](resolver.py), [catalog](catalog.json), [adapter](adapter.py), and
[paired results](receipts/evaluation.json) implement and measure the boundary.

```text
Unchanged parsed key -> explicit catalog resolution -> experimental adapter
                                                   -> existing BeliefLayer
```

`resolve_slot(raw_key, catalog)` returns the original key, resolved key, outcome,
catalog version, and matching rule with rationale. Matching ignores case and whitespace
differences for catalog aliases only. Unmatched keys retain their exact supplied form.
Conflicting aliases and non-idempotent target chains are rejected. A rule with a null
target returns `unresolved`; the adapter returns `clarification_needed` before calling
the layer. No context-dependent rule is enabled in the pilot catalog; fixture catalogs
exercise this capability in tests.

The adapter resolves assertions, corrections, queries and `why` metadata identically.
It forwards subject, value, strength, frequency and provenance. Retraction delegates to
the existing last-recorded handle. The parser's absent frequency (`None`) becomes the
layer's default 1.0 at the replay boundary; explicit numeric frequencies are preserved.
Original wording remains in receipts, not a new production schema.

| Paired result | Literal | Resolver |
|---|---:|---:|
| Distinct observation keys | 93 | 91 |
| Coffee-venue slots | 3 | 1 |
| Dive-location slots, deliberately unsupported | 2 | 2 |
| Retained user subject/key pairs | 112 | 110 |

All 199 observations were replayed in original order in both arms. Eight personas receive
distinct deterministic user subjects; an explicit assistant subject remains `self`.
Capacity 4,096 avoids eviction confounding this identity comparison. The experiment is
a replay of parsed operations, not a simulation of coherent conversations between the
generated personas. [Persona mapping](receipts/persona_subjects.json) and
[per-observation paired traces](receipts/paired.jsonl) make the choices inspectable.

Three approved keys map correctly, covering ten observations. The other 90 keys and 189
observations pass through. No corpus operation is unresolved. There are zero false merges
under the conservative annotation partition: only the two explicitly equivalent groups
are treated as equivalent; all other keys must stay distinct. This is not exhaustive
independently labeled ground truth. Remaining fragmentation includes the intentionally
unsupported dive pair and potentially equivalent contextual groups.

## Challenge and verification

The [20 challenge cases](challenge.json) were
[hashed before resolver and adapter implementation](receipts/challenge_freeze.json).
They were authored by the same analyst, not independent human evaluators. The cases use
new sentences; the three supported alias spellings are necessarily known in advance.
The frozen file was not changed in response to results.

| Challenge category | Cases | Direct resolver contract | Correct slot through parser + resolver |
|---|---:|---:|---:|
| Supported coffee aliases | 6 | 6 | 6 |
| Unsupported equivalent descriptions | 6 | 6 | 4 |
| Distinct nearby concepts | 8 | 8 | 7 |

“Correct contract” for unsupported descriptions means literal passthrough, not semantic
unification. None of the six unsupported descriptions coalesces with the coffee slot.
Both `go-to cafe` sentences abstain because the parser does not admit that hyphenated
attribute. “Set my favorite spot to study to Juniper” becomes `favorite spot = study to
juniper`, losing the intended attribute boundary. The resolver faithfully preserves that
incorrect parser output. All three failures remain visible in
[challenge results](receipts/challenge_results.json).

[44 prototype tests](receipts/prototype.txt) cover every combination of the three alias
spellings for write, correction and read; reinforcement; subject isolation; pure reads;
context-required refusals; exact metadata forwarding; unknown attributes; catalog
validation; and persistence/retraction restoring original belief IDs and evidence.
[76 existing tests](receipts/core.txt) cover layer, subjects, subject grounding, retraction,
persistence and session persistence. [Lint](receipts/lint.txt) and the bounded
[evaluation acceptance checks](receipts/evaluation_acceptance.json) pass.

An initial prototype run exposed this adapter's incorrect `frequency=None` default;
it was repaired to match the actual layer API. Archived failed receipts remain alongside
the final results. No Mercy implementation or frozen expectation was changed to pass.

## Preservation and next integration boundary

[Before](receipts/before.json) and [after](receipts/after.json) receipts record commits,
dirty status, Python version and source hashes. The parser has no dedicated version
constant here; its implementation hashes identify the version. The before snapshot was
taken after the study's bootstrap scripts were created, before challenge freezing and
resolver implementation. Git status warned about unrelated inaccessible temporary
directories; the explicit 196-file hash manifest completed successfully.

[Preservation](receipts/preservation.json): none of those 196 captured files changed.
A concurrent process added `experiments/generator/extraction_faults.py`; this task left
it untouched. This is a scoped preservation check, not a claim that the entire workspace
was static. All files authored by this task are inside `slot_identity_study/`; no commit
was created, and existing source claims were not edited.

Before live integration, address these distinct boundaries:

1. Review further alias groups and parser extraction failures separately. A resolver
   cannot repair an incorrect speech act, subject, key boundary or value.
2. Give Agent and Speaker the same resolver policy for both reads and writes, then bind
   conversational focus to `(subject, resolved slot)` and historical references to IDs.
3. Define a versioned legacy-key policy before loading existing states through aliases.
   This prototype does not reconcile older competing beliefs, combine their evidence,
   rewrite IDs, migrate protection/dependency references, or persist the catalog in state.
4. Integrate learned frames only after that identity boundary is stable; measure variety
   within resolved slots and preserve the user's retraction target.

No inference about unmeasured writing quality or unrestricted-language reliability follows
from the pilot's passing tests.
