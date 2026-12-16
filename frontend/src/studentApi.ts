import { API_BASE } from "./config";

export interface Student {
  student_id: number;
  full_name: string;
  registration_number: string;
  email: string | null;
  account_status: string;
  created_at: string;
}

export interface Profile {
  student_id: number;
  full_name: string;
  registration_number: string;
  email: string | null;
  phone: string | null;
  city: string | null;
  country: string | null;
  date_of_birth: string | null;
  department: string | null;
  degree_program: string | null;
  current_semester: number | null;
  admission_year: number | null;
  expected_graduation_year: number | null;
  bio: string | null;
  skills: string | null;
  career_interests: string | null;
  github_url: string | null;
  linkedin_url: string | null;
  portfolio_url: string | null;
  picture_url: string | null;
}

export type ProfileUpdate = Partial<Omit<Profile, "student_id" | "registration_number" | "picture_url">>;

export interface ConversationSummary {
  conversation_id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface StoredMessage {
  role: "user" | "assistant";
  content: string;
  sources: string[];
  created_at: string;
}

export interface SignupInput {
  full_name?: string;
  registration_number: string;
  password: string;
  confirm_password: string;
  email?: string;
  phone?: string;
  department?: string;
  degree_program?: string;
  current_semester?: number;
  admission_year?: number;
}

const TOKEN_KEY = "uot-career-session";
const GENERIC_ERROR = "Something went wrong. Please try again.";

// ---- session token (kept in localStorage when "Remember me" is ticked, otherwise sessionStorage) ----

export function getToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY) ?? window.sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function saveToken(token: string, remember: boolean): void {
  clearToken();
  try {
    (remember ? window.localStorage : window.sessionStorage).setItem(TOKEN_KEY, token);
  } catch {
    // storage can be blocked; the user will simply need to sign in again
  }
}

export function clearToken(): void {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
    window.sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore storage errors
  }
}

type UnauthorizedListener = () => void;
const unauthorizedListeners = new Set<UnauthorizedListener>();

/** Called whenever the server rejects the stored session (expired, revoked or unverified). */
export function onUnauthorized(listener: UnauthorizedListener): () => void {
  unauthorizedListeners.add(listener);
  return () => unauthorizedListeners.delete(listener);
}

// ---- request helper ----

function describeError(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((item) => (item as { msg?: unknown }).msg)
      .filter((msg): msg is string => typeof msg === "string")
      .map((msg) => msg.replace(/^Value error, /, ""));
    if (messages.length > 0) return messages.join(" ");
  }
  if (status === 429) return "Too many attempts. Please wait a few minutes and try again.";
  if (status === 422) return "Please check the highlighted details and try again.";
  return GENERIC_ERROR;
}

interface RequestOptions {
  method?: string;
  json?: unknown;
  form?: FormData;
  auth?: boolean;
  signal?: AbortSignal;
}

async function rawFetch(path: string, options: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = {};
  if (options.json !== undefined) headers["Content-Type"] = "application/json";
  const token = getToken();
  if (token && options.auth !== false) headers["Authorization"] = `Bearer ${token}`;

  try {
    return await fetch(`${API_BASE}${path}`, {
      method: options.method ?? "GET",
      headers,
      body: options.form ?? (options.json !== undefined ? JSON.stringify(options.json) : undefined),
      signal: options.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new Error("Cannot reach the server. Check your connection and that the backend is running.");
  }
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const hadToken = getToken() !== null;
  const response = await rawFetch(path, options);

  if (response.status === 401 && options.auth !== false && hadToken) {
    clearToken();
    unauthorizedListeners.forEach((listener) => listener());
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(describeError(response.status, body));
  }
  return (await response.json()) as T;
}

// ---- auth ----

export function registerStudent(input: SignupInput): Promise<{ access_token: string; student: Student }> {
  return request("/api/student/register", { method: "POST", json: input, auth: false });
}

export function loginStudent(registrationNumber: string, password: string): Promise<{ access_token: string; student: Student }> {
  return request("/api/student/login", {
    method: "POST",
    json: { registration_number: registrationNumber, password },
    auth: false,
  });
}

export async function logoutStudent(): Promise<void> {
  try {
    await request("/api/student/logout", { method: "POST" });
  } catch {
    // Even if the server is unreachable the local session is removed by the caller.
  }
  clearToken();
}

export async function fetchMe(): Promise<Student> {
  const data = await request<{ student: Student }>("/api/student/me");
  return data.student;
}

export function resetPassword(input: {
  registration_number: string;
  reset_code: string;
  new_password: string;
  confirm_password: string;
}): Promise<{ message: string }> {
  return request("/api/student/password/reset", { method: "POST", json: input, auth: false });
}

// ---- profile ----

export function getProfile(): Promise<Profile> {
  return request("/api/student/profile");
}

export function updateProfile(changes: ProfileUpdate): Promise<Profile> {
  return request("/api/student/profile", { method: "PUT", json: changes });
}

export function uploadPicture(file: File): Promise<{ picture_url: string }> {
  const form = new FormData();
  form.append("file", file);
  return request("/api/student/profile/picture", { method: "POST", form });
}

export function removePicture(): Promise<{ message: string }> {
  return request("/api/student/profile/picture", { method: "DELETE" });
}

/** Images need the bearer token, so they are fetched and shown through an object URL. */
export async function fetchPictureUrl(): Promise<string | null> {
  const response = await rawFetch("/api/student/profile/picture", {});
  if (response.status === 404) return null;
  if (response.status === 401) {
    clearToken();
    unauthorizedListeners.forEach((listener) => listener());
    return null;
  }
  if (!response.ok) return null;
  return URL.createObjectURL(await response.blob());
}

// ---- AI chat and conversations ----

export function sendStudentChat(
  message: string,
  conversationId: number | null,
  signal: AbortSignal,
  regenerate = false
): Promise<{ conversation_id: number; reply: string; sources: string[] }> {
  return request("/api/student/chat", {
    method: "POST",
    json: { message, conversation_id: conversationId, regenerate },
    signal,
  });
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const data = await request<{ conversations: ConversationSummary[] }>("/api/student/conversations");
  return data.conversations;
}

export function getConversation(
  conversationId: number
): Promise<{ conversation_id: number; title: string; messages: StoredMessage[] }> {
  return request(`/api/student/conversations/${conversationId}`);
}

/** Headers for raw requests (for example multipart uploads) that must carry the student's session. */
export function authorizationHeader(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}
