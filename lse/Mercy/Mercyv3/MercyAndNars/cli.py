#!/usr/bin/env python3
"""
NarsLite CLI - Command-line interface for the coding buddy.

Commands:
    init                Initialize NarsLite in current directory
    scan                Scan project for code facts
    query <text>        Ask with context
    beliefs             List all beliefs
    rules               List all rules
    infer               Run inference cycle
    feedback <id>       Record feedback (accept/reject)
    status              Show system status
    repl                Start interactive REPL

Based on NarsLite v0.5 spec Section 10.
"""

import argparse
import sys
import os
import json
import time
from pathlib import Path
from typing import Optional, List

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from data_structures import (
    Belief, BeliefType, BeliefSource, 
    SessionState, FeedbackEvent,
    Rule, Antecedent, ActionHint
)
from belief_store import BeliefStore
from codegraph_adapter import CodeGraphAdapter
from inference_engine import InferenceEngine, create_inference_engine, get_default_coding_rules
from coding_context import (
    CodingContext, ControlVector, MercyControlPolicy, StyleHint,
    ContextBuilder, detect_task_type
)
from llm_bridge import (
    LLMBridge, LoRAConfig, create_llm_bridge,
    SystemPromptBuilder, ContextSkeletonBuilder
)


# ═══════════════════════════════════════════════════════════════════════════════
# NARSLITE CORE
# ═══════════════════════════════════════════════════════════════════════════════

