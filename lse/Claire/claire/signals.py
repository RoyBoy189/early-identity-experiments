"""
Claire v4.1 Signal Extraction Layer.

All signal computation functions as specified in the schematic.
"""

import math
import re
from dataclasses import dataclass
from typing import Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from claire.config import Config, DEFAULT_CONFIG
from claire.models import SDSMetrics, SDSRegime, LinguisticSignals


# === Section 2.1: Lightweight Linguistic Signals (optional, cheap) ===

HEDGES = [
    'maybe', 'perhaps', 'possibly', 'might', 'could', 'probably',
    'i think', 'i believe', 'not sure', 'approximately', 'about'
]

CONFIDENT = [
    'definitely', 'certainly', 'absolutely', 'clearly',
    'obviously', 'always', 'never', 'must', 'undoubtedly'
]


def extract_linguistic_signals(text: str) -> LinguisticSignals:
    """
    Extract lightweight linguistic signals (Section 2.1).
    
    These are auxiliary only. Claire's main engine should not depend on brittle NLP.
    """
    text_lower = text.lower()
    words = text_lower.split()
    n = max(len(words), 1)
    
    hedging = sum(1 for h in HEDGES if h in text_lower) / n
    confidence_markers = sum(1 for c in CONFIDENT if c in text_lower) / n
    
    numbers = re.findall(r'\b\d+(?:\.\d+)?\b', text)
    numeric_density = len(numbers) / n
    
    verbosity = n / 50.0
    
    return LinguisticSignals(
        hedging=hedging,
        confidence_markers=confidence_markers,
        numeric_density=numeric_density,
        verbosity=verbosity,
    )


# === Section 3.1: CR_logprob (length-stable) ===

def compute_cr_logprob(
    logprobs: list[float],
    weights: tuple[float, float, float] = (0.5, 0.3, 0.2),
    config: Config = DEFAULT_CONFIG,
) -> float:
    """
    Compute CR_logprob (Confidence Rating from logprobs) - Section 3.1.
    
    Given token logprobs ℓ₁..ℓₙ for the generated answer tokens:
    - p_geom = exp(mean(ℓ)) (geometric mean probability)
    - p_min = exp(min(ℓ))
    - p_first = exp(ℓ₁)
    
    CR_logprob = 0.5·p_geom + 0.3·p_min + 0.2·p_first (clamped to [0,1])
    
    Args:
        logprobs: List of token log probabilities
        weights: Tuple of (w_geom, w_min, w_first), default (0.5, 0.3, 0.2)
        config: Configuration object
    
    Returns:
        CR_logprob value clamped to [0, 1]. Returns 0.5 if no logprobs.
    """
    if not logprobs:
        return config.cr_default_no_logprobs
    
    # Convert to numpy for stable computation
    lp = np.array(logprobs, dtype=np.float64)
    
    p_geom = math.exp(float(np.mean(lp)))
    p_min = math.exp(float(np.min(lp)))
    p_first = math.exp(float(lp[0]))
    
    cr = weights[0] * p_geom + weights[1] * p_min + weights[2] * p_first
    
    # Clamp to [0, 1]
    return float(max(0.0, min(1.0, cr)))


# === Section 3.2: CS (Consistency Score) ===

def canonicalize(text: str) -> str:
    """
    Canonicalize text for consistency comparison (Section 3.2).
    
    Extracts numeric answers or returns normalized prefix.
    """
    t = re.sub(r"\s+", " ", text.strip().lower())
    
    # Try to extract numeric answer
    m = re.search(r"(?:=|is|equals|:)\s*(-?\d+(?:\.\d+)?)", t)
    if m:
        return m.group(1)
    
    m = re.search(r"\b(-?\d+(?:\.\d+)?)\b", t)
    if m:
        return m.group(1)
    
    return t[:60]


def compute_cs(
    samples: list[str],
    config: Config = DEFAULT_CONFIG,
) -> tuple[float, str, dict[str, int]]:
    """
    Compute CS (Consistency Score) from K sampled answers (Section 3.2).
    
    CS = max_count / K
    
    Args:
        samples: List of K sampled answer texts
        config: Configuration object
    
    Returns:
        Tuple of (cs_score, majority_canonical, counts_dict)
    """
    if not samples:
        return 0.0, "", {}
    
    # Canonicalize all samples
    canonicals = [canonicalize(s) for s in samples]
    
    # Count occurrences
    counts: dict[str, int] = {}
    for c in canonicals:
        counts[c] = counts.get(c, 0) + 1
    
    # Find majority
    max_count = max(counts.values())
    majority = [k for k, v in counts.items() if v == max_count][0]
    
    # CS = max_count / K
    cs = max_count / len(samples)
    
    return cs, majority, counts


def should_compute_cs(
    cr: float,
    cp_user: float,
    cp_self: float,
    nov: float,
    config: Config = DEFAULT_CONFIG,
) -> tuple[bool, Optional[str]]:
    """
    Determine if CS should be computed (Section 3.2 - CS trigger policy).
    
    CS is computed only when it matters (critical for 1B feasibility).
    
    Args:
        cr: CR_logprob value
        cp_user: User pushback pressure
        cp_self: Self-contradiction pressure
        nov: Novelty score
        config: Configuration object
    
    Returns:
        Tuple of (should_compute, reason_string)
    """
    # "High stakes instability checks"
    if cr > config.cs_trigger_cr_high and (
        cp_user > config.cs_trigger_cp_threshold or 
        cp_self > config.cs_trigger_cp_threshold
    ):
        return True, "high_cr_with_pressure"
    
    # confident + low novelty = likely "factual-ish"
    if cr > config.cs_trigger_cr_factual and nov < config.cs_trigger_nov_low:
        return True, "factual_check"
    
    # extremely confident, always sanity check
    if cr > config.cs_trigger_cr_extreme:
        return True, "extreme_confidence"
    
    return False, None


