"""
ConceptGrounder - Maps abstract mathematical concepts to concrete code implementations.

Parses specification documents (like grounding.txt) and creates beliefs that
link mathematical symbols/concepts to actual code in the project.

This enables the LLM to understand:
- "Tr_t" in the spec → "eligibility_traces" in mercy_agent.py
- "λ" (decay) → "MERCY_LAMBDA" or "decay_rate" in config
- "BayesianUpdate" → actual implementation in belief_store.py
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple, Optional
from pathlib import Path
from enum import Enum


class ConceptType(Enum):
    """Types of concepts we can extract."""
    VARIABLE = "variable"           # P_t, Tr_t, H_t
    PARAMETER = "parameter"         # λ, ε, β
    FUNCTION = "function"           # ComputeLikelihoods, BayesianUpdate
    PROCEDURE = "procedure"         # PROCEDURE Initialize(s)
    DATA_STRUCTURE = "data_structure"  # State(s), CONFIG
    SET = "set"                     # 𝕊, 𝕄, ℂ, ℱ, Σ
    CONSTANT = "constant"           # m₀, ε_stability


@dataclass
class ExtractedConcept:
    """A concept extracted from a specification document."""
    name: str                       # Original name (e.g., "P_t", "λ")
    concept_type: ConceptType
    description: str = ""           # Context where it was found
    line_number: int = 0
    normalized: str = ""            # Normalized searchable form
    aliases: List[str] = field(default_factory=list)  # Possible code names


@dataclass 
class GroundingMatch:
    """A match between a concept and code."""
    concept: ExtractedConcept
    code_name: str                  # Matched function/variable name
    file_path: str                  # Where it was found
    match_score: float              # 0.0 to 1.0 confidence
    match_reason: str               # Why we think they match


@dataclass
class GroundingReport:
    """Full report of concept-to-code grounding."""
    document_path: str
    concepts_found: int
    concepts_grounded: int
    matches: List[GroundingMatch]
    ungrounded: List[ExtractedConcept]


class ConceptExtractor:
    """
    Extracts mathematical concepts from specification documents.
    
    Handles:
    - Greek letters (λ, ε, Σ, etc.)
    - Subscripted variables (P_t, Tr_{t+1}, H_t)
    - Function definitions (FUNCTION X(...), PROCEDURE Y(...))
    - Set notation (𝕊, 𝕄, ℂ, ℱ)
    - Named constants (m₀, ε_stability)
    """
    
    # Greek letter mappings to common code names
    GREEK_TO_CODE = {
        'λ': ['lambda', 'decay', 'decay_rate', 'lambda_decay', 'lam'],
        'ε': ['epsilon', 'eps', 'threshold', 'tolerance', 'tol'],
        'α': ['alpha', 'learning_rate', 'lr', 'step_size'],
        'β': ['beta', 'weight', 'exploration'],
        'γ': ['gamma', 'discount', 'discount_factor'],
        'δ': ['delta', 'change', 'diff', 'difference'],
        'Σ': ['sum', 'total', 'sigma', 'symbols'],
        'π': ['pi', 'policy', 'probability'],
        'θ': ['theta', 'params', 'parameters', 'weights'],
        'μ': ['mu', 'mean', 'average'],
        'σ': ['sigma', 'std', 'stddev', 'variance'],
        'τ': ['tau', 'temperature', 'target'],
        'ρ': ['rho', 'correlation', 'density'],
        'η': ['eta', 'learning_rate', 'step'],
    }
    
    # Mathematical sets to code concepts
    SET_MAPPINGS = {
        '𝕊': ['state_space', 'states', 'State'],
        '𝕄': ['meaning_space', 'meanings', 'Meaning', 'vocabulary'],
        'ℂ': ['context_space', 'contexts', 'Context', 'features'],
        'ℱ': ['feedback_space', 'feedback', 'Feedback', 'signals'],
        'ℕ': ['natural', 'int', 'integer', 'count'],
        'ℝ': ['real', 'float', 'number'],
        '𝔹': ['bool', 'boolean', 'flag'],
    }
    
    # Variable pattern mappings
    VARIABLE_PATTERNS = {
        'P_t': ['posterior', 'probability', 'distribution', 'confidence', 'P', 'prob'],
        'Tr_t': ['CorrectionTracer', 'correction_tracer', 'eligibility_trace', 'eligibility', 'Tr', 'tracer'],
        'H_t': ['entropy', 'H', 'information', 'uncertainty'],
        'Δ_t': ['delta', 'change', 'diff', 'gradient'],
        'Q_t': ['q_value', 'q_table', 'Q', 'action_value'],
        'Q_human': ['Q_human', 'q_human', 'human_q', 'preference_q'],
        'Q_explore': ['Q_explore', 'q_explore', 'exploration_q', 'task_q'],
        'V_t': ['value', 'V', 'state_value'],
        'm₀': ['null_hypothesis', 'default', 'unknown', 'none'],
    }
    
    # Domain-specific function mappings (spec name -> likely code names)
    FUNCTION_MAPPINGS = {
        'DetectOscillation': ['is_key_oscillating', 'detect_oscillation', 'oscillating', 'check_oscillation', 'is_oscillating'],
        'CheckConvergence': ['check_convergence', 'is_converged', 'has_converged', 'convergence_check'],
        'GetConvergenceMetrics': ['get_stability_report', 'convergence_metrics', 'get_metrics', 'stability_report'],
        'BayesianUpdate': ['bayesian_update', 'update_posterior', 'update_belief', 'update_confidence'],
        'ComputeLikelihoods': ['compute_likelihoods', 'calculate_likelihood', 'likelihood', 'get_likelihood'],
        'UpdateTrace': ['update_trace', 'decay_traces', 'trace_update', 'eligibility_update'],
        'HandleEmptySet': ['handle_empty', 'recover_empty', 'empty_set_recovery'],
        'GetBestMeaning': ['get_best', 'best_meaning', 'top_meaning', 'get_mode'],
        'EnsureNumericalStability': ['ensure_stability', 'numerical_stability', 'stabilize', 'normalize'],
        'Initialize': ['initialize', 'init', 'setup', 'reset', '__init__'],
    }
    
    def __init__(self):
        self.concepts: List[ExtractedConcept] = []
        
    def extract_from_text(self, text: str) -> List[ExtractedConcept]:
        """Extract all concepts from specification text."""
        self.concepts = []
        lines = text.split('\n')
        
        for i, line in enumerate(lines, 1):
            # Extract different types
            self._extract_greek_letters(line, i)
            self._extract_subscript_variables(line, i)
            self._extract_functions(line, i)
            self._extract_procedures(line, i)
            self._extract_sets(line, i)
            self._extract_named_constants(line, i)
        
        # Deduplicate by name
        seen = set()
        unique = []
        for c in self.concepts:
            if c.name not in seen:
                seen.add(c.name)
                unique.append(c)
        
        return unique
    
    def _extract_greek_letters(self, line: str, line_num: int):
        """Extract standalone Greek letters used as parameters."""
        for greek, aliases in self.GREEK_TO_CODE.items():
            # Match Greek letter possibly followed by subscript or in context
            pattern = rf'({re.escape(greek)})(?:_\w+|:|\s|$|[,\)])'
            matches = re.finditer(pattern, line)
            for m in matches:
                # Get context (surrounding text)
                start = max(0, m.start() - 20)
                end = min(len(line), m.end() + 20)
                context = line[start:end].strip()
                
                concept = ExtractedConcept(
                    name=greek,
                    concept_type=ConceptType.PARAMETER,
                    description=context,
                    line_number=line_num,
                    normalized=greek.lower(),
                    aliases=aliases.copy()
                )
                self.concepts.append(concept)
    
    def _extract_subscript_variables(self, line: str, line_num: int):
        """Extract variables like P_t, Tr_{t+1}, H_t."""
        # Match patterns like X_t, X_{t+1}, X_t(m)
        pattern = r'([A-Z][a-z]?)_(?:\{[^}]+\}|[a-z0-9]+)'
        matches = re.finditer(pattern, line)
        
        for m in matches:
            name = m.group(0)
            base = m.group(1)
            
            # Get aliases from known patterns or generate
            aliases = []
            for pattern_name, pattern_aliases in self.VARIABLE_PATTERNS.items():
                if pattern_name.startswith(base):
                    aliases = pattern_aliases.copy()
                    break
            
            if not aliases:
                # Generate generic aliases
                aliases = [base.lower(), f"{base.lower()}_value", f"{base.lower()}_state"]
            
            context = line[max(0, m.start()-15):min(len(line), m.end()+15)]
            
            concept = ExtractedConcept(
                name=name,
                concept_type=ConceptType.VARIABLE,
                description=context.strip(),
                line_number=line_num,
                normalized=base.lower(),
                aliases=aliases
            )
            self.concepts.append(concept)
    
    def _extract_functions(self, line: str, line_num: int):
        """Extract FUNCTION definitions."""
        pattern = r'FUNCTION\s+(\w+)\s*\('
        matches = re.finditer(pattern, line)
        
        for m in matches:
            name = m.group(1)
            # Generate aliases: CamelCase → snake_case
            snake = self._camel_to_snake(name)
            
            # Check for domain-specific mappings first
            if name in self.FUNCTION_MAPPINGS:
                aliases = self.FUNCTION_MAPPINGS[name].copy()
                aliases.extend([snake, name.lower(), name])
            else:
                aliases = [snake, name.lower(), name]
            
            concept = ExtractedConcept(
                name=name,
                concept_type=ConceptType.FUNCTION,
                description=line.strip(),
                line_number=line_num,
                normalized=snake,
                aliases=aliases
            )
            self.concepts.append(concept)
    
    def _extract_procedures(self, line: str, line_num: int):
        """Extract PROCEDURE definitions."""
        pattern = r'PROCEDURE\s+(\w+)\s*[:\(]'
        matches = re.finditer(pattern, line)
        
        for m in matches:
            name = m.group(1)
            snake = self._camel_to_snake(name)
            
            concept = ExtractedConcept(
                name=name,
                concept_type=ConceptType.PROCEDURE,
                description=line.strip(),
                line_number=line_num,
                normalized=snake,
                aliases=[snake, name.lower(), name, f"do_{snake}", f"run_{snake}"]
            )
            self.concepts.append(concept)
    
    def _extract_sets(self, line: str, line_num: int):
        """Extract mathematical sets."""
        for set_symbol, aliases in self.SET_MAPPINGS.items():
            if set_symbol in line:
                context = line.strip()[:60]
                
                concept = ExtractedConcept(
                    name=set_symbol,
                    concept_type=ConceptType.SET,
                    description=context,
                    line_number=line_num,
                    normalized=set_symbol,
                    aliases=aliases.copy()
                )
                self.concepts.append(concept)
    
    def _extract_named_constants(self, line: str, line_num: int):
        """Extract named constants like ε_stability, kernel_bandwidth."""
        pattern = r'(\w+_\w+)(?:\s*[:=]|:)'
        matches = re.finditer(pattern, line)
        
        for m in matches:
            name = m.group(1)
            # Skip if it looks like a subscript variable we already got
            if re.match(r'^[A-Z]_[a-z]$', name):
                continue
                
            concept = ExtractedConcept(
                name=name,
                concept_type=ConceptType.CONSTANT,
                description=line.strip()[:60],
                line_number=line_num,
                normalized=name.lower(),
                aliases=[name, name.upper(), name.lower()]
            )
            self.concepts.append(concept)
    
    def _camel_to_snake(self, name: str) -> str:
        """Convert CamelCase to snake_case."""
        s1 = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', name)
        return re.sub('([a-z0-9])([A-Z])', r'\1_\2', s1).lower()


class ConceptMatcher:
    """
    Matches extracted concepts against code in the BeliefStore.
    
    Uses multiple strategies:
    1. Exact name match
    2. Alias match
    3. Fuzzy (Levenshtein) match
    4. Semantic similarity (based on description/docstring)
    """
    
    def __init__(self, belief_store):
        """
        Args:
            belief_store: BeliefStore with code facts
        """
        self.store = belief_store
        self._code_index: Dict[str, List[Tuple[str, str]]] = {}  # name -> [(file, full_name)]
        self._rebuild_index()
    
    def _rebuild_index(self):
        """Build searchable index from BeliefStore."""
        self._code_index = {}
        
        # Get all function definitions
        for belief in self.store.query(predicate="defines_function"):
            func_name = belief.object
            file_path = belief.subject.replace("file:", "")
            self._add_to_index(func_name, file_path, f"function:{func_name}")
        
        # Get all class definitions  
        for belief in self.store.query(predicate="defines_class"):
            class_name = belief.object
            file_path = belief.subject.replace("file:", "")
            self._add_to_index(class_name, file_path, f"class:{class_name}")
        
        # Get method signatures
        for belief in self.store.query(predicate="accepts"):
            # subject is like "function:compute_likelihoods" or "class:BeliefStore"
            if belief.subject.startswith("function:"):
                func_name = belief.subject.replace("function:", "")
                self._add_to_index(func_name, "", f"function:{func_name}")
        
        # Get imports (module/package names)
        for belief in self.store.query(predicate="imports"):
            module = belief.object
            file_path = belief.subject.replace("file:", "")
            self._add_to_index(module, file_path, f"import:{module}")
    
    def _add_to_index(self, name: str, file_path: str, full_ref: str):
        """Add a code element to the search index."""
        # Index by lowercase for case-insensitive matching
        key = name.lower()
        if key not in self._code_index:
            self._code_index[key] = []
        self._code_index[key].append((file_path, full_ref))
        
        # Also index parts (for snake_case)
        parts = key.split('_')
        for part in parts:
            if len(part) > 2:  # Skip very short parts
                if part not in self._code_index:
                    self._code_index[part] = []
                self._code_index[part].append((file_path, full_ref))
    
    def find_matches(self, concept: ExtractedConcept, threshold: float = 0.4) -> List[GroundingMatch]:
        """
        Find code that matches a concept.
        
        Args:
            concept: The extracted concept
            threshold: Minimum match score (0.0 to 1.0)
            
        Returns:
            List of GroundingMatch objects, sorted by score
        """
        matches = []
        
        # Strategy 1: Exact alias match (highest confidence)
        for alias in concept.aliases:
            if alias.lower() in self._code_index:
                for file_path, full_ref in self._code_index[alias.lower()]:
                    matches.append(GroundingMatch(
                        concept=concept,
                        code_name=full_ref,
                        file_path=file_path,
                        match_score=0.95,
                        match_reason=f"Exact alias match: {alias}"
                    ))
        
        # Strategy 2: Partial alias match
        for alias in concept.aliases:
            alias_lower = alias.lower()
            for code_name, entries in self._code_index.items():
                if alias_lower in code_name or code_name in alias_lower:
                    if len(alias_lower) >= 3:  # Avoid tiny matches
                        for file_path, full_ref in entries:
                            # Check not already matched
                            if not any(m.code_name == full_ref for m in matches):
                                score = len(alias_lower) / max(len(code_name), len(alias_lower))
                                matches.append(GroundingMatch(
                                    concept=concept,
                                    code_name=full_ref,
                                    file_path=file_path,
                                    match_score=min(0.75, score),
                                    match_reason=f"Partial match: {alias} ~ {code_name}"
                                ))
        
        # Strategy 3: Fuzzy match (Levenshtein)
        for alias in concept.aliases:
            for code_name, entries in self._code_index.items():
                distance = self._levenshtein(alias.lower(), code_name)
                max_len = max(len(alias), len(code_name))
                if max_len > 0:
                    similarity = 1 - (distance / max_len)
                    if similarity >= threshold and similarity < 0.95:  # Not exact
                        for file_path, full_ref in entries:
                            if not any(m.code_name == full_ref for m in matches):
                                matches.append(GroundingMatch(
                                    concept=concept,
                                    code_name=full_ref,
                                    file_path=file_path,
                                    match_score=similarity * 0.7,  # Discount fuzzy
                                    match_reason=f"Fuzzy match: {alias} ≈ {code_name} (dist={distance})"
                                ))
        
        # Strategy 4: Semantic keyword match from description
        if concept.description:
            keywords = self._extract_keywords(concept.description)
            for kw in keywords:
                if kw in self._code_index:
                    for file_path, full_ref in self._code_index[kw]:
                        if not any(m.code_name == full_ref for m in matches):
                            matches.append(GroundingMatch(
                                concept=concept,
                                code_name=full_ref,
                                file_path=file_path,
                                match_score=0.5,
                                match_reason=f"Semantic keyword: {kw}"
                            ))
        
        # Sort by score and deduplicate
        matches.sort(key=lambda m: m.match_score, reverse=True)
        
        # Keep only top matches above threshold
        return [m for m in matches if m.match_score >= threshold][:5]
    
    def _levenshtein(self, s1: str, s2: str) -> int:
        """Compute Levenshtein distance between two strings."""
        if len(s1) < len(s2):
            return self._levenshtein(s2, s1)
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
    
    def _extract_keywords(self, text: str) -> List[str]:
        """Extract searchable keywords from description text."""
        # Remove punctuation and split
        words = re.findall(r'[a-z]+', text.lower())
        # Filter stopwords and short words
        stopwords = {'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been',
                     'for', 'of', 'to', 'in', 'on', 'at', 'by', 'with', 'from',
                     'or', 'and', 'if', 'then', 'else', 'each', 'all', 'this'}
        return [w for w in words if len(w) > 3 and w not in stopwords]


class ConceptGrounder:
    """
    Main class that orchestrates concept extraction and grounding.
    
    Usage:
        grounder = ConceptGrounder(belief_store)
        report = grounder.ground_document("path/to/spec.txt")
        
        # Access results
        for match in report.matches:
            print(f"{match.concept.name} -> {match.code_name} ({match.match_score:.2f})")
        
        # Add to belief store
        grounder.store_groundings(report)
    """
    
    def __init__(self, belief_store):
        """
        Args:
            belief_store: BeliefStore instance with code facts
        """
        self.store = belief_store
        self.extractor = ConceptExtractor()
        self.matcher = ConceptMatcher(belief_store)
    
    def ground_document(self, doc_path: str) -> GroundingReport:
        """
        Ground a specification document against the codebase.
        
        Args:
            doc_path: Path to specification file
            
        Returns:
            GroundingReport with all matches and ungrounded concepts
        """
        # Read document
        path = Path(doc_path)
        if not path.exists():
            raise FileNotFoundError(f"Document not found: {doc_path}")
        
        text = path.read_text(encoding='utf-8', errors='replace')
        
        # Extract concepts
        concepts = self.extractor.extract_from_text(text)
        
        # Find matches for each concept
        all_matches = []
        ungrounded = []
        
        for concept in concepts:
            matches = self.matcher.find_matches(concept)
            if matches:
                all_matches.extend(matches)
            else:
                ungrounded.append(concept)
        
        return GroundingReport(
            document_path=str(path),
            concepts_found=len(concepts),
            concepts_grounded=len(concepts) - len(ungrounded),
            matches=all_matches,
            ungrounded=ungrounded
        )
    
    def ground_text(self, text: str, source_name: str = "inline") -> GroundingReport:
        """
        Ground specification text directly (no file).
        
        Args:
            text: Specification text
            source_name: Name for the source (for reporting)
            
        Returns:
            GroundingReport
        """
        concepts = self.extractor.extract_from_text(text)
        
        all_matches = []
        ungrounded = []
        
        for concept in concepts:
            matches = self.matcher.find_matches(concept)
            if matches:
                all_matches.extend(matches)
            else:
                ungrounded.append(concept)
        
        return GroundingReport(
            document_path=source_name,
            concepts_found=len(concepts),
            concepts_grounded=len(concepts) - len(ungrounded),
            matches=all_matches,
            ungrounded=ungrounded
        )
    
    def store_groundings(self, report: GroundingReport, min_score: float = 0.5):
        """
        Store grounding matches as beliefs in the BeliefStore.
        
        Creates beliefs like:
            concept:P_t implements posterior (score=0.85)
            concept:λ implements decay_rate (score=0.90)
        
        Args:
            report: GroundingReport from ground_document
            min_score: Minimum score to store (default 0.5)
        """
        try:
            from .data_structures import Belief, BeliefSource
        except ImportError:
            from data_structures import Belief, BeliefSource
        
        stored = 0
        seen = set()  # Avoid duplicate mappings
        
        for match in report.matches:
            if match.match_score >= min_score:
                # Create unique key for this mapping
                key = f"{match.concept.name}:{match.code_name}"
                if key in seen:
                    continue
                seen.add(key)
                
                # Create grounding belief
                # Use OBSERVED source (priority 30) so they don't get evicted by CODE_ANALYSIS beliefs
                belief = Belief(
                    subject=f"concept:{match.concept.name}",
                    predicate="implements",
                    object=match.code_name,
                    confidence=match.match_score,
                    source=BeliefSource.OBSERVED,  # Higher priority than INFERRED
                    file_path=match.file_path or report.document_path
                )
                result = self.store.add(belief)
                if result is not None:
                    stored += 1
                else:
                    # DEBUG: Why wasn't it stored?
                    print(f"[DEBUG] Failed to store: {belief.subject} -> {belief.object} (conf={belief.confidence})")
        
        return stored
    
    def refresh_index(self):
        """Rebuild the code index from current BeliefStore."""
        self.matcher._rebuild_index()
    
    def print_report(self, report: GroundingReport, verbose: bool = False):
        """Print a human-readable grounding report."""
        print(f"\n{'='*60}")
        print(f"Concept Grounding Report: {report.document_path}")
        print(f"{'='*60}")
        print(f"Concepts found: {report.concepts_found}")
        print(f"Concepts grounded: {report.concepts_grounded}")
        print(f"Coverage: {report.concepts_grounded/max(1,report.concepts_found)*100:.1f}%")
        
        if report.matches:
            print(f"\n--- Grounded Concepts ---")
            
            # Group by concept
            by_concept: Dict[str, List[GroundingMatch]] = {}
            for m in report.matches:
                key = m.concept.name
                if key not in by_concept:
                    by_concept[key] = []
                by_concept[key].append(m)
            
            for concept_name, matches in sorted(by_concept.items()):
                best = matches[0]  # Highest score
                print(f"\n  {concept_name} ({best.concept.concept_type.value})")
                for m in matches[:3]:  # Top 3
                    score_bar = '█' * int(m.match_score * 10) + '░' * (10 - int(m.match_score * 10))
                    print(f"    -> {m.code_name}")
                    print(f"       [{score_bar}] {m.match_score:.2f} - {m.match_reason}")
        
        if report.ungrounded and verbose:
            print(f"\n--- Ungrounded Concepts ({len(report.ungrounded)}) ---")
            for c in report.ungrounded[:10]:
                print(f"  ? {c.name} ({c.concept_type.value})")
                if c.aliases:
                    print(f"    Tried: {', '.join(c.aliases[:3])}")
        
        print(f"\n{'='*60}\n")


def create_concept_grounder(belief_store) -> ConceptGrounder:
    """Factory function to create a ConceptGrounder."""
    return ConceptGrounder(belief_store)

