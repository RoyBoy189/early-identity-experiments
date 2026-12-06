"""
Coding Context & Control Vector for MERCY.

Defines:
- CodingContext: Feature hash for state representation (bounded, compressible)
- ControlVector: Discrete action space for style hints (small, tractable)
- MercyControlPolicy: Confidence-gated control selection with fallback
- SchematicEyes integration: Automatic spec-to-code grounding

CRITICAL DESIGN DECISION:
    MERCY does NOT choose completions.
    MERCY chooses a small, discrete control vector that shapes generation:
    - Prompt hints (inject style preferences)
    - Decoding policy tweaks
    - Tool/rule routing

    This makes the Q-table assumption valid: n_states × n_actions is tractable.
"""

import numpy as np
from dataclasses import dataclass
from typing import Tuple, Dict, List, Optional
from enum import Enum

from belief_store import BeliefStore
from data_structures import BeliefSource

# SchematicEyes integration
try:
    from schematic_eyes import SchematicEyes, SchematicEyesConfig, create_schematic_eyes
    SCHEMATIC_EYES_AVAILABLE = True
except ImportError:
    SCHEMATIC_EYES_AVAILABLE = False
    SchematicEyes = None
    SchematicEyesConfig = None


# ═══════════════════════════════════════════════════════════════════════════════
# CODING CONTEXT (State Representation)
# ═══════════════════════════════════════════════════════════════════════════════

class Language(Enum):
    PYTHON = "python"
    TYPESCRIPT = "typescript"
    JAVASCRIPT = "javascript"
    OTHER = "other"


class FileKind(Enum):
    MODULE = "module"
    TEST = "test"
    CONFIG = "config"
    SCRIPT = "script"
    NOTEBOOK = "notebook"


class EditRegion(Enum):
    FUNCTION_BODY = "function_body"
    CLASS_DEF = "class_def"
    TOP_LEVEL = "top_level"
    IMPORT_SECTION = "import_section"


class ProjectStyle(Enum):
    FLASK = "flask"
    FASTAPI = "fastapi"
    DJANGO = "django"
    REACT = "react"
    GENERIC = "generic"


class RejectRate(Enum):
    LOW = "low"        # <20%
    MEDIUM = "medium"  # 20-50%
    HIGH = "high"      # >50%


# ═══════════════════════════════════════════════════════════════════════════════
# ENHANCED STATE DIMENSIONS (v0.3)
# These are WHERE THE INTELLIGENCE LIVES - bad bucketing = oscillation failure
# ═══════════════════════════════════════════════════════════════════════════════

class TaskType(Enum):
    """
    What kind of task is the user working on?
    
    CRITICAL: User preferences DIFFER between these.
    - New feature: verbose explanations welcome
    - Bug fix: brevity preferred, get to the point
    - Refactor: careful, preserve behavior
    - Docs: focus on clarity
    """
    NEW_FEATURE = "new_feature"  # "add", "implement", "create", "build"
    BUG_FIX = "bug_fix"          # "fix", "bug", "broken", "error", "issue"
    REFACTOR = "refactor"        # "refactor", "clean", "improve", "simplify"
    DOCS = "docs"                # "document", "comment", "explain", "docstring"
    UNKNOWN = "unknown"


class CodeMaturity(Enum):
    """
    How mature is the codebase?
    
    CRITICAL: User preferences DIFFER between these.
    - Greenfield: more freedom, modern patterns OK
    - Established: follow existing conventions
    - Legacy: be defensive, don't break things
    """
    GREENFIELD = "greenfield"    # New file, few dependencies, no baggage
    ESTABLISHED = "established"  # Has tests, clear structure, well-maintained
    LEGACY = "legacy"            # Old, tangled, tech debt, careful!
    UNKNOWN = "unknown"


class FrustrationLevel(Enum):
    """
    How frustrated is the user right now?
    
    CRITICAL: Affects communication style.
    - Calm: normal interaction
    - Impatient: be more concise
    - Frustrated: acknowledge, be direct, no fluff
    """
    CALM = "calm"
    IMPATIENT = "impatient"
    FRUSTRATED = "frustrated"


class ConversationTurn(Enum):
    """
    Where are we in the conversation flow?
    
    CRITICAL: Context changes behavior.
    - First: more explanation welcome
    - Followup: user knows context, be brief
    - Clarification: user didn't understand, explain differently
    - Retry: previous attempt failed, try different approach
    """
    FIRST = "first"              # First request in session
    FOLLOWUP = "followup"        # Continuing previous work
    CLARIFICATION = "clarification"  # User asking for more info
    RETRY = "retry"              # Previous suggestion rejected, trying again