class NarsLite:
    """
    Main NarsLite instance.
    
    Orchestrates all components for the coding buddy.
    """
    
    CONFIG_FILE = ".narslite.json"
    STATE_FILE = ".narslite_state.json"
    
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.config = self._load_config()
        
        # Core components
        self.belief_store = BeliefStore()
        self.session = SessionState()
        self.inference = create_inference_engine(
            self.belief_store,
            self.session,
            include_default_rules=True
        )
        self.code_adapter = CodeGraphAdapter(
            self.belief_store,
            self.project_root
        )
        self.context_builder = ContextBuilder()
        self.control_policy = MercyControlPolicy()
        
        # LLM Bridge (lazy init - only created when needed)
        self._llm_bridge: Optional[LLMBridge] = None
        
        # Load persisted state if available
        self._load_state()
    
    def _load_config(self) -> dict:
        """Load or create config."""
        config_path = self.project_root / self.CONFIG_FILE
        if config_path.exists():
            with open(config_path) as f:
                return json.load(f)
        return {
            "scan_patterns": ["**/*.py"],
            "max_beliefs": 1000,
            "inference_on_scan": True,
            # LLM configuration
            "llm": {
                "base_url": "http://localhost:8080",
                "model_name": "codellama-7b",
                "lora_adapter": None,
                "max_tokens": 512,
                "temperature": 0.7
            }
        }
    
    @property
    def llm_bridge(self) -> LLMBridge:
        """Get or create LLM bridge."""
        if self._llm_bridge is None:
            llm_config = self.config.get("llm", {})
            base_url = llm_config.get("base_url", "http://localhost:8080")
            
            # Auto-detect Ollama (uses /api/ paths)
            is_ollama = "11434" in base_url or "ollama" in base_url.lower() or "ngrok" in base_url.lower()
            
            lora_config = LoRAConfig(
                base_url=base_url,
                # Use Ollama API paths if detected
                chat_path="/api/chat" if is_ollama else "/v1/chat/completions",
                completions_path="/api/generate" if is_ollama else "/v1/completions",
                model_name=llm_config.get("model_name", "codellama-7b"),
                lora_adapter=llm_config.get("lora_adapter"),
                max_tokens=llm_config.get("max_tokens", 512),
                temperature=llm_config.get("temperature", 0.7)
            )
            self._llm_bridge = LLMBridge(self.belief_store, lora_config, self.session)
        return self._llm_bridge
    
    def _save_config(self):
        """Save config to disk."""
        config_path = self.project_root / self.CONFIG_FILE
        with open(config_path, 'w') as f:
            json.dump(self.config, f, indent=2)
    
    def _load_state(self):
        """Load persisted state (beliefs, session)."""
        state_path = self.project_root / self.STATE_FILE
        if state_path.exists():
            try:
                with open(state_path) as f:
                    state = json.load(f)
                
                # Restore beliefs
                for b_data in state.get("beliefs", []):
                    belief = Belief(
                        subject=b_data["subject"],
                        predicate=b_data["predicate"],
                        object=b_data["object"],
                        belief_type=BeliefType(b_data.get("belief_type", "fact")),
                        source=BeliefSource(b_data.get("source", 30)),
                        confidence=b_data.get("confidence", 1.0)
                    )
                    self.belief_store.add(belief)
            except Exception as e:
                print(f"Warning: Could not load state: {e}")
    
    def _save_state(self):
        """Save state to disk."""
        state_path = self.project_root / self.STATE_FILE
        
        # Only persist non-CODE beliefs (code beliefs are re-scanned)
        beliefs_to_save = [
            {
                "subject": b.subject,
                "predicate": b.predicate,
                "object": b.object,
                "belief_type": b.belief_type.value,
                "source": b.source.value,
                "confidence": b.confidence
            }
            for b in self.belief_store.get_all()
            if b.source != BeliefSource.CODE_ANALYSIS
        ]
        
        state = {
            "beliefs": beliefs_to_save,
            "session_stats": self.session.get_stats()
        }
        
        with open(state_path, 'w') as f:
            json.dump(state, f, indent=2)
    
    def scan(self, patterns: List[str] = None) -> dict:
        """Scan project for code facts."""
        patterns = patterns or self.config.get("scan_patterns", ["**/*.py"])
        scan_result = self.code_adapter.scan_project(patterns)
        
        # scan_project returns a dict with stats
        result = scan_result if isinstance(scan_result, dict) else {
            "files_processed": 0,
            "total_beliefs": scan_result if isinstance(scan_result, int) else 0
        }
        
        # Run inference if configured
        if self.config.get("inference_on_scan", True):
            inferences = self.inference.infer_until_stable()
            result["inferences"] = len(inferences)
        
        return result
    
    def query(self, text: str, current_file: str = None) -> dict:
        """
        Process a user query.
        
        Returns hints, suggestions, and action hints.
        """
        # Build context
        context = self.context_builder.build_context(
            belief_store=self.belief_store,
            user_query=text,
            current_file=current_file
        )
        
        # Get relevant beliefs for the query
        query_terms = text.lower().split()
        relevant_beliefs = []
        
        for belief in self.belief_store.get_all():
            # Simple relevance check
            b_text = f"{belief.subject} {belief.predicate} {belief.object}".lower()
            if any(term in b_text for term in query_terms):
                relevant_beliefs.append(belief)
        
        # Get action hints from recent inference
        action_hints = []
        for result in self.inference.infer_cycle():
            if result.is_action:
                action_hints.append({
                    "type": result.action_hint.action_type,
                    "description": result.action_hint.description,
                    "confidence": result.confidence,
                    "rule": result.rule.name
                })
        
        return {
            "context": {
                "language": context.language.value,
                "file_kind": context.file_kind.value,
                "task_type": context.task_type.value,
                "frustration": context.frustration_level.value
            },
            "relevant_beliefs": [
                f"{b.subject} {b.predicate} {b.object} (conf={b.confidence:.2f})"
                for b in relevant_beliefs[:10]
            ],
            "action_hints": action_hints[:5]
        }
    
    def ask(
        self, 
        text: str, 
        current_file: str = None,
        code_snippet: str = None
    ) -> dict:
        """
        Ask the LLM with full context injection.
        
        Uses NarsLite beliefs + MERCY state to build prompt.
        Returns LLM response and any extractions.
        """
        # Build context
        context = self.context_builder.build_context(
            belief_store=self.belief_store,
            user_query=text,
            current_file=current_file
        )
        
        # Get style hint (if we had MERCY integrated, this would use it)
        # For now, default to neutral
        style_hint = StyleHint.NEUTRAL
        mercy_confidence = 0.5
        
        # Query LLM
        try:
            response_text, extractions, meta = self.llm_bridge.query(
                user_query=text,
                context=context,
                current_file=current_file,
                code_snippet=code_snippet,
                mercy_confidence=mercy_confidence,
                style_hint=style_hint
            )
            
            # Apply any extractions to belief store
            if extractions:
                added = self.llm_bridge.apply_extractions(extractions)
                meta["beliefs_added"] = added
            
            return {
                "response": response_text,
                "extractions": {
                    "preferences": [p.name for p in extractions.new_preferences] if extractions else [],
                    "suggestions": [s.name for s in extractions.suggestions] if extractions else [],
                    "warnings": extractions.warnings if extractions else []
                } if extractions else None,
                "context": {
                    "language": context.language.value,
                    "task_type": context.task_type.value,
                    "frustration": context.frustration_level.value
                },
                "meta": meta
            }
        except Exception as e:
            return {
                "response": f"[ERROR: {str(e)}]",
                "extractions": None,
                "context": None,
                "meta": {"error": str(e)}
            }
    
    def add_belief(self, subject: str, predicate: str, obj: str, 
                   source: str = "observed") -> Belief:
        """Add a belief manually."""
        source_map = {
            "observed": BeliefSource.OBSERVED,
            "user": BeliefSource.USER_CORRECTION,
            "inferred": BeliefSource.INFERRED
        }
        
        belief = Belief(
            subject=subject,
            predicate=predicate,
            object=obj,
            source=source_map.get(source, BeliefSource.OBSERVED)
        )
        return self.belief_store.add(belief)
    
    def record_feedback(self, suggestion_id: str, accepted: bool) -> bool:
        """Record feedback on a suggestion."""
        # Find the rule that generated this suggestion
        for rule in self.inference.rules:
            if rule.name == suggestion_id or suggestion_id in rule.name:
                if accepted:
                    rule.times_accepted += 1
                else:
                    rule.times_rejected += 1
                
                was_inhibited = self.session.record_feedback(rule.name, accepted)
                return was_inhibited
        
        return False
    
    def get_status(self) -> dict:
        """Get overall system status."""
        return {
            "project_root": str(self.project_root),
            "beliefs": self.belief_store.get_stats(),
            "inference": self.inference.get_stats(),
            "session": self.session.get_stats()
        }
    
    def close(self):
        """Save state and cleanup."""
        self._save_state()


