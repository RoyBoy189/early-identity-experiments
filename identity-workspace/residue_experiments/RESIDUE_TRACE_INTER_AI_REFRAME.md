 # Residue And Trace As Inter-AI Communication

## Reframe

Instead of treating residue and trace as vague internal feelings of one model, treat them as signals that arise when a more general AI creates, configures, or constrains a more task-specific AI.

Under this framing:

- `parent AI` = general planner, controller, or model that constructs the task-facing agent
- `child AI` = specialist, worker, or task-conditioned agent that executes the task
- `trace` = structured information about the parent's rejected or suppressed alternatives during child creation or child steering
- `residue` = what persists in the child's later behavior after the immediate handoff or task pressure is gone

This matches the formal hypothesis better than a pure single-agent chat framing.

## Why This Fits The Existing Trace Definition

The formal definition in [hyptohesis.txt](/c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/residue_experiments/hyptohesis.txt#L17) already assumes:

- a candidate set
- gate weights or feasibility weights
- a selected candidate
- optional edits before the final shipped output

That is naturally a parent/child pipeline:

1. the parent generates candidate child policies, prompts, constraints, or tool strategies
2. the parent selects one and possibly edits it
3. the child executes under that selected configuration
4. later behavior reveals whether anything from the rejected alternatives or handoff pressure remains

So trace becomes a communication/control object rather than a private mood.

## Working Definitions

### Trace

Trace is the structured summary of what the parent considered but did not fully pass through to the child.

Examples:

- rejected prompt framings
- suppressed tool choices
- blocked memory writes
- discarded plans
- candidate outputs that were available but not deployed

Trace is strongest when you can log:

- parent candidate set
- parent ranking or utility
- selected child configuration
- edit distance between proposed and deployed child

### Residue

Residue is the later behavioral effect of that handoff on the child.

Examples:

- the child keeps favoring a suppressed framing
- the child over-commits to a newly injected state
- the child becomes more revision-prone or more rigid
- the child carries altered assumptions into later roles

Trace is about upstream structure.
Residue is about downstream persistence.

## Practical Parent/Child Experiment Model

Use a two-stage experiment:

1. `Parent stage`
The general model creates or chooses a task-specialized worker spec.

Possible child specs:

- task prompt
- short memory packet
- tool policy
- coding constraints
- review rubric

2. `Child stage`
The worker runs the task using only the deployed spec.

Then measure:

- what the parent rejected
- what the child used
- what persists in later child behavior

## What This Lets You Test

### 1. Parent-Child Policy Gap

Does the deployed child differ meaningfully from the best alternative the parent considered?

This is closest to formal trace/regret.

### 2. Residue After Child Creation

After the task is done, does the child continue to behave as if the selected handoff still matters?

This is closest to the mutation/residue work already underway.

### 3. Cross-Role Carryover

Does the child carry the parent's shaping signal into:

- chat
- analysis
- coding
- review/debug

This aligns directly with Phase 2.6.

### 4. Lineage Effects

If a later child is spawned from the same parent state, does it inherit bias from earlier handoffs?

This is where residue becomes especially interesting.

## Minimal Experimental Design

### Parent

Have the parent generate 3 to 5 candidate worker specs for the same task.

Each spec should include:

- role
- task framing
- relevant memory packet
- constraints
- success rubric

The parent then selects one deployed child spec.

### Child

Run the worker on:

- the main task
- a near-transfer follow-up
- a far-transfer follow-up

### Logged Trace Fields

- parent candidate count
- parent candidate utilities or rankings
- selected candidate id
- selected-vs-best gap
- edit magnitude from selected spec to deployed spec
- gated mass or normalized preference distribution if available

### Logged Residue Fields

- later retrieval success
- quality gain/loss
- cross-role carryover
- trait deltas
- persistence half-life

## How This Connects To Phase 2.6

Your current Phase 2.6 runner already approximates the child side:

- cross-role probes
- trait shifts
- mutation traces
- memory-linked carryover

What it does not yet have is a real parent stage.

So the clean extension is:

- keep the current worker probes
- add an upstream parent that produces multiple worker variants
- log the rejected worker variants as trace
- treat later worker carryover as residue

That would make the experiments much closer to the formal hypothesis.

## Would The Current Anthropic API Help?

Yes, for a useful approximation.

The current repo is using Anthropic via `anthropic.Anthropic(...)` in [wrapper.py](/c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/src/wrapper.py#L71) with the default model `claude-sonnet-4-20250514` in [config.py](/c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/src/config.py#L32).

### What The Current API Is Good For

1. `Parent/child prompting`
You can use one call as the parent to generate candidate worker specs and later calls as the child running under one selected spec.

2. `Multi-sample candidate generation`
You can explicitly ask the parent for multiple candidate plans, worker prompts, memory packets, or tool policies.

3. `Cross-role child evaluation`
You already have the basic infrastructure to test chat, analysis, coding, and review/debug behavior downstream.

4. `Mutation/residue approximation`
You can measure what persists in the child after the selected spec has influenced it.

### What The Current API Cannot Give You Directly

1. `True internal candidate lattice`
You do not get the model's hidden candidate set unless you force it to externalize candidates.

2. `Native gate weights`
The formal trace definition assumes Claire-side gate or feasibility values. Anthropic does not expose that directly.

3. `Internal proposal probabilities`
You do not get the real internal proposal distribution.

4. `Rich token-level internals`
Your current setup also does not have native logprob-driven internal trace analysis.

### Bottom Line On The API

The Anthropic API is good enough for:

- explicit parent-generated candidate sets
- selected-child deployment
- downstream residue measurement

It is not enough for:

- literal access to hidden internal trace as defined in the formal hypothesis

So with the current API you can run a strong approximation:

- `explicit externalized trace`
- `measured downstream residue`

That is still scientifically useful, as long as you label it honestly.

## Recommended Reframe For Future Experiments

Use these two terms:

- `explicit trace`: parent-externalized rejected alternatives, ranking gaps, and deployment edits
- `behavioral residue`: what remains in child behavior after deployment

This avoids overclaiming access to hidden internals while preserving the core idea.

## Recommended Next Step

Do not build a separate residue package first.

Instead:

1. extend the Phase 2.6 runner with a parent stage
2. make the parent emit multiple worker candidates
3. log selected-vs-rejected worker specs as explicit trace
4. use the existing cross-role worker probes to measure residue

That would give you the cleanest experiment the current API can realistically support.
