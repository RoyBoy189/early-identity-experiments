"""
SchematicEyes - Automatic spec-to-code grounding component.

Watches for changes in specification files (.md, .txt) and automatically
runs SchematicGrounder to validate code against spec.

Based on MERCY_V4_Integration.docx section 1.5
"""

import os
import time
import threading
from pathlib import Path
from typing import Set, Dict, Optional, List, Callable
from dataclasses import dataclass, field

# Optional watchdog dependency for file watching
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileModifiedEvent, FileCreatedEvent
    WATCHDOG_AVAILABLE = True
except ImportError:
    WATCHDOG_AVAILABLE = False
    Observer = None
    FileSystemEventHandler = None
    FileModifiedEvent = None
    FileCreatedEvent = None

from schematic_grounder import SchematicGrounder, GroundingResult
from data_structures import Belief, BeliefSource, BeliefType, Mapping, Mismatch
from belief_store import BeliefStore


# ═══════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class SchematicEyesConfig:
    """Configuration for SchematicEyes component."""

    # File patterns to watch
    spec_extensions: Set[str] = field(default_factory=lambda: {".md", ".txt", ".docx"})

    # Code extensions to ground against
    code_extensions: Set[str] = field(default_factory=lambda: {".py", ".js", ".ts", ".java"})

    # Debounce delay (seconds) - wait before processing after file change
    debounce_delay: float = 1.0

    # Auto-grounding enabled
    auto_ground: bool = True

    # Store mappings as beliefs
    store_beliefs: bool = True

    # Emit telemetry events
    emit_events: bool = True


# ═══════════════════════════════════════════════════════════════════════════
# TELEMETRY EVENTS
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class GroundingEvent:
    """Telemetry event for grounding operations."""
    event_type: str  # "spec_changed", "grounding_started", "grounding_completed", "spec_mismatch"
    spec_file: str
    code_file: Optional[str] = None
    timestamp: float = field(default_factory=time.time)
    data: Dict = field(default_factory=dict)


class EventEmitter:
    """Simple event emitter for telemetry."""

    def __init__(self):
        self.listeners: Dict[str, List[Callable]] = {}

    def on(self, event_type: str, callback: Callable):
        """Register event listener."""
        if event_type not in self.listeners:
            self.listeners[event_type] = []
        self.listeners[event_type].append(callback)

    def emit(self, event: GroundingEvent):
        """Emit event to all registered listeners."""
        if event.event_type in self.listeners:
            for callback in self.listeners[event.event_type]:
                try:
                    callback(event)
                except Exception as e:
                    print(f"[ERROR] Event listener failed: {e}")


# ═══════════════════════════════════════════════════════════════════════════
# FILE WATCHER
# ═══════════════════════════════════════════════════════════════════════════


if WATCHDOG_AVAILABLE:
    class SpecFileHandler(FileSystemEventHandler):
        """Handles file system events for spec files."""

        def __init__(self, eyes: 'SchematicEyes'):
            self.eyes = eyes
            self.debounce_timers: Dict[str, threading.Timer] = {}

        def on_modified(self, event):
            """Handle file modification events."""
            if isinstance(event, FileModifiedEvent) and not event.is_directory:
                self._handle_file_change(event.src_path)

        def on_created(self, event):
            """Handle file creation events."""
            if isinstance(event, FileCreatedEvent) and not event.is_directory:
                self._handle_file_change(event.src_path)

        def _handle_file_change(self, file_path: str):
            """Handle file change with debouncing."""
            # Check if this is a spec file we care about
            if not self._is_spec_file(file_path):
                return

            # Cancel existing timer for this file
            if file_path in self.debounce_timers:
                self.debounce_timers[file_path].cancel()

            # Create new debounced timer
            timer = threading.Timer(
                self.eyes.config.debounce_delay,
                lambda: self.eyes._process_spec_change(file_path)
            )
            self.debounce_timers[file_path] = timer
            timer.start()

        def _is_spec_file(self, file_path: str) -> bool:
            """Check if file is a spec file we should watch."""
            ext = Path(file_path).suffix.lower()
            return ext in self.eyes.config.spec_extensions
else:
    # Dummy class when watchdog is not available
    class SpecFileHandler:
        """Dummy handler when watchdog is not installed."""
        def __init__(self, eyes: 'SchematicEyes'):
            self.eyes = eyes


# ═══════════════════════════════════════════════════════════════════════════
# SCHEMATIC EYES - MAIN COMPONENT
# ═══════════════════════════════════════════════════════════════════════════


