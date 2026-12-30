import request from "./request";
import type { ExternalActivityRead } from "@/types/models";

export interface MobileTrainingItem {
  record_ref: string | null;
  date: string;
  distance_km: number | null;
  duration_seconds: number | null;
  moving_time_seconds?: number | null;
  elapsed_time_seconds?: number | null;
  average_pace_seconds_per_km: number | null;
  average_heart_rate: number | null;
  rpe: number | null;
  actual_training_type: string | null;
  planned_training_type: string | null;
  source: string;
}

export interface MobileTrainingResponse {
  as_of: string;
  range_start: string | null;
  range_end: string | null;
  items: MobileTrainingItem[];
  summary: {
    total_distance_km: number | null;
    total_sessions: number;
    completed_key_sessions?: number;
    rest_days?: number;
    unresolved_activity_count?: number;
  };
  details_complete: boolean | null;
  next_cursor: string | null;
}

export interface MobileSeriesDay {
  date: string;
  distance_km: number | null;
  session_count: number;
  missing_distance_count: number;
  status: "RECORDED_TRAINING" | "NO_RECORDED_TRAINING";
}

export interface MobileSeriesResponse {
  as_of: string;
  range_start: string;
  range_end: string;
  items: MobileSeriesDay[];
  gaps: string[];
  unresolved_activity_count: number;
  limitations?: string[];
}

export interface MobileActivityItem {
  id: string;
  record_ref: string;
  activity_ref: string | null;
  workout_log_id: number | null;
  planned_workout_id: number | null;
  date: string;
  start_time_local: string | null;
  timezone: string | null;
  title: string | null;
  training_type: string | null;
  planned_training_type: string | null;
  distance_km: number | null;
  duration_seconds: number | null;
  moving_time_seconds?: number | null;
  elapsed_time_seconds?: number | null;
  average_pace_seconds_per_km: number | null;
  average_heart_rate: number | null;
  rpe: number | null;
  source: string;
  association_status: "linked_to_plan" | "unplanned_log" | "unlinked_activity" | "needs_review";
  is_unplanned: boolean;
  linked_activity_count: number;
}

export interface MobileActivitiesResponse {
  as_of: string;
  range_start: string;
  range_end: string;
  items: MobileActivityItem[];
  summary: {
    total_activities: number;
    completed_workout_logs: number;
    total_distance_km: number | null;
    unresolved_activity_count: number;
    training_days?: number;
    planned_completed_sessions?: number;
    unplanned_sessions?: number;
  };
}

export interface MobileTrainingDetailResponse {
  record: MobileTrainingItem | null;
  activities: Array<{
    activity_ref: string;
    date: string;
    source: string;
    start_time_local: string;
    distance_km: number | null;
    duration_seconds: number | null;
    timer_time_seconds?: number | null;
    moving_time_seconds?: number | null;
    elapsed_time_seconds?: number | null;
    average_pace_seconds_per_km: number | null;
    average_heart_rate_bpm: number | null;
  }>;
  selected_activity: {
    activity_ref: string;
    date: string;
    source: string;
    start_time_local: string;
    distance_km: number | null;
    duration_seconds: number | null;
    timer_time_seconds?: number | null;
    moving_time_seconds?: number | null;
    elapsed_time_seconds?: number | null;
    average_pace_seconds_per_km: number | null;
    average_heart_rate_bpm: number | null;
    max_heart_rate_bpm: number | null;
    average_cadence_spm: number | null;
    elevation_gain_m: number | null;
    average_running_power_w: number | null;
    pause_total_seconds: number | null;
    rpe: number | null;
    fetched_at: string | null;
  } | null;
  selection_required: boolean;
  normalized_segments: Array<{
    index: number;
    role: string;
    distance_m: number | null;
    duration_seconds: number | null;
    average_pace_seconds_per_km: number | null;
    average_heart_rate_bpm: number | null;
    average_cadence_spm: number | null;
  }>;
  segment_validation: {
    detail_status?: string;
    structure_complete?: boolean;
  };
  limitations: string[];
}

export interface DailyLoadPoint {
  load_date: string;
  srpe_load_au: number | null;
}