class RequestScope(Enum):
    """
    How big is the requested change?
    
    CRITICAL: Affects level of detail in response.
    - One-liner: just do it, minimal explanation
    - Function: explain the approach
    - Module: explain architecture decisions
    - Multi-file: discuss structure and plan
    """
    ONE_LINER = "one_liner"      # Simple, quick change
    FUNCTION = "function"        # Single function scope
    MODULE = "module"            # Class or module scope
    MULTI_FILE = "multi_file"    # Cross-file changes


@dataclass
class CodingContext:
    """
    Feature vector for current coding context.
    
    Each field is categorical/binned to keep cardinality bounded.
    Hash the tuple to get state_idx for Q-table lookup.
    
    v0.3 ENHANCED: Added TaskType, CodeMaturity, FrustrationLevel,
    ConversationTurn, RequestScope for better state discrimination.
    
    Estimated cardinality (v0.3):
        4 (lang) × 5 (file) × 2^4 (bools) × 4 (edit) × 5 (style) × 3 (reject)
        × 5 (task) × 4 (maturity) × 3 (frustration) × 4 (turn) × 4 (scope)
        = ~18.4 million theoretical states
    
    With hashing to n_states=2000, we accept collisions but ensure
    meaningfully different contexts map to different states.
    """
    # === LANGUAGE/FILE (existing) ===
    language: Language = Language.PYTHON
    file_kind: FileKind = FileKind.MODULE
    
    # === CODE PATTERNS (existing) ===
    has_async: bool = False
    has_tests: bool = False
    has_types: bool = False
    error_present: bool = False
    
    # === EDIT CONTEXT (existing) ===
    edit_region: EditRegion = EditRegion.TOP_LEVEL
    
    # === PROJECT STYLE (existing) ===
    project_style: ProjectStyle = ProjectStyle.GENERIC
    
    # === USER FEEDBACK HISTORY (existing) ===
    recent_reject_rate: RejectRate = RejectRate.LOW
    
    # === NEW: Task Type ===
    task_type: TaskType = TaskType.UNKNOWN
    
    # === NEW: Code Maturity ===
    code_maturity: CodeMaturity = CodeMaturity.UNKNOWN
    
    # === NEW: User Frustration ===
    frustration_level: FrustrationLevel = FrustrationLevel.CALM
    
    # === NEW: Conversation Context ===
    conversation_turn: ConversationTurn = ConversationTurn.FIRST
    
    # === NEW: Request Scope ===
    request_scope: RequestScope = RequestScope.FUNCTION
    
    def to_feature_tuple(self) -> tuple:
        """Convert to hashable feature tuple."""
        return (
            self.language.value,
            self.file_kind.value,
            self.has_async,
            self.has_tests,
            self.has_types,
            self.error_present,
            self.edit_region.value,
            self.project_style.value,
            self.recent_reject_rate.value,
            # NEW dimensions
            self.task_type.value,
            self.code_maturity.value,
            self.frustration_level.value,
            self.conversation_turn.value,
            self.request_scope.value,
        )
    
    def to_state_idx(self, n_states: int) -> int:
        """Hash feature tuple to bounded state index."""
        return hash(self.to_feature_tuple()) % n_states
    
    def to_vector(self) -> np.ndarray:
        """
        Convert to numeric vector for episodic memory similarity.
        
        One-hot encode categoricals, keep booleans as 0/1.
        """
        return np.array([
            list(Language).index(self.language),
            list(FileKind).index(self.file_kind),
            float(self.has_async),
            float(self.has_tests),
            float(self.has_types),
            float(self.error_present),
            list(EditRegion).index(self.edit_region),
            list(ProjectStyle).index(self.project_style),
            list(RejectRate).index(self.recent_reject_rate),
            # NEW dimensions
            list(TaskType).index(self.task_type),
            list(CodeMaturity).index(self.code_maturity),
            list(FrustrationLevel).index(self.frustration_level),
            list(ConversationTurn).index(self.conversation_turn),
            list(RequestScope).index(self.request_scope),
        ], dtype=np.float32)
    
    @classmethod
    def from_beliefs(cls, belief_store: BeliefStore, 
                     current_file: str = None,
                     user_query: str = "") -> 'CodingContext':
        """
        Build CodingContext from BeliefStore facts.
        
        This is how we bridge NarsLite → MERCY state.
        
        NOTE: For full detection (including frustration, conversation turn),
        use ContextBuilder.build_context() instead.
        
        Args:
            belief_store: BeliefStore with code analysis beliefs
            current_file: Path to current file
            user_query: Optional user query (for task type detection)
        """
        from pathlib import Path as PathLib
        
        ctx = cls()
        
        # Determine language from file extension
        if current_file:
            if current_file.endswith('.py'):
                ctx.language = Language.PYTHON
            elif current_file.endswith('.ts') or current_file.endswith('.tsx'):
                ctx.language = Language.TYPESCRIPT
            elif current_file.endswith('.js') or current_file.endswith('.jsx'):
                ctx.language = Language.JAVASCRIPT
            else:
                ctx.language = Language.OTHER
            
            # Determine file kind
            if 'test' in current_file.lower():
                ctx.file_kind = FileKind.TEST
            elif current_file.endswith(('.json', '.yaml', '.yml', '.toml', '.ini')):
                ctx.file_kind = FileKind.CONFIG
            elif current_file.endswith('.ipynb'):
                ctx.file_kind = FileKind.NOTEBOOK
        
        # Query beliefs for patterns (use Path for cross-platform filename extraction)
        file_subject = f"file:{PathLib(current_file).name}" if current_file else None
        
        if file_subject:
            patterns = belief_store.query(subject=file_subject, predicate="has_pattern")
            for p in patterns:
                if p.object == "async":
                    ctx.has_async = True
                elif p.object == "tests":
                    ctx.has_tests = True
                elif p.object == "type_hints":
                    ctx.has_types = True
            
            errors = belief_store.query(subject=file_subject, predicate="has_error")
            ctx.error_present = len(errors) > 0
        
        # Determine project style from beliefs
        project_uses = belief_store.query(subject="project", predicate="uses")
        for belief in project_uses:
            if belief.object == "flask":
                ctx.project_style = ProjectStyle.FLASK
                break
            elif belief.object == "fastapi":
                ctx.project_style = ProjectStyle.FASTAPI
                break
            elif belief.object == "django":
                ctx.project_style = ProjectStyle.DJANGO
                break
        
        return ctx


