#!/usr/bin/env python3
"""
Mercy AI System - B(t) Evolution Engine
=======================================
Manages the growth, maintenance, and evolution of Mercy's B(t) graph.
Provides intelligent forgetting, SIP evolution, and truth value management.
"""

import logging
import time
from typing import Dict, List, Any, Optional, Tuple
from mercy_core import config, Scar, TruthValue
from scar_memory import ScarMemory
from lfs_engine import LFS_Engine

logger = logging.getLogger(__name__)

class BTEvolutionEngine:
    """Manages B(t) graph evolution and intelligent pruning."""
    
    def __init__(self):
        self.scar_memory_ref: Optional[ScarMemory] = None
        self.lfs_engine_ref: Optional[LFS_Engine] = None
        
        # Evolution parameters
        self.probation_duration_multiplier: float = 2.0
        self.deep_analysis_interval: int = 100
        self.structural_significance_threshold: float = 0.1
        
        # LFS-based pruning parameters
        self.grace_period_multiplier: float = 1.5
        self.unmoored_tracking: Dict[str, float] = {}
        self.last_evolutionary_cycle_duration: int = 100
        
        # State tracking
        self.last_deep_analysis_cycle: int = 0
        self.current_evolutionary_phase: int = 0
        self.interaction_count: int = 0
        
        logger.info("BTEvolutionEngine: Initialized")
    
    def initialize(self, scar_memory: ScarMemory, lfs_engine: LFS_Engine) -> bool:
        """Initialize the B(t) Evolution Engine."""
        try:
            logger.info("BTEvolutionEngine: Initializing B(t) Evolution Engine")
            self.scar_memory_ref = scar_memory
            self.lfs_engine_ref = lfs_engine
            self.last_deep_analysis_cycle = 0
            self.current_evolutionary_phase = 0
            self.interaction_count = 0
            logger.info("BTEvolutionEngine: Initialization complete")
            return True
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Initialization Error: {e}")
            return False
    
    def process_interaction(self) -> bool:
        """Process interaction and check if deep analysis is needed."""
        try:
            self.interaction_count += 1
            logger.debug(f"BTEvolutionEngine: Processing interaction {self.interaction_count}")
            
            # Check if deep analysis cycle is needed
            if self.interaction_count - self.last_deep_analysis_cycle >= self.deep_analysis_interval:
                logger.info("BTEvolutionEngine: Triggering deep analysis cycle")
                return self._execute_deep_analysis_cycle()
            
            return True
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in process_interaction: {e}")
            return False
    
    def _execute_deep_analysis_cycle(self) -> bool:
        """Execute comprehensive graph analysis and evolution."""
        try:
            logger.info("BTEvolutionEngine: Starting deep analysis cycle")
            
            # 1. Update LFS data for all scars
            logger.info("BTEvolutionEngine: Updating LFS data")
            self._update_lfs_data_for_all_scars()
            
            # 2. Execute intelligent pruning
            logger.info("BTEvolutionEngine: Executing intelligent pruning")
            pruned_count = self._execute_intelligent_pruning()
            
            # 3. Check for structural civil war (SIP evolution)
            logger.info("BTEvolutionEngine: Checking for structural civil war")
            sip_evolved = self._check_structural_civil_war()
            
            # 4. Validate graph integrity
            logger.info("BTEvolutionEngine: Validating graph integrity")
            integrity_status = self._validate_graph_integrity()
            
            # 5. Update evolutionary phase and cycle duration
            self._update_evolutionary_metrics(pruned_count, sip_evolved, integrity_status)
            
            # 6. Update cycle tracking
            self.last_deep_analysis_cycle = self.interaction_count
            self.last_evolutionary_cycle_duration = self.interaction_count - self.last_deep_analysis_cycle
            
            logger.info(f"BTEvolutionEngine: Deep analysis cycle complete - Pruned: {pruned_count}, SIP Evolved: {sip_evolved}")
            return True
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in _execute_deep_analysis_cycle: {e}")
            return False
    
    def _update_lfs_data_for_all_scars(self) -> None:
        """Update LFS data for all scars in memory."""
        try:
            all_scars = self.scar_memory_ref.get_all_scars()
            
            for scar in all_scars:
                # Calculate LFS coherence for this scar
                coherence = self.lfs_engine_ref.calculate_coherence_to_sip(scar.id)
                
                # Update scar with LFS data
                scar.lfs_coherence = coherence
                scar.lfs_last_updated = time.time()
                
            logger.debug(f"BTEvolutionEngine: Updated LFS data for {len(all_scars)} scars")
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in _update_lfs_data_for_all_scars: {e}")
    
    def _execute_intelligent_pruning(self) -> int:
        """Execute intelligent pruning based on LFS coherence and significance."""
        try:
            all_scars = self.scar_memory_ref.get_all_scars()
            pruned_count = 0
            
            for scar_id, scar in all_scars.items():
                # Skip SIP origin scar
                if scar_id == self.scar_memory_ref.sip_origin:
                    continue
                
                # Check if scar should be pruned
                if self._should_prune_scar(scar):
                    if self.scar_memory_ref.remove_scar(scar_id):
                        pruned_count += 1
                        logger.debug(f"BTEvolutionEngine: Pruned scar {scar_id}")
            
            logger.info(f"BTEvolutionEngine: Intelligent pruning complete - {pruned_count} scars pruned")
            return pruned_count
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in _execute_intelligent_pruning: {e}")
            return 0
    
    def _should_prune_scar(self, scar) -> bool:
        """Determine if a scar should be pruned based on multiple criteria."""
        try:
            # Get LFS coherence
            lfs_coherence = getattr(scar, 'lfs_coherence', 0.0)
            
            # Get scar age
            scar_age = time.time() - getattr(scar, 'timestamp', time.time())
            age_hours = scar_age / 3600
            
            # Get access frequency
            access_count = getattr(scar, 'access_count', 0)
            last_accessed = getattr(scar, 'last_accessed', time.time())
            access_age = time.time() - last_accessed
            access_age_hours = access_age / 3600
            
            # Pruning criteria
            low_coherence = lfs_coherence < self.structural_significance_threshold
            old_and_unused = age_hours > 24 and access_age_hours > 12 and access_count < 3
            very_low_confidence = getattr(scar, 'confidence', 0.5) < 0.2
            
            # Check if scar is unmoored (no connections)
            connections = getattr(scar, 'links', [])
            unmoored = len(connections) == 0 and age_hours > 6
            
            should_prune = (low_coherence and old_and_unused) or very_low_confidence or unmoored
            
            return should_prune
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in _should_prune_scar: {e}")
            return False
    
    def _check_structural_civil_war(self) -> bool:
        """Check for structural civil war that might trigger SIP evolution."""
        try:
            all_scars = self.scar_memory_ref.get_all_scars()
            
            # Analyze structural conflicts
            high_confidence_scars = [s for s in all_scars if getattr(s, 'confidence', 0) > 0.8]
            low_coherence_scars = [s for s in all_scars if getattr(s, 'lfs_coherence', 1.0) < 0.3]
            
            # Check for significant structural conflict
            conflict_ratio = len(low_coherence_scars) / max(len(all_scars), 1)
            high_confidence_ratio = len(high_confidence_scars) / max(len(all_scars), 1)
            
            # Structural civil war conditions
            structural_conflict = conflict_ratio > 0.4 and high_confidence_ratio > 0.3
            sip_evolution_needed = structural_conflict and len(all_scars) > 50
            
            if sip_evolution_needed:
                logger.info("BTEvolutionEngine: Structural civil war detected - SIP evolution may be needed")
                return self._evolve_sip()
            
            return False
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in _check_structural_civil_war: {e}")
            return False
    
    def _evolve_sip(self) -> bool:
        """Evolve the SIP based on structural analysis."""
        try:
            logger.info("BTEvolutionEngine: Evolving SIP based on structural analysis")
            
            # Get current SIP
            current_sip = self.scar_memory_ref.get_sip_origin()
            if not current_sip:
                logger.warning("BTEvolutionEngine: No current SIP found for evolution")
                return False
            
            # Analyze structural patterns
            all_scars = self.scar_memory_ref.get_all_scars()
            high_coherence_scars = [s for s in all_scars if getattr(s, 'lfs_coherence', 0) > 0.7]
            
            if len(high_coherence_scars) > 0:
                # Find the most coherent scar as new SIP candidate
                best_scar = max(high_coherence_scars, key=lambda s: getattr(s, 'lfs_coherence', 0))
                
                # Create new SIP based on best coherent scar
                new_sip_content = f"Evolved identity based on: {best_scar.content[:100]}..."
                
                # Update SIP
                current_sip.content = new_sip_content
                current_sip.confidence = getattr(best_scar, 'confidence', 0.8)
                current_sip.lfs_coherence = 1.0  # SIP always has maximum coherence
                
                logger.info("BTEvolutionEngine: SIP evolved successfully")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in _evolve_sip: {e}")
            return False
    
    def _validate_graph_integrity(self) -> Dict[str, Any]:
        """Validate the integrity of the B(t) graph."""
        try:
            all_scars = self.scar_memory_ref.get_all_scars()
            
            # Check for orphaned scars (no connections)
            orphaned_count = 0
            for scar in all_scars:
                connections = getattr(scar, 'links', [])
                if len(connections) == 0 and scar.id != self.scar_memory_ref.sip_origin:
                    orphaned_count += 1
            
            # Check for circular references
            circular_count = self._count_circular_references()
            
            # Check for disconnected components
            component_count = self._count_disconnected_components()
            
            integrity_status = {
                'total_scars': len(all_scars),
                'orphaned_scars': orphaned_count,
                'circular_references': circular_count,
                'disconnected_components': component_count,
                'sip_exists': self.scar_memory_ref.sip_origin in [s.id for s in all_scars],
                'integrity_score': self._calculate_integrity_score(orphaned_count, circular_count, component_count)
            }
            
            logger.info(f"BTEvolutionEngine: Graph integrity validated - Score: {integrity_status['integrity_score']:.3f}")
            return integrity_status
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in _validate_graph_integrity: {e}")
            return {'error': str(e)}
    
    def _count_circular_references(self) -> int:
        """Count circular references in the graph."""
        # Simplified implementation - could be enhanced with proper graph traversal
        return 0
    
    def _count_disconnected_components(self) -> int:
        """Count disconnected components in the graph."""
        # Simplified implementation - could be enhanced with proper graph traversal
        return 1  # Assume single component for now
    
    def _calculate_integrity_score(self, orphaned_count: int, circular_count: int, component_count: int) -> float:
        """Calculate graph integrity score."""
        try:
            all_scars = self.scar_memory_ref.get_all_scars()
            total_scars = len(all_scars)
            
            if total_scars == 0:
                return 1.0
            
            # Penalize orphaned scars
            orphaned_penalty = orphaned_count / total_scars
            
            # Penalize circular references
            circular_penalty = circular_count / max(total_scars, 1)
            
            # Penalize disconnected components
            component_penalty = (component_count - 1) / max(total_scars, 1)
            
            # Calculate integrity score
            integrity_score = 1.0 - (orphaned_penalty + circular_penalty + component_penalty)
            return max(0.0, min(1.0, integrity_score))
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in _calculate_integrity_score: {e}")
            return 0.5
    
    def _update_evolutionary_metrics(self, pruned_count: int, sip_evolved: bool, integrity_status: Dict[str, Any]) -> None:
        """Update evolutionary metrics and phase."""
        try:
            # Update evolutionary phase based on interaction count
            if self.interaction_count < 100:
                self.current_evolutionary_phase = 1
            elif self.interaction_count < 500:
                self.current_evolutionary_phase = 2
            else:
                self.current_evolutionary_phase = 3
            
            # Log evolutionary metrics
            logger.info(f"BTEvolutionEngine: Evolutionary Phase {self.current_evolutionary_phase}")
            logger.info(f"BTEvolutionEngine: Metrics - Pruned: {pruned_count}, SIP Evolved: {sip_evolved}")
            logger.info(f"BTEvolutionEngine: Integrity Score: {integrity_status.get('integrity_score', 0):.3f}")
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in _update_evolutionary_metrics: {e}")
    
    def get_evolution_status(self) -> Dict[str, Any]:
        """Get current evolution status."""
        try:
            return {
                'interaction_count': self.interaction_count,
                'current_phase': self.current_evolutionary_phase,
                'last_deep_analysis': self.last_deep_analysis_cycle,
                'deep_analysis_interval': self.deep_analysis_interval,
                'unmoored_scars': len(self.unmoored_tracking),
                'evolutionary_cycle_duration': self.last_evolutionary_cycle_duration
            }
            
        except Exception as e:
            logger.error(f"BTEvolutionEngine Error in get_evolution_status: {e}")
            return {'error': str(e)} 