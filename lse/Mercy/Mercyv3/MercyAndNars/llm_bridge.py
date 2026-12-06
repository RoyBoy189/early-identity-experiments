"""
LLM Bridge - Bidirectional communication between NarsLite and LoRA-powered LLM.

Architecture:
    LoRA (base)     → Domain prior (good Python patterns)
    NarsLite        → Project context (this codebase)  
    MERCY           → User preferences (this user)
    
    All three combine into a single prompt that steers the LLM.

Features:
1. LoRA configuration and endpoint management
2. State-contingent system prompts (based on MERCY state)
3. Structured context injection (AST beliefs, not random chunks)
4. Explicit constraint injection from inference rules
5. Strict JSON schemas for response parsing (The Firewall)
6. Violation detection and retry logic

Based on NarsLite v0.5 spec Section 8.
"""

import json
import hashlib
import re
import time
import asyncio
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any, Callable
from enum import Enum
from pathlib import Path

# Optional: httpx for async HTTP (falls back to urllib if not available)
try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    import urllib.request
    import urllib.error
    HAS_HTTPX = False

from data_structures import (
    Belief, BeliefType, BeliefSource,
    SessionState, FeedbackEvent
)
from belief_store import BeliefStore
from coding_context import (
    CodingContext, ControlVector, StyleHint,
    FrustrationLevel, ConversationTurn, TaskType, RequestScope
)


# ═══════════════════════════════════════════════════════════════════════════════
# LORA CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class LoRAConfig:
    """
    Configuration for LoRA-powered LLM endpoint.
    """
    # === ENDPOINT ===
    # ngrok tunnel to Colab Ollama (update when tunnel changes)
    base_url: str = "https://percussive-nonperturbable-consuela.ngrok-free.dev"
    # Ollama uses /api/... not /v1/...
    completions_path: str = "/api/generate"
    chat_path: str = "/api/chat"
    
    # === MODEL SPECS (Crucial for NarsLite Budgeting) ===
    # Dolphin 12B via Ollama (created with: ollama create dolphin-12b)
    model_name: str = "dolphin-12b"
    lora_adapter: Optional[str] = None
    
    # Context window: Nemo supports 128K but we limit based on VRAM
    # 8K is safe for 12B quantized on 16GB VRAM
    # Bump to 16384 or 32768 if you have 24GB+ VRAM
    context_window_size: int = 8192  
    
    # Reserve tokens for output so we don't squeeze the prompt
    reserved_output_tokens: int = 1024  # Bumped for longer code responses

    # === BRIDGE BEHAVIOR ===
    # Toggle between "Chat" (User/Assistant) vs "Completion" (Raw text)
    use_chat_api: bool = True
    
    # Prompt format for completion API: chatml for Dolphin models
    # Options: llama2, llama3, chatml, mistral, raw
    prompt_format: str = "chatml"

    # === GENERATION PARAMS ===
    max_tokens: int = 1024  # Bumped for longer code responses
    temperature: float = 0.7
    top_p: float = 0.9
    # ChatML stop tokens + code block terminators
    stop_sequences: List[str] = field(default_factory=lambda: [
        "<|im_end|>",      # ChatML end token
        "<|im_start|>",    # Prevent runaway into next turn
        "```\n\n",         # End of code block
        "\n\n\n",          # Triple newline
    ])
    
    # === TIMEOUTS & HEADERS ===
    timeout_seconds: float = 60.0
    retry_count: int = 2
    retry_delay: float = 1.0
    api_key: Optional[str] = None
    
    @property
    def max_input_tokens(self) -> int:
        """
        How much space NarsLite has for the skeleton.
        (Total Window - Output Reserve - Safety Buffer)
        """
        return self.context_window_size - self.reserved_output_tokens - 100

    @property
    def chat_url(self) -> str:
        """Full URL for chat completions endpoint."""
        return f"{self.base_url}{self.chat_path}"
    
    @property
    def completions_url(self) -> str:
        """Full URL for raw completions endpoint."""
        return f"{self.base_url}{self.completions_path}"

    @property
    def headers(self) -> Dict[str, str]:
        h = {
            "Content-Type": "application/json",
            # Bypass ngrok free tier interstitial page
            "ngrok-skip-browser-warning": "true",
        }
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

# ═══════════════════════════════════════════════════════════════════════════════
# LLM HINT - What we inject into prompts
# ═══════════════════════════════════════════════════════════════════════════════

class HintCategory(Enum):
    """Categories for organizing hints in prompts."""
    PREFERENCE = "preference"    # User prefers X
    CONTEXT = "context"          # Project uses X
    CONSTRAINT = "constraint"    # Do NOT do X
    WARNING = "warning"          # Watch out for X
    GOAL = "goal"                # User wants X
    STYLE = "style"              # Write in X style


@dataclass
class LLMHint:
    """
    A hint to inject into the LLM prompt.
    
    Built from beliefs by the LLM Bridge.
    """
    category: HintCategory
    text: str
    priority: float = 0.5      # 0-1, for ordering
    source_beliefs: List[str] = field(default_factory=list)  # Belief keys
    
    def format(self) -> str:
        """Format hint for prompt injection."""
        prefix = {
            HintCategory.PREFERENCE: "User prefers:",
            HintCategory.CONTEXT: "Project uses:",
            HintCategory.CONSTRAINT: "CONSTRAINT:",
            HintCategory.WARNING: "Warning:",
            HintCategory.GOAL: "Goal:",
            HintCategory.STYLE: "Style:",
        }
        return f"{prefix.get(self.category, '')} {self.text}"


