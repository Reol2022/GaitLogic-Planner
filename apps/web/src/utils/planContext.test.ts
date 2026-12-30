import { describe, it, expect } from "vitest";
import {
  acceptedMileage,
  formatContextTimestamp,
  formatDistanceLabel,
  formatRecoveryField,
  formatSyncStatus,
  mileageSource,
} from "./planContext";
import type { PlanContext } from "@/types/planContext";

describe("Plan Context acceptance", () => {
  it("only accepts valid known mileage fields and never copies constraints", () => {
    const context = {
      suggestions: {
        current_weekly_mileage_km: 42,
        recent_4w_avg_mileage_km: NaN,
        can_double_run: 1,
        available_training_days_per_week: 7,
      },
    } as unknown as PlanContext;
    expect(acceptedMileage(context)).toEqual({ current_weekly_mileage_km: 42 });
    expect(context.suggestions.recent_4w_avg_mileage_km).toBeNaN();
  });

  it("does not silently replace a user edit and describes provenance", () => {
    expect(mileageSource(45, undefined)).toBe("用户填写");
    expect(mileageSource(40, 40)).toContain("已接受自动统计");
    expect(mileageSource(45, 40)).toContain("用户手动修改");
  });

  it("localizes distances, sync statuses, recovery fields, and timestamps", () => {
    expect(formatDistanceLabel("half_marathon")).toBe("半马");
    expect(formatDistanceLabel("5000m")).toBe("5 公里");
    expect(formatSyncStatus("queued")).toBe("排队中");
    expect(formatSyncStatus("succeeded")).toBe("已同步");
    expect(formatSyncStatus("unknown_status")).toBe("状态未知");
    expect(formatRecoveryField("body_battery_end")).toBe("夜间身体电量");
    expect(formatRecoveryField("pulse_ox")).toBe("血氧饱和度");
    expect(formatRecoveryField("sleep_score")).toBe("睡眠评分");
    expect(formatRecoveryField("some_new_metric")).toBe("其他恢复指标");
    expect(formatContextTimestamp("2026-12-30T15:29:29")).toBe("2026-12-30 15:29");
    expect(formatContextTimestamp(null)).toBe("暂无");
  });
});
