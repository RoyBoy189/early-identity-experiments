"""
Validator - The Hallucination Compiler.

Parses LLM-generated code and validates it against known facts
in the BeliefStore. Catches invalid function calls, unknown arguments,
and other "plausible but wrong" code before it reaches the user.

Strategy 1 (Trust but Verify): Falls back to LSP when function is unknown,
creates temporary beliefs for LSP-confirmed functions, and dampens severity
for wildcard imports.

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
from data_structures import Belief, BeliefSource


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
    functions_lsp_verified: int = 0  # Strategy 1: Verified via LSP fallback
    wildcard_imports: int = 0  # Strategy 1: Wildcard imports detected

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

    Strategy 1 (Trust but Verify): Falls back to LSP when function is unknown.

    Usage:
        validator = CodeValidator(belief_store, lsp_client=eyes.lsp_client)
        result = validator.validate(generated_code)

        if not result.is_valid:
            # Reject and ask LLM to correct
            correction_prompt = result.to_feedback()
    """

    def __init__(self, belief_store: BeliefStore, lsp_client=None):
        """
        Args:
            belief_store: BeliefStore with known function signatures
            lsp_client: Optional LSP client for fallback verification (Strategy 1)
        """
        self.belief_store = belief_store
        self.lsp_client = lsp_client
        self._signature_cache: Dict[str, Dict[str, Set[str]]] = {}
        self._lsp_temp_beliefs: Dict[str, Belief] = {}  # Strategy 1: Temporary LSP-discovered beliefs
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

        # Strategy 1: Detect wildcard imports (dampens error severity)
        wildcard_imports = self._detect_wildcard_imports(tree)
        result.wildcard_imports = len(wildcard_imports)

        # Walk AST and check all function calls
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                self._validate_call(node, result, context_file, has_wildcard=len(wildcard_imports) > 0)

        return result
    
    def _validate_call(self, node: ast.Call, result: ValidationResult, context_file: Optional[str] = None, has_wildcard: bool = False):
        """
        Validate a single function call node.

        Strategy 1: Falls back to LSP if function is unknown, dampens severity if wildcard imports present.
        """
        # Get the function name
        func_name = self._get_call_name(node)
        if not func_name:
            return  # Can't determine name (complex expression)

        result.functions_checked += 1

        # Look up signature (check both main cache and LSP temp cache)
        if func_name not in self._signature_cache:
            # Unknown function - Strategy 1: Try LSP fallback
            if self.lsp_client and context_file:
                lsp_sig = self._query_lsp_for_signature(func_name, context_file)
                if lsp_sig:
                    # LSP confirmed function exists - create temporary belief
                    self._add_temporary_belief(func_name, lsp_sig)
                    result.functions_lsp_verified += 1
                    sig = lsp_sig
                else:
                    # LSP couldn't find it either - unknown function
                    result.functions_unknown += 1
                    return
            else:
                # No LSP available - unknown function
                result.functions_unknown += 1
                return
        else:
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
                # Strategy 1: Dampen severity if wildcard imports present
                severity = ValidationSeverity.WARNING if has_wildcard else ValidationSeverity.ERROR

                if severity == ValidationSeverity.ERROR:
                    result.is_valid = False

                # Try to find a close match for suggestion
                suggestion = self._find_similar(arg_name, valid_params)

                result.issues.append(ValidationIssue(
                    severity=severity,
                    line=node.lineno,
                    column=node.col_offset,
                    message=f"'{func_name}' does not accept argument '{arg_name}'" +
                           (" (dampened to WARNING due to wildcard import)" if has_wildcard else ""),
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
    
    def _detect_wildcard_imports(self, tree: ast.AST) -> List[str]:
        """
        Detect wildcard imports (from X import *).

        Strategy 1: Used to dampen error severity since wildcard imports
        can introduce unknown symbols.

        Args:
            tree: AST tree to scan

        Returns:
            List of module names with wildcard imports
        """
        wildcard_imports = []

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name == '*':
                        module_name = node.module or ''
                        wildcard_imports.append(module_name)

        return wildcard_imports

    def _query_lsp_for_signature(self, func_name: str, context_file: str) -> Optional[Dict[str, Set[str]]]:
        """
        Query LSP for function signature.

        Strategy 1: Fallback when function is unknown in BeliefStore.

        Args:
            func_name: Function name to query
            context_file: File path for context

        Returns:
            Signature dict if found, None otherwise
        """
        if not self.lsp_client or not hasattr(self.lsp_client, 'get_symbols'):
            return None

        try:
            # Query LSP for symbols (this is a synchronous wrapper)
            # Real LSP client would use async, but eyes.py has placeholder
            # For now, return None (placeholder implementation)
            # Real implementation would:
            # 1. Call lsp_client.get_symbols(context_file)
            # 2. Find symbol matching func_name
            # 3. Extract parameter names
            # 4. Return {"params": {param1, param2}, "accepts_kwargs": bool}
            return None
        except Exception as e:
            print(f"[WARNING] LSP query failed for {func_name}: {e}")
            return None

    def _add_temporary_belief(self, func_name: str, signature: Dict[str, Set[str]]):
        """
        Create temporary belief for LSP-verified function.

        Strategy 1: Adds belief to cache so subsequent validations don't re-query LSP.

        Args:
            func_name: Function name
            signature: Signature dict from LSP
        """
        # Add to signature cache
        self._signature_cache[func_name] = signature

        # Create temporary belief (not added to BeliefStore, just cached locally)
        params_str = ", ".join(sorted(signature["params"]))
        if signature.get("accepts_kwargs", False):
            params_str += ", **kwargs"

        temp_belief = Belief(
            subject=f"function:{func_name}",
            predicate="accepts",
            object=params_str,
            source=BeliefSource.CODE_ANALYSIS,  # LSP is code analysis
            confidence=0.8,  # Lower confidence than direct observation
            metadata={"lsp_verified": True, "temporary": True}
        )

        self._lsp_temp_beliefs[func_name] = temp_belief

    def get_temporary_beliefs(self) -> List[Belief]:
        """
        Get all temporary beliefs created from LSP verification.

        Strategy 1: Allows caller to optionally add these to BeliefStore.

        Returns:
            List of temporary beliefs
        """
        return list(self._lsp_temp_beliefs.values())

    def validate_and_format(self, code: str) -> Tuple[bool, str]:
        """
        Validate code and return a formatted error message.

        Returns:
            (is_valid, message) tuple
        """
        result = self.validate(code)

        if result.is_valid:
            msg = f"OK: Validated {result.functions_checked} calls"
            if result.functions_unknown > 0:
                msg += f" ({result.functions_unknown} unknown)"
            if result.functions_lsp_verified > 0:
                msg += f" ({result.functions_lsp_verified} LSP-verified)"
            if result.wildcard_imports > 0:
                msg += f" ({result.wildcard_imports} wildcard imports)"
            return True, msg
        else:
            return False, result.to_feedback()

