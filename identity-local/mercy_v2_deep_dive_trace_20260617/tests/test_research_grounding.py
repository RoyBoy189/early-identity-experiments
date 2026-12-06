import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import mercy_research_grounding as mrg  # noqa: E402


def test_research_grounding_profile_classifier():
    # Explicit positive signals still classify correctly.
    assert mrg.classify_research_profile(
        "Build software that creates a spreadsheet from a photo."
    ) == "artifact_reproduction"
    assert mrg.classify_research_profile(
        "Build a Kaggle-ready prototype project that trains a small pixel-art sprite generator on Kaggle free GPU."
    ) == "ml_training_pipeline"
    assert mrg.classify_research_profile(
        "Build a single-file calculator web app named calculator_app.html."
    ) == "web_app"


def test_research_grounding_profile_classifier_abstains_on_ambiguous():
    """No deterministic signal -> empty string (abstain), not silent default."""
    assert mrg.classify_research_profile("Help me with my project.") == ""
    assert mrg.classify_research_profile("Make this better.") == ""
    # 'tool' alone is too broad; it should NOT route to cli_tool by itself.
    assert mrg.classify_research_profile("Build a research tool for my lab.") == ""


def test_research_grounding_source_quality_conservative_default():
    """Unknown domains default to aggregator (rank 1), not author_page."""
    assert mrg.source_quality_for_url("https://random-unknown.tld/foo") == "aggregator"
    assert mrg.source_quality_for_url("https://arxiv.org/abs/1234.5678") == "primary_paper"
    assert mrg.source_quality_for_url("https://openai.com/docs/x") == "official_docs"


def test_research_grounding_fetch_upgrades_evidence(monkeypatch):
    monkeypatch.setattr(
        mrg,
        "_provider_search",
        lambda query, **kwargs: (
            "duckduckgo_lite",
            [mrg.SearchHit(title="A", snippet="alpha", url="https://example.com/a")],
            "",
        ),
    )
    monkeypatch.setattr(
        mrg,
        "_fetch_page",
        lambda url, timeout: mrg.FetchedPage(url=url, extract="Fetched evidence text", content_type="text/html"),
    )
    out = mrg.grounded_search("test query")
    assert out["provider"] == "duckduckgo_lite"
    assert out["evidence_level"] == "fetched_extract"
    assert out["sufficiency"] == "sufficient"
    assert out["fetched_urls"] == ["https://example.com/a"]
    assert out["fetch_failures"] == []
    assert out["source_quality"]["https://example.com/a"]


def test_research_grounding_handles_fetch_failure(monkeypatch):
    monkeypatch.setattr(
        mrg,
        "_provider_search",
        lambda query, **kwargs: (
            "duckduckgo_lite",
            [mrg.SearchHit(title="A", snippet="alpha", url="https://example.com/a")],
            "",
        ),
    )
    monkeypatch.setattr(
        mrg,
        "_fetch_page",
        lambda url, timeout: mrg.FetchedPage(url=url, extract="", content_type="", error="timeout"),
    )
    out = mrg.grounded_search("test query")
    assert out["evidence_level"] == "snippet_only"
    assert out["sufficiency"] == "thin"
    assert out["fetched_urls"] == []
    assert out["fetch_failures"] == ["https://example.com/a: timeout"]


def test_a5_raw_content_grounds_when_fetch_fails(monkeypatch):
    # A5 part 1: when the separate page fetch fails (DNS/block/timeout — common
    # per the handoffs), Tavily's raw_content carries real page text so the
    # token-grounding gate is not stuck on snippet_only.
    monkeypatch.setattr(
        mrg,
        "_provider_search",
        lambda query, **kwargs: (
            "tavily",
            [mrg.SearchHit(title="A", snippet="alpha", url="https://example.com/a",
                           raw_content="Full page body mentioning lyapunov_spectrum and Benettin.")],
            "",
        ),
    )
    monkeypatch.setattr(
        mrg, "_fetch_page",
        lambda url, timeout: mrg.FetchedPage(url=url, extract="", content_type="", error="timeout"),
    )
    out = mrg.grounded_search("test query")
    assert out["evidence_level"] == "fetched_extract"  # upgraded by raw_content
    assert any("lyapunov_spectrum" in e["extract"] for e in out["extracts"])
    assert any(e.get("source") == "tavily_raw_content" for e in out["extracts"])


def test_a5_no_raw_content_stays_snippet_only(monkeypatch):
    # Back-compat: a hit with no raw_content (e.g. duckduckgo_lite) and a failed
    # fetch stays snippet_only exactly as before.
    monkeypatch.setattr(
        mrg,
        "_provider_search",
        lambda query, **kwargs: (
            "duckduckgo_lite",
            [mrg.SearchHit(title="A", snippet="alpha", url="https://example.com/a")],
            "",
        ),
    )
    monkeypatch.setattr(
        mrg, "_fetch_page",
        lambda url, timeout: mrg.FetchedPage(url=url, extract="", content_type="", error="timeout"),
    )
    out = mrg.grounded_search("test query")
    assert out["evidence_level"] == "snippet_only"


def test_a5_normalize_captures_bounded_raw_content():
    rows = [{"title": "A", "url": "https://example.com/a", "content": "snip",
             "raw_content": "x" * (mrg.MAX_PAGE_EXTRACT_CHARS + 500)}]
    hits, dropped = mrg._normalize_search_rows(rows, k=5)
    assert dropped == 0
    assert hits[0].raw_content
    assert len(hits[0].raw_content) <= mrg.MAX_PAGE_EXTRACT_CHARS


def test_research_grounding_custom_search_skips_live_fetch():
    called = {"count": 0}

    def _should_not_fetch(url, timeout):
        called["count"] += 1
        return mrg.FetchedPage(url=url, extract="", content_type="", error="should_not_run")

    original = mrg._fetch_page
    try:
        mrg._fetch_page = _should_not_fetch
        out = mrg.grounded_search(
            "custom",
            search_fn=lambda q: [{"title": "A", "snippet": "alpha", "url": "https://example.com/a"}],
        )
    finally:
        mrg._fetch_page = original
    assert called["count"] == 0
    assert out["results"][0]["url"] == "https://example.com/a"
    assert out["fetched_urls"] == []
    assert "source_quality" in out
