import React, { useEffect, useMemo, useState } from "react";
import { Icon } from "./Icon";
import {
  createSavedSearch,
  deleteSavedSearch,
  FRESHNESS_LABEL,
  listSavedSearches,
  searchJobs,
  type JobListing,
  type JobSearchFilters,
  type JobSearchResponse,
  type SavedSearch,
  type SortOption,
} from "../jobsApi";

const SUGGESTED_SEARCHES = [
  "AI/ML Engineer",
  "Python Developer",
  "Software Engineer",
  "Data Scientist",
  "Machine Learning Intern",
  "Full-Stack Developer",
  "Frontend Developer",
  "Backend Developer",
  "Cybersecurity Analyst",
  "Cloud Engineer",
  "UI/UX Designer",
  "Fresh graduate internship",
];

const LOCATION_SUGGESTIONS = ["Pakistan", "Remote", "United States", "United Kingdom", "Canada", "India", "Australia"];

type CategoryId = "all" | "internship" | "entry" | "full" | "part" | "freelance" | "remote" | "hybrid";

const CATEGORIES: { id: CategoryId; label: string }[] = [
  { id: "all", label: "All" },
  { id: "internship", label: "Internships" },
  { id: "entry", label: "Entry-level & fresh grads" },
  { id: "full", label: "Full-time" },
  { id: "part", label: "Part-time" },
  { id: "freelance", label: "Freelance / Contract" },
  { id: "remote", label: "Remote" },
  { id: "hybrid", label: "Hybrid" },
];

const POSTED_WITHIN_OPTIONS = [
  { value: "", label: "Any time" },
  { value: "7", label: "Last 7 days" },
  { value: "14", label: "Last 14 days" },
  { value: "30", label: "Last 30 days" },
  { value: "60", label: "Last 60 days" },
];

const PAGE_SIZE = 24;

interface SearchRequest {
  keywords: string;
  location: string;
  filters: JobSearchFilters;
  sort: SortOption;
  page: number;
}

function chipFilters(cat: CategoryId): JobSearchFilters {
  switch (cat) {
    case "all":
      return {};
    case "internship":
      return { employment_type: "Internship" };
    case "entry":
      return { entry_level: true };
    case "full":
      return { employment_type: "Full-time" };
    case "part":
      return { employment_type: "Part-time" };
    case "freelance":
      return { employment_type: "Freelance / Contract" };
    case "remote":
      return { work_mode: "Remote" };
    case "hybrid":
      return { work_mode: "Hybrid" };
  }
}

/** Which quick chip the applied filters represent (single-choice quick filters). */
function activeChip(f: JobSearchFilters): CategoryId {
  if (f.entry_level) return "entry";
  if (f.employment_type === "Internship") return "internship";
  if (f.employment_type === "Full-time") return "full";
  if (f.employment_type === "Part-time") return "part";
  if (f.employment_type === "Freelance / Contract") return "freelance";
  if (f.work_mode === "Remote") return "remote";
  if (f.work_mode === "Hybrid") return "hybrid";
  return "all";
}

/** Keep the detailed filters when a quick chip replaces only its own dimensions. */
function mergeChipFilters(current: JobSearchFilters, cat: CategoryId): JobSearchFilters {
  const next: JobSearchFilters = {};
  if (typeof current.min_salary === "number") next.min_salary = current.min_salary;
  if (typeof current.max_salary === "number") next.max_salary = current.max_salary;
  if (typeof current.posted_within === "number") next.posted_within = current.posted_within;
  return { ...next, ...chipFilters(cat) };
}

function countFilters(f: JobSearchFilters): number {
  return [
    f.employment_type,
    f.work_mode,
    f.entry_level ? "yes" : "",
    typeof f.min_salary === "number" ? "yes" : "",
    typeof f.max_salary === "number" ? "yes" : "",
    typeof f.posted_within === "number" ? "yes" : "",
  ].filter(Boolean).length;
}

const SkeletonCard: React.FC = () => (
  <li className="animate-pulse rounded-card border border-line bg-surface p-4">
    <div className="h-4 w-2/3 rounded bg-sunken" />
    <div className="mt-2 h-3 w-1/3 rounded bg-sunken" />
    <div className="mt-4 h-3 w-full rounded bg-sunken" />
  </li>
);