# ═══════════════════════════════════════════════════════════════════════════════
# CONTROL VECTOR (Action Space)
# ═══════════════════════════════════════════════════════════════════════════════

class StyleHint(Enum):
    """
    Discrete style hints that MERCY can select.
    
    Each hint shapes the LLM prompt in a specific way.
    Action index 0 is always NEUTRAL (safe fallback).
    """
    NEUTRAL = 0          # No strong hint (FALLBACK)
    PREFER_ASYNC = 1
    PREFER_SYNC = 2
    PREFER_FUNCTIONAL = 3
    PREFER_OOP = 4
    PREFER_VERBOSE = 5   # Detailed comments, docstrings
    PREFER_CONCISE = 6   # Minimal, no fluff
    PREFER_DEFENSIVE = 7 # Error handling, validation
    PREFER_MINIMAL = 8   # Assume valid inputs
    PREFER_TYPED = 9     # Add type hints


class ControlVector:
    """
    MERCY's output: a discrete control that shapes LLM generation.
    
    NOT a completion. A steering signal.
    """
    
    # Prompt text for each hint
    HINT_PROMPTS = {
        StyleHint.NEUTRAL: "",
        StyleHint.PREFER_ASYNC: "Use async/await patterns when appropriate",
        StyleHint.PREFER_SYNC: "Use synchronous patterns, avoid async",
        StyleHint.PREFER_FUNCTIONAL: "Prefer functional style: map, filter, comprehensions",
        StyleHint.PREFER_OOP: "Use class-based object-oriented patterns",
        StyleHint.PREFER_VERBOSE: "Include detailed comments and docstrings",
        StyleHint.PREFER_CONCISE: "Keep code minimal, avoid unnecessary comments",
        StyleHint.PREFER_DEFENSIVE: "Add error handling and input validation",
        StyleHint.PREFER_MINIMAL: "Assume inputs are valid, minimal error handling",
        StyleHint.PREFER_TYPED: "Include type hints for parameters and returns",
    }
    
    @staticmethod
    def n_actions() -> int:
        """Number of available control actions."""
        return len(StyleHint)
    
    @staticmethod
    def action_to_hint(action_idx: int) -> StyleHint:
        """Map action index to StyleHint."""
        hints = list(StyleHint)
        if 0 <= action_idx < len(hints):
            return hints[action_idx]
        return StyleHint.NEUTRAL
    
    @staticmethod
    def hint_to_action(hint: StyleHint) -> int:
        """Map StyleHint to action index."""
        return hint.value
    
    @staticmethod
    def get_prompt_text(hint: StyleHint) -> str:
        """Get prompt injection text for a hint."""
        return ControlVector.HINT_PROMPTS.get(hint, "")
    
    @staticmethod
    def get_all_hints() -> List[StyleHint]:
        """Get all available hints."""
        return list(StyleHint)


