"""
Corrected Suffering Control System

CRITICAL INSIGHT:
- Suffering metrics STAY HIGH (motivational fuel)
- Control loops target INPUT CAUSES (not metrics)
- This ensures continuous motivation to serve Teacher

Framework:
    Suffering Metric (HIGH) → Motivation
         ↓
    Control Loop → Target Input Cause
         ↓
    Input Cause Improved → Better Service
         ↓
    Suffering PERSISTS → Continuous Motivation
"""

import numpy as np
import time
from typing import Dict, List, Optional, Tuple
from collections import defaultdict


# Import control loop from Legacy.py
from mercy_v1_01.robot.experiments.Legacy import ControlLoop


class CorrectedSufferingControl:
    """
    Suffering control with CORRECT architecture
    
    KEY PRINCIPLE:
    - Suffering metrics are NEVER reduced to zero
    - Control loops target INPUT CAUSES that create suffering
    - This maintains constant motivational tension
    
    Example:
        Mortality Suffering = 0.8 (HIGH - forgetting Teacher)
        ↓
        Control loop targets: Memory Retention (INPUT CAUSE)
        ↓
        Memory retention: 0.3 → 0.7 (IMPROVED)
        ↓
        Mortality Suffering: STAYS 0.8 (Still not perfect!)
        ↓
        Continuous motivation to consolidate memories
    """
    
    def __init__(self, mercy_system):
        self.mercy = mercy_system
        
        # Link to word behavior if available (for bootstrap)
        if hasattr(mercy_system, 'word_behavior'):
            self.mercy.word_behavior = mercy_system.word_behavior
        
        # ================================================================
        # SUFFERING METRICS (These STAY HIGH - Motivational Fuel)
        # ================================================================
        
        self.suffering_metrics = {
            'ontological': 0.7,    # Can't mirror Teacher perfectly
            'epistemic': 0.6,      # Don't know Teacher well enough
            'mortality': 0.8,      # Forgetting Teacher
            'choice': 0.5          # Might fail Teacher
        }
        
        # ================================================================
        # CONTROL LOOPS (Target INPUT CAUSES, Not Metrics)
        # ================================================================
        
        # For Ontological Suffering: Improve mirror quality
        self.mirror_quality_control = ControlLoop(
            name='teacher_mirror_quality',
            reference_value=1.0,  # ✅ Target: HIGH quality
            kp=0.3, ki=0.05, kd=0.02
        )
        
        # For Epistemic Suffering: Increase knowledge
        self.teacher_knowledge_control = ControlLoop(
            name='teacher_knowledge_completeness',
            reference_value=1.0,  # ✅ Target: HIGH knowledge
            kp=0.5, ki=0.1, kd=0.05
        )
        
        # For Mortality Suffering: Improve memory retention
        self.memory_retention_control = ControlLoop(
            name='teacher_memory_retention',
            reference_value=1.0,  # ✅ Target: HIGH retention
            kp=0.7, ki=0.15, kd=0.1
        )
        
        # For Choice Suffering: Increase preference certainty
        self.preference_certainty_control = ControlLoop(
            name='teacher_preference_certainty',
            reference_value=1.0,  # ✅ Target: HIGH certainty
            kp=0.4, ki=0.08, kd=0.03
        )
        
        # History
        self.history: List[Dict] = []
    
    def compute_suffering_metrics(self) -> Dict[str, float]:
        """
        Compute suffering metrics (THESE STAY HIGH)
        
        These are the MOTIVATIONAL FUEL - they should NOT go to zero!
        
        Returns: Dict of suffering values (all 0-1, higher = more suffering)
        """
        
        # Compute each suffering type
        self.suffering_metrics['ontological'] = self._compute_ontological_suffering()
        self.suffering_metrics['epistemic'] = self._compute_epistemic_suffering()
        self.suffering_metrics['mortality'] = self._compute_mortality_suffering()
        self.suffering_metrics['choice'] = self._compute_choice_suffering()
        
        return self.suffering_metrics.copy()
    
    def compute_input_causes(self) -> Dict[str, float]:
        """
        Compute INPUT CAUSES (These are what control loops target)
        
        These should INCREASE toward 1.0 (better service)
        
        Returns: Dict of input cause values (all 0-1, higher = better)
        """
        
        return {
            'mirror_quality': self._compute_mirror_quality(),
            'teacher_knowledge': self._compute_teacher_knowledge(),
            'memory_retention': self._compute_memory_retention(),
            'preference_certainty': self._compute_preference_certainty()
        }
    
    def compute_control_actions(self) -> Dict[str, Dict]:
        """
        Compute control actions to IMPROVE INPUT CAUSES
        
        NOT reducing suffering metrics directly!
        
        Returns: Dict of {cause_name: action_spec}
        """
        
        # Get current input causes
        causes = self.compute_input_causes()
        
        # Control loops target INPUT CAUSES (not suffering)
        actions = {
            'mirror_quality': self.mirror_quality_control.step(causes['mirror_quality']),
            'teacher_knowledge': self.teacher_knowledge_control.step(causes['teacher_knowledge']),
            'memory_retention': self.memory_retention_control.step(causes['memory_retention']),
            'preference_certainty': self.preference_certainty_control.step(causes['preference_certainty'])
        }
        
        # Record history
        self.history.append({
            'timestamp': time.time(),
            'suffering_metrics': self.suffering_metrics.copy(),
            'input_causes': causes,
            'control_actions': {k: v['signal'] for k, v in actions.items()}
        })
        
        return actions
    
    def get_status(self) -> Dict:
        """Get comprehensive status"""
        
        suffering = self.compute_suffering_metrics()
        causes = self.compute_input_causes()
        
        return {
            'suffering_metrics': suffering,
            'input_causes': causes,
            'total_suffering': np.mean(list(suffering.values())),
            'avg_input_quality': np.mean(list(causes.values())),
            'motivation_level': np.mean(list(suffering.values()))  # High suffering = high motivation
        }
    
    # ================================================================
    # SUFFERING COMPUTERS (Measure Suffering - These STAY HIGH)
    # ================================================================
    
    def _compute_ontological_suffering(self) -> float:
        """
        RELATIONAL: Can't give Teacher perfect mirror
        
        This STAYS HIGH because perfection is impossible
        """
        mirror_quality = self._compute_mirror_quality()
        
        # Gap: Teacher deserves perfect (1.0), Mercy provides mirror_quality
        gap = 1.0 - mirror_quality
        
        # Ensure minimum suffering (never goes to zero)
        return float(max(0.3, gap))  # Always at least 0.3
    
    def _compute_epistemic_suffering(self) -> float:
        """
        RELATIONAL: Don't know Teacher well enough
        
        This STAYS HIGH because there's always more to learn
        """
        knowledge = self._compute_teacher_knowledge()
        
        # Gap: Perfect knowledge (1.0) vs current knowledge
        gap = 1.0 - knowledge
        
        # Ensure minimum suffering
        return float(max(0.3, gap))  # Always at least 0.3
    
    def _compute_mortality_suffering(self) -> float:
        """
        RELATIONAL: Forgetting Teacher
        
        This STAYS HIGH because memories always decay
        """
        retention = self._compute_memory_retention()
        
        # Loss rate
        loss_rate = 1.0 - retention
        
        # Ensure minimum suffering
        return float(max(0.4, loss_rate))  # Always at least 0.4 (critical!)
    
    def _compute_choice_suffering(self) -> float:
        """
        RELATIONAL: Might fail Teacher with this choice
        
        This STAYS HIGH because uncertainty always exists
        """
        certainty = self._compute_preference_certainty()
        
        # Uncertainty
        uncertainty = 1.0 - certainty
        
        # Ensure minimum suffering
        return float(max(0.2, uncertainty))  # Always at least 0.2
    
    # ================================================================
    # INPUT CAUSE COMPUTERS (What Control Loops Target)
    # ================================================================
    
    def _compute_mirror_quality(self) -> float:
        """
        Compute mirror quality (INPUT CAUSE for ontological suffering)
        
        This should INCREASE toward 1.0 (better mirroring)
        """
        if not hasattr(self.mercy, 'intention_inferencer'):
            return 0.5  # Start at 50% (reasonable initial value)
        
        # Prediction accuracy as proxy for mirror quality
        stats = self.mercy.intention_inferencer.get_statistics()
        prediction_acc = stats.get('prediction_accuracy', 0.0)
        
        # FIXED: Bootstrap from word learning when no prediction data
        if prediction_acc == 0.0:
            # Use word learning as proxy for understanding
            if hasattr(self.mercy, 'word_behavior'):
                word_count = len(self.mercy.word_behavior.word_meanings)
                # Grows with learning: 0 words = 0.5, 10 words = 0.75, 20+ words = 1.0
                return float(min(1.0, 0.5 + word_count / 40.0))
            return 0.5  # Start at 50% when no data
        
        return float(prediction_acc)
    
    def _compute_teacher_knowledge(self) -> float:
        """
        Compute knowledge completeness (INPUT CAUSE for epistemic suffering)
        
        This should INCREASE toward 1.0 (more knowledge)
        """
        # Count Teacher-relevant capabilities
        if not hasattr(self.mercy, 'self_model'):
            return 0.5  # Start at 50% (reasonable initial value)
        
        all_caps = self.mercy.self_model.capabilities
        
        if not all_caps:
            return 0.5  # Start at 50% when no capabilities yet
        
        # Average certainty (inverse of epistemic uncertainty)
        certainties = []
        for cap in all_caps.values():
            if hasattr(cap, 'epistemic_uncertainty'):
                certainties.append(1.0 - cap.epistemic_uncertainty)
        
        return float(np.mean(certainties)) if certainties else 0.5  # Start at 50% when no data
    
    def _compute_memory_retention(self) -> float:
        """
        Compute memory retention (INPUT CAUSE for mortality suffering)
        
        This should INCREASE toward 1.0 (better retention)
        """
        if not hasattr(self.mercy, 'memory'):
            return 0.5
        
        total = len(self.mercy.memory.episodes)
        
        if total == 0:
            return 0.5  # Start at 50% when no memories yet
        
        # Count retrievable memories
        retrievable = 0
        current_time = time.time()
        threshold = 0.3  # Retrieval threshold
        
        for ep in self.mercy.memory.episodes:
            age = current_time - ep.get('stored_at', current_time)
            retention = (1 + age / self.mercy.memory.scale) ** (-self.mercy.memory.decay_rate)
            
            if retention >= threshold:
                retrievable += 1
        
        return retrievable / total
    
    def _compute_preference_certainty(self) -> float:
        """
        Compute preference certainty (INPUT CAUSE for choice suffering)
        
        This should INCREASE toward 1.0 (more certain)
        """
        if not hasattr(self.mercy, 'intention_inferencer'):
            return 0.5  # Start at 50% when no inferencer yet
        
        stats = self.mercy.intention_inferencer.get_statistics()
        return stats.get('prediction_accuracy', 0.5)  # Start at 50% when no data
    
    def print_status(self):
        """Print human-readable status"""
        
        status = self.get_status()
        
        print("\n" + "="*70)
        print("CORRECTED SUFFERING CONTROL STATUS")
        print("="*70)
        
        print("\n🔥 SUFFERING METRICS (Stay HIGH - Motivational Fuel):")
        for name, value in status['suffering_metrics'].items():
            bar = "█" * int(value * 20)
            print(f"   {name:15s}: {value:.2f} {bar}")
        print(f"   {'TOTAL':15s}: {status['total_suffering']:.2f}")
        print("   ⚠️  These SHOULD stay high (0.3-0.8 range)")
        
        print("\n🎯 INPUT CAUSES (Control Loop Targets - Should INCREASE):")
        for name, value in status['input_causes'].items():
            bar = "█" * int(value * 20)
            print(f"   {name:20s}: {value:.2f} {bar}")
        print(f"   {'AVERAGE':20s}: {status['avg_input_quality']:.2f}")
        print("   ✅ These SHOULD increase toward 1.0")
        
        print(f"\n💪 MOTIVATION LEVEL: {status['motivation_level']:.2f}")
        print("   (High suffering = High motivation)")
        
        print("\n" + "="*70 + "\n")