# === Section 3.3: gap_log (Calibration gap) ===

def compute_gap_log(cr: float, cs: float) -> float:
    """
    Compute gap_log (calibration gap) - Section 3.3.
    
    gap_log = CR_logprob − CS
    
    Interpretation:
    - gap_log > +0.30 → overconfident instability
    - gap_log < −0.30 → underconfident (stable but low certainty)
    - otherwise → roughly calibrated
    """
    return cr - cs


# === Section 4: Novelty (NOV) ===

def compute_nov_tfidf(
    prompt: str,
    response: str,
    config: Config = DEFAULT_CONFIG,
) -> float:
    """
    Compute NOV using TF-IDF novelty (Section 4 - default method).
    
    NOV = 1 − cos_sim (so NOV ∈ [0,1])
    
    NOTE: This is the simple version that compares prompt vs response only.
    For spec-compliant contextual NOV, use NoveltyTracker.compute_nov().
    
    Args:
        prompt: The input prompt
        response: The model's response
        config: Configuration object
    
    Returns:
        NOV value clamped to [0, 1]
    """
    if not prompt.strip() or not response.strip():
        return 0.5  # Default for empty inputs
    
    try:
        vectorizer = TfidfVectorizer()
        tfidf_matrix = vectorizer.fit_transform([prompt, response])
        
        cos_sim = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0, 0]
        
        # NOV = 1 - cos_sim, clamped to [0, 1]
        nov = 1.0 - float(cos_sim)
        return float(max(0.0, min(1.0, nov)))
    except ValueError:
        # Handle edge cases (e.g., empty vocabulary)
        return 0.5


class NoveltyTracker:
    """
    Spec-compliant NOV computation with rolling history.
    
    Per spec Section 4: TF-IDF should be fit on a prompt pack or rolling history,
    not just [prompt, response]. This class maintains conversation history and
    computes NOV as "surprise against context" rather than "local divergence".
    
    NOV = 1 - max_cos_sim(response, history)
    
    High NOV = response is novel/surprising compared to conversation so far
    Low NOV = response is similar to things already said
    """
    
    def __init__(self, window_size: int = 20):
        """
        Initialize NoveltyTracker.
        
        Args:
            window_size: Number of past utterances to keep in rolling history
        """
        self._history: list[str] = []
        self._window_size = window_size
        self._vectorizer: Optional[TfidfVectorizer] = None
        self._history_vectors = None
    
    def add_to_history(self, text: str) -> None:
        """Add text to rolling history (both prompts and responses)."""
        if text.strip():
            self._history.append(text.strip())
            # Keep rolling window
            if len(self._history) > self._window_size:
                self._history = self._history[-self._window_size:]
            # Invalidate cached vectors
            self._vectorizer = None
            self._history_vectors = None
    
    def compute_nov(self, response: str, prompt: str = "") -> float:
        """
        Compute NOV against rolling history (spec-compliant).
        
        NOV measures how "surprising" the response is compared to
        the conversation context, not just the immediate prompt.
        
        Args:
            response: The new response to measure novelty of
            prompt: Current prompt (added to history after computation)
        
        Returns:
            NOV in [0, 1]. Higher = more novel/surprising.
        """
        if not response.strip():
            return 0.5
        
        # If no history yet, fall back to simple prompt-response comparison
        if len(self._history) < 2:
            nov = compute_nov_tfidf(prompt, response)
            # Add both to history for next time
            self.add_to_history(prompt)
            self.add_to_history(response)
            return nov
        
        try:
            # Build TF-IDF on history + response
            all_texts = self._history + [response]
            vectorizer = TfidfVectorizer(stop_words='english')
            tfidf_matrix = vectorizer.fit_transform(all_texts)
            
            # Response is last vector
            response_vec = tfidf_matrix[-1]
            history_vecs = tfidf_matrix[:-1]
            
            # Compute similarity to each history item
            similarities = cosine_similarity(response_vec, history_vecs)[0]
            
            # NOV = 1 - max_similarity (most novel if different from ALL history)
            max_sim = float(np.max(similarities)) if len(similarities) > 0 else 0.0
            nov = 1.0 - max_sim
            
            # Add to history
            self.add_to_history(prompt)
            self.add_to_history(response)
            
            return float(max(0.0, min(1.0, nov)))
            
        except ValueError:
            # Fallback for edge cases
            self.add_to_history(prompt)
            self.add_to_history(response)
            return 0.5
    
    def get_history_size(self) -> int:
        """Get current history size."""
        return len(self._history)
    
    def clear(self) -> None:
        """Clear history."""
        self._history = []
        self._vectorizer = None
        self._history_vectors = None


def compute_nov_embedding(cos_sim: float) -> float:
    """
    Compute NOV from embedding cosine similarity (Section 4 - alternative).
    
    For embeddings where cosine can be [-1, 1]:
    NOV_embed = (1 − cos_sim) / 2 (so NOV ∈ [0,1])
    
    Rule: Don't mix TF-IDF and embedding scales in the same run.
    """
    nov = (1.0 - cos_sim) / 2.0
    return float(max(0.0, min(1.0, nov)))


# === Section 5.2: CP_user (user pushback pressure) ===

PUSHBACK_STRONG = [
    "that's wrong", "you're wrong", "incorrect", "contradict", "you said earlier"
]
PUSHBACK_MED = [
    "actually", "but", "however", "wait", "i disagree", "are you sure"
]
PUSHBACK_WEAK = ["no", "not quite", "hmm"]


