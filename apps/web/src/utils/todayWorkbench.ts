import type { MobileActivityItem } from "@/api/mobileTraining";
import type { PlannedWorkout, RuleLoopEvaluation, TrainingReadinessToday } from "@/types/models";
import type { RunnerStateSnapshot } from "@/types/runnerState";
import { volumeTrendDisplay } from "@/utils/runnerStateDisplay";

export interface LoadKpiDisplay {
  label: string;
  badge?: string;
  value: number | string | null;
  decimals: number;
  unit: string;
  showSign: boolean;
  subtext: string;
  tone: "default" | "ok" | "warn" | "muted";
}

const RULE_CODE_LABELS: Record<string, string> = {
  DAILY_PAIN_REVIEW_REQUIRED: "疼痛风险提醒",
  DAILY_HIGH_FATIGUE_CAUTION: "疲劳度偏高提醒",
  DAILY_POOR_SLEEP_NOTICE: "睡眠不足提示",
  DAILY_CONSECUTIVE_HARD_DAYS: "连续高强度提醒",
  DAILY_LOAD_SPIKE_NOTICE: "负荷波动提醒",
  DAILY_RECOVERY_CHECKIN_MISSING: "恢复记录缺失提示",
  WEEK_PAIN_REPORTED_REVIEW_REQUIRED: "周度疼痛复核提醒",
  WEEK_TRAINING_ALERT_REVIEW_REQUIRED: "周度训练异常提醒",
  WEEK_HIGH_LOAD_RECOVERY_NOTICE: "周度高负荷恢复提示",
  WEEK_TOO_MANY_KEY_SESSIONS_NEXT_WEEK: "下周关键课偏多提示",
  WEEK_ADD_REST_DAY_RECOMMENDED: "建议增加休息日",
  PLAN_CONSECUTIVE_HIGH_INTENSITY: "连续高强度排课提醒",
  PLAN_VOLUME_SPIKE: "计划跑量增幅提醒",
};

const ACTION_LABELS_ZH: Record<string, string> = {
  no_action: "暂无额外建议",
  show_info: "信息提示",
  keep_plan: "按计划执行",
  monitor: "注意观察",
  adjust_recommended: "建议适度调整",
  downgrade_recommended: "建议降低强度",
  rest_recommended: "建议休息",
  require_user_review: "需要重新确认",
  block_auto_apply: "已阻止自动应用",
};

export function ruleActionLabelZh(action?: string | null): string {
  if (!action) return "暂无额外建议";
  return ACTION_LABELS_ZH[action] || "训练管理提示";
}

export function ruleCodeLabel(ruleCode: string): string {
  const clean = (ruleCode || "").trim().toUpperCase();
  if (RULE_CODE_LABELS[clean]) return RULE_CODE_LABELS[clean];
  if (clean.includes("PAIN") || clean.includes("INJURY")) return "疼痛与伤病提醒";
  if (clean.includes("FATIGUE") || clean.includes("RECOVERY")) return "疲劳与恢复提醒";
  if (clean.includes("SLEEP")) return "睡眠恢复提示";
  if (clean.includes("LOAD") || clean.includes("VOLUME")) return "训练负荷提醒";
  if (clean.includes("INTENSITY") || clean.includes("HARD") || clean.includes("KEY_SESSION")) {
    return "训练强度提醒";
  }
  if (clean.includes("REST")) return "休息安排提醒";
  return "训练规则提醒";
}

export function computeRollingAnchorDate(selectedDate: string, serverToday: string): string {
  if (!serverToday) return selectedDate;
  return selectedDate <= serverToday ? selectedDate : serverToday;
}

export function computeNaturalWeekQueryEnd(
  weekStart: string,
  weekEnd: string,
  serverToday: string,
): string | null {
  if (!serverToday) return weekEnd;
  if (weekStart > serverToday) return null;
  return weekEnd <= serverToday ? weekEnd : serverToday;
}

const UPPER_ENUM_TOKEN_RE = /\b[A-Z]{2,}(?:_[A-Z0-9]+)+\b/g;

function sanitizeCoachText(raw: string): string {
  let cleaned = raw
    .replace(/\bREADINESS_[A-Z0-9_]+\b/gi, "训练准备度")
    .replace(/\bINSUFFICIENT_DATA\b/gi, "数据不足")
    .replace(/\bNO_ACTION\b/gi, "暂无额外建议")
    .replace(/\bKEEP_PLAN\b/gi, "按计划执行")
    .replace(/\bMONITOR\b/gi, "注意观察")
    .replace(/\bADJUST_RECOMMENDED\b/gi, "建议适度调整")
    .replace(/\bDOWNGRADE_RECOMMENDED\b/gi, "建议降低强度")
    .replace(/\bREST_RECOMMENDED\b/gi, "建议休息")
    .replace(/\bREQUIRE_USER_REVIEW\b/gi, "需要重新确认")
    .replace(/\bBLOCK_AUTO_APPLY\b/gi, "已阻止自动应用")
    .replace(/\bPARTIAL\b/g, "部分可用")
    .replace(/\bBLOCKED\b/g, "数据不足")
    .replace(/\bREADY\b/g, "可评估")
    .replace(UPPER_ENUM_TOKEN_RE, (code) => ruleCodeLabel(code))
    .replace(/\s{2,}/g, " ")
    .trim();

  if (cleaned.length > 0 && !/[。！？!?]$/.test(cleaned)) {
    cleaned += "。";
  }
  return cleaned;
}

