import { ApiError } from './api';

export interface AppConfig {
  apiBase: string;
  googleClientId?: string;
  devLogin?: boolean;
  brand: { name: string };
  documentTypes: string[];
  limits: { maxPages: number; maxFileMb: number };
  screens: string[];
  /** True when the service can save to the user's Google Drive. Absent means Drive is not offered. */
  drive?: boolean;
  /** Prices and pack sizes, set by the service. The site holds none of its own. Absent means no plans are offered yet. */
  plans?: Plans;
  /** The free trial's limits, set by the service when a policy enforces them. Absent means the site makes no trial claim. */
  trial?: { scans: number; pages: number };
}

export interface Plans {
  /** ISO 4217 code, default INR. */
  currency?: string;
  packs?: { id: string; pages: number; price: number }[];
  annual?: { price: number };
}

const unreachable = () => new ApiError('service_unreachable', 'The service could not be reached.', true, 0);

/** Reads `${basePath}/config.json` (only {apiBase}), then `GET {apiBase}/public-config`, and merges them. */
export async function loadConfig(basePath: string, fetchFn: typeof fetch = fetch): Promise<AppConfig> {
  try {
    const stat = await fetchFn(`${basePath}/config.json`);
    if (!stat.ok) throw unreachable();
    const { apiBase } = (await stat.json()) as { apiBase: string };
    const pub = await fetchFn(`${apiBase}/public-config`);
    if (!pub.ok) throw unreachable();
    return { ...((await pub.json()) as Omit<AppConfig, 'apiBase'>), apiBase };
  } catch (e) {
    throw e instanceof ApiError ? e : unreachable();
  }
}
