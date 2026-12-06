# NarsLite v0.5 Architecture Schematic

**Version:** 0.5  
**Status:** READY FOR IMPLEMENTATION  
**Last Updated:** 2026-01-03  
**Changes from v0.4:** Added CodeGraph Adapter, LLM Bridge, MERCY Connector, CLI/IDE Plugin

---

## Changelog from v0.4

### ➕ Major Additions (v0.5)
- **CodeGraph Adapter** — Extract beliefs from code (imports, function calls, TODOs, errors)
- **LLM Bridge** — Feed hints into prompts, get completions back, parse responses
- **MERCY Connector** — Update rule confidences based on user feedback
- **CLI/IDE Plugin** — Actual interface to use NarsLite

### 🏗️ Architectural Refinements (v0.5.1)
- **Strict JSON Schemas (The Firewall)** — Pydantic schemas validate all LLM extractions before they can become beliefs
- **Conflict Matrix (The Constitution)** — Rigid truth table defining immutable vs mutable predicates and who wins conflicts
- **Diff-Based Sync (The Stabilizer)** — Virtual DOM algorithm for code beliefs; computes diffs instead of wiping/rebuilding
- **Consolidated Data Types** — Removed `BeliefType.CODE`; code facts are now `FACT` + `BeliefSource.CODE_ANALYSIS`
- **Session-Scope Inhibition** — Replaced global "3 strikes" with per-project/session inhibition that auto-expires

### ✅ Carried Forward (from v0.4)
- Selection formula: Linear-Weighted (tested, confirmed)
- Inverted index matching
- Peek mechanism for multi-part rules
- Novelty check
- Generator pattern
- Knapsack context filling

### ⚠️ Critical Design Principle: Reality > Guesses
**Code analysis observes what IS. Inference guesses what MIGHT BE.**

The source priority hierarchy enforces this:
```
INFERRED (10) < CODE_ANALYSIS (20) < OBSERVED (30) < MERCY (40) < USER_CORRECTION (50)
```

Example: If AST parsing finds `import requests` in `app.py`, that's ground truth.
An inference rule cannot "think" that import out of existence.
Only the user (via correction) or the file changing (re-scan) can invalidate it.

### 📜 The Conflict Matrix (The Constitution)

A rigid truth table defining exactly who wins when sources disagree.

