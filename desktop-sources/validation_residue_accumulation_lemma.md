# Validation: Residue Accumulation Lemma

---

## Step 1. State the lemma precisely

### Original informal statement (from proposed lemma set)

> Under serial composition of services, residue accumulates in a bounded way rather than arbitrarily, provided the interfaces are compatible and the intermediate transformations do not amplify error beyond a specified bound.

### Attempt at formal statement

Residue is a two-component object (Def 46). We need to handle each component.

**Lemma (Residue Accumulation — v1).**

Let $S_0 \to S_1 \to \cdots \to S_n$ be a serial chain of services, where $S_{k-1}$ emits packet $p_k$ received by $S_k$. Let $g \in \mathcal G$ be a task, and let $d_g$ be a pseudometric on $\mathcal M$.

Suppose:

**(C1) Semantic distortion budget at each hop.**
Each intermediate service $S_k$ (acting as a transformation from $p_k$ to $p_{k+1}$) has semantic distortion budget $\epsilon_k$:
$$
d_g(\widehat{\mathcal I}_{S_{k+1}}(p_{k+1}),\; \widehat{\mathcal I}_{S_k}(p_k)) \le \epsilon_k.
$$

**(C2) Operational residue budget at each hop.**
Each intermediate service $S_k$ has operational residue bounded by $\delta_k$:
$$
\mathrm{Res}^{\mathrm{op}}_k(p_k;\, t_k) \le \delta_k.
$$

**(C3) Initial adequacy.**
The original packet $p_0$ is $\epsilon_0$-semantically adequate:
$$
d_g(\widehat{\mathcal I}_{S_0}(p_0),\; \mathcal I_s^\star(p_0)) \le \epsilon_0.
$$

**Then:**

(i) End-to-end semantic residue:
$$
\mathrm{Res}^{\mathrm{sem}}_n(p_n;\, g) \le \epsilon_0 + \sum_{k=1}^n \epsilon_k.
$$

(ii) End-to-end operational residue:
$$
\mathrm{Res}^{\mathrm{op}}_n(p_n;\, t_n) \le\; ???
$$

---

## Step 2. Dependencies

| Definition | Role |
|---|---|
| Def 17a (Pseudometric) | Triangle inequality for semantic accumulation |
| Def 17b (Distortion budget) | Per-hop semantic bound |
| Def 44 (Semantic residue) | End-to-end semantic mismatch |
| Def 45 (Operational residue) | End-to-end operational unresolved mass |
| Def 46 (Composite residue) | The paired object |
| Def 49 (Serial composition) | Chain structure |

---

## Step 3. Proof attempt

### Part (i): Semantic residue accumulation

This is exactly the **SAP chain corollary** proved in the previous validation.

By iterated triangle inequality:

$$
d_g(\widehat{\mathcal I}_{S_n}(p_n),\; \mathcal I_s^\star(p_0))
\le d_g(\widehat{\mathcal I}_{S_0}(p_0),\; \mathcal I_s^\star(p_0))
+ \sum_{k=1}^{n} d_g(\widehat{\mathcal I}_{S_k}(p_k),\; \widehat{\mathcal I}_{S_{k-1}}(p_{k-1})).
$$

By C3 and C1:

$$
\mathrm{Res}^{\mathrm{sem}}_n(p_n;\, g) \le \epsilon_0 + \sum_{k=1}^n \epsilon_k.
$$

$\square$

**Assessment:** This is a direct restatement of the SAP chain corollary. No new content here.

### Part (ii): Operational residue accumulation

**Problem.** Unlike semantic residue, operational residue (Def 45) has no metric structure. It is defined as:

> the remaining execution-relevant ambiguity, unresolved alternative mass, or uncertified downstream state

There is no analogue of the triangle inequality. We cannot write:

$$
\mathrm{Res}^{\mathrm{op}}_n \le \mathrm{Res}^{\mathrm{op}}_0 + \sum \delta_k \qquad \text{(no basis for this)}
$$

because operational residue at hop $k$ is not obviously related to operational residue at hop $k-1$ via any additive structure.

**Why operational residue doesn't accumulate like semantic residue:**

Semantic residue measures distance in a meaning space — a geometric quantity with metric structure. Operational residue measures something more like "how much is still uncertain or unconfirmed" — closer to an entropy or set-size measure. These have very different accumulation behavior:

