/**
 * GaitLogic Design System — Training Type Presentation Metadata
 * Maps existing workout type identifiers to consistent Chinese labels,
 * short badges, and semantic CSS variables without changing any backend enum.
 */
export interface TrainingTypeMeta {
  key: string;
  label: string;
  shortLabel: string;
  color: string;
  bg: string;
  border: string;
}

const DEFAULT_META: TrainingTypeMeta = {
  key: "other",
  label: "训练",
  shortLabel: "训",
  color: "var(--gl-text-secondary)",
  bg: "var(--gl-bg-muted)",
  border: "var(--gl-border)",
};

const TYPE_MAP: Record<string, TrainingTypeMeta> = {
  easy: {
    key: "easy",
    label: "轻松跑",
    shortLabel: "轻松",
    color: "var(--gl-zone-easy)",
    bg: "var(--gl-zone-easy-bg)",
    border: "var(--gl-zone-easy-border)",
  },
  easy_run: {
    key: "easy",
    label: "轻松跑",
    shortLabel: "轻松",
    color: "var(--gl-zone-easy)",
    bg: "var(--gl-zone-easy-bg)",
    border: "var(--gl-zone-easy-border)",
  },
  easy_with_speed: {
    key: "easy",
    label: "轻松跑+加速",
    shortLabel: "轻+速",
    color: "var(--gl-zone-easy)",
    bg: "var(--gl-zone-easy-bg)",
    border: "var(--gl-zone-easy-border)",
  },
  aerobic: {
    key: "easy",
    label: "有氧跑",
    shortLabel: "有氧",
    color: "var(--gl-zone-easy)",
    bg: "var(--gl-zone-easy-bg)",
    border: "var(--gl-zone-easy-border)",
  },
  recovery: {
    key: "recovery",
    label: "恢复跑",
    shortLabel: "恢复",
    color: "var(--gl-zone-recovery)",
    bg: "var(--gl-zone-recovery-bg)",
    border: "var(--gl-zone-recovery-border)",
  },
  recovery_run: {
    key: "recovery",
    label: "恢复跑",
    shortLabel: "恢复",
    color: "var(--gl-zone-recovery)",
    bg: "var(--gl-zone-recovery-bg)",
    border: "var(--gl-zone-recovery-border)",
  },
  threshold: {
    key: "threshold",
    label: "阈值训练",
    shortLabel: "阈值",
    color: "var(--gl-zone-threshold)",
    bg: "var(--gl-zone-threshold-bg)",
    border: "var(--gl-zone-threshold-border)",
  },
  tempo: {
    key: "threshold",
    label: "节奏跑",
    shortLabel: "节奏",
    color: "var(--gl-zone-threshold)",
    bg: "var(--gl-zone-threshold-bg)",
    border: "var(--gl-zone-threshold-border)",
  },
  marathon_pace: {
    key: "threshold",
    label: "马拉松配速",
    shortLabel: "马配",
    color: "var(--gl-zone-threshold)",
    bg: "var(--gl-zone-threshold-bg)",
    border: "var(--gl-zone-threshold-border)",
  },
  interval: {
    key: "interval",
    label: "间歇训练",
    shortLabel: "间歇",
    color: "var(--gl-zone-interval)",
    bg: "var(--gl-zone-interval-bg)",
    border: "var(--gl-zone-interval-border)",
  },
  interval_speed: {
    key: "interval",
    label: "间歇 / 速度",
    shortLabel: "间歇",
    color: "var(--gl-zone-interval)",
    bg: "var(--gl-zone-interval-bg)",
    border: "var(--gl-zone-interval-border)",
  },
  speed: {
    key: "interval",
    label: "速度训练",
    shortLabel: "速度",
    color: "var(--gl-zone-interval)",
    bg: "var(--gl-zone-interval-bg)",
    border: "var(--gl-zone-interval-border)",
  },
  long: {
    key: "long",
    label: "长距离",
    shortLabel: "长距",
    color: "var(--gl-zone-long)",
    bg: "var(--gl-zone-long-bg)",
    border: "var(--gl-zone-long-border)",
  },
  long_run: {
    key: "long",
    label: "长距离",
    shortLabel: "长距",
    color: "var(--gl-zone-long)",
    bg: "var(--gl-zone-long-bg)",
    border: "var(--gl-zone-long-border)",
  },
  race: {
    key: "race",
    label: "比赛 / 测试",
    shortLabel: "比赛",
    color: "var(--gl-zone-race)",
    bg: "var(--gl-zone-race-bg)",
    border: "var(--gl-zone-race-border)",
  },
  race_test: {
    key: "race",
    label: "比赛 / 测试",
    shortLabel: "比赛",
    color: "var(--gl-zone-race)",
    bg: "var(--gl-zone-race-bg)",
    border: "var(--gl-zone-race-border)",
  },
  strength: {
    key: "strength",
    label: "力量 / 交叉",
    shortLabel: "力量",
    color: "var(--gl-zone-strength)",
    bg: "var(--gl-zone-strength-bg)",
    border: "var(--gl-zone-strength-border)",
  },
  cross: {
    key: "strength",
    label: "交叉训练",
    shortLabel: "交叉",
    color: "var(--gl-zone-strength)",
    bg: "var(--gl-zone-strength-bg)",
    border: "var(--gl-zone-strength-border)",
  },
  mixed: {
    key: "mixed",
    label: "混合训练",
    shortLabel: "混合",
    color: "#0d9488",
    bg: "var(--gl-primary-soft)",
    border: "var(--gl-primary-border)",
  },
  rest: {
    key: "rest",
    label: "休息日",
    shortLabel: "休息",
    color: "var(--gl-zone-rest)",
    bg: "var(--gl-zone-rest-bg)",
    border: "var(--gl-zone-rest-border)",
  },
};

