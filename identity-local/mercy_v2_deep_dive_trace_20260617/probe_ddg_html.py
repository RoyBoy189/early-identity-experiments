"""Probe what DuckDuckGo Lite's current HTML actually looks like.

The snippet extractor in mercy_research_grounding._provider_search assumes:
  - snippets live in <td class="result-snippet">...</td>
  - anchors precede snippet TDs in document order

If DDG changed their markup, the snippet extraction silently returns "" for
every hit (which is exactly what we saw in the biochem demo).

This script makes a single live request and reports what classes / structures
are present so we can verify (or fix) the regex.
"""

from __future__ import annotations

import re
import sys

import httpx


def main() -> int:
    response = httpx.post(
        "https://lite.duckduckgo.com/lite/",
        data={"q": "beta-2 adrenergic receptor cryo-EM"},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=15.0,
        follow_redirects=True,
    )
    response.raise_for_status()
    html = response.text
    print(f"HTTP status: {response.status_code}")
    print(f"Total HTML length: {len(html)} chars")
    print()

    # 1) Does the OLD class still match?
    old_snippets = re.findall(r'class="result-snippet"[^>]*>(.*?)</td>', html, re.S)
    print(f"OLD regex (class=\"result-snippet\"): {len(old_snippets)} matches")

    # 2) What classes are actually used? Look at all unique class= attributes
    classes = set(re.findall(r'class="([^"]+)"', html))
    print(f"\nAll unique class= values in the response ({len(classes)} total):")
    for c in sorted(classes):
        print(f"  {c}")

    # 3) Look at the structural skeleton near the first result anchor
    print("\n--- Sample raw HTML around first external link ---")
    m = re.search(r'<a\s[^>]*?href="(https?://(?!duckduckgo\.com)[^"]+)"', html)
    if m:
        start = max(0, m.start() - 100)
        end = min(len(html), m.end() + 600)
        snippet = html[start:end]
        print(snippet)
    else:
        print("(no external anchor found)")

    # 4) Test: anchors and snippet candidates by row
    print("\n--- Counts of common structural patterns ---")
    print(f"  <tr> count: {len(re.findall(r'<tr\\b', html))}")
    print(f"  <td> count: {len(re.findall(r'<td\\b', html))}")
    print(f"  external https:// links: {len(re.findall(r'href=\"https?://(?!duckduckgo)[^\"]+\"', html))}")
    print(f"  bang-redirected links (/l/?kh=...): {len(re.findall(r'/l/.kh=', html))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
