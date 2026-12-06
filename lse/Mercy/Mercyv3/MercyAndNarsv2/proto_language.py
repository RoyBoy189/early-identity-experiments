"""
MERCY V4 Proto-Language System

Manages the lifecycle of unnamed patterns, proto-symbols, aliases, and compression tokens.
Implements the non-authority invariant: proto-symbols can NEVER override explicit beliefs.

Based on MERCY_V4_Complete.txt Part II (sections 2.1-2.6)

Components:
1. AliasRegistry - tracks symbol aliases, resolves to canonical names
2. PatternTracker - detects recurring patterns, updates frequency/entropy
3. CompressionManager - creates/expands compression tokens
4. ClusterManager - groups similar beliefs without promoting
5. BeliefPrecedence - resolves conflicts using source precedence (in conflict_matrix.py)
"""

import time
import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Set, Optional, Tuple
from collections import defaultdict

from data_structures import (
    Belief, BeliefSource, BeliefType,
    SymbolAlias, UnnamedPattern, CompressionToken, PatternCluster, PatternStatus,
    ProtoSymbol, belief_from_proto_symbol
)


# ═══════════════════════════════════════════════════════════════════════════
# ALIAS REGISTRY
# ═══════════════════════════════════════════════════════════════════════════


class AliasRegistry:
    """
    Tracks symbol aliases and resolves them to canonical names.

    Example:
        registry.add_alias("eligibility_trace", {"Tr_t", "e_trace", "correction_trace"})
        canonical = registry.resolve("Tr_t")  # Returns "eligibility_trace"

    Invariants:
    - Each alias maps to exactly one canonical name
    - Canonical names do not appear as aliases of other symbols
    """

    def __init__(self):
        # canonical -> SymbolAlias
        self.aliases: Dict[str, SymbolAlias] = {}

        # alias -> canonical (reverse index for fast lookup)
        self._reverse_index: Dict[str, str] = {}

    def add_alias(
        self,
        canonical: str,
        aliases: Set[str],
        confidence: float = 0.8,
        source: BeliefSource = BeliefSource.OBSERVED
    ) -> SymbolAlias:
        """
        Add or update a symbol alias mapping.

        Args:
            canonical: Primary name for the concept
            aliases: Alternative names
            confidence: How confident we are in this mapping
            source: Where this alias came from

        Returns:
            The SymbolAlias object
        """
        if canonical in self.aliases:
            # Update existing
            alias_obj = self.aliases[canonical]
            alias_obj.aliases.update(aliases)
            alias_obj.confidence = max(alias_obj.confidence, confidence)
        else:
            # Create new
            alias_obj = SymbolAlias(
                canonical=canonical,
                aliases=aliases,
                source=source,
                confidence=confidence
            )
            self.aliases[canonical] = alias_obj

        # Update reverse index
        for alias in aliases:
            self._reverse_index[alias] = canonical

        return alias_obj

    def resolve(self, symbol: str) -> str:
        """
        Resolve a symbol (canonical or alias) to its canonical name.

        Args:
            symbol: Symbol to resolve

        Returns:
            Canonical name, or the input if not found
        """
        # Check if it's already canonical
        if symbol in self.aliases:
            return symbol

        # Check if it's an alias
        return self._reverse_index.get(symbol, symbol)

    def get_aliases(self, canonical: str) -> Set[str]:
        """Get all aliases for a canonical symbol."""
        if canonical in self.aliases:
            return self.aliases[canonical].aliases
        return set()

    def get_canonical_symbols(self) -> List[str]:
        """Get all canonical symbol names."""
        return list(self.aliases.keys())

    def remove_alias(self, canonical: str):
        """Remove a symbol alias mapping entirely."""
        if canonical in self.aliases:
            alias_obj = self.aliases[canonical]
            # Clean up reverse index
            for alias in alias_obj.aliases:
                self._reverse_index.pop(alias, None)
            del self.aliases[canonical]


# ═══════════════════════════════════════════════════════════════════════════
# PATTERN TRACKER
# ═══════════════════════════════════════════════════════════════════════════


