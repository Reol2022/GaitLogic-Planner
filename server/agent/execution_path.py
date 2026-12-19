"""Execution strategy derived from the existing classified intent."""
import re
from enum import Enum

from server.agent.enums import AgentIntent


class ExecutionPath(str, Enum):
    FAST = "FAST"
    AGENT = "AGENT"
    WORKFLOW = "WORKFLOW"


def glossary_answer(intent: AgentIntent, message: str) -> str | None:
    if intent != AgentIntent.GENERAL_TRAINING_QUESTION or safety_sensitive(message):
        return None
    # A complete definition query alone may use the existing local glossary.
    # Numerical, individualized, ambiguity or medical/safety questions stay
    # on the existing evidence-driven path.
    value = message.strip().rstrip("。？！?!").strip()
    match = re.fullmatch(r"(?:什么是|请解释|解释|what is)\s*(.+)", value, flags=re.I)
    if not match:
        match = re.fullmatch(r"(.+?)\s*(?:是什么|是什么意思)", value)
    if not match:
        return None
    needle = match.group(1).strip().casefold()
    if len(needle) < 2:
        return None
    from server.services.coach_presentation import glossary
    candidates = [term for term in glossary() if needle in {
        alias.casefold() for alias in (*term.aliases, term.name_zh, term.name_en)
    }]
    if len(candidates) != 1:
        return None
    term = candidates[0]
    # These entries are product glossary descriptions, not retrieved studies.
    return f"{term.name_zh}：{term.definition}\n\n适用：{term.applicability}\n\n常见误区：{term.common_misconceptions}"


def safety_sensitive(message: str) -> bool:
    return bool(re.search(r"疼痛|胸痛|胸闷|头晕|晕厥|气短|呼吸困难|伤病|受伤|发烧|异常心率|过度疲劳|"
                          r"chest pain|dizziness|fainting|injur(?:y|ed)|shortness of breath|fever", message, re.I))


def execution_path(intent: AgentIntent, task: str | None = None, message: str = "") -> ExecutionPath:
    if intent == AgentIntent.PLAN_ADJUSTMENT_ANALYSIS:
        return ExecutionPath.WORKFLOW
    if safety_sensitive(message):
        return ExecutionPath.AGENT
    if intent in {AgentIntent.CASUAL_CONVERSATION, AgentIntent.COACH_CAPABILITY_QUERY} or task in {
        "TERM_EXPLANATION", "FACT_QUERY", "PLAN_FACT", "CLARIFY_PERIOD", "CLARIFY_PLAN",
    }:
        return ExecutionPath.FAST
    return ExecutionPath.AGENT