# ═══════════════════════════════════════════════════════════════════════════════
# MERCY CONTROL POLICY (with fallback)
# ═══════════════════════════════════════════════════════════════════════════════

class MercyControlPolicy:
    """
    Select control vector with confidence-gated fallback.
    
    CRITICAL: When MERCY confidence is low, stay neutral.
    This prevents over-steering early and annoying the user.
    """
    
    def __init__(
        self,
        confidence_threshold: float = 0.3,
        neutral_action: int = 0
    ):
        """
        Initialize control policy.
        
        Args:
            confidence_threshold: Below this, use neutral (don't over-steer)
            neutral_action: Index of the neutral/safe action
        """
        self.confidence_threshold = confidence_threshold
        self.neutral_action = neutral_action
    
    def select_control(
        self,
        mercy_agent,  # MercyAgent or MercyWithPreferences
        context: CodingContext,
    ) -> Tuple[int, Dict]:
        """
        Select control action with fallback for low confidence.
        
        Returns:
            (action_idx, info_dict)
        """
        # Get n_states from wrapped agent if needed
        if hasattr(mercy_agent, 'mercy'):
            # MercyWithPreferences wrapper
            inner_agent = mercy_agent.mercy
            n_states = inner_agent.n_states
            q_human = inner_agent.Q_human
        else:
            # Direct MercyAgent
            inner_agent = mercy_agent
            n_states = mercy_agent.n_states
            q_human = mercy_agent.Q_human
        
        state_idx = context.to_state_idx(n_states)
        state_vector = context.to_vector()
        
        # Get Q-values for this state
        q_values = q_human[state_idx]
        
        # Check if Q_human has any data for this state
        has_data = np.any(q_values != 0)
        
        if not has_data:
            # No data at all: fall back to neutral
            return self.neutral_action, {
                "source": "fallback_neutral",
                "confidence": 0.0,
                "has_data": False,
                "reason": "No training data for this state",
                "hint": StyleHint.NEUTRAL.name
            }
        
        # Compute confidence (action advantage normalized by range)
        q_max = np.max(q_values)
        q_min = np.min(q_values)
        q_mean = np.mean(q_values)
        q_range = q_max - q_min + 1e-10
        
        # Advantage: how much better is best action vs average?
        advantage = q_max - q_mean
        
        # Confidence: advantage relative to the range of Q-values
        # High confidence = clear winner, low = all similar
        confidence = np.clip(advantage / q_range, 0, 1)
        
        # === FALLBACK GATE ===
        if confidence < self.confidence_threshold:
            # Low confidence: stay neutral to avoid over-steering
            return self.neutral_action, {
                "source": "fallback_low_confidence",
                "confidence": float(confidence),
                "has_data": True,
                "q_max": float(q_max),
                "q_mean": float(q_mean),
                "reason": f"Confidence {confidence:.2f} < threshold {self.confidence_threshold}",
                "hint": StyleHint.NEUTRAL.name
            }
        
        # High confidence: use the best action from Q_human directly
        # (Don't use select_action which adds epsilon-greedy noise)
        best_action = int(np.argmax(q_values))
        hint = ControlVector.action_to_hint(best_action)
        
        return best_action, {
            "source": "mercy_learned",
            "confidence": float(confidence),
            "has_data": True,
            "q_max": float(q_max),
            "q_mean": float(q_mean),
            "best_action": best_action,
            "hint": hint.name,
            "prompt_text": ControlVector.get_prompt_text(hint),
        }
    
    def get_hint_for_prompt(
        self,
        mercy_agent,
        context: CodingContext
    ) -> Tuple[str, Dict]:
        """
        Get the prompt text for the selected hint.
        
        Convenience method for LLM Bridge integration.
        
        Returns:
            (prompt_text, info_dict)
            prompt_text is empty string if neutral
        """
        action, info = self.select_control(mercy_agent, context)
        hint = ControlVector.action_to_hint(action)
        prompt_text = ControlVector.get_prompt_text(hint)
        
        return prompt_text, info


# ═══════════════════════════════════════════════════════════════════════════════
# SEMANTIC MAPPER FOR CODING
# ═══════════════════════════════════════════════════════════════════════════════