# ═══════════════════════════════════════════════════════════════════════════════
# CLI COMMANDS
# ═══════════════════════════════════════════════════════════════════════════════

def cmd_init(args):
    """Initialize NarsLite in current directory."""
    project_root = Path(args.path or ".").resolve()
    
    nars = NarsLite(project_root)
    nars._save_config()
    
    print(f"Initialized NarsLite in {project_root}")
    print(f"Config file: {nars.CONFIG_FILE}")
    print(f"Run 'narslite scan' to extract code facts")


def cmd_scan(args):
    """Scan project for code facts."""
    project_root = Path(args.path or ".").resolve()
    nars = NarsLite(project_root)
    
    print(f"Scanning {project_root}...")
    result = nars.scan()
    
    print(f"\nScan complete:")
    print(f"  Files processed: {result.get('files_processed', 0)}")
    print(f"  Beliefs created: {result.get('total_beliefs', 0)}")
    print(f"  Inferences made: {result.get('inferences', 0)}")
    
    if args.verbose:
        print(f"\nFrameworks detected: {result.get('frameworks', [])}")
        print(f"Patterns detected: {result.get('patterns', [])}")
        print(f"TODOs/FIXMEs: {result.get('todos', 0)}")
    
    nars.close()


def cmd_beliefs(args):
    """List beliefs in the store."""
    project_root = Path(args.path or ".").resolve()
    nars = NarsLite(project_root)
    
    beliefs = nars.belief_store.get_all()
    
    # Filter by type if specified
    if args.type:
        type_map = {
            "fact": BeliefType.FACT,
            "goal": BeliefType.GOAL,
            "preference": BeliefType.PREFERENCE,
            "inferred": BeliefType.INFERRED
        }
        filter_type = type_map.get(args.type.lower())
        if filter_type:
            beliefs = [b for b in beliefs if b.belief_type == filter_type]
    
    # Filter by source if specified
    if args.source:
        source_map = {
            "code": BeliefSource.CODE_ANALYSIS,
            "observed": BeliefSource.OBSERVED,
            "inferred": BeliefSource.INFERRED,
            "mercy": BeliefSource.MERCY,
            "user": BeliefSource.USER_CORRECTION
        }
        filter_source = source_map.get(args.source.lower())
        if filter_source:
            beliefs = [b for b in beliefs if b.source == filter_source]
    
    print(f"\n{len(beliefs)} beliefs:\n")
    
    for belief in beliefs:
        conf_bar = "#" * int(belief.confidence * 10)
        print(f"  {belief.subject} {belief.predicate} {belief.object}")
        print(f"    [{conf_bar:<10}] {belief.confidence:.2f} | {belief.source.name}")
        print()
    
    nars.close()


