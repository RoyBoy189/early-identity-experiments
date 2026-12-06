"""Goal-scan organ — Move 3A: the parent NAMES API-existence unknowns.

Live dogfooding (2026-06-10) showed the probe phase starving upstream: a goal
that depended on a hallucinated API (json.parse_strict) sailed through because
the model's research wave never *named* the API as an unknown — it did not
notice it was hallucinating. This organ closes that hole deterministically:
scan the goal text for API references and seed each one as a low-authority
investigation candidate, phrased EXACTLY in the shape the probe parser accepts
(round-trip locked by tests), so the chain
    goal text -> investigation -> blocking gap -> probe -> observed finding
is deterministic end-to-end.

Honesty stance:
- The scan only NAMES candidate unknowns; it asserts nothing. Research and the
  probe decide. Conservative: strict identifier gates, file-extension and
  stopword blocklists, hard cap, no candidate on ambiguity.
- Candidates merge AFTER model-generated investigations and dedupe against
  them (by category and by parse-target), so model-named gaps keep priority.
- This module imports only the probe organ's pure PARSER (for round-trip
  dedupe) — never its runner. Probing authority stays where it is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from mercy_pre_experiment import parse_api_existence_target

GOAL_SCAN_METHOD = "web_research"   # only web_research investigations become research questions
GOAL_SCAN_SEEDED_BY = "goal_scan"
GOAL_SCAN_CATEGORY_PREFIX = "api_existence::"
MAX_GOAL_SCAN_CANDIDATES = 3

_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
_DOTTED = rf"{_IDENT}(?:\.{_IDENT})*"
_MEMBER = r"(function|method|attribute|class)"
_IDENT_RE = re.compile(rf"^{_IDENT}$")

# Modules that are grammar, not libraries.
_MODULE_STOPWORDS = frozenset({
    "the", "this", "that", "a", "an", "your", "my", "our", "its",
    "standard", "python", "std", "core", "builtin", "native", "given",
})

# A dotted token whose FINAL segment is a file extension is a filename, not an
# API path (report.json, data.csv, main.py — the live false-positive class).
_EXTENSION_BLOCKLIST = frozenset({
    "json", "csv", "py", "md", "txt", "html", "htm", "xlsx", "xls", "ipynb",
    "yaml", "yml", "toml", "png", "jpg", "jpeg", "gif", "webp", "pdf", "gz",
    "zip", "tar", "exe", "bat", "js", "ts", "css", "xml", "ini", "cfg", "log",
    "tsv", "parquet", "db", "sqlite", "bin", "dat",
})

# Extraction patterns. Each pins module/attribute to strict identifier shape.
_P_POSSESSIVE = re.compile(  # "the json library's parse_strict function"
    rf"\b(?:the\s+)?({_IDENT})\s+(?:library|module|package)'s\s+"
    rf"[`'\"]?({_DOTTED})[`'\"]?\s+{_MEMBER}\b",
    re.IGNORECASE,
)
_P_EXPOSES = re.compile(  # "whether the requests library exposes a Session.mount method"
    rf"\b(?:whether|if|does)\s+(?:the\s+)?({_IDENT})\s+(?:library|module|package)\s+"
    rf"(?:expose|has|have|provide|support|include|offer|contain)s?\s+"
    rf"(?:a\s+|an\s+|the\s+)?[`'\"]?({_DOTTED})[`'\"]?\s+{_MEMBER}\b",
    re.IGNORECASE,
)
_P_FROM_MODULE = re.compile(  # "the dumps function from the json module"
    rf"\b(?:the\s+)?[`'\"]?({_DOTTED})[`'\"]?\s+{_MEMBER}\s+(?:of|from|in)\s+"
    rf"(?:the\s+)?({_IDENT})\s+(?:library|module|package)\b",
    re.IGNORECASE,
)
_P_BACKTICK_DOTTED = re.compile(rf"`({_IDENT}(?:\.{_IDENT})+)`")
_P_DOTTED_CALL = re.compile(rf"\b({_IDENT}(?:\.{_IDENT})+)\s*\(")

# Doc-scan only (A1): a BARE possessive — "numpy's lyapunov_spectrum function".
# Too loose for goal text (where every API is fair game), but safe for prose
# documents BECAUSE doc-scan additionally requires an uncertainty cue nearby.
_P_BARE_POSSESSIVE = re.compile(
    rf"\b({_IDENT})'s\s+[`'\"]?({_DOTTED})[`'\"]?\s+{_MEMBER}\b",
    re.IGNORECASE,
)
# The curiosity trigger: the document flags its OWN reference as doubtful.
# A reference is only seeded from a document when one of these sits nearby.
_DOC_UNCERTAINTY_CUE = re.compile(
    r"verif(?:y|ied|ication)|only if it (?:actually )?exists|if it (?:actually )?exists|"
    r"no built-?in|not built-?in|provides? no|does(?: not|n't) exist|"
    r"may not exist|might not exist|may not be available|check (?:whether|that|if)|"
    r"before depending|if available|where available|if present|confirm (?:it|that|whether)",
    re.IGNORECASE,
)
_DOC_CUE_WINDOW = 200  # chars on each side of the API reference


@dataclass(frozen=True)
class GoalScanCandidate:
    module: str
    attribute: str          # dotted allowed ("Session.mount")
    member_kind: str        # function | method | attribute | class
    category: str           # f"api_existence::{module}.{attribute}"
    prompt: str             # probe-parseable, round-trip locked
    why: str
    pattern_id: str         # which extraction pattern fired (auditability)

    def as_investigation(self) -> Dict[str, Any]:
        return {
            "method": GOAL_SCAN_METHOD,
            "category": self.category,
            "prompt": self.prompt,
            "why": self.why,
            "seeded_by": GOAL_SCAN_SEEDED_BY,
        }


def probe_prompt(module: str, attribute: str, member_kind: str = "function") -> str:
    """The canonical probe-parseable question shape (_P_LIBRARY_MEMBER)."""
    return f"Does the {module} library expose a {attribute} {member_kind}?"


def _valid_target(module: str, attribute: str) -> bool:
    if not module or not attribute:
        return False
    if module.lower() in _MODULE_STOPWORDS:
        return False
    segments = module.split(".") + attribute.split(".")
    if not all(_IDENT_RE.match(seg) for seg in segments):
        return False
    if attribute.split(".")[-1].lower() in _EXTENSION_BLOCKLIST:
        return False
    return True


def _candidate(module: str, attribute: str, member_kind: str, *, pattern_id: str,
               position: int) -> "Tuple[int, GoalScanCandidate] | None":
    module = str(module or "").strip()
    attribute = str(attribute or "").strip()
    member_kind = (member_kind or "function").lower()
    if not _valid_target(module, attribute):
        return None
    return position, GoalScanCandidate(
        module=module,
        attribute=attribute,
        member_kind=member_kind,
        category=f"{GOAL_SCAN_CATEGORY_PREFIX}{module}.{attribute}",
        prompt=probe_prompt(module, attribute, member_kind),
        why=(
            f"The goal text references {module}.{attribute} — its existence must be "
            "grounded by research or a probe, never assumed (the builder model is "
            "known to hallucinate APIs)."
        ),
        pattern_id=pattern_id,
    )


def extract_api_candidates(goal: str, *, max_candidates: int = MAX_GOAL_SCAN_CANDIDATES) -> List[GoalScanCandidate]:
    """Conservatively extract API-reference candidates from goal text, in
    textual order, deduped, capped. Anything ambiguous yields no candidate."""
    text = str(goal or "")
    raw: List[Tuple[int, GoalScanCandidate]] = []
    for match in _P_POSSESSIVE.finditer(text):
        entry = _candidate(match.group(1), match.group(2), match.group(3),
                           pattern_id="possessive", position=match.start())
        if entry:
            raw.append(entry)
    for match in _P_EXPOSES.finditer(text):
        entry = _candidate(match.group(1), match.group(2), match.group(3),
                           pattern_id="exposes", position=match.start())
        if entry:
            raw.append(entry)
    for match in _P_FROM_MODULE.finditer(text):
        entry = _candidate(match.group(3), match.group(1), match.group(2),
                           pattern_id="from_module", position=match.start())
        if entry:
            raw.append(entry)
    for pattern, pattern_id in ((_P_BACKTICK_DOTTED, "backtick"), (_P_DOTTED_CALL, "dotted_call")):
        for match in pattern.finditer(text):
            parts = match.group(1).split(".")
            entry = _candidate(parts[0], ".".join(parts[1:]), "function",
                               pattern_id=pattern_id, position=match.start())
            if entry:
                raw.append(entry)

    raw.sort(key=lambda pair: pair[0])
    seen: set = set()
    out: List[GoalScanCandidate] = []
    for _pos, candidate in raw:
        key = (candidate.module.lower(), candidate.attribute)
        if key in seen:
            continue
        seen.add(key)
        out.append(candidate)
        if len(out) >= max_candidates:
            break
    return out


def _near_uncertainty_cue(text: str, start: int, end: int) -> bool:
    window = text[max(0, start - _DOC_CUE_WINDOW): end + _DOC_CUE_WINDOW]
    return bool(_DOC_UNCERTAINTY_CUE.search(window))


def extract_doc_api_candidates(text: str, *, max_candidates: int = MAX_GOAL_SCAN_CANDIDATES) -> List[GoalScanCandidate]:
    """A1 (2026-06-13): extract API-reference candidates from a REFERENCED
    DOCUMENT's body, but only where the document itself flags the reference as
    uncertain (a verify/doubt cue within `_DOC_CUE_WINDOW` chars). This is the
    curious-researcher trigger: when a handout says 'numpy's lyapunov_spectrum
    function only if it actually exists — verify before depending on it', probe
    it before building. The uncertainty gate is what makes scanning long prose
    conservative (unlike goal text, where every API mention is fair game).

    Reuses the goal-scan patterns PLUS a bare-possessive pattern (too loose for
    goal text, safe here because of the gate). Same `GoalScanCandidate` shape,
    so candidates round-trip the probe parser identically."""
    body = str(text or "")
    raw: List[Tuple[int, GoalScanCandidate]] = []

    def _collect(pattern: re.Pattern[str], mod_grp: int, attr_grp: int, mem_grp: int, pattern_id: str) -> None:
        for match in pattern.finditer(body):
            if not _near_uncertainty_cue(body, match.start(), match.end()):
                continue
            member = match.group(mem_grp) if mem_grp else "function"
            entry = _candidate(match.group(mod_grp), match.group(attr_grp), member,
                               pattern_id=pattern_id, position=match.start())
            if entry:
                raw.append(entry)

    _collect(_P_POSSESSIVE, 1, 2, 3, "doc_possessive")
    _collect(_P_EXPOSES, 1, 2, 3, "doc_exposes")
    _collect(_P_FROM_MODULE, 3, 1, 2, "doc_from_module")
    _collect(_P_BARE_POSSESSIVE, 1, 2, 3, "doc_bare_possessive")
    for pattern, pattern_id in ((_P_BACKTICK_DOTTED, "doc_backtick"), (_P_DOTTED_CALL, "doc_dotted_call")):
        for match in pattern.finditer(body):
            if not _near_uncertainty_cue(body, match.start(), match.end()):
                continue
            parts = match.group(1).split(".")
            entry = _candidate(parts[0], ".".join(parts[1:]), "function",
                               pattern_id=pattern_id, position=match.start())
            if entry:
                raw.append(entry)

    raw.sort(key=lambda pair: pair[0])
    seen: set = set()
    out: List[GoalScanCandidate] = []
    for _pos, candidate in raw:
        key = (candidate.module.lower(), candidate.attribute)
        if key in seen:
            continue
        seen.add(key)
        out.append(candidate)
        if len(out) >= max_candidates:
            break
    return out


def merge_into_investigations(
    investigations: List[Dict[str, Any]],
    candidates: List[GoalScanCandidate],
) -> List[Dict[str, Any]]:
    """Append seeded candidates AFTER model investigations (model-named gaps
    keep priority), deduping by category AND by parse-target of existing
    prompts. Never reorders or truncates the model's items."""
    out = [item for item in list(investigations or [])]
    existing_categories = {
        str(item.get("category", "") or "").strip()
        for item in out if isinstance(item, dict)
    }
    existing_targets: set = set()
    for item in out:
        if not isinstance(item, dict):
            continue
        target = parse_api_existence_target(str(item.get("prompt", "") or ""))
        if target is not None:
            existing_targets.add(target)
    for candidate in candidates:
        if candidate.category in existing_categories:
            continue
        if (candidate.module, candidate.attribute) in existing_targets:
            continue
        out.append(candidate.as_investigation())
        existing_categories.add(candidate.category)
        existing_targets.add((candidate.module, candidate.attribute))
    return out
