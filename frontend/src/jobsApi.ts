import { API_BASE } from "./config";
import { authorizationHeader } from "./studentApi";

export type Freshness = "recent" | "older" | "old" | "unknown";

export type EmploymentType = "Full-time" | "Part-time" | "Internship" | "Freelance / Contract";
export type WorkMode = "Remote" | "Hybrid" | "On-site";
export type SortOption = "relevance" | "newest" | "oldest";

export interface JobSearchFilters {
  employment_type?: EmploymentType;
  work_mode?: WorkMode;
  entry_level?: boolean;
  min_salary?: number;
  max_salary?: number;
  posted_within?: number;
}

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
  total: number;
  /** How many listings the sources returned before filters were applied. */
  total_unfiltered: number;
  page: number;
  page_size: number;
  total_pages: number;
  sort: SortOption;
  filters: JobSearchFilters;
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

export interface SearchOptions {
  filters?: JobSearchFilters;
  sort?: SortOption;
  page?: number;
  pageSize?: number;
  signal?: AbortSignal;
}

function buildSearchParams(keywords: string, location: string, opts: SearchOptions): URLSearchParams {
  const params = new URLSearchParams({
    q: keywords,
    location,
    page: String(opts.page ?? 1),
    page_size: String(opts.pageSize ?? 24),
    sort: opts.sort ?? "newest",
  });
  const filters = opts.filters ?? {};
  if (filters.employment_type) params.set("employment_type", filters.employment_type);
  if (filters.work_mode) params.set("work_mode", filters.work_mode);
  if (filters.entry_level) params.set("entry_level", "true");
  if (typeof filters.min_salary === "number") params.set("min_salary", String(filters.min_salary));
  if (typeof filters.max_salary === "number") params.set("max_salary", String(filters.max_salary));
  if (typeof filters.posted_within === "number") params.set("posted_within", String(filters.posted_within));
  return params;
}

async function handleErrors(response: Response, fallback: string): Promise<never> {
  if (response.status === 401) {
    throw new Error("Your session has ended. Please sign in again.");
  }
  if (response.status === 429) {
    throw new Error("You have searched a lot in a short time. Please wait a minute and try again.");
  }
  const body = await response.json().catch(() => null);
  const detail = body && typeof body.detail === "string" ? body.detail : null;
  throw new Error(detail ?? fallback);
}

export async function searchJobs(
  keywords: string,
  location: string,
  opts: SearchOptions = {},
): Promise<JobSearchResponse> {
  const params = buildSearchParams(keywords, location, opts);
  const response = await fetch(`${API_BASE}/api/jobs/search?${params.toString()}`, {
    headers: { ...authorizationHeader() },
    signal: opts.signal,
  });
  if (!response.ok) {
    await handleErrors(response, "Job search is unavailable right now. Please try again later.");
  }
  return (await response.json()) as JobSearchResponse;
}

export const FRESHNESS_LABEL: Record<Freshness, string> = {
  recent: "Posted in the last 14 days",
  older: "Posted 15–60 days ago",
  old: "Posted over 60 days ago",
  unknown: "Posting date not specified",
};

// ---------------------------------------------------------------------------
// Saved searches
// ---------------------------------------------------------------------------

export interface SavedSearch {
  saved_search_id: number;
  name: string;
  keywords: string;
  location: string;
  filters: JobSearchFilters & { sort?: SortOption };
  created_at: string;
}

export interface SavedSearchInput {
  name: string;
  keywords: string;
  location: string;
  filters: JobSearchFilters & { sort?: SortOption };
}

export async function listSavedSearches(signal?: AbortSignal): Promise<SavedSearch[]> {
  const response = await fetch(`${API_BASE}/api/jobs/saved-searches`, {
    headers: { ...authorizationHeader() },
    signal,
  });
  if (!response.ok) {
    await handleErrors(response, "Saved searches are unavailable right now.");
  }
  const body = (await response.json()) as { saved_searches: SavedSearch[] };
  return body.saved_searches;
}

export async function createSavedSearch(input: SavedSearchInput): Promise<SavedSearch> {
  const response = await fetch(`${API_BASE}/api/jobs/saved-searches`, {
    method: "POST",
    headers: { ...authorizationHeader(), "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!response.ok) {
    await handleErrors(response, "Could not save this search. Please try again.");
  }
  return (await response.json()) as SavedSearch;
}

export async function deleteSavedSearch(savedSearchId: number): Promise<void> {
  const response = await fetch(`${API_BASE}/api/jobs/saved-searches/${savedSearchId}`, {
    method: "DELETE",
    headers: { ...authorizationHeader() },
  });
  if (!response.ok) {
    await handleErrors(response, "Could not delete this saved search.");
  }
}
