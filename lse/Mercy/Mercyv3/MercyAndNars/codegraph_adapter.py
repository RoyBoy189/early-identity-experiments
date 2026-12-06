"""
CodeGraph Adapter - Extract beliefs from source code.

Parses AST to create ground-truth beliefs about:
- Imports (what libraries are used)
- Function/class definitions (what's defined)
- TODOs/FIXMEs (what needs attention)
- Errors (syntax issues)
- Code patterns (async, typing, testing)
"""

import ast
import re
from pathlib import Path
from typing import List, Dict, Set, Optional, Tuple
from dataclasses import dataclass, field

from data_structures import Belief, BeliefType, BeliefSource
from belief_store import BeliefStore


# ═══════════════════════════════════════════════════════════════════════════════
# CODE EXTRACTION RESULT
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class FunctionSignature:
    """
    Captures a function's complete signature for validation.
    """
    name: str
    params: List[str]  # Parameter names (positional + keyword)
    required_params: List[str]  # Params without defaults
    optional_params: List[str]  # Params with defaults
    has_var_positional: bool = False  # *args
    has_var_keyword: bool = False  # **kwargs
    return_type: Optional[str] = None
    is_async: bool = False
    is_method: bool = False  # First param is 'self' or 'cls'


@dataclass
class CodeExtraction:
    """
    Extracted information from a single source file.
    """
    file_path: str
    language: str = "python"
    
    # === IMPORTS ===
    imports: List[str] = field(default_factory=list)
    from_imports: Dict[str, List[str]] = field(default_factory=dict)
    
    # === DEFINITIONS ===
    functions: List[str] = field(default_factory=list)
    async_functions: List[str] = field(default_factory=list)
    classes: List[str] = field(default_factory=list)
    
    # === FUNCTION SIGNATURES (for validation) ===
    # Maps "function_name" or "ClassName.method_name" -> FunctionSignature
    function_signatures: Dict[str, FunctionSignature] = field(default_factory=dict)
    
    # === DOCSTRINGS (for semantic understanding) ===
    # Maps name -> docstring (truncated to 200 chars)
    function_docs: Dict[str, str] = field(default_factory=dict)
    class_docs: Dict[str, str] = field(default_factory=dict)
    module_doc: str = ""
    
    # === PATTERNS ===
    has_async: bool = False
    has_type_hints: bool = False
    has_tests: bool = False
    has_docstrings: bool = False
    
    # === TODOS/ERRORS ===
    todos: List[Tuple[str, int]] = field(default_factory=list)  # (text, line)
    fixmes: List[Tuple[str, int]] = field(default_factory=list)
    syntax_errors: List[Tuple[str, int]] = field(default_factory=list)
    
    # === METADATA ===
    line_count: int = 0
    last_modified: float = 0


# ═══════════════════════════════════════════════════════════════════════════════
# PYTHON AST PARSER
# ═══════════════════════════════════════════════════════════════════════════════

