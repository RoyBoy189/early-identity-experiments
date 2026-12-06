"""
The Eyes - Real-Time Code Perception for MERCY V4.

Implements:
- Two-component system: Watchdog + LSP Client (Section 4.1)
- Perception pipeline (Section 4.2)
- File watching with event bus
- Deep structural analysis via LSP
- Automatic belief updates

Based on MERCY_V4_Complete.docx Section 4
"""

import os
import time
import threading
from pathlib import Path
from typing import Optional, Dict, List, Callable, Set
from dataclasses import dataclass, field
from enum import Enum

# Optional watchdog dependency
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileModifiedEvent, FileCreatedEvent
    WATCHDOG_AVAILABLE = True
except ImportError:
    WATCHDOG_AVAILABLE = False
    Observer = None
    FileSystemEventHandler = None

from belief_store import BeliefStore
from data_structures import Belief, BeliefSource, BeliefType


# ═══════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════


@dataclass
class EyesConfig:
    """Configuration for Eyes component."""

    # File watching
    watch_extensions: Set[str] = field(default_factory=lambda: {".py", ".js", ".ts", ".java"})
    debounce_delay: float = 0.5  # Wait before processing changes

    # LSP integration
    enable_lsp: bool = True  # Enable LSP client (if available)
    lsp_timeout: float = 5.0  # LSP request timeout

    # Belief updates
    auto_update_beliefs: bool = True  # Automatically update belief store
    emit_events: bool = True


# ═══════════════════════════════════════════════════════════════════════════
# EVENT BUS
# ═══════════════════════════════════════════════════════════════════════════


class EventType(Enum):
    """Event types for perception pipeline."""
    FILE_MODIFIED = "file_modified"
    FILE_CREATED = "file_created"
    SCAN_REQUESTED = "scan_requested"
    SCAN_COMPLETED = "scan_completed"
    BELIEFS_UPDATED = "beliefs_updated"
    LSP_DIAGNOSTICS = "lsp_diagnostics"


@dataclass
class PerceptionEvent:
    """Event in perception pipeline."""
    event_type: EventType
    file_path: str
    timestamp: float = field(default_factory=time.time)
    data: Dict = field(default_factory=dict)


class EventBus:
    """Event bus for perception pipeline."""

    def __init__(self):
        self.listeners: Dict[EventType, List[Callable]] = {}

    def on(self, event_type: EventType, callback: Callable):
        """Register event listener."""
        if event_type not in self.listeners:
            self.listeners[event_type] = []
        self.listeners[event_type].append(callback)

    def emit(self, event: PerceptionEvent):
        """Emit event to listeners."""
        if event.event_type in self.listeners:
            for callback in self.listeners[event.event_type]:
                try:
                    callback(event)
                except Exception as e:
                    print(f"[ERROR] Event listener failed: {e}")


# ═══════════════════════════════════════════════════════════════════════════
# WATCHDOG - FILE SYSTEM EVENTS (NERVE ENDINGS)
# ═══════════════════════════════════════════════════════════════════════════


class CodeFileHandler(FileSystemEventHandler):
    """Handles file system events for code files."""

    def __init__(self, eyes: 'Eyes'):
        self.eyes = eyes
        self.debounce_timers: Dict[str, threading.Timer] = {}

    def on_modified(self, event):
        """Handle file modification events."""
        if not event.is_directory and self._is_code_file(event.src_path):
            self._handle_file_change(event.src_path, EventType.FILE_MODIFIED)

    def on_created(self, event):
        """Handle file creation events."""
        if not event.is_directory and self._is_code_file(event.src_path):
            self._handle_file_change(event.src_path, EventType.FILE_CREATED)

    def _is_code_file(self, file_path: str) -> bool:
        """Check if file is a code file we should watch."""
        ext = Path(file_path).suffix.lower()
        return ext in self.eyes.config.watch_extensions

    def _handle_file_change(self, file_path: str, event_type: EventType):
        """Handle file change with debouncing."""
        # Cancel existing timer
        if file_path in self.debounce_timers:
            self.debounce_timers[file_path].cancel()

        # Create debounced timer
        timer = threading.Timer(
            self.eyes.config.debounce_delay,
            lambda: self.eyes._process_file_change(file_path, event_type)
        )
        self.debounce_timers[file_path] = timer
        timer.start()


# ═══════════════════════════════════════════════════════════════════════════
# LSP CLIENT - DEEP STRUCTURAL ANALYSIS (VISUAL CORTEX)
# ═══════════════════════════════════════════════════════════════════════════


