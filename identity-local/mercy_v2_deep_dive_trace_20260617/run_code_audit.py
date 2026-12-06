#!/usr/bin/env python3
"""Run the deterministic canonical-path code audit."""

from __future__ import annotations

import json

from audit_tools import canonical_path_inventory, placeholder_scan, wiring_audit


def main() -> int:
    inventory = canonical_path_inventory()
    placeholders = placeholder_scan()
    wiring = wiring_audit()
    report = {
        "inventory": inventory,
        "placeholders": placeholders,
        "wiring": wiring,
        "passed": all(item["exists"] for item in inventory if item["canonical"])
        and not placeholders
        and wiring["passed"],
    }
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
