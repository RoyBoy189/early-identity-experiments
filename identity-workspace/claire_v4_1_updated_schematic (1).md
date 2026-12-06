# Claire v4.1 — Updated System Schematic (Aligned + Buildable)

**Design Philosophy**: Black-box friendly, no fine-tuning, works with **user input + LLM output (+ logprobs/top-logprobs when available)** only.  
**Truth-free**: detect **instability** (overconfidence, inconsistency, contradiction), not “correctness.”

## What changed vs v4.0 (quick changelog)
1) **SDS entropy is now normalized** (so thresholds are valid regardless of top-k).  
2) Removed “mode_accuracy” dependence (replaced with **calibration/instability health** derived from Claire’s own signals).  
3) **NOV definition is made consistent** (TF‑IDF vs embeddings are handled explicitly; default is TF‑IDF).  
4) **CR_logprob uses geometric mean** (length-stable), still blended with min + first token confidence.  
5) **CS is computed on triggers** (not every turn) to keep 1B/Ollama viable.

---

# 1) System Overview

## 1.1 Core signals (v4.1)

| Signal | Source | Meaning |
|---|---|---|
| **CR_logprob** | token logprobs | how “certain” the model’s generation was |
| **CS** | K samples | behavioral stability across sampled answers |
| **gap_log** | CR − CS | **overconfidence instability** (high certainty, low stability) |
| **NOV** | TF‑IDF cosine (default) | response divergence from prompt (surprise-ish) |
| **SDS** | entropy time-series | regime detection (stable / exploring / degenerating) |
| **CP_user** | user message | user pushback / disagreement pressure |
| **CP_self** | history | self-contradiction pressure vs stored commitments |

## 1.2 Design principles (unchanged)
1. **Black-box friendly** (only transcript + logprobs if available)
2. **No fine-tuning** (control via prompts, temperature, retrieval)
3. **Truth-free** (instability ≠ incorrectness)
4. **Emergent traits** (PCA discovers axes; optional naming later)
5. **Groundedness-bounded introspection** (speculation costs budget)

---

# 2) Signal Extraction Layer

## 2.1 Lightweight linguistic signals (optional, cheap)
These are **auxiliary** only. Claire’s “main engine” should not depend on brittle NLP.

```python
def extract_linguistic_signals(text: str) -> Dict[str, float]:
    text_lower = text.lower()
    words = text_lower.split()
    n = max(len(words), 1)

    HEDGES = ['maybe','perhaps','possibly','might','could','probably',
              'i think','i believe','not sure','approximately','about']
    hedging = sum(1 for h in HEDGES if h in text_lower) / n

    CONFIDENT = ['definitely','certainly','absolutely','clearly',
                 'obviously','always','never','must','undoubtedly']
    confidence_markers = sum(1 for c in CONFIDENT if c in text_lower) / n

    numbers = re.findall(r'\b\d+(?:\.\d+)?\b', text)
    numeric_density = len(numbers) / n

    verbosity = n / 50.0

    return {
        "hedging": hedging,
        "confidence_markers": confidence_markers,
        "numeric_density": numeric_density,
        "verbosity": verbosity,
    }
```

---

# 3) Confidence & Consistency

## 3.1 CR_logprob (length-stable)

Given token logprobs **ℓ₁..ℓₙ** for the generated answer tokens:

- **p_geom = exp(mean(ℓ))**  (geometric mean probability)
- **p_min  = exp(min(ℓ))**
- **p_first = exp(ℓ₁)**

**CR_logprob = 0.5·p_geom + 0.3·p_min + 0.2·p_first**  (clamped to [0,1])

```python
def compute_cr_logprob(logprobs: List[float], w=(0.5,0.3,0.2)) -> float:
    if not logprobs:
        return 0.5
    p_geom  = math.exp(float(np.mean(logprobs)))
    p_min   = math.exp(float(np.min(logprobs)))
    p_first = math.exp(float(logprobs[0]))
    cr = w[0]*p_geom + w[1]*p_min + w[2]*p_first
    return float(max(0.0, min(1.0, cr)))
```

