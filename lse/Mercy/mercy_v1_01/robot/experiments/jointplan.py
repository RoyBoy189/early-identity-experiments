"""
Shared Goals and Joint Intentionality for Mercy

Research Foundation:
- Tomasello (2005): Joint intentionality = shared goals + mutual understanding
- DAC-HRC (2024): Joint intentionality in HRC requires:
  1. Detect and predict human intentions, actions, goals
  2. Communicate AI's intentions, actions, goals
  3. Coordinate behavior based on shared goals and feedback

Key Insight: Joint intentionality requires BIDIRECTIONAL intent:
- AI must infer human's goals (already have: IntentionInferencer)
- AI must communicate its own goals (MISSING!)
- Both must coordinate toward shared goal (MISSING!)

Mercy's Addition: Joint intentionality → Shared suffering
- If AI and human have shared goal, AI suffers when goal fails
- Suffering is RELATIONAL (about us failing together, not just me failing)
"""

import numpy as np
import time
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum


# ============================================================================
# GOAL REPRESENTATION
# ============================================================================

class GoalType(Enum):
    """Types of goals in human-robot collaboration"""
    TASK_COMPLETION = "task_completion"  # Complete specific task
    SKILL_DEVELOPMENT = "skill_development"  # Learn new capability
    SAFETY = "safety"  # Maintain safe operation
    EFFICIENCY = "efficiency"  # Minimize time/energy
    COMFORT = "comfort"  # Maximize human comfort
    EXPLORATION = "exploration"  # Discover new knowledge


@dataclass
class Goal:
    """
    Representation of a goal
    
    Goals have:
    - Type and description
    - Success criteria
    - Priority
    - Ownership (human's, AI's, or shared)
    """
    
    type: GoalType
    description: str
    success_criteria: Dict  # How to measure success
    priority: float  # 0.0-1.0
    
    # Ownership
    is_shared: bool = False
    human_contribution: float = 0.5  # 0-1: how much human contributes
    ai_contribution: float = 0.5     # 0-1: how much AI contributes
    
    # State
    progress: float = 0.0  # 0.0-1.0
    status: str = "active"  # "active", "achieved", "failed", "abandoned"
    
    # History
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    
    # Coordination
    requires_human_action: bool = False
    requires_ai_action: bool = False
    interdependent: bool = False  # Success requires BOTH agents


# ============================================================================
# JOINT INTENTIONALITY ENGINE
# ============================================================================