class SchematicEyes:
    """
    Automatic spec-to-code grounding component.

    Watches spec files and automatically runs SchematicGrounder when changes
    are detected. Stores mapping results as beliefs.

    Usage:
        eyes = SchematicEyes(belief_store, project_root=".")
        eyes.watch_directory("./docs")
        eyes.register_spec_to_code("grounding.txt", "mercy_core.py")
        eyes.start()
    """

    def __init__(
        self,
        belief_store: Optional[BeliefStore] = None,
        project_root: str = ".",
        config: Optional[SchematicEyesConfig] = None
    ):
        self.belief_store = belief_store
        self.project_root = Path(project_root).resolve()
        self.config = config or SchematicEyesConfig()

        # SchematicGrounder instance
        self.grounder = SchematicGrounder(use_llm=False)

        # Mapping from spec file to code files
        self.spec_to_code: Dict[str, List[str]] = {}

        # File system observer
        self.observer: Optional[Observer] = None
        self.handler: Optional[SpecFileHandler] = None

        # Event emitter for telemetry
        self.events = EventEmitter()

        # Statistics
        self.stats = {
            "groundings_performed": 0,
            "mismatches_detected": 0,
            "beliefs_stored": 0,
            "last_grounding": None
        }

    # ───────────────────────────────────────────────────────────────────────
    # CONFIGURATION
    # ───────────────────────────────────────────────────────────────────────

    def watch_directory(self, directory: str):
        """
        Add directory to watch for spec file changes.

        Args:
            directory: Path to directory to watch
        """
        if self.observer is None:
            self.observer = Observer()
            self.handler = SpecFileHandler(self)

        watch_path = Path(directory).resolve()
        if not watch_path.exists():
            print(f"[WARNING] Directory does not exist: {watch_path}")
            return

        self.observer.schedule(self.handler, str(watch_path), recursive=True)
        print(f"[SchematicEyes] Watching: {watch_path}")

    def register_spec_to_code(self, spec_file: str, code_file: str):
        """
        Register a spec file to code file mapping.

        When spec_file changes, it will be grounded against code_file.

        Args:
            spec_file: Path to specification file (relative to project_root)
            code_file: Path to code file (relative to project_root)
        """
        spec_path = str(Path(spec_file).resolve())
        code_path = str(Path(code_file).resolve())

        if spec_path not in self.spec_to_code:
            self.spec_to_code[spec_path] = []

        if code_path not in self.spec_to_code[spec_path]:
            self.spec_to_code[spec_path].append(code_path)
            print(f"[SchematicEyes] Registered: {Path(spec_file).name} -> {Path(code_file).name}")

    def on_event(self, event_type: str, callback: Callable):
        """
        Register event listener.

        Event types:
        - "spec_changed": Spec file was modified
        - "grounding_started": Grounding operation started
        - "grounding_completed": Grounding operation completed
        - "spec_mismatch": Mismatch detected between spec and code

        Args:
            event_type: Type of event to listen for
            callback: Function to call when event occurs
        """
        self.events.on(event_type, callback)

    # ───────────────────────────────────────────────────────────────────────
    # LIFECYCLE
    # ───────────────────────────────────────────────────────────────────────

    def start(self):
        """Start watching for file changes."""
        if self.observer is None:
            print("[WARNING] No directories registered for watching")
            return

        self.observer.start()
        print("[SchematicEyes] Started watching for spec changes")

    def stop(self):
        """Stop watching for file changes."""
        if self.observer is not None:
            self.observer.stop()
            self.observer.join()
            print("[SchematicEyes] Stopped watching")

    # ───────────────────────────────────────────────────────────────────────
    # GROUNDING OPERATIONS
    # ───────────────────────────────────────────────────────────────────────

    def _process_spec_change(self, spec_file: str):
        """
        Process a spec file change.

        Called after debounce delay when a spec file is modified.

        Args:
            spec_file: Path to changed spec file
        """
        spec_path = str(Path(spec_file).resolve())

        # Emit spec_changed event
        if self.config.emit_events:
            self.events.emit(GroundingEvent(
                event_type="spec_changed",
                spec_file=spec_path
            ))

        print(f"\n[SchematicEyes] Detected change: {Path(spec_file).name}")

        # Find code files to ground against
        if spec_path not in self.spec_to_code:
            print(f"[WARNING] No code files registered for {Path(spec_file).name}")
            return

        code_files = self.spec_to_code[spec_path]

        # Ground against each registered code file
        for code_file in code_files:
            self._ground_spec_against_code(spec_path, code_file)

    def _ground_spec_against_code(self, spec_file: str, code_file: str):
        """
        Ground a spec file against a code file.

        Args:
            spec_file: Path to spec file
            code_file: Path to code file
        """
        if not self.config.auto_ground:
            return

        try:
            # Read spec and code
            with open(spec_file, 'r', encoding='utf-8') as f:
                spec_text = f.read()

            with open(code_file, 'r', encoding='utf-8') as f:
                code_text = f.read()

            # Emit grounding_started event
            if self.config.emit_events:
                self.events.emit(GroundingEvent(
                    event_type="grounding_started",
                    spec_file=spec_file,
                    code_file=code_file
                ))

            print(f"[SchematicEyes] Grounding {Path(spec_file).name} against {Path(code_file).name}...")

            # Run grounding
            result = self.grounder.ground_and_verify(spec_text, code_text)

            # Update stats
            self.stats["groundings_performed"] += 1
            self.stats["last_grounding"] = time.time()

            # Process results
            self._process_grounding_result(result, spec_file, code_file)

            # Emit grounding_completed event
            if self.config.emit_events:
                self.events.emit(GroundingEvent(
                    event_type="grounding_completed",
                    spec_file=spec_file,
                    code_file=code_file,
                    data={
                        "success": result.success,
                        "mappings_count": len(result.mappings),
                        "mismatches_count": len(result.mismatches)
                    }
                ))

            print(f"[SchematicEyes] Grounding complete: {len(result.mappings)} mappings, "
                  f"{len(result.mismatches)} mismatches")

        except Exception as e:
            print(f"[ERROR] Grounding failed: {e}")
            import traceback
            traceback.print_exc()

    def _process_grounding_result(self, result: GroundingResult, spec_file: str, code_file: str):
        """
        Process grounding result: store beliefs and emit events.

        Args:
            result: GroundingResult from SchematicGrounder
            spec_file: Path to spec file
            code_file: Path to code file
        """
        # Store mapping beliefs
        if self.config.store_beliefs and self.belief_store is not None:
            for mapping in result.mappings:
                belief = self._create_mapping_belief(mapping, spec_file, code_file)
                self.belief_store.add(belief)
                self.stats["beliefs_stored"] += 1

        # Emit mismatch events
        if self.config.emit_events:
            for mismatch in result.mismatches:
                self.stats["mismatches_detected"] += 1

                self.events.emit(GroundingEvent(
                    event_type="spec_mismatch",
                    spec_file=spec_file,
                    code_file=code_file,
                    data={
                        "severity": mismatch.severity.value,
                        "category": mismatch.category.value,
                        "schematic_part": mismatch.schematic_part,
                        "code_part": mismatch.code_part,
                        "explanation": mismatch.explanation,
                        "suggested_fix": mismatch.suggested_fix
                    }
                ))

    def _create_mapping_belief(self, mapping: Mapping, spec_file: str, code_file: str) -> Belief:
        """
        Create a Belief from a Mapping.

        Format: subject="math:X", predicate="implements", object="code:Y"

        Args:
            mapping: Mapping from SchematicGrounder
            spec_file: Path to spec file
            code_file: Path to code file

        Returns:
            Belief representing the mapping
        """
        return Belief(
            subject=f"math:{mapping.math_concept.symbol}",
            predicate="implements",
            object=f"code:{mapping.code_variable}",
            confidence=mapping.confidence,
            source=BeliefSource.OBSERVED if mapping.verified else BeliefSource.INFERRED,
            belief_type=BeliefType.GROUNDING,
            file_path=code_file,
            metadata={
                "spec_file": spec_file,
                "code_file": code_file,
                "role": mapping.math_concept.role.value,
                "reasoning": mapping.reasoning,
                "verified": mapping.verified
            }
        )

    # ───────────────────────────────────────────────────────────────────────
    # MANUAL OPERATIONS
    # ───────────────────────────────────────────────────────────────────────

    def ground_now(self, spec_file: str, code_file: str):
        """
        Manually trigger grounding operation.

        Args:
            spec_file: Path to spec file
            code_file: Path to code file
        """
        spec_path = str(Path(spec_file).resolve())
        code_path = str(Path(code_file).resolve())

        self._ground_spec_against_code(spec_path, code_path)

    def query_mappings(self, math_symbol: str) -> List[Belief]:
        """
        Query stored mappings for a mathematical symbol.

        Args:
            math_symbol: Mathematical symbol to search for (e.g., "Tr_t", "λ")

        Returns:
            List of Belief objects representing mappings for this symbol
        """
        if self.belief_store is None:
            return []

        return self.belief_store.query(subject=f"math:{math_symbol}", predicate="implements")

    def get_stats(self) -> Dict:
        """Get statistics about grounding operations."""
        return {
            **self.stats,
            "registered_specs": len(self.spec_to_code),
            "total_code_files": sum(len(codes) for codes in self.spec_to_code.values())
        }


# ═══════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════


def create_schematic_eyes(
    belief_store: Optional[BeliefStore] = None,
    project_root: str = ".",
    config: Optional[SchematicEyesConfig] = None
) -> SchematicEyes:
    """
    Create a SchematicEyes instance.

    Args:
        belief_store: BeliefStore to store mapping beliefs
        project_root: Root directory of project
        config: Optional configuration

    Returns:
        Configured SchematicEyes instance
    """
    return SchematicEyes(belief_store, project_root, config)
