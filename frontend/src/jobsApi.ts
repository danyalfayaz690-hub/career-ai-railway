import { API_BASE } from "./config";
import { authorizationHeader } from "./studentApi";

export type Freshness = "recent" | "older" | "old" | "unknown";

export interface JobListing {
  id: string;
  title: string;
  company: string;
  location: string;
  country: string;
  description: string;
  employment_type: string;
  work_mode: string;
  salary: string;
  posted_at: string;
  deadline: string;
  freshness: Freshness;
  source: string;
  source_name: string;
  apply_url: string;
  fetched_at: string;
  verification: string;
}

export interface SearchLink {
  id: string;
  name: string;
  region: string;
  url: string;
}

export interface JobSearchResponse {
  query: { keywords: string; location: string };
  jobs: JobListing[];
  sources_used: string[];
  warnings: string[];
  links: SearchLink[];
  fetched_at: string;
  cache_ttl_seconds: number;
}

export interface JobSourceStatus {
  id: string;
  name: string;
  type: string;
  configured: boolean;
  setup: string;
}

export async function searchJobs(keywords: string, location: string, signal?: AbortSignal): Promise<JobSearchResponse> {
  const params = new URLSearchParams({ q: keywords, location, limit: "50" });
  const response = await fetch(`${API_BASE}/api/jobs/search?${params.toString()}`, {
    headers: { ...authorizationHeader() },
    signal,
  });
  if (response.status === 401) {
    throw new Error("Your session has ended. Please sign in again.");
  }
  if (response.status === 429) {
    throw new Error("You have searched a lot in a short time. Please wait a minute and try again.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body && typeof body.detail === "string" ? body.detail : null;
    throw new Error(detail ?? "Job search is unavailable right now. Please try again later.");
  }
  return (await response.json()) as JobSearchResponse;
}

export const FRESHNESS_LABEL: Record<Freshness, string> = {
  recent: "Posted in the last 14 days",
  older: "Posted 15–60 days ago",
  old: "Posted over 60 days ago",
  unknown: "Posting date not specified",
};
