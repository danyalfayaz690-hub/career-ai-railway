/**
 * Browser speech-to-text wrapper (Web Speech API).
 *
 * The app does not record or store audio. The browser's own speech service converts speech to
 * text (Google in Chrome, Microsoft in Edge). The microphone is requested only when the student
 * presses the mic button.
 */

export interface SpeechAlternativeLike {
  transcript: string;
}

export interface SpeechResultLike {
  isFinal: boolean;
  length: number;
  [index: number]: SpeechAlternativeLike;
}

export interface SpeechResultListLike {
  length: number;
  [index: number]: SpeechResultLike;
}

export interface SpeechResultEventLike {
  resultIndex: number;
  results: SpeechResultListLike;
}

export interface SpeechErrorEventLike {
  error: string;
}

export interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((event: SpeechResultEventLike) => void) | null;
  onerror: ((event: SpeechErrorEventLike) => void) | null;
  onend: (() => void) | null;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

export const VOICE_LANGUAGES: { code: string; label: string }[] = [
  { code: "en-US", label: "English" },
  { code: "ur-PK", label: "اردو (Urdu)" },
];

export function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

/** Joins every recognised result (final and interim) into one line of text. */
export function transcriptFromResults(results: SpeechResultListLike): string {
  let text = "";
  for (let i = 0; i < results.length; i += 1) {
    text += results[i]?.[0]?.transcript ?? "";
  }
  return text.replace(/\s+/g, " ").trim();
}

/** Adds spoken text after existing text without doubling spaces. */
export function appendSpoken(base: string, spoken: string): string {
  if (!spoken) return base;
  if (!base) return spoken;
  return `${base.replace(/\s+$/, "")} ${spoken}`;
}

export function describeSpeechError(code: string): string | null {
  switch (code) {
    case "aborted":
      return null;
    case "not-allowed":
    case "service-not-allowed":
      return "Microphone access was blocked. Allow it in your browser settings, or type your question instead.";
    case "no-speech":
      return "No speech was heard. Try again, or type your question.";
    case "audio-capture":
      return "No microphone was found on this device.";
    case "network":
      return "Voice input needs an internet connection in this browser. You can type your question instead.";
    case "language-not-supported":
      return "This browser does not support the selected voice language.";
    default:
      return "Voice input stopped. You can type your question instead.";
  }
}