# ═══════════════════════════════════════════════════════════════════════════════
# SYSTEM PROMPT TEMPLATES (State-Contingent)
# ═══════════════════════════════════════════════════════════════════════════════

class SystemPromptBuilder:
    """
    Builds state-contingent system prompts.
    
    The system prompt changes based on:
    - MERCY's confidence (high → more opinionated, low → more exploratory)
    - User frustration (frustrated → concise, no fluff)
    - Conversation turn (first → explain, retry → try different approach)
    - Task type (bug fix → direct, new feature → explain approach)
    - Grounding context (concept-to-code mappings from spec documents)
    """
    
    # Base templates by frustration level
    BASE_TEMPLATES = {
        FrustrationLevel.CALM: """You are an expert coding assistant. You have scanned the user's codebase and understand its structure.
Be helpful and thorough. Explain your reasoning when appropriate.""",
        
        FrustrationLevel.IMPATIENT: """You are an expert coding assistant with knowledge of this codebase. Be concise.
Get to the point quickly. Minimize explanations unless asked.""",
        
        FrustrationLevel.FRUSTRATED: """You are an expert coding assistant. Be direct and brief.
No pleasantries. No fluff. Just solve the problem.""",
    }
    
    # Task-specific additions
    TASK_ADDITIONS = {
        TaskType.BUG_FIX: "\nFocus on identifying and fixing the issue. Don't refactor unrelated code.",
        TaskType.NEW_FEATURE: "\nExplain your approach before implementing.",
        TaskType.REFACTOR: "\nPreserve existing behavior. Make small, safe changes.",
        TaskType.DOCS: "\nWrite clear, accurate documentation. Include examples where helpful.",
        TaskType.UNKNOWN: "",
    }
    
    # Turn-specific additions
    TURN_ADDITIONS = {
        ConversationTurn.FIRST: "",
        ConversationTurn.FOLLOWUP: "\nBuild on previous context. Be brief.",
        ConversationTurn.CLARIFICATION: "\nExplain more clearly. Use different words or examples.",
        ConversationTurn.RETRY: "\nPrevious approach didn't work. Try a DIFFERENT solution.",
    }
    
    @classmethod
    def build(
        cls,
        context: CodingContext,
        mercy_confidence: float = 0.5,
        style_hint: Optional[StyleHint] = None,
        belief_store = None
    ) -> str:
        """Build state-contingent system prompt."""
        
        # Start with base template
        prompt = cls.BASE_TEMPLATES.get(
            context.frustration_level, 
            cls.BASE_TEMPLATES[FrustrationLevel.CALM]
        )
        
        # Add task-specific guidance
        prompt += cls.TASK_ADDITIONS.get(context.task_type, "")
        
        # Add turn-specific guidance
        prompt += cls.TURN_ADDITIONS.get(context.conversation_turn, "")
        
        # Add MERCY-derived style hint
        if style_hint and style_hint != StyleHint.NEUTRAL:
            style_text = ControlVector.get_prompt_text(style_hint)
            if style_text:
                prompt += f"\n\nStyle preference: {style_text}"
        
        # Add confidence-based guidance
        if mercy_confidence > 0.7:
            prompt += "\n\nYou have high confidence in user preferences. Follow them closely."
        elif mercy_confidence < 0.3:
            prompt += "\n\nUser preferences are uncertain. Offer options when appropriate."
        
        # Add grounding context if available
        if belief_store:
            grounding_section = cls._build_grounding_section(belief_store)
            if grounding_section:
                prompt += grounding_section
        
        return prompt
    
    @classmethod
    def _build_grounding_section(cls, belief_store, max_mappings: int = 20) -> str:
        """
        Build the grounding context section showing concept-to-code mappings.
        
        This tells the LLM about spec concepts that map to existing code,
        so it can reference actual implementations instead of suggesting
        the user write things from scratch.
        """
        # Query for grounding beliefs (concept:X implements Y)
        groundings = list(belief_store.query(predicate='implements'))
        
        if not groundings:
            return ""
        
        # Sort by confidence (highest first)
        groundings.sort(key=lambda b: b.confidence, reverse=True)
        
        # Build the grounding section
        lines = [
            "\n\n=== CONCEPT-TO-CODE MAPPINGS ===",
            "The user has grounded their specification documents against this codebase.",
            "When asked about spec concepts, ALWAYS check if they map to existing code first.",
            "Don't suggest writing from scratch if an implementation already exists.",
            ""
        ]
        
        for b in groundings[:max_mappings]:
            concept_name = b.subject.replace('concept:', '')
            # Handle Unicode safely
            try:
                safe_name = concept_name.encode('ascii', 'replace').decode()
            except:
                safe_name = concept_name
            lines.append(f"  {safe_name} -> {b.object} (confidence: {b.confidence:.2f})")
        
        if len(groundings) > max_mappings:
            lines.append(f"  ... and {len(groundings) - max_mappings} more mappings")
        
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════════
# TOKEN ESTIMATION
# ═══════════════════════════════════════════════════════════════════════════════

def estimate_tokens(text: str) -> int:
    """
    Rough token estimation (~4 chars per token for code).
    
    More accurate than naive len(text)/4 because:
    - Whitespace compresses well
    - Code keywords are often single tokens
    - Variable names split on camelCase/snake_case
    """
    if not text:
        return 0
    # Rough heuristic: ~3.5 chars per token for code
    # Add penalty for special chars (often split into tokens)
    special_chars = sum(1 for c in text if c in '{}[]()<>:;,.')
    return int((len(text) + special_chars) / 3.5)


