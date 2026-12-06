#!/usr/bin/env python3
"""
NarsLite Chat - Conversational coding assistant.

Usage:
    python chat.py                    # Run in current directory
    python chat.py /path/to/project   # Run in specific project

Just talk naturally. It knows your codebase.
"""

import sys
import os
import re
import json
import time
from pathlib import Path
from typing import Optional, List, Tuple

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent))

from data_structures import Belief, BeliefType, BeliefSource, SessionState
from belief_store import BeliefStore
from codegraph_adapter import CodeGraphAdapter
from inference_engine import create_inference_engine
from coding_context import (
    CodingContext, ContextBuilder, MercyControlPolicy, StyleHint,
    FrustrationLevel, ConversationTurn, TaskType
)
from llm_bridge import LLMBridge, LoRAConfig
from validator import CodeValidator, ValidationResult, ValidationSeverity
from churn_tracker import ChurnTracker, StabilityStatus
from persistence import NarsLitePersistence
from concept_grounder import ConceptGrounder, create_concept_grounder


# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

CONFIG = {
    # Update this when your ngrok tunnel changes
    "base_url": " https://percussive-nonperturbable-consuela.ngrok-free.dev",
    "model": "dolphin-12b",
    "max_tokens": 1024,
    "context_window": 8192,
}


# ═══════════════════════════════════════════════════════════════════════════════
# COLORS (works on Windows 10+ and Unix)
# ═══════════════════════════════════════════════════════════════════════════════

class C:
    """ANSI colors for terminal output."""
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN = "\033[96m"
    WHITE = "\033[97m"
    
    @classmethod
    def disable(cls):
        """Disable colors (for pipes/files)."""
        for attr in dir(cls):
            if attr.isupper() and not attr.startswith('_'):
                setattr(cls, attr, "")


# Enable ANSI on Windows
if sys.platform == "win32":
    os.system("")  # Enables ANSI escape codes


# ═══════════════════════════════════════════════════════════════════════════════
# CHAT SESSION
# ═══════════════════════════════════════════════════════════════════════════════