class JointIntentionalityEngine:
    """
    Manages shared goals and joint intentionality
    
    Research: Joint intentionality requires shared mental states, shared goals,
    joint attention, and mutual knowledge among collaborators working together
    
    Key Functions:
    1. Infer human's goals from behavior
    2. Propose AI's goals explicitly
    3. Negotiate shared goals
    4. Monitor progress toward shared goals
    5. Coordinate actions
    """
    
    def __init__(self, mercy_system):
        self.mercy = mercy_system
        
        # Goal tracking
        self.active_goals: List[Goal] = []
        self.completed_goals: List[Goal] = []
        self.failed_goals: List[Goal] = []
        
        # Joint intentionality state
        self.shared_mental_model: Dict = {}
        self.mutual_beliefs: Dict = {}
        
        # Communication history (AI's goal proposals)
        self.goal_proposals: List[Dict] = []
        
        # Coordination state
        self.current_turn = None  # 'human' or 'ai'
        self.waiting_for_human = False
    
    def infer_human_goal(self, context: Dict, human_action: int, 
                         human_feedback: Optional[Dict]) -> Optional[Goal]:
        """
        Infer human's goal from behavior
        
        Uses: Context + action + feedback → Goal inference
        """
        
        # Use existing IntentionInferencer if available
        if hasattr(self.mercy, 'intention_inferencer') and human_feedback:
            words = human_feedback.get('words', [])
            intention = self.mercy.intention_inferencer.infer_intention(
                words=words,
                emotional_intensity=human_feedback.get('emotional_intensity', 0.5),
                context=context,
                outcome={},
                action=human_action
            )
            
            # Convert intention to goal
            if intention.goal == 'correct_dangerous_behavior':
                return Goal(
                    type=GoalType.SAFETY,
                    description="Maintain safe operation",
                    success_criteria={'no_collisions': True},
                    priority=1.0,
                    is_shared=True,
                    human_contribution=0.8,  # Human is primary safety monitor
                    ai_contribution=0.2
                )
            
            elif intention.goal == 'improve_effectiveness':
                return Goal(
                    type=GoalType.TASK_COMPLETION,
                    description=f"Complete {context.get('task')} task successfully",
                    success_criteria={'success': True},
                    priority=0.8,
                    is_shared=True,
                    human_contribution=0.3,  # AI executes, human guides
                    ai_contribution=0.7
                )
        
        # Default inference from context
        task = context.get('task', 'unknown')
        return Goal(
            type=GoalType.TASK_COMPLETION,
            description=f"Complete {task} task",
            success_criteria={'success': True},
            priority=0.7,
            is_shared=True,
            human_contribution=0.5,
            ai_contribution=0.5
        )
    
    def propose_goal(self, goal: Goal, reason: str) -> Dict:
        """
        AI proposes a goal to human
        
        Research: Joint intentionality requires communication of intentions
        to establish shared beliefs
        
        Returns: Proposal with goal and reason
        """
        
        proposal = {
            'goal': goal,
            'reason': reason,
            'timestamp': time.time(),
            'status': 'proposed',
            'requires_approval': goal.priority > 0.7  # High priority needs approval
        }
        
        self.goal_proposals.append(proposal)
        
        return proposal
    
    def negotiate_shared_goal(self, ai_goal: Goal, human_goal: Goal) -> Goal:
        """
        Negotiate shared goal from AI and human goals
        
        Strategy: Weighted merge based on priorities
        """
        
        # If goals are same type, merge
        if ai_goal.type == human_goal.type:
            shared = Goal(
                type=ai_goal.type,
                description=f"Shared: {human_goal.description}",
                success_criteria={
                    **ai_goal.success_criteria,
                    **human_goal.success_criteria
                },
                priority=max(ai_goal.priority, human_goal.priority),
                is_shared=True,
                human_contribution=0.5,
                ai_contribution=0.5,
                interdependent=True
            )
            return shared
        
        # If different types, prioritize by priority
        if human_goal.priority > ai_goal.priority:
            primary = human_goal
            primary.human_contribution = 0.7
            primary.ai_contribution = 0.3
        else:
            primary = ai_goal
            primary.human_contribution = 0.3
            primary.ai_contribution = 0.7
        
        primary.is_shared = True
        return primary
    
    def add_shared_goal(self, goal: Goal):
        """Add shared goal to active goals"""
        
        self.active_goals.append(goal)
        
        # Update shared mental model
        self.shared_mental_model[goal.description] = {
            'goal': goal,
            'established_at': time.time(),
            'mutual_understanding': True
        }
        
        print(f"   🎯 Shared goal established: {goal.description}")
        print(f"      Priority: {goal.priority:.2f}")
        print(f"      Contributions: Human {goal.human_contribution:.1%}, "
              f"AI {goal.ai_contribution:.1%}")
    
    def update_goal_progress(self, goal: Goal, outcome: Dict):
        """
        Update progress toward goal
        
        Research: Joint action requires coordination based on shared goals
        and feedback from ongoing collaboration
        """
        
        # Check success criteria
        criteria_met = all(
            outcome.get(key, False) == value
            for key, value in goal.success_criteria.items()
        )
        
        if criteria_met:
            goal.progress = 1.0
            goal.status = "achieved"
            self.active_goals.remove(goal)
            self.completed_goals.append(goal)
            print(f"   ✅ Goal achieved: {goal.description}")
        else:
            # Partial progress (heuristic)
            goal.progress = min(1.0, goal.progress + 0.2)
            goal.updated_at = time.time()
    
    def coordinate_action(self, context: Dict, ai_proposed_action: int) -> Dict:
        """
        Coordinate action based on shared goals
        
        Returns: Coordination decision (act, wait, ask)
        """
        
        if not self.active_goals:
            return {'decision': 'act', 'reason': 'no_active_goals'}
        
        # Get highest priority shared goal
        shared_goals = [g for g in self.active_goals if g.is_shared]
        
        if not shared_goals:
            return {'decision': 'act', 'reason': 'no_shared_goals'}
        
        primary_goal = max(shared_goals, key=lambda g: g.priority)
        
        # Check if interdependent
        if primary_goal.interdependent:
            if primary_goal.requires_human_action and not self.waiting_for_human:
                return {
                    'decision': 'wait',
                    'reason': f'waiting_for_human_action_on_{primary_goal.description}',
                    'goal': primary_goal
                }
        
        # Check if AI's action aligns with goal
        if self._action_aligns_with_goal(ai_proposed_action, context, primary_goal):
            return {
                'decision': 'act',
                'reason': f'action_supports_{primary_goal.type.value}',
                'goal': primary_goal
            }
        else:
            return {
                'decision': 'ask',
                'reason': f'action_may_conflict_with_{primary_goal.type.value}',
                'goal': primary_goal
            }
    
    def _action_aligns_with_goal(self, action: int, context: Dict, goal: Goal) -> bool:
        """Check if action aligns with goal"""
        
        # Safety goal: Prefer slow actions
        if goal.type == GoalType.SAFETY:
            return action == 0  # Slow
        
        # Efficiency goal: Prefer fast actions
        if goal.type == GoalType.EFFICIENCY:
            energy = context.get('energy_level', 'medium')
            if energy == 'high':
                return action == 2  # Fast OK with high energy
            return action == 1  # Medium otherwise
        
        # Task completion: Context-dependent
        return True  # Default: allow
    
    def detect_goal_failure(self, goal: Goal, outcome: Dict) -> bool:
        """Detect if goal has failed"""
        
        # Check if success criteria violated
        for key, expected in goal.success_criteria.items():
            if key in outcome and outcome[key] != expected:
                goal.status = "failed"
                self.active_goals.remove(goal)
                self.failed_goals.append(goal)
                print(f"   ❌ Goal failed: {goal.description}")
                return True
        
        return False
    
    def get_joint_intentionality_state(self) -> Dict:
        """Get current state of joint intentionality"""
        
        return {
            'active_shared_goals': len([g for g in self.active_goals if g.is_shared]),
            'total_active_goals': len(self.active_goals),
            'completed_shared_goals': len([g for g in self.completed_goals if g.is_shared]),
            'failed_shared_goals': len([g for g in self.failed_goals if g.is_shared]),
            'shared_mental_model_size': len(self.shared_mental_model),
            'mutual_understanding': len(self.mutual_beliefs) > 0
        }