# ═══════════════════════════════════════════════════════════════════════════════
# CONTEXT SKELETON BUILDER (with Knapsack Logic)
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ContextItem:
    """A single item that might go into the context skeleton."""
    text: str
    priority: int  # Lower = more important (1 = critical, 5 = nice-to-have)
    category: str  # For debugging
    tokens: int = 0
    
    def __post_init__(self):
        if self.tokens == 0:
            self.tokens = estimate_tokens(self.text)


class ContextSkeletonBuilder:
    """
    Builds structured context from beliefs with TOKEN BUDGETING.
    
    Uses knapsack logic:
    - Priority 1: Errors (CRITICAL - task might be to fix these)
    - Priority 2: Current file structure (imports, classes, functions)  
    - Priority 3: User preferences/avoids (learned behavior)
    - Priority 4: Project overview (frameworks, patterns)
    - Priority 5: TODOs (nice context but not critical)
    
    Stops adding items when token budget exhausted.
    """
    
    # Default budget if not specified
    DEFAULT_TOKEN_BUDGET = 1500
    
    @classmethod
    def build(
        cls, 
        belief_store: BeliefStore, 
        current_file: str = None,
        token_budget: int = None
    ) -> str:
        """
        Build structured context skeleton within token budget.
        
        Args:
            belief_store: Source of beliefs
            current_file: Current file being edited
            token_budget: Max tokens to use (default 1500)
            
        Returns:
            Context string that fits within budget
        """
        budget = token_budget or cls.DEFAULT_TOKEN_BUDGET
        items: List[ContextItem] = []
        
        # === GATHER ALL CANDIDATE ITEMS ===
        
        # Priority 1: ERRORS (critical - might be what user wants fixed)
        if current_file:
            from pathlib import Path as PathLib
            file_subject = f"file:{PathLib(current_file).name}"
            file_beliefs = belief_store.query(subject=file_subject)
            
            errors = [b.object for b in file_beliefs if b.predicate == "has_error"]
            if errors:
                # Each error gets its own high-priority item
                for err in errors[:5]:  # Cap at 5 errors
                    items.append(ContextItem(
                        text=f"**ERROR:** {err}",
                        priority=1,
                        category="error"
                    ))
        
        # Priority 2: Current file structure
        if current_file:
            file_subject = f"file:{PathLib(current_file).name}"
            file_beliefs = belief_store.query(subject=file_subject)
            
            if file_beliefs:
                imports = [b.object for b in file_beliefs if b.predicate == "imports"]
                functions = [b.object for b in file_beliefs if b.predicate == "defines_function"]
                classes = [b.object for b in file_beliefs if b.predicate == "defines_class"]
                patterns = [b.object for b in file_beliefs if b.predicate == "has_pattern"]
                
                items.append(ContextItem(
                    text=f"**Current file:** {current_file}",
                    priority=2,
                    category="file_header"
                ))
                
                if classes:
                    # Classes are important - show first 10
                    items.append(ContextItem(
                        text=f"Classes: {', '.join(classes[:10])}",
                        priority=2,
                        category="classes"
                    ))
                
                if functions:
                    # Show first 15 functions, more can be added if budget allows
                    items.append(ContextItem(
                        text=f"Functions: {', '.join(functions[:15])}",
                        priority=2,
                        category="functions"
                    ))
                    # Overflow functions at lower priority
                    if len(functions) > 15:
                        items.append(ContextItem(
                            text=f"... and {len(functions) - 15} more functions",
                            priority=5,
                            category="functions_overflow"
                        ))
                
                if imports:
                    # Imports help LLM understand available modules
                    items.append(ContextItem(
                        text=f"Imports: {', '.join(imports[:20])}",
                        priority=3,
                        category="imports"
                    ))
                
                if patterns:
                    items.append(ContextItem(
                        text=f"Patterns: {', '.join(patterns)}",
                        priority=3,
                        category="patterns"
                    ))
        
        # Priority 3: User preferences
        user_beliefs = belief_store.query(subject="user")
        if user_beliefs:
            preferences = list(set(
                b.object for b in user_beliefs 
                if b.predicate in ("prefers", "likely_prefers")
            ))
            avoids = list(set(
                b.object for b in user_beliefs if b.predicate == "avoids"
            ))
            
            if preferences:
                items.append(ContextItem(
                    text=f"User prefers: {', '.join(preferences[:8])}",
                    priority=3,
                    category="preferences"
                ))
            if avoids:
                items.append(ContextItem(
                    text=f"User avoids: {', '.join(avoids[:5])}",
                    priority=3,
                    category="avoids"
                ))
        
        # Priority 4: Project overview
        project_beliefs = belief_store.query(subject="project")
        if project_beliefs:
            frameworks = [b.object for b in project_beliefs if b.predicate == "uses"]
            
            if frameworks:
                items.append(ContextItem(
                    text=f"Frameworks: {', '.join(frameworks[:10])}",
                    priority=4,
                    category="frameworks"
                ))
        
        # Priority 5: TODOs (nice context)
        if current_file:
            file_subject = f"file:{PathLib(current_file).name}"
            file_beliefs = belief_store.query(subject=file_subject)
            todos = [b.object for b in file_beliefs if b.predicate in ("has_todo", "has_fixme")]
            if todos:
                items.append(ContextItem(
                    text=f"TODOs ({len(todos)}): {', '.join(todos[:3])}...",
                    priority=5,
                    category="todos"
                ))
        
        # === KNAPSACK: Pack items by priority until budget exhausted ===
        items.sort(key=lambda x: (x.priority, -x.tokens))  # Priority first, then bigger items
        
        selected: List[ContextItem] = []
        used_tokens = 0
        
        for item in items:
            if used_tokens + item.tokens <= budget:
                selected.append(item)
                used_tokens += item.tokens
            elif item.priority == 1:
                # Errors are critical - always include even if over budget
                selected.append(item)
                used_tokens += item.tokens
        
        # === FORMAT OUTPUT ===
        if not selected:
            return ""
        
        # Group by category for cleaner output
        output_lines = []
        current_category = None
        
        for item in selected:
            output_lines.append(item.text)
        
        return "\n".join(output_lines)


