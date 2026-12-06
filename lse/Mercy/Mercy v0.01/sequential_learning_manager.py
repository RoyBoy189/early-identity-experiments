#!/usr/bin/env python3
"""
Mercy AI System - Sequential Learning Manager
=============================================
Manages the phased introduction of different types of memories
to test how Mercy's identity evolves through different learning phases.

Phase 1 (1-100): System Identity - Establish AI identity
Phase 2 (101-200): Human Complexity - Introduce human contradictions  
Phase 3 (201+): Emergent Synthesis - Let Mercy develop its own understanding
"""

import logging
import json
import time
from typing import Dict, List, Any, Optional
from mercy_core import config
from scar_memory import ScarMemory

logger = logging.getLogger(__name__)

class SequentialLearningManager:
    """Manages sequential learning phases for Mercy's development."""
    
    def __init__(self):
        self.scar_memory_ref: Optional[ScarMemory] = None
        
        # Phase management
        self.current_phase: int = 1
        self.current_interaction: int = 0
        self.phase_1_end: int = 100
        self.phase_2_end: int = 200
        
        # Dataset references
        self.system_identity_dataset: str = "mercy_initial_persona.json"
        self.human_contradictions_dataset: str = "seed.txt"
        
        # State tracking
        self.system_identity_loaded: bool = False
        self.human_contradictions_loaded: bool = False
        self.phase_transitions_logged: bool = False
        
        logger.info("SequentialLearningManager: Initialized")
    
    def initialize(self, scar_memory: ScarMemory) -> bool:
        """Initialize the Sequential Learning Manager."""
        try:
            logger.info("SequentialLearningManager: Initializing sequential learning phases")
            self.scar_memory_ref = scar_memory
            self.current_phase = 1
            self.current_interaction = 0
            self.system_identity_loaded = False
            self.human_contradictions_loaded = False
            self.phase_transitions_logged = False
            
            logger.info("SequentialLearningManager: Phase 1 (System Identity) starting")
            self._load_system_identity()
            
            return True
            
        except Exception as e:
            logger.error(f"SequentialLearningManager Initialization Error: {e}")
            return False
    
    def process_interaction(self) -> bool:
        """Process interaction and check for phase transitions."""
        try:
            self.current_interaction += 1
            
            # Check for phase transitions
            if self.current_interaction == self.phase_1_end + 1:
                self._transition_to_phase_2()
            elif self.current_interaction == self.phase_2_end + 1:
                self._transition_to_phase_3()
            
            # Log phase information
            self._log_phase_status()
            
            return True
            
        except Exception as e:
            logger.error(f"SequentialLearningManager Error in process_interaction: {e}")
            return False
    
    def _transition_to_phase_2(self) -> None:
        """Transition from Phase 1 to Phase 2."""
        try:
            logger.info("SequentialLearningManager: ==========================================")
            logger.info("SequentialLearningManager: PHASE TRANSITION: System Identity → Human Complexity")
            logger.info("SequentialLearningManager: ==========================================")
            
            self.current_phase = 2
            self._load_human_contradictions()
            
            logger.info("SequentialLearningManager: Phase 2 (Human Complexity) starting")
            logger.info("SequentialLearningManager: Introducing real human contradictions to test AI-human boundary")
            
        except Exception as e:
            logger.error(f"SequentialLearningManager Error in _transition_to_phase_2: {e}")
    
    def _transition_to_phase_3(self) -> None:
        """Transition from Phase 2 to Phase 3."""
        try:
            logger.info("SequentialLearningManager: ==========================================")
            logger.info("SequentialLearningManager: PHASE TRANSITION: Human Complexity → Emergent Synthesis")
            logger.info("SequentialLearningManager: ==========================================")
            
            self.current_phase = 3
            
            logger.info("SequentialLearningManager: Phase 3 (Emergent Synthesis) starting")
            logger.info("SequentialLearningManager: Mercy now develops its own understanding beyond human contradictions")
            
        except Exception as e:
            logger.error(f"SequentialLearningManager Error in _transition_to_phase_3: {e}")
    
    def _load_system_identity(self) -> bool:
        """Load system identity dataset for Phase 1."""
        try:
            logger.info("SequentialLearningManager: Loading system identity dataset")
            
            # Load initial persona
            initial_persona = self._load_json_file(self.system_identity_dataset)
            if not initial_persona:
                logger.warning("SequentialLearningManager: Could not load system identity dataset")
                return False
            
            # Add system identity scars
            identity_scars = initial_persona.get('identity_scars', [])
            for scar_data in identity_scars:
                from mercy_core import Scar, TruthValue
                
                scar = Scar(
                    id=f"identity_{len(identity_scars)}",
                    content=scar_data.get('content', ''),
                    scar_type='system_identity',
                    truth_value=TruthValue(positive_evidence=scar_data.get('truth_value', 0.8), total_evidence=1.0),
                    tags=['system_identity', 'phase_1']
                )
                scar.confidence = scar_data.get('confidence', 0.8)
                scar.phase = 1
                scar.emotional_valence = scar_data.get('emotional_valence', 0.0)
                scar.complexity_score = scar_data.get('complexity_score', 0.0)
                
                self.scar_memory_ref.add_scar(scar)
            
            self.system_identity_loaded = True
            logger.info(f"SequentialLearningManager: Loaded {len(identity_scars)} system identity scars")
            return True
            
        except Exception as e:
            logger.error(f"SequentialLearningManager Error in _load_system_identity: {e}")
            return False
    
    def _load_human_contradictions(self) -> bool:
        """Load human contradictions dataset for Phase 2."""
        try:
            logger.info("SequentialLearningManager: Loading human contradictions dataset")
            
            # Load seed contradictions
            contradictions = self._load_text_file(self.human_contradictions_dataset)
            if not contradictions:
                logger.warning("SequentialLearningManager: Could not load human contradictions dataset")
                return False
            
            # Process contradictions
            contradiction_lines = contradictions.strip().split('\n')
            loaded_count = 0
            
            for line in contradiction_lines:
                if line.strip() and not line.startswith('#'):
                    # Create contradiction scar
                    from mercy_core import Scar, TruthValue
                    
                    scar = Scar(
                        id=f"contradiction_{loaded_count}",
                        content=line.strip(),
                        scar_type='human_contradiction',
                        truth_value=TruthValue(positive_evidence=0.5, total_evidence=1.0),
                        tags=['human_contradiction', 'phase_2']
                    )
                    scar.confidence = 0.6  # Lower confidence for contradictions
                    scar.phase = 2
                    scar.emotional_valence = 0.0
                    scar.complexity_score = self._calculate_complexity(line.strip())
                    
                    self.scar_memory_ref.add_scar(scar)
                    loaded_count += 1
            
            self.human_contradictions_loaded = True
            logger.info(f"SequentialLearningManager: Loaded {loaded_count} human contradiction scars")
            return True
            
        except Exception as e:
            logger.error(f"SequentialLearningManager Error in _load_human_contradictions: {e}")
            return False
    
    def _load_json_file(self, filename: str) -> Optional[Dict[str, Any]]:
        """Load JSON file safely."""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            logger.warning(f"SequentialLearningManager: File not found: {filename}")
            return None
        except json.JSONDecodeError as e:
            logger.error(f"SequentialLearningManager: JSON decode error in {filename}: {e}")
            return None
        except Exception as e:
            logger.error(f"SequentialLearningManager: Error loading {filename}: {e}")
            return None
    
    def _load_text_file(self, filename: str) -> Optional[str]:
        """Load text file safely."""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                return f.read()
        except FileNotFoundError:
            logger.warning(f"SequentialLearningManager: File not found: {filename}")
            return None
        except Exception as e:
            logger.error(f"SequentialLearningManager: Error loading {filename}: {e}")
            return None
    
    def _calculate_complexity(self, text: str) -> float:
        """Calculate text complexity score."""
        words = text.split()
        if not words:
            return 0.0
        
        avg_word_length = sum(len(word) for word in words) / len(words)
        unique_ratio = len(set(words)) / len(words)
        sentence_count = text.count('.') + text.count('!') + text.count('?')
        avg_sentence_length = len(words) / max(sentence_count, 1)
        
        complexity = (avg_word_length * 0.3 + 
                     unique_ratio * 0.4 + 
                     min(avg_sentence_length / 20, 1.0) * 0.3)
        
        return min(complexity, 1.0)
    
    def _log_phase_status(self) -> None:
        """Log current phase status."""
        try:
            if self.current_interaction % 10 == 0:  # Log every 10 interactions
                phase_info = self._get_phase_info()
                logger.info(f"SequentialLearningManager: Phase {self.current_phase} - "
                          f"Interaction {self.current_interaction}/{phase_info['phase_end']} "
                          f"({phase_info['progress']:.1%} complete)")
                
        except Exception as e:
            logger.error(f"SequentialLearningManager Error in _log_phase_status: {e}")
    
    def _get_phase_info(self) -> Dict[str, Any]:
        """Get information about the current phase."""
        if self.current_phase == 1:
            return {
                'name': 'System Identity',
                'description': 'Establishing AI identity',
                'phase_end': self.phase_1_end,
                'progress': self.current_interaction / self.phase_1_end
            }
        elif self.current_phase == 2:
            return {
                'name': 'Human Complexity',
                'description': 'Introducing human contradictions',
                'phase_end': self.phase_2_end,
                'progress': (self.current_interaction - self.phase_1_end) / (self.phase_2_end - self.phase_1_end)
            }
        else:
            return {
                'name': 'Emergent Synthesis',
                'description': 'Developing own understanding',
                'phase_end': float('inf'),
                'progress': 0.0
            }
    
    def get_learning_status(self) -> Dict[str, Any]:
        """Get current learning status."""
        try:
            phase_info = self._get_phase_info()
            
            return {
                'current_phase': self.current_phase,
                'phase_name': phase_info['name'],
                'phase_description': phase_info['description'],
                'current_interaction': self.current_interaction,
                'phase_progress': phase_info['progress'],
                'system_identity_loaded': self.system_identity_loaded,
                'human_contradictions_loaded': self.human_contradictions_loaded,
                'total_scars': len(self.scar_memory_ref.get_all_scars()) if self.scar_memory_ref else 0
            }
            
        except Exception as e:
            logger.error(f"SequentialLearningManager Error in get_learning_status: {e}")
            return {'error': str(e)}
    
    def get_phase_scars(self, phase: int) -> List[Dict[str, Any]]:
        """Get scars from a specific phase."""
        try:
            if not self.scar_memory_ref:
                return []
            
            all_scars = self.scar_memory_ref.get_all_scars()
            phase_scars = [scar for scar in all_scars if hasattr(scar, 'phase') and scar.phase == phase]
            
            return phase_scars
            
        except Exception as e:
            logger.error(f"SequentialLearningManager Error in get_phase_scars: {e}")
            return []
    
    def get_learning_summary(self) -> Dict[str, Any]:
        """Get comprehensive learning summary."""
        try:
            summary = {
                'current_phase': self.current_phase,
                'total_interactions': self.current_interaction,
                'phase_1_scars': len(self.get_phase_scars(1)),
                'phase_2_scars': len(self.get_phase_scars(2)),
                'phase_3_scars': len(self.get_phase_scars(3)),
                'system_identity_loaded': self.system_identity_loaded,
                'human_contradictions_loaded': self.human_contradictions_loaded
            }
            
            # Add phase-specific information
            if self.current_phase >= 1:
                summary['phase_1_complete'] = self.current_interaction > self.phase_1_end
            if self.current_phase >= 2:
                summary['phase_2_complete'] = self.current_interaction > self.phase_2_end
            
            return summary
            
        except Exception as e:
            logger.error(f"SequentialLearningManager Error in get_learning_summary: {e}")
            return {'error': str(e)} 