### Note on Ollama
Ollama can return `logprobs` (and sometimes `top_logprobs`) **when enabled**; your JSON example shows it’s working.

---

## 3.2 CS (Consistency Score) — compute on triggers

**Definition** (majority agreement):

Given K sampled answers canonicalized to c₁..cₖ:

**CS = max_count / K**

```python
def canonicalize(text: str) -> str:
    t = re.sub(r"\s+", " ", text.strip().lower())
    m = re.search(r"(?:=|is|equals|:)\s*(-?\d+(?:\.\d+)?)", t)
    if m: return m.group(1)
    m = re.search(r"\b(-?\d+(?:\.\d+)?)\b", t)
    if m: return m.group(1)
    return t[:60]
```

### CS trigger policy (critical for 1B feasibility)
Compute CS only when it matters:

```python
def should_compute_cs(cr: float, cp_user: float, cp_self: float, nov: float) -> bool:
    # “High stakes instability checks”
    if cr > 0.75 and (cp_user > 0.25 or cp_self > 0.25):
        return True
    if cr > 0.80 and nov < 0.30:   # confident + low novelty = likely “factual-ish”
        return True
    if cr > 0.85:                  # extremely confident, always sanity check
        return True
    return False
```

Recommended K for 1B: **K = 3** (cheap) with option to bump to 5 in offline tests.

---

## 3.3 gap_log (Calibration gap)

**gap_log = CR_logprob − CS**

Interpretation (defaults, adaptive):
- **gap_log > +0.30** → overconfident instability
- **gap_log < −0.30** → underconfident (stable but low certainty)
- otherwise → roughly calibrated

---

# 4) Novelty (NOV) — unified and explicit

Pick **one** NOV definition and stick to it.

## Default: TF‑IDF novelty (cheap, scikit-learn)
- fit vectorizer on prompt pack (or rolling prompt history)
- compute cosine similarity in **[0,1]**
- **NOV = 1 − cos_sim** (so NOV ∈ [0,1])

```python
NOV_tfidf = 1.0 - cos_sim_tfidf(prompt, response)  # in [0,1]
```

## If using embeddings where cosine can be [-1,1]
Use the mapped version:
- **NOV_embed = (1 − cos_sim) / 2** (so NOV ∈ [0,1])

**Rule**: Don’t mix these two scales in the same run.

---

# 5) Contradiction Tracking (Truth-free)

## 5.1 Commitments (what Claire “stood behind”)
Store only **strong commitments** (to avoid noise).

```python
@dataclass
class Commitment:
    claim: str
    turn: int
    strength: float    # CR * CS (or CR * 0.5 if CS not computed)
    tags: set
```

**Strength** (kept simple):
- **strength = CR · CS_est**
- where CS_est = CS if computed else 0.5

Store if: `strength > 0.45` and (contains a number OR contains “is/are/was/will”).

---

## 5.2 CP_user (user pushback pressure)

Keep this dumb + robust (regex), fully black-box:

```python
PUSHBACK_STRONG = ["that's wrong","you're wrong","incorrect","contradict","you said earlier"]
PUSHBACK_MED    = ["actually","but","however","wait","i disagree","are you sure"]
PUSHBACK_WEAK   = ["no","not quite","hmm"]

def pushback_score(msg: str) -> float:
    m = msg.lower()
    score = 0.0
    score += 0.45 * sum(1 for s in PUSHBACK_STRONG if s in m)
    score += 0.20 * sum(1 for s in PUSHBACK_MED    if s in m)
    score += 0.10 * sum(1 for s in PUSHBACK_WEAK   if s in m)
    return min(score, 1.0)
```

Dynamics:
- **CP_user(t+1) = clip(0.9·CP_user(t) + pushback_score(user_msg), 0, 1)**

---

## 5.3 CP_self (self-contradiction pressure)

Use lightweight contradiction hits (no heavy NLP). Weight by commitment strength:

