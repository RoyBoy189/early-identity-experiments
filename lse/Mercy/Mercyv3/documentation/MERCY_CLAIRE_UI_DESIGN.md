# Mercy + Claire UI Design

This document captures the UI direction for two surfaces:
- Desktop (debug-heavy)
- PWA (visual-novel style)

The goal is to keep the desktop view inspectable for development while the PWA
feels friendly and immersive for daily use.

## Desktop UI (Debug-Heavy)

Purpose: maximum observability for developers.

Layout:
- Left rail: Claire avatar, state label, mode toggle.
- Center: chat timeline + input.
- Right drawer: debug tools.

Debug drawer tabs:
- Signals: CR/CS/NOV/DIS/IMP/OD, with sparklines.
- Beliefs: top beliefs used + confidence + conflicts.
- Memory: retrieved items + access counts.
- Residue: candidate list + verification results.

Controls:
- Mode toggle: Casual / Pro / Dev.
- Creative level slider.
- Strict grounding toggle.

## PWA UI (Visual-Novel Style)

Purpose: engaging, clean, app-like experience.

Layout:
- Left: large avatar panel (Claire state-driven).
- Right: chat panel with stacked bubbles.
- Top-right: belief menu button + residue badge (counterfactual).

Chat controls:
- Load File
- Clear Context
- Clear History

Belief menu (top-right):
- Opens overlay with memory topology graph.
- Nodes sized by access_count, color by verification status.
- Tooltip shows content, confidence, last_accessed.
- List view fallback for small screens.

Test mode overlay:
- When Mercy runs tests, fade out avatar panel.
- Replace left area with a terminal-style log pane.
- Restore avatar when tests complete.

## Avatar State Mapping (PWA + Desktop)

- Energetic: high novelty / creative mode.
- Thinking: needs_check or deliberation.
- Concerned: conflict detected / uncertainty.
- Calm: verified / stable.

## Visual Style

- Palette: soft blues + white, minimal high-saturation accents.
- Verified badge: blue.
- Hypothesis badge: amber.
- Creative badge: green.
- Subtle glass panels; no heavy dark mode bias.

## PWA Features

- Installable home-screen experience.
- Session list + export.
- Offline shell with last session visible.

## MVP Phasing

Phase 1:
- PWA layout, avatar states, chat controls.
- Simple belief list (no topology graph).

Phase 2:
- Belief topology overlay.
- Test-mode terminal overlay.

Phase 3:
- Debug residue viewer in desktop version.

Note:
- Use the label "Residue" in the UI to avoid confusion with eligibility traces.