# ═══════════════════════════════════════════════════════════════════════════════
# CONSTRAINT INJECTOR
# ═══════════════════════════════════════════════════════════════════════════════

class ConstraintInjector:
    """
    Injects explicit constraints from beliefs and inference.
    
    Constraints are things like:
    - "Do NOT use the requests library (user prefers async)"
    - "Do NOT modify the authentication logic"
    - "MUST use type hints"
    """
    
    # Patterns that generate constraints
    CONSTRAINT_PATTERNS = {
        # (predicate, object_pattern) → constraint template
        ("avoids", "*"): "Do NOT use {object}",
        ("prefers", "async"): "Prefer async/await patterns over sync",
        ("prefers", "type_hints"): "Include type hints for parameters and return values",
        ("prefers", "sync"): "Use synchronous patterns, avoid async",
        ("has_error", "*"): "Fix the error: {object}",
    }
    
    @classmethod
    def build_constraints(cls, belief_store: BeliefStore) -> List[str]:
        """Build list of explicit constraints from beliefs."""
        constraints = []
        
        # Check for avoids
        avoids = belief_store.query(predicate="avoids")
        for belief in avoids:
            constraints.append(f"Do NOT use {belief.object}")
        
        # Check for preferences that imply constraints
        prefs = belief_store.query(predicate="prefers")
        for belief in prefs:
            if belief.object == "async":
                constraints.append("Prefer async/await patterns")
            elif belief.object == "sync":
                constraints.append("Use synchronous patterns, avoid async")
            elif belief.object == "type_hints":
                constraints.append("Include type hints")
            elif belief.object == "minimal":
                constraints.append("Minimal code, no unnecessary abstractions")
            elif belief.object == "defensive":
                constraints.append("Add error handling and input validation")
        
        # High-confidence inferences become soft constraints
        inferred = belief_store.query(predicate="likely_prefers")
        for belief in inferred:
            if belief.confidence > 0.7:
                constraints.append(f"Consider: {belief.object} (inferred preference)")
        
        return constraints


# ═══════════════════════════════════════════════════════════════════════════════
# PROMPT FLATTENER (For Completion API)
# ═══════════════════════════════════════════════════════════════════════════════

class PromptFlattener:
    """
    Converts chat-style (system, user) prompts into raw text for completion API.
    
    Supports multiple formats:
    - llama2: Llama-2 instruct format ([INST], <<SYS>>)
    - llama3: Llama-3 instruct format (<|begin_of_text|>, <|start_header_id|>)
    - chatml: ChatML format (<|im_start|>, <|im_end|>)
    - raw: No template, just concatenate
    
    Many local backends (llama.cpp, text-generation-webui) work better 
    with raw completion endpoint than chat API.
    """
    
    # === LLAMA-2 FORMAT ===
    # Used by: CodeLlama, Llama-2-chat, many finetunes
    LLAMA2_TEMPLATE = """<s>[INST] <<SYS>>
{system}
<</SYS>>

{user} [/INST]"""
    
    # === LLAMA-3 FORMAT ===
    # Used by: Llama-3-instruct, CodeLlama-3
    LLAMA3_TEMPLATE = """<|begin_of_text|><|start_header_id|>system<|end_header_id|>

{system}<|eot_id|><|start_header_id|>user<|end_header_id|>

{user}<|eot_id|><|start_header_id|>assistant<|end_header_id|}

"""
    
    # === CHATML FORMAT ===
    # Used by: Qwen, some OpenAI-compatible servers
    CHATML_TEMPLATE = """<|im_start|>system
{system}<|im_end|>
<|im_start|>user
{user}<|im_end|>
<|im_start|>assistant
"""
    
    # === MISTRAL FORMAT ===
    # Used by: Mistral-instruct, Mixtral
    MISTRAL_TEMPLATE = """<s>[INST] {system}

{user} [/INST]"""
    
    # === RAW FORMAT ===
    # No special tokens, just concatenate
    RAW_TEMPLATE = "{system}\n\nUser: {user}\n\nAssistant:"
    
    # Template registry
    TEMPLATES = {
        "llama2": LLAMA2_TEMPLATE,
        "llama3": LLAMA3_TEMPLATE,
        "chatml": CHATML_TEMPLATE,
        "mistral": MISTRAL_TEMPLATE,
        "raw": RAW_TEMPLATE,
    }
    
    @classmethod
    def flatten(
        cls, 
        system_prompt: str, 
        user_prompt: str, 
        format: str = "llama2"
    ) -> str:
        """
        Flatten chat-style prompts into raw text for completion API.
        
        Args:
            system_prompt: System message content
            user_prompt: User message content
            format: One of llama2, llama3, chatml, mistral, raw
            
        Returns:
            Single string ready for completion endpoint
        """
        template = cls.TEMPLATES.get(format, cls.RAW_TEMPLATE)
        return template.format(system=system_prompt, user=user_prompt)
    
    @classmethod
    def get_stop_tokens(cls, format: str) -> List[str]:
        """Get appropriate stop tokens for each format."""
        stops = {
            "llama2": ["[/INST]", "[INST]", "</s>"],
            "llama3": ["<|eot_id|>", "<|end_of_text|>"],
            "chatml": ["<|im_end|>", "<|im_start|>"],
            "mistral": ["[/INST]", "</s>"],
            "raw": ["User:", "\n\n\n"],
        }
        return stops.get(format, stops["raw"])