def coding_semantic_mapper(action: int, state_vector: Optional[np.ndarray] = None) -> str:
    """
    Semantic mapper for coding assistant.
    
    Maps action indices to semantic labels for:
    1. Episodic memory storage
    2. Preference extraction
    3. Human-readable logging
    
    Args:
        action: Action index from MERCY
        state_vector: Optional state vector (unused for now, but available for context)
    
    Returns:
        Semantic label string
    """
    hint = ControlVector.action_to_hint(action)
    
    # Map hints to preference labels
    label_map = {
        StyleHint.NEUTRAL: "neutral_style",
        StyleHint.PREFER_ASYNC: "async_patterns",
        StyleHint.PREFER_SYNC: "sync_patterns",
        StyleHint.PREFER_FUNCTIONAL: "functional_style",
        StyleHint.PREFER_OOP: "oop_style",
        StyleHint.PREFER_VERBOSE: "verbose_comments",
        StyleHint.PREFER_CONCISE: "concise_code",
        StyleHint.PREFER_DEFENSIVE: "defensive_coding",
        StyleHint.PREFER_MINIMAL: "minimal_code",
        StyleHint.PREFER_TYPED: "typed_code",
    }
    
    return label_map.get(hint, f"action_{action}")


# ═══════════════════════════════════════════════════════════════════════════════
# REJECT RATE TRACKER
# ═══════════════════════════════════════════════════════════════════════════════

class RejectRateTracker:
    """
    Track recent user reject rate for context feature.
    
    Uses a sliding window to compute reject rate bucket.
    """
    
    def __init__(self, window_size: int = 20):
        self.window_size = window_size
        self.history: List[bool] = []  # True = accept, False = reject
    
    def record(self, accepted: bool):
        """Record feedback event."""
        self.history.append(accepted)
        if len(self.history) > self.window_size:
            self.history.pop(0)
    
    def get_reject_rate(self) -> float:
        """Get current reject rate as float."""
        if not self.history:
            return 0.0
        rejects = sum(1 for x in self.history if not x)
        return rejects / len(self.history)
    
    def get_bucket(self) -> RejectRate:
        """Get reject rate as categorical bucket."""
        rate = self.get_reject_rate()
        if rate < 0.2:
            return RejectRate.LOW
        elif rate < 0.5:
            return RejectRate.MEDIUM
        else:
            return RejectRate.HIGH


# ═══════════════════════════════════════════════════════════════════════════════
# TASK TYPE DETECTION
# ═══════════════════════════════════════════════════════════════════════════════

def detect_task_type(user_query: str) -> TaskType:
    """
    Detect task type from user's request text.
    
    This is WHERE THE INTELLIGENCE LIVES.
    Bad detection = MERCY conflates "bug fix" and "new feature" contexts.
    
    Args:
        user_query: The user's natural language request
    
    Returns:
        Detected TaskType
    """
    query_lower = user_query.lower()
    
    # Bug fix signals (highest priority - very distinct preference needs)
    bug_signals = [
        "fix", "bug", "broken", "error", "issue", "wrong", "fail", 
        "crash", "exception", "doesn't work", "not working", "debug"
    ]
    if any(signal in query_lower for signal in bug_signals):
        return TaskType.BUG_FIX
    
    # Refactor signals
    refactor_signals = [
        "refactor", "clean", "improve", "simplify", "reorganize",
        "restructure", "optimize", "better way", "cleaner"
    ]
    if any(signal in query_lower for signal in refactor_signals):
        return TaskType.REFACTOR
    
    # Documentation signals
    doc_signals = [
        "document", "comment", "explain", "docstring", "readme",
        "what does", "how does", "describe", "annotate"
    ]
    if any(signal in query_lower for signal in doc_signals):
        return TaskType.DOCS
    
    # New feature signals (default for creation tasks)
    new_feature_signals = [
        "add", "implement", "create", "new", "build", "make",
        "write", "generate", "develop"
    ]
    if any(signal in query_lower for signal in new_feature_signals):
        return TaskType.NEW_FEATURE
    
    return TaskType.UNKNOWN


# ═══════════════════════════════════════════════════════════════════════════════
# CODE MATURITY DETECTION
# ═══════════════════════════════════════════════════════════════════════════════

