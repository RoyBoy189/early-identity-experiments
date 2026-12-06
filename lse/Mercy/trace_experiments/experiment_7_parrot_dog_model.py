"""
Trace Experiment 7: The Parrot-Dog Model

INSIGHT: Soi-lang doesn't need complex semantic analysis.
It emerges like dog training:
1. Human reacts with high emotional intensity
2. Mercy remembers the words (like a parrot)
3. Mercy parrots back in similar contexts (like a dog checking)
4. Human reinforces or corrects

This is MUCH simpler and more natural than Experiment 6.
"""

import numpy as np
import matplotlib.pyplot as plt
from collections import defaultdict
import json
from datetime import datetime


class TraumaticWordMemory:
    """
    Mercy remembers words said with HIGH EMOTIONAL INTENSITY
    
    Like a dog remembers:
    - "NO!" (shouted)
    - "GOOD BOY!" (excited)
    - "GENTLE!" (firm)
    
    Not because of semantic meaning, but because of INTENSITY.
    """
    
    def __init__(self):
        self.traumatic_words = {}  # Words that "stuck"
        self.word_history = []  # All words ever heard
    
    def hear_human_utterance(self, context, action, outcome, words, emotional_intensity):
        """
        Human says something - Mercy listens for EMOTIONAL INTENSITY
        
        Like a dog paying attention to HOW you say it, not just WHAT you say
        """
        # Only remember high-intensity words (traumatic)
        if emotional_intensity > 0.6:
            for word in words:
                if word not in self.traumatic_words:
                    # Determine valence from outcome
                    if isinstance(outcome, dict):
                        valence = 'positive' if outcome.get('success', False) else 'negative'
                    else:
                        valence = 'negative' if outcome < 0 else 'positive'
                    
                    self.traumatic_words[word] = {
                        'intensity': emotional_intensity,
                        'valence': valence,
                        'contexts': [],
                        'reinforcement_count': 0
                    }
                
                # Associate word with context
                self.traumatic_words[word]['contexts'].append({
                    'robot_context': context,
                    'action': action,
                    'outcome': outcome,
                    'intensity': emotional_intensity
                })
                
                # Track
                self.word_history.append({
                    'word': word,
                    'intensity': emotional_intensity,
                    'context': context
                })
    
    def find_relevant_word(self, current_context):
        """
        Find traumatic word that applies to current context
        (Like dog remembering "DOWN!" when about to jump)
        """
        best_match = None
        best_similarity = 0.0
        
        for word, data in self.traumatic_words.items():
            for past_context in data['contexts']:
                similarity = self._context_similarity(
                    past_context['robot_context'],
                    current_context
                )
                
                if similarity > best_similarity and similarity > 0.7:
                    best_similarity = similarity
                    best_match = {
                        'word': word,
                        'valence': data['valence'],
                        'past_action': past_context['action'],
                        'intensity': data['intensity']
                    }
        
        return best_match
    
    def _context_similarity(self, context1, context2):
        """Simple context similarity"""
        if context1 == context2:
            return 1.0
        # Simplified: just check if same state
        return 0.5 if context1[0] == context2[0] else 0.0
    
    def reinforce_word(self, word, worked):
        """
        Reinforce or weaken word association
        (Like dog training: reward when correct, ignore when wrong)
        """
        if word in self.traumatic_words:
            if worked:
                self.traumatic_words[word]['reinforcement_count'] += 1
            else:
                self.traumatic_words[word]['reinforcement_count'] -= 1


class ParrotDogActor:
    """
    Actor that PARROTS traumatic words back as queries
    
    Like a dog checking before acting:
    - Dog about to jump → looks at owner → "Down?" (implicitly)
    - Owner nods or says "Down!" → Dog doesn't jump
    """
    
    def __init__(self, memory):
        self.memory = memory
        self.parrot_queries = []
    
    def decide(self, context):
        """
        Decide action OR parrot back traumatic word as query
        """
        # Check if we have traumatic word for this context
        relevant_word = self.memory.find_relevant_word(context)
        
        if relevant_word:
            # Parrot back as query
            query = {
                'type': 'parrot_query',
                'word': relevant_word['word'],
                'valence': relevant_word['valence'],
                'past_action': relevant_word['past_action'],
                'intensity': relevant_word['intensity']
            }
            self.parrot_queries.append(query)
            return query
        
        # No traumatic words apply - explore
        return {
            'type': 'action',
            'action': np.random.randint(0, 3),
            'reason': 'exploration'
        }


