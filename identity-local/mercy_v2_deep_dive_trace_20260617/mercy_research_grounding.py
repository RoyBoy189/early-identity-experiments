"""Shared search and preflight grounding for Gather + Stage 4.

This module deliberately keeps the research path bounded:
- up to 5 search hits
- up to 3 fetched pages
- shallow text extraction only

It is used by both the general Gather lane and Stage 4 preflight so the
architecture reasons from one grounding stack instead of two drifting copies.
"""

from __future__ import annotations

import html
import os
import re
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, Iterable, List, Tuple
from urllib.parse import urlparse


MAX_SEARCH_RESULTS = 5
MAX_FETCHED_PAGES = 3
MAX_PAGE_EXTRACT_CHARS = 4000

_SCRIPT_RE = re.compile(r"<script\b.*?</script>", re.I | re.S)
_STYLE_RE = re.compile(r"<style\b.*?</style>", re.I | re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")

_YEAR_RANGE_RE = re.compile(r"\b(20\d{2})\s*(?:-|–|to)\s*(20\d{2})\b")
_SINCE_YEAR_RE = re.compile(r"\b(?:since|after|from)\s+(20\d{2})\b", re.I)
_LAST_N_YEARS_RE = re.compile(r"\blast\s+(\d+)\s+years?\b", re.I)
_RECENT_RE = re.compile(r"\b(?:recent|latest|current)\b", re.I)

_TAVILY_RESEARCH_DELIVERY_EXCLUDES = [
    "researchgate.net",
    "academia.edu",
    "coursehero.com",
    "chegg.com",
    "quizlet.com",
    "scribd.com",
]


@dataclass
class SearchHit:
    title: str
    snippet: str
    url: str
    # A5 part 1: Tavily can return the page body inline (include_raw_content).
    # Retained (bounded) so a failed separate fetch falls back to real content
    # instead of leaving the token-grounding gate on snippet_only.
    raw_content: str = ""


@dataclass
class FetchedPage:
    url: str
    extract: str
    content_type: str
    error: str = ""


@dataclass
class ResearchFinding:
    query: str
    provider: str
    urls: List[str]
    fetched_urls: List[str]
    fetch_failures: List[str]
    evidence_level: str
    sufficiency: str
    hits: List[Dict[str, str]]
    extracts: List[Dict[str, str]]

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def source_quality_for_url(url: str) -> str:
    """Canonical source-quality classifier.

    SINGLE SOURCE OF TRUTH — `mercy_parent_loop.source_quality_for_url`
    imports this function. Do not duplicate. Conservative default: any
    unknown domain is `aggregator` (rank 1), not `author_page` (rank 4).
    """
    try:
        parsed = urlparse(str(url or ""))
        domain = parsed.netloc.lower().replace("www.", "")
        path = parsed.path.lower()
    except Exception:  # noqa: BLE001
        return "aggregator"
    if domain.endswith(".gov") or domain.endswith(".edu"):
        if path.endswith(".pdf") or "/paper" in path or "/pub" in path:
            return "primary_paper"
        return "course_notes_or_survey"
    if any(domain.endswith(suffix) for suffix in (
        "arxiv.org", "doi.org", "acm.org", "ieee.org",
        "springer.com", "nature.com", "sciencedirect.com",
    )):
        return "primary_paper"
    if any(domain.endswith(suffix) for suffix in (
        "pytorch.org", "tensorflow.org", "kaggle.com", "docs.python.org",
        "developer.mozilla.org", "openai.com", "anthropic.com",
    )):
        return "official_docs"
    if any(token in domain for token in ("github.io", "readthedocs", "cs.", "math.")):
        return "author_page"
    if any(token in domain for token in ("medium.com", "substack.com", "towardsdatascience.com", "blog")):
        return "blog"
    if any(token in domain for token in ("wikipedia.org", "researchgate.net", "reddit.com", "stackexchange.com")):
        return "aggregator"
    return "aggregator"


# Backward-compatible alias for internal uses that imported the underscore name.
_source_quality = source_quality_for_url


def _quality_counts(urls: Iterable[str]) -> Dict[str, int]:
    counts = {"primary_paper": 0, "author_page": 0, "official_docs": 0, "course_notes_or_survey": 0, "blog": 0, "aggregator": 0}
    for url in urls:
        label = _source_quality(url)
        counts[label] = counts.get(label, 0) + 1
    return counts


def search_provider_name() -> str:
    return "tavily" if os.environ.get("TAVILY_API_KEY") else "duckduckgo_lite"


def classify_research_profile(
    goal: str,
    *,
    task_class: str = "",
    input_types: Iterable[str] | None = None,
    artifact_formats: Iterable[str] | None = None,
) -> str:
    """Deterministic research-profile classifier with ABSTENTION.

    Returns one of: "research_delivery", "ml_training_pipeline", "web_app",
    "cli_tool", "artifact_reproduction", or "" (abstain) when no profile
    signal is detected. Callers that need a non-empty value should use
    ``classify_research_profile(...) or "artifact_reproduction"`` so the
    fallback is visible at the call site rather than baked silently into
    the classifier.
    """
    lowered = str(goal or "").lower()
    task_class = str(task_class or "").strip().lower()
    input_types = {str(item).strip().lower() for item in (input_types or []) if str(item).strip()}
    artifact_formats = {str(item).strip().lower() for item in (artifact_formats or []) if str(item).strip()}

    if task_class == "research_delivery" or any(
        token in lowered for token in (
            "research the",
            "replication plan",
            "literature review",
            "strongest evidence",
            "reading roadmap",
            "reading list",
            "produce a survey",
            "open problems",
        )
    ):
        return "research_delivery"
    if any(
        token in lowered
        for token in (
            "gan",
            "diffusion",
            "checkpoint",
            "weights",
            "kaggle",
            "free gpu",
            "dataset",
            "training loop",
            "pytorch",
            "tensorflow",
            "sprite",
            "pixel art",
            "train a model",
            "training pipeline",
        )
    ):
        return "ml_training_pipeline"
    if task_class == "web_app" or any(token in lowered for token in ("web app", "html", "browser", "frontend", "single-page")):
        return "web_app"
    # Note: "tool" alone is too broad ("research tool", "ML tool") so we require
    # the explicit CLI tokens or task-class signal.
    if task_class == "tool_or_cli" or any(token in lowered for token in (
        "cli", "command line", "tracker", "parser", "converter",
    )):
        return "cli_tool"
    if task_class == "artifact_generator" or input_types & {"image", "document", "file"} or artifact_formats:
        return "artifact_reproduction"
    # Text-only signals for artifact reproduction (when no task_class or input_types
    # were passed by the caller but the goal text itself clearly describes one).
    if any(token in lowered for token in (
        "spreadsheet", "xlsx", "excel workbook", ".csv", ".xlsx",
        "from a photo", "from a document", "from an image",
        "generate a markdown", "generate a report", "generate an essay",
        "produce a workbook",
    )):
        return "artifact_reproduction"
    return ""  # abstain — no deterministic signal


def required_research_categories(research_profile: str) -> List[str]:
    mapping = {
        "artifact_reproduction": [
            "target structure and fidelity expectations",
            "artifact-generation implementation approach",
            "artifact extraction or inspection constraints",
        ],
        "ml_training_pipeline": [
            "environment constraints",
            "architecture candidates",
            "dataset and data-loading approach",
            "training loop and output artifacts",
            "likely failure modes",
        ],
        "cli_tool": [
            "interface and command ergonomics",
            "state or data persistence approach",
            "verification and export behavior",
        ],
        "web_app": [
            "runtime shape and delivery surface",
            "UI behavior and state handling",
            "validation or smoke-check expectations",
        ],
        "research_delivery": [
            "best evidence sources",
            "conflicting claims or uncertainty",
            "final deliverable shape",
        ],
    }
    return list(mapping.get(research_profile, mapping["artifact_reproduction"]))


def design_profiled_research_questions(
    goal: str,
    *,
    research_profile: str,
) -> List[Dict[str, str]]:
    topic = str(goal or "").strip() or "this project"
    if research_profile == "ml_training_pipeline":
        return [
            {
                "category": "environment constraints + architecture candidates",
                "question": (
                    f"What small-scale architectures and environment constraints are practical for {topic}, "
                    "especially under Kaggle-style free GPU limits?"
                ),
            },
            {
                "category": "dataset and data-loading approach",
                "question": (
                    f"What dataset organization, preprocessing, and PyTorch or TensorFlow data-loading patterns "
                    f"are recommended for {topic} on small image datasets?"
                ),
            },
            {
                "category": "training loop + output artifacts + failure modes",
                "question": (
                    f"What lightweight training loop, checkpointing, sampling/output artifacts, and failure-mode "
                    f"mitigations are recommended for {topic}?"
                ),
            },
        ]
    if research_profile == "cli_tool":
        return [
            {
                "category": "interface and command ergonomics",
                "question": f"What command structure and interface conventions are current best practice for {topic}?",
            },
            {
                "category": "state or data persistence approach",
                "question": f"What local storage and data-model patterns are recommended for {topic}?",
            },
            {
                "category": "verification and export behavior",
                "question": f"What verification, fixture, and export patterns are standard for {topic}?",
            },
        ]
    if research_profile == "web_app":
        return [
            {
                "category": "runtime shape and delivery surface",
                "question": f"What runtime shape and file structure are current best practice for {topic}?",
            },
            {
                "category": "UI behavior and state handling",
                "question": f"What UI behavior and state-management patterns are recommended for {topic}?",
            },
            {
                "category": "validation or smoke-check expectations",
                "question": f"What smoke checks or lightweight verification patterns are standard for {topic}?",
            },
        ]
    if research_profile == "research_delivery":
        return [
            {
                "category": "best evidence sources",
                "question": f"What are the strongest current sources or evidence streams relevant to {topic}?",
            },
            {
                "category": "conflicting claims or uncertainty",
                "question": f"What important disagreements, ambiguities, or uncertainty remain around {topic}?",
            },
            {
                "category": "final deliverable shape",
                "question": f"What concrete structure would make the final deliverable about {topic} most useful?",
            },
        ]
    return [
        {
            "category": "target structure and fidelity expectations",
            "question": f"What output structure, fidelity expectations, and common constraints are typical for {topic}?",
        },
        {
            "category": "artifact-generation implementation approach",
            "question": f"What libraries or implementation approaches are standard for building {topic}?",
        },
        {
            "category": "artifact extraction or inspection constraints",
            "question": f"What extraction, inspection, or verification pitfalls are common for {topic}?",
        },
    ]


def _normalize_search_rows(rows: Any, *, k: int) -> Tuple[List[SearchHit], int]:
    raw_list = rows if isinstance(rows, list) else []
    normalized: List[SearchHit] = []
    dropped = 0
    for row in raw_list:
        if not isinstance(row, dict):
            dropped += 1
            continue
        title = str(row.get("title", "")).strip()
        url = str(row.get("url", "")).strip()
        snippet = str(row.get("snippet", row.get("content", ""))).strip()
        if not title or not url:
            dropped += 1
            continue
        raw_content = str(row.get("raw_content", "") or "").strip()[:MAX_PAGE_EXTRACT_CHARS]
        normalized.append(SearchHit(title=title, snippet=snippet, url=url, raw_content=raw_content))
        if len(normalized) >= k:
            break
    return normalized, dropped


def _has_date_hint(query: str) -> bool:
    return bool(
        _YEAR_RANGE_RE.search(query)
        or _SINCE_YEAR_RE.search(query)
        or _LAST_N_YEARS_RE.search(query)
        or _RECENT_RE.search(query)
    )


def _date_filter_for_tavily(query: str) -> Dict[str, Any]:
    """Translate date hints in the query into Tavily filter params.

    Returns one of:
      - {"days": N}             explicit year ranges or "last N years"
      - {"time_range": "year"}  fuzzy hints like "recent" / "latest"
      - {}                      no date signal detected
    """
    import datetime  # noqa: PLC0415

    now = datetime.datetime.now().year
    m = _YEAR_RANGE_RE.search(query)
    if m:
        return {"days": max(365, (now - int(m.group(1)) + 1) * 365)}
    m = _SINCE_YEAR_RE.search(query)
    if m:
        return {"days": max(365, (now - int(m.group(1)) + 1) * 365)}
    m = _LAST_N_YEARS_RE.search(query)
    if m:
        return {"days": max(365, int(m.group(1)) * 365)}
    if _RECENT_RE.search(query):
        return {"time_range": "year"}
    return {}


def _provider_search(
    query: str,
    *,
    k: int,
    timeout: float,
    research_profile: str = "",
) -> Tuple[str, List[SearchHit], str]:
    provider = search_provider_name()
    try:
        import httpx  # noqa: PLC0415

        key = os.environ.get("TAVILY_API_KEY")
        if key:
            try:
                payload: Dict[str, Any] = {
                    "api_key": key,
                    "query": query,
                    "max_results": k,
                    # A5 part 1: ask Tavily for the page body so a failed
                    # separate fetch still has real content to ground against.
                    "include_raw_content": True,
                }
                payload.update(_date_filter_for_tavily(query))
                if research_profile == "research_delivery":
                    payload["search_depth"] = "advanced"
                    payload["exclude_domains"] = list(_TAVILY_RESEARCH_DELIVERY_EXCLUDES)
                response = httpx.post(
                    "https://api.tavily.com/search",
                    json=payload,
                    timeout=timeout,
                )
                response.raise_for_status()
                hits, dropped = _normalize_search_rows(response.json().get("results", []), k=k)
                warning = f"dropped {dropped} malformed result(s)" if dropped else ""
                return provider, hits, warning
            except Exception:
                provider = "duckduckgo_lite"
        response = httpx.post(
            "https://lite.duckduckgo.com/lite/",
            data={"q": query},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=timeout,
            follow_redirects=True,
        )
        response.raise_for_status()
        text = response.text
        snippets = re.findall(r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>", text, re.S)
        raw_rows: List[Dict[str, str]] = []
        seen: set[str] = set()
        for match in re.finditer(r'<a\b[^>]*?href="(https?://[^"]+)"[^>]*?>(.*?)</a>', text, re.S):
            url = html.unescape(match.group(1))
            if "duckduckgo.com" in url or "/y.js" in url or url in seen:
                continue
            title = html.unescape(re.sub(r"<[^>]+>", "", match.group(2))).strip()
            if not title:
                continue
            seen.add(url)
            idx = len(raw_rows)
            snippet = html.unescape(re.sub(r"<[^>]+>", "", snippets[idx])).strip() if idx < len(snippets) else ""
            raw_rows.append({"title": title, "snippet": snippet, "url": url})
            if len(raw_rows) >= k:
                break
        hits, dropped = _normalize_search_rows(raw_rows, k=k)
        warning_parts: List[str] = []
        if dropped:
            warning_parts.append(f"dropped {dropped} malformed result(s)")
        if _has_date_hint(query):
            warning_parts.append("date filter requested but unsupported by duckduckgo_lite")
        warning = "; ".join(warning_parts)
        return provider, hits, warning
    except Exception as exc:  # noqa: BLE001
        return provider, [], f"{type(exc).__name__}: {exc}"


def _clean_extract(text: str) -> str:
    text = _SCRIPT_RE.sub(" ", text)
    text = _STYLE_RE.sub(" ", text)
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = _SPACE_RE.sub(" ", text).strip()
    return text[:MAX_PAGE_EXTRACT_CHARS]


def _fetch_page(url: str, *, timeout: float) -> FetchedPage:
    try:
        import httpx  # noqa: PLC0415

        response = httpx.get(
            url,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=timeout,
            follow_redirects=True,
        )
        response.raise_for_status()
        content_type = str(response.headers.get("content-type", "") or "").lower()
        if "text/html" in content_type or not content_type:
            extract = _clean_extract(response.text)
            if not extract:
                return FetchedPage(url=url, extract="", content_type=content_type or "text/html", error="empty_extract")
            return FetchedPage(url=url, extract=extract, content_type=content_type or "text/html")
        if "text/plain" in content_type or "application/json" in content_type or "application/xml" in content_type:
            extract = _SPACE_RE.sub(" ", response.text).strip()[:MAX_PAGE_EXTRACT_CHARS]
            if not extract:
                return FetchedPage(url=url, extract="", content_type=content_type, error="empty_extract")
            return FetchedPage(url=url, extract=extract, content_type=content_type)
        return FetchedPage(url=url, extract="", content_type=content_type, error=f"unsupported_content_type:{content_type}")
    except Exception as exc:  # noqa: BLE001
        return FetchedPage(url=url, extract="", content_type="", error=f"{type(exc).__name__}: {exc}")


def grounded_search(
    query: str,
    *,
    search_fn: Callable[[str], Any] | None = None,
    k: int = MAX_SEARCH_RESULTS,
    fetch_k: int = MAX_FETCHED_PAGES,
    timeout: float = 12.0,
    research_profile: str = "",
) -> Dict[str, Any]:
    if search_fn is None:
        provider, hits, warning = _provider_search(
            query, k=k, timeout=timeout, research_profile=research_profile
        )
    else:
        provider = "custom"
        warning = ""
        try:
            raw = search_fn(query)
        except Exception as exc:  # noqa: BLE001
            return ResearchFinding(
                query=query,
                provider=provider,
                urls=[],
                fetched_urls=[],
                fetch_failures=[f"search_error:{type(exc).__name__}: {exc}"],
                evidence_level="snippet_only",
                sufficiency="failed",
                hits=[],
                extracts=[],
            ).as_dict() | {
                "status": "search_error",
                "warning": f"{type(exc).__name__}: {exc}",
                "raw_count": 0,
                "dropped_count": 0,
            }
        if isinstance(raw, dict) and "results" in raw:
            provider = str(raw.get("provider", provider) or provider)
            warning = str(raw.get("warning", "") or "")
            hits, dropped = _normalize_search_rows(raw.get("results", []), k=k)
            status = str(raw.get("status", "ok") or "ok")
        else:
            hits, dropped = _normalize_search_rows(raw, k=k)
            status = "ok" if hits else ("invalid_results" if dropped else "empty")
        finding = _build_grounded_finding(
            query,
            provider=provider,
            hits=hits,
            warning=warning,
            dropped=dropped,
            status=status,
            fetch_k=0,
            timeout=timeout,
        )
        return finding

    status = "ok" if hits else ("search_error" if warning else "empty")
    return _build_grounded_finding(
        query,
        provider=provider,
        hits=hits,
        warning=warning,
        dropped=0,
        status=status,
        fetch_k=fetch_k,
        timeout=timeout,
    )


def _build_grounded_finding(
    query: str,
    *,
    provider: str,
    hits: List[SearchHit],
    warning: str,
    dropped: int,
    status: str,
    fetch_k: int,
    timeout: float,
) -> Dict[str, Any]:
    urls: List[str] = []
    seen: set[str] = set()
    for hit in hits:
        if hit.url in seen:
            continue
        seen.add(hit.url)
        urls.append(hit.url)
    fetched: List[FetchedPage] = []
    fetch_failures: List[str] = []
    fetched_urls: set[str] = set()
    for url in urls[:fetch_k]:
        page = _fetch_page(url, timeout=timeout)
        if page.error:
            fetch_failures.append(f"{url}: {page.error}")
        else:
            fetched.append(page)
            fetched_urls.add(url)
    # A5 part 1: for any hit whose separate fetch did not yield an extract,
    # fall back to Tavily-provided raw_content (bounded). This keeps the
    # token-grounding gate on real page text instead of snippet_only when the
    # standalone fetch is blocked.
    raw_fallbacks: List[Dict[str, str]] = []
    for hit in hits:
        if hit.url in fetched_urls:
            continue
        raw = str(getattr(hit, "raw_content", "") or "").strip()
        if raw:
            raw_fallbacks.append({
                "url": hit.url,
                "extract": raw[:MAX_PAGE_EXTRACT_CHARS],
                "content_type": "text/raw_content",
                "source": "tavily_raw_content",
            })
            fetched_urls.add(hit.url)
    has_extract = bool(fetched) or bool(raw_fallbacks)
    evidence_level = "fetched_extract" if has_extract else "snippet_only"
    if status == "search_error" or (not hits and not has_extract):
        sufficiency = "failed"
    elif len(hits) < 2 and not has_extract:
        sufficiency = "thin"
    elif has_extract or len(hits) >= 2:
        sufficiency = "sufficient"
    else:
        sufficiency = "thin"
    finding = ResearchFinding(
        query=query,
        provider=provider,
        urls=urls,
        fetched_urls=[page.url for page in fetched],
        fetch_failures=fetch_failures,
        evidence_level=evidence_level,
        sufficiency=sufficiency,
        hits=[asdict(hit) for hit in hits],
        extracts=(
            [{"url": page.url, "extract": page.extract, "content_type": page.content_type} for page in fetched]
            + raw_fallbacks
        ),
    ).as_dict()
    source_quality = {url: _source_quality(url) for url in urls}
    quality_counts = _quality_counts(urls)
    finding.update(
        {
            "status": status if hits else ("search_error" if "error" in warning.lower() else status),
            "warning": warning,
            "raw_count": len(hits),
            "dropped_count": dropped,
            "results": [asdict(hit) for hit in hits],
            "source_quality": source_quality,
            "source_quality_counts": quality_counts,
        }
    )
    return finding


def domain_hint(url: str) -> str:
    try:
        netloc = urlparse(url).netloc.lower()
    except Exception:  # noqa: BLE001
        return ""
    return netloc.replace("www.", "")