class PatternTracker:
    """
    Detects recurring patterns and tracks their frequency/entropy.

    Patterns are logged but NOT automatically promoted to proto-symbols.
    Only manual promotion (via explicit call) creates proto-symbols.

    Example:
        tracker.observe_pattern("user rejects async in file_io")
        if tracker.get_frequency(pattern_hash) >= 5:
            # User decides to promote
            tracker.promote_to_proto_symbol(pattern_hash, "async_rejection_pattern")
    """

    def __init__(self):
        # structure_hash -> UnnamedPattern
        self.patterns: Dict[str, UnnamedPattern] = {}

        # Track pattern observations over time for entropy calculation
        self._observation_history: Dict[str, List[float]] = defaultdict(list)

    def observe_pattern(
        self,
        pattern_text: str,
        occurrence_location: str = ""
    ) -> UnnamedPattern:
        """
        Observe a pattern occurrence.

        Args:
            pattern_text: Text representation of the pattern
            occurrence_location: Where it was observed (file:line)

        Returns:
            The UnnamedPattern object
        """
        # Compute structure hash
        structure_hash = self._hash_pattern(pattern_text)

        if structure_hash in self.patterns:
            # Update existing pattern
            pattern = self.patterns[structure_hash]
            pattern.frequency += 1
            if occurrence_location and occurrence_location not in pattern.occurrences:
                pattern.occurrences.append(occurrence_location)

            # Update entropy based on observation timing
            self._observation_history[structure_hash].append(time.time())
            pattern.entropy = self._calculate_entropy(structure_hash)
        else:
            # Create new pattern
            pattern = UnnamedPattern(
                structure_hash=structure_hash,
                occurrences=[occurrence_location] if occurrence_location else [],
                frequency=1,
                entropy=0.0,
                promoted=False,
                first_seen=time.time()
            )
            self.patterns[structure_hash] = pattern
            self._observation_history[structure_hash] = [time.time()]

        return pattern

    def get_pattern(self, structure_hash: str) -> Optional[UnnamedPattern]:
        """Get a pattern by its structure hash."""
        return self.patterns.get(structure_hash)

    def get_frequency(self, structure_hash: str) -> int:
        """Get frequency of a pattern."""
        pattern = self.patterns.get(structure_hash)
        return pattern.frequency if pattern else 0

    def get_high_frequency_patterns(
        self,
        min_frequency: int = 3,
        max_entropy: float = 1.0
    ) -> List[UnnamedPattern]:
        """
        Get patterns that meet frequency and consistency thresholds.

        Args:
            min_frequency: Minimum number of occurrences
            max_entropy: Maximum entropy (lower = more consistent)

        Returns:
            List of qualifying patterns
        """
        return [
            p for p in self.patterns.values()
            if p.frequency >= min_frequency
            and p.entropy <= max_entropy
            and not p.promoted
        ]

    def promote_to_proto_symbol(
        self,
        structure_hash: str,
        symbol_name: str
    ) -> Optional[ProtoSymbol]:
        """
        Manually promote a pattern to a proto-symbol.

        Args:
            structure_hash: Hash of the pattern to promote
            symbol_name: Name to give the proto-symbol

        Returns:
            ProtoSymbol if successful, None if pattern not found
        """
        pattern = self.patterns.get(structure_hash)
        if not pattern:
            return None

        # Mark as promoted
        pattern.promoted = True

        # Create proto-symbol
        proto = ProtoSymbol(
            symbol=symbol_name,
            pattern=pattern,
            reinforcement_count=pattern.frequency,
            last_used=time.time(),
            created_at=time.time()
        )

        return proto

    def _hash_pattern(self, pattern_text: str) -> str:
        """Generate a hash for a pattern structure."""
        # Normalize whitespace and compute hash
        normalized = " ".join(pattern_text.lower().split())
        return hashlib.md5(normalized.encode()).hexdigest()[:16]

    def _calculate_entropy(self, structure_hash: str) -> float:
        """
        Calculate entropy based on observation timing.

        Lower entropy = more regular/predictable pattern
        Higher entropy = more random/irregular pattern

        Uses time intervals between observations.
        """
        observations = self._observation_history.get(structure_hash, [])
        if len(observations) < 2:
            return 0.0

        # Calculate intervals
        intervals = [
            observations[i+1] - observations[i]
            for i in range(len(observations) - 1)
        ]

        if not intervals:
            return 0.0

        # Simple entropy: coefficient of variation of intervals
        # (std dev / mean) normalized to [0, 1]
        import statistics
        mean_interval = statistics.mean(intervals)
        if mean_interval == 0:
            return 0.0

        std_interval = statistics.stdev(intervals) if len(intervals) > 1 else 0
        cv = std_interval / mean_interval

        # Normalize to [0, 1] with sigmoid
        import math
        entropy = 2 / (1 + math.exp(-cv)) - 1
        return max(0.0, min(1.0, entropy))


