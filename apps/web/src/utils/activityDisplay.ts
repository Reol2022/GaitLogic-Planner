import type { MobileActivityItem } from "@/api/mobileTraining";

const TRAINING_TYPE_LABELS: Record<string, string> = {
  easy: "轻松跑",
  easy_with_speed: "轻松跑+加速",
  long_run: "长距离",
  long: "长距离",
  tempo: "节奏跑",
  threshold: "阈值跑",
  interval: "间歇跑",
  interval_speed: "间歇跑",
  recovery: "恢复跑",
  race: "比赛",
  running: "跑步",
  mixed: "混合训练",
};

const SOURCE_LABELS: Record<string, string> = {
  garmin: "Garmin",
  manual: "手动记录",
  excel: "Excel 导入",
};

const ASSOC_LABELS: Record<string, string> = {
  linked_to_plan: "已关联课表",
  unplanned_log: "计划外训练",
  unlinked_activity: "未关联课表",
  needs_review: "待核对归属",
};

export function displayActivityTitle(item: MobileActivityItem): string {
  if (item.title?.trim()) return item.title.trim();
  return (item.training_type && TRAINING_TYPE_LABELS[item.training_type.toLowerCase()]) || "跑步记录";
}

export function formatActivityStartTime(raw?: string | null): string {
  const m = raw ? /T(\d{2}:\d{2})/.exec(raw) : null;
  return m ? m[1] : "";
}

export function activitySourceLabel(src: string): string {
  return SOURCE_LABELS[src.toLowerCase()] || "已记录";
}

export function activityAssocLabel(status: string): string {
  return ASSOC_LABELS[status] || "已记录";
}

export function formatActivityDuration(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return "—";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.round(sec % 60);
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${m}:${String(s).padStart(2, "0")}`;
}

export function formatActivityPace(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return "—";
  const rounded = Math.round(sec);
  return `${Math.floor(rounded / 60)}:${String(rounded % 60).padStart(2, "0")}/km`;
}

export function formatActivityShortDate(isoDate: string): string {
  const match = /^\d{4}-(\d{2})-(\d{2})$/.exec(isoDate.trim());
  if (!match) return isoDate;
  return `${Number(match[1])}/${Number(match[2])}`;
}
