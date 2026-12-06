#!/usr/bin/env python3
"""
Mercy AI System - ASE Engine
============================
Adaptive Synthesis Engine for conflict resolution.
"""

import logging
import random
from typing import Dict, List, Any, Tuple, Optional
from mercy_core import Scar, config
from scar_memory import ScarMemory

logger = logging.getLogger(__name__)

class ESFM_Angel:
    """The Angel: Simple data provider for coherence information."""
    
    def __init__(self):
        logger.info("ESFM_Angel: Initialized as data provider")
    
    def get_coherence_data(self, contradiction_data: Dict[str, Any], scar_memory: ScarMemory) -> Tuple[float, float]:
        """
        Get coherence data: (best_match_quality, best_truth_confidence)
        Returns raw data, no decisions.
        """
        try:
            # Extract text for analysis
            text = ""
            if "text" in contradiction_data:
                text = contradiction_data["text"]
            elif "content" in contradiction_data:
                text = contradiction_data["content"]
            else:
                text = str(contradiction_data)
            
            # Find coherent scars
            matching_scars = self._find_coherent_scars(text, scar_memory)
            
            if not matching_scars:
                return 0.0, 0.0  # No coherent precedents found
            
            # Get best match quality and truth confidence
            best_scar = matching_scars[0]
            match_quality = self._calculate_match_quality(text, [best_scar])
            
            # Get truth value confidence
            truth_confidence = 0.5  # Default
            if hasattr(best_scar, 'truth_value'):
                if isinstance(best_scar.truth_value, dict):
                    positive = best_scar.truth_value.get('positive_evidence', 0)
                    total = best_scar.truth_value.get('total_evidence', 1)
                    truth_confidence = positive / total if total > 0 else 0.5
                else:
                    truth_confidence = best_scar.truth_value.confidence
            
            logger.info(f"ESFM_Angel: Coherence data - match_quality: {match_quality:.3f}, truth_confidence: {truth_confidence:.3f}")
            return match_quality, truth_confidence
            
        except Exception as e:
            logger.error(f"ESFM_Angel Error in get_coherence_data: {e}")
            return 0.0, 0.0
    
    def _find_coherent_scars(self, text: str, scar_memory: ScarMemory) -> List[Scar]:
        """Find scars that are coherent with the input."""
        try:
            coherent_scars = []
            all_scars = scar_memory.get_all_scars()
            
            # Simple keyword matching for coherence
            text_lower = text.lower()
            
            for scar in all_scars:
                # Check if scar content shares words with input
                scar_words = set(scar.content.lower().split())
                input_words = set(text_lower.split())
                
                # Calculate word overlap
                common_words = scar_words.intersection(input_words)
                if len(common_words) > 0:
                    coherent_scars.append(scar)
            
            return coherent_scars
            
        except Exception as e:
            logger.error(f"ESFM_Angel Error in _find_coherent_scars: {e}")
            return []
    
    def _calculate_match_quality(self, text: str, matching_scars: List[Scar]) -> float:
        """Calculate how well the input matches existing patterns."""
        try:
            if not matching_scars:
                return 0.0
            
            # Calculate average confidence of matching scars
            total_confidence = 0
            for scar in matching_scars:
                # Handle both TruthValue objects and dictionaries
                if hasattr(scar.truth_value, 'confidence'):
                    total_confidence += scar.truth_value.confidence
                elif isinstance(scar.truth_value, dict):
                    # Calculate confidence from dictionary
                    total_evidence = scar.truth_value.get('total_evidence', 0.0)
                    K = 1.0
                    if total_evidence > 0:
                        confidence = total_evidence / (total_evidence + K)
                    else:
                        confidence = 0.0
                    total_confidence += confidence
                else:
                    total_confidence += 0.5  # Default confidence
            
            avg_confidence = total_confidence / len(matching_scars)
            
            # Calculate word overlap ratio
            text_words = set(text.lower().split())
            total_overlap = 0
            
            for scar in matching_scars:
                scar_words = set(scar.content.lower().split())
                overlap = len(text_words.intersection(scar_words))
                total_overlap += overlap
            
            # Normalize overlap
            max_possible_overlap = len(text_words) * len(matching_scars)
            overlap_ratio = total_overlap / max_possible_overlap if max_possible_overlap > 0 else 0.0
            
            # Combine confidence and overlap
            match_quality = (avg_confidence + overlap_ratio) / 2.0
            
            return match_quality
            
        except Exception as e:
            logger.error(f"ESFM_Angel Error in _calculate_match_quality: {e}")
            return 0.0

