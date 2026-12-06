"""
Claire v4.1 Step Tracer - Records execution steps for testing and debugging.
"""

from typing import Optional


class StepTracer:
    """
    Records steps executed during pipeline processing.
    
    Used to verify pipeline order matches spec (Section 11).
    """
    
    # Canonical step names matching spec Section 11
    STEP_UPDATE_CP_USER = "update_cp_user"
    STEP_COMPUTE_CR_LOGPROB = "compute_cr_logprob"
    STEP_COMPUTE_NOV = "compute_nov"
    STEP_CHECK_CS_TRIGGER = "check_cs_trigger"
    STEP_COMPUTE_CS = "compute_cs"
    STEP_COMPUTE_GAP_LOG = "compute_gap_log"
    STEP_COMPUTE_SDS = "compute_sds"
    STEP_UPDATE_CP_SELF = "update_cp_self"
    STEP_WRITE_SCARS = "write_scars"
    STEP_RETRIEVE_SCARS = "retrieve_scars"
    STEP_INTROSPECTION = "introspection"
    STEP_SET_MODIFIERS = "set_modifiers"
    
    # Expected order from spec Section 11
    EXPECTED_ORDER = [
        STEP_UPDATE_CP_USER,      # 1) Update CP_user from user message
        STEP_COMPUTE_CR_LOGPROB,  # 3) Compute CR_logprob
        STEP_COMPUTE_NOV,         # 3) Compute NOV
        STEP_CHECK_CS_TRIGGER,    # 4) Check if should_compute_cs
        # STEP_COMPUTE_CS - conditional
        STEP_COMPUTE_GAP_LOG,     # 5) Compute gap_log
        STEP_COMPUTE_SDS,         # 6) Compute SDS
        STEP_UPDATE_CP_SELF,      # 7) Update CP_self
        STEP_WRITE_SCARS,         # 8) Write scars if gated
        STEP_RETRIEVE_SCARS,      # 9) Retrieve scars if gated
        STEP_INTROSPECTION,       # 10) Optional introspection
        STEP_SET_MODIFIERS,       # 11) Set next turn modifier + temperature
    ]
    
    def __init__(self) -> None:
        self._steps: list[str] = []
        self._enabled: bool = True
    
    def reset(self) -> None:
        """Reset the step trace."""
        self._steps = []
    
    def record(self, step: str) -> None:
        """Record a step execution."""
        if self._enabled:
            self._steps.append(step)
    
    @property
    def steps_executed(self) -> list[str]:
        """Get the list of executed steps."""
        return self._steps.copy()
    
    def enable(self) -> None:
        """Enable step recording."""
        self._enabled = True
    
    def disable(self) -> None:
        """Disable step recording."""
        self._enabled = False
    
    def verify_order(self, expected_subset: Optional[list[str]] = None) -> bool:
        """
        Verify that steps were executed in the expected order.
        
        Args:
            expected_subset: If provided, verify against this subset.
                           Otherwise, verify against EXPECTED_ORDER
                           (excluding conditional steps).
        
        Returns:
            True if order is correct, False otherwise.
        """
        if expected_subset is None:
            # Filter out conditional steps and check core order
            core_steps = [s for s in self._steps if s != self.STEP_COMPUTE_CS]
            # Remove conditional STEP_COMPUTE_CS from expected
            expected = [s for s in self.EXPECTED_ORDER if s != self.STEP_COMPUTE_CS]
        else:
            core_steps = self._steps
            expected = expected_subset
        
        # Check that core steps appear in order
        expected_idx = 0
        for step in core_steps:
            if expected_idx < len(expected) and step == expected[expected_idx]:
                expected_idx += 1
        
        return expected_idx == len(expected)
