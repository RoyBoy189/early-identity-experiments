"""
SchematicGrounder - Dynamic Math-to-Code Verification

Maps mathematical concepts from specifications to code implementations using LLM reasoning.
Unlike pattern-based grounders, this uses the LLM to understand arbitrary math notation.

Strategy 2 (Executable Verification): Integrates grounding_validator.py for
executable property tests instead of LLM-verifies-LLM circular reasoning.

Based on MERCY_V4_Integration.txt Part I (sections 1.1-1.4)

Architecture:
1. SchematicParser - Extract concepts/relations from math notation (LLM)
2. CodeAnalyzer - Extract variables/operations from Python code (AST)
3. MappingProposer - Propose math→code mappings (LLM)
4. MappingVerifier - Verify mappings and detect mismatches (LLM)
5. GroundingValidator - Executable verification (Strategy 2)
6. SchematicGrounder - Orchestrate the pipeline
"""

import ast
import re
from typing import List, Dict, Optional, Tuple, Callable, Any
from dataclasses import dataclass, field

from data_structures import (
    MathConcept, ConceptRole, Mapping, Mismatch,
    MismatchSeverity, MismatchCategory
)


# ═══════════════════════════════════════════════════════════════════════════
# CODE ANALYSIS (AST-based, no LLM needed)
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class CodeVariable:
    """A variable or function extracted from code."""
    name: str                          # e.g., "position", "delta", "noise_std"
    var_type: str                      # "variable", "parameter", "function", "class"
    location: str = ""                 # "file.py:42" or "ClassName.method"
    context: str = ""                  # Surrounding code snippet

@dataclass
class CodeOperation:
    """An operation or expression in code."""
    operation: str                     # "+", "*", "np.random.normal", etc.
    operands: List[str] = field(default_factory=list)
    location: str = ""


class CodeAnalyzer:
    """
    Extract variables and operations from Python code using AST.

    Pure Python analysis - no LLM needed.
    """

    def analyze_code(self, code: str, filename: str = "<code>") -> Tuple[List[CodeVariable], List[CodeOperation]]:
        """
        Parse Python code and extract variables and operations.

        Args:
            code: Python source code
            filename: Source filename for error messages

        Returns:
            (variables, operations)
        """
        try:
            tree = ast.parse(code, filename=filename)
        except SyntaxError as e:
            # Return empty if code doesn't parse
            return [], []

        variables = []
        operations = []

        # Walk the AST
        for node in ast.walk(tree):
            # Functions
            if isinstance(node, ast.FunctionDef):
                variables.append(CodeVariable(
                    name=node.name,
                    var_type="function",
                    location=f"{filename}:{node.lineno}"
                ))

                # Function parameters
                for arg in node.args.args:
                    variables.append(CodeVariable(
                        name=arg.arg,
                        var_type="parameter",
                        location=f"{filename}:{node.lineno}",
                        context=f"parameter of {node.name}()"
                    ))

            # Classes
            elif isinstance(node, ast.ClassDef):
                variables.append(CodeVariable(
                    name=node.name,
                    var_type="class",
                    location=f"{filename}:{node.lineno}"
                ))

            # Assignments (variables)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        variables.append(CodeVariable(
                            name=target.id,
                            var_type="variable",
                            location=f"{filename}:{node.lineno}"
                        ))

            # Binary operations
            elif isinstance(node, ast.BinOp):
                op_name = self._get_op_name(node.op)
                left = self._get_node_name(node.left)
                right = self._get_node_name(node.right)
                operations.append(CodeOperation(
                    operation=op_name,
                    operands=[left, right] if left and right else [],
                    location=f"{filename}:{node.lineno}"
                ))

            # Function calls
            elif isinstance(node, ast.Call):
                func_name = self._get_node_name(node.func)
                if func_name:
                    operations.append(CodeOperation(
                        operation=func_name,
                        operands=[self._get_node_name(arg) for arg in node.args],
                        location=f"{filename}:{node.lineno}"
                    ))

        return variables, operations

    def _get_op_name(self, op) -> str:
        """Get operator name as string."""
        ops = {
            ast.Add: "+",
            ast.Sub: "-",
            ast.Mult: "*",
            ast.Div: "/",
            ast.Pow: "**",
            ast.Mod: "%",
        }
        return ops.get(type(op), "?")

    def _get_node_name(self, node) -> Optional[str]:
        """Extract name from AST node."""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            value = self._get_node_name(node.value)
            return f"{value}.{node.attr}" if value else node.attr
        elif isinstance(node, ast.Constant):
            return str(node.value)
        return None


