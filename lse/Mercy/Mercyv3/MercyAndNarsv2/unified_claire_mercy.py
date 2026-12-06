"""
Unified Claire-Mercy Runner (Single LLM, Two-Pass Architecture).

This module provides a practical way to run Claire + Mercy using a single LLM
with two different "passes" (prompts). The architecture can later be split
into two separate models when needed.

Usage:
    from unified_claire_mercy import UnifiedAgent, create_unified_agent

    agent = create_unified_agent(ollama_model="qwen2.5:14b")

    # Simple query
    response = agent.respond("Explain how binary search works")
    print(response.text)
    print(f"Personality traits: {response.personality_snapshot}")

    # With user feedback (shapes personality over time)
    agent.user_feedback("too verbose")  # Will make Claire more concise
"""

from dataclasses import dataclass, field
from typing import Optional, Callable, List, Dict, Any
from pathlib import Path
import time
import json
import re

# Mercy imports
from belief_store import BeliefStore
from mercy_core_hybrid import MercyHybridAgent, create_mercy_hybrid_agent
from claire_interface import (
    ClaireInterface,
    ClaireInterfaceConfig,
    CreativeBrief,
    ClaireCandidate,
    ClaireCandidateSet,
    SignalBundle,
    CandidateLabel,
    CandidateProvenance,
    VerificationResult,
    MercyFeedback,
    FeedbackVerdict,
    VerificationStatus,
    create_claire_interface,
    DEFAULT_CLAIRE_CONFIG,
)
from claire_mercy_bridge import ClaireMercyBridge, IntegrationConfig, IntegratedDecision
from claire_signal_placeholder import generate_placeholder_signals


# =============================================================================
# Data Structures
# =============================================================================

@dataclass
class UnifiedResponse:
    """Response from the unified agent."""
    text: str
    query: str

    # Candidate info
    candidate_index: int
    num_candidates: int

    # Verification
    verification_status: str
    was_modified: bool

    # Personality snapshot
    personality_snapshot: Dict[str, float]
    patterns_used: List[str]

    # Signals
    signals: Dict[str, Any]

    # Timing
    generation_time_ms: float
    verification_time_ms: float
    total_time_ms: float

    # Feedback for debugging
    feedback_verdict: str
    avatar_state: Optional[str] = None
    bridge_route: Optional[str] = None
    bridge_abstain: Optional[bool] = None
    bridge_reason: Optional[str] = None


@dataclass
class UnifiedConfig:
    """Configuration for the unified agent."""
    # LLM settings
    ollama_model: str = "qwen2.5:14b"
    ollama_base_url: str = "http://localhost:11434"

    # Generation settings
    num_candidates: int = 3
    base_temperature: float = 0.7

    # Personality persistence
    personality_path: Optional[Path] = None
    session_id: Optional[str] = None

    # Claire settings
    claire_config: ClaireInterfaceConfig = field(default_factory=lambda: DEFAULT_CLAIRE_CONFIG)

    # Mercy settings
    n_states: int = 100
    n_actions: int = 4
    enable_bridge: bool = True


# =============================================================================
# Personality State (Lightweight, for single-LLM mode)
# =============================================================================