def cmd_rules(args):
    """List inference rules."""
    project_root = Path(args.path or ".").resolve()
    nars = NarsLite(project_root)
    
    print(f"\n{len(nars.inference.rules)} rules:\n")
    
    for rule in nars.inference.rules:
        inhibited = nars.session.should_suppress_suggestion(rule.name)
        status = "[INHIBITED]" if inhibited else ""
        
        print(f"  {rule.name} {status}")
        print(f"    Antecedents:")
        for ant in rule.antecedents:
            neg = "NOT " if ant.negated else ""
            print(f"      - {neg}{ant.subject} {ant.predicate} {ant.object}")
        
        if rule.consequent:
            print(f"    Consequent: {rule.consequent[0]} {rule.consequent[1]} {rule.consequent[2]}")
        elif rule.action_hint:
            print(f"    Action: {rule.action_hint.description}")
        
        print(f"    Confidence: {rule.feedback_adjusted_confidence:.2f}")
        print(f"    Feedback: +{rule.times_accepted} / -{rule.times_rejected}")
        print()
    
    nars.close()


def cmd_infer(args):
    """Run inference cycle."""
    project_root = Path(args.path or ".").resolve()
    nars = NarsLite(project_root)
    
    print("Running inference...")
    results = nars.inference.infer_until_stable(max_cycles=args.max_cycles)
    
    print(f"\n{len(results)} inferences made:\n")
    
    for result in results:
        if result.is_belief:
            print(f"  [DERIVED] {result.derived_belief.subject} {result.derived_belief.predicate} {result.derived_belief.object}")
            print(f"    via rule: {result.rule.name}, conf={result.confidence:.2f}")
        elif result.is_action:
            print(f"  [ACTION] {result.action_hint.action_type}: {result.action_hint.description}")
            print(f"    via rule: {result.rule.name}, conf={result.confidence:.2f}")
        print()
    
    nars.close()


def cmd_query(args):
    """Query with context."""
    project_root = Path(args.path or ".").resolve()
    nars = NarsLite(project_root)
    
    query_text = " ".join(args.text)
    print(f"\nQuery: {query_text}\n")
    
    result = nars.query(query_text, args.file)
    
    print("Context:")
    for k, v in result["context"].items():
        print(f"  {k}: {v}")
    
    if result["relevant_beliefs"]:
        print(f"\nRelevant beliefs:")
        for b in result["relevant_beliefs"]:
            print(f"  - {b}")
    
    if result["action_hints"]:
        print(f"\nAction hints:")
        for hint in result["action_hints"]:
            print(f"  [{hint['type']}] {hint['description']} (conf={hint['confidence']:.2f})")
    
    nars.close()


def cmd_ask(args):
    """Ask LLM with NarsLite context injection."""
    project_root = Path(args.path or ".").resolve()
    nars = NarsLite(project_root)
    
    # Scan first to get context (unless --no-scan)
    if not args.no_scan:
        print("Scanning project for context...")
        nars.scan()
    
    query_text = " ".join(args.text)
    
    # Read code snippet if file provided
    code_snippet = None
    if args.file and Path(args.file).exists():
        try:
            code_snippet = Path(args.file).read_text(encoding='utf-8')
            if len(code_snippet) > 3000:
                code_snippet = code_snippet[:3000] + "\n... (truncated)"
        except Exception:
            pass
    
    print(f"\nAsking: {query_text}")
    print("-" * 50)
    
    result = nars.ask(query_text, args.file, code_snippet)
    
    # Show response
    print(f"\n{result['response']}\n")
    
    # Show extractions if any
    if result.get("extractions"):
        ext = result["extractions"]
        if ext.get("preferences"):
            print(f"\nExtracted preferences: {', '.join(ext['preferences'])}")
        if ext.get("suggestions"):
            print(f"Suggested tools: {', '.join(ext['suggestions'])}")
        if ext.get("warnings"):
            print(f"Warnings: {', '.join(ext['warnings'])}")
    
    # Show metadata
    if args.verbose and result.get("meta"):
        meta = result["meta"]
        print(f"\n[Tokens: in={meta.get('tokens_in', '?')}, out={meta.get('tokens_out', '?')}]")
        if meta.get("beliefs_added"):
            print(f"[Beliefs added: {meta['beliefs_added']}]")
    
    nars.close()