# ═══════════════════════════════════════════════════════════════════════════
# COMPRESSION MANAGER
# ═══════════════════════════════════════════════════════════════════════════


class CompressionManager:
    """
    Creates and expands compression tokens for repeated patterns.

    Compression tokens are shorthand symbols that stand in for longer patterns.

    Example:
        token = manager.create_token("PT_async_reject", "user rejected async operation")
        expanded = manager.expand("PT_async_reject")  # Returns full text

    Invariant: Every compression token MUST expand correctly (1-to-1 mapping).
    """

    def __init__(self):
        # token -> CompressionToken
        self.tokens: Dict[str, CompressionToken] = {}

        # Track usage
        self._usage_counts: Dict[str, int] = defaultdict(int)

    def create_token(
        self,
        token: str,
        expansion: str,
        is_first_class: bool = False
    ) -> CompressionToken:
        """
        Create a new compression token.

        Args:
            token: Short token name (e.g., "PT_async_reject")
            expansion: Full text this token represents
            is_first_class: Whether this is promoted to permanent vocabulary

        Returns:
            The CompressionToken object
        """
        if token in self.tokens:
            # Update existing
            comp_token = self.tokens[token]
            comp_token.expansion = expansion
            comp_token.is_first_class = is_first_class
        else:
            # Create new
            comp_token = CompressionToken(
                token=token,
                expansion=expansion,
                created_at=time.time(),
                usage_count=0,
                is_first_class=is_first_class
            )
            self.tokens[token] = comp_token

        return comp_token

    def expand(self, token: str) -> Optional[str]:
        """
        Expand a compression token to its full text.

        Args:
            token: Token to expand

        Returns:
            Expanded text, or None if token not found
        """
        comp_token = self.tokens.get(token)
        if comp_token:
            # Track usage
            comp_token.usage_count += 1
            self._usage_counts[token] += 1
            return comp_token.expansion
        return None

    def compress(self, text: str) -> Optional[str]:
        """
        Find a token that matches the given text.

        Args:
            text: Text to compress

        Returns:
            Token if found, None otherwise
        """
        for token, comp_token in self.tokens.items():
            if comp_token.expansion == text:
                return token
        return None

    def promote_to_first_class(self, token: str) -> bool:
        """
        Promote a compression token to first-class status (permanent vocabulary).

        Args:
            token: Token to promote

        Returns:
            True if successful, False if token not found
        """
        if token in self.tokens:
            self.tokens[token].is_first_class = True
            return True
        return False

    def get_usage_count(self, token: str) -> int:
        """Get usage count for a token."""
        return self._usage_counts.get(token, 0)

    def get_all_tokens(self) -> List[CompressionToken]:
        """Get all compression tokens."""
        return list(self.tokens.values())

    def remove_token(self, token: str):
        """Remove a compression token."""
        self.tokens.pop(token, None)
        self._usage_counts.pop(token, None)


# ═══════════════════════════════════════════════════════════════════════════
# CLUSTER MANAGER
# ═══════════════════════════════════════════════════════════════════════════


