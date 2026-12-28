/**
 * GaitLogic Design System — Unified ECharts Theme & Telemetry Helpers
 * Ensures consistent typography, hairline grids, crisp tooltips,
 * tabular numbers, inverted pace axes, and null-safe series (never fabricating 0).
 */
export const CHART_COLORS = {
  brand: "#1976d2",
  brandSoft: "rgba(25, 118, 210, 0.14)",
  actual: "#0d9488",
  actualSoft: "rgba(13, 148, 136, 0.14)",
  planned: "#93c5fd",
  plannedStroke: "#1976d2",
  threshold: "#d97706",
  interval: "#e11d48",
  heartRate: "#dc2626",
  pace: "#1976d2",
  recovery: "#0284c7",
  success: "#059669",
  warning: "#d97706",
  danger: "#dc2626",
  muted: "#94a3b8",
  text: "#172033",
  textSecondary: "#475569",
  textMuted: "#64748b",
  axisLine: "#e0e6ec",
  splitLine: "#edf2f7",
  surface: "#ffffff",
};

export const CHART_PALETTE = [
  "#1976d2",
  "#0d9488",
  "#059669",
  "#d97706",
  "#e11d48",
  "#0284c7",
  "#4f46e5",
  "#64748b",
];

export const CHART_FONT_FAMILY =
  '"Inter", "PingFang SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif';

export function baseTooltip(extra: Record<string, unknown> = {}) {
  return {
    trigger: "axis",
    backgroundColor: "rgba(255, 255, 255, 0.98)",
    borderColor: "#e0e6ec",
    borderWidth: 1,
    padding: [10, 12],
    textStyle: {
      color: "#172033",
      fontSize: 12,
      fontFamily: CHART_FONT_FAMILY,
    },
    extraCssText:
      "border-radius: 10px; box-shadow: 0 10px 28px rgba(15, 23, 42, 0.12); font-variant-numeric: tabular-nums;",
    axisPointer: {
      type: "line",
      lineStyle: { color: "#cbd5e1", width: 1, type: "dashed" },
    },
    ...extra,
  };
}

export function baseCategoryAxis(data: string[], extra: Record<string, unknown> = {}) {
  return {
    type: "category",
    data,
    axisLine: { lineStyle: { color: CHART_COLORS.axisLine } },
    axisTick: { show: false },
    axisLabel: {
      color: CHART_COLORS.textMuted,
      fontSize: 11,
      fontFamily: CHART_FONT_FAMILY,
      margin: 10,
    },
    ...extra,
  };
}

export function baseValueAxis(name?: string, extra: Record<string, unknown> = {}) {
  return {
    type: "value",
    name,
    nameTextStyle: {
      color: CHART_COLORS.textMuted,
      fontSize: 11,
      fontFamily: CHART_FONT_FAMILY,
      padding: [0, 0, 4, 0],
    },
    axisLine: { show: false },
    axisTick: { show: false },
    splitLine: { lineStyle: { color: CHART_COLORS.splitLine, type: "dashed" } },
    axisLabel: {
      color: CHART_COLORS.textMuted,
      fontSize: 11,
      fontFamily: CHART_FONT_FAMILY,
    },
    ...extra,
  };
}

export function formatPaceSeconds(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return "—";
  const rounded = Math.round(sec);
  return `${Math.floor(rounded / 60)}:${String(rounded % 60).padStart(2, "0")} /km`;
}

/** Pace Y-axis: lower seconds/km = faster speed, so inverse: true puts faster paces higher. */
export function basePaceAxis(extra: Record<string, unknown> = {}): Record<string, unknown> & { inverse: boolean } {
  return {
    ...baseValueAxis("配速 (/km)", {
      scale: true,
      axisLabel: {
        color: CHART_COLORS.textMuted,
        fontSize: 11,
        fontFamily: CHART_FONT_FAMILY,
        formatter: (value: number) => formatPaceSeconds(value).replace(" /km", ""),
      },
      ...extra,
    }),
    inverse: true,
  };
}

export function baseLegend(extra: Record<string, unknown> = {}) {
  return {
    top: 0,
    right: 0,
    icon: "roundRect",
    itemWidth: 10,
    itemHeight: 10,
    itemGap: 14,
    textStyle: {
      color: CHART_COLORS.textSecondary,
      fontSize: 12,
      fontFamily: CHART_FONT_FAMILY,
    },
    ...extra,
  };
}

/** Preserves null/undefined as ECharts gap ('-') instead of fabricating zero. */
export function nullableMetric(value?: number | string | null): number | "-" {
  if (value === null || value === undefined || value === "") return "-";
  const num = Number(value);
  return Number.isFinite(num) ? num : "-";
}