# ═══════════════════════════════════════════════════════════════════════════════
# STRICT JSON SCHEMAS (The Firewall)
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ExtractedPreference:
    """A preference extracted from LLM response."""
    name: str
    confidence: float
    evidence: str


@dataclass
class ExtractedSuggestion:
    """A library/tool suggestion from LLM response."""
    name: str
    reason: str
    confidence: float


@dataclass
class LLMExtractionResult:
    """
    Validated extraction from LLM response.
    
    This schema acts as a FIREWALL between chaotic LLM output
    and the structured BeliefStore.
    """
    new_preferences: List[ExtractedPreference] = field(default_factory=list)
    suggestions: List[ExtractedSuggestion] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    extraction_confidence: float = 0.5
    raw_response_hash: str = ""


class ResponseValidator:
    """
    Parses and validates LLM responses.
    
    CRITICAL: This is the ONLY path for LLM output to become beliefs.
    Invalid responses are REJECTED, not fuzzily parsed.
    """
    
    JSON_PATTERN = re.compile(r'```json\s*(\{.*?\})\s*```', re.DOTALL)
    
    @classmethod
    def extract_and_validate(cls, raw_response: str) -> Optional[LLMExtractionResult]:
        """
        Extract structured data from LLM response.
        
        Returns None if:
        - No JSON block found
        - JSON is malformed
        - Schema validation fails
        """
        match = cls.JSON_PATTERN.search(raw_response)
        if not match:
            return None
        
        try:
            json_str = match.group(1)
            data = json.loads(json_str)
            
            result = LLMExtractionResult(
                raw_response_hash=hashlib.md5(raw_response.encode()).hexdigest()[:12]
            )
            
            # Parse preferences
            for pref_data in data.get("new_preferences", []):
                if cls._validate_preference(pref_data):
                    result.new_preferences.append(ExtractedPreference(
                        name=pref_data["name"][:50],
                        confidence=min(1.0, max(0.0, float(pref_data["confidence"]))),
                        evidence=pref_data.get("evidence", "")[:200]
                    ))
            
            # Parse suggestions
            for sugg_data in data.get("suggestions", []):
                if cls._validate_suggestion(sugg_data):
                    result.suggestions.append(ExtractedSuggestion(
                        name=sugg_data["name"][:50],
                        reason=sugg_data.get("reason", "")[:200],
                        confidence=min(1.0, max(0.0, float(sugg_data.get("confidence", 0.5))))
                    ))
            
            # Parse warnings
            for warning in data.get("warnings", []):
                if isinstance(warning, str) and len(warning) < 500:
                    result.warnings.append(warning)
            
            result.extraction_confidence = min(1.0, max(0.0, 
                float(data.get("extraction_confidence", 0.5))))
            
            return result
            
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
            # Invalid response - reject entirely
            return None
    
    @classmethod
    def _validate_preference(cls, data: dict) -> bool:
        """Validate preference structure."""
        if not isinstance(data, dict):
            return False
        if "name" not in data or not isinstance(data["name"], str):
            return False
        if "confidence" not in data:
            return False
        # No injection attacks
        if any(c in data.get("name", "") for c in [':', ';', '{', '}', '<', '>']):
            return False
        return True
    
    @classmethod
    def _validate_suggestion(cls, data: dict) -> bool:
        """Validate suggestion structure."""
        if not isinstance(data, dict):
            return False
        if "name" not in data or not isinstance(data["name"], str):
            return False
        return True


# ═══════════════════════════════════════════════════════════════════════════════
# LLM BRIDGE - Main Component
# ═══════════════════════════════════════════════════════════════════════════════