def detect_code_maturity(belief_store: BeliefStore, current_file: str = None) -> CodeMaturity:
    """
    Detect code maturity from beliefs about the file/project.
    
    Signals:
    - GREENFIELD: Small file, few imports, no TODOs, no tests yet
    - ESTABLISHED: Has tests, has types, has docstrings, well-maintained
    - LEGACY: Many TODOs/FIXMEs, no tests, no types, tech debt
    
    Args:
        belief_store: BeliefStore with code analysis beliefs
        current_file: Path to current file
    
    Returns:
        Detected CodeMaturity
    """
    from pathlib import Path as PathLib
    
    # Gather evidence
    has_tests = False
    has_types = False
    has_docstrings = False
    technical_debt = 0
    
    # Check project-level patterns
    project_patterns = belief_store.query(subject="project", predicate="uses")
    for belief in project_patterns:
        if belief.object == "pytest":
            has_tests = True
        elif belief.object == "typing":
            has_types = True
    
    # Check file-level patterns
    if current_file:
        file_subject = f"file:{PathLib(current_file).name}"
        
        patterns = belief_store.query(subject=file_subject, predicate="has_pattern")
        for p in patterns:
            if p.object == "tests":
                has_tests = True
            elif p.object == "type_hints":
                has_types = True
            elif p.object == "docstrings":
                has_docstrings = True
        
        # Count technical debt indicators
        todos = belief_store.query(subject=file_subject, predicate="has_todo")
        fixmes = belief_store.query(subject=file_subject, predicate="has_fixme")
        errors = belief_store.query(subject=file_subject, predicate="has_error")
        technical_debt = len(todos) + len(fixmes) * 2 + len(errors) * 3
    
    # Decision logic
    quality_score = sum([has_tests, has_types, has_docstrings])
    
    if quality_score >= 2 and technical_debt <= 1:
        return CodeMaturity.ESTABLISHED
    elif technical_debt >= 3:
        return CodeMaturity.LEGACY
    elif quality_score == 0 and technical_debt == 0:
        return CodeMaturity.GREENFIELD
    else:
        return CodeMaturity.UNKNOWN


# ═══════════════════════════════════════════════════════════════════════════════
# FRUSTRATION DETECTION
# ═══════════════════════════════════════════════════════════════════════════════

class FrustrationDetector:
    """
    Detect user frustration from interaction patterns.
    
    CRITICAL: Frustrated users want brevity and directness.
    Don't spam verbose explanations when they're already annoyed.
    
    Signals:
    - High reject rate
    - Rapid re-requests (< 5 seconds apart)
    - Short messages after long responses (cutting off)
    - Multiple retries on same request
    - Explicit frustration language
    """
    
    def __init__(self, window_size: int = 10):
        self.window_size = window_size
        self.events: List[Dict] = []
        self.reject_tracker = RejectRateTracker(window_size)
    
    def record_event(
        self,
        event_type: str,  # "accept", "reject", "request"
        timestamp: float,
        response_length: int = 0,
        user_msg_length: int = 0,
        user_message: str = ""
    ):
        """Record an interaction event."""
        self.events.append({
            "type": event_type,
            "time": timestamp,
            "response_len": response_length,
            "user_len": user_msg_length,
            "message": user_message
        })
        
        # Keep window bounded
        if len(self.events) > self.window_size:
            self.events.pop(0)
        
        # Update reject tracker
        if event_type == "accept":
            self.reject_tracker.record(True)
        elif event_type == "reject":
            self.reject_tracker.record(False)
    
    def get_frustration_level(self) -> FrustrationLevel:
        """
        Compute current frustration level from interaction patterns.
        """
        if len(self.events) < 3:
            return FrustrationLevel.CALM
        
        # Signal 1: Reject rate
        reject_rate = self.reject_tracker.get_reject_rate()
        
        # Signal 2: Rapid re-requests (user not reading responses)
        rapid_requests = 0
        for i in range(1, len(self.events)):
            time_gap = self.events[i]["time"] - self.events[i-1]["time"]
            if time_gap < 5.0:  # Less than 5 seconds
                rapid_requests += 1
        rapid_rate = rapid_requests / len(self.events)
        
        # Signal 3: Short user messages after long responses (cutting off)
        cutoffs = 0
        for i in range(1, len(self.events)):
            prev_response = self.events[i-1].get("response_len", 0)
            curr_user = self.events[i].get("user_len", 0)
            if prev_response > 500 and curr_user < 30:
                cutoffs += 1
        cutoff_rate = cutoffs / len(self.events)
        
        # Signal 4: Explicit frustration language
        frustration_words = [
            "ugh", "again", "still", "wrong", "no", "not what",
            "that's not", "already said", "i said", "just", "please just"
        ]
        explicit_frustration = 0
        for event in self.events[-3:]:  # Recent events
            msg = event.get("message", "").lower()
            if any(word in msg for word in frustration_words):
                explicit_frustration += 1
        
        # Weighted scoring
        frustration_score = (
            reject_rate * 0.30 +
            rapid_rate * 0.25 +
            cutoff_rate * 0.20 +
            (explicit_frustration / 3) * 0.25
        )
        
        if frustration_score > 0.5:
            return FrustrationLevel.FRUSTRATED
        elif frustration_score > 0.25:
            return FrustrationLevel.IMPATIENT
        else:
            return FrustrationLevel.CALM
    
    def reset(self):
        """Reset tracking (e.g., on new session)."""
        self.events.clear()
        self.reject_tracker = RejectRateTracker(self.window_size)