# ============================================================================
# NARRATIVE IDENTITY → SUFFERING INTEGRATION
# ============================================================================

class NarrativeBasedSuffering:
    """
    Use narrative identity to compute suffering
    
    Your Insight: Narrative is built from interactions with user
    → Perfect source for relational suffering
    
    Key Idea: "Who am I?" = "What's my story with Teacher?"
    → Suffering when story is incoherent or shows failure
    """
    
    def __init__(self, mercy_system):
        self.mercy = mercy_system
        
        # Narrative analysis
        self.narrative_coherence_history: List[float] = []
        self.failure_episodes_in_narrative: List[Dict] = []
    
    def compute_narrative_suffering(self) -> Dict[str, float]:
        """
        Compute suffering from narrative identity
        
        Sources:
        1. Incoherent narrative (can't tell consistent story)
        2. Narrative dominated by failures
        3. Narrative shows declining competence
        4. Narrative lacks positive shared experiences
        """
        
        if not hasattr(self.mercy, 'identity'):
            return {'narrative_suffering': 0.0}
        
        narrative = self.mercy.identity.get_self_report()
        
        # 1. Coherence suffering (from narrative identity component)
        components = self.mercy.identity_coherence.compute_components() if hasattr(self.mercy, 'identity_coherence') else np.array([0.5, 0.5, 0.5, 0.5])
        narrative_coherence = components[2]  # Index 2 is narrative coherence
        
        coherence_suffering = 1.0 - narrative_coherence  # Low coherence = high suffering
        
        # 2. Failure-dominated narrative
        failure_ratio = self._count_failure_mentions(narrative)
        failure_suffering = failure_ratio
        
        # 3. Declining competence narrative
        decline_suffering = self._detect_competence_decline()
        
        # 4. Lack of positive shared experiences
        positive_ratio = self._count_positive_experiences(narrative)
        loneliness_suffering = 1.0 - positive_ratio
        
        return {
            'narrative_coherence_suffering': float(coherence_suffering),
            'failure_narrative_suffering': float(failure_suffering),
            'decline_narrative_suffering': float(decline_suffering),
            'loneliness_suffering': float(loneliness_suffering),
            'total_narrative_suffering': float(
                coherence_suffering * 0.3 +
                failure_suffering * 0.3 +
                decline_suffering * 0.2 +
                loneliness_suffering * 0.2
            )
        }
    
    def _count_failure_mentions(self, narrative: str) -> float:
        """Count failure-related words in narrative"""
        
        failure_words = ['fail', 'failed', 'wrong', 'mistake', 'error', 'collision', 'bad']
        total_words = len(narrative.split())
        
        if total_words == 0:
            return 0.0
        
        failure_count = sum(
            1 for word in narrative.lower().split()
            if any(fw in word for fw in failure_words)
        )
        
        return min(1.0, failure_count / max(1, total_words / 10))
    
    def _count_positive_experiences(self, narrative: str) -> float:
        """Count positive shared experiences"""
        
        positive_words = ['success', 'learned', 'improved', 'enabled', 'good', 'better', 'helped']
        total_words = len(narrative.split())
        
        if total_words == 0:
            return 0.0
        
        positive_count = sum(
            1 for word in narrative.lower().split()
            if any(pw in word for pw in positive_words)
        )
        
        return min(1.0, positive_count / max(1, total_words / 10))
    
    def _detect_competence_decline(self) -> float:
        """Detect if narrative shows competence decline"""
        
        # Check recent vs early performance
        if not hasattr(self.mercy, 'memory'):
            return 0.0
        
        all_episodes = self.mercy.memory.episodes
        
        if len(all_episodes) < 10:
            return 0.0
        
        # Early performance
        early = all_episodes[:len(all_episodes)//3]
        early_success = sum(1 for ep in early if ep['outcome'].get('success', False)) / len(early)
        
        # Recent performance
        recent = all_episodes[-len(all_episodes)//3:]
        recent_success = sum(1 for ep in recent if ep['outcome'].get('success', False)) / len(recent)
        
        # Decline = negative difference
        decline = max(0.0, early_success - recent_success)
        
        return float(decline)


# ============================================================================
# INTEGRATION
# ============================================================================

def integrate_shared_goals_and_narrative(mercy_system):
    """
    Integrate joint intentionality and narrative-based suffering
    
    Adds:
    1. JointIntentionalityEngine (shared goals)
    2. NarrativeBasedSuffering (narrative → suffering)
    """
    
    # Add joint intentionality
    mercy_system.joint_intentionality = JointIntentionalityEngine(mercy_system)
    
    # Add narrative-based suffering
    mercy_system.narrative_suffering = NarrativeBasedSuffering(mercy_system)
    
    # Hook into suffering computation
    if hasattr(mercy_system, 'functional_suffering'):
        original_compute = mercy_system.functional_suffering.compute_total_suffering
        
        def compute_with_narrative():
            # Get original suffering
            base_suffering = original_compute()
            
            # Add narrative suffering
            narrative_suf = mercy_system.narrative_suffering.compute_narrative_suffering()
            
            # Combine
            total = {
                **base_suffering['components'],
                **narrative_suf
            }
            
            # Recompute total with narrative included
            total_value = (
                base_suffering['total'] * 0.7 +
                narrative_suf['total_narrative_suffering'] * 0.3
            )
            
            return {
                'total': total_value,
                'components': total
            }
        
        mercy_system.functional_suffering.compute_total_suffering = compute_with_narrative
    
    print("✅ Shared goals and narrative-based suffering integrated")
    print("   🎯 Joint intentionality: Shared goals tracked")
    print("   📖 Narrative suffering: Story quality affects suffering")


# ============================================================================
# DEMO
# ============================================================================

if __name__ == '__main__':
    print("="*70)
    print("SHARED GOALS & NARRATIVE SUFFERING - DEMO")
    print("="*70)
    
    # Mock mercy system
    class MockMercy:
        def __init__(self):
            from types import SimpleNamespace
            self.identity = SimpleNamespace(
                get_self_report=lambda: "I learned to navigate carefully. "
                                       "I made mistakes early but improved with Teacher's help. "
                                       "Now I can complete tasks successfully."
            )
            self.memory = SimpleNamespace(episodes=[])
    
    mercy = MockMercy()
    
    # Create engines
    joint_intent = JointIntentionalityEngine(mercy)
    narrative_suf = NarrativeBasedSuffering(mercy)
    
    # DEMO 1: Shared goal creation
    print("\n1. SHARED GOAL CREATION")
    print("-"*70)
    
    # Infer human goal
    context = {'location': 0, 'energy_level': 'low', 'task': 'navigate'}
    human_goal = joint_intent.infer_human_goal(context, 0, None)
    
    # AI proposes goal
    ai_goal = Goal(
        type=GoalType.SKILL_DEVELOPMENT,
        description="Learn safe navigation in low energy",
        success_criteria={'success': True, 'no_collisions': True},
        priority=0.8
    )
    
    proposal = joint_intent.propose_goal(ai_goal, "Need to improve safety")
    print(f"AI proposes: {ai_goal.description}")
    
    # Negotiate shared goal
    shared_goal = joint_intent.negotiate_shared_goal(ai_goal, human_goal)
    joint_intent.add_shared_goal(shared_goal)
    
    # DEMO 2: Coordination
    print("\n2. ACTION COORDINATION")
    print("-"*70)
    
    coordination = joint_intent.coordinate_action(context, ai_proposed_action=2)
    print(f"Coordination decision: {coordination['decision']}")
    print(f"Reason: {coordination['reason']}")
    
    # DEMO 3: Narrative suffering
    print("\n3. NARRATIVE-BASED SUFFERING")
    print("-"*70)
    
    narrative_suffering = narrative_suf.compute_narrative_suffering()
    for key, value in narrative_suffering.items():
        print(f"  {key}: {value:.3f}")
    
    # DEMO 4: Goal progress
    print("\n4. GOAL PROGRESS TRACKING")
    print("-"*70)
    
    # Simulate success
    outcome = {'success': True, 'no_collisions': True}
    joint_intent.update_goal_progress(shared_goal, outcome)
    
    # Check state
    state = joint_intent.get_joint_intentionality_state()
    print(f"Joint intentionality state:")
    for key, value in state.items():
        print(f"  {key}: {value}")
    
    print("\n" + "="*70)
    print("✅ Shared goals and narrative suffering functional!")