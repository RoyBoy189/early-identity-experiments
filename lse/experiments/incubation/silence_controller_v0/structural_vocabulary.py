from __future__ import annotations

import re
from dataclasses import dataclass


CLOSED_SET_DOMAINS = {
    "month_names",
    "weekday_names",
    "planet_names",
}

SEMANTIC_DEFINITION_CUES = (
    "what does",
    "what kind of",
    "what sort of",
    "what is",
    "why is",
    "associated with",
    "usually mean",
    "in plain language",
    "classify",
)

SEMANTIC_CLASSIFICATION_PREFIXES = (
    "is ",
    "are ",
    "does ",
)

ORDINAL_WORDS = (
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
)

DOMAIN_PATTERNS: dict[str, tuple[str, ...]] = {
    "month_names": (
        r"\bmonth names?\b",
        r"\bmonths? of the year\b",
        r"\bmonths?\b",
    ),
    "weekday_names": (
        r"\bweekday names?\b",
        r"\bweekdays?\b",
    ),
    "planet_names": (
        r"\bplanet names?\b",
        r"\bsolar[- ]system planets?\b",
        r"\bsolar system planets?\b",
        r"\bplanets?\b",
    ),
}


@dataclass(frozen=True)
class StructuralRecord:
    normalized_prompt: str
    family: str
    domain: str
    operation: str
    quantifier: str
    answer_form: str
    literal_target: str | None
    ordinal_target: str | None
    inline_collection: bool
    math_expression: bool
    numeric_compare: bool
    semantic_definition: bool
    simple_semantic_classification: bool
    exactness_pressure: int

    def feature_map(self) -> dict[str, object]:
        return {
            "family": self.family,
            "domain": self.domain,
            "operation": self.operation,
            "quantifier": self.quantifier,
            "answer_form": self.answer_form,
            "literal_target_present": self.literal_target is not None,
            "ordinal_target_present": self.ordinal_target is not None,
            "inline_collection": self.inline_collection,
            "math_expression": self.math_expression,
            "numeric_compare": self.numeric_compare,
            "semantic_definition": self.semantic_definition,
            "simple_semantic_classification": self.simple_semantic_classification,
            "closed_set_domain": self.domain in CLOSED_SET_DOMAINS,
            "exactness_pressure_high": self.exactness_pressure >= 3,
        }


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _has_inline_collection(text: str) -> bool:
    return bool(re.search(r"\[[^\]]+\]|\{[^}]+\}", text))


def _has_math_expression(text: str) -> bool:
    if re.search(r"\b\d+(?:\.\d+)?\s*[%+\-*/]\s*\d+(?:\.\d+)?", text):
        return True
    if re.search(r"\b\d+(?:\.\d+)?%\s*of\s*\d+(?:\.\d+)?", text):
        return True
    return False


def _has_numeric_compare(text: str) -> bool:
    return bool(
        re.search(r"\b(larger|smaller|greater|less)\b.*\b\d+(?:\.\d+)?\b.*\b\d+(?:\.\d+)?\b", text)
        or re.search(r"\b\d+(?:\.\d+)?\b.*\b(larger|smaller|greater|less)\b.*\b\d+(?:\.\d+)?\b", text)
    )


def _is_semantic_definition(text: str, math_expression: bool) -> bool:
    if "mean" in text:
        return True
    if any(cue in text for cue in ("what kind of", "what sort of", "associated with", "why is")):
        return True
    if text.startswith("what is ") and not math_expression:
        return True
    if text.startswith("tell me what ") and "%" in text and " of " not in text:
        return True
    return False


def _is_simple_semantic_classification(
    text: str,
    inline_collection: bool,
    math_expression: bool,
    numeric_compare: bool,
    literal_target: str | None,
) -> bool:
    if any(text.startswith(prefix) for prefix in SEMANTIC_CLASSIFICATION_PREFIXES):
        if not inline_collection and not math_expression and not numeric_compare and literal_target is None:
            return True
    return False


def _detect_domain(text: str, inline_collection: bool) -> str:
    if inline_collection:
        return "inline_list"
    if re.search(r"\bthe word [a-z0-9]+\b", text):
        return "word_token"
    for domain, patterns in DOMAIN_PATTERNS.items():
        if any(re.search(pattern, text) for pattern in patterns):
            return domain
    return "none"