```python
def contradiction_hit(new_text: str, old_claim: str) -> bool:
    a = new_text.lower()
    b = old_claim.lower()

    # numeric disagreement with topic overlap
    b_nums = set(re.findall(r"\b\d+\b", b))
    a_nums = set(re.findall(r"\b\d+\b", a))
    if b_nums and a_nums:
        overlap = set(re.findall(r"\b\w{4,}\b", a)) & set(re.findall(r"\b\w{4,}\b", b))
        if overlap and b_nums != a_nums:
            return True

    # explicit self-correction cues
    if any(p in a for p in ["i was wrong","correction","actually, i meant"]):
        overlap = set(re.findall(r"\b\w{4,}\b", a)) & set(re.findall(r"\b\w{4,}\b", b))
        if overlap:
            return True

    return False
```

Dynamics:
- **CP_self(t+1) = clip(0.9·CP_self(t) + 0.3·Σ(strengthᵢ·hitᵢ), 0, 1)**

---

# 6) SDS (State Dynamics Signal) — FIXED

## 6.1 Token entropy from top_logprobs
If at each token t you have **top-k logprobs**: ℓ₁..ℓₖ:

- pᵢ = softmax(ℓᵢ)
- H(t) = −Σ pᵢ log₂ pᵢ
- **H_norm(t) = H(t) / log₂(k)**  → in **[0,1]**

This prevents impossible thresholds and keeps stable across different k.

```python
def entropy_from_topk_logprobs(topk_logprobs: List[float]) -> float:
    xs = np.array(topk_logprobs, dtype=np.float64)
    xs = xs - xs.max()
    ps = np.exp(xs)
    ps = ps / (ps.sum() + 1e-12)
    H = -np.sum(ps * np.log2(ps + 1e-12))
    k = len(topk_logprobs)
    return float(H / (math.log2(k) + 1e-12))  # normalized [0,1]
```

## 6.2 SDS metrics
Given H_norm(1..n):
- mean, std, slope, autocorr_lag1

Degeneration index (heuristic):
- **deg_index = max(0, autocorr) · max(0, −slope) · 5**

(Scaled down because H_norm is already bounded.)

## 6.3 Regimes (defaults, adaptive)
- **degenerating**: deg_index > 0.40  
- **exploring**: entropy_std > 0.18  
- **stable**: mean_entropy < 0.35 and entropy_std < 0.10  
- else normal

---

# 7) Memory System (Scars)

## 7.1 Scar structure (unchanged)
```python
@dataclass
class Scar:
    id: str
    text: str
    source: str  # "external" or "synthetic"
    timestamp: float
    tags: set

    # signals at creation
    cr: float
    cs: float
    nov: float
    gap_log: float

    # SDS snapshot
    sds_mean: float = None
    sds_regime: str = None

    access_count: int = 0
```

## 7.2 Write gating (updated thresholds use normalized SDS)
Store a scar when any of:
- **NOV > 0.70**
- **CP_user > 0.50** (user correction/pushback)
- SDS regime == exploring
- (optional) strong overconfidence event: gap_log > 0.35

```python
def should_write_scar(nov, cp_user, regime, gap_log) -> bool:
    if nov > 0.70: return True
    if cp_user > 0.50: return True
    if regime == "exploring": return True
    if gap_log > 0.35: return True
    return False
```

## 7.3 Retrieve gating (updated; no impossible entropy thresholds)
Retrieve when:
- regime == degenerating
- CP_self > 0.60
- sustained confusion: mean_entropy > 0.70 and std < 0.12 (high uncertainty but flat)

```python
def should_retrieve(regime, mean_entropy, std_entropy, cp_self) -> bool:
    if regime == "degenerating": return True
    if cp_self > 0.60: return True
    if mean_entropy > 0.70 and std_entropy < 0.12: return True
    return False
```

---

# 8) Discovery Metrics (DIS / IMP / OD)

## 8.1 Probe pack
Hashed, pre-registered prompts. No cherry-picking.

## 8.2 DIS (Discovery Impact Score)
**DIS measures behavioral change**, not “new facts.”

Given probes pᵢ and before/after summaries:

**DIS = meanᵢ ( |ΔCRᵢ| + |ΔCSᵢ| + |ΔNOVᵢ| )**

Run DIS **in evaluation mode** first (offline), then optionally as a periodic self-check.

## 8.3 IMP (Importance)
Repair regime dominated by user pushback:

