import React, { useEffect, useMemo, useState } from "react";
import { Icon } from "./Icon";
import { FRESHNESS_LABEL, searchJobs, type JobListing, type JobSearchResponse } from "../jobsApi";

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

type CategoryId = "all" | "internship" | "entry" | "full" | "part" | "remote" | "hybrid" | "freelance";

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

const ENTRY_WORDS = /\b(junior|entry|graduate|trainee|fresher|fresh|associate)\b/i;
const PAGE_SIZE = 10;

function matchesCategory(job: JobListing, category: CategoryId): boolean {
  switch (category) {
    case "all":
      return true;
    case "internship":
      return job.employment_type === "Internship";
    case "entry":
      return ENTRY_WORDS.test(job.title) || job.employment_type === "Internship";
    case "full":
      return job.employment_type === "Full-time";
    case "part":
      return job.employment_type === "Part-time";
    case "freelance":
      return job.employment_type === "Freelance / Contract";
    case "remote":
      return job.work_mode === "Remote";
    case "hybrid":
      return job.work_mode === "Hybrid";
  }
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

export const JobsPanel: React.FC = () => {
  const [keywords, setKeywords] = useState("");
  const [location, setLocation] = useState("Pakistan");
  const [submitted, setSubmitted] = useState<{ keywords: string; location: string } | null>(null);
  const [data, setData] = useState<JobSearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [category, setCategory] = useState<CategoryId>("all");
  const [visible, setVisible] = useState(PAGE_SIZE);

  useEffect(() => {
    if (!submitted) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    searchJobs(submitted.keywords, submitted.location, controller.signal)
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
  }, [submitted]);

  const filtered = useMemo(
    () => (data ? data.jobs.filter((job) => matchesCategory(job, category)) : []),
    [data, category],
  );

  function runSearch(term: string) {
    const trimmed = term.trim();
    if (trimmed.length === 0 && location.trim().length === 0) return;
    setKeywords(trimmed);
    setVisible(PAGE_SIZE);
    setCategory("all");
    setSubmitted({ keywords: trimmed, location: location.trim() || "Pakistan" });
  }

  return (
    <section aria-labelledby="live-jobs-heading" className="flex flex-col gap-4">
      <div>
        <h2 id="live-jobs-heading" className="font-display text-xl font-semibold text-ink">
          Live jobs & opportunities
        </h2>
        <p className="mt-1 text-sm leading-relaxed text-muted">
          Listings come from official job APIs. We never invent jobs. Each listing names its source. Search links open
          the platform's own search page.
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
          {data.warnings.length > 0 && (
            <ul className="flex flex-col gap-1 text-xs text-muted">
              {data.warnings.map((warning) => (
                <li key={warning}>• {warning}</li>
              ))}
            </ul>
          )}

          <div className="flex flex-wrap gap-2" aria-label="Filter by category">
            {CATEGORIES.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setCategory(item.id);
                  setVisible(PAGE_SIZE);
                }}
                aria-pressed={category === item.id}
                className={`rounded-full px-3 py-1.5 text-xs font-semibold transition-colors ${
                  category === item.id ? "bg-accent text-white" : "bg-sunken text-muted hover:text-ink"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>

          {data.jobs.length === 0 ? (
            <div className="rounded-card border border-dashed border-line-strong bg-surface p-5 text-sm text-muted">
              No listings from the connected job APIs for this search. Try other keywords, or use the search links below.
            </div>
          ) : filtered.length === 0 ? (
            <p className="text-sm text-muted">No listings in this category. Choose another filter.</p>
          ) : (
            <>
              <ul className="grid gap-3 lg:grid-cols-2">
                {filtered.slice(0, visible).map((job) => (
                  <JobCard key={job.id} job={job} />
                ))}
              </ul>
              {visible < filtered.length && (
                <button
                  type="button"
                  onClick={() => setVisible((v) => v + PAGE_SIZE)}
                  className="self-center rounded-full border border-line-strong px-5 py-2 text-sm font-semibold text-ink transition-colors hover:bg-surface-hover"
                >
                  Show more
                </button>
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
