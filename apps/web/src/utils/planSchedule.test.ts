import { describe, expect, it } from "vitest";
import {
  extractStructuredWorkoutDetails,
  formatDurationSecondsZh,
  formatKmNumber,
  formatMetersAsKm,
  formatPaceRangeSeconds,
  formatPlanKm,
  groupPlanByNaturalWeeks,
  type PlanScheduleWorkoutInput,
} from "@gaitlogic/shared";

describe("planSchedule shared utilities", () => {
  it("formats meters to km with short-distance auxiliary meter annotations and no float drift", () => {
    expect(formatMetersAsKm(400)).toBe("0.4 km（400 m）");
    expect(formatMetersAsKm(200)).toBe("0.2 km（200 m）");
    expect(formatMetersAsKm(800)).toBe("0.8 km（800 m）");
    expect(formatMetersAsKm(800, { shortAuxiliary: false })).toBe("0.8 km");
    expect(formatMetersAsKm(1000)).toBe("1 km");
    expect(formatMetersAsKm(1500)).toBe("1.5 km");
    expect(formatMetersAsKm(10000)).toBe("10 km");
    expect(formatKmNumber(0.1 + 0.2)).toBe("0.3");
    // Already-km values are never double-converted
    expect(formatPlanKm(12.5)).toBe("12.5 km");
    expect(formatPlanKm("10.00")).toBe("10 km");
    expect(formatPlanKm(8.4, { estimated: true })).toBe("8.4 km（估算）");
    expect(formatPlanKm(null)).toBe("距离未估算");
    expect(formatDurationSecondsZh(90)).toBe("1 分 30 秒");
    expect(formatDurationSecondsZh(120)).toBe("2 分钟");
    expect(formatDurationSecondsZh(4500)).toBe("1 小时 15 分钟");
    expect(formatPaceRangeSeconds(265, 275)).toBe("4:25–4:35/km");
  });

  it("groups 2026-12-30 to 2027-02-28 into 61 days and 9 Mon-Sun natural weeks with partial Week 1", () => {
    const start = new Date(Date.UTC(2026, 11, 30));
    const end = new Date(Date.UTC(2027, 1, 28));
    const workouts: PlanScheduleWorkoutInput[] = [];
    let order = 1;
    for (let ms = start.getTime(); ms <= end.getTime(); ms += 86_400_000) {
      const iso = new Date(ms).toISOString().slice(0, 10);
      const dow = new Date(ms).getUTCDay();
      workouts.push({
        workout_date: iso,
        main_type_raw: dow === 1 ? "Rest" : dow === 2 ? "I" : "E",
        main_type_normalized: dow === 1 ? "rest" : dow === 2 ? "interval_speed" : "easy",
        planned_distance_km: dow === 1 ? 0 : 8,
        planned_content: dow === 1 ? "休息日" : "轻松跑",
        phase_name: iso < "2027-01-25" ? "基础期" : "强化期",
        sort_order: order++,
      });
    }

    const result = groupPlanByNaturalWeeks(workouts, "2026-12-30", "2027-02-28");
    expect(result.summary.totalDays).toBe(61);
    expect(result.summary.totalNaturalWeeks).toBe(9);
    expect(result.weeks).toHaveLength(9);

    const w1 = result.weeks[0];
    expect(w1.weekLabel).toBe("第 1 周");
    expect(w1.calendarStart).toBe("2026-12-28");
    expect(w1.calendarEnd).toBe("2027-01-03");
    expect(w1.planCoverageStart).toBe("2026-12-30");
    expect(w1.planCoverageEnd).toBe("2027-01-03");
    expect(w1.coveredDaysCount).toBe(5);
    expect(w1.isPartialWeek).toBe(true);
    expect(w1.partialReason).toBe("start");
    expect(w1.isCrossYear).toBe(true);
    expect(w1.isCrossMonth).toBe(true);
    // Mon/Tue are out of range and MUST NOT be counted as rest days
    expect(w1.days[0].dayKind).toBe("out_of_range");
    expect(w1.days[1].dayKind).toBe("out_of_range");
    expect(w1.days[2].date).toBe("2026-12-30");
    expect(w1.restDayCount).toBe(0);
    expect(w1.trainingDayCount).toBe(5);
    expect(w1.plannedDistanceKm).toBe(40);

    const w9 = result.weeks[8];
    expect(w9.calendarStart).toBe("2027-02-22");
    expect(w9.calendarEnd).toBe("2027-02-28");
    expect(w9.coveredDaysCount).toBe(7);
    expect(w9.isPartialWeek).toBe(false);
    expect(w9.restDayCount).toBe(1);

    // Original workout objects remain unmutated
    expect(workouts[0].workout_date).toBe("2026-12-30");
    expect(workouts[0].planned_content).toBe("轻松跑");
  });

  it("handles Monday start, partial end week, fixed rest days, and same-day double runs without merging", () => {
    const workouts: PlanScheduleWorkoutInput[] = [
      { workout_date: "2027-01-04", main_type_raw: "Rest", main_type_normalized: "rest", planned_distance_km: 0, planned_content: "固定休息", sort_order: 1 },
      { workout_date: "2027-01-05", main_type_raw: "E", main_type_normalized: "easy", planned_distance_km: 4, planned_content: "晨跑", sort_order: 2 },
      { workout_date: "2027-01-05", main_type_raw: "T1", main_type_normalized: "tempo", planned_distance_km: 8.5, planned_content: "晚间阈值", sort_order: 3 },
    ];
    const res = groupPlanByNaturalWeeks(workouts, "2027-01-04", "2027-01-06");
    expect(res.weeks).toHaveLength(1);
    const w = res.weeks[0];
    expect(w.partialReason).toBe("end");
    expect(w.coveredDaysCount).toBe(3);
    expect(w.trainingDayCount).toBe(1);
    expect(w.trainingSessionCount).toBe(2);
    expect(w.keyWorkoutCount).toBe(1);
    expect(w.restDayCount).toBe(2); // Mon fixed rest + Wed in-range unscheduled
    expect(w.days[1].dayKind).toBe("double");
    expect(w.days[1].workouts).toHaveLength(2);
    expect(w.days[1].totalDistanceKm).toBe(12.5);
    expect(w.days[3].dayKind).toBe("out_of_range");
    expect(w.days[6].dayKind).toBe("out_of_range");
  });

  it("extracts warmup, intervals (merging canonical N-1 repeat + trailing work), recovery, cooldown, and pace", () => {
    const details = extractStructuredWorkoutDetails({
      workout_date: "2027-01-05",
      planned_content: "raw backend text 2000 米",
      focus_note: "目的：提升摄氧量；注意：匀速；降级：减至3组",
      main_type_raw: "I",
      structured_workout: {
        name: "间歇训练",
        description: "组间慢跑放松",
        steps: [
          { kind: "WARMUP", end: { kind: "DISTANCE", meters: 2000 }, target: { kind: "OPEN" }, intensity_zone: "E" },
          {
            kind: "REPEAT",
            iterations: 4,
            steps: [
              { kind: "RUN", end: { kind: "DISTANCE", meters: 800 }, target: { kind: "PACE_RANGE", fastest_seconds_per_km: 245, slowest_seconds_per_km: 255 }, intensity_zone: "I" },
              { kind: "RECOVERY", end: { kind: "DISTANCE", meters: 400 }, target: { kind: "OPEN" }, intensity_zone: "REC" },
            ],
          },
          { kind: "RUN", end: { kind: "DISTANCE", meters: 800 }, target: { kind: "PACE_RANGE", fastest_seconds_per_km: 245, slowest_seconds_per_km: 255 }, intensity_zone: "I" },
          { kind: "COOLDOWN", end: { kind: "DISTANCE", meters: 1200 }, target: { kind: "OPEN" }, intensity_zone: "E" },
        ],
      },
    });
    expect(details.hasStructured).toBe(true);
    expect(details.warmup[0]).toContain("2 km");
    expect(details.intervals[0].reps).toBe(5);
    expect(details.intervals[0].workText).toBe("0.8 km（800 m）");
    expect(details.intervals[0].recoveryText).toBe("0.4 km（400 m）慢跑恢复");
    expect(details.recovery[0]).toContain("共 4 次");
    expect(details.cooldown[0]).toContain("1.2 km");
    expect(details.paceAndIntensity.some((p) => p.includes("4:05–4:15/km"))).toBe(true);
    expect(details.summaryLine).not.toContain("2000 米");
    expect(details.purposeAndTips).toContain("降级：减至3组");
  });

  it("keeps legacy text-only content verbatim and handles timed recovery without inventing distance", () => {
    const legacy = extractStructuredWorkoutDetails({
      workout_date: "2026-09-02",
      planned_content: "间歇跑：5x1000m，组间慢跑400m恢复",
      target_pace_text: "3:50–4:00/km",
      focus_note: "控制节奏",
    });
    expect(legacy.hasStructured).toBe(false);
    expect(legacy.summaryLine).toBe("间歇跑：5x1000m，组间慢跑400m恢复");

    const timed = extractStructuredWorkoutDetails({
      workout_date: "2027-01-06",
      planned_content: "定时恢复跑",
      planned_distance_km: null,
      structured_workout: {
        name: "定时间歇",
        steps: [
          {
            kind: "REPEAT",
            iterations: 4,
            steps: [
              { kind: "RUN", end: { kind: "TIME", seconds: 180 }, target: { kind: "OPEN" }, intensity_zone: "T1" },
              { kind: "REST", end: { kind: "TIME", seconds: 90 }, target: { kind: "OPEN" } },
            ],
          },
        ],
      },
    });
    expect(timed.intervals[0].workText).toBe("3 分钟");
    expect(timed.intervals[0].recoveryText).toBe("1 分 30 秒休息");
    expect(timed.summaryLine).not.toContain("km");
  });
});