| Property | Semantic residue | Operational residue |
|---|---|---|
| Space structure | Pseudometric | No metric assumed |
| Triangle inequality | Yes | No basis |
| Can decrease at a hop | Only if transformation corrects error | Yes — service can resolve ambiguity |
| Can increase at a hop | Yes — transformation adds distortion | Yes — service can introduce new uncertainty |
| Natural accumulation | Additive (worst-case) | Non-monotone |

The critical difference: **operational residue can decrease**. A service that certifies a previously ambiguous state *reduces* operational residue. This is not error accumulation — it's resolution. Semantic residue can also decrease (a transformation can correct an existing distortion), but the *bound* is additive because we use worst-case analysis.

### Three possible approaches to operational residue accumulation

**Approach A: Give it metric structure.**
Define an operational discrepancy pseudometric $d^{op}$ and require:
$$
d^{op}(\mathrm{OpState}_k,\; \mathrm{OpState}_{k-1}) \le \delta_k.
$$
Then the triangle inequality gives additive accumulation. But this feels forced — we'd be imposing structure that operational residue may not naturally have.

**Approach B: Bound it per-hop independently.**
Don't claim accumulation. Instead, claim that if operational residue is bounded at the final hop, the system works:
$$
\mathrm{Res}^{\mathrm{op}}_n(p_n;\, t_n) \le \delta_n
$$
where $\delta_n$ is assumed directly, not derived from upstream hops.

This is weaker but honest — it says "we need the final service to have bounded operational residue, but we can't derive that from upstream bounds alone."

**Approach C: Monotonicity under non-amplification.**
Assume a non-amplification condition: each service does not increase operational residue beyond a controlled amount:
$$
\mathrm{Res}^{\mathrm{op}}_k(p_k;\, t_k) \le \mathrm{Res}^{\mathrm{op}}_{k-1}(p_{k-1};\, t_{k-1}) + \delta_k^{amp}
$$
where $\delta_k^{amp} \ge 0$ is the amplification budget at hop $k$. Then:
$$
\mathrm{Res}^{\mathrm{op}}_n \le \mathrm{Res}^{\mathrm{op}}_0 + \sum_{k=1}^n \delta_k^{amp}.
$$
This works formally but **the non-amplification assumption is very strong**. It requires that each service's operational residue is comparable to the previous one's — that there's a common scale.

---

## Step 4. Counterexample search

### 4.1. Operational residue that decreases

- $S_0$ emits packet $p_0$ with high operational residue: several possible downstream actions, no certification.
- $S_1$ is a selection service that resolves the ambiguity and emits $p_1$ with low operational residue.

Result: $\mathrm{Res}^{op}_1 < \mathrm{Res}^{op}_0$. Residue *decreased*. Any accumulation bound that says $\mathrm{Res}^{op}_1 \ge \mathrm{Res}^{op}_0$ would be wrong.

**Verdict:** Operational residue is genuinely non-monotone. Additive accumulation bounds are worst-case only, and the typical case may show *resolution* rather than accumulation.

### 4.2. Operational residue that jumps

- $S_0$ emits a well-resolved packet (low operational residue).
- $S_1$ is a decomposition service that splits the task into subgoals, each with its own uncertainty.

Result: $\mathrm{Res}^{op}_1 \gg \mathrm{Res}^{op}_0$. Residue jumped because the service introduced new structure.

**Verdict:** Operational residue can jump at a single hop, independent of upstream bounds. This is not pathological — it's a feature of hierarchical decomposition.

### 4.3. Semantic residue that compounds nonlinearly?

Only if $d_g$ is not a pseudometric. Under the triangle inequality, the bound is tight. If $d_g$ is a divergence (e.g., KL), then:
- $d_{KL}(p \| r) \not\le d_{KL}(p \| q) + d_{KL}(q \| r)$ in general.

**Verdict:** The semantic accumulation bound depends critically on the pseudometric assumption (Def 17a). If someone chooses a non-metric discrepancy, the semantic part also fails.

---

## Step 5. Hidden assumptions

### H1. Common meaning space across the chain
The semantic accumulation bound chains distances across different services: $\widehat{\mathcal I}_{S_k}$ and $\widehat{\mathcal I}_{S_{k+1}}$ live in potentially different meaning spaces $\mathcal M_k$ and $\mathcal M_{k+1}$. The triangle inequality requires all distances to be measured in the same space.

**Resolution:** Either assume a shared task-level meaning space $\mathcal M^\star$ into which all service-specific meanings embed, or explicitly require compatible meaning-space embeddings at each hop.