class ClusterManager:
    """
    Groups similar patterns into clusters without promoting them to symbols.

    Clusters help identify themes and regularities without prematurely naming them.

    Example:
        cluster = manager.create_cluster(
            "user rejects {operation} in {context}",
            [pattern1, pattern2, pattern3]
        )
    """

    def __init__(self):
        # cluster_id -> PatternCluster
        self.clusters: Dict[str, PatternCluster] = {}

        # pattern_hash -> cluster_id (reverse index)
        self._pattern_to_cluster: Dict[str, str] = {}

    def create_cluster(
        self,
        pattern_template: str,
        members: List[UnnamedPattern],
        cohesion: float = 0.0
    ) -> PatternCluster:
        """
        Create a new pattern cluster.

        Args:
            pattern_template: Abstract pattern template with placeholders
            members: Patterns in this cluster
            cohesion: How similar members are (0-1)

        Returns:
            The PatternCluster object
        """
        cluster_id = self._generate_cluster_id(pattern_template)

        cluster = PatternCluster(
            pattern_template=pattern_template,
            members=members.copy(),
            cohesion=cohesion,
            status=PatternStatus.OBSERVED
        )

        self.clusters[cluster_id] = cluster

        # Update reverse index
        for member in members:
            self._pattern_to_cluster[member.structure_hash] = cluster_id

        return cluster

    def add_to_cluster(self, cluster_id: str, pattern: UnnamedPattern):
        """Add a pattern to an existing cluster."""
        if cluster_id in self.clusters:
            cluster = self.clusters[cluster_id]
            if pattern not in cluster.members:
                cluster.members.append(pattern)
                self._pattern_to_cluster[pattern.structure_hash] = cluster_id

                # Recalculate cohesion
                cluster.cohesion = self._calculate_cohesion(cluster.members)

    def get_cluster(self, cluster_id: str) -> Optional[PatternCluster]:
        """Get a cluster by ID."""
        return self.clusters.get(cluster_id)

    def find_cluster_for_pattern(self, pattern_hash: str) -> Optional[str]:
        """Find which cluster a pattern belongs to."""
        return self._pattern_to_cluster.get(pattern_hash)

    def update_cluster_status(self, cluster_id: str, status: PatternStatus):
        """Update the status of a cluster."""
        if cluster_id in self.clusters:
            self.clusters[cluster_id].status = status

    def get_stable_clusters(self) -> List[PatternCluster]:
        """Get all clusters with STABLE status."""
        return [
            c for c in self.clusters.values()
            if c.status == PatternStatus.STABLE
        ]

    def _generate_cluster_id(self, pattern_template: str) -> str:
        """Generate a unique ID for a cluster."""
        normalized = pattern_template.lower().strip()
        hash_part = hashlib.md5(normalized.encode()).hexdigest()[:8]
        return f"cluster_{hash_part}"

    def _calculate_cohesion(self, members: List[UnnamedPattern]) -> float:
        """
        Calculate cohesion of cluster members.

        Cohesion = how similar the members are to each other.
        Higher cohesion = tighter cluster.

        Simple heuristic: based on frequency variance
        """
        if len(members) < 2:
            return 1.0

        frequencies = [m.frequency for m in members]
        entropies = [m.entropy for m in members]

        # Lower variance = higher cohesion
        import statistics
        freq_variance = statistics.variance(frequencies) if len(frequencies) > 1 else 0
        entropy_variance = statistics.variance(entropies) if len(entropies) > 1 else 0

        # Normalize to [0, 1], inverted (low variance = high cohesion)
        import math
        cohesion = 1 / (1 + freq_variance + entropy_variance)
        return max(0.0, min(1.0, cohesion))


# ═══════════════════════════════════════════════════════════════════════════
# PROTO-LANGUAGE MANAGER (Main Interface)
# ═══════════════════════════════════════════════════════════════════════════


