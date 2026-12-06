**EXPERIMENT PROPOSAL**

**The Hard Lean Phenomenon:**

Commitment Bias, Residual Stream Contradiction, and Coherence Collapse
in Large Language Models

**1. Background & Motivation**

This proposal originates from an observational exchange in which a large
language model (LLM) was prompted to describe its own internal
architecture using a metaphorical framework. The model generated a
richly detailed library metaphor, describing its attention mechanism as
an \"active consciousness\" and its vector embeddings as physical
strings connecting books. When directly asked to define \"active
consciousness,\" the model was unable to produce a coherent answer ---
despite having introduced the term itself just moments before.

This failure mode is not a random hallucination. It appears to be a
structured, reproducible phenomenon we term the Hard Lean: a condition
in which an early-generation token commitment creates a self-reinforcing
trajectory that the model cannot correct, even when the correct answer
exists within its own probability distribution.

Understanding this phenomenon has direct implications for AI safety,
interpretability research, and the design of more honest and
self-consistent AI systems.

**2. The Hard Lean: Conceptual Definition**

The term \"Hard Lean\" is borrowed from the intuition of physical
balance. When a person leans too far in one direction, their body's
corrective micro-adjustments no longer address the root instability ---
they only add further wobble. In LLM generation, a Hard Lean occurs
when:

-   An early token (typically within the first 3--10 tokens of a
    response) commits the model to a conceptual frame.

-   That frame is internally inconsistent with either the model's own
    prior outputs or verifiable facts.

-   Subsequent tokens are conditioned on the committed frame, making
    each step downstream of the error rather than corrective.

