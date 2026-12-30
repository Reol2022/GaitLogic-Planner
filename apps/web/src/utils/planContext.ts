import type { PlanContext } from "@/types/planContext";

const DISTANCE_LABELS: Record<string, string> = {
  "1500m": "1500 米",
  "3000m": "3000 米",
  "5000m": "5 公里",
  "10000m": "10 公里",
  half_marathon: "半马",
  marathon: "全马",
};

const SYNC_STATUS_LABELS: Record<string, string> = {
  queued: "排队中",
  running: "同步中",
  in_progress: "同步中",
  succeeded: "已同步",
  partially_succeeded: "部分同步",
  failed: "同步失败",
  cancelled: "已取消",
};

const RECOVERY_FIELD_LABELS: Record<string, string> = {
  body_battery_end: "夜间身体电量",
  body_battery_start: "晨间身体电量",
  body_battery_high: "最高身体电量",
  body_battery_low: "最低身体电量",
  pulse_ox: "血氧饱和度",
  spo2: "血氧饱和度",
  sleep_score: "睡眠评分",
  sleep_duration_minutes: "睡眠时长",
  sleep_hours: "睡眠时长",
  sleep_quality: "睡眠质量",
  hrv_value: "心率变异性",
  hrv_ms: "心率变异性",
  resting_heart_rate_bpm: "静息心率",
  resting_hr: "静息心率",
  average_stress: "平均压力",
  stress_level: "平均压力",
  max_stress: "最高压力",
  respiration: "呼吸频率",
  respiration_rate: "呼吸频率",
  subjective_fatigue: "主观疲劳度",
  muscle_soreness: "肌肉酸痛",
  leg_feeling: "腿部状态",
  pain_score: "疼痛评分",
  pain_level: "疼痛评分",
  readiness_score: "训练准备度",
};

export function acceptedMileage(context: PlanContext) {
  return Object.fromEntries(
    Object.entries(context.suggestions).filter(
      ([key, value]) =>
        ["current_weekly_mileage_km", "recent_4w_avg_mileage_km"].includes(key) &&
        typeof value === "number" &&
        Number.isFinite(value) &&
        value >= 0 &&
        value <= 300,
    ),
  );
}

export function mileageSource(value: number, accepted: number | undefined) {
  return accepted === undefined
    ? "用户填写"
    : value === accepted
      ? "已接受自动统计（已记录数据）"
      : "用户手动修改，覆盖已接受的表单值；原始训练事实不变";
}

export function formatDistanceLabel(distance?: string | null): string {
  if (!distance) return "未知距离";
  return DISTANCE_LABELS[distance] || distance;
}

export function formatSyncStatus(status?: string | null): string {
  if (!status) return "暂无记录";
  return SYNC_STATUS_LABELS[status] || "状态未知";
}

export function formatRecoveryField(field: string): string {
  return RECOVERY_FIELD_LABELS[field] || "其他恢复指标";
}

export function formatContextTimestamp(value?: string | null): string {
  if (!value) return "暂无";
  const trimmed = value.trim().replace("T", " ");
  return trimmed.length >= 16 ? trimmed.slice(0, 16) : trimmed;
}