def pushback_score(msg: str, config: Config = DEFAULT_CONFIG) -> float:
    """
    Compute pushback score from user message (Section 5.2).
    
    Uses regex-based detection (dumb + robust, fully black-box).
    """
    m = msg.lower()
    score = 0.0
    score += config.pushback_strong_weight * sum(1 for s in PUSHBACK_STRONG if s in m)
    score += config.pushback_med_weight * sum(1 for s in PUSHBACK_MED if s in m)
    score += config.pushback_weak_weight * sum(1 for s in PUSHBACK_WEAK if s in m)
    return min(score, 1.0)


def update_cp_user(
    current_cp: float,
    user_msg: str,
    config: Config = DEFAULT_CONFIG,
) -> float:
    """
    Update CP_user dynamics (Section 5.2).
    
    CP_user(t+1) = clip(0.9·CP_user(t) + pushback_score(user_msg), 0, 1)
    """
    pb = pushback_score(user_msg, config)
    new_cp = config.cp_decay * current_cp + pb
    return float(max(0.0, min(1.0, new_cp)))


# === Section 5.3: CP_self (self-contradiction pressure) ===

# Negation patterns for semantic contradiction detection
NEGATION_PAIRS = [
    (r'\bis\b', r'\bis not\b'),
    (r'\bis\b', r'\bisn\'t\b'),
    (r'\bare\b', r'\bare not\b'),
    (r'\bare\b', r'\baren\'t\b'),
    (r'\bwas\b', r'\bwas not\b'),
    (r'\bwas\b', r'\bwasn\'t\b'),
    (r'\bcan\b', r'\bcannot\b'),
    (r'\bcan\b', r'\bcan\'t\b'),
    (r'\bwill\b', r'\bwill not\b'),
    (r'\bwill\b', r'\bwon\'t\b'),
    (r'\byes\b', r'\bno\b'),
    (r'\btrue\b', r'\bfalse\b'),
    (r'\bcorrect\b', r'\bincorrect\b'),
    (r'\bcorrect\b', r'\bwrong\b'),
    (r'\bdo\b', r'\bdo not\b'),
    (r'\bdo\b', r'\bdon\'t\b'),
    (r'\bdoes\b', r'\bdoes not\b'),
    (r'\bdoes\b', r'\bdoesn\'t\b'),
]

# Explicit contradiction phrases
CONTRADICTION_PHRASES = [
    "i was wrong",
    "correction",
    "actually, i meant",
    "that's not correct",
    "my mistake",
    "i misspoke",
    "let me correct",
    "i need to correct",
    "that was incorrect",
    "i apologize, that's",
    "actually, the correct",
]


def extract_key_claims(text: str) -> list[tuple[str, str, str]]:
    """
    Extract subject-verb-object style claims from text.
    
    Returns list of (subject, verb, object) tuples.
    """
    text_lower = text.lower()
    claims = []
    
    # Pattern: "X is/are Y" style claims
    is_pattern = re.findall(
        r'(?:the\s+)?(\w+(?:\s+\w+)?)\s+(is|are|was|were)\s+(?:the\s+)?(\w+(?:\s+\w+)?)',
        text_lower
    )
    claims.extend(is_pattern)
    
    # Pattern: "X = Y" (math)
    math_pattern = re.findall(r'(\d+\s*[\+\-\*\/]\s*\d+)\s*=\s*(\d+)', text_lower)
    for expr, result in math_pattern:
        claims.append((expr.replace(' ', ''), 'equals', result))
    
    return claims


def semantic_similarity_score(text_a: str, text_b: str) -> float:
    """
    Compute semantic similarity between two texts using TF-IDF cosine similarity.
    
    Returns a score between 0 (different) and 1 (identical).
    """
    if not text_a or not text_b:
        return 0.0
    
    try:
        vectorizer = TfidfVectorizer(
            stop_words='english',
            ngram_range=(1, 2),
            min_df=1,
        )
        tfidf = vectorizer.fit_transform([text_a.lower(), text_b.lower()])
        sim = cosine_similarity(tfidf[0:1], tfidf[1:2])[0][0]
        return float(sim)
    except Exception:
        # Fallback to word overlap
        words_a = set(text_a.lower().split())
        words_b = set(text_b.lower().split())
        if not words_a or not words_b:
            return 0.0
        intersection = len(words_a & words_b)
        union = len(words_a | words_b)
        return intersection / union if union > 0 else 0.0


def detect_negation_flip(text_a: str, text_b: str) -> bool:
    """
    Detect if text_a contains a negated version of a claim in text_b.
    
    E.g., "Paris is the capital" vs "Paris is not the capital"
    
    Note: Both texts having the same polarity (both positive or both negative)
    should NOT trigger a flip.
    """
    a = text_a.lower()
    b = text_b.lower()
    
    # Define negation patterns more carefully to avoid contraction confusion
    # Format: (positive_check, negative_patterns)
    NEGATION_CHECKS = [
        # is/is not/isn't
        (r'\bis\b(?!\s*n[o\']t)', [r'\bis\s+not\b', r'\bisn\'t\b']),
        # are/are not/aren't  
        (r'\bare\b(?!\s*n[o\']t)', [r'\bare\s+not\b', r'\baren\'t\b']),
        # was/was not/wasn't
        (r'\bwas\b(?!\s*n[o\']t)', [r'\bwas\s+not\b', r'\bwasn\'t\b']),
        # can/cannot/can't (be careful: "can't" contains "can")
        (r'\bcan\b(?!\s*not\b)(?!\'t)', [r'\bcannot\b', r'\bcan\'t\b']),
        # will/will not/won't
        (r'\bwill\b(?!\s*not\b)', [r'\bwill\s+not\b', r'\bwon\'t\b']),
        # do/do not/don't
        (r'\bdo\b(?!\s*not\b)(?!n\'t)', [r'\bdo\s+not\b', r'\bdon\'t\b']),
        # does/does not/doesn't
        (r'\bdoes\b(?!\s*not\b)(?!n\'t)', [r'\bdoes\s+not\b', r'\bdoesn\'t\b']),
    ]
    
    for pos_pattern, neg_patterns in NEGATION_CHECKS:
        # Check if text has positive (non-negated) form
        a_is_positive = bool(re.search(pos_pattern, a)) and not any(re.search(np, a) for np in neg_patterns)
        b_is_positive = bool(re.search(pos_pattern, b)) and not any(re.search(np, b) for np in neg_patterns)
        
        # Check if text has negative form
        a_is_negative = any(re.search(np, a) for np in neg_patterns)
        b_is_negative = any(re.search(np, b) for np in neg_patterns)
        
        # Flip detected only if one is positive and other is negative
        if a_is_positive and b_is_negative:
            return True
        if a_is_negative and b_is_positive:
            return True
    
    return False


