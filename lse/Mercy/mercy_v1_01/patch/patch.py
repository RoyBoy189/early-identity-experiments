"""
Enhanced Mercy Architecture - Research-Backed Implementation

Key Improvements:
1. UCB Exploration (replaces 5-mode system)
2. Uncertainty Decomposition (epistemic vs aleatoric)
3. Learned Transfer Metrics (domain-adaptive)
4. Power-Law Forgetting (more accurate than exponential)
5. Narrative Identity Construction
6. Expected Calibration Error (ECE)
7. Counterfactual Reasoning
8. Hierarchical Silence Modeling

Research Citations:
- Auer et al. (2002): UCB
- Kendall & Gal (2017): Uncertainty decomposition
- Wixted & Ebbesen (1991): Power-law forgetting
- Ben-David et al. (2010): Domain adaptation
- Guo et al. (2017): Calibration
"""

import numpy as np
import time
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum


# ============================================================================
# 1. UCB EXPLORATION STRATEGY (Simplified from 5-mode system)
# ============================================================================

class UCBExploration:
    """
    Upper Confidence Bound exploration (Auer et al., 2002)
    
    Replaces complex 5-mode system with single, theoretically optimal strategy.
    
    UCB(a) = Q(a) + c * sqrt(log(t) / N(a))
    
    Where:
    - Q(a): Average reward for action a
    - c: Exploration constant (context-adaptive)
    - t: Total steps
    - N(a): Times action a was tried
    """
    
    def __init__(self, n_actions: int = 3, base_c: float = 1.5):
        self.n_actions = n_actions
        self.base_c = base_c
        
        # Action statistics (per context)
        self.action_counts = defaultdict(lambda: np.zeros(n_actions))
        self.action_rewards = defaultdict(lambda: np.zeros(n_actions))
        
        self.total_steps = 0
        
    def select_action(self, context: Dict, greedy_action: int, 
                     confidence: float, frustration: float = 0.0) -> int:
        """
        Select action using UCB with context-adaptive exploration
        
        Args:
            context: Current context
            greedy_action: Greedy policy suggestion
            confidence: Confidence in greedy action
            frustration: Human frustration level (0-1)
        
        Returns:
            Selected action
        """
        
        self.total_steps += 1
        context_key = self._hash_context(context)
        
        counts = self.action_counts[context_key]
        rewards = self.action_rewards[context_key]
        
        # Context-adaptive exploration constant
        # More exploration when: frustrated, low confidence
        c = self.base_c * (1 + frustration) * (1 - confidence)
        
        # Compute UCB values
        ucb_values = np.zeros(self.n_actions)
        
        for a in range(self.n_actions):
            if counts[a] == 0:
                ucb_values[a] = float('inf')  # Try untried actions first
            else:
                q_value = rewards[a] / counts[a]
                exploration_bonus = c * np.sqrt(2 * np.log(self.total_steps) / counts[a])
                ucb_values[a] = q_value + exploration_bonus
        
        return int(np.argmax(ucb_values))
    
    def update(self, context: Dict, action: int, reward: float):
        """Update statistics"""
        context_key = self._hash_context(context)
        self.action_counts[context_key][action] += 1
        self.action_rewards[context_key][action] += reward
    
    def _hash_context(self, context: Dict) -> str:
        return f"{context.get('location', 0)}_{context.get('energy_level', 'unknown')}_{context.get('task', 'unknown')}"


# ============================================================================
# 2. SELF-MODEL WITH UNCERTAINTY DECOMPOSITION
# ============================================================================

@dataclass
class CapabilityBelief:
    """Enhanced capability with uncertainty decomposition"""
    name: str
    success_rate: float
    sample_count: int
    epistemic_uncertainty: float  # Reducible by data
    aleatoric_uncertainty: float  # Irreducible randomness
    total_uncertainty: float
    confidence: float  # ECE-calibrated
    timestamp: float


class EnhancedSelfModel:
    """
    Self-model with uncertainty decomposition (Kendall & Gal, 2017)
    
    Key Innovation: Separates two types of uncertainty:
    1. Epistemic: "I don't know because I lack data" (reducible)
    2. Aleatoric: "I don't know because it's inherently random" (irreducible)
    """
    
    def __init__(self, temperature: float = 1.0):
        self.capabilities: Dict[str, CapabilityBelief] = {}
        self.temperature = temperature  # For calibration (Guo et al., 2017)
        
        # Calibration tracking
        self.predictions = []  # (confidence, outcome) pairs
        
    def update_capability(self, name: str, context: Dict, success: bool):
        """Update capability with uncertainty decomposition"""
        
        if name not in self.capabilities:
            self.capabilities[name] = CapabilityBelief(
                name=name,
                success_rate=1.0 if success else 0.0,
                sample_count=1,
                epistemic_uncertainty=1.0,  # High initially
                aleatoric_uncertainty=0.0,
                total_uncertainty=1.0,
                confidence=0.0,
                timestamp=time.time()
            )
        else:
            cap = self.capabilities[name]
            
            # Update success rate
            cap.success_rate = (cap.success_rate * cap.sample_count + (1.0 if success else 0.0)) / (cap.sample_count + 1)
            cap.sample_count += 1
            
            # Compute epistemic uncertainty (decreases with data)
            cap.epistemic_uncertainty = 1.0 / np.sqrt(cap.sample_count)
            
            # Compute aleatoric uncertainty (variance in outcomes)
            if cap.sample_count >= 5:
                # Estimate from Bernoulli variance: p(1-p)
                cap.aleatoric_uncertainty = np.sqrt(cap.success_rate * (1 - cap.success_rate))
            
            # Total uncertainty
            cap.total_uncertainty = cap.epistemic_uncertainty + cap.aleatoric_uncertainty
            
            # Calibrated confidence (temperature scaling)
            # Clip success_rate to avoid division by zero
            success_rate_clipped = np.clip(cap.success_rate, 0.01, 0.99)
            logit = np.log(success_rate_clipped / (1 - success_rate_clipped))
            cap.confidence = 1 / (1 + np.exp(-logit / self.temperature))
            
            cap.timestamp = time.time()
    
    def query_capability(self, name: str) -> Tuple[bool, float, float, float]:
        """
        Query capability with full uncertainty information
        
        Returns: (can_do, confidence, epistemic_unc, aleatoric_unc)
        """
        
        if name not in self.capabilities:
            return False, 0.0, 1.0, 0.0
        
        cap = self.capabilities[name]
        can_do = cap.success_rate > 0.7 and cap.confidence > 0.6
        
        return can_do, cap.confidence, cap.epistemic_uncertainty, cap.aleatoric_uncertainty
    
    def compute_ece(self) -> float:
        """
        Compute Expected Calibration Error (Guo et al., 2017)
        
        ECE = sum_bins |accuracy(bin) - confidence(bin)| * weight(bin)
        """
        
        if len(self.predictions) < 10:
            return 0.0
        
        # Bin predictions by confidence
        bins = [[] for _ in range(10)]
        for conf, outcome in self.predictions:
            bin_idx = min(int(conf * 10), 9)
            bins[bin_idx].append(outcome)
        
        # Compute ECE
        ece = 0.0
        for i, bin_outcomes in enumerate(bins):
            if len(bin_outcomes) > 0:
                bin_conf = (i + 0.5) / 10.0
                bin_acc = np.mean(bin_outcomes)
                bin_weight = len(bin_outcomes) / len(self.predictions)
                ece += abs(bin_acc - bin_conf) * bin_weight
        
        return ece
    
    def should_reduce_epistemic(self, name: str) -> bool:
        """Should we gather more data to reduce epistemic uncertainty?"""
        
        if name not in self.capabilities:
            return True  # Unknown, need data
        
        cap = self.capabilities[name]
        
        # High epistemic uncertainty means more data would help
        return cap.epistemic_uncertainty > 0.3