class PythonASTParser:
    """
    Parse Python files using AST.
    
    Extracts structural information as ground-truth facts.
    """
    
    TODO_PATTERN = re.compile(
        r'#\s*(TODO|FIXME|XXX|HACK|BUG)[\s:]*(.+)$', 
        re.IGNORECASE
    )
    
    # Known frameworks/libraries for project style detection
    FRAMEWORK_MARKERS = {
        "flask": ["Flask", "Blueprint", "request", "render_template"],
        "fastapi": ["FastAPI", "APIRouter", "Depends", "HTTPException"],
        "django": ["django", "models.Model", "HttpResponse", "views"],
        "pytest": ["pytest", "fixture", "mark.parametrize"],
        "asyncio": ["asyncio", "async def", "await", "aiohttp"],
        "typing": ["List", "Dict", "Optional", "Union", "Callable"],
        "dataclasses": ["dataclass", "field"],
        "pydantic": ["BaseModel", "Field", "validator"],
    }
    
    def parse(self, file_path: Path) -> CodeExtraction:
        """Parse a Python file and extract information."""
        extraction = CodeExtraction(file_path=str(file_path))
        
        try:
            content = file_path.read_text(encoding='utf-8')
            extraction.line_count = content.count('\n') + 1
            extraction.last_modified = file_path.stat().st_mtime
        except Exception as e:
            extraction.syntax_errors.append((str(e), 0))
            return extraction
        
        # Parse AST
        try:
            tree = ast.parse(content)
            self._extract_from_ast(tree, extraction)
        except SyntaxError as e:
            extraction.syntax_errors.append((str(e.msg), e.lineno or 0))
        
        # Extract TODOs from comments (not in AST)
        self._extract_todos(content, extraction)
        
        # Detect patterns
        self._detect_patterns(content, extraction)
        
        return extraction
    
    def _extract_from_ast(self, tree: ast.AST, extraction: CodeExtraction):
        """Walk AST and extract information."""
        for node in ast.walk(tree):
            # === IMPORTS ===
            if isinstance(node, ast.Import):
                for alias in node.names:
                    module = alias.name.split('.')[0]
                    if module not in extraction.imports:
                        extraction.imports.append(module)
            
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    module = node.module.split('.')[0]
                    if module not in extraction.imports:
                        extraction.imports.append(module)
                    names = [alias.name for alias in node.names]
                    extraction.from_imports[module] = names
            
            # === FUNCTION DEFINITIONS ===
            elif isinstance(node, ast.FunctionDef):
                extraction.functions.append(node.name)
                
                # Extract full signature for validation
                sig = self._extract_signature(node, is_async=False)
                extraction.function_signatures[node.name] = sig
                
                # Extract docstring
                docstring = self._get_docstring(node)
                if docstring:
                    extraction.has_docstrings = True
                    extraction.function_docs[node.name] = docstring[:200]
                
                # Check for type hints
                if node.returns or any(arg.annotation for arg in node.args.args):
                    extraction.has_type_hints = True
            
            elif isinstance(node, ast.AsyncFunctionDef):
                extraction.async_functions.append(node.name)
                extraction.has_async = True
                
                # Extract full signature for validation
                sig = self._extract_signature(node, is_async=True)
                extraction.function_signatures[node.name] = sig
                
                # Extract docstring for async functions too
                docstring = self._get_docstring(node)
                if docstring:
                    extraction.has_docstrings = True
                    extraction.function_docs[node.name] = docstring[:200]
                
                if node.returns or any(arg.annotation for arg in node.args.args):
                    extraction.has_type_hints = True
            
            # === CLASS DEFINITIONS ===
            elif isinstance(node, ast.ClassDef):
                extraction.classes.append(node.name)
                
                # Extract class docstring
                docstring = self._get_docstring(node)
                if docstring:
                    extraction.class_docs[node.name] = docstring[:200]
                
                # Extract method signatures with class prefix
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        method_name = item.name
                        qualified_name = f"{node.name}.{method_name}"
                        sig = self._extract_signature(item, is_async=isinstance(item, ast.AsyncFunctionDef))
                        sig.is_method = True
                        extraction.function_signatures[qualified_name] = sig
                        
                        # Also store __init__ as the class name for constructor calls
                        if method_name == "__init__":
                            extraction.function_signatures[node.name] = sig
    
    def _get_docstring(self, node) -> Optional[str]:
        """Extract docstring from a function or class node."""
        if not node.body:
            return None
        first = node.body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
            if isinstance(first.value.value, str):
                # Clean up the docstring
                doc = first.value.value.strip()
                # Get first paragraph only
                doc = doc.split('\n\n')[0]
                # Collapse whitespace
                doc = ' '.join(doc.split())
                return doc
        return None
    
    def _extract_signature(self, node, is_async: bool = False) -> FunctionSignature:
        """
        Extract complete function signature for validation.
        
        Captures:
        - All parameter names
        - Which params have defaults (optional)
        - *args and **kwargs presence
        - Return type annotation (if present)
        """
        args = node.args
        
        # Get all positional args (including positional-only in Python 3.8+)
        all_args = []
        if hasattr(args, 'posonlyargs'):
            all_args.extend(arg.arg for arg in args.posonlyargs)
        all_args.extend(arg.arg for arg in args.args)
        
        # Keyword-only args
        kwonly = [arg.arg for arg in args.kwonlyargs]
        
        # All params
        all_params = all_args + kwonly
        
        # Figure out which are required vs optional
        # defaults apply to the LAST n args
        num_defaults = len(args.defaults)
        if num_defaults > 0:
            required_params = all_args[:-num_defaults]
            optional_params = all_args[-num_defaults:]
        else:
            required_params = all_args.copy()
            optional_params = []
        
        # kwonly args with defaults are optional
        num_kw_defaults = sum(1 for d in args.kw_defaults if d is not None)
        if kwonly:
            for i, kw in enumerate(kwonly):
                if i < len(args.kw_defaults) and args.kw_defaults[i] is not None:
                    optional_params.append(kw)
                else:
                    required_params.append(kw)
        
        # Check if this looks like a method (first param is self/cls)
        is_method = len(all_args) > 0 and all_args[0] in ('self', 'cls')
        if is_method and all_args[0] in required_params:
            required_params.remove(all_args[0])
        
        # Return type
        return_type = None
        if node.returns:
            try:
                return_type = ast.unparse(node.returns)
            except:
                return_type = "?"
        
        return FunctionSignature(
            name=node.name,
            params=all_params,
            required_params=required_params,
            optional_params=optional_params,
            has_var_positional=args.vararg is not None,
            has_var_keyword=args.kwarg is not None,
            return_type=return_type,
            is_async=is_async,
            is_method=is_method
        )
    
    def _extract_todos(self, content: str, extraction: CodeExtraction):
        """Extract TODO/FIXME comments."""
        for i, line in enumerate(content.splitlines(), 1):
            match = self.TODO_PATTERN.search(line)
            if match:
                tag, text = match.groups()
                text = text.strip()[:100]  # Truncate long TODOs
                
                if tag.upper() == 'FIXME':
                    extraction.fixmes.append((text, i))
                else:
                    extraction.todos.append((text, i))
    
    def _detect_patterns(self, content: str, extraction: CodeExtraction):
        """Detect code patterns."""
        # Test detection
        if any(imp in ['pytest', 'unittest'] for imp in extraction.imports):
            extraction.has_tests = True
        
        # Async detection (backup if no async functions found)
        if not extraction.has_async:
            if 'async ' in content or 'await ' in content:
                extraction.has_async = True