export interface NativeLoadPoint {
  date: string;
  device_load: number | null;
  optimal_lower?: number | null;
  optimal_upper?: number | null;
}

export function getMobileTraining(params: {
  days?: number;
  start_date?: string;
  end_date?: string;
  limit?: number;
  cursor?: string;
}): Promise<MobileTrainingResponse> {
  return request.get<MobileTrainingResponse>("/mobile/training", { params, skipErrorMessage: true });
}

export function getMobileSeries(params: {
  start_date: string;
  end_date: string;
}): Promise<MobileSeriesResponse> {
  return request.get<MobileSeriesResponse>("/mobile/series", { params, skipErrorMessage: true });
}

function isHttpNotFound(err: unknown): boolean {
  if (!err || typeof err !== "object") return false;
  const candidate = err as { status?: unknown; response?: { status?: unknown } };
  return candidate.response?.status === 404 || candidate.status === 404;
}

function parseWorkoutLogId(recordRef: string | null): number | null {
  if (!recordRef) return null;
  const m = /^workout_log:([1-9][0-9]{0,17})$/.exec(recordRef);
  return m ? Number(m[1]) : null;
}

function toDistanceKm(distanceM?: number | string | null): number | null {
  if (distanceM == null || distanceM === "") return null;
  const num = Number(distanceM);
  if (!Number.isFinite(num) || num < 0) return null;
  return Math.round((num / 1000) * 100) / 100;
}

function shiftIsoDate(isoDate: string, deltaDays: number): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + deltaDays));
  return dt.toISOString().slice(0, 10);
}

async function fetchTrainingLogsPaged(params: {
  days?: number;
  start_date?: string;
  end_date?: string;
  limit?: number;
}): Promise<{
  firstPage: MobileTrainingResponse;
  items: MobileTrainingItem[];
  rangeStart: string;
  rangeEnd: string;
}> {
  const requestedLimit = Math.max(1, params.limit ?? 20);
  const pageLimit = Math.min(20, requestedLimit);
  const baseQuery: Record<string, unknown> = { limit: pageLimit };
  if (params.start_date && params.end_date) {
    baseQuery.start_date = params.start_date;
    baseQuery.end_date = params.end_date;
  } else if (params.days != null) {
    baseQuery.days = Math.min(28, Math.max(1, params.days));
  }

  const firstPage = await getMobileTraining(baseQuery as Parameters<typeof getMobileTraining>[0]);
  const allItems: MobileTrainingItem[] = [...(firstPage.items || [])];
  let cursor = firstPage.next_cursor;
  let pages = 1;

  while (cursor && allItems.length < requestedLimit && pages < 5) {
    const nextPage = await getMobileTraining({
      ...(baseQuery as Parameters<typeof getMobileTraining>[0]),
      cursor,
    });
    allItems.push(...(nextPage.items || []));
    cursor = nextPage.next_cursor;
    pages += 1;
  }

  const rangeEnd = params.end_date || firstPage.range_end || firstPage.as_of;
  const fallbackSpan = Math.min(28, Math.max(1, params.days ?? 7));
  const rangeStart = params.start_date || firstPage.range_start || shiftIsoDate(rangeEnd, -(fallbackSpan - 1));
  return { firstPage, items: allItems, rangeStart, rangeEnd };
}

