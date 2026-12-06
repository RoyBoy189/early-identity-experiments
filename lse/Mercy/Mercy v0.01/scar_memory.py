#!/usr/bin/env python3
"""
Mercy AI System - Scar Memory
==============================
Manages the B(t) graph and scar storage/retrieval.
"""

import json
import logging
from typing import Dict, List, Optional, Any, Set
from datetime import datetime
from mercy_core import Scar, TruthValue, config

logger = logging.getLogger(__name__)

class ScarMemory:
    """Manages the B(t) graph and scar storage."""
    
    def __init__(self):
        self.scars: Dict[str, Scar] = {}
        self.sip_origin = config.get("SIP_ORIGIN", "SIP_ORIGIN")
        self.max_scar_count = config.get("MAX_SCAR_COUNT", 10000)
        
        logger.info(f"ScarMemory: Initialized with max_scar_count={self.max_scar_count}")
    
    def add_scar(self, scar: Scar) -> bool:
        """Add a scar to memory."""
        try:
            if len(self.scars) >= self.max_scar_count:
                logger.warning(f"ScarMemory: Memory full, cannot add scar {scar.id}")
                return False
            
            if scar.id in self.scars:
                logger.warning(f"ScarMemory: Scar {scar.id} already exists, updating")
            
            self.scars[scar.id] = scar
            logger.info(f"ScarMemory: Added scar {scar.id} - {scar.content[:50]}...")
            return True
            
        except Exception as e:
            logger.error(f"ScarMemory Error in add_scar: {e}")
            return False
    
    def get_scar(self, scar_id: str) -> Optional[Scar]:
        """Get a scar by ID."""
        try:
            scar = self.scars.get(scar_id)
            if scar:
                scar.last_accessed = datetime.now()
            return scar
            
        except Exception as e:
            logger.error(f"ScarMemory Error in get_scar: {e}")
            return None
    
    def remove_scar(self, scar_id: str) -> bool:
        """Remove a scar from memory."""
        try:
            if scar_id in self.scars:
                del self.scars[scar_id]
                logger.info(f"ScarMemory: Removed scar {scar_id}")
                return True
            else:
                logger.warning(f"ScarMemory: Scar {scar_id} not found for removal")
                return False
                
        except Exception as e:
            logger.error(f"ScarMemory Error in remove_scar: {e}")
            return False
    
    def get_all_scars(self) -> List[Scar]:
        """Get all scars in memory."""
        return list(self.scars.values())
    
    def get_scar_count(self) -> int:
        """Get total number of scars."""
        return len(self.scars)
    
    def get_scars_by_type(self, scar_type: str) -> List[Scar]:
        """Get scars by type."""
        return [scar for scar in self.scars.values() if scar.scar_type == scar_type]
    
    def get_scars_by_tag(self, tag: str) -> List[Scar]:
        """Get scars by tag."""
        return [scar for scar in self.scars.values() if tag in scar.tags]
    
    def get_connected_scars(self, scar_id: str) -> List[Scar]:
        """Get scars connected to a given scar."""
        try:
            scar = self.get_scar(scar_id)
            if not scar:
                return []
            
            connected_scars = []
            for linked_id in scar.links:
                linked_scar = self.get_scar(linked_id)
                if linked_scar:
                    connected_scars.append(linked_scar)
            
            return connected_scars
            
        except Exception as e:
            logger.error(f"ScarMemory Error in get_connected_scars: {e}")
            return []
    
    def link_scars(self, scar_id_1: str, scar_id_2: str) -> bool:
        """Create a bidirectional link between two scars."""
        try:
            scar1 = self.get_scar(scar_id_1)
            scar2 = self.get_scar(scar_id_2)
            
            if not scar1 or not scar2:
                logger.warning(f"ScarMemory: Cannot link scars {scar_id_1} and {scar_id_2} - not found")
                return False
            
            # Add bidirectional links
            if scar_id_2 not in scar1.links:
                scar1.links.append(scar_id_2)
            if scar_id_1 not in scar2.links:
                scar2.links.append(scar_id_1)
            
            logger.info(f"ScarMemory: Linked scars {scar_id_1} and {scar_id_2}")
            return True
            
        except Exception as e:
            logger.error(f"ScarMemory Error in link_scars: {e}")
            return False
    
    def unlink_scars(self, scar_id_1: str, scar_id_2: str) -> bool:
        """Remove bidirectional link between two scars."""
        try:
            scar1 = self.get_scar(scar_id_1)
            scar2 = self.get_scar(scar_id_2)
            
            if not scar1 or not scar2:
                logger.warning(f"ScarMemory: Cannot unlink scars {scar_id_1} and {scar_id_2} - not found")
                return False
            
            # Remove bidirectional links
            if scar_id_2 in scar1.links:
                scar1.links.remove(scar_id_2)
            if scar_id_1 in scar2.links:
                scar2.links.remove(scar_id_1)
            
            logger.info(f"ScarMemory: Unlinked scars {scar_id_1} and {scar_id_2}")
            return True
            
        except Exception as e:
            logger.error(f"ScarMemory Error in unlink_scars: {e}")
            return False
    
    def update_scar_truth_value(self, scar_id: str, positive_increment: float = 1.0, total_increment: float = 1.0) -> bool:
        """Update truth value of a scar."""
        try:
            scar = self.get_scar(scar_id)
            if not scar:
                logger.warning(f"ScarMemory: Cannot update truth value for scar {scar_id} - not found")
                return False
            
            scar.truth_value.update(positive_increment, total_increment)
            logger.info(f"ScarMemory: Updated truth value for scar {scar_id} - freq={scar.truth_value.frequency:.3f}, conf={scar.truth_value.confidence:.3f}")
            return True
            
        except Exception as e:
            logger.error(f"ScarMemory Error in update_scar_truth_value: {e}")
            return False
    
    def get_lfs_for_scar(self, scar_id: str) -> Optional[str]:
        """Get the LFS (Life Force Status) for a scar."""
        try:
            scar = self.get_scar(scar_id)
            if not scar:
                return None
            
            # Simple LFS determination based on scar properties
            # This is a simplified version - in practice, you'd want more sophisticated logic
            
            # Check if it's the SIP origin
            if scar.id == self.sip_origin:
                return 'LFS_ORIGIN'
            
            # Check scar type and confidence for LFS status
            if scar.scar_type == 'interaction':
                if scar.truth_value.confidence > 0.8:
                    return 'LFS_ORIGIN'  # High confidence = origin
                elif scar.truth_value.confidence < 0.3:
                    return 'LFS_DEATH'   # Low confidence = death
                else:
                    return 'LFS_TRANSFORMATION'  # Medium confidence = transformation
            
            # Default to transformation for other scar types
            return 'LFS_TRANSFORMATION'
            
        except Exception as e:
            logger.error(f"ScarMemory Error in get_lfs_for_scar: {e}")
            return None
    
    def get_sip_origin(self) -> Optional[Scar]:
        """Get the SIP origin scar."""
        return self.get_scar(self.sip_origin)
    
    def create_sip_origin(self) -> bool:
        """Create the SIP origin scar if it doesn't exist."""
        try:
            if self.sip_origin in self.scars:
                return True
            
            sip_scar = Scar(
                id=self.sip_origin,
                content="I am Mercy, the foundational anchor of my identity",
                scar_type="sip_origin",
                truth_value=TruthValue(positive_evidence=1.0, total_evidence=1.0),
                tags=["sip", "origin", "identity", "foundation"]
            )
            
            return self.add_scar(sip_scar)
            
        except Exception as e:
            logger.error(f"ScarMemory Error in create_sip_origin: {e}")
            return False
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """Get memory statistics."""
        try:
            scar_types = {}
            tag_counts = {}
            
            for scar in self.scars.values():
                # Count scar types
                scar_types[scar.scar_type] = scar_types.get(scar.scar_type, 0) + 1
                
                # Count tags
                for tag in scar.tags:
                    tag_counts[tag] = tag_counts.get(tag, 0) + 1
            
            return {
                "total_scars": len(self.scars),
                "scar_types": scar_types,
                "tag_counts": tag_counts,
                "memory_usage_percent": (len(self.scars) / self.max_scar_count) * 100,
                "sip_origin_exists": self.sip_origin in self.scars
            }
            
        except Exception as e:
            logger.error(f"ScarMemory Error in get_memory_stats: {e}")
            return {"error": str(e)}
    
    def save_memory(self, filepath: str) -> bool:
        """Save memory to file."""
        try:
            memory_data = {
                "scars": {scar_id: scar.to_dict() for scar_id, scar in self.scars.items()},
                "sip_origin": self.sip_origin,
                "max_scar_count": self.max_scar_count,
                "saved_at": datetime.now().isoformat()
            }
            
            with open(filepath, 'w') as f:
                json.dump(memory_data, f, indent=2)
            
            logger.info(f"ScarMemory: Saved memory to {filepath}")
            return True
            
        except Exception as e:
            logger.error(f"ScarMemory Error in save_memory: {e}")
            return False
    
    def load_memory(self, filepath: str) -> bool:
        """Load memory from file."""
        try:
            with open(filepath, 'r') as f:
                memory_data = json.load(f)
            
            # Clear current memory
            self.scars.clear()
            
            # Load scars
            for scar_id, scar_dict in memory_data.get("scars", {}).items():
                scar = Scar.from_dict(scar_dict)
                self.scars[scar_id] = scar
            
            # Load configuration
            self.sip_origin = memory_data.get("sip_origin", self.sip_origin)
            self.max_scar_count = memory_data.get("max_scar_count", self.max_scar_count)
            
            logger.info(f"ScarMemory: Loaded memory from {filepath} - {len(self.scars)} scars")
            return True
            
        except Exception as e:
            logger.error(f"ScarMemory Error in load_memory: {e}")
            return False
    
    def get_status(self) -> Dict[str, Any]:
        """Get memory status."""
        return {
            "scar_count": len(self.scars),
            "max_scar_count": self.max_scar_count,
            "memory_usage_percent": (len(self.scars) / self.max_scar_count) * 100,
            "sip_origin": self.sip_origin,
            "sip_origin_exists": self.sip_origin in self.scars,
            "stats": self.get_memory_stats()
        } 