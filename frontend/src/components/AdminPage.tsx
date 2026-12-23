import { useCallback, useEffect, useState, type FormEvent } from "react";
import { API_BASE } from "../config";

type Stats = {
  total_students: number;
  registered_today: number;
  registered_last_7d: number;
  active_last_7d: number;
  logins_last_24h: number;
  students_ever_logged_in: number;
  total_conversations: number;
  total_messages: number;
  daily_registrations: { day: string; count: number }[];
  recent_logins: { full_name: string; registration_number: string; last_login: string }[];
};

const TOKEN_KEY = "career-admin-token";

function readStoredToken(): string {
  try {
    return sessionStorage.getItem(TOKEN_KEY) ?? "";
  } catch {
    return "";
  }
}

function storeToken(token: string): void {
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // sessionStorage can be blocked; the token simply won't persist
  }
}

function formatUtc(iso: string): string {
  return `${iso.replace("T", " ").slice(0, 16)} UTC`;
}

function StatCard({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <div className="rounded-card border border-line bg-app px-4 py-3">
      <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-faint">{label}</p>
      <p className="mt-1 font-display text-2xl font-semibold text-ink">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
    </div>
  );
}

export function AdminPage() {
  const [token, setToken] = useState(() => readStoredToken());
  const [input, setInput] = useState("");
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (adminToken: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/admin/stats`, {
        headers: { "X-Admin-Token": adminToken },
      });
      if (res.status === 503) {
        setStats(null);
        setError("Admin access is not configured yet. Set ADMIN_TOKEN in the Railway service variables.");
        return;
      }
      if (res.status === 401) {
        setStats(null);
        setError("Wrong admin token. Try again.");
        return;
      }
      if (!res.ok) {
        setStats(null);
        setError(`Could not load stats (HTTP ${res.status}). Is the backend running?`);
        return;
      }
      setStats((await res.json()) as Stats);
    } catch {
      setStats(null);
      setError("Network error — the backend could not be reached.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (token) void load(token);
  }, [token, load]);

  const unlock = (event: FormEvent) => {
    event.preventDefault();
    const next = input.trim();
    if (!next) return;
    storeToken(next);
    setInput("");
    setToken(next);
  };

  const lock = () => {
    storeToken("");
    setToken("");
    setStats(null);
    setError(null);
  };

  const maxDaily = Math.max(1, ...(stats?.daily_registrations.map((d) => d.count) ?? [1]));

  return (
    <main className="min-h-dvh bg-app px-4 py-10 text-ink">
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-5">
        <header className="flex items-center gap-4">
          <img src="/uot-logo.png" alt="" className="h-14 w-14 rounded-full object-contain" />
          <div>
            <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-faint">
              University of Technology Nowshera
            </p>
            <h1 className="font-display text-2xl font-semibold text-ink">Admin · Usage stats</h1>
          </div>
        </header>

        {!token && (
          <form
            onSubmit={unlock}
            className="rounded-card border border-line bg-surface p-6 shadow-lift"
          >
            <p className="text-sm text-muted">
              Enter the admin token (the <code className="rounded bg-sunken px-1">ADMIN_TOKEN</code>{" "}
              value from the backend service variables on Railway).
            </p>
            <div className="mt-4 flex flex-col gap-3 sm:flex-row">
              <input
                type="password"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Admin token"
                aria-label="Admin token"
                autoComplete="off"
                className="flex-1 rounded-lg border border-line bg-surface px-3.5 py-3 text-sm text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/25"
              />
              <button
                type="submit"
                className="rounded-full bg-accent px-6 py-3 text-sm font-semibold text-white shadow-lift"
              >
                Unlock
              </button>
            </div>
            {error && (
              <p role="alert" className="mt-3 text-sm text-red-700">
                {error}
              </p>
            )}
          </form>
        )}

        {token && (
          <section className="rounded-card border border-line bg-surface p-6 shadow-lift">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-display text-lg font-semibold text-ink">Overview</h2>
              <button
                type="button"
                onClick={lock}
                className="rounded-full border border-line bg-surface px-4 py-2 text-sm text-muted hover:text-ink"
              >
                Lock
              </button>
            </div>

            {error && (
              <p role="alert" className="mt-3 text-sm text-red-700">
                {error}
              </p>
            )}
            {loading && !stats && <p className="mt-4 text-sm text-muted">Loading stats…</p>}

            {stats && (
              <div className="mt-4 flex flex-col gap-5">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <StatCard label="Students" value={stats.total_students} hint="registered" />
                  <StatCard label="Today" value={stats.registered_today} hint="new sign-ups" />
                  <StatCard label="Last 7 days" value={stats.registered_last_7d} hint="registrations" />
                  <StatCard label="Active 7d" value={stats.active_last_7d} hint="used chat" />
                  <StatCard label="Logins 24h" value={stats.logins_last_24h} hint="successful" />
                  <StatCard
                    label="Ever logged in"
                    value={stats.students_ever_logged_in}
                    hint="students with last_login"
                  />
                  <StatCard label="Conversations" value={stats.total_conversations} />
                  <StatCard label="Messages" value={stats.total_messages} />
                </div>

                <div>
                  <h3 className="text-[11px] font-bold uppercase tracking-[0.14em] text-faint">
                    Registrations · last 14 days
                  </h3>
                  {stats.daily_registrations.length === 0 ? (
                    <p className="mt-2 text-sm text-muted">No registrations yet.</p>
                  ) : (
                    <ul className="mt-3 flex flex-col gap-1.5">
                      {[...stats.daily_registrations].reverse().map((d) => (
                        <li key={d.day} className="flex items-center gap-3 text-sm">
                          <span className="w-20 shrink-0 tabular-nums text-muted">{d.day.slice(5)}</span>
                          <span className="h-3.5 flex-1 overflow-hidden rounded-full bg-sunken">
                            <span
                              className="block h-full rounded-full bg-accent"
                              style={{ width: `${Math.max(6, (d.count / maxDaily) * 100)}%` }}
                            />
                          </span>
                          <span className="w-6 shrink-0 text-right font-semibold tabular-nums text-ink">
                            {d.count}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div>
                  <h3 className="text-[11px] font-bold uppercase tracking-[0.14em] text-faint">
                    Recent logins
                  </h3>
                  {stats.recent_logins.length === 0 ? (
                    <p className="mt-2 text-sm text-muted">No logins recorded yet.</p>
                  ) : (
                    <ul className="mt-3 flex flex-col divide-y divide-line">
                      {stats.recent_logins.map((s) => (
                        <li
                          key={s.registration_number}
                          className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2"
                        >
                          <span className="text-sm font-semibold text-ink">{s.full_name}</span>
                          <span className="text-sm text-muted">{s.registration_number}</span>
                          <span className="text-xs tabular-nums text-faint">
                            {formatUtc(s.last_login)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <p className="text-xs text-faint">
                  Times shown in UTC. “Active” counts students with chat activity in the window;
                  login history starts from the day this feature went live.
                </p>
              </div>
            )}
          </section>
        )}
      </div>
    </main>
  );
}