# ═══════════════════════════════════════════════════════════════════════════
# SCHEMATIC PARSING (LLM-powered when available, regex fallback)
# ═══════════════════════════════════════════════════════════════════════════


class SchematicParser:
    """
    Extract mathematical concepts from schematic notation.

    Uses LLM for understanding when available, falls back to regex patterns.
    """

    # Greek letter patterns
    GREEK_LETTERS = {
        'λ': 'lambda', 'α': 'alpha', 'β': 'beta', 'γ': 'gamma',
        'δ': 'delta', 'ε': 'epsilon', 'σ': 'sigma', 'μ': 'mu',
        'π': 'pi', 'θ': 'theta', 'τ': 'tau', 'ρ': 'rho',
    }

    def parse_schematic(self, schematic_text: str, use_llm: bool = False,
                       llm_bridge = None) -> List[MathConcept]:
        """
        Parse mathematical schematic into concepts.

        Args:
            schematic_text: Math notation (e.g., "X_t = X_{t-1} + e_t")
            use_llm: Use LLM for interpretation
            llm_bridge: Optional LLM bridge for intelligent parsing

        Returns:
            List of MathConcept objects
        """
        if use_llm and llm_bridge:
            return self._parse_with_llm(schematic_text, llm_bridge)
        else:
            return self._parse_with_regex(schematic_text)

    def _parse_with_regex(self, text: str) -> List[MathConcept]:
        """Fallback regex-based parsing."""
        concepts = []

        # Pattern: X_t, X_{t-1}, etc. (subscripted variables)
        subscript_pattern = r'([A-Za-z]+)_(?:\{([^}]+)\}|([a-z0-9]+))'
        for match in re.finditer(subscript_pattern, text):
            symbol = match.group(0)
            base = match.group(1)

            # Infer role based on naming convention
            if '_t' in symbol or '_{t' in symbol:
                role = ConceptRole.STATE_VARIABLE
            else:
                role = ConceptRole.PARAMETER

            concepts.append(MathConcept(
                symbol=symbol,
                role=role,
                description=f"Subscripted variable {base}",
                domain="ℝ"
            ))

        # Greek letters
        for greek, name in self.GREEK_LETTERS.items():
            if greek in text:
                concepts.append(MathConcept(
                    symbol=greek,
                    role=ConceptRole.PARAMETER,
                    description=f"Greek parameter {name}",
                    domain="ℝ"
                ))

        # Simple variables (single letters)
        simple_vars = re.findall(r'\b([A-Za-z])\b', text)
        for var in set(simple_vars):
            if not any(c.symbol == var for c in concepts):
                concepts.append(MathConcept(
                    symbol=var,
                    role=ConceptRole.PARAMETER,
                    description=f"Variable {var}",
                    domain="ℝ"
                ))

        return concepts

    def _parse_with_llm(self, text: str, llm_bridge) -> List[MathConcept]:
        """LLM-powered intelligent parsing (TODO: implement when LLM available)."""
        # TODO: Call LLM to interpret mathematical notation
        # For now, fall back to regex
        return self._parse_with_regex(text)


# ═══════════════════════════════════════════════════════════════════════════
# MAPPING PROPOSER (LLM-powered when available)
# ═══════════════════════════════════════════════════════════════════════════


