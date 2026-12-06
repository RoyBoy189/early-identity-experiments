import sys
import logging
import uuid
from typing import List, Optional, Any
from pathlib import Path
from pygls.server import LanguageServer
from pygls.lsp.types import (
    TEXT_DOCUMENT_DID_OPEN,
    TEXT_DOCUMENT_DID_CHANGE,
    TEXT_DOCUMENT_DID_SAVE,
    TEXT_DOCUMENT_CODE_LENS,
    TEXT_DOCUMENT_HOVER,
    Diagnostic,
    DiagnosticSeverity,
    Range,
    Position,
    CodeLens,
    Command,
    Hover,
    MarkupContent,
    MarkupKind,
    DidOpenTextDocumentParams,
    DidChangeTextDocumentParams,
    DidSaveTextDocumentParams,
    CodeLensParams,
    HoverParams,
)

# --- MERCY IMPORTS ---
from belief_store import BeliefStore
from validator import CodeValidator, ValidationSeverity
from suggestion_engine import SuggestionMode
from transparency_ledger import TransparencyLedger
from ux_integration import create_mercy_ux
from codegraph_adapter import CodeGraphAdapter

# Setup Logging
logging.basicConfig(level=logging.INFO, filename="mercy_lsp.log")

class MercyLSPServer(LanguageServer):
    def __init__(self):
        super().__init__("mercy-lsp", "v4.0.0")

        # Initialize the Brain
        self.belief_store = BeliefStore()

        # Strategy 3: Use PID-controlled adaptive suggestions
        from suggestion_engine import AdaptiveSuggestionEngine
        self.suggestion_engine = AdaptiveSuggestionEngine(
            auto_threshold=0.8,
            passive_threshold=0.3,
            target_acceptance=0.7,
            use_pid=True  # Strategy 3 enabled
        )

        # Strategy 1: Validator with LSP fallback (self-reference for LSP client)
        # Note: We'll set lsp_client after initialization
        self.validator = CodeValidator(self.belief_store, lsp_client=None)

        # Create UX with adaptive suggestions enabled
        self.ux = create_mercy_ux(
            self.belief_store,
            enable_adaptive_suggestions=True
        )

        self.ledger = TransparencyLedger()

        # Cache for CodeLens commands
        self.active_suggestions = {}

        # Strategy 6: Track proto-symbol graduations for UI display
        self.recent_graduations = []  # List of (symbol, timestamp) tuples 

        # Code graph adapter for belief population
        self.codegraph = CodeGraphAdapter(self.belief_store, Path.cwd())

    def _update_code_beliefs(self, file_path: str) -> int:
        """
        Parse a file and populate code beliefs.
        """
        path = Path(file_path)
        if not path.exists() or not path.is_file():
            return 0
        if path.suffix.lower() != ".py":
            return 0
        return self.codegraph.process_file(path)

mercy_server = MercyLSPServer()

# ══════════════════════════════════════════════════════════════════════════════
# 1. THE VALIDATOR -> DIAGNOSTICS (Purple Squiggles)
# ══════════════════════════════════════════════════════════════════════════════

def _validate(ls: MercyLSPServer, uri: str, content: str):
    """
    Run MERCY Validator and publish squiggles.

    Strategy 1: Uses LSP fallback and wildcard dampening.
    """
    # 1. Run the "Hallucination Compiler" with context
    # Extract file path from URI
    import urllib.parse
    file_path = urllib.parse.unquote(uri.replace('file://', ''))

    # Populate beliefs from code analysis for this file
    ls._update_code_beliefs(file_path)

    # Strategy 1: Validate with context for LSP fallback
    results = ls.validator.validate(content, context_file=file_path)

    diagnostics = []

    # 2. Convert MERCY ValidationIssues to LSP Diagnostics
    if hasattr(results, 'issues'):
        for issue in results.issues:
            # Map Severity: MERCY Error -> VSCode Error, MERCY Warning -> VSCode Warning
            severity = DiagnosticSeverity.Error
            if issue.severity.name == "WARNING":
                severity = DiagnosticSeverity.Warning
            elif issue.severity.name == "INFO":
                severity = DiagnosticSeverity.Information

            # Create the Range (Where to squiggle)
            # LSP is 0-indexed, AST is often 1-indexed
            line = max(0, issue.line - 1)
            col = max(0, issue.column)
            
            d = Diagnostic(
                range=Range(
                    start=Position(line=line, character=col),
                    end=Position(line=line, character=col + 10) # Approximation if length unknown
                ),
                message=f"[MERCY] {issue.message}",
                severity=severity,
                source="MERCY",
                code="epistemic_check"  # ID for quick fixes
            )
            diagnostics.append(d)

    # 3. Publish to Editor
    ls.publish_diagnostics(uri, diagnostics)

    # 4. Update Status Bar with enhanced metrics (Strategies 1, 3, 6)
    # VS Code client will listen for this log to update the footer
    status_parts = []

    # Base status
    if not diagnostics:
        status_parts.append("STABLE 🟢")
    else:
        status_parts.append(f"CONFLICTS ({len(diagnostics)}) 🔴")

    # Strategy 1 metrics
    if hasattr(results, 'functions_lsp_verified') and results.functions_lsp_verified > 0:
        status_parts.append(f"LSP:{results.functions_lsp_verified}")
    if hasattr(results, 'wildcard_imports') and results.wildcard_imports > 0:
        status_parts.append(f"WC:{results.wildcard_imports}")

    # Strategy 3: PID threshold
    if hasattr(ls.suggestion_engine, 'auto_threshold'):
        threshold = ls.suggestion_engine.auto_threshold
        status_parts.append(f"T:{threshold:.2f}")

    # Strategy 6: Recent graduations
    if ls.recent_graduations:
        status_parts.append(f"GRAD:{len(ls.recent_graduations)}")

    status = " | ".join(status_parts)
    ls.show_message_log(f"STATUS_UPDATE:{status}")