function buildFallbackActivitiesResponse(
  firstPage: MobileTrainingResponse,
  logItems: MobileTrainingItem[],
  externalActivities: ExternalActivityRead[],
  rangeStart: string,
  rangeEnd: string,
  requestedLimit: number,
): MobileActivitiesResponse {
  const filteredExternal = externalActivities.filter((act) => {
    if (act.processing_status === "ignored" || act.resolution_status === "ignored") return false;
    if (!act.activity_date) return false;
    if (rangeStart && act.activity_date < rangeStart) return false;
    if (rangeEnd && act.activity_date > rangeEnd) return false;
    return true;
  });

  const actsByLogId = new Map<number, ExternalActivityRead[]>();
  const unlinkedAppliedByDate = new Map<string, ExternalActivityRead[]>();
  for (const act of filteredExternal) {
    if (act.workout_log_id != null) {
      const list = actsByLogId.get(act.workout_log_id) || [];
      list.push(act);
      actsByLogId.set(act.workout_log_id, list);
    } else if (act.apply_status !== "not_applied") {
      const list = unlinkedAppliedByDate.get(act.activity_date) || [];
      list.push(act);
      unlinkedAppliedByDate.set(act.activity_date, list);
    }
  }

  const emittedActIds = new Set<number>();
  const items: MobileActivityItem[] = [];

  for (let idx = 0; idx < logItems.length; idx++) {
    const logItem = logItems[idx];
    const logId = parseWorkoutLogId(logItem.record_ref);
    const isUnplanned = !logItem.planned_training_type;
    const assocStatus: MobileActivityItem["association_status"] = isUnplanned ? "unplanned_log" : "linked_to_plan";

    let matchedActs: ExternalActivityRead[] = [];
    if (logId != null && actsByLogId.has(logId)) {
      matchedActs = actsByLogId.get(logId) || [];
    } else if (logItem.source.toLowerCase() === "garmin") {
      const sameDayCandidates = (unlinkedAppliedByDate.get(logItem.date) || []).filter(
        (act) => !emittedActIds.has(act.id),
      );
      if (sameDayCandidates.length > 0) {
        matchedActs = sameDayCandidates;
      }
    }

    if (matchedActs.length > 0) {
      const sortedLinked = [...matchedActs].sort((a, b) =>
        (a.start_time_local || "").localeCompare(b.start_time_local || "") || a.id - b.id,
      );
      for (const act of sortedLinked) {
        emittedActIds.add(act.id);
        items.push({
          id: logId != null ? `log:${logId}:act:${act.id}` : `act:${act.id}`,
          record_ref: logId != null ? `workout_log:${logId}` : `external_activity:${act.id}`,
          activity_ref: `external_activity:${act.id}`,
          workout_log_id: logId,
          planned_workout_id: act.planned_workout_id ?? null,
          date: act.activity_date || logItem.date,
          start_time_local: act.start_time_local || null,
          timezone: null,
          title: act.activity_name || null,
          training_type: logItem.actual_training_type || act.activity_type || "unknown",
          planned_training_type: logItem.planned_training_type,
          distance_km: toDistanceKm(act.distance_m),
          duration_seconds: act.duration_seconds ?? null,
          average_pace_seconds_per_km: act.average_pace_seconds_per_km ?? null,
          average_heart_rate: act.average_heart_rate_bpm ?? null,
          rpe: sortedLinked.length === 1 ? logItem.rpe : null,
          source: act.provider || logItem.source,
          association_status: assocStatus,
          is_unplanned: isUnplanned,
          linked_activity_count: sortedLinked.length,
        });
      }
    } else {
      items.push({
        id: logItem.record_ref || `${logItem.date}-${idx}`,
        record_ref: logItem.record_ref || `${logItem.date}-${idx}`,
        activity_ref: null,
        workout_log_id: logId,
        planned_workout_id: null,
        date: logItem.date,
        start_time_local: null,
        timezone: null,
        title: null,
        training_type: logItem.actual_training_type,
        planned_training_type: logItem.planned_training_type,
        distance_km: logItem.distance_km,
        duration_seconds: logItem.duration_seconds,
        average_pace_seconds_per_km: logItem.average_pace_seconds_per_km,
        average_heart_rate: logItem.average_heart_rate,
        rpe: logItem.rpe,
        source: logItem.source,
        association_status: assocStatus,
        is_unplanned: isUnplanned,
        linked_activity_count: 1,
      });
    }
  }

  // Emit remaining unlinked / needs_review external activities as individual rows (never hide or merge).
  for (const act of filteredExternal) {
    if (emittedActIds.has(act.id)) continue;
    emittedActIds.add(act.id);
    items.push({
      id: `act:${act.id}`,
      record_ref: `external_activity:${act.id}`,
      activity_ref: `external_activity:${act.id}`,
      workout_log_id: act.workout_log_id ?? null,
      planned_workout_id: act.planned_workout_id ?? null,
      date: act.activity_date,
      start_time_local: act.start_time_local || null,
      timezone: null,
      title: act.activity_name || null,
      training_type: act.activity_type || "unknown",
      planned_training_type: null,
      distance_km: toDistanceKm(act.distance_m),
      duration_seconds: act.duration_seconds ?? null,
      average_pace_seconds_per_km: act.average_pace_seconds_per_km ?? null,
      average_heart_rate: act.average_heart_rate_bpm ?? null,
      rpe: null,
      source: act.provider,
      association_status:
        act.processing_status === "needs_review" || act.resolution_status === "needs_review"
          ? "needs_review"
          : "unlinked_activity",
      is_unplanned: true,
      linked_activity_count: 1,
    });
  }

  // Sort newest run first (date DESC, then start_time_local DESC so latest individual run leads).
  items.sort((a, b) => {
    const dateCmp = b.date.localeCompare(a.date);
    if (dateCmp !== 0) return dateCmp;
    const hasTimeA = a.start_time_local ? 0 : 1;
    const hasTimeB = b.start_time_local ? 0 : 1;
    if (hasTimeA !== hasTimeB) return hasTimeA - hasTimeB;
    const timeCmp = (b.start_time_local || "").localeCompare(a.start_time_local || "");
    if (timeCmp !== 0) return timeCmp;
    return a.id.localeCompare(b.id);
  });

  const validDistances = items
    .map((item) => item.distance_km)
    .filter((d): d is number => typeof d === "number" && Number.isFinite(d));

  return {
    as_of: firstPage.as_of,
    range_start: rangeStart,
    range_end: rangeEnd,
    items: items.slice(0, requestedLimit),
    summary: {
      total_activities: items.length,
      completed_workout_logs: firstPage.summary.total_sessions,
      total_distance_km: validDistances.length
        ? Math.round(validDistances.reduce((sum, d) => sum + d, 0) * 100) / 100
        : firstPage.summary.total_distance_km,
      unresolved_activity_count: firstPage.summary.unresolved_activity_count ?? 0,
      training_days: new Set(items.map((item) => item.date)).size,
      planned_completed_sessions: items.filter((item) => item.association_status === "linked_to_plan").length,
      unplanned_sessions: items.filter((item) => item.is_unplanned).length,
    },
  };
}

