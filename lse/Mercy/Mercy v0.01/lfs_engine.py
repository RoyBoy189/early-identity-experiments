#!/usr/bin/env python3
"""
Mercy AI System - LFS Engine
=============================
Link-First Search for calculating coherence to SIP.
"""

import math
import logging
from typing import Dict, List, Optional, Any, Tuple
from collections import deque
from mercy_core import Scar, LFSData, config
from scar_memory import ScarMemory

logger = logging.getLogger(__name__)

class LFSResult:
    """Result of LFS calculation."""
    
    def __init__(self, coherence: float, path_length: int, average_confidence: float, is_viable: bool):
        self.coherence = coherence
        self.path_length = path_length
        self.average_confidence = average_confidence
        self.is_viable = is_viable

class LFS_Engine:
    """Link-First Search engine for coherence calculation."""
    
    def __init__(self):
        self.scar_memory_ref: Optional[ScarMemory] = None
        self.sip_origin = config.get("SIP_ORIGIN", "SIP_ORIGIN")
        self.min_coherence = config.get("LFS_MIN_COHERENCE", 0.1)
        self.max_depth = config.get("LFS_MAX_DEPTH", 10)
        self.min_depth = config.get("LFS_MIN_DEPTH", 3)
        
        logger.info(f"LFS_Engine: Initialized with SIP={self.sip_origin}")
    
    def initialize(self, scar_memory: ScarMemory):
        """Initialize with scar memory reference."""
        try:
            self.scar_memory_ref = scar_memory
            logger.info("LFS_Engine: Initialized with scar memory reference")
            
        except Exception as e:
            logger.error(f"LFS_Engine Error in initialize: {e}")
    
    def calculate_coherence_to_sip(self, scar_id: str) -> LFSResult:
        """Calculate coherence from a scar to the SIP."""
        try:
            if not self.scar_memory_ref:
                logger.error("LFS_Engine: Scar memory not initialized")
                return LFSResult(0.0, 0, 0.0, False)
            
            # Get the target scar
            target_scar = self.scar_memory_ref.get_scar(scar_id)
            if not target_scar:
                logger.warning(f"LFS_Engine: Scar {scar_id} not found")
                return LFSResult(0.0, 0, 0.0, False)
            
            # Get SIP origin
            sip_scar = self.scar_memory_ref.get_sip_origin()
            if not sip_scar:
                logger.warning(f"LFS_Engine: SIP origin not found")
                return LFSResult(0.0, 0, 0.0, False)
            
            # If this is the SIP itself, return perfect coherence
            if scar_id == self.sip_origin:
                return LFSResult(1.0, 0, 1.0, True)
            
            # Calculate adaptive depth
            adaptive_depth = self._calculate_adaptive_depth()
            
            # Perform LFS search
            path_info = self._find_path_to_sip(scar_id, adaptive_depth)
            
            if path_info is None:
                # No path found
                return LFSResult(0.0, 0, 0.0, False)
            
            path_length, path_confidences = path_info
            
            # Calculate coherence
            coherence = self._calculate_path_coherence(path_length, path_confidences)
            
            # Determine viability
            is_viable = coherence > self.min_coherence
            
            # Calculate average confidence
            average_confidence = sum(path_confidences) / len(path_confidences) if path_confidences else 0.0
            
            result = LFSResult(coherence, path_length, average_confidence, is_viable)
            
            logger.info(f"LFS_Engine: Coherence for {scar_id} = {coherence:.3f} (viable={is_viable})")
            return result
            
        except Exception as e:
            logger.error(f"LFS_Engine Error in calculate_coherence_to_sip: {e}")
            return LFSResult(0.0, 0, 0.0, False)
    
    def _calculate_adaptive_depth(self) -> int:
        """Calculate adaptive search depth based on scar count."""
        try:
            if not self.scar_memory_ref:
                return self.max_depth
            
            scar_count = self.scar_memory_ref.get_scar_count()
            
            # Logarithmic scaling to prevent exponential growth
            adaptive_depth = max(self.min_depth, min(self.max_depth, int(math.log(scar_count + 1) + 2)))
            
            logger.info(f"LFS_Engine: Adaptive depth calculated: {adaptive_depth} (scar_count: {scar_count})")
            return adaptive_depth
            
        except Exception as e:
            logger.error(f"LFS_Engine Error in _calculate_adaptive_depth: {e}")
            return 5  # Fallback
    
    def _find_path_to_sip(self, start_scar_id: str, max_depth: int) -> Optional[Tuple[int, List[float]]]:
        """Find shortest path from scar to SIP using BFS."""
        try:
            if not self.scar_memory_ref:
                return None
            
            # BFS queue: (scar_id, path_length, path_confidences)
            queue = deque([(start_scar_id, 0, [])])
            visited = {start_scar_id}
            
            while queue:
                current_scar_id, path_length, path_confidences = queue.popleft()
                
                # Check if we've reached the SIP
                if current_scar_id == self.sip_origin:
                    return path_length, path_confidences
                
                # Check depth limit
                if path_length >= max_depth:
                    continue
                
                # Get current scar
                current_scar = self.scar_memory_ref.get_scar(current_scar_id)
                if not current_scar:
                    continue
                
                # Explore connected scars
                for linked_scar_id in current_scar.links:
                    if linked_scar_id not in visited:
                        visited.add(linked_scar_id)
                        
                        # Get linked scar
                        linked_scar = self.scar_memory_ref.get_scar(linked_scar_id)
                        if linked_scar:
                            # Add confidence to path
                            new_path_confidences = path_confidences + [linked_scar.truth_value.confidence]
                            queue.append((linked_scar_id, path_length + 1, new_path_confidences))
            
            # No path found
            return None
            
        except Exception as e:
            logger.error(f"LFS_Engine Error in _find_path_to_sip: {e}")
            return None
    
    def _calculate_path_coherence(self, path_length: int, path_confidences: List[float]) -> float:
        """Calculate coherence based on path length and confidences."""
        try:
            if path_length == 0:
                return 1.0
            
            # Calculate path coherence using 1/(1+path_length) formula
            path_coherence = 1.0 / (1.0 + path_length)
            
            # Calculate truth coherence (average confidence along path)
            if path_confidences:
                truth_coherence = sum(path_confidences) / len(path_confidences)
            else:
                truth_coherence = 0.0
            
            # Combine path and truth coherence
            coherence = (path_coherence + truth_coherence) / 2.0
            
            return coherence
            
        except Exception as e:
            logger.error(f"LFS_Engine Error in _calculate_path_coherence: {e}")
            return 0.0
    
    def update_lfs_data_for_scar(self, scar_id: str) -> bool:
        """Update LFS data for a specific scar."""
        try:
            if not self.scar_memory_ref:
                return False
            
            scar = self.scar_memory_ref.get_scar(scar_id)
            if not scar:
                return False
            
            # Calculate coherence
            result = self.calculate_coherence_to_sip(scar_id)
            
            # Update scar's LFS data
            if scar.lfs_data is None:
                from mercy_core import LFSData
                scar.lfs_data = LFSData()
            
            scar.lfs_data.is_viable = result.is_viable
            scar.lfs_data.coherence = result.coherence
            scar.lfs_data.path_length = result.path_length
            scar.lfs_data.average_confidence = result.average_confidence
            
            logger.info(f"LFS_Engine: Updated LFS data for {scar_id} - viable={result.is_viable}, coherence={result.coherence:.3f}")
            return True
            
        except Exception as e:
            logger.error(f"LFS_Engine Error in update_lfs_data_for_scar: {e}")
            return False
    
    def update_lfs_data_for_all_scars(self) -> int:
        """Update LFS data for all scars."""
        try:
            if not self.scar_memory_ref:
                return 0
            
            updated_count = 0
            all_scars = self.scar_memory_ref.get_all_scars()
            
            for scar in all_scars:
                if self.update_lfs_data_for_scar(scar.id):
                    updated_count += 1
            
            logger.info(f"LFS_Engine: Updated LFS data for {updated_count} scars")
            return updated_count
            
        except Exception as e:
            logger.error(f"LFS_Engine Error in update_lfs_data_for_all_scars: {e}")
            return 0
    
    def get_viable_scars(self) -> List[Scar]:
        """Get all viable scars (connected to SIP)."""
        try:
            if not self.scar_memory_ref:
                return []
            
            viable_scars = []
            all_scars = self.scar_memory_ref.get_all_scars()
            
            for scar in all_scars:
                if scar.lfs_data and scar.lfs_data.is_viable:
                    viable_scars.append(scar)
            
            return viable_scars
            
        except Exception as e:
            logger.error(f"LFS_Engine Error in get_viable_scars: {e}")
            return []
    
    def get_unviable_scars(self) -> List[Scar]:
        """Get all unviable scars (not connected to SIP)."""
        try:
            if not self.scar_memory_ref:
                return []
            
            unviable_scars = []
            all_scars = self.scar_memory_ref.get_all_scars()
            
            for scar in all_scars:
                if scar.lfs_data and not scar.lfs_data.is_viable:
                    unviable_scars.append(scar)
            
            return unviable_scars
            
        except Exception as e:
            logger.error(f"LFS_Engine Error in get_unviable_scars: {e}")
            return []
    
    def get_status(self) -> Dict[str, Any]:
        """Get LFS engine status."""
        if not self.scar_memory_ref:
            return {"status": "not_initialized"}
        
        viable_count = len(self.get_viable_scars())
        unviable_count = len(self.get_unviable_scars())
        total_count = self.scar_memory_ref.get_scar_count()
        
        return {
            "status": "initialized",
            "sip_origin": self.sip_origin,
            "viable_scars": viable_count,
            "unviable_scars": unviable_count,
            "total_scars": total_count,
            "viability_percentage": (viable_count / total_count * 100) if total_count > 0 else 0,
            "min_coherence": self.min_coherence,
            "max_depth": self.max_depth,
            "min_depth": self.min_depth
        } 