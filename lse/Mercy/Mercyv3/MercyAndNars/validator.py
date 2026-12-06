"""
Validator - The Hallucination Compiler.

Parses LLM-generated code and validates it against known facts
in the BeliefStore. Catches invalid function calls, unknown arguments,
and other "plausible but wrong" code before it reaches the user.

Based on Chapter 6 of the Mathematical Architecture:
- Treat function signatures as logical premises (P → Q)
- If Output O contains argument z ∉ {valid_args}, then O is False
"""

import ast
import re
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Set, Tuple
from enum import Enum, auto

from belief_store import BeliefStore
from data_structures import Belief


class ValidationSeverity(Enum):
    """How serious is the validation issue?"""
    ERROR = auto()    # Definitely wrong (unknown function, wrong arg count)
    WARNING = auto()  # Possibly wrong (unknown arg name, unusual usage)
    INFO = auto()     # Note (deprecated usage, style suggestion)


@dataclass
class ValidationIssue:
    """A single validation problem found in the code."""
    severity: ValidationSeverity
    line: int
    column: int
    message: str
    suggestion: Optional[str] = None  # "Did you mean X?"
    function_name: Optional[str] = None
    invalid_arg: Optional[str] = None


@dataclass
class ValidationResult:
    """Complete validation result for a code block."""
    is_valid: bool
    issues: List[ValidationIssue] = field(default_factory=list)
    functions_checked: int = 0
    functions_unknown: int = 0  # Couldn't validate (no signature in BeliefStore)
    
    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == ValidationSeverity.ERROR)
    
    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == ValidationSeverity.WARNING)
    
    def to_feedback(self) -> str:
        """Format issues as feedback for the LLM."""
        if not self.issues:
            return ""
        
        lines = ["VALIDATION ERRORS:"]
        for issue in self.issues:
            prefix = "ERROR" if issue.severity == ValidationSeverity.ERROR else "WARNING"
            lines.append(f"  [{prefix}] Line {issue.line}: {issue.message}")
            if issue.suggestion:
                lines.append(f"           Suggestion: {issue.suggestion}")
        
        return "\n".join(lines)


def clean_code_wrapper(code: str) -> str:
    """
    Strip shell wrapper syntax from code before validation.
    
    Handles:
    - PowerShell here-strings: @" ... "@
    - Bash here-docs: << 'EOF' ... EOF
    - Triple-backtick markdown: ```python ... ```
    - Leading/trailing whitespace
    """
    cleaned = code.strip()
    
    # PowerShell here-string: @" at start, "@ at end
    if cleaned.startswith('@"'):
        cleaned = cleaned[2:].lstrip('\n')
    if cleaned.endswith('"@'):
        cleaned = cleaned[:-2].rstrip('\n')
    
    # Also handle @' ... '@ variant
    if cleaned.startswith("@'"):
        cleaned = cleaned[2:].lstrip('\n')
    if cleaned.endswith("'@"):
        cleaned = cleaned[:-2].rstrip('\n')
    
    # Bash here-doc markers (common patterns)
    # << 'EOF', << EOF, <<'PYTHON', etc.
    heredoc_start = re.match(r"<<\s*['\"]?(\w+)['\"]?\s*\n", cleaned)
    if heredoc_start:
        marker = heredoc_start.group(1)
        cleaned = cleaned[heredoc_start.end():]
        # Remove trailing marker
        if cleaned.strip().endswith(marker):
            cleaned = cleaned[:cleaned.rfind(marker)].rstrip('\n')
    
    # Markdown code fences: ```python ... ```
    if cleaned.startswith('```'):
        lines = cleaned.split('\n')
        # Remove first line (```python or ```)
        if lines:
            lines = lines[1:]
        # Remove last line if it's just ```
        if lines and lines[-1].strip() == '```':
            lines = lines[:-1]
        cleaned = '\n'.join(lines)
    
    return cleaned.strip()


