"""
Wrapper module for the Claire-Mercy integration bridge.

Loads the existing bridge implementation from
MercyAndNarsv2/newcode/newbridgeforclaire without duplicating the file.
"""

from __future__ import annotations

from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from typing import TYPE_CHECKING


_BRIDGE_PATH = Path(__file__).parent / "newcode" / "newbridgeforclaire"

_loader = SourceFileLoader("claire_mercy_bridge_impl", str(_BRIDGE_PATH))
_spec = spec_from_loader("claire_mercy_bridge_impl", _loader)
if _spec is None:
    raise ImportError(f"Unable to load bridge implementation at {_BRIDGE_PATH}")

_module = module_from_spec(_spec)
_loader.exec_module(_module)

# Re-export public API for easier imports.
SDSRegime = _module.SDSRegime
ClaireSignals = _module.ClaireSignals
IntegrationConfig = _module.IntegrationConfig
IntegratedDecision = _module.IntegratedDecision
ClaireMercyBridge = _module.ClaireMercyBridge
create_integrated_system = _module.create_integrated_system
create_claire_signals_from_dict = _module.create_claire_signals_from_dict

__all__ = [
    "SDSRegime",
    "ClaireSignals",
    "IntegrationConfig",
    "IntegratedDecision",
    "ClaireMercyBridge",
    "create_integrated_system",
    "create_claire_signals_from_dict",
]

if TYPE_CHECKING:
    from typing import Any

    def _typecheck_bridge() -> Any:
        return _module