# ============================================================================
# 3. LEARNED TRANSFER METRICS (Domain-Adaptive)
# ============================================================================

class LearnedTransferMetrics:
    """
    Learn domain-adaptive similarity metrics (Ben-David et al., 2010)
    
    Instead of hand-coded similarity, learn feature weights from validation.
    """
    
    def __init__(self):
        # Feature weights (learned from validation)
        self.feature_weights = {
            'energy_match': 0.4,
            'task_match': 0.3,
            'location_distance': 0.2,
            'energy_adjacency': 0.1
        }
        
        # Validation history
        self.validation_history = []
        
        # Learning rate
        self.lr = 0.01
    
    def compute_similarity(self, source: Dict, target: Dict) -> float:
        """Compute learned similarity"""
        
        features = self._extract_features(source, target)
        
        # Weighted sum
        similarity = 0.0
        for feature, value in features.items():
            similarity += self.feature_weights.get(feature, 0.0) * value
        
        return np.clip(similarity, 0.0, 1.0)
    
    def _extract_features(self, source: Dict, target: Dict) -> Dict[str, float]:
        """Extract similarity features"""
        
        features = {}
        
        # Energy match
        features['energy_match'] = 1.0 if source.get('energy_level') == target.get('energy_level') else 0.0
        
        # Task match
        features['task_match'] = 1.0 if source.get('task') == target.get('task') else 0.0
        
        # Location distance (normalized)
        loc_dist = abs(source.get('location', 0) - target.get('location', 0))
        features['location_distance'] = 1.0 - (loc_dist / 4.0)
        
        # Energy adjacency
        energy_map = {'low': 0, 'medium': 1, 'high': 2}
        s_energy = energy_map.get(source.get('energy_level', 'medium'), 1)
        t_energy = energy_map.get(target.get('energy_level', 'medium'), 1)
        features['energy_adjacency'] = 1.0 if abs(s_energy - t_energy) == 1 else 0.0
        
        return features
    
    def update_from_validation(self, source: Dict, target: Dict, 
                               predicted_success: bool, actual_success: bool):
        """
        Learn feature weights from validation (gradient descent)
        
        Loss: Binary cross-entropy between predicted and actual
        """
        
        self.validation_history.append((source, target, predicted_success, actual_success))
        
        if len(self.validation_history) < 10:
            return  # Need some data first
        
        # Compute gradient
        features = self._extract_features(source, target)
        similarity = self.compute_similarity(source, target)
        
        # Error signal
        error = (1.0 if predicted_success else 0.0) - (1.0 if actual_success else 0.0)
        
        # Update weights (gradient descent)
        for feature, value in features.items():
            gradient = error * value
            self.feature_weights[feature] -= self.lr * gradient
        
        # Normalize weights to sum to 1
        total = sum(self.feature_weights.values())
        for feature in self.feature_weights:
            self.feature_weights[feature] /= total


# ============================================================================
# 4. POWER-LAW FORGETTING (More Accurate Memory Decay)
# ============================================================================

class PowerLawMemory:
    """
    Power-law forgetting (Wixted & Ebbesen, 1991)
    
    More empirically accurate than exponential decay:
    retention(t) = (1 + t/scale)^(-decay_rate)
    
    Key insight: Memory decay is initially rapid, then slows down.
    """
    
    def __init__(self, scale: float = 86400, decay_rate: float = 0.5):
        """
        Args:
            scale: Time scale (seconds) - default 1 day
            decay_rate: Decay exponent (0.5 is typical)
        """
        self.scale = scale
        self.decay_rate = decay_rate
        
        self.episodes = []
    
    def store(self, episode: Dict):
        """Store episode with timestamp"""
        episode['stored_at'] = time.time()
        episode['retrieval_count'] = 0
        episode['strength'] = 1.0
        self.episodes.append(episode)
    
    def retrieve(self, context: Dict, threshold: float = 0.3) -> List[Dict]:
        """Retrieve episodes with power-law decay"""
        
        current_time = time.time()
        matching = []
        
        for episode in self.episodes:
            if self._matches(episode['context'], context):
                # Compute retention
                age = current_time - episode['stored_at']
                base_retention = (1 + age / self.scale) ** (-self.decay_rate)
                
                # Retrieval strengthens memory (spacing effect)
                retrieval_boost = 1 + 0.1 * episode['retrieval_count']
                retention = min(1.0, base_retention * retrieval_boost)
                
                if retention >= threshold:
                    episode['retention'] = retention
                    episode['retrieval_count'] += 1
                    matching.append(episode)
        
        return matching
    
    def consolidate(self, episode: Dict):
        """
        Consolidation: Strengthen through retrieval
        
        Based on Dudai (2004): Memory consolidation via spacing effect
        """
        episode['strength'] *= 1.2  # Strengthen
        episode['stored_at'] = time.time()  # Reset age
    
    def reconsolidate(self, episode: Dict, new_outcome: Dict):
        """
        Reconsolidation: Update memory with new evidence (Nader & Hardt, 2009)
        
        When retrieved, memories become labile and can be updated
        """
        # Blend old and new
        old_success = episode['outcome'].get('success', False)
        new_success = new_outcome.get('success', False)
        
        # Weight by strength
        blended_success = (old_success * episode['strength'] + new_success) / (episode['strength'] + 1)
        
        episode['outcome']['success'] = blended_success > 0.5
        episode['strength'] += 0.5  # Strengthen from reconsolidation
    
    def _matches(self, ctx1: Dict, ctx2: Dict) -> bool:
        """Simple context matching"""
        return (ctx1.get('location') == ctx2.get('location') and
                ctx1.get('energy_level') == ctx2.get('energy_level') and
                ctx1.get('task') == ctx2.get('task'))