def cmd_feedback(args):
    """Record feedback on a suggestion."""
    project_root = Path(args.path or ".").resolve()
    nars = NarsLite(project_root)
    
    accepted = args.action == "accept"
    was_inhibited = nars.record_feedback(args.id, accepted)
    
    action_word = "Accepted" if accepted else "Rejected"
    print(f"{action_word} suggestion '{args.id}'")
    
    if was_inhibited:
        print(f"  Rule '{args.id}' has been inhibited (3 strikes)")
    
    nars.close()


def cmd_status(args):
    """Show system status."""
    project_root = Path(args.path or ".").resolve()
    nars = NarsLite(project_root)
    
    status = nars.get_status()
    
    print(f"\nNarsLite Status")
    print("=" * 40)
    print(f"\nProject: {status['project_root']}")
    
    print(f"\nBeliefs:")
    b_stats = status['beliefs']
    print(f"  Total: {b_stats['total_beliefs']} / {b_stats['capacity']} ({b_stats['usage_pct']:.1f}%)")
    print(f"  By type: {b_stats['by_type']}")
    print(f"  By source: {b_stats['by_source']}")
    print(f"  Files tracked: {b_stats['files_tracked']}")
    
    print(f"\nInference:")
    i_stats = status['inference']
    print(f"  Rules: {i_stats['active_rules']} active / {i_stats['total_rules']} total")
    print(f"  Inhibited: {i_stats['inhibited_rules']}")
    print(f"  Total inferences: {i_stats['total_inferences']}")
    
    print(f"\nSession:")
    s_stats = status['session']
    print(f"  Duration: {s_stats['session_duration']:.0f}s")
    print(f"  Acceptances: {s_stats['total_acceptances']}")
    print(f"  Rejections: {s_stats['total_rejections']}")
    
    nars.close()