export async function getMobileActivities(params: {
  days?: number;
  start_date?: string;
  end_date?: string;
  limit?: number;
}): Promise<MobileActivitiesResponse> {
  try {
    return await request.get<MobileActivitiesResponse>("/mobile/activities", { params, skipErrorMessage: true });
  } catch (err) {
    if (!isHttpNotFound(err)) throw err;
    const requestedLimit = Math.max(1, params.limit ?? 20);
    const { firstPage, items: logItems, rangeStart, rangeEnd } = await fetchTrainingLogsPaged(params);
    let externalActivities: ExternalActivityRead[] = [];
    try {
      const extRes = await request.get<{ activities?: ExternalActivityRead[] }>("/data-sync/activities", {
        params: { limit: 200 },
        skipErrorMessage: true,
      });
      if (Array.isArray(extRes?.activities)) {
        externalActivities = extRes.activities;
      }
    } catch {
      externalActivities = [];
    }
    return buildFallbackActivitiesResponse(firstPage, logItems, externalActivities, rangeStart, rangeEnd, requestedLimit);
  }
}

export function getMobileTrainingDetail(
  recordRef: string,
  activityRef?: string | null,
): Promise<MobileTrainingDetailResponse> {
  return request.get<MobileTrainingDetailResponse>("/mobile/training/detail", {
    params: {
      record_ref: recordRef,
      ...(activityRef ? { activity_ref: activityRef } : {}),
    },
    skipErrorMessage: true,
  });
}

export function getDailyTrainingLoad(params: {
  start_date: string;
  end_date: string;
}): Promise<{ items: DailyLoadPoint[] }> {
  return request.get<{ items: DailyLoadPoint[] }>("/training-load/daily", { params, skipErrorMessage: true });
}

export function getNativeTrainingLoad(params: {
  days?: number;
  as_of_date?: string;
}): Promise<{ available?: boolean; items?: NativeLoadPoint[]; reason?: string; status?: string }> {
  return request.get("/training-load/native", { params, skipErrorMessage: true });
}