export function getTrainingTypeMeta(raw?: string | null): TrainingTypeMeta {
  if (!raw) return DEFAULT_META;
  const normalized = raw.trim().toLowerCase();
  if (TYPE_MAP[normalized]) return TYPE_MAP[normalized];
  if (normalized.includes("threshold") || normalized.includes("tempo") || raw.includes("阈值") || raw.includes("节奏")) {
    return TYPE_MAP.threshold;
  }
  if (normalized.includes("interval") || normalized.includes("speed") || raw.includes("间歇") || raw.includes("速度")) {
    return TYPE_MAP.interval;
  }
  if (normalized.includes("long") || raw.includes("长距")) return TYPE_MAP.long_run;
  if (normalized.includes("recovery") || raw.includes("恢复")) return TYPE_MAP.recovery;
  if (normalized.includes("easy") || normalized.includes("aerobic") || raw.includes("轻松") || raw.includes("有氧")) {
    return TYPE_MAP.easy;
  }
  if (normalized.includes("race") || raw.includes("比赛") || raw.includes("测试")) return TYPE_MAP.race;
  if (normalized.includes("strength") || normalized.includes("cross") || raw.includes("力量") || raw.includes("交叉")) {
    return TYPE_MAP.strength;
  }
  if (normalized.includes("rest") || raw.includes("休")) return TYPE_MAP.rest;
  return { ...DEFAULT_META, label: /[\u4e00-\u9fff]/.test(raw) ? raw : DEFAULT_META.label };
}

/** Hex colors for Canvas/ECharts series matching tokens.css */
export const TRAINING_TYPE_HEX: Record<string, string> = {
  easy: "#059669",
  easy_run: "#059669",
  easy_with_speed: "#10b981",
  recovery: "#0284c7",
  threshold: "#d97706",
  tempo: "#f59e0b",
  interval: "#e11d48",
  interval_speed: "#e11d48",
  long: "#1976d2",
  long_run: "#1976d2",
  race: "#4f46e5",
  race_test: "#4f46e5",
  strength: "#475569",
  mixed: "#0d9488",
  rest: "#94a3b8",
};