class ProtoLanguageManager:
    """
    Main interface for the proto-language system.

    Coordinates aliases, patterns, compression, and clustering.

    Usage:
        manager = ProtoLanguageManager()

        # Track an alias
        manager.add_alias("eligibility_trace", {"Tr_t", "e_trace"})

        # Observe a pattern
        manager.observe_pattern("user rejects async", "file.py:42")

        # Create compression token
        manager.create_compression_token("PT_async", "user rejects async operation")

        # Resolve symbols
        canonical = manager.resolve_symbol("Tr_t")
    """

    def __init__(self):
        self.aliases = AliasRegistry()
        self.patterns = PatternTracker()
        self.compression = CompressionManager()
        self.clusters = ClusterManager()

        # Track proto-symbols (promoted patterns)
        self.proto_symbols: Dict[str, ProtoSymbol] = {}

    # === ALIAS OPERATIONS ===

    def add_alias(
        self,
        canonical: str,
        aliases: Set[str],
        confidence: float = 0.8
    ) -> SymbolAlias:
        """Add or update symbol aliases."""
        return self.aliases.add_alias(canonical, aliases, confidence)

    def resolve_symbol(self, symbol: str) -> str:
        """Resolve symbol to canonical name."""
        return self.aliases.resolve(symbol)

    def get_aliases(self, canonical: str) -> Set[str]:
        """Get all aliases for a symbol."""
        return self.aliases.get_aliases(canonical)

    # === PATTERN OPERATIONS ===

    def observe_pattern(self, pattern_text: str, location: str = "") -> UnnamedPattern:
        """Observe a pattern occurrence."""
        return self.patterns.observe_pattern(pattern_text, location)

    def promote_pattern_to_proto_symbol(
        self,
        structure_hash: str,
        symbol_name: str
    ) -> Optional[ProtoSymbol]:
        """Manually promote a pattern to proto-symbol."""
        proto = self.patterns.promote_to_proto_symbol(structure_hash, symbol_name)
        if proto:
            self.proto_symbols[symbol_name] = proto
        return proto

    def get_proto_symbol(self, symbol_name: str) -> Optional[ProtoSymbol]:
        """Get a proto-symbol by name."""
        return self.proto_symbols.get(symbol_name)

    def decay_proto_symbols(
        self,
        decay_window_days: int = 30,
        min_reinforcements: int = 3
    ) -> List[str]:
        """
        Remove decayed proto-symbols.

        Returns:
            List of symbol names that were removed
        """
        to_remove = []
        for name, proto in list(self.proto_symbols.items()):
            if proto.should_decay(decay_window_days, min_reinforcements):
                to_remove.append(name)
                del self.proto_symbols[name]

        return to_remove

    def get_all_proto_symbols(self) -> List[ProtoSymbol]:
        """
        Get all proto-symbols.

        Returns:
            List of all proto-symbols
        """
        return list(self.proto_symbols.values())

    def check_graduatable_proto_symbols(
        self,
        min_reinforcements: int = 5,
        min_age_days: int = 7
    ) -> List[ProtoSymbol]:
        """
        Find proto-symbols ready for graduation to OBSERVED beliefs.

        Strategy 6: Proto-symbols that have been reinforced enough times
        and survived long enough without contradictions should graduate
        from PROTO_SYMBOL source (priority 10) to OBSERVED (priority 80).

        Args:
            min_reinforcements: Minimum reinforcement count (default 5)
            min_age_days: Minimum age in days (default 7)

        Returns:
            List of proto-symbols ready for graduation
        """
        graduatable = []
        current_time = time.time()

        for proto in self.proto_symbols.values():
            age_days = (current_time - proto.created_at) / 86400

            if (proto.reinforcement_count >= min_reinforcements and
                age_days >= min_age_days):
                graduatable.append(proto)

        return graduatable

    # === COMPRESSION OPERATIONS ===

    def create_compression_token(
        self,
        token: str,
        expansion: str
    ) -> CompressionToken:
        """Create a compression token."""
        return self.compression.create_token(token, expansion)

    def expand_token(self, token: str) -> Optional[str]:
        """Expand a compression token."""
        return self.compression.expand(token)

    def compress_text(self, text: str) -> Optional[str]:
        """Find a token for text."""
        return self.compression.compress(text)

    # === CLUSTER OPERATIONS ===

    def create_cluster(
        self,
        template: str,
        patterns: List[UnnamedPattern]
    ) -> PatternCluster:
        """Create a pattern cluster."""
        return self.clusters.create_cluster(template, patterns)

    def get_stable_clusters(self) -> List[PatternCluster]:
        """Get all stable clusters."""
        return self.clusters.get_stable_clusters()

    # === STATISTICS ===

    def get_stats(self) -> Dict:
        """Get proto-language system statistics."""
        return {
            "aliases": len(self.aliases.aliases),
            "patterns": len(self.patterns.patterns),
            "proto_symbols": len(self.proto_symbols),
            "compression_tokens": len(self.compression.tokens),
            "clusters": len(self.clusters.clusters),
            "high_frequency_patterns": len(self.patterns.get_high_frequency_patterns())
        }


# ═══════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════


def create_proto_language_manager() -> ProtoLanguageManager:
    """Factory function to create a ProtoLanguageManager."""
    return ProtoLanguageManager()
