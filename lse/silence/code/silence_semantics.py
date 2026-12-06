"""
Minimal typed contradiction semantics for silence propagation experiments.

This is not a full symbolic language and not a second controller. It is a small
internal typing layer that turns already observed correction signals into
contradiction packets before the controller decides whether spread is local or
global.

Guardrails:
  - packets are derived from existing signals rather than invented evidence
  - packets are controller-facing annotations, not direct memory or belief writes
  - packets do not create reward, penalties, or direct Q-value overrides
  - packets are allowed to license propagation decisions, not replace aligned
    per-table feedback
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple


@dataclass(frozen=True)
class ContradictionPacket:
    """
    A minimal typed correction packet.

    Fields are intentionally small and controller-facing:
      - predicate_class: which decision slice is being contradicted
      - belief_action: how the contradiction should be interpreted
      - source: provenance of the contradiction
      - groundedness: how directly grounded this signal is
      - independence_group: which family of evidence this belongs to
      - authority_level: how strongly the controller should trust the packet
    """

    predicate_class: str
    belief_action: str
    source: str
    groundedness: float
    independence_group: str
    authority_level: float

    @property
    def signature(self) -> Tuple[str, str]:
        return (self.predicate_class, self.belief_action)


def contradiction_packets_from_signals(signals: Dict[str, float]) -> List[ContradictionPacket]:
    packets: List[ContradictionPacket] = []
    if float(signals.get("reask", 0.0)) > 0.5:
        packets.append(
            ContradictionPacket(
                predicate_class="framing",
                belief_action="refine",
                source="behavioral_reask",
                groundedness=0.90,
                independence_group="answer_structure",
                authority_level=0.86,
            )
        )
    if float(signals.get("correction", 0.0)) > 0.5:
        packets.append(
            ContradictionPacket(
                predicate_class="postprocess",
                belief_action="replace",
                source="behavioral_correction",
                groundedness=0.92,
                independence_group="output_surface",
                authority_level=0.90,
            )
        )
    return packets


def distinct_predicate_classes(packets: Iterable[ContradictionPacket]) -> Tuple[str, ...]:
    return tuple(sorted({packet.predicate_class for packet in packets}))


def distinct_independence_groups(packets: Iterable[ContradictionPacket]) -> Tuple[str, ...]:
    return tuple(sorted({packet.independence_group for packet in packets}))


def packet_cluster_signature(packets: Iterable[ContradictionPacket]) -> Tuple[Tuple[str, str], ...]:
    return tuple(sorted(packet.signature for packet in packets))


def has_distinct_high_authority_pair(
    packets: Iterable[ContradictionPacket],
    authority_threshold: float = 0.80,
    groundedness_threshold: float = 0.80,
) -> bool:
    accepted = [
        packet
        for packet in packets
        if packet.authority_level >= authority_threshold and packet.groundedness >= groundedness_threshold
    ]
    return len(distinct_predicate_classes(accepted)) >= 2 and len(distinct_independence_groups(accepted)) >= 2