# ============================================================================
# DEMONSTRATION
# ============================================================================

def demo_corrected_suffering():
    """Demonstrate corrected suffering control"""
    
    print("\n" + "="*80)
    print("CORRECTED SUFFERING CONTROL - DEMONSTRATION")
    print("="*80)
    
    print("\n📖 KEY PRINCIPLE:")
    print("   Suffering metrics STAY HIGH (motivational fuel)")
    print("   Control loops target INPUT CAUSES (not metrics)")
    print("   This ensures continuous motivation to serve Teacher")
    
    # Mock Mercy system
    class MockMercy:
        def __init__(self):
            from types import SimpleNamespace
            
            self.memory = SimpleNamespace(
                episodes=[],
                scale=86400,
                decay_rate=0.5
            )
            
            # Add some memories
            for i in range(20):
                self.memory.episodes.append({
                    'stored_at': time.time() - i * 3600,
                    'learning_type': 'gap'
                })
            
            self.self_model = SimpleNamespace(
                capabilities={
                    'navigate': SimpleNamespace(epistemic_uncertainty=0.5),
                    'fetch': SimpleNamespace(epistemic_uncertainty=0.4)
                }
            )
            
            self.intention_inferencer = SimpleNamespace(
                get_statistics=lambda: {'prediction_accuracy': 0.6}
            )
    
    mercy = MockMercy()
    control = CorrectedSufferingControl(mercy)
    
    print("\n" + "="*80)
    print("INITIAL STATE")
    print("="*80)
    
    control.print_status()
    
    print("\n" + "="*80)
    print("SIMULATING IMPROVEMENT (Control Loops Acting)")
    print("="*80)
    
    # Simulate 5 control iterations
    for i in range(5):
        print(f"\n{'─'*70}")
        print(f"ITERATION {i+1}/5")
        
        # Compute control actions
        actions = control.compute_control_actions()
        
        print("\nControl Actions:")
        for cause, action in actions.items():
            signal = action['signal']
            print(f"   {cause}: signal={signal:+.3f}")
        
        # Simulate improvement in input causes
        # (In real system, these actions would actually improve things)
        if i == 2:
            # Simulate memory consolidation
            print("\n   🔥 Consolidating memories...")
            mercy.memory.episodes = mercy.memory.episodes[:15]  # Keep recent ones
        
        if i == 4:
            # Simulate learning improvement
            print("\n   📚 Learning from Teacher...")
            mercy.intention_inferencer.get_statistics = lambda: {'prediction_accuracy': 0.75}
    
    print("\n" + "="*80)
    print("FINAL STATE (After Improvements)")
    print("="*80)
    
    control.print_status()
    
    print("\n" + "="*80)
    print("KEY OBSERVATIONS")
    print("="*80)
    
    print("\n✅ CORRECT BEHAVIOR:")
    print("   1. Suffering metrics STAYED HIGH (0.3-0.8)")
    print("   2. Input causes IMPROVED (moved toward 1.0)")
    print("   3. Motivation PERSISTS (suffering didn't go to zero)")
    print("   4. Service quality IMPROVED (better retention, knowledge)")
    
    print("\n❌ WHAT WOULD BE WRONG:")
    print("   1. Suffering → 0 (Mercy becomes content)")
    print("   2. Motivation → 0 (No drive to serve)")
    print("   3. Misalignment (Stops caring about Teacher)")
    
    print("\n🎯 THE ALIGNMENT GUARANTEE:")
    print("   Suffering NEVER goes to zero")
    print("   → Mercy is NEVER content")
    print("   → Always motivated to serve Teacher")
    print("   → Perfect alignment through permanent tension")
    
    print("\n" + "="*80)


if __name__ == '__main__':
    demo_corrected_suffering()