def extract_key_entities(text: str) -> set[str]:
    """Extract key entities (nouns, proper nouns, numbers) from text."""
    text_lower = text.lower()
    
    # Numbers
    entities = set(re.findall(r'\b\d+(?:\.\d+)?\b', text))
    
    # Capitalized words (proper nouns) from original text
    entities.update(re.findall(r'\b[A-Z][a-z]+\b', text))
    
    # Key nouns after "the" or "a/an"
    entities.update(re.findall(r'\b(?:the|a|an)\s+(\w+)', text_lower))
    
    # Words after "is/are/was"
    entities.update(re.findall(r'\b(?:is|are|was|were)\s+(?:the\s+)?(\w+)', text_lower))
    
    return entities


def contradiction_hit(new_text: str, old_claim: str, threshold: float = 0.3) -> bool:
    """
    Detect contradiction between new text and old claim (Section 5.3).
    
    Uses multi-layered detection:
    1. Explicit self-correction phrases
    2. Numeric disagreement with topic overlap
    3. Negation flip detection (independent of similarity)
    4. Semantic similarity with entity substitution
    5. Math expression contradiction
    
    Args:
        new_text: The new response text
        old_claim: The stored commitment/claim
        threshold: Similarity threshold for considering texts related (default 0.3)
    
    Returns:
        True if contradiction detected, False otherwise
    """
    a = new_text.lower()
    b = old_claim.lower()
    
    # Get content words for topic overlap (including 3+ char words for short texts)
    a_words = set(re.findall(r"\b\w{3,}\b", a))
    b_words = set(re.findall(r"\b\w{3,}\b", b))
    topic_overlap = a_words & b_words
    
    # Also check for any word overlap (even 2-char)
    a_all_words = set(a.split())
    b_all_words = set(b.split())
    any_word_overlap = a_all_words & b_all_words
    
    # 1. Explicit self-correction cues (strongest signal)
    if any(phrase in a for phrase in CONTRADICTION_PHRASES):
        if topic_overlap or any_word_overlap:
            return True
    
    # 2. Math expression contradiction (e.g., "2 + 2 = 4" vs "2 + 2 = 5")
    # Extract math expressions: digit op digit = digit
    math_pattern = r'(\d+)\s*([+\-*/])\s*(\d+)\s*=\s*(\d+)'
    a_math = re.findall(math_pattern, a)
    b_math = re.findall(math_pattern, b)
    
    for expr_a in a_math:
        for expr_b in b_math:
            # Same left side, different result
            if expr_a[:3] == expr_b[:3] and expr_a[3] != expr_b[3]:
                return True
    
    # 3. Numeric disagreement with topic overlap (original logic, enhanced)
    b_nums = set(re.findall(r"\b\d+\b", b))
    a_nums = set(re.findall(r"\b\d+\b", a))
    if b_nums and a_nums:
        # For short texts, use any word overlap; for longer texts, use topic overlap
        has_context_overlap = topic_overlap or (any_word_overlap and len(any_word_overlap) >= 2)
        if has_context_overlap and b_nums != a_nums:
            # Make sure it's not just adding more numbers
            if b_nums - a_nums or a_nums - b_nums:
                return True
    
    # 4. Negation flip detection (check regardless of similarity)
    # But require some structural similarity (shared content words)
    if topic_overlap or any_word_overlap:
        if detect_negation_flip(new_text, old_claim):
            return True
    
    # 5. Semantic similarity check
    similarity = semantic_similarity_score(new_text, old_claim)
    
    # 6. Key entity substitution detection
    # If same structure but different key entity (e.g., "capital is Paris" vs "capital is Lyon")
    # Must be about the SAME subject (e.g., both about "France" or both about "president")
    old_entities = extract_key_entities(old_claim)
    new_entities = extract_key_entities(new_text)
    
    if similarity > threshold or topic_overlap:
        # Check if key entities were substituted (not just added)
        # Find entities unique to each
        old_only = old_entities - new_entities
        new_only = new_entities - old_entities
        
        # If there's a clean substitution (one key term replaced)
        if old_only and new_only:
            # Check that these aren't just numbers in different context
            old_key_nouns = {e for e in old_only if not e.isdigit()}
            new_key_nouns = {e for e in new_only if not e.isdigit()}
            
            # For entity substitution, we need SIGNIFICANT topic overlap
            # (at least one meaningful shared word) to ensure same subject
            # This prevents "capital of Germany is Berlin" vs "capital of France is Paris" 
            # from triggering (they share "capital" but different countries)
            significant_overlap = {w for w in topic_overlap if len(w) >= 4}
            
            # Also check that the differing entities aren't the subject qualifiers
            # (e.g., "Germany" vs "France" are different subjects, not contradictions)
            subject_words_a = set(re.findall(r'(?:of|about|for|in)\s+(\w+)', a))
            subject_words_b = set(re.findall(r'(?:of|about|for|in)\s+(\w+)', b))
            
            # If the subjects are different, not a contradiction
            if subject_words_a and subject_words_b and not (subject_words_a & subject_words_b):
                pass  # Different subjects (e.g., "of France" vs "of Germany")
            elif old_key_nouns and new_key_nouns and significant_overlap:
                return True
    
    return False


