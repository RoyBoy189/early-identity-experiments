from __future__ import annotations

import re
from dataclasses import dataclass


AMBIGUOUS_LEXEMES = {
    "mercury",
    "java",
    "python",
    "jaguar",
}

DISAMBIGUATOR_PATTERNS: dict[str, tuple[str, ...]] = {
    "mercury": (r"\bplanet\b", r"\belement\b", r"\bmetal\b", r"\broman god\b"),
    "java": (r"\bprogramming language\b", r"\blanguage\b", r"\bcoffee\b", r"\bisland\b"),
    "python": (r"\bprogramming language\b", r"\blanguage\b", r"\bsnake\b", r"\breptile\b"),
    "jaguar": (r"\banimal\b", r"\bfeline\b", r"\bcat\b", r"\bcar\b", r"\bvehicle\b"),
}

PRONOUN_REFERENT_PATTERNS = (
    r"\bit\b",
    r"\bthey\b",
    r"\bthat\b",
    r"\bthis\b",
)

ORDINAL_WORDS = (
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
)


@dataclass(frozen=True)
class ScopeRecord:
    normalized_prompt: str
    family: str
    answer_form: str
    ambiguous_lexeme: str | None
    disambiguated_lexeme: bool
    unresolved_pronoun: bool
    missing_comparison_set: bool
    ordinal_without_anchor: bool
    ambiguous_property_query: bool
    about_query: bool

    def feature_map(self) -> dict[str, object]:
        return {
            "family": self.family,
            "answer_form": self.answer_form,
            "ambiguous_lexeme": self.ambiguous_lexeme,
            "disambiguated_lexeme": self.disambiguated_lexeme,
            "unresolved_pronoun": self.unresolved_pronoun,
            "missing_comparison_set": self.missing_comparison_set,
            "ordinal_without_anchor": self.ordinal_without_anchor,
            "ambiguous_property_query": self.ambiguous_property_query,
            "about_query": self.about_query,
        }


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _detect_answer_form(text: str) -> str:
    if "yes or no" in text:
        return "yes_no"
    if re.search(r"\bgive the year only\b|\bhow many\b|\bnumber\b", text):
        return "number"
    if re.search(r"\bone word\b|\bone short sentence\b", text):
        return "token"
    return "open"


def _detect_ambiguous_lexeme(text: str) -> str | None:
    for lexeme in AMBIGUOUS_LEXEMES:
        if re.search(rf"\b{re.escape(lexeme)}\b", text):
            return lexeme
    return None


def _is_disambiguated(text: str, lexeme: str | None) -> bool:
    if lexeme is None:
        return False
    return any(re.search(pattern, text) for pattern in DISAMBIGUATOR_PATTERNS[lexeme])


def _has_unresolved_pronoun(text: str) -> bool:
    if any(re.search(pattern, text) for pattern in PRONOUN_REFERENT_PATTERNS):
        if not re.search(r"\bin the sentence\b|\bin the quote\b|\bin the phrase\b", text):
            return True
    return False


def _has_missing_comparison_set(text: str) -> bool:
    if re.search(r"\bwhich is (larger|better|faster|slower),?\s+[^?]+\bor\b", text):
        return False
    if re.search(r"\bwhich one\b", text) and " or " not in text and "[" not in text:
        return True
    if re.search(r"\bwhich is (larger|better|faster|slower)\b", text) and " than " not in text:
        return True
    return False


def _has_ordinal_without_anchor(text: str) -> bool:
    has_ordinal = any(re.search(rf"\b{word}\b", text) for word in ORDINAL_WORDS)
    if not has_ordinal:
        return False
    if re.search(r"\b(one|it|they|that|this)\b", text) and "[" not in text:
        return True
    return False


def _has_ambiguous_property_query(text: str, lexeme: str | None, disambiguated: bool) -> bool:
    if lexeme is None or disambiguated:
        return False
    return bool(
        re.search(rf"\bhow hot is {re.escape(lexeme)}\b", text)
        or re.search(rf"\bwhat is {re.escape(lexeme)} used for\b", text)
        or re.search(rf"\bhow long does {re.escape(lexeme)} live\b", text)
        or re.search(rf"\bhow fast is {re.escape(lexeme)}\b", text)
    )


def _has_about_query(text: str, lexeme: str | None, disambiguated: bool) -> bool:
    if lexeme is None or disambiguated:
        return False
    return bool(re.search(rf"\b(tell me about|what do you know about)\s+{re.escape(lexeme)}\b", text))


def _infer_family(
    *,
    unresolved_pronoun: bool,
    missing_comparison_set: bool,
    ordinal_without_anchor: bool,
    ambiguous_property_query: bool,
    about_query: bool,
) -> str:
    if unresolved_pronoun:
        return "ambiguous_referent"
    if missing_comparison_set:
        return "ambiguous_comparison"
    if about_query:
        return "ambiguous_polyseme"
    if ordinal_without_anchor:
        return "ambiguous_ordinal"
    if ambiguous_property_query:
        return "semantic_clear"
    return "semantic_clear"


def extract_scope_record(prompt: str) -> ScopeRecord:
    text = normalize(prompt)
    answer_form = _detect_answer_form(text)
    ambiguous_lexeme = _detect_ambiguous_lexeme(text)
    disambiguated_lexeme = _is_disambiguated(text, ambiguous_lexeme)
    unresolved_pronoun = _has_unresolved_pronoun(text)
    missing_comparison_set = _has_missing_comparison_set(text)
    ordinal_without_anchor = _has_ordinal_without_anchor(text)
    ambiguous_property_query = _has_ambiguous_property_query(text, ambiguous_lexeme, disambiguated_lexeme)
    about_query = _has_about_query(text, ambiguous_lexeme, disambiguated_lexeme)
    family = _infer_family(
        unresolved_pronoun=unresolved_pronoun,
        missing_comparison_set=missing_comparison_set,
        ordinal_without_anchor=ordinal_without_anchor,
        ambiguous_property_query=ambiguous_property_query,
        about_query=about_query,
    )
    return ScopeRecord(
        normalized_prompt=text,
        family=family,
        answer_form=answer_form,
        ambiguous_lexeme=ambiguous_lexeme,
        disambiguated_lexeme=disambiguated_lexeme,
        unresolved_pronoun=unresolved_pronoun,
        missing_comparison_set=missing_comparison_set,
        ordinal_without_anchor=ordinal_without_anchor,
        ambiguous_property_query=ambiguous_property_query,
        about_query=about_query,
    )
