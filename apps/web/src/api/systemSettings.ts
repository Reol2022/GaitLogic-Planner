import request from "./request";
import type { SystemSettings } from "@/types/models";
import { cacheSystemSettings } from "@/utils/systemSettingsCache";

const SETTINGS_TTL_MS = 60_000;
let cachedSettings: SystemSettings | null = null;
let cachedAt = 0;
let inFlight: Promise<SystemSettings> | null = null;

export function invalidateSystemSettingsCache() {
  cachedSettings = null;
  cachedAt = 0;
}

export async function getSystemSettings(options?: { force?: boolean }): Promise<SystemSettings> {
  const force = options?.force === true;
  if (!force && cachedSettings && Date.now() - cachedAt < SETTINGS_TTL_MS) {
    return cachedSettings;
  }
  if (!force && inFlight) {
    return inFlight;
  }
  inFlight = request
    .get<SystemSettings>("/system-settings", { skipErrorMessage: true })
    .then((settings) => {
      cachedSettings = settings;
      cachedAt = Date.now();
      cacheSystemSettings(settings);
      return settings;
    })
    .finally(() => {
      inFlight = null;
    });
  return inFlight;
}
