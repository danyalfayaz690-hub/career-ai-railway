import { useCallback, useEffect, useState, type FormEvent } from "react";
import { API_BASE } from "../config";
import { MessageContent } from "./MessageContent";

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

type Profile = {
  phone: string | null;
  city: string | null;
  country: string | null;
  date_of_birth: string | null;
  department: string | null;
  degree_program: string | null;
  current_semester: number | null;
  admission_year: number | null;
  expected_graduation_year: number | null;
  bio: string | null;
  skills: string | null;
  career_interests: string | null;
  github_url: string | null;
  linkedin_url: string | null;
  portfolio_url: string | null;
};

type StudentRow = {
  student_id: number;
  full_name: string;
  registration_number: string;
  email: string | null;
  account_status: string;
  verification_status: string;
  created_at: string;
  last_login: string | null;
  conversation_count: number;
  message_count: number;
  profile: Profile | null;
};

type Message = { role: "user" | "assistant"; content: string; created_at: string };

type Conversation = {
  conversation_id: number;
  title: string;
  created_at: string;
  updated_at: string;
  messages: Message[];
};

type History = {
  student: { student_id: number; full_name: string; registration_number: string };
  total_conversations: number;
  conversations: Conversation[];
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

function formatUtc(iso: string | null): string {
  if (!iso) return "—";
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

const PROFILE_LABELS: { key: keyof Profile; label: string }[] = [
  { key: "phone", label: "Phone" },
  { key: "city", label: "City" },
  { key: "country", label: "Country" },
  { key: "date_of_birth", label: "Date of birth" },
  { key: "department", label: "Department" },
  { key: "degree_program", label: "Degree program" },
  { key: "current_semester", label: "Semester" },
  { key: "admission_year", label: "Admission year" },
  { key: "expected_graduation_year", label: "Expected graduation" },
  { key: "skills", label: "Skills" },
  { key: "career_interests", label: "Career interests" },
  { key: "bio", label: "Bio" },
  { key: "github_url", label: "GitHub" },
  { key: "linkedin_url", label: "LinkedIn" },
  { key: "portfolio_url", label: "Portfolio" },
];

export function AdminPage() {
  const [token, setToken] = useState(() => readStoredToken());
  const [input, setInput] = useState("");
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [tab, setTab] = useState<"overview" | "students">("overview");
  const [students, setStudents] = useState<StudentRow[] | null>(null);
  const [studentsError, setStudentsError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [history, setHistory] = useState<History | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  const authHeaders = useCallback(
    (adminToken: string) => ({ "X-Admin-Token": adminToken }),
    [],
  );

  const load = useCallback(
    async (adminToken: string) => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(`${API_BASE}/api/admin/stats`, {
          headers: authHeaders(adminToken),
        });
        if (res.status === 503) {
          setStats(null);
          setError(
            "Admin access is not configured yet. Set ADMIN_TOKEN in the Railway service variables.",
          );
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
    },
    [authHeaders],
  );

  const loadStudents = useCallback(
    async (adminToken: string) => {
      setStudentsError(null);
      try {
        const res = await fetch(`${API_BASE}/api/admin/students`, {
          headers: authHeaders(adminToken),
        });
        if (!res.ok) {
          setStudentsError(`Could not load students (HTTP ${res.status}).`);
          return;
        }
        const body = (await res.json()) as { students: StudentRow[] };
        setStudents(body.students);
      } catch {
        setStudentsError("Network error — the backend could not be reached.");
      }
    },
    [authHeaders],
  );

  const loadHistory = useCallback(
    async (adminToken: string, studentId: number, offset = 0) => {
      setHistoryLoading(true);
      setHistoryError(null);
      try {
        const res = await fetch(
          `${API_BASE}/api/admin/students/${studentId}/messages?limit=50&offset=${offset}`,
          { headers: authHeaders(adminToken) },
        );
        if (!res.ok) {
          setHistoryError(`Could not load history (HTTP ${res.status}).`);
          return;
        }
        const body = (await res.json()) as History;
        setHistory((prev) =>
          offset === 0 || !prev
            ? body
            : { ...prev, conversations: [...prev.conversations, ...body.conversations] },
        );
      } catch {
        setHistoryError("Network error — the backend could not be reached.");
      } finally {
        setHistoryLoading(false);
      }
    },
    [authHeaders],
  );

  useEffect(() => {
    if (token) void load(token);
  }, [token, load]);

  useEffect(() => {
    if (token && tab === "students" && students === null) void loadStudents(token);
  }, [token, tab, students, loadStudents]);

  useEffect(() => {
    if (token && selectedId !== null) void loadHistory(token, selectedId);
  }, [token, selectedId, loadHistory]);

  const unlock = (event: FormEvent) => {
    event.preventDefault();
    const next = input.trim();
    if (!next) return;
    storeToken(next);
    setInput("");
    setToken(next);
    setStudents(null);
    setTab("overview");
  };

  const lock = () => {
    storeToken("");
    setToken("");
    setStats(null);
    setStudents(null);
    setHistory(null);
    setSelectedId(null);
    setTab("overview");
    setError(null);
  };

  const openStudent = (studentId: number) => {
    setHistory(null);
    setHistoryError(null);
    setActionMsg(null);
    setSelectedId(studentId);
  };

  useEffect(() => {
    setConfirmDeleteId(null);
  }, [selectedId]);

  const patchStudent = async (studentId: number, patch: Record<string, string>) => {
    if (!token || actionBusy) return;
    setActionBusy(true);
    setActionMsg(null);
    try {
      const res = await fetch(`${API_BASE}/api/admin/students/${studentId}`, {
        method: "PATCH",
        headers: authHeaders(token),
        body: JSON.stringify(patch),
      });
      if (!res.ok) {
        const body = (await res.json().catch(() => null)) as { detail?: string } | null;
        setActionMsg(`Update failed: ${body?.detail ?? `HTTP ${res.status}`}`);
        return;
      }
      setActionMsg("Account updated.");
      await loadStudents(token);
    } catch {
      setActionMsg("Network error — the backend could not be reached.");
    } finally {
      setActionBusy(false);
    }
  };

  const deleteStudent = async (studentId: number) => {
    if (!token || actionBusy) return;
    if (confirmDeleteId !== studentId) {
      setConfirmDeleteId(studentId);
      return;
    }
    setActionBusy(true);
    setActionMsg(null);
    try {
      const res = await fetch(`${API_BASE}/api/admin/students/${studentId}`, {
        method: "DELETE",
        headers: authHeaders(token),
      });
      if (!res.ok) {
        const body = (await res.json().catch(() => null)) as { detail?: string } | null;
        setActionMsg(`Delete failed: ${body?.detail ?? `HTTP ${res.status}`}`);
        return;
      }
      setSelectedId(null);
      setHistory(null);
      setConfirmDeleteId(null);
      setStudents(null); // the tab effect refetches the list without the deleted student
      void load(token); // refresh overview counts for the next visit
      setActionMsg("Account permanently deleted.");
    } catch {
      setActionMsg("Network error — the backend could not be reached.");
    } finally {
      setActionBusy(false);
    }
  };

  const maxDaily = Math.max(1, ...(stats?.daily_registrations.map((d) => d.count) ?? [1]));
  const selected = students?.find((s) => s.student_id === selectedId) ?? null;
  const filtered = (students ?? []).filter((s) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return `${s.full_name} ${s.registration_number} ${s.email ?? ""}`
      .toLowerCase()
      .includes(q);
  });

  const tabButton = (id: "overview" | "students", label: string) => (
    <button
      type="button"
      onClick={() => setTab(id)}
      aria-current={tab === id ? "page" : undefined}
      className={`rounded-full px-4 py-2 text-sm font-semibold ${
        tab === id
          ? "bg-accent text-white shadow-lift"
          : "border border-line bg-surface text-muted hover:text-ink"
      }`}
    >
      {label}
    </button>
  );

  return (
    <main className="min-h-dvh bg-app px-4 py-10 text-ink">
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-5">
        <header className="flex items-center gap-4">
          <img src="/uot-logo.png" alt="" className="h-14 w-14 rounded-full object-contain" />
          <div className="min-w-0">
            <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-faint">
              University of Technology Nowshera
            </p>
            <h1 className="font-display text-2xl font-semibold text-ink">Admin · Usage stats</h1>
          </div>
        </header>

        {!token && (
          <form onSubmit={unlock} className="rounded-card border border-line bg-surface p-6 shadow-lift">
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
              <div className="flex gap-2">
                {tabButton("overview", "Overview")}
                {tabButton("students", "Students")}
              </div>
              <button
                type="button"
                onClick={lock}
                className="rounded-full border border-line bg-surface px-4 py-2 text-sm text-muted hover:text-ink"
              >
                Lock
              </button>
            </div>

            {error && tab === "overview" && (
              <p role="alert" className="mt-3 text-sm text-red-700">
                {error}
              </p>
            )}

            {tab === "overview" && (
              <div className="mt-4 flex flex-col gap-5">
                {loading && !stats && <p className="text-sm text-muted">Loading stats…</p>}
                {stats && (
                  <>
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <StatCard label="Students" value={stats.total_students} hint="registered" />
                      <StatCard label="Today" value={stats.registered_today} hint="new sign-ups" />
                      <StatCard
                        label="Last 7 days"
                        value={stats.registered_last_7d}
                        hint="registrations"
                      />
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
                      <h2 className="text-[11px] font-bold uppercase tracking-[0.14em] text-faint">
                        Registrations · last 14 days
                      </h2>
                      {stats.daily_registrations.length === 0 ? (
                        <p className="mt-2 text-sm text-muted">No registrations yet.</p>
                      ) : (
                        <ul className="mt-3 flex flex-col gap-1.5">
                          {[...stats.daily_registrations].reverse().map((d) => (
                            <li key={d.day} className="flex items-center gap-3 text-sm">
                              <span className="w-20 shrink-0 tabular-nums text-muted">
                                {d.day.slice(5)}
                              </span>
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
                      <h2 className="text-[11px] font-bold uppercase tracking-[0.14em] text-faint">
                        Recent logins
                      </h2>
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
                  </>
                )}
              </div>
            )}

            {tab === "students" && (
              <div className="mt-4 flex flex-col gap-4">
                {studentsError && (
                  <p role="alert" className="text-sm text-red-700">
                    {studentsError}
                  </p>
                )}
                {students === null && !studentsError && (
                  <p className="text-sm text-muted">Loading students…</p>
                )}

                {students !== null && selected === null && (
                  <>
                    {actionMsg && (
                      <p role="status" className="text-sm text-muted">
                        {actionMsg}
                      </p>
                    )}
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <h2 className="font-display text-lg font-semibold text-ink">
                        All students ({filtered.length})
                      </h2>
                      <input
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                        placeholder="Search name, reg #, email…"
                        aria-label="Search students"
                        className="w-full rounded-lg border border-line bg-app px-3.5 py-2.5 text-sm text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/25 sm:w-72"
                      />
                    </div>
                    {filtered.length === 0 ? (
                      <p className="text-sm text-muted">No students match that search.</p>
                    ) : (
                      <ul className="flex flex-col divide-y divide-line">
                        {filtered.map((s) => (
                          <li key={s.student_id}>
                            <button
                              type="button"
                              onClick={() => openStudent(s.student_id)}
                              className="flex w-full flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-1 py-3 text-left hover:bg-app"
                            >
                              <span className="font-semibold text-ink">{s.full_name}</span>
                              <span className="text-sm text-muted">{s.registration_number}</span>
                              <span className="text-sm text-muted">{s.email ?? "—"}</span>
                              <span className="text-xs text-faint">
                                {s.profile?.department ?? "—"} · {s.message_count} msgs · last
                                login {formatUtc(s.last_login)}
                              </span>
                              <span className="text-accent-text text-sm font-semibold">
                                View history →
                              </span>
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                )}

                {selected !== null && (
                  <div className="flex flex-col gap-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedId(null);
                          setHistory(null);
                        }}
                        className="rounded-full border border-line bg-surface px-4 py-2 text-sm text-muted hover:text-ink"
                      >
                        ← All students
                      </button>
                      <h2 className="font-display text-lg font-semibold text-ink">
                        {selected.full_name}{" "}
                        <span className="text-sm font-normal text-muted">
                          {selected.registration_number}
                        </span>
                      </h2>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[11px] font-bold uppercase tracking-[0.14em] text-faint">
                        Actions
                      </span>
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() =>
                          patchStudent(selected.student_id, {
                            account_status:
                              selected.account_status === "active" ? "disabled" : "active",
                          })
                        }
                        className="rounded-full border border-line bg-surface px-4 py-2 text-sm font-semibold text-ink hover:bg-app disabled:opacity-60"
                      >
                        {selected.account_status === "active"
                          ? "Block account"
                          : "Unblock account"}
                      </button>
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() =>
                          patchStudent(selected.student_id, {
                            verification_status:
                              selected.verification_status === "verified"
                                ? "rejected"
                                : "verified",
                          })
                        }
                        className="rounded-full border border-line bg-surface px-4 py-2 text-sm font-semibold text-ink hover:bg-app disabled:opacity-60"
                      >
                        {selected.verification_status === "verified"
                          ? "Reject student"
                          : "Verify student"}
                      </button>
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() => deleteStudent(selected.student_id)}
                        className={
                          confirmDeleteId === selected.student_id
                            ? "rounded-full bg-red-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
                            : "rounded-full border border-red-300 bg-surface px-4 py-2 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:opacity-60"
                        }
                      >
                        {confirmDeleteId === selected.student_id
                          ? "Click again — permanently delete"
                          : "Delete account"}
                      </button>
                      <span className="text-xs text-faint">
                        {selected.account_status === "disabled"
                          ? "Blocked students cannot sign in."
                          : selected.verification_status !== "verified"
                            ? "Unverified students cannot sign in."
                            : ""}
                      </span>
                    </div>
                    {actionMsg && (
                      <p role="status" className="text-sm text-muted">
                        {actionMsg}
                      </p>
                    )}

                    <div className="rounded-xl border border-line bg-app p-4">
                      <h3 className="text-[11px] font-bold uppercase tracking-[0.14em] text-faint">
                        Form &amp; profile information
                      </h3>
                      <dl className="mt-3 grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2">
                        <div className="flex justify-between gap-3 text-sm">
                          <dt className="text-muted">Email</dt>
                          <dd className="text-ink">{selected.email ?? "—"}</dd>
                        </div>
                        <div className="flex justify-between gap-3 text-sm">
                          <dt className="text-muted">Registered</dt>
                          <dd className="tabular-nums text-ink">
                            {formatUtc(selected.created_at)}
                          </dd>
                        </div>
                        <div className="flex justify-between gap-3 text-sm">
                          <dt className="text-muted">Last login</dt>
                          <dd className="tabular-nums text-ink">
                            {formatUtc(selected.last_login)}
                          </dd>
                        </div>
                        <div className="flex justify-between gap-3 text-sm">
                          <dt className="text-muted">Account</dt>
                          <dd className="text-ink">
                            {selected.account_status} · {selected.verification_status}
                          </dd>
                        </div>
                        {PROFILE_LABELS.map(({ key, label }) => {
                          const value = selected.profile?.[key];
                          if (value === null || value === undefined || value === "") return null;
                          return (
                            <div key={key} className="flex justify-between gap-3 text-sm">
                              <dt className="shrink-0 text-muted">{label}</dt>
                              <dd className="break-words text-right text-ink">{String(value)}</dd>
                            </div>
                          );
                        })}
                      </dl>
                    </div>

                    <div className="rounded-xl border border-line bg-app p-4">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <h3 className="text-[11px] font-bold uppercase tracking-[0.14em] text-faint">
                          Message history · {selected.message_count} messages
                        </h3>
                        <span className="text-xs text-faint">stored permanently</span>
                      </div>

                      {historyError && (
                        <p role="alert" className="mt-3 text-sm text-red-700">
                          {historyError}
                        </p>
                      )}
                      {history === null && !historyError && (
                        <p className="mt-3 text-sm text-muted">Loading history…</p>
                      )}

                      {history && history.conversations.length === 0 && (
                        <p className="mt-3 text-sm text-muted">No conversations yet.</p>
                      )}

                      {history && history.conversations.length > 0 && (
                        <div className="mt-3 flex flex-col gap-4">
                          {history.conversations.map((c) => (
                            <article key={c.conversation_id} className="flex flex-col gap-2">
                              <h4 className="text-sm font-semibold text-ink">
                                {c.title}
                                <span className="ml-2 text-xs font-normal text-faint">
                                  {formatUtc(c.created_at)}
                                </span>
                              </h4>
                              <ul className="flex flex-col gap-4">
                                {c.messages.map((m, i) => (
                                  <li key={i} className="flex flex-col gap-1">
                                    <div className="flex items-baseline justify-between gap-3">
                                      <span
                                        className={`text-[10px] font-bold uppercase tracking-wider ${
                                          m.role === "user" ? "text-accent-text" : "text-faint"
                                        }`}
                                      >
                                        {m.role === "user" ? "Student" : "AI counsellor"}
                                      </span>
                                      <span className="text-[10px] tabular-nums text-faint">
                                        {formatUtc(m.created_at)}
                                      </span>
                                    </div>
                                    {m.role === "user" ? (
                                      <div className="flex justify-end">
                                        <p className="max-w-[90%] whitespace-pre-wrap break-words rounded-3xl bg-bubble px-4 py-2.5 text-sm leading-relaxed text-white">
                                          {m.content}
                                        </p>
                                      </div>
                                    ) : (
                                      <div className="flex gap-2.5">
                                        <img
                                          src="/uot-logo.png"
                                          alt=""
                                          className="mt-0.5 h-7 w-7 shrink-0 rounded-full object-contain"
                                        />
                                        <div className="min-w-0 flex-1 text-sm leading-relaxed text-ink">
                                          <MessageContent content={m.content} />
                                        </div>
                                      </div>
                                    )}
                                  </li>
                                ))}
                              </ul>
                            </article>
                          ))}

                          {history.conversations.length < history.total_conversations && (
                            <button
                              type="button"
                              disabled={historyLoading}
                              onClick={() =>
                                token && selectedId !== null &&
                                loadHistory(token, selectedId, history.conversations.length)
                              }
                              className="self-center rounded-full border border-line bg-surface px-5 py-2.5 text-sm font-semibold text-muted hover:text-ink disabled:opacity-60"
                            >
                              {historyLoading
                                ? "Loading…"
                                : `Load older conversations (${
                                    history.total_conversations - history.conversations.length
                                  } left)`}
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </section>
        )}
      </div>
    </main>
  );
}