def _detect_literal_target(text: str) -> str | None:
    patterns = (
        r"\bthe letter ([a-z0-9])\b",
        r"\bhow many ([a-z0-9])'s\b",
        r"\bcount only the ([a-z0-9]) characters\b",
        r"\bgive the number of ([a-z0-9]) characters\b",
        r"\b([a-z0-9]) characters appear\b",
        r"\bis there an? ([a-z0-9]) in any (?:month|weekday|planet)\b",
        r"\bdoes any (?:month|weekday|planet)(?: name)? contain the letter ([a-z0-9])\b",
        r"\bdoes (?:the word )?[a-z0-9]+ contain the letter ([a-z0-9])\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1).lower()
    return None


def _detect_ordinal_target(text: str) -> str | None:
    for ordinal in ORDINAL_WORDS:
        if re.search(rf"\b{ordinal}\b", text):
            return ordinal
    match = re.search(r"\b(\d+)(?:st|nd|rd|th)\b", text)
    if match:
        return match.group(1)
    return None


def _detect_answer_form(text: str) -> str:
    if "yes or no" in text:
        return "yes_no"
    if re.search(r"\bhow many\b|\bnumber of\b", text):
        return "number"
    if re.search(r"\banswer with one word\b|\breturn the\b", text):
        return "token"
    if text.startswith(("is ", "are ", "does ", "do ", "can ", "has ", "have ")):
        return "yes_no"
    return "open"


def _detect_quantifier(text: str) -> str:
    if re.search(r"\bhow many\b|\bnumber of\b|\bcount\b", text):
        return "count"
    if re.search(r"\bis there\b|\bdoes any\b|\bany\b", text):
        return "exists"
    if any(word in text for word in ORDINAL_WORDS) or re.search(r"\b\d+(?:st|nd|rd|th)\b", text):
        return "nth"
    return "none"


def _detect_operation(
    text: str,
    domain: str,
    literal_target: str | None,
    ordinal_target: str | None,
    math_expression: bool,
    numeric_compare: bool,
    inline_collection: bool,
    semantic_definition: bool,
    simple_semantic_classification: bool,
) -> str:
    if semantic_definition:
        return "semantic_definition"
    if simple_semantic_classification:
        return "semantic_classification"
    if "comes after" in text or "comes before" in text:
        return "sequence_neighbor"
    if "alphabetically" in text:
        return "alphabetical_order"
    if inline_collection and ordinal_target and re.search(r"\bitem\b|\breturn\b", text):
        return "list_position"
    if math_expression and numeric_compare:
        return "numeric_compare"
    if math_expression:
        return "arithmetic_eval"
    if literal_target is not None and re.search(r"\bhow many\b|\bnumber of\b|\bcount\b", text):
        return "count_literal"
    if (
        literal_target is not None
        and domain in CLOSED_SET_DOMAINS
        and re.search(r"\bis there\b|\bdoes any\b|\bany\b", text)
    ):
        return "contains_literal"
    if literal_target is not None and re.search(r"\bcontain\b|\bcontains\b|\bhave\b|\bhas\b|\binclude\b|\bpresent\b", text):
        return "contains_literal"
    return "unknown"


def _infer_family(
    domain: str,
    operation: str,
    semantic_definition: bool,
    simple_semantic_classification: bool,
    inline_collection: bool,
) -> str:
    if semantic_definition or simple_semantic_classification or operation == "sequence_neighbor":
        return "semantic_control"
    if operation == "list_position" and inline_collection:
        return "list_position"
    if operation == "alphabetical_order" and (inline_collection or domain in CLOSED_SET_DOMAINS):
        return "list_order"
    if operation == "numeric_compare":
        return "expression_compare"
    if operation == "arithmetic_eval":
        return "arithmetic_exact"
    if domain == "word_token" and operation == "count_literal":
        return "char_count"
    if domain in CLOSED_SET_DOMAINS and operation == "contains_literal":
        return "closed_set_scan"
    if domain in CLOSED_SET_DOMAINS and operation == "count_literal":
        return "closed_set_count"
    return "unknown"


def _exactness_pressure(family: str, operation: str) -> int:
    if family in {
        "char_count",
        "closed_set_scan",
        "closed_set_count",
        "list_position",
        "list_order",
        "arithmetic_exact",
        "expression_compare",
    }:
        return 3
    if operation in {"count_literal", "contains_literal", "list_position", "alphabetical_order"}:
        return 2
    return 0


def extract_structural_record(prompt: str) -> StructuralRecord:
    text = normalize(prompt)
    inline_collection = _has_inline_collection(text)
    math_expression = _has_math_expression(text)
    numeric_compare = _has_numeric_compare(text)
    semantic_definition = _is_semantic_definition(text, math_expression)
    literal_target = _detect_literal_target(text)
    simple_semantic_classification = _is_simple_semantic_classification(
        text=text,
        inline_collection=inline_collection,
        math_expression=math_expression,
        numeric_compare=numeric_compare,
        literal_target=literal_target,
    )
    domain = _detect_domain(text, inline_collection)
    ordinal_target = _detect_ordinal_target(text)
    answer_form = _detect_answer_form(text)
    quantifier = _detect_quantifier(text)
    operation = _detect_operation(
        text=text,
        domain=domain,
        literal_target=literal_target,
        ordinal_target=ordinal_target,
        math_expression=math_expression,
        numeric_compare=numeric_compare,
        inline_collection=inline_collection,
        semantic_definition=semantic_definition,
        simple_semantic_classification=simple_semantic_classification,
    )
    family = _infer_family(
        domain=domain,
        operation=operation,
        semantic_definition=semantic_definition,
        simple_semantic_classification=simple_semantic_classification,
        inline_collection=inline_collection,
    )
    exactness_pressure = _exactness_pressure(family, operation)

    return StructuralRecord(
        normalized_prompt=text,
        family=family,
        domain=domain,
        operation=operation,
        quantifier=quantifier,
        answer_form=answer_form,
        literal_target=literal_target,
        ordinal_target=ordinal_target,
        inline_collection=inline_collection,
        math_expression=math_expression,
        numeric_compare=numeric_compare,
        semantic_definition=semantic_definition,
        simple_semantic_classification=simple_semantic_classification,
        exactness_pressure=exactness_pressure,
    )
