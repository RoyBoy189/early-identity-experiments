"""
Grounding Validator - Executable Verification for Schematic Grounder.

Strategy 2 (Executable Verification): Instead of using LLM to verify LLM,
generate executable property tests from mathematical constraints.

Three-tier verification:
1. Type-based verification: Extract type hints, compare with math symbols
2. Property tests: Generate assertions from mathematical constraints
3. Behavioral tests: Check runtime behavior against spec

Based on Logic Proposal Strategy 2.
"""

import ast
import re
import inspect
from typing import List, Dict, Optional, Tuple, Callable, Any
from dataclasses import dataclass, field
from enum import Enum, auto

from data_structures import Mapping, Mismatch, MismatchSeverity, MismatchCategory


class VerificationLevel(Enum):
    """Verification confidence level."""
    TYPE_VERIFIED = auto()      # Type hints match spec
    PROPERTY_VERIFIED = auto()  # Property tests pass
    BEHAVIOR_VERIFIED = auto()  # Runtime behavior matches
    UNVERIFIED = auto()         # Could not verify


@dataclass
class PropertyTest:
    """A property test generated from mathematical constraints."""
    test_name: str
    constraint_source: str  # e.g., "0 ≤ λ ≤ 1"
    test_code: str          # Executable Python assertion
    variable_name: str
    description: str = ""
    passed: Optional[bool] = None  # None = not run, True = passed, False = failed


@dataclass
class VerificationResult:
    """Result of executable verification."""
    level: VerificationLevel
    property_tests: List[PropertyTest] = field(default_factory=list)
    type_matches: Dict[str, bool] = field(default_factory=dict)  # variable -> matched
    mismatches: List[Mismatch] = field(default_factory=list)
    confidence: float = 0.0  # 0.0-1.0, only 1.0 if all tests pass


class TypeExtractor:
    """
    Extract type hints from Python code and compare with mathematical domains.

    Strategy 2, Tier 1: Type-based verification.
    """

    # Mathematical domain to Python type mapping
    DOMAIN_TO_TYPE = {
        'ℝ': ['float', 'np.float64', 'np.float32'],
        'ℤ': ['int', 'np.int64', 'np.int32'],
        'ℕ': ['int', 'np.uint64', 'np.uint32'],
        '[0,1]': ['float'],  # Unit interval
        'bool': ['bool'],
    }

    def extract_type_hints(self, code: str) -> Dict[str, str]:
        """
        Extract type hints from Python code.

        Args:
            code: Python source code

        Returns:
            Dict mapping variable_name -> type_string
        """
        type_hints = {}

        try:
            tree = ast.parse(code)
        except SyntaxError:
            return type_hints

        for node in ast.walk(tree):
            # Function parameters with type annotations
            if isinstance(node, ast.FunctionDef):
                for arg in node.args.args:
                    if arg.annotation:
                        type_str = self._ast_to_type_string(arg.annotation)
                        if type_str:
                            type_hints[arg.arg] = type_str

            # Variable annotations (PEP 526)
            elif isinstance(node, ast.AnnAssign):
                if isinstance(node.target, ast.Name):
                    type_str = self._ast_to_type_string(node.annotation)
                    if type_str:
                        type_hints[node.target.id] = type_str

        return type_hints

    def _ast_to_type_string(self, node: ast.AST) -> Optional[str]:
        """Convert AST annotation to type string."""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            value = self._ast_to_type_string(node.value)
            return f"{value}.{node.attr}" if value else node.attr
        elif isinstance(node, ast.Subscript):
            # Generic types like List[int]
            value = self._ast_to_type_string(node.value)
            return value if value else None
        return None

    def verify_type_compatibility(
        self,
        mapping: Mapping,
        code_type_hints: Dict[str, str]
    ) -> Tuple[bool, Optional[Mismatch]]:
        """
        Verify that code type matches mathematical domain.

        Args:
            mapping: Math concept → code variable mapping
            code_type_hints: Extracted type hints from code

        Returns:
            (is_compatible, mismatch_if_incompatible)
        """
        math_domain = mapping.math_concept.domain
        var_name = mapping.code_variable

        if var_name not in code_type_hints:
            # No type hint - can't verify (not an error)
            return True, None

        code_type = code_type_hints[var_name]
        expected_types = self.DOMAIN_TO_TYPE.get(math_domain, [])

        # Check if code type matches expected
        if any(exp in code_type for exp in expected_types):
            return True, None

        # Type mismatch detected
        mismatch = Mismatch(
            severity=MismatchSeverity.WARNING,
            category=MismatchCategory.TYPE_MISMATCH,
            schematic_part=f"{mapping.math_concept.symbol} ∈ {math_domain}",
            code_part=f"{var_name}: {code_type}",
            explanation=f"Math spec expects {math_domain} (maps to {expected_types}), code declares {code_type}",
            suggested_fix=f"Change type hint to {expected_types[0] if expected_types else 'float'}"
        )

        return False, mismatch


