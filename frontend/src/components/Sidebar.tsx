import React from "react";
import { Icon } from "./Icon";
import { BackendStatus, StatusBadge } from "./StatusBadge";
import { TOPICS } from "../content";

interface SidebarProps {
  open: boolean;
  /** true while the drawer is hidden on a small screen, so its controls leave the tab order */
  hidden: boolean;
  busy: boolean;
  darkMode: boolean;
  backendStatus: BackendStatus;
  onClose: () => void;
  onNewChat: () => void;
  onTopic: (prompt: string) => void;
  onReviewCv: () => void;
  onHelp: () => void;
  onToggleDarkMode: () => void;
}

const itemClass =
  "flex w-full items-center gap-3 rounded-xl px-3 py-2 text-left text-sm text-ink transition-colors hover:bg-surface-hover disabled:opacity-50 disabled:hover:bg-transparent";

export const Sidebar: React.FC<SidebarProps> = ({
  open,
  hidden,
  busy,
  darkMode,
  backendStatus,
  onClose,
  onNewChat,
  onTopic,
  onReviewCv,
  onHelp,
  onToggleDarkMode,
}) => (
  <>
    {open && (
      <div
        className="fade-in fixed inset-0 z-30 bg-scrim lg:hidden"
        onClick={onClose}
        aria-hidden="true"
      />
    )}

    <aside
      id="app-sidebar"
      aria-label="Navigation"
      inert={hidden}
      className={`fixed inset-y-0 left-0 z-40 flex w-72 shrink-0 flex-col border-r border-line bg-sidebar transition-transform duration-200 ease-out lg:static lg:z-auto lg:translate-x-0 ${
        open ? "translate-x-0" : "-translate-x-full"
      }`}
    >
      <div className="flex items-center justify-between gap-3 px-4 pb-3 pt-4">
        <div className="flex min-w-0 items-center gap-3">
          <span className="octagon flex h-10 w-10 shrink-0 items-center justify-center bg-white">
            <img
              src="/uot-logo.png"
              alt="University of Technology Nowshera crest"
              width={40}
              height={45}
              className="h-8 w-auto"
            />
          </span>
          <div className="min-w-0 leading-tight">
            <p className="truncate font-display text-[15px] font-semibold text-ink">Career Counselling</p>
            <p className="truncate text-xs text-muted">University of Technology Nowshera</p>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close menu"
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-muted hover:bg-surface-hover hover:text-ink lg:hidden"
        >
          <Icon name="close" />
        </button>
      </div>

      <div className="px-3 pb-2">
        <button
          type="button"
          onClick={onNewChat}
          className="flex w-full items-center gap-2.5 rounded-xl border border-line-strong bg-surface px-3 py-2.5 text-sm font-medium text-ink shadow-soft transition-colors hover:bg-surface-hover"
        >
          <span className="text-accent-text">
            <Icon name="plus" className="h-[18px] w-[18px]" />
          </span>
          New conversation
        </button>
      </div>

      <nav aria-label="Guidance" className="scroll-quiet min-h-0 flex-1 overflow-y-auto px-3 pb-3 pt-2">
        <h2 className="px-3 pb-1.5 pt-2 text-[11px] font-semibold uppercase tracking-wider text-faint">
          Guidance topics
        </h2>
        <ul className="space-y-0.5">
          {TOPICS.map((topic) => (
            <li key={topic.id}>
              <button type="button" disabled={busy} onClick={() => onTopic(topic.prompt)} className={itemClass}>
                <span className="text-accent-text">
                  <Icon name={topic.icon} className="h-[18px] w-[18px]" />
                </span>
                {topic.label}
              </button>
            </li>
          ))}
        </ul>

        <h2 className="px-3 pb-1.5 pt-5 text-[11px] font-semibold uppercase tracking-wider text-faint">Tools</h2>
        <button type="button" onClick={onReviewCv} className={itemClass}>
          <span className="text-accent-text">
            <Icon name="file" className="h-[18px] w-[18px]" />
          </span>
          Review CV / PDF
        </button>
      </nav>

      <div className="flex items-center justify-between gap-2 border-t border-line px-4 py-3">
        <StatusBadge status={backendStatus} />
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onHelp}
            aria-label="Help and information"
            title="Help and information"
            className="flex h-9 w-9 items-center justify-center rounded-full text-muted transition-colors hover:bg-surface-hover hover:text-ink"
          >
            <Icon name="help" className="h-[18px] w-[18px]" />
          </button>
          <button
            type="button"
            onClick={onToggleDarkMode}
            aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
            title={darkMode ? "Light mode" : "Dark mode"}
            className="flex h-9 w-9 items-center justify-center rounded-full text-muted transition-colors hover:bg-surface-hover hover:text-ink"
          >
            <Icon name={darkMode ? "sun" : "moon"} className="h-[18px] w-[18px]" />
          </button>
        </div>
      </div>
    </aside>
  </>
);
