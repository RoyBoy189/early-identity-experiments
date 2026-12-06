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
    model_name: str = "mercy-core:latest"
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
    timeout_seconds: float = 120.0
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

        # Keep it simple - small models get confused by complex meta-instructions
        prompt += """

When the user asks about code, analyze it and give a direct answer.
If code is provided, explain what the relevant function does."""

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
    
    # Extraction prompt suffix - only used when no code context is provided
    # Small models get confused by this when code is present
    EXTRACTION_SUFFIX = """

IMPORTANT: First, answer the user's question directly and completely. After your answer, if you made any assumptions about user preferences, you may optionally add a JSON block at the very end (most responses don't need this).
"""

    # Simpler suffix for when code is present - focuses model on answering
    CODE_CONTEXT_SUFFIX = """

Answer the question about the code above directly and concisely."""
    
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

        # ===  MENTION = FETCH: Auto-fetch mentioned files AND functions ===
        # Extract filenames from user query (e.g., "router.py", "config.json")
        import re
        mentioned_files = re.findall(r'\b(\w+\.(?:py|js|ts|tsx|jsx|java|cpp|h|c|go|rs|rb|php|md|txt|json|yaml|yml|toml|ini|cfg|conf))\b', user_query, re.IGNORECASE)

        # Extract function names (snake_case identifiers that look like functions)
        # Match: categorize_drift_custom, build_prompt, _is_spec_file
        # Don't match: a, is, the (too short), CONSTANTS (uppercase)
        mentioned_functions = re.findall(r'\b([a-z_][a-z0-9_]{3,})\b', user_query)
        # Filter out common words and require underscore OR long name (12+ chars)
        # Real functions usually have underscores: build_prompt, categorize_drift
        common_words = {
            'debug', 'think', 'check', 'test', 'help', 'know', 'make', 'call', 'find', 'show', 'tell',
            'code', 'file', 'something', 'anything', 'everything', 'nothing',
            'wrong', 'right', 'good', 'best', 'better', 'more', 'less', 'just', 'only',
            'this', 'that', 'what', 'when', 'where', 'which', 'with', 'from', 'have', 'been',
            'were', 'will', 'would', 'could', 'should', 'about', 'into', 'your', 'some', 'than', 'them', 'then'
        }
        mentioned_functions = [f for f in mentioned_functions if f not in common_words and ('_' in f or len(f) > 12)]

        # Context skeleton (structured, not random) with TOKEN BUDGET
        skeleton = ContextSkeletonBuilder.build(
            self.store,
            current_file,
            token_budget=skeleton_budget
        )
        if skeleton:
            user_parts.append("### Project Context")
            user_parts.append(skeleton)

        # Add mentioned files' content (if found)
        if mentioned_files:
            from pathlib import Path

            # Try to find and read mentioned files
            for filename in mentioned_files[:3]:  # Limit to 3 files to conserve tokens
                # Search in current directory and subdirectories
                found_path = None
                try:
                    # Try common locations
                    search_paths = [
                        Path.cwd() / filename,
                        Path.cwd() / "MercyAndNarsv2" / filename,
                        Path(current_file).parent / filename if current_file else None
                    ]

                    for path in search_paths:
                        if path and path.exists() and path.is_file():
                            found_path = path
                            break

                    if found_path:
                        content = found_path.read_text(encoding='utf-8', errors='ignore')
                        # Truncate to reasonable size
                        max_file_size = 500  # chars, ~125 tokens
                        if len(content) > max_file_size:
                            content = content[:max_file_size] + f"\n... (truncated, {len(content)} chars total)"

                        user_parts.append(f"\n### Content of {filename}")
                        user_parts.append(f"```\n{content}\n```")
                except Exception:
                    # File not found or read error - silently skip
                    pass

        # Add mentioned functions' definitions (if found in belief store)
        ghost_functions = []  # Track functions that don't exist
        if mentioned_functions:
            for func_name in mentioned_functions[:2]:  # Limit to 2 functions
                # QUICK CHECK: Does this function exist in our belief store?
                func_beliefs = self.store.query(predicate="defines_function", object=func_name)

                if func_beliefs:
                    # Found the function! Get the file it's in
                    belief = func_beliefs[0]
                    file_subject = belief.subject  # e.g., "file:router.py"
                    filename = file_subject.replace("file:", "")

                    try:
                        from pathlib import Path
                        # Try to find the file
                        search_paths = [
                            Path.cwd() / filename,
                            Path.cwd() / "MercyAndNarsv2" / filename,
                            Path(current_file).parent / filename if current_file else None
                        ]

                        found_path = None
                        for path in search_paths:
                            if path and path.exists() and path.is_file():
                                found_path = path
                                break

                        if found_path:
                            # Read file and extract function
                            content = found_path.read_text(encoding='utf-8', errors='ignore')
                            # Simple extraction: find "def func_name" and grab ~30 lines
                            lines = content.split('\n')
                            for i, line in enumerate(lines):
                                if f'def {func_name}' in line or f'async def {func_name}' in line:
                                    # Found it! Grab function (up to 30 lines or until next def)
                                    func_lines = [line]
                                    for j in range(i+1, min(i+30, len(lines))):
                                        next_line = lines[j]
                                        # Stop if we hit another function definition at same indent level
                                        if next_line.startswith('def ') or next_line.startswith('async def ') or next_line.startswith('class '):
                                            break
                                        func_lines.append(next_line)

                                    func_code = '\n'.join(func_lines)
                                    user_parts.append(f"\n### Function: {func_name} (from {filename})")
                                    user_parts.append(f"```python\n{func_code}\n```")
                                    break
                    except Exception:
                        # Failed to extract - mark as ghost
                        ghost_functions.append(func_name)
                else:
                    # Function not found in belief store - it's a ghost!
                    ghost_functions.append(func_name)

        # FOCUS SPOTLIGHT: Highlight what the user is specifically asking about
        # Extract action + target from query (e.g., "debug get_status", "analyze calculate_decay")
        import re
        focus_match = re.search(r'\b(debug|analyze|explain|fix|check)\s+([a-zA-Z_]\w*)', user_query, re.IGNORECASE)
        if focus_match and mentioned_functions:
            target_func = focus_match.group(2)

            # If code_snippet is provided, inject spotlight even for "ghost" functions
            # because the user is providing the code directly (not relying on belief store)
            should_inject_spotlight = False
            if target_func in mentioned_functions and target_func not in ghost_functions:
                # Function exists in belief store - always inject
                should_inject_spotlight = True
            elif target_func in ghost_functions and code_snippet:
                # Ghost function BUT user provided code directly - inject spotlight and skip ghost warning
                should_inject_spotlight = True
                ghost_functions.remove(target_func)  # Don't warn about this one

            if should_inject_spotlight:
                # Simple focus hint - avoid complex instructions that small models echo back
                spotlight = f"\nFocus on the `{target_func}` function.\n"
                user_parts.insert(0, spotlight)

        # GHOST FUNCTION WARNING: Simplified for small models
        if ghost_functions:
            warning = f"\nNote: {', '.join(ghost_functions)} not found in the code.\n"
            user_parts.insert(0, warning)
        
        # Explicit constraints (cheap, always include)
        constraints = ConstraintInjector.build_constraints(self.store)
        if constraints:
            user_parts.append("\n### Constraints")
            for c in constraints[:5]:  # Limit to top 5
                user_parts.append(f"- {c}")
        
        # Code/document snippet if provided (truncate to fit)
        if code_snippet:
            # Determine file type from current_file path
            is_document = False
            if current_file:
                ext = current_file.lower().split('.')[-1] if '.' in current_file else ''
                is_document = ext in ('md', 'txt', 'rst', 'tex', 'latex')

            # Use higher limit for documents (less dense than code)
            # Qwen 14B has 8192 context window (~32K chars) - can handle more
            # Code: 2000 chars (~500 tokens), Documents: 12000 chars (~3000 tokens)
            # Still leaves ~4000 tokens for system prompt, beliefs, and response
            base_limit = 12000 if is_document else 2000
            max_snippet = min(base_limit, int(snippet_tokens * 3.5))

            total_chars = len(code_snippet)
            truncated_code = code_snippet[:max_snippet]

            # Add truncation notice with stats
            if total_chars > max_snippet:
                pct_shown = (max_snippet / total_chars) * 100
                truncated_code += f"\n\n... (showing {max_snippet:,} of {total_chars:,} chars, {pct_shown:.0f}%)"

            label = "Document" if is_document else "Code"
            user_parts.append(f"\n### Current {label} (excerpt)")
            user_parts.append(f"```\n{truncated_code}\n```")
        
        # User's actual query
        user_parts.append(f"\n### Request")
        user_parts.append(user_query)

        # Suffix depends on whether code is present
        # Small models get confused by the extraction JSON instructions when code is present
        if code_snippet:
            user_parts.append(self.CODE_CONTEXT_SUFFIX)
        else:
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

        # PRE-FLIGHT CHECK: Estimate prompt size and warn if too large
        prompt_size_chars = len(system_prompt) + len(user_prompt)
        estimated_tokens = prompt_size_chars // 4  # Rough estimate: 4 chars per token
        max_prompt_tokens = self.config.context_window_size - self.config.reserved_output_tokens

        if estimated_tokens > max_prompt_tokens:
            warning = f"⚠️ PROMPT TOO LARGE\n\n"
            warning += f"Estimated: ~{estimated_tokens} tokens\n"
            warning += f"Limit: {max_prompt_tokens} tokens ({self.config.context_window_size} context - {self.config.reserved_output_tokens} reserved)\n\n"
            warning += "This may cause a 500 error. Try:\n"
            warning += "  - Use /file command to load code, then ask specific questions\n"
            warning += "  - Ask about specific functions instead of entire files\n"
            warning += "  - Break your query into smaller parts\n"
            return warning, {
                "error": "prompt_too_large",
                "estimated_tokens": estimated_tokens,
                "max_tokens": max_prompt_tokens
            }

        # DEBUG: Log payload size for troubleshooting
        import json
        payload_str = json.dumps(payload)
        payload_size = len(payload_str)

        # DEBUG: Log what we're sending to the model
        import sys
        print(f"[DEBUG] Payload size: {payload_size} bytes (~{payload_size // 4} tokens)", file=sys.stderr)
        if "messages" in payload:
            for msg in payload["messages"]:
                role = msg.get("role", "?")
                content = msg.get("content", "")[:300]
                print(f"[DEBUG] {role.upper()}: {content}...", file=sys.stderr)

        if payload_size > 50000:  # Log if unusually large
            print(f"[DEBUG] WARNING: Large payload: {payload_size} bytes (~{payload_size // 4} tokens)", file=sys.stderr)

        # Make request
        for attempt in range(self.config.retry_count + 1):
            try:
                response_data = self._make_request(payload)
                self.total_requests += 1

                # DEBUG: Log raw Ollama response
                import sys
                print(f"[DEBUG] Ollama raw response keys: {response_data.keys()}", file=sys.stderr)
                print(f"[DEBUG] Ollama response: {str(response_data)[:500]}", file=sys.stderr)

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
                error_msg = str(e)

                # Try to extract Ollama's actual error message
                ollama_error = None

                # For httpx (has .response attribute)
                if hasattr(e, 'response') and hasattr(e.response, 'text'):
                    try:
                        import json
                        error_data = json.loads(e.response.text)
                        ollama_error = error_data.get('error', None)
                    except:
                        ollama_error = e.response.text[:200] if e.response.text else None

                # For urllib.error.HTTPError (has .read() method)
                elif hasattr(e, 'read'):
                    try:
                        import json
                        error_body = e.read().decode('utf-8')
                        error_data = json.loads(error_body)
                        ollama_error = error_data.get('error', None)
                    except:
                        try:
                            e_body = e.read().decode('utf-8')
                            ollama_error = e_body[:200] if e_body else None
                        except:
                            pass

                # Enhanced diagnostics for common errors
                if "500" in error_msg or "Internal Server Error" in error_msg:
                    # Calculate prompt size for diagnostics
                    prompt_size = len(system_prompt) + len(user_prompt)
                    estimated_tokens = prompt_size // 4  # Rough estimate

                    diagnostic = f"[ERROR: {error_msg}]\n\n"

                    # Show Ollama's actual error if available
                    if ollama_error:
                        diagnostic += f"🔴 Ollama says: {ollama_error}\n\n"

                    diagnostic += "🔍 Possible causes:\n"
                    diagnostic += f"   1. Prompt too large: ~{estimated_tokens} tokens (limit: {self.config.context_window_size})\n"
                    diagnostic += f"   2. Ollama server out of memory\n"
                    diagnostic += f"   3. Model '{self.config.model_name}' not loaded\n\n"
                    diagnostic += "💡 Solutions:\n"
                    diagnostic += "   - Check Colab cell is still running\n"
                    diagnostic += "   - Try a shorter query or smaller file\n"
                    diagnostic += f"   - Verify model name: ollama list\n"

                    if ollama_error and "template" in str(ollama_error).lower():
                        diagnostic += "\n⚠️  Modelfile template issue detected!\n"
                        diagnostic += "   Try recreating model without TEMPLATE section\n"

                    return diagnostic, {
                        "error": error_msg,
                        "prompt_size_chars": prompt_size,
                        "estimated_tokens": estimated_tokens,
                        "context_limit": self.config.context_window_size
                    }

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

        # Parse extractions (this strips the JSON from response_text)
        extractions = ResponseValidator.extract_and_validate(response_text)
        if extractions:
            self.extraction_successes += 1
        else:
            self.extraction_failures += 1

        meta["has_extractions"] = extractions is not None

        # CRITICAL: Strip the JSON extraction block from user-facing response
        # Users should NEVER see the internal belief-extraction JSON

        # DEBUG: Log raw response before stripping
        import sys
        print(f"[DEBUG] Raw LLM response ({len(response_text)} chars):", file=sys.stderr)
        print(f"[DEBUG] {repr(response_text[:500])}", file=sys.stderr)

        clean_response = self._strip_extraction_json(response_text)

        # DEBUG: Log after stripping
        print(f"[DEBUG] After strip ({len(clean_response)} chars): {repr(clean_response[:200])}", file=sys.stderr)

        return clean_response, extractions, meta

    def _strip_extraction_json(self, response_text: str) -> str:
        """
        Remove JSON extraction blocks without destroying the rest of the response.
        Strategy: Find and remove ```json...``` blocks, then clean up loose JSON at edges.
        """
        import re

        cleaned = response_text

        # 0. Pre-clean: Remove any line that's just backticks or starts with ```json
        # This catches malformed outputs like "``` ```json" on one line
        def pre_clean(text):
            lines = text.split('\n')
            result = []
            for line in lines:
                stripped = line.strip()
                # Skip lines that are just backticks (any amount)
                if re.match(r'^`+\s*`*$', stripped):
                    continue
                # Skip lines that start with ```json (will be handled later too)
                if stripped.startswith('```json'):
                    continue
                # Remove inline ``` patterns that aren't code blocks
                # e.g., "``` ```json" becomes ""
                line = re.sub(r'```\s*```', '', line)
                line = re.sub(r'^```\s*$', '', line)
                if line.strip():  # Only add non-empty lines
                    result.append(line)
            return '\n'.join(result)

        cleaned = pre_clean(cleaned)

        # 1. Strip ```json ... ``` code blocks - match opening to closing backticks
        # This handles the most common case where LLM wraps JSON in code fences
        def remove_json_codeblocks(text):
            result = []
            in_json_block = False
            lines = text.split('\n')

            for line in lines:
                stripped = line.strip().lower()

                # Start of json code block
                if stripped.startswith('```json') and not in_json_block:
                    in_json_block = True
                    continue

                # End of any code block while we're in json block
                if in_json_block and stripped == '```':
                    in_json_block = False
                    continue

                # Skip lines inside json block
                if in_json_block:
                    continue

                result.append(line)

            return '\n'.join(result)

        cleaned = remove_json_codeblocks(cleaned)

        # 1b. Remove empty code blocks (just ``` on its own line)
        # and unwrap responses that are inside plain code blocks
        def unwrap_plain_codeblocks(text):
            """Remove orphan ``` markers that aren't part of a language-specific block."""
            lines = text.split('\n')
            result = []
            for line in lines:
                stripped = line.strip()
                # Skip lines that are just ``` (orphan markers)
                if stripped == '```':
                    continue
                result.append(line)
            return '\n'.join(result)

        cleaned = unwrap_plain_codeblocks(cleaned)

        # 2. Strip standalone JSON objects that look like extraction metadata
        # Only remove if line starts with { and contains extraction keywords
        extraction_keywords = [
            'extraction_confidence', 'new_preferences', 'suggestions',
            'learned_patterns', 'belief_updates', 'metadata',
            'user_preferences'  # Common LLM output
        ]

        lines = cleaned.split('\n')
        filtered_lines = []
        skip_until_close = False
        brace_depth = 0

        for line in lines:
            stripped = line.strip()

            # Check if this starts a JSON block with extraction keywords
            if stripped.startswith('{') and not skip_until_close:
                # Check if any extraction keyword is in this line
                has_keyword = any(kw in line.lower() for kw in extraction_keywords)
                if has_keyword:
                    skip_until_close = True
                    brace_depth = line.count('{') - line.count('}')
                    if brace_depth <= 0:
                        skip_until_close = False
                    continue

            if skip_until_close:
                brace_depth += line.count('{') - line.count('}')
                if brace_depth <= 0:
                    skip_until_close = False
                continue

            filtered_lines.append(line)

        cleaned = '\n'.join(filtered_lines)

        # 3. Remove orphan JSON fragments at start/end (but not code blocks)
        # Only remove empty lines and pure JSON punctuation, NOT code fence markers
        json_orphans = ['', '{', '}', '[', ']', ',']
        lines = cleaned.split('\n')
        while lines and lines[0].strip() in json_orphans:
            lines.pop(0)
        while lines and lines[-1].strip() in json_orphans:
            lines.pop()
        cleaned = '\n'.join(lines)

        # 4. Remove trailing boilerplate that LLM sometimes echoes
        boilerplate_patterns = [
            r'###\s*Optional\s*JSON\s*Block.*$',
            r'###\s*JSON\s*Block.*$',
            r'If you made any assumptions about user preferences.*$',
            r'This is not required for this response.*$',
            r'"user_preferences"\s*:\s*\{[^}]*$',  # Incomplete JSON at end
            # Model echoing instructions back
            r'Do not provide unnecessary details.*$',
            r'No need for additional context.*$',
            r'Answer the question about the code above.*$',
            r'directly and concisely\.?\s*$',
        ]
        for pattern in boilerplate_patterns:
            cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE | re.DOTALL)

        # 5. Cleanup extra newlines
        cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
        cleaned = cleaned.strip()

        # 6. Check if response is too short or just backticks
        # Model sometimes returns just ``` or empty response
        if not cleaned or len(cleaned) < 10:
            # Check if it's just backticks or whitespace
            backtick_only = re.match(r'^[\s`]*$', cleaned or '')
            if backtick_only or not cleaned:
                return "I received your question but the model response was incomplete. Please try rephrasing your question."

        # 7. If nothing left, return original (minus obvious JSON blocks)
        if not cleaned:
            # Try a simpler approach - just remove ```json blocks
            simple_cleaned = response_text
            simple_cleaned = re.sub(r'```json\s*\{[^`]*\}\s*```', '', simple_cleaned, flags=re.DOTALL)
            simple_cleaned = simple_cleaned.strip()
            if simple_cleaned:
                return simple_cleaned
            # If still empty, return the original response as-is
            return response_text if response_text.strip() else "I received your question but couldn't generate a response. Please try again."

        return cleaned
    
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
        
        # Add preferences (heavily discounted - LLM guesses)
        for pref in extractions.new_preferences:
            belief = Belief(
                subject="user",
                predicate="might_prefer",  # Note: "might" - not definitive
                object=pref.name.lower().strip(),
                belief_type=BeliefType.PREFERENCE,  # User preferences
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
                belief_type=BeliefType.PATTERN,  # Observed patterns from LLM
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
            context_window_size=16384,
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