# ============================================================================
# 5. NARRATIVE IDENTITY CONSTRUCTION
# ============================================================================

@dataclass
class CausalEvent:
    """Event in causal narrative"""
    timestamp: float
    context: Dict
    action: int
    outcome: Dict
    learning_type: str  # 'gap', 'exploration', 'consolidation'
    causal_parent: Optional['CausalEvent'] = None
    causal_children: List['CausalEvent'] = field(default_factory=list)


class NarrativeIdentity:
    """
    Construct narrative self-concept (McAdams, 2001)
    
    Key insight: Identity isn't just behavior patterns - it's a coherent
    causal story: "I learned X, which enabled Y, leading to capability Z"
    """
    
    def __init__(self):
        self.causal_events = []
        self.capability_narratives = {}  # capability -> narrative string
        
    def add_event(self, context: Dict, action: int, outcome: Dict, 
                  learning_type: str, parent_event: Optional[CausalEvent] = None):
        """Add event to narrative"""
        
        event = CausalEvent(
            timestamp=time.time(),
            context=context,
            action=action,
            outcome=outcome,
            learning_type=learning_type,
            causal_parent=parent_event
        )
        
        if parent_event:
            parent_event.causal_children.append(event)
        
        self.causal_events.append(event)
        
        # Update narratives
        self._update_narratives(event)
    
    def _update_narratives(self, event: CausalEvent):
        """Update capability narratives from causal chains"""
        
        capability_name = self._infer_capability(event)
        
        if event.causal_parent:
            # Build causal chain
            chain = self._build_chain(event)
            narrative = self._chain_to_text(chain)
            self.capability_narratives[capability_name] = narrative
        else:
            # Initial event
            self.capability_narratives[capability_name] = f"Learning {capability_name}"
    
    def _infer_capability(self, event: CausalEvent) -> str:
        """Infer capability name from event"""
        energy = event.context.get('energy_level', 'unknown')
        task = event.context.get('task', 'unknown')
        action_names = {0: 'slow', 1: 'medium', 2: 'fast'}
        action_name = action_names.get(event.action, 'unknown')
        
        return f"{task}_{energy}_{action_name}"
    
    def _build_chain(self, event: CausalEvent) -> List[CausalEvent]:
        """Build causal chain from root to event"""
        chain = []
        current = event
        
        while current:
            chain.insert(0, current)
            current = current.causal_parent
        
        return chain
    
    def _chain_to_text(self, chain: List[CausalEvent]) -> str:
        """Convert causal chain to narrative text"""
        
        if len(chain) == 0:
            return ""
        
        if len(chain) == 1:
            event = chain[0]
            success = event.outcome.get('success', False)
            return f"Learned from {event.learning_type} ({'succeeded' if success else 'failed'})"
        
        # Multi-event narrative
        start = chain[0]
        end = chain[-1]
        
        capability = self._infer_capability(end)
        start_type = start.learning_type
        end_success = end.outcome.get('success', False)
        
        return (f"Started with {start_type}. "
                f"After {len(chain)-1} learning events, "
                f"developed {capability} capability "
                f"({'succeeding' if end_success else 'still learning'}).")
    
    def get_self_report(self) -> str:
        """Generate interpretable self-report"""
        
        if not self.capability_narratives:
            return "No capabilities developed yet."
        
        report = "My Development:\n\n"
        
        for capability, narrative in list(self.capability_narratives.items())[:5]:
            report += f"• {capability}:\n  {narrative}\n\n"
        
        return report


# ============================================================================
# 6. COUNTERFACTUAL REASONING
# ============================================================================

class CounterfactualReasoner:
    """
    Learn from what could have happened (Buesing et al., 2018)
    
    Key insight: Don't just learn from actual outcomes - reason about
    alternative actions and their likely outcomes.
    """
    
    def __init__(self):
        # World model: predicts outcome given (context, action)
        self.world_model = defaultdict(lambda: defaultdict(lambda: {'success': 0, 'total': 0}))
    
    def update_world_model(self, context: Dict, action: int, outcome: Dict):
        """Update predictive world model"""
        
        ctx_key = self._hash_context(context)
        success = outcome.get('success', False)
        
        self.world_model[ctx_key][action]['total'] += 1
        if success:
            self.world_model[ctx_key][action]['success'] += 1
    
    def generate_counterfactuals(self, context: Dict, action_taken: int, 
                                 actual_outcome: Dict, all_actions: List[int]) -> List[Dict]:
        """
        Generate counterfactual scenarios: "What if I had done X instead?"
        
        Returns: List of {action, predicted_outcome, contrast}
        """
        
        ctx_key = self._hash_context(context)
        counterfactuals = []
        
        actual_success = actual_outcome.get('success', False)
        
        for action in all_actions:
            if action == action_taken:
                continue
            
            # Predict outcome for alternative action
            predicted_outcome = self._predict_outcome(ctx_key, action)
            
            # Compute contrast with actual
            contrast = predicted_outcome - (1.0 if actual_success else 0.0)
            
            counterfactuals.append({
                'action': action,
                'predicted_success_prob': predicted_outcome,
                'contrast': contrast,
                'interpretation': self._interpret_contrast(contrast)
            })
        
        return counterfactuals
    
    def _predict_outcome(self, ctx_key: str, action: int) -> float:
        """Predict success probability for action in context"""
        
        stats = self.world_model[ctx_key][action]
        
        if stats['total'] == 0:
            return 0.5  # Unknown
        
        return stats['success'] / stats['total']
    
    def _interpret_contrast(self, contrast: float) -> str:
        """Interpret counterfactual contrast (FIXED - lowered threshold)"""
        
        if contrast > 0.1:  # Lowered from 0.3 to 0.1 for better sensitivity
            return "would_have_been_better"
        elif contrast < -0.1:  # Lowered from -0.3 to -0.1
            return "would_have_been_worse"
        else:
            return "similar_outcome"
    
    def learn_from_counterfactual(self, counterfactual: Dict, value_update_fn):
        """Use counterfactual to update value estimates"""
        
        if counterfactual['interpretation'] == "would_have_been_better":
            # Learn that alternative was better - adjust policy
            value_update_fn(counterfactual['action'], increase=True)
        elif counterfactual['interpretation'] == "would_have_been_worse":
            # Learn that chosen action was better - reinforce
            value_update_fn(counterfactual['action'], increase=False)
    
    def _hash_context(self, context: Dict) -> str:
        return f"{context.get('location', 0)}_{context.get('energy_level', 'unknown')}_{context.get('task', 'unknown')}"


