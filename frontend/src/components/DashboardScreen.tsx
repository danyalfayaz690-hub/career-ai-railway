import React, { useState } from "react";
import { Icon } from "./Icon";
import { OFFICIAL_SOURCES, TOPICS } from "../content";
import { MIN_MESSAGE_CHARS } from "../config";

interface RecentConversation {
  conversation_id: number;
  title: string;
  updated_at: string;
}

interface DashboardScreenProps {
  onAsk: (text: string) => void;
  onOpenCareer: () => void;
  studentName?: string;
  recent?: RecentConversation[];
  onOpenConversation?: (conversationId: number) => void;
}

/** Human relative time for the recent list: "just now", "3h ago", "Dec 12". */
function relTime(iso: string): string | null {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return null;
  const seconds = (Date.now() - then) / 1000;
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86_400) return `${Math.floor(seconds / 3600)}h ago`;
  if (seconds < 604_800) return `${Math.floor(seconds / 86_400)}d ago`;
  return new Date(then).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export const DashboardScreen: React.FC<DashboardScreenProps> = ({
  onAsk,
  onOpenCareer,
  studentName,
  recent = [],
  onOpenConversation,
}) => {
  const [question, setQuestion] = useState("");
  const canAsk = question.trim().length >= MIN_MESSAGE_CHARS;
  const todayLabel = new Date().toLocaleDateString("en-GB", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!canAsk) return;
    onAsk(question.trim());
    setQuestion("");
  }

  return (
    <main className="screen-in scroll-quiet min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-md flex-col gap-6 px-4 pb-6 pt-5 lg:grid lg:max-w-7xl lg:grid-cols-2 lg:items-start lg:gap-x-10 lg:gap-y-6 lg:px-10 lg:pt-10">
        {studentName && (
          <section aria-label="Welcome" className="lg:col-span-2">
            <p className="inline-flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.16em] text-faint">
              <span className="h-0.5 w-5 rounded-full bg-gold-500" aria-hidden="true" />
              Student dashboard · {todayLabel}
            </p>
            <h1 className="marker mt-2.5 font-display text-2xl font-semibold tracking-tight text-ink">
              Welcome back, {studentName.split(" ")[0]}
            </h1>
            <p className="mt-3 text-sm text-muted">Your conversations and profile are private to your account.</p>
          </section>
        )}

        {recent.length > 0 && (
          <section aria-labelledby="recent-heading" className="lg:col-span-2">
            <h2 id="recent-heading" className="font-display text-lg font-semibold text-ink">Recent conversations</h2>
            {/* one hairline panel instead of a stack of bordered cards */}
            <ul className="mt-3 overflow-hidden rounded-card border border-line bg-surface">
              {recent.slice(0, 6).map((c, index) => {
                const when = relTime(c.updated_at);
                return (
                  <li key={c.conversation_id} className={index > 0 ? "border-t border-line" : ""}>
                    <button
                      type="button"
                      onClick={() => onOpenConversation?.(c.conversation_id)}
                      className="group flex w-full items-center gap-3 px-4 py-3 text-left text-sm text-ink transition-colors hover:bg-surface-hover"
                    >
                      <span className="min-w-0 flex-1 truncate">{c.title}</span>
                      {when && (
                        <span className="shrink-0 text-xs tabular-nums text-faint">{when}</span>
                      )}
                      <Icon
                        name="arrow"
                        className="h-4 w-4 shrink-0 text-faint transition-transform group-hover:translate-x-0.5"
                      />
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        )}

        <section aria-labelledby="ask-heading">
          <h2 id="ask-heading" className="font-display text-xl font-semibold text-ink">
            Ask about your career
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-muted">
            Degrees, admissions, roadmaps, skills, and CV advice from the University of Technology Nowshera.
          </p>

          <form onSubmit={submit} className="mt-4 flex items-center gap-2 rounded-full bg-sunken py-1.5 pl-4 pr-1.5">
            <Icon name="search" className="h-4 w-4 shrink-0 text-muted" />
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              maxLength={1500}
              placeholder="Ask about degrees, admissions, or CVs"
              aria-label="Ask the career assistant"
              className="min-w-0 flex-1 bg-transparent text-sm text-ink placeholder:text-faint focus:outline-none"
            />
            <button
              type="submit"
              disabled={!canAsk}
              aria-label="Send question"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-accent text-white transition-colors hover:bg-accent-hover disabled:bg-surface-hover disabled:text-faint"
            >
              <Icon name="arrow" className="h-4 w-4" />
            </button>
          </form>

          <button
            type="button"
            onClick={onOpenCareer}
            className="mt-3 flex h-11 w-full items-center justify-center gap-2 rounded-full bg-accent text-sm font-semibold text-white transition-colors hover:bg-accent-hover"
          >
            <Icon name="sparkle" className="h-4 w-4" />
            Open Career AI
          </button>

          <div className="scroll-quiet -mx-4 mt-4 flex gap-2 overflow-x-auto px-4 pb-1 lg:mx-0 lg:flex-wrap lg:overflow-visible lg:px-0">
            {TOPICS.slice(0, 6).map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => onAsk(t.prompt)}
                className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full border border-line-strong bg-surface px-3.5 text-xs font-semibold text-ink transition-colors hover:bg-surface-hover"
              >
                <span className="text-accent-text">
                  <Icon name={t.icon} className="h-3.5 w-3.5" />
                </span>
                {t.label}
              </button>
            ))}
          </div>
        </section>

        <section aria-labelledby="sources-heading">
          <div className="mb-3 flex items-baseline justify-between">
            <h2 id="sources-heading" className="font-display text-lg font-semibold text-ink">
              Official sources
            </h2>
            <span className="text-xs font-medium text-faint">{OFFICIAL_SOURCES.length} documents</span>
          </div>
          {/* same hairline-panel treatment as the recent list — one border, quiet rows */}
          <ul className="overflow-hidden rounded-card border border-line bg-surface">
            {OFFICIAL_SOURCES.map((s, index) => (
              <li key={s.id} className={index > 0 ? "border-t border-line" : ""}>
                <button
                  type="button"
                  onClick={() => onAsk(s.prompt)}
                  className="group flex w-full items-center gap-3 px-4 py-3.5 text-left transition-colors hover:bg-surface-hover"
                >
                  <Icon name={s.icon} className="h-[18px] w-[18px] shrink-0 text-accent-text" />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold text-ink">{s.title}</span>
                    <span className="mt-0.5 block text-xs leading-snug text-muted">{s.summary}</span>
                  </span>
                  <Icon
                    name="arrow"
                    className="h-4 w-4 shrink-0 text-faint transition-transform group-hover:translate-x-0.5"
                  />
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section
          aria-labelledby="confirm-heading"
          className="rounded-card border border-line border-l-[3px] border-l-gold-500 bg-sidebar p-4"
        >
          <h2 id="confirm-heading" className="text-sm font-semibold text-ink">
            Confirm dates before you apply
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-muted">
            The assistant shares what the university has published. Confirm admission dates, fees, and deadlines with
            the university directly.
          </p>
          <div className="mt-3 flex flex-col gap-2 text-xs text-ink">
            <a href="tel:+92923560301" className="flex items-center gap-2 font-medium text-accent-text">
              <Icon name="phone" className="h-3.5 w-3.5" /> (0923) 560301
            </a>
            <a href="mailto:info@uotnowshera.edu.pk" className="flex items-center gap-2 font-medium text-accent-text">
              <Icon name="mail" className="h-3.5 w-3.5" /> info@uotnowshera.edu.pk
            </a>
          </div>
        </section>
      </div>
    </main>
  );
};
