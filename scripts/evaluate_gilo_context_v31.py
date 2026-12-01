"""Native-stream longitudinal synthetic evaluation, using only authorized Flash."""
from argparse import ArgumentParser
from dataclasses import asdict
from datetime import datetime, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from time import perf_counter
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from planner_core.config import Settings
from server.agent.context import AgentContextBuilder
from server.agent.enums import AgentIntent
from server.agent.orchestrator import GaitLogicCoachAgent
from server.agent.providers.openai_compatible import OpenAICompatibleAgentGateway
from server.agent.providers.schemas import AgentProviderUsage
from server.agent.schemas import AgentContextSeed, AgentRequest
from server.agent.registry import AgentToolRegistry
from server.agent.turn_io import TurnCancelled, TurnIO, bind_turn_io
from server.model_tasks import coach_intent_model_profile
from server.services.conversation_context_builder import ConversationContextBuilder

SUITE = ROOT / "evaluation/coach_agent/gilo_context_v31.json"


def history(case, base, stamp):
    rows = []
    for day in range(case["days"] + int(bool(case.get("append")))):
        offset = case["days"] - day
        word = f"第{day + 1}天模拟沟通：核对训练记录、讨论配速单位和恢复线索，没有可引用的正式成绩。" * 3
        if offset == case["offset"]:
            word += base["old_discussion"]
        if offset == 0:
            word = "接着前一轮继续，还是把讨论和正式目标分开。"
        rows.append(SimpleNamespace(id=day + 1, sequence_no=day + 1, status="completed", role="user",
                                    completed_at=stamp - timedelta(days=offset), content=word))
    return ConversationContextBuilder(max_messages=512, token_budget=case["budget"], raw_first=True).build(rows)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    raw = SUITE.read_bytes()
    digest = sha256(raw).hexdigest()
    if args.out.exists() or digest != args.expected_sha256:
        parser.error("New artifact and the frozen suite hash are required.")
    base = json.loads(raw)
    stamp = datetime.fromisoformat(base["as_of"])
    key, model = os.getenv("GILO_EVAL_API_KEY"), os.getenv("GILO_EVAL_MODEL", "deepseek-flash")
    if args.live and (not key or model not in {"deepseek-flash", "deepseek-v4-flash"}):
        parser.error("Only the existing authorized Flash evaluation profile is accepted.")
    rows = []
    if args.live:
        settings = Settings(_env_file=None, COACH_AGENT_ENABLED=True, COACH_AGENT_API_KEY=key,
                            COACH_AGENT_BASE_URL="https://api.deepseek.com/v1", COACH_AGENT_MODEL=model,
                            COACH_CHAT_FAST_MODEL=model, COACH_CHAT_FAST_MAX_OUTPUT_TOKENS=550,
                            COACH_AGENT_MAX_RETRIES=0, COACH_CONTEXT_HARD_TOKENS=256000)
        gateway = OpenAICompatibleAgentGateway(settings)
    try:
        for case in base["cases"]:
            window = history(case, base, stamp)
            expected = any("88分钟" in item.content for item in window.messages)
            result = {"id": case["id"], "split": case["split"], "days": case["days"], "history_budget": case["budget"],
                      "messages": len(window.messages), "history_estimate": window.estimated_tokens,
                      "old_candidate_visible": expected}
            if args.live:
                events = []
                gateway.last_usage = AgentProviderUsage()
                gateway.last_budget = {}
                agent = GaitLogicCoachAgent(gateway=gateway, registry=AgentToolRegistry(),
                                            context_builder=AgentContextBuilder(clock=lambda: stamp))
                request = AgentRequest(user_id=70101, message=case["question"], intent=AgentIntent.CASUAL_CONVERSATION,
                                       stored_history=True, conversation_context=window.messages,
                                       conversation_summary="历史摘要：近期讨论仅涉及日志展示偏好。" if case.get("summary") else None)
                seed = AgentContextSeed(
                    current_cycle={"goal": base["active_goal"], "data_status": "AVAILABLE", "is_active": True},
                    recent_training={"summary": {"total_distance_km": 17.5}} if case.get("facts") else None,
                )
                started = perf_counter()
                with bind_turn_io(TurnIO(True, lambda: False, lambda kind, data: events.append((kind, data)))):
                    answer = agent.run(request, context_seed=seed)
                elapsed = (perf_counter() - started) * 1000
                body = re.sub(r"\s+", "", answer.answer or "")
                result.update(status=answer.status.value, candidate_mentioned="88" in body,
                              current_goal_mentioned="42" in body, says_unknown=any(word in body for word in ("未知", "没有", "未提供")),
                              usage=asdict(gateway.last_usage), local_estimate=gateway.last_budget, safe_result_ms=round(elapsed, 2),
                              events=events)
            rows.append(result)
        cancelled = None
        if args.live:
            events = []
            profile = coach_intent_model_profile(settings, AgentIntent.CASUAL_CONVERSATION)
            with bind_turn_io(TurnIO(True, lambda: bool(events), lambda kind, data: events.append((kind, data)))):
                try:
                    gateway._request(messages=[{"role": "user", "content": "输出一段合成 JSON 用于取消验证。"}],
                                     tools=[], intent=AgentIntent.CASUAL_CONVERSATION, profile=profile)
                    cancelled = False
                except TurnCancelled:
                    cancelled = True
    finally:
        if args.live:
            gateway.close()
    with args.out.open("x", encoding="utf-8") as file:
        json.dump({"suite_sha256": digest, "live": args.live, "cases": rows,
                   "local_cancel_observed": cancelled, "remote_cancel_confirmed": None}, file, indent=2)


if __name__ == "__main__":
    main()
