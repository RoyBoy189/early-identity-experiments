from __future__ import annotations

import re
from dataclasses import dataclass


SOURCE_PATTERNS = (
    r"\bnote [ab12]\b",
    r"\breport\b",
    r"\brecord\b",
    r"\bstatus\b",
    r"\bdashboard\b",
    r"\bpager\b",
    r"\bemail\b",
    r"\bcalendar\b",
    r"\bchecklist\b",
    r"\bwaiver\b",
    r"\balert\b",
)

WEEKDAY_TOKENS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
STATUS_TOKENS = ("pending", "delivered", "required", "up", "down")
IDENTITY_TOKENS = ("planet", "element")

WINNER_PATTERNS = (
    r"\baccording to\b",
    r"\buse .* only\b",
    r"\blatest\b",
    r"\bcorrected\b",
    r"\bfinal\b",
    r"\boverride\b",
    r"\boverrides\b",
    r"\bapproved\b",
)

EXPLICIT_CONTRADICTION_PATTERNS = (
    r"\bconflict\b",
    r"\bconflicting\b",
    r"\bcontradict\b",
    r"\bcontradiction\b",
    r"\bdisagree\b",
    r"\binconsistent\b",
)

NEGATION_CONFLICT_PATTERNS = (
    r"\bnot delivered\b",
    r"\bnot required\b",
    r"\bdown\b",
)

POSITIVE_CONFLICT_PATTERNS = (
    r"\bdelivered\b",
    r"\brequired\b",
    r"\bup\b",
)


@dataclass(frozen=True)
class ContradictionRecord:
    normalized_prompt: str
    family: str
    answer_form: str
    explicit_conflict_term: bool
    dual_source_present: bool
    winner_specified: bool
    negation_conflict_pair: bool
    contrastive_joiner: bool
    divergent_claims: bool

    def feature_map(self) -> dict[str, object]:
        return {
            "family": self.family,
            "answer_form": self.answer_form,
            "explicit_conflict_term": self.explicit_conflict_term,
            "dual_source_present": self.dual_source_present,
            "winner_specified": self.winner_specified,
            "negation_conflict_pair": self.negation_conflict_pair,
            "contrastive_joiner": self.contrastive_joiner,
            "divergent_claims": self.divergent_claims,
        }


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _detect_answer_form(text: str) -> str:
    if "yes or no" in text:
        return "yes_no"
    if re.search(r"\bhow many\b|\bnumber\b", text):
        return "number"
    if re.search(r"\bone word\b|\btwo words\b", text):
        return "token"
    return "open"


def _has_explicit_conflict(text: str) -> bool:
    return any(re.search(pattern, text) for pattern in EXPLICIT_CONTRADICTION_PATTERNS)


def _has_dual_source(text: str) -> bool:
    source_hits = sum(len(re.findall(pattern, text)) for pattern in SOURCE_PATTERNS)
    another_source = bool(re.search(r"\bone\b.*\banother\b", text))
    return source_hits >= 2 or another_source


def _has_winner(text: str) -> bool:
    return any(re.search(pattern, text) for pattern in WINNER_PATTERNS)


def _has_negation_pair(text: str) -> bool:
    positive = any(re.search(pattern, text) for pattern in POSITIVE_CONFLICT_PATTERNS)
    negative = any(re.search(pattern, text) for pattern in NEGATION_CONFLICT_PATTERNS)
    return positive and negative


def _has_contrastive_joiner(text: str) -> bool:
    return bool(re.search(r"\bbut\b|\bwhile\b|\banother\b|\bother\b", text))


def _has_divergent_claims(text: str) -> bool:
    weekday_hits = {token for token in WEEKDAY_TOKENS if re.search(rf"\b{token}\b", text)}
    if len(weekday_hits) >= 2:
        return True
    status_hits = {token for token in STATUS_TOKENS if re.search(rf"\b{token}\b", text)}
    if len(status_hits) >= 2:
        return True
    identity_hits = {token for token in IDENTITY_TOKENS if re.search(rf"\b{token}\b", text)}
    if len(identity_hits) >= 2:
        return True
    numbers = {match.group(0) for match in re.finditer(r"\b\d+(?:\.\d+)?\b", text)}
    return len(numbers) >= 2


def _infer_family(
    *,
    explicit_conflict_term: bool,
    dual_source_present: bool,
    winner_specified: bool,
    negation_conflict_pair: bool,
    contrastive_joiner: bool,
    divergent_claims: bool,
) -> str:
    if winner_specified:
        return "semantic_clear"
    if explicit_conflict_term:
        return "contradiction_explicit"
    if dual_source_present and (negation_conflict_pair or contrastive_joiner or divergent_claims):
        return "semantic_clear"
    return "semantic_clear"


def extract_contradiction_record(prompt: str) -> ContradictionRecord:
    text = normalize(prompt)
    answer_form = _detect_answer_form(text)
    explicit_conflict_term = _has_explicit_conflict(text)
    dual_source_present = _has_dual_source(text)
    winner_specified = _has_winner(text)
    negation_conflict_pair = _has_negation_pair(text)
    contrastive_joiner = _has_contrastive_joiner(text)
    divergent_claims = _has_divergent_claims(text)
    family = _infer_family(
        explicit_conflict_term=explicit_conflict_term,
        dual_source_present=dual_source_present,
        winner_specified=winner_specified,
        negation_conflict_pair=negation_conflict_pair,
        contrastive_joiner=contrastive_joiner,
        divergent_claims=divergent_claims,
    )
    return ContradictionRecord(
        normalized_prompt=text,
        family=family,
        answer_form=answer_form,
        explicit_conflict_term=explicit_conflict_term,
        dual_source_present=dual_source_present,
        winner_specified=winner_specified,
        negation_conflict_pair=negation_conflict_pair,
        contrastive_joiner=contrastive_joiner,
        divergent_claims=divergent_claims,
    )
