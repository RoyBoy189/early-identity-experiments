#!/usr/bin/env python3
"""
Mercy AI System - State Encoder
===============================
Creates directional conflict vectors from input text.
"""

import re
import logging
from typing import Dict, List, Any, Tuple
from mercy_core import config, VectorUtils

logger = logging.getLogger(__name__)

class StateEncoder:
    """Creates directional conflict vectors from input text."""
    
    def __init__(self):
        # Coherence vocabulary - words that signal pattern matching and consistency
        self.coherence_vocabulary = {
            "agreement": ["agree", "agreement", "yes", "correct", "right", "true", "match", "same", "similar", "like", "consistent"],
            "recognition": ["recognize", "familiar", "known", "remember", "recall", "seen", "before", "again", "repeat", "pattern"],
            "certainty": ["certain", "sure", "definite", "clear", "obvious", "evident", "confident", "positive", "convinced"],
            "stability": ["stable", "steady", "consistent", "reliable", "dependable", "trust", "faith", "belief", "sure"],
            "order": ["order", "organized", "structured", "systematic", "logical", "rational", "make", "sense", "fit"],
            "tradition": ["traditional", "usual", "normal", "standard", "typical", "conventional", "established", "proven"],
            "harmony": ["harmony", "balance", "peace", "calm", "smooth", "easy", "natural", "flow", "fit", "match"]
        }
        
        # Novelty vocabulary - words that signal newness and change
        self.novelty_vocabulary = {
            "newness": ["new", "novel", "original", "unique", "different", "unusual", "strange", "unexpected", "surprising", "unprecedented"],
            "change": ["change", "transform", "alter", "modify", "shift", "evolve", "become", "turn", "convert", "different"],
            "discovery": ["discover", "find", "uncover", "reveal", "learn", "realize", "understand", "grasp", "see", "notice"],
            "uncertainty": ["uncertain", "unknown", "unclear", "unsure", "maybe", "perhaps", "possibly", "doubt", "question", "mystery"],
            "conflict": ["conflict", "contradiction", "opposition", "tension", "struggle", "fight", "argue", "disagree", "against", "challenge"],
            "complexity": ["complex", "complicated", "difficult", "hard", "challenging", "intricate", "sophisticated", "advanced"],
            "emergence": ["emerge", "arise", "develop", "form", "appear", "come", "start", "begin", "create", "build"]
        }
        
        # Initialize learned vocabulary
        self.learned_coherence = {}
        self.learned_novelty = {}
        
    def create_state_vector(self, contradiction_data: Dict[str, Any]) -> List[float]:
        """Create directional conflict vector from contradiction data."""
        try:
            # Extract text content
            text = ""
            if "text" in contradiction_data:
                text = contradiction_data["text"]
            elif "content" in contradiction_data:
                text = contradiction_data["content"]
            else:
                text = str(contradiction_data)
            
            # Analyze directional forces
            coherence_signals = self._analyze_coherence_signals(text)
            novelty_signals = self._analyze_novelty_signals(text)
            conflict_intensity = self._analyze_conflict_intensity(text)
            
            # Create directional conflict vector
            directional_vector = coherence_signals + novelty_signals + conflict_intensity
            
            # Add structural features for neural network input
            structural_features = self._create_structural_features(text)
            
            # Combine directional and structural features
            combined_vector = directional_vector + structural_features
            
            # Normalize vector to [0, 1] range for neural network
            normalized_vector = VectorUtils.normalize_vector(combined_vector)
            
            logger.info(f"StateEncoder: Created directional conflict vector - {normalized_vector}")
            return normalized_vector
            
        except Exception as e:
            logger.error(f"StateEncoder Error in create_state_vector: {e}")
            return [0.0] * 15  # 7 directional + 8 structural
    
    def _analyze_coherence_signals(self, text: str) -> List[float]:
        """Analyze coherence signals in text."""
        words = self._tokenize_text(text)
        
        coherence_scores = []
        
        # Calculate activation for each coherence category
        for category, vocabulary in self.coherence_vocabulary.items():
            matches = sum(1 for word in words if word in vocabulary)
            # Normalize by category size and text length
            score = matches / max(len(vocabulary), 1) if words else 0.0
            coherence_scores.append(score)
        
        return coherence_scores
    
    def _analyze_novelty_signals(self, text: str) -> List[float]:
        """Analyze novelty signals in text."""
        words = self._tokenize_text(text)
        
        novelty_scores = []
        
        # Calculate activation for each novelty category
        for category, vocabulary in self.novelty_vocabulary.items():
            matches = sum(1 for word in words if word in vocabulary)
            # Normalize by category size and text length
            score = matches / max(len(vocabulary), 1) if words else 0.0
            novelty_scores.append(score)
        
        return novelty_scores
    
    def _analyze_conflict_intensity(self, text: str) -> List[float]:
        """Analyze the intensity of conflict between coherence and novelty."""
        words = self._tokenize_text(text)
        
        # Count coherence and novelty matches
        total_coherence_matches = 0
        total_novelty_matches = 0
        
        for vocabulary in self.coherence_vocabulary.values():
            total_coherence_matches += sum(1 for word in words if word in vocabulary)
        
        for vocabulary in self.novelty_vocabulary.values():
            total_novelty_matches += sum(1 for word in words if word in vocabulary)
        
        # Calculate conflict intensity
        total_words = len(words) if words else 1
        coherence_density = total_coherence_matches / total_words
        novelty_density = total_novelty_matches / total_words
        
        # Conflict intensity is the product of both forces being present
        conflict_intensity = coherence_density * novelty_density
        
        # Balance score (how evenly distributed the forces are)
        total_signals = coherence_density + novelty_density
        if total_signals > 0:
            balance_score = 1.0 - abs(coherence_density - novelty_density) / total_signals
        else:
            balance_score = 0.0
        
        return [conflict_intensity, balance_score]
    
    def _create_structural_features(self, text: str) -> List[float]:
        """Create structural features for neural network input."""
        words = self._tokenize_text(text)
        
        if not words:
            return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        
        # Structural features
        features = [
            len(words),  # Word count
            len(set(words)),  # Unique words
            self._calculate_average_word_length(words),  # Average word length
            self._count_long_words(words),  # Long words count
            self._calculate_complexity_score(words),  # Text complexity
            self._calculate_emotional_intensity(words)  # Emotional intensity
        ]
        
        return features
    
    def _tokenize_text(self, text: str) -> List[str]:
        """Tokenize and clean text."""
        # Convert to lowercase and split
        words = text.lower().split()
        
        # Clean words (remove punctuation, keep only alphanumeric)
        clean_words = []
        for word in words:
            clean_word = re.sub(r'[^a-zA-Z0-9]', '', word)
            if len(clean_word) > 2:  # Only keep words longer than 2 chars
                clean_words.append(clean_word)
        
        return clean_words
    
    def _calculate_average_word_length(self, words: List[str]) -> float:
        """Calculate average word length."""
        if not words:
            return 0.0
        total_length = sum(len(word) for word in words)
        return total_length / len(words)
    
    def _count_long_words(self, words: List[str]) -> int:
        """Count words longer than 6 characters."""
        return sum(1 for word in words if len(word) > 6)
    
    def _calculate_complexity_score(self, words: List[str]) -> float:
        """Calculate text complexity score."""
        if not words:
            return 0.0
        
        # Factors: average word length, unique word ratio, long word ratio
        avg_length = self._calculate_average_word_length(words)
        unique_ratio = len(set(words)) / len(words)
        long_word_ratio = self._count_long_words(words) / len(words)
        
        complexity = (avg_length * 0.4 + unique_ratio * 0.4 + long_word_ratio * 0.2)
        return min(complexity, 1.0)  # Cap at 1.0
    
    def _calculate_emotional_intensity(self, words: List[str]) -> float:
        """Calculate emotional intensity score."""
        # Combine coherence and novelty emotional words
        emotional_words = []
        for vocab in self.coherence_vocabulary.values():
            emotional_words.extend(vocab)
        for vocab in self.novelty_vocabulary.values():
            emotional_words.extend(vocab)
        
        matches = sum(1 for word in words if word in emotional_words)
        intensity = matches / max(len(words), 1)
        return min(intensity, 1.0)
    
    def add_learned_coherence(self, category: str, words: List[str]):
        """Add learned coherence vocabulary."""
        if category not in self.learned_coherence:
            self.learned_coherence[category] = []
        
        for word in words:
            if word not in self.learned_coherence[category]:
                self.learned_coherence[category].append(word)
        
        # Update coherence vocabulary
        if category in self.coherence_vocabulary:
            self.coherence_vocabulary[category].extend(words)
        
        logger.info(f"StateEncoder: Added learned coherence vocabulary to '{category}': {words}")
    
    def add_learned_novelty(self, category: str, words: List[str]):
        """Add learned novelty vocabulary."""
        if category not in self.learned_novelty:
            self.learned_novelty[category] = []
        
        for word in words:
            if word not in self.learned_novelty[category]:
                self.learned_novelty[category].append(word)
        
        # Update novelty vocabulary
        if category in self.novelty_vocabulary:
            self.novelty_vocabulary[category].extend(words)
        
        logger.info(f"StateEncoder: Added learned novelty vocabulary to '{category}': {words}")
    
    def get_status(self) -> Dict[str, Any]:
        """Get encoder status."""
        return {
            "coherence_categories": len(self.coherence_vocabulary),
            "novelty_categories": len(self.novelty_vocabulary),
            "learned_coherence_categories": len(self.learned_coherence),
            "learned_novelty_categories": len(self.learned_novelty),
            "total_coherence_words": sum(len(vocab) for vocab in self.coherence_vocabulary.values()),
            "total_novelty_words": sum(len(vocab) for vocab in self.novelty_vocabulary.values()),
            "vector_size": 15  # 7 coherence + 7 novelty + 2 conflict + 6 structural
        } 