class MappingProposer:
    """
    Propose mappings between math concepts and code variables.

    Uses heuristics when LLM unavailable, LLM reasoning when available.
    """

    def propose_mappings(
        self,
        math_concepts: List[MathConcept],
        code_variables: List[CodeVariable],
        use_llm: bool = False,
        llm_bridge = None
    ) -> List[Mapping]:
        """
        Propose math concept → code variable mappings.

        Args:
            math_concepts: Extracted from spec
            code_variables: Extracted from code
            use_llm: Use LLM for intelligent matching
            llm_bridge: Optional LLM bridge

        Returns:
            List of proposed Mapping objects
        """
        if use_llm and llm_bridge:
            return self._propose_with_llm(math_concepts, code_variables, llm_bridge)
        else:
            return self._propose_with_heuristics(math_concepts, code_variables)

    def _propose_with_heuristics(
        self,
        math_concepts: List[MathConcept],
        code_variables: List[CodeVariable]
    ) -> List[Mapping]:
        """Heuristic-based mapping (fuzzy string matching)."""
        mappings = []

        for concept in math_concepts:
            best_match = None
            best_score = 0.0

            for var in code_variables:
                score = self._similarity_score(concept.symbol, var.name)

                if score > best_score and score > 0.3:  # Threshold
                    best_score = score
                    best_match = var

            if best_match:
                mappings.append(Mapping(
                    math_concept=concept,
                    code_variable=best_match.name,
                    confidence=best_score,
                    reasoning=f"Name similarity: {concept.symbol} ~ {best_match.name}",
                    verified=False
                ))

        return mappings

    def _similarity_score(self, math_symbol: str, code_name: str) -> float:
        """Simple string similarity (Jaccard on character trigrams)."""
        # Normalize
        math_symbol = math_symbol.lower().replace('_', '').replace('{', '').replace('}', '')
        code_name = code_name.lower().replace('_', '')

        if math_symbol == code_name:
            return 1.0

        # Substring match
        if math_symbol in code_name or code_name in math_symbol:
            return 0.7

        # Character overlap
        math_chars = set(math_symbol)
        code_chars = set(code_name)
        overlap = len(math_chars & code_chars)
        total = len(math_chars | code_chars)

        return overlap / total if total > 0 else 0.0

    def _propose_with_llm(self, math_concepts, code_variables, llm_bridge) -> List[Mapping]:
        """LLM-powered intelligent mapping (TODO)."""
        # TODO: Use LLM to reason about mappings
        return self._propose_with_heuristics(math_concepts, code_variables)


# ═══════════════════════════════════════════════════════════════════════════
# MAPPING VERIFIER (LLM-powered when available)
# ═══════════════════════════════════════════════════════════════════════════


