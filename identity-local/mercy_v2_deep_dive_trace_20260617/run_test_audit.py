#!/usr/bin/env python3
"""Run the deterministic test traceability audit."""

from __future__ import annotations

import json

from audit_tools import traceability_report


def main() -> int:
    report = traceability_report()
    print(json.dumps(report, indent=2))
    return 0 if not report["missing_behaviors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
