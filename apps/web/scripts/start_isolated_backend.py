"""Isolated local verification backend for apps/web Phase 0-2 visual acceptance.
Creates a temporary MySQL 8 datadir on port 33972 and serves FastAPI on http://127.0.0.1:18732.
Disables project .env loading; never touches production or existing developer databases.
Seeds ONE isolated synthetic verification account + real cycle/workouts/logs/conversation.
"""
import datetime as dt
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import pymysql
import uvicorn

REPO_ROOT = Path(__file__).resolve().parents[3]
APP_WEB_ROOT = Path(__file__).resolve().parents[1]
mysql_command = sys.argv[1] if len(sys.argv) > 1 else os.getenv("GAITLOGIC_MYSQLD") or "mysqld"
mysql_path = shutil.which(mysql_command)
if not mysql_path:
    raise SystemExit("MySQL server not found. Set GAITLOGIC_MYSQLD to the mysqld executable or add it to PATH.")
MYSQL_BIN = Path(mysql_path).resolve(strict=True)
STOP_FILE = APP_WEB_ROOT / ".stop-backend"
MYSQL_PORT = 33972
API_PORT = 18732
DEMO_USER = "v71_preview"
DEMO_PASS = "PreviewPass!2026"

sys.path.insert(0, str(REPO_ROOT))
password = secrets.token_hex(24)
admin_password = secrets.token_hex(30)

os.environ.update(
    MYSQL_HOST="127.0.0.1",
    MYSQL_PORT=str(MYSQL_PORT),
    MYSQL_USER="runner",
    MYSQL_PASSWORD=password,
    MYSQL_DATABASE="gaitlogic_v71_verify",
    JWT_SECRET_KEY=secrets.token_hex(40),
    APP_ENV="test",
    GILO_PLAN_ACTIONS_ENABLED="true",
    GILO_POST_RUN_ENABLED="true",
    GARMIN_SYNC_ROLLOUT_MODE="all",
    MCP_TRAINING_PLAN_WRITE_ENABLED="true",
    WORKOUT_IMPORT_ROLLOUT_MODE="all",
    GAITLOGIC_TEST_DATABASE_URL=f"mysql+pymysql://runner:{password}@127.0.0.1:{MYSQL_PORT}/gaitlogic_v71_verify?charset=utf8mb4",
)

from planner_core.config import Settings, get_settings

Settings.model_config["env_file"] = None
cfg = get_settings()
assert cfg.mysql_database == "gaitlogic_v71_verify" and cfg.mysql_port == MYSQL_PORT
assert not cfg.mcp_http_enabled

if STOP_FILE.exists():
    STOP_FILE.unlink()

