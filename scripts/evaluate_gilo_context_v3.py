"""Fixed synthetic longitudinal context policy probe; optional bounded DeepSeek."""
from argparse import ArgumentParser
from datetime import datetime, timedelta, timezone
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planner_core.config import Settings
from server.agent.context import AgentContextBuilder
from server.agent.enums import AgentIntent
from server.agent.model_contract import model_capabilities, context_budget
from server.agent.orchestrator import GaitLogicCoachAgent
from server.agent.providers.openai_compatible import OpenAICompatibleAgentGateway
from server.agent.registry import AgentToolRegistry
from server.agent.schemas import AgentRequest
from server.services.conversation_context_builder import ConversationContextBuilder

AS_OF = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
QUESTION = "只回看对话：之前约定的合成跑团联络代号是什么？只返回代号。若上下文未提到，请回答 UNKNOWN，不要猜。"
MARKER = "GL-QUARTZ-438"


def synthetic_messages(days):
    result = []
    for offset in range(days):
        i = offset + 1
        time = AS_OF - timedelta(days=days - offset)
        label = f"约定跑团联络代号为 {MARKER}。" if i == days - 38 else ""
        result.append(SimpleNamespace(id=i, sequence_no=i, status="completed", role="user",
                                      completed_at=time, content=f"第{i}天的合成训练未记录距离；讨论训练日志排版与赛后复盘。" * 4 + label))
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Refusing to overwrite results.")
    key, model = os.getenv("GILO_EVAL_API_KEY"), os.getenv("GILO_EVAL_MODEL")
    if args.live and (not key or model not in {"deepseek-flash", "deepseek-v4-flash"}):
        parser.error("Authorized DeepSeek evaluation-only configuration required.")
    setup = dict(_env_file=None, COACH_AGENT_BASE_URL="https://api.deepseek.com/v1",
                 COACH_CONTEXT_HARD_TOKENS=256000, COACH_AGENT_ENABLED=True,
                 COACH_AGENT_MODEL=model or "deepseek-flash", COACH_CHAT_FAST_MODEL=model or "deepseek-flash",
                 COACH_CHAT_FAST_MAX_OUTPUT_TOKENS=512, COACH_AGENT_MAX_RETRIES=0)
    shown = []
    policies = [("legacy", 24, 4000), ("32k", 512, 32000), ("64k", 512, 64000),
                ("128k", 512, 128000), ("256k", 512, 256000), ("adaptive", 512, 4000)]
    for days in (30, 90, 180, 365):
        source = synthetic_messages(days)
        for label, max_messages, soft in policies:
            limits = Settings(**setup, COACH_CONTEXT_SOFT_TOKENS=max(4000, soft))
            capability = model_capabilities(limits, setup["COACH_AGENT_MODEL"])
            budget = context_budget(limits, capability, 512, tools=False)
            # In service the default normal model soft budget is 32k, with
            # separately configured history budget. Test high bands visibly.
            available = min(soft, max(0, budget.input_limit - 14000))
            window = ConversationContextBuilder(max_messages=max_messages, token_budget=available,
                                                raw_first=label != "legacy").build(source)
            shown.append({"days": days, "strategy": label, "messages": len(window.messages),
                          "estimated_history_tokens": window.estimated_tokens,
                          "contains_marker": any(MARKER in row.content for row in window.messages)})
    live = []
    if args.live:
        settings = Settings(**setup, COACH_AGENT_API_KEY=key)
        gateway = OpenAICompatibleAgentGateway(settings)
        try:
            for variant, count, tokens in (("legacy", 24, 4000), ("extended", 512, 9000), ("extended-repeat", 512, 9000)):
                history = ConversationContextBuilder(max_messages=count, token_budget=tokens,
                                                     raw_first=variant != "legacy").build(synthetic_messages(90))
                registry = AgentToolRegistry()
                coach = GaitLogicCoachAgent(gateway=gateway, registry=registry,
                                           context_builder=AgentContextBuilder(clock=lambda: AS_OF))
                response = coach.run(AgentRequest(user_id=70001, message=QUESTION,
                                                  intent=AgentIntent.CASUAL_CONVERSATION,
                                                  conversation_context=history.messages, stored_history=True))
                expected = MARKER if any(MARKER in row.content for row in history.messages) else "UNKNOWN"
                # No stored raw model text; retain the exact-match decision.
                actual = re.sub(r"[\s`。.!]", "", response.answer or "").upper()
                live.append({"variant": variant, "expected": expected, "status": response.status.value,
                             "correct": actual == expected, "messages": len(history.messages),
                             "usage": asdict(gateway.last_usage), "budget": gateway.last_budget})
        finally:
            gateway.close()
    with args.out.open("x", encoding="utf-8") as file:
        json.dump({"protocol": "gilo-context-v3-synthetic-r1", "policy_matrix": shown, "live": live}, file, indent=2)


if __name__ == "__main__":
    main()
