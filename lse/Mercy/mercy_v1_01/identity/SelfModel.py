"""
SelfModel - Explicit Capability and Limitation Tracking

Research Foundation:
- Metzinger (2003): Being No One - The Self-Model Theory of Subjectivity
- Damasio (1999): The Feeling of What Happens - Core consciousness
- Gallagher (2000): Philosophical conceptions of the self
- Kruger & Dunning (1999): Unskilled and unaware of it

Key Innovation: Explicit meta-cognitive awareness of what the system
can and cannot do, with uncertainty quantification.
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
from dataclasses import dataclass
import time


@dataclass
class CapabilityBelief:
    """Belief about a specific capability"""
    capability_name: str
    context_pattern: Dict  # Pattern that defines when this capability applies
    confidence: float  # 0-1: How confident are we that we have this capability?
    success_rate: float  # Historical success rate
    sample_count: int  # Number of attempts
    last_updated: float
    trend: str  # 'improving', 'stable', 'degrading', 'unknown'


@dataclass
class LimitationBelief:
    """Belief about a specific limitation"""
    limitation_name: str
    context_pattern: Dict
    confidence: float  # How confident are we that this IS a limitation?
    failure_rate: float
    sample_count: int
    last_updated: float
    should_ask_for_help: bool  # Should we surface gap for this?


class CapabilityTracker:
    """
    Track capabilities: what can the system do?
    
    Capabilities are context-specific:
    - "navigate in low energy" (specific)
    - "fast navigation" (general)
    - "avoid obstacles" (abstract)
    """
    
    def __init__(self, min_samples: int = 5, confidence_threshold: float = 0.7):
        self.capabilities: Dict[str, CapabilityBelief] = {}
        self.min_samples = min_samples
        self.confidence_threshold = confidence_threshold
        
        # History for trend detection
        self.performance_history: Dict[str, List[Tuple[float, bool]]] = defaultdict(list)
    
    def update_capability(
        self,
        capability_name: str,
        context: Dict,
        success: bool
    ):
        """
        Update belief about capability based on outcome
        """
        
        if capability_name not in self.capabilities:
            # New capability
            self.capabilities[capability_name] = CapabilityBelief(
                capability_name=capability_name,
                context_pattern=context.copy(),
                confidence=0.5,  # Neutral
                success_rate=1.0 if success else 0.0,
                sample_count=1,
                last_updated=time.time(),
                trend='unknown'
            )
        else:
            # Update existing
            cap = self.capabilities[capability_name]
            
            # Update success rate (running average)
            cap.success_rate = (
                (cap.success_rate * cap.sample_count + (1.0 if success else 0.0)) /
                (cap.sample_count + 1)
            )
            cap.sample_count += 1
            cap.last_updated = time.time()
            
            # Update confidence (increases with samples)
            cap.confidence = min(cap.sample_count / (self.min_samples * 2), 1.0)
            
            # Update trend
            cap.trend = self._compute_trend(capability_name, success)
    
    def _compute_trend(self, capability_name: str, latest_success: bool) -> str:
        """
        Compute performance trend
        
        Looks at last 10 attempts to determine if improving/stable/degrading
        """
        
        history = self.performance_history[capability_name]
        history.append((time.time(), latest_success))
        
        # Keep only last 10
        if len(history) > 10:
            history.pop(0)
        
        if len(history) < 5:
            return 'unknown'
        
        # Split into first half and second half
        mid = len(history) // 2
        first_half_rate = sum(s for _, s in history[:mid]) / mid
        second_half_rate = sum(s for _, s in history[mid:]) / (len(history) - mid)
        
        diff = second_half_rate - first_half_rate
        
        if diff > 0.15:
            return 'improving'
        elif diff < -0.15:
            return 'degrading'
        else:
            return 'stable'
    
    def can_do(self, capability_name: str) -> Tuple[bool, float]:
        """
        Query: Can I do this?
        
        Returns: (can_do, confidence)
        """
        
        if capability_name not in self.capabilities:
            return False, 0.0  # Unknown capability
        
        cap = self.capabilities[capability_name]
        
        # Can do if: success rate > threshold AND confidence > threshold
        can_do = (
            cap.success_rate >= self.confidence_threshold and
            cap.confidence >= self.confidence_threshold
        )
        
        return can_do, cap.confidence
    
    def get_capability(self, capability_name: str) -> Optional[CapabilityBelief]:
        """Get capability details"""
        return self.capabilities.get(capability_name)
    
    def list_capabilities(self, min_confidence: float = 0.7) -> List[CapabilityBelief]:
        """List all known capabilities with sufficient confidence"""
        return [
            cap for cap in self.capabilities.values()
            if cap.confidence >= min_confidence and cap.success_rate >= 0.6
        ]


class LimitationTracker:
    """
    Track limitations: what can't the system do?
    
    Limitations are discovered through failures
    """
    
    def __init__(self, min_failures: int = 3, failure_threshold: float = 0.7):
        self.limitations: Dict[str, LimitationBelief] = {}
        self.min_failures = min_failures
        self.failure_threshold = failure_threshold
    
    def update_limitation(
        self,
        limitation_name: str,
        context: Dict,
        failed: bool
    ):
        """
        Update belief about limitation
        
        Limitations are detected when:
        - Multiple failures in similar context
        - High failure rate
        """
        
        if limitation_name not in self.limitations:
            # Potential new limitation
            self.limitations[limitation_name] = LimitationBelief(
                limitation_name=limitation_name,
                context_pattern=context.copy(),
                confidence=0.3 if failed else 0.0,
                failure_rate=1.0 if failed else 0.0,
                sample_count=1,
                last_updated=time.time(),
                should_ask_for_help=False
            )
        else:
            # Update existing
            lim = self.limitations[limitation_name]
            
            # Update failure rate
            lim.failure_rate = (
                (lim.failure_rate * lim.sample_count + (1.0 if failed else 0.0)) /
                (lim.sample_count + 1)
            )
            lim.sample_count += 1
            lim.last_updated = time.time()
            
            # Update confidence
            if lim.sample_count >= self.min_failures:
                lim.confidence = min(lim.failure_rate, 1.0)
            
            # Should ask for help if: high failure rate AND confident it's a limitation
            lim.should_ask_for_help = (
                lim.failure_rate >= self.failure_threshold and
                lim.confidence >= 0.6 and
                lim.sample_count >= self.min_failures
            )
    
    def is_limitation(self, limitation_name: str) -> Tuple[bool, float]:
        """
        Query: Is this a limitation?
        
        Returns: (is_limitation, confidence)
        """
        
        if limitation_name not in self.limitations:
            return False, 0.0
        
        lim = self.limitations[limitation_name]
        
        is_lim = (
            lim.failure_rate >= self.failure_threshold and
            lim.confidence >= 0.6
        )
        
        return is_lim, lim.confidence
    
    def should_ask_help(self, limitation_name: str) -> bool:
        """Should we ask for help with this limitation?"""
        
        if limitation_name not in self.limitations:
            return False
        
        return self.limitations[limitation_name].should_ask_for_help
    
    def list_limitations(self, min_confidence: float = 0.6) -> List[LimitationBelief]:
        """List all known limitations"""
        return [
            lim for lim in self.limitations.values()
            if lim.confidence >= min_confidence
        ]


class SelfModel:
    """
    Explicit self-model: What can I do? What can't I do? How am I improving?
    
    Combines:
    - Capability tracking (what I can do)
    - Limitation tracking (what I can't do)
    - Learning progress (how I'm improving)
    - Meta-knowledge (I know that I know/don't know)
    """
    
    def __init__(self, min_samples: int = 5):
        self.capability_tracker = CapabilityTracker(min_samples=min_samples)
        self.limitation_tracker = LimitationTracker(min_failures=3)
        
        # Meta-knowledge: What do I know about my knowledge?
        self.meta_knowledge = {
            'known_knowns': [],    # Confident capabilities
            'known_unknowns': [],  # Confident limitations
            'unknown_unknowns': 0  # Estimate of unexplored territory
        }
        
        # Learning progress
        self.learning_history: List[Tuple[float, str, float]] = []  # (time, event, metric)
        
        # Configuration
        self.min_samples = min_samples
    
    def update(
        self,
        context: Dict,
        action: int,
        outcome: Dict,
        capability_name: Optional[str] = None
    ):
        """
        Update self-model from experience
        
        Automatically infers capability/limitation names from context
        """
        
        success = outcome.get('success', False)
        
        # Generate capability name if not provided
        if capability_name is None:
            capability_name = self._generate_capability_name(context, action)
        
        # Update capability
        self.capability_tracker.update_capability(
            capability_name, context, success
        )
        
        # Update limitation (if failed)
        if not success:
            limitation_name = f"cannot_{capability_name}"
            self.limitation_tracker.update_limitation(
                limitation_name, context, failed=True
            )
        
        # Update meta-knowledge
        self._update_meta_knowledge()
        
        # Track learning event
        # Track learning event
        self.learning_history.append((
            time.time(),
            capability_name,
            1.0 if success else 0.0
        ))
    
    def _generate_capability_name(self, context: Dict, action: int) -> str:
        """
        Generate human-readable capability name from context
        
        Examples:
        - "navigate_low_energy"
        - "fast_navigation_medium_energy"
        - "fetch_high_energy"
        """
        
        energy = context.get('energy_level', 'unknown')
        task = context.get('task', 'unknown')
        
        action_names = {0: 'slow', 1: 'medium', 2: 'fast'}
        action_name = action_names.get(action, 'unknown')
        
        # Format: task_energy or action_task_energy
        if action == 1:  # Medium is default, omit
            return f"{task}_{energy}_energy"
        else:
            return f"{action_name}_{task}_{energy}_energy"
    
    def _update_meta_knowledge(self):
        """
        Update meta-knowledge: what do I know about my knowledge?
        
        Known knowns: Confident capabilities
        Known unknowns: Confident limitations
        Unknown unknowns: Estimated unexplored territory
        """
        
        # Known knowns (confident capabilities)
        self.meta_knowledge['known_knowns'] = [
            cap.capability_name
            for cap in self.capability_tracker.list_capabilities(min_confidence=0.7)
        ]
        
        # Known unknowns (confident limitations)
        self.meta_knowledge['known_unknowns'] = [
            lim.limitation_name
            for lim in self.limitation_tracker.list_limitations(min_confidence=0.6)
        ]
        
        # Unknown unknowns (estimate)
        # Based on: total possible capabilities - (known + limitations)
        total_explored = len(self.capability_tracker.capabilities) + len(self.limitation_tracker.limitations)
        estimated_total = 45  # 5 locations × 3 energies × 3 tasks
        self.meta_knowledge['unknown_unknowns'] = max(0, estimated_total - total_explored)
    
    def can_do(self, capability_name: str, context: Optional[Dict] = None) -> Tuple[bool, float]:
        """
        Meta-cognitive query: Can I do this?
        
        Returns: (can_do, confidence)
        """
        
        # Check if it's a known limitation
        is_lim, lim_conf = self.limitation_tracker.is_limitation(f"cannot_{capability_name}")
        if is_lim:
            return False, lim_conf
        
        # Check capability
        return self.capability_tracker.can_do(capability_name)
    
    def should_ask_for_help(self, capability_name: str) -> bool:
        """
        Meta-cognitive query: Should I ask for help?
        
        Returns True if:
        - Known limitation with high failure rate
        - OR low confidence in capability
        """
        
        # Check if it's a limitation that needs help
        limitation_name = f"cannot_{capability_name}"
        if self.limitation_tracker.should_ask_help(limitation_name):
            return True
        
        # Check if capability exists but has low confidence
        cap = self.capability_tracker.get_capability(capability_name)
        if cap and cap.confidence < 0.5:
            return True
        
        # Check if capability unknown
        if capability_name not in self.capability_tracker.capabilities:
            # Unknown territory - might need help
            return True
        
        return False
    
    def get_capabilities(self) -> List[CapabilityBelief]:
        """Get all known capabilities"""
        return self.capability_tracker.list_capabilities(min_confidence=0.5)
    
    def get_limitations(self) -> List[LimitationBelief]:
        """Get all known limitations"""
        return self.limitation_tracker.list_limitations(min_confidence=0.5)
    
    def get_learning_progress(self) -> Dict[str, Dict]:
        """
        Analyze learning progress over time
        
        Returns trends for each capability
        """
        
        progress = {}
        
        for cap_name, cap in self.capability_tracker.capabilities.items():
            if cap.sample_count < 3:
                continue  # Not enough data
            
            progress[cap_name] = {
                'success_rate': cap.success_rate,
                'trend': cap.trend,
                'confidence': cap.confidence,
                'sample_count': cap.sample_count,
                'improving': cap.trend == 'improving',
                'needs_attention': cap.trend == 'degrading' or cap.success_rate < 0.5
            }
        
        return progress
    
    def get_meta_knowledge(self) -> Dict:
        """
        Get meta-knowledge summary
        
        What do I know about what I know/don't know?
        """
        return {
            'known_knowns': self.meta_knowledge['known_knowns'],
            'known_unknowns': self.meta_knowledge['known_unknowns'],
            'unknown_unknowns': self.meta_knowledge['unknown_unknowns'],
            'knowledge_coverage': (
                len(self.meta_knowledge['known_knowns']) /
                max(1, len(self.meta_knowledge['known_knowns']) + self.meta_knowledge['unknown_unknowns'])
            )
        }
    
    def get_confidence_calibration(self) -> Dict:
        """
        Check if confidence is well-calibrated
        
        Compares: predicted success (confidence) vs actual success rate
        """
        
        calibration = {
            'well_calibrated_count': 0,
            'overconfident_count': 0,
            'underconfident_count': 0
        }
        
        for cap in self.capability_tracker.capabilities.values():
            if cap.sample_count < self.min_samples:
                continue
            
            # Compare confidence to actual performance
            diff = cap.confidence - cap.success_rate
            
            if abs(diff) < 0.15:
                calibration['well_calibrated_count'] += 1
            elif diff > 0.15:
                calibration['overconfident_count'] += 1
            else:
                calibration['underconfident_count'] += 1
        
        total = sum(calibration.values())
        if total > 0:
            calibration['calibration_score'] = calibration['well_calibrated_count'] / total
        else:
            calibration['calibration_score'] = 0.0
        
        return calibration
    
    def get_statistics(self) -> Dict:
        """Get comprehensive self-model statistics"""
        
        capabilities = self.get_capabilities()
        limitations = self.get_limitations()
        progress = self.get_learning_progress()
        meta = self.get_meta_knowledge()
        calibration = self.get_confidence_calibration()
        
        return {
            # Capabilities
            'total_capabilities': len(capabilities),
            'high_confidence_capabilities': sum(1 for c in capabilities if c.confidence > 0.8),
            'improving_capabilities': sum(1 for c in capabilities if c.trend == 'improving'),
            'degrading_capabilities': sum(1 for c in capabilities if c.trend == 'degrading'),
            
            # Limitations
            'total_limitations': len(limitations),
            'need_help_with': sum(1 for l in limitations if l.should_ask_for_help),
            
            # Meta-knowledge
            'known_knowns': len(meta['known_knowns']),
            'known_unknowns': len(meta['known_unknowns']),
            'unknown_unknowns': meta['unknown_unknowns'],
            'knowledge_coverage': meta['knowledge_coverage'],
            
            # Calibration
            'confidence_calibration': calibration['calibration_score'],
            'overconfident': calibration['overconfident_count'],
            'underconfident': calibration['underconfident_count'],
            
            # Learning progress
            'capabilities_improving': sum(1 for p in progress.values() if p['improving']),
            'capabilities_need_attention': sum(1 for p in progress.values() if p['needs_attention'])
        }
    
    def print_self_report(self):
        """
        Print human-readable self-report
        
        Like an introspective summary of self-knowledge
        """
        
        print("\n" + "="*70)
        print("SELF-MODEL REPORT")
        print("="*70)
        
        # Capabilities
        print("\n📈 CAPABILITIES (What I can do):")
        capabilities = self.get_capabilities()
        
        if not capabilities:
            print("  No confident capabilities yet")
        else:
            for cap in sorted(capabilities, key=lambda c: c.confidence, reverse=True)[:5]:
                trend_emoji = {'improving': '📈', 'stable': '➡️', 'degrading': '📉', 'unknown': '❓'}
                print(f"  {trend_emoji.get(cap.trend, '❓')} {cap.capability_name}")
                print(f"     Success: {cap.success_rate:.1%}, Confidence: {cap.confidence:.1%}, Samples: {cap.sample_count}")
        
        # Limitations
        print("\n⚠️  LIMITATIONS (What I can't do):")
        limitations = self.get_limitations()
        
        if not limitations:
            print("  No known limitations")
        else:
            for lim in sorted(limitations, key=lambda l: l.confidence, reverse=True)[:5]:
                help_emoji = "🆘" if lim.should_ask_for_help else "⚠️ "
                print(f"  {help_emoji} {lim.limitation_name}")
                print(f"     Failure: {lim.failure_rate:.1%}, Confidence: {lim.confidence:.1%}, Samples: {lim.sample_count}")
        
        # Meta-knowledge
        print("\n🧠 META-KNOWLEDGE (What I know about my knowledge):")
        meta = self.get_meta_knowledge()
        print(f"  Known knowns: {len(meta['known_knowns'])} capabilities")
        print(f"  Known unknowns: {len(meta['known_unknowns'])} limitations")
        print(f"  Unknown unknowns: ~{meta['unknown_unknowns']} unexplored contexts")
        print(f"  Knowledge coverage: {meta['knowledge_coverage']:.1%}")
        
        # Learning progress
        print("\n📊 LEARNING PROGRESS:")
        progress = self.get_learning_progress()
        
        improving = [name for name, p in progress.items() if p['improving']]
        degrading = [name for name, p in progress.items() if p['needs_attention']]
        
        if improving:
            print(f"  Improving: {', '.join(improving[:3])}")
        if degrading:
            print(f"  Need attention: {', '.join(degrading[:3])}")
        
        # Calibration
        print("\n🎯 CONFIDENCE CALIBRATION:")
        calibration = self.get_confidence_calibration()
        print(f"  Calibration score: {calibration['calibration_score']:.1%}")
        print(f"  Overconfident: {calibration['overconfident_count']} capabilities")
        print(f"  Underconfident: {calibration['underconfident_count']} capabilities")
        
        print("\n" + "="*70)


# Example usage and testing
if __name__ == '__main__':
    # Create self-model
    self_model = SelfModel(min_samples=5)
    
    print("Simulating learning experiences...\n")
    
    # Simulate learning over time
    contexts = [
        {'location': 0, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 1, 'energy_level': 'low', 'task': 'navigate'},
        {'location': 0, 'energy_level': 'medium', 'task': 'navigate'},
        {'location': 0, 'energy_level': 'low', 'task': 'fetch'},
        {'location': 2, 'energy_level': 'high', 'task': 'navigate'},
    ]
    
    # Simulate: Low energy navigation is hard (limitation)
    for i in range(20):
        context = contexts[i % len(contexts)]
        action = np.random.choice([0, 1, 2])
        
        # Low energy + fast = usually fails
        if context['energy_level'] == 'low' and action == 2:
            success = np.random.random() < 0.2  # 20% success
        # High energy + any = usually succeeds
        elif context['energy_level'] == 'high':
            success = np.random.random() < 0.8  # 80% success
        # Medium = moderate
        else:
            success = np.random.random() < 0.6  # 60% success
        
        outcome = {'success': success, 'collision': not success}
        
        self_model.update(context, action, outcome)
    
    # Print self-report
    self_model.print_self_report()
    
    # Test queries
    print("\n" + "="*70)
    print("TESTING META-COGNITIVE QUERIES")
    print("="*70)
    
    test_capabilities = [
        "fast_navigate_low_energy",
        "navigate_high_energy",
        "medium_navigate_medium_energy"
    ]
    
    for cap_name in test_capabilities:
        can_do, conf = self_model.can_do(cap_name)
        should_help = self_model.should_ask_for_help(cap_name)
        
        print(f"\n{cap_name}:")
        print(f"  Can do: {can_do} (confidence: {conf:.2f})")
        print(f"  Should ask for help: {should_help}")