with tempfile.TemporaryDirectory(prefix="gaitlogic-v71-") as folder:
    tmp = Path(folder)
    args = [str(MYSQL_BIN), "--no-defaults", f"--basedir={MYSQL_BIN.parents[1]}", f"--datadir={tmp / 'data'}"]
    subprocess.run(args + ["--initialize"], check=True, capture_output=True)
    init = tmp / "init.sql"
    init.write_text(
        f"""ALTER USER 'root'@'localhost' IDENTIFIED BY '{admin_password}';
CREATE DATABASE gaitlogic_v71_verify CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'runner'@'127.0.0.1' IDENTIFIED BY '{password}';
GRANT ALL ON gaitlogic_v71_verify.* TO 'runner'@'127.0.0.1';
""",
        encoding="ascii",
    )
    db = subprocess.Popen(
        args
        + (["--console"] if os.name == "nt" else [])
        + [
            "--bind-address=127.0.0.1",
            "--mysqlx=OFF",
            "--skip-log-bin",
            f"--port={MYSQL_PORT}",
            f"--init-file={init}",
            "--innodb-buffer-pool-size=64M",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(90):
            if db.poll() is not None:
                raise RuntimeError("Isolated MySQL failed to start")
            try:
                conn = pymysql.connect(
                    host="127.0.0.1",
                    port=MYSQL_PORT,
                    user="runner",
                    password=password,
                    database="gaitlogic_v71_verify",
                )
                conn.close()
                break
            except pymysql.MySQLError:
                time.sleep(0.3)
        else:
            raise RuntimeError("Isolated MySQL timed out")
        init.unlink()

        from planner_core.database.base import Base
        from planner_core.database.models import (
            CoachConversation,
            CoachMessage,
            DailyRecoveryCheckin,
            ExternalAccountConnection,
            ExternalActivity,
            PlannedWorkout,
            TrainingBlock,
            TrainingCycle,
            TrainingPlanWritePolicy,
            TrainingPlanWriteProposal,
            UserAccount,
            WorkoutLog,
        )
        from planner_core.database.session import SessionLocal, engine
        from server.main import app
        from server.services.auth_service import hash_password

        assert engine.url.database == "gaitlogic_v71_verify" and engine.url.port == MYSQL_PORT
        Base.metadata.create_all(engine)

        today = dt.date.today()
        monday = today - dt.timedelta(days=today.weekday())
        with SessionLocal() as session:
            user = UserAccount(
                username=DEMO_USER,
                nickname="林远",
                password_hash=hash_password(DEMO_PASS),
                role="user",
                status="active",
            )
            session.add(user)
            session.flush()

            cycle = TrainingCycle(
                user_id=user.id,
                active_user_id=user.id,
                name="2027 春季半马备赛",
                goal="半马 1:34:00",
                description="隔离验收合成周期：稳健累积有氧基础与阈值耐力。",
                target_race_name="春季半程马拉松",
                target_race_date=monday + dt.timedelta(days=110),
                target_result="1:34:00",
                start_date=monday - dt.timedelta(days=21),
                end_date=monday + dt.timedelta(days=110),
                status="active",
            )
            session.add(cycle)
            session.flush()

            block = TrainingBlock(
                user_id=user.id,
                cycle_id=cycle.id,
                block_name="第 4 周 · 有氧强化",
                phase_name="有氧强化",
                week_index=4,
                sort_order=4,
                planned_distance_km=53.7,
                start_date=monday,
                end_date=monday + dt.timedelta(days=6),
            )
            session.add(block)
            session.flush()

            today_offset = (today - monday).days
            plan_specs = [
                (0, "轻松跑 6 km", "easy", 6.0, "5:21-6:06/km", 6.2, 1922, 138, 3),
                (1, "5 × 800m 间歇跑", "interval_speed", 8.7, "3:51-4:03/km", 8.74, 2512, 161, 8),
                (2, "恢复跑 5 km", "recovery", 5.0, "6:06-6:38/km", 5.02, 1720, 128, 2),
                (3, "有氧稳态跑 8 km", "easy", 8.0, "5:15-5:55/km", 8.1, 2460, 144, 4),
                (4, "M 配速稳态跑 10 km", "tempo", 10.0, "4:42-5:04/km", 10.04, 2960, 155, 6),
                (5, "休息日", "rest", 0.0, None, None, None, None, None),
                (6, "长距离有氧跑 16 km", "long_run", 16.0, "5:21-6:06/km", None, None, None, None),
                (9, "轻松跑 10 km", "easy", 10.0, "5:21-6:06/km", None, None, None, None),
                (11, "阈值节奏跑 10 km", "tempo", 10.0, "4:28-4:38/km", None, None, None, None),
            ]
            # Ensure today itself always has a primary workout (M pace 10km) for showcase
            for idx, (offset, title, mtype, pdist, pace_txt, adist, adur, ahr, rpe) in enumerate(plan_specs):
                wdate = monday + dt.timedelta(days=offset)
                pw = PlannedWorkout(
                    user_id=user.id,
                    cycle_id=cycle.id,
                    block_id=block.id,
                    workout_date=wdate,
                    session_index=1,
                    sort_order=idx,
                    weekday=["周一", "周二", "周三", "周四", "周五", "周六", "周日"][wdate.weekday()],
                    phase_name="有氧强化",
                    planned_content=title,
                    main_type_normalized=mtype,
                    planned_distance_km=pdist,
                    target_pace_text=pace_txt,
                )
                session.add(pw)
                session.flush()
                if adist is not None and offset <= today_offset:
                    session.add(
                        WorkoutLog(
                            user_id=user.id,
                            cycle_id=cycle.id,
                            planned_workout_id=pw.id,
                            status_normalized="completed_normal",
                            actual_distance_km=adist,
                            actual_duration_seconds=adur,
                            avg_pace_seconds_per_km=round(adur / adist) if adur else None,
                            avg_heart_rate=ahr,
                            rpe=rpe,
                            activity_date=wdate,
                            review_note="隔离验收合成记录：整体体感良好，配速稳定。",
                            subjective_status="completed" if idx > 0 else "pending",
                        )
                    )

            conn = ExternalAccountConnection(
                user_id=user.id,
                provider="garmin",
                region="cn",
                status="connected",
                masked_account_identifier="lin***@example.local",
                account_identifier_hash=secrets.token_hex(16),
                active_user_provider_key=f"{user.id}:garmin",
                active_account_key=f"garmin:demo:{user.id}",
                connector_version="demo-v1",
                auto_import_enabled=True,
                auto_sync_enabled=False,
                last_successful_sync_at=dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.timedelta(hours=3),
            )
            session.add(conn)
            session.flush()
            now_naive = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
            for act_idx, (days_ago, act_name, dist_m, dur_s, pace_s, hr_bpm) in enumerate(
                [
                    (1, "晨间有氧轻松跑", 8120, 2720, 335, 141),
                    (3, "河滨间歇训练", 9450, 2710, 287, 162),
                    (5, "周末耐力长距离", 16200, 5480, 338, 146),
                ],
                start=1,
            ):
                act_dt = today - dt.timedelta(days=days_ago)
                session.add(
                    ExternalActivity(
                        user_id=user.id,
                        connection_id=conn.id,
                        provider="garmin",
                        external_activity_id=f"synth-review-{act_idx}",
                        connector_version="demo-v1",
                        activity_name=act_name,
                        activity_type="running",
                        start_time_local=dt.datetime.combine(act_dt, dt.time(6, 45)),
                        activity_date=act_dt,
                        processing_status="needs_review",
                        resolution_status="needs_review",
                        apply_status="not_applied",
                        distance_m=dist_m,
                        duration_seconds=dur_s,
                        average_pace_seconds_per_km=pace_s,
                        average_heart_rate_bpm=hr_bpm,
                        fetched_at=now_naive,
                    )
                )

            session.add(TrainingPlanWritePolicy(user_id=user.id, mode="REQUIRE_APPROVAL"))
            proposal_date = (today + dt.timedelta(days=2)).isoformat()
            session.add(
                TrainingPlanWriteProposal(
                    id=str(uuid.uuid4()),
                    user_id=user.id,
                    request_hash=secrets.token_hex(32),
                    content_hash=secrets.token_hex(32),
                    state="PENDING",
                    expires_at=now_naive + dt.timedelta(days=3),
                    payload={
                        "source": "MCP",
                        "operation": {"date": proposal_date, "session_index": 1, "operation": "CREATE"},
                        "before": None,
                        "after": {
                            "planned_content": "轻松恢复跑 6 km（隔离验收示例）",
                            "main_type_normalized": "recovery",
                            "planned_distance_km": "6.0",
                            "target_pace_text": "6:00-6:30/km",
                            "focus_note": "用于验证 MCP 提案仍可通过待办中心确认。",
                        },
                        "impact": {
                            "weekly": [
                                {
                                    "week_start": monday.isoformat(),
                                    "changed_count": 1,
                                    "planned_distance_delta_km": "6.0",
                                    "planned_quality_session_delta": 0,
                                }
                            ]
                        },
                    },
                )
            )

            session.add(
                DailyRecoveryCheckin(
                    user_id=user.id,
                    checkin_date=today,
                    sleep_duration_minutes=450,
                    resting_heart_rate_bpm=49,
                    hrv_value=56,
                    subjective_fatigue=2,
                    muscle_soreness=2,
                    stress_level=2,
                    source="manual",
                )
            )

            now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
            conv = CoachConversation(
                public_id=str(uuid.uuid4()),
                user_id=user.id,
                default_owner_id=user.id,
                title="主对话 · 今日与本周训练",
                status="active",
                last_message_at=now,
            )
            session.add(conv)
            session.flush()

            session.add_all(
                [
                    CoachMessage(
                        public_id=str(uuid.uuid4()),
                        conversation_id=conv.id,
                        role="user",
                        content="我今天完成了 M 配速稳态跑 10 km，结合本周负荷接下来怎么安排？",
                        status="completed",
                        sequence_no=1,
                        client_turn_id="seed_turn_1",
                        completed_at=now,
                    ),
                    CoachMessage(
                        public_id=str(uuid.uuid4()),
                        conversation_id=conv.id,
                        role="assistant",
                        content=(
                            "### 本周负荷与执行结论\n\n"
                            "你本周已完成连续多次有效训练，**M 配速稳态跑 10 km** 控制稳定，平均心率 155 bpm、主观 RPE 6/10。\n\n"
                            "| 训练项目 | 距离 | 平均配速 | 平均心率 | RPE |\n"
                            "| --- | --- | --- | --- | --- |\n"
                            "| 轻松跑 | 6.2 km | 5:10/km | 138 bpm | 3/10 |\n"
                            "| 5×800m 间歇 | 8.7 km | 4:47/km | 161 bpm | 8/10 |\n"
                            "| M 配速稳态跑 | 10.0 km | 4:55/km | 155 bpm | 6/10 |\n\n"
                            "- **明日建议**：保持周六完全休息，优先补足睡眠与水分。\n"
                            "- **周日长距离**：按计划执行 16 km 轻松配速（`5:21–6:06/km`），前 8 km 严控心率漂移。\n"
                            "- **关键提醒**：若周日晨起小腿紧绷或心率明显偏高，先改为 10 km 轻松跑。"
                        ),
                        status="completed",
                        sequence_no=2,
                        client_turn_id="seed_turn_2",
                        completed_at=now,
                        evidence_refs_json=[
                            {
                                "document_id": "demo-endurance-load-01",
                                "title": "耐力训练负荷与恢复管理原则（隔离验收示例）",
                                "section": "weekly-progression",
                                "source_id": "src-demo-endurance-01",
                                "source_title": "耐力训练负荷与恢复管理参考指南（隔离验收示例）",
                                "knowledge_version": "v2.0-preview",
                                "evidence_level": "moderate",
                                "excerpt": "连续质量课或稳态负荷后，安排低强度有氧或完全休息日有助于糖原恢复与减少累积疲劳。",
                                "limitations": ["仅适用于隔离验收预览，不替代个体化医疗或专业教练处方。"],
                            },
                            {
                                "document_id": "demo-endurance-load-01",
                                "title": "耐力训练负荷与恢复管理原则（隔离验收示例）",
                                "section": "weekly-progression",
                                "source_id": "src-demo-endurance-01",
                                "source_title": "耐力训练负荷与恢复管理参考指南（隔离验收示例）",
                                "knowledge_version": "v2.0-preview",
                                "evidence_level": "moderate",
                                "excerpt": "连续质量课或稳态负荷后，安排低强度有氧或完全休息日有助于糖原恢复与减少累积疲劳。",
                                "limitations": ["仅适用于隔离验收预览，不替代个体化医疗或专业教练处方。"],
                            },
                        ],
                        response_metadata_json={
                            "training_fact_context": {
                                "range_start": monday.isoformat(),
                                "range_end": today.isoformat(),
                                "range_label": "本周截至当前日期",
                                "as_of": today.isoformat(),
                                "sources": ["GARMIN", "WORKOUT_LOG"],
                                "gaps": ["hrv_baseline"],
                                "issues": [],
                            },
                            "limitations": [
                                {
                                    "code": "SYNTHETIC_PREVIEW",
                                    "message": "当前为本地隔离验收合成数据（未连接外部 LLM / Garmin），仅供视觉与交互验证。",
                                }
                            ],
                            "presentation": {
                                "schema_version": "1.0",
                                "blocks": [
                                    {
                                        "type": "metric_card",
                                        "id": "blk-week-summary",
                                        "title": "本周执行摘要",
                                        "evidence_ref": "ev-week-summary",
                                        "source_kind": "training_record",
                                        "source_label": "隔离训练日志汇总",
                                        "rows": [
                                            {
                                                "label": "周累计完成",
                                                "metrics": [
                                                    {"label": "里程", "value": 6.2, "unit": "km"},
                                                    {"label": "平均心率", "value": 138, "unit": "bpm"},
                                                ],
                                            }
                                        ],
                                        "detail": "本摘要由本地隔离数据生成，正式调整课表前须由用户手动确认。",
                                    },
                                    {
                                        "type": "knowledge_citation",
                                        "id": "dup-kc-1",
                                        "title": "耐力训练负荷与恢复管理原则（重复引用测试）",
                                        "evidence_ref": "ev-dup-kc",
                                        "source_kind": "knowledge",
                                        "source_label": "耐力训练负荷与恢复管理参考指南",
                                        "detail": "用于验证前端不再重复展示知识依据卡片。",
                                    },
                                ],
                                "term_annotations": [
                                    {
                                        "term_id": "term-m-pace",
                                        "name_zh": "M 配速",
                                        "name_en": "Marathon Pace",
                                        "aliases": ["M 配速", "马拉松配速"],
                                        "category": "pacing",
                                        "definition": "目标马拉松比赛的稳定巡航配速区间，通常对应有氧门槛下方的高效燃脂与糖原平衡强度。",
                                        "applicability": "适用于有氧强化期与半马/全马专项稳态课。",
                                        "common_misconceptions": "不等同于轻松跑；若连续疲劳或心率明显漂移应适度放慢。",
                                        "source_ids": ["src-demo-endurance-01"],
                                        "version": "1.0",
                                        "status": "active",
                                    },
                                    {
                                        "term_id": "term-rpe",
                                        "name_zh": "RPE",
                                        "name_en": "Rating of Perceived Exertion",
                                        "aliases": ["RPE", "主观疲劳度"],
                                        "category": "load",
                                        "definition": "1–10 分的主观用力感评分，用于结合心率与配速共同判断训练刺激与身体疲劳。",
                                        "applicability": "每次训练完成后快速记录，便于追踪长期恢复趋势。",
                                        "common_misconceptions": "睡眠不足或高温环境下 RPE 升高是正常生理反馈，并非配速退步。",
                                        "source_ids": ["src-demo-endurance-01"],
                                        "version": "1.0",
                                        "status": "active",
                                    },
                                ],
                                "suggested_questions": [
                                    {"id": "sq-1", "question": "周日 16 km 长距离前 8 km 怎么控制心率？"},
                                    {"id": "sq-2", "question": "如果周六体感仍疲劳需要调整下周课表吗？"},
                                ],
                                "actions": [
                                    {"type": "open_adaptive_proposal", "proposal_id": 1}
                                ],
                            },
                        },
                    ),
                ]
            )

            # Seed second thread with 16 messages for long-conversation scroll profiling
            long_conv = CoachConversation(
                public_id=str(uuid.uuid4()),
                user_id=user.id,
                title="长对话性能验收 · 备赛周期复盘",
                status="active",
                last_message_at=now - dt.timedelta(minutes=5),
            )
            session.add(long_conv)
            session.flush()
            long_msgs = []
            for turn_idx in range(1, 9):
                ts = now - dt.timedelta(minutes=40 - turn_idx * 4)
                long_msgs.append(
                    CoachMessage(
                        public_id=str(uuid.uuid4()),
                        conversation_id=long_conv.id,
                        role="user",
                        content=f"第 {turn_idx} 轮复盘提问：我在有氧强化第 {turn_idx} 周完成 52 km，间歇课平均心率 162 bpm，下周需要微调吗？",
                        status="completed",
                        sequence_no=turn_idx * 2 - 1,
                        client_turn_id=f"long_seed_u_{turn_idx}",
                        completed_at=ts,
                    )
                )
                long_msgs.append(
                    CoachMessage(
                        public_id=str(uuid.uuid4()),
                        conversation_id=long_conv.id,
                        role="assistant",
                        content=(
                            f"#### 第 {turn_idx} 周负荷评估\n\n"
                            f"本周完成量稳步控制在计划区间内，间歇课心率响应一致。\n\n"
                            f"- 建议保持轻松跑占总跑量 **75%–80%**\n"
                            f"- 周末长距离配速维持在 `5:20–6:00/km`，避免后段无意义冲刺\n"
                            f"- 若出现异常酸痛请优先休息观察。"
                        ),
                        status="completed",
                        sequence_no=turn_idx * 2,
                        client_turn_id=f"long_seed_a_{turn_idx}",
                        completed_at=ts + dt.timedelta(seconds=20),
                    )
                )
            session.add_all(long_msgs)
            session.commit()

        print(f"READY http://127.0.0.1:{API_PORT} user={DEMO_USER}", flush=True)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=API_PORT, access_log=False))

        def monitor():
            for _ in range(7200):
                if STOP_FILE.exists():
                    STOP_FILE.unlink()
                    break
                time.sleep(1)
            server.should_exit = True

        threading.Thread(target=monitor, daemon=True).start()
        server.run()
    finally:
        if db.poll() is None:
            try:
                with pymysql.connect(host="127.0.0.1", port=MYSQL_PORT, user="root", password=admin_password, connect_timeout=4) as admin:
                    with admin.cursor() as cursor:
                        cursor.execute("SELECT @@datadir")
                        if Path(cursor.fetchone()[0]).resolve() == (tmp / "data").resolve():
                            cursor.execute("SHUTDOWN")
                db.wait(timeout=15)
            except Exception:
                if db.poll() is None:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/pid", str(db.pid), "/t", "/f"], check=False)
                    else:
                        db.terminate()
        db.wait(timeout=15)
        if os.name == "nt":
            time.sleep(1.5)
