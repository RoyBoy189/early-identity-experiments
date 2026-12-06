#!/usr/bin/env python3
"""Legacy entrypoint kept for convenience.

The canonical saved bridge dogfood pass now lives in `run_bridge_dogfood.py`.
This wrapper preserves the historical filename while routing to the current
spine-backed bridge harness.
"""

from __future__ import annotations

from run_bridge_dogfood import main


if __name__ == "__main__":
    raise SystemExit(main())
