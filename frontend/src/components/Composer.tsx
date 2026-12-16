import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Icon } from "./Icon";
import { MAX_MESSAGE_CHARS, MIN_MESSAGE_CHARS } from "../config";
import { MicButton } from "./MicButton";

interface ComposerProps {
  value: string;
  loading: boolean;
  autoFocus?: boolean;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  onReviewCv: () => void;
}

const MAX_HEIGHT_PX = 200;

export const Composer: React.FC<ComposerProps> = ({
  value,
  loading,
  autoFocus = false,
  onChange,
  onSubmit,
  onStop,
  onReviewCv,
}) => {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const [listening, setListening] = useState(false);

  // Grow with the content, and shrink back when the text is cleared after sending.
  useLayoutEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT_PX)}px`;
  }, [value]);

  // Focus on desktop only: on touch devices it would pop the keyboard open unasked.
  useEffect(() => {
    if (autoFocus && window.matchMedia?.("(pointer: fine)").matches) {
      textareaRef.current?.focus();
    }
  }, [autoFocus]);

  // While listening the box is read-only and sending waits, so speech cannot be lost mid-send.
  const canSend = !loading && !listening && value.trim().length >= MIN_MESSAGE_CHARS;
  const nearLimit = value.length > MAX_MESSAGE_CHARS * 0.8;

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    // isComposing: don't send while an IME (e.g. Urdu/Pashto keyboards) is mid-composition
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (canSend) onSubmit();
    }
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (canSend) onSubmit();
      }}
      className="rounded-[26px] border-[1.5px] border-line-strong bg-surface shadow-soft transition-[border-color,box-shadow] focus-within:border-accent focus-within:ring-2 focus-within:ring-focus/25"
    >
      <textarea
        ref={textareaRef}
        rows={1}
        value={value}
        maxLength={MAX_MESSAGE_CHARS}
        readOnly={listening}
        onKeyDown={handleKeyDown}
        onChange={(e) => onChange(e.target.value)}
        aria-label="Message the career counselling assistant"
        placeholder="Ask about degrees, careers, roadmaps, skills, or CVs…"
        className="block max-h-[200px] w-full resize-none bg-transparent px-5 pb-1 pt-4 text-base leading-6 text-ink placeholder:text-faint focus:outline-none"
      />
      <div className="flex items-center justify-between gap-2 px-3 pb-3 pt-1">
        <button
          type="button"
          onClick={onReviewCv}
          className="inline-flex h-9 items-center gap-2 rounded-full px-3 text-sm text-muted transition-colors hover:bg-surface-hover hover:text-ink"
        >
          <Icon name="file" className="h-[18px] w-[18px]" />
          Review CV
        </button>

        <div className="flex items-center gap-3">
          <MicButton
            value={value}
            disabled={loading}
            onChange={onChange}
            onListeningChange={setListening}
          />
          {nearLimit && (
            <span className="text-xs tabular-nums text-faint" aria-live="polite">
              {value.length}/{MAX_MESSAGE_CHARS}
            </span>
          )}
          {loading ? (
            <button
              type="button"
              onClick={onStop}
              aria-label="Stop generating"
              title="Stop generating"
              className="flex h-9 w-9 items-center justify-center rounded-full bg-ink text-app transition-opacity hover:opacity-85"
            >
              <Icon name="stop" className="h-4 w-4" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!canSend}
              aria-label="Send message"
              title="Send message"
              className="flex h-10 w-10 items-center justify-center rounded-full bg-accent text-white transition-colors hover:bg-accent-hover disabled:bg-sunken disabled:text-faint"
            >
              <Icon name="send" className="h-[18px] w-[18px]" />
            </button>
          )}
        </div>
      </div>
    </form>
  );
};