class LLMBridge:
    """
    Bridge between NarsLite reasoning and LoRA-powered LLM.
    
    Responsibilities:
    1. Build state-contingent prompts
    2. Inject structured context (not random chunks)
    3. Add explicit constraints
    4. Call LoRA endpoint
    5. Parse and validate responses
    6. Convert extractions to belief proposals
    """
    
    # Extraction prompt suffix
    EXTRACTION_SUFFIX = """

---
If you made any assumptions about user preferences, output them in a JSON block:

```json
{
  "new_preferences": [
    {"name": "preference_name", "confidence": 0.0-1.0, "evidence": "why you think this"}
  ],
  "suggestions": [
    {"name": "library_or_tool", "reason": "why suggested", "confidence": 0.0-1.0}
  ],
  "warnings": ["any warnings or caveats"],
  "extraction_confidence": 0.0-1.0
}
```

Only include if you have actual extractions. Empty arrays are fine. Omit the block entirely if nothing to report.
"""
    
    def __init__(
        self,
        belief_store: BeliefStore,
        lora_config: Optional[LoRAConfig] = None,
        session: Optional[SessionState] = None
    ):
        self.store = belief_store
        self.config = lora_config or LoRAConfig()
        self.session = session or SessionState()
        
        # HTTP client
        if HAS_HTTPX:
            self._client = httpx.Client(timeout=self.config.timeout_seconds)
        else:
            self._client = None
        
        # Stats
        self.total_requests = 0
        self.total_tokens_in = 0
        self.total_tokens_out = 0
        self.extraction_successes = 0
        self.extraction_failures = 0
    
    def build_prompt(
        self,
        user_query: str,
        context: CodingContext,
        current_file: str = None,
        code_snippet: str = None,
        mercy_confidence: float = 0.5,
        style_hint: Optional[StyleHint] = None
    ) -> Tuple[str, str]:
        """
        Build complete prompt with system and user messages.
        
        Respects token budget from config.max_input_tokens.
        
        Returns:
            (system_prompt, user_prompt)
        """
        # === SYSTEM PROMPT (state-contingent) ===
        # Pass belief_store to include grounding context (concept-to-code mappings)
        system = SystemPromptBuilder.build(context, mercy_confidence, style_hint, self.store)
        system_tokens = estimate_tokens(system)
        
        # === CALCULATE BUDGET FOR CONTEXT SKELETON ===
        total_budget = self.config.max_input_tokens
        
        # Reserve space for fixed parts
        query_tokens = estimate_tokens(user_query) + 50  # +headers
        snippet_tokens = estimate_tokens(code_snippet[:2000]) if code_snippet else 0
        extraction_suffix_tokens = 200  # The JSON extraction instructions
        
        # Skeleton gets whatever's left
        skeleton_budget = max(
            200,  # Minimum for errors/basic context
            total_budget - system_tokens - query_tokens - snippet_tokens - extraction_suffix_tokens
        )
        
        # === USER PROMPT ===
        user_parts = []
        
        # Context skeleton (structured, not random) with TOKEN BUDGET
        skeleton = ContextSkeletonBuilder.build(
            self.store, 
            current_file,
            token_budget=skeleton_budget
        )
        if skeleton:
            user_parts.append("### Project Context")
            user_parts.append(skeleton)
        
        # Explicit constraints (cheap, always include)
        constraints = ConstraintInjector.build_constraints(self.store)
        if constraints:
            user_parts.append("\n### Constraints")
            for c in constraints[:5]:  # Limit to top 5
                user_parts.append(f"- {c}")
        
        # Code snippet if provided (truncate to fit)
        if code_snippet:
            # Further truncate if we're over budget
            max_snippet = min(2000, int(snippet_tokens * 3.5))  # Convert back to chars
            user_parts.append("\n### Current Code")
            user_parts.append(f"```\n{code_snippet[:max_snippet]}\n```")
        
        # User's actual query
        user_parts.append(f"\n### Request")
        user_parts.append(user_query)
        
        # Extraction suffix (for belief learning)
        user_parts.append(self.EXTRACTION_SUFFIX)
        
        user_prompt = "\n".join(user_parts)
        
        return system, user_prompt
    
    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None
    ) -> Tuple[str, Dict]:
        """
        Call LLM endpoint for completion.
        
        Automatically uses Chat API or Completion API based on config.
        For Completion API, flattens prompts using configured format.
        
        Returns:
            (response_text, metadata)
        """
        temperature = temperature or self.config.temperature
        max_tokens = max_tokens or self.config.max_tokens
        
        # Detect if this is Ollama (uses /api/ paths)
        is_ollama = "/api/" in self.config.chat_path
        
        # Build request payload based on API type
        if self.config.use_chat_api:
            if is_ollama:
                # Ollama chat API format
                payload = {
                    "model": self.config.model_name,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    "stream": False,  # CRITICAL for Ollama
                    "options": {
                        "temperature": temperature,
                        "num_predict": max_tokens,
                    }
                }
            else:
                # OpenAI-compatible chat API
                payload = {
                    "model": self.config.model_name,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "stop": self.config.stop_sequences
                }
        else:
            # Completion API: flatten to single prompt string
            flat_prompt = PromptFlattener.flatten(
                system_prompt, 
                user_prompt, 
                self.config.prompt_format
            )
            # Get format-appropriate stop tokens
            stop_tokens = PromptFlattener.get_stop_tokens(self.config.prompt_format)
            
            if is_ollama:
                payload = {
                    "model": self.config.model_name,
                    "prompt": flat_prompt,
                    "stream": False,
                    "options": {
                        "temperature": temperature,
                        "num_predict": max_tokens,
                    }
                }
            else:
                payload = {
                    "model": self.config.model_name,
                    "prompt": flat_prompt,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "stop": stop_tokens + self.config.stop_sequences
                }
        
        # Add LoRA adapter if specified
        if self.config.lora_adapter:
            payload["lora_adapter"] = self.config.lora_adapter
        
        # Make request
        for attempt in range(self.config.retry_count + 1):
            try:
                response_data = self._make_request(payload)
                self.total_requests += 1
                
                # Extract response text - handle both OpenAI and Ollama formats
                if "choices" in response_data and response_data["choices"]:
                    # OpenAI format
                    choice = response_data["choices"][0]
                    if "message" in choice:
                        text = choice["message"].get("content", "")
                    else:
                        text = choice.get("text", "")
                    usage = response_data.get("usage", {})
                    tokens_in = usage.get("prompt_tokens", 0)
                    tokens_out = usage.get("completion_tokens", 0)
                elif "message" in response_data:
                    # Ollama chat format: {"message": {"role": "assistant", "content": "..."}}
                    text = response_data["message"].get("content", "")
                    tokens_in = response_data.get("prompt_eval_count", 0)
                    tokens_out = response_data.get("eval_count", 0)
                elif "response" in response_data:
                    # Ollama generate format: {"response": "..."}
                    text = response_data.get("response", "")
                    tokens_in = response_data.get("prompt_eval_count", 0)
                    tokens_out = response_data.get("eval_count", 0)
                else:
                    text = str(response_data)
                    tokens_in = 0
                    tokens_out = 0
                
                # Track tokens
                self.total_tokens_in += tokens_in
                self.total_tokens_out += tokens_out
                
                return text, {
                    "model": self.config.model_name,
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "attempt": attempt + 1
                }
                
            except Exception as e:
                if attempt < self.config.retry_count:
                    time.sleep(self.config.retry_delay)
                    continue
                else:
                    return f"[ERROR: {str(e)}]", {"error": str(e)}
    
    def _make_request(self, payload: Dict) -> Dict:
        """Make HTTP request to LLM endpoint."""
        # Use chat or completions endpoint based on config
        url = self.config.chat_url if self.config.use_chat_api else self.config.completions_url
        
        if HAS_HTTPX:
            response = self._client.post(
                url,
                json=payload,
                headers=self.config.headers
            )
            response.raise_for_status()
            return response.json()
        else:
            # Fallback to urllib
            data = json.dumps(payload).encode('utf-8')
            req = urllib.request.Request(
                url,
                data=data,
                headers=self.config.headers,
                method='POST'
            )
            with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
                return json.loads(resp.read().decode('utf-8'))
    
    def query(
        self,
        user_query: str,
        context: CodingContext,
        current_file: str = None,
        code_snippet: str = None,
        mercy_confidence: float = 0.5,
        style_hint: Optional[StyleHint] = None
    ) -> Tuple[str, Optional[LLMExtractionResult], Dict]:
        """
        Full query pipeline: build prompt → call LLM → parse response.
        
        Returns:
            (response_text, extractions, metadata)
        """
        # Build prompt
        system, user = self.build_prompt(
            user_query=user_query,
            context=context,
            current_file=current_file,
            code_snippet=code_snippet,
            mercy_confidence=mercy_confidence,
            style_hint=style_hint
        )
        
        # Call LLM
        response_text, meta = self.complete(system, user)
        
        # Parse extractions
        extractions = ResponseValidator.extract_and_validate(response_text)
        if extractions:
            self.extraction_successes += 1
        else:
            self.extraction_failures += 1
        
        meta["has_extractions"] = extractions is not None
        
        return response_text, extractions, meta
    
    def apply_extractions(
        self, 
        extractions: LLMExtractionResult,
        discount: float = 0.6
    ) -> int:
        """
        Apply validated extractions to BeliefStore.
        
        Extractions are heavily discounted (LLM guesses are not authoritative).
        
        Returns:
            Number of beliefs added
        """
        if not extractions:
            return 0
        
        added = 0
        
        # Add preferences (as INFERRED, heavily discounted)
        for pref in extractions.new_preferences:
            belief = Belief(
                subject="user",
                predicate="might_prefer",  # Note: "might" - not definitive
                object=pref.name.lower().strip(),
                belief_type=BeliefType.INFERRED,
                source=BeliefSource.INFERRED,  # LLM extractions are guesses
                confidence=pref.confidence * discount * extractions.extraction_confidence
            )
            self.store.add(belief)
            added += 1
        
        # Add suggestions (even more discounted)
        for sugg in extractions.suggestions:
            belief = Belief(
                subject="llm",
                predicate="suggested",
                object=sugg.name.lower().strip(),
                belief_type=BeliefType.INFERRED,
                source=BeliefSource.INFERRED,
                confidence=sugg.confidence * discount * 0.5  # Extra discount for suggestions
            )
            self.store.add(belief)
            added += 1
        
        return added
    
    def get_stats(self) -> Dict:
        """Get bridge statistics."""
        return {
            "total_requests": self.total_requests,
            "total_tokens_in": self.total_tokens_in,
            "total_tokens_out": self.total_tokens_out,
            "extraction_successes": self.extraction_successes,
            "extraction_failures": self.extraction_failures,
            "extraction_rate": (
                self.extraction_successes / max(1, self.total_requests)
            )
        }
    
    def close(self):
        """Cleanup resources."""
        if HAS_HTTPX and self._client:
            self._client.close()