class CodeValidator:
    """
    Validates LLM-generated code against the BeliefStore's known facts.
    
    Usage:
        validator = CodeValidator(belief_store)
        result = validator.validate(generated_code)
        
        if not result.is_valid:
            # Reject and ask LLM to correct
            correction_prompt = result.to_feedback()
    """
    
    def __init__(self, belief_store: BeliefStore):
        self.belief_store = belief_store
        self._signature_cache: Dict[str, Dict[str, Set[str]]] = {}
        self._rebuild_cache()
    
    def _rebuild_cache(self):
        """
        Build lookup cache from BeliefStore.
        
        Cache structure:
        {
            "function_name": {
                "params": {"param1", "param2", ...},
                "required": {"param1"},
                "accepts_kwargs": True/False
            }
        }
        """
        self._signature_cache.clear()
        
        # Find all "accepts" beliefs (functions and classes)
        for belief in self.belief_store.get_all():
            if belief.predicate != "accepts":
                continue
                
            # Handle both function:X and class:X
            if belief.subject.startswith("function:"):
                name = belief.subject.replace("function:", "")
            elif belief.subject.startswith("class:"):
                name = belief.subject.replace("class:", "")
            else:
                continue
            
            params_str = belief.object
            
            # Parse the signature string
            params = set()
            accepts_kwargs = False
            accepts_args = False
            
            for part in params_str.split(","):
                part = part.strip()
                if not part:
                    continue
                if part == "**kwargs":
                    accepts_kwargs = True
                elif part == "*args":
                    accepts_args = True
                else:
                    # Remove default value if present
                    param_name = part.split("=")[0].strip()
                    # Skip self/cls
                    if param_name not in ("self", "cls"):
                        params.add(param_name)
            
            self._signature_cache[name] = {
                "params": params,
                "accepts_kwargs": accepts_kwargs,
                "accepts_args": accepts_args
            }
    
    def validate(self, code: str, context_file: Optional[str] = None) -> ValidationResult:
        """
        Validate a code snippet.
        
        Args:
            code: The Python code to validate
            context_file: Optional file path for context (used to check local functions)
        
        Returns:
            ValidationResult with any issues found
        """
        result = ValidationResult(is_valid=True)
        
        # Clean shell wrapper syntax before parsing
        code = clean_code_wrapper(code)
        
        # If code is empty after cleaning, nothing to validate
        if not code.strip():
            return result
        
        # Try to parse the code
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            result.is_valid = False
            result.issues.append(ValidationIssue(
                severity=ValidationSeverity.ERROR,
                line=e.lineno or 1,
                column=e.offset or 0,
                message=f"Syntax error: {e.msg}"
            ))
            return result
        
        # Refresh cache before validation
        self._rebuild_cache()
        
        # Walk AST and check all function calls
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                self._validate_call(node, result)
        
        return result
    
    def _validate_call(self, node: ast.Call, result: ValidationResult):
        """Validate a single function call node."""
        # Get the function name
        func_name = self._get_call_name(node)
        if not func_name:
            return  # Can't determine name (complex expression)
        
        result.functions_checked += 1
        
        # Look up signature
        if func_name not in self._signature_cache:
            # Unknown function - can't validate
            result.functions_unknown += 1
            return
        
        sig = self._signature_cache[func_name]
        valid_params = sig["params"]
        accepts_kwargs = sig["accepts_kwargs"]
        
        # Check keyword arguments
        for keyword in node.keywords:
            if keyword.arg is None:
                # **kwargs unpacking - skip
                continue
            
            arg_name = keyword.arg
            
            if arg_name not in valid_params and not accepts_kwargs:
                result.is_valid = False
                
                # Try to find a close match for suggestion
                suggestion = self._find_similar(arg_name, valid_params)
                
                result.issues.append(ValidationIssue(
                    severity=ValidationSeverity.ERROR,
                    line=node.lineno,
                    column=node.col_offset,
                    message=f"'{func_name}' does not accept argument '{arg_name}'",
                    suggestion=f"Did you mean '{suggestion}'?" if suggestion else f"Valid args: {', '.join(sorted(valid_params))}",
                    function_name=func_name,
                    invalid_arg=arg_name
                ))
    
    def _get_call_name(self, node: ast.Call) -> Optional[str]:
        """Extract function name from a Call node."""
        func = node.func
        
        if isinstance(func, ast.Name):
            # Simple call: foo()
            return func.id
        elif isinstance(func, ast.Attribute):
            # Method call: obj.method() - just get method name
            return func.attr
        else:
            # Complex expression - can't easily determine
            return None
    
    def _find_similar(self, name: str, valid_names: Set[str], threshold: int = 2) -> Optional[str]:
        """Find a similar name using Levenshtein distance."""
        if not valid_names:
            return None
        
        best_match = None
        best_distance = threshold + 1
        
        for valid in valid_names:
            dist = self._levenshtein(name.lower(), valid.lower())
            if dist < best_distance:
                best_distance = dist
                best_match = valid
        
        return best_match if best_distance <= threshold else None
    
    @staticmethod
    def _levenshtein(s1: str, s2: str) -> int:
        """Compute Levenshtein distance between two strings."""
        if len(s1) < len(s2):
            return CodeValidator._levenshtein(s2, s1)
        
        if len(s2) == 0:
            return len(s1)
        
        previous_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        
        return previous_row[-1]
    
    def validate_and_format(self, code: str) -> Tuple[bool, str]:
        """
        Validate code and return a formatted error message.
        
        Returns:
            (is_valid, message) tuple
        """
        result = self.validate(code)
        
        if result.is_valid:
            return True, f"OK: Validated {result.functions_checked} calls ({result.functions_unknown} unknown)"
        else:
            return False, result.to_feedback()

