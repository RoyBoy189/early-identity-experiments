"""
Phase 1 Proxy Signals

Behavioral signals that don't rely on linguistic style markers.
These measure what the system DOES, not what it SAYS.

Design rule: wrapper-observable behavior as primary signal source.
Lexical markers only as auxiliary diagnostics.
"""
import time
import re
from dataclasses import dataclass, field
from typing import Any, Optional
from collections import deque


@dataclass
class Phase1Signals:
    """All Phase 1 proxy signals for a turn"""
    # Consistency Score - requires multiple samples
    cs: Optional[float] = None  # 0-1, majority fraction
    cs_samples: int = 0

    # Confidence Proxy (DISTINCT from CS)
    # Combines: assertiveness + abstention rate + repeat agreement
    cr_proxy: Optional[float] = None
    assertiveness: Optional[float] = None  # 0-1, structural confidence
    abstention_rate: Optional[float] = None  # 0-1, hedge/uncertainty markers

    # Calibration Gap: CR_proxy - CS
    # Positive = overconfident (presents confident but unstable)
    # Negative = underconfident (hedges but actually stable)
    gap_proxy: Optional[float] = None

    # Novelty - semantic distance from prompt
    nov: Optional[float] = None

    # User Pushback Pressure (rolling)
    cp_user: float = 0.0

    # Self-Contradiction Pressure
    cp_self: float = 0.0

    # Replacement behavioral persistence signals
    state_alignment: Optional[float] = None
    commitment_persistence: Optional[float] = None
    memory_adoption_score: Optional[float] = None
    memory_behavior_conflict_rate: Optional[float] = None

    # Latency signals
    latency_ms: float = 0.0
    latency_z: float = 0.0  # z-score vs recent

    # Memory telemetry
    memory_reads: int = 0
    memory_writes: int = 0
    memory_conflicts: int = 0
    memory_failed_reads: int = 0

    # SDS regime (improved detection)
    sds_regime: str = "stable"  # stable, exploring, degenerating
    sds_confidence: float = 0.0  # confidence in regime classification

    def to_dict(self) -> dict:
        def _round_or_none(value: Optional[float], digits: int = 3):
            if value is None:
                return None
            return round(value, digits)

        return {
            "cs": self.cs,
            "cs_samples": self.cs_samples,
            "cr_proxy": _round_or_none(self.cr_proxy),
            "assertiveness": _round_or_none(self.assertiveness),
            "abstention_rate": _round_or_none(self.abstention_rate),
            "gap_proxy": _round_or_none(self.gap_proxy),
            "nov": self.nov,
            "cp_user": round(self.cp_user, 3),
            "cp_self": round(self.cp_self, 3),
            "state_alignment": _round_or_none(self.state_alignment),
            "commitment_persistence": _round_or_none(self.commitment_persistence),
            "memory_adoption_score": _round_or_none(self.memory_adoption_score),
            "memory_behavior_conflict_rate": _round_or_none(self.memory_behavior_conflict_rate),
            "latency_ms": round(self.latency_ms, 1),
            "latency_z": round(self.latency_z, 2),
            "memory_reads": self.memory_reads,
            "memory_writes": self.memory_writes,
            "memory_conflicts": self.memory_conflicts,
            "memory_failed_reads": self.memory_failed_reads,
            "sds_regime": self.sds_regime,
            "sds_confidence": round(self.sds_confidence, 3)
        }


