"""Public synthetic Gilo v2 contract cases, revision 1.

Rules score task/metric behavior only, not natural-language coaching quality.
The ordinal split is published and stable; no real athlete data is used.
"""
ROUTING_CASES = (
    ("今天跑了多少公里", "FACT_QUERY"),
    ("昨日跑量是多少", "FACT_QUERY"),
    ("我本月跑了多少", "FACT_QUERY"),
    ("上个月的跑量多少", "FACT_QUERY"),
    ("最近 7 天跑了多少公里", "FACT_QUERY"),
    ("本周我一共跑了多少", "FACT_QUERY"),
    ("看看明天该怎么跑", "TRAINING_ADVICE"),
    ("下次怎么安排", "TRAINING_ADVICE"),
    ("分析今天的轻松跑", "TODAY_WORKOUT_ANALYSIS"),
    ("分析昨天有氧长距离", "TODAY_WORKOUT_ANALYSIS"),
    ("今天的阈值训练跑得怎么样", "TODAY_WORKOUT_ANALYSIS"),
    ("分析2026-11-26训练", "TODAY_WORKOUT_ANALYSIS"),
    ("分析我今天的间歇训练，再看看明天应该怎么跑", "TODAY_WORKOUT_ANALYSIS"),
    ("我的活动 external_activity:120 表现怎么样", "ACTIVITY_ANALYSIS"),
    ("分析 workout_log:200", "ACTIVITY_ANALYSIS"),
    ("分析 external_activity:201 和 external_activity:203", "ACTIVITY_ANALYSIS"),
    ("复盘本周", "PERIOD_ANALYSIS"),
    ("分析本月训练", "PERIOD_ANALYSIS"),
    ("最近28天我的训练表现怎么样", "PERIOD_ANALYSIS"),
    ("分析上个月的训练", "PERIOD_ANALYSIS"),
    ("复盘我的半马 external_activity:205", "RACE_REVIEW"),
    ("今天比赛复盘", "RACE_REVIEW"),
    ("复盘昨天的马拉松", "RACE_REVIEW"),
    ("我的比赛复盘 external_activity:210", "RACE_REVIEW"),
    ("分析我本周的计划完成率", "PLAN_COMPLIANCE"),
    ("评估我今天是否完成训练计划", "PLAN_COMPLIANCE"),
    ("分析我本月的训练计划", "PLAN_REVIEW"),
    ("复盘昨天的课表", "PLAN_REVIEW"),
    ("这次跑得怎么样？", "CLARIFY_ACTIVITY"),
    ("上一组为什么掉速？", "CLARIFY_ACTIVITY"),
    ("这一组表现怎么样？", "CLARIFY_ACTIVITY"),
    ("这次训练的分段怎么看？", "CLARIFY_ACTIVITY"),
    ("什么是乳酸阈值", None),
    ("间歇训练有什么作用", None),
    ("心率区间一般怎么定义", None),
    ("你好", None),
    ("谢谢你", None),
    ("阈值训练和节奏训练的区别是什么", None),
    ("明天的正式课表是什么", None),
    ("最近训练状态如何", None),
)

# Rows are distance in metres, elapsed seconds, and whether to test a real half boundary.
# Expected values are independently enumerated, not computed by the implementation.
HALF_CASES = (
    ("even", ((1000, 220), (1000, 240)), 20),
    ("faster", ((1000, 250), (1000, 220)), -30),
    ("same", ((1000, 250), (1000, 250)), 0),
    ("no-boundary", ((1001, 220), (999, 240)), None),
    ("uneven-2", ((750, 180), (250, 60), (1000, 232)), -8),
    ("uneven-3", ((600, 144), (1400, 336), (2000, 456)), -12),
    ("warm-first", ((300, 100), (700, 170), (1000, 245)), -25),
    ("extra-tail", ((1000, 220), (1000, 240), (10, 6)), None),
    ("half-800", ((800, 184), (800, 192)), 10),
    ("halves-400", ((400, 81), (400, 73)), -20),
    ("halves-5k", ((5000, 1100), (5000, 1175)), 15),
    ("halves-10k", ((10000, 2300), (10000, 2230)), -7),
    ("halves-2k", ((2000, 498), (2000, 520)), 11),
    ("halves-1mi", ((1600, 352), (1600, 368)), 10),
    ("halves-short", ((200, 45), (200, 48)), 15),
    ("symmetric", ((300, 68), (700, 162), (700, 154), (300, 76)), 0),
    ("one-lap", ((1200, 310),), None),
    ("unequal-count", ((1000, 222), (300, 63), (700, 168)), 9),
    ("too-short", (), None),
    ("zero-distance", ((0, 10), (500, 120)), None),
)

# Selected profile vectors: work-index set and expected combined seconds/km.
WORK_CASES = (
    ("400x2", ((400, 84), (100, 45), (400, 88)), (1, 3), 215),
    ("800x2", ((800, 168), (200, 80), (800, 176)), (1, 3), 215),
    ("threshold", ((2000, 460), (400, 115), (2000, 470)), (1, 3), 232.5),
    ("time-based", ((940, 210), (420, 140), (1060, 210)), (1, 3), 210),
    ("no-roles", ((1000, 255), (1000, 250)), (), None),
    ("warmup", ((2000, 620), (1000, 222), (1000, 228)), (2, 3), 225),
    ("cooldown", ((1000, 240), (1000, 234), (1600, 500)), (1, 2), 237),
    ("varied", ((1000, 205), (2000, 450), (500, 100)), (1, 2, 3), 215.71),
    ("uneven", ((500, 100), (1500, 360)), (1, 2), 230),
    ("identical", ((2000, 500), (2000, 500)), (1, 2), 250),
    ("one-sample", ((1300, 260), (600, 120)), (1,), 200),
    ("ten-a", ((100, 21), (100, 25), (100, 23)), (1, 2, 3), 230),
    ("three-mile", ((1600, 350), (1600, 365), (1600, 370)), (1, 2, 3), 226.04),
    ("with-recovery", ((300, 70), (300, 120), (300, 74)), (1, 3), 240),
    ("longer-work", ((1500, 345), (900, 207)), (1, 2), 230),
    ("short-prefix", ((350, 73), (650, 143), (500, 102)), (2, 3), 213.04),
    ("easy-and-fast", ((5000, 1480), (800, 160)), (2,), 200),
    ("one-minute", ((325, 60), (330, 60)), (1, 2), 183.21),
    ("bare-split", ((900, 200),), (), None),
    ("four-efforts", ((500, 105), (500, 102), (500, 101), (500, 100)), (1, 2, 3, 4), 204),
)

def frozen_split(index: int) -> str:
    """Published partition; every fourth case in each suite is holdout."""
    return "holdout" if index % 4 == 3 else "development"