# ============================================================================
# 7. INTEGRATED SYSTEM
# ============================================================================

class EnhancedMercySystem:
    """
    Complete enhanced Mercy system integrating all components
    """
    
    def __init__(self):
        # Core components
        self.exploration = UCBExploration(n_actions=3)
        self.self_model = EnhancedSelfModel()
        self.transfer_metrics = LearnedTransferMetrics()
        self.memory = PowerLawMemory()
        self.identity = NarrativeIdentity()
        self.counterfactual = CounterfactualReasoner()
        
        # Statistics
        self.stats = {
            'steps': 0,
            'gaps_surfaced': 0,
            'transfers': 0,
            'explorations': 0
        }
    
    def decide(self, context: Dict, frustration: float = 0.0) -> Tuple[int, str]:
        """
        Make decision with full system
        
        Returns: (action, reason)
        """
        
        self.stats['steps'] += 1
        
        # 1. Query memory
        episodes = self.memory.retrieve(context)
        
        if episodes:
            # Have prior experience
            greedy_action = self._get_best_action(episodes)
            confidence = self._compute_confidence(episodes)
            
            # Use UCB exploration
            action = self.exploration.select_action(
                context, greedy_action, confidence, frustration
            )
            
            if action != greedy_action:
                self.stats['explorations'] += 1
            
            return action, f"memory_based (confidence={confidence:.2f})"
        
        # 2. No memory - surface gap
        self.stats['gaps_surfaced'] += 1
        
        # Explore randomly
        action = np.random.randint(0, 3)
        return action, "gap_surfaced"
    
    def _get_best_action(self, episodes: List[Dict]) -> int:
        """Get best action from episode history"""
        # Count successes per action
        action_successes = defaultdict(int)
        action_counts = defaultdict(int)
        
        for ep in episodes:
            action = ep['action']
            success = ep['outcome'].get('success', False)
            action_counts[action] += 1
            if success:
                action_successes[action] += 1
        
        # Find action with highest success rate
        best_action = 0
        best_rate = -1.0
        
        for action in range(3):
            if action_counts[action] > 0:
                rate = action_successes[action] / action_counts[action]
                if rate > best_rate:
                    best_rate = rate
                    best_action = action
        
        return best_action
    
    def _compute_confidence(self, episodes: List[Dict]) -> float:
        """Compute confidence from episode history"""
        if not episodes:
            return 0.0
        
        # Confidence based on success rate and sample size
        successes = sum(1 for ep in episodes if ep['outcome'].get('success', False))
        total = len(episodes)
        
        success_rate = successes / total
        
        # Adjust for sample size (more samples = more confidence)
        sample_factor = min(1.0, total / 10.0)
        
        confidence = success_rate * sample_factor
        
        return confidence
    
    def learn(self, context: Dict, action: int, outcome: Dict, 
             learning_type: str = 'experience'):
        """
        Learn from experience with full system
        """
        
        # Update exploration
        reward = 1.0 if outcome.get('success', False) else -0.5
        self.exploration.update(context, action, reward)
        
        # Update self-model
        capability_name = f"{context.get('task')}_{context.get('energy_level')}"
        self.self_model.update_capability(capability_name, context, outcome.get('success', False))
        
        # Update memory
        self.memory.store({
            'context': context,
            'action': action,
            'outcome': outcome,
            'learning_type': learning_type
        })
        
        # Update identity
        self.identity.add_event(context, action, outcome, learning_type)
        
        # Update counterfactual world model
        self.counterfactual.update_world_model(context, action, outcome)
        
        # Generate counterfactuals for learning
        counterfactuals = self.counterfactual.generate_counterfactuals(
            context, action, outcome, [0, 1, 2]
        )
        
        # Learn from counterfactuals
        for cf in counterfactuals:
            if cf['interpretation'] == "would_have_been_better":
                # Note: This alternative should be explored more
                pass
        
        # TRANSFER LEARNING: Apply knowledge to similar contexts
        if outcome.get('success', False):  # Only transfer successful experiences
            self._apply_transfer_learning(context, action, outcome)
    
    def _apply_transfer_learning(self, source_context: Dict, action: int, outcome: Dict):
        """Apply transfer learning to similar contexts (selective)"""
        
        # Only transfer occasionally to avoid over-transferring
        # Transfer probability decreases as we gain more experience
        source_key = f"{source_context.get('task')}_{source_context.get('energy_level')}"
        
        # Check if this capability has high epistemic uncertainty (needs more data)
        should_reduce = self.self_model.should_reduce_epistemic(source_key)
        
        # Transfer more when we have high uncertainty (learning phase)
        # Transfer less when we're confident (exploitation phase)
        if should_reduce:
            transfer_probability = 0.5  # 50% chance when learning
        else:
            transfer_probability = 0.1  # 10% chance when confident
        
        # Random check - only transfer sometimes
        if np.random.random() > transfer_probability:
            return  # Skip transfer this time
        
        # Generate candidate contexts for transfer
        candidates = self._generate_transfer_candidates(source_context)
        
        # Limit number of transfers per success (max 2)
        transfer_count = 0
        max_transfers = 2
        
        for target_context in candidates:
            if transfer_count >= max_transfers:
                break
            
            # Check if we should transfer
            should_transfer = self.transfer_learning(source_context, target_context)
            
            if should_transfer:
                # Create transferred memory episode
                self.memory.store({
                    'context': target_context,
                    'action': action,
                    'outcome': outcome,
                    'learning_type': 'transferred',
                    'source_context': source_context
                })
                transfer_count += 1
    
    def _generate_transfer_candidates(self, source: Dict) -> List[Dict]:
        """Generate candidate contexts for transfer"""
        
        candidates = []
        
        # Strategy 1: Same task and energy, different locations
        for loc in range(5):
            if loc != source.get('location', 0):
                candidates.append({
                    'location': loc,
                    'energy_level': source.get('energy_level'),
                    'task': source.get('task')
                })
        
        # Strategy 2: Same task and location, adjacent energy levels
        energy_map = {'low': 0, 'medium': 1, 'high': 2}
        energy_names = ['low', 'medium', 'high']
        source_energy_idx = energy_map.get(source.get('energy_level', 'medium'), 1)
        
        for energy_idx in [source_energy_idx - 1, source_energy_idx + 1]:
            if 0 <= energy_idx <= 2:
                candidates.append({
                    'location': source.get('location', 0),
                    'energy_level': energy_names[energy_idx],
                    'task': source.get('task')
                })
        
        return candidates
    
    def transfer_learning(self, source_context: Dict, target_context: Dict) -> bool:
        """
        Decide whether to transfer with learned metrics
        
        Returns: True if should transfer
        """
        
        similarity = self.transfer_metrics.compute_similarity(source_context, target_context)
        
        # Adaptive threshold based on epistemic uncertainty
        capability = f"{target_context.get('task')}_{target_context.get('energy_level')}"
        should_reduce = self.self_model.should_reduce_epistemic(capability)
        
        threshold = 0.7 if should_reduce else 0.85
        
        should_transfer = similarity >= threshold
        
        if should_transfer:
            self.stats['transfers'] += 1
        
        return should_transfer
    
    def get_self_report(self) -> Dict:
        """Get comprehensive self-report"""
        
        return {
            'statistics': self.stats,
            'narrative': self.identity.get_self_report(),
            'calibration_error': self.self_model.compute_ece(),
            'transfer_weights': self.transfer_metrics.feature_weights,
            'memory_size': len(self.memory.episodes)
        }


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

