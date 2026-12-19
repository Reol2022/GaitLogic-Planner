"""Deterministic, privacy-scoped incremental summaries for Coach Chat."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from planner_core.database.models import CoachMessage
from server.agent.coach_analysis_task import is_history_control_message, is_non_owner_training_subject
from server.services.conversation_context_builder import ApproximateTokenEstimator
from server.domain.runner_memory import extract_candidate


def _clean(value: str | None, *, limit: int = 280) -> str:
    return " ".join((value or "").split())[:limit]


def _append_unique(items: list[str], value: str, *, limit: int) -> list[str]:
    if not value:
        return items
    filtered = [item for item in items if item != value]
    return [*filtered, value][-limit:]


@dataclass(frozen=True)
class ConversationSummary:
    version: int = 0
    through_sequence: int = 0
    from_sequence: int = 0
    current_goal: str | None = None
    user_constraints: list[str] = field(default_factory=list)
    user_decisions: list[str] = field(default_factory=list)
    coach_proposals: list[str] = field(default_factory=list)
    unresolved_items: list[str] = field(default_factory=list)

    @classmethod
    def from_json(cls, value: dict | None) -> "ConversationSummary":
        if not isinstance(value, dict):
            return cls()
        def safe_lines(key):
            items = value.get(key)
            return [_clean(item) for item in items if isinstance(item, str) and _clean(item)][-4:] if isinstance(items, list) else []
        try:
            through = max(0, int(value.get("through_sequence") or 0))
            first = max(0, int(value.get("from_sequence") or 0))
            if first > through:
                return cls()
            return cls(
                version=max(0, int(value.get("version") or 0)),
                through_sequence=through, from_sequence=first,
                current_goal=_clean(value.get("current_goal")) or None if isinstance(value.get("current_goal"), str) else None,
                user_constraints=safe_lines("user_constraints"),
                user_decisions=safe_lines("user_decisions"),
                coach_proposals=safe_lines("coach_proposals"),
                unresolved_items=safe_lines("unresolved_items"),
            )
        except (ValueError, TypeError):
            return cls()

    def to_json(self) -> dict:
        return {
            "version": self.version,
            "through_sequence": self.through_sequence,
            "from_sequence": self.from_sequence,
            "method": "deterministic-v3",
            "current_goal": self.current_goal,
            "user_constraints": self.user_constraints,
            "user_decisions": self.user_decisions,
            "coach_proposals": self.coach_proposals,
            "unresolved_items": self.unresolved_items,
        }

    def render(self) -> str:
        lines = [
            "Conversation summary (historical linguistic context; not authoritative training data):"
        ]
        if self.current_goal:
            lines.append(f"- User-stated current goal: {self.current_goal}")
        for item in self.user_constraints:
            lines.append(f"- User-stated preference or constraint: {item}")
        for item in self.user_decisions:
            if item != self.current_goal and item not in self.user_constraints:
                lines.append(f"- User-confirmed or rejected discussion point: {item}")
        for item in self.coach_proposals:
            lines.append(f"- Coach proposal only; not confirmed or executed: {item}")
        for item in self.unresolved_items:
            lines.append(f"- Unresolved discussion item: {item}")
        return "\n".join(lines)


class ConversationSummarizer:
    """Compact old completed turns without an extra provider request."""

    GOAL_MARKERS = ("目标", "比赛", "马拉松", "半马", "5k", "10k", "想冲", "希望")
    CONSTRAINT_MARKERS = ("不要", "不想", "只能", "不能", "偏好", "希望", "每周", "安排")
    DECISION_MARKERS = ("同意", "确认", "就这样", "不要", "不需要", "不同意", "改成", "改为")

    def summarize(
        self,
        *,
        previous: ConversationSummary,
        messages: Iterable[CoachMessage],
        token_budget: int,
    ) -> ConversationSummary:
        goal = previous.current_goal
        constraints = list(previous.user_constraints)
        decisions = list(previous.user_decisions)
        proposals = list(previous.coach_proposals)
        unresolved = list(previous.unresolved_items)
        through = previous.through_sequence
        first = previous.from_sequence
        ordered=sorted(messages,key=lambda item:item.sequence_no)
        excluded={getattr(row,"id",None) for row in ordered if row.role=="user" and
                  (getattr(row,"response_metadata_json",None) or {}).get("memory_statement")}
        for message in ordered:
            text = _clean(message.content)
            if not text:
                continue
            through = max(through, int(message.sequence_no))
            if not first:
                first = int(message.sequence_no)
            if getattr(message,"id",None) in excluded or getattr(message,"reply_to_message_id",None) in excluded:
                continue
            if message.role == "user" and (is_non_owner_training_subject(text) or is_history_control_message(text)):
                continue
            lowered = text.lower()
            completed = getattr(message, "completed_at", None)
            if completed:
                text = f"[{completed:%Y-%m-%d %H:%M} UTC] {text}"
            if message.role == "user":
                if any(marker in lowered for marker in self.GOAL_MARKERS) or any(
                    marker in lowered for marker in ("改成", "改为")
                ):
                    goal = text
                if any(marker in lowered for marker in self.CONSTRAINT_MARKERS):
                    constraints = _append_unique(constraints, text, limit=4)
                if any(marker in lowered for marker in self.DECISION_MARKERS):
                    decisions = _append_unique(decisions, text, limit=4)
                if "?" in text or "？" in text or not any(marker in lowered for marker in self.DECISION_MARKERS):
                    unresolved = _append_unique(unresolved, text, limit=3)
            elif message.role == "assistant":
                proposals = _append_unique(proposals, text, limit=3)
        result = ConversationSummary(
            version=previous.version + 1,
            through_sequence=through,
            from_sequence=first,
            current_goal=goal,
            user_constraints=constraints,
            user_decisions=decisions,
            coach_proposals=proposals,
            unresolved_items=unresolved,
        )
        return self._fit(result, token_budget)

    @staticmethod
    def _fit(summary: ConversationSummary, budget: int) -> ConversationSummary:
        value = summary
        while ApproximateTokenEstimator.estimate(value.render()) > budget:
            # A proposal must remain explicitly labelled as unconfirmed where
            # possible. It is safer to drop lower-priority open questions
            # before losing that distinction.
            if value.unresolved_items:
                value = ConversationSummary(**{**value.__dict__, "unresolved_items": value.unresolved_items[1:]})
            elif len(value.user_constraints) > 1:
                value = ConversationSummary(**{**value.__dict__, "user_constraints": value.user_constraints[1:]})
            elif len(value.coach_proposals) > 1:
                value = ConversationSummary(**{**value.__dict__, "coach_proposals": value.coach_proposals[1:]})
            elif len(value.user_decisions) > 1:
                priorities = sorted(range(len(value.user_decisions)), key=lambda i: (
                    "不同意" in value.user_decisions[i] or "拒绝" in value.user_decisions[i], i,
                ))
                drop = priorities[0]
                value = ConversationSummary(**{**value.__dict__, "user_decisions": [
                    text for i, text in enumerate(value.user_decisions) if i != drop
                ]})
            elif value.coach_proposals:
                value = ConversationSummary(**{**value.__dict__, "coach_proposals": []})
            else:
                return ConversationSummary(
                    **{**value.__dict__, "current_goal": _clean(value.current_goal, limit=max(60, budget * 2)) or None}
                )
        return value