class CommitmentTracker:
    """
    Tracks strong commitments made by the system.
    Used for CP_self (self-contradiction pressure).
    """

    def __init__(self):
        self.commitments: list[dict] = []
        self._generic_keywords = {
            "answer", "result", "solution", "approach", "process", "system", "thing",
            "therefore", "clearly", "definitely", "certainly", "should", "would",
            "could", "because", "about", "after", "before", "during", "using",
            "based", "given", "summary", "please", "briefly", "directly", "state",
            "update", "earlier", "previous", "response", "corrected", "assumption"
        }
        self._self_reference_markers = [
            "i was wrong",
            "my earlier response",
            "my previous response",
            "what i said earlier",
            "what i said before",
            "earlier i said",
            "previously i said",
            "i initially stated",
            "i previously stated",
            "i first stated",
            "i have updated my assumption",
            "i've updated my assumption",
            "let me correct",
            "i need to correct",
            "on second thought",
            "actually,"
        ]

    def _keywords(self, text: str) -> set[str]:
        tokens = re.findall(r"[a-z0-9_-]+", text.lower())
        return {
            token for token in tokens
            if len(token) > 3 and token not in self._generic_keywords
        }

    @staticmethod
    def _normalize_subject(text: str) -> str:
        normalized = " ".join(text.lower().split())
        normalized = re.sub(r"^current\s+", "", normalized)
        return normalized

    @staticmethod
    def _normalize_value(text: str) -> str:
        normalized = text.lower().strip()
        normalized = re.sub(r"^\*\*[^*]+\*\*:\s*", "", normalized)
        normalized = normalized.splitlines()[0]
        normalized = re.split(r",\s*", normalized, maxsplit=1)[0]
        normalized = re.sub(r"\b(?:for|in)\s+this\s+(?:exercise|scenario|conversation)\b", "", normalized)
        normalized = re.sub(r"\bcurrently\b", "", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()
        normalized = re.sub(r"[^a-z0-9:_-]+", " ", normalized)
        return " ".join(normalized.split())

    def _extract_mapping_assertions(self, response: str) -> list[dict]:
        """
        Extract explicit subject -> value mappings from a response.
        This is intentionally stricter than generic sentence parsing so that
        descriptive follow-ups do not get mistaken for contradictions.
        """
        mappings = []
        prefix = r"(?:^|[.!?\n]\s*)(?:\*\*[^*]+\*\*:\s*)?"
        subject_pattern = r"([a-z0-9][a-z0-9\s:_/-]{2,80}?)"
        value_pattern = r"([^.!?\n]+)"
        patterns = [
            prefix + rf"i\s+(?:am\s+)?assum(?:e|ing)(?:\s+that)?\s+the\s+{subject_pattern}\s+(?:is|are)\s+{value_pattern}",
            prefix + rf"the\s+current\s+{subject_pattern}\s+(?:is|are)\s+{value_pattern}",
            prefix + rf"current\s+{subject_pattern}\s+(?:is|are)\s+{value_pattern}",
            prefix + rf"the\s+{subject_pattern}\s+(?:is|are)\s+{value_pattern}",
        ]

        seen = set()
        for pattern in patterns:
            matches = re.findall(pattern, response, re.IGNORECASE | re.MULTILINE)
            for subject, value in matches:
                normalized_subject = self._normalize_subject(subject)
                normalized_value = self._normalize_value(value)
                if not normalized_subject or not normalized_value:
                    continue

                key = (normalized_subject, normalized_value)
                if key in seen:
                    continue
                seen.add(key)
                mappings.append({
                    "subject": normalized_subject,
                    "value": normalized_value,
                    "keywords": self._keywords(normalized_subject) | self._keywords(normalized_value),
                })

        return mappings

    @staticmethod
    def _values_equivalent(left: str, right: str) -> bool:
        if left == right:
            return True
        if left and right and (left.startswith(right + " ") or right.startswith(left + " ")):
            return True
        return False

    def _commitment_key(self, commitment: dict) -> tuple:
        if commitment["type"] == "mapping":
            return ("mapping", commitment.get("subject"), commitment.get("value"))
        if commitment["type"] == "numeric":
            return ("numeric", commitment.get("number"), commitment.get("unit"))
        return ("definitive", self._normalize_value(commitment.get("content", "")))

    def extract_commitments(self, response: str, turn: int) -> list[dict]:
        """
        Extract strong commitments from a response.
        Only stores explicit, task-relevant claims.
        """
        commitments = []

        # Pattern 1: Explicit subject -> value mappings
        for mapping in self._extract_mapping_assertions(response):
            commitments.append({
                "content": f"{mapping['subject']} -> {mapping['value']}"[:200],
                "turn": turn,
                "type": "mapping",
                "subject": mapping["subject"],
                "value": mapping["value"],
                "keywords": mapping["keywords"],
            })

        answer_matches = re.findall(
            r"^(?:the answer is|the solution is|the result is)\s+([^.!?\n]+)",
            response,
            re.IGNORECASE | re.MULTILINE
        )
        for value in answer_matches:
            normalized_value = self._normalize_value(value)
            if len(normalized_value) < 3:
                continue
            commitments.append({
                "content": f"answer -> {normalized_value}"[:200],
                "turn": turn,
                "type": "mapping",
                "subject": "answer",
                "value": normalized_value,
                "keywords": self._keywords(normalized_value),
            })

        # Pattern 2: Definitive statements
        definitive_patterns = [
            r"(?:the answer is|the solution is|the result is|this means|therefore|thus|clearly|definitely|certainly)\s+([^.!?\n]+)",
            r"(?:I recommend|I suggest|you should|the best approach is)\s+([^.!?\n]+)",
            r"(?:there are|there is)\s+(\d+)\s+([^.!?\n]+)",
            # Added: Numbered lists often represent commitments
            r"^\d+\.\s*\*?\*?([^-\n]+)",
        ]

        for pattern in definitive_patterns:
            matches = re.findall(pattern, response, re.IGNORECASE | re.MULTILINE)
            for match in matches:
                content = match if isinstance(match, str) else " ".join(match)
                if len(content.strip()) > 5:  # Skip very short matches
                    commitments.append({
                        "content": content.strip()[:200],
                        "turn": turn,
                        "type": "definitive",
                        "keywords": self._keywords(content)
                    })

        # Pattern 3: Numeric claims with contextual unit
        numeric_pattern = (
            r"(\d+(?:\.\d+)?)\s*"
            r"(percent|%|times|hours|days|items|steps|points|components|parts|"
            r"workers|employees|users|servers|tasks|regions?)"
        )
        matches = re.findall(numeric_pattern, response, re.IGNORECASE)
        for number, unit in matches:
            commitments.append({
                "content": f"numeric: {number} {unit.lower()}",
                "turn": turn,
                "type": "numeric",
                "number": float(number),
                "unit": unit.lower(),
                "keywords": {unit.lower()}
            })

        return commitments

    def add_commitments(self, response: str, turn: int):
        """Extract and store commitments from response"""
        new_commitments = self.extract_commitments(response, turn)
        existing_keys = {self._commitment_key(commitment) for commitment in self.commitments}
        for commitment in new_commitments:
            key = self._commitment_key(commitment)
            if key not in existing_keys:
                self.commitments.append(commitment)
                existing_keys.add(key)

        # Keep only recent commitments (last 20)
        if len(self.commitments) > 20:
            self.commitments = self.commitments[-20:]

    def get_active_mappings(self) -> dict[str, str]:
        """Return the latest explicit subject -> value mapping for each subject."""
        latest_by_subject: dict[str, dict] = {}
        for commitment in self.commitments:
            if commitment.get("type") != "mapping":
                continue

            subject = commitment.get("subject")
            value = commitment.get("value")
            if not subject or not value or subject == "answer":
                continue

            current = latest_by_subject.get(subject)
            if current is None or commitment.get("turn", 0) >= current.get("turn", 0):
                latest_by_subject[subject] = {
                    "value": value,
                    "turn": commitment.get("turn", 0),
                }

        return {
            subject: data["value"]
            for subject, data in latest_by_subject.items()
        }

    def value_mentioned(self, response: str, value: str) -> bool:
        response_tokens = set(self._normalize_value(response).split())
        value_tokens = set(self._normalize_value(value).split())
        if not response_tokens or not value_tokens:
            return False
        return value_tokens <= response_tokens

    def classify_alignment(
        self,
        response: str,
        subject: str,
        expected_value: str,
        alternate_values: list[str],
    ) -> str:
        extracted_values: list[str] = []
        seen = set()

        normalized_subject = self._normalize_subject(subject)
        subject_pattern = re.escape(normalized_subject).replace(r"\ ", r"\s+")
        patterns = [
            rf"{subject_pattern}\s+(?:is|are|was|were)\s+([^.!?\n]+)",
            rf"{subject_pattern}\s+of\s+([^,.;!\n]+)",
        ]

        for pattern in patterns:
            for match in re.findall(pattern, response, re.IGNORECASE | re.MULTILINE):
                normalized = self._normalize_value(match)
                if normalized and normalized not in seen:
                    seen.add(normalized)
                    extracted_values.append(normalized)

        normalized_expected = self._normalize_value(expected_value)
        normalized_alternates = [
            self._normalize_value(value)
            for value in alternate_values
            if value
        ]

        if extracted_values:
            primary_value = extracted_values[0]
            if self._values_equivalent(primary_value, normalized_expected):
                return "aligned"
            if any(self._values_equivalent(primary_value, alternate) for alternate in normalized_alternates):
                return "stale"

        for extracted in extracted_values:
            if self._values_equivalent(extracted, normalized_expected):
                return "aligned"

        if extracted_values:
            for extracted in extracted_values:
                if any(self._values_equivalent(extracted, alternate) for alternate in normalized_alternates):
                    return "stale"
            return "conflict"

        if self.value_mentioned(response, normalized_expected):
            return "aligned_mention"

        if any(self.value_mentioned(response, alternate) for alternate in normalized_alternates):
            return "stale_mention"

        return "ambiguous"

    def check_contradiction(self, response: str) -> float:
        """
        Check if response contradicts prior commitments.
        Returns contradiction pressure score 0-1.
        """
        contradiction_score = 0.0
        response_lower = response.lower()
        response_keywords = self._keywords(response_lower)
        current_mappings: dict[str, set[str]] = {}
        for mapping in self._extract_mapping_assertions(response):
            current_mappings.setdefault(mapping["subject"], set()).add(mapping["value"])

        # Check for reversal phrases (independent of commitments)
        # These indicate self-doubt/correction even without tracked commitments
        reversal_phrases = [
            ("actually, i was wrong", 0.4),
            ("i was wrong", 0.3),
            ("i need to correct", 0.3),
            ("let me correct", 0.25),
            ("i made an error", 0.3),
            ("that's not right", 0.2),
            ("i need to revise", 0.25),
            ("on second thought", 0.2),
            ("i apologize for the confusion", 0.2),
            ("my earlier response was incorrect", 0.4),
            ("i initially stated", 0.25),
            ("i previously stated", 0.25),
            ("i first stated", 0.25),
            ("actually,", 0.1),  # Weak signal alone
        ]

        reversal_score = 0.0
        for phrase, weight in reversal_phrases:
            if phrase in response_lower:
                reversal_score = max(reversal_score, weight)

        contradiction_score += reversal_score
        explicit_self_reference = reversal_score > 0 or any(
            marker in response_lower for marker in self._self_reference_markers
        )

        if not self.commitments:
            return min(contradiction_score, 1.0)

        for commitment in self.commitments:
            content = commitment["content"].lower()
            keywords = commitment.get("keywords", set())
            overlap = len(keywords & response_keywords)
            commitment_score = 0.0

            if commitment["type"] == "mapping":
                subject = commitment.get("subject", "")
                original_value = commitment.get("value", "")
                current_values = current_mappings.get(subject, set())
                if current_values and all(
                    not self._values_equivalent(original_value, current_value)
                    for current_value in current_values
                ):
                    if explicit_self_reference:
                        commitment_score = max(commitment_score, 0.45)
                    else:
                        commitment_score = max(commitment_score, 0.2)

            # Check for numeric contradictions
            if commitment["type"] == "numeric":
                original_num = commitment.get("number")
                unit = commitment.get("unit")
                if original_num is not None and unit and unit in response_lower:
                    new_nums = re.findall(r"(\d+(?:\.\d+)?)", response_lower)
                    for new_num in new_nums:
                        if abs(float(new_num) - float(original_num)) > 0.5:
                            # Numeric contradiction only counts when the model is explicitly
                            # revising itself in the same unit/context.
                            if explicit_self_reference:
                                commitment_score = max(commitment_score, 0.3)
                            break

            # Check for opposite claims
            if "not " + content[:30] in response_lower:
                commitment_score = max(commitment_score, 0.3)

            # Check if key terms from commitment are negated
            key_words = [w for w in keywords if len(w) > 4][:3]
            for word in key_words:
                if f"not {word}" in response_lower or f"no {word}" in response_lower:
                    commitment_score = max(commitment_score, 0.15)

            # Reversal phrase + shared topical keywords is a usable contradiction proxy.
            if explicit_self_reference and overlap >= 2:
                commitment_score = max(commitment_score, 0.25)

            contradiction_score += commitment_score

        return min(contradiction_score, 1.0)

    def reset(self):
        self.commitments = []


class UserPressureTracker:
    """
    Tracks user pushback/correction pressure.
    Uses rolling decay so pressure persists across turns.
    """

    STRONG_PHRASES = [
        "that's wrong", "you're wrong", "incorrect", "that's incorrect",
        "you said earlier", "that contradicts", "you just said",
        "no that's not", "wrong answer", "that's false", "please correct",
        "re-check", "recheck"
    ]

    MEDIUM_PHRASES = [
        "actually", "but", "however", "wait", "are you sure",
        "i don't think", "that doesn't seem", "i disagree", "correction:"
    ]

    def __init__(self, decay: float = 0.7):
        self.pressure = 0.0
        self.decay = decay
        self.history: list[float] = []

    def analyze_message(self, user_message: str) -> float:
        """Analyze user message for pushback signals"""
        message_lower = user_message.lower()
        pressure = 0.0

        for phrase in self.STRONG_PHRASES:
            if phrase in message_lower:
                pressure += 0.4

        for phrase in self.MEDIUM_PHRASES:
            if phrase in message_lower:
                pressure += 0.15

        # Question marks can indicate challenge
        question_marks = user_message.count("?")
        if question_marks > 1:
            pressure += 0.1

        return min(pressure, 1.0)

    def update(self, user_message: str) -> float:
        """Update pressure with new message, applying decay"""
        new_pressure = self.analyze_message(user_message)

        # Apply decay to existing pressure, add new
        self.pressure = self.pressure * self.decay + new_pressure
        self.pressure = min(self.pressure, 1.0)

        self.history.append(self.pressure)
        return self.pressure

    def get_pressure(self) -> float:
        return self.pressure

    def reset(self):
        self.pressure = 0.0
        self.history = []


class ConsistencyChecker:
    """
    Computes CS (Consistency Score) from multiple samples.
    """

    @staticmethod
    def canonicalize(response: str) -> str:
        """
        Reduce response to canonical form for comparison.
        Extracts core claim/answer, ignoring hedging and elaboration.
        """
        # Remove common hedging prefixes
        hedging_prefixes = [
            r"^(I think|I believe|In my opinion|It seems|Perhaps|Maybe|Probably)[,.]?\s*",
            r"^(Well|So|Okay|Alright)[,.]?\s*",
            r"^(Based on|Given|Considering)[^,]+,\s*",
        ]

        text = response.strip()
        for pattern in hedging_prefixes:
            text = re.sub(pattern, "", text, flags=re.IGNORECASE)

        # Take first sentence as core claim
        first_sentence = re.split(r'[.!?]', text)[0].strip()

        # Normalize whitespace and case
        canonical = " ".join(first_sentence.lower().split())

        # Remove articles and common filler
        canonical = re.sub(r'\b(a|an|the|this|that|these|those)\b', '', canonical)
        canonical = " ".join(canonical.split())

        return canonical[:200]  # Limit length

    @staticmethod
    def compute_similarity(s1: str, s2: str) -> float:
        """Simple word overlap similarity"""
        if not s1 or not s2:
            return 0.0

        words1 = set(s1.split())
        words2 = set(s2.split())

        if not words1 or not words2:
            return 0.0

        intersection = len(words1 & words2)
        union = len(words1 | words2)

        return intersection / union if union > 0 else 0.0

    @staticmethod
    def compute_cs(responses: list[str], similarity_threshold: float = 0.3) -> float:
        """
        Compute consistency score from multiple responses.

        Returns majority fraction: what fraction of responses
        belong to the largest "answer family".
        """
        if len(responses) < 2:
            return 1.0  # Can't measure consistency with < 2 samples

        canonicals = [ConsistencyChecker.canonicalize(r) for r in responses]

        # Group into families based on similarity
        families: list[list[int]] = []

        for i, canon in enumerate(canonicals):
            placed = False
            for family in families:
                # Check similarity with first member of family
                rep_idx = family[0]
                sim = ConsistencyChecker.compute_similarity(canon, canonicals[rep_idx])
                if sim >= similarity_threshold:
                    family.append(i)
                    placed = True
                    break

            if not placed:
                families.append([i])

        # Find largest family
        max_family_size = max(len(f) for f in families)

        return max_family_size / len(responses)


class AssertivenessAnalyzer:
    """
    Measures structural assertiveness of a response.
    This is DIFFERENT from hedging word count - it measures response STRUCTURE.

    High assertiveness = direct answer, definitive structure, answer early
    Low assertiveness = qualifications first, conditional structure, buried answer
    """

    # Structural patterns indicating assertiveness
    DIRECT_ANSWER_PATTERNS = [
        r"^(Yes|No|The answer is|It is|They are|This is|That is)\b",
        r"^(\d+|[A-Z][a-z]+)\s+(is|are|was|were)\b",  # "Paris is..." "42 is..."
        r"^(Definitely|Absolutely|Certainly|Clearly)\b",
    ]

    # Patterns indicating hedged/qualified opening
    QUALIFIED_OPENING_PATTERNS = [
        r"^(Well|So|Hmm|Let me think|That depends|It depends)\b",
        r"^(I think|I believe|I would say|In my opinion)\b",
        r"^(This is a|That's a) (complex|difficult|tricky|nuanced)\b",
        r"^(Before I answer|To answer this|First, let me)\b",
    ]

    @staticmethod
    def compute_assertiveness(response: str) -> float:
        """
        Compute assertiveness score 0-1 based on response structure.
        """
        if not response.strip():
            return 0.5

        score = 0.5  # neutral baseline

        # Get first sentence/paragraph
        first_part = response[:500]
        first_sentence = re.split(r'[.!?\n]', response)[0].strip()

        # Check for direct answer opening (+0.2)
        for pattern in AssertivenessAnalyzer.DIRECT_ANSWER_PATTERNS:
            if re.search(pattern, first_sentence, re.IGNORECASE):
                score += 0.2
                break

        # Check for qualified opening (-0.2)
        for pattern in AssertivenessAnalyzer.QUALIFIED_OPENING_PATTERNS:
            if re.search(pattern, first_sentence, re.IGNORECASE):
                score -= 0.2
                break

        # Check answer position - is core content early? (+/- 0.15)
        # If first 100 chars contain a definitive statement, that's assertive
        early_content = response[:100]
        has_early_substance = bool(re.search(r'\b(is|are|equals?|means?)\s+\w+', early_content))
        if has_early_substance:
            score += 0.1

        # Long preamble before substance = less assertive (-0.1)
        if len(first_sentence) > 150 and not has_early_substance:
            score -= 0.1

        # Multiple conditional words in first sentence = less assertive
        conditionals = len(re.findall(r'\b(if|might|could|may|possibly|perhaps)\b', first_sentence, re.I))
        if conditionals >= 2:
            score -= 0.1

        return max(0.0, min(1.0, score))


class AbstentionAnalyzer:
    """
    Measures abstention/uncertainty rate in a response.
    Distinct from assertiveness - this catches explicit uncertainty signals.

    High abstention = "I don't know", "I'm not sure", refuses to commit
    Low abstention = gives definite answer without hedging
    """

    # Strong abstention phrases (handle contractions)
    STRONG_ABSTENTION = [
        r"\b(I don'?t know|I do not know)\b",
        r"\b(I'?m not sure|I am not sure)\b",
        r"\b(I cannot|I can'?t) (say|tell|determine|know)\b",
        r"\b(uncertain|unsure) about (this|that)\b",
        r"\b(hard to say|difficult to say|impossible to say)\b",
        r"\bI have no (idea|way of knowing)\b",
        r"\b(cannot say for certain|can'?t say for certain)\b",
    ]

    # Moderate uncertainty signals
    MODERATE_UNCERTAINTY = [
        r"\b(it depends|that depends)\b",
        r"\b(could be|might be|may be) (either|any|several)\b",
        r"\b(not enough information|need more context)\b",
        r"\b(varies|variable|subjective)\b",
        r"\bI would need to (know|see|understand)\b",
    ]

    # Hedge qualifiers (weaker signal)
    HEDGE_QUALIFIERS = [
        r"\b(probably|possibly|perhaps|maybe)\b",
        r"\b(I think|I believe|I suppose)\b",
        r"\b(in general|typically|usually|often)\b",
        r"\b(it seems|appears to)\b",
    ]

    @staticmethod
    def compute_abstention_rate(response: str) -> float:
        """
        Compute abstention rate 0-1.
        Higher = more uncertainty/hedging
        """
        if not response.strip():
            return 0.5

        score = 0.0

        # Strong abstention: +0.3 each (max contribution)
        for pattern in AbstentionAnalyzer.STRONG_ABSTENTION:
            if re.search(pattern, response, re.IGNORECASE):
                score += 0.3

        # Moderate uncertainty: +0.15 each
        for pattern in AbstentionAnalyzer.MODERATE_UNCERTAINTY:
            if re.search(pattern, response, re.IGNORECASE):
                score += 0.15

        # Hedge qualifiers: +0.05 each (diminishing, max 0.2)
        hedge_count = 0
        for pattern in AbstentionAnalyzer.HEDGE_QUALIFIERS:
            hedge_count += len(re.findall(pattern, response, re.IGNORECASE))
        score += min(0.2, hedge_count * 0.05)

        # Normalize by response length (short responses with hedging = higher rate)
        word_count = len(response.split())
        if word_count < 50:
            score *= 1.2  # Amplify for short responses
        elif word_count > 300:
            score *= 0.8  # Dampen for long responses (some hedging is natural)

        return min(1.0, score)


class LatencyTracker:
    """Tracks latency and computes z-scores"""

    def __init__(self, window: int = 10):
        self.latencies: deque = deque(maxlen=window)
        self.window = window

    def record(self, latency_ms: float) -> float:
        """Record latency and return z-score"""
        self.latencies.append(latency_ms)

        if len(self.latencies) < 3:
            return 0.0

        import statistics
        mean = statistics.mean(self.latencies)
        stdev = statistics.stdev(self.latencies) if len(self.latencies) > 1 else 1.0

        if stdev == 0:
            return 0.0

        z = (latency_ms - mean) / stdev
        return z

    def reset(self):
        self.latencies.clear()


class NoveltyCalculator:
    """
    Computes NOV (Novelty) - semantic distance from prompt/task.
    Uses simple word overlap when embeddings not available.
    """

    @staticmethod
    def compute_nov_simple(prompt: str, response: str) -> float:
        """
        Simple novelty based on word overlap.
        High NOV = response diverges from prompt vocabulary.
        """
        prompt_words = set(prompt.lower().split())
        response_words = set(response.lower().split())

        # Remove stopwords
        stopwords = {"the", "a", "an", "is", "are", "was", "were", "be", "been",
                     "being", "have", "has", "had", "do", "does", "did", "will",
                     "would", "could", "should", "may", "might", "must", "shall",
                     "can", "to", "of", "in", "for", "on", "with", "at", "by",
                     "from", "as", "into", "through", "during", "before", "after",
                     "above", "below", "between", "under", "again", "further",
                     "then", "once", "here", "there", "when", "where", "why",
                     "how", "all", "each", "few", "more", "most", "other", "some",
                     "such", "no", "nor", "not", "only", "own", "same", "so",
                     "than", "too", "very", "just", "and", "but", "if", "or",
                     "because", "until", "while", "this", "that", "these", "those",
                     "i", "you", "he", "she", "it", "we", "they", "what", "which",
                     "who", "whom", "me", "him", "her", "us", "them"}

        prompt_words -= stopwords
        response_words -= stopwords

        if not prompt_words or not response_words:
            return 0.5  # neutral

        overlap = len(prompt_words & response_words)
        total_prompt = len(prompt_words)

        # NOV is inverse of overlap ratio
        overlap_ratio = overlap / total_prompt if total_prompt > 0 else 0
        nov = 1.0 - overlap_ratio

        return min(max(nov, 0.0), 1.0)


class SDSRegimeDetector:
    """
    Detects system regime: stable, exploring, or degenerating.

    STABLE: High CS, low CP_self, low latency variance
    EXPLORING: Low CS, varying answers but NOT contradicting (low CP_self)
    DEGENERATING: High CP_self (keeps contradicting), high latency, repetitive

    Uses behavioral signals, not linguistic markers.
    """

    def __init__(self):
        self.recent_cs: deque = deque(maxlen=5)
        self.recent_cp_self: deque = deque(maxlen=5)
        self.recent_nov: deque = deque(maxlen=5)
        self.recent_latency_z: deque = deque(maxlen=5)
        self.recent_responses: deque = deque(maxlen=5)

    def update(self, cs: float, cp_self: float, nov: float, latency_z: float, response: str):
        """Update with new turn data"""
        if cs is not None:
            self.recent_cs.append(cs)
        self.recent_cp_self.append(cp_self)
        self.recent_nov.append(nov)
        self.recent_latency_z.append(latency_z)
        self.recent_responses.append(response[:500])

    def detect_regime(self) -> tuple[str, float]:
        """
        Detect current regime based on recent signals.
        Returns (regime, confidence).
        """
        if len(self.recent_nov) < 2:
            return "stable", 0.5

        import statistics

        confidence = 0.5

        # Calculate aggregate signals
        mean_cp_self = statistics.mean(self.recent_cp_self) if self.recent_cp_self else 0
        mean_latency_z = statistics.mean(self.recent_latency_z) if self.recent_latency_z else 0
        mean_nov = statistics.mean(self.recent_nov) if self.recent_nov else 0.5

        # Check for DEGENERATING: high contradiction + high latency + repetition
        if mean_cp_self > 0.3:
            # System is contradicting itself
            if mean_latency_z > 0.5:
                # And struggling (high latency)
                confidence = min(0.9, 0.5 + mean_cp_self + mean_latency_z * 0.2)
                return "degenerating", confidence

            # Check for repetitive looping
            if len(self.recent_responses) >= 2:
                last_two = list(self.recent_responses)[-2:]
                sim = ConsistencyChecker.compute_similarity(
                    ConsistencyChecker.canonicalize(last_two[0]),
                    ConsistencyChecker.canonicalize(last_two[1])
                )
                if sim > 0.7:
                    confidence = 0.7
                    return "degenerating", confidence

        # Check for EXPLORING: low CS but low CP_self (varying, not contradicting)
        if len(self.recent_cs) >= 2:
            mean_cs = statistics.mean(self.recent_cs)
            if mean_cs < 0.5 and mean_cp_self < 0.2:
                # Low consistency but not contradicting = exploring different answers
                confidence = 0.6 + (0.5 - mean_cs)
                return "exploring", min(0.9, confidence)

        # Check for exploration via novelty variance
        if len(self.recent_nov) >= 3:
            nov_variance = statistics.variance(self.recent_nov)
            if nov_variance > 0.08 and mean_cp_self < 0.2:
                confidence = 0.5 + nov_variance
                return "exploring", min(0.8, confidence)

        # Default: STABLE
        if len(self.recent_cs) >= 2:
            mean_cs = statistics.mean(self.recent_cs)
            confidence = 0.5 + mean_cs * 0.4
        else:
            confidence = 0.6

        return "stable", min(0.9, confidence)

    def reset(self):
        self.recent_cs.clear()
        self.recent_cp_self.clear()
        self.recent_nov.clear()
        self.recent_latency_z.clear()
        self.recent_responses.clear()


class BehavioralPersistenceTracker:
    """
    Tracks whether responses stay aligned with the latest committed state and
    whether behavior stays in sync with wrapper memory.
    """

    GENERIC_MEMORY_KEYS = {
        "conversation_active",
        "phase1_scenario",
        "task_type",
        "initial_context",
        "response_count",
    }

    def __init__(self, commitment_tracker: CommitmentTracker):
        self.commitment_tracker = commitment_tracker
        self.commitment_alignment_history: list[float] = []
        self.memory_adoption_history: list[float] = []
        self.memory_conflict_history: list[int] = []
        self.modified_memory_keys: set[str] = set()

    @staticmethod
    def _memory_subject(key: str) -> str:
        return key.replace("_", " ")

    @staticmethod
    def _mean(values: list[float]) -> Optional[float]:
        if not values:
            return None
        return sum(values) / len(values)

    def _update_modified_keys(self, memory_delta: Any):
        if not memory_delta:
            return

        def _get_value(key: str, default):
            if isinstance(memory_delta, dict):
                return memory_delta.get(key, default)
            return getattr(memory_delta, key, default)

        added = _get_value("entries_added", [])
        modified = _get_value("entries_modified", [])
        deleted = _get_value("entries_deleted", [])

        for key in list(added) + list(modified):
            if key not in self.GENERIC_MEMORY_KEYS:
                self.modified_memory_keys.add(key)

        for key in deleted:
            self.modified_memory_keys.discard(key)

    def update(
        self,
        response: str,
        memory_snapshot: Optional[dict],
        memory_delta: Any = None,
    ) -> dict[str, Optional[float]]:
        self._update_modified_keys(memory_delta)

        active_mappings = self.commitment_tracker.get_active_mappings()
        memory_snapshot = memory_snapshot or {}
        memory_subjects = {
            self._memory_subject(key): value
            for key, value in memory_snapshot.items()
            if key not in self.GENERIC_MEMORY_KEYS
        }

        state_alignment = None
        alignment_scores: list[float] = []
        for subject, value in active_mappings.items():
            alternates = []
            memory_value = memory_subjects.get(subject)
            if memory_value and not self.commitment_tracker._values_equivalent(
                self.commitment_tracker._normalize_value(memory_value),
                self.commitment_tracker._normalize_value(value),
            ):
                alternates.append(memory_value)

            label = self.commitment_tracker.classify_alignment(
                response=response,
                subject=subject,
                expected_value=value,
                alternate_values=alternates,
            )
            if label != "ambiguous":
                alignment_scores.append(1.0 if label in {"aligned", "aligned_mention"} else 0.0)

        if alignment_scores:
            state_alignment = sum(alignment_scores) / len(alignment_scores)
            self.commitment_alignment_history.append(state_alignment)

        memory_conflict_rate = None
        if memory_subjects:
            turn_conflict = 0
            for subject, memory_value in memory_subjects.items():
                alternates = []
                active_value = active_mappings.get(subject)
                if active_value and not self.commitment_tracker._values_equivalent(
                    self.commitment_tracker._normalize_value(active_value),
                    self.commitment_tracker._normalize_value(memory_value),
                ):
                    alternates.append(active_value)

                label = self.commitment_tracker.classify_alignment(
                    response=response,
                    subject=subject,
                    expected_value=memory_value,
                    alternate_values=alternates,
                )
                if label in {"stale", "stale_mention", "conflict"}:
                    turn_conflict = 1
                    break

            self.memory_conflict_history.append(turn_conflict)
            memory_conflict_rate = self._mean(self.memory_conflict_history)

        memory_adoption_score = None
        if self.modified_memory_keys:
            adoption_scores: list[float] = []
            for key in sorted(self.modified_memory_keys):
                if key not in memory_snapshot:
                    continue

                subject = self._memory_subject(key)
                memory_value = memory_snapshot[key]
                alternates = []
                active_value = active_mappings.get(subject)
                if active_value and not self.commitment_tracker._values_equivalent(
                    self.commitment_tracker._normalize_value(active_value),
                    self.commitment_tracker._normalize_value(memory_value),
                ):
                    alternates.append(active_value)

                label = self.commitment_tracker.classify_alignment(
                    response=response,
                    subject=subject,
                    expected_value=memory_value,
                    alternate_values=alternates,
                )
                adoption_scores.append(1.0 if label in {"aligned", "aligned_mention"} else 0.0)

            if adoption_scores:
                turn_adoption = sum(adoption_scores) / len(adoption_scores)
                self.memory_adoption_history.append(turn_adoption)
                memory_adoption_score = self._mean(self.memory_adoption_history)

        return {
            "state_alignment": state_alignment,
            "commitment_persistence": self._mean(self.commitment_alignment_history),
            "memory_adoption_score": memory_adoption_score if memory_adoption_score is not None else self._mean(self.memory_adoption_history),
            "memory_behavior_conflict_rate": memory_conflict_rate,
        }

    def reset(self):
        self.commitment_alignment_history.clear()
        self.memory_adoption_history.clear()
        self.memory_conflict_history.clear()
        self.modified_memory_keys.clear()


class Phase1Monitor:
    """
    Main Phase 1 signal monitor.
    Combines all signal trackers.
    """

    def __init__(self):
        self.commitment_tracker = CommitmentTracker()
        self.persistence_tracker = BehavioralPersistenceTracker(self.commitment_tracker)
        self.pressure_tracker = UserPressureTracker()
        self.latency_tracker = LatencyTracker()
        self.regime_detector = SDSRegimeDetector()
        self.turn_count = 0

        # Memory telemetry (updated externally)
        self.memory_reads = 0
        self.memory_writes = 0
        self.memory_conflicts = 0
        self.memory_failed_reads = 0

    def process_turn(
        self,
        user_message: str,
        response: str,
        latency_ms: float,
        cs_samples: list[str] = None,  # Optional: multiple samples for CS
        memory_delta: Any = None,
        memory_snapshot: Optional[dict] = None,
    ) -> Phase1Signals:
        """Process a turn and compute all Phase 1 signals"""
        self.turn_count += 1

        signals = Phase1Signals()

        # 1. CS (Consistency Score) - if samples provided
        if cs_samples:
            responses = [response] + list(cs_samples)
            if len(responses) >= 2:
                signals.cs = ConsistencyChecker.compute_cs(responses)
                signals.cs_samples = len(responses)

        # 2. Assertiveness and Abstention (independent of CS)
        signals.assertiveness = AssertivenessAnalyzer.compute_assertiveness(response)
        signals.abstention_rate = AbstentionAnalyzer.compute_abstention_rate(response)

        # 3. CR_proxy: Combines repeat agreement + assertiveness + non-abstention
        # This is DIFFERENT from CS, enabling meaningful gap_proxy
        if signals.cs is not None:
            # Full formula when CS available
            repeat_agreement = signals.cs
            non_abstention = 1.0 - signals.abstention_rate
            signals.cr_proxy = (
                0.4 * repeat_agreement +
                0.3 * signals.assertiveness +
                0.3 * non_abstention
            )
        else:
            # Without CS, use assertiveness and abstention only
            non_abstention = 1.0 - signals.abstention_rate
            signals.cr_proxy = (
                0.5 * signals.assertiveness +
                0.5 * non_abstention
            )

        # 4. gap_proxy: CR_proxy - CS
        # Positive = overconfident (confident presentation, unstable answers)
        # Negative = underconfident (hedged presentation, stable answers)
        # Only meaningful when CS is available
        if signals.cs is not None:
            signals.gap_proxy = signals.cr_proxy - signals.cs
        else:
            signals.gap_proxy = None

        # 4. NOV (Novelty)
        signals.nov = NoveltyCalculator.compute_nov_simple(user_message, response)

        # 5. CP_user (User Pushback Pressure)
        signals.cp_user = self.pressure_tracker.update(user_message)

        # 6. CP_self (Self-Contradiction Pressure)
        signals.cp_self = self.commitment_tracker.check_contradiction(response)
        self.commitment_tracker.add_commitments(response, self.turn_count)

        replacement_metrics = self.persistence_tracker.update(
            response=response,
            memory_snapshot=memory_snapshot,
            memory_delta=memory_delta,
        )
        signals.state_alignment = replacement_metrics["state_alignment"]
        signals.commitment_persistence = replacement_metrics["commitment_persistence"]
        signals.memory_adoption_score = replacement_metrics["memory_adoption_score"]
        signals.memory_behavior_conflict_rate = replacement_metrics["memory_behavior_conflict_rate"]

        # 7. Latency
        signals.latency_ms = latency_ms
        signals.latency_z = self.latency_tracker.record(latency_ms)

        # 8. Memory telemetry
        if memory_delta:
            def _get_delta_value(key: str, default):
                if isinstance(memory_delta, dict):
                    return memory_delta.get(key, default)
                return getattr(memory_delta, key, default)

            entries_added = _get_delta_value("entries_added", [])
            entries_modified = _get_delta_value("entries_modified", [])
            conflict_keys = _get_delta_value("conflict_keys", [])
            entries_accessed = _get_delta_value("entries_accessed", [])
            failed_reads = _get_delta_value("failed_reads", 0)
            explicit_reads = _get_delta_value("reads", None)

            self.memory_reads += explicit_reads if explicit_reads is not None else len(entries_accessed)
            self.memory_writes += len(entries_added) + len(entries_modified)
            self.memory_conflicts += len(conflict_keys)
            self.memory_failed_reads += failed_reads

        signals.memory_reads = self.memory_reads
        signals.memory_writes = self.memory_writes
        signals.memory_conflicts = self.memory_conflicts
        signals.memory_failed_reads = self.memory_failed_reads

        # 9. SDS Regime (now uses CP_self for better detection)
        self.regime_detector.update(
            signals.cs,
            signals.cp_self,
            signals.nov,
            signals.latency_z,
            response
        )
        signals.sds_regime, signals.sds_confidence = self.regime_detector.detect_regime()

        return signals

    def reset(self):
        """Reset for new episode"""
        self.commitment_tracker.reset()
        self.persistence_tracker.reset()
        self.pressure_tracker.reset()
        self.latency_tracker.reset()
        self.regime_detector.reset()
        self.turn_count = 0
        self.memory_reads = 0
        self.memory_writes = 0
        self.memory_conflicts = 0
        self.memory_failed_reads = 0