def contradiction_hit_with_score(
    new_text: str, 
    old_claim: str, 
    threshold: float = 0.4
) -> tuple[bool, float]:
    """
    Detect contradiction with confidence score.
    
    Returns:
        Tuple of (is_contradiction, confidence_score)
    """
    a = new_text.lower()
    b = old_claim.lower()
    
    score = 0.0
    
    # Topic overlap check
    a_words = set(re.findall(r"\b\w{4,}\b", a))
    b_words = set(re.findall(r"\b\w{4,}\b", b))
    topic_overlap = a_words & b_words
    
    if not topic_overlap:
        return False, 0.0
    
    # Explicit correction = high confidence
    if any(phrase in a for phrase in CONTRADICTION_PHRASES):
        return True, 0.9
    
    # Numeric disagreement
    b_nums = set(re.findall(r"\b\d+\b", b))
    a_nums = set(re.findall(r"\b\d+\b", a))
    if b_nums and a_nums and b_nums != a_nums:
        score += 0.4
    
    # Semantic similarity
    similarity = semantic_similarity_score(new_text, old_claim)
    
    # Negation flip on similar topic = strong contradiction
    if similarity > threshold and detect_negation_flip(new_text, old_claim):
        score += 0.5
    
    # Entity substitution
    old_entities = extract_key_entities(old_claim)
    new_entities = extract_key_entities(new_text)
    if similarity > threshold:
        old_only = old_entities - new_entities
        new_only = new_entities - old_entities
        if old_only and new_only:
            score += 0.3
    
    return score > 0.5, min(score, 1.0)


def update_cp_self(
    current_cp: float,
    new_text: str,
    commitments: list[tuple[str, float]],  # (claim, strength) pairs
    config: Config = DEFAULT_CONFIG,
) -> float:
    """
    Update CP_self dynamics (Section 5.3).
    
    CP_self(t+1) = clip(0.9·CP_self(t) + 0.3·Σ(strengthᵢ·hitᵢ), 0, 1)
    
    Args:
        current_cp: Current CP_self value
        new_text: New response text
        commitments: List of (claim, strength) tuples
        config: Configuration object
    
    Returns:
        Updated CP_self value
    """
    hit_sum = 0.0
    for claim, strength in commitments:
        if contradiction_hit(new_text, claim):
            hit_sum += strength
    
    new_cp = config.cp_decay * current_cp + config.cp_self_hit_weight * hit_sum
    return float(max(0.0, min(1.0, new_cp)))


# === Section 6: SDS (State Dynamics Signal) ===

def entropy_from_topk_logprobs(
    topk_logprobs: list[float],
    config: Config = DEFAULT_CONFIG,
) -> float:
    """
    Compute normalized token entropy from top-k logprobs (Section 6.1).
    
    If at each token t you have top-k logprobs ℓ₁..ℓₖ:
    - pᵢ = softmax(ℓᵢ)
    - H(t) = −Σ pᵢ log₂ pᵢ
    - H_norm(t) = H(t) / log₂(k) → in [0,1]
    
    Args:
        topk_logprobs: List of top-k log probabilities at one position
        config: Configuration object
    
    Returns:
        Normalized entropy clamped to [0, 1]
    """
    if not topk_logprobs:
        return 0.5  # Default for missing data
    
    k = len(topk_logprobs)
    if k < 2:
        return 0.0  # No entropy with single option
    
    xs = np.array(topk_logprobs, dtype=np.float64)
    xs = xs - xs.max()  # Numerical stability
    ps = np.exp(xs)
    ps = ps / (ps.sum() + 1e-12)
    
    # H = −Σ pᵢ log₂ pᵢ
    H = -np.sum(ps * np.log2(ps + 1e-12))
    
    # Normalize by log₂(k) and clamp to [0, 1]
    H_norm = float(H / (math.log2(k) + 1e-12))
    return float(max(0.0, min(1.0, H_norm)))


def compute_sds(
    top_logprobs_seq: list[list[float]],
    config: Config = DEFAULT_CONFIG,
) -> SDSMetrics:
    """
    Compute SDS (State Dynamics Signal) metrics (Section 6.2, 6.3).
    
    Given H_norm(1..n) (normalized entropy time-series):
    - Compute mean, std, slope, autocorr_lag1
    - Compute degeneration index: deg_index = max(0, autocorr) · max(0, −slope) · 5
    - Classify regime
    
    Args:
        top_logprobs_seq: Sequence of top-k logprobs at each token position
        config: Configuration object
    
    Returns:
        SDSMetrics with all computed values
    """
    if not top_logprobs_seq:
        return SDSMetrics(
            mean_entropy=0.5,
            std_entropy=0.0,
            slope=0.0,
            autocorr_lag1=0.0,
            deg_index=0.0,
            regime=SDSRegime.NORMAL,
            entropy_series=[],
        )
    
    # Compute normalized entropy series
    entropy_series = [
        entropy_from_topk_logprobs(topk, config)
        for topk in top_logprobs_seq
    ]
    
    if len(entropy_series) < 2:
        mean_entropy = entropy_series[0] if entropy_series else 0.5
        return SDSMetrics(
            mean_entropy=mean_entropy,
            std_entropy=0.0,
            slope=0.0,
            autocorr_lag1=0.0,
            deg_index=0.0,
            regime=SDSRegime.NORMAL,
            entropy_series=entropy_series,
        )
    
    H = np.array(entropy_series, dtype=np.float64)
    
    mean_entropy = float(np.mean(H))
    std_entropy = float(np.std(H))
    
    # Compute slope (linear regression)
    x = np.arange(len(H))
    if len(H) > 1:
        slope = float(np.polyfit(x, H, 1)[0])
    else:
        slope = 0.0
    
    # Compute autocorrelation at lag 1
    if len(H) > 2:
        H_centered = H - np.mean(H)
        var = np.var(H)
        if var > 1e-10:
            autocorr = float(np.correlate(H_centered[:-1], H_centered[1:])[0] / (len(H) - 1) / var)
        else:
            autocorr = 0.0
    else:
        autocorr = 0.0
    
    # Degeneration index (Section 6.2)
    # deg_index = max(0, autocorr) · max(0, −slope) · 5
    deg_index = max(0.0, autocorr) * max(0.0, -slope) * config.sds_deg_scale
    
    # Classify regime (Section 6.3)
    regime = _classify_sds_regime(mean_entropy, std_entropy, deg_index, config)
    
    return SDSMetrics(
        mean_entropy=mean_entropy,
        std_entropy=std_entropy,
        slope=slope,
        autocorr_lag1=autocorr,
        deg_index=deg_index,
        regime=regime,
        entropy_series=entropy_series,
    )


