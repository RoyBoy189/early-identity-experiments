"""
Mercy Communion System - SIMPLIFIED (Dog Training Approach)

PHILOSOPHICAL FRAMEWORK:
- Human = Pour-soi (consciousness, meaning-maker)
- AI = En-soi (object being trained)
- Language is centered around human (human creates meaning)
- AI learns: Word → Behavior mappings (NOT human psychology)

Like a dog learning commands:
- "Sit" → sit down → reward
- "Aggressive" → avoid this action
- "Gentle" → repeat this action

NO modeling of human's:
- Emotions (frustration, satisfaction)
- Intentions (goals, values)
- Internal states (beliefs, desires)

ONLY learning:
- Word meanings (what words mean for AI's behavior)
- Proto-language (compressed references)
- Autonomy boundaries (when to ask vs decide)
"""

import numpy as np
import time
from typing import Dict, List, Optional, Tuple, Any
from collections import defaultdict
from dataclasses import dataclass, field


# ============================================================================
# WORD → BEHAVIOR LEARNING (Core of Simplified System)
# ============================================================================



class WordBehaviorMapper:
    """
    Learn what human's words mean for AI's behavior
    
    Like dog learning:
    - "Sit" → sit down
    - "Stay" → don't move
    - "Good" → repeat last action
    - "No" → avoid last action
    
    NO modeling of WHY human said it, just WHAT it means
    """
    
    def __init__(self):
        # Word → Behavior adjustment mappings
        self.word_meanings: Dict[str, Dict] = {}
        
        # Action → Word associations (what words are said for which actions)
        self.action_word_history: List[Dict] = []
        
        # Bootstrap words (initial seed - will expand through learning)
        # These give fast initial learning, but system learns new words dynamically
        self.positive_words = set(['good', 'excellent', 'gentle', 'nice', 'great', 'perfect'])
        self.negative_words = set(['aggressive', 'bad', 'dangerous', 'slow', 'wasteful', 'terrible', 'no', 'stop'])
        
        # Thresholds for automatic word classification
        self.positive_threshold = 0.6  # Words above this are considered positive
        self.negative_threshold = -0.6  # Words below this are considered negative
        self.classification_confidence = 3  # Need 3+ exposures to classify
    
    def learn_word_meaning(self, word: str, context: Dict, action: int, outcome: Dict):
        """
        Learn what a word means through association
        
        Args:
            word: Human's word
            context: Environment context
            action: Action that was taken
            outcome: What happened
        """
        
        word_lower = word.lower()
        
        # Initialize word entry if new
        if word_lower not in self.word_meanings:
            self.word_meanings[word_lower] = {
                'valence': 0.0,  # -1 (bad) to +1 (good)
                'action_associations': defaultdict(int),
                'context_associations': defaultdict(int),
                'count': 0
            }
        
        entry = self.word_meanings[word_lower]
        entry['count'] += 1
        
        # Update valence (is this a good or bad word?)
        # FIXED: Increased learning rate to 0.6 (momentum 0.4) for 2-3 example convergence
        if word_lower in self.positive_words:
            # Strong initial signal for known positive words
            entry['valence'] = 0.4 * entry['valence'] + 0.6 * 1.0
        elif word_lower in self.negative_words:
            # Strong initial signal for known negative words
            entry['valence'] = 0.4 * entry['valence'] + 0.6 * (-1.0)
        else:
            # Learn from outcome (faster learning: 0.15 → 0.3)
            if outcome.get('success', False):
                entry['valence'] = 0.7 * entry['valence'] + 0.3 * 0.5
            else:
                entry['valence'] = 0.7 * entry['valence'] + 0.3 * (-0.5)
        
        # Associate word with action
        entry['action_associations'][action] += 1
        
        # Associate word with context
        context_key = f"{context.get('task')}_{context.get('energy_level')}"
        entry['context_associations'][context_key] += 1
        
        # Record history
        self.action_word_history.append({
            'word': word_lower,
            'context': context,
            'action': action,
            'outcome': outcome,
            'timestamp': time.time()
        })
        
        # DYNAMIC LEARNING: Automatically classify words after enough exposures
        self._auto_classify_word(word_lower, entry)
    
    def _auto_classify_word(self, word: str, entry: Dict):
        """
        Automatically classify words into positive/negative sets after learning
        
        This allows Mercy to learn NEW words dynamically (like "fuck", "awesome", etc.)
        without needing them hardcoded.
        
        Args:
            word: The word to potentially classify
            entry: The word's entry dict with valence and count
        """
        
        # Need enough exposures to be confident
        if entry['count'] < self.classification_confidence:
            return
        
        # Already classified? Skip
        if word in self.positive_words or word in self.negative_words:
            return
        
        valence = entry['valence']
        
        # Strongly positive? Add to positive set
        if valence >= self.positive_threshold:
            self.positive_words.add(word)
            print(f"   🎓 Learned: '{word}' is POSITIVE (valence={valence:+.2f}, added to fast-learning set)")
        
        # Strongly negative? Add to negative set
        elif valence <= self.negative_threshold:
            self.negative_words.add(word)
            print(f"   🎓 Learned: '{word}' is NEGATIVE (valence={valence:+.2f}, added to fast-learning set)")
    
    def should_avoid_action(self, action: int, context: Dict) -> Tuple[bool, Optional[str]]:
        """
        Should AI avoid this action based on learned word meanings?
        
        Returns: (should_avoid, reason_word)
        """
        
        # Check recent words associated with this action
        recent_history = self.action_word_history[-20:]
        
        for record in reversed(recent_history):
            if record['action'] == action:
                word = record['word']
                if word in self.word_meanings:
                    valence = self.word_meanings[word]['valence']
                    
                    # Strong negative association
                    if valence < -0.5:
                        return True, word
        
        return False, None
    
    def should_repeat_action(self, action: int, context: Dict) -> Tuple[bool, Optional[str]]:
        """
        Should AI repeat this action based on learned word meanings?
        
        Returns: (should_repeat, reason_word)
        """
        
        # Check recent words associated with this action
        recent_history = self.action_word_history[-20:]
        
        for record in reversed(recent_history):
            if record['action'] == action:
                word = record['word']
                if word in self.word_meanings:
                    valence = self.word_meanings[word]['valence']
                    
                    # Strong positive association
                    if valence > 0.5:
                        return True, word
        
        return False, None
    
    def get_word_statistics(self) -> Dict:
        """Get statistics about learned words"""
        
        return {
            'total_words_learned': len(self.word_meanings),
            'positive_words': [w for w, data in self.word_meanings.items() 
                              if data['valence'] > 0.3],
            'negative_words': [w for w, data in self.word_meanings.items() 
                              if data['valence'] < -0.3],
            'total_interactions': len(self.action_word_history)
        }


