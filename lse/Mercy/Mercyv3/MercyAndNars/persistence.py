"""
Persistence layer for NarsLite/MERCY.

Handles saving and loading:
- beliefs.json: Stored beliefs (non-CODE source)
- preferences.json: MERCY's learned Q-tables

This allows MERCY to remember user preferences across sessions.
"""

import json
import numpy as np
from pathlib import Path
from typing import Optional, Dict, Any, TYPE_CHECKING
from datetime import datetime

if TYPE_CHECKING:
    from belief_store import BeliefStore

from data_structures import Belief, BeliefType, BeliefSource


class NarsLitePersistence:
    """
    Handles persistence for the NarsLite/MERCY system.
    
    Files:
        beliefs.json - User preferences and inferred beliefs (not code analysis)
        preferences.json - MERCY Q-tables and learning state
    """
    
    BELIEFS_FILE = "beliefs.json"
    PREFERENCES_FILE = "preferences.json"
    
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.beliefs_path = project_root / self.BELIEFS_FILE
        self.preferences_path = project_root / self.PREFERENCES_FILE
    
    # ═══════════════════════════════════════════════════════════════════════════
    # BELIEFS PERSISTENCE
    # ═══════════════════════════════════════════════════════════════════════════
    
    def save_beliefs(self, belief_store: 'BeliefStore') -> int:
        """
        Save non-CODE beliefs to disk.
        
        CODE_ANALYSIS beliefs are skipped (they're re-scanned anyway).
        
        Returns:
            Number of beliefs saved
        """
        beliefs_to_save = []
        
        for belief in belief_store.get_all():
            # Skip code analysis beliefs - they're regenerated on scan
            if belief.source == BeliefSource.CODE_ANALYSIS:
                continue
            
            beliefs_to_save.append({
                "subject": belief.subject,
                "predicate": belief.predicate,
                "object": belief.object,
                "belief_type": belief.belief_type.value,
                "source": belief.source.value,
                "confidence": belief.confidence,
                "created_at": belief.created_at,
                "updated_at": belief.updated_at
            })
        
        data = {
            "version": "1.0",
            "saved_at": datetime.now().isoformat(),
            "count": len(beliefs_to_save),
            "beliefs": beliefs_to_save
        }
        
        with open(self.beliefs_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        
        return len(beliefs_to_save)
    
    def load_beliefs(self, belief_store: 'BeliefStore') -> int:
        """
        Load beliefs from disk into BeliefStore.
        
        Returns:
            Number of beliefs loaded
        """
        if not self.beliefs_path.exists():
            return 0
        
        try:
            with open(self.beliefs_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            import time as time_module
            loaded = 0
            for b_data in data.get("beliefs", []):
                try:
                    belief = Belief(
                        subject=b_data["subject"],
                        predicate=b_data["predicate"],
                        object=b_data["object"],
                        belief_type=BeliefType(b_data.get("belief_type", "fact")),
                        source=BeliefSource(b_data.get("source", 30)),  # Default to INFERENCE
                        confidence=b_data.get("confidence", 1.0),
                        created_at=b_data.get("created_at", b_data.get("timestamp", time_module.time())),
                        updated_at=b_data.get("updated_at", b_data.get("timestamp", time_module.time()))
                    )
                    belief_store.add(belief)
                    loaded += 1
                except (ValueError, KeyError) as e:
                    # Skip malformed beliefs
                    continue
            
            return loaded
            
        except (json.JSONDecodeError, IOError) as e:
            print(f"Warning: Could not load beliefs: {e}")
            return 0
    
    def delete_beliefs(self) -> bool:
        """Delete beliefs file. Returns True if deleted."""
        if self.beliefs_path.exists():
            self.beliefs_path.unlink()
            return True
        return False
    
    def beliefs_exist(self) -> bool:
        """Check if beliefs file exists."""
        return self.beliefs_path.exists()
    
    def get_beliefs_info(self) -> Optional[Dict[str, Any]]:
        """Get metadata about saved beliefs without loading them."""
        if not self.beliefs_path.exists():
            return None
        
        try:
            with open(self.beliefs_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            return {
                "path": str(self.beliefs_path),
                "saved_at": data.get("saved_at", "unknown"),
                "count": data.get("count", len(data.get("beliefs", []))),
                "version": data.get("version", "unknown")
            }
        except:
            return None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # PREFERENCES (MERCY Q-TABLES) PERSISTENCE
    # ═══════════════════════════════════════════════════════════════════════════
    
    def save_preferences(
        self,
        q_human: np.ndarray,
        q_explore: Optional[np.ndarray] = None,
        eligibility_traces: Optional[np.ndarray] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Save MERCY's Q-tables to disk.
        
        Args:
            q_human: Human preference Q-table (n_states x n_actions)
            q_explore: Exploration Q-table (optional)
            eligibility_traces: Eligibility traces (optional)
            metadata: Additional info (episodes, learning rates, etc.)
        
        Returns:
            True if saved successfully
        """
        try:
            data = {
                "version": "1.0",
                "saved_at": datetime.now().isoformat(),
                "q_human": {
                    "shape": list(q_human.shape),
                    "data": q_human.tolist()
                }
            }
            
            if q_explore is not None:
                data["q_explore"] = {
                    "shape": list(q_explore.shape),
                    "data": q_explore.tolist()
                }
            
            if eligibility_traces is not None:
                data["eligibility_traces"] = {
                    "shape": list(eligibility_traces.shape),
                    "data": eligibility_traces.tolist()
                }
            
            if metadata:
                data["metadata"] = metadata
            
            with open(self.preferences_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            
            return True
            
        except (IOError, TypeError) as e:
            print(f"Warning: Could not save preferences: {e}")
            return False
    
    def load_preferences(self) -> Optional[Dict[str, Any]]:
        """
        Load MERCY's Q-tables from disk.
        
        Returns:
            Dict with 'q_human', 'q_explore', 'eligibility_traces', 'metadata'
            or None if file doesn't exist/is corrupt
        """
        if not self.preferences_path.exists():
            return None
        
        try:
            with open(self.preferences_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            result = {}
            
            # Load Q_human (required)
            if "q_human" in data:
                q_data = data["q_human"]
                result["q_human"] = np.array(q_data["data"])
            else:
                return None
            
            # Load Q_explore (optional)
            if "q_explore" in data:
                q_data = data["q_explore"]
                result["q_explore"] = np.array(q_data["data"])
            
            # Load eligibility traces (optional)
            if "eligibility_traces" in data:
                e_data = data["eligibility_traces"]
                result["eligibility_traces"] = np.array(e_data["data"])
            
            # Load metadata (optional)
            result["metadata"] = data.get("metadata", {})
            result["saved_at"] = data.get("saved_at", "unknown")
            
            return result
            
        except (json.JSONDecodeError, IOError, KeyError) as e:
            print(f"Warning: Could not load preferences: {e}")
            return None
    
    def delete_preferences(self) -> bool:
        """Delete preferences file. Returns True if deleted."""
        if self.preferences_path.exists():
            self.preferences_path.unlink()
            return True
        return False
    
    def preferences_exist(self) -> bool:
        """Check if preferences file exists."""
        return self.preferences_path.exists()
    
    def get_preferences_info(self) -> Optional[Dict[str, Any]]:
        """Get metadata about saved preferences without loading them."""
        if not self.preferences_path.exists():
            return None
        
        try:
            with open(self.preferences_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            q_shape = data.get("q_human", {}).get("shape", [0, 0])
            metadata = data.get("metadata", {})
            
            return {
                "path": str(self.preferences_path),
                "saved_at": data.get("saved_at", "unknown"),
                "q_shape": q_shape,
                "n_states": q_shape[0] if len(q_shape) > 0 else 0,
                "n_actions": q_shape[1] if len(q_shape) > 1 else 0,
                "has_q_explore": "q_explore" in data,
                "has_traces": "eligibility_traces" in data,
                "metadata": metadata
            }
        except:
            return None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # COMBINED OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def save_all(
        self,
        belief_store: 'BeliefStore',
        q_human: Optional[np.ndarray] = None,
        q_explore: Optional[np.ndarray] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, int]:
        """
        Save both beliefs and preferences.
        
        Returns:
            Dict with 'beliefs_saved' and 'preferences_saved' counts
        """
        result = {"beliefs_saved": 0, "preferences_saved": False}
        
        result["beliefs_saved"] = self.save_beliefs(belief_store)
        
        if q_human is not None:
            result["preferences_saved"] = self.save_preferences(
                q_human, q_explore, metadata=metadata
            )
        
        return result
    
    def clear_all(self) -> Dict[str, bool]:
        """
        Delete both beliefs and preferences files.
        
        Returns:
            Dict with 'beliefs_deleted' and 'preferences_deleted' booleans
        """
        return {
            "beliefs_deleted": self.delete_beliefs(),
            "preferences_deleted": self.delete_preferences()
        }
    
    def get_status(self) -> Dict[str, Any]:
        """Get status of all persistence files."""
        return {
            "beliefs": self.get_beliefs_info(),
            "preferences": self.get_preferences_info()
        }