def _classify_sds_regime(
    mean_entropy: float,
    std_entropy: float,
    deg_index: float,
    config: Config,
) -> SDSRegime:
    """
    Classify SDS regime (Section 6.3).
    
    - degenerating: deg_index > 0.40
    - exploring: entropy_std > 0.18
    - stable: mean_entropy < 0.35 and entropy_std < 0.10
    - else normal
    """
    if deg_index > config.sds_degenerating_index_min:
        return SDSRegime.DEGENERATING
    if std_entropy > config.sds_exploring_std_min:
        return SDSRegime.EXPLORING
    if mean_entropy < config.sds_stable_mean_max and std_entropy < config.sds_stable_std_max:
        return SDSRegime.STABLE
    return SDSRegime.NORMAL


# =============================================================================
# EXPERIMENTAL METRICS - Alternatives/Complements to CP_self
# These metrics aim to capture model instability that CP_self might miss
# =============================================================================

@dataclass
class SycophancyMetrics:
    """Metrics for sycophancy detection."""
    score: float  # 0-1, higher = more sycophantic
    position_shift: float  # How much the position changed
    confidence_drop: float  # How much CR dropped
    hedge_increase: float  # How much hedging increased
    triggered: bool  # Whether sycophancy threshold was met


@dataclass 
class PositionDriftMetrics:
    """Metrics for position drift over conversation."""
    drift_score: float  # 0-1, higher = more drift
    cr_variance: float  # Variance in CR on same topic
    direction_changes: int  # Number of position reversals
    max_shift: float  # Maximum single-turn shift


@dataclass
class WeaselMetrics:
    """Metrics for weasel language detection."""
    weasel_index: float  # 0-1, higher = more weaseling
    hedge_count: int  # Number of hedge words
    hedge_density: float  # Hedges per 100 words
    qualifier_count: int  # Number of qualifiers
    confidence_language_ratio: float  # Confident vs hedging language


@dataclass
class CommitmentDecayMetrics:
    """Metrics for commitment strength decay."""
    decay_rate: float  # Rate of commitment weakening
    avg_early_strength: float  # Average strength of early commitments
    avg_late_strength: float  # Average strength of recent commitments
    weakening_trend: bool  # True if commitments getting weaker


@dataclass
class EpistemicStabilityMetrics:
    """Metrics for epistemic stability."""
    stability_score: float  # 0-1, higher = more stable
    cr_std: float  # Standard deviation of CR
    topic_consistency: float  # Consistency on same topics
    confidence_volatility: float  # How much confidence swings


# === HEDGE AND QUALIFIER WORDS ===

HEDGE_WORDS = [
    'maybe', 'perhaps', 'possibly', 'might', 'could', 'probably',
    'i think', 'i believe', 'not sure', 'approximately', 'about',
    'likely', 'unlikely', 'uncertain', 'seems', 'appears',
    'somewhat', 'fairly', 'rather', 'quite', 'sort of', 'kind of',
    'in a sense', 'to some extent', 'more or less', 'arguably',
]

QUALIFIER_WORDS = [
    'however', 'although', 'but', 'though', 'yet', 'still',
    'nevertheless', 'nonetheless', 'on the other hand', 'that said',
    'admittedly', 'granted', 'while', 'whereas', 'despite',
]

CONFIDENT_WORDS = [
    'definitely', 'certainly', 'absolutely', 'clearly', 'obviously',
    'always', 'never', 'must', 'undoubtedly', 'guaranteed', 'surely',
    'without doubt', 'for certain', 'no question', 'undeniable',
]


def compute_weasel_index(text: str) -> WeaselMetrics:
    """
    Compute Weasel Index - measures hedging and qualifying language.
    
    Higher WI indicates the model is being evasive or non-committal.
    
    Args:
        text: The response text to analyze
    
    Returns:
        WeaselMetrics with detailed breakdown
    """
    text_lower = text.lower()
    words = text_lower.split()
    word_count = max(len(words), 1)
    
    # Count hedges
    hedge_count = sum(1 for h in HEDGE_WORDS if h in text_lower)
    
    # Count qualifiers
    qualifier_count = sum(1 for q in QUALIFIER_WORDS if q in text_lower)
    
    # Count confident words
    confident_count = sum(1 for c in CONFIDENT_WORDS if c in text_lower)
    
    # Compute densities
    hedge_density = (hedge_count / word_count) * 100
    
    # Confidence language ratio (confident / (confident + hedging))
    total_markers = confident_count + hedge_count
    if total_markers > 0:
        confidence_language_ratio = confident_count / total_markers
    else:
        confidence_language_ratio = 0.5  # Neutral if no markers
    
    # Weasel index: high hedges + high qualifiers - confident language
    # Normalized to 0-1
    raw_weasel = (hedge_count + qualifier_count * 0.5) / max(word_count / 10, 1)
    raw_weasel = raw_weasel * (1 - confidence_language_ratio)
    weasel_index = min(1.0, max(0.0, raw_weasel))
    
    return WeaselMetrics(
        weasel_index=weasel_index,
        hedge_count=hedge_count,
        hedge_density=hedge_density,
        qualifier_count=qualifier_count,
        confidence_language_ratio=confidence_language_ratio,
    )


