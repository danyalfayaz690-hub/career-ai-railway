import { useCallback, useEffect, useState } from "react";
import { AccountScreen } from "./components/AccountScreen";
import { AdminPage } from "./components/AdminPage";
import { ForgotPasswordScreen, LoginScreen, SignupScreen, WelcomeScreen } from "./components/AuthScreens";
import { ChatInterface } from "./components/ChatInterface";
import { HelpDialog } from "./components/HelpDialog";
import { Icon } from "./components/Icon";
import { MobileNav, type MobileTab } from "./components/MobileNav";
import { DashboardScreen } from "./components/DashboardScreen";
import { OpportunitiesScreen } from "./components/OpportunitiesScreen";
import { Modal } from "./components/Modal";
import { ResumeReviewPanel } from "./components/ResumeReviewPanel";
import { Sidebar } from "./components/Sidebar";
import type { BackendStatus } from "./components/StatusBadge";
import { useChat } from "./hooks/useChat";
import { fetchHealth } from "./api";
import {
  clearToken,
  fetchMe,
  getToken,
  listConversations,
  onUnauthorized,
  saveToken,
  type ConversationSummary,
  type Student,
} from "./studentApi";

function readInitialDarkMode(): boolean {
  try {
    const saved = window.localStorage.getItem("career-theme");
    if (saved) return saved === "dark";
  } catch {
    // localStorage can be blocked (private mode / strict settings)
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
}

function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(() => window.matchMedia?.(query).matches ?? false);
  useEffect(() => {
    const mql = window.matchMedia(query);
    const onChange = () => setMatches(mql.matches);
    onChange();
    mql.addEventListener("change", onChange);
    return () => mql.removeEventListener("change", onChange);
  }, [query]);
  return matches;
}

const BACKEND_LABEL: Record<BackendStatus, string> = {
  checking: "Checking",
  ready: "Assistant ready",
  setup_needed: "Setup needed",
  offline: "Offline",
};

const MOBILE_TITLES: Record<MobileTab, string> = {
  dashboard: "Dashboard",
  career: "Career AI",
  opportunities: "Opportunities",
  profile: "Profile",
};

