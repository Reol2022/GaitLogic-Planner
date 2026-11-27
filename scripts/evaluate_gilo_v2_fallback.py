"""Compare the frozen v1 and current deterministic fallbacks on public fictional inputs."""
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
from types import ModuleType
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server.agent.context import AgentContextBuilder
from server.agent.enums import AgentIntent, AgentToolStatus
from server.agent.fallback import DeterministicCoachFallback
from server.agent.professional_training_analysis import analyze_workout
from server.agent.schemas import AgentRequest, AgentToolResult
from tests.test_gilo_v2_analysis import detail

BASE = "96f32d4"
BASE_FILE = "server/agent/fallback.py"


def baseline():
    code = subprocess.check_output(["git", "show", f"{BASE}:{BASE_FILE}"], cwd=ROOT)
    module = ModuleType("gilo_v1_frozen_fallback")
    sys.modules[module.__name__] = module
    # Fixed historical repository revision, never a user-provided program.
    exec(compile(code, f"{BASE}:{BASE_FILE}", "exec"), module.__dict__)
    return module.DeterministicCoachFallback()


def main():
    old = baseline()
    new = DeterministicCoachFallback()
    now = datetime(2026, 11, 27, 9, tzinfo=timezone.utc)
    cases = (
        ("无正式课表", detail()),
        ("无 RPE", detail([(2000, 480), (2000, 520)], work=(1, 2))),
        ("汇总圈不可用", detail([(4000, 1000)], valid=False)),
        ("多活动日志未选单段", detail(selected=False)),
        ("训练两段等距", detail([(2000, 480), (2000, 520)])),
        ("训练分段不等距", detail([(1100, 275), (2900, 725)])),
        ("工作与恢复分开", detail([(1000, 210), (2000, 560), (1000, 230)], work=(1, 3))),
        ("用户称比赛但无设备赛事标签", detail([(2000, 470), (2000, 530)])),
        ("无平均心率", detail()),
        ("活动引用查无记录", None),
    )
    cases[-2][1]["selected_activity"]["average_heart_rate_bpm"] = None
    for label, row in cases:
        req = AgentRequest(user_id=1, message="分析我今天训练", intent=AgentIntent.PERSONAL_TRAINING_ANALYSIS)
        context = AgentContextBuilder(clock=lambda: now).build(req)
        if row is not None:
            context = context.model_copy(update={
                "analysis_task": "TODAY_WORKOUT_ANALYSIS",
                "training_analysis": [analyze_workout(row)],
                "tool_results": [AgentToolResult(tool_call_id=UUID(int=1), tool_name="get_workout_detail", status=AgentToolStatus.SUCCEEDED, data=row)],
            })
        options = dict(intent=req.intent, message=req.message, context=context)
        print(label)
        print("A", old.build(**options).answer.replace("\n", " "))
        print("B", new.build(**options).answer.replace("\n", " "))


if __name__ == "__main__":
    main()
