"""Policy categories and training principles, not evidence or authorization."""
from enum import Enum
import re


class TrainingPolicyKind(str, Enum):
    HARD_CONSTRAINT = "HARD_CONSTRAINT"
    SAFETY_POLICY = "SAFETY_POLICY"
    SOFT_CONSTRAINT = "SOFT_CONSTRAINT"
    TRAINING_PREFERENCE = "TRAINING_PREFERENCE"
    SCIENTIFIC_EVIDENCE = "SCIENTIFIC_EVIDENCE"
    COACHING_JUDGMENT = "COACHING_JUDGMENT"


POLICY_BOUNDARIES = {
    TrainingPolicyKind.HARD_CONSTRAINT.value: "Owner authorization, plan version, dates, session count, executable distance and duration consistency.",
    TrainingPolicyKind.SAFETY_POLICY.value: "Existing risk rules, symptoms, unresolved recovery limitations and high-risk confirmation.",
    TrainingPolicyKind.SOFT_CONSTRAINT.value: "Mileage progression, long-run share, quality spacing and recovery weeks are contextual heuristics. Product apply caps remain product policies.",
    TrainingPolicyKind.TRAINING_PREFERENCE.value: "Explicit runner preferences and available schedule, within the authorized constraints.",
    TrainingPolicyKind.SCIENTIFIC_EVIDENCE.value: "Only admitted retrieved source evidence with population, measurement and limitations.",
    TrainingPolicyKind.COACHING_JUDGMENT.value: "Task-specific plan choice using observed facts and the stated constraints.",
}


def training_principles(*, preference: str = "", runner_level: str = "", allow_double=False, recovery_limited=False) -> dict:
    """Organize methods by dimension. A preference never proves adherence or readiness."""
    text = preference.casefold()
    selected = [
        {"dimension":"periodization","method":"progressive_base_specificity_recovery","status":"CANDIDATE"},
        {"dimension":"load_management","method":"individualized_progression","status":"CANDIDATE"},
    ]
    limitations = []
    if "丹尼尔斯" in text or "daniels" in text:
        selected.append({"dimension":"training_system","method":"daniels_intensity_reference","status":"REQUESTED"})
        limitations.append("Current validated ability is needed for exact individual pace; a saved or historical PB is a reference only.")
    if "卡诺瓦" in text or "canova" in text or "马拉松专项" in text:
        selected.append({"dimension":"periodization","method":"race_specificity","status":"REQUESTED"})
        limitations.append("Specific work requires an appropriate training phase and established load.")
    if "极化" in text or "polarized" in text:
        selected.append({"dimension":"intensity_distribution","method":"polarized","status":"REQUESTED"})
    if "金字塔" in text or "pyramidal" in text:
        selected.append({"dimension":"intensity_distribution","method":"pyramidal","status":"REQUESTED"})
    if "阈值" in text or "threshold" in text or "挪威" in text or "norwegian" in text:
        selected.append({"dimension":"workout_method","method":"controlled_threshold","status":"REQUESTED"})
    if re.search(r"双阈值|double.threshold",text):
        selected.append({"dimension":"workout_method","method":"double_threshold",
                         "status":"REQUIRES_REVIEW" if allow_double and not recovery_limited and runner_level not in {"beginner","novice","初级","新手"} else "NOT_CURRENTLY_SUPPORTED"})
        limitations.append("Two separate threshold sessions on one day, compatible load history, recovery and intensity monitoring are required. Do not infer lactate control or impose a mileage threshold.")
    limitations.extend(("A single workout method is not proof of full adherence to a named system.",
                        "Do not convert training hours into kilometres without an explicit compatible pace.",
                        "Do not enforce a fixed distribution ratio by adding quality work. Distance, time and session counts are independent."))
    return {"candidate_principles":selected,"limitations":limitations,"policy_categories":POLICY_BOUNDARIES}


def serious_symptom_report(text: str) -> bool:
    # Conservative user-reported safety gate, not a diagnosis or risk score.
    clauses=re.split(r"[，。；！？,.!?;]|但是|但|不过",text)
    pattern=r"胸痛|胸口疼|晕厥|昏厥|严重呼吸困难|呼吸困难|chest pain|faint(?:ed|ing)|severe shortness of breath"
    for clause in clauses:
        for match in re.finditer(pattern,clause,re.I):
            prefix = clause[:match.start()]
            if re.search(r"假设|假如|如果|若出现|朋友|虚构|举例|hypothetical|my friend|what if|if i", prefix, re.I):
                continue
            if not re.search(r"没有|未出现|无|否认|not|no ",prefix[-8:],re.I):
                return True
    return False


def science_topic(message: str) -> str | None:
    """Only controlled generic retrieval topics leave the personal plan context."""
    topics = (
        (r"双阈值|挪威|norwegian|double.threshold","阈值训练 强度控制 恢复 双阈值 适用条件"),
        (r"极化|金字塔|polarized|pyramidal|80\s*/\s*20","耐力训练 强度分布 低强度 阈值 高强度 统计口径"),
        (r"丹尼尔斯|daniels|vdot|跑力|配速区间","VDOT 近期比赛表现 配速区间 适用限制"),
        (r"卡诺瓦|canova|马拉松专项|减量期","马拉松专项 周期训练 渐进负荷 比赛减量"),
        (r"10\s*%|渐进负荷|跑量增长|长距离占比","跑量渐进 训练负荷 长距离安排 恢复"),
    )
    for pattern,topic in topics:
        if re.search(pattern,message,re.I):
            return topic
    return None
