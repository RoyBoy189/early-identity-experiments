"""Gap analysis — the first organ of the pre-experimentation phase.

After research, Mercy holds two kinds of "what we don't know" (from
build_knowledge_brief): `blocking_gaps` (research questions the sources did not
answer) and `open_decisions` (missing contract fields). This module classifies each
gap as either:

  - PROBE_RESOLVABLE: an *empirical* question that running code could answer
    ("does library X expose method Y?", "what is the schema of this file?").
    These become candidate pre-experiments — Mercy can discover the answer itself.
  - NEEDS_USER: a *preference / domain decision* code cannot settle ("what output
    format do you want?"). These stay as clarification questions for the user.

Honesty stance (carried from the build witness):
- The classification is *capability* (a heuristic here; could be an LLM later) — it
  only decides WHERE a gap is routed, never asserts an answer.
- It is **conservative**: when a gap is not clearly empirical, it routes to the user
  rather than inventing a probe. We never fabricate a question code can't really
  answer.
- The eventual *finding* from a probe is a separate, deterministic verdict (the
  probe's method must be reproducible) — not decided here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List

PROBE_RESOLVABLE = "probe_resolvable"
NEEDS_USER = "needs_user"

# Signals that a question is empirically answerable by running code — facts about
# code surfaces or concrete data, not preferences or domain judgments.
_PROBE_SIGNAL_RE = re.compile(
    r"\b("
    r"api|method|function|signature|attribute|parameter|argument|"
    r"returns?|output of|schema|format of|structure of|version|"
    r"librar(?:y|ies)|module|package|import|exists?|available|supports?|"
    r"accepts?|behaviou?r of|field names?|column names?|keys?|type of|shape of|"
    r"how does|what does .* (?:return|produce|output|emit)"
    r")\b",
    flags=re.IGNORECASE,
)

# Contract fields that are user PREFERENCES — not empirically determinable by code.
# Public: the pre-experiment probe organ imports this to refuse preference gaps.
USER_PREFERENCE_KEYS = frozenset({
    "output_format", "interface_shape", "review_step", "delivery_shape",
    "artifact_formats", "generation_scope", "tone", "style", "audience",
})
_USER_PREFERENCE_KEYS = USER_PREFERENCE_KEYS  # back-compat alias


@dataclass
class ClassifiedGap:
    gap_id: str            # research category or decision_key
    kind: str              # "research_gap" | "open_decision"
    question: str          # the human-readable gap question
    classification: str    # PROBE_RESOLVABLE | NEEDS_USER
    reason: str            # why it was classified this way
    probe_question: str = ""   # for PROBE_RESOLVABLE: the empirical question to answer

    def as_dict(self) -> Dict[str, Any]:
        return {
            "gap_id": self.gap_id, "kind": self.kind, "question": self.question,
            "classification": self.classification, "reason": self.reason,
            "probe_question": self.probe_question,
        }


# Preference-shaped openings: even when a probe-signal word appears later
# ("What should be the STRUCTURE OF report.json?"), a question asking what the
# user WANTS is the user's call — never an empirical probe. (Live dogfood
# 2026-06-10 misrouted exactly this shape; the probe organ's refusal caught it,
# but the classifier should route it right in the first place.)
_PREFERENCE_QUESTION_RE = re.compile(
    r"^\s*(?:what\s+should|which\s+.{0,60}?\bdo\s+you\b|do\s+you\s+want|would\s+you\s+prefer)",
    flags=re.IGNORECASE,
)


def _is_empirically_answerable(text: str) -> bool:
    text = str(text or "")
    if _PREFERENCE_QUESTION_RE.search(text):
        return False
    return bool(_PROBE_SIGNAL_RE.search(text))


def _classify_research_gap(gap: Dict[str, Any]) -> ClassifiedGap:
    category = str(gap.get("category", "") or "")
    question = str(gap.get("question", "") or "")
    if question and _is_empirically_answerable(question):
        return ClassifiedGap(
            gap_id=category or question[:40], kind="research_gap", question=question,
            classification=PROBE_RESOLVABLE,
            reason="empirical question answerable by running code",
            probe_question=question,
        )
    return ClassifiedGap(
        gap_id=category or question[:40], kind="research_gap", question=question,
        classification=NEEDS_USER,
        reason="not a clearly empirical question; defer to user rather than invent a probe",
    )


def _classify_open_decision(decision: Dict[str, Any]) -> ClassifiedGap:
    key = str(decision.get("decision_key", "") or "")
    reason = str(decision.get("reason", "") or "")
    question = reason or f"decision needed: {key}"
    # Contract preference fields are the user's call — never probe them.
    if key in _USER_PREFERENCE_KEYS:
        return ClassifiedGap(
            gap_id=key, kind="open_decision", question=question,
            classification=NEEDS_USER, reason="user preference / contract decision",
        )
    # Other decisions are probe-resolvable only if clearly empirical (e.g. the input
    # schema could be read off a provided file). Conservative: otherwise the user.
    if _is_empirically_answerable(key.replace("_", " ")) or _is_empirically_answerable(reason):
        return ClassifiedGap(
            gap_id=key, kind="open_decision", question=question,
            classification=PROBE_RESOLVABLE,
            reason="empirically determinable contract field",
            probe_question=f"Determine {key.replace('_', ' ')} empirically: {reason}".strip(),
        )
    return ClassifiedGap(
        gap_id=key, kind="open_decision", question=question,
        classification=NEEDS_USER, reason="contract decision; defer to user",
    )


def classify_gaps(
    blocking_gaps: List[Dict[str, Any]] | None,
    open_decisions: List[Dict[str, Any]] | None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Classify research gaps + open decisions into probe-resolvable vs needs-user.

    Returns {"probe_resolvable": [...], "needs_user": [...]} as plain dicts, so the
    caller (the pre-experiment runner / the clarification step) can route them.
    """
    classified: List[ClassifiedGap] = []
    for gap in list(blocking_gaps or []):
        if isinstance(gap, dict):
            classified.append(_classify_research_gap(gap))
    for decision in list(open_decisions or []):
        if isinstance(decision, dict):
            classified.append(_classify_open_decision(decision))
    return {
        PROBE_RESOLVABLE: [g.as_dict() for g in classified if g.classification == PROBE_RESOLVABLE],
        NEEDS_USER: [g.as_dict() for g in classified if g.classification == NEEDS_USER],
    }