class MappingVerifier:
    """
    Verify proposed mappings and detect mismatches.

    Uses semantic analysis to catch issues like σ² vs σ confusion.
    """

    def verify_mappings(
        self,
        mappings: List[Mapping],
        schematic_text: str,
        code: str,
        use_llm: bool = False,
        llm_bridge = None
    ) -> Tuple[List[Mapping], List[Mismatch]]:
        """
        Verify mappings and detect mismatches.

        Args:
            mappings: Proposed mappings
            schematic_text: Original spec
            code: Implementation code
            use_llm: Use LLM verification
            llm_bridge: Optional LLM bridge

        Returns:
            (verified_mappings, detected_mismatches)
        """
        if use_llm and llm_bridge:
            return self._verify_with_llm(mappings, schematic_text, code, llm_bridge)
        else:
            return self._verify_with_rules(mappings, schematic_text, code)

    def _verify_with_rules(
        self,
        mappings: List[Mapping],
        schematic_text: str,
        code: str
    ) -> Tuple[List[Mapping], List[Mismatch]]:
        """Rule-based verification."""
        verified = []
        mismatches = []

        for mapping in mappings:
            # Check for common issues
            mismatch = self._check_common_issues(mapping, schematic_text, code)

            if mismatch:
                mismatches.append(mismatch)
                # Lower confidence for mappings with issues
                mapping.confidence *= 0.5
            else:
                # Mark as verified (by rules)
                mapping.verified = True

            verified.append(mapping)

        return verified, mismatches

    def _check_common_issues(
        self,
        mapping: Mapping,
        schematic_text: str,
        code: str
    ) -> Optional[Mismatch]:
        """Check for common specification-code mismatches."""

        # Issue 1: σ² (variance) vs σ (std deviation)
        if 'σ²' in schematic_text or 'sigma^2' in schematic_text:
            if 'std' in mapping.code_variable.lower():
                return Mismatch(
                    severity=MismatchSeverity.WARNING,
                    category=MismatchCategory.TYPE_MISMATCH,
                    schematic_part=f"Spec uses σ² (variance)",
                    code_part=f"Code uses {mapping.code_variable} (likely std deviation)",
                    explanation="Spec specifies variance σ² but code appears to use standard deviation σ",
                    suggested_fix=f"Either square {mapping.code_variable} or update spec to use σ"
                )

        # Issue 2: Index conventions (0-based vs 1-based)
        if '_t' in mapping.math_concept.symbol:
            # Check if code uses 0-based indexing
            if '[0]' in code and '_{t-1}' in schematic_text:
                return Mismatch(
                    severity=MismatchSeverity.INFO,
                    category=MismatchCategory.MISSING_VALIDATION,
                    schematic_part="Spec uses 1-based time indexing (t-1, t, t+1)",
                    code_part="Code uses 0-based array indexing [0], [1], etc.",
                    explanation="Potential off-by-one if not carefully handled",
                    suggested_fix="Verify that array indices correctly correspond to time steps"
                )

        return None

    def _verify_with_llm(self, mappings, schematic_text, code, llm_bridge) -> Tuple[List[Mapping], List[Mismatch]]:
        """LLM-powered verification (TODO)."""
        # TODO: Use LLM to verify mappings semantically
        return self._verify_with_rules(mappings, schematic_text, code)


# ═══════════════════════════════════════════════════════════════════════════
# SCHEMATIC GROUNDER - Main Orchestrator
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class GroundingResult:
    """Result of grounding operation."""
    mappings: List[Mapping]
    mismatches: List[Mismatch]
    math_concepts: List[MathConcept] = field(default_factory=list)
    code_variables: List[CodeVariable] = field(default_factory=list)
    success: bool = True
    error_message: str = ""
    # Strategy 2: Executable verification results
    verification_confidence: float = 0.0  # 0.0-1.0, only 1.0 if all property tests pass
    property_tests_passed: int = 0
    property_tests_total: int = 0