class DogTrainerHuman:
    """
    Human who trains Mercy like a dog
    
    Uses:
    - Strong words for bad behavior: "NO!", "TOO FAST!", "CAREFUL!"
    - Strong words for good behavior: "GOOD!", "PERFECT!", "YES!"
    - Neutral words for okay behavior: "fine", "okay"
    """
    
    def __init__(self):
        self.vocabulary = {
            # Negative words (said with high intensity when bad outcome)
            'aggressive': {'intensity': 0.9, 'valence': 'negative', 'speed': 'fast'},
            'rough': {'intensity': 0.8, 'valence': 'negative', 'speed': 'fast'},
            'slow': {'intensity': 0.7, 'valence': 'negative', 'speed': 'slow'},
            'wasteful': {'intensity': 0.7, 'valence': 'negative', 'energy': 'high'},
            
            # Positive words (said with high intensity when good outcome)
            'good': {'intensity': 0.9, 'valence': 'positive'},
            'perfect': {'intensity': 1.0, 'valence': 'positive'},
            'gentle': {'intensity': 0.8, 'valence': 'positive', 'speed': 'slow'},
            
            # Neutral words (low intensity)
            'okay': {'intensity': 0.2, 'valence': 'neutral'},
            'fine': {'intensity': 0.3, 'valence': 'neutral'}
        }
        
        self.emotional_state = 'content'
        self.utterance_history = []
    
    def give_feedback(self, context, action, outcome):
        """
        React to robot action with words + emotional intensity
        
        Like dog training:
        - Bad outcome → strong negative word
        - Good outcome → strong positive word
        - Neutral → weak word
        """
        success = outcome['success']
        speed = outcome['speed']
        
        # Choose word based on outcome and context
        if not success:
            # Failure - use strong negative word
            if speed == 'fast':
                word = 'aggressive'
            elif speed == 'slow':
                word = 'slow'
            else:
                word = 'rough'
        elif success:
            # Success - use positive word
            if speed == 'slow' and context[1] == 'low':  # Slow when low energy = good
                word = 'gentle'
            else:
                word = 'good'
        else:
            word = 'okay'
        
        word_data = self.vocabulary[word]
        
        # Emotional intensity varies
        base_intensity = word_data['intensity']
        
        # Increase intensity if frustrated (multiple failures)
        recent_utterances = self.utterance_history[-5:]
        if len([u for u in recent_utterances if u['valence'] == 'negative']) >= 3:
            base_intensity = min(1.0, base_intensity * 1.3)
            self.emotional_state = 'frustrated'
        else:
            self.emotional_state = 'content'
        
        utterance = {
            'words': [word],
            'emotional_intensity': base_intensity,
            'valence': word_data['valence'],
            'feedback': 1.0 if success else -1.0
        }
        
        self.utterance_history.append(utterance)
        return utterance
    
    def respond_to_parrot_query(self, query, context):
        """
        Mercy parrots back: "Aggressive?"
        Human responds: "Yes!" or "No" or provides new word
        
        Like dog training: reinforce or correct
        """
        word = query['word']
        valence = query['valence']
        
        # Check if word applies to current context
        # (Simplified: assume human knows if word applies)
        
        if valence == 'negative':
            # Negative word - should we avoid this action?
            # If past action led to negative word, human says "yes, don't do that"
            return {
                'response': 'yes',  # "Yes, that would be aggressive"
                'action_advice': 'avoid',
                'alternative_action': (query['past_action'] + 1) % 3  # Try different action
            }
        else:
            # Positive word - should we do this action?
            return {
                'response': 'yes',  # "Yes, be gentle"
                'action_advice': 'do_it',
                'alternative_action': query['past_action']
            }