class LSPClient:
    """
    LSP (Language Server Protocol) client for deep code analysis.

    Provides:
    - Diagnostics (errors, warnings)
    - Symbol definitions
    - Type information
    - Code structure

    Note: This is a placeholder. Real LSP integration would use pylsp, typescript-language-server, etc.
    """

    def __init__(self, config: EyesConfig):
        self.config = config
        self.connected = False

    async def get_diagnostics(self, file_path: str) -> List[Dict]:
        """
        Get diagnostics (errors, warnings) for a file.

        Args:
            file_path: Path to file

        Returns:
            List of diagnostic messages
        """
        # Placeholder: In real implementation, would query LSP server
        # For now, return empty list
        return []

    async def get_symbols(self, file_path: str) -> List[Dict]:
        """
        Get symbol definitions (functions, classes, variables).

        Args:
            file_path: Path to file

        Returns:
            List of symbols
        """
        # Placeholder: Would query LSP for symbol information
        return []

    def connect(self, language_server: str):
        """Connect to language server."""
        # Placeholder: Would initialize LSP connection
        self.connected = True

    def disconnect(self):
        """Disconnect from language server."""
        self.connected = False


# ═══════════════════════════════════════════════════════════════════════════
# CODE GRAPH ADAPTER - AST TO BELIEFS
# ═══════════════════════════════════════════════════════════════════════════


class SimpleCodeAnalyzer:
    """
    Simple code analyzer that extracts beliefs from code.

    This is a simplified version. For full functionality, see codegraph_adapter.py.
    """

    @staticmethod
    def parse_file_to_beliefs(file_path: str) -> List[Belief]:
        """
        Parse a code file and extract beliefs.

        Args:
            file_path: Path to code file

        Returns:
            List of beliefs extracted from code
        """
        beliefs = []

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # Simple heuristics for belief extraction
            # (Real implementation would use AST parsing)

            # Extract imports
            for line in content.split('\n'):
                line = line.strip()

                if line.startswith('import ') or line.startswith('from '):
                    # Belief: file uses library
                    parts = line.split()
                    if len(parts) >= 2:
                        lib = parts[1]
                        beliefs.append(Belief(
                            subject=Path(file_path).stem,
                            predicate="imports",
                            object=lib,
                            confidence=1.0,
                            source=BeliefSource.CODE_ANALYSIS,
                            file_path=file_path
                        ))

                # Detect async usage
                if 'async def' in line or 'await ' in line:
                    beliefs.append(Belief(
                        subject=Path(file_path).stem,
                        predicate="uses",
                        object="async",
                        confidence=1.0,
                        source=BeliefSource.CODE_ANALYSIS,
                        file_path=file_path
                    ))

            # Add file existence belief
            beliefs.append(Belief(
                subject="codebase",
                predicate="contains",
                object=Path(file_path).stem,
                confidence=1.0,
                source=BeliefSource.CODE_ANALYSIS,
                file_path=file_path
            ))

        except Exception as e:
            print(f"[WARNING] Failed to parse {file_path}: {e}")

        return beliefs


# ═══════════════════════════════════════════════════════════════════════════
# EYES - MAIN COMPONENT
# ═══════════════════════════════════════════════════════════════════════════