class SchematicGrounder:
    """
    Main orchestrator for dynamic math-to-code grounding.

    Pipeline:
    1. Parse schematic → extract math concepts
    2. Analyze code → extract variables/operations
    3. Propose mappings → match concepts to code
    4. Verify mappings → detect mismatches
    5. Executable verification → property tests (Strategy 2)

    Can operate with or without LLM:
    - With LLM: Intelligent reasoning about semantics
    - Without LLM: Heuristic matching (still useful!)

    Strategy 2: Always uses executable verification regardless of LLM availability.
    """

    def __init__(self, llm_bridge = None, use_llm: bool = False, enable_executable_verification: bool = True):
        """
        Initialize grounder.

        Args:
            llm_bridge: Optional LLM bridge for intelligent grounding
            use_llm: Whether to use LLM (requires llm_bridge)
            enable_executable_verification: Enable Strategy 2 property tests (default True)
        """
        self.llm_bridge = llm_bridge
        self.use_llm = use_llm and llm_bridge is not None
        self.enable_executable_verification = enable_executable_verification

        self.parser = SchematicParser()
        self.code_analyzer = CodeAnalyzer()
        self.proposer = MappingProposer()
        self.verifier = MappingVerifier()

        # Strategy 2: Executable verification
        if enable_executable_verification:
            from grounding_validator import GroundingValidator
            self.executable_validator = GroundingValidator()
        else:
            self.executable_validator = None

    def ground_and_verify(
        self,
        schematic: str,
        code: str,
        filename: str = "<code>",
        test_function: Optional[Callable] = None,
        test_inputs: Optional[List[Dict[str, Any]]] = None
    ) -> GroundingResult:
        """
        Full grounding pipeline: schematic + code → mappings + mismatches.

        Strategy 2: Includes executable verification with property tests.

        Args:
            schematic: Mathematical specification text
            code: Python code implementation
            filename: Source filename
            test_function: Optional function for behavioral testing (Strategy 2)
            test_inputs: Optional test inputs for behavioral testing (Strategy 2)

        Returns:
            GroundingResult with mappings, mismatches, and verification confidence
        """
        try:
            # Step 1: Parse schematic
            math_concepts = self.parser.parse_schematic(
                schematic, self.use_llm, self.llm_bridge
            )

            # Step 2: Analyze code
            code_variables, code_operations = self.code_analyzer.analyze_code(code, filename)

            # Step 3: Propose mappings
            proposed_mappings = self.proposer.propose_mappings(
                math_concepts, code_variables, self.use_llm, self.llm_bridge
            )

            # Step 4: Verify and detect mismatches (traditional LLM/rule-based)
            verified_mappings, mismatches = self.verifier.verify_mappings(
                proposed_mappings, schematic, code, self.use_llm, self.llm_bridge
            )

            # Step 5: Executable verification (Strategy 2)
            verification_confidence = 0.0
            property_tests_passed = 0
            property_tests_total = 0

            if self.executable_validator:
                exec_result = self.executable_validator.validate(
                    verified_mappings,
                    schematic,
                    code,
                    test_function,
                    test_inputs
                )

                # Merge executable verification mismatches
                mismatches.extend(exec_result.mismatches)

                # Update confidence based on property tests
                verification_confidence = exec_result.confidence
                property_tests_total = len(exec_result.property_tests)
                property_tests_passed = sum(
                    1 for t in exec_result.property_tests if t.passed
                )

                # Strategy 2: Update mapping confidence based on verification
                # Only promote to 1.0 if all property tests pass
                if exec_result.confidence == 1.0:
                    for mapping in verified_mappings:
                        mapping.confidence = 1.0
                        mapping.verified = True

            return GroundingResult(
                mappings=verified_mappings,
                mismatches=mismatches,
                math_concepts=math_concepts,
                code_variables=code_variables,
                success=True,
                verification_confidence=verification_confidence,
                property_tests_passed=property_tests_passed,
                property_tests_total=property_tests_total
            )

        except Exception as e:
            return GroundingResult(
                mappings=[],
                mismatches=[],
                success=False,
                error_message=str(e)
            )

    def quick_check(self, schematic: str, code: str) -> bool:
        """
        Fast check: Are there obvious mismatches?

        Returns True if code looks compatible with spec, False otherwise.
        """
        result = self.ground_and_verify(schematic, code)
        if not result.success:
            return False

        # Check for critical mismatches
        critical_mismatches = [
            m for m in result.mismatches
            if m.severity == MismatchSeverity.CRITICAL
        ]

        return len(critical_mismatches) == 0


# ═══════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════


def create_schematic_grounder(llm_bridge = None, use_llm: bool = False) -> SchematicGrounder:
    """
    Factory function to create a SchematicGrounder.

    Args:
        llm_bridge: Optional LLM bridge for intelligent grounding
        use_llm: Enable LLM-powered features

    Returns:
        SchematicGrounder instance
    """
    return SchematicGrounder(llm_bridge=llm_bridge, use_llm=use_llm)