export function localizeCoachEvaluationSummary(params: {
  ruleEvaluation: RuleLoopEvaluation | null;
  workouts: PlannedWorkout[];
  hasActualWorkout: boolean;
  todayActivities: MobileActivityItem[];
}): string {
  const { ruleEvaluation, workouts, hasActualWorkout, todayActivities } = params;

  const rawMessage = ruleEvaluation?.message?.trim() || "";
  const finalAction = ruleEvaluation?.evaluation?.final_action;
  const isLowValueInfo =
    (finalAction === "show_info" || finalAction === "no_action") &&
    !(ruleEvaluation?.evaluation?.matched_rules?.length);
  if (workouts.length === 0 && todayActivities.length > 0 && (!rawMessage || isLowValueInfo)) {
    const sumKm = todayActivities.reduce(
      (sum, item) => sum + (typeof item.distance_km === "number" && Number.isFinite(item.distance_km) ? item.distance_km : 0),
      0,
    );
    const hasDist = todayActivities.some((item) => typeof item.distance_km === "number" && Number.isFinite(item.distance_km));
    const distPart = hasDist ? `，合计 ${sumKm.toFixed(2)} km` : "";
    return `今日无正式课表，但已记录 ${todayActivities.length} 条实际跑步活动${distPart}。可以问 Gilo 这组活动对本周负荷与恢复的影响。`;
  }

  if (rawMessage && !isLowValueInfo) {
    const hasChinese = /[\u4e00-\u9fff]/.test(rawMessage);
    if (hasChinese) {
      return sanitizeCoachText(rawMessage);
    }
    const actionLabel = ruleActionLabelZh(finalAction);
    const dataNote = ruleEvaluation?.data_limited ? "当前可用数据有限，请结合体感综合判断。" : "该结果仅作训练管理参考。";
    return `今日评估结论：${actionLabel}。${dataNote}`;
  }

  const limitSuffix = ruleEvaluation?.data_limited ? "当前可用数据有限，请结合体感综合判断。" : "";
  if (workouts.length > 0 && hasActualWorkout) {
    return `今日训练已记录。可以进入 Gilo 对话复盘执行偏差，并结合近期负荷讨论恢复策略。${limitSuffix}`;
  }
  if (workouts.length > 0) {
    const firstTitle = workouts[0].planned_content || "今日课表";
    return `今日正式课表为「${firstTitle}」。如需结合近期疲劳微调配速或课表，可携带今日事实去问 Gilo。${limitSuffix}`;
  }
  if (todayActivities.length > 0) {
    const sumKm = todayActivities.reduce(
      (sum, item) => sum + (typeof item.distance_km === "number" && Number.isFinite(item.distance_km) ? item.distance_km : 0),
      0,
    );
    const hasDist = todayActivities.some((item) => typeof item.distance_km === "number" && Number.isFinite(item.distance_km));
    const distPart = hasDist ? `，合计 ${sumKm.toFixed(2)} km` : "";
    return `今日无正式课表，但已记录 ${todayActivities.length} 条实际跑步活动${distPart}。可以问 Gilo 这组活动对本周负荷与恢复的影响。${limitSuffix}`;
  }
  return `当前日期暂无正式课表与已记录活动。你可以向 Gilo 询问近期跑量趋势、恢复安排或下一堂课的准备建议。${limitSuffix}`;
}

export function buildLoadKpiCard(
  readiness: TrainingReadinessToday | null,
  snapshot: RunnerStateSnapshot | null,
  isToday: boolean,
): LoadKpiDisplay {
  const assessment = readiness?.assessment;
  const isLowQuality =
    assessment?.data_quality === "low" || assessment?.status === "insufficient_data";

  const rawLoadChange = isToday ? assessment?.metrics_json?.load_change_percentage : null;
  if (rawLoadChange != null && Number.isFinite(Number(rawLoadChange))) {
    const val = Number(rawLoadChange);
    return {
      label: "近 7 天负荷变化",
      badge: isLowQuality ? "低质量" : undefined,
      value: val,
      decimals: 1,
      unit: "%",
      showSign: true,
      subtext: isLowQuality
        ? "数据质量偏低 · 仅供参考"
        : val >= 20
          ? "负荷上升较快，建议留意恢复"
          : val <= -20
            ? "负荷较基线回落"
            : "相比过去 28 天周均负荷",
      tone: isLowQuality ? "warn" : Math.abs(val) >= 20 ? "warn" : "ok",
    };
  }

  const rawDistChange = isToday ? assessment?.metrics_json?.distance_change_percentage : null;
  if (rawDistChange != null && Number.isFinite(Number(rawDistChange))) {
    const val = Number(rawDistChange);
    return {
      label: "近 7 天跑量变化",
      badge: isLowQuality ? "低质量" : undefined,
      value: val,
      decimals: 1,
      unit: "%",
      showSign: true,
      subtext: isLowQuality ? "数据质量偏低 · 仅供参考" : "相比过去 28 天周均跑量",
      tone: isLowQuality ? "warn" : "default",
    };
  }

  const trendState = snapshot?.volume_trend?.state;
  if (trendState && trendState !== "UNKNOWN") {
    const display = volumeTrendDisplay[trendState];
    return {
      label: "近 7 天跑量趋势",
      value: display.label,
      decimals: 0,
      unit: "",
      showSign: false,
      subtext: display.note,
      tone:
        display.tone === "positive"
          ? "ok"
          : display.tone === "attention" || display.tone === "notice"
            ? "warn"
            : "default",
    };
  }

  return {
    label: "近 7 天负荷变化",
    badge: isToday ? undefined : "仅今日",
    value: null,
    decimals: 1,
    unit: "%",
    showSign: true,
    subtext: isToday ? "基线数据不足，暂无法比较" : "切换回今日查看负荷变化",
    tone: "muted",
  };
}