# ═══════════════════════════════════════════════════════════════════════════════
# CONVERSATION TURN DETECTION
# ═══════════════════════════════════════════════════════════════════════════════

class ConversationTracker:
    """
    Track conversation context to detect turn type.
    
    CRITICAL: First request vs retry have very different user expectations.
    - First: explain approach, provide context
    - Retry: user rejected previous, try something DIFFERENT
    """
    
    def __init__(self):
        self.turn_count = 0
        self.last_topic_hash = None
        self.recent_rejections = 0
    
    def record_request(self, user_query: str, was_previous_rejected: bool = False) -> ConversationTurn:
        """
        Record a request and determine the turn type.
        
        Args:
            user_query: The user's request
            was_previous_rejected: Whether the last suggestion was rejected
        
        Returns:
            The detected ConversationTurn
        """
        self.turn_count += 1
        
        # Compute topic hash to detect same-topic requests
        topic_hash = hash(user_query.lower()[:50])
        
        query_lower = user_query.lower()
        
        # Detect clarification requests
        clarification_signals = [
            "what do you mean", "explain", "how does", "why",
            "i don't understand", "clarify", "what is", "?"
        ]
        if any(signal in query_lower for signal in clarification_signals):
            return ConversationTurn.CLARIFICATION
        
        # Detect retry (same topic, previous rejected)
        if was_previous_rejected:
            self.recent_rejections += 1
            if self.recent_rejections >= 1:
                return ConversationTurn.RETRY
        else:
            self.recent_rejections = 0
        
        # Detect followup (same topic, not rejected)
        if self.last_topic_hash == topic_hash:
            return ConversationTurn.FOLLOWUP
        
        # Update topic tracking
        self.last_topic_hash = topic_hash
        
        # First request or new topic
        if self.turn_count == 1:
            return ConversationTurn.FIRST
        else:
            # New topic in ongoing session
            return ConversationTurn.FOLLOWUP
    
    def reset(self):
        """Reset for new session."""
        self.turn_count = 0
        self.last_topic_hash = None
        self.recent_rejections = 0


# ═══════════════════════════════════════════════════════════════════════════════
# REQUEST SCOPE DETECTION
# ═══════════════════════════════════════════════════════════════════════════════

def detect_request_scope(user_query: str) -> RequestScope:
    """
    Detect the scope of the user's request.
    
    CRITICAL: Verbose response for "add a print statement" is annoying.
    Brief response for "implement auth system" is unhelpful.
    
    Args:
        user_query: The user's natural language request
    
    Returns:
        Detected RequestScope
    """
    query_lower = user_query.lower()
    word_count = len(query_lower.split())
    
    # Multi-file signals
    multi_file_signals = [
        "across", "all files", "project-wide", "refactor all",
        "multiple", "everywhere", "entire", "whole project"
    ]
    if any(signal in query_lower for signal in multi_file_signals):
        return RequestScope.MULTI_FILE
    
    # Module/class scope signals
    module_signals = [
        "class", "module", "service", "system", "feature",
        "component", "architecture", "design"
    ]
    if any(signal in query_lower for signal in module_signals):
        return RequestScope.MODULE
    
    # One-liner signals (quick fixes)
    oneliner_signals = [
        "typo", "rename", "change", "update", "simple",
        "quick", "just", "only"
    ]
    if any(signal in query_lower for signal in oneliner_signals) and word_count < 10:
        return RequestScope.ONE_LINER
    
    # Default to function scope
    return RequestScope.FUNCTION


# ═══════════════════════════════════════════════════════════════════════════════
# CONTEXT BUILDER (combines all detection)
# ═══════════════════════════════════════════════════════════════════════════════

