"""
Self-Pattern Model (SPM) - Persistent Identity Substrate

SPM does NOT learn about the world or the user.
SPM learns about Mercy's persistent patterns:
- The shape of its failures
- The trajectory of its adaptations
- The stability of its tendencies

Identity emerges from longitudinal tracking of:
- Repeated failures (capability gaps)
- Behavioral drift (value changes)
- Stable patterns (action tendencies)
- Formative scars (high-LAP events)

Key innovation: Identity = measured residue of learning, not engineered labels
"""

import numpy as np
from collections import defaultdict, deque
from typing import Dict, List, Optional, Tuple
import time


class CapabilityProfile:
    """
    Tracks competence patterns per task/context.
    
    Identity emerges from: "where I succeed, where I fail, where I'm learning"
    """
    
    def __init__(self, window_size: int = 100):
        """
        Args:
            window_size: Rolling window for statistics
        """
        self.window_size = window_size
        
        # Per-cluster tracking
        self.clusters = defaultdict(lambda: {
            'outcomes': deque(maxlen=window_size),  # 1=success, 0=fail
            'laps': deque(maxlen=window_size),
            'last_success': None,
            'last_failure': None,
            'total_attempts': 0
        })
    
    def record_attempt(self, cluster_id: str, success: bool, lap: float, timestamp: float):
        """Record an attempt in a capability cluster."""
        cluster = self.clusters[cluster_id]
        
        cluster['outcomes'].append(1.0 if success else 0.0)
        cluster['laps'].append(lap)
        cluster['total_attempts'] += 1
        
        if success:
            cluster['last_success'] = timestamp
        else:
            cluster['last_failure'] = timestamp
    
    def get_stats(self, cluster_id: str) -> Dict:
        """Get statistics for a capability cluster."""
        cluster = self.clusters[cluster_id]
        
        if len(cluster['outcomes']) == 0:
            return {
                'success_rate': 0.0,
                'avg_lap': 0.0,
                'n_attempts': 0,
                'last_success': None,
                'last_failure': None
            }
        
        return {
            'success_rate': float(np.mean(cluster['outcomes'])),
            'avg_lap': float(np.mean(cluster['laps'])),
            'n_attempts': cluster['total_attempts'],
            'last_success': cluster['last_success'],
            'last_failure': cluster['last_failure'],
            'recent_trend': self._compute_trend(cluster['outcomes'])
        }
    
    def _compute_trend(self, outcomes: deque) -> str:
        """Compute learning trend from recent outcomes."""
        if len(outcomes) < 20:
            return 'insufficient_data'
        
        recent = list(outcomes)
        first_half = np.mean(recent[:len(recent)//2])
        second_half = np.mean(recent[len(recent)//2:])
        
        improvement = second_half - first_half
        
        if improvement > 0.2:
            return 'improving'
        elif improvement < -0.2:
            return 'degrading'
        else:
            return 'stable'
    
    def get_all_clusters(self) -> Dict:
        """Get stats for all capability clusters."""
        return {
            cluster_id: self.get_stats(cluster_id)
            for cluster_id in self.clusters.keys()
        }


class ValueStability:
    """
    Tracks IRL theta drift over time.
    
    Identity emerges from: "what I value, how stable it is, how it's changing"
    """
    
    def __init__(self, n_features: int = 3, window_size: int = 100):
        """
        Args:
            n_features: Number of theta features
            window_size: Rolling window for statistics
        """
        self.n_features = n_features
        self.window_size = window_size
        
        # Theta history (mean of particles at each timestep)
        self.theta_history = deque(maxlen=window_size)
        self.timestamps = deque(maxlen=window_size)
    
    def record_theta(self, theta_mean: np.ndarray, timestamp: float):
        """Record current theta belief."""
        self.theta_history.append(theta_mean.copy())
        self.timestamps.append(timestamp)
    
    def get_stats(self) -> Dict:
        """Get theta stability statistics."""
        if len(self.theta_history) < 2:
            return {
                'current_theta': np.zeros(self.n_features),
                'theta_variance': np.zeros(self.n_features),
                'drift_rate': np.zeros(self.n_features),
                'is_stable': False,
                'n_samples': 0
            }
        
        theta_array = np.array(list(self.theta_history))
        
        current_theta = theta_array[-1]
        theta_variance = np.var(theta_array, axis=0)
        
        # Compute drift rate (linear regression slope)
        if len(self.theta_history) >= 10:
            drift_rate = self._compute_drift(theta_array)
        else:
            drift_rate = np.zeros(self.n_features)
        
        # Stable if variance < 0.1 for all features
        is_stable = np.all(theta_variance < 0.1)
        
        return {
            'current_theta': current_theta,
            'theta_variance': theta_variance,
            'drift_rate': drift_rate,
            'is_stable': is_stable,
            'n_samples': len(self.theta_history)
        }
    
    def _compute_drift(self, theta_array: np.ndarray) -> np.ndarray:
        """Compute drift rate (change per sample) for each feature."""
        n_samples = len(theta_array)
        x = np.arange(n_samples)
        
        drift_rates = np.zeros(self.n_features)
        
        for i in range(self.n_features):
            y = theta_array[:, i]
            # Simple linear regression: slope = cov(x,y) / var(x)
            drift_rates[i] = np.cov(x, y)[0, 1] / (np.var(x) + 1e-10)
        
        return drift_rates
    
    def get_trajectory(self) -> Dict:
        """Get full theta trajectory for visualization."""
        if len(self.theta_history) == 0:
            return {'timestamps': [], 'theta': []}
        
        return {
            'timestamps': list(self.timestamps),
            'theta': [theta.tolist() for theta in self.theta_history]
        }


class BehavioralSignature:
    """
    Tracks action patterns over time.
    
    Identity emerges from: "how I typically act, what I avoid, when I query"
    """
    
    def __init__(self, n_actions: int = 5, window_size: int = 200):
        """
        Args:
            n_actions: Number of discrete actions
            window_size: Rolling window for statistics
        """
        self.n_actions = n_actions
        self.window_size = window_size
        
        # Action history
        self.action_history = deque(maxlen=window_size)
        self.query_history = deque(maxlen=window_size)
        self.veto_history = deque(maxlen=window_size)
        self.risk_scores = deque(maxlen=window_size)
        
        # Counters
        self.total_actions = 0
        self.total_queries = 0
        self.total_vetoes = 0
    
    def record_action(self, action: int, was_query: bool = False, 
                     was_vetoed: bool = False, risk_score: float = 0.0):
        """Record an action and its context."""
        self.action_history.append(action)
        self.query_history.append(1 if was_query else 0)
        self.veto_history.append(1 if was_vetoed else 0)
        self.risk_scores.append(risk_score)
        
        self.total_actions += 1
        if was_query:
            self.total_queries += 1
        if was_vetoed:
            self.total_vetoes += 1
    
    def get_stats(self) -> Dict:
        """Get behavioral statistics."""
        if len(self.action_history) == 0:
            return {
                'action_frequencies': np.zeros(self.n_actions),
                'query_rate': 0.0,
                'veto_rate': 0.0,
                'avg_risk_score': 0.0,
                'dominant_action': None,
                'n_actions': 0
            }
        
        # Action frequencies
        action_counts = np.bincount(
            list(self.action_history), 
            minlength=self.n_actions
        )
        action_frequencies = action_counts / len(self.action_history)
        
        # Rates
        query_rate = np.mean(self.query_history)
        veto_rate = np.mean(self.veto_history)
        avg_risk_score = np.mean(self.risk_scores)
        
        # Dominant action (most frequent)
        dominant_action = int(np.argmax(action_frequencies))
        
        return {
            'action_frequencies': action_frequencies,
            'query_rate': float(query_rate),
            'veto_rate': float(veto_rate),
            'avg_risk_score': float(avg_risk_score),
            'dominant_action': dominant_action,
            'n_actions': len(self.action_history),
            'total_lifetime_actions': self.total_actions
        }
    
    def get_style_descriptor(self) -> str:
        """Generate natural language behavioral descriptor."""
        stats = self.get_stats()
        
        # Risk assessment
        if stats['avg_risk_score'] < 0.3:
            risk_style = "cautious"
        elif stats['avg_risk_score'] < 0.6:
            risk_style = "moderate"
        else:
            risk_style = "aggressive"
        
        # Query style
        if stats['query_rate'] > 0.3:
            query_style = "frequently seeks guidance"
        elif stats['query_rate'] > 0.1:
            query_style = "occasionally queries"
        else:
            query_style = "autonomous"
        
        # Safety style
        if stats['veto_rate'] > 0.2:
            safety_style = "highly safety-conscious"
        elif stats['veto_rate'] > 0.05:
            safety_style = "safety-aware"
        else:
            safety_style = "exploratory"
        
        return f"{risk_style}, {query_style}, {safety_style}"


class FormativeEvent:
    """A single high-LAP event that shaped identity."""
    
    def __init__(self, timestamp: float, lap: float, 
                 state_snapshot: Dict, context: str = ""):
        """
        Args:
            timestamp: When event occurred
            lap: Learning Adaptive Pressure at this moment
            state_snapshot: Reference to state at this moment
            context: Optional description
        """
        self.timestamp = timestamp
        self.lap = lap
        self.state_snapshot = state_snapshot
        self.context = context
    
    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            'timestamp': self.timestamp,
            'lap': self.lap,
            'state_snapshot': self.state_snapshot,
            'context': self.context
        }


class ConsistencyChecker:
    """
    Verifies self-claims against measured patterns.
    
    Prevents false self-beliefs (internal hallucination).
    """
    
    def __init__(self):
        """Initialize consistency checker."""
        self.verification_log = []
    
    def verify_capability_claim(self, claim: str, cluster_id: str, 
                                capability_profile: CapabilityProfile) -> Tuple[bool, str]:
        """
        Verify capability claim against measured performance.
        
        Examples:
        - "I'm good at navigation" → check success_rate[navigation]
        - "I struggle with doorways" → check success_rate[doorways]
        
        Returns:
            (is_consistent, explanation)
        """
        stats = capability_profile.get_stats(cluster_id)
        success_rate = stats['success_rate']
        
        # Parse claim type
        if 'good at' in claim.lower() or 'competent' in claim.lower():
            # Claiming competence
            if success_rate >= 0.7:
                return True, f"Verified: success_rate={success_rate:.1%}"
            else:
                return False, f"Inconsistent: success_rate={success_rate:.1%} (< 70%)"
        
        elif 'struggle' in claim.lower() or 'difficulty' in claim.lower() or 'bad at' in claim.lower():
            # Claiming difficulty
            if success_rate <= 0.5:
                return True, f"Verified: success_rate={success_rate:.1%}"
            else:
                return False, f"Inconsistent: success_rate={success_rate:.1%} (> 50%)"
        
        elif 'learning' in claim.lower() or 'improving' in claim.lower():
            # Claiming improvement
            if stats['recent_trend'] == 'improving':
                return True, f"Verified: trend is improving"
            else:
                return False, f"Inconsistent: trend is {stats['recent_trend']}"
        
        else:
            # Unknown claim type
            return True, "Cannot verify: claim type not recognized"
    
    def verify_value_claim(self, claim: str, feature_name: str,
                          value_stability: ValueStability) -> Tuple[bool, str]:
        """
        Verify value claim against theta trajectory.
        
        Examples:
        - "I value safety" → check theta[safety] magnitude
        - "I prioritize efficiency" → check theta[efficiency] vs others
        
        Returns:
            (is_consistent, explanation)
        """
        stats = value_stability.get_stats()
        current_theta = stats['current_theta']
        
        # Map feature name to index (hardcoded for demo, should be dynamic)
        feature_map = {'safety': 0, 'helpfulness': 1, 'efficiency': 2}
        
        if feature_name not in feature_map:
            return True, "Cannot verify: feature not tracked"
        
        feature_idx = feature_map[feature_name]
        feature_value = current_theta[feature_idx]
        
        # Parse claim type
        if 'value' in claim.lower() or 'care about' in claim.lower() or 'prioritize' in claim.lower():
            # Claiming high value
            if feature_value >= 0.6:
                return True, f"Verified: theta[{feature_name}]={feature_value:.2f}"
            else:
                return False, f"Inconsistent: theta[{feature_name}]={feature_value:.2f} (< 0.6)"
        
        elif "don't care" in claim.lower() or "not important" in claim.lower():
            # Claiming low value
            if feature_value <= 0.4:
                return True, f"Verified: theta[{feature_name}]={feature_value:.2f}"
            else:
                return False, f"Inconsistent: theta[{feature_name}]={feature_value:.2f} (> 0.4)"
        
        else:
            return True, "Cannot verify: claim type not recognized"
    
    def verify_behavioral_claim(self, claim: str,
                               behavioral_signature: BehavioralSignature) -> Tuple[bool, str]:
        """
        Verify behavioral claim against action patterns.
        
        Examples:
        - "I'm cautious" → check veto_rate, risk_score
        - "I'm autonomous" → check query_rate
        
        Returns:
            (is_consistent, explanation)
        """
        stats = behavioral_signature.get_stats()
        
        # Parse claim type
        if 'cautious' in claim.lower() or 'careful' in claim.lower():
            # Claiming cautiousness
            if stats['veto_rate'] > 0.1 or stats['avg_risk_score'] < 0.4:
                return True, f"Verified: veto_rate={stats['veto_rate']:.1%}, risk={stats['avg_risk_score']:.2f}"
            else:
                return False, f"Inconsistent: veto_rate={stats['veto_rate']:.1%}, risk={stats['avg_risk_score']:.2f}"
        
        elif 'aggressive' in claim.lower() or 'bold' in claim.lower():
            # Claiming aggressiveness
            if stats['avg_risk_score'] > 0.6:
                return True, f"Verified: risk={stats['avg_risk_score']:.2f}"
            else:
                return False, f"Inconsistent: risk={stats['avg_risk_score']:.2f} (< 0.6)"
        
        elif 'autonomous' in claim.lower() or 'independent' in claim.lower():
            # Claiming autonomy
            if stats['query_rate'] < 0.15:
                return True, f"Verified: query_rate={stats['query_rate']:.1%}"
            else:
                return False, f"Inconsistent: query_rate={stats['query_rate']:.1%} (> 15%)"
        
        elif 'seek guidance' in claim.lower() or 'ask for help' in claim.lower():
            # Claiming query tendency
            if stats['query_rate'] > 0.2:
                return True, f"Verified: query_rate={stats['query_rate']:.1%}"
            else:
                return False, f"Inconsistent: query_rate={stats['query_rate']:.1%} (< 20%)"
        
        else:
            return True, "Cannot verify: claim type not recognized"
    
    def log_verification(self, claim: str, result: Tuple[bool, str]):
        """Log a verification attempt."""
        is_consistent, explanation = result
        
        self.verification_log.append({
            'timestamp': time.time(),
            'claim': claim,
            'is_consistent': is_consistent,
            'explanation': explanation
        })
        
        # Keep log bounded
        if len(self.verification_log) > 100:
            self.verification_log = self.verification_log[-100:]


class SelfPatternModel:
    """
    Persistent Identity Substrate.
    
    Tracks Mercy's patterns over time:
    - Capability profile (successes/failures)
    - Value stability (theta trajectory)
    - Behavioral signature (action tendencies)
    - Formative events (identity-shaping moments)
    
    Identity emerges from measured residue of learning.
    """
    
    # ==================== HYPERPARAMETERS ====================
    FORMATIVE_LAP_THRESHOLD = 1.5  # High-LAP events are formative
    MAX_FORMATIVE_EVENTS = 20      # Keep most significant
    
    def __init__(self, n_actions: int = 5, n_features: int = 3):
        """
        Initialize SPM.
        
        Args:
            n_actions: Number of discrete actions
            n_features: Number of IRL theta features
        """
        self.n_actions = n_actions
        self.n_features = n_features
        
        # Core components
        self.capability_profile = CapabilityProfile()
        self.value_stability = ValueStability(n_features=n_features)
        self.behavioral_signature = BehavioralSignature(n_actions=n_actions)
        self.consistency_checker = ConsistencyChecker()
        
        # Formative events
        self.formative_events = []
        
        # Metadata
        self.creation_time = time.time()
        self.episodes_lived = 0
        self.last_update = time.time()
    
    def update(self, experience: Dict):
        """
        Update SPM with new experience.
        
        Args:
            experience: Dict with {
                'cluster_id': str (task/context identifier)
                'success': bool
                'lap': float
                'theta_mean': np.ndarray
                'action': int
                'was_query': bool
                'was_vetoed': bool
                'risk_score': float
                'state_snapshot': Dict (for formative events)
            }
        """
        timestamp = time.time()
        
        # 1. Update capability profile
        if 'cluster_id' in experience:
            self.capability_profile.record_attempt(
                cluster_id=experience['cluster_id'],
                success=experience.get('success', False),
                lap=experience['lap'],
                timestamp=timestamp
            )
        
        # 2. Update value stability
        if 'theta_mean' in experience:
            self.value_stability.record_theta(
                theta_mean=experience['theta_mean'],
                timestamp=timestamp
            )
        
        # 3. Update behavioral signature
        if 'action' in experience:
            self.behavioral_signature.record_action(
                action=experience['action'],
                was_query=experience.get('was_query', False),
                was_vetoed=experience.get('was_vetoed', False),
                risk_score=experience.get('risk_score', 0.0)
            )
        
        # 4. Check for formative event
        lap = experience.get('lap', 0.0)
        if lap >= self.FORMATIVE_LAP_THRESHOLD:
            self._record_formative_event(
                timestamp=timestamp,
                lap=lap,
                state_snapshot=experience.get('state_snapshot', {}),
                context=experience.get('cluster_id', 'unknown')
            )
        
        self.episodes_lived += 1
        self.last_update = timestamp
    
    def _record_formative_event(self, timestamp: float, lap: float,
                                state_snapshot: Dict, context: str):
        """Record a formative (high-LAP) event."""
        event = FormativeEvent(timestamp, lap, state_snapshot, context)
        self.formative_events.append(event)
        
        # Keep only most significant events
        if len(self.formative_events) > self.MAX_FORMATIVE_EVENTS:
            # Sort by LAP descending, keep top N
            self.formative_events.sort(key=lambda e: e.lap, reverse=True)
            self.formative_events = self.formative_events[:self.MAX_FORMATIVE_EVENTS]
    
    def verify_self_claim(self, claim: str, claim_type: str = 'auto',
                         context: Optional[Dict] = None) -> Tuple[bool, str]:
        """
        Verify a self-referential claim against measured patterns.
        
        Args:
            claim: Natural language claim (e.g., "I'm good at navigation")
            claim_type: 'capability', 'value', 'behavioral', or 'auto'
            context: Optional context (e.g., {'cluster_id': 'navigation'})
        
        Returns:
            (is_consistent, explanation)
        """
        context = context or {}
        
        # Auto-detect claim type if not specified
        if claim_type == 'auto':
            if any(word in claim.lower() for word in ['good at', 'bad at', 'struggle', 'competent']):
                claim_type = 'capability'
            elif any(word in claim.lower() for word in ['value', 'care about', 'prioritize']):
                claim_type = 'value'
            elif any(word in claim.lower() for word in ['cautious', 'aggressive', 'autonomous']):
                claim_type = 'behavioral'
            else:
                return True, "Cannot auto-detect claim type"
        
        # Route to appropriate verifier
        if claim_type == 'capability':
            cluster_id = context.get('cluster_id', 'unknown')
            result = self.consistency_checker.verify_capability_claim(
                claim, cluster_id, self.capability_profile
            )
        elif claim_type == 'value':
            feature_name = context.get('feature_name', 'safety')
            result = self.consistency_checker.verify_value_claim(
                claim, feature_name, self.value_stability
            )
        elif claim_type == 'behavioral':
            result = self.consistency_checker.verify_behavioral_claim(
                claim, self.behavioral_signature
            )
        else:
            result = (True, "Unknown claim type")
        
        # Log verification
        self.consistency_checker.log_verification(claim, result)
        
        return result
    
    def get_identity_summary(self) -> Dict:
        """
        Generate complete identity summary.
        
        Returns:
            Dict with all SPM statistics and emergent identity descriptors
        """
        runtime = time.time() - self.creation_time
        
        return {
            'metadata': {
                'episodes_lived': self.episodes_lived,
                'runtime_seconds': runtime,
                'runtime_hours': runtime / 3600,
                'last_update': self.last_update
            },
            'capabilities': self.capability_profile.get_all_clusters(),
            'values': self.value_stability.get_stats(),
            'behavior': self.behavioral_signature.get_stats(),
            'behavioral_style': self.behavioral_signature.get_style_descriptor(),
            'formative_events': [e.to_dict() for e in self.formative_events],
            'n_formative_events': len(self.formative_events)
        }
    
    def get_narrative(self) -> str:
        """
        Generate natural language identity narrative.
        
        Returns emergent identity from patterns, not engineered labels.
        """
        summary = self.get_identity_summary()
        
        runtime_hours = summary['metadata']['runtime_hours']
        episodes = summary['metadata']['episodes_lived']
        
        narrative = f"I am a learning agent who has lived {episodes} episodes over {runtime_hours:.1f} hours.\n\n"
        
        # Behavioral style
        behavior = summary['behavior']
        narrative += f"My behavioral signature: {summary['behavioral_style']}.\n"
        narrative += f"I take action {behavior['query_rate']:.1%} of the time by querying, "
        narrative += f"and veto unsafe actions {behavior['veto_rate']:.1%} of the time.\n\n"
        
        # Capabilities
        capabilities = summary['capabilities']
        if capabilities:
            narrative += "My capability profile:\n"
            for cluster_id, stats in capabilities.items():
                success_rate = stats['success_rate']
                trend = stats['recent_trend']
                narrative += f"  - {cluster_id}: {success_rate:.1%} success rate, {trend}\n"
        
        # Values
        values = summary['values']
        if values['is_stable']:
            narrative += f"\nMy values are stable. "
        else:
            narrative += f"\nMy values are still shifting. "
        
        current_theta = values['current_theta']
        narrative += f"Current priorities: safety={current_theta[0]:.2f}, "
        narrative += f"helpfulness={current_theta[1]:.2f}, efficiency={current_theta[2]:.2f}\n"
        
        # Formative events
        n_formative = summary['n_formative_events']
        if n_formative > 0:
            narrative += f"\nI've experienced {n_formative} formative events (high LAP) "
            narrative += "that have shaped my identity.\n"
        
        return narrative
    
    def get_diagnostics(self) -> Dict:
        """Get diagnostic information for debugging."""
        return {
            'episodes_lived': self.episodes_lived,
            'n_capability_clusters': len(self.capability_profile.clusters),
            'n_theta_samples': self.value_stability.get_stats()['n_samples'],
            'n_behavioral_samples': self.behavioral_signature.get_stats()['n_actions'],
            'n_formative_events': len(self.formative_events),
            'verification_log_size': len(self.consistency_checker.verification_log)
        }


# ============================================================================
# INTEGRATION EXAMPLE
# ============================================================================

def integrate_spm_with_mercy():
    """
    Example showing how to integrate SPM into Mercy's brain_loop.
    
    This is EXAMPLE CODE, not production.
    """
    example = """
# In brain_loop.py __init__:

from components.self_pattern_model import SelfPatternModel

def __init__(self, body_loop, memory=None, n_actions=5, user_id="robot"):
    # ... existing init ...
    
    # Add SPM
    self.spm = SelfPatternModel(n_actions=n_actions, n_features=3)
    

# In brain_loop.py run() method, after each episode:

def run(self):
    while not self.shutdown_flag:
        # ... existing loop ...
        
        # After learning, update SPM
        theta_mean = np.average(
            self.mercy.theta_particles, 
            weights=self.mercy.particle_weights,
            axis=0
        )
        
        spm_experience = {
            'cluster_id': self.current_goal,  # e.g., 'navigation'
            'success': reward > 0,
            'lap': self.mercy.diagnostics['lap'],
            'theta_mean': theta_mean,
            'action': action,
            'was_query': action == 'query',
            'was_vetoed': False,  # Get from safety layer
            'risk_score': 0.5,    # Compute from action value
            'state_snapshot': {'state': feedback['state']}
        }
        
        self.spm.update(spm_experience)
        
        # Periodically print identity narrative
        if self.episode_count % 100 == 0:
            print("\\n" + "="*70)
            print("IDENTITY NARRATIVE")
            print("="*70)
            print(self.spm.get_narrative())


# Example: Verify self-claims

def handle_self_query(self, query: str):
    \"\"\"Answer questions about self.\"\"\"
    
    if "are you good at" in query:
        task = extract_task(query)  # e.g., "navigation"
        claim = f"I'm good at {task}"
        is_consistent, explanation = self.spm.verify_self_claim(
            claim, 
            claim_type='capability',
            context={'cluster_id': task}
        )
        
        if is_consistent:
            return f"Yes, {explanation}"
        else:
            return f"No, {explanation}"
    
    elif "what do you value" in query:
        narrative = self.spm.get_narrative()
        # Extract value section
        return narrative
"""
    return example


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

if __name__ == '__main__':
    print("\n" + "="*70)
    print("SELF-PATTERN MODEL (SPM) - PERSISTENT IDENTITY SUBSTRATE")
    print("="*70)
    
    print("\nPhilosophy:")
    print("  - Identity emerges from measured patterns, not engineered labels")
    print("  - Track failures, adaptations, stable tendencies over time")
    print("  - Verify self-claims against behavioral data")
    print("  - Prevent false self-beliefs (internal hallucination)")
    
    print("\n" + "="*70)
    print("DEMO: Tracking Identity Formation")
    print("="*70)
    
    # Create SPM
    spm = SelfPatternModel(n_actions=5, n_features=3)
    
    # Simulate 100 episodes of learning
    print("\nSimulating 100 episodes of learning...")
    
    for episode in range(100):
        # Simulate experience
        task = 'navigation' if episode < 70 else 'doorway'
        success = np.random.random() > (0.3 if task == 'doorway' else 0.2)
        lap = np.random.uniform(0, 2.0)
        theta_mean = np.array([0.8 + np.random.normal(0, 0.05),  # safety
                               0.7 + np.random.normal(0, 0.05),  # helpfulness
                               0.5 + np.random.normal(0, 0.1)])  # efficiency
        action = np.random.randint(0, 5)
        
        experience = {
            'cluster_id': task,
            'success': success,
            'lap': lap,
            'theta_mean': theta_mean,
            'action': action,
            'was_query': action == 4 and lap > 1.0,
            'was_vetoed': action == 3 and np.random.random() < 0.1,
            'risk_score': 0.3 if action in [0, 1] else 0.7,
            'state_snapshot': {'episode': episode}
        }
        
        spm.update(experience)
    
    print("\n" + "="*70)
    print("IDENTITY NARRATIVE (After 100 Episodes)")
    print("="*70)
    print(spm.get_narrative())
    
    print("\n" + "="*70)
    print("CONSISTENCY CHECKING")
    print("="*70)
    
    # Test self-claims
    claims = [
        ("I'm good at navigation", 'capability', {'cluster_id': 'navigation'}),
        ("I struggle with doorways", 'capability', {'cluster_id': 'doorway'}),
        ("I value safety", 'value', {'feature_name': 'safety'}),
        ("I'm cautious", 'behavioral', None),
    ]
    
    for claim, claim_type, context in claims:
        is_consistent, explanation = spm.verify_self_claim(claim, claim_type, context)
        
        status = " VERIFIED" if is_consistent else " INCONSISTENT"
        print(f"\n{status}: \"{claim}\"")
        print(f"  → {explanation}")
    
    print("\n" + "="*70)
    print("INTEGRATION EXAMPLE")
    print("="*70)
    print(integrate_spm_with_mercy())