function formatFetched(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "unknown time" : date.toLocaleString();
}

const JobCard: React.FC<{ job: JobListing }> = ({ job }) => (
  <li className="flex flex-col gap-3 rounded-card border border-line bg-surface p-4 shadow-soft">
    <div className="min-w-0">
      <h3 className="text-sm font-semibold text-ink">{job.title}</h3>
      <p className="mt-0.5 text-xs text-muted">
        {job.company} · {job.location}
      </p>
    </div>

    <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
      <dt className="text-faint">Type</dt>
      <dd className="text-ink">{job.employment_type}</dd>
      <dt className="text-faint">Work mode</dt>
      <dd className="text-ink">{job.work_mode}</dd>
      <dt className="text-faint">Salary</dt>
      <dd className="text-ink">{job.salary}</dd>
      <dt className="text-faint">Deadline</dt>
      <dd className="text-ink">{job.deadline}</dd>
      <dt className="text-faint">Posted</dt>
      <dd className="text-ink">{job.posted_at}</dd>
    </dl>

    <p className="text-xs leading-relaxed text-muted">{job.description}</p>

    <p className="text-[11px] leading-relaxed text-faint">
      From {job.source_name} · {FRESHNESS_LABEL[job.freshness]} · Fetched {formatFetched(job.fetched_at)}.{" "}
      {job.verification}
    </p>

    <a
      href={job.apply_url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex h-9 items-center justify-center gap-2 self-start rounded-full bg-accent px-4 text-sm font-semibold text-white transition-colors hover:bg-accent-hover"
    >
      Apply now
      <Icon name="external" className="h-4 w-4" />
      <span className="sr-only"> (opens {job.source_name} in a new tab)</span>
    </a>
  </li>
);

const selectClass =
  "h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-sm text-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-focus/40";
const inputClass =
  "h-10 w-full rounded-lg border border-line-strong bg-surface px-3 text-sm text-ink placeholder:text-faint focus:outline-none focus-visible:ring-2 focus-visible:ring-focus/40";

export const JobsPanel: React.FC = () => {
  const [keywords, setKeywords] = useState("");
  const [location, setLocation] = useState("Pakistan");
  const [filters, setFilters] = useState<JobSearchFilters>({}); // draft shown in the panel
  const [sort, setSort] = useState<SortOption>("newest");
  const [request, setRequest] = useState<SearchRequest | null>(null); // applied search being fetched
  const [data, setData] = useState<JobSearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [panelOpen, setPanelOpen] = useState(false);
  const [saved, setSaved] = useState<SavedSearch[]>([]);
  const [saveOpen, setSaveOpen] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!request) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    searchJobs(request.keywords, request.location, {
      filters: request.filters,
      sort: request.sort,
      page: request.page,
      pageSize: PAGE_SIZE,
      signal: controller.signal,
    })
      .then((result) => setData(result))
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(err instanceof Error ? err.message : "Job search is unavailable right now.");
        setData(null);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [request]);

  useEffect(() => {
    const controller = new AbortController();
    listSavedSearches(controller.signal)
      .then(setSaved)
      .catch(() => {
        /* not signed in or unavailable: the list simply stays empty */
      });
    return () => controller.abort();
  }, []);

  const applied = request?.filters ?? filters;
  const chip = useMemo(() => activeChip(applied), [applied]);
  const draftCount = countFilters(filters);

  function runSearch(term: string) {
    const trimmed = term.trim();
    if (trimmed.length === 0 && location.trim().length === 0) return;
    setKeywords(trimmed);
    setNotice(null);
    setRequest({
      keywords: trimmed,
      location: location.trim() || "Pakistan",
      filters,
      sort,
      page: 1,
    });
  }

  function applyChip(cat: CategoryId) {
    const next = mergeChipFilters(filters, cat);
    setFilters(next);
    if (request) setRequest({ ...request, filters: next, page: 1 });
  }

  function applyPanelFilters() {
    // Before the first search, applying filters starts one; afterwards it refines the running search.
    setRequest(
      request
        ? { ...request, filters, page: 1 }
        : {
            keywords: keywords.trim(),
            location: location.trim() || "Pakistan",
            filters,
            sort,
            page: 1,
          },
    );
  }

  function clearFilters() {
    setFilters({});
    if (request) setRequest({ ...request, filters: {}, page: 1 });
  }

  function changeSort(value: SortOption) {
    setSort(value);
    if (request) setRequest({ ...request, sort: value, page: 1 });
  }

  function gotoPage(page: number) {
    if (!request || !data) return;
    setRequest({ ...request, page });
  }

  async function saveCurrentSearch() {
    const name = saveName.trim();
    if (!name || saving) return;
    setSaving(true);
    setNotice(null);
    try {
      const created = await createSavedSearch({
        name,
        keywords: (request?.keywords ?? keywords).trim(),
        location: request?.location ?? (location.trim() || "Pakistan"),
        filters: { ...(request?.filters ?? filters), sort: request?.sort ?? sort },
      });
      setSaved((prev) => [created, ...prev.filter((s) => s.saved_search_id !== created.saved_search_id)]);
      setSaveOpen(false);
      setSaveName("");
      setNotice(`Saved “${created.name}”.`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not save this search.");
    } finally {
      setSaving(false);
    }
  }

  function loadSaved(search: SavedSearch) {
    const { sort: savedSort, ...savedFilters } = search.filters;
    const nextSort: SortOption = savedSort === "oldest" ? "oldest" : "newest";
    setKeywords(search.keywords);
    setLocation(search.location);
    setFilters(savedFilters);
    setSort(nextSort);
    setNotice(null);
    setRequest({
      keywords: search.keywords,
      location: search.location,
      filters: savedFilters,
      sort: nextSort,
      page: 1,
    });
  }

  async function removeSaved(search: SavedSearch) {
    try {
      await deleteSavedSearch(search.saved_search_id);
      setSaved((prev) => prev.filter((s) => s.saved_search_id !== search.saved_search_id));
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not delete this saved search.");
    }
  }

  return (
    <section aria-labelledby="live-jobs-heading" className="flex flex-col gap-4">
      <div>
        <h2 id="live-jobs-heading" className="font-display text-xl font-semibold text-ink">
          Live jobs & opportunities
        </h2>
        <p className="mt-1 text-sm leading-relaxed text-muted">
          Search across official job APIs and the major Pakistan job boards, read directly from their own search
          pages. We never invent jobs. Each listing names its source, and search links open the platform itself.
        </p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          runSearch(keywords);
        }}
        className="flex flex-col gap-2 sm:flex-row"
        role="search"
      >
        <label className="sr-only" htmlFor="job-keywords">
          Job title or keywords
        </label>
        <input
          id="job-keywords"
          value={keywords}
          onChange={(e) => setKeywords(e.target.value)}
          maxLength={100}
          placeholder="Job title or keywords, e.g. Python Developer"
          className="h-11 min-w-0 flex-1 rounded-full border border-line-strong bg-surface px-4 text-sm text-ink placeholder:text-faint focus:outline-none focus-visible:ring-2 focus-visible:ring-focus/40"
        />
        <label className="sr-only" htmlFor="job-location">
          Location
        </label>
        <input
          id="job-location"
          value={location}
          onChange={(e) => setLocation(e.target.value)}
          list="job-location-options"
          maxLength={100}
          placeholder="Location"
          className="h-11 rounded-full border border-line-strong bg-surface px-4 text-sm text-ink placeholder:text-faint focus:outline-none focus-visible:ring-2 focus-visible:ring-focus/40 sm:w-48"
        />
        <datalist id="job-location-options">
          {LOCATION_SUGGESTIONS.map((place) => (
            <option key={place} value={place} />
          ))}
        </datalist>
        <button
          type="submit"
          disabled={loading}
          className="inline-flex h-11 items-center justify-center gap-2 rounded-full bg-accent px-5 text-sm font-semibold text-white transition-colors hover:bg-accent-hover disabled:opacity-60"
        >
          <Icon name="search" className="h-4 w-4" />
          Search
        </button>
      </form>

      {/* Saved searches */}
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2" aria-label="Saved searches">
          {saved.length > 0 && (
            <span className="text-[11px] font-semibold uppercase tracking-wide text-faint">Saved</span>
          )}
          {saved.map((search) => (
            <span
              key={search.saved_search_id}
              className="inline-flex items-center gap-1 rounded-full border border-line bg-surface py-1 pl-3 pr-1.5 text-xs"
            >
              <button
                type="button"
                onClick={() => loadSaved(search)}
                className="max-w-40 truncate text-ink transition-colors hover:text-accent-text"
                title={`Run “${search.name}”`}
              >
                {search.name}
              </button>
              <button
                type="button"
                onClick={() => removeSaved(search)}
                aria-label={`Delete saved search ${search.name}`}
                className="rounded-full p-1 text-faint transition-colors hover:text-rose-600"
              >
                <Icon name="close" className="h-3 w-3" />
              </button>
            </span>
          ))}
          <button
            type="button"
            onClick={() => {
              setSaveOpen((open) => !open);
              setNotice(null);
            }}
            aria-expanded={saveOpen}
            className="inline-flex items-center gap-1 rounded-full border border-dashed border-line-strong px-3 py-1.5 text-xs text-muted transition-colors hover:text-ink"
          >
            <Icon name="plus" className="h-3.5 w-3.5" />
            Save current search
          </button>
        </div>
        {saveOpen && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              saveCurrentSearch();
            }}
            className="flex flex-col gap-2 sm:flex-row"
          >
            <label className="sr-only" htmlFor="save-search-name">
              Saved search name
            </label>
            <input
              id="save-search-name"
              value={saveName}
              onChange={(e) => setSaveName(e.target.value)}
              maxLength={60}
              placeholder="Name this search, e.g. Lahore internships"
              className="h-10 min-w-0 flex-1 rounded-full border border-line-strong bg-surface px-4 text-sm text-ink placeholder:text-faint focus:outline-none focus-visible:ring-2 focus-visible:ring-focus/40"
            />
            <button
              type="submit"
              disabled={saving || saveName.trim().length === 0}
              className="inline-flex h-10 items-center justify-center rounded-full bg-accent px-4 text-sm font-semibold text-white transition-colors hover:bg-accent-hover disabled:opacity-60"
            >
              {saving ? "Saving…" : "Save"}
            </button>
            <button
              type="button"
              onClick={() => setSaveOpen(false)}
              className="inline-flex h-10 items-center justify-center rounded-full border border-line-strong px-4 text-sm font-semibold text-ink transition-colors hover:bg-surface-hover"
            >
              Cancel
            </button>
          </form>
        )}
        {notice && <p className="text-xs text-muted">{notice}</p>}
      </div>

      <div className="flex flex-wrap gap-2" aria-label="Suggested searches">
        {SUGGESTED_SEARCHES.map((term) => (
          <button
            key={term}
            type="button"
            onClick={() => runSearch(term)}
            className="rounded-full border border-line bg-surface px-3 py-1.5 text-xs text-muted transition-colors hover:border-line-strong hover:text-ink"
          >
            {term}
          </button>
        ))}
      </div>

      {/* Filters panel */}
      <div className="rounded-card border border-line bg-surface">
        <button
          type="button"
          onClick={() => setPanelOpen((open) => !open)}
          aria-expanded={panelOpen}
          className="flex w-full items-center justify-between px-4 py-3 text-sm font-semibold text-ink"
        >
          <span className="inline-flex items-center gap-2">
            <Icon name="layers" className="h-4 w-4 text-muted" />
            Filters
            {draftCount > 0 && (
              <span className="rounded-full bg-accent px-1.5 py-0.5 text-[10px] font-bold text-white">
                {draftCount}
              </span>
            )}
          </span>
          <span className="text-lg leading-none text-muted" aria-hidden="true">
            {panelOpen ? "−" : "+"}
          </span>
        </button>
        {panelOpen && (
          <div className="grid gap-3 border-t border-line px-4 py-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="flex flex-col gap-1">
              <label htmlFor="filter-employment" className="text-xs font-semibold text-muted">
                Employment type
              </label>
              <select
                id="filter-employment"
                value={filters.employment_type ?? ""}
                onChange={(e) =>
                  setFilters((f) => ({
                    ...f,
                    employment_type: (e.target.value || undefined) as JobSearchFilters["employment_type"],
                  }))
                }
                className={selectClass}
              >
                <option value="">Any type</option>
                <option value="Full-time">Full-time</option>
                <option value="Part-time">Part-time</option>
                <option value="Internship">Internship</option>
                <option value="Freelance / Contract">Freelance / Contract</option>
              </select>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="filter-work-mode" className="text-xs font-semibold text-muted">
                Work mode
              </label>
              <select
                id="filter-work-mode"
                value={filters.work_mode ?? ""}
                onChange={(e) =>
                  setFilters((f) => ({
                    ...f,
                    work_mode: (e.target.value || undefined) as JobSearchFilters["work_mode"],
                  }))
                }
                className={selectClass}
              >
                <option value="">Any mode</option>
                <option value="Remote">Remote</option>
                <option value="Hybrid">Hybrid</option>
                <option value="On-site">On-site</option>
              </select>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="filter-posted" className="text-xs font-semibold text-muted">
                Posted within
              </label>
              <select
                id="filter-posted"
                value={filters.posted_within ? String(filters.posted_within) : ""}
                onChange={(e) =>
                  setFilters((f) => {
                    const { posted_within: _dropped, ...rest } = f;
                    return e.target.value ? { ...rest, posted_within: Number(e.target.value) } : rest;
                  })
                }
                className={selectClass}
              >
                {POSTED_WITHIN_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="filter-min-salary" className="text-xs font-semibold text-muted">
                Min salary (as listed)
              </label>
              <input
                id="filter-min-salary"
                type="number"
                min={0}
                inputMode="numeric"
                value={filters.min_salary ?? ""}
                onChange={(e) =>
                  setFilters((f) => {
                    const { min_salary: _dropped, ...rest } = f;
                    return e.target.value ? { ...rest, min_salary: Number(e.target.value) } : rest;
                  })
                }
                placeholder="e.g. 50000"
                className={inputClass}
              />
            </div>

            <div className="flex flex-col gap-1">
              <label htmlFor="filter-max-salary" className="text-xs font-semibold text-muted">
                Max salary (as listed)
              </label>
              <input
                id="filter-max-salary"
                type="number"
                min={0}
                inputMode="numeric"
                value={filters.max_salary ?? ""}
                onChange={(e) =>
                  setFilters((f) => {
                    const { max_salary: _dropped, ...rest } = f;
                    return e.target.value ? { ...rest, max_salary: Number(e.target.value) } : rest;
                  })
                }
                placeholder="e.g. 150000"
                className={inputClass}
              />
            </div>

            <label className="flex items-center gap-2 self-end pb-2 text-sm text-ink">
              <input
                type="checkbox"
                checked={Boolean(filters.entry_level)}
                onChange={(e) =>
                  setFilters((f) => {
                    const { entry_level: _dropped, ...rest } = f;
                    return e.target.checked ? { ...rest, entry_level: true } : rest;
                  })
                }
                className="h-4 w-4 rounded border-line-strong text-accent focus:ring-focus/40"
              />
              Entry-level &amp; fresh grads only
            </label>

            <div className="flex gap-2 sm:col-span-2 lg:col-span-3">
              <button
                type="button"
                onClick={applyPanelFilters}
                disabled={loading}
                className="inline-flex h-10 items-center justify-center rounded-full bg-accent px-5 text-sm font-semibold text-white transition-colors hover:bg-accent-hover disabled:opacity-60"
              >
                Apply filters
              </button>
              <button
                type="button"
                onClick={clearFilters}
                disabled={draftCount === 0}
                className="inline-flex h-10 items-center justify-center rounded-full border border-line-strong px-5 text-sm font-semibold text-ink transition-colors hover:bg-surface-hover disabled:opacity-60"
              >
                Clear
              </button>
              <p className="self-center text-[11px] leading-tight text-faint">
                Salary filters only match listings where the source states a salary.
              </p>
            </div>
          </div>
        )}
      </div>

      {error && (
        <p role="alert" className="rounded-card border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
          {error}
        </p>
      )}

      {loading && (
        <ul className="grid gap-3 lg:grid-cols-2" aria-label="Loading job listings">
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </ul>
      )}

      {!loading && data && (
        <>
          {/* Source warnings only when they explain an empty result; a partial
              outage is not worth alarming a student who already has listings. */}
          {data.warnings.length > 0 && data.total === 0 && (
            <ul className="flex flex-col gap-1 text-xs text-muted">
              {data.warnings.map((warning) => (
                <li key={warning}>• {warning}</li>
              ))}
            </ul>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2" aria-label="Filter by category">
            <div className="flex flex-wrap gap-2">
              {CATEGORIES.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => applyChip(item.id)}
                  aria-pressed={chip === item.id}
                  className={`rounded-full px-3 py-1.5 text-xs font-semibold transition-colors ${
                    chip === item.id ? "bg-accent text-white" : "bg-sunken text-muted hover:text-ink"
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2">
              <label htmlFor="job-sort" className="text-xs text-muted">
                Sort
              </label>
              <select
                id="job-sort"
                value={sort}
                onChange={(e) => changeSort(e.target.value as SortOption)}
                className="h-9 rounded-lg border border-line-strong bg-surface px-2 text-xs text-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-focus/40"
              >
                <option value="newest">Newest first</option>
                <option value="oldest">Oldest first</option>
              </select>
            </div>
          </div>

          <p className="text-xs text-muted" aria-live="polite">
            {data.total} {data.total === 1 ? "listing" : "listings"} found
            {data.total_pages > 1 ? ` · page ${data.page} of ${data.total_pages}` : ""}
            {data.sources_used.length > 0 ? ` · from ${data.sources_used.join(", ")}` : ""}
          </p>

          {data.jobs.length === 0 ? (
            <div className="rounded-card border border-dashed border-line-strong bg-surface p-5 text-sm text-muted">
              {countFilters(data.filters) > 0 && data.total_unfiltered > 0
                ? `No listings match the current filters — but ${data.total_unfiltered} ${
                    data.total_unfiltered === 1 ? "listing was" : "listings were"
                  } found before filtering. Press Clear to see them, or use different keywords.`
                : countFilters(data.filters) > 0
                  ? "No listings match the current filters. Try clearing them or using different keywords."
                  : "No listings for this search. Try other keywords, or use the search links below."}
            </div>
          ) : (
            <>
              <ul className="grid gap-3 lg:grid-cols-2">
                {data.jobs.map((job) => (
                  <JobCard key={job.id} job={job} />
                ))}
              </ul>

              {data.total_pages > 1 && (
                <nav className="flex items-center justify-center gap-3" aria-label="Pagination">
                  <button
                    type="button"
                    onClick={() => gotoPage(data.page - 1)}
                    disabled={data.page <= 1}
                    className="inline-flex h-9 items-center gap-1 rounded-full border border-line-strong px-4 text-sm font-semibold text-ink transition-colors hover:bg-surface-hover disabled:opacity-40"
                  >
                    ‹ Previous
                  </button>
                  <span className="text-sm text-muted">
                    Page {data.page} of {data.total_pages}
                  </span>
                  <button
                    type="button"
                    onClick={() => gotoPage(data.page + 1)}
                    disabled={data.page >= data.total_pages}
                    className="inline-flex h-9 items-center gap-1 rounded-full border border-line-strong px-4 text-sm font-semibold text-ink transition-colors hover:bg-surface-hover disabled:opacity-40"
                  >
                    Next ›
                  </button>
                </nav>
              )}
            </>
          )}
        </>
      )}

      <div className="rounded-card border border-line bg-surface p-4">
        <h3 className="text-sm font-semibold text-ink">
          {data ? "Search the official job sites" : "Browse official job sites"}
        </h3>
        <p className="mt-1 text-xs text-muted">
          These open each platform's own search page in a new tab. Their listings are not shown here.
        </p>
        <ul className="mt-3 grid gap-2 sm:grid-cols-2">
          {(data?.links ?? []).map((link) => (
            <li key={link.id}>
              <a
                href={link.url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm text-ink transition-colors hover:border-line-strong hover:bg-surface-hover"
              >
                <span>
                  {link.name}
                  <span className="ml-2 text-xs text-faint">{link.region}</span>
                </span>
                <Icon name="external" className="h-4 w-4 text-muted" />
              </a>
            </li>
          ))}
          {!data && (
            <li className="text-xs text-muted sm:col-span-2">Run a search to get links for your keywords.</li>
          )}
        </ul>
      </div>
    </section>
  );
};
