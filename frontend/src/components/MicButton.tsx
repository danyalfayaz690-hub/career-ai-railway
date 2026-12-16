import React, { useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "./Icon";
import { MAX_MESSAGE_CHARS } from "../config";
import {
  VOICE_LANGUAGES,
  appendSpoken,
  describeSpeechError,
  getSpeechRecognitionCtor,
  transcriptFromResults,
  type SpeechRecognitionLike,
  type SpeechResultEventLike,
} from "../speech";
import { pickRecorderMimeType, recordingSupported, transcribeAudio } from "../voiceApi";

interface MicButtonProps {
  value: string;
  disabled: boolean;
  onChange: (value: string) => void;
  onListeningChange: (listening: boolean) => void;
}

const MAX_RECORDING_MS = 60_000;
const MIN_RECORDING_BYTES = 1_000;

/**
 * Microphone for the chat composer. Two ways to get speech into the message box:
 *  1. The browser's built-in speech recognition (live text as you speak). Needs the browser's
 *     speech service, which Brave blocks by default.
 *  2. If that service can't be reached, the clip is recorded and sent to the server, which
 *     transcribes it and discards the audio.
 * Text always lands in the box for review. Nothing is sent to the AI until the student presses Send.
 */
export const MicButton: React.FC<MicButtonProps> = ({ value, disabled, onChange, onListeningChange }) => {
  const speechSupported = useMemo(() => getSpeechRecognitionCtor() !== null, []);
  const recordSupported = useMemo(() => recordingSupported(), []);
  const [listening, setListening] = useState(false);
  const [busy, setBusy] = useState(false);
  const [lang, setLang] = useState(VOICE_LANGUAGES[0].code);
  const [useRecording, setUseRecording] = useState(!speechSupported);
  const [error, setError] = useState<string | null>(null);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<number | null>(null);
  const baseRef = useRef("");
  const onChangeRef = useRef(onChange);
  const onListeningRef = useRef(onListeningChange);

  useEffect(() => {
    onChangeRef.current = onChange;
    onListeningRef.current = onListeningChange;
  }, [onChange, onListeningChange]);

  // Release the microphone and any running recognition if the composer unmounts.
  useEffect(() => {
    return () => {
      recognitionRef.current?.abort();
      recognitionRef.current = null;
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      recorderRef.current?.stop();
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  function setListeningState(next: boolean) {
    setListening(next);
    onListeningRef.current(next);
  }

  function beginSession() {
    setError(null);
    baseRef.current = value.replace(/\s+$/, "");
    setListeningState(true);
  }

  function endSession() {
    setBusy(false);
    setListeningState(false);
  }

  function startSpeech() {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) return;
    const recognition = new Ctor();
    recognition.lang = lang;
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    recognition.onresult = (event: SpeechResultEventLike) => {
      const spoken = transcriptFromResults(event.results);
      onChangeRef.current(appendSpoken(baseRef.current, spoken).slice(0, MAX_MESSAGE_CHARS));
    };
    recognition.onerror = (event) => {
      const message = describeSpeechError(event.error);
      if (!message) return;
      if (event.error === "network" && recordSupported) {
        // The browser's speech service is blocked or unreachable. Switch to recording.
        setUseRecording(true);
        setError("The browser's speech service can't be reached. Tap the mic again to record your question instead.");
      } else {
        setError(message);
      }
    };
    recognition.onend = () => {
      recognitionRef.current = null;
      endSession();
    };

    recognitionRef.current = recognition;
    try {
      recognition.start(); // the browser asks for microphone permission here, on the student's tap
      beginSession();
    } catch {
      recognitionRef.current = null;
      setError("Voice input could not start. Please try again, or type your question.");
    }
  }

  async function startRecording() {
    if (!recordSupported) return;
    setError(null);
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      const name = err instanceof DOMException ? err.name : "";
      setError(
        name === "NotFoundError"
          ? "No microphone was found on this device."
          : "Microphone access was blocked. Allow it in your browser settings, or type your question instead.",
      );
      return;
    }

    const mimeType = pickRecorderMimeType();
    const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    const chunks: Blob[] = [];
    streamRef.current = stream;
    recorderRef.current = recorder;

    recorder.ondataavailable = (event) => {
      if (event.data && event.data.size > 0) chunks.push(event.data);
    };
    recorder.onstop = async () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      timerRef.current = null;
      stream.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      recorderRef.current = null;

      const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
      if (blob.size < MIN_RECORDING_BYTES) {
        setError("That was too short to transcribe. Hold the mic and speak a little longer.");
        endSession();
        return;
      }
      setBusy(true);
      try {
        const text = await transcribeAudio(blob, lang.split("-")[0]);
        if (!text) {
          setError("No speech was detected. Try again, or type your question.");
        } else {
          onChangeRef.current(appendSpoken(baseRef.current, text).slice(0, MAX_MESSAGE_CHARS));
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Voice transcription failed. Please type your question instead.");
      } finally {
        endSession();
      }
    };

    recorder.start();
    beginSession();
    timerRef.current = window.setTimeout(() => {
      if (recorder.state === "recording") recorder.stop();
    }, MAX_RECORDING_MS);
  }

  function start() {
    if (useRecording || !speechSupported) {
      void startRecording();
    } else {
      startSpeech();
    }
  }

  function stop() {
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      return;
    }
    if (recorderRef.current && recorderRef.current.state === "recording") {
      setBusy(true); // the button stays disabled while the clip is sent and transcribed
      recorderRef.current.stop();
    }
  }

  if (!speechSupported && !recordSupported) return null;

  const usingRecording = useRecording || !speechSupported;
  const statusText = busy
    ? "Transcribing…"
    : usingRecording
      ? "Recording… tap to stop"
      : "Listening… tap to stop";

  return (
    <div className="flex items-center gap-1.5">
      {!listening && speechSupported && (
        <>
          <label className="sr-only" htmlFor="voice-language">
            Voice language
          </label>
          <select
            id="voice-language"
            value={lang}
            onChange={(e) => setLang(e.target.value)}
            disabled={disabled}
            className="h-9 max-w-[7.5rem] rounded-full border border-line bg-surface px-2 text-xs text-muted focus:outline-none focus-visible:ring-2 focus-visible:ring-focus/40"
          >
            {VOICE_LANGUAGES.map((option) => (
              <option key={option.code} value={option.code}>
                {option.label}
              </option>
            ))}
          </select>
        </>
      )}

      <div className="relative">
        {listening && !busy && (
          <span aria-hidden="true" className="pointer-events-none absolute inset-0 animate-ping rounded-full bg-accent/30" />
        )}
        <button
          type="button"
          disabled={(disabled && !listening) || busy}
          onClick={listening ? stop : start}
          aria-label={listening ? "Stop voice input" : "Start voice input"}
          aria-pressed={listening}
          title={listening ? "Stop voice input" : "Speak your question"}
          className={`relative flex h-9 w-9 items-center justify-center rounded-full transition-colors disabled:opacity-50 ${
            listening ? "bg-accent text-white" : "text-muted hover:bg-surface-hover hover:text-ink"
          }`}
        >
          <Icon name="mic" className="h-[18px] w-[18px]" />
        </button>
      </div>

      {listening && (
        <span className="text-xs font-medium text-accent-text" role="status" aria-live="polite">
          {statusText}
        </span>
      )}
      {listening && usingRecording && !busy && (
        <span className="max-w-[16rem] text-[11px] text-faint">
          Your clip is sent to our transcription service and not stored.
        </span>
      )}
      {error && !listening && (
        <span className="max-w-[16rem] text-xs text-rose-700" role="alert">
          {error}
        </span>
      )}
    </div>
  );
};