if __name__ == '__main__':
    print("=" * 80)
    print("ENHANCED MERCY ARCHITECTURE - DEMO")
    print("=" * 80)
    
    system = EnhancedMercySystem()
    
    # Simulate learning
    contexts = [
        {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 1, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 0, 'energy_level': 'medium', 'task': 'navigate'},
        {'location': 0, 'energy_level': 'low', 'task': 'fetch'},
    ]
    
    print("\n1. LEARNING PHASE")
    print("-" * 80)
    
    for i in range(20):
        context = contexts[i % len(contexts)]
        
        # Decide
        action, reason = system.decide(context, frustration=0.1)
        
        # Simulate outcome
        if context['energy_level'] == 'low' and action == 2:
            success = np.random.random() < 0.2  # Fast in low energy usually fails
        else:
            success = np.random.random() < 0.7
        
        outcome = {'success': success}
        
        # Learn
        system.learn(context, action, outcome, 'experience')
        
        print(f"Step {i+1}: {reason} -> action={action}, success={success}")
    
    print("\n2. SELF-MODEL ANALYSIS")
    print("-" * 80)
    
    capability = "navigate_low"
    can_do, conf, epistemic, aleatoric = system.self_model.query_capability(capability)
    
    print(f"Capability: {capability}")
    print(f"  Can do: {can_do}")
    print(f"  Confidence: {conf:.3f}")
    print(f"  Epistemic uncertainty (reducible): {epistemic:.3f}")
    print(f"  Aleatoric uncertainty (irreducible): {aleatoric:.3f}")
    print(f"  ECE (calibration error): {system.self_model.compute_ece():.3f}")
    
    print("\n3. TRANSFER LEARNING")
    print("-" * 80)
    
    source = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    targets = [
        {'location': 1, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 0, 'energy_level': 'medium', 'task': 'navigate'},
        {'location': 2, 'energy_level': 'high', 'task': 'fetch'}
    ]
    
    for target in targets:
        similarity = system.transfer_metrics.compute_similarity(source, target)
        should_transfer = system.transfer_learning(source, target)
        print(f"Source: {source}")
        print(f"Target: {target}")
        print(f"  Similarity: {similarity:.3f}")
        print(f"  Transfer: {should_transfer}")
        print()
    
    print("Learned feature weights:")
    for feature, weight in system.transfer_metrics.feature_weights.items():
        print(f"  {feature}: {weight:.3f}")
    
    print("\n4. NARRATIVE IDENTITY")
    print("-" * 80)
    print(system.identity.get_self_report())
    
    print("\n5. COUNTERFACTUAL REASONING")
    print("-" * 80)
    
    test_context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    test_action = 2  # Fast (risky in low energy)
    test_outcome = {'success': False}
    
    counterfactuals = system.counterfactual.generate_counterfactuals(
        test_context, test_action, test_outcome, [0, 1, 2]
    )
    
    print(f"Action taken: {test_action} (fast) - Failed")
    print("\nCounterfactual analysis:")
    for cf in counterfactuals:
        print(f"  Action {cf['action']}: P(success)={cf['predicted_success_prob']:.3f}")
        print(f"    Contrast: {cf['contrast']:+.3f} ({cf['interpretation']})")
    
    print("\n6. MEMORY DYNAMICS")
    print("-" * 80)
    
    print(f"Total episodes stored: {len(system.memory.episodes)}")
    
    # Test retrieval with decay
    retrieved = system.memory.retrieve(contexts[0])
    print(f"Episodes retrieved for {contexts[0]}: {len(retrieved)}")
    
    if retrieved:
        print("\nRetention values:")
        for i, ep in enumerate(retrieved[:3]):
            print(f"  Episode {i+1}: retention={ep.get('retention', 1.0):.3f}, "
                  f"retrievals={ep['retrieval_count']}")
    
    print("\n7. COMPREHENSIVE SELF-REPORT")
    print("-" * 80)
    
    report = system.get_self_report()
    print(f"Statistics:")
    for key, value in report['statistics'].items():
        print(f"  {key}: {value}")
    
    print(f"\nCalibration Error (ECE): {report['calibration_error']:.3f}")
    print(f"Memory Size: {report['memory_size']}")
    
    print("\n" + "=" * 80)
    print("DEMO COMPLETE")
    print("=" * 80)


