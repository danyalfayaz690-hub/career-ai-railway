export const API_BASE = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "");

export const MAX_MESSAGE_CHARS = 1500;
export const MIN_MESSAGE_CHARS = 2;
export const HISTORY_TURNS_SENT = 14;