class ESFM_Demon:
    """The Demon: Simple data provider for novelty information."""
    
    def __init__(self):
        logger.info("ESFM_Demon: Initialized as data provider")
    
    def get_novelty_data(self, contradiction_data: Dict[str, Any], scar_memory: ScarMemory) -> float:
        """
        Get novelty data: novelty_score (1.0 - match_quality)
        Returns raw data, no decisions.
        """
        try:
            # Extract text for analysis
            text = ""
            if "text" in contradiction_data:
                text = contradiction_data["text"]
            elif "content" in contradiction_data:
                text = contradiction_data["content"]
            else:
                text = str(contradiction_data)
            
            # Find matching scars for novelty calculation
            matching_scars = self._find_matching_scars(text, scar_memory)
            
            # Calculate novelty score
            if matching_scars:
                match_quality = self._calculate_match_quality(text, matching_scars)
                novelty_score = 1.0 - match_quality  # Inverse of match quality
            else:
                novelty_score = 1.0  # No matching scars = maximum novelty
            
            logger.info(f"ESFM_Demon: Novelty data - novelty_score: {novelty_score:.3f}")
            return novelty_score
            
        except Exception as e:
            logger.error(f"ESFM_Demon Error in get_novelty_data: {e}")
            return 1.0
    
    def _find_matching_scars(self, text: str, scar_memory: ScarMemory) -> List[Scar]:
        """Find scars that match the input (for novelty calculation)."""
        try:
            matching_scars = []
            all_scars = scar_memory.get_all_scars()
            
            # Simple keyword matching
            text_lower = text.lower()
            
            for scar in all_scars:
                # Check if scar content shares words with input
                scar_words = set(scar.content.lower().split())
                input_words = set(text_lower.split())
                
                # Calculate word overlap
                common_words = scar_words.intersection(input_words)
                if len(common_words) > 0:
                    matching_scars.append(scar)
            
            return matching_scars
            
        except Exception as e:
            logger.error(f"ESFM_Demon Error in _find_matching_scars: {e}")
            return []
    
    def _calculate_match_quality(self, text: str, matching_scars: List[Scar]) -> float:
        """Calculate how well the input matches existing patterns."""
        try:
            if not matching_scars:
                return 0.0
            
            # Calculate average confidence of matching scars
            total_confidence = 0
            for scar in matching_scars:
                # Handle both TruthValue objects and dictionaries
                if hasattr(scar.truth_value, 'confidence'):
                    total_confidence += scar.truth_value.confidence
                elif isinstance(scar.truth_value, dict):
                    # Calculate confidence from dictionary
                    total_evidence = scar.truth_value.get('total_evidence', 0.0)
                    K = 1.0
                    if total_evidence > 0:
                        confidence = total_evidence / (total_evidence + K)
                    else:
                        confidence = 0.0
                    total_confidence += confidence
                else:
                    total_confidence += 0.5  # Default confidence
            
            avg_confidence = total_confidence / len(matching_scars)
            
            # Calculate word overlap ratio
            text_words = set(text.lower().split())
            total_overlap = 0
            
            for scar in matching_scars:
                scar_words = set(scar.content.lower().split())
                overlap = len(text_words.intersection(scar_words))
                total_overlap += overlap
            
            # Normalize overlap
            max_possible_overlap = len(text_words) * len(matching_scars)
            overlap_ratio = total_overlap / max_possible_overlap if max_possible_overlap > 0 else 0.0
            
            # Combine confidence and overlap
            match_quality = (avg_confidence + overlap_ratio) / 2.0
            
            return match_quality
            
        except Exception as e:
            logger.error(f"ESFM_Demon Error in _calculate_match_quality: {e}")
            return 0.0

