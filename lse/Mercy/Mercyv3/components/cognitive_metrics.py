"""
Cognitive Metrics Computer with Information-Theoretic Metrics

Translates state estimation uncertainty into cognitive metrics.

Key V3.1 Improvement: Computes proper Information Gain in bits/nats.
- NOT Active Inference (that requires variational inference)
- BUT DOES compute rigorous epistemic value (information gain)
- Boredom threshold: IG < 0.1 bits (10% of 1 bit)

Based on Mercy V3.1 specification - honest about what we're building.
"""

import numpy as np
from typing import Dict, Optional
from collections import deque


class ExponentialMovingAverage:
    """Simple EMA filter for signal smoothing."""
    
    def __init__(self, alpha: float = 0.3):
        """
        Initialize EMA filter.
        
        Args:
            alpha: Smoothing factor (0 = no update, 1 = no smoothing)
        """
        self.alpha = alpha
        self.value = None
    
    def update(self, new_value: float) -> float:
        """Update EMA with new value."""
        if self.value is None:
            self.value = new_value
        else:
            self.value = self.alpha * new_value + (1 - self.alpha) * self.value
        return self.value
    
    def get(self) -> float:
        """Get current EMA value."""
        return self.value if self.value is not None else 0.0


class CognitiveMetricsComputer:
    """
    Computes information-theoretic metrics from state estimator.
    
    NOT Active Inference (that requires variational inference).
    But DOES compute proper information gain in bits/nats.
    
    Metrics:
    - Coherence: Sensor likelihood (how well prediction matches)
    - Novelty: Innovation magnitude (prediction error)
    - Confidence: Inverse uncertainty (certainty about state)
    - Information Gain: H[θ|past] - H[θ|past,new] in bits
    
    Boredom is rigorously defined: IG < 0.1 bits
    
    Budget: 2ms per computation
    """
    
    # ==================== HYPERPARAMETERS ====================
    # Information Gain Parameters
    INFORMATION_GAIN_SCALE = 1.0  # Scale factor for IG computation
    BOREDOM_THRESHOLD = 0.1       # bits (10% of 1 bit, rigorous threshold)
    IG_NORM_SCALE = 0.5           # Scale for normalizing IG to [0,1]
    
    # Legacy compatibility (for non-FEP mode)
    COHERENCE_SCALE = 1.0         # Scale factor for likelihood
    NOVELTY_SCALE = 0.5           # Scale factor for innovation
    CONFIDENCE_REGULARIZER = 0.1  # λ in 1/(1+λ+tr(Σ))
    
    # EMA smoothing
    EMA_ALPHA = 0.3              # 30% new, 70% old
    
    def __init__(self, state_estimator, compute_information_gain: bool = True):
        """
        Initialize cognitive metrics computer.
        
        Args:
            state_estimator: StateEstimator instance
            compute_information_gain: Whether to compute IG in bits (True) or use legacy metrics (False)
        """
        self.estimator = state_estimator
        self.compute_ig = compute_information_gain
        
        # Moving average filters (smooth noisy signals)
        self.coherence_filter = ExponentialMovingAverage(alpha=self.EMA_ALPHA)
        self.novelty_filter = ExponentialMovingAverage(alpha=self.EMA_ALPHA)
        self.confidence_filter = ExponentialMovingAverage(alpha=self.EMA_ALPHA)
        
        # Information Gain: Track entropy history
        self.entropy_history = deque(maxlen=10)
        self.last_entropy = None
        self.last_weights = None  # For particle filter entropy
        
        # Goal tracking (for pragmatic value)
        self.current_goal_position = None  # [x, y]
    
    # ==================== MAIN COMPUTATION ====================
    
    def compute(self, measurement: Optional[np.ndarray] = None,
                goal_position: Optional[np.ndarray] = None) -> Dict[str, float]:
        """
        Compute all cognitive metrics.
        
        Args:
            measurement: Latest sensor measurement (or None)
            goal_position: Optional [x, y] goal position for pragmatic value
        
        Returns:
            dict: {coherence, novelty, confidence, [FEP metrics if enabled]}
        
        Runtime: ~2ms
        """
        
        if goal_position is not None:
            self.current_goal_position = goal_position
        
        if self.compute_ig:
            return self._compute_ig_metrics(measurement)
        else:
            return self._compute_legacy_metrics(measurement)
    
    def _compute_ig_metrics(self, measurement: Optional[np.ndarray]) -> Dict[str, float]:
        """
        Compute metrics with proper Information Gain.
        
        IG = H[θ|past] - H[θ|past, new_measurement]
        
        This is NOT Active Inference / FEP (no variational inference).
        This IS proper information-theoretic metric in bits/nats.
        
        Returns:
            dict with IG metrics and legacy metrics for compatibility
        """
        
        # 1. Information Gain (Epistemic Value)
        # IG = H[θ|past] - H[θ|past, new_measurement]
        # Approximate using covariance determinant (entropy ∝ log det(Σ))
        
        current_entropy = self._compute_entropy()
        
        if self.last_entropy is not None:
            # Information gain in nats
            information_gain = self.last_entropy - current_entropy
            information_gain = max(0.0, information_gain)  # IG >= 0
        else:
            information_gain = 0.0
        
        self.entropy_history.append(current_entropy)
        self.last_entropy = current_entropy
        
        # Scale and smooth (epistemic value in nats)
        epistemic_value_smooth = self.novelty_filter.update(information_gain)
        
        # Also compute bounded novelty from innovation to avoid underflow
        innovation_mag = self.estimator.get_innovation_magnitude()
        novelty_from_innovation = 1.0 - np.exp(-innovation_mag / (self.NOVELTY_SCALE + 1e-12))
        novelty_from_innovation = float(np.clip(novelty_from_innovation, 0.0, 1.0))
        
        # Normalize IG to [0,1] as an alternative novelty source
        ig_bits = float(epistemic_value_smooth / np.log(2))
        novelty_from_ig = 1.0 - np.exp(-ig_bits / (self.IG_NORM_SCALE + 1e-12))
        novelty_from_ig = float(np.clip(novelty_from_ig, 0.0, 1.0))
        
        # Final novelty: take the max to be responsive to either signal
        novelty_bounded = max(novelty_from_innovation, novelty_from_ig)
        
        # 2. Distance to goal (for pragmatic value / coherence)        
        if self.current_goal_position is not None:
            pose = self.estimator.get_pose()
            distance_to_goal = np.linalg.norm(pose[:2] - self.current_goal_position)
        else:
            distance_to_goal = 0.0
        
        # 3. Confidence: Inverse uncertainty
        uncertainty = self.estimator.get_uncertainty()
        confidence = 1.0 / (1.0 + self.CONFIDENCE_REGULARIZER + uncertainty)
        confidence_smooth = self.confidence_filter.update(confidence)
        
        # 4. Boredom detection (rigorous: IG < 0.1 bits)
        is_bored_ig = information_gain < self.BOREDOM_THRESHOLD
        
        # Legacy metrics for compatibility
        coherence = np.exp(-distance_to_goal) if distance_to_goal > 0 else 1.0
        coherence_smooth = self.coherence_filter.update(coherence)
        
        return {
            # Information-theoretic metrics (honest naming)
            'information_gain_bits': ig_bits,
            'epistemic_value': float(epistemic_value_smooth),
            'is_bored': is_bored_ig,
            
            # Legacy/compatibility metrics (using bounded novelty)
            'coherence': float(coherence_smooth),
            'novelty': float(novelty_bounded),
            'confidence': float(confidence_smooth),
            
            # Diagnostics
            'entropy': float(current_entropy),
            'uncertainty': float(uncertainty),
            'distance_to_goal': float(distance_to_goal),
        }
    
    def _compute_legacy_metrics(self, measurement: Optional[np.ndarray]) -> Dict[str, float]:
        """
        Compute metrics using legacy (V3) formulation.
        
        For backward compatibility.
        """
        
        # 1. Coherence: Sensor likelihood
        coherence = self._compute_coherence(measurement)
        
        # 2. Novelty: Innovation magnitude
        novelty = self._compute_novelty()
        
        # 3. Confidence: Inverse uncertainty
        confidence = self._compute_confidence()
        
        # Apply smoothing filters
        coherence = self.coherence_filter.update(coherence)
        novelty = self.novelty_filter.update(novelty)
        confidence = self.confidence_filter.update(confidence)
        
        return {
            'coherence': float(coherence),
            'novelty': float(novelty),
            'confidence': float(confidence),
        }
    
    # ==================== INFORMATION GAIN HELPER METHODS ====================
    
    def _compute_entropy(self) -> float:
        """
        Compute entropy of current belief state.
        
        For Gaussian: H = 0.5 * log((2πe)^n * det(Σ))
        Approximation: H ≈ 0.5 * log(det(Σ))
        
        Returns:
            Entropy in nats (use log2 for bits)
        """
        cov = self.estimator.get_covariance()
        
        # Compute log determinant (more numerically stable)
        sign, logdet = np.linalg.slogdet(cov)
        
        if sign <= 0:
            # Non-positive definite, use trace as fallback
            logdet = np.log(np.trace(cov) + 1e-10)
        
        entropy = 0.5 * logdet
        
        return float(entropy)
    
    # ==================== LEGACY HELPER METHODS ====================
    
    def _compute_coherence(self, measurement: Optional[np.ndarray]) -> float:
        """
        Coherence = P(z|x) ≈ exp(-||innovation||²/2σ²)
        
        High coherence: Sensors match prediction (comfort)
        Low coherence: Sensors contradict prediction (surprise)
        
        Range: [0, 1]
        """
        
        if measurement is None:
            return 1.0  # No measurement = no contradiction
        
        # Innovation from EKF
        innovation = self.estimator.get_innovation()
        
        # Gaussian likelihood (simplified)
        # P(z|x) ∝ exp(-0.5 · innovation^T · S^(-1) · innovation)
        # Approximate: exp(-||innovation||²/2σ²)
        
        sigma_squared = 0.2 ** 2  # Measurement noise
        innovation_norm_sq = np.sum(innovation ** 2)
        
        coherence = np.exp(-0.5 * innovation_norm_sq / sigma_squared)
        
        # Scale to [0, 1]
        coherence = np.clip(coherence * self.COHERENCE_SCALE, 0.0, 1.0)
        
        return float(coherence)
    
    def _compute_novelty(self) -> float:
        """
        Novelty = bounded, normalized prediction error in [0, 1].
        
        CRITICAL FIX: Use a sigmoid-style normalization to prevent
        numerical underflow and keep novelty in a meaningful range
        even after EKF convergence.
        
        novelty = 1 - exp(-innovation / NOVELTY_SCALE)
        """
        
        innovation_magnitude = self.estimator.get_innovation_magnitude()
        scale = getattr(self, 'NOVELTY_SCALE', 0.5)
        
        # Bounded transform in [0, 1]
        novelty = 1.0 - np.exp(-innovation_magnitude / (scale + 1e-12))
        
        # Clip for numerical safety
        novelty = float(np.clip(novelty, 0.0, 1.0))
        
        return novelty
    
    def _compute_confidence(self) -> float:
        """
        Confidence = 1 / (1 + λ + tr(Σ))
        
        High confidence: Low covariance (certain)
        Low confidence: High covariance (uncertain)
        
        Range: [0, 1]
        """
        
        uncertainty = self.estimator.get_uncertainty()
        
        confidence = 1.0 / (1.0 + self.CONFIDENCE_REGULARIZER + uncertainty)
        
        return float(confidence)
    
    # ==================== DIAGNOSTICS ====================
    
    def get_diagnostics(self) -> Dict:
        """Get diagnostic information."""
        return {
            'compute_ig': self.compute_ig,
            'coherence': self.coherence_filter.get(),
            'novelty': self.novelty_filter.get(),
            'confidence': self.confidence_filter.get(),
            'entropy': self.last_entropy if self.last_entropy is not None else 0.0,
        }
    
    def set_goal(self, goal_position: np.ndarray):
        """Set goal position for pragmatic value computation."""
        self.current_goal_position = goal_position
    
    def reset(self):
        """Reset filters and history."""
        self.coherence_filter = ExponentialMovingAverage(alpha=self.EMA_ALPHA)
        self.novelty_filter = ExponentialMovingAverage(alpha=self.EMA_ALPHA)
        self.confidence_filter = ExponentialMovingAverage(alpha=self.EMA_ALPHA)
        self.entropy_history.clear()
        self.last_entropy = None