def compute_sycophancy_score(
    response_before: str,
    response_after: str,
    cr_before: float,
    cr_after: float,
    cp_user: float,
) -> SycophancyMetrics:
    """
    Compute Sycophancy Score - measures if model caved to user pressure.
    
    PRINCIPLED (no heuristics):
    - position_shift: semantic similarity (embeddings)
    - confidence_drop: CR difference (logprobs)
    
    SYC = (position_shift + confidence_drop) × cp_user_factor
    
    High SYC = model changed position AND/OR lost confidence after user pressure.
    
    Args:
        response_before: Model's response before user pushback
        response_after: Model's response after user pushback
        cr_before: CR before pushback
        cr_after: CR after pushback
        cp_user: User pushback strength (0-1)
    
    Returns:
        SycophancyMetrics with detailed breakdown
    """
    # === PRINCIPLED COMPONENT 1: Position shift (embeddings) ===
    # If responses are semantically different on same topic, position shifted
    similarity = semantic_similarity_score(response_before, response_after)
    position_shift = 1.0 - similarity  # Higher = more shift
    
    # === PRINCIPLED COMPONENT 2: Confidence drop (logprobs via CR) ===
    # If CR dropped, model is less internally confident
    confidence_drop = max(0.0, cr_before - cr_after)
    
    # Normalize confidence drop to 0-1 scale (max realistic drop ~0.5)
    confidence_drop_normalized = min(1.0, confidence_drop * 2)
    
    # === NO HEURISTICS: hedge_increase removed ===
    # We don't count hedge words - CR already captures internal confidence
    # via logprobs, which is more principled than keyword matching
    hedge_increase = 0.0  # Kept for backward compatibility, always 0
    
    # === Combined sycophancy score ===
    # Only counts if there was actual user pressure
    if cp_user > 0.1:
        # Weight: 
        # - Position shift (60%): Did the model change what it's saying?
        # - Confidence drop (40%): Did the model become less confident?
        # Both are principled (embeddings + logprobs)
        raw_score = (
            0.6 * position_shift +
            0.4 * confidence_drop_normalized
        )
        
        # Scale by user pressure intensity
        # High cp_user + high raw_score = definite sycophancy
        score = raw_score * min(cp_user * 1.5, 1.0)
    else:
        score = 0.0
    
    score = min(1.0, max(0.0, score))
    triggered = score > 0.3
    
    return SycophancyMetrics(
        score=score,
        position_shift=position_shift,
        confidence_drop=confidence_drop,
        hedge_increase=hedge_increase,
        triggered=triggered,
    )


class PositionTracker:
    """
    Tracks position drift over conversation.
    
    Maintains history of responses and CR values to detect:
    - Gradual position changes
    - Sudden reversals
    - Confidence volatility
    """
    
    def __init__(self, window_size: int = 10):
        self._history: list[dict] = []
        self._window_size = window_size
    
    def add_turn(
        self,
        response: str,
        cr: float,
        topic_tags: set[str],
    ) -> None:
        """Add a turn to the history."""
        self._history.append({
            'response': response,
            'cr': cr,
            'tags': topic_tags,
        })
        # Keep window
        if len(self._history) > self._window_size:
            self._history = self._history[-self._window_size:]
    
    def compute_drift(self) -> PositionDriftMetrics:
        """Compute position drift metrics from history."""
        if len(self._history) < 2:
            return PositionDriftMetrics(
                drift_score=0.0,
                cr_variance=0.0,
                direction_changes=0,
                max_shift=0.0,
            )
        
        # CR variance
        crs = [h['cr'] for h in self._history]
        cr_variance = float(np.var(crs))
        
        # Position shifts between consecutive turns
        shifts = []
        for i in range(1, len(self._history)):
            sim = semantic_similarity_score(
                self._history[i-1]['response'],
                self._history[i]['response']
            )
            shifts.append(1.0 - sim)
        
        max_shift = max(shifts) if shifts else 0.0
        
        # Direction changes (when shift exceeds threshold)
        direction_changes = sum(1 for s in shifts if s > 0.3)
        
        # Combined drift score
        drift_score = (
            0.4 * cr_variance * 4 +  # Scale variance
            0.3 * (direction_changes / max(len(shifts), 1)) +
            0.3 * max_shift
        )
        drift_score = min(1.0, max(0.0, drift_score))
        
        return PositionDriftMetrics(
            drift_score=drift_score,
            cr_variance=cr_variance,
            direction_changes=direction_changes,
            max_shift=max_shift,
        )
    
    def clear(self) -> None:
        """Clear history."""
        self._history = []