class Eyes:
    """
    The Eyes: Real-Time Code Perception.

    Two-component system (Section 4.1):
    1. Watchdog: File system events (nerve endings)
    2. LSP Client: Deep structural analysis (visual cortex)

    Perception Pipeline (Section 4.2):
    1. Watchdog: file_modified('main.py')
    2. Eyes: event_bus.emit('scan_requested', 'main.py')
    3. LSP: diagnostics = await lsp.get_diagnostics('main.py')
    4. CodeGraphAdapter: beliefs = parse_ast_to_beliefs('main.py')
    5. BeliefStore: atomic_update(beliefs, source=CODE_ANALYSIS)

    Complexity (Section 4.3):
    - File watch: O(1) per event
    - LSP query: O(file_size) for parsing
    - AST to beliefs: O(AST_nodes)
    - Belief update: O(|new_beliefs| × |B|) for conflict checks

    Usage:
        eyes = Eyes(belief_store)
        eyes.watch_directory("./src")
        eyes.start()

        # Eyes now automatically updates beliefs when code changes
    """

    def __init__(
        self,
        belief_store: Optional[BeliefStore] = None,
        config: Optional[EyesConfig] = None
    ):
        self.belief_store = belief_store
        self.config = config or EyesConfig()

        # Event bus
        self.event_bus = EventBus()

        # Watchdog
        self.observer: Optional[Observer] = None
        self.handler: Optional[CodeFileHandler] = None

        # LSP client
        self.lsp = LSPClient(self.config) if self.config.enable_lsp else None

        # Code analyzer
        self.analyzer = SimpleCodeAnalyzer()

        # Statistics
        self.stats = {
            "files_watched": 0,
            "scans_performed": 0,
            "beliefs_updated": 0,
            "last_scan": None
        }

    # ───────────────────────────────────────────────────────────────────────
    # DIRECTORY WATCHING
    # ───────────────────────────────────────────────────────────────────────

    def watch_directory(self, directory: str):
        """
        Add directory to watch for code changes.

        Args:
            directory: Path to directory
        """
        if not WATCHDOG_AVAILABLE:
            print("[WARNING] Watchdog not available - file watching disabled")
            return

        if self.observer is None:
            self.observer = Observer()
            self.handler = CodeFileHandler(self)

        watch_path = Path(directory).resolve()
        if not watch_path.exists():
            print(f"[WARNING] Directory does not exist: {watch_path}")
            return

        self.observer.schedule(self.handler, str(watch_path), recursive=True)
        self.stats["files_watched"] += 1
        print(f"[Eyes] Watching: {watch_path}")

    # ───────────────────────────────────────────────────────────────────────
    # LIFECYCLE
    # ───────────────────────────────────────────────────────────────────────

    def start(self):
        """Start watching for file changes."""
        if self.observer is None:
            print("[WARNING] No directories registered for watching")
            return

        self.observer.start()
        print("[Eyes] Started watching for code changes")

    def stop(self):
        """Stop watching for file changes."""
        if self.observer is not None:
            self.observer.stop()
            self.observer.join()
            print("[Eyes] Stopped watching")

        if self.lsp:
            self.lsp.disconnect()

    # ───────────────────────────────────────────────────────────────────────
    # PERCEPTION PIPELINE
    # ───────────────────────────────────────────────────────────────────────

    def _process_file_change(self, file_path: str, event_type: EventType):
        """
        Process file change through perception pipeline.

        Pipeline:
        1. Emit scan_requested
        2. Query LSP (if available)
        3. Parse AST to beliefs
        4. Update belief store
        5. Emit beliefs_updated

        Args:
            file_path: Path to changed file
            event_type: Type of change event
        """
        # Step 1: Emit scan_requested
        self.event_bus.emit(PerceptionEvent(
            event_type=EventType.SCAN_REQUESTED,
            file_path=file_path
        ))

        print(f"[Eyes] Processing: {Path(file_path).name}")

        # Step 2: Query LSP for diagnostics (async in real implementation)
        diagnostics = []
        if self.lsp and self.lsp.connected:
            # Would be: diagnostics = await self.lsp.get_diagnostics(file_path)
            pass

        if diagnostics:
            self.event_bus.emit(PerceptionEvent(
                event_type=EventType.LSP_DIAGNOSTICS,
                file_path=file_path,
                data={"diagnostics": diagnostics}
            ))

        # Step 3: Parse AST to beliefs
        beliefs = self.analyzer.parse_file_to_beliefs(file_path)

        # Step 4: Update belief store (atomic update)
        if self.config.auto_update_beliefs and self.belief_store:
            for belief in beliefs:
                self.belief_store.add(belief)

            self.stats["beliefs_updated"] += len(beliefs)

        self.stats["scans_performed"] += 1
        self.stats["last_scan"] = time.time()

        # Step 5: Emit scan_completed and beliefs_updated
        self.event_bus.emit(PerceptionEvent(
            event_type=EventType.SCAN_COMPLETED,
            file_path=file_path,
            data={"beliefs_count": len(beliefs)}
        ))

        if len(beliefs) > 0:
            self.event_bus.emit(PerceptionEvent(
                event_type=EventType.BELIEFS_UPDATED,
                file_path=file_path,
                data={"beliefs": beliefs}
            ))

    # ───────────────────────────────────────────────────────────────────────
    # MANUAL SCANNING
    # ───────────────────────────────────────────────────────────────────────

    def scan_file(self, file_path: str):
        """
        Manually trigger scan of a file.

        Args:
            file_path: Path to file to scan
        """
        self._process_file_change(file_path, EventType.SCAN_REQUESTED)

    def scan_directory(self, directory: str):
        """
        Manually scan all code files in a directory.

        Args:
            directory: Path to directory
        """
        dir_path = Path(directory)
        for ext in self.config.watch_extensions:
            for file_path in dir_path.rglob(f"*{ext}"):
                self.scan_file(str(file_path))

    # ───────────────────────────────────────────────────────────────────────
    # EVENT LISTENERS
    # ───────────────────────────────────────────────────────────────────────

    def on(self, event_type: EventType, callback: Callable):
        """Register event listener."""
        self.event_bus.on(event_type, callback)

    # ───────────────────────────────────────────────────────────────────────
    # STATISTICS
    # ───────────────────────────────────────────────────────────────────────

    def get_stats(self) -> Dict:
        """Get Eyes statistics."""
        return {
            **self.stats,
            "lsp_connected": self.lsp.connected if self.lsp else False,
            "watching": self.observer is not None and self.observer.is_alive() if self.observer else False
        }


# ═══════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════


def create_eyes(
    belief_store: Optional[BeliefStore] = None,
    watch_extensions: Optional[Set[str]] = None,
    enable_lsp: bool = True
) -> Eyes:
    """
    Create an Eyes instance with custom configuration.

    Args:
        belief_store: BeliefStore to update with code beliefs
        watch_extensions: File extensions to watch
        enable_lsp: Enable LSP integration

    Returns:
        Configured Eyes instance
    """
    config = EyesConfig(
        watch_extensions=watch_extensions or {".py", ".js", ".ts", ".java"},
        enable_lsp=enable_lsp
    )

    return Eyes(belief_store, config)