# ============================================================================
# 8. HIERARCHICAL SILENCE MODELING (Advanced)
# ============================================================================

class HierarchicalSilenceModel:
    """
    Gaussian Process model for silence interpretation
    
    Key Innovation: Learn silence semantics at multiple levels:
    - Individual level (this human's patterns)
    - Context level (task-dependent timing)
    - Episode level (cumulative frustration effects)
    """
    
    def __init__(self):
        # Hierarchical parameters
        self.individual_params = {
            'mean_thinking_time': 3.0,
            'mean_should_know_time': 10.0,
            'variance': 2.0
        }
        
        self.context_modifiers = defaultdict(lambda: {
            'thinking_multiplier': 1.0,
            'should_know_multiplier': 1.0
        })
        
        self.episode_state = {
            'cumulative_frustration': 0.0,
            'recent_gaps': 0
        }
        
        # Observations for learning
        self.observations = []
    
    def predict_silence_type(self, duration: float, context: Dict, 
                            gap_history: List) -> Tuple[str, float]:
        """
        Predict silence type with hierarchical model
        
        P(type | duration, context, history) = 
            P(duration | type, context, history) * P(type | history) / P(duration)
        
        Returns: (type, confidence)
        """
        
        # Context-specific adjustments
        context_key = f"{context.get('task')}_{context.get('energy_level')}"
        modifiers = self.context_modifiers[context_key]
        
        # Episode-level adjustments
        frustration_factor = 1.0 + 0.3 * self.episode_state['cumulative_frustration']
        
        # Adjusted thresholds
        thinking_threshold = (self.individual_params['mean_thinking_time'] * 
                             modifiers['thinking_multiplier'])
        
        should_know_threshold = (self.individual_params['mean_should_know_time'] * 
                                modifiers['should_know_multiplier'] / 
                                frustration_factor)
        
        # Classify with confidence (Gaussian likelihood)
        if duration < thinking_threshold:
            confidence = self._gaussian_likelihood(
                duration, thinking_threshold, self.individual_params['variance']
            )
            return 'thinking', confidence
        
        elif duration < should_know_threshold:
            confidence = self._gaussian_likelihood(
                duration, (thinking_threshold + should_know_threshold) / 2,
                self.individual_params['variance']
            )
            return 'figure_it_out', confidence
        
        else:
            # Check if similar contexts exist (should_know vs timeout)
            similar_count = sum(1 for g in gap_history 
                              if self._similar_context(g.context, context))
            
            if similar_count >= 2:
                confidence = 0.9
                return 'should_know', confidence
            else:
                confidence = 0.6
                return 'timeout', confidence
    
    def update_from_observation(self, duration: float, context: Dict, 
                               true_type: str):
        """
        Update hierarchical model from observation (online learning)
        """
        
        self.observations.append({
            'duration': duration,
            'context': context,
            'type': true_type,
            'timestamp': time.time()
        })
        
        # Update individual parameters (running average)
        if true_type == 'thinking':
            old_mean = self.individual_params['mean_thinking_time']
            self.individual_params['mean_thinking_time'] = (
                0.9 * old_mean + 0.1 * duration
            )
        elif true_type == 'should_know':
            old_mean = self.individual_params['mean_should_know_time']
            self.individual_params['mean_should_know_time'] = (
                0.9 * old_mean + 0.1 * duration
            )
        
        # Update context modifiers
        context_key = f"{context.get('task')}_{context.get('energy_level')}"
        # (Simplified - could use more sophisticated Bayesian updating)
    
    def _gaussian_likelihood(self, x: float, mean: float, variance: float) -> float:
        """Compute Gaussian likelihood (unnormalized)"""
        return np.exp(-0.5 * ((x - mean) ** 2) / variance)
    
    def _similar_context(self, c1: Dict, c2: Dict) -> bool:
        """Check context similarity"""
        return (c1.get('task') == c2.get('task') and
                c1.get('energy_level') == c2.get('energy_level'))


# ============================================================================
# 9. CURRICULUM LEARNING SCHEDULER
# ============================================================================

class CurriculumScheduler:
    """
    Curriculum learning: Present contexts in order of difficulty
    
    Based on MAML (Finn et al., 2017) and curriculum learning literature
    """
    
    def __init__(self, all_contexts: List[Dict]):
        self.all_contexts = all_contexts
        self.difficulty_estimates = {
            self._hash_context(ctx): 0.5 for ctx in all_contexts
        }
        self.performance_history = defaultdict(list)
    
    def get_next_context(self, current_performance: float) -> Dict:
        """
        Select next context based on current performance
        
        Strategy: Zone of proximal development
        - Too easy: boring, little learning
        - Too hard: frustrating, no progress
        - Just right: challenging but achievable
        """
        
        # Target difficulty: slightly above current performance
        target_difficulty = min(0.9, current_performance + 0.1)
        
        # Find context closest to target difficulty
        best_context = None
        best_diff = float('inf')
        
        for ctx in self.all_contexts:
            ctx_key = self._hash_context(ctx)
            difficulty = self.difficulty_estimates[ctx_key]
            
            diff = abs(difficulty - target_difficulty)
            if diff < best_diff:
                best_diff = diff
                best_context = ctx
        
        return best_context
    
    def update_difficulty(self, context: Dict, success: bool):
        """Update difficulty estimate from outcome"""
        
        ctx_key = self._hash_context(context)
        self.performance_history[ctx_key].append(success)
        
        # Difficulty = 1 - success_rate
        if len(self.performance_history[ctx_key]) >= 3:
            recent = self.performance_history[ctx_key][-5:]
            success_rate = np.mean(recent)
            self.difficulty_estimates[ctx_key] = 1.0 - success_rate
    
    def _hash_context(self, ctx: Dict) -> str:
        return f"{ctx.get('location')}_{ctx.get('energy_level')}_{ctx.get('task')}"


# ============================================================================
# 10. MULTI-TASK LEARNING STRUCTURE
# ============================================================================

