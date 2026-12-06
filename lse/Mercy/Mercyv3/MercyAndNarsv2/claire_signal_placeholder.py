"""
Placeholder Claire signal generator.

Provides simple heuristics until real Claire signals are wired.
"""

from __future__ import annotations

from typing import Optional

from claire_mercy_bridge import ClaireSignals, SDSRegime


def generate_placeholder_signals(
    response_text: str,
    has_code: bool,
    override_regime: Optional[SDSRegime] = None,
) -> ClaireSignals:
    """
    Generate placeholder signals based on response characteristics.

    Longer responses reduce CR, code responses increase novelty slightly.
    """
    length = len(response_text)
    cr = max(0.3, 0.75 - (length / 6000.0))
    nov = 0.55 if has_code else 0.35

    regime = override_regime or SDSRegime.NORMAL

    return ClaireSignals(
        CR_logprob=cr,
        CS=None,
        gap_log=None,
        NOV=nov,
        CP_user=0.0,
        CP_self=0.0,
        sds_regime=regime,
        calibration_health=0.8,
    )