def run_experiment_7():
    """
    Test the Parrot-Dog model
    
    Compare to Experiment 6 (complex interpretation):
    - Simpler mechanism (operant conditioning)
    - More natural learning (like dog training)
    - Faster vocabulary growth (traumatic words stick immediately)
    """
    print("="*70)
    print("TRACE EXPERIMENT 7: The Parrot-Dog Model")
    print("="*70)
    
    print("\nLike training a dog:")
    print("  1. Robot does something")
    print("  2. Human reacts with STRONG WORDS (high intensity)")
    print("  3. Robot remembers traumatic words")
    print("  4. Robot parrots back in similar situations")
    print("  5. Human reinforces or corrects")
    
    # Environment (from Exp 5)
    from experiment_5_proper_revisitation import RealisticTaskEnvironment
    
    env = RealisticTaskEnvironment()
    memory = TraumaticWordMemory()
    actor = ParrotDogActor(memory)
    human = DogTrainerHuman()
    
    rewards = []
    parrot_queries_over_time = []
    vocab_size_over_time = []
    
    print("\nRunning 200 episodes...")
    
    for episode in range(200):
        context = env.reset_task()
        episode_reward = 0
        
        # Actor decides (might parrot)
        decision = actor.decide(context)
        
        if decision['type'] == 'parrot_query':
            # Mercy parrots: "Aggressive?"
            parrot_queries_over_time.append(1)
            
            # Human responds
            human_response = human.respond_to_parrot_query(decision, context)
            action = human_response['alternative_action']
            
            # Reinforce word
            worked = (human_response['action_advice'] == 'do_it')
            memory.reinforce_word(decision['word'], worked)
        
        else:
            # Normal action
            action = decision['action']
            parrot_queries_over_time.append(0)
        
        # Execute
        next_context, outcome = env.step(action)
        
        # Human feedback (with words!)
        utterance = human.give_feedback(context, action, outcome)
        
        # Mercy hears words
        memory.hear_human_utterance(
            context, action, outcome,
            utterance['words'],
            utterance['emotional_intensity']
        )
        
        episode_reward += utterance['feedback']
        rewards.append(episode_reward)
        vocab_size_over_time.append(len(memory.traumatic_words))
        
        if (episode + 1) % 50 == 0:
            print(f"  Episode {episode + 1}: {len(memory.traumatic_words)} traumatic words, "
                  f"{sum(parrot_queries_over_time)} parrot queries")
    
    # Analysis
    print("\n" + "="*70)
    print("RESULTS")
    print("="*70)
    
    print(f"\nTotal reward: {sum(rewards):.1f}")
    print(f"Avg reward: {np.mean(rewards):.2f}")
    print(f"Parrot queries: {sum(parrot_queries_over_time)}")
    print(f"Traumatic words learned: {len(memory.traumatic_words)}")
    
    print(f"\nSoi-lang vocabulary (emerged from training):")
    for word, data in sorted(memory.traumatic_words.items(), 
                            key=lambda x: x[1]['intensity'], 
                            reverse=True):
        print(f"  '{word}': {data['valence']} (intensity={data['intensity']:.2f}, "
              f"reinforced {data['reinforcement_count']} times)")
    
    print(f"\nWord usage history (first 10 traumatic words):")
    for i, entry in enumerate(memory.word_history[:10]):
        print(f"  {i+1}. '{entry['word']}' (intensity={entry['intensity']:.2f})")
    
    # Comparison to Experiment 6
    print("\n" + "="*70)
    print("COMPARISON TO EXPERIMENT 6 (Complex Interpretation)")
    print("="*70)
    
    print("\nExperiment 6 (Complex):")
    print("  - 2 terms emerged (after 175 episodes)")
    print("  - Complex semantic analysis")
    print("  - Gap surfacing + interpretation")
    
    print(f"\nExperiment 7 (Parrot-Dog):")
    print(f"  - {len(memory.traumatic_words)} words learned")
    print("  - Simple operant conditioning")
    print("  - Direct word association")
    
    print("\nKey Differences:")
    print("  [+] Parrot-Dog is SIMPLER (no complex interpretation)")
    print("  [+] Parrot-Dog is FASTER (words stick immediately)")
    print("  [+] Parrot-Dog is more NATURAL (like dog training)")
    print("  [+] Vocabulary grows from EMOTIONAL INTENSITY, not analysis")
    
    # Visualization
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    # Cumulative reward
    axes[0, 0].plot(np.cumsum(rewards), linewidth=2, color='green')
    axes[0, 0].set_xlabel('Episode')
    axes[0, 0].set_ylabel('Cumulative Reward')
    axes[0, 0].set_title('Performance (Parrot-Dog Model)')
    axes[0, 0].grid(True, alpha=0.3)
    
    # Parrot queries over time
    axes[0, 1].plot(np.cumsum(parrot_queries_over_time), linewidth=2, color='orange')
    axes[0, 1].set_xlabel('Episode')
    axes[0, 1].set_ylabel('Cumulative Parrot Queries')
    axes[0, 1].set_title('How Often Mercy Parrots Back')
    axes[0, 1].grid(True, alpha=0.3)
    
    # Vocabulary growth
    axes[1, 0].plot(vocab_size_over_time, linewidth=2, color='purple')
    axes[1, 0].set_xlabel('Episode')
    axes[1, 0].set_ylabel('Traumatic Words Learned')
    axes[1, 0].set_title('Vocabulary Growth (Soi-lang Emergence)')
    axes[1, 0].grid(True, alpha=0.3)
    
    # Word intensity distribution
    words = list(memory.traumatic_words.keys())
    intensities = [memory.traumatic_words[w]['intensity'] for w in words]
    colors_bar = ['red' if memory.traumatic_words[w]['valence'] == 'negative' else 'green' 
                  for w in words]
    axes[1, 1].bar(range(len(words)), intensities, color=colors_bar, alpha=0.7)
    axes[1, 1].set_xticks(range(len(words)))
    axes[1, 1].set_xticklabels(words, rotation=45, ha='right')
    axes[1, 1].set_ylabel('Emotional Intensity')
    axes[1, 1].set_title('Traumatic Words (Red=Negative, Green=Positive)')
    axes[1, 1].grid(True, alpha=0.3, axis='y')
    
    plt.tight_layout()
    plt.savefig('trace_experiments/experiment_7_results.png', dpi=150)
    print("\n[PLOTS] Saved to: trace_experiments/experiment_7_results.png")
    
    # Save data
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    with open(f'trace_experiments/experiment_7_data_{timestamp}.json', 'w') as f:
        json.dump({
            'avg_reward': float(np.mean(rewards)),
            'parrot_queries': int(sum(parrot_queries_over_time)),
            'vocabulary_size': len(memory.traumatic_words),
            'traumatic_words': {
                word: {
                    'intensity': float(data['intensity']),
                    'valence': data['valence'],
                    'reinforcement_count': data['reinforcement_count'],
                    'contexts_seen': len(data['contexts'])
                }
                for word, data in memory.traumatic_words.items()
            }
        }, f, indent=2)
    
    print(f"[DATA] Saved to: trace_experiments/experiment_7_data_{timestamp}.json")
    
    # THE INSIGHT
    print("\n" + "="*70)
    print("THE INSIGHT: SOI-LANG IS DOG TRAINING")
    print("="*70)
    
    print("\nSoi-lang doesn't need:")
    print("  X Complex semantic analysis")
    print("  X Gap interpretation algorithms")
    print("  X Pattern extraction")
    
    print("\nSoi-lang only needs:")
    print("  [+] Emotional intensity detection")
    print("  [+] Word-context association")
    print("  [+] Parrot-back mechanism")
    print("  [+] Reinforcement from human")
    
    print("\nThis is exactly how:")
    print("  - Dogs learn: 'NO!', 'GOOD BOY!', 'GENTLE!'")
    print("  - Parrots learn: High-intensity words stick")
    print("  - Children learn: Emotional moments create vocabulary")
    
    print("\nMercy learns like a trainable companion, not an analytical system.")
    
    return {
        'rewards': rewards,
        'parrot_queries': sum(parrot_queries_over_time),
        'vocabulary': memory.traumatic_words
    }


if __name__ == "__main__":
    results = run_experiment_7()