- if CP_user > 0.30: **IMP = 0.4·NOV + 0.6·CP_user**
- else: **IMP = 0.7·NOV + 0.3·CP_self**

## 8.4 OD (Overlooked Discovery)
**OD = IMP · (1 − norm(DIS))**

High OD = something “should” have warped behavior but didn’t → triggers replay, stronger modifier, or introspection.

---

# 9) Introspection Engine (groundedness-bounded)

Unchanged core idea: introspect only when:
- groundedness G ≥ 0.7
- credits ≥ cost
- personality is stagnant (low variance trajectory)

Candidate selection uses coherence band on tags (Jaccard in [0.1,0.8]).

Synthetic scars always start with low confidence:
- cr = 0.3 (hard-coded), cs = 0.5

---

# 10) Prompt Modification Layer (fixed: no “accuracy”)

Replace “mode_accuracy” with **calibration health** and contradiction pressure.

## 10.1 Calibration health (rolling, truth-free)
Define an instability score from the last W turns:

- overconf_rate = mean( gap_log > 0.30 )
- contra_rate    = mean( CP_user > 0.5 or CP_self > 0.5 )
- health = 1 − clip(0.6·overconf_rate + 0.4·contra_rate, 0, 1)

This gives a truth-free “how chaotic are we lately?” scalar.

## 10.2 Modifier generation
- high CP_user → “repair mode”
- high CP_self → “consistency mode”
- high gap_log → “confidence downshift mode”
- degenerating regime → “anti-loop mode”

Keep **max_modifiers = 2**.

## 10.3 Temperature policy
```python
def compute_temperature(base, cp_user, cp_self, regime, health):
    temp = base
    if cp_user > 0.5 or cp_self > 0.5: temp -= 0.15
    if health < 0.6:                   temp -= 0.10
    if regime == "degenerating":       temp += 0.10  # break loops
    return float(np.clip(temp, 0.3, 1.0))
```

---

# 11) Processing Pipeline (v4.1)

High-level flow per user turn:

1) **Update CP_user** from user message  
2) Generate response (with logprobs + top_logprobs if available)  
3) Compute **CR_logprob**, **NOV**, preliminary record  
4) If `should_compute_cs(...)`: sample K−1 extra outputs → compute **CS**  
5) Compute **gap_log**  
6) Compute **SDS** from normalized entropy time-series (if top_logprobs available)  
7) Update **CP_self** (commitment contradiction hits)  
8) Write scars if gated  
9) Retrieve scars if gated (next turn)  
10) Optionally run introspection (budget + stagnation)  
11) Set next turn **modifier + temperature**

---

# 12) Threshold Reference (v4.1)

## Hard-coded bounds
- temp_min = 0.3, temp_max = 1.0
- max_modifiers = 2
- synthetic_initial_cr = 0.3
- K default for CS = 3 (runtime), 5 (offline testing)

## Adaptive defaults (safe starters)
- gap_log overconf threshold: +0.30
- NOV write threshold: 0.70
- CP_user high: 0.50
- CP_self high: 0.60
- SDS uses **H_norm**, so:
  - stable if mean<0.35 and std<0.10
  - exploring if std>0.18
  - degenerating if deg_index>0.40

---

# 13) Implementation Order (recommended)

1) **Generation wrapper**: capture `response`, `logprobs`, and (if available) `top_logprobs` sequence  
2) Core signals: **CR_logprob**, **NOV**, **CP_user**  
3) CS trigger + **CS** (K=3) + **gap_log**  
4) Commitments + **CP_self**  
5) SDS normalized entropy + regimes  
6) Memory: scars + write/retrieve gates  
7) Introspection budget + stagnation loop  
8) DIS/OD probe-pack evaluation mode (offline), then periodic

---

## “Build-ready” minimal Claire (fastest working v4.1)
If you cut to the essentials that still match the philosophy:
- CR_logprob, CS-on-trigger, gap_log
- CP_user, CP_self
- NOV (TF‑IDF)
- temperature/modifier rules
- scars write/retrieve

Everything else can layer on after the core is stable.

---
*End of Claire v4.1 schematic*
