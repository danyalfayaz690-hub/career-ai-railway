import { API_BASE } from "./config";
import { authorizationHeader } from "./studentApi";

function filenameFor(type: string): string {
  const base = type.split(";")[0].trim().toLowerCase();
  if (base === "audio/mp4") return "recording.m4a";
  if (base === "audio/ogg") return "recording.ogg";
  if (base === "audio/wav") return "recording.wav";
  return "recording.webm";
}

/** Sends one recorded clip to the backend for transcription. The server does not store it. */
export async function transcribeAudio(blob: Blob, language: string): Promise<string> {
  const form = new FormData();
  form.append("audio", blob, filenameFor(blob.type));
  form.append("language", language);

  const response = await fetch(`${API_BASE}/api/voice/transcribe`, {
    method: "POST",
    headers: { ...authorizationHeader() },
    body: form,
  });
  if (response.status === 401) {
    throw new Error("Your session has ended. Please sign in again.");
  }
  if (response.status === 429) {
    throw new Error("Too many voice messages. Please wait a minute and try again.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body && typeof body.detail === "string" ? body.detail : null;
    throw new Error(detail ?? "Voice transcription failed. Please type your question instead.");
  }
  const data = (await response.json()) as { text?: unknown };
  return typeof data.text === "string" ? data.text : "";
}

/** Picks a recording format the current browser can produce. */
export function pickRecorderMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
    return undefined;
  }
  const candidates = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];
  return candidates.find((type) => MediaRecorder.isTypeSupported(type));
}

export function recordingSupported(): boolean {
  return (
    typeof MediaRecorder !== "undefined" &&
    typeof navigator !== "undefined" &&
    !!navigator.mediaDevices &&
    typeof navigator.mediaDevices.getUserMedia === "function"
  );
}