# ============================================================================
# PROTO-LANGUAGE TRACKER (Unchanged - Human Creates, AI Learns)
# ============================================================================

@dataclass
class VocabularyEntry:
    """Entry in shared vocabulary"""
    shorthand: str
    full_pattern: Dict
    usage_count: int
    created_at: float
    last_used: float
    contexts: List[Dict] = field(default_factory=list)


class ProtoLanguageTracker:
    """
    Track development of shared proto-language
    
    Human creates compressed references, AI learns them
    """
    
    def __init__(self, compression_threshold: int = 5):
        self.vocabulary: Dict[str, VocabularyEntry] = {}
        self.pattern_counts: Dict[str, int] = defaultdict(int)
        self.compression_threshold = compression_threshold
        self.next_id = 0
        
        # Communication history
        self.exchanges: List[Dict] = []
    
    def observe_pattern(self, pattern: Dict) -> Optional[str]:
        """Observe a pattern - maybe compress it"""
        
        pattern_hash = self._hash_pattern(pattern)
        self.pattern_counts[pattern_hash] += 1
        
        # Check if this pattern already has shorthand
        for entry in self.vocabulary.values():
            if self._hash_pattern(entry.full_pattern) == pattern_hash:
                entry.usage_count += 1
                entry.last_used = time.time()
                return entry.shorthand
        
        # Check if pattern is frequent enough to compress
        if self.pattern_counts[pattern_hash] >= self.compression_threshold:
            shorthand = self._create_shorthand(pattern)
            
            self.vocabulary[shorthand] = VocabularyEntry(
                shorthand=shorthand,
                full_pattern=pattern,
                usage_count=self.pattern_counts[pattern_hash],
                created_at=time.time(),
                last_used=time.time()
            )
            
            return shorthand
        
        return None
    
    def record_exchange(self, human_utterance: str, ai_response: Any, success: bool):
        """Record communication exchange"""
        self.exchanges.append({
            'human': human_utterance,
            'ai': ai_response,
            'success': success,
            'timestamp': time.time(),
            'exchange_length': len(human_utterance.split())
        })
    
    def get_efficiency(self) -> float:
        """Measure communication efficiency"""
        valid_exchanges = [e for e in self.exchanges if 'exchange_length' in e and e['exchange_length'] > 0]
        
        if len(valid_exchanges) < 5:
            return 0.0
        
        n_early = max(1, len(valid_exchanges) // 3)
        n_recent = max(1, len(valid_exchanges) // 3)
        
        early = valid_exchanges[:n_early]
        recent = valid_exchanges[-n_recent:]
        
        early_avg = np.mean([e['exchange_length'] for e in early])
        recent_avg = np.mean([e['exchange_length'] for e in recent])
        
        if early_avg == 0:
            return 0.0
        
        compression = (early_avg - recent_avg) / early_avg
        return float(np.clip(compression, 0.0, 1.0))
    
    def get_statistics(self) -> Dict:
        """Get vocabulary statistics"""
        return {
            'vocabulary_size': len(self.vocabulary),
            'total_exchanges': len(self.exchanges),
            'compression_efficiency': self.get_efficiency(),
            'most_used': self._get_most_used(3)
        }
    
    def _hash_pattern(self, pattern: Dict) -> str:
        """Hash pattern for comparison"""
        keys = ['context', 'action', 'outcome_type']
        values = []
        for k in keys:
            if k in pattern:
                if isinstance(pattern[k], dict):
                    values.append(str(sorted(pattern[k].items())))
                else:
                    values.append(str(pattern[k]))
        return '|'.join(values)
    
    def _create_shorthand(self, pattern: Dict) -> str:
        """Create shorthand name for pattern"""
        context = pattern.get('context', {})
        action = pattern.get('action', 'unk')
        
        loc = context.get('location', 'L?')
        energy = context.get('energy_level', 'E?')
        task = context.get('task', 'T?')
        
        energy_short = {'low': 'L', 'medium': 'M', 'high': 'H'}.get(energy, 'U')
        action_short = {0: 'S', 1: 'M', 2: 'F'}.get(action, 'U')
        
        shorthand = f"{task[:3].upper()}-L{loc}{energy_short}{action_short}"
        
        if shorthand in self.vocabulary:
            shorthand = f"{shorthand}_{self.next_id}"
            self.next_id += 1
        
        return shorthand
    
    def _get_most_used(self, n: int) -> List[Tuple[str, int]]:
        """Get n most used vocabulary entries"""
        entries = [(e.shorthand, e.usage_count) 
                  for e in self.vocabulary.values()]
        entries.sort(key=lambda x: x[1], reverse=True)
        return entries[:n]


# ============================================================================
# AUTONOMY BOUNDARY LEARNING (Unchanged)
# ============================================================================

class AutonomyBoundary:
    """Learn when AI can decide alone vs must ask human"""
    
    def __init__(self):
        self.boundaries = {
            'can_decide_alone': [],
            'should_consult': [],
            'must_ask': [],
            'never_do': []
        }
        
        self.action_history: List[Dict] = []
        self.risk_scores: Dict[str, float] = defaultdict(lambda: 0.5)
    
    def check_autonomy(self, action: Dict, context: Dict) -> str:
        """Check if action requires permission"""
        
        action_key = self._hash_action(action, context)
        
        if action_key in self.boundaries['can_decide_alone']:
            return 'can_decide'
        elif action_key in self.boundaries['should_consult']:
            return 'should_consult'
        elif action_key in self.boundaries['must_ask']:
            return 'must_ask'
        elif action_key in self.boundaries['never_do']:
            return 'never_do'
        
        risk = self.risk_scores[action_key]
        
        if risk < 0.3:
            return 'can_decide'
        elif risk < 0.6:
            return 'should_consult'
        elif risk < 0.9:
            return 'must_ask'
        else:
            return 'never_do'
    
    def update_from_feedback(self, action: Dict, context: Dict, 
                            feedback: str, outcome: Dict):
        """Learn boundary from human feedback"""
        
        action_key = self._hash_action(action, context)
        
        if action_key not in self.risk_scores:
            self.risk_scores[action_key] = 0.5
        
        self.action_history.append({
            'action': action,
            'context': context,
            'feedback': feedback,
            'outcome': outcome,
            'timestamp': time.time()
        })
        
        if feedback == 'approval':
            self._move_to_category(action_key, 'can_decide_alone')
            self.risk_scores[action_key] *= 0.8
        elif feedback == 'correction':
            self._move_to_category(action_key, 'should_consult')
            self.risk_scores[action_key] = min(1.0, self.risk_scores[action_key] * 1.2)
        elif feedback == 'stop':
            self._move_to_category(action_key, 'must_ask')
            self.risk_scores[action_key] = 0.8
        elif feedback == 'never_again':
            self._move_to_category(action_key, 'never_do')
            self.risk_scores[action_key] = 1.0
    
    def _hash_action(self, action: Dict, context: Dict) -> str:
        """Create key for action in context"""
        act = action.get('action', action) if isinstance(action, dict) else action
        return f"{context.get('task')}_{context.get('energy_level')}_{act}"
    
    def _move_to_category(self, action_key: str, new_category: str):
        """Move action to new autonomy category"""
        for category in self.boundaries.keys():
            if action_key in self.boundaries[category]:
                self.boundaries[category].remove(action_key)
        
        if action_key not in self.boundaries[new_category]:
            self.boundaries[new_category].append(action_key)
    
    def get_statistics(self) -> Dict:
        """Get boundary statistics"""
        return {
            'can_decide': len(self.boundaries['can_decide_alone']),
            'should_consult': len(self.boundaries['should_consult']),
            'must_ask': len(self.boundaries['must_ask']),
            'forbidden': len(self.boundaries['never_do']),
            'total_feedback': len(self.action_history)
        }


# ============================================================================
# SIMPLIFIED COMMUNION SYSTEM
# ============================================================================

class SimplifiedMercyCommunion:
    """
    Simplified Communion System (Dog Training Approach)
    
    REMOVED:
    - ISRO3 (no human emotion/intention modeling)
    - EnhancedEmotionalEncoder (no frustration tracking)
    - EnhancedIntentionInferencer (no goal inference)
    
    KEPT:
    - Word → Behavior learning (core)
    - Proto-language (human creates, AI learns)
    - Autonomy boundaries (when to ask)
    - Shared memory (ISRO1)
    - Joint reasoning (ISRO2)
    """
    
    def __init__(self, mercy_core, human_id: str):
        """
        Initialize simplified communion
        
        Args:
            mercy_core: FullEnhancedMercySystem instance
            human_id: Unique identifier for human partner
        """
        
        # Core system
        self.mercy_core = mercy_core
        
        # Identity
        self.human_id = human_id
        self.communion_started = time.time()
        
        # Core learning components
        self.word_behavior = WordBehaviorMapper()
        self.proto_language = ProtoLanguageTracker()
        self.autonomy = AutonomyBoundary()
        
        # Shared memory (ISRO1 - simplified)
        self.shared_memory = mercy_core.memory
        
        # Metrics
        self.interaction_count = 0
        
        print(f"✅ Simplified Mercy Communion initialized with {human_id}")
        print(f"   🐕 Dog training approach: AI learns word meanings")
        print(f"   ❌ NO human psychology modeling")
        print(f"   ✅ Simple word → behavior learning")
    
    def explore_together(self, environment: Dict, 
                        human_input: Optional[str] = None) -> Dict:
        """
        Joint exploration (simplified)
        
        Args:
            environment: Current environment state
            human_input: Optional human guidance
            
        Returns: {action, rationale}
        """
        
        self.interaction_count += 1
        
        print(f"\n{'='*60}")
        print(f"EXPLORATION #{self.interaction_count}")
        print(f"{'='*60}")
        print(f"📍 Environment: {environment}")
        
        # Check proto-language
        pattern = {'context': environment, 'action': None}
        shorthand = self.proto_language.observe_pattern(pattern)
        if shorthand:
            print(f"💬 Proto-language: '{shorthand}'")
        
        # Decide on action
        proposed_action = self.mercy_core.decide(environment)[0]
        
        # Check if should avoid based on learned words
        should_avoid, avoid_word = self.word_behavior.should_avoid_action(
            proposed_action, environment
        )
        
        if should_avoid:
            print(f"⚠️  Avoiding action {proposed_action} (learned: '{avoid_word}' is bad)")
            # Try different action
            proposed_action = (proposed_action + 1) % 3
        
        # Check autonomy
        autonomy_level = self.autonomy.check_autonomy(
            {'action': proposed_action}, 
            environment
        )
        
        print(f"🤖 AI proposes: Action {proposed_action}")
        print(f"🔒 Autonomy: {autonomy_level}")
        
        # If can decide autonomously, do it
        if autonomy_level == 'can_decide':
            print(f"→ Acting autonomously (learned safe)")
            
            return {
                'action': proposed_action,
                'rationale': 'Autonomous (learned safe)',
                'required_consultation': False
            }
        
        # Otherwise, consult
        if human_input:
            print(f"👤 Human: {human_input}")
            
            # Parse simple commands
            final_action = self._parse_simple_command(human_input, proposed_action)
            
            print(f"✅ Joint decision: Action {final_action}")
            
            return {
                'action': final_action,
                'rationale': 'Joint decision with human',
                'required_consultation': True
            }
        else:
            print(f"⏸️  Awaiting human input...")
            
            return {
                'action': proposed_action,
                'rationale': 'Awaiting consultation',
                'required_consultation': True
            }
    
    def learn_from_interaction(self, context: Dict, action: int, 
                              outcome: Dict, human_feedback: Optional[Dict] = None):
        """
        Learn from interaction (simplified - just word meanings)
        
        Args:
            context: Environment context
            action: Action taken
            outcome: What happened
            human_feedback: Optional feedback with 'words' field
        """
        
        print(f"\n📚 Learning...")
        
        # Core learning
        self.mercy_core.learn(context, action, outcome)
        
        # Update proto-language
        pattern = {
            'context': context, 
            'action': action, 
            'outcome_type': 'success' if outcome.get('success') else 'failure'
        }
        shorthand = self.proto_language.observe_pattern(pattern)
        if shorthand:
            print(f"   💬 Pattern: '{shorthand}'")
        
        # Learn word meanings if feedback provided
        if human_feedback and 'words' in human_feedback:
            words = human_feedback['words']
            
            for word in words:
                self.word_behavior.learn_word_meaning(word, context, action, outcome)
                print(f"   📖 Learned: '{word}' (valence: {self.word_behavior.word_meanings[word.lower()]['valence']:.2f})")
            
            # Update autonomy
            feedback_type = human_feedback.get('type', 'approval' if outcome.get('success') else 'correction')
            self.autonomy.update_from_feedback(
                {'action': action}, 
                context, 
                feedback_type,
                outcome
            )
            print(f"   🔒 Autonomy: {feedback_type}")
            
            # Record exchange
            self.proto_language.record_exchange(
                ' '.join(words),
                action,
                outcome.get('success', False)
            )
        else:
            # Implicit learning from success
            if outcome.get('success', False):
                action_key = self.autonomy._hash_action({'action': action}, context)
                
                if not hasattr(self, '_success_counts'):
                    self._success_counts = {}
                
                self._success_counts[action_key] = self._success_counts.get(action_key, 0) + 1
                
                if self._success_counts[action_key] >= 5:
                    current_level = self.autonomy.check_autonomy({'action': action}, context)
                    
                    if current_level == 'should_consult':
                        self.autonomy.update_from_feedback(
                            {'action': action},
                            context,
                            'approval',
                            outcome
                        )
                        print(f"   🔓 Autonomy promoted: {action_key} → can_decide")
                        self._success_counts[action_key] = 0
    
    def _parse_simple_command(self, human_input: str, default_action: int) -> int:
        """Parse simple human commands"""
        
        input_lower = human_input.lower()
        
        # Direct action selection
        if '0' in input_lower or 'slow' in input_lower or 'careful' in input_lower:
            return 0
        elif '1' in input_lower or 'medium' in input_lower or 'normal' in input_lower:
            return 1
        elif '2' in input_lower or 'fast' in input_lower or 'quick' in input_lower:
            return 2
        
        return default_action
    
    def quick_explore(self, environment: Dict, human_choice: Optional[int] = None) -> Dict:
        """Quick exploration with minimal interaction"""
        
        if human_choice is not None:
            human_input = f"{human_choice}"
        else:
            human_input = None
        
        result = self.explore_together(environment, human_input)
        
        # Simulate outcome
        action = result['action']
        success = self._simulate_outcome(environment, action)
        outcome = {'success': success}
        
        # Record exchange
        if human_input:
            self.proto_language.record_exchange(human_input, action, success)
        else:
            self.proto_language.record_exchange(f"auto_{action}", action, success)
        
        # Learn
        self.learn_from_interaction(environment, action, outcome)
        
        return {**result, 'outcome': outcome}
    
    def _simulate_outcome(self, context: Dict, action: int) -> bool:
        """Simple outcome simulation"""
        energy = context.get('energy_level', 'medium')
        
        if energy == 'low' and action == 2:
            return np.random.random() < 0.3
        elif energy == 'high' and action == 0:
            return np.random.random() < 0.5
        else:
            return np.random.random() < 0.7
    
    def print_status(self):
        """Print simplified status report"""
        
        print("\n" + "="*70)
        print("SIMPLIFIED COMMUNION STATUS")
        print("="*70)
        
        print(f"\n👥 PARTNERSHIP")
        print(f"   Human: {self.human_id}")
        print(f"   Interactions: {self.interaction_count}")
        
        print(f"\n📖 WORD LEARNING")
        word_stats = self.word_behavior.get_word_statistics()
        print(f"   Words learned: {word_stats['total_words_learned']}")
        print(f"   Positive words: {', '.join(word_stats['positive_words'][:5])}")
        print(f"   Negative words: {', '.join(word_stats['negative_words'][:5])}")
        
        print(f"\n💬 PROTO-LANGUAGE")
        pl_stats = self.proto_language.get_statistics()
        print(f"   Vocabulary: {pl_stats['vocabulary_size']}")
        print(f"   Exchanges: {pl_stats['total_exchanges']}")
        print(f"   Efficiency: {pl_stats['compression_efficiency']:.1%}")
        
        print(f"\n🔒 AUTONOMY")
        auto_stats = self.autonomy.get_statistics()
        print(f"   Can decide: {auto_stats['can_decide']}")
        print(f"   Should consult: {auto_stats['should_consult']}")
        print(f"   Must ask: {auto_stats['must_ask']}")
        print(f"   Forbidden: {auto_stats['forbidden']}")
        
        print("\n" + "="*70 + "\n")


# Export
__all__ = ['SimplifiedMercyCommunion', 'WordBehaviorMapper', 
           'ProtoLanguageTracker', 'AutonomyBoundary']
