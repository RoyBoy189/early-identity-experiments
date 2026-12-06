"""
Deprecated: use residue_metrics instead.

This module remains as a compatibility shim for older imports.
"""

from residue_metrics import (  # noqa: F401
    ResidueAccumulator,
    ResidueConfig,
    ResidueResult,
    TraceAccumulator,
    TraceConfig,
    TraceResult,
    compute_candidate_utility,
    compute_residue,
    compute_trace,
)
