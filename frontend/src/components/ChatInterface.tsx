import React, { useEffect, useRef, useState } from "react";
import { Composer } from "./Composer";
import { Icon } from "./Icon";
import { MessageContent } from "./MessageContent";
import type { Message } from "../hooks/useChat";
import { SUGGESTIONS, TOPICS, describeSource } from "../content";

interface ChatInterfaceProps {
  messages: Message[];
  loading: boolean;
  error: string | null;
  onSend: (text: string) => boolean;
  onRegenerate: () => void;
  onStop: () => void;
  onReviewCv: () => void;
}

const Crest: React.FC<{ size?: "sm" | "lg" }> = ({ size = "sm" }) => (
  <span
    className={`octagon flex shrink-0 items-center justify-center bg-white ${
      size === "lg" ? "h-14 w-14" : "h-8 w-8"
    }`}
  >
    <img
      src="/uot-logo.png"
      alt=""
      width={40}
      height={45}
      className={size === "lg" ? "h-11 w-auto" : "h-6 w-auto"}
    />
  </span>
);

/** Readable citations: document names with a gold badge only where the source is verified. */
const SourceList: React.FC<{ sources: string[] }> = ({ sources }) => (
  <div className="mt-4" aria-label="Sources">
    <p className="mb-2 text-xs font-semibold text-muted">Sources</p>
    <ul className="flex flex-wrap gap-2">
      {sources.map((file) => {
        const info = describeSource(file);
        return (
          <li key={file} className="max-w-full">
            <span className="inline-flex max-w-full items-center gap-2 rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs leading-snug text-ink">
              {info.verified && (
                <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-gold-500 px-1.5 py-px text-[10px] font-semibold text-steel-900">
                  <Icon name="check" className="h-2.5 w-2.5" />
                  Verified
                </span>
              )}
              <span className="min-w-0 break-words">{info.title}</span>
            </span>
          </li>
        );
      })}
    </ul>
  </div>
);

const actionClass =
  "inline-flex h-8 items-center gap-1.5 rounded-lg px-2 text-xs font-medium text-muted transition-colors hover:bg-surface-hover hover:text-ink";