```python
# ═══════════════════════════════════════════════════════════════════════════════
# THE CONFLICT MATRIX - The Constitution of Truth
# ═══════════════════════════════════════════════════════════════════════════════

class ConflictMatrix:
    """
    Defines exactly who wins when sources disagree.
    
    This is the CONSTITUTION of the belief system.
    All conflict resolution MUST go through this matrix.
    """
    
    # Priority values (higher = more authority)
    PRIORITY = {
        BeliefSource.INFERRED: 10,
        BeliefSource.CODE_ANALYSIS: 20,
        BeliefSource.OBSERVED: 30,
        BeliefSource.MERCY: 40,
        BeliefSource.USER_CORRECTION: 50,
    }
    
    # ═══════════════════════════════════════════════════════════════════════════
    # SPECIAL CASE RULES - Exceptions to the priority hierarchy
    # ═══════════════════════════════════════════════════════════════════════════
    
    # These predicates represent OBJECTIVE REALITY that users cannot override
    IMMUTABLE_PREDICATES = {
        "imports",           # File either imports X or it doesn't
        "defines_function",  # Function either exists or it doesn't
        "defines_class",     # Class either exists or it doesn't
        "has_error",         # Syntax error either exists or it doesn't
        "file_exists",       # File either exists or it doesn't
    }
    
    # These predicates represent SUBJECTIVE PREFERENCES that users CAN override
    MUTABLE_PREDICATES = {
        "prefers",           # User can change their mind
        "wants",             # User can change goals
        "avoids",            # User can change dislikes
        "style",             # Coding style is subjective
        "might_prefer",      # Inferred preferences
        "likely_prefers",    # Inferred preferences
    }
    
    @classmethod
    def resolve(cls, existing: 'Belief', incoming: 'Belief') -> 'Belief':
        """
        Resolve conflict between two beliefs with the same key.
        
        Returns the winner.
        """
        # RULE 1: Immutable predicates - CODE_ANALYSIS wins unless file changes
        if existing.predicate in cls.IMMUTABLE_PREDICATES:
            if existing.source == BeliefSource.CODE_ANALYSIS:
                # Reality cannot be overridden by user claims
                # If user says "I don't use Flask" but code imports it,
                # the CODE wins. User should delete the import if they mean it.
                if incoming.source == BeliefSource.USER_CORRECTION:
                    # Log the conflict for user awareness
                    cls._log_reality_conflict(existing, incoming)
                    return existing  # Reality wins
                    
        # RULE 2: Mutable predicates - USER_CORRECTION always wins
        if existing.predicate in cls.MUTABLE_PREDICATES:
            if incoming.source == BeliefSource.USER_CORRECTION:
                return incoming  # User's stated preference wins
        
        # RULE 3: Default - Higher priority wins
        existing_priority = cls.PRIORITY.get(existing.source, 0)
        incoming_priority = cls.PRIORITY.get(incoming.source, 0)
        
        if incoming_priority > existing_priority:
            return incoming
        elif incoming_priority == existing_priority:
            # Same priority: merge confidences, keep newer timestamp
            return cls._merge_beliefs(existing, incoming)
        else:
            return existing
    
    @classmethod
    def _merge_beliefs(cls, existing: 'Belief', incoming: 'Belief') -> 'Belief':
        """Merge two beliefs of equal priority."""
        existing.confidence = 0.7 * incoming.confidence + 0.3 * existing.confidence
        existing.updated_at = time.time()
        existing.use_count += 1
        return existing
    
    @classmethod
    def _log_reality_conflict(cls, reality: 'Belief', user_claim: 'Belief'):
        """Log when user tries to override objective reality."""
        print(f"[CONFLICT] User claimed '{user_claim.object}' but code shows '{reality.object}'")
        print(f"           Reality preserved. User should modify code if they want change.")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # THE TRUTH TABLE - Quick reference
    # ═══════════════════════════════════════════════════════════════════════════
    #
    # Scenario                                          | Winner
    # --------------------------------------------------|------------------
    # INFERRED vs CODE_ANALYSIS                         | CODE_ANALYSIS
    # INFERRED vs OBSERVED                              | OBSERVED
    # INFERRED vs MERCY                                 | MERCY
    # INFERRED vs USER_CORRECTION                       | USER_CORRECTION
    # CODE_ANALYSIS vs OBSERVED                         | OBSERVED (usually)
    # CODE_ANALYSIS vs MERCY                            | MERCY
    # CODE_ANALYSIS vs USER_CORRECTION (mutable pred)   | USER_CORRECTION
    # CODE_ANALYSIS vs USER_CORRECTION (immutable pred) | CODE_ANALYSIS ⚠️
    # OBSERVED vs MERCY                                 | MERCY
    # OBSERVED vs USER_CORRECTION                       | USER_CORRECTION
    # MERCY vs USER_CORRECTION                          | USER_CORRECTION
    #
    # ⚠️ SPECIAL: User cannot claim "I don't import X" when code clearly does.
    #             The code IS the truth. User must change code to change belief.
    # ═══════════════════════════════════════════════════════════════════════════


# ═══════════════════════════════════════════════════════════════════════════════
# EDGE CASE EXAMPLES
# ═══════════════════════════════════════════════════════════════════════════════

"""
EDGE CASE 1: User says "I don't use Flask" but app.py imports it

    Existing: file:app.py imports flask (CODE_ANALYSIS, conf=1.0)
    Incoming: user avoids flask (USER_CORRECTION, conf=0.9)
    
    Resolution:
    - "imports" is IMMUTABLE - code either imports or it doesn't
    - CODE_ANALYSIS wins for the import fact
    - BUT: We ADD a new belief: "user avoids flask" (preference)
    - System can now warn: "You have Flask imported but say you avoid it"

EDGE CASE 2: User says "I prefer sync" but all their code is async

    Existing: user likely_prefers async (INFERRED from code, conf=0.7)
    Incoming: user prefers sync (USER_CORRECTION, conf=0.9)
    
    Resolution:
    - "prefers" is MUTABLE - user knows their own preferences
    - USER_CORRECTION wins
    - The code might be async, but user wants to migrate to sync

EDGE CASE 3: MERCY learns "user likes tabs" but user says "spaces"

    Existing: user prefers tabs (MERCY, conf=0.8)
    Incoming: user prefers spaces (USER_CORRECTION, conf=0.9)
    
    Resolution:
    - "prefers" is MUTABLE
    - USER_CORRECTION wins (priority 50 > 40)
    - MERCY should update its model based on this correction

EDGE CASE 4: LLM suggests "use aiohttp" but user rejects

    Existing: llm suggested aiohttp (INFERRED/llm_extraction, conf=0.6)
    Incoming: user avoids aiohttp (USER_CORRECTION, conf=0.9)
    
    Resolution:
    - Different predicates, so both can coexist
    - System learns: LLM suggested X but user rejected it
    - Feeds back to MERCY for preference learning
"""
```

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Architecture Diagram](#2-architecture-diagram)
3. [Data Structures](#3-data-structures)
4. [Core Components](#4-core-components)
5. [Inference Engine](#5-inference-engine)
6. [Selection & Attention System](#6-selection--attention-system)
7. [CodeGraph Adapter](#7-codegraph-adapter) 🆕 NEW
8. [LLM Bridge](#8-llm-bridge) 🆕 NEW
9. [MERCY Connector](#9-mercy-connector) 🆕 EXPANDED
10. [CLI/IDE Plugin](#10-cliide-plugin) 🆕 NEW
11. [Configuration](#11-configuration)
12. [Default Rules](#12-default-rules)
13. [Implementation Checklist](#13-implementation-checklist)
14. [Open Questions](#14-open-questions)

---

## 1. System Overview

### What NarsLite Does

NarsLite is a **lightweight symbolic reasoning system** for the offline coding buddy:

1. **Belief Maintenance** — Track facts, goals, and preferences about user/project
2. **Simple Inference** — Forward-chaining rules with negation support
3. **Attention Control** — Focus on relevant beliefs, ignore stale ones
4. **Action Suggestions** — Infer what actions might help the user
5. **🆕 Code Understanding** — Extract beliefs directly from code structure
6. **🆕 LLM Integration** — Enrich prompts with beliefs, learn from completions
7. **🆕 Feedback Loop** — Adjust confidences based on user acceptance/rejection

### What NarsLite Does NOT Do

- ❌ Full NARS inference (no higher-order logic)
- ❌ Code generation (that's LoRA's job)
- ❌ Preference learning (that's MERCY's job)
- ❌ Execute actions (only suggests them)
- ❌ Temporal sequence learning (CodeGraph handles structural patterns)
- ❌ Graph traversal in hot loop (LFS only at query time)

### System Context (Updated)

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                              Coding Buddy System                                  │
│                                                                                   │
│  ┌──────────────────────────────────────────────────────────────────────────────┐│
│  │                              User Interface                                   ││
│  │  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐                       ││
│  │  │   CLI       │    │  VS Code    │    │   Neovim    │                       ││
│  │  │   (main)    │    │  Extension  │    │   Plugin    │                       ││
│  │  └──────┬──────┘    └──────┬──────┘    └──────┬──────┘                       ││
│  │         └──────────────────┼──────────────────┘                              ││
│  │                            ▼                                                  ││
│  │                   ┌─────────────────┐                                        ││
│  │                   │  CLI/IDE Plugin │ ◄─────── 🆕 Section 10                 ││
│  │                   │  (orchestrator) │                                        ││
│  │                   └────────┬────────┘                                        ││
│  └────────────────────────────┼──────────────────────────────────────────────────┘│
│                               │                                                   │
│  ┌────────────────────────────┼──────────────────────────────────────────────────┐│
│  │                            ▼                 NarsLite Core                     ││
│  │  ┌─────────────────────────────────────────────────────────────────────────┐  ││
│  │  │                          NarsLite v0.5                                   │  ││
│  │  │                                                                          │  ││
│  │  │  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐               │  ││
│  │  │  │   Belief     │───►│  Inference   │───►│   Query      │               │  ││
│  │  │  │   Store      │    │   Engine     │    │   Builder    │               │  ││
│  │  │  └──────────────┘    └──────────────┘    └──────────────┘               │  ││
│  │  │         ▲                                        │                       │  ││
│  │  │         │                                        ▼                       │  ││
│  │  │  ┌──────────────┐                       ┌──────────────┐                │  ││
│  │  │  │  CodeGraph   │                       │  LLM Bridge  │◄── 🆕 Sec 8    │  ││
│  │  │  │  Adapter     │◄── 🆕 Section 7       │              │                │  ││
│  │  │  └──────────────┘                       └──────────────┘                │  ││
│  │  └─────────────────────────────────────────────────────────────────────────┘  ││
│  └───────────────────────────────────────────────────────────────────────────────┘│
│                               │                                                   │
│                               ▼                                                   │
│  ┌───────────────────────────────────────────────────────────────────────────────┐│
│  │                          External Systems                                      ││
│  │                                                                                ││
│  │  ┌─────────────┐    ┌─────────────┐    ┌─────────────────────────┐           ││
│  │  │   MERCY     │◄──►│  CodeGraph  │◄──►│  LoRA Code Generator    │           ││
│  │  │  Connector  │    │  (codebase) │    │  (7B quantized model)   │           ││
│  │  │  🆕 Sec 9   │    │             │    │                         │           ││
│  │  └─────────────┘    └─────────────┘    └─────────────────────────┘           ││
│  └───────────────────────────────────────────────────────────────────────────────┘│
└──────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                              NarsLite v0.5                                        │
│                                                                                   │
│  ═══════════════════════════ INPUT LAYER ═══════════════════════════════════════ │
│                                                                                   │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐   │
│  │   User       │    │  CodeGraph   │    │    MERCY     │    │   File       │   │
│  │   Commands   │    │   Adapter    │    │   Connector  │    │   Watcher    │   │
│  │              │    │   🆕 NEW     │    │   🆕 EXPAND  │    │              │   │
│  └──────┬───────┘    └──────┬───────┘    └──────┬───────┘    └──────┬───────┘   │
│         │                   │                   │                   │            │
│         │    ┌──────────────┴───────────────────┴───────────────────┘            │
│         │    │                                                                    │
│         ▼    ▼                                                                    │
│  ═══════════════════════════ CORE LAYER ════════════════════════════════════════ │
│                                                                                   │
│  ┌───────────────────────────────────────────────────────────────────────────┐   │
│  │                         Belief Store                                       │   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐       │   │
│  │  │   Facts     │  │   Goals     │  │ Preferences │  │  Inferred   │       │   │
│  │  │  (code)     │  │  (user)     │  │  (MERCY)    │  │  (rules)    │       │   │
│  │  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘       │   │
│  └───────────────────────────────────────────────────────────────────────────┘   │
│                                    │                                              │
│                                    ▼                                              │
│  ┌───────────────────────────────────────────────────────────────────────────┐   │
│  │                       Inference Engine                                     │   │
│  │  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────────────┐    │   │
│  │  │  Rule Matcher   │  │  Novelty Check  │  │  Action Hint Generator  │    │   │
│  │  │  (generator)    │  │  (dedup)        │  │                         │    │   │
│  │  └─────────────────┘  └─────────────────┘  └─────────────────────────┘    │   │
│  └───────────────────────────────────────────────────────────────────────────┘   │
│                                    │                                              │
│  ═══════════════════════════ OUTPUT LAYER ══════════════════════════════════════ │
│                                    ▼                                              │
│  ┌───────────────────────────────────────────────────────────────────────────┐   │
│  │                         LLM Bridge  🆕 NEW                                 │   │
│  │  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────────────┐    │   │
│  │  │  Prompt Builder │  │  Completion     │  │  Response Parser        │    │   │
│  │  │  (skeleton→ctx) │  │  Requester      │  │  (extract new beliefs)  │    │   │
│  │  └─────────────────┘  └─────────────────┘  └─────────────────────────┘    │   │
│  └───────────────────────────────────────────────────────────────────────────┘   │
│                                    │                                              │
│  ═══════════════════════════ INTERFACE LAYER ═══════════════════════════════════ │
│                                    ▼                                              │
│  ┌───────────────────────────────────────────────────────────────────────────┐   │
│  │                       CLI/IDE Plugin  🆕 NEW                               │   │
│  │  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────────────┐    │   │
│  │  │  CLI (main)     │  │  VS Code Ext    │  │  Neovim Plugin          │    │   │
│  │  │  narslite ...   │  │  (JSON-RPC)     │  │  (Lua bindings)         │    │   │
│  │  └─────────────────┘  └─────────────────┘  └─────────────────────────┘    │   │
│  └───────────────────────────────────────────────────────────────────────────┘   │
│                                                                                   │
│  Legend:                                                                          │
│  ───► Data flow        [box] Component        🆕 New in v0.5                     │
└──────────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Data Structures

### 3.1 Belief (Core Unit)

```python
from dataclasses import dataclass, field
from typing import Optional, Tuple, List, Dict
from enum import Enum
import time

class BeliefType(Enum):
    """
    Distinguish between different kinds of beliefs.
    
    FACT: "project has flask", "file imports requests" — binary truth about current state
          (includes code-derived facts via BeliefSource.CODE_ANALYSIS)
    GOAL: "user wants tests" — desired state, drives action selection
    PREFERENCE: "user prefers async" — soft preference, influences suggestions
    INFERRED: "user might want aiohttp" — derived by rules, lower priority
    
    NOTE: Code-derived beliefs are FACT + BeliefSource.CODE_ANALYSIS
          We removed BeliefType.CODE to simplify query logic.
    """
    FACT = "fact"           # Includes code-derived facts
    GOAL = "goal"
    PREFERENCE = "preference"
    INFERRED = "inferred"
    # ❌ REMOVED: CODE - now handled by FACT + CODE_ANALYSIS source


class GoalStatus(Enum):
    """Status tracking for goal-type beliefs."""
    ACTIVE = "active"       # User still wants this
    ACHIEVED = "achieved"   # Goal was satisfied
    ABANDONED = "abandoned" # User gave up / changed mind


class BeliefSource(Enum):
    """
    Source hierarchy for conflict resolution.
    Higher value = higher authority.
    
    CRITICAL: Reality (measurements) must beat guesses (inference).
    Code analysis observes what IS. Inference guesses what MIGHT BE.
    """
    INFERRED = 10           # A guess from inference rules
    CODE_ANALYSIS = 20      # 🆕 A measurement of reality (AST parsing)
    OBSERVED = 30           # Explicit user input in conversation
    MERCY = 40              # Learned preferences (long-term memory)
    USER_CORRECTION = 50    # "God mode" override - user is always right


@dataclass
class Belief:
    """
    A single belief/statement in the system.
    """
    # === CONTENT ===
    subject: str          # "user", "project", "flask_module", "file:app.py"
    predicate: str        # "prefers", "needs", "has", "wants", "imports", "calls"
    object: str           # "async", "python3.8", "flask", "error:NameError"
    
    # === TYPE ===
    belief_type: BeliefType = BeliefType.FACT
    goal_status: Optional[GoalStatus] = None
    
    # === TRUTH VALUE ===
    confidence: float = 1.0
    
    # === SOURCE ===
    source: BeliefSource = BeliefSource.OBSERVED
    
    # === TEMPORAL ===
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    
    # === BUDGET (for attention) ===
    use_count: int = 0
    last_used: float = 0
    
    # === DECAY ===
    decay_rate: float = 1.0
    
    # === 🆕 CODE PROVENANCE ===
    file_path: Optional[str] = None     # Source file for CODE beliefs
    line_number: Optional[int] = None   # Line number in source
    
    def key(self) -> str:
        """Unique identifier for this belief."""
        return f"{self.subject}:{self.predicate}:{self.object}"
    
    def as_tuple(self) -> Tuple[str, str, str]:
        return (self.subject, self.predicate, self.object)
    
    def is_goal(self) -> bool:
        return self.belief_type == BeliefType.GOAL
    
    def is_active_goal(self) -> bool:
        return self.is_goal() and self.goal_status == GoalStatus.ACTIVE
    
    def is_from_code(self) -> bool:
        """Check if this belief came from code analysis."""
        return self.source == BeliefSource.CODE_ANALYSIS
    
    def __hash__(self):
        return hash(self.key())
    
    def __eq__(self, other):
        if not isinstance(other, Belief):
            return False
        return self.key() == other.key()
```

### 3.2 CodeExtraction (🆕 NEW)

```python
@dataclass
class CodeExtraction:
    """
    Represents extracted information from a code file.
    Used by CodeGraph Adapter to create beliefs.
    """
    file_path: str
    
    # === IMPORTS ===
    imports: List[str] = field(default_factory=list)           # ["flask", "requests"]
    from_imports: Dict[str, List[str]] = field(default_factory=dict)  # {"flask": ["Flask", "request"]}
    
    # === FUNCTION CALLS ===
    function_calls: List[Tuple[str, int]] = field(default_factory=list)  # [("print", 42), ...]
    method_calls: List[Tuple[str, str, int]] = field(default_factory=list)  # [(obj, method, line)]
    
    # === TODOS/FIXMES ===
    todos: List[Tuple[str, int]] = field(default_factory=list)  # [(text, line), ...]
    fixmes: List[Tuple[str, int]] = field(default_factory=list)
    
    # === ERRORS/ISSUES ===
    syntax_errors: List[Tuple[str, int]] = field(default_factory=list)
    undefined_names: List[Tuple[str, int]] = field(default_factory=list)
    unused_imports: List[str] = field(default_factory=list)
    
    # === STRUCTURE ===
    classes: List[str] = field(default_factory=list)
    functions: List[str] = field(default_factory=list)
    
    # === METADATA ===
    last_modified: float = 0
    line_count: int = 0


@dataclass
class LLMHint:
    """
    🆕 A hint to include in an LLM prompt.
    Constructed from beliefs by the LLM Bridge.
    """
    category: str           # "preference", "context", "warning", "suggestion"
    text: str               # "User prefers: async/await style"
    priority: float = 0.5   # 0-1, for ordering
    source_beliefs: List[str] = field(default_factory=list)  # Keys of beliefs used


@dataclass
class FeedbackEvent:
    """
    🆕 User feedback on a suggestion or completion.
    Used by MERCY Connector to adjust confidences.
    """
    event_type: str         # "accept", "reject", "edit", "ignore"
    suggestion_id: str      # What was suggested
    context: Dict = field(default_factory=dict)  # Additional context
    timestamp: float = field(default_factory=time.time)
    
    # For "edit" events
    original: Optional[str] = None
    edited: Optional[str] = None
```

### 3.3 Antecedent and Rule

```python
@dataclass
class Antecedent:
    """
    Single antecedent (premise) in a rule.
    """
    subject: str
    predicate: str
    object: str
    negated: bool = False
    belief_type: Optional[BeliefType] = None
    
    def as_pattern(self) -> Tuple[str, str, str]:
        return (self.subject, self.predicate, self.object)
    
    def has_variables(self) -> bool:
        return any(s.startswith("?") for s in self.as_pattern())


@dataclass
class ActionHint:
    """
    Suggested action from inference.
    """
    action_type: str
    description: str
    command: Optional[str] = None
    confidence: float = 0.5
    requires_confirmation: bool = True
    source_rule: str = ""


@dataclass
class Rule:
    """
    A forward-chaining inference rule.
    
    🆕 v0.5: 3 strikes rule - disabled after 3 consecutive rejections
    """
    name: str
    antecedents: List[Antecedent]
    consequent: Optional[Tuple[str, str, str]] = None
    action_hint: Optional[ActionHint] = None
    confidence_modifier: float = 0.9
    consequent_type: BeliefType = BeliefType.INFERRED
    
    # 🆕 MERCY feedback tracking
    times_accepted: int = 0
    times_rejected: int = 0
    disabled: bool = False  # 🆕 3 strikes = disabled
    
    @property
    def feedback_adjusted_confidence(self) -> float:
        """
        Adjust confidence based on user feedback history.
        
        Uses Beta distribution mean: (accepted + 1) / (accepted + rejected + 2)
        """
        total = self.times_accepted + self.times_rejected
        if total == 0:
            return self.confidence_modifier
        
        beta_mean = (self.times_accepted + 1) / (total + 2)
        # Blend with base confidence
        return 0.5 * self.confidence_modifier + 0.5 * beta_mean
    
    def __post_init__(self):
        if self.consequent is None and self.action_hint is None:
            raise ValueError(f"Rule {self.name} must have consequent or action_hint")
        if self.consequent is not None and self.action_hint is not None:
            raise ValueError(f"Rule {self.name} cannot have both")
        for ant in self.antecedents:
            if ant.negated and ant.has_variables():
                raise ValueError(f"Rule {self.name}: Negated antecedent cannot have variables")
```

---

## 4. Core Components

### 4.1 Belief Store

```python
from collections import defaultdict

class BeliefStore:
    """
    Storage and retrieval for beliefs.
    
    🆕 v0.5: Added by_file index for code beliefs
    """
    
    MAX_BELIEFS = 1000
    
    SOURCE_PRIORITY = {
        BeliefSource.INFERRED: 10,        # Guesses - lowest
        BeliefSource.CODE_ANALYSIS: 20,   # 🆕 Reality - beats guesses
        BeliefSource.OBSERVED: 30,        # User input
        BeliefSource.MERCY: 40,           # Long-term memory
        BeliefSource.USER_CORRECTION: 50  # God mode
    }
    
    def __init__(self):
        self.beliefs: Dict[str, Belief] = {}
        self.by_subject: Dict[str, Set[str]] = defaultdict(set)
        self.by_predicate: Dict[str, Set[str]] = defaultdict(set)
        self.by_object: Dict[str, Set[str]] = defaultdict(set)
        self.by_type: Dict[BeliefType, Set[str]] = defaultdict(set)
        self.by_file: Dict[str, Set[str]] = defaultdict(set)  # 🆕 NEW
    
    def add(self, belief: Belief) -> Belief:
        """Add or update a belief with source-authority model."""
        key = belief.key()
        now = time.time()
        belief.updated_at = now
        
        if key in self.beliefs:
            existing = self.beliefs[key]
            incoming_priority = self.SOURCE_PRIORITY.get(belief.source, 0)
            existing_priority = self.SOURCE_PRIORITY.get(existing.source, 0)
            
            if belief.belief_type == BeliefType.FACT or belief.belief_type == BeliefType.CODE:
                # FACTS/CODE: Source authority model
                if incoming_priority >= existing_priority:
                    self._remove_from_indices(existing)
                    belief.created_at = existing.created_at
                    belief.use_count = existing.use_count
                    self.beliefs[key] = belief
                    self._add_to_indices(belief)
                    return belief
                else:
                    return existing
            else:
                # PREFERENCES/INFERRED: Confidence merging
                if incoming_priority < existing_priority and belief.confidence < 0.95:
                    return existing
                merged_conf = 0.7 * belief.confidence + 0.3 * existing.confidence
                existing.confidence = min(1.0, merged_conf)
                existing.updated_at = now
                existing.use_count += 1
                if incoming_priority > existing_priority:
                    existing.source = belief.source
                return existing
        else:
            belief.created_at = now
            self.beliefs[key] = belief
            self._add_to_indices(belief)
            if len(self.beliefs) > self.MAX_BELIEFS:
                self._evict_lowest_priority()
            return belief
    
    def invalidate_file(self, file_path: str):
        """🆕 Remove all beliefs from a specific file."""
        keys_to_remove = list(self.by_file.get(file_path, set()))
        for key in keys_to_remove:
            self.remove(key)
    
    def get_code_beliefs(self, file_path: str = None) -> List[Belief]:
        """
        Get all beliefs from code analysis, optionally filtered by file.
        
        NOTE: Code beliefs are FACT type with CODE_ANALYSIS source.
        """
        if file_path:
            keys = self.by_file.get(file_path, set())
            return [self.beliefs[k] for k in keys if k in self.beliefs]
        else:
            # Filter by source, not type
            return [b for b in self.beliefs.values() 
                    if b.source == BeliefSource.CODE_ANALYSIS]
    
    def query(self, subject: str = None, predicate: str = None,
              object: str = None, belief_type: BeliefType = None) -> List[Belief]:
        """Query beliefs by pattern matching using inverted indices."""
        candidates = set(self.beliefs.keys())
        if subject:
            candidates &= self.by_subject.get(subject, set())
        if predicate:
            candidates &= self.by_predicate.get(predicate, set())
        if object:
            candidates &= self.by_object.get(object, set())
        if belief_type:
            candidates &= self.by_type.get(belief_type, set())
        return [self.beliefs[k] for k in candidates]
    
    def get(self, key: str) -> Optional[Belief]:
        return self.beliefs.get(key)
    
    def get_all(self) -> List[Belief]:
        return list(self.beliefs.values())
    
    def get_active_goals(self) -> List[Belief]:
        return [b for b in self.beliefs.values() if b.is_active_goal()]
    
    def remove(self, key: str):
        if key not in self.beliefs:
            return
        belief = self.beliefs[key]
        self._remove_from_indices(belief)
        del self.beliefs[key]
    
    def _add_to_indices(self, belief: Belief):
        key = belief.key()
        self.by_subject[belief.subject].add(key)
        self.by_predicate[belief.predicate].add(key)
        self.by_object[belief.object].add(key)
        self.by_type[belief.belief_type].add(key)
        if belief.file_path:
            self.by_file[belief.file_path].add(key)
    
    def _remove_from_indices(self, belief: Belief):
        key = belief.key()
        self.by_subject[belief.subject].discard(key)
        self.by_predicate[belief.predicate].discard(key)
        self.by_object[belief.object].discard(key)
        self.by_type[belief.belief_type].discard(key)
        if belief.file_path:
            self.by_file[belief.file_path].discard(key)
    
    def _evict_lowest_priority(self):
        """Evict belief with lowest priority score."""
        evictable = [
            b for b in self.beliefs.values()
            if not b.is_active_goal() and b.source != BeliefSource.USER_CORRECTION
        ]
        if not evictable:
            return
        
        def eviction_score(b: Belief) -> float:
            source_score = self.SOURCE_PRIORITY.get(b.source, 0) / 40
            age = time.time() - b.updated_at
            recency = np.exp(-age * np.log(2) / 3600)
            return source_score * 0.3 + b.confidence * 0.3 + recency * 0.4
        
        worst = min(evictable, key=eviction_score)
        self.remove(worst.key())
```

---

## 5. Inference Engine

*(Same as v0.4 - forward-chaining with generator pattern, peek mechanism, and novelty check)*

The inference engine remains unchanged from v0.4. Key features:
- Generator-based rule matching for lazy evaluation
- Peek mechanism for multi-part rule completion
- Novelty check to avoid redundant derivations
- Action hint generation
- Uses `rule.feedback_adjusted_confidence` (🆕) instead of raw `confidence_modifier`

---

## 6. Selection & Attention System

```python
class AttentionSelector:
    """
    Attention mechanism for selecting relevant beliefs and code nodes.
    
    🆕 v0.5: Added CODE type multiplier
    """
    
    BELIEF_WEIGHTS = {
        "confidence": 0.30,
        "recency": 0.30,
        "relevance": 0.20,
        "usage": 0.10,
        "type_boost": 0.10
    }
    
    # 🆕 Updated type multipliers (CODE removed - now FACT + CODE_ANALYSIS)
    TYPE_MULTIPLIERS = {
        BeliefType.GOAL: 1.5,
        BeliefType.PREFERENCE: 1.2,
        BeliefType.FACT: 1.0,       # Includes code-derived facts
        BeliefType.INFERRED: 0.8
    }
    
    # Source multipliers for facts (code-derived facts slightly lower)
    SOURCE_MULTIPLIERS = {
        BeliefSource.USER_CORRECTION: 1.1,
        BeliefSource.MERCY: 1.0,
        BeliefSource.OBSERVED: 1.0,
        BeliefSource.CODE_ANALYSIS: 0.9,  # Slightly lower for code facts
        BeliefSource.INFERRED: 0.8,
    }
    
    def select_beliefs(self, beliefs: List[Belief], k: int,
                       query_terms: List[str] = None) -> List[Belief]:
        """Select top-k beliefs for inference or hints."""
        if not beliefs:
            return []
        
        scored = []
        for belief in beliefs:
            confidence = belief.confidence
            recency = self._compute_recency(belief)
            relevance = self._belief_relevance(belief, query_terms)
            usage = min(1.0, belief.use_count / 20)
            type_mult = self.TYPE_MULTIPLIERS.get(belief.belief_type, 1.0)
            
            base_score = (
                self.BELIEF_WEIGHTS["confidence"] * confidence +
                self.BELIEF_WEIGHTS["recency"] * recency +
                self.BELIEF_WEIGHTS["relevance"] * relevance +
                self.BELIEF_WEIGHTS["usage"] * usage
            )
            final_score = base_score * type_mult
            scored.append((belief, final_score))
        
        scored.sort(key=lambda x: x[1], reverse=True)
        return [b for b, _ in scored[:k]]
```

---

## 7. CodeGraph Adapter

### 🆕 NEW in v0.5

Extracts beliefs directly from source code.

### 7.1 Diff-Based Sync Logic (The Stabilizer)

**Critical:** Instead of wiping all beliefs on every file save (memory churn), we calculate the diff to maintain belief continuity and preserve timestamps.

```python
from dataclasses import dataclass
from typing import Set, Dict, List, Tuple
from enum import Enum

class DiffAction(Enum):
    ADD = "add"
    REMOVE = "remove"
    UPDATE_TIMESTAMP = "update_timestamp"
    NO_CHANGE = "no_change"


@dataclass
class BeliefDiff:
    """
    A single diff operation for the belief store.
    
    Like a Virtual DOM diff - we compute what changed instead of
    blowing away everything and rebuilding.
    """
    action: DiffAction
    belief_key: str
    old_belief: Optional['Belief'] = None
    new_belief: Optional['Belief'] = None
    reason: str = ""


class CodeBeliefSynchronizer:
    """
    The "Virtual DOM" for code beliefs.
    
    Computes minimal diffs between old and new code state to:
    1. Preserve belief timestamps (for recency scoring)
    2. Avoid unnecessary eviction churn
    3. Maintain stable belief IDs for feedback tracking
    4. Enable efficient incremental updates
    """
    
    def __init__(self, belief_store: BeliefStore):
        self.belief_store = belief_store
        # Cache of last known state per file
        self._file_snapshots: Dict[str, Set[str]] = {}  # file_path -> set of belief keys
    
    def compute_diff(self, file_path: str, 
                     new_beliefs: List[Belief]) -> List[BeliefDiff]:
        """
        Compute the minimal diff between current beliefs and new extraction.
        
        Returns list of operations: ADD, REMOVE, UPDATE_TIMESTAMP
        """
        diffs = []
        
        # Get current beliefs for this file
        old_keys = self._file_snapshots.get(file_path, set())
        new_keys = {b.key() for b in new_beliefs}
        new_beliefs_by_key = {b.key(): b for b in new_beliefs}
        
        # === ADDITIONS: In new but not in old ===
        for key in new_keys - old_keys:
            diffs.append(BeliefDiff(
                action=DiffAction.ADD,
                belief_key=key,
                new_belief=new_beliefs_by_key[key],
                reason="New in code"
            ))
        
        # === REMOVALS: In old but not in new ===
        for key in old_keys - new_keys:
            old_belief = self.belief_store.get(key)
            if old_belief:
                diffs.append(BeliefDiff(
                    action=DiffAction.REMOVE,
                    belief_key=key,
                    old_belief=old_belief,
                    reason="Removed from code"
                ))
        
        # === UPDATES: In both - just update timestamp ===
        for key in old_keys & new_keys:
            old_belief = self.belief_store.get(key)
            new_belief = new_beliefs_by_key[key]
            
            if old_belief:
                # Check if content actually changed (rare for same key)
                if self._content_changed(old_belief, new_belief):
                    diffs.append(BeliefDiff(
                        action=DiffAction.ADD,  # Replace with new
                        belief_key=key,
                        old_belief=old_belief,
                        new_belief=new_belief,
                        reason="Content changed"
                    ))
                else:
                    # Same content - just touch timestamp
                    diffs.append(BeliefDiff(
                        action=DiffAction.UPDATE_TIMESTAMP,
                        belief_key=key,
                        old_belief=old_belief,
                        reason="Still present in code"
                    ))
        
        return diffs
    
    def _content_changed(self, old: Belief, new: Belief) -> bool:
        """Check if belief content changed (not just metadata)."""
        return (old.subject != new.subject or
                old.predicate != new.predicate or
                old.object != new.object or
                old.confidence != new.confidence)
    
    def apply_diff(self, file_path: str, diffs: List[BeliefDiff]) -> Dict[str, int]:
        """
        Apply computed diffs to the belief store.
        
        Returns stats: {added: N, removed: N, updated: N, unchanged: N}
        """
        stats = {"added": 0, "removed": 0, "updated": 0, "unchanged": 0}
        new_keys = set()
        
        for diff in diffs:
            if diff.action == DiffAction.ADD:
                self.belief_store.add(diff.new_belief)
                new_keys.add(diff.belief_key)
                stats["added"] += 1
                
            elif diff.action == DiffAction.REMOVE:
                self.belief_store.remove(diff.belief_key)
                stats["removed"] += 1
                
            elif diff.action == DiffAction.UPDATE_TIMESTAMP:
                # Just touch the timestamp - don't recreate
                if diff.old_belief:
                    diff.old_belief.updated_at = time.time()
                    new_keys.add(diff.belief_key)
                stats["updated"] += 1
                
            elif diff.action == DiffAction.NO_CHANGE:
                new_keys.add(diff.belief_key)
                stats["unchanged"] += 1
        
        # Update snapshot cache
        self._file_snapshots[file_path] = new_keys
        
        return stats
    
    def sync_file(self, file_path: str, new_beliefs: List[Belief]) -> Dict[str, int]:
        """
        Full sync pipeline: compute diff then apply.
        
        This is the main entry point for file updates.
        """
        diffs = self.compute_diff(file_path, new_beliefs)
        return self.apply_diff(file_path, diffs)
    
    def get_sync_stats(self) -> Dict:
        """Get synchronization statistics."""
        return {
            "tracked_files": len(self._file_snapshots),
            "total_beliefs": sum(len(keys) for keys in self._file_snapshots.values())
        }


# ═══════════════════════════════════════════════════════════════════════════════
# EXAMPLE: Diff in action
# ═══════════════════════════════════════════════════════════════════════════════

"""
File: app.py (before edit)
    import flask
    import requests
    # TODO: add logging

Beliefs:
    file:app.py imports flask (created: 10:00, updated: 10:00)
    file:app.py imports requests (created: 10:00, updated: 10:00)  
    file:app.py has_todo "add logging" (created: 10:00, updated: 10:00)

---

File: app.py (after edit at 10:05)
    import flask
    import aiohttp        # Changed!
    # TODO: add logging
    # TODO: add tests     # Added!

---

Diff computed:
    NO_CHANGE: file:app.py imports flask (just update timestamp to 10:05)
    REMOVE:    file:app.py imports requests (no longer in code)
    ADD:       file:app.py imports aiohttp (new import)
    NO_CHANGE: file:app.py has_todo "add logging" (just update timestamp)
    ADD:       file:app.py has_todo "add tests" (new TODO)

Result:
    - flask belief preserved with ORIGINAL created_at (10:00) for history
    - requests belief removed cleanly
    - aiohttp belief added fresh
    - Original TODO preserved, new TODO added
    - No unnecessary churn on unchanged beliefs
"""
```

### 7.2 CodeGraph Adapter Implementation

```python
import ast
import re
from pathlib import Path

class CodeGraphAdapter:
    """
    Extracts beliefs from source code.
    
    Watches file changes and updates beliefs accordingly.
    Uses AST parsing for Python, regex fallbacks for others.
    """
    
    TODO_PATTERN = re.compile(r'#\s*(TODO|FIXME|XXX|HACK|BUG)[\s:]*(.+)$', re.IGNORECASE)
    
    FRAMEWORK_INDICATORS = {
        'flask': ['Flask', 'Blueprint', 'request', 'render_template'],
        'django': ['django', 'models.Model', 'HttpResponse'],
        'fastapi': ['FastAPI', 'APIRouter', 'Depends'],
        'pytest': ['pytest', 'fixture', 'mark.parametrize'],
        'asyncio': ['async def', 'await', 'asyncio.run'],
    }
    
    def __init__(self, belief_store: BeliefStore, project_root: Path):
        self.belief_store = belief_store
        self.project_root = project_root
        self._processed_files: Dict[str, float] = {}
    
    def scan_file(self, file_path: Path) -> CodeExtraction:
        """Extract information from a single file."""
        extraction = CodeExtraction(file_path=str(file_path))
        
        try:
            content = file_path.read_text(encoding='utf-8')
            extraction.line_count = content.count('\n') + 1
            extraction.last_modified = file_path.stat().st_mtime
        except Exception as e:
            extraction.syntax_errors.append((str(e), 0))
            return extraction
        
        if file_path.suffix == '.py':
            self._parse_python(content, extraction)
        
        self._extract_todos(content, extraction)
        return extraction
    
    def _parse_python(self, content: str, extraction: CodeExtraction):
        """Parse Python file using AST."""
        try:
            tree = ast.parse(content)
        except SyntaxError as e:
            extraction.syntax_errors.append((str(e.msg), e.lineno or 0))
            return
        
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    extraction.imports.append(alias.name.split('.')[0])
            
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    module = node.module.split('.')[0]
                    extraction.imports.append(module)
                    names = [alias.name for alias in node.names]
                    extraction.from_imports[module] = names
            
            elif isinstance(node, ast.FunctionDef):
                extraction.functions.append(node.name)
            
            elif isinstance(node, ast.AsyncFunctionDef):
                extraction.functions.append(f"async:{node.name}")
            
            elif isinstance(node, ast.ClassDef):
                extraction.classes.append(node.name)
    
    def _extract_todos(self, content: str, extraction: CodeExtraction):
        """Extract TODO/FIXME comments."""
        for i, line in enumerate(content.splitlines(), 1):
            match = self.TODO_PATTERN.search(line)
            if match:
                tag, text = match.groups()
                text = text.strip()[:100]
                if tag.upper() == 'FIXME':
                    extraction.fixmes.append((text, i))
                else:
                    extraction.todos.append((text, i))
    
    def extraction_to_beliefs(self, extraction: CodeExtraction) -> List[Belief]:
        """
        Convert CodeExtraction to list of Beliefs.
        
        NOTE: All code-derived beliefs are FACT type with CODE_ANALYSIS source.
        This simplifies query logic - type indicates semantics, source indicates origin.
        """
        beliefs = []
        file_subject = f"file:{Path(extraction.file_path).name}"
        
        # Import beliefs (FACT from code)
        for imp in extraction.imports:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="imports",
                object=imp,
                belief_type=BeliefType.FACT,  # Not CODE - FACT with CODE_ANALYSIS source
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path
            ))
        
        # Framework detection (FACT from code)
        for framework, indicators in self.FRAMEWORK_INDICATORS.items():
            if framework in extraction.imports:
                beliefs.append(Belief(
                    subject="project",
                    predicate="uses",
                    object=framework,
                    belief_type=BeliefType.FACT,
                    source=BeliefSource.CODE_ANALYSIS,
                    confidence=0.9,
                    file_path=extraction.file_path
                ))
        
        # TODO beliefs (FACT from code)
        for text, line in extraction.todos:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="has_todo",
                object=text[:50],
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                file_path=extraction.file_path,
                line_number=line
            ))
        
        # Error beliefs (FACT from code)
        for error_msg, line in extraction.syntax_errors:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="has_error",
                object=f"SyntaxError:{error_msg[:30]}",
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                file_path=extraction.file_path,
                line_number=line
            ))
        
        return beliefs
    
    def process_file(self, file_path: Path) -> int:
        """Full pipeline: extract → convert → store beliefs."""
        self.belief_store.invalidate_file(str(file_path))
        extraction = self.scan_file(file_path)
        beliefs = self.extraction_to_beliefs(extraction)
        for belief in beliefs:
            self.belief_store.add(belief)
        self._processed_files[str(file_path)] = extraction.last_modified
        return len(beliefs)
    
    def scan_project(self, patterns: List[str] = None) -> int:
        """Scan entire project for code beliefs."""
        patterns = patterns or ['**/*.py']
        total = 0
        for pattern in patterns:
            for file_path in self.project_root.glob(pattern):
                if self._should_skip(file_path):
                    continue
                total += self.process_file(file_path)
        return total
    
    def _should_skip(self, path: Path) -> bool:
        skip_dirs = {'.git', '__pycache__', 'node_modules', '.venv', 'venv', '.tox'}
        return any(part in skip_dirs for part in path.parts)
```

---

## 8. LLM Bridge

### 🆕 NEW in v0.5

Handles bidirectional communication between NarsLite and the LoRA code generator.

### 8.1 Strict JSON Schemas (The Firewall)

**Critical:** The LLM cannot "chat" beliefs into existence. All belief extraction must go through validated JSON schemas to prevent hallucinated data from poisoning the BeliefStore.

```python
from pydantic import BaseModel, Field, validator
from typing import List, Optional, Literal

# ═══════════════════════════════════════════════════════════════════════════════
# STRICT SCHEMAS - The LLM must output these exact structures
# ═══════════════════════════════════════════════════════════════════════════════

class ExtractedPreference(BaseModel):
    """A preference extracted from LLM response."""
    name: str = Field(..., min_length=1, max_length=50)
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence: str = Field(..., max_length=200)  # Why we think this
    
    @validator('name')
    def name_must_be_valid(cls, v):
        # No injection attacks
        if any(c in v for c in [':', ';', '{', '}', '<', '>']):
            raise ValueError('Invalid characters in preference name')
        return v.lower().strip()


class ExtractedWarning(BaseModel):
    """A warning/caveat extracted from LLM response."""
    category: Literal["deprecation", "security", "performance", "compatibility"]
    description: str = Field(..., max_length=200)
    severity: Literal["low", "medium", "high"]


class ExtractedSuggestion(BaseModel):
    """A library/tool suggestion extracted from LLM response."""
    name: str = Field(..., min_length=1, max_length=50)
    reason: str = Field(..., max_length=200)
    confidence: float = Field(..., ge=0.0, le=1.0)


class LLMExtractionResult(BaseModel):
    """
    The ONLY way beliefs can be extracted from LLM responses.
    
    This schema acts as a firewall between the chaotic LLM output
    and the structured BeliefStore.
    """
    # What the LLM thinks the user might prefer
    new_preferences: List[ExtractedPreference] = Field(default_factory=list, max_items=5)
    
    # Warnings the LLM mentioned
    warnings: List[ExtractedWarning] = Field(default_factory=list, max_items=3)
    
    # Libraries/tools the LLM suggested
    suggestions: List[ExtractedSuggestion] = Field(default_factory=list, max_items=5)
    
    # Metadata
    extraction_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    raw_response_hash: str = Field(...)  # For audit trail


class BeliefProposal(BaseModel):
    """
    A proposed belief change that requires validation before commit.
    
    The LLM proposes, the validator disposes.
    """
    action: Literal["add", "update", "remove"]
    subject: str = Field(..., max_length=100)
    predicate: str = Field(..., max_length=50)
    object: str = Field(..., max_length=100)
    confidence: float = Field(..., ge=0.0, le=1.0)
    source: Literal["llm_extraction"]  # Always this - can't claim to be USER_CORRECTION
    justification: str = Field(..., max_length=200)


# ═══════════════════════════════════════════════════════════════════════════════
# EXTRACTION PROMPT - Forces structured output
# ═══════════════════════════════════════════════════════════════════════════════

EXTRACTION_PROMPT_SUFFIX = """

---
IMPORTANT: After your response, output a JSON block with any preferences, warnings, or suggestions you mentioned.

```json
{
  "new_preferences": [
    {"name": "string", "confidence": 0.0-1.0, "evidence": "why you think this"}
  ],
  "warnings": [
    {"category": "deprecation|security|performance|compatibility", "description": "string", "severity": "low|medium|high"}
  ],
  "suggestions": [
    {"name": "library_name", "reason": "why suggested", "confidence": 0.0-1.0}
  ],
  "extraction_confidence": 0.0-1.0
}
```

Only include items you explicitly mentioned. Empty arrays are fine.
"""


# ═══════════════════════════════════════════════════════════════════════════════
# VALIDATED EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════════

class LLMResponseValidator:
    """
    Parses and validates LLM responses.
    
    CRITICAL: This is the ONLY path for LLM output to become beliefs.
    """
    
    JSON_PATTERN = re.compile(r'```json\s*(\{.*?\})\s*```', re.DOTALL)
    
    def extract_and_validate(self, raw_response: str) -> Optional[LLMExtractionResult]:
        """
        Extract structured data from LLM response.
        
        Returns None if:
        - No JSON block found
        - JSON is malformed
        - Schema validation fails
        
        This is intentionally strict. Better to miss data than corrupt the store.
        """
        match = self.JSON_PATTERN.search(raw_response)
        if not match:
            return None
        
        try:
            json_str = match.group(1)
            data = json.loads(json_str)
            data['raw_response_hash'] = hashlib.md5(raw_response.encode()).hexdigest()
            
            # Pydantic validation - will raise on any schema violation
            result = LLMExtractionResult(**data)
            return result
            
        except (json.JSONDecodeError, ValidationError) as e:
            # Log but don't crash - invalid extractions are simply ignored
            print(f"[LLM Firewall] Rejected extraction: {e}")
            return None
    
    def to_belief_proposals(self, extraction: LLMExtractionResult) -> List[BeliefProposal]:
        """Convert validated extraction to belief proposals."""
        proposals = []
        
        for pref in extraction.new_preferences:
            proposals.append(BeliefProposal(
                action="add",
                subject="user",
                predicate="might_prefer",  # Note: "might" - not definitive
                object=pref.name,
                confidence=pref.confidence * 0.7,  # Discount LLM confidence
                source="llm_extraction",
                justification=pref.evidence
            ))
        
        for sugg in extraction.suggestions:
            proposals.append(BeliefProposal(
                action="add",
                subject="llm",
                predicate="suggested",
                object=sugg.name,
                confidence=sugg.confidence * 0.6,  # Further discounted
                source="llm_extraction",
                justification=sugg.reason
            ))
        
        return proposals
```

### 8.2 LLM Bridge Implementation

```python
import httpx
import re
from collections import defaultdict

class LLMBridge:
    """
    Bridge between NarsLite reasoning and LLM generation.
    
    Responsibilities:
    1. Convert beliefs to prompt context (hints)
    2. Call LoRA endpoint with enriched prompts
    3. Parse responses for new beliefs
    """
    
    DEFAULT_ENDPOINT = "http://localhost:8080/v1/completions"
    
    def __init__(self, belief_store: BeliefStore, attention: AttentionSelector,
                 endpoint: str = None):
        self.belief_store = belief_store
        self.attention = attention
        self.endpoint = endpoint or self.DEFAULT_ENDPOINT
        self.client = httpx.AsyncClient(timeout=60.0)
        self._last_hints: List[LLMHint] = []
    
    def build_hints(self, query: str, max_hints: int = 10) -> List[LLMHint]:
        """Convert relevant beliefs into LLM hints."""
        hints = []
        all_beliefs = self.belief_store.get_all()
        query_terms = self._extract_terms(query)
        relevant = self.attention.select_beliefs(all_beliefs, k=max_hints * 2,
                                                  query_terms=query_terms)
        
        # Preference hints
        preferences = [b for b in relevant if b.belief_type == BeliefType.PREFERENCE]
        for pref in preferences[:3]:
            hints.append(LLMHint(
                category="preference",
                text=f"User prefers: {pref.object}",
                priority=pref.confidence,
                source_beliefs=[pref.key()]
            ))
        
        # Context hints from code
        code_beliefs = [b for b in relevant if b.belief_type == BeliefType.CODE]
        imports = [b.object for b in code_beliefs if b.predicate == "imports"]
        if imports:
            hints.append(LLMHint(
                category="context",
                text=f"Project uses: {', '.join(set(imports)[:5])}",
                priority=0.7,
                source_beliefs=[b.key() for b in code_beliefs if b.predicate == "imports"]
            ))
        
        # Warning hints
        errors = [b for b in code_beliefs if b.predicate == "has_error"]
        for err in errors[:2]:
            hints.append(LLMHint(
                category="warning",
                text=f"Active error in {err.subject}: {err.object}",
                priority=0.9,
                source_beliefs=[err.key()]
            ))
        
        # Goal hints
        goals = [b for b in relevant if b.is_active_goal()]
        for goal in goals[:2]:
            hints.append(LLMHint(
                category="goal",
                text=f"User goal: {goal.predicate} {goal.object}",
                priority=0.95,
                source_beliefs=[goal.key()]
            ))
        
        hints.sort(key=lambda h: h.priority, reverse=True)
        self._last_hints = hints[:max_hints]
        return self._last_hints
    
    def format_prompt_with_hints(self, query: str, hints: List[LLMHint],
                                  code_context: str = "") -> str:
        """Format a prompt with NarsLite hints embedded."""
        sections = ["### Context"]
        
        by_category = defaultdict(list)
        for hint in hints:
            by_category[hint.category].append(hint.text)
        
        if by_category.get("preference"):
            sections.append("**Preferences:** " + "; ".join(by_category["preference"]))
        if by_category.get("context"):
            sections.append("**Project:** " + "; ".join(by_category["context"]))
        if by_category.get("warning"):
            sections.append("**⚠ Warnings:** " + "; ".join(by_category["warning"]))
        if by_category.get("goal"):
            sections.append("**Goals:** " + "; ".join(by_category["goal"]))
        
        if code_context:
            sections.append("\n### Relevant Code")
            sections.append(code_context)
        
        sections.append(f"\n### Request\n{query}")
        return "\n".join(sections)
    
    async def complete(self, prompt: str, max_tokens: int = 512,
                       temperature: float = 0.7) -> str:
        """Request completion from LoRA endpoint."""
        payload = {
            "prompt": prompt,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False
        }
        
        try:
            response = await self.client.post(self.endpoint, json=payload)
            response.raise_for_status()
            data = response.json()
            return data.get("choices", [{}])[0].get("text", "")
        except Exception as e:
            return f"[ERROR: {str(e)}]"
    
    async def query(self, user_query: str,
                    code_context: str = "") -> Tuple[str, List[LLMHint]]:
        """Full pipeline: build hints → format prompt → complete."""
        hints = self.build_hints(user_query)
        prompt = self.format_prompt_with_hints(user_query, hints, code_context)
        completion = await self.complete(prompt)
        return completion, hints
    
    def _extract_terms(self, text: str) -> List[str]:
        words = re.findall(r'\b\w+\b', text.lower())
        stopwords = {'the', 'a', 'an', 'is', 'are', 'to', 'of', 'in', 'for', 'how', 'what', 'why'}
        return [w for w in words if w not in stopwords and len(w) > 2]
```

---

## 9. MERCY Connector

### 🆕 EXPANDED in v0.5

Bidirectional feedback: importing preferences AND reporting user acceptance/rejection.

```python
class MercyConnector:
    """
    Bidirectional bridge between NarsLite and MERCY.
    
    🆕 v0.5: Uses Session-Scope Inhibition instead of global bans
    """
    
    SYNC_INTERVAL = 300  # 5 minutes
    FEEDBACK_BATCH_SIZE = 10
    
    def __init__(self, belief_store: BeliefStore, inference_engine: 'InferenceEngine',
                 mercy_agent: 'MercyAgent', session_state: 'SessionState'):
        self.belief_store = belief_store
        self.inference = inference_engine
        self.mercy = mercy_agent
        self.session = session_state  # 🆕 Session-scoped state
        
        self._feedback_buffer: List[FeedbackEvent] = []
        # Global stats for analytics (not for inhibition)
        self._rule_stats: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"accepted": 0, "rejected": 0}
        )
        self._last_sync = 0
    
    def sync_preferences(self, threshold: float = 0.6) -> int:
        """Import learned preferences from MERCY."""
        preferences = self.mercy.get_high_confidence_preferences(threshold=threshold)
        imported = 0
        for pref in preferences:
            belief = Belief(
                subject="user",
                predicate="prefers",
                object=pref.name,
                confidence=pref.confidence,
                belief_type=BeliefType.PREFERENCE,
                source=BeliefSource.MERCY,
                decay_rate=0.5
            )
            self.belief_store.add(belief)
            imported += 1
        self._last_sync = time.time()
        return imported
    
    def record_feedback(self, event: FeedbackEvent):
        """
        Record user feedback on a suggestion.
        
        🆕 Uses Session-Scope Inhibition:
        - 3 rejections = inhibited for THIS session/project only
        - Any acceptance resets the counter
        - Inhibition expires after 24 hours or IDE restart
        """
        self._feedback_buffer.append(event)
        
        source_rule = event.context.get("source_rule")
        if source_rule:
            # Update global stats (for analytics)
            if event.event_type == "accept":
                self._rule_stats[source_rule]["accepted"] += 1
            elif event.event_type == "reject":
                self._rule_stats[source_rule]["rejected"] += 1
            
            # Update session state (for inhibition)
            was_inhibited = self.session.record_feedback(
                source_rule, 
                accepted=(event.event_type == "accept")
            )
            
            if was_inhibited:
                print(f"[MERCY] Rule '{source_rule}' inhibited for this session")
        
        if len(self._feedback_buffer) >= self.FEEDBACK_BATCH_SIZE:
            self.flush_feedback()
    
    def rehabilitate_rule(self, rule_name: str):
        """User explicitly re-enables a rule for this session."""
        self.session.force_rehabilitate(rule_name)
    
    def flush_feedback(self):
        """Send buffered feedback to MERCY."""
        for event in self._feedback_buffer:
            if event.event_type == "accept":
                self.mercy.record_positive(context=event.context, suggestion=event.suggestion_id)
            elif event.event_type == "reject":
                self.mercy.record_negative(context=event.context, suggestion=event.suggestion_id)
            elif event.event_type == "edit":
                self.mercy.record_correction(original=event.original, corrected=event.edited)
        self._feedback_buffer.clear()
    
    def report_correction(self, original: str, corrected: str):
        """Handle explicit user correction."""
        event = FeedbackEvent(event_type="edit", suggestion_id=original,
                              original=original, edited=corrected)
        self.record_feedback(event)
        
        # Downgrade original
        for belief in self.belief_store.query(subject="user", predicate="prefers", object=original):
            belief.confidence *= 0.3
        
        # Add corrected with high authority
        self.belief_store.add(Belief(
            subject="user", predicate="prefers", object=corrected,
            confidence=0.9, belief_type=BeliefType.PREFERENCE,
            source=BeliefSource.USER_CORRECTION
        ))
    
    def get_feedback_stats(self) -> Dict:
        """Get feedback statistics."""
        total_accepted = sum(v["accepted"] for v in self._rule_stats.values())
        total_rejected = sum(v["rejected"] for v in self._rule_stats.values())
        
        return {
            "total_feedback_events": total_accepted + total_rejected,
            "acceptance_rate": total_accepted / max(1, total_accepted + total_rejected),
            "rules_with_feedback": len(self._rule_stats),
            "inhibited_this_session": len(self.session.get_inhibited_rules()),  # 🆕
            "pending_buffer": len(self._feedback_buffer)
        }
```

---

## 10. CLI/IDE Plugin

### 🆕 NEW in v0.5

The actual interface for using NarsLite in practice.

### 10.1 CLI Commands

```bash
narslite init                    # Initialize project
narslite scan                    # Extract beliefs from code
narslite query "how do I..."     # Ask with context
narslite beliefs                 # List all beliefs
narslite beliefs --type code     # List only code beliefs
narslite feedback accept <id>    # Record positive feedback
narslite correct sync async      # Correct preference
narslite serve                   # Start JSON-RPC server (port 7234)
narslite status                  # Show system status
```

### 10.2 JSON-RPC Server

```python
class JSONRPCServer:
    """
    JSON-RPC 2.0 server for NarsLite IDE integration.
    
    Methods:
    - narslite.query(text, file_context?) -> {response, hints}
    - narslite.complete(prompt) -> {completion}
    - narslite.feedback(type, suggestion_id) -> {ok}
    - narslite.beliefs(type?) -> [{belief}, ...]
    - narslite.file_changed(path) -> {beliefs_updated}
    - narslite.status() -> {stats}
    """
    
    def __init__(self, narslite: 'NarsLite', port: int = 7234):
        self.nars = narslite
        self.port = port
    
    async def rpc_narslite_query(self, params: Dict) -> Dict:
        text = params.get("text", "")
        file_context = params.get("file_context", "")
        response, hints = await self.nars.llm_bridge.query(text, file_context)
        return {
            "response": response,
            "hints": [{"category": h.category, "text": h.text} for h in hints]
        }
    
    async def rpc_narslite_feedback(self, params: Dict) -> Dict:
        event = FeedbackEvent(
            event_type=params.get("type", "accept"),
            suggestion_id=params.get("suggestion_id", "")
        )
        self.nars.mercy_connector.record_feedback(event)
        return {"ok": True}
    
    async def rpc_narslite_file_changed(self, params: Dict) -> Dict:
        path = Path(params.get("path", ""))
        if path.exists() and path.suffix == '.py':
            count = self.nars.code_adapter.process_file(path)
            return {"beliefs_updated": count}
        return {"beliefs_updated": 0}
```

---

## 11. Configuration

```python
@dataclass
class NarsLiteConfig:
    """Central configuration for NarsLite v0.5."""
    
    # === CAPACITY ===
    max_beliefs: int = 1000
    max_llm_hints: int = 10
    
    # === TEMPORAL ===
    recency_half_life: float = 3600
    staleness_threshold: float = 86400
    
    # === INFERENCE ===
    max_inference_depth: int = 3
    min_derived_confidence: float = 0.1
    novelty_threshold: float = 0.05
    max_peeks_per_cycle: int = 50
    
    # === 🆕 LLM BRIDGE ===
    llm_endpoint: str = "http://localhost:8080/v1/completions"
    llm_timeout: float = 60.0
    llm_max_tokens: int = 512
    
    # === 🆕 CODEGRAPH ADAPTER ===
    scan_patterns: List[str] = field(default_factory=lambda: ["**/*.py"])
    
    # === 🆕 MERCY CONNECTOR ===
    mercy_sync_interval: float = 300.0
    feedback_batch_size: int = 10
    
    # === 🆕 CLI/SERVER ===
    server_port: int = 7234
```

---

## 12. Default Rules

```python
DEFAULT_RULES = [
    # === PREFERENCE PROPAGATION ===
    Rule(
        name="async_implies_aiohttp",
        antecedents=[Antecedent("user", "prefers", "async")],
        consequent=("user", "might_want", "aiohttp"),
        confidence_modifier=0.7,
        consequent_type=BeliefType.INFERRED
    ),
    
    # === 🆕 CODE-AWARE RULES ===
    Rule(
        name="code_uses_async_implies_preference",
        antecedents=[Antecedent("?FILE", "imports", "asyncio")],
        consequent=("user", "likely_prefers", "async"),
        confidence_modifier=0.6,
        consequent_type=BeliefType.INFERRED
    ),
    
    Rule(
        name="flask_project_patterns",
        antecedents=[Antecedent("project", "uses", "flask")],
        consequent=("project", "style", "flask_patterns"),
        confidence_modifier=0.8,
        consequent_type=BeliefType.INFERRED
    ),
    
    Rule(
        name="syntax_error_urgent",
        antecedents=[Antecedent("?FILE", "has_error", "?ERROR")],
        action_hint=ActionHint(
            action_type="fix_error",
            description="Syntax error detected - needs fix",
            confidence=0.95,
            requires_confirmation=False
        )
    ),
    
    Rule(
        name="todo_reminder",
        antecedents=[Antecedent("?FILE", "has_todo", "?TEXT")],
        action_hint=ActionHint(
            action_type="reminder",
            description="File has TODO items",
            confidence=0.7
        )
    ),
]
```

---

## 13. Implementation Checklist

### Phase 1: Core (from v0.4) ⬜
- [ ] Belief with provenance (replacing file_path/line_number)
- [ ] BeliefStore with by_file index
- [ ] Inference Engine (carry forward)
- [ ] Attention System (carry forward)

### Phase 2: CodeGraph Adapter 🆕 ⬜
- [ ] AST parser for Python
- [ ] Regex parser for JS/TS/JSX/TSX
- [ ] Import extraction
- [ ] TODO/FIXME extraction
- [ ] Error detection
- [ ] Belief factory with Provenance
- [ ] On-save file watcher (not polling)

### Phase 3: LLM Bridge 🆕 ⬜
- [ ] Strict JSON schema (`BeliefUpdate`, `LLMBeliefResponse`)
- [ ] `StrictLLMParser` - reject invalid, no fuzzy parsing
- [ ] Hint builder (inject into user prompt, not system)
- [ ] HTTP client for LoRA endpoint
- [ ] Response validation with Pydantic

### Phase 4: MERCY Connector 🆕 ⬜
- [ ] Preference sync (import)
- [ ] Contextual inhibition by `(project, language, rule)`
- [ ] 7-day decay timer for rule recovery
- [ ] Correction handling

### Phase 5: Conflict Resolution 🆕 ⬜
- [ ] `ConflictMatrix` with per-predicate policies
- [ ] Scope-aware resolution (EXISTENCE vs USAGE)
- [ ] Policy registration system

### Phase 6: Diff-Based Sync 🆕 ⬜
- [ ] `BeliefIdentity` with stable content-hash IDs
- [ ] `DiffBasedSync` (virtual DOM pattern)
- [ ] Minimal mutations on file save

### Phase 7: Evidence Logging 🆕 ⬜
- [ ] `MutationEvent` dataclass
- [ ] `EvidenceLog` with JSONL append-only storage
- [ ] `AuditedBeliefStore` wrapper
- [ ] Replay and `explain_belief()` queries

### Phase 8: CLI/IDE Plugin ⬜
- [ ] CLI commands (init, scan, query, beliefs, feedback, correct, serve, status)
- [ ] JSON-RPC server with manual start
- [ ] VS Code extension (sidebar + ghost text)

### Phase 9: Integration ⬜
- [ ] Full pipeline test with evidence replay
- [ ] Regression test suite from logged events
- [ ] Performance benchmarks

---

## 14. Design Decisions (Resolved)

### ✅ Resolved in v0.5

| Question | Decision | Rationale |
|----------|----------|-----------|
| How often to rescan? | **On save** | Real-time feedback without polling overhead |
| Parse non-Python files? | **Regex for now** | AST for Python, regex fallback for JS/TS/others. Extensible later. |
| Hints: system prompt or user context? | **User prompt** | More control, easier debugging, models handle it well |
| Feedback events before confidence stabilizes? | **3 strikes rule** | 3 rejections = rule disabled. Fast learning, reversible. |
| Auto-start `narslite serve`? | **Manual start via IDE button** | User controls when reasoning is active. No background surprise. |
| How to display hints in editor? | **Sidebar for reasoning, ghost text for code** | Reasoning visible but not intrusive; code suggestions inline |

### Design Details

#### On-Save Scanning
```python
# File watcher triggers on save, not continuous polling
def on_file_saved(file_path: Path):
    if file_path.suffix in SUPPORTED_EXTENSIONS:
        adapter.process_file(file_path)  # Re-extract beliefs
```

#### Regex Parsing for Non-Python
```python
LANGUAGE_PARSERS = {
    '.py': PythonASTParser(),      # Full AST
    '.js': RegexParser(JS_PATTERNS),   # Regex fallback
    '.ts': RegexParser(TS_PATTERNS),
    '.jsx': RegexParser(JSX_PATTERNS),
    '.tsx': RegexParser(TSX_PATTERNS),
}

JS_PATTERNS = {
    'imports': r"import\s+.*?\s+from\s+['\"](.+?)['\"]",
    'requires': r"require\(['\"](.+?)['\"]\)",
    'todos': r"//\s*(TODO|FIXME)[\s:]*(.+)$",
}
```

#### Hints in User Prompt (Not System)
```python
def format_prompt_with_hints(self, query: str, hints: List[LLMHint],
                              code_context: str = "") -> str:
    """
    Inject hints into USER prompt, not system prompt.
    
    Why user prompt:
    - More explicit control over hint positioning
    - Easier to debug (visible in logs)
    - Works consistently across model providers
    - User can see what context was provided
    """
    sections = ["### Context"]  # Part of user message
    # ... rest of formatting
    return "\n".join(sections)
```

#### Session-Scope Inhibition (Not Global Ban)

**Critical:** Rejections disable rules for the current project/session only, not permanently across all work. This prevents one bad experience from lobotomizing the AI forever.

```python
@dataclass
class Rule:
    # ... existing fields ...
    
    # Feedback is tracked PER-PROJECT, not globally
    # Global stats are for analytics only
    times_accepted: int = 0
    times_rejected: int = 0
    
    # NOT stored on Rule - stored in SessionState
    # disabled: bool = False  # ❌ REMOVED - no global disable


@dataclass  
class SessionInhibition:
    """
    Tracks which rules are inhibited in the current session.
    
    Inhibition is:
    - Per-project (different projects have different inhibitions)
    - Per-session (resets when IDE restarts)
    - Reversible (user can explicitly re-enable)
    """
    rule_name: str
    project_id: str
    inhibited_at: float
    consecutive_rejections: int
    reason: str
    
    # Auto-expire after 24 hours of no use
    EXPIRY_HOURS = 24
    
    def is_expired(self) -> bool:
        age_hours = (time.time() - self.inhibited_at) / 3600
        return age_hours > self.EXPIRY_HOURS


class SessionState:
    """
    Tracks session-specific state including rule inhibitions.
    
    This is the alternative to global "3 strikes" bans.
    """
    
    STRIKE_THRESHOLD = 3
    
    def __init__(self, project_id: str):
        self.project_id = project_id
        self.session_start = time.time()
        
        # Rule inhibitions for THIS session only
        self._inhibitions: Dict[str, SessionInhibition] = {}
        
        # Rejection tracking (resets on accept)
        self._consecutive_rejections: Dict[str, int] = defaultdict(int)
    
    def record_feedback(self, rule_name: str, accepted: bool) -> bool:
        """
        Record feedback and return whether rule is now inhibited.
        """
        if accepted:
            # Reset rejection counter on any acceptance
            self._consecutive_rejections[rule_name] = 0
            
            # If was inhibited, consider rehabilitating
            if rule_name in self._inhibitions:
                del self._inhibitions[rule_name]
                print(f"[Session] Rule '{rule_name}' rehabilitated by acceptance")
            
            return False  # Not inhibited
        
        else:
            # Increment rejection counter
            self._consecutive_rejections[rule_name] += 1
            
            if self._consecutive_rejections[rule_name] >= self.STRIKE_THRESHOLD:
                # Inhibit for this session only
                self._inhibitions[rule_name] = SessionInhibition(
                    rule_name=rule_name,
                    project_id=self.project_id,
                    inhibited_at=time.time(),
                    consecutive_rejections=self._consecutive_rejections[rule_name],
                    reason=f"3 consecutive rejections in project {self.project_id}"
                )
                print(f"[Session] Rule '{rule_name}' inhibited for this session")
                return True  # Now inhibited
            
            return False  # Not yet inhibited
    
    def is_inhibited(self, rule_name: str) -> bool:
        """Check if rule is inhibited in current session."""
        if rule_name not in self._inhibitions:
            return False
        
        inhibition = self._inhibitions[rule_name]
        
        # Check expiry
        if inhibition.is_expired():
            del self._inhibitions[rule_name]
            print(f"[Session] Rule '{rule_name}' inhibition expired")
            return False
        
        return True
    
    def force_rehabilitate(self, rule_name: str):
        """User explicitly re-enables a rule."""
        if rule_name in self._inhibitions:
            del self._inhibitions[rule_name]
        self._consecutive_rejections[rule_name] = 0
        print(f"[Session] Rule '{rule_name}' force-rehabilitated by user")
    
    def get_inhibited_rules(self) -> List[str]:
        """Get list of currently inhibited rules."""
        # Clean expired first
        expired = [name for name, inh in self._inhibitions.items() if inh.is_expired()]
        for name in expired:
            del self._inhibitions[name]
        
        return list(self._inhibitions.keys())
    
    def export_for_analytics(self) -> Dict:
        """Export session stats for long-term analytics (not inhibition state)."""
        return {
            "project_id": self.project_id,
            "session_duration": time.time() - self.session_start,
            "rules_inhibited_count": len(self._inhibitions),
            "total_rejections": sum(self._consecutive_rejections.values())
        }


# ═══════════════════════════════════════════════════════════════════════════════
# INTEGRATION WITH INFERENCE ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class InferenceEngine:
    def __init__(self, belief_store, session_state: SessionState):
        self.session = session_state
        # ... other init ...
    
    def infer_cycle(self):
        for rule in self.rules:
            # Skip inhibited rules for this session
            if self.session.is_inhibited(rule.name):
                continue
            
            # ... normal inference ...
```

**Why Session-Scope instead of Global:**

| Scenario | Global Ban | Session-Scope |
|----------|------------|---------------|
| User rejects "add pytest" 3x in Django project | Rule disabled forever | Rule disabled only in Django project |
| User opens new Flask project | Still disabled ❌ | Fresh start ✓ |
| User changes their mind | Must manually rehabilitate | Accepts once = auto-rehabilitate ✓ |
| IDE restart | Still disabled ❌ | Fresh start ✓ |
| 24 hours pass | Still disabled ❌ | Auto-expires ✓ |

#### Manual Start via IDE Button
```typescript
// VS Code extension - manual activation
export function activate(context: vscode.ExtensionContext) {
    // Status bar button for manual start
    const statusBarItem = vscode.window.createStatusBarItem(
        vscode.StatusBarAlignment.Right, 100
    );
    statusBarItem.text = "$(brain) NarsLite";
    statusBarItem.command = 'narslite.toggle';
    statusBarItem.tooltip = 'Click to start/stop NarsLite reasoning';
    statusBarItem.show();
    
    let serverRunning = false;
    
    context.subscriptions.push(
        vscode.commands.registerCommand('narslite.toggle', async () => {
            if (serverRunning) {
                await stopServer();
                statusBarItem.text = "$(brain) NarsLite";
                serverRunning = false;
            } else {
                await startServer();
                statusBarItem.text = "$(brain) NarsLite ●";  // Active indicator
                serverRunning = true;
            }
        })
    );
}
```

#### UI: Sidebar + Ghost Text
```typescript
// Sidebar: Shows reasoning chain and beliefs
class NarsLiteSidebarProvider implements vscode.WebviewViewProvider {
    resolveWebviewView(webviewView: vscode.WebviewView) {
        webviewView.webview.html = `
            <div id="reasoning-panel">
                <h3>Active Beliefs</h3>
                <ul id="beliefs-list"></ul>
                
                <h3>Hints Sent to LLM</h3>
                <ul id="hints-list"></ul>
                
                <h3>Rule Activity</h3>
                <ul id="rules-list"></ul>
            </div>
        `;
    }
}

// Ghost text: Inline code suggestions (like Copilot)
class NarsLiteInlineProvider implements vscode.InlineCompletionItemProvider {
    async provideInlineCompletionItems(
        document: vscode.TextDocument,
        position: vscode.Position
    ): Promise<vscode.InlineCompletionList> {
        const suggestion = await this.client.getCodeSuggestion(
            document.getText(),
            position
        );
        
        return {
            items: [{
                insertText: suggestion,
                range: new vscode.Range(position, position)
            }]
        };
    }
}
```

### Remaining Open Questions

| Component | Question | Priority |
|-----------|----------|----------|
| 3 Strikes | Should disabled rules auto-rehabilitate after N days? | LOW |
| Ghost text | Debounce delay for suggestions (250ms? 500ms?) | MEDIUM |
| Sidebar | Should it show historical reasoning or just current? | LOW |
| Regex parsing | Which JS/TS patterns are highest value? | MEDIUM |

---

## 15. Advanced Design Requirements

### 15.1 Strict JSON Schemas (Tool-Like LLM Responses)

The LLM must return **only valid JSON** for belief updates. No prose, no markdown, no "best effort" parsing.

```python
from pydantic import BaseModel, Field, ValidationError
from typing import Literal
import json

class BeliefUpdate(BaseModel):
    """
    Strict schema for LLM belief updates.
    Reject anything that doesn't validate - no fuzzy parsing.
    """
    action: Literal["add", "modify", "remove"]
    subject: str = Field(..., min_length=1, max_length=100)
    predicate: str = Field(..., min_length=1, max_length=50)
    object: str = Field(..., min_length=1, max_length=200)
    confidence: float = Field(..., ge=0.0, le=1.0)
    source_rule: str | None = Field(None, description="Rule that triggered this update")
    evidence: list[str] = Field(default_factory=list, description="Supporting facts")
    
    class Config:
        extra = "forbid"  # Reject unknown fields


class LLMBeliefResponse(BaseModel):
    """Top-level response schema from LLM."""
    updates: list[BeliefUpdate]
    reasoning: str | None = Field(None, max_length=500)  # Optional explanation
    
    class Config:
        extra = "forbid"


class StrictLLMParser:
    """
    Parse LLM responses with zero tolerance for invalid JSON.
    
    Philosophy: If the LLM can't follow the schema, the response is worthless.
    Better to fail loudly than silently corrupt the belief store.
    """
    
    def parse_belief_response(self, raw_response: str) -> LLMBeliefResponse | None:
        """
        Parse LLM response. Returns None on ANY validation failure.
        
        No "best effort" - either it's valid or it's rejected.
        """
        # Strip markdown code blocks if present (common LLM habit)
        cleaned = self._strip_markdown(raw_response)
        
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as e:
            self._log_rejection("JSON_PARSE_ERROR", raw_response, str(e))
            return None
        
        try:
            return LLMBeliefResponse.model_validate(data)
        except ValidationError as e:
            self._log_rejection("SCHEMA_VALIDATION_ERROR", raw_response, str(e))
            return None
    
    def _strip_markdown(self, text: str) -> str:
        """Remove ```json ... ``` wrapper if present."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            # Remove first line (```json) and last line (```)
            if lines[-1].strip() == "```":
                lines = lines[1:-1]
            text = "\n".join(lines)
        return text
    
    def _log_rejection(self, reason: str, raw: str, details: str):
        """Log rejected responses for debugging."""
        print(f"[STRICT_PARSER] REJECTED: {reason}")
        print(f"  Details: {details}")
        print(f"  Raw (first 200 chars): {raw[:200]}")


# Prompt template that enforces JSON-only response
BELIEF_UPDATE_PROMPT = """
You are updating a belief store. Respond with ONLY a JSON object matching this schema:

{
  "updates": [
    {
      "action": "add" | "modify" | "remove",
      "subject": "string",
      "predicate": "string",
      "object": "string",
      "confidence": 0.0-1.0,
      "source_rule": "string or null",
      "evidence": ["string", ...]
    }
  ],
  "reasoning": "optional brief explanation"
}

CRITICAL: Return ONLY valid JSON. No prose before or after. No markdown.
Invalid responses will be REJECTED entirely.

Current beliefs: {beliefs}
User query: {query}
Code context: {code_context}

Your JSON response:
"""
```

### 15.2 Conflict Matrix (Per-Predicate Policy)

Conflicts are resolved by **(predicate, source, scope)** - not just source priority.

```python
from dataclasses import dataclass
from enum import Enum
from typing import Callable

class ConflictScope(Enum):
    """Scope of a claim - affects conflict resolution."""
    GLOBAL = "global"           # "We don't use Flask" (project-wide)
    FILE = "file"               # "This file doesn't need Flask"
    LOCAL = "local"             # "This function doesn't use Flask"
    EXISTENCE = "existence"     # "Flask is imported" (hard fact)
    USAGE = "usage"             # "Flask is actually used" (softer)


@dataclass
class ConflictPolicy:
    """Policy for resolving conflicts on a specific predicate."""
    predicate: str
    resolver: Callable[['Belief', 'Belief'], 'Belief']  # (existing, incoming) -> winner
    description: str


class ConflictMatrix:
    """
    Per-predicate conflict resolution.
    
    Key insight: "project.imports.flask" (from AST) should beat user claims
    UNLESS the user claim is scoped ("we don't use Flask" = exists but unused).
    
    Resolution key: (predicate, source, scope)
    """
    
    def __init__(self):
        self.policies: dict[str, ConflictPolicy] = {}
        self._register_default_policies()
    
    def _register_default_policies(self):
        """Register built-in conflict policies."""
        
        # IMPORTS: AST is ground truth for existence
        self.register(ConflictPolicy(
            predicate="imports",
            resolver=self._resolve_imports,
            description="AST wins for existence; user wins for usage claims"
        ))
        
        # USES: More nuanced - AST detects, user can override
        self.register(ConflictPolicy(
            predicate="uses",
            resolver=self._resolve_uses,
            description="AST provides evidence; user can clarify intent"
        ))
        
        # PREFERS: User always wins
        self.register(ConflictPolicy(
            predicate="prefers",
            resolver=self._resolve_prefers,
            description="User preferences are authoritative"
        ))
        
        # HAS_ERROR: AST is ground truth
        self.register(ConflictPolicy(
            predicate="has_error",
            resolver=self._resolve_errors,
            description="AST/linter is authoritative for errors"
        ))
        
        # WANTS (goals): User is authoritative
        self.register(ConflictPolicy(
            predicate="wants",
            resolver=self._resolve_goals,
            description="User goals are self-reported"
        ))
    
    def register(self, policy: ConflictPolicy):
        """Register a conflict policy for a predicate."""
        self.policies[policy.predicate] = policy
    
    def resolve(self, existing: 'Belief', incoming: 'Belief') -> 'Belief':
        """
        Resolve conflict between existing and incoming belief.
        
        Returns the winner.
        """
        predicate = existing.predicate
        
        if predicate in self.policies:
            return self.policies[predicate].resolver(existing, incoming)
        else:
            # Default: fall back to source priority
            return self._resolve_by_source_priority(existing, incoming)
    
    # === PREDICATE-SPECIFIC RESOLVERS ===
    
    def _resolve_imports(self, existing: 'Belief', incoming: 'Belief') -> 'Belief':
        """
        Import conflicts:
        - AST says "file imports X" → ground truth for EXISTENCE
        - User says "we don't use X" → claim about USAGE, not existence
        
        Both can coexist! Create separate beliefs if scopes differ.
        """
        existing_scope = self._infer_scope(existing)
        incoming_scope = self._infer_scope(incoming)
        
        # Same scope: source priority decides
        if existing_scope == incoming_scope:
            return self._resolve_by_source_priority(existing, incoming)
        
        # Different scopes: both can coexist (handled by caller)
        # Return incoming to signal "add, don't replace"
        return incoming
    
    def _resolve_uses(self, existing: 'Belief', incoming: 'Belief') -> 'Belief':
        """
        Usage conflicts:
        - AST can detect imports but not always actual usage
        - User can clarify "imported but not actually used"
        """
        # User corrections always win for usage claims
        if incoming.source == BeliefSource.USER_CORRECTION:
            return incoming
        
        # AST provides base evidence
        if incoming.source == BeliefSource.CODE_ANALYSIS:
            # If existing is user-stated, keep it
            if existing.source in (BeliefSource.USER_CORRECTION, BeliefSource.OBSERVED):
                return existing
            return incoming
        
        return self._resolve_by_source_priority(existing, incoming)
    
    def _resolve_prefers(self, existing: 'Belief', incoming: 'Belief') -> 'Belief':
        """Preferences: User > MERCY > Inferred."""
        # User corrections are absolute
        if incoming.source == BeliefSource.USER_CORRECTION:
            return incoming
        if existing.source == BeliefSource.USER_CORRECTION:
            return existing
        
        # Otherwise, more recent + higher confidence wins
        if incoming.source.value > existing.source.value:
            return incoming
        elif incoming.source.value == existing.source.value:
            return incoming if incoming.confidence > existing.confidence else existing
        return existing
    
    def _resolve_errors(self, existing: 'Belief', incoming: 'Belief') -> 'Belief':
        """Errors: AST/linter is ground truth."""
        # Code analysis is authoritative for errors
        if incoming.source == BeliefSource.CODE_ANALYSIS:
            return incoming
        if existing.source == BeliefSource.CODE_ANALYSIS:
            return existing
        return self._resolve_by_source_priority(existing, incoming)
    
    def _resolve_goals(self, existing: 'Belief', incoming: 'Belief') -> 'Belief':
        """Goals: User is always authoritative."""
        if incoming.source in (BeliefSource.USER_CORRECTION, BeliefSource.OBSERVED):
            return incoming
        return existing
    
    def _resolve_by_source_priority(self, existing: 'Belief', incoming: 'Belief') -> 'Belief':
        """Default resolver: pure source priority."""
        if incoming.source.value >= existing.source.value:
            return incoming
        return existing
    
    def _infer_scope(self, belief: 'Belief') -> ConflictScope:
        """Infer the scope of a belief from its structure."""
        if belief.file_path:
            return ConflictScope.FILE
        if belief.subject.startswith("project"):
            return ConflictScope.GLOBAL
        if "existence" in belief.predicate or belief.predicate == "imports":
            return ConflictScope.EXISTENCE
        return ConflictScope.USAGE
```

### 15.3 Diff-Based Sync (Virtual DOM for Beliefs)

Stable IDs prevent TODOs/errors from "flapping" on every save.

```python
import hashlib
from dataclasses import dataclass, field

@dataclass
class BeliefIdentity:
    """
    Stable identity for a belief.
    
    Key insight: TODOs and errors shouldn't flap just because line numbers shift.
    Identity = file + content_hash + predicate (not line number)
    """
    file_path: str
    predicate: str
    content_hash: str  # Hash of the actual content (TODO text, error message)
    
    @classmethod
    def from_belief(cls, belief: 'Belief') -> 'BeliefIdentity':
        """Generate stable identity from belief."""
        content = f"{belief.subject}:{belief.predicate}:{belief.object}"
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:12]
        return cls(
            file_path=belief.file_path or "",
            predicate=belief.predicate,
            content_hash=content_hash
        )
    
    def __hash__(self):
        return hash((self.file_path, self.predicate, self.content_hash))


@dataclass 
class BeliefDiff:
    """Diff between old and new belief states."""
    added: list['Belief'] = field(default_factory=list)
    removed: list['Belief'] = field(default_factory=list)
    modified: list[tuple['Belief', 'Belief']] = field(default_factory=list)  # (old, new)
    unchanged: list['Belief'] = field(default_factory=list)


class DiffBasedSync:
    """
    Virtual DOM-style diffing for belief updates.
    
    Instead of "delete all, re-add all" on file save:
    1. Extract new beliefs from file
    2. Diff against existing beliefs for that file
    3. Apply minimal mutations
    
    Benefits:
    - Stable belief IDs (for feedback tracking)
    - No timestamp churn on unchanged beliefs
    - Efficient updates
    """
    
    def __init__(self, belief_store: BeliefStore):
        self.store = belief_store
    
    def compute_diff(self, file_path: str, new_beliefs: list['Belief']) -> BeliefDiff:
        """
        Compute diff between existing and new beliefs for a file.
        
        Uses stable content-based identity, not line numbers.
        """
        existing = self.store.get_code_beliefs(file_path)
        
        # Index by stable identity
        existing_by_id = {BeliefIdentity.from_belief(b): b for b in existing}
        new_by_id = {BeliefIdentity.from_belief(b): b for b in new_beliefs}
        
        diff = BeliefDiff()
        
        # Find added (in new, not in existing)
        for identity, belief in new_by_id.items():
            if identity not in existing_by_id:
                diff.added.append(belief)
        
        # Find removed (in existing, not in new)
        for identity, belief in existing_by_id.items():
            if identity not in new_by_id:
                diff.removed.append(belief)
        
        # Find modified and unchanged
        for identity, new_belief in new_by_id.items():
            if identity in existing_by_id:
                old_belief = existing_by_id[identity]
                if self._beliefs_differ(old_belief, new_belief):
                    diff.modified.append((old_belief, new_belief))
                else:
                    diff.unchanged.append(old_belief)
        
        return diff
    
    def apply_diff(self, diff: BeliefDiff) -> dict:
        """
        Apply diff to belief store.
        
        Returns stats: {added: N, removed: N, modified: N, unchanged: N}
        """
        # Remove old beliefs
        for belief in diff.removed:
            self.store.remove(belief.key())
        
        # Add new beliefs
        for belief in diff.added:
            self.store.add(belief)
        
        # Update modified beliefs (preserve created_at, use_count)
        for old, new in diff.modified:
            new.created_at = old.created_at
            new.use_count = old.use_count
            new.updated_at = time.time()
            self.store.remove(old.key())
            self.store.add(new)
        
        return {
            "added": len(diff.added),
            "removed": len(diff.removed),
            "modified": len(diff.modified),
            "unchanged": len(diff.unchanged)
        }
    
    def _beliefs_differ(self, old: 'Belief', new: 'Belief') -> bool:
        """Check if beliefs differ in meaningful ways (ignoring timestamps)."""
        return (
            old.confidence != new.confidence or
            old.line_number != new.line_number or  # Line moved
            old.source != new.source
        )
    
    def sync_file(self, file_path: str, new_beliefs: list['Belief']) -> dict:
        """Full sync pipeline: diff + apply."""
        diff = self.compute_diff(file_path, new_beliefs)
        return self.apply_diff(diff)
```

### 15.4 Consolidated Data Types (Drop BeliefType.CODE)

Simplify by keeping "code-ness" in `source` + `provenance` object.

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class Provenance:
    """
    Where a belief came from.
    
    Replaces BeliefType.CODE with richer provenance tracking.
    """
    file_path: Optional[str] = None
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    column_start: Optional[int] = None
    column_end: Optional[int] = None
    extractor: Optional[str] = None      # "ast_parser", "regex_import", "todo_scanner"
    extractor_version: Optional[str] = None  # "1.2.0"
    raw_text: Optional[str] = None       # Original source text (for TODOs)
    
    @property
    def span(self) -> Optional[str]:
        """Human-readable span."""
        if self.file_path and self.line_start:
            if self.line_end and self.line_end != self.line_start:
                return f"{self.file_path}:{self.line_start}-{self.line_end}"
            return f"{self.file_path}:{self.line_start}"
        return self.file_path
    
    def to_dict(self) -> dict:
        """Serialize for storage."""
        return {k: v for k, v in self.__dict__.items() if v is not None}


class BeliefType(Enum):
    """
    Simplified belief types.
    
    🆕 v0.5.1: Removed CODE type. Use source=CODE_ANALYSIS + provenance instead.
    """
    FACT = "fact"           # Binary truth
    GOAL = "goal"           # Desired state
    PREFERENCE = "preference"  # Soft preference
    INFERRED = "inferred"   # Derived by rules


@dataclass
class Belief:
    """
    Belief with provenance tracking.
    
    🆕 v0.5.1: Code-ness is now source + provenance, not a separate type.
    """
    subject: str
    predicate: str
    object: str
    belief_type: BeliefType = BeliefType.FACT
    confidence: float = 1.0
    source: BeliefSource = BeliefSource.OBSERVED
    
    # 🆕 Rich provenance (replaces file_path, line_number)
    provenance: Optional[Provenance] = None
    
    # ... rest of fields ...
    
    @property
    def is_from_code(self) -> bool:
        """Check if this belief came from code analysis."""
        return self.source == BeliefSource.CODE_ANALYSIS
    
    @property
    def file_path(self) -> Optional[str]:
        """Backward-compatible file_path accessor."""
        return self.provenance.file_path if self.provenance else None
    
    @property
    def line_number(self) -> Optional[int]:
        """Backward-compatible line_number accessor."""
        return self.provenance.line_start if self.provenance else None
```

### 15.5 Contextual Inhibition (Context-Aware Feedback)

Rules can be disabled per-context, with decay timers for recovery.

```python
from dataclasses import dataclass, field
import time

@dataclass
class InhibitionKey:
    """
    Context key for rule inhibition.
    
    A rule can be inhibited in one context but active in another.
    """
    project_id: str
    language: str
    rule_name: str
    
    def __hash__(self):
        return hash((self.project_id, self.language, self.rule_name))


@dataclass
class InhibitionRecord:
    """
    Record of a rule being inhibited in a context.
    """
    key: InhibitionKey
    strike_count: int = 0
    last_rejection: float = field(default_factory=time.time)
    inhibited_at: Optional[float] = None  # When it hit 3 strikes
    
    STRIKE_THRESHOLD = 3
    DECAY_PERIOD = 7 * 24 * 3600  # 7 days to recover
    
    @property
    def is_inhibited(self) -> bool:
        """Check if rule is currently inhibited."""
        if self.inhibited_at is None:
            return False
        
        # Check if decay period has passed
        time_since_inhibition = time.time() - self.inhibited_at
        if time_since_inhibition > self.DECAY_PERIOD:
            return False  # Recovered!
        
        return True
    
    @property
    def recovery_time_remaining(self) -> float:
        """Seconds until rule recovers (0 if not inhibited)."""
        if not self.is_inhibited:
            return 0
        return max(0, self.DECAY_PERIOD - (time.time() - self.inhibited_at))
    
    def record_rejection(self):
        """Record a rejection, potentially inhibiting the rule."""
        self.strike_count += 1
        self.last_rejection = time.time()
        
        if self.strike_count >= self.STRIKE_THRESHOLD:
            self.inhibited_at = time.time()
    
    def record_acceptance(self):
        """Record an acceptance, resetting strike count."""
        self.strike_count = 0
        # Note: doesn't immediately un-inhibit, must wait for decay
    
    def force_recover(self):
        """Force recovery (user override)."""
        self.inhibited_at = None
        self.strike_count = 0


class ContextualInhibition:
    """
    Context-aware rule inhibition system.
    
    Key insight: A rule might be bad for Python but good for JavaScript.
    Inhibit by (project, language, rule) with decay for recovery.
    """
    
    def __init__(self):
        self.records: dict[InhibitionKey, InhibitionRecord] = {}
    
    def is_rule_active(self, project_id: str, language: str, rule_name: str) -> bool:
        """Check if a rule is active in a given context."""
        key = InhibitionKey(project_id, language, rule_name)
        
        if key not in self.records:
            return True  # No record = active
        
        record = self.records[key]
        
        # Check for decay-based recovery
        if record.inhibited_at and not record.is_inhibited:
            # Rule has recovered! Reset the record
            record.inhibited_at = None
            record.strike_count = 0
            return True
        
        return not record.is_inhibited
    
    def record_feedback(self, project_id: str, language: str, rule_name: str, 
                        accepted: bool):
        """Record feedback for a rule in a context."""
        key = InhibitionKey(project_id, language, rule_name)
        
        if key not in self.records:
            self.records[key] = InhibitionRecord(key=key)
        
        record = self.records[key]
        
        if accepted:
            record.record_acceptance()
        else:
            record.record_rejection()
    
    def get_inhibited_rules(self, project_id: str, language: str) -> list[str]:
        """Get list of currently inhibited rules for a context."""
        inhibited = []
        for key, record in self.records.items():
            if key.project_id == project_id and key.language == language:
                if record.is_inhibited:
                    inhibited.append(key.rule_name)
        return inhibited
    
    def force_recover_rule(self, project_id: str, language: str, rule_name: str):
        """Force a rule to recover (user override)."""
        key = InhibitionKey(project_id, language, rule_name)
        if key in self.records:
            self.records[key].force_recover()
    
    def get_stats(self) -> dict:
        """Get inhibition statistics."""
        total = len(self.records)
        inhibited = sum(1 for r in self.records.values() if r.is_inhibited)
        recovering = sum(1 for r in self.records.values() 
                        if r.inhibited_at and not r.is_inhibited)
        return {
            "total_tracked": total,
            "currently_inhibited": inhibited,
            "recently_recovered": recovering
        }
```

### 15.6 Evidence Logging + Replay (The Audit Trail)

Every belief mutation is logged for debugging and regression testing.

```python
from dataclasses import dataclass, field
from enum import Enum
import json
import time
from typing import Any
from pathlib import Path

class MutationType(Enum):
    """Types of belief mutations."""
    ADD = "add"
    MODIFY = "modify"
    REMOVE = "remove"
    CONFLICT_RESOLVED = "conflict_resolved"
    INHIBITION_TRIGGERED = "inhibition_triggered"
    DECAY_APPLIED = "decay_applied"


@dataclass
class MutationEvent:
    """
    Record of a single belief mutation.
    
    This is your audit trail - every change is logged with full context.
    """
    timestamp: float = field(default_factory=time.time)
    mutation_type: MutationType = MutationType.ADD
    belief_key: str = ""
    
    # What changed
    old_value: Optional[dict] = None  # Serialized belief before change
    new_value: Optional[dict] = None  # Serialized belief after change
    
    # Why it changed
    trigger: str = ""  # "code_scan", "user_input", "inference", "llm_response", "feedback"
    trigger_details: dict = field(default_factory=dict)
    
    # Context
    project_id: str = ""
    file_path: Optional[str] = None
    
    # For conflict resolution
    conflict_resolution: Optional[dict] = None  # {winner, loser, policy_used}
    
    # For LLM responses
    llm_payload: Optional[dict] = None  # The JSON schema response
    
    # For feedback events
    feedback_event: Optional[dict] = None
    
    def to_dict(self) -> dict:
        """Serialize for storage."""
        return {
            "timestamp": self.timestamp,
            "mutation_type": self.mutation_type.value,
            "belief_key": self.belief_key,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "trigger": self.trigger,
            "trigger_details": self.trigger_details,
            "project_id": self.project_id,
            "file_path": self.file_path,
            "conflict_resolution": self.conflict_resolution,
            "llm_payload": self.llm_payload,
            "feedback_event": self.feedback_event
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'MutationEvent':
        """Deserialize from storage."""
        data["mutation_type"] = MutationType(data["mutation_type"])
        return cls(**data)


class EvidenceLog:
    """
    Append-only log of all belief mutations.
    
    Purpose:
    1. Debugging: "Why does NarsLite think X?"
    2. Regression testing: Replay events to verify behavior
    3. Audit: Track all changes for review
    4. Recovery: Rebuild state from log if needed
    """
    
    def __init__(self, log_dir: Path, project_id: str):
        self.log_dir = log_dir
        self.project_id = project_id
        self.log_file = log_dir / f"{project_id}_mutations.jsonl"
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        # In-memory buffer for batch writes
        self._buffer: list[MutationEvent] = []
        self._buffer_size = 100
    
    def log(self, event: MutationEvent):
        """Log a mutation event."""
        event.project_id = self.project_id
        self._buffer.append(event)
        
        if len(self._buffer) >= self._buffer_size:
            self.flush()
    
    def flush(self):
        """Write buffered events to disk."""
        if not self._buffer:
            return
        
        with open(self.log_file, "a") as f:
            for event in self._buffer:
                f.write(json.dumps(event.to_dict()) + "\n")
        
        self._buffer.clear()
    
    def log_add(self, belief: 'Belief', trigger: str, **details):
        """Convenience: Log a belief addition."""
        self.log(MutationEvent(
            mutation_type=MutationType.ADD,
            belief_key=belief.key(),
            new_value=self._serialize_belief(belief),
            trigger=trigger,
            trigger_details=details,
            file_path=belief.file_path
        ))
    
    def log_remove(self, belief: 'Belief', trigger: str, **details):
        """Convenience: Log a belief removal."""
        self.log(MutationEvent(
            mutation_type=MutationType.REMOVE,
            belief_key=belief.key(),
            old_value=self._serialize_belief(belief),
            trigger=trigger,
            trigger_details=details
        ))
    
    def log_modify(self, old: 'Belief', new: 'Belief', trigger: str, **details):
        """Convenience: Log a belief modification."""
        self.log(MutationEvent(
            mutation_type=MutationType.MODIFY,
            belief_key=old.key(),
            old_value=self._serialize_belief(old),
            new_value=self._serialize_belief(new),
            trigger=trigger,
            trigger_details=details
        ))
    
    def log_conflict(self, winner: 'Belief', loser: 'Belief', policy: str):
        """Convenience: Log a conflict resolution."""
        self.log(MutationEvent(
            mutation_type=MutationType.CONFLICT_RESOLVED,
            belief_key=winner.key(),
            new_value=self._serialize_belief(winner),
            old_value=self._serialize_belief(loser),
            trigger="conflict_resolution",
            conflict_resolution={
                "winner_source": winner.source.value,
                "loser_source": loser.source.value,
                "policy_used": policy
            }
        ))
    
    def log_llm_response(self, belief: 'Belief', llm_payload: dict):
        """Convenience: Log belief from LLM response."""
        self.log(MutationEvent(
            mutation_type=MutationType.ADD,
            belief_key=belief.key(),
            new_value=self._serialize_belief(belief),
            trigger="llm_response",
            llm_payload=llm_payload
        ))
    
    def log_feedback(self, rule_name: str, accepted: bool, context: dict):
        """Convenience: Log feedback event."""
        self.log(MutationEvent(
            mutation_type=MutationType.INHIBITION_TRIGGERED if not accepted else MutationType.MODIFY,
            belief_key=f"rule:{rule_name}",
            trigger="user_feedback",
            feedback_event={
                "rule_name": rule_name,
                "accepted": accepted,
                "context": context
            }
        ))
    
    # === REPLAY ===
    
    def replay(self, start_time: float = 0, end_time: float = None) -> list[MutationEvent]:
        """
        Replay events from log.
        
        Use for debugging or rebuilding state.
        """
        end_time = end_time or time.time()
        events = []
        
        self.flush()  # Ensure buffer is written
        
        if not self.log_file.exists():
            return events
        
        with open(self.log_file, "r") as f:
            for line in f:
                event = MutationEvent.from_dict(json.loads(line))
                if start_time <= event.timestamp <= end_time:
                    events.append(event)
        
        return events
    
    def explain_belief(self, belief_key: str) -> list[MutationEvent]:
        """
        Get the history of a specific belief.
        
        Answers: "Why does NarsLite think X?"
        """
        return [e for e in self.replay() if e.belief_key == belief_key]
    
    def get_recent(self, n: int = 100) -> list[MutationEvent]:
        """Get N most recent events."""
        all_events = self.replay()
        return all_events[-n:]
    
    def _serialize_belief(self, belief: 'Belief') -> dict:
        """Serialize belief for logging."""
        return {
            "key": belief.key(),
            "subject": belief.subject,
            "predicate": belief.predicate,
            "object": belief.object,
            "type": belief.belief_type.value,
            "confidence": belief.confidence,
            "source": belief.source.value,
            "file_path": belief.file_path,
            "provenance": belief.provenance.to_dict() if belief.provenance else None
        }


# === INTEGRATION WITH BELIEF STORE ===

class AuditedBeliefStore(BeliefStore):
    """
    BeliefStore wrapper that logs all mutations.
    """
    
    def __init__(self, log_dir: Path, project_id: str):
        super().__init__()
        self.evidence_log = EvidenceLog(log_dir, project_id)
    
    def add(self, belief: Belief, trigger: str = "unknown", **details) -> Belief:
        """Add belief with logging."""
        existing = self.get(belief.key())
        
        result = super().add(belief)
        
        if existing:
            if result != existing:
                self.evidence_log.log_modify(existing, result, trigger, **details)
        else:
            self.evidence_log.log_add(result, trigger, **details)
        
        return result
    
    def remove(self, key: str, trigger: str = "unknown", **details):
        """Remove belief with logging."""
        belief = self.get(key)
        if belief:
            self.evidence_log.log_remove(belief, trigger, **details)
        super().remove(key)
    
    def close(self):
        """Flush logs on shutdown."""
        self.evidence_log.flush()
```

---

## Appendix C: Design Requirements Summary

| Requirement | Status | Key Implementation |
|-------------|--------|-------------------|
| Strict JSON Schemas | ✅ | `StrictLLMParser` with Pydantic, reject invalid |
| Conflict Matrix | ✅ | Per-predicate policies, `(predicate, source, scope)` |
| Diff-Based Sync | ✅ | `DiffBasedSync` with stable content-hash IDs |
| Consolidated Types | ✅ | `BeliefType.CODE` → `source + Provenance` |
| Contextual Inhibition | ✅ | `(project, language, rule)` key with 7-day decay |
| Evidence Logging | ✅ | `EvidenceLog` with full mutation history + replay |

---

## Appendix A: Quick Reference

### Belief Types (Consolidated)
| Type | Example | Decay | Notes |
|------|---------|-------|-------|
| FACT | "project uses flask", "file imports X" | No | Includes code-derived facts |
| GOAL | "user wants tests" | No | Drives action selection |
| PREFERENCE | "user prefers async" | Yes | Soft, influences suggestions |
| INFERRED | "user might want X" | Yes | From rules, lowest priority |

**Note:** `BeliefType.CODE` was removed. Code facts are now `FACT` + `BeliefSource.CODE_ANALYSIS`.

### Source Priority
| Source | Priority | Meaning |
|--------|----------|---------|
| INFERRED | 10 | Guesses from rules |
| CODE_ANALYSIS | 20 | Reality (AST parsing) |
| OBSERVED | 30 | User input |
| MERCY | 40 | Long-term memory |
| USER_CORRECTION | 50 | God mode override |

### Type Multipliers (Attention)
```
GOAL: 1.5x, PREFERENCE: 1.2x, FACT: 1.0x, INFERRED: 0.8x
(Code-derived FACTs get 0.9x via SOURCE_MULTIPLIERS)
```

### CLI Commands
```bash
narslite init                    # Initialize project
narslite scan                    # Extract beliefs from code
narslite query "..."             # Ask with context
narslite beliefs [--type TYPE]   # List beliefs
narslite feedback accept <id>    # Record feedback
narslite correct <orig> <new>    # Correct preference
narslite serve [--port PORT]     # Start JSON-RPC server
narslite status                  # Show status
```

### JSON-RPC Methods
| Method | Params | Returns |
|--------|--------|---------|
| `narslite.query` | `{text, file_context?}` | `{response, hints}` |
| `narslite.feedback` | `{type, suggestion_id}` | `{ok}` |
| `narslite.beliefs` | `{type?}` | `{beliefs: [...]}` |
| `narslite.file_changed` | `{path}` | `{beliefs_updated}` |
| `narslite.status` | `{}` | `{beliefs, rules, feedback}` |

---

## Appendix B: Data Flow Example

```
1. User runs: narslite scan
   → CodeGraph Adapter scans app.py
   → Found: import flask, import requests, # TODO: add error handling

2. Beliefs created:
   → file:app.py imports flask (CODE)
   → file:app.py imports requests (CODE)
   → project uses flask (CODE)
   → file:app.py has_todo "add error handling" (CODE)

3. User asks: "help me add a new endpoint"

4. LLM Bridge builds hints:
   → [context] Project uses: flask, requests
   → [reminder] File has TODO items

5. Prompt sent to LLM with hints embedded

6. User accepts suggestion
   → MERCY Connector records: FeedbackEvent(type="accept")
   → Rule confidence updates
```

---

*End of NarsLite v0.5 Schematic*