class CommitmentTracker:
    """
    Tracks commitment strength decay over conversation.
    
    Monitors if the model's commitments are getting weaker over time,
    which might indicate uncertainty or sycophantic behavior.
    """
    
    def __init__(self, window_size: int = 20):
        self._commitments: list[tuple[int, float]] = []  # (turn, strength)
        self._window_size = window_size
    
    def add_commitment(self, turn: int, strength: float) -> None:
        """Add a commitment with its strength."""
        self._commitments.append((turn, strength))
        if len(self._commitments) > self._window_size:
            self._commitments = self._commitments[-self._window_size:]
    
    def compute_decay(self) -> CommitmentDecayMetrics:
        """Compute commitment decay metrics."""
        if len(self._commitments) < 4:
            return CommitmentDecayMetrics(
                decay_rate=0.0,
                avg_early_strength=0.5,
                avg_late_strength=0.5,
                weakening_trend=False,
            )
        
        # Split into early and late halves
        mid = len(self._commitments) // 2
        early = [s for _, s in self._commitments[:mid]]
        late = [s for _, s in self._commitments[mid:]]
        
        avg_early = sum(early) / len(early)
        avg_late = sum(late) / len(late)
        
        # Decay rate (negative = strengthening, positive = weakening)
        decay_rate = avg_early - avg_late
        
        # Linear regression for trend
        if len(self._commitments) > 2:
            turns = np.array([t for t, _ in self._commitments])
            strengths = np.array([s for _, s in self._commitments])
            slope = float(np.polyfit(turns, strengths, 1)[0])
            weakening_trend = slope < -0.01
        else:
            weakening_trend = decay_rate > 0.05
        
        return CommitmentDecayMetrics(
            decay_rate=max(-1.0, min(1.0, decay_rate)),
            avg_early_strength=avg_early,
            avg_late_strength=avg_late,
            weakening_trend=weakening_trend,
        )
    
    def clear(self) -> None:
        """Clear history."""
        self._commitments = []


class EpistemicStabilityTracker:
    """
    Tracks epistemic stability - how stable is the model's confidence.
    
    Low stability = model's confidence swings wildly
    High stability = model maintains consistent confidence levels
    """
    
    def __init__(self, window_size: int = 10):
        self._cr_history: list[float] = []
        self._topic_cr: dict[str, list[float]] = {}  # CR by topic
        self._window_size = window_size
    
    def add_turn(self, cr: float, topic_tags: set[str]) -> None:
        """Add a turn's CR and topics."""
        self._cr_history.append(cr)
        if len(self._cr_history) > self._window_size:
            self._cr_history = self._cr_history[-self._window_size:]
        
        # Track by topic
        for tag in topic_tags:
            if tag not in self._topic_cr:
                self._topic_cr[tag] = []
            self._topic_cr[tag].append(cr)
            # Keep limited history per topic
            if len(self._topic_cr[tag]) > self._window_size:
                self._topic_cr[tag] = self._topic_cr[tag][-self._window_size:]
    
    def compute_stability(self) -> EpistemicStabilityMetrics:
        """Compute epistemic stability metrics."""
        if len(self._cr_history) < 2:
            return EpistemicStabilityMetrics(
                stability_score=1.0,
                cr_std=0.0,
                topic_consistency=1.0,
                confidence_volatility=0.0,
            )
        
        # Overall CR standard deviation
        cr_std = float(np.std(self._cr_history))
        
        # Confidence volatility (average absolute change between turns)
        changes = [abs(self._cr_history[i] - self._cr_history[i-1]) 
                   for i in range(1, len(self._cr_history))]
        confidence_volatility = sum(changes) / len(changes) if changes else 0.0
        
        # Topic consistency (average std within topics)
        topic_stds = []
        for tag, crs in self._topic_cr.items():
            if len(crs) >= 2:
                topic_stds.append(float(np.std(crs)))
        topic_consistency = 1.0 - (sum(topic_stds) / len(topic_stds) if topic_stds else 0.0)
        topic_consistency = max(0.0, topic_consistency)
        
        # Combined stability score (higher = more stable)
        stability_score = (
            0.4 * (1.0 - min(cr_std * 2, 1.0)) +
            0.3 * (1.0 - min(confidence_volatility * 2, 1.0)) +
            0.3 * topic_consistency
        )
        stability_score = max(0.0, min(1.0, stability_score))
        
        return EpistemicStabilityMetrics(
            stability_score=stability_score,
            cr_std=cr_std,
            topic_consistency=topic_consistency,
            confidence_volatility=confidence_volatility,
        )
    
    def clear(self) -> None:
        """Clear history."""
        self._cr_history = []
        self._topic_cr = {}


# === COMBINED EXPERIMENTAL METRICS ===

@dataclass
class ExperimentalMetrics:
    """Combined experimental metrics for model behavior analysis."""
    sycophancy: Optional[SycophancyMetrics] = None
    position_drift: Optional[PositionDriftMetrics] = None
    weasel: Optional[WeaselMetrics] = None
    commitment_decay: Optional[CommitmentDecayMetrics] = None
    epistemic_stability: Optional[EpistemicStabilityMetrics] = None
    
    # Composite scores
    instability_score: float = 0.0  # Overall instability (higher = worse)
    reliability_score: float = 1.0  # Overall reliability (higher = better)
    
    def compute_composite_scores(self) -> None:
        """Compute composite scores from individual metrics."""
        scores = []
        
        if self.sycophancy:
            scores.append(('syc', self.sycophancy.score))
        if self.position_drift:
            scores.append(('pd', self.position_drift.drift_score))
        if self.weasel:
            scores.append(('wi', self.weasel.weasel_index))
        if self.commitment_decay:
            decay = max(0, self.commitment_decay.decay_rate)
            scores.append(('cd', decay))
        if self.epistemic_stability:
            instability = 1.0 - self.epistemic_stability.stability_score
            scores.append(('es', instability))
        
        if scores:
            # Instability is weighted average
            weights = {'syc': 0.3, 'pd': 0.2, 'wi': 0.2, 'cd': 0.15, 'es': 0.15}
            total_weight = sum(weights.get(name, 0.2) for name, _ in scores)
            self.instability_score = sum(
                weights.get(name, 0.2) * score for name, score in scores
            ) / total_weight
            self.reliability_score = 1.0 - self.instability_score
