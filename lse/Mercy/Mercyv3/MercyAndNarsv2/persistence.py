"""
Enhanced Persistence Layer for MERCY V4.

Handles saving and loading:
- beliefs.json: Stored beliefs (non-CODE source)
- preferences.json: MERCY's Q-tables and learning state
- proto_symbols.json: Proto-language learned patterns
- bayesian_state.json: Posterior distributions and eligibility traces
- router_history.json: Router decisions and statistics
- churn_stats.json: Stability tracking data

This allows MERCY to remember:
1. User preferences across sessions
2. Learned communication patterns
3. Bayesian beliefs about meanings
4. Decision patterns and stability metrics
"""

import json
import numpy as np
from pathlib import Path
from typing import Optional, Dict, Any, List, TYPE_CHECKING
from datetime import datetime
import pickle
import time

if TYPE_CHECKING:
    from belief_store import BeliefStore
    from proto_language import ProtoLanguageManager
    from bayesian_engine import BayesianEngine
    from router import Router
    from churn_tracker import ChurnTracker

from data_structures import Belief, BeliefType, BeliefSource


class MercyPersistence:
    """
    Enhanced persistence for MERCY V4 system.

    Files:
        beliefs.json - User preferences and inferred beliefs
        preferences.json - Q-tables (Q_human, Q_explore)
        proto_symbols.json - Learned proto-language patterns
        bayesian_state.json - Posterior distributions and traces
        router_history.json - Routing decisions and patterns
        churn_stats.json - Stability tracking metrics
    """

    BELIEFS_FILE = "beliefs.json"
    PREFERENCES_FILE = "preferences.json"
    PROTO_SYMBOLS_FILE = "proto_symbols.json"
    BAYESIAN_STATE_FILE = "bayesian_state.json"
    ROUTER_HISTORY_FILE = "router_history.json"
    CHURN_STATS_FILE = "churn_stats.json"

    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.beliefs_path = project_root / self.BELIEFS_FILE
        self.preferences_path = project_root / self.PREFERENCES_FILE
        self.proto_symbols_path = project_root / self.PROTO_SYMBOLS_FILE
        self.bayesian_state_path = project_root / self.BAYESIAN_STATE_FILE
        self.router_history_path = project_root / self.ROUTER_HISTORY_FILE
        self.churn_stats_path = project_root / self.CHURN_STATS_FILE

    # ═══════════════════════════════════════════════════════════════════════════
    # BELIEFS PERSISTENCE (Same as before)
    # ═══════════════════════════════════════════════════════════════════════════

    def save_beliefs(self, belief_store: 'BeliefStore') -> int:
        """Save non-CODE beliefs to disk. Returns count saved."""
        beliefs_to_save = []

        for belief in belief_store.get_all():
            # Skip code analysis beliefs - regenerated on scan
            if belief.source == BeliefSource.CODE_ANALYSIS:
                continue

            beliefs_to_save.append({
                "subject": belief.subject,
                "predicate": belief.predicate,
                "object": belief.object,
                "belief_type": belief.belief_type.value,
                "source": belief.source.value,
                "confidence": belief.confidence,
                "created_at": belief.created_at,
                "updated_at": belief.updated_at,
                "use_count": belief.use_count,
                "file_path": belief.file_path
            })

        data = {
            "version": "2.0",  # V4 format
            "saved_at": datetime.now().isoformat(),
            "count": len(beliefs_to_save),
            "beliefs": beliefs_to_save
        }

        with open(self.beliefs_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)

        return len(beliefs_to_save)

    def load_beliefs(self, belief_store: 'BeliefStore') -> int:
        """Load beliefs from disk. Returns count loaded."""
        if not self.beliefs_path.exists():
            return 0

        try:
            with open(self.beliefs_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            loaded = 0
            for b_data in data.get("beliefs", []):
                try:
                    belief = Belief(
                        subject=b_data["subject"],
                        predicate=b_data["predicate"],
                        object=b_data["object"],
                        belief_type=BeliefType(b_data.get("belief_type", "fact")),
                        source=BeliefSource(b_data.get("source", 30)),
                        confidence=b_data.get("confidence", 1.0),
                        created_at=b_data.get("created_at", time.time()),
                        updated_at=b_data.get("updated_at", time.time()),
                        use_count=b_data.get("use_count", 0),
                        file_path=b_data.get("file_path", "")
                    )
                    belief_store.add(belief)
                    loaded += 1
                except (ValueError, KeyError):
                    continue

            return loaded

        except (json.JSONDecodeError, IOError) as e:
            print(f"Warning: Could not load beliefs: {e}")
            return 0

    # ═══════════════════════════════════════════════════════════════════════════
    # PREFERENCES (Q-TABLES) PERSISTENCE
    # ═══════════════════════════════════════════════════════════════════════════

    def save_preferences(
        self,
        q_human: np.ndarray,
        q_explore: Optional[np.ndarray] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Save MERCY's Q-tables. Returns True if successful."""
        try:
            data = {
                "version": "2.0",
                "saved_at": datetime.now().isoformat(),
                "q_human": {
                    "shape": list(q_human.shape),
                    "data": q_human.tolist()
                }
            }

            if q_explore is not None:
                data["q_explore"] = {
                    "shape": list(q_explore.shape),
                    "data": q_explore.tolist()
                }

            if metadata:
                data["metadata"] = metadata

            with open(self.preferences_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)

            return True

        except (IOError, TypeError) as e:
            print(f"Warning: Could not save preferences: {e}")
            return False

    def load_preferences(self) -> Optional[Dict[str, Any]]:
        """Load Q-tables. Returns dict or None."""
        if not self.preferences_path.exists():
            return None

        try:
            with open(self.preferences_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            result = {}

            if "q_human" in data:
                result["q_human"] = np.array(data["q_human"]["data"])
            else:
                return None

            if "q_explore" in data:
                result["q_explore"] = np.array(data["q_explore"]["data"])

            result["metadata"] = data.get("metadata", {})
            result["saved_at"] = data.get("saved_at", "unknown")

            return result

        except (json.JSONDecodeError, IOError, KeyError) as e:
            print(f"Warning: Could not load preferences: {e}")
            return None

    # ═══════════════════════════════════════════════════════════════════════════
    # PROTO-LANGUAGE PERSISTENCE (NEW FOR V4)
    # ═══════════════════════════════════════════════════════════════════════════

    def save_proto_symbols(self, proto_manager: 'ProtoLanguageManager') -> int:
        """Save proto-language symbols. Returns count saved."""
        try:
            symbols_data = []

            for symbol in proto_manager.get_all_symbols():
                symbols_data.append({
                    "id": symbol.id,
                    "pattern_id": symbol.pattern_id,
                    "reinforcement_count": symbol.reinforcement_count,
                    "last_used": symbol.last_used,
                    "associations": list(symbol.associations),
                    "confidence": symbol.confidence
                })

            patterns_data = []
            for pattern in proto_manager.get_all_patterns():
                patterns_data.append({
                    "id": pattern.id,
                    "action_sequence": pattern.action_sequence,
                    "frequency": pattern.frequency,
                    "avg_reward": pattern.avg_reward
                })

            data = {
                "version": "2.0",
                "saved_at": datetime.now().isoformat(),
                "symbols": symbols_data,
                "patterns": patterns_data,
                "symbol_count": len(symbols_data),
                "pattern_count": len(patterns_data)
            }

            with open(self.proto_symbols_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)

            return len(symbols_data)

        except (IOError, AttributeError) as e:
            print(f"Warning: Could not save proto symbols: {e}")
            return 0

    def load_proto_symbols(self, proto_manager: 'ProtoLanguageManager') -> int:
        """Load proto-language symbols. Returns count loaded."""
        if not self.proto_symbols_path.exists():
            return 0

        try:
            with open(self.proto_symbols_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Load patterns first
            for p_data in data.get("patterns", []):
                proto_manager.restore_pattern(
                    pattern_id=p_data["id"],
                    action_sequence=p_data["action_sequence"],
                    frequency=p_data["frequency"],
                    avg_reward=p_data.get("avg_reward", 0.0)
                )

            # Then load symbols
            loaded = 0
            for s_data in data.get("symbols", []):
                proto_manager.restore_symbol(
                    symbol_id=s_data["id"],
                    pattern_id=s_data["pattern_id"],
                    reinforcement_count=s_data["reinforcement_count"],
                    last_used=s_data["last_used"],
                    associations=set(s_data.get("associations", [])),
                    confidence=s_data.get("confidence", 0.5)
                )
                loaded += 1

            return loaded

        except (json.JSONDecodeError, IOError, KeyError, AttributeError) as e:
            print(f"Warning: Could not load proto symbols: {e}")
            return 0

    # ═══════════════════════════════════════════════════════════════════════════
    # BAYESIAN STATE PERSISTENCE (NEW FOR V4)
    # ═══════════════════════════════════════════════════════════════════════════

    def save_bayesian_state(self, bayesian_engine: 'BayesianEngine') -> bool:
        """Save Bayesian posterior and traces. Returns True if successful."""
        try:
            data = {
                "version": "2.0",
                "saved_at": datetime.now().isoformat(),
                "posterior": {
                    "meanings": bayesian_engine.posterior.meanings,
                    "probabilities": bayesian_engine.posterior.probabilities.tolist(),
                    "null_index": bayesian_engine.posterior.null_index
                },
                "traces": {
                    "traces": {k: v for k, v in bayesian_engine.traces.traces.items()},
                    "trace_decay": bayesian_engine.traces.config.trace_decay,
                    "trace_threshold": bayesian_engine.traces.config.trace_threshold
                },
                "update_count": bayesian_engine.update_count
            }

            with open(self.bayesian_state_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)

            return True

        except (IOError, AttributeError) as e:
            print(f"Warning: Could not save Bayesian state: {e}")
            return False

    def load_bayesian_state(self, bayesian_engine: 'BayesianEngine') -> bool:
        """Load Bayesian state. Returns True if successful."""
        if not self.bayesian_state_path.exists():
            return False

        try:
            with open(self.bayesian_state_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Restore posterior
            posterior_data = data["posterior"]
            bayesian_engine.posterior.meanings = posterior_data["meanings"]
            bayesian_engine.posterior.probabilities = np.array(posterior_data["probabilities"])
            bayesian_engine.posterior.null_index = posterior_data["null_index"]

            # Restore traces
            traces_data = data["traces"]
            bayesian_engine.traces.traces = traces_data["traces"]

            # Restore update count
            bayesian_engine.update_count = data.get("update_count", 0)

            return True

        except (json.JSONDecodeError, IOError, KeyError, AttributeError) as e:
            print(f"Warning: Could not load Bayesian state: {e}")
            return False

    # ═══════════════════════════════════════════════════════════════════════════
    # ROUTER HISTORY PERSISTENCE (NEW FOR V4)
    # ═══════════════════════════════════════════════════════════════════════════

    def save_router_history(self, router: 'Router', max_history: int = 1000) -> int:
        """Save router statistics and recent decisions. Returns count saved."""
        try:
            stats = router.get_stats()

            # Get recent decisions (limited)
            recent_decisions = []
            if hasattr(router, 'decision_history'):
                for decision in list(router.decision_history)[-max_history:]:
                    recent_decisions.append({
                        "route": decision.route.value,
                        "confidence": decision.confidence.value,
                        "urgency": decision.urgency.value,
                        "reasoning": decision.reasoning,
                        "timestamp": getattr(decision, 'timestamp', time.time())
                    })

            data = {
                "version": "2.0",
                "saved_at": datetime.now().isoformat(),
                "stats": stats,
                "recent_decisions": recent_decisions,
                "decision_count": len(recent_decisions)
            }

            with open(self.router_history_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)

            return len(recent_decisions)

        except (IOError, AttributeError) as e:
            print(f"Warning: Could not save router history: {e}")
            return 0

    def load_router_history(self, router: 'Router') -> int:
        """Load router history. Returns count loaded."""
        if not self.router_history_path.exists():
            return 0

        try:
            with open(self.router_history_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Restore stats (if router has a way to set them)
            # This might need custom implementation in Router class

            return data.get("decision_count", 0)

        except (json.JSONDecodeError, IOError, KeyError) as e:
            print(f"Warning: Could not load router history: {e}")
            return 0

    # ═══════════════════════════════════════════════════════════════════════════
    # CHURN STATS PERSISTENCE (NEW FOR V4)
    # ═══════════════════════════════════════════════════════════════════════════

    def save_churn_stats(self, churn_tracker: 'ChurnTracker') -> bool:
        """Save churn tracking data. Returns True if successful."""
        try:
            report = churn_tracker.get_stability_report()

            data = {
                "version": "2.0",
                "saved_at": datetime.now().isoformat(),
                "status": report.status.name,
                "churn_rate": report.churn_rate,
                "oscillation_count": report.oscillation_count,
                "current_stats": {
                    "beliefs_added": report.current_stats.beliefs_added,
                    "beliefs_updated": report.current_stats.beliefs_updated,
                    "beliefs_removed": report.current_stats.beliefs_removed,
                    "conflicts_resolved": report.current_stats.conflicts_resolved,
                    "total_changes": report.current_stats.total_changes
                },
                "source_breakdown": churn_tracker.get_source_breakdown(),
                "top_churning_keys": report.top_churning_keys
            }

            with open(self.churn_stats_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)

            return True

        except (IOError, AttributeError) as e:
            print(f"Warning: Could not save churn stats: {e}")
            return False

    def load_churn_stats(self) -> Optional[Dict[str, Any]]:
        """Load churn stats (read-only). Returns dict or None."""
        if not self.churn_stats_path.exists():
            return None

        try:
            with open(self.churn_stats_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return data

        except (json.JSONDecodeError, IOError) as e:
            print(f"Warning: Could not load churn stats: {e}")
            return None

    # ═══════════════════════════════════════════════════════════════════════════
    # COMBINED OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════════

    def save_all(
        self,
        belief_store: 'BeliefStore',
        q_human: Optional[np.ndarray] = None,
        q_explore: Optional[np.ndarray] = None,
        proto_manager: Optional['ProtoLanguageManager'] = None,
        bayesian_engine: Optional['BayesianEngine'] = None,
        router: Optional['Router'] = None,
        churn_tracker: Optional['ChurnTracker'] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Save all MERCY V4 state to disk.

        Returns:
            Dict with counts/status for each component saved
        """
        result = {
            "beliefs_saved": 0,
            "preferences_saved": False,
            "proto_symbols_saved": 0,
            "bayesian_saved": False,
            "router_history_saved": 0,
            "churn_stats_saved": False
        }

        # Save beliefs
        result["beliefs_saved"] = self.save_beliefs(belief_store)

        # Save Q-tables
        if q_human is not None:
            result["preferences_saved"] = self.save_preferences(
                q_human, q_explore, metadata=metadata
            )

        # Save proto-language
        if proto_manager is not None:
            result["proto_symbols_saved"] = self.save_proto_symbols(proto_manager)

        # Save Bayesian state
        if bayesian_engine is not None:
            result["bayesian_saved"] = self.save_bayesian_state(bayesian_engine)

        # Save router history
        if router is not None:
            result["router_history_saved"] = self.save_router_history(router)

        # Save churn stats
        if churn_tracker is not None:
            result["churn_stats_saved"] = self.save_churn_stats(churn_tracker)

        return result

    def clear_all(self) -> Dict[str, bool]:
        """Delete all persistence files. Returns status for each."""
        result = {}

        for file_path, name in [
            (self.beliefs_path, "beliefs"),
            (self.preferences_path, "preferences"),
            (self.proto_symbols_path, "proto_symbols"),
            (self.bayesian_state_path, "bayesian_state"),
            (self.router_history_path, "router_history"),
            (self.churn_stats_path, "churn_stats")
        ]:
            if file_path.exists():
                file_path.unlink()
                result[f"{name}_deleted"] = True
            else:
                result[f"{name}_deleted"] = False

        return result

    def get_status(self) -> Dict[str, Any]:
        """Get status of all persistence files."""
        status = {}

        for file_path, name in [
            (self.beliefs_path, "beliefs"),
            (self.preferences_path, "preferences"),
            (self.proto_symbols_path, "proto_symbols"),
            (self.bayesian_state_path, "bayesian_state"),
            (self.router_history_path, "router_history"),
            (self.churn_stats_path, "churn_stats")
        ]:
            if file_path.exists():
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    status[name] = {
                        "exists": True,
                        "saved_at": data.get("saved_at", "unknown"),
                        "version": data.get("version", "unknown"),
                        "size_bytes": file_path.stat().st_size
                    }
                except:
                    status[name] = {"exists": True, "readable": False}
            else:
                status[name] = {"exists": False}

        return status

    def get_summary(self) -> str:
        """Get human-readable summary of persistence status."""
        status = self.get_status()
        lines = ["MERCY V4 Persistence Status:"]
        lines.append("=" * 50)

        for name, info in status.items():
            if info.get("exists"):
                saved_at = info.get("saved_at", "unknown")
                size_kb = info.get("size_bytes", 0) / 1024
                lines.append(f"  [{name:20}] Saved: {saved_at[:19]}, Size: {size_kb:.1f}KB")
            else:
                lines.append(f"  [{name:20}] Not found")

        return "\n".join(lines)
