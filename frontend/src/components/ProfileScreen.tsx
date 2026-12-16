import React from "react";
import { Icon, type IconName } from "./Icon";
import type { BackendStatus } from "./StatusBadge";

interface ProfileScreenProps {
  darkMode: boolean;
  backendStatus: BackendStatus;
  onToggleDarkMode: () => void;
  onReviewCv: () => void;
  onHelp: () => void;
  onNewChat: () => void;
}

const STATUS_TEXT: Record<BackendStatus, string> = {
  checking: "Checking the assistant",
  ready: "Assistant is ready",
  setup_needed: "Assistant needs setup",
  offline: "Assistant is offline",
};

interface RowProps {
  icon: IconName;
  label: string;
  hint?: string;
  onClick: () => void;
  trailing?: React.ReactNode;
}

const Row: React.FC<RowProps> = ({ icon, label, hint, onClick, trailing }) => (
  <button
    type="button"
    onClick={onClick}
    className="flex w-full items-center gap-3 px-4 py-3.5 text-left transition-colors hover:bg-surface-hover"
  >
    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-accent-text">
      <Icon name={icon} className="h-4 w-4" />
    </span>
    <span className="min-w-0 flex-1">
      <span className="block text-sm font-medium text-ink">{label}</span>
      {hint && <span className="block text-xs text-muted">{hint}</span>}
    </span>
    {trailing ?? <Icon name="arrow" className="h-4 w-4 text-faint" />}
  </button>
);

export const ProfileScreen: React.FC<ProfileScreenProps> = ({
  darkMode,
  backendStatus,
  onToggleDarkMode,
  onReviewCv,
  onHelp,
  onNewChat,
}) => (
  <div className="scroll-quiet min-h-0 flex-1 overflow-y-auto">
    <div className="mx-auto flex w-full max-w-md flex-col gap-5 px-4 pb-6 pt-5 lg:max-w-3xl lg:px-10 lg:pt-10">
      <section className="rounded-card border border-line bg-surface p-4 shadow-soft">
        <div className="flex items-center gap-3">
          <span className="octagon flex h-12 w-12 shrink-0 items-center justify-center bg-white">
            <img src="/uot-logo.png" alt="" width={40} height={45} className="h-8 w-auto" />
          </span>
          <div className="min-w-0">
            <p className="font-display text-base font-semibold text-ink">UOT Career AI</p>
            <p className="text-xs text-muted">University of Technology Nowshera</p>
          </div>
        </div>
        <p className="mt-3 text-sm leading-relaxed text-muted">
          For verified students. Your conversations are saved to your account and are visible only to you.
        </p>
        <p className="mt-3 inline-flex items-center gap-2 rounded-full bg-accent-soft px-3 py-1 text-xs font-semibold text-accent-text">
          <span className="h-1.5 w-1.5 rounded-full bg-accent" aria-hidden="true" />
          {STATUS_TEXT[backendStatus]}
        </p>
      </section>

      <section aria-label="Settings" className="overflow-hidden rounded-card border border-line bg-surface shadow-soft">
        <Row icon="file" label="Review CV or PDF" hint="Structured feedback on a document" onClick={onReviewCv} />
        <div className="h-px bg-line" />
        <Row icon="plus" label="New conversation" hint="Start a fresh chat" onClick={onNewChat} />
        <div className="h-px bg-line" />
        <Row icon="help" label="Help" hint="How the assistant works" onClick={onHelp} />
        <div className="h-px bg-line" />
        <Row
          icon={darkMode ? "sun" : "moon"}
          label="Dark mode"
          hint={darkMode ? "On" : "Off"}
          onClick={onToggleDarkMode}
          trailing={
            <span
              aria-hidden="true"
              className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors ${
                darkMode ? "bg-accent" : "bg-sunken"
              }`}
            >
              <span
                className={`h-5 w-5 rounded-full bg-white shadow transition-transform ${
                  darkMode ? "translate-x-5" : "translate-x-0.5"
                }`}
              />
            </span>
          }
        />
      </section>

      <p className="text-xs leading-relaxed text-faint">
        Messages are processed by a third-party AI provider. Please avoid sharing passwords or ID numbers, and confirm
        admission dates, fees, and deadlines with the university.
      </p>
    </div>
  </div>
);
