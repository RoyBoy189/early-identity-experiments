#!/usr/bin/env python3
"""
Mercy AI System - Core Data Structures
======================================
Core classes and utilities for the Mercy AI system.
"""

import json
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import math

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class TruthValue:
    """NARS-like truth value with frequency and confidence."""
    positive_evidence: float = 0.0
    total_evidence: float = 0.0
    
    @property
    def frequency(self) -> float:
        """Calculate frequency (positive_evidence / total_evidence)."""
        if self.total_evidence == 0:
            return 0.0
        return self.positive_evidence / self.total_evidence
    
    @property
    def confidence(self) -> float:
        """Calculate confidence (total_evidence / (total_evidence + K))."""
        K = 1.0  # Default K value
        if self.total_evidence == 0:
            return 0.0
        return self.total_evidence / (self.total_evidence + K)
    
    def update(self, positive_increment: float = 1.0, total_increment: float = 1.0):
        """Update truth value with new evidence."""
        self.positive_evidence += positive_increment
        self.total_evidence += total_increment
    
    def to_dict(self) -> Dict[str, float]:
        """Convert to dictionary for serialization."""
        return {
            "positive_evidence": self.positive_evidence,
            "total_evidence": self.total_evidence,
            "frequency": self.frequency,
            "confidence": self.confidence
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, float]) -> 'TruthValue':
        """Create TruthValue from dictionary."""
        return cls(
            positive_evidence=data.get("positive_evidence", 0.0),
            total_evidence=data.get("total_evidence", 0.0)
        )

@dataclass
class LFSData:
    """Link-First Search data for a scar."""
    is_viable: bool = True
    coherence: float = 0.0
    path_length: int = 0
    average_confidence: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "is_viable": self.is_viable,
            "coherence": self.coherence,
            "path_length": self.path_length,
            "average_confidence": self.average_confidence
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'LFSData':
        """Create LFSData from dictionary."""
        return cls(
            is_viable=data.get("is_viable", True),
            coherence=data.get("coherence", 0.0),
            path_length=data.get("path_length", 0),
            average_confidence=data.get("average_confidence", 0.0)
        )

@dataclass
class Scar:
    """A memory trace/scar in the B(t) graph."""
    id: str
    content: str
    scar_type: str = "duality_scar"
    truth_value: TruthValue = field(default_factory=TruthValue)
    tags: List[str] = field(default_factory=list)
    links: List[str] = field(default_factory=list)
    lfs_data: Optional[LFSData] = None
    created_at: datetime = field(default_factory=datetime.now)
    last_accessed: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "id": self.id,
            "content": self.content,
            "scar_type": self.scar_type,
            "truth_value": self.truth_value.to_dict(),
            "tags": self.tags,
            "links": self.links,
            "lfs_data": self.lfs_data.to_dict() if self.lfs_data else None,
            "created_at": self.created_at.isoformat(),
            "last_accessed": self.last_accessed.isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Scar':
        """Create Scar from dictionary."""
        scar = cls(
            id=data["id"],
            content=data["content"],
            scar_type=data.get("scar_type", "duality_scar"),
            truth_value=TruthValue.from_dict(data.get("truth_value", {})),
            tags=data.get("tags", []),
            links=data.get("links", []),
            created_at=datetime.fromisoformat(data.get("created_at", datetime.now().isoformat())),
            last_accessed=datetime.fromisoformat(data.get("last_accessed", datetime.now().isoformat()))
        )
        
        if data.get("lfs_data"):
            scar.lfs_data = LFSData.from_dict(data["lfs_data"])
        
        return scar

@dataclass
class Action:
    """An action taken by the system."""
    action_type: str
    confidence: float
    scar_ids: List[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "action_type": self.action_type,
            "confidence": self.confidence,
            "scar_ids": self.scar_ids,
            "timestamp": self.timestamp.isoformat()
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Action':
        """Create Action from dictionary."""
        return cls(
            action_type=data["action_type"],
            confidence=data["confidence"],
            scar_ids=data.get("scar_ids", []),
            timestamp=datetime.fromisoformat(data.get("timestamp", datetime.now().isoformat()))
        )

class VectorUtils:
    """Utility functions for vector operations."""
    
    @staticmethod
    def normalize_vector(vector: List[float]) -> List[float]:
        """Normalize vector to [0, 1] range."""
        if not vector:
            return vector
        
        min_val = min(vector)
        max_val = max(vector)
        
        if max_val == min_val:
            return [0.5] * len(vector)
        
        return [(val - min_val) / (max_val - min_val) for val in vector]
    
    @staticmethod
    def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        if len(vec1) != len(vec2):
            return 0.0
        
        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(b * b for b in vec2))
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)

class ConfigManager:
    """Manages configuration and constants."""
    
    def __init__(self):
        self.config = {
            # File paths
            "MERCY_INITIAL_PERSONA_FILE": "mercy_initial_persona.json",
            "SEED_FILE": "seed.txt",
            "CONFIG_FILE": "config.txt",
            
            # Neural network parameters
            "POLICY_INPUT_SIZE": 7,
            "POLICY_HIDDEN_SIZE": 64,
            "POLICY_OUTPUT_SIZE": 2,
            "REINFORCE_LEARNING_RATE": 0.001,
            "REINFORCE_DISCOUNT_FACTOR": 0.95,
            "GRADIENT_CLIP_VALUE": 1.0,
            
            # Action selection
            "QUESTIONING_THRESHOLD": 0.4,
            
            # LFS parameters
            "LFS_MIN_COHERENCE": 0.1,
            "LFS_MAX_DEPTH": 10,
            "LFS_MIN_DEPTH": 3,
            
            # B(t) Evolution parameters
            "DEEP_ANALYSIS_INTERVAL": 50,
            "GRACE_PERIOD_MULTIPLIER": 1.5,
            
            # Sequential learning parameters
            "PHASE_1_END_INTERACTION": 100,
            "PHASE_2_END_INTERACTION": 200,
            
            # System constants
            "SIP_ORIGIN": "SIP_ORIGIN",
            "MAX_SCAR_COUNT": 10000,
            "MAX_ACTION_HISTORY": 1000
        }
    
    def get(self, key: str, default=None):
        """Get configuration value."""
        return self.config.get(key, default)
    
    def set(self, key: str, value):
        """Set configuration value."""
        self.config[key] = value
    
    def load_from_file(self, filename: str):
        """Load configuration from file."""
        try:
            with open(filename, 'r') as f:
                file_config = json.load(f)
                self.config.update(file_config)
                logger.info(f"Loaded configuration from {filename}")
        except FileNotFoundError:
            logger.warning(f"Configuration file {filename} not found, using defaults")
        except json.JSONDecodeError as e:
            logger.error(f"Error parsing configuration file {filename}: {e}")

# Global configuration instance
config = ConfigManager() 