"""
Human Feedback Manager - Phase 3

Manages human feedback for LAP boost experiments.
Supports:
- Pre-recorded schedules (primary, for reproducibility)
- Keyboard hotkeys (secondary, for demos)
- Feedback logging for analysis
"""

import json
import time
import os
from typing import Dict, Optional


class HumanFeedbackManager:
    """
    Manages human feedback for LAP boost.
    
    Modes:
    - 'scheduled': Use pre-recorded schedule from JSON
    - 'interactive': Keyboard input (requires pynput)
    - 'hybrid': Both scheduled and keyboard
    """
    
    def __init__(self, mode: str = 'scheduled', schedule_file: Optional[str] = None):
        """
        Initialize feedback manager.
        
        Args:
            mode: 'scheduled', 'interactive', or 'hybrid'
            schedule_file: Path to JSON schedule file
        """
        self.mode = mode
        self.schedule = self._load_schedule(schedule_file)
        self.feedback_log = []
        self.last_feedback_episode = -1
        
        # Keyboard listener setup (if interactive)
        self.keyboard_buffer = []
        if mode in ['interactive', 'hybrid']:
            self._setup_keyboard_listener()
    
    def _load_schedule(self, file: Optional[str]) -> Dict:
        """Load pre-recorded feedback schedule from JSON."""
        if file and os.path.exists(file):
            with open(file, 'r') as f:
                schedule = json.load(f)
                print(f"[FeedbackManager] Loaded schedule: {schedule.get('name', 'unnamed')}")
                return schedule
        
        # Default: moderate engagement (boost every 20 episodes)
        return {
            'name': 'default_moderate',
            'boost_every': 20,
            'boost_amount': 0.3,
            'message': 'Good progress!',
        }
    
    def _setup_keyboard_listener(self):
        """Setup keyboard listener for interactive mode."""
        try:
            from pynput import keyboard
            
            def on_press(key):
                try:
                    if hasattr(key, 'char'):
                        if key.char == 'g':  # 'g' for good (strong boost)
                            self.keyboard_buffer.append(('boost', 0.3, 'Good!'))
                        elif key.char == 'b':  # 'b' for mild boost
                            self.keyboard_buffer.append(('boost', 0.1, 'Keep going'))
                        elif key.char == 'q':  # 'q' for query mode
                            self.keyboard_buffer.append(('query', 0.0, 'Query'))
                except:
                    pass
            
            listener = keyboard.Listener(on_press=on_press)
            listener.start()
            print("[FeedbackManager] Keyboard listener active (g=boost, b=mild, q=query)")
        except ImportError:
            print("[FeedbackManager] pynput not installed - keyboard mode disabled")
            print("                  Install with: pip install pynput")
    
    def check_for_feedback(self, episode: int, mercy_instance) -> Dict:
        """
        Check if human feedback should occur this episode.
        
        Args:
            episode: Current episode number
            mercy_instance: Mercy agent (with lap_tracker)
            
        Returns:
            {
                'should_boost': bool,
                'amount': float,
                'message': str,
                'source': 'scheduled' | 'keyboard' | 'none'
            }
        """
        # Check scheduled feedback
        if self.mode in ['scheduled', 'hybrid']:
            scheduled = self._check_schedule(episode)
            if scheduled:
                self._apply_feedback(mercy_instance, scheduled, episode)
                return scheduled
        
        # Check keyboard input
        if self.mode in ['interactive', 'hybrid']:
            keyboard_fb = self._check_keyboard()
            if keyboard_fb:
                self._apply_feedback(mercy_instance, keyboard_fb, episode)
                return keyboard_fb
        
        return {'should_boost': False, 'source': 'none', 'amount': 0.0, 'message': ''}
    
    def _check_schedule(self, episode: int) -> Optional[Dict]:
        """Check if scheduled feedback is due."""
        boost_every = self.schedule.get('boost_every', 20)
        
        # Only boost if it's a multiple and we haven't already boosted this episode
        if episode % boost_every == 0 and episode > 0 and episode != self.last_feedback_episode:
            return {
                'should_boost': True,
                'amount': self.schedule.get('boost_amount', 0.3),
                'message': self.schedule.get('message', 'Feedback'),
                'source': 'scheduled',
                'episode': episode,
            }
        return None
    
    def _check_keyboard(self) -> Optional[Dict]:
        """Check keyboard buffer for input."""
        if self.keyboard_buffer:
            action, amount, message = self.keyboard_buffer.pop(0)
            return {
                'should_boost': action == 'boost',
                'amount': amount,
                'message': message,
                'source': 'keyboard',
            }
        return None
    
    def _apply_feedback(self, mercy_instance, feedback: Dict, episode: int):
        """Apply feedback to Mercy agent (boost LAP persistence)."""
        if feedback['should_boost'] and hasattr(mercy_instance, 'lap_tracker'):
            # Boost persistence for all goals
            lap_tracker = mercy_instance.lap_tracker
            if hasattr(lap_tracker, 'traces'):
                for goal in lap_tracker.traces.keys():
                    lap_tracker.boost_persistence(goal, amount=feedback['amount'])
            
            # Log feedback
            self.feedback_log.append({
                'episode': episode,
                'amount': feedback['amount'],
                'source': feedback['source'],
                'message': feedback['message'],
                'timestamp': time.time(),
            })
            
            self.last_feedback_episode = episode
            
            print(f"[FEEDBACK] Episode {episode}: {feedback['message']} "
                  f"(boost={feedback['amount']:.1f}, source={feedback['source']})")
    
    def save_log(self, filename: str):
        """Save feedback log to JSON for analysis."""
        with open(filename, 'w') as f:
            json.dump(self.feedback_log, f, indent=2)
        print(f"[FeedbackManager] Saved {len(self.feedback_log)} feedback events to {filename}")
    
    def get_statistics(self) -> Dict:
        """Get feedback statistics."""
        return {
            'total_feedback': len(self.feedback_log),
            'total_boost': sum(f['amount'] for f in self.feedback_log),
            'sources': {
                'scheduled': len([f for f in self.feedback_log if f['source'] == 'scheduled']),
                'keyboard': len([f for f in self.feedback_log if f['source'] == 'keyboard']),
            }
        }


# Example usage:
if __name__ == '__main__':
    # Demo
    manager = HumanFeedbackManager(mode='scheduled', 
                                   schedule_file='configs/moderate_engagement.json')
    
    # Simulate 100 episodes
    class MockMercy:
        class LAPTracker:
            traces = {'goal1': {}}
            def boost_persistence(self, goal, amount):
                print(f"    -> Boosted {goal} by {amount}")
        lap_tracker = LAPTracker()
    
    mercy = MockMercy()
    
    for ep in range(100):
        feedback = manager.check_for_feedback(ep, mercy)
        if feedback['should_boost']:
            print(f"Episode {ep}: Feedback applied!")
    
    print(f"\nTotal feedback events: {len(manager.feedback_log)}")