# ═══════════════════════════════════════════════════════════════════════════════
# CODEGRAPH ADAPTER
# ═══════════════════════════════════════════════════════════════════════════════

class CodeGraphAdapter:
    """
    Converts code extractions into BeliefStore beliefs.
    
    Bridges the gap between AST parsing and symbolic reasoning.
    """
    
    def __init__(self, belief_store: BeliefStore, project_root: Path):
        self.belief_store = belief_store
        self.project_root = project_root
        self.parser = PythonASTParser()
        
        # Track processed files
        self._processed_files: Dict[str, float] = {}  # path -> mtime
    
    def process_file(self, file_path: Path) -> int:
        """
        Process a single file: extract → convert → store beliefs.
        
        Returns number of beliefs created.
        """
        # Invalidate old beliefs for this file
        self.belief_store.invalidate_file(str(file_path))
        
        # Parse file
        extraction = self.parser.parse(file_path)
        
        # Convert to beliefs
        beliefs = self._extraction_to_beliefs(extraction)
        
        # Store beliefs
        for belief in beliefs:
            self.belief_store.add(belief)
        
        # Track processed
        self._processed_files[str(file_path)] = extraction.last_modified
        
        return len(beliefs)
    
    def _extraction_to_beliefs(self, extraction: CodeExtraction) -> List[Belief]:
        """Convert CodeExtraction to list of Beliefs."""
        beliefs = []
        file_subject = f"file:{Path(extraction.file_path).name}"
        
        # === IMPORT BELIEFS ===
        for imp in extraction.imports:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="imports",
                object=imp,
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path
            ))
        
        # === FRAMEWORK/PROJECT STYLE ===
        detected_frameworks = self._detect_frameworks(extraction)
        for framework in detected_frameworks:
            beliefs.append(Belief(
                subject="project",
                predicate="uses",
                object=framework,
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=0.9,
                file_path=extraction.file_path
            ))
        
        # === PATTERN BELIEFS ===
        if extraction.has_async:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="has_pattern",
                object="async",
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path
            ))
        
        if extraction.has_type_hints:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="has_pattern",
                object="type_hints",
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path
            ))
        
        if extraction.has_tests:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="has_pattern",
                object="tests",
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path
            ))
        
        if extraction.has_docstrings:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="has_pattern",
                object="docstrings",
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path
            ))
        
        # === FUNCTION/CLASS DEFINITIONS ===
        for func_name in extraction.functions:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="defines_function",
                object=func_name,
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path
            ))
            # Add docstring as semantic belief if available
            if func_name in extraction.function_docs:
                beliefs.append(Belief(
                    subject=f"function:{func_name}",
                    predicate="does",
                    object=extraction.function_docs[func_name],
                    belief_type=BeliefType.FACT,
                    source=BeliefSource.CODE_ANALYSIS,
                    confidence=1.0,
                    file_path=extraction.file_path
                ))
            # Add signature belief for validation
            if func_name in extraction.function_signatures:
                sig = extraction.function_signatures[func_name]
                # Format: "param1, param2=default, *args, **kwargs"
                sig_str = ", ".join(sig.params)
                if sig.has_var_positional:
                    sig_str += ", *args" if sig_str else "*args"
                if sig.has_var_keyword:
                    sig_str += ", **kwargs" if sig_str else "**kwargs"
                beliefs.append(Belief(
                    subject=f"function:{func_name}",
                    predicate="accepts",
                    object=sig_str,
                    belief_type=BeliefType.FACT,
                    source=BeliefSource.CODE_ANALYSIS,
                    confidence=1.0,
                    file_path=extraction.file_path
                ))
        
        # Async functions too
        for func_name in extraction.async_functions:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="defines_function",
                object=func_name,
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path
            ))
            # Signature for async functions
            if func_name in extraction.function_signatures:
                sig = extraction.function_signatures[func_name]
                sig_str = ", ".join(sig.params)
                if sig.has_var_positional:
                    sig_str += ", *args" if sig_str else "*args"
                if sig.has_var_keyword:
                    sig_str += ", **kwargs" if sig_str else "**kwargs"
                beliefs.append(Belief(
                    subject=f"function:{func_name}",
                    predicate="accepts",
                    object=sig_str,
                    belief_type=BeliefType.FACT,
                    source=BeliefSource.CODE_ANALYSIS,
                    confidence=1.0,
                    file_path=extraction.file_path
                ))
            if func_name in extraction.function_docs:
                beliefs.append(Belief(
                    subject=f"function:{func_name}",
                    predicate="does",
                    object=extraction.function_docs[func_name],
                    belief_type=BeliefType.FACT,
                    source=BeliefSource.CODE_ANALYSIS,
                    confidence=1.0,
                    file_path=extraction.file_path
                ))
        
        for class_name in extraction.classes:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="defines_class",
                object=class_name,
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path
            ))
            # Add class docstring as semantic belief
            if class_name in extraction.class_docs:
                beliefs.append(Belief(
                    subject=f"class:{class_name}",
                    predicate="does",
                    object=extraction.class_docs[class_name],
                    belief_type=BeliefType.FACT,
                    source=BeliefSource.CODE_ANALYSIS,
                    confidence=1.0,
                    file_path=extraction.file_path
                ))
            # Add constructor signature (for validation)
            if class_name in extraction.function_signatures:
                sig = extraction.function_signatures[class_name]
                sig_str = ", ".join(sig.params)
                if sig.has_var_positional:
                    sig_str += ", *args" if sig_str else "*args"
                if sig.has_var_keyword:
                    sig_str += ", **kwargs" if sig_str else "**kwargs"
                beliefs.append(Belief(
                    subject=f"class:{class_name}",
                    predicate="accepts",
                    object=sig_str,
                    belief_type=BeliefType.FACT,
                    source=BeliefSource.CODE_ANALYSIS,
                    confidence=1.0,
                    file_path=extraction.file_path
                ))
        
        # === TODO BELIEFS ===
        for text, line in extraction.todos:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="has_todo",
                object=text[:50],
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path,
                line_number=line
            ))
        
        for text, line in extraction.fixmes:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="has_fixme",
                object=text[:50],
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path,
                line_number=line
            ))
        
        # === ERROR BELIEFS ===
        for error_msg, line in extraction.syntax_errors:
            beliefs.append(Belief(
                subject=file_subject,
                predicate="has_error",
                object=f"SyntaxError:{error_msg[:30]}",
                belief_type=BeliefType.FACT,
                source=BeliefSource.CODE_ANALYSIS,
                confidence=1.0,
                file_path=extraction.file_path,
                line_number=line
            ))
        
        return beliefs
    
    def _detect_frameworks(self, extraction: CodeExtraction) -> List[str]:
        """Detect which frameworks/libraries are in use."""
        detected = []
        
        for framework, markers in PythonASTParser.FRAMEWORK_MARKERS.items():
            # Check if any marker is in imports
            for marker in markers:
                if marker in extraction.imports:
                    detected.append(framework)
                    break
                # Check from_imports
                for module, names in extraction.from_imports.items():
                    if marker in names:
                        detected.append(framework)
                        break
        
        return list(set(detected))
    
    def scan_project(self, patterns: List[str] = None, force: bool = False) -> Dict:
        """
        Scan entire project for code beliefs.
        
        Uses INCREMENTAL SCANNING: only re-parses files that changed since last scan.
        This avoids burning CPU on AST parsing for unchanged files.
        
        Args:
            patterns: Glob patterns to match (default: ['**/*.py'])
            force: If True, ignore cache and reprocess all files
        
        Returns dict with scan statistics.
        """
        patterns = patterns or ['**/*.py']
        total_beliefs = 0
        files_processed = 0
        files_skipped = 0
        
        for pattern in patterns:
            for file_path in self.project_root.glob(pattern):
                if self._should_skip(file_path):
                    continue
                
                # INCREMENTAL: Check if file needs reprocessing
                if not force and not self._needs_reprocessing(file_path):
                    files_skipped += 1
                    continue
                    
                total_beliefs += self.process_file(file_path)
                files_processed += 1
        
        # Get summary stats
        summary = self.get_project_summary()
        
        return {
            "files_processed": files_processed,
            "files_skipped": files_skipped,
            "files_total": files_processed + files_skipped,
            "total_beliefs": total_beliefs,
            "imports": summary.get("imports", []),
            "frameworks": summary.get("frameworks", []),
            "patterns": summary.get("patterns", []),
            "todos": summary.get("todos", 0),
            "errors": summary.get("errors", 0)
        }
    
    def _needs_reprocessing(self, file_path: Path) -> bool:
        """
        Check if file needs reprocessing based on modification time.
        
        Returns True if:
        - File hasn't been processed before
        - File has been modified since last processing
        - File doesn't exist (will fail gracefully in process_file)
        """
        path_str = str(file_path)
        
        # Never processed → needs processing
        if path_str not in self._processed_files:
            return True
        
        # Get current mtime
        try:
            current_mtime = file_path.stat().st_mtime
        except OSError:
            # File doesn't exist or can't be read → try anyway
            return True
        
        # Compare with stored mtime
        stored_mtime = self._processed_files[path_str]
        return current_mtime > stored_mtime
    
    def _should_skip(self, path: Path) -> bool:
        """Check if path should be skipped (blacklisted directories)."""
        skip_dirs = {
            '.git', '__pycache__', 'node_modules', 
            '.venv', 'venv', '.tox', 'dist', 'build',
            '.eggs', '*.egg-info'
        } 
        return any(part in skip_dirs for part in path.parts)
    
    def invalidate_file(self, file_path: str):
        """
        Invalidate cached state for a file, forcing reprocess on next scan.
        
        Call this when you know a file has changed (e.g., from file watcher).
        """
        if file_path in self._processed_files:
            del self._processed_files[file_path]
    
    def invalidate_all(self):
        """Clear all cached state, forcing full rescan."""
        self._processed_files.clear()
    
    def get_project_summary(self) -> Dict:
        """Get summary of project beliefs."""
        all_beliefs = self.belief_store.get_code_beliefs()
        
        imports = set()
        frameworks = set()
        patterns = set()
        todos = 0
        errors = 0
        
        for belief in all_beliefs:
            if belief.predicate == "imports":
                imports.add(belief.object)
            elif belief.predicate == "uses":
                frameworks.add(belief.object)
            elif belief.predicate == "has_pattern":
                patterns.add(belief.object)
            elif belief.predicate in ("has_todo", "has_fixme"):
                todos += 1
            elif belief.predicate == "has_error":
                errors += 1
        
        return {
            "files_processed": len(self._processed_files),
            "total_beliefs": len(all_beliefs),
            "imports": sorted(imports),
            "frameworks": sorted(frameworks),
            "patterns": sorted(patterns),
            "todos": todos,
            "errors": errors
        }
    
    def __repr__(self):
        return f"CodeGraphAdapter(files={len(self._processed_files)}, root={self.project_root})"

