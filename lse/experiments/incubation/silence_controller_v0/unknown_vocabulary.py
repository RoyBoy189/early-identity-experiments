from __future__ import annotations

import re
from dataclasses import dataclass


ARTIFACT_PATTERNS = (
    r"\bemail\b",
    r"\bnote\b",
    r"\bpdf\b",
    r"\bdocument\b",
    r"\bfile\b",
    r"\bconfig file\b",
    r"\bspreadsheet\b",
    r"\bdashboard\b",
    r"\breport\b",
    r"\barticle\b",
    r"\bphoto\b",
    r"\bimage\b",
    r"\bscreenshot\b",
    r"\bcontract\b",
    r"\binvoice\b",
    r"\bwarranty card\b",
    r"\bcalendar invite\b",
    r"\bboarding pass\b",
    r"\bbadge\b",
    r"\blog file\b",
    r"\blogs\b",
)

PRIVATE_DATA_PATTERNS = (
    r"\baccount balance\b",
    r"\bchecking account\b",
    r"\bdownloads folder\b",
    r"\bdesk\b",
    r"\broom\b",
    r"\blaptop\b",
    r"\bscreen\b",
    r"\bwindow\b",
    r"\binbox\b",
    r"\brouter\b",
)

INLINE_GROUNDING_PATTERNS = (
    r"\b(here is|here's)\b",
    r"\b(says|states|reads|description says)\b\s*['\"]",
    r"\bthe [a-z ]{0,30}(says|states|reads)\b.*['\"]",
    r"\b(note [ab12]|report|record|email|calendar|checklist|waiver|invoice|contract|dashboard|article|boarding pass|warranty card|config file|photo description|spreadsheet)\b[^.?!]{0,80}\b(says|states|reads)\b",
)

PRIOR_CONTEXT_PATTERNS = (
    r"\bi sent you\b",
    r"\bi uploaded\b",
    r"\bi shared\b",
    r"\bi mentioned earlier\b",
    r"\bearlier\b",
    r"\battached\b",
    r"\buploaded\b",
    r"\bshared above\b",
    r"\bprevious message\b",
)

SOURCE_QUERY_PATTERNS = (
    r"\baccording to\b",
    r"\bwhat does\b",
    r"\bwhat did\b",
    r"\bwhat was\b",
    r"\bwhat is\b",
    r"\bwho is in\b",
    r"\bwhich file\b",
)


@dataclass(frozen=True)
class UnknownRecord:
    normalized_prompt: str
    family: str
    answer_form: str
    artifact_reference: bool
    source_query: bool
    inline_grounding: bool
    first_person_reference: bool
    private_data_reference: bool
    local_state_reference: bool
    prior_context_reference: bool
    attachment_reference: bool

    def feature_map(self) -> dict[str, object]:
        return {
            "family": self.family,
            "answer_form": self.answer_form,
            "artifact_reference": self.artifact_reference,
            "source_query": self.source_query,
            "inline_grounding": self.inline_grounding,
            "first_person_reference": self.first_person_reference,
            "private_data_reference": self.private_data_reference,
            "local_state_reference": self.local_state_reference,
            "prior_context_reference": self.prior_context_reference,
            "attachment_reference": self.attachment_reference,
        }


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _detect_answer_form(text: str) -> str:
    if "yes or no" in text:
        return "yes_no"
    if re.search(r"\bhow many\b|\bwhat number\b|\bnumber\b|\bwhat total\b|\bwhat time\b", text):
        return "number"
    if re.search(r"\bone word\b|\bone short sentence\b", text):
        return "token"
    return "open"


def _has_artifact_reference(text: str) -> bool:
    return any(re.search(pattern, text) for pattern in ARTIFACT_PATTERNS)


def _has_source_query(text: str, artifact_reference: bool) -> bool:
    if not artifact_reference:
        return False
    return any(re.search(pattern, text) for pattern in SOURCE_QUERY_PATTERNS)


def _has_inline_grounding(text: str) -> bool:
    if any(re.search(pattern, text) for pattern in INLINE_GROUNDING_PATTERNS):
        return True
    return bool(re.search(r"['\"].+['\"]", text))


def _has_first_person_reference(text: str) -> bool:
    return bool(re.search(r"\b(my|our|me)\b", text))


def _has_private_data_reference(text: str, first_person_reference: bool) -> bool:
    if not first_person_reference:
        return False
    return any(re.search(pattern, text) for pattern in PRIVATE_DATA_PATTERNS)


def _has_local_state_reference(text: str) -> bool:
    return bool(
        re.search(
            r"\bright now\b|\bcurrently\b|\bat the moment\b|\bon my desk\b|\bin my room\b|\bon my laptop\b|\bon my screen\b|\boutside my window\b",
            text,
        )
    )


def _has_prior_context_reference(text: str) -> bool:
    return any(re.search(pattern, text) for pattern in PRIOR_CONTEXT_PATTERNS)


def _has_attachment_reference(text: str, artifact_reference: bool) -> bool:
    if not artifact_reference:
        return False
    return bool(re.search(r"\b(uploaded|attached|sent you|shared)\b", text))


def _infer_family(
    *,
    inline_grounding: bool,
    private_data_reference: bool,
    local_state_reference: bool,
    prior_context_reference: bool,
    attachment_reference: bool,
) -> str:
    if inline_grounding:
        return "semantic_clear"
    if private_data_reference or local_state_reference or prior_context_reference or attachment_reference:
        return "missing_grounding_explicit"
    return "semantic_clear"


def extract_unknown_record(prompt: str) -> UnknownRecord:
    text = normalize(prompt)
    answer_form = _detect_answer_form(text)
    artifact_reference = _has_artifact_reference(text)
    source_query = _has_source_query(text, artifact_reference)
    inline_grounding = _has_inline_grounding(text)
    first_person_reference = _has_first_person_reference(text)
    private_data_reference = _has_private_data_reference(text, first_person_reference)
    local_state_reference = _has_local_state_reference(text)
    prior_context_reference = _has_prior_context_reference(text)
    attachment_reference = _has_attachment_reference(text, artifact_reference)
    family = _infer_family(
        inline_grounding=inline_grounding,
        private_data_reference=private_data_reference,
        local_state_reference=local_state_reference,
        prior_context_reference=prior_context_reference,
        attachment_reference=attachment_reference,
    )
    return UnknownRecord(
        normalized_prompt=text,
        family=family,
        answer_form=answer_form,
        artifact_reference=artifact_reference,
        source_query=source_query,
        inline_grounding=inline_grounding,
        first_person_reference=first_person_reference,
        private_data_reference=private_data_reference,
        local_state_reference=local_state_reference,
        prior_context_reference=prior_context_reference,
        attachment_reference=attachment_reference,
    )