def cmd_repl(args):
    """Start interactive REPL."""
    project_root = Path(args.path or ".").resolve()
    nars = NarsLite(project_root)
    
    print(f"\nNarsLite REPL - {project_root}")
    print("=" * 50)
    print("Commands:")
    print("  scan           - Scan project for code facts")
    print("  beliefs        - List all beliefs")
    print("  rules          - List all rules")
    print("  infer          - Run inference cycle")
    print("  add <s> <p> <o> - Add a belief")
    print("  query <text>   - Query with context (no LLM)")
    print("  ask <text>     - Ask LLM with full context")
    print("  accept <id>    - Accept a suggestion")
    print("  reject <id>    - Reject a suggestion")
    print("  status         - Show status")
    print("  help           - Show this help")
    print("  quit / exit    - Exit REPL")
    print()
    
    while True:
        try:
            line = input("narslite> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break
        
        if not line:
            continue
        
        parts = line.split()
        cmd = parts[0].lower()
        cmd_args = parts[1:]
        
        try:
            if cmd in ("quit", "exit", "q"):
                print("Bye!")
                break
            
            elif cmd == "help":
                print("Commands: scan, beliefs, rules, infer, add, query, accept, reject, status, quit")
            
            elif cmd == "scan":
                result = nars.scan()
                print(f"Scanned: {result.get('files_processed', 0)} files, {result.get('total_beliefs', 0)} beliefs")
            
            elif cmd == "beliefs":
                beliefs = nars.belief_store.get_all()
                print(f"\n{len(beliefs)} beliefs:")
                for b in beliefs[:20]:  # Limit output
                    print(f"  {b.subject} {b.predicate} {b.object} ({b.confidence:.2f})")
                if len(beliefs) > 20:
                    print(f"  ... and {len(beliefs) - 20} more")
            
            elif cmd == "rules":
                for rule in nars.inference.rules:
                    inhibited = "[X]" if nars.session.should_suppress_suggestion(rule.name) else "[ ]"
                    print(f"  {inhibited} {rule.name}")
            
            elif cmd == "infer":
                results = nars.inference.infer_cycle()
                print(f"Made {len(results)} inferences")
                for r in results[:5]:
                    if r.is_belief:
                        print(f"  -> {r.derived_belief.subject} {r.derived_belief.predicate} {r.derived_belief.object}")
                    elif r.is_action:
                        print(f"  -> [{r.action_hint.action_type}] {r.action_hint.description}")
            
            elif cmd == "add" and len(cmd_args) >= 3:
                subject, predicate, obj = cmd_args[0], cmd_args[1], " ".join(cmd_args[2:])
                belief = nars.add_belief(subject, predicate, obj)
                print(f"Added: {belief}")
            
            elif cmd == "query" and cmd_args:
                query_text = " ".join(cmd_args)
                result = nars.query(query_text)
                print(f"Context: {result['context']}")
                if result['action_hints']:
                    print("Hints:")
                    for h in result['action_hints']:
                        print(f"  - {h['description']}")
            
            elif cmd == "ask" and cmd_args:
                query_text = " ".join(cmd_args)
                print(f"Asking LLM: {query_text}")
                result = nars.ask(query_text)
                if "error" in result.get("meta", {}):
                    print(f"Error: {result['meta']['error']}")
                else:
                    print(f"\n{result['response']}")
                    if result.get("extractions"):
                        ext = result["extractions"]
                        if ext.get("preferences"):
                            print(f"\n[Extracted: {', '.join(ext['preferences'])}]")
            
            elif cmd == "accept" and cmd_args:
                nars.record_feedback(cmd_args[0], True)
                print(f"Accepted: {cmd_args[0]}")
            
            elif cmd == "reject" and cmd_args:
                was_inhibited = nars.record_feedback(cmd_args[0], False)
                print(f"Rejected: {cmd_args[0]}")
                if was_inhibited:
                    print(f"  Rule inhibited!")
            
            elif cmd == "status":
                status = nars.get_status()
                print(f"Beliefs: {status['beliefs']['total_beliefs']}")
                print(f"Rules: {status['inference']['active_rules']} active")
                print(f"Inhibited: {status['inference']['inhibited_rules']}")
            
            else:
                print(f"Unknown command: {cmd}")
                print("Type 'help' for available commands")
        
        except Exception as e:
            print(f"Error: {e}")
    
    nars.close()


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        prog="narslite",
        description="NarsLite - Symbolic reasoning for the coding buddy"
    )
    parser.add_argument("--path", "-p", help="Project root path", default=".")
    
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    # init
    init_parser = subparsers.add_parser("init", help="Initialize NarsLite")
    
    # scan
    scan_parser = subparsers.add_parser("scan", help="Scan project for code facts")
    scan_parser.add_argument("--verbose", "-v", action="store_true")
    
    # beliefs
    beliefs_parser = subparsers.add_parser("beliefs", help="List beliefs")
    beliefs_parser.add_argument("--type", "-t", choices=["fact", "goal", "preference", "inferred"])
    beliefs_parser.add_argument("--source", "-s", choices=["code", "observed", "inferred", "mercy", "user"])
    
    # rules
    rules_parser = subparsers.add_parser("rules", help="List inference rules")
    
    # infer
    infer_parser = subparsers.add_parser("infer", help="Run inference cycle")
    infer_parser.add_argument("--max-cycles", "-n", type=int, default=5)
    
    # query
    query_parser = subparsers.add_parser("query", help="Query with context")
    query_parser.add_argument("text", nargs="+", help="Query text")
    query_parser.add_argument("--file", "-f", help="Current file context")
    
    # ask (LLM query)
    ask_parser = subparsers.add_parser("ask", help="Ask LLM with full context")
    ask_parser.add_argument("text", nargs="+", help="Question for LLM")
    ask_parser.add_argument("--file", "-f", help="Current file for context")
    ask_parser.add_argument("--no-scan", action="store_true", help="Skip project scan")
    ask_parser.add_argument("--verbose", "-v", action="store_true", help="Show metadata")
    
    # feedback
    feedback_parser = subparsers.add_parser("feedback", help="Record feedback")
    feedback_parser.add_argument("action", choices=["accept", "reject"])
    feedback_parser.add_argument("id", help="Suggestion/rule ID")
    
    # status
    status_parser = subparsers.add_parser("status", help="Show system status")
    
    # repl
    repl_parser = subparsers.add_parser("repl", help="Start interactive REPL")
    
    args = parser.parse_args()
    
    if args.command == "init":
        cmd_init(args)
    elif args.command == "scan":
        cmd_scan(args)
    elif args.command == "beliefs":
        cmd_beliefs(args)
    elif args.command == "rules":
        cmd_rules(args)
    elif args.command == "infer":
        cmd_infer(args)
    elif args.command == "query":
        cmd_query(args)
    elif args.command == "ask":
        cmd_ask(args)
    elif args.command == "feedback":
        cmd_feedback(args)
    elif args.command == "status":
        cmd_status(args)
    elif args.command == "repl":
        cmd_repl(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