class PropertyTestGenerator:
    """
    Generate executable property tests from mathematical constraints.

    Strategy 2, Tier 2: Property-based verification.
    """

    # Constraint patterns to detect
    CONSTRAINT_PATTERNS = [
        # Range constraints
        (r'0\s*≤\s*(\w+)\s*≤\s*1', 'unit_interval'),      # 0 ≤ x ≤ 1
        (r'(\w+)\s*∈\s*\[0,\s*1\]', 'unit_interval'),     # x ∈ [0,1]
        (r'(\w+)\s*>\s*0', 'positive'),                   # x > 0
        (r'(\w+)\s*≥\s*0', 'non_negative'),              # x ≥ 0
        (r'0\s*<\s*(\w+)\s*<\s*1', 'unit_interval_open'), # 0 < x < 1

        # Type constraints
        (r'(\w+)\s*∈\s*ℝ', 'real'),                      # x ∈ ℝ
        (r'(\w+)\s*∈\s*ℤ', 'integer'),                   # x ∈ ℤ
        (r'(\w+)\s*∈\s*ℕ', 'natural'),                   # x ∈ ℕ

        # Relationship constraints
        (r'(\w+)\s*=\s*(\w+)\s*\*\s*(\w+)', 'product'),   # x = y * z
        (r'(\w+)²', 'squared'),                           # x²
        (r'√(\w+)', 'sqrt'),                              # √x
    ]

    def generate_property_tests(
        self,
        mappings: List[Mapping],
        schematic_text: str
    ) -> List[PropertyTest]:
        """
        Generate property tests from mathematical constraints in spec.

        Args:
            mappings: Verified mappings
            schematic_text: Original spec text

        Returns:
            List of executable property tests
        """
        tests = []

        for mapping in mappings:
            symbol = mapping.math_concept.symbol
            var_name = mapping.code_variable

            # Detect constraints for this symbol
            for pattern, constraint_type in self.CONSTRAINT_PATTERNS:
                matches = re.finditer(pattern, schematic_text)
                for match in matches:
                    matched_symbol = match.group(1) if match.lastindex >= 1 else None

                    # Check if constraint applies to this symbol
                    if matched_symbol == symbol or symbol in match.group(0):
                        test = self._generate_test(
                            var_name, constraint_type, match.group(0)
                        )
                        if test:
                            tests.append(test)

        return tests

    def _generate_test(
        self,
        var_name: str,
        constraint_type: str,
        constraint_source: str
    ) -> Optional[PropertyTest]:
        """Generate a property test for a specific constraint."""

        test_templates = {
            'unit_interval': {
                'code': f'assert 0 <= {var_name} <= 1, f"{{var_name}} must be in [0,1], got {{{var_name}}}"',
                'desc': f'{var_name} must be in unit interval [0,1]'
            },
            'unit_interval_open': {
                'code': f'assert 0 < {var_name} < 1, f"{{var_name}} must be in (0,1), got {{{var_name}}}"',
                'desc': f'{var_name} must be in open unit interval (0,1)'
            },
            'positive': {
                'code': f'assert {var_name} > 0, f"{{var_name}} must be positive, got {{{var_name}}}"',
                'desc': f'{var_name} must be positive'
            },
            'non_negative': {
                'code': f'assert {var_name} >= 0, f"{{var_name}} must be non-negative, got {{{var_name}}}"',
                'desc': f'{var_name} must be non-negative'
            },
            'real': {
                'code': f'assert isinstance({var_name}, (int, float)), f"{{var_name}} must be numeric, got type {{{var_name}.__class__.__name__}}"',
                'desc': f'{var_name} must be a real number'
            },
            'integer': {
                'code': f'assert isinstance({var_name}, int), f"{{var_name}} must be integer, got type {{{var_name}.__class__.__name__}}"',
                'desc': f'{var_name} must be an integer'
            },
            'natural': {
                'code': f'assert isinstance({var_name}, int) and {var_name} >= 0, f"{{var_name}} must be natural number, got {{{var_name}}}"',
                'desc': f'{var_name} must be a natural number (non-negative integer)'
            },
        }

        template = test_templates.get(constraint_type)
        if not template:
            return None

        return PropertyTest(
            test_name=f"test_{var_name}_{constraint_type}",
            constraint_source=constraint_source,
            test_code=template['code'],
            variable_name=var_name,
            description=template['desc']
        )