@mercy_server.feature(TEXT_DOCUMENT_DID_OPEN)
async def did_open(ls: MercyLSPServer, params: DidOpenTextDocumentParams):
    _validate(ls, params.text_document.uri, params.text_document.text)

@mercy_server.feature(TEXT_DOCUMENT_DID_SAVE)
async def did_save(ls: MercyLSPServer, params: DidSaveTextDocumentParams):
    # Fetch full text since save params doesn't always contain it
    doc = ls.workspace.get_document(params.text_document.uri)
    _validate(ls, params.text_document.uri, doc.source)

@mercy_server.feature(TEXT_DOCUMENT_DID_CHANGE)
async def did_change(ls: MercyLSPServer, params: DidChangeTextDocumentParams):
    # Optional: Validate on type (debounce this in production)
    doc = ls.workspace.get_document(params.text_document.uri)
    _validate(ls, params.text_document.uri, doc.source)


# ══════════════════════════════════════════════════════════════════════════════
# 2. GHOST MODE -> CODE LENS (Passive Suggestions)
# ══════════════════════════════════════════════════════════════════════════════

@mercy_server.feature(TEXT_DOCUMENT_CODE_LENS)
async def code_lens(ls: MercyLSPServer, params: CodeLensParams) -> List[CodeLens]:
    """Provide 'Ghost Text' suggestions above functions."""
    uri = params.text_document.uri
    doc = ls.workspace.get_document(uri)
    
    # Run the Suggestion Engine
    # In reality, pass the CodingContext here
    suggestions = ls.suggestion_engine.generate_suggestions_for_file(doc.source)
    
    ls.active_suggestions.clear()
    lenses = []
    
    for i, sugg in enumerate(suggestions):
        if sugg.mode == SuggestionMode.SILENT:
            continue
            
        # PASSIVE suggestions = Information CodeLens
        # AUTO suggestions = Clickable Action
        
        title = f"👻 Hint: {sugg.action}"
        if sugg.mode == SuggestionMode.AUTO:
            title = f"⚡ Auto: {sugg.action}"

        # Place at top of file or relevant line
        # Assuming suggestion has a line_number property
        line = getattr(sugg, 'line_number', 0)
        
        suggestion_id = f"{i}-{uuid.uuid4().hex}"
        ls.active_suggestions[suggestion_id] = sugg

        cmd = Command(
            title=title,
            command="mercy.applySuggestion",  # Client command to handle this
            arguments=[suggestion_id, sugg.action]
        )
        
        lenses.append(CodeLens(
            range=Range(
                start=Position(line=line, character=0),
                end=Position(line=line, character=1)
            ),
            command=cmd
        ))
        
    return lenses


@mercy_server.feature("mercy/suggestionFeedback")
def suggestion_feedback(ls: MercyLSPServer, params: Any):
    """Record user feedback for a suggestion."""
    if not isinstance(params, dict):
        return

    suggestion_id = params.get("suggestionId")
    accepted = bool(params.get("accepted", False))
    user_choice = params.get("userChoice")

    if not suggestion_id:
        return

    suggestion = ls.active_suggestions.get(suggestion_id)
    if suggestion and hasattr(ls.suggestion_engine, "record_feedback"):
        ls.suggestion_engine.record_feedback(suggestion, accepted, user_choice)
        ls.active_suggestions.pop(suggestion_id, None)


# ══════════════════════════════════════════════════════════════════════════════
# 3. REALITY CHECK -> HOVER (Explanation)
# ══════════════════════════════════════════════════════════════════════════════

@mercy_server.feature(TEXT_DOCUMENT_HOVER)
async def hover(ls: MercyLSPServer, params: HoverParams) -> Optional[Hover]:
    """
    Show Transparency Ledger info when hovering over conflicts.

    Strategy 5: Shows force override indicators.
    """
    uri = params.text_document.uri
    pos = params.position

    # Check if there is a conflict at this position
    # (In prod, look up in a spatial index of active conflicts)
    conflict = ls.ledger.get_conflict_at_location(uri, pos.line)

    if conflict:
        # Strategy 5: Check if this conflict involves a force override
        force_indicator = ""
        if hasattr(conflict, 'belief') and conflict.belief:
            if hasattr(conflict.belief, 'is_force_override') and conflict.belief.is_force_override():
                force_age = conflict.belief.get_force_age_hours()
                force_indicator = f"\n\n⚡ **FORCE OVERRIDE** (age: {force_age:.1f}h)"

        # Markdown formatted tooltip
        md_text = f"""
### [!] Reality Check
**{conflict.title}**

* **Why:** {conflict.reason}
* **Priority:** {conflict.priority_explanation}
* **Suggestion:** `{conflict.new_belief_summary}`{force_indicator}
"""
        return Hover(contents=MarkupContent(kind=MarkupKind.Markdown, value=md_text))

    return None


if __name__ == "__main__":
    # Start the server on Stdio (standard input/output)
    # This is how VS Code starts it.
    mercy_server.start_io()