def ASE_Arbitration(angel_vote: Tuple[str, float, str], demon_vote: Tuple[str, float, str]) -> Tuple[str, float]:
    """
    Refined ASE Arbitration: Questioning emerges from agent uncertainty
    
    Both agents can now vote for Question_User when they encounter internal uncertainty.
    This creates a more sophisticated "caution reflex" system.
    """
    try:
        angel_action, angel_confidence, angel_reason = angel_vote
        demon_action, demon_confidence, demon_reason = demon_vote
        
        # Check if either agent is signaling uncertainty
        if angel_action == "Question_User" or demon_action == "Question_User":
            # Questioning emerges from agent uncertainty
            if angel_action == "Question_User" and demon_action == "Question_User":
                # Both agents are uncertain - strong questioning signal
                logger.info(f"ASE_Arbitration: BOTH AGENTS UNCERTAIN - Angel: {angel_reason}, Demon: {demon_reason}")
                return "Question_User", 0.8
            elif angel_action == "Question_User":
                # Angel is uncertain about coherence
                logger.info(f"ASE_Arbitration: ANGEL UNCERTAIN - {angel_reason}")
                return "Question_User", angel_confidence
            else:
                # Demon is uncertain about novelty
                logger.info(f"ASE_Arbitration: DEMON UNCERTAIN - {demon_reason}")
                return "Question_User", demon_confidence
        
        # If neither agent is questioning, proceed with conflict resolution
        logger.info(f"ASE_Arbitration: CONFLICT RESOLUTION - Angel({angel_action}: {angel_confidence:.3f}) vs Demon({demon_action}: {demon_confidence:.3f})")
        
        # Calculate gradient bias based on confidence landscape
        gradient_bias = _calculate_gradient_bias(angel_confidence, demon_confidence)
        
        # Weighted decision between Assume_Coherence and Assume_Novelty
        angel_weight = angel_confidence * (1 + gradient_bias)
        demon_weight = demon_confidence * (1 - gradient_bias)
        
        # Determine action (only Assume_Coherence or Assume_Novelty)
        if angel_weight > demon_weight:
            action = "Assume_Coherence"
            confidence = angel_weight / (angel_weight + demon_weight)
            logger.info(f"ASE_Arbitration: RESOLVED -> {action} (Angel wins, confidence: {confidence:.3f})")
        else:
            action = "Assume_Novelty"
            confidence = demon_weight / (angel_weight + demon_weight)
            logger.info(f"ASE_Arbitration: RESOLVED -> {action} (Demon wins, confidence: {confidence:.3f})")
        
        # Normalize confidence
        confidence = min(1.0, max(0.0, confidence))
        
        return action, confidence
        
    except Exception as e:
        logger.error(f"ASE_Arbitration Error: {e}")
        return "Question_User", 0.5

def _calculate_gradient_bias(angel_confidence: float, demon_confidence: float) -> float:
    """Calculate gradient bias based on confidence landscape."""
    try:
        # Simple gradient bias: favor the stronger signal
        total_confidence = angel_confidence + demon_confidence
        
        if total_confidence == 0:
            return 0.0
        
        # Calculate bias towards the stronger signal
        bias = (angel_confidence - demon_confidence) / total_confidence
        
        # Scale bias to reasonable range
        bias = bias * 0.3  # Max 30% bias
        
        return bias
        
    except Exception as e:
        logger.error(f"Error in _calculate_gradient_bias: {e}")
        return 0.0