class BehavioralTester:
    """
    Test runtime behavior against specification.

    Strategy 2, Tier 3: Behavioral verification.
    """

    def run_property_tests(
        self,
        property_tests: List[PropertyTest],
        test_function: Callable,
        test_inputs: List[Dict[str, Any]]
    ) -> List[PropertyTest]:
        """
        Execute property tests against a function with test inputs.

        Args:
            property_tests: Generated property tests
            test_function: Function to test
            test_inputs: List of test input dicts

        Returns:
            Property tests with passed/failed status
        """
        results = []

        for test in property_tests:
            test_copy = PropertyTest(
                test_name=test.test_name,
                constraint_source=test.constraint_source,
                test_code=test.test_code,
                variable_name=test.variable_name,
                description=test.description
            )

            # Run test on each input
            all_passed = True
            for inputs in test_inputs:
                try:
                    # Call function
                    if callable(test_function):
                        result = test_function(**inputs)
                    else:
                        result = inputs.get(test.variable_name)

                    # Execute assertion
                    test_locals = {test.variable_name: result, 'var_name': test.variable_name}
                    exec(test.test_code, {}, test_locals)

                except AssertionError:
                    all_passed = False
                    break
                except Exception:
                    # Test execution failed (invalid test or inputs)
                    all_passed = False
                    break

            test_copy.passed = all_passed
            results.append(test_copy)

        return results


class GroundingValidator:
    """
    Main validator for executable verification of grounding.

    Strategy 2: Replaces LLM-verifies-LLM with executable property tests.
    """

    def __init__(self):
        self.type_extractor = TypeExtractor()
        self.property_generator = PropertyTestGenerator()
        self.behavioral_tester = BehavioralTester()

    def validate(
        self,
        mappings: List[Mapping],
        schematic_text: str,
        code: str,
        test_function: Optional[Callable] = None,
        test_inputs: Optional[List[Dict[str, Any]]] = None
    ) -> VerificationResult:
        """
        Full executable verification pipeline.

        Args:
            mappings: Proposed mappings from grounder
            schematic_text: Original math spec
            code: Implementation code
            test_function: Optional function to test behaviorally
            test_inputs: Optional test inputs for behavioral testing

        Returns:
            VerificationResult with confidence 1.0 only if all tests pass
        """
        # Tier 1: Type verification
        type_hints = self.type_extractor.extract_type_hints(code)
        type_matches = {}
        type_mismatches = []

        for mapping in mappings:
            is_compatible, mismatch = self.type_extractor.verify_type_compatibility(
                mapping, type_hints
            )
            type_matches[mapping.code_variable] = is_compatible
            if mismatch:
                type_mismatches.append(mismatch)

        # Tier 2: Property test generation
        property_tests = self.property_generator.generate_property_tests(
            mappings, schematic_text
        )

        # Tier 3: Behavioral testing (if function provided)
        if test_function and test_inputs:
            property_tests = self.behavioral_tester.run_property_tests(
                property_tests, test_function, test_inputs
            )

        # Determine verification level and confidence
        level, confidence = self._determine_verification_level(
            type_matches, property_tests
        )

        return VerificationResult(
            level=level,
            property_tests=property_tests,
            type_matches=type_matches,
            mismatches=type_mismatches,
            confidence=confidence
        )

    def _determine_verification_level(
        self,
        type_matches: Dict[str, bool],
        property_tests: List[PropertyTest]
    ) -> Tuple[VerificationLevel, float]:
        """
        Determine verification level and confidence.

        Confidence is 1.0 ONLY if all tests pass.
        """
        # Count test results
        tests_run = [t for t in property_tests if t.passed is not None]
        tests_passed = [t for t in tests_run if t.passed]

        type_match_rate = sum(type_matches.values()) / len(type_matches) if type_matches else 0.0

        # All tests passed?
        if tests_run and len(tests_passed) == len(tests_run) and type_match_rate == 1.0:
            return VerificationLevel.BEHAVIOR_VERIFIED, 1.0

        # Some tests passed?
        if tests_passed:
            confidence = len(tests_passed) / len(tests_run) * 0.8  # Max 0.8 if not all passed
            return VerificationLevel.PROPERTY_VERIFIED, confidence

        # Only type checking?
        if type_matches and type_match_rate > 0:
            return VerificationLevel.TYPE_VERIFIED, type_match_rate * 0.5  # Max 0.5 for type-only

        # Nothing verified
        return VerificationLevel.UNVERIFIED, 0.0


def create_grounding_validator() -> GroundingValidator:
    """Factory function for GroundingValidator."""
    return GroundingValidator()
