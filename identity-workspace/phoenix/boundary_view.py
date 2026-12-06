from __future__ import annotations

import re
from dataclasses import dataclass

from Mari.parent_memory_spine import ParentMemoryConflict, ParentMemoryPrivacy

from .phoenix_spine import PhoenixBinding, PhoenixSpine
from .types import AXES, BoundaryView, BoundaryViewEntry, PoseState, clamp


TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _tokenize(text: str) -> set[str]:
    return {token for token in TOKEN_RE.findall(text.lower()) if token}


def _intent_transfer_score(binding: PhoenixBinding, intent: str) -> float:
    intent_tokens = _tokenize(intent)
    binding_tokens = _tokenize(" ".join([binding.key, binding.value, " ".join(binding.tags)]))
    if not intent_tokens:
        return 0.0
    overlap = len(intent_tokens & binding_tokens) / len(intent_tokens)
    certainty_bonus = 0.20 * binding.current_certainty + 0.10 * binding.historical_certainty
    return overlap + certainty_bonus


@dataclass(frozen=True)
class BoundaryViewCompiler:
    max_entries: int = 6

    def compile(
        self,
        *,
        pose: PoseState,
        spine: PhoenixSpine,
        user_id: str,
        channel: str,
        intent: str,
    ) -> BoundaryView:
        channel = channel.lower()
        view = spine.get_user_memory_view(user_id)
        entries: list[BoundaryViewEntry] = []
        private_bias = 0.12 if channel == "shared" else 0.0
        boundary_pressure = clamp(pose.current_strains()["boundary"] / 2.0, 0.0, 1.0)

        for bucket_name, status, action_hint in (
            ("active", "active", "suppress"),
            ("needs_check", "pending", "treat_as_pending"),
            ("superseded", "corrected", "mention_only_as_corrected"),
            ("retracted", "removed", "mention_only_as_removed"),
        ):
            for payload in view[bucket_name]:
                binding = PhoenixBinding.from_dict(
                    payload,
                    fallback_decay_rate=spine.memory_config.decay["tactical"].mean,
                )
                score = _intent_transfer_score(binding, intent)
                if binding.privacy == ParentMemoryPrivacy.PRIVATE:
                    score += private_bias
                if binding.axis == "boundary":
                    score += 0.15 * boundary_pressure
                if channel == "shared" and binding.privacy == ParentMemoryPrivacy.SHARED and score < 0.25:
                    continue
                fragment_value = None
                if (
                    channel == "private"
                    or binding.conflict_status != ParentMemoryConflict.NONE
                    or binding.privacy == ParentMemoryPrivacy.SHARED
                ):
                    fragment_value = binding.value
                entries.append(
                    BoundaryViewEntry(
                        type="binding",
                        fragment_key=binding.key,
                        fragment_ref=binding.id,
                        fragment_value=fragment_value,
                        action_hint=action_hint,
                        status=status,
                        score=score,
                    )
                )

        entries.sort(key=lambda entry: entry.score, reverse=True)
        return BoundaryView(entries=entries[: self.max_entries])


def compile_boundary_view(
    *,
    pose: PoseState,
    spine: PhoenixSpine,
    user_id: str,
    channel: str,
    intent: str,
    max_entries: int = 6,
) -> BoundaryView:
    compiler = BoundaryViewCompiler(max_entries=max_entries)
    return compiler.compile(
        pose=pose,
        spine=spine,
        user_id=user_id,
        channel=channel,
        intent=intent,
    )