export const ChatInterface: React.FC<ChatInterfaceProps> = ({
  messages,
  loading,
  error,
  onSend,
  onRegenerate,
  onStop,
  onReviewCv,
}) => {
  const [input, setInput] = useState("");
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const copyTimer = useRef<number | undefined>(undefined);

  const isEmpty = messages.length === 0;
  const last = messages[messages.length - 1];
  const canRegenerate = !loading && last?.role === "assistant" && !last.fromReview;
  const canRetry = !loading && !!error && last?.role === "user" && !last.fromReview;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, loading, error]);

  useEffect(() => {
    if (isEmpty) setInput("");
  }, [isEmpty]);

  useEffect(() => () => window.clearTimeout(copyTimer.current), []);

  function submit() {
    if (onSend(input)) setInput("");
  }

  function startWith(text: string) {
    onSend(text);
  }

  async function handleCopy(text: string, idx: number) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedIndex(idx);
      window.clearTimeout(copyTimer.current);
      copyTimer.current = window.setTimeout(() => setCopiedIndex(null), 1800);
    } catch {
      // Clipboard API may be unavailable in restricted contexts
    }
  }

  const composer = (
    <Composer
      value={input}
      loading={loading}
      autoFocus={isEmpty}
      onChange={setInput}
      onSubmit={submit}
      onStop={onStop}
      onReviewCv={onReviewCv}
    />
  );

  if (isEmpty) {
    return (
      <main className="scroll-quiet min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col justify-center px-4 py-10 sm:px-6">
          <div className="msg-in flex flex-col items-center text-center">
            <Crest size="lg" />
            <p className="mt-5 inline-flex items-center gap-2 rounded-full border border-accent-line bg-accent-soft px-3 py-1 text-xs font-medium text-accent-text">
              <span className="h-1.5 w-1.5 rounded-full bg-gold-500" aria-hidden="true" />
              For verified students · your conversations are private to your account
            </p>
            <h1 className="mt-4 font-display text-[1.75rem] font-semibold leading-tight tracking-tight text-ink sm:text-[2rem]">
              How can I help with your career today?
            </h1>
            <p className="mt-3 max-w-xl text-base leading-relaxed text-muted">
              Career counselling from the University of Technology Nowshera for students, graduates, and anyone
              exploring their next step.
            </p>
          </div>

          <div className="msg-in mt-8">{composer}</div>

          <section aria-label="Suggested questions" className="msg-in mt-6">
            <h2 className="mb-2.5 flex items-baseline justify-between text-sm font-semibold text-ink">
              Suggested questions
              <span className="text-xs font-medium text-faint">{SUGGESTIONS.length} ideas</span>
            </h2>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s.text}
                  type="button"
                  onClick={() => startWith(s.text)}
                  className="group flex items-center gap-3 rounded-card border border-line bg-surface p-3.5 text-left text-sm leading-relaxed text-ink shadow-soft transition-[border-color,box-shadow] hover:border-line-strong hover:shadow-lift"
                >
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-accent-text">
                    <Icon name={s.icon} className="h-[18px] w-[18px]" />
                  </span>
                  <span className="min-w-0 flex-1">{s.text}</span>
                  <span className="shrink-0 text-faint transition-colors group-hover:text-accent-text" aria-hidden="true">
                    <Icon name="arrow" className="h-4 w-4" />
                  </span>
                </button>
              ))}
            </div>
          </section>

          {/* On large screens the same topics live in the sidebar. */}
          <section aria-label="Guidance topics" className="mt-6 lg:hidden">
            <p className="mb-2.5 text-sm font-semibold text-ink">Or explore a topic</p>
            <div className="scroll-quiet -mx-4 flex gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:px-0">
              {TOPICS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => startWith(t.prompt)}
                  className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full border border-line-strong bg-surface px-3.5 text-xs font-semibold text-ink transition-colors hover:border-accent-line hover:bg-surface-hover"
                >
                  <span className="text-accent-text">
                    <Icon name={t.icon} className="h-3.5 w-3.5" />
                  </span>
                  {t.label}
                </button>
              ))}
            </div>
          </section>

          <p className="mt-8 text-center text-xs leading-relaxed text-faint">
            Your conversations are saved to your account and visible only to you. Messages are processed by a third-party AI provider, so please avoid
            sharing passwords or ID numbers. Always confirm admission dates, fees, and deadlines with the
            university.
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="flex min-h-0 flex-1 flex-col">
      <div className="scroll-quiet min-h-0 flex-1 overflow-y-auto">
        <div
          role="log"
          aria-live="polite"
          aria-label="Career counselling conversation"
          className="mx-auto w-full max-w-3xl space-y-8 px-4 py-8 sm:px-6"
        >
          {messages.map((msg, idx) =>
            msg.role === "user" ? (
              <div key={idx} className="msg-in flex justify-end">
                <p className="max-w-[85%] whitespace-pre-wrap rounded-3xl bg-bubble px-4 py-2.5 text-base leading-relaxed text-white">
                  {msg.content}
                </p>
              </div>
            ) : (
              <article key={idx} className="msg-in flex gap-3 sm:gap-4">
                <div className="pt-0.5">
                  <Crest />
                </div>
                <div className="min-w-0 flex-1">
                  <MessageContent content={msg.content} />

                  {msg.sources && msg.sources.length > 0 && <SourceList sources={msg.sources} />}

                  <div className="-ml-2 mt-2 flex items-center gap-0.5">
                    <button type="button" onClick={() => void handleCopy(msg.content, idx)} className={actionClass}>
                      <Icon name={copiedIndex === idx ? "check" : "copy"} className="h-3.5 w-3.5" />
                      {copiedIndex === idx ? "Copied" : "Copy"}
                    </button>
                    {canRegenerate && idx === messages.length - 1 && (
                      <button type="button" onClick={onRegenerate} className={actionClass}>
                        <Icon name="refresh" className="h-3.5 w-3.5" />
                        Regenerate
                      </button>
                    )}
                  </div>
                </div>
              </article>
            )
          )}

          {loading && (
            <div className="msg-in flex items-center gap-3 sm:gap-4" role="status">
              <Crest />
              <div className="flex items-center gap-2.5 text-sm text-muted">
                <span className="flex items-center gap-1" aria-hidden="true">
                  <span className="think-dot" />
                  <span className="think-dot" />
                  <span className="think-dot" />
                </span>
                Thinking…
              </div>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="msg-in flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-900/70 dark:bg-rose-950/40 dark:text-rose-200"
            >
              <span>{error}</span>
              {canRetry && (
                <button
                  type="button"
                  onClick={onRegenerate}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-current/30 px-2.5 py-1 text-xs font-semibold transition-colors hover:bg-rose-100 dark:hover:bg-rose-900/40"
                >
                  <Icon name="refresh" className="h-3.5 w-3.5" />
                  Try again
                </button>
              )}
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>

      <div className="shrink-0 bg-app px-4 pb-4 pt-2 sm:px-6">
        <div className="mx-auto w-full max-w-3xl">
          {composer}
          <p className="mt-2 text-center text-xs text-faint">
            AI can make mistakes. Please confirm admission dates, fees, and deadlines with the university.
          </p>
        </div>
      </div>
    </main>
  );
};
