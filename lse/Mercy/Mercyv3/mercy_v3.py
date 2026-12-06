"""
Mercy V3.1 "Kairos" - Complete Embodied System

Top-level integration of all components following the revised plan from stuff.txt:
- Fixed-rate Brain (5Hz) with short-circuit (NOT event-driven)
- Body Loop (50Hz) with EKF and safety
- LAP meta-learning
- Information Gain (NOT "FEP")
- Deadlock detection (critical)
- Counterfactual trauma learning
- Basic introspection (NO VLM in core)
- Groundedness CBF

Total: ~1700 LOC core system
"""

import numpy as np
import threading
import time
from typing import Dict, Optional
import sys
import os

# Add paths
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'components'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'loops'))

from loops.body_loop import BodyLoop
from loops.brain_loop import BrainLoop
from components.introspection_engine import IntrospectionEngine
from components.groundedness_cbf import GroundednessCBF
from components.prioritized_memory import HybridMemory


class MercyRobot:
    """
    Complete Mercy V3.1 robot system.
    
    Architecture (per revised plan):
    - Body Loop: 50Hz hard realtime (motor control, safety, state estimation)
    - Brain Loop: Fixed 5Hz with short-circuit (reasoning, learning)
    - Asynchronous communication via thread-safe queues
    - LAP meta-learning for adaptive rates
    - Introspection with groundedness gate
    
    Design Principles:
    - Fixed-rate + short-circuit (NOT event-driven)
    - Information Gain (NOT oversold as FEP)
    - Deadlock detection (anti-Zeno)
    - Counterfactual learning from trauma
    - Basic introspection (VLM optional in Phase 7)
    
    Total: ~1700 LOC
    """
    
    def __init__(self, robot_hardware, user_id: str = "robot", n_actions: int = 5,
                 reward_function=None, oracle_feedback=None):
        """
        Initialize Mercy V3.1 system.

        Args:
            robot_hardware: Hardware interface (e.g., HuskyRobot from PyBullet)
            user_id: User identifier for personalization
            n_actions: Number of discrete actions
            reward_function: Optional custom reward function (uses default if None)
            oracle_feedback: Optional OracleFeedbackManager for CIRL training
        """
        print("\n" + "="*70)
        print("MERCY V3.1 'KAIROS' - EMBODIED AI SYSTEM")
        print("="*70)
        print("\nInitializing components...")
        
        self.hardware = robot_hardware
        self.user_id = user_id
        self.n_actions = n_actions
        
        # Body Loop (50Hz hard realtime)
        print("  [1/5] Body Loop (50Hz)...")
        self.body_loop = BodyLoop(robot_hardware)
        
        # Hybrid Memory (Prioritized + Flashbulb + Counterfactuals)
        print("  [2/5] Memory System (Prioritized + Flashbulb)...")
        self.memory = HybridMemory()
        
        # Brain Loop (Fixed 5Hz + short-circuit) - now with memory integration
        print("  [3/5] Brain Loop (Fixed 5Hz + short-circuit)...")
        self.brain_loop = BrainLoop(self.body_loop, memory=self.memory,
                                     n_actions=n_actions, user_id=user_id,
                                     reward_function=reward_function,
                                     oracle_feedback=oracle_feedback)
        
        # Introspection Engine (Basic mode, NO VLM)
        print("  [4/5] Introspection Engine (Basic mode)...")
        self.introspection = IntrospectionEngine(
            memory=self.memory,
            belief_model=self.brain_loop.mercy,
            vlm=None  # No VLM in core (Phase 7)
        )
        
        # Groundedness CBF (Safety gate)
        print("  [5/5] Groundedness CBF (Safety gate)...")
        self.cbf = GroundednessCBF(min_groundedness=0.7)
        
        # Threads
        self.body_thread = None
        self.brain_thread = None
        
        # Auto introspection monitor
        self._auto_intro_thread = None
        self._auto_intro_stop = threading.Event()
        self._last_intro_episode_checked = -1
        self._auto_intro_interval_episodes = 50
        
        # State
        self.is_running = False
        self.start_time = None
        
        print("\n[OK] Mercy V3.1 initialized successfully!")
        self._print_architecture_summary()
    
    def start(self):
        """Start both Body and Brain loops in separate threads."""
        if self.is_running:
            print("WARNING: System already running")
            return
        
        print("\n" + "="*70)
        print("STARTING MERCY V3.1")
        print("="*70)
        
        self.start_time = time.time()
        self.is_running = True

        # CRITICAL FIX: Reset shutdown flags before restarting threads
        self.body_loop.shutdown_flag = False
        self.brain_loop.shutdown_flag = False
        
        # Start Body (high priority)
        print("\n[1/2] Starting Body Loop (50Hz hard realtime)...")
        self.body_thread = threading.Thread(
            target=self.body_loop.run,
            name="BodyLoop-50Hz",
            daemon=False
        )
        self.body_thread.start()
        
        # Brief delay to ensure Body is running
        time.sleep(0.2)
        
        # Start Brain (normal priority)
        print("[2/2] Starting Brain Loop (Fixed 5Hz + short-circuit)...")
        self.brain_thread = threading.Thread(
            target=self.brain_loop.run,
            name="BrainLoop-5Hz",
            daemon=False
        )
        self.brain_thread.start()
        
        print("\n[OK] Mercy V3.1 is now running!")
        print("  Body: 50Hz | Brain: 5Hz (short-circuit enabled)")
        print("="*70 + "\n")
        
        # Start auto introspection monitor
        if self._auto_intro_thread is None or not self._auto_intro_thread.is_alive():
            self._auto_intro_stop.clear()
            self._auto_intro_thread = threading.Thread(
                target=self._auto_introspection_monitor,
                name="AutoIntrospection",
                daemon=True
            )
            self._auto_intro_thread.start()
    
    def stop(self):
        """Gracefully shutdown both loops."""
        if not self.is_running:
            return
        
        print("\n" + "="*70)
        print("SHUTTING DOWN MERCY V3.1")
        print("="*70)
        
        # Signal shutdown
        self.brain_loop.shutdown()
        self.body_loop.shutdown()
        
        # Wait for threads
        print("\nWaiting for Brain loop to finish...")
        if self.brain_thread:
            self.brain_thread.join(timeout=3.0)
        
        print("Waiting for Body loop to finish...")
        if self.body_thread:
            self.body_thread.join(timeout=3.0)
        
        # Stop auto introspection monitor
        if self._auto_intro_thread:
            self._auto_intro_stop.set()
            self._auto_intro_thread.join(timeout=2.0)
        
        self.is_running = False
        
        runtime = time.time() - self.start_time if self.start_time else 0
        
        print(f"\n[OK] Mercy V3.1 stopped successfully!")
        print(f"  Total runtime: {runtime:.1f}s")
        print("="*70 + "\n")
    
    def set_goal(self, goal: str):
        """Update current goal for Brain."""
        self.brain_loop.current_goal = goal
        print(f"Goal updated: {goal}")
    
    def get_status(self) -> Dict:
        """Get complete system status."""
        return {
            'is_running': self.is_running,
            'runtime': time.time() - self.start_time if self.start_time else 0,
            'body': self.body_loop.get_diagnostics(),
            'brain': self.brain_loop.get_diagnostics(),
            'memory': self.memory.get_diagnostics(),
            'introspection': self.introspection.get_diagnostics(),
            'cbf': self.cbf.get_diagnostics(),
        }
    
    def trigger_introspection(self, reason: str = "manual") -> Dict:
        """
        Manually trigger introspection.
        Useful for testing and debugging.
        """
        print(f"\n[Introspection] Triggered: {reason}")
        try:
            result = self.introspection.introspect()
            result['triggered'] = True
            result['reason'] = reason
            patterns_found = len(result.get('patterns', []))
            rules_found = len(result.get('rules', []))
            print(f"[Introspection] Complete: {patterns_found} patterns, {rules_found} rules")
            return result
        except Exception as e:
            print(f"[Introspection] Error: {e}")
            return {'triggered': False, 'reason': reason, 'error': str(e)}
    
    def _introspection_callback(self):
        """Callback for automatic introspection checks."""
        # Extract LAP (fallback to 0.0 if unavailable)
        lap = 0.0
        try:
            lap_diag = self.brain_loop.mercy.lap_tracker.get_diagnostics()
            if isinstance(lap_diag, dict) and 'goals' in lap_diag:
                goal_laps = [g.get('current_lap', 0.0) for g in lap_diag['goals'].values()]
                lap = float(np.mean(goal_laps)) if goal_laps else 0.0
            elif isinstance(lap_diag, dict):
                lap = float(lap_diag.get('current_lap', 0.0))
        except Exception:
            lap = 0.0
        
        # Information gain bits (unknown here, conservative default)
        ig_bits = 0.0
        
        try:
            if self.introspection.should_introspect(lap, ig_bits):
                result = self.introspection.introspect()
                if result.get('patterns'):
                    print(f"  Auto-introspection: {len(result['patterns'])} patterns found")
        except Exception as e:
            print(f"  [Auto-Introspection] Skipped due to error: {e}")
    
    def _auto_introspection_monitor(self):
        """Background monitor to trigger auto-introspection periodically."""
        while self.is_running and not self._auto_intro_stop.is_set():
            try:
                ep = self.brain_loop.episode_count
                if ep > 0 and ep % self._auto_intro_interval_episodes == 0 and ep != self._last_intro_episode_checked:
                    self._introspection_callback()
                    self._last_intro_episode_checked = ep
            except Exception:
                pass
            time.sleep(0.2)
    
    def print_status(self):
        """Pretty-print system status."""
        status = self.get_status()
        
        print("\n" + "="*70)
        print("MERCY V3.1 - SYSTEM STATUS")
        print("="*70)
        
        runtime = status['runtime']
        print(f"\n⏱️  Runtime: {runtime:.1f}s")
        print(f"   Status: {'RUNNING' if status['is_running'] else 'STOPPED'}")
        
        # Body diagnostics
        body = status['body']
        print(f"\n🤖 BODY LOOP (50Hz Hard Realtime)")
        print(f"   Loop count: {body['loop_count']}")
        print(f"   Mean cycle: {body['mean_loop_time_ms']:.2f}ms")
        print(f"   Max cycle: {body['max_loop_time_ms']:.2f}ms")
        
        # Brain diagnostics
        brain = status['brain']
        print(f"\n🧠 BRAIN LOOP (Fixed 5Hz + Short-Circuit)")
        print(f"   Episodes: {brain['episode_count']}")
        print(f"   Full cycles: {brain['full_cycles']}")
        print(f"   Short-circuits: {brain['short_circuits']}")
        print(f"   Short-circuit rate: {brain['short_circuit_rate']:.1%}")
        print(f"   Compute savings: {brain['compute_savings']:.1%}")
        
        # LAP diagnostics
        lap = brain.get('lap_diagnostics', {})
        if lap:
            print(f"\n📊 LAP META-LEARNING")
            goals = lap.get('goals', {})
            for goal_name, goal_lap in goals.items():
                print(f"   {goal_name}:")
                print(f"     LAP: {goal_lap.get('current_lap', 0):.3f}")
                print(f"     LR mult: {goal_lap.get('lr_multiplier', 1.0):.2f}x")
                print(f"     Stuck: {goal_lap.get('is_stuck', False)}")
                print(f"     Bored: {goal_lap.get('is_bored', False)}")
        
        # Memory diagnostics
        memory = status['memory']
        print(f"\n💾 MEMORY SYSTEM")
        print(f"   Prioritized: {memory['prioritized']['size']}/{memory['prioritized']['capacity']}")
        print(f"   Flashbulb: {memory['flashbulb']['size']}/{memory['flashbulb']['capacity']}")
        print(f"   Total traumas: {memory['flashbulb']['total_traumas']}")
        print(f"   Counterfactuals: {memory['flashbulb']['total_counterfactuals']}")
        
        # Introspection diagnostics
        intro = status['introspection']
        print(f"\n🔍 INTROSPECTION ENGINE")
        print(f"   Mode: {intro['mode']}")
        print(f"   Sessions: {intro['introspection_count']}")
        print(f"   Patterns found: {intro['total_patterns_found']}")
        
        # CBF diagnostics
        cbf = status['cbf']
        print(f"\n🛡️  GROUNDEDNESS CBF")
        print(f"   Ratio: {cbf['groundedness_ratio']:.1%}")
        print(f"   Barrier: h(x) = {cbf['barrier_value']:.3f}")
        print(f"   Safe: {cbf['is_safe']}")
        print(f"   Blocks: {cbf['total_blocks']}")
        
        print("="*70 + "\n")
    
    def _print_architecture_summary(self):
        """Print architecture summary on initialization."""
        print("\n" + "="*70)
        print("ARCHITECTURE SUMMARY (REVISED PER CRITICAL ANALYSIS)")
        print("="*70)
        
        print("\nDesign Decisions:")
        print("  [OK] Fixed 5Hz Brain + short-circuit (NOT event-driven)")
        print("  [OK] Information Gain in bits (NOT oversold as FEP)")
        print("  [OK] Deadlock detection (anti-Zeno behavior)")
        print("  [OK] Counterfactual generation (5 per trauma)")
        print("  [OK] Basic introspection (VLM optional in Phase 7)")
        
        print("\nBody Loop (50Hz - 20ms budget):")
        print("  - StateEstimator (EKF): ~6ms")
        print("  - CognitiveMetrics (IG): ~2ms")
        print("  - SafetyLayer (deadlock): ~2ms")
        print("  - Communication: ~1ms")
        print("  - Margin: ~9ms")
        
        print("\nBrain Loop (Fixed 5Hz - 200ms budget):")
        print("  - Short-circuit path: ~10ms (boring cycles)")
        print("  - Full cognitive cycle: ~200ms (significant events)")
        print("  - LAP-modulated learning: 1.0x-3.0x")
        print("  - Entropy clock: filters noise, watchdog at 2s")
        print("  - Expected savings: 50-80% compute")
        
        print("\nComponents:")
        print("  Body: StateEstimator, CognitiveMetrics, SafetyLayer")
        print("  Brain: LAP, Mercy (IRL), EntropyClock, Controller")
        print("  Memory: Prioritized + Flashbulb + Counterfactuals")
        print("  Meta: Introspection, Groundedness CBF")
        
        print("\nEstimated LOC: ~1700 (core system)")
        print("="*70 + "\n")


# Convenience function
def create_mercy_robot(hardware, user_id: str = "robot") -> MercyRobot:
    """
    Create and return a Mercy V3.1 robot instance.
    
    Args:
        hardware: Robot hardware interface
        user_id: User identifier
        
    Returns:
        MercyRobot instance
    """
    return MercyRobot(hardware, user_id=user_id)