@dataclass
class LightweightPersonality:
    """
    Lightweight personality state for single-LLM mode.

    Tracks the 5 trait axes and style patterns without the full
    Claire pipeline overhead.
    """
    # Traits (0.0 to 1.0, start at 0.5)
    boldness: float = 0.5
    verbosity: float = 0.5
    formality: float = 0.5
    hedging: float = 0.5
    warmth: float = 0.5

    # Style patterns learned
    style_patterns: List[Dict] = field(default_factory=list)

    # Feedback history (for drift detection)
    feedback_count: int = 0
    accepted_count: int = 0
    rejected_count: int = 0

    # EMA rate for trait drift
    drift_rate: float = 0.05

    def get_traits_dict(self) -> Dict[str, float]:
        return {
            "boldness": self.boldness,
            "verbosity": self.verbosity,
            "formality": self.formality,
            "hedging": self.hedging,
            "warmth": self.warmth,
        }

    def apply_feedback(self, feedback: MercyFeedback) -> Dict[str, float]:
        """Apply Mercy feedback to drift traits."""
        deltas = {}
        self.feedback_count += 1

        verdict = feedback.verdict

        if verdict == FeedbackVerdict.ACCEPTED:
            self.accepted_count += 1
            # Reinforce current traits slightly
            # No major changes on acceptance

        elif verdict == FeedbackVerdict.REJECTED:
            self.rejected_count += 1
            # General signal to be more cautious
            deltas["boldness"] = self._drift("boldness", -0.02)
            deltas["hedging"] = self._drift("hedging", 0.02)

        elif verdict == FeedbackVerdict.OVER_SPECULATIVE:
            deltas["boldness"] = self._drift("boldness", -0.03)
            deltas["hedging"] = self._drift("hedging", 0.02)

        elif verdict == FeedbackVerdict.TOO_CAUTIOUS:
            deltas["boldness"] = self._drift("boldness", 0.03)
            deltas["hedging"] = self._drift("hedging", -0.02)

        elif verdict == FeedbackVerdict.WRONG_TONE:
            if feedback.tone_hint:
                hint = feedback.tone_hint.lower()
                if "warm" in hint or "friendly" in hint:
                    deltas["warmth"] = self._drift("warmth", 0.03)
                elif "cold" in hint or "professional" in hint:
                    deltas["warmth"] = self._drift("warmth", -0.03)
                if "formal" in hint:
                    deltas["formality"] = self._drift("formality", 0.03)
                elif "casual" in hint or "informal" in hint:
                    deltas["formality"] = self._drift("formality", -0.03)

        elif verdict == FeedbackVerdict.WRONG_LENGTH:
            if feedback.style_hint:
                hint = feedback.style_hint.lower()
                if "short" in hint or "brief" in hint or "concise" in hint:
                    deltas["verbosity"] = self._drift("verbosity", -0.03)
                elif "long" in hint or "detail" in hint or "elaborate" in hint:
                    deltas["verbosity"] = self._drift("verbosity", 0.03)

        return deltas

    def _drift(self, trait: str, delta: float) -> float:
        """Apply EMA drift to a trait with diminishing returns at extremes."""
        current = getattr(self, trait)

        # Diminishing returns at extremes
        if delta > 0:
            effective_delta = delta * self.drift_rate * (1.0 - current)
        else:
            effective_delta = delta * self.drift_rate * current

        new_value = max(0.0, min(1.0, current + effective_delta))
        setattr(self, trait, new_value)
        return effective_delta

    def get_style_guidance(self) -> str:
        """Generate style guidance string for prompts."""
        parts = []

        if self.verbosity > 0.6:
            parts.append("detailed and thorough")
        elif self.verbosity < 0.4:
            parts.append("concise and brief")

        if self.formality > 0.6:
            parts.append("formal tone")
        elif self.formality < 0.4:
            parts.append("casual tone")

        if self.warmth > 0.6:
            parts.append("warm and friendly")
        elif self.warmth < 0.4:
            parts.append("direct and neutral")

        if self.boldness > 0.6:
            parts.append("confident assertions")
        elif self.boldness < 0.4:
            parts.append("careful hedging")

        if not parts:
            return "balanced style"
        return ", ".join(parts)

    def save(self, path: Path) -> None:
        """Save personality state to disk."""
        data = {
            "traits": self.get_traits_dict(),
            "style_patterns": self.style_patterns,
            "feedback_count": self.feedback_count,
            "accepted_count": self.accepted_count,
            "rejected_count": self.rejected_count,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump(data, f, indent=2)

    @classmethod
    def load(cls, path: Path) -> "LightweightPersonality":
        """Load personality state from disk."""
        if not path.exists():
            return cls()

        with open(path) as f:
            data = json.load(f)

        p = cls()
        traits = data.get("traits", {})
        p.boldness = traits.get("boldness", 0.5)
        p.verbosity = traits.get("verbosity", 0.5)
        p.formality = traits.get("formality", 0.5)
        p.hedging = traits.get("hedging", 0.5)
        p.warmth = traits.get("warmth", 0.5)
        p.style_patterns = data.get("style_patterns", [])
        p.feedback_count = data.get("feedback_count", 0)
        p.accepted_count = data.get("accepted_count", 0)
        p.rejected_count = data.get("rejected_count", 0)
        return p


# =============================================================================
# Unified Agent
# =============================================================================

class UnifiedAgent:
    """
    Unified Claire-Mercy agent using single LLM with two passes.

    Pass 1 (Claire role): Generate creative candidates with personality
    Pass 2 (Mercy role): Verify against beliefs, select, generate feedback

    The feedback loop shapes personality over time.
    """

    def __init__(
        self,
        config: UnifiedConfig,
        llm_fn: Optional[Callable[[str, float], str]] = None,
    ):
        """
        Initialize the unified agent.

        Args:
            config: Configuration settings
            llm_fn: Optional LLM function. If None, uses Ollama.
                   Signature: llm_fn(prompt: str, temperature: float) -> str
        """
        self.config = config

        # Initialize LLM function
        if llm_fn is not None:
            self._llm_fn = llm_fn
        else:
            self._llm_fn = self._create_ollama_fn()

        # Initialize belief store
        self.belief_store = BeliefStore()

        # Initialize Claire interface (for verification logic)
        self.claire_interface = create_claire_interface(
            belief_store=self.belief_store,
            config=config.claire_config,
        )

        # Initialize Claire-Mercy bridge (for routing + UI state)
        self.bridge: Optional[ClaireMercyBridge] = None
        if config.enable_bridge:
            self.bridge = ClaireMercyBridge(
                belief_store=self.belief_store,
                config=IntegrationConfig(),
            )

        # Initialize lightweight personality
        if config.personality_path and config.personality_path.exists():
            self.personality = LightweightPersonality.load(config.personality_path)
        else:
            self.personality = LightweightPersonality()

        # Session tracking
        self.session_id = config.session_id or f"session_{int(time.time())}"
        self.turn_count = 0

        # Last response (for user feedback)
        self._last_response: Optional[UnifiedResponse] = None
        self._last_candidate: Optional[ClaireCandidate] = None

    def _create_ollama_fn(self) -> Callable[[str, float], str]:
        """Create LLM function using Ollama."""
        import requests

        def ollama_generate(prompt: str, temperature: float) -> str:
            response = requests.post(
                f"{self.config.ollama_base_url}/api/generate",
                json={
                    "model": self.config.ollama_model,
                    "prompt": prompt,
                    "temperature": temperature,
                    "stream": False,
                },
                timeout=120,
            )
            response.raise_for_status()
            return response.json()["response"]

        return ollama_generate

    def respond(
        self,
        query: str,
        context_tags: Optional[set] = None,
        require_factual: bool = False,
    ) -> UnifiedResponse:
        """
        Generate a response to a query.

        This runs the two-pass architecture:
        1. Claire pass: Generate candidates with personality
        2. Mercy pass: Verify and select best candidate

        Args:
            query: The user's query
            context_tags: Optional context tags for the query
            require_factual: If True, restrict speculation

        Returns:
            UnifiedResponse with the selected response and metadata
        """
        start_time = time.time()
        self.turn_count += 1

        # Infer context tags if not provided
        if context_tags is None:
            context_tags = self._infer_context_tags(query)

        # === PASS 1: Claire (Generate Candidates) ===
        gen_start = time.time()
        candidates = self._claire_pass(query, context_tags, require_factual)
        gen_time = (time.time() - gen_start) * 1000

        # === PASS 2: Mercy (Verify and Select) ===
        verify_start = time.time()
        result = self._mercy_pass(query, candidates, context_tags)
        verify_time = (time.time() - verify_start) * 1000

        total_time = (time.time() - start_time) * 1000

        # Apply feedback to personality
        if result["feedback"]:
            self.personality.apply_feedback(result["feedback"])

            # Auto-save if configured
            if self.config.personality_path:
                self.personality.save(self.config.personality_path)

        # Build response
        selected_idx = result["selected_index"] or 0
        selected_candidate = candidates.candidates[selected_idx]

        bridge_decision = None
        avatar_state = None
        bridge_route = None
        bridge_abstain = None
        bridge_reason = None

        if self.bridge is not None:
            has_code = "```" in selected_candidate.text or "def " in selected_candidate.text
            signals = generate_placeholder_signals(
                response_text=selected_candidate.text,
                has_code=has_code,
            )
            bridge_decision = self.bridge.process_turn(
                claire_signals=signals,
                user_query=query,
                context="unified",
            )
            avatar_state = self._derive_avatar_state(bridge_decision)
            bridge_route = bridge_decision.route.value
            bridge_abstain = bridge_decision.should_abstain
            bridge_reason = bridge_decision.abstain_reason

        response = UnifiedResponse(
            text=selected_candidate.text,
            query=query,
            candidate_index=selected_idx,
            num_candidates=len(candidates.candidates),
            verification_status=result["verification_results"][selected_idx].overall_status.value if result["verification_results"] else "unknown",
            was_modified=bool(result["verification_results"][selected_idx].modifications) if result["verification_results"] else False,
            personality_snapshot=self.personality.get_traits_dict(),
            patterns_used=selected_candidate.provenance.patterns_used if selected_candidate.provenance else [],
            signals={
                "cr": selected_candidate.signal_bundle.cr,
                "nov": selected_candidate.signal_bundle.nov,
            },
            generation_time_ms=gen_time,
            verification_time_ms=verify_time,
            total_time_ms=total_time,
            feedback_verdict=result["feedback"].verdict.value if result["feedback"] else "none",
            avatar_state=avatar_state,
            bridge_route=bridge_route,
            bridge_abstain=bridge_abstain,
            bridge_reason=bridge_reason,
        )

        # Store for potential user feedback
        self._last_response = response
        self._last_candidate = selected_candidate

        return response

    def _claire_pass(
        self,
        query: str,
        context_tags: set,
        require_factual: bool,
    ) -> ClaireCandidateSet:
        """
        Claire pass: Generate creative candidates with personality.
        """
        candidates = []

        # Build base prompt with personality guidance
        style_guidance = self.personality.get_style_guidance()

        base_prompt = f"""You are a helpful assistant. Respond to the user's query.

Style guidance: {style_guidance}

Query: {query}

Response:"""

        # Generate candidates with temperature variations
        temps = [self.config.base_temperature]
        if self.config.num_candidates >= 2:
            temps.append(max(0.3, self.config.base_temperature - 0.2))
        if self.config.num_candidates >= 3:
            temps.append(min(1.0, self.config.base_temperature + 0.2))

        for i, temp in enumerate(temps[:self.config.num_candidates]):
            text = self._llm_fn(base_prompt, temp)

            # Create candidate with signals
            candidate = ClaireCandidate(
                text=text,
                labels=self._detect_labels(text),
                signal_bundle=SignalBundle(
                    cr=0.7,  # Placeholder - would need logprobs
                    cs=None,
                    nov=0.5,  # Placeholder
                    gap_log=None,
                ),
                provenance=CandidateProvenance(
                    source="claire",
                    model_id=self.config.ollama_model,
                    session_id=self.session_id,
                    turn_number=self.turn_count,
                    personality_traits=self.personality.get_traits_dict(),
                    patterns_used=[],
                ),
            )
            candidates.append(candidate)

        return ClaireCandidateSet(
            candidates=candidates,
            context_tags=context_tags,
            creative_brief_id=f"brief_{self.session_id}_{self.turn_count}",
            generation_time_ms=0,  # Filled by caller
        )

    def _mercy_pass(
        self,
        query: str,
        candidate_set: ClaireCandidateSet,
        context_tags: set,
    ) -> Dict:
        """
        Mercy pass: Verify candidates and select best.
        """
        # Use Claire interface for verification
        results = self.claire_interface.verify_candidates(candidate_set)

        # Select best candidate
        selected_idx = self.claire_interface.select_best_candidate(
            candidate_set,
            results,
        )

        if selected_idx is not None:
            feedback = results[selected_idx].feedback
            return {
                "selected_index": selected_idx,
                "selected_text": candidate_set.candidates[selected_idx].text,
                "feedback": feedback,
                "verification_results": results,
                "success": True,
            }
        else:
            # All rejected - use first anyway but with rejection feedback
            return {
                "selected_index": 0,
                "selected_text": candidate_set.candidates[0].text,
                "feedback": MercyFeedback(
                    verdict=FeedbackVerdict.FILTERED,
                    context_tags=context_tags,
                ),
                "verification_results": results,
                "success": False,
            }

    def user_feedback(self, reaction: str) -> Dict[str, float]:
        """
        Process explicit user feedback on the last response.

        This shapes personality based on user reactions like:
        - "too long" / "too verbose"
        - "too short" / "need more detail"
        - "too formal" / "too casual"
        - "too cold" / "warmer please"

        Args:
            reaction: User's reaction string

        Returns:
            Dict of trait deltas applied
        """
        if self._last_candidate is None:
            return {}

        # Generate feedback from user reaction
        feedback = self.claire_interface.generate_style_feedback(
            self._last_candidate,
            reaction,
        )

        if feedback:
            deltas = self.personality.apply_feedback(feedback)

            if self.config.personality_path:
                self.personality.save(self.config.personality_path)

            return deltas

        return {}

    def _detect_labels(self, text: str) -> List[CandidateLabel]:
        """Detect content labels for candidate text."""
        labels = []
        text_lower = text.lower()

        # Speculative markers
        if re.search(r'\b(might|maybe|possibly|perhaps|could be|may be)\b', text_lower):
            labels.append(CandidateLabel.SPECULATIVE)
        if re.search(r'\b(I think|I believe|I suspect)\b', text_lower):
            labels.append(CandidateLabel.SPECULATIVE)

        # Metaphor markers
        if re.search(r'\b(like a|as if|think of it as)\b', text_lower):
            labels.append(CandidateLabel.METAPHOR)

        # Idea markers
        if re.search(r'\b(what if|how about|consider|suggestion)\b', text_lower):
            labels.append(CandidateLabel.IDEA)

        if not labels:
            labels.append(CandidateLabel.FACTUAL_TENTATIVE)

        return labels

    def _infer_context_tags(self, query: str) -> set:
        """Infer context tags from query text."""
        tags = set()
        query_lower = query.lower()

        # Technical indicators
        if any(kw in query_lower for kw in ["code", "function", "class", "api", "debug", "error"]):
            tags.add("technical")
        if any(kw in query_lower for kw in ["python", "javascript", "java", "rust", "go"]):
            tags.add("programming")

        # Question types
        if query_lower.startswith(("how", "why", "what", "when", "where")):
            tags.add("question")
        if "explain" in query_lower:
            tags.add("explanation")

        return tags or {"general"}

    def _derive_avatar_state(self, decision: IntegratedDecision) -> str:
        """Derive avatar state from bridge decision."""
        if decision.should_abstain:
            return "concerned"
        if decision.claire_triggered_l3:
            return "thinking"
        if decision.claire_signals.NOV > 0.5:
            return "energetic"
        return "calm"

    def get_stats(self) -> Dict:
        """Get agent statistics."""
        return {
            "session_id": self.session_id,
            "turn_count": self.turn_count,
            "personality": self.personality.get_traits_dict(),
            "feedback_stats": {
                "total": self.personality.feedback_count,
                "accepted": self.personality.accepted_count,
                "rejected": self.personality.rejected_count,
            },
            "model": self.config.ollama_model,
        }


# =============================================================================
# Factory Function
# =============================================================================

def create_unified_agent(
    ollama_model: str = "qwen2.5:14b",
    personality_path: Optional[str] = None,
    session_id: Optional[str] = None,
    num_candidates: int = 3,
    **kwargs,
) -> UnifiedAgent:
    """
    Create a unified Claire-Mercy agent.

    Args:
        ollama_model: Ollama model to use
        personality_path: Optional path to persist personality state
        session_id: Optional session identifier
        num_candidates: Number of candidates to generate per query
        **kwargs: Additional config options

    Returns:
        UnifiedAgent instance
    """
    config = UnifiedConfig(
        ollama_model=ollama_model,
        personality_path=Path(personality_path) if personality_path else None,
        session_id=session_id,
        num_candidates=num_candidates,
    )

    return UnifiedAgent(config)


# =============================================================================
# CLI Demo
# =============================================================================

if __name__ == "__main__":
    import sys

    print("=" * 60)
    print("Unified Claire-Mercy Agent (Single LLM, Two-Pass)")
    print("=" * 60)
    print()

    # Check for model argument
    model = sys.argv[1] if len(sys.argv) > 1 else "qwen2.5:14b"

    print(f"Creating agent with model: {model}")
    print()

    try:
        agent = create_unified_agent(
            ollama_model=model,
            personality_path="./personality_state.json",
            num_candidates=2,  # Fewer for faster demo
        )

        print(f"Initial personality: {agent.personality.get_traits_dict()}")
        print()

        # Demo query
        query = "Explain what recursion is in programming"
        print(f"Query: {query}")
        print("-" * 40)

        response = agent.respond(query)

        print(f"Response ({response.total_time_ms:.0f}ms):")
        print(response.text[:500] + "..." if len(response.text) > 500 else response.text)
        print()
        print(f"Verification: {response.verification_status}")
        print(f"Feedback verdict: {response.feedback_verdict}")
        print(f"Personality after: {response.personality_snapshot}")

    except Exception as e:
        print(f"Error: {e}")
        print("Make sure Ollama is running and the model is available.")