# ═══════════════════════════════════════════════════════════════════════════════
# ASYNC VERSION
# ═══════════════════════════════════════════════════════════════════════════════

class AsyncLLMBridge(LLMBridge):
    """
    Async version of LLM Bridge for concurrent requests.
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if HAS_HTTPX:
            self._async_client = httpx.AsyncClient(timeout=self.config.timeout_seconds)
    
    async def complete_async(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None
    ) -> Tuple[str, Dict]:
        """Async version of complete()."""
        if not HAS_HTTPX:
            # Fall back to sync
            return self.complete(system_prompt, user_prompt, temperature, max_tokens)
        
        temperature = temperature or self.config.temperature
        max_tokens = max_tokens or self.config.max_tokens
        
        payload = {
            "model": self.config.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stop": self.config.stop_sequences
        }
        
        if self.config.lora_adapter:
            payload["lora_adapter"] = self.config.lora_adapter
        
        url = self.config.chat_url if self.config.use_chat_api else self.config.completions_url
        
        for attempt in range(self.config.retry_count + 1):
            try:
                response = await self._async_client.post(
                    url,
                    json=payload,
                    headers=self.config.headers
                )
                response.raise_for_status()
                response_data = response.json()
                self.total_requests += 1
                
                if "choices" in response_data and response_data["choices"]:
                    choice = response_data["choices"][0]
                    if "message" in choice:
                        text = choice["message"].get("content", "")
                    else:
                        text = choice.get("text", "")
                else:
                    text = response_data.get("response", "")
                
                usage = response_data.get("usage", {})
                self.total_tokens_in += usage.get("prompt_tokens", 0)
                self.total_tokens_out += usage.get("completion_tokens", 0)
                
                return text, {"model": self.config.model_name, "attempt": attempt + 1}
                
            except Exception as e:
                if attempt < self.config.retry_count:
                    await asyncio.sleep(self.config.retry_delay)
                    continue
                else:
                    return f"[ERROR: {str(e)}]", {"error": str(e)}
    
    async def query_async(
        self,
        user_query: str,
        context: CodingContext,
        **kwargs
    ) -> Tuple[str, Optional[LLMExtractionResult], Dict]:
        """Async version of query()."""
        system, user = self.build_prompt(user_query, context, **kwargs)
        response_text, meta = await self.complete_async(system, user)
        extractions = ResponseValidator.extract_and_validate(response_text)
        if extractions:
            self.extraction_successes += 1
        else:
            self.extraction_failures += 1
        meta["has_extractions"] = extractions is not None
        return response_text, extractions, meta
    
    async def close_async(self):
        """Async cleanup."""
        if HAS_HTTPX and hasattr(self, '_async_client'):
            await self._async_client.aclose()


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FACTORY
# ═══════════════════════════════════════════════════════════════════════════════

def create_llm_bridge(
    belief_store: BeliefStore,
    base_url: str = "http://localhost:8080",
    model_name: str = "codellama-7b",
    lora_adapter: str = None,
    session: SessionState = None,
    async_mode: bool = False
) -> LLMBridge:
    """
    Create an LLM Bridge with LoRA configuration.
    
    Args:
        belief_store: BeliefStore for context
        base_url: LLM server URL
        model_name: Model identifier
        lora_adapter: Path to LoRA weights (optional)
        session: SessionState for inhibition tracking
        async_mode: Use async client
    
    Returns:
        LLMBridge or AsyncLLMBridge
    """
    config = LoRAConfig(
        base_url=base_url,
        model_name=model_name,
        lora_adapter=lora_adapter
    )
    
    if async_mode:
        return AsyncLLMBridge(belief_store, config, session)
    else:
        return LLMBridge(belief_store, config, session)


# ═══════════════════════════════════════════════════════════════════════════════
# MODEL PRESETS
# ═══════════════════════════════════════════════════════════════════════════════

class ModelPresets:
    """
    Pre-configured LoRAConfig for common models.
    
    Usage:
        config = ModelPresets.dolphin_nemo()
        bridge = LLMBridge(belief_store, config)
    """
    
    @staticmethod
    def dolphin_nemo(base_url: str = "http://localhost:8080") -> LoRAConfig:
        """
        Dolphin-Mistral-Nemo 12B - ChatML format, good for coding.
        
        VRAM: ~8GB quantized (Q4), ~24GB fp16
        Context: 128K native, limited to 8K for safety
        """
        return LoRAConfig(
            base_url=base_url,
            model_name="CognitiveComputations/dolphin-mistral-nemo",
            context_window_size=8192,
            reserved_output_tokens=1024,
            prompt_format="chatml",
            max_tokens=1024,
            stop_sequences=["<|im_end|>", "<|im_start|>", "```\n\n"],
        )
    
    @staticmethod
    def codellama_7b(base_url: str = "http://localhost:8080") -> LoRAConfig:
        """
        CodeLlama 7B - Llama-2 format, specialized for code.
        
        VRAM: ~4GB quantized, ~14GB fp16
        Context: 16K native
        """
        return LoRAConfig(
            base_url=base_url,
            model_name="codellama/CodeLlama-7b-Instruct-hf",
            context_window_size=4096,
            reserved_output_tokens=512,
            prompt_format="llama2",
            max_tokens=512,
            stop_sequences=["[/INST]", "</s>", "```\n\n"],
        )
    
    @staticmethod
    def deepseek_coder(base_url: str = "http://localhost:8080") -> LoRAConfig:
        """
        DeepSeek Coder - ChatML format, strong coding model.
        
        VRAM: Varies by size (1.3B to 33B)
        Context: 16K native
        """
        return LoRAConfig(
            base_url=base_url,
            model_name="deepseek-ai/deepseek-coder-6.7b-instruct",
            context_window_size=8192,
            reserved_output_tokens=1024,
            prompt_format="chatml",
            max_tokens=1024,
            stop_sequences=["<|im_end|>", "<|im_start|>", "```\n\n"],
        )
    
    @staticmethod
    def qwen_coder(base_url: str = "http://localhost:8080") -> LoRAConfig:
        """
        Qwen2.5-Coder - ChatML format, excellent for code.
        
        VRAM: Varies by size (0.5B to 32B)
        Context: 128K native
        """
        return LoRAConfig(
            base_url=base_url,
            model_name="Qwen/Qwen2.5-Coder-7B-Instruct",
            context_window_size=16384,
            reserved_output_tokens=2048,
            prompt_format="chatml",
            max_tokens=2048,
            temperature=0.6,  # Qwen likes slightly lower temp
            stop_sequences=["<|im_end|>", "<|im_start|>", "<|endoftext|>"],
        )
    
    @staticmethod
    def ollama_default(
        base_url: str = "http://localhost:11434",
        model_name: str = "codellama"
    ) -> LoRAConfig:
        """
        Generic Ollama config - uses Ollama's native API.
        
        Ollama handles prompt formatting internally.
        """
        return LoRAConfig(
            base_url=base_url,
            chat_path="/api/chat",
            completions_path="/api/generate",
            model_name=model_name,
            context_window_size=4096,
            use_chat_api=True,
            prompt_format="raw",  # Ollama handles internally
        )

