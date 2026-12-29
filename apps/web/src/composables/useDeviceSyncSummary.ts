import { computed, ref } from "vue";
import { getStoredToken } from "@/api/auth";
import { getDataSyncSummary, listDataSyncProviders } from "@/api/dataSync";
import type { DataSyncSummary } from "@/types/models";

export interface HeaderSyncStatus {
  label: string;
  mobileLabel: string;
  tone: "ok" | "warn" | "idle";
}

const syncAvailable = ref(false);
const summary = ref<DataSyncSummary | null>(null);
const loading = ref(false);
let loadedForToken: string | null = null;
let lastFetchedAt = 0;
let inflight: Promise<void> | null = null;
let listenersAttached = false;

const CACHE_TTL_MS = 20_000;

function providerDisplayName(provider?: string | null): string {
  const key = (provider || "").toLowerCase();
  if (key === "garmin") return "Garmin";
  if (key === "coros") return "COROS";
  if (key === "strava") return "Strava";
  return provider ? provider.toUpperCase() : "运动设备";
}

function attachListeners() {
  if (listenersAttached || typeof window === "undefined") return;
  listenersAttached = true;
  const onRefresh = () => {
    void refreshDeviceSyncSummary(true);
  };
  window.addEventListener("garmin-facts-updated", onRefresh);
  window.addEventListener("gl-notifications-refresh", onRefresh);
}

export async function refreshDeviceSyncSummary(force = false): Promise<void> {
  attachListeners();
  const token = getStoredToken();
  if (!token) {
    clearDeviceSyncSummary();
    return;
  }
  if (loadedForToken !== token) {
    loadedForToken = token;
    syncAvailable.value = false;
    summary.value = null;
    lastFetchedAt = 0;
  }
  if (!force && lastFetchedAt > 0 && Date.now() - lastFetchedAt < CACHE_TTL_MS) {
    return;
  }
  if (inflight && !force) return inflight;

  loading.value = true;
  const task = (async () => {
    try {
      await listDataSyncProviders(true);
      if (getStoredToken() !== token) return;
      syncAvailable.value = true;
      try {
        const res = await getDataSyncSummary(true);
        if (getStoredToken() === token) {
          summary.value = res;
          lastFetchedAt = Date.now();
        }
      } catch {
        if (getStoredToken() === token) {
          lastFetchedAt = Date.now();
        }
      }
    } catch {
      if (getStoredToken() === token) {
        syncAvailable.value = false;
        summary.value = null;
        lastFetchedAt = Date.now();
      }
    } finally {
      if (getStoredToken() === token) loading.value = false;
      inflight = null;
    }
  })();

  inflight = task;
  return task;
}

export function applyDeviceSyncSummary(next: DataSyncSummary | null) {
  if (!next) return;
  syncAvailable.value = true;
  summary.value = next;
  loadedForToken = getStoredToken();
  lastFetchedAt = Date.now();
}

export function clearDeviceSyncSummary() {
  syncAvailable.value = false;
  summary.value = null;
  loading.value = false;
  loadedForToken = null;
  lastFetchedAt = 0;
  inflight = null;
}

const connectedCount = computed(() => summary.value?.connected_count ?? 0);
const firstConnectedProvider = computed(
  () => summary.value?.providers.find((item) => item.connected)?.provider || null,
);

const headerSyncStatus = computed<HeaderSyncStatus>(() => {
  const data = summary.value;
  if (!data) {
    return { label: "设备同步", mobileLabel: "设备同步", tone: "idle" };
  }
  const needsReauth = data.providers.some(
    (p) => p.status === "reauthentication_required" || p.status === "expired",
  );
  if (needsReauth) {
    return { label: "需重新授权", mobileLabel: "需重新授权", tone: "warn" };
  }
  if (data.failed_job_count > 0) {
    return { label: "同步需关注", mobileLabel: "同步异常", tone: "warn" };
  }
  if (data.connected_count > 0) {
    if (data.connected_count === 1) {
      const name = providerDisplayName(data.providers.find((p) => p.connected)?.provider);
      return { label: `${name} 已连接`, mobileLabel: `${name} 已连接`, tone: "ok" };
    }
    return {
      label: `已连接 ${data.connected_count} 台设备`,
      mobileLabel: `已连接 ${data.connected_count} 台`,
      tone: "ok",
    };
  }
  return { label: "未连接设备", mobileLabel: "未连接设备", tone: "idle" };
});

export function useDeviceSyncSummary() {
  return {
    syncAvailable,
    summary,
    loading,
    connectedCount,
    firstConnectedProvider,
    headerSyncStatus,
    refreshDeviceSyncSummary,
    applyDeviceSyncSummary,
    clearDeviceSyncSummary,
  };
}