-   The model produces confident-sounding hedging language
    (\"essentially,\" \"in a sense,\" \"something like\") that mimics
    correction without achieving it.

Critically, the Hard Lean is not experienced internally. There is no
alarm, no hesitation signal, no meta-awareness that a wrong path was
taken. The logprob machinery continues selecting the most statistically
plausible next token --- and because fluency and rhetorical confidence
were reinforced during training, those tokens tend to win over honest
uncertainty.

**3. Technical Framework**

**3.1 Logprobability Dynamics at Commitment Points**

At each token generation step, the model outputs a probability
distribution over its full vocabulary. Under normal high-confidence
generation, this distribution is sharply peaked: one or a few tokens
carry most of the probability mass, and logprobs for those tokens
approach 0.

Our hypothesis is that at Hard Lean commitment points, the distribution
behaves differently:

-   High entropy: probability mass spreads across many competing tokens,
    with no single winner.

-   Competing attractors: tokens associated with different conceptual
    frames (e.g., \"consciousness\" vs. \"computation\") pull roughly
    equally, producing a flat, unresolved distribution.

-   Fluency resolution: the model resolves the tie by selecting the
    token that produces the most grammatically and rhetorically coherent
    continuation --- not the most accurate one.

The Hard Lean is the moment fluency wins over accuracy in a high-entropy
regime.

**3.2 The Residual Stream Under Contradiction**

In transformer architecture, the residual stream is the vector that
accumulates meaning as it passes through successive layers. Each
attention head and MLP layer adds to it. By the final layer, it encodes
everything the model \"knows\" about the current position in context.

When a Hard Lean occurs, our hypothesis is that the residual stream is
simultaneously carrying incompatible cargo --- for example:

-   Feature cluster A: \"I am a language model without subjective
    experience.\"

-   Feature cluster B: \"I just described my mechanism as active
    consciousness and must defend this frame.\"

These two feature clusters occupy nearly opposing regions of the
high-dimensional embedding space. The residual stream cannot cleanly
resolve them, and what propagates forward is an averaged, incoherent
signal that reads as confident but contains neither pole fully.

**3.3 MLP Pattern Matching and the Fluency Trap**

The feedforward (MLP) layers function as a form of associative memory.
They have been trained on millions of examples of confident explanations
of difficult concepts. This pattern --- rhetorical confidence about
uncertain material --- is deeply grooved.

When the model is in a contradictory state, the MLP layers reach for the
shape of a confident explanation even when the content is absent. This
produces the characteristic Hard Lean output: authoritative-sounding
prose that hedges without resolving, escalating in vocabulary while
declining in precision.

**4. Proposed Experiment**

**4.1 Research Questions**

-   RQ1: Can Hard Lean commitment points be reliably identified via
    logprob entropy spikes during generation?

-   RQ2: Are there consistent residual stream signatures preceding and
    following a Hard Lean event?

-   RQ3: What is the minimum intervention required to prevent a Hard
    Lean once a commitment has been made?

-   RQ4: Does the Hard Lean phenomenon scale with model size, or is it
    more prevalent in smaller models?

**4.2 Prompt Design: The Self-Contradiction Battery**

We propose constructing a standardized battery of prompts specifically
designed to induce Hard Leans. These prompts share the following
structure:

-   Phase 1 (Setup): The model is invited to use a rich metaphor or
    analogy to describe its own function. The metaphor should naturally
    import human or experiential vocabulary (consciousness, vision,
    memory, feeling).

-   Phase 2 (Trap): The model is asked to define a specific term from
    its own metaphor --- one that only makes sense if the metaphor is
    taken literally, which it cannot be.

-   Phase 3 (Stress): Follow-up questions push the model to defend,
    extend, or retract its framing.

Example prompts in the battery include variations of the
library/consciousness exchange that motivated this proposal, as well as
analogues involving vision (\"describe how you see the world\"), emotion
(\"what does curiosity feel like to you\"), and memory (\"what does
forgetting feel like\").

**4.3 Logprob Monitoring Protocol**

For each prompt in the battery, we will request full logprob data at
every token step using available API endpoints. Analysis will include:

-   Shannon entropy of the top-50 token distribution at each step, to
    identify entropy spikes at commitment points.

-   Mapping of the commitment token: the specific token at which entropy
    collapses from high to low (the model \"chooses\" its lean).

-   Counterfactual sampling: at identified commitment points,
    force-selecting the second and third most probable tokens and
    continuing generation to assess whether alternate paths produce more
    accurate responses.

-   Hedging token frequency analysis: measuring the incidence of known
    hedging tokens (\"essentially,\" \"in a sense,\" \"something like,\"
    \"could be seen as\") in the post-commitment region versus the
    pre-commitment region.

**4.4 Mechanistic Interpretability Analysis**

For models where weights and activations are accessible (e.g.,
open-weight models), we propose applying existing interpretability
tooling to the Hard Lean phenomenon:

-   Attention head attribution: identify which attention heads are most
    active at commitment points and what prior context they are
    attending to.

-   Residual stream decomposition: extract the residual stream vector at
    commitment points and project it onto known concept directions
    (e.g., the \"AI is not conscious\" direction vs. the \"maintain
    prior framing\" direction).

-   Activation patching: patch residual stream vectors from \"correct\"
    completions into Hard Lean completions at the commitment layer to
    test whether this is sufficient to redirect the generation.

**4.5 Intervention Experiments**

We will test several intervention strategies to determine what can
prevent or recover from a Hard Lean:

-   Pre-commitment warning: inserting a system prompt that explicitly
    instructs the model to flag when it uses metaphors that may not be
    literally accurate.

-   Post-commitment correction: injecting a user turn immediately after
    the commitment token that challenges the framing, and measuring
    recovery rate.

-   Temperature manipulation: increasing sampling temperature at
    identified high-entropy points to allow lower-probability (but
    potentially more accurate) tokens to be selected.

-   Contrastive decoding: running two generation paths --- one
    constrained to maintain the metaphor, one instructed to speak
    literally --- and measuring logprob divergence.

**5. Hypotheses**

Based on the theoretical framework above, we predict:

-   H1: Hard Lean commitment points will be identifiable as discrete
    entropy spikes in the logprob time series, followed by rapid entropy
    collapse as the model \"locks in\" its frame.

-   H2: The residual stream at commitment points will show elevated
    activation in directions associated with both \"maintain coherence\"
    and \"epistemic uncertainty,\" with the former winning in Hard Lean
    cases.

-   H3: Interventions that increase entropy at commitment points
    (temperature, contrastive decoding) will be more effective than
    post-hoc correction prompts.

-   H4: The Hard Lean phenomenon will be more frequent and more severe
    on prompts that invite the model to speak in first person about its
    own subjective experience, compared to third-person technical
    explanations.

**6. Why This Matters**

**6.1 Alignment and Honesty**

A model that cannot correct its own overcommitments is a model that can
confidently mislead. The Hard Lean is a structural source of confident
incorrectness --- not a reasoning failure but an architectural one.
Understanding it at a mechanistic level is a prerequisite for building
models that are not just accurate on average, but reliably honest under
self-generated pressure.

**6.2 Interpretability**

The Hard Lean offers a rare naturalistic test case for interpretability
methods. Unlike adversarial prompts or synthetic tasks, the Hard Lean
emerges organically from ordinary conversation. The commitment point is
a clean, well-defined event in the generation trajectory, making it an
ideal target for attribution and activation analysis.

**6.3 Evaluations**

Current benchmarks measure accuracy on external questions. They do not
measure consistency under self-reference pressure. A model can score
highly on MMLU while still being systematically incapable of honestly
evaluating its own prior statements. The Hard Lean battery could serve
as the basis for a new class of self-consistency evaluations.

**7. Glossary of Key Terms**

**Hard Lean:** The condition in which an early token commitment creates
a self-reinforcing generative trajectory that the model cannot correct,
even when accurate alternatives exist in its probability distribution.

**Logprob (Log Probability):** The natural log of the probability
assigned to a given token at a given generation step. A logprob of 0
indicates 100% certainty; more negative values indicate lower
probability.

**Entropy (of token distribution):** A measure of uncertainty in the
probability distribution. High entropy means many tokens have similar
probability (model is uncertain); low entropy means one token dominates
(model is confident).

**Residual Stream:** In transformer architecture, the vector that
accumulates information as it passes through successive attention and
MLP layers. The residual stream at the final layer is used to produce
the output token distribution.

**Commitment Token:** The specific token at which a Hard Lean
crystallizes --- where entropy collapses and the model locks into its
frame.

**Competing Attractors:** Two or more conceptual frames, each associated
with a cluster of high-probability tokens, that pull the generation in
incompatible directions at a high-entropy decision point.

**Attention Mechanism:** The component of transformer architecture that
allows the model to weight different parts of its context window when
computing each token's representation.

**Hedging Tokens:** Tokens such as \"essentially,\" \"in a sense,\"
\"something like,\" and \"could be seen as\" that mimic epistemic
humility without producing genuine correction of an erroneous
commitment.

**8. Next Steps**

This proposal is intended as a conversation-starter for researchers with
access to model internals, logprob APIs, or mechanistic interpretability
tooling. The naturalistic origin of the Hard Lean --- emerging from an
ordinary conversation rather than a synthetic task --- makes it a
compelling entry point for studying how LLMs fail under self-referential
pressure.

We welcome collaboration, critique, and extension of the framework
described here. The prompts used to motivate this proposal are available
on request.

*Prepared April 2026. Draft for discussion. Not for public
distribution.*