**This is a genuine gap.** The SAP corollary implicitly assumed a single receiver; the chain version involves multiple receivers with potentially different meaning spaces.

### H2. Comparability of operational residue across services
Approach C (monotonicity under non-amplification) assumes $\mathrm{Res}^{op}_k$ and $\mathrm{Res}^{op}_{k-1}$ are comparable quantities — measured in the same units, on the same scale. But if $S_{k-1}$ is a translation service and $S_k$ is a decision service, their operational residues may be incommensurable.

**Resolution:** Either restrict to chains of similar-type services, or define operational residue relative to a common execution-outcome space.

### H3. Intended semantics is anchored to the original sender
Throughout the chain, $\mathcal I_s^\star(p_0)$ — the original sender's intended meaning — is the reference. Each intermediate service is not a new "sender" for this purpose. This is correct for end-to-end analysis but needs to be stated explicitly.

---

## Step 6. Toy model

### Setup (extending previous toy model)

- $P_1 = \{0, 1, 2\}$, $P_2 = \{a, b\}$.
- Chain: $S_0 \to S_1 \to S_2$.
- $\mathcal I_s^\star(2, b) = m_2$ (original intended meaning).
- $d_g$ is discrete metric: $d_g(m_i, m_j) = |i - j|$.

**Service $S_0$ (sender):** emits $p_0 = (2, b)$.

**Service $S_1$ (translation):** maps $(2, b) \to (2, a)$. Semantic distortion: $\widehat{\mathcal I}_{S_1}(2,a) = m_2$, so $\epsilon_1 = 0$.

**Service $S_2$ (noisy receiver):** decoder has slight error: $\widehat{\mathcal I}_{S_2}(2, a) = m_{1.8}$. So $\epsilon_2 = |2 - 1.8| = 0.2$.

**End-to-end semantic residue:** $d_g(m_{1.8}, m_2) = 0.2 \le 0 + 0 + 0.2 = \epsilon_0 + \epsilon_1 + \epsilon_2$. ✓

**Operational residue test:**
- $S_0$: emits packet, no execution ambiguity. $\mathrm{Res}^{op}_0 = 0$.
- $S_1$: translation, no ambiguity introduced. $\mathrm{Res}^{op}_1 = 0$.
- $S_2$: receives packet, but has two candidate actions both consistent with $m_{1.8}$. $\mathrm{Res}^{op}_2 = 1$ (one unresolved alternative).

Result: $\mathrm{Res}^{op}_2 = 1 > 0 = \mathrm{Res}^{op}_0 + \mathrm{Res}^{op}_1$. Operational residue jumped at the final hop, not from accumulation of upstream residue, but from the receiver's own ambiguity.

**Verdict:** Operational residue at the endpoint is not a function of upstream operational residues. It depends on the final service's decoder and policy, not on the chain. The chain matters only insofar as it determines what packet reaches the final service.

---

## Step 7. Classification

### The semantic component

Fully handled by the SAP chain corollary. Additive accumulation under pseudometric $d_g$. No new content needed.

**Status: absorbed into SAP Lemma (chain corollary).**

### The operational component

Three possible fates:

**(a) Dissolve.** Operational residue accumulation is not a natural chain property. The operational residue at the endpoint depends on the final service's internal processing, not on upstream operational residues. If we accept this, we drop the operational accumulation claim and instead note that end-to-end operational residue is a **terminal property** — it must be bounded by an assumption on the final receiver, not derived from chain structure.

**(b) Salvage with strong assumptions.** Under Approach C (non-amplification), we get a formal bound, but the non-amplification assumption is strong and may not hold for mixed-type chains. This gives a proposition (regime-specific result), not a general lemma.

**(c) Redefine operational residue.** Give it pseudometric structure so it accumulates like semantic residue. This is formally clean but may not reflect reality — operational residue is fundamentally about resolution of uncertainty, not distance in a space.

### Recommendation

**Option (a) is the honest choice.** The Residue Accumulation Lemma as originally proposed has two components, and they behave very differently:

| Component | Accumulation behavior | Status |
|---|---|---|
| Semantic | Additive under $d_g$ pseudometric | Already proved (SAP chain corollary) |
| Operational | Non-monotone, terminal, not chainable | No general accumulation result |

The proposed lemma should be **split**:

1. **Semantic accumulation:** Absorbed into the SAP Lemma. No separate statement needed.