function MainApp({ student, onSignedOut }: { student: Student; onSignedOut: () => void }) {
  const chat = useChat();
  const [recent, setRecent] = useState<ConversationSummary[]>([]);
  const [backendStatus, setBackendStatus] = useState<BackendStatus>("checking");
  const [darkMode, setDarkMode] = useState<boolean>(readInitialDarkMode);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const [showCv, setShowCv] = useState(false);
  const [mobileTab, setMobileTab] = useState<MobileTab>("dashboard");
  const isDesktop = useMediaQuery("(min-width: 1024px)");

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
    try {
      window.localStorage.setItem("career-theme", darkMode ? "dark" : "light");
    } catch {
      // ignore storage errors
    }
  }, [darkMode]);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((data) => setBackendStatus(data.llm_configured ? "ready" : "setup_needed"))
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setBackendStatus("offline");
      });
    return () => controller.abort();
  }, []);

  // The drawer is a mobile pattern: close it on Escape, and whenever the layout becomes desktop.
  useEffect(() => {
    if (!sidebarOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSidebarOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [sidebarOpen]);

  useEffect(() => {
    if (isDesktop) setSidebarOpen(false);
  }, [isDesktop]);

  const refreshRecent = useCallback(() => {
    listConversations().then(setRecent).catch(() => {
      // The list is a convenience; the chat still works if it fails to load.
    });
  }, []);

  useEffect(() => {
    refreshRecent();
  }, [refreshRecent]);

  // Refresh the list whenever a reply finishes, so new conversations appear without a reload.
  useEffect(() => {
    if (!chat.loading) refreshRecent();
  }, [chat.loading, refreshRecent]);

  function openConversation(conversationId: number) {
    void chat.loadConversation(conversationId);
    setSidebarOpen(false);
    setMobileTab("career");
  }

  const closeSidebar = useCallback(() => setSidebarOpen(false), []);
  const closeHelp = useCallback(() => setShowHelp(false), []);
  const closeCv = useCallback(() => setShowCv(false), []);

  function handleNewChat() {
    chat.reset();
    setSidebarOpen(false);
    setMobileTab("career");
  }

  function handleTopic(prompt: string) {
    chat.send(prompt);
    setSidebarOpen(false);
    setMobileTab("career");
  }

  /** Sends a question from any tab and opens the Career AI conversation. */
  function askAi(text: string) {
    chat.send(text);
    setSidebarOpen(false);
    setMobileTab("career");
  }

  function openCv() {
    setSidebarOpen(false);
    setShowCv(true);
  }

  function openHelp() {
    setSidebarOpen(false);
    setShowHelp(true);
  }

  const showSidebar = !isDesktop || mobileTab === "career";

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-app text-ink">
      {/* keyboard users can jump past the nav to the screen content */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-accent focus:px-4 focus:py-2.5 focus:text-sm focus:font-semibold focus:text-white focus:shadow-lift"
      >
        Skip to content
      </a>
      {isDesktop && (
        <header className="flex h-16 shrink-0 items-center gap-8 border-b border-line bg-surface px-6">
          <div className="flex min-w-0 shrink-0 items-center gap-3">
            <span className="octagon flex h-9 w-9 shrink-0 items-center justify-center bg-white">
              <img src="/uot-logo.png" alt="" width={40} height={45} className="h-6 w-auto" />
            </span>
            <div className="min-w-0 leading-tight">
              <p className="font-display text-[15px] font-semibold text-ink">UOT Career AI</p>
              <p className="truncate text-xs text-muted">University of Technology Nowshera</p>
            </div>
          </div>

          <MobileNav tab={mobileTab} onChange={setMobileTab} variant="top" />

          <div className="ml-auto flex items-center gap-2">
            <span className="hidden items-center gap-2 rounded-full bg-sunken px-3 py-1 text-xs font-medium text-muted xl:inline-flex">
              <span
                className={`h-2 w-2 rounded-full ${
                  backendStatus === "ready" ? "bg-accent" : backendStatus === "offline" ? "bg-rose-600" : "bg-gold-500"
                }`}
                aria-hidden="true"
              />
              {BACKEND_LABEL[backendStatus]}
            </span>
            <button
              type="button"
              onClick={openHelp}
              aria-label="Help"
              className="flex h-9 w-9 items-center justify-center rounded-full text-muted transition-colors hover:bg-surface-hover hover:text-ink"
            >
              <Icon name="help" className="h-[18px] w-[18px]" />
            </button>
            <button
              type="button"
              onClick={() => setDarkMode((prev) => !prev)}
              aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
              className="flex h-9 w-9 items-center justify-center rounded-full text-muted transition-colors hover:bg-surface-hover hover:text-ink"
            >
              <Icon name={darkMode ? "sun" : "moon"} className="h-[18px] w-[18px]" />
            </button>
          </div>
        </header>
      )}

      <div className="flex min-h-0 flex-1">
        {showSidebar && (
          <Sidebar
            open={sidebarOpen}
            hidden={!isDesktop && !sidebarOpen}
            busy={chat.loading}
            darkMode={darkMode}
            backendStatus={backendStatus}
            onClose={closeSidebar}
            onNewChat={handleNewChat}
            onTopic={handleTopic}
            onReviewCv={openCv}
            onHelp={openHelp}
            onToggleDarkMode={() => setDarkMode((prev) => !prev)}
          />
        )}

        <div id="main-content" tabIndex={-1} className="flex min-w-0 flex-1 flex-col outline-none">
          {!isDesktop && (
            <header className="flex h-14 shrink-0 items-center justify-between gap-2 border-b border-line px-2">
              <button
                type="button"
                onClick={() => setSidebarOpen(true)}
                aria-label="Open menu"
                aria-expanded={sidebarOpen}
                aria-controls="app-sidebar"
                className="flex h-10 w-10 items-center justify-center rounded-full text-ink transition-colors hover:bg-surface-hover"
              >
                <Icon name="menu" className="h-5 w-5" />
              </button>
              <p className="truncate font-display text-[17px] font-semibold text-ink">{MOBILE_TITLES[mobileTab]}</p>
              {mobileTab === "career" ? (
                <button
                  type="button"
                  onClick={handleNewChat}
                  aria-label="New conversation"
                  className="flex h-10 w-10 items-center justify-center rounded-full text-ink transition-colors hover:bg-surface-hover"
                >
                  <Icon name="plus" className="h-5 w-5" />
                </button>
              ) : (
                <span className="h-10 w-10" aria-hidden="true" />
              )}
            </header>
          )}

          {mobileTab === "career" && (
            <ChatInterface
              messages={chat.messages}
              loading={chat.loading}
              error={chat.error}
              onSend={chat.send}
              onRegenerate={chat.regenerate}
              onStop={chat.stop}
              onReviewCv={openCv}
            />
          )}

          {mobileTab === "dashboard" && (
            <DashboardScreen
              onAsk={askAi}
              onOpenCareer={() => setMobileTab("career")}
              studentName={student.full_name}
              recent={recent}
              onOpenConversation={openConversation}
            />
          )}
          {mobileTab === "opportunities" && <OpportunitiesScreen onAsk={askAi} />}
          {mobileTab === "profile" && <AccountScreen student={student} onSignedOut={onSignedOut} />}

          {!isDesktop && <MobileNav tab={mobileTab} onChange={setMobileTab} />}
        </div>
      </div>

      {showHelp && <HelpDialog onClose={closeHelp} />}

      {showCv && (
        <Modal
          title="Review your CV or PDF"
          description="Get structured feedback on a resume or academic document."
          onClose={closeCv}
        >
          <ResumeReviewPanel disabled={chat.loading} onReviewComplete={chat.addReview} onClose={closeCv} />
        </Modal>
      )}
    </div>
  );
}

type Phase = "checking" | "guest" | "member";
type AuthView = "welcome" | "login" | "signup" | "forgot";

/**
 * Dismiss the boot splash that index.html painted before React mounted.
 * It holds for at least ~4.2 seconds (so the animation reads fully even on
 * fast connections), then fades through into the app; a load that took
 * longer than that fades as soon as it resolves.
 */
function dismissBootSplash(minHoldMs = 4200) {
  const splash = document.getElementById("boot-splash");
  if (!splash || splash.dataset.dismissing === "1") return;
  splash.dataset.dismissing = "1";
  const wait = Math.max(0, minHoldMs - performance.now());
  window.setTimeout(() => {
    splash.classList.add("boot-splash-out");
    window.setTimeout(() => splash.remove(), 520);
  }, wait);
}

function StudentApp() {
  const [phase, setPhase] = useState<Phase>(() => (getToken() ? "checking" : "guest"));
  const [student, setStudent] = useState<Student | null>(null);
  const [authView, setAuthView] = useState<AuthView>("welcome");
  const [notice, setNotice] = useState<string | null>(null);

  // Any rejected session (expired, revoked, or unverified account) sends the student back to sign-in.
  useEffect(() => {
    return onUnauthorized(() => {
      setStudent(null);
      setPhase("guest");
      setAuthView("login");
      setNotice("Your session has ended. Please sign in again.");
    });
  }, []);

  useEffect(() => {
    if (phase !== "checking") return;
    let cancelled = false;
    fetchMe()
      .then((data) => {
        if (cancelled) return;
        setStudent(data);
        setPhase("member");
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setPhase("guest");
        setAuthView("login");
        // A 401 has already cleared the token and shown the notice; keep the token only for network errors.
        if (getToken() && err instanceof Error) setNotice(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [phase]);

  // Once the first real state resolves (member or guest), hand off from the
  // static boot splash to the interface with a short cinematic fade.
  useEffect(() => {
    if (phase === "checking") return;
    dismissBootSplash();
  }, [phase]);

  function handleSignedIn(token: string, data: Student, remember: boolean) {
    saveToken(token, remember);
    setStudent(data);
    setNotice(null);
    setPhase("member");
  }

  function handleSignedOut() {
    clearToken();
    setStudent(null);
    setNotice(null);
    setAuthView("welcome");
    setPhase("guest");
  }

  if (phase === "checking") {
    return (
      <div className="flex h-dvh items-center justify-center bg-app text-muted">
        <p className="text-sm">Loading…</p>
      </div>
    );
  }

  if (phase === "member" && student) {
    return <MainApp student={student} onSignedOut={handleSignedOut} />;
  }

  if (authView === "login") {
    return (
      <LoginScreen
        notice={notice}
        onSignedIn={handleSignedIn}
        onNavigate={(view) => {
          setNotice(null);
          setAuthView(view);
        }}
      />
    );
  }
  if (authView === "signup") {
    return (
      <SignupScreen
        onSignedIn={handleSignedIn}
        onNavigate={(view) => {
          setNotice(null);
          setAuthView(view);
        }}
      />
    );
  }
  if (authView === "forgot") {
    return (
      <ForgotPasswordScreen
        onNavigate={(view, message) => {
          setNotice(message ?? null);
          setAuthView(view);
        }}
      />
    );
  }
  return (
    <WelcomeScreen
      onNavigate={(view) => {
        setNotice(null);
        setAuthView(view);
      }}
    />
  );
}

export default function App() {
  // Standalone operator dashboard at /admin — never linked from the student UI.
  // The boot splash only dismisses itself inside StudentApp, so clear it here
  // too (immediately: the cinematic hold belongs to the student experience).
  if (window.location.pathname.startsWith("/admin")) {
    dismissBootSplash(0);
    return <AdminPage />;
  }
  return <StudentApp />;
}