class AseEngine:
    """Adaptive Synthesis Engine for conflict resolution and action execution."""
    
    def __init__(self):
        self.angel = ESFM_Angel()
        self.demon = ESFM_Demon()
        self.scar_memory_ref: Optional[ScarMemory] = None
        
        logger.info("AseEngine: Initialized with Angel and Demon ESFMs")
    
    def initialize(self, scar_memory: ScarMemory):
        """Initialize with scar memory reference."""
        try:
            self.scar_memory_ref = scar_memory
            logger.info("AseEngine: Initialized with scar memory reference")
            
        except Exception as e:
            logger.error(f"AseEngine Error in initialize: {e}")
    
    def resolve_contradiction(self, contradiction_data: Dict[str, Any]) -> Tuple[str, float, List[str], str]:
        """Resolve contradiction using Gradient Flow bias algorithm."""
        try:
            if not self.scar_memory_ref:
                logger.error("AseEngine: Scar memory not initialized")
                return "Question_User", 0.5, [], "Scar memory not initialized"
            
            # Get raw data from Angel and Demon (data providers only)
            coherence_data = self.angel.get_coherence_data(contradiction_data, self.scar_memory_ref)
            novelty_data = self.demon.get_novelty_data(contradiction_data, self.scar_memory_ref)
            
            # Extract base confidence scores
            match_quality, truth_confidence = coherence_data
            novelty_score = novelty_data
            
            # Step 1: Calculate Base Confidence Scores
            confidence_angel = match_quality  # Don't multiply by truth_confidence!
            confidence_demon = novelty_score  # Novelty confidence
            
            # Step 2: Calculate Gradient Bias
            gradient_bias = self._calculate_gradient_bias(contradiction_data)
            
            # Step 3: Apply Gradient Flow Bias and Make Final Decision
            final_action, final_confidence = self._apply_gradient_flow_bias(
                confidence_angel, confidence_demon, gradient_bias
            )
            
            # Get relevant scar IDs for the chosen action
            scar_ids = self._get_relevant_scar_ids(contradiction_data, final_action)
            
            # Create reason based on the decision process
            reason = self._create_gradient_flow_reason(
                final_action, confidence_angel, confidence_demon, gradient_bias
            )
            
            logger.info(f"AseEngine: Gradient Flow decision '{final_action}' with confidence {final_confidence:.3f}")
            return final_action, final_confidence, scar_ids, reason
            
        except Exception as e:
            logger.error(f"AseEngine Error in resolve_contradiction: {e}")
            return "Question_User", 0.5, [], f"Error: {e}"
    
    def _calculate_gradient_bias(self, contradiction_data: Dict[str, Any]) -> float:
        """Calculate gradient bias based on truth landscape."""
        try:
            # Simplified gradient bias calculation
            # Use the difference between Angel and Demon confidence as bias
            
            # Get raw data from Angel and Demon
            coherence_data = self.angel.get_coherence_data(contradiction_data, self.scar_memory_ref)
            novelty_data = self.demon.get_novelty_data(contradiction_data, self.scar_memory_ref)
            
            # Extract scores
            match_quality, truth_confidence = coherence_data
            novelty_score = novelty_data
            
            # Calculate base confidences
            angel_confidence = match_quality  # Don't multiply by truth_confidence!
            demon_confidence = novelty_score
            
            # Calculate bias as normalized difference
            total_confidence = angel_confidence + demon_confidence
            if total_confidence == 0:
                return 0.0
            
            # Bias towards the stronger signal
            bias = (angel_confidence - demon_confidence) / total_confidence
            
            # Scale bias to reasonable range (-0.3 to 0.3)
            bias = bias * 0.3
            
            logger.info(f"AseEngine: Gradient bias calculated: {bias:.3f}")
            return bias
            
        except Exception as e:
            logger.error(f"AseEngine Error in _calculate_gradient_bias: {e}")
            return 0.0
    
    def _find_best_matching_scar(self, contradiction_data: Dict[str, Any]) -> Any:
        """Find the best matching scar for the contradiction."""
        try:
            # Extract text content
            text = ""
            if "text" in contradiction_data:
                text = contradiction_data["text"]
            elif "content" in contradiction_data:
                text = contradiction_data["content"]
            else:
                text = str(contradiction_data)
            
            # Get all scars
            all_scars = self.scar_memory_ref.get_all_scars()
            
            if not all_scars:
                return None
            
            # Simple matching based on content similarity
            best_match = None
            best_score = 0.0
            
            for scar in all_scars:
                # Calculate simple similarity score
                similarity = self._calculate_text_similarity(text, scar.content)
                if similarity > best_score:
                    best_score = similarity
                    best_match = scar
            
            return best_match if best_score > 0.1 else None  # Only return if reasonable match
            
        except Exception as e:
            logger.error(f"AseEngine Error in _find_best_matching_scar: {e}")
            return None
    
    def _get_scar_neighbors(self, scar: Any) -> List[Any]:
        """Get neighboring scars based on content similarity."""
        try:
            all_scars = self.scar_memory_ref.get_all_scars()
            neighbors = []
            
            for other_scar in all_scars:
                if other_scar.id != scar.id:
                    # Calculate similarity
                    similarity = self._calculate_text_similarity(scar.content, other_scar.content)
                    if similarity > 0.3:  # Only consider reasonably similar scars as neighbors
                        neighbors.append(other_scar)
            
            # Return top 3 most similar neighbors
            neighbors.sort(key=lambda x: self._calculate_text_similarity(scar.content, x.content), reverse=True)
            return neighbors[:3]
            
        except Exception as e:
            logger.error(f"AseEngine Error in _get_scar_neighbors: {e}")
            return []
    
    def _calculate_text_similarity(self, text1: str, text2: str) -> float:
        """Calculate simple text similarity."""
        try:
            # Simple word overlap similarity
            words1 = set(text1.lower().split())
            words2 = set(text2.lower().split())
            
            if not words1 or not words2:
                return 0.0
            
            intersection = words1.intersection(words2)
            union = words1.union(words2)
            
            return len(intersection) / len(union)
            
        except Exception as e:
            logger.error(f"AseEngine Error in _calculate_text_similarity: {e}")
            return 0.0
    
    def _apply_gradient_flow_bias(self, confidence_angel: float, confidence_demon: float, gradient_bias: float) -> Tuple[str, float]:
        """Apply gradient flow bias to make final decision."""
        try:
            # The bias acts as a "tailwind" or "headwind" for each argument
            biased_score_demon = confidence_demon * (1 + gradient_bias)
            biased_score_angel = confidence_angel * (1 - gradient_bias)
            
            # The final deterministic decision
            if biased_score_demon > biased_score_angel:
                final_action = "Assume_Novelty"  # Demon wins
                final_confidence = biased_score_demon
            else:
                final_action = "Assume_Coherence"  # Angel wins (and wins on tie)
                final_confidence = biased_score_angel
            
            logger.info(f"AseEngine: Gradient Flow - Angel: {biased_score_angel:.3f}, Demon: {biased_score_demon:.3f}, Bias: {gradient_bias:.3f}")
            return final_action, final_confidence
            
        except Exception as e:
            logger.error(f"AseEngine Error in _apply_gradient_flow_bias: {e}")
            return "Assume_Coherence", 0.5
    
    def _create_gradient_flow_reason(self, action: str, confidence_angel: float, confidence_demon: float, gradient_bias: float) -> str:
        """Create reason based on gradient flow decision process."""
        try:
            if action == "Assume_Coherence":
                if gradient_bias > 0.3:
                    return f"Strong coherence bias (gradient: {gradient_bias:.3f}) - staying on high ground"
                elif gradient_bias < -0.3:
                    return f"Coherence chosen despite downhill gradient ({gradient_bias:.3f}) - preserving core beliefs"
                else:
                    return f"Coherence chosen (confidence: {confidence_angel:.3f}) - pattern recognition"
            else:  # Assume_Novelty
                if gradient_bias < -0.3:
                    return f"Strong novelty bias (gradient: {gradient_bias:.3f}) - climbing toward higher truth"
                elif gradient_bias > 0.3:
                    return f"Novelty chosen despite uphill gradient ({gradient_bias:.3f}) - exploring new patterns"
                else:
                    return f"Novelty chosen (confidence: {confidence_demon:.3f}) - embracing change"
                    
        except Exception as e:
            logger.error(f"AseEngine Error in _create_gradient_flow_reason: {e}")
            return "Gradient flow decision made"
    
    def _get_relevant_scar_ids(self, contradiction_data: Dict[str, Any], action: str) -> List[str]:
        """Get relevant scar IDs for the action."""
        try:
            if not self.scar_memory_ref:
                return []
            
            # Extract text content
            text = ""
            if "text" in contradiction_data:
                text = contradiction_data["text"]
            elif "content" in contradiction_data:
                text = contradiction_data["content"]
            else:
                text = str(contradiction_data)
            
            # Find relevant scars based on action type
            relevant_scars = []
            
            if action == "Assume_Coherence":
                # Find coherent scars
                relevant_scars = self.angel._find_coherent_scars(text, self.scar_memory_ref)
            elif action == "Assume_Novelty":
                # Find contrasting scars for novelty
                relevant_scars = self.demon._find_matching_scars(text, self.scar_memory_ref)
            else:  # Question_User
                # Find any related scars
                all_scars = self.scar_memory_ref.get_all_scars()
                text_lower = text.lower()
                
                for scar in all_scars:
                    scar_words = set(scar.content.lower().split())
                    input_words = set(text_lower.split())
                    if scar_words.intersection(input_words):
                        relevant_scars.append(scar)
            
            # Return scar IDs
            scar_ids = [scar.id for scar in relevant_scars[:5]]  # Limit to 5 most relevant
            
            return scar_ids
            
        except Exception as e:
            logger.error(f"AseEngine Error in _get_relevant_scar_ids: {e}")
            return []
    
    def execute_action(self, action: str, confidence: float, scar_ids: List[str], contradiction_data: Dict[str, Any], reason: str = None) -> Dict[str, Any]:
        """Execute the selected action."""
        try:
            result = {
                "action": action,
                "confidence": confidence,
                "scar_ids": scar_ids,
                "response": "",
                "success": True
            }
            if action == "Assume_Coherence":
                result["response"] = reason or self._execute_assume_coherence(contradiction_data, scar_ids)
            elif action == "Assume_Novelty":
                result["response"] = reason or self._execute_assume_novelty(contradiction_data, scar_ids)
            elif action == "Question_User":
                result["response"] = reason or self._execute_question_user(contradiction_data)
            else:
                result["response"] = "I'm not sure how to respond to this."
                result["success"] = False
            logger.info(f"AseEngine: Executed action '{action}' with response: {result['response'][:50]}...")
            return result
        except Exception as e:
            logger.error(f"AseEngine Error in execute_action: {e}")
            return {
                "action": action,
                "confidence": confidence,
                "scar_ids": scar_ids,
                "response": f"I encountered an error processing this: {e}",
                "success": False
            }
    
    def _execute_assume_coherence(self, contradiction_data: Dict[str, Any], scar_ids: List[str]) -> str:
        """Execute Assume_Coherence action."""
        try:
            if not scar_ids:
                return "This seems to fit with what I understand, though I'm not entirely sure."
            
            # Get the most relevant scar
            most_relevant = self.scar_memory_ref.get_scar(scar_ids[0])
            if most_relevant:
                return f"This reminds me of: {most_relevant.content}. It seems to follow a similar pattern."
            else:
                return "This appears to be coherent with my existing understanding."
                
        except Exception as e:
            logger.error(f"AseEngine Error in _execute_assume_coherence: {e}")
            return "This seems coherent with my understanding."
    
    def _execute_assume_novelty(self, contradiction_data: Dict[str, Any], scar_ids: List[str]) -> str:
        """Execute Assume_Novelty action."""
        try:
            return "This seems to introduce something new or different from what I've learned before. It's interesting how it contrasts with my existing knowledge."
            
        except Exception as e:
            logger.error(f"AseEngine Error in _execute_assume_novelty: {e}")
            return "This appears to be novel or different from my usual patterns."
    
    def _execute_question_user(self, contradiction_data: Dict[str, Any]) -> str:
        """Execute Question_User action."""
        try:
            # Extract text for context
            text = ""
            if "text" in contradiction_data:
                text = contradiction_data["text"]
            elif "content" in contradiction_data:
                text = contradiction_data["content"]
            else:
                text = str(contradiction_data)
            
            return f"I'm not entirely sure about this: '{text[:50]}...' Could you help me understand this better?"
            
        except Exception as e:
            logger.error(f"AseEngine Error in _execute_question_user: {e}")
            return "I'm not sure about this. Could you help me understand?"
    
    def get_status(self) -> Dict[str, Any]:
        """Get ASE engine status."""
        return {
            "status": "initialized",
            "angel_status": "active",
            "demon_status": "active",
            "arbitration_method": "gradient_bias",
            "scar_memory_connected": self.scar_memory_ref is not None
        } 