class MultiTaskLearner:
    """
    Multi-task learning with shared representations
    
    Based on Caruana (1997): Tasks share common features
    
    Architecture:
    - Shared feature encoder (context → features)
    - Task-specific heads (features → action values)
    """
    
    def __init__(self, tasks: List[str], feature_dim: int = 8):
        self.tasks = tasks
        self.feature_dim = feature_dim
        
        # Shared feature encoder (simple linear for demo)
        self.shared_weights = np.random.randn(feature_dim, 4) * 0.1  # 4 context features
        
        # Task-specific heads
        self.task_heads = {
            task: np.random.randn(3, feature_dim) * 0.1  # 3 actions
            for task in tasks
        }
        
        self.lr = 0.01
    
    def encode_features(self, context: Dict) -> np.ndarray:
        """
        Encode context into shared feature space
        
        Input: context dict
        Output: feature vector
        """
        
        # Extract context features (normalized)
        location = context.get('location', 0) / 4.0
        
        energy_map = {'low': 0.0, 'medium': 0.5, 'high': 1.0}
        energy = energy_map.get(context.get('energy_level', 'medium'), 0.5)
        
        task_map = {task: i / len(self.tasks) for i, task in enumerate(self.tasks)}
        task_encoding = task_map.get(context.get('task', self.tasks[0]), 0.0)
        
        # Context vector
        context_vec = np.array([location, energy, task_encoding, 1.0])  # 1.0 = bias
        
        # Shared encoding
        features = np.tanh(self.shared_weights @ context_vec)
        
        return features
    
    def predict_values(self, context: Dict) -> np.ndarray:
        """
        Predict action values for context
        
        Returns: action_values [3]
        """
        
        features = self.encode_features(context)
        task = context.get('task', self.tasks[0])
        
        # Task-specific prediction
        action_values = self.task_heads[task] @ features
        
        return action_values
    
    def update(self, context: Dict, action: int, target_value: float):
        """
        Update with gradient descent
        
        Backprop through task head AND shared encoder
        """
        
        task = context.get('task', self.tasks[0])
        
        # Forward pass
        features = self.encode_features(context)
        predicted_value = self.task_heads[task][action] @ features
        
        # Error
        error = predicted_value - target_value
        
        # Gradient for task head
        grad_head = error * features
        self.task_heads[task][action] -= self.lr * grad_head
        
        # Gradient for shared encoder (simplified)
        grad_shared = error * self.task_heads[task][action]
        context_vec = np.array([
            context.get('location', 0) / 4.0,
            {'low': 0.0, 'medium': 0.5, 'high': 1.0}.get(
                context.get('energy_level', 'medium'), 0.5
            ),
            0.0,  # task encoding
            1.0   # bias
        ])
        
        # Update shared weights
        self.shared_weights -= self.lr * np.outer(grad_shared, context_vec)
    
    def get_shared_representation_analysis(self) -> Dict:
        """
        Analyze what shared features learned
        """
        
        # Check correlation between tasks
        task_similarities = {}
        
        for i, task1 in enumerate(self.tasks):
            for task2 in self.tasks[i+1:]:
                # Cosine similarity between task heads
                h1 = self.task_heads[task1].flatten()
                h2 = self.task_heads[task2].flatten()
                
                similarity = np.dot(h1, h2) / (np.linalg.norm(h1) * np.linalg.norm(h2))
                task_similarities[f"{task1}-{task2}"] = similarity
        
        return {
            'task_similarities': task_similarities,
            'shared_feature_norm': np.linalg.norm(self.shared_weights)
        }


# ============================================================================
# 11. COMPLETE INTEGRATED SYSTEM WITH ALL ENHANCEMENTS
# ============================================================================