class ChatSession:
    """
    Conversational coding assistant.
    
    Maintains conversation history, project context, and can apply changes.
    """
    
    def __init__(self, project_path: Path):
        self.project_path = project_path.resolve()
        self.history: List[dict] = []  # {"role": "user"|"assistant", "content": "..."}
        self.current_file: Optional[str] = None
        self.last_code_block: Optional[str] = None
        self.last_file_target: Optional[str] = None
        self.turn_count = 0
        self.reject_count = 0
        
        # Initialize stability monitoring
        self.churn_tracker = ChurnTracker(
            churn_threshold=50,       # Warn after 50 changes
            oscillation_threshold=3,  # Flag if same belief changes 3+ times
            window_minutes=5.0
        )
        
        # Initialize NarsLite components
        print(f"{C.DIM}Initializing...{C.RESET}")
        self.belief_store = BeliefStore(churn_tracker=self.churn_tracker)
        self.session = SessionState()
        self.code_adapter = CodeGraphAdapter(self.belief_store, self.project_path)
        self.context_builder = ContextBuilder()
        self.control_policy = MercyControlPolicy()
        
        # Validator for LLM output
        self.validator = CodeValidator(self.belief_store)
        
        # LLM Bridge with Ollama config
        self.llm_config = LoRAConfig(
            base_url=CONFIG["base_url"],
            chat_path="/api/chat",
            completions_path="/api/generate",
            model_name=CONFIG["model"],
            max_tokens=CONFIG["max_tokens"],
            context_window_size=CONFIG["context_window"],
        )
        self.llm = LLMBridge(self.belief_store, self.llm_config, self.session)
        
        # Persistence layer
        self.persistence = NarsLitePersistence(self.project_path)
        
        # Auto-load saved beliefs if available
        if self.persistence.beliefs_exist():
            loaded = self.persistence.load_beliefs(self.belief_store)
            if loaded > 0:
                print(f"{C.DIM}Loaded {loaded} saved beliefs{C.RESET}")
    
    def save_state(self) -> dict:
        """Save beliefs and preferences to disk."""
        result = {
            "beliefs_saved": self.persistence.save_beliefs(self.belief_store),
            "preferences_saved": False
        }
        
        # TODO: When MERCY agent is integrated, save Q-tables too
        # result["preferences_saved"] = self.persistence.save_preferences(
        #     q_human=mercy_agent.Q_human,
        #     q_explore=mercy_agent.Q_explore
        # )
        
        return result
    
    def load_state(self) -> dict:
        """Load beliefs and preferences from disk."""
        result = {"beliefs_loaded": 0, "preferences_loaded": False}
        
        if self.persistence.beliefs_exist():
            result["beliefs_loaded"] = self.persistence.load_beliefs(self.belief_store)
        
        # TODO: When MERCY agent is integrated, load Q-tables too
        # prefs = self.persistence.load_preferences()
        # if prefs:
        #     mercy_agent.Q_human = prefs["q_human"]
        #     result["preferences_loaded"] = True
        
        return result
    
    def clear_state(self) -> dict:
        """Delete saved beliefs and preferences."""
        return self.persistence.clear_all()
    
    def get_persistence_status(self) -> dict:
        """Get status of saved state files."""
        return self.persistence.get_status()
    
    def scan_project(self, force: bool = False) -> dict:
        """Scan project for context."""
        print(f"{C.DIM}Scanning {self.project_path.name}...{C.RESET}", end=" ", flush=True)
        result = self.code_adapter.scan_project(force=force)
        total_beliefs = len(self.belief_store.get_all())
        print(f"{C.GREEN}OK{C.RESET} {result['files_processed']} new files, {total_beliefs} total facts")
        return result
    
    def _get_project_summary(self) -> str:
        """Get a summary of what we know about the project."""
        beliefs = self.belief_store.get_all()
        if not beliefs:
            return ""
        
        # Collect info
        files = set()
        imports = set()
        frameworks = set()
        functions = set()
        classes = set()
        patterns = set()
        todos = []
        errors = []
        
        # NEW: Collect docstrings for semantic understanding
        class_docs = {}  # class_name -> docstring
        function_docs = {}  # func_name -> docstring
        
        for b in beliefs:
            if b.subject.startswith("file:"):
                files.add(b.subject.replace("file:", ""))
            if b.predicate == "imports":
                imports.add(b.object)
            if b.predicate == "uses":
                frameworks.add(b.object)
            if b.predicate == "defines_function":
                functions.add(b.object)
            if b.predicate == "defines_class":
                classes.add(b.object)
            if b.predicate == "has_pattern":
                patterns.add(b.object)
            if b.predicate in ("has_todo", "has_fixme"):
                todos.append(b.object)
            if b.predicate == "has_error":
                errors.append(b.object)
            # Capture docstrings
            if b.predicate == "does":
                if b.subject.startswith("class:"):
                    class_docs[b.subject.replace("class:", "")] = b.object
                elif b.subject.startswith("function:"):
                    function_docs[b.subject.replace("function:", "")] = b.object
        
        lines = []
        if files:
            lines.append(f"- Files: {', '.join(sorted(files)[:15])}" + (f" (+{len(files)-15} more)" if len(files) > 15 else ""))
        if frameworks:
            lines.append(f"- Frameworks: {', '.join(sorted(frameworks))}")
        if patterns:
            lines.append(f"- Patterns: {', '.join(sorted(patterns))}")
        
        # Show classes with their docstrings
        if classes:
            class_list = []
            for c in sorted(classes)[:10]:
                if c in class_docs:
                    class_list.append(f"{c} ({class_docs[c][:50]}...)")
                else:
                    class_list.append(c)
            lines.append(f"- Classes: {', '.join(class_list)}" + (f" (+{len(classes)-10} more)" if len(classes) > 10 else ""))
        
        # Show key functions with docstrings (prioritize documented ones)
        if functions:
            documented = [(f, function_docs.get(f, "")) for f in sorted(functions) if f in function_docs][:8]
            if documented:
                func_list = [f"{f} - {doc[:40]}..." for f, doc in documented]
                lines.append(f"- Key functions:\n    " + "\n    ".join(func_list))
        
        if imports:
            lines.append(f"- Key imports: {', '.join(sorted(imports)[:10])}")
        if todos:
            lines.append(f"- TODOs: {len(todos)} items")
        if errors:
            lines.append(f"- ERRORS: {', '.join(errors[:3])}")
        
        # NEW: Include concept groundings if available
        groundings = []
        for b in beliefs:
            if b.subject.startswith("concept:") and b.predicate == "implements":
                concept = b.subject.replace("concept:", "")
                groundings.append(f"{concept} -> {b.object}")
        
        if groundings:
            lines.append(f"- Concept-to-code mappings:\n    " + "\n    ".join(groundings[:15]))
        
        return "\n".join(lines)
    
    def get_file_content(self, filepath: str, max_lines: int = 100) -> Optional[str]:
        """
        Read a file from multiple locations:
        1. Relative to project directory
        2. Relative to current working directory (where user ran the script)
        3. Absolute path
        """
        candidates = [
            self.project_path / filepath,          # Relative to project
            Path.cwd() / filepath,                 # Relative to cwd (where user ran from)
            Path(filepath),                        # Absolute path or relative to cwd
        ]
        
        # Also try with normalized path (handle Windows vs Unix)
        if '/' in filepath or '\\' in filepath:
            candidates.append(Path(filepath.replace('/', '\\')))
            candidates.append(Path(filepath.replace('\\', '/')))
        
        full_path = None
        for candidate in candidates:
            if candidate.exists() and candidate.is_file():
                full_path = candidate
                break
        
        if full_path is None:
            return None
        
        try:
            content = full_path.read_text(encoding='utf-8', errors='ignore')
            lines = content.split('\n')
            if len(lines) > max_lines:
                return '\n'.join(lines[:max_lines]) + f"\n... ({len(lines) - max_lines} more lines)"
            return content
        except Exception:
            return None
    
    def detect_file_reference(self, text: str) -> Optional[str]:
        """Detect if user is referencing a file."""
        # Common code file extensions
        extensions = r'\.(?:py|js|ts|jsx|tsx|rkt|scm|rb|rs|go|java|c|cpp|h|hpp|cs|php|swift|kt|scala|clj|hs|ml|ex|exs|erl|lua|r|jl|sql|sh|bash|zsh|ps1|yaml|yml|json|toml|xml|html|css|scss|md|txt)'
        
        # Look for file patterns - now supports any common extension
        patterns = [
            rf'(?:in|to|from|at|of|edit|fix|update|modify|look at|check|open|my)\s+[`"\']?([\w\-\.]+{extensions})[`"\']?',
            rf'[`"\']?([\w\-\.]+{extensions})[`"\']?',
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1)
        return None
    
    def detect_line_reference(self, text: str) -> Optional[Tuple[int, int]]:
        """Detect if user is referencing specific lines. Returns (start, end) or None."""
        # Patterns for line references
        patterns = [
            r'lines?\s+(\d+)\s*[-–to]+\s*(\d+)',      # "lines 3-7", "line 3 to 7"
            r'lines?\s+(\d+)\s+(?:and|&)\s+(\d+)',    # "lines 3 and 7"
            r'(?:at|on)\s+lines?\s+(\d+)',            # "at line 5"
            r'lines?\s+(\d+)',                         # "line 5"
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                start = int(match.group(1))
                end = int(match.group(2)) if len(match.groups()) > 1 and match.group(2) else start
                # Add context: 2 lines before and after
                return (max(1, start - 2), end + 2)
        return None
    
    def get_file_lines(self, filepath: str, start: int, end: int) -> Optional[str]:
        """Read specific lines from a file."""
        full_path = self.project_path / filepath
        if not full_path.exists():
            full_path = Path(filepath)
        
        if not full_path.exists():
            return None
        
        try:
            lines = full_path.read_text(encoding='utf-8', errors='ignore').split('\n')
            # Convert to 0-indexed
            start_idx = max(0, start - 1)
            end_idx = min(len(lines), end)
            
            # Format with line numbers
            result = []
            for i, line in enumerate(lines[start_idx:end_idx], start=start):
                result.append(f"{i:4d} | {line}")
            return '\n'.join(result)
        except Exception:
            return None
    
    def extract_code_blocks(self, text: str) -> List[Tuple[str, str]]:
        """Extract code blocks from response. Returns [(language, code), ...]"""
        pattern = r'```(\w*)\n(.*?)```'
        matches = re.findall(pattern, text, re.DOTALL)
        return [(lang or 'python', code.strip()) for lang, code in matches]
    
    def build_context(self, user_message: str) -> CodingContext:
        """Build context for the current turn."""
        # Detect task type from message
        task_type = TaskType.UNKNOWN
        msg_lower = user_message.lower()
        if any(w in msg_lower for w in ['fix', 'bug', 'error', 'broken', 'wrong', 'issue']):
            task_type = TaskType.BUG_FIX
        elif any(w in msg_lower for w in ['add', 'create', 'new', 'implement', 'build']):
            task_type = TaskType.NEW_FEATURE
        elif any(w in msg_lower for w in ['refactor', 'clean', 'improve', 'optimize']):
            task_type = TaskType.REFACTOR
        
        # Detect frustration
        frustration = FrustrationLevel.CALM
        if self.reject_count >= 2:
            frustration = FrustrationLevel.FRUSTRATED
        elif self.reject_count >= 1:
            frustration = FrustrationLevel.IMPATIENT
        
        # Detect conversation turn
        turn = ConversationTurn.FIRST
        if self.turn_count > 0:
            if any(w in msg_lower for w in ['again', 'retry', 'still', 'not working', "doesn't work"]):
                turn = ConversationTurn.RETRY
            elif any(w in msg_lower for w in ['what', 'how', 'explain', 'why', 'mean']):
                turn = ConversationTurn.CLARIFICATION
            else:
                turn = ConversationTurn.FOLLOWUP
        
        return self.context_builder.build_context(
            belief_store=self.belief_store,
            user_query=user_message,
            current_file=self.current_file
        )
    
    def chat(self, user_message: str) -> str:
        """Process a user message and return response."""
        self.turn_count += 1
        
        # Detect file reference
        file_ref = self.detect_file_reference(user_message)
        if file_ref:
            self.current_file = file_ref
            print(f"{C.DIM}[File context: {file_ref}]{C.RESET}")
        
        # Detect line reference and auto-read
        line_content = None
        line_ref = self.detect_line_reference(user_message)
        if line_ref and self.current_file:
            start, end = line_ref
            line_content = self.get_file_lines(self.current_file, start, end)
            if line_content:
                print(f"{C.DIM}[Reading {self.current_file} lines {start}-{end}...]{C.RESET}")
        
        # Add to history
        self.history.append({"role": "user", "content": user_message})
        
        # Build context
        context = self.build_context(user_message)
        
        # Get file content if we have a current file
        code_snippet = None
        if self.current_file:
            # If user referenced specific lines, use those (they're already formatted)
            if line_content:
                code_snippet = f"=== {self.current_file} (lines {line_ref[0]}-{line_ref[1]}) ===\n{line_content}"
            # Otherwise, use more lines if they're asking about the file specifically
            elif file_ref or any(w in user_message.lower() for w in ['add', 'modify', 'show me', 'what is', 'how does']):
                code_snippet = self.get_file_content(self.current_file, max_lines=150)
            else:
                code_snippet = self.get_file_content(self.current_file, max_lines=50)
        
        # Build and send prompt
        system, user = self.llm.build_prompt(
            user_query=user_message,
            context=context,
            current_file=self.current_file,
            code_snippet=code_snippet,
            mercy_confidence=0.5,
            style_hint=StyleHint.NEUTRAL
        )
        
        # CRITICAL: Inject project knowledge into system prompt
        # This tells the LLM it HAS context about the project
        project_summary = self._get_project_summary()
        if project_summary:
            system = f"""{system}

IMPORTANT: You have been given context about the user's project. You scanned their codebase and know:
{project_summary}

Use this knowledge to give project-specific answers. Reference actual files, functions, and patterns from their codebase."""
        
        # Add conversation history to user prompt (last 4 turns)
        if len(self.history) > 1:
            history_text = "\n\n### Previous conversation:\n"
            for msg in self.history[-5:-1]:  # Last 4 messages before current
                role = "User" if msg["role"] == "user" else "Assistant"
                # Truncate long messages
                content = msg["content"][:500] + "..." if len(msg["content"]) > 500 else msg["content"]
                history_text += f"{role}: {content}\n\n"
            user = history_text + user
        
        # Call LLM
        print(f"{C.DIM}[Thinking...]{C.RESET}", end=" ", flush=True)
        start = time.time()
        response, meta = self.llm.complete(system, user)
        elapsed = time.time() - start
        print(f"{C.DIM}({elapsed:.1f}s){C.RESET}")
        
        # Check for errors
        if response.startswith("[ERROR:"):
            return f"{C.RED}Connection error. Is the Colab notebook running?{C.RESET}\n{response}"
        
        # Add to history
        self.history.append({"role": "assistant", "content": response})
        
        # Extract code blocks for potential application
        code_blocks = self.extract_code_blocks(response)
        if code_blocks:
            self.last_code_block = code_blocks[-1][1]  # Last code block
            if self.current_file:
                self.last_file_target = self.current_file
            
            # Auto-validate the generated code
            result = self.validator.validate(self.last_code_block)
            if not result.is_valid:
                print(f"\n{C.YELLOW}[Validator]{C.RESET} Found {result.error_count} issue(s):")
                for issue in result.issues[:3]:  # Show first 3
                    print(f"  {C.RED}Line {issue.line}:{C.RESET} {issue.message}")
                    if issue.suggestion:
                        print(f"           {C.DIM}{issue.suggestion}{C.RESET}")
        
        return response
    
    def apply_last_code(self) -> bool:
        """Apply the last code block to the target file."""
        if not self.last_code_block or not self.last_file_target:
            print(f"{C.YELLOW}No code to apply.{C.RESET}")
            return False
        
        filepath = self.project_path / self.last_file_target
        
        print(f"{C.YELLOW}Apply to {self.last_file_target}?{C.RESET}")
        
        # Show preview
        preview_lines = self.last_code_block.split('\n')[:5]
        print(f"{C.DIM}Preview: {chr(10).join(preview_lines)}... ({len(preview_lines)} lines total){C.RESET}")
        
        print(f"{C.DIM}(This will OVERWRITE the file){C.RESET}")
        confirm = input(f"{C.BOLD}Confirm (y/n): {C.RESET}").strip().lower()
        
        if confirm == 'y':
            try:
                filepath.write_text(self.last_code_block, encoding='utf-8')
                print(f"{C.GREEN}OK - Applied to {self.last_file_target}{C.RESET}")
                # Invalidate cache so next scan picks up changes
                self.code_adapter.invalidate_file(str(filepath))
                return True
            except Exception as e:
                print(f"{C.RED}Error: {e}{C.RESET}")
                return False
        else:
            print(f"{C.DIM}Cancelled.{C.RESET}")
            return False
    
    def reject_last(self):
        """Record a rejection (trains MERCY over time)."""
        self.reject_count += 1
        print(f"{C.DIM}Noted. I'll try a different approach.{C.RESET}")
    
    def show_status(self):
        """Show current session status."""
        print(f"\n{C.BOLD}Session Status{C.RESET}")
        print(f"  Project: {self.project_path}")
        print(f"  Beliefs: {len(self.belief_store.get_all())}")
        print(f"  Current file: {self.current_file or '(none)'}")
        print(f"  Conversation turns: {self.turn_count}")
        print(f"  LLM: {self.llm_config.model_name} @ {self.llm_config.base_url}")
        print()
    
    def show_stability(self):
        """Show system stability report."""
        report = self.churn_tracker.get_stability_report()
        stats = report.current_stats
        
        # Status color
        status_colors = {
            StabilityStatus.STABLE: C.GREEN,
            StabilityStatus.LEARNING: C.YELLOW,
            StabilityStatus.UNSTABLE: C.RED,
            StabilityStatus.OSCILLATING: C.MAGENTA
        }
        color = status_colors.get(report.status, C.WHITE)
        
        print(f"\n{C.BOLD}Stability Report{C.RESET}")
        print(f"  Status: {color}{report.status.name}{C.RESET}")
        print(f"  Churn rate: {report.churn_rate:.1f} changes/min")
        print()
        print(f"  {C.DIM}This session:{C.RESET}")
        print(f"    Added: {stats.beliefs_added}")
        print(f"    Updated: {stats.beliefs_updated}")
        print(f"    Removed: {stats.beliefs_removed}")
        print(f"    Conflicts: {stats.conflicts_resolved}")
        
        if report.oscillation_count > 0:
            print(f"\n  {C.YELLOW}Oscillating beliefs:{C.RESET}")
            for key, count in report.top_churning_keys[:3]:
                print(f"    {key}: {count} changes")
        
        print(f"\n  {C.DIM}{report.recommendation}{C.RESET}")
        print()


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN LOOP
# ═══════════════════════════════════════════════════════════════════════════════

def print_welcome():
    """Print welcome message."""
    print()
    print(f"{C.BOLD}{C.CYAN}+------------------------------------------+{C.RESET}")
    print(f"{C.BOLD}{C.CYAN}|       NarsLite - Coding Assistant        |{C.RESET}")
    print(f"{C.BOLD}{C.CYAN}+------------------------------------------+{C.RESET}")
    print()
    print(f"  {C.DIM}Commands:{C.RESET}")
    print(f"    {C.YELLOW}/scan{C.RESET}      - Rescan project for code facts")
    print(f"    {C.YELLOW}/beliefs{C.RESET}   - Show what I know about your project")
    print(f"    {C.YELLOW}/file X{C.RESET}    - Set current file (supports spaces: /file my doc.txt)")
    print(f"    {C.YELLOW}/read X{C.RESET}    - Read file (from project, cwd, or absolute path)")
    print(f"    {C.YELLOW}/apply{C.RESET}     - Apply last code block to file")
    print(f"    {C.YELLOW}/reject{C.RESET}    - Reject last suggestion")
    print(f"    {C.YELLOW}/validate{C.RESET}   - Check last code for hallucinations")
    print(f"    {C.YELLOW}/ground X{C.RESET}   - Ground spec doc X against codebase (concept-to-code mapping)")
    print(f"    {C.YELLOW}/groundings{C.RESET} - Show current concept-to-code mappings")
    print(f"    {C.YELLOW}/unground{C.RESET}   - Clear all concept-to-code mappings")
    print(f"    {C.YELLOW}/stability{C.RESET}  - Show system stability report")
    print(f"    {C.YELLOW}/status{C.RESET}    - Show session status")
    print(f"    {C.YELLOW}/save{C.RESET}      - Save beliefs to disk (persists across sessions)")
    print(f"    {C.YELLOW}/load{C.RESET}      - Load saved beliefs from disk")
    print(f"    {C.YELLOW}/clear{C.RESET}     - Delete saved beliefs/preferences files")
    print(f"    {C.YELLOW}/quit{C.RESET}      - Exit")
    print()
    print(f"  {C.DIM}Or just type naturally to chat about your code.{C.RESET}")
    print()


def main():
    # Get project path
    if len(sys.argv) > 1:
        project_path = Path(sys.argv[1])
    else:
        project_path = Path.cwd()
    
    if not project_path.exists():
        print(f"{C.RED}Error: {project_path} does not exist{C.RESET}")
        sys.exit(1)
    
    print_welcome()
    
    # Initialize session
    try:
        session = ChatSession(project_path)
    except Exception as e:
        print(f"{C.RED}Failed to initialize: {e}{C.RESET}")
        sys.exit(1)
    
    # Initial scan
    session.scan_project()
    print()
    
    # Detect if running interactively or via pipe
    is_interactive = sys.stdin.isatty()
    pending_lines = []  # For accumulating multi-line piped input
    
    # Main loop
    while True:
        try:
            # Get input
            if is_interactive:
                user_input = input(f"{C.GREEN}You:{C.RESET} ").strip()
            else:
                # Piped input: accumulate lines until command or blank
                raw_line = sys.stdin.readline()
                if not raw_line:  # EOF
                    break
                line = raw_line.strip()
                
                # Commands execute immediately
                if line.startswith('/'):
                    user_input = line
                # Empty line triggers accumulated message
                elif not line and pending_lines:
                    user_input = ' '.join(pending_lines)
                    pending_lines = []
                # Accumulate non-empty, non-command lines
                elif line:
                    pending_lines.append(line)
                    print(f"{C.GREEN}You:{C.RESET} {C.DIM}(buffering...){C.RESET}")
                    continue
                else:
                    continue
            
            if not user_input:
                continue
            
            # Handle commands
            if user_input.startswith('/'):
                # Parse command - handle quoted arguments for filenames with spaces
                cmd_text = user_input[1:]
                
                # Check for quoted filename: /file "my file.txt" or /file 'my file.txt'
                quoted_match = re.match(r'(\w+)\s+["\'](.+?)["\']', cmd_text)
                if quoted_match:
                    cmd_name = quoted_match.group(1).lower()
                    cmd_args = [quoted_match.group(2)]  # Preserve original case for filename
                else:
                    # Standard split - but keep filename case for args
                    parts = cmd_text.split(None, 1)  # Split into max 2 parts
                    cmd_name = parts[0].lower() if parts else ""
                    # For file-related commands, preserve case and don't split further
                    if cmd_name in ('file', 'read', 'ground') and len(parts) > 1:
                        cmd_args = parts[1]  # Keep entire rest as single string
                    else:
                        cmd_args = parts[1].split() if len(parts) > 1 else []
                
                if cmd_name in ('quit', 'exit', 'q'):
                    print(f"\n{C.CYAN}Goodbye!{C.RESET}\n")
                    break
                
                elif cmd_name == 'apply':
                    session.apply_last_code()
                
                elif cmd_name == 'reject':
                    session.reject_last()
                
                elif cmd_name == 'scan':
                    # Force rescan to pick up any changes
                    session.scan_project(force=True)
                
                elif cmd_name == 'beliefs':
                    summary = session._get_project_summary()
                    if summary:
                        print(f"\n{C.BOLD}Project Knowledge:{C.RESET}")
                        print(summary)
                        print()
                    else:
                        print(f"{C.YELLOW}No beliefs yet. Run /scan first.{C.RESET}")
                
                elif cmd_name == 'file' and cmd_args:
                    # cmd_args is the full filename string (already combined by parser)
                    session.current_file = cmd_args.strip()
                    # Verify file exists
                    content = session.get_file_content(session.current_file, max_lines=1)
                    if content is not None:
                        print(f"{C.GREEN}Current file: {session.current_file}{C.RESET}")
                    else:
                        print(f"{C.YELLOW}Warning: File not found, but set anyway: {session.current_file}{C.RESET}")
                        print(f"{C.DIM}  Searched in: project dir, cwd, absolute path{C.RESET}")

                elif cmd_name == 'read':
                    # Read and show file content (args already combined by parser)
                    file_to_read = cmd_args.strip() if cmd_args else session.current_file
                    if not file_to_read:
                        print(f"{C.YELLOW}Usage: /read <filename> or set file with /file first{C.RESET}")
                    else:
                        content = session.get_file_content(file_to_read, max_lines=150)
                        if content:
                            print(f"\n{C.BOLD}=== {file_to_read} ==={C.RESET}")
                            # Handle unicode safely on Windows
                            safe_content = content.encode('ascii', errors='replace').decode('ascii')
                            print(safe_content)
                            print()
                        else:
                            print(f"{C.RED}Could not read: {file_to_read}{C.RESET}")
                            print(f"{C.DIM}  Searched: project dir, current dir, absolute{C.RESET}")
                
                elif cmd_name == 'status':
                    session.show_status()
                
                elif cmd_name == 'stability':
                    session.show_stability()
                
                elif cmd_name == 'validate':
                    # Validate the last code block
                    if session.last_code_block:
                        is_valid, msg = session.validator.validate_and_format(session.last_code_block)
                        if is_valid:
                            print(f"{C.GREEN}{msg}{C.RESET}")
                        else:
                            print(f"{C.RED}{msg}{C.RESET}")
                    else:
                        print(f"{C.YELLOW}No code block to validate.{C.RESET}")
                
                elif cmd_name == 'ground':
                    # Ground a specification document against codebase
                    if not cmd_args:
                        print(f"{C.YELLOW}Usage: /ground <path_to_spec.txt>{C.RESET}")
                        print(f"{C.DIM}  Example: /ground Plans/grounding.txt{C.RESET}")
                        print(f"{C.DIM}  Example: /ground MercyAndNars/Plans/MERCY_V4_Complete.txt{C.RESET}")
                    else:
                        doc_path = cmd_args.strip()  # cmd_args is now a string
                        # Try to resolve path with multiple strategies
                        full_path = Path(doc_path)

                        # Strategy 1: Absolute path
                        if full_path.is_absolute() and full_path.exists():
                            pass  # Found it
                        else:
                            # Strategy 2: Relative to project root
                            candidate = project_path / doc_path
                            if candidate.exists():
                                full_path = candidate
                            else:
                                # Strategy 3: Relative to chat.py location (MercyAndNars dir)
                                script_dir = Path(__file__).parent
                                candidate = script_dir / doc_path
                                if candidate.exists():
                                    full_path = candidate
                                else:
                                    # Strategy 4: Relative to cwd
                                    candidate = Path.cwd() / doc_path
                                    if candidate.exists():
                                        full_path = candidate
                                    else:
                                        # Strategy 5: Try with .txt extension
                                        if not doc_path.endswith('.txt'):
                                            for base in [project_path, script_dir, Path.cwd()]:
                                                candidate = base / (doc_path + '.txt')
                                                if candidate.exists():
                                                    full_path = candidate
                                                    break

                        if not full_path.exists():
                            print(f"{C.RED}File not found: {doc_path}{C.RESET}")
                            print(f"{C.DIM}  Searched in:{C.RESET}")
                            print(f"{C.DIM}    - Project: {project_path}{C.RESET}")
                            print(f"{C.DIM}    - Script dir: {Path(__file__).parent}{C.RESET}")
                            print(f"{C.DIM}    - CWD: {Path.cwd()}{C.RESET}")
                        else:
                            print(f"{C.DIM}[Grounding {full_path.name} against codebase...]{C.RESET}")

                            # DEBUG: Check belief store before
                            before_count = len(list(session.belief_store.query(predicate='implements')))
                            print(f"{C.DIM}[DEBUG: belief_store has {before_count} 'implements' beliefs before grounding]{C.RESET}")

                            grounder = create_concept_grounder(session.belief_store)
                            report = grounder.ground_document(str(full_path))
                            grounder.print_report(report, verbose=True)

                            # Store groundings as beliefs
                            if report.matches:
                                stored = grounder.store_groundings(report, min_score=0.5)
                                print(f"{C.GREEN}Stored {stored} concept-to-code mappings as beliefs{C.RESET}")

                                # DEBUG: Check belief store after
                                after_count = len(list(session.belief_store.query(predicate='implements')))
                                print(f"{C.DIM}[DEBUG: belief_store has {after_count} 'implements' beliefs after grounding]{C.RESET}")
                                print(f"{C.DIM}[DEBUG: grounder.store has {len(list(grounder.store.query(predicate='implements')))} 'implements' beliefs]{C.RESET}")

                                # Check if they're the same object
                                print(f"{C.DIM}[DEBUG: session.belief_store is grounder.store? {session.belief_store is grounder.store}]{C.RESET}")

                                # Check raw storage
                                total_beliefs = len(session.belief_store.beliefs)
                                print(f"{C.DIM}[DEBUG: Total beliefs in store.beliefs dict: {total_beliefs}]{C.RESET}")

                                # Check indices
                                implements_in_index = len(session.belief_store.by_predicate.get('implements', set()))
                                print(f"{C.DIM}[DEBUG: 'implements' keys in by_predicate index: {implements_in_index}]{C.RESET}")

                                # Sample a few beliefs
                                if total_beliefs > 0:
                                    sample = list(session.belief_store.beliefs.values())[:3]
                                    for b in sample:
                                        print(f"{C.DIM}[DEBUG SAMPLE] {b.subject} {b.predicate} {b.object}{C.RESET}")
                
                elif cmd_name == 'groundings':
                    # Show current concept-to-code mappings
                    groundings = list(session.belief_store.query(predicate='implements'))
                    groundings = [g for g in groundings if g.subject.startswith('concept:')]

                    # DEBUG: Show all beliefs with 'implements' predicate
                    all_implements = list(session.belief_store.query(predicate='implements'))
                    print(f"{C.DIM}[DEBUG: Found {len(all_implements)} beliefs with predicate='implements']{C.RESET}")
                    print(f"{C.DIM}[DEBUG: {len(groundings)} start with 'concept:']{C.RESET}")
                    if len(all_implements) > 0 and len(all_implements) <= 5:
                        for b in all_implements:
                            print(f"{C.DIM}  - {b.subject} {b.predicate} {b.object}{C.RESET}")

                    if not groundings:
                        print(f"{C.YELLOW}No concept-to-code mappings. Run /ground <spec.txt> first.{C.RESET}")
                    else:
                        # Sort by confidence
                        groundings.sort(key=lambda b: b.confidence, reverse=True)
                        print(f"\n{C.CYAN}Concept-to-Code Mappings ({len(groundings)} total):{C.RESET}")
                        print(f"{C.DIM}{'='*50}{C.RESET}")
                        for g in groundings[:30]:
                            concept = g.subject.replace('concept:', '')
                            # Handle Unicode safely
                            try:
                                safe_concept = concept.encode('ascii', 'replace').decode()
                            except:
                                safe_concept = concept
                            conf_bar = '█' * int(g.confidence * 10) + '░' * (10 - int(g.confidence * 10))
                            print(f"  {safe_concept}")
                            print(f"    -> {g.object} [{conf_bar}] {g.confidence:.2f}")
                        if len(groundings) > 30:
                            print(f"{C.DIM}  ... and {len(groundings) - 30} more{C.RESET}")
                
                elif cmd_name == 'unground':
                    # Clear all concept-to-code mappings
                    groundings = list(session.belief_store.query(predicate='implements'))
                    groundings = [g for g in groundings if g.subject.startswith('concept:')]
                    
                    if not groundings:
                        print(f"{C.YELLOW}No concept-to-code mappings to clear.{C.RESET}")
                    else:
                        count = len(groundings)
                        # Remove each grounding belief
                        for g in groundings:
                            session.belief_store.remove(g.key())
                        print(f"{C.GREEN}Cleared {count} concept-to-code mappings.{C.RESET}")
                
                elif cmd_name == 'save':
                    # Save beliefs (and preferences when available) to disk
                    result = session.save_state()
                    print(f"{C.GREEN}Saved {result['beliefs_saved']} beliefs to beliefs.json{C.RESET}")
                    status = session.get_persistence_status()
                    if status['beliefs']:
                        print(f"{C.DIM}  Path: {status['beliefs']['path']}{C.RESET}")
                
                elif cmd_name == 'load':
                    # Load saved beliefs from disk
                    result = session.load_state()
                    if result['beliefs_loaded'] > 0:
                        print(f"{C.GREEN}Loaded {result['beliefs_loaded']} beliefs from beliefs.json{C.RESET}")
                    else:
                        print(f"{C.YELLOW}No saved beliefs found (run /save first){C.RESET}")
                
                elif cmd_name == 'clear':
                    # Delete saved state files (with confirmation)
                    status = session.get_persistence_status()
                    has_files = status['beliefs'] or status['preferences']
                    
                    if not has_files:
                        print(f"{C.YELLOW}No saved files to clear.{C.RESET}")
                    else:
                        # Show what will be deleted
                        if status['beliefs']:
                            print(f"  beliefs.json: {status['beliefs']['count']} beliefs")
                        if status['preferences']:
                            print(f"  preferences.json: {status['preferences']['n_states']}x{status['preferences']['n_actions']} Q-table")
                        
                        # Ask for confirmation in interactive mode
                        if is_interactive:
                            confirm = input(f"{C.YELLOW}Delete these files? (y/N): {C.RESET}").strip().lower()
                            if confirm != 'y':
                                print(f"{C.DIM}Cancelled.{C.RESET}")
                                continue
                        
                        result = session.clear_state()
                        deleted = []
                        if result['beliefs_deleted']:
                            deleted.append('beliefs.json')
                        if result['preferences_deleted']:
                            deleted.append('preferences.json')
                        
                        if deleted:
                            print(f"{C.GREEN}Deleted: {', '.join(deleted)}{C.RESET}")
                        else:
                            print(f"{C.DIM}Nothing to delete.{C.RESET}")
                
                elif cmd_name == 'help':
                    print_welcome()
                
                else:
                    print(f"{C.YELLOW}Unknown command: {cmd_name}{C.RESET}")
                
                continue
            
            # Regular chat
            print()
            response = session.chat(user_input)
            print()
            print(f"{C.BLUE}Assistant:{C.RESET}")
            print(response)
            print()
            
        except KeyboardInterrupt:
            print(f"\n\n{C.CYAN}Goodbye!{C.RESET}\n")
            break
        except EOFError:
            # Process any pending piped input before exit
            if pending_lines:
                user_input = ' '.join(pending_lines)
                pending_lines = []
                response = session.chat(user_input)
                print(f"\n{C.BLUE}Assistant:{C.RESET}")
                print(response)
            break
        except Exception as e:
            print(f"{C.RED}Error: {e}{C.RESET}")
            import traceback
            traceback.print_exc()


if __name__ == "__main__":
    main()
