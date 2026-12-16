import { API_BASE } from "./config";

export interface HealthInfo {
  llm_configured: boolean;
}

/** Public health check (no login needed). Used to show whether the AI service is configured. */
export async function fetchHealth(signal: AbortSignal): Promise<HealthInfo> {
  const res = await fetch(`${API_BASE}/api/career/health`, { signal });
  if (!res.ok) throw new Error("offline");
  const data = (await res.json()) as { llm_configured?: boolean };
  return { llm_configured: Boolean(data.llm_configured) };
}
