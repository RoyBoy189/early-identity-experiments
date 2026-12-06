"""
Mercy v1.01 Core - Hybrid Integration

Integrates all v1.01 enhancements into v1.0 base:
1. Silence Interpreter (fixes 0% silence learning)
2. Exploration Strategy (fixes action diversity)
3. Adaptive Transfer Engine (balances coverage vs accuracy)

Research Foundation:
- Andreas (2022): Language Models as Agent Models
- Blundell et al. (2016): Model-Free Episodic Control
- Dudai (2004): Memory consolidation
- Finn et al. (2017): MAML meta-learning
- Pan & Yang (2010): Transfer learning survey
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from mercy_v1.mercy_v1_core import MercyV1
from mercy_v1_01.perception.silence_interpreter import SilenceInterpreter, SilenceType
from mercy_v1_01.decision.exploration_strategy import ExplorationStrategy, ExplorationMode
from mercy_v1_01.learning.adaptive_transfer_engine import AdaptiveTransferEngine


class MercyV101(MercyV1):
    """
    Mercy v1.01 - Enhanced with silence, exploration, and adaptive transfer
    
    Fixes from v1.0:
    - Silence learning: 0% → 30-50%
    - Action diversity: 1 action → 3 actions
    - Transfer coverage: 15% → 30-40% (adaptive)
    - Learning improvement: flat → positive
    
    Key Innovations:
    1. Silence as first-class pedagogical signal
    2. Adaptive exploration (epsilon-greedy + UCB + meta-learning)
    3. 3-tier transfer (high/medium/low confidence)
    4. Meta-learning (learn when to transfer)
    """
    
    def __init__(self, config=None):
        """Initialize Mercy v1.01 with all enhancements"""
        
        # Initialize v1.0 base
        super().__init__(config)
        
        # === V1.01 ENHANCEMENTS ===
        
        # 1. Silence Interpreter
        self.silence_interpreter = SilenceInterpreter(
            thinking_threshold=3.0,
            figure_it_out_threshold=7.0,
            should_know_threshold=12.0,
            timeout_threshold=20.0
        )
        
        # 2. Exploration Strategy
        self.exploration_strategy = ExplorationStrategy(
            n_actions=3,
            mode=ExplorationMode.ADAPTIVE,
            initial_epsilon=0.3,
            min_epsilon=0.05,
            epsilon_decay=0.995
        )
        
        # 3. Adaptive Transfer Engine (replaces v1.0 transfer)
        self.adaptive_transfer = AdaptiveTransferEngine(
            episodic_memory=self.episodic_memory
        )
        
        # Connect silence interpreter to gap processor
        self.gap_processor.silence_interpreter = self.silence_interpreter
        
        # Replace transfer engine in gap processor
        self.gap_processor.transfer = self.adaptive_transfer
        
        # Connect adaptive transfer to decision maker for override
        self.decision_maker.transfer_engine = self.adaptive_transfer
        
        print("✅ Mercy v1.01 initialized with:")
        print("   - Silence Interpreter")
        print("   - Adaptive Exploration")
        print("   - 3-Tier Transfer Engine")
    
    def decide(self, state):
        """Enhanced decision with exploration"""
        
        # Get base decision from v1.0
        decision = super().decide(state)
        
        # Add exploration if action decision
        if decision.type == 'action':
            # Use exploration strategy
            action, source = self.exploration_strategy.select_action(
                context=state,
                greedy_action=decision.action,
                confidence=decision.confidence
            )
            
            decision.action = action
            decision.source = source
        
        return decision
    
    def learn(self, state, action, outcome, feedback):
        """Enhanced learning with exploration and transfer updates"""
        
        # Base learning from v1.0
        result = super().learn(state, action, outcome, feedback)
        
        # Update exploration strategy
        self.exploration_strategy.update(
            context=state,
            action=action,
            reward=feedback.get('reward', 0.0),
            success=outcome.get('success', False)
        )
        
        # Update adaptive transfer performance tracking
        self.adaptive_transfer.update_performance(
            reward=feedback.get('reward', 0.0)
        )
        
        # Validate transfer if this was a transferred context
        self.adaptive_transfer.validate_transfer(state, outcome)
        
        return result
    
    def handle_gap(self, gap, state, simulated_response=None, simulated_outcome=None):
        """Enhanced gap handling with silence interpretation"""
        
        # If simulated response provided, set it
        if simulated_response is not None:
            self.gap_processor.set_simulated_response(simulated_response)
        if simulated_outcome is not None:
            self.gap_processor.set_simulated_outcome(simulated_outcome)
        
        # Process gap (will use silence interpreter internally)
        resolution = self.gap_processor.process_gap(gap, state)
        
        # Store for learning phase
        self._pending_gap = resolution
        
        # Track metrics
        self.metrics.track_gap_resolution(resolution)
        
        return resolution.action
    
    def end_episode(self):
        """Enhanced episode end with exploration decay"""
        
        # Base episode end from v1.0
        result = super().end_episode()
        
        # Decay exploration
        self.exploration_strategy.end_episode()
        
        return result
    
    def get_statistics(self):
        """Enhanced statistics with v1.01 metrics"""
        
        # Get base stats from v1.0
        stats = super().get_statistics()
        
        # Add v1.01 stats
        stats['silence_stats'] = self.silence_interpreter.get_statistics()
        stats['exploration_stats'] = self.exploration_strategy.get_statistics()
        stats['adaptive_transfer_stats'] = self.adaptive_transfer.get_statistics()
        
        # Compute v1.01 specific metrics
        silence_stats = stats['silence_stats']
        if silence_stats['total'] > 0:
            stats['silence_learning_rate'] = (
                (silence_stats['counts']['should_know'] + 
                 silence_stats['counts']['figure_it_out']) / 
                silence_stats['total']
            )
        else:
            stats['silence_learning_rate'] = 0.0
        
        exploration_stats = stats['exploration_stats']
        stats['action_diversity'] = exploration_stats['actions_tried']
        
        transfer_stats = stats['adaptive_transfer_stats']
        stats['transfer_coverage'] = transfer_stats['coverage_percentage']
        
        return stats
    
    def print_status(self):
        """Enhanced status with v1.01 metrics"""
        
        stats = self.get_statistics()
        
        print(f"\n{'='*70}")
        print(f"MERCY v1.01 STATUS")
        print(f"{'='*70}")
        
        # Performance
        print(f"\n[PERFORMANCE]")
        perf = stats['performance']
        print(f"  Reward: {perf['avg_reward']:.3f}")
        print(f"  Success Rate: {perf['success_rate']:.1%}")
        print(f"  Episodes: {self.episodes_completed}, Steps: {self.total_steps}")
        
        # Silence Learning (NEW)
        print(f"\n[SILENCE LEARNING] (v1.01)")
        silence = stats['silence_stats']
        if silence['total'] > 0:
            print(f"  Total: {silence['total']}")
            print(f"  Explicit: {silence['counts']['explicit_teaching']} ({silence['percentages']['explicit_teaching']:.1f}%)")
            print(f"  Should Know: {silence['counts']['should_know']} ({silence['percentages']['should_know']:.1f}%)")
            print(f"  Figure It Out: {silence['counts']['figure_it_out']} ({silence['percentages']['figure_it_out']:.1f}%)")
            print(f"  Silence Rate: {stats['silence_learning_rate']:.1%}")
        else:
            print(f"  No gaps processed yet")
        
        # Exploration (NEW)
        print(f"\n[EXPLORATION] (v1.01)")
        exploration = stats['exploration_stats']
        print(f"  Actions Tried: {exploration['actions_tried']}/3")
        print(f"  Exploration Rate: {exploration['exploration_rate']:.1%}")
        print(f"  Current Epsilon: {exploration['current_epsilon']:.3f}")
        print(f"  Explorations: {exploration['explorations']}")
        print(f"  Exploitations: {exploration['exploitations']}")
        
        # Adaptive Transfer (NEW)
        print(f"\n[ADAPTIVE TRANSFER] (v1.01)")
        transfer = stats['adaptive_transfer_stats']
        print(f"  Total Transfers: {transfer['total_transfers']}")
        print(f"  Avg Coverage: {transfer['avg_coverage_per_gap']:.1f} contexts/gap")
        print(f"  Coverage: {transfer['coverage_percentage']:.1f}%")
        print(f"  Tier Breakdown:")
        print(f"    High: {transfer['tier_breakdown']['high']}")
        print(f"    Medium: {transfer['tier_breakdown']['medium']}")
        print(f"    Low: {transfer['tier_breakdown']['low']}")
        if transfer['validation']['validated'] > 0:
            print(f"  Validation:")
            print(f"    Validated: {transfer['validation']['validated']}")
            print(f"    Rejected: {transfer['validation']['rejected']}")
        
        # Memory
        print(f"\n[MEMORY]")
        print(f"  Episodic: {stats['episodic_count']} episodes")
        print(f"  Gap Resolutions: {stats['gap_resolutions']}")
        print(f"  Consolidated: {stats['consolidations']}")
        
        # Decision Sources
        print(f"\n[DECISION SOURCES]")
        dec = stats['decision_stats']
        total_decisions = sum(dec.values())
        if total_decisions > 0:
            for source, count in dec.items():
                print(f"  {source}: {count} ({count/total_decisions*100:.1f}%)")
        
        # Identity
        print(f"\n[IDENTITY]")
        identity = stats['identity_metrics']
        print(f"  Vocabulary: {identity['vocabulary_size']} words")
        print(f"  Behavioral Consistency: {identity['consistency']:.1%}")
        print(f"  Preferred Action: {identity['preferred_action']}")
        
        print(f"\n{'='*70}\n")
    
    def __repr__(self):
        stats = self.get_statistics()
        return (f"MercyV101(episodes={self.episodes_completed}, "
                f"gaps={stats['gaps_surfaced']}, "
                f"silence_rate={stats['silence_learning_rate']:.1%}, "
                f"actions={stats['action_diversity']}, "
                f"coverage={stats['transfer_coverage']:.1f}%)")