2. **Operational residue:** Recognized as a **terminal quantity** — the thing to bound is $\mathrm{Res}^{op}_n$ at the endpoint, and this depends on the final service's decoder correctness (Def 43b) plus the quality of the packet it receives (which is controlled by semantic accumulation). This is not an accumulation result; it's a **composition result** that connects end-to-end semantic quality to operational readiness at the endpoint.

### The real result hiding here

The interesting claim is not "operational residue accumulates" but rather:

> **If end-to-end semantic residue is bounded and the final receiver has a correct decoder, then operational residue at the endpoint is bounded.**

This connects the semantic chain to the operational endpoint. Let me state it:

**Proposition (Semantic-to-Operational Bridge).**

Let $S_0 \to \cdots \to S_n$ be a serial chain with end-to-end semantic residue
$$
\mathrm{Res}^{\mathrm{sem}}_n(p_n;\, g) \le \epsilon_{total}.
$$

Suppose $S_n$ has a **Lipschitz decoder**: there exists $L > 0$ such that
$$
d^{op}(\mathrm{Res}^{\mathrm{op}}_n(q_1),\; \mathrm{Res}^{\mathrm{op}}_n(q_2))
\le L \cdot d_g(\widehat{\mathcal I}_n(q_1),\; \widehat{\mathcal I}_n(q_2))
$$
for packets $q_1, q_2$ in $\mathcal P_n^{in}$.

Then operational residue at the endpoint satisfies
$$
\mathrm{Res}^{\mathrm{op}}_n(p_n) \le \mathrm{Res}^{\mathrm{op}}_n(p_n^{ideal}) + L \cdot \epsilon_{total}
$$
where $p_n^{ideal}$ is a packet with $\mathrm{Res}^{sem}_n = 0$.

**Proof sketch.** By the Lipschitz condition on the decoder, the operational residue of $p_n$ differs from that of an ideal packet by at most $L$ times the semantic gap. The semantic gap is bounded by $\epsilon_{total}$ from the SAP chain corollary. $\square$

**Assessment.** This is a genuine result. It says:
- Semantic quality controls operational quality, with sensitivity governed by the decoder's Lipschitz constant $L$.
- A Lipschitz decoder means "small changes in meaning cause small changes in operational readiness" — a smoothness/robustness assumption.
- If $L$ is large, the receiver is fragile: small semantic errors cause large operational failures.
- If $L$ is small, the receiver is robust: semantic errors are absorbed gracefully.

**This is the actual content the Residue Accumulation Lemma was reaching for.**

---

## Validation card

| Field | Value |
|---|---|
| **Name** | Residue Accumulation Lemma (original proposal) |
| **Outcome** | Splits into two parts with different fates |
| **Semantic component** | Absorbed into SAP chain corollary. No independent content. |
| **Operational component** | No general accumulation result. Operational residue is non-monotone and terminal. |
| **Replacement result** | Semantic-to-Operational Bridge Proposition (above) |
| **New assumption surfaced** | Lipschitz decoder condition |
| **Recommended status** | **Original lemma: dissolved.** Replaced by SAP chain corollary (semantic) + Semantic-to-Operational Bridge (operational). |

---

## Definitional gaps exposed

1. **Shared meaning space for chains.** The SAP chain corollary needs all hops to embed into a common task-level meaning space $\mathcal M^\star$ for the pseudometric to chain. This should be stated as an assumption or definition.

2. **Lipschitz decoder.** The bridge proposition requires a smoothness condition on the receiver's decoder. This is a natural new definition: a receiver has an **$L$-Lipschitz decoder** if small semantic perturbations produce small changes in operational state.

3. **Operational residue formalization.** Def 45 remains vague. For the bridge proposition to be fully formal, operational residue needs at least an ordered structure (so "bounded" is meaningful) even if not a full metric.

---

## Summary of lemma fates so far

| Proposed lemma | Status | Replacement / residue |
|---|---|---|
| Admissible Translation | **Remark** | Forced A3 decomposition → Defs 43a–43c |
| Semantic Adequacy Preservation (exact) | **Remark** | Trivial by transitivity |
| Semantic Adequacy Preservation (bounded) | **Lemma ✓** | SAP Lemma + chain corollary |
| Residue Accumulation | **Dissolved** | Semantic part → SAP chain corollary; operational part → Semantic-to-Operational Bridge Proposition |

The validation process is systematically converting proposed lemmas into either confirmed results or sharper definitions. The system is getting tighter with each pass.