class ContextBuilder:
    """
    Build complete CodingContext by combining all detection methods.
    
    This is the main entry point for creating context from a request.
    """
    
    def __init__(self):
        self.frustration_detector = FrustrationDetector()
        self.conversation_tracker = ConversationTracker()
        self.reject_tracker = RejectRateTracker()
    
    def build_context(
        self,
        belief_store: BeliefStore,
        user_query: str,
        current_file: str = None,
        was_previous_rejected: bool = False,
        timestamp: float = None
    ) -> CodingContext:
        """
        Build a complete CodingContext from all available signals.
        
        Args:
            belief_store: BeliefStore with code analysis beliefs
            user_query: The user's natural language request
            current_file: Path to currently focused file
            was_previous_rejected: Whether last suggestion was rejected
            timestamp: Current timestamp (for frustration detection)
        
        Returns:
            Complete CodingContext with all dimensions populated
        """
        import time as time_module
        from pathlib import Path as PathLib
        
        timestamp = timestamp or time_module.time()
        
        # Start with base context from beliefs
        ctx = CodingContext.from_beliefs(belief_store, current_file)
        
        # === DETECT NEW DIMENSIONS ===
        
        # Task type from query
        ctx.task_type = detect_task_type(user_query)
        
        # Code maturity from beliefs
        ctx.code_maturity = detect_code_maturity(belief_store, current_file)
        
        # Frustration from interaction history
        self.frustration_detector.record_event(
            "request", timestamp, user_msg_length=len(user_query), user_message=user_query
        )
        ctx.frustration_level = self.frustration_detector.get_frustration_level()
        
        # Conversation turn
        ctx.conversation_turn = self.conversation_tracker.record_request(
            user_query, was_previous_rejected
        )
        
        # Request scope
        ctx.request_scope = detect_request_scope(user_query)
        
        # Reject rate
        ctx.recent_reject_rate = self.reject_tracker.get_bucket()
        
        return ctx
    
    def record_feedback(self, accepted: bool, timestamp: float = None):
        """Record feedback for tracking."""
        import time as time_module
        timestamp = timestamp or time_module.time()
        
        event_type = "accept" if accepted else "reject"
        self.frustration_detector.record_event(event_type, timestamp)
        self.reject_tracker.record(accepted)
    
    def reset_session(self):
        """Reset all trackers for a new session."""
        self.frustration_detector.reset()
        self.conversation_tracker.reset()
        self.reject_tracker = RejectRateTracker()


# ═══════════════════════════════════════════════════════════════════════════
# SCHEMATIC EYES INTEGRATION
# ═══════════════════════════════════════════════════════════════════════════


def create_schematic_eyes_for_context(
    belief_store: BeliefStore,
    project_root: str = ".",
    spec_dir: str = "./docs",
    enable_auto_grounding: bool = True
) -> Optional[SchematicEyes]:
    """
    Create and configure SchematicEyes for automatic spec-to-code grounding.

    This integrates SchematicEyes with the CodingContext system:
    - Watches spec files in spec_dir
    - Auto-grounds against code when specs change
    - Stores mapping beliefs in belief_store
    - Emits telemetry events for monitoring

    Args:
        belief_store: BeliefStore to store mapping beliefs
        project_root: Root directory of project
        spec_dir: Directory containing spec files (.md, .txt)
        enable_auto_grounding: Whether to enable automatic grounding

    Returns:
        Configured SchematicEyes instance, or None if not available
    """
    if not SCHEMATIC_EYES_AVAILABLE:
        print("[WARNING] SchematicEyes not available - skipping spec watching")
        return None

    config = SchematicEyesConfig(
        auto_ground=enable_auto_grounding,
        store_beliefs=True,
        emit_events=True,
        debounce_delay=1.0
    )

    eyes = create_schematic_eyes(belief_store, project_root, config)

    # Watch spec directory
    eyes.watch_directory(spec_dir)

    # Add event listeners for logging
    def log_spec_change(event):
        print(f"[SchematicEyes] Spec changed: {event.spec_file}")

    def log_grounding_complete(event):
        data = event.data
        print(f"[SchematicEyes] Grounding complete: "
              f"{data.get('mappings_count', 0)} mappings, "
              f"{data.get('mismatches_count', 0)} mismatches")

    def log_spec_mismatch(event):
        data = event.data
        severity = data.get('severity', 'unknown')
        explanation = data.get('explanation', '')
        print(f"[SchematicEyes] Mismatch [{severity}]: {explanation}")

    eyes.on_event("spec_changed", log_spec_change)
    eyes.on_event("grounding_completed", log_grounding_complete)
    eyes.on_event("spec_mismatch", log_spec_mismatch)

    return eyes


def query_grounding_for_context(
    belief_store: BeliefStore,
    math_symbol: str
) -> List[str]:
    """
    Query grounding beliefs for a mathematical symbol.

    This allows querying what code implements a spec concept:
    - "What code implements Tr_t (eligibility trace)?"
    - "Where is λ (decay rate) used?"

    Args:
        belief_store: BeliefStore with grounding beliefs
        math_symbol: Mathematical symbol to search for (e.g., "Tr_t", "λ")

    Returns:
        List of code variable names that implement this concept
    """
    mappings = belief_store.query(
        subject=f"math:{math_symbol}",
        predicate="implements"
    )

    # Extract code variable names from beliefs
    # Belief format: subject="math:X", predicate="implements", object="code:Y"
    code_vars = []
    for belief in mappings:
        if belief.object.startswith("code:"):
            code_var = belief.object[5:]  # Strip "code:" prefix
            code_vars.append(code_var)

    return code_vars