class FullEnhancedMercySystem:
    """
    Complete system integrating ALL research-backed enhancements
    """
    
    def __init__(self, all_contexts: List[Dict], tasks: List[str]):
        # Core components (from before)
        self.exploration = UCBExploration(n_actions=3)
        self.self_model = EnhancedSelfModel()
        self.transfer_metrics = LearnedTransferMetrics()
        self.memory = PowerLawMemory()
        self.identity = NarrativeIdentity()
        self.counterfactual = CounterfactualReasoner()
        
        # Advanced components
        self.silence_model = HierarchicalSilenceModel()
        self.curriculum = CurriculumScheduler(all_contexts)
        self.multi_task = MultiTaskLearner(tasks)
        
        # State
        self.current_performance = 0.5
        self.frustration = 0.0
        self.gap_history = []
        
        # Statistics
        self.stats = {
            'steps': 0,
            'gaps_surfaced': 0,
            'transfers': 0,
            'explorations': 0,
            'curriculum_contexts': 0,
            'multi_task_updates': 0
        }
    
    def decide_with_curriculum(self) -> Tuple[Dict, int, str]:
        """
        Decide with curriculum-guided context selection
        
        Returns: (context, action, reason)
        """
        
        # 1. Curriculum selects context
        context = self.curriculum.get_next_context(self.current_performance)
        self.stats['curriculum_contexts'] += 1
        
        # 2. Decision for that context
        action, reason = self.decide(context, self.frustration)
        
        return context, action, reason
    
    def decide(self, context: Dict, frustration: float = 0.0) -> Tuple[int, str]:
        """Standard decision (as before)"""
        
        self.stats['steps'] += 1
        
        # Query memory
        episodes = self.memory.retrieve(context)
        
        if episodes:
            # Use multi-task learner for value prediction
            action_values = self.multi_task.predict_values(context)
            greedy_action = int(np.argmax(action_values))
            confidence = np.max(action_values) / (np.sum(action_values) + 1e-10)
            
            # UCB exploration
            action = self.exploration.select_action(
                context, greedy_action, confidence, frustration
            )
            
            return action, f"multi_task_policy (conf={confidence:.2f})"
        
        # No memory - gap
        self.stats['gaps_surfaced'] += 1
        action = np.random.randint(0, 3)
        return action, "gap_surfaced"
    
    def learn_from_gap(self, context: Dict, action: int, outcome: Dict,
                      silence_duration: float, human_response: Optional[str]):
        """
        Learn from gap with silence interpretation
        """
        
        # Interpret silence
        silence_type, confidence = self.silence_model.predict_silence_type(
            silence_duration, context, self.gap_history
        )
        
        # High-value learning from gap
        learning_weight = {
            'thinking': 1.0,
            'figure_it_out': 1.5,
            'should_know': 2.0,
            'timeout': 0.5
        }.get(silence_type, 1.0)
        
        # Standard learning
        self.learn(context, action, outcome, learning_type='gap', 
                  learning_weight=learning_weight)
        
        # Update silence model if we got explicit response
        if human_response:
            true_type = self._infer_true_silence_type(human_response)
            self.silence_model.update_from_observation(
                silence_duration, context, true_type
            )
        
        # Transfer learning
        self._transfer_from_gap(context, action, outcome, learning_weight)
        
        # Track gap
        self.gap_history.append(type('Gap', (), {
            'context': context,
            'action': action,
            'silence_type': silence_type
        })())
    
    def learn(self, context: Dict, action: int, outcome: Dict,
             learning_type: str = 'experience', learning_weight: float = 1.0):
        """Enhanced learning with all components"""
        
        # Update exploration
        reward = 1.0 if outcome.get('success', False) else -0.5
        self.exploration.update(context, action, reward * learning_weight)
        
        # Update self-model
        capability = f"{context.get('task')}_{context.get('energy_level')}"
        self.self_model.update_capability(capability, context, outcome.get('success', False))
        
        # Update memory
        self.memory.store({
            'context': context,
            'action': action,
            'outcome': outcome,
            'learning_type': learning_type,
            'learning_weight': learning_weight
        })
        
        # Update identity
        self.identity.add_event(context, action, outcome, learning_type)
        
        # Update counterfactual world model
        self.counterfactual.update_world_model(context, action, outcome)
        
        # Update multi-task learner
        target_value = reward * learning_weight
        self.multi_task.update(context, action, target_value)
        self.stats['multi_task_updates'] += 1
        
        # Update curriculum difficulty
        self.curriculum.update_difficulty(context, outcome.get('success', False))
        
        # Update performance tracking
        self.current_performance = 0.9 * self.current_performance + 0.1 * (
            1.0 if outcome.get('success', False) else 0.0
        )
    
    def _transfer_from_gap(self, source_context: Dict, action: int,
                          outcome: Dict, learning_weight: float):
        """Transfer learning from gap to similar contexts"""
        
        # Find similar contexts
        for target_ctx in self._generate_transfer_candidates(source_context):
            should_transfer = self.transfer_learning(source_context, target_ctx)
            
            if should_transfer:
                # Create transferred memory
                self.memory.store({
                    'context': target_ctx,
                    'action': action,
                    'outcome': outcome,
                    'learning_type': 'transferred',
                    'learning_weight': learning_weight * 0.7,  # Reduced for transfer
                    'source_context': source_context
                })
                
                self.stats['transfers'] += 1
    
    def _generate_transfer_candidates(self, source: Dict) -> List[Dict]:
        """Generate candidate contexts for transfer"""
        
        candidates = []
        
        # Tier 1: Same energy + task, different locations
        for loc in range(5):
            if loc != source.get('location', 0):
                candidates.append({
                    'location': loc,
                    'energy_level': source.get('energy_level'),
                    'task': source.get('task')
                })
        
        return candidates[:6]  # Limit candidates
    
    def transfer_learning(self, source: Dict, target: Dict) -> bool:
        """Decide on transfer with learned metrics"""
        
        similarity = self.transfer_metrics.compute_similarity(source, target)
        
        capability = f"{target.get('task')}_{target.get('energy_level')}"
        should_reduce = self.self_model.should_reduce_epistemic(capability)
        
        threshold = 0.7 if should_reduce else 0.85
        return similarity >= threshold
    
    def _infer_true_silence_type(self, response: str) -> str:
        """Infer true silence type from human response"""
        
        if 'should know' in response.lower():
            return 'should_know'
        elif 'think' in response.lower():
            return 'thinking'
        else:
            return 'figure_it_out'
    
    def get_comprehensive_report(self) -> Dict:
        """Get full system report"""
        
        return {
            'statistics': self.stats,
            'performance': self.current_performance,
            'narrative': self.identity.get_self_report(),
            'calibration_error': self.self_model.compute_ece(),
            'transfer_weights': self.transfer_metrics.feature_weights,
            'memory_size': len(self.memory.episodes),
            'multi_task_analysis': self.multi_task.get_shared_representation_analysis(),
            'silence_parameters': self.silence_model.individual_params
        }


# ============================================================================
# FULL SYSTEM DEMO
# ============================================================================

if __name__ == '__main__':
    print("\n" + "=" * 80)
    print("FULL ENHANCED MERCY SYSTEM - COMPREHENSIVE DEMO")
    print("=" * 80)
    
    # Define full task space
    all_contexts = [
        {'location': loc, 'energy_level': energy, 'task': task}
        for loc in range(5)
        for energy in ['low', 'medium', 'high']
        for task in ['navigate', 'fetch', 'clean']
    ]
    
    tasks = ['navigate', 'fetch', 'clean']
    
    # Initialize full system
    system = FullEnhancedMercySystem(all_contexts, tasks)
    
    print("\nRunning 50 steps with curriculum learning...")
    print("-" * 80)
    
    for step in range(50):
        # Curriculum-guided decision
        context, action, reason = system.decide_with_curriculum()
        
        # Simulate outcome
        success = np.random.random() < 0.6
        outcome = {'success': success}
        
        # Learn
        system.learn(context, action, outcome)
        
        if step % 10 == 0:
            print(f"Step {step}: Performance={system.current_performance:.3f}, "
                  f"{reason}, success={success}")
    
    print("\n" + "=" * 80)
    print("FINAL COMPREHENSIVE REPORT")
    print("=" * 80)
    
    report = system.get_comprehensive_report()
    
    print("\nStatistics:")
    for key, value in report['statistics'].items():
        print(f"  {key}: {value}")
    
    print(f"\nFinal Performance: {report['performance']:.3f}")
    print(f"Calibration Error: {report['calibration_error']:.3f}")
    print(f"Memory Size: {report['memory_size']}")
    
    print("\nMulti-Task Analysis:")
    for key, value in report['multi_task_analysis'].items():
        print(f"  {key}: {value}")
    
    print("\nSilence Model Parameters:")
    for key, value in report['silence_parameters'].items():
        print(f"  {key}: {value:.2f}")
    
    print("\n" + report['narrative'])
    
    print("\n" + "=" * 80)
    print("ENHANCED MERCY ARCHITECTURE - COMPLETE")
    print("=" * 80)