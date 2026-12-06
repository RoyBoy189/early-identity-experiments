# Stop 5: User Coupling / Organism Assistant

## Original Thesis

The organism-assistant line asks whether identity depends only on stable internal structure, or also on the user-system coupling loop: phase signals, visible companion behavior, role pressure, mutation memory, and interaction history.

## Actual Mechanism

Primary roots:

- `E:\LSE\organism-assistant`
- `E:\LSE\.organism_assistant`

Observed source surfaces:

- `E:\LSE\organism-assistant\README.md`
- `E:\LSE\organism-assistant\books\alexia_history\SPEC_AND_RUNTIME_MAP.md`
- `E:\LSE\organism-assistant\python\src\runtime.py`
- `E:\LSE\organism-assistant\python\src\schemas.py`
- `E:\LSE\organism-assistant\python\src\signal_emitter.py`
- `E:\LSE\organism-assistant\python\src\scoped_packets.py`
- `E:\LSE\organism-assistant\python\src\preference_memory.py`
- `E:\LSE\organism-assistant\python\src\identity_fork`
- `E:\LSE\organism-assistant\bridge`
- `E:\LSE\organism-assistant\companion-app`
- `E:\LSE\organism-assistant\extension`

The README describes a local-first VS Code assistant with Python backend, Node bridge, OpenRouter model fallback, signal interpolation, and VS Code/companion surfaces. The Alexia history map says the current line pivoted from extension-centered UI toward a companion app plus VS Code execution host.

The `identity_fork` folder vendors selected Mari mechanisms: parent memory, thin hybrid runtime, wrapper spec, and wrapper compiler.

## Evidence Found

Evidence label: `architectural` in this pass.

Code-backed pieces:

- A real runtime/bridge/extension/companion-app stack exists.
- The branch contains memory, scoped packets, signal emitter, and identity-fork code.
- The history map separates launch docs from current runtime truth.

Not deeply verified yet:

- Whether user coupling metrics are currently measured.
- Whether `CP_user` versus `CP_self` style separation is implemented in this line or only inherited conceptually.
- Whether mutation memory or phase-signal pressure has validated behavior in this product branch.

## Failures And Overclaims

- UI/product embodiment can make identity feel real before measurement proves it.
- A visible companion surface is not itself evidence of identity.
- The `.organism_assistant` root exists but this pass only confirmed it as a directory with `memory`; it needs a second focused pass.

## Identity Contribution

This stop adds the user-coupling half of the identity question:

- identity may be partly internal structure;
- but interaction pressure, memory scope, and visible role continuity may also shape the system;
- product embodiment can expose failures that backend-only probes miss.

## Concepts That Survived Forward

- Local-first companion plus trusted execution host.
- Scoped packets.
- Preference and memory surfaces.
- Parent-memory/wrapper ideas ported from Mari.
- Suggest-then-confirm product control.

## Next Verification Pass

Inspect `python/src`, `companion-app`, bridge protocol, runtime logs, and `.organism_assistant\memory` to determine what is validated coupling behavior versus product shell.
