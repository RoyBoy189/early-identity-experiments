"""
MERCY-NarsLite Integration for Offline Coding Buddy

Bidirectional feedback loop between:
- MERCY: RL-based preference learning (control vector selection)
- NarsLite: Symbolic reasoning with beliefs (facts + inference)
- 7B LLM: Code generation shaped by hints

CRITICAL DESIGN DECISION:
    MERCY does NOT choose completions.
    MERCY chooses a small, discrete control vector that shapes generation:
    - Prompt hints (inject style preferences)
    - Decoding policy tweaks
    - Tool/rule routing
    
    This makes the Q-table assumption valid: n_states × n_actions is tractable.

Key Features:
1. CodingContext: Feature-hashed state representation (bounded, ~1000 states)
2. ControlVector: Discrete action space (~10 style hints)
3. MercyControlPolicy: Confidence-gated fallback (neutral when unsure)
4. CodeGraphAdapter: AST parsing → belief extraction
5. Calibrated confidence mapping (rank/gap-based, not raw Q-values)
6. Session-scope inhibition (UX throttling, separate from learning)
7. Predicate-aware conflict resolution (reality beats guesses)

Usage:
    from MercyAndNars import (
        # Coding context & control
        CodingContext, ControlVector, MercyControlPolicy,
        coding_semantic_mapper,
        
        # Code analysis
        CodeGraphAdapter,
        
        # MERCY integration
        create_mercy_with_preferences,
        BeliefStore,
        MercyConnector,
        SessionState,
    )

    # Create MERCY for coding
    mercy = create_mercy_with_preferences(
        n_states=1000,
        n_actions=ControlVector.n_actions(),
        semantic_mapper=coding_semantic_mapper
    )

    # Setup integration
    store = BeliefStore()
    session = SessionState()
    connector = MercyConnector(store, mercy, session)
    adapter = CodeGraphAdapter(store, project_root)
    control = MercyControlPolicy()

    # Scan project for facts
    adapter.scan_project()

    # Get control hint for prompt
    context = CodingContext.from_beliefs(store, current_file)
    hint_text, info = control.get_hint_for_prompt(mercy, context)

    # Inject hint into LLM prompt...
"""

from .data_structures import (
    Belief,
    BeliefType,
    BeliefSource,
    GoalStatus,
    Preference,
    FeedbackEvent,
    SessionState,
    Rule,
    Antecedent,
    ActionHint,
)

from .confidence_calibrator import ConfidenceCalibrator

from .conflict_matrix import ConflictMatrix

from .belief_store import BeliefStore

from .mercy_connector import MercyConnector

from .mercy_core import (
    MercyAgent,
    EpisodicMemory,
    DriftDetector,
    FourQuadrantFramework,
    CorrectionTracer,
)

from .mercy_extensions import (
    MercyWithPreferences,
    create_mercy_with_preferences,
    robot_arm_semantic_mapper,
    code_assistant_semantic_mapper,
)

from .codegraph_adapter import (
    CodeGraphAdapter,
    CodeExtraction,
    PythonASTParser,
)

from .coding_context import (
    # Core context & control
    CodingContext,
    ControlVector,
    MercyControlPolicy,
    StyleHint,
    # State dimensions (enums)
    Language,
    FileKind,
    EditRegion,
    ProjectStyle,
    RejectRate,
    # NEW: Enhanced state dimensions
    TaskType,
    CodeMaturity,
    FrustrationLevel,
    ConversationTurn,
    RequestScope,
    # Trackers & detectors
    RejectRateTracker,
    FrustrationDetector,
    ConversationTracker,
    ContextBuilder,
    # Detection functions
    detect_task_type,
    detect_code_maturity,
    detect_request_scope,
    # Semantic mapper
    coding_semantic_mapper,
)

from .inference_engine import (
    InferenceEngine,
    InferenceResult,
    Bindings,
    create_inference_engine,
    get_default_coding_rules,
)

from .llm_bridge import (
    LLMBridge,
    AsyncLLMBridge,
    LoRAConfig,
    LLMHint,
    HintCategory,
    SystemPromptBuilder,
    ContextSkeletonBuilder,
    ConstraintInjector,
    ResponseValidator,
    LLMExtractionResult,
    create_llm_bridge,
)

from .persistence import NarsLitePersistence

from .concept_grounder import (
    ConceptGrounder,
    ConceptExtractor,
    ConceptMatcher,
    ExtractedConcept,
    GroundingMatch,
    GroundingReport,
    ConceptType,
    create_concept_grounder,
)

__all__ = [
    # Data structures
    "Belief",
    "BeliefType",
    "BeliefSource",
    "GoalStatus",
    "Preference",
    "FeedbackEvent",
    "SessionState",
    "Rule",
    "Antecedent",
    "ActionHint",
    # Core components
    "ConfidenceCalibrator",
    "ConflictMatrix",
    "BeliefStore",
    "MercyConnector",
    # MERCY integration
    # MERCY Core
    "MercyAgent",
    "EpisodicMemory",
    "DriftDetector",
    "FourQuadrantFramework",
    "CorrectionTracer",
    # MERCY Extensions
    "MercyWithPreferences",
    "create_mercy_with_preferences",
    "robot_arm_semantic_mapper",
    "code_assistant_semantic_mapper",
    # Code analysis
    "CodeGraphAdapter",
    "CodeExtraction",
    "PythonASTParser",
    # Coding context & control
    "CodingContext",
    "ControlVector",
    "MercyControlPolicy",
    "StyleHint",
    # State dimensions (enums)
    "Language",
    "FileKind",
    "EditRegion",
    "ProjectStyle",
    "RejectRate",
    # NEW: Enhanced state dimensions
    "TaskType",
    "CodeMaturity",
    "FrustrationLevel",
    "ConversationTurn",
    "RequestScope",
    # Trackers & detectors
    "RejectRateTracker",
    "FrustrationDetector",
    "ConversationTracker",
    "ContextBuilder",
    # Detection functions
    "detect_task_type",
    "detect_code_maturity",
    "detect_request_scope",
    # Semantic mapper
    "coding_semantic_mapper",
    # Inference engine
    "InferenceEngine",
    "InferenceResult",
    "Bindings",
    "create_inference_engine",
    "get_default_coding_rules",
    # LLM Bridge
    "LLMBridge",
    "AsyncLLMBridge",
    "LoRAConfig",
    "LLMHint",
    "HintCategory",
    "SystemPromptBuilder",
    "ContextSkeletonBuilder",
    "ConstraintInjector",
    "ResponseValidator",
    "LLMExtractionResult",
    "create_llm_bridge",
    # Persistence
    "NarsLitePersistence",
    # Concept Grounding
    "ConceptGrounder",
    "ConceptExtractor",
    "ConceptMatcher", 
    "ExtractedConcept",
    "GroundingMatch",
    "GroundingReport",
    "ConceptType",
    "create_concept_grounder",
]

__version__ = "0.6.0"  # Added persistence for beliefs/preferences
