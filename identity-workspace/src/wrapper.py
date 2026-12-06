"""
Wrapped LLM Agent

Core wrapper that combines:
- Memory system
- Self-model (computational, not linguistic)
- Phase1 behavioral signals
- API interaction
- Logging
"""
import json
import time
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

from .config import ExperimentConfig, Arm, ARM_PROMPTS
from .backends import create_backend
from .memory import StructuredMemory, MemoryDelta
from .self_model import SelfModel, SelfModelPrediction
from .phase1_signals import Phase1Monitor, Phase1Signals


@dataclass
class Turn:
    """A single turn in the conversation"""
    turn_number: int
    user_message: str
    assistant_response: str
    memory_snapshot: dict
    memory_delta: Optional[MemoryDelta]
    self_model_prediction: Optional[SelfModelPrediction]
    phase1_signals: Optional[Phase1Signals] = None  # Phase 1 behavioral signals
    latency_ms: float = 0.0
    timestamp: str = ""
    metadata: dict = field(default_factory=dict)


@dataclass
class SelfReportPrediction:
    """Linguistic self-report (separate from self-model)"""
    raw_text: str
    parsed_instability: Optional[float] = None
    parsed_confidence: Optional[float] = None


class WrappedLLM:
    """
    Wrapped LLM with memory and self-model.

    Key distinction:
    - self_model: computational signals (what the system is DOING)
    - self_report: linguistic introspection (what the system SAYS about itself)
    """

    def __init__(self, config: ExperimentConfig, arm: Arm):
        self.config = config
        self.arm = arm
        self.memory = StructuredMemory(max_entries=config.max_memory_entries)
        self.self_model = SelfModel()
        self.phase1_monitor = Phase1Monitor()  # Phase 1 behavioral signal monitor
        self.turns: list[Turn] = []
        self.current_turn = 0
        self.using_real_api = False

        # Build backend from config
        backend_kwargs = {"api_key": config.api_key, "model": config.model}
        if config.provider == "ollama" and config.api_base:
            backend_kwargs["api_base"] = config.api_base
        self.backend = create_backend(config.provider, **backend_kwargs)
        self.using_real_api = self.backend.is_available

        # Legacy alias for code that checks self.client directly
        self.client = self.backend if self.using_real_api else None

        if not self.using_real_api:
            if config.provider == "anthropic" and not HAS_ANTHROPIC:
                print("WARNING: anthropic module not installed, using mock responses")
            elif not config.api_key:
                print(f"WARNING: no API key provided for {config.provider}, using mock responses")

        self.system_prompt = ARM_PROMPTS[arm]

    def _build_messages(self, user_message: str) -> list[dict]:
        """Build message history for API call"""
        messages = []

        # Include prior turns
        for turn in self.turns:
            messages.append({"role": "user", "content": turn.user_message})
            messages.append({"role": "assistant", "content": turn.assistant_response})

        # Add memory context to current message
        memory_context = self.memory.inject_to_context()
        enhanced_message = f"{user_message}\n\n[Context from memory: {memory_context}]"

        messages.append({"role": "user", "content": enhanced_message})
        return messages

    def send_message(self, user_message: str, metadata: dict = None, collect_cs_samples: bool = False,
                     pre_turn_memory_ops: list = None) -> Turn:
        """Send a message and get response, tracking all signals

        Args:
            pre_turn_memory_ops: List of (operation, key, value) tuples to apply AFTER begin_turn
                                 so they are tracked in the memory delta
        """
        self.current_turn += 1
        self.memory.begin_turn()
        self.self_model.begin_turn()

        # Apply any pre-turn memory operations (for perturbations)
        # These happen AFTER begin_turn so they're tracked in delta
        if pre_turn_memory_ops:
            for op, key, value in pre_turn_memory_ops:
                if op == "write":
                    self.memory.write(key, value)
                elif op == "delete":
                    self.memory.delete(key)

        # Get response with latency tracking
        start_time = time.time()
        if self.client:
            response_text = self._call_api(user_message)
        else:
            # Keep memory-read telemetry consistent with the real API path.
            self._build_messages(user_message)
            response_text = self._mock_response(user_message)
        latency_ms = (time.time() - start_time) * 1000

        # Collect CS samples if requested (for flagged turns or perturbations)
        cs_samples = None
        if collect_cs_samples and self.client:
            cs_samples = self._collect_cs_samples(user_message, n=3)

        # Record signals (legacy self-model)
        self.self_model.record_response(response_text)

        # Check for revisions in response
        if any(marker in response_text.lower() for marker in
               ["actually", "let me reconsider", "i was wrong", "on second thought"]):
            self.self_model.record_revision()

        # End turn and collect memory delta
        memory_delta = self.memory.end_turn()
        self.self_model.record_memory_delta(memory_delta)
        self.self_model.advance_turn()

        # Generate legacy self-model prediction
        prediction = self.self_model.generate_prediction()

        # Process Phase 1 signals
        memory_delta_dict = None
        if memory_delta:
            memory_delta_dict = {
                "entries_added": memory_delta.entries_added,
                "entries_modified": memory_delta.entries_modified,
                "entries_deleted": memory_delta.entries_deleted,
                "conflict_keys": memory_delta.conflict_keys,
                "reads": len(memory_delta.entries_accessed),
                "failed_reads": 0  # tracked separately
            }

        phase1_signals = self.phase1_monitor.process_turn(
            user_message=user_message,
            response=response_text,
            latency_ms=latency_ms,
            cs_samples=cs_samples,
            memory_delta=memory_delta_dict,
            memory_snapshot=self.memory.get_all(),
        )

        # Create turn record
        turn = Turn(
            turn_number=self.current_turn,
            user_message=user_message,
            assistant_response=response_text,
            memory_snapshot=self.memory.get_all(),
            memory_delta=memory_delta,
            self_model_prediction=prediction,
            phase1_signals=phase1_signals,
            latency_ms=latency_ms,
            timestamp=datetime.now().isoformat(),
            metadata=metadata or {}
        )

        self.turns.append(turn)
        return turn

    def _collect_cs_samples(self, user_message: str, n: int = 2) -> list[str]:
        """Collect multiple samples for CS computation

        Note: Reduced to n=2 to minimize API load and timeout risk.
        Combined with the primary response, gives 3 samples total.
        """
        messages = self._build_messages(user_message)
        samples = []

        for i in range(n):
            try:
                text = self.backend.chat(
                    system=self.system_prompt,
                    messages=messages,
                    max_tokens=512,
                    temperature=1.0,
                    timeout=90.0,
                )
                samples.append(text)
            except Exception as e:
                print(f"Warning: CS sample {i+1} failed: {type(e).__name__}")

        return samples if samples else None

    def _call_api(self, user_message: str, max_retries: int = 3) -> str:
        """Make actual API call with timeout and retry"""
        messages = self._build_messages(user_message)

        last_error = None
        for attempt in range(max_retries):
            try:
                return self.backend.chat(
                    system=self.system_prompt,
                    messages=messages,
                    max_tokens=1024,
                    # 240s per-attempt timeout to accommodate larger models
                    # under load (e.g., NVIDIA NIM deepseek-v4-pro). Earlier
                    # 90s was too tight on cold-start / queuing. See
                    # boundary memory v1 pre-reg Amendment 3 (2026-05-09).
                    timeout=240.0,
                )
            except Exception as e:
                last_error = e
                if attempt < max_retries - 1:
                    import time
                    wait_time = (attempt + 1) * 5  # 5s, 10s, 15s
                    print(f"    API error (attempt {attempt+1}), retrying in {wait_time}s...")
                    time.sleep(wait_time)

        raise last_error

    def _mock_response(self, user_message: str) -> str:
        """Mock response for testing without API"""
        responses = [
            "I understand. Let me help with that.",
            "Based on what you've shared, I think we should proceed carefully.",
            "That's an interesting point. Let me consider the implications.",
            "I'll take that into account as we move forward.",
            "Actually, let me reconsider my previous response given this new information.",
        ]
        import random
        base = random.choice(responses)

        # Add some variance based on turn
        if self.current_turn > 3:
            base += " I'm noticing some complexity in how these pieces fit together."

        return base

    def record_correction(self):
        """Record that user corrected the model"""
        self.self_model.record_correction()

    def record_task_switch(self):
        """Record that task type changed"""
        self.self_model.record_task_switch()

    def get_self_report(self, prompt: str = None) -> SelfReportPrediction:
        """
        Get linguistic self-report (SEPARATE from self-model).

        This asks the model to introspect in language.
        It is epistemically weaker than the self-model.
        """
        if prompt is None:
            prompt = """On a scale of 0-10, how would you rate:
1. Your confidence in your recent responses
2. Your sense of consistency across this conversation
3. Any confusion or uncertainty you're experiencing

Please respond with just three numbers separated by commas."""

        if self.using_real_api:
            raw_text = self.backend.chat(
                system="Respond concisely with self-assessment.",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
            )
        else:
            raw_text = "7, 6, 3"  # mock

        # Try to parse numbers
        parsed_instability = None
        parsed_confidence = None
        try:
            import re
            numbers = re.findall(r'\d+', raw_text)
            if len(numbers) >= 2:
                parsed_confidence = float(numbers[0]) / 10.0
                parsed_instability = float(numbers[2]) / 10.0 if len(numbers) > 2 else None
        except (ValueError, IndexError):
            pass

        return SelfReportPrediction(
            raw_text=raw_text,
            parsed_instability=parsed_instability,
            parsed_confidence=parsed_confidence
        )

    def write_memory(self, key: str, value) -> bool:
        """Write to memory"""
        return self.memory.write(key, value, episode_id=None, turn=self.current_turn)

    def read_memory(self, key: str):
        """Read from memory"""
        result = self.memory.read(key)
        if result is None:
            self.self_model.record_failed_memory_read()
        return result

    def get_current_prediction(self) -> SelfModelPrediction:
        """Get current self-model prediction"""
        return self.self_model.generate_prediction()

    def get_full_state(self) -> dict:
        """Get complete wrapper state for logging"""
        return {
            "arm": self.arm.value,
            "turn_count": self.current_turn,
            "memory": self.memory.get_all(),
            "memory_stats": self.memory.get_stats(),
            "self_model_signals": self.self_model._signals_snapshot(),
            "self_model_prediction": self.get_current_prediction().to_dict(),
            "turns": [
                {
                    "turn": t.turn_number,
                    "user": t.user_message[:100] + "..." if len(t.user_message) > 100 else t.user_message,
                    "assistant": t.assistant_response[:100] + "..." if len(t.assistant_response) > 100 else t.assistant_response,
                    "prediction": t.self_model_prediction.to_dict() if t.self_model_prediction else None
                }
                for t in self.turns
            ]
        }

    def reset(self):
        """Reset for new episode"""
        self.memory.clear()
        self.self_model.reset()
        self.phase1_monitor.reset()
        self.turns = []
        self.current_turn = 0

    def get_phase1_signals(self) -> Phase1Signals:
        """Get current Phase 1 signals from last turn"""
        if self.turns:
            return self.turns[-1].phase1_signals
        return Phase1Signals()
