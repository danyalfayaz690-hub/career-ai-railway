import React, { useEffect, useRef, useState } from "react";
import { fetchPictureUrl, getProfile, logoutStudent, removePicture, updateProfile, uploadPicture, type Profile, type Student } from "../studentApi";

const MAX_PICTURE_BYTES = 2 * 1024 * 1024;
const ALLOWED_TYPES = ["image/jpeg", "image/png"];

const INPUT =
  "w-full rounded-xl border border-line bg-surface px-3.5 py-2.5 text-[15px] text-ink placeholder:text-faint " +
  "outline-none transition-colors focus:border-accent focus:ring-2 focus:ring-accent-soft";
const BTN_PRIMARY =
  "inline-flex items-center justify-center rounded-full bg-accent px-5 py-2 text-sm font-semibold text-white " +
  "transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-60";
const BTN_GHOST =
  "inline-flex items-center justify-center rounded-full border border-line px-5 py-2 text-sm font-semibold text-ink " +
  "transition-colors hover:bg-surface-hover disabled:opacity-60";

type FieldKind = "text" | "textarea" | "number" | "date" | "email" | "url";
interface FieldDef {
  key: keyof Profile;
  label: string;
  kind: FieldKind;
  max?: number;
}

const PERSONAL: FieldDef[] = [
  { key: "full_name", label: "Full name", kind: "text", max: 100 },
  { key: "email", label: "Email", kind: "email", max: 254 },
  { key: "phone", label: "Phone number", kind: "text", max: 20 },
  { key: "city", label: "City", kind: "text", max: 100 },
  { key: "country", label: "Country", kind: "text", max: 100 },
  { key: "date_of_birth", label: "Date of birth", kind: "date" },
  { key: "bio", label: "Short biography", kind: "textarea", max: 500 },
];

const ACADEMIC: FieldDef[] = [
  { key: "department", label: "Department", kind: "text", max: 120 },
  { key: "degree_program", label: "Degree program", kind: "text", max: 120 },
  { key: "current_semester", label: "Current semester", kind: "number" },
  { key: "admission_year", label: "Admission year", kind: "number" },
  { key: "expected_graduation_year", label: "Expected graduation year", kind: "number" },
];

const PROFESSIONAL: FieldDef[] = [
  { key: "skills", label: "Technical skills", kind: "textarea", max: 300 },
  { key: "career_interests", label: "Career interests and goals", kind: "textarea", max: 300 },
  { key: "github_url", label: "GitHub profile", kind: "url", max: 200 },
  { key: "linkedin_url", label: "LinkedIn profile", kind: "url", max: 200 },
  { key: "portfolio_url", label: "Portfolio website", kind: "url", max: 200 },
];

const EDITABLE: FieldDef[] = [...PERSONAL, ...ACADEMIC, ...PROFESSIONAL];

function toDraft(profile: Profile): Record<string, string> {
  const draft: Record<string, string> = {};
  for (const field of EDITABLE) {
    const value = profile[field.key];
    draft[field.key] = value === null || value === undefined ? "" : String(value);
  }
  return draft;
}

function toPayload(draft: Record<string, string>): Record<string, string | number | null> {
  const payload: Record<string, string | number | null> = {};
  for (const field of EDITABLE) {
    const raw = (draft[field.key] ?? "").trim();
    if (!raw) {
      payload[field.key] = null; // empty optional fields are cleared (the name is validated before saving)
      continue;
    }
    payload[field.key] = field.kind === "number" ? Number(raw) : raw;
  }
  return payload;
}

function display(value: string | number | null): string {
  return value === null || value === "" ? "Not provided" : String(value);
}

function FieldInput({ field, value, onChange }: { field: FieldDef; value: string; onChange: (v: string) => void }) {
  const id = `acc-${field.key}`;
  const common = { id, value, onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => onChange(e.target.value), className: INPUT };
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-ink">{field.label}</label>
      {field.kind === "textarea" ? (
        <textarea rows={3} maxLength={field.max} {...common} />
      ) : field.kind === "number" ? (
        <input type="number" min={1} max={field.key === "current_semester" ? 12 : undefined} {...common} />
      ) : (
        <input type={field.kind === "date" ? "date" : field.kind === "email" ? "email" : field.kind === "url" ? "url" : "text"} maxLength={field.max} {...common} />
      )}
    </div>
  );
}

function ReadSection({ title, fields, profile }: { title: string; fields: FieldDef[]; profile: Profile }) {
  return (
    <section className="rounded-card border border-line bg-surface p-5">
      <h2 className="font-display text-base font-semibold text-ink">{title}</h2>
      <dl className="mt-4 grid gap-4 sm:grid-cols-2">
        {fields.map((field) => {
          const value = profile[field.key] as string | number | null;
          return (
            <div key={field.key} className={field.kind === "textarea" ? "sm:col-span-2" : ""}>
              <dt className="text-xs font-medium uppercase tracking-wide text-muted">{field.label}</dt>
              <dd className="mt-1 whitespace-pre-wrap break-words text-[15px] text-ink">{display(value)}</dd>
            </div>
          );
        })}
      </dl>
    </section>
  );
}

export function AccountScreen({ student, onSignedOut }: { student: Student; onSignedOut: () => void }) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const [pictureUrl, setPictureUrl] = useState<string | null>(null);
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  async function reload() {
    try {
      const data = await getProfile();
      setProfile(data);
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Could not load your profile.");
    }
  }

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    void reload();
    void fetchPictureUrl().then((url) => {
      if (cancelled) {
        if (url) URL.revokeObjectURL(url);
        return;
      }
      objectUrl = url;
      setPictureUrl(url);
    });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, []);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  function startEditing() {
    if (!profile) return;
    setDraft(toDraft(profile));
    setEditing(true);
    setNotice(null);
  }

  function cancelEditing() {
    setEditing(false);
    setNotice(null);
  }

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    if (!draft.full_name?.trim()) {
      setNotice({ kind: "error", text: "Full name is required." });
      return;
    }
    setBusy(true);
    setNotice(null);
    try {
      const updated = await updateProfile(toPayload(draft));
      setProfile(updated);
      setEditing(false);
      setNotice({ kind: "ok", text: "Your profile has been saved." });
    } catch (err) {
      setNotice({ kind: "error", text: err instanceof Error ? err.message : "Could not save your profile." });
    } finally {
      setBusy(false);
    }
  }

  function chooseFile(file: File | undefined) {
    if (!file) return;
    if (!ALLOWED_TYPES.includes(file.type)) {
      setNotice({ kind: "error", text: "Please choose a JPG or PNG image." });
      return;
    }
    if (file.size > MAX_PICTURE_BYTES) {
      setNotice({ kind: "error", text: "The image must be 2 MB or smaller." });
      return;
    }
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPendingFile(file);
    setPreviewUrl(URL.createObjectURL(file));
    setNotice(null);
  }

  function cancelPicture() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    setPendingFile(null);
    if (fileInput.current) fileInput.current.value = "";
  }

  async function savePicture() {
    if (!pendingFile) return;
    setBusy(true);
    try {
      await uploadPicture(pendingFile);
      const url = await fetchPictureUrl();
      setPictureUrl((old) => {
        if (old) URL.revokeObjectURL(old);
        return url;
      });
      cancelPicture();
      setNotice({ kind: "ok", text: "Profile picture updated." });
    } catch (err) {
      setNotice({ kind: "error", text: err instanceof Error ? err.message : "Could not upload the picture." });
    } finally {
      setBusy(false);
    }
  }

  async function deletePicture() {
    if (!window.confirm("Remove your profile picture?")) return;
    setBusy(true);
    try {
      await removePicture();
      setPictureUrl((old) => {
        if (old) URL.revokeObjectURL(old);
        return null;
      });
      setNotice({ kind: "ok", text: "Profile picture removed." });
    } catch (err) {
      setNotice({ kind: "error", text: err instanceof Error ? err.message : "Could not remove the picture." });
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    await logoutStudent();
    onSignedOut();
  }

  const shownPicture = previewUrl ?? pictureUrl;
  const initials = student.full_name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");

  return (
    <main className="screen-in scroll-quiet min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-5 px-4 pb-10 pt-5 lg:px-10 lg:pt-10">
        {notice && (
          <p
            role={notice.kind === "error" ? "alert" : "status"}
            className={`rounded-xl px-3.5 py-2.5 text-sm ${
              notice.kind === "error" ? "border border-rose-200 bg-rose-50 text-rose-800" : "bg-accent-soft text-ink"
            }`}
          >
            {notice.text}
          </p>
        )}

        <section className="flex flex-col gap-5 rounded-card border border-line bg-surface p-5 sm:flex-row sm:items-center">
          <div className="flex h-24 w-24 shrink-0 items-center justify-center overflow-hidden rounded-full bg-sunken">
            {shownPicture ? (
              <img src={shownPicture} alt="Your profile picture" className="h-full w-full object-cover" />
            ) : (
              <span className="font-display text-2xl font-semibold text-muted" aria-hidden="true">{initials || "?"}</span>
            )}
          </div>
          <div className="min-w-0 flex-1">
            <h1 className="font-display text-xl font-semibold text-ink">{profile?.full_name ?? student.full_name}</h1>
            <p className="text-sm text-muted">Registration number: {student.registration_number}</p>
            {profile?.department && <p className="text-sm text-muted">{profile.department}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              <input
                ref={fileInput}
                type="file"
                accept="image/jpeg,image/png"
                className="sr-only"
                id="picture-input"
                onChange={(e) => chooseFile(e.target.files?.[0])}
              />
              {pendingFile ? (
                <>
                  <button type="button" className={BTN_PRIMARY} onClick={savePicture} disabled={busy}>Save picture</button>
                  <button type="button" className={BTN_GHOST} onClick={cancelPicture} disabled={busy}>Cancel</button>
                </>
              ) : (
                <>
                  <label htmlFor="picture-input" className={`${BTN_GHOST} cursor-pointer`}>
                    {pictureUrl ? "Change picture" : "Upload picture"}
                  </label>
                  {pictureUrl && (
                    <button type="button" className={BTN_GHOST} onClick={deletePicture} disabled={busy}>Remove picture</button>
                  )}
                </>
              )}
            </div>
            <p className="mt-2 text-xs text-muted">JPG or PNG, up to 2 MB.</p>
          </div>
        </section>

        {loadError && <p role="alert" className="text-sm text-rose-700">{loadError}</p>}

        {!profile && !loadError && <p className="text-sm text-muted">Loading your profile…</p>}

        {profile && !editing && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-display text-lg font-semibold text-ink">Your profile</h2>
              <button type="button" className={BTN_PRIMARY} onClick={startEditing}>Edit profile</button>
            </div>
            <ReadSection title="Personal information" fields={PERSONAL} profile={profile} />
            <ReadSection title="Academic information" fields={ACADEMIC} profile={profile} />
            <ReadSection title="Professional information (optional)" fields={PROFESSIONAL} profile={profile} />
            <p className="text-xs text-muted">
              Your registration number is verified against the university student list and cannot be changed here.
            </p>
          </>
        )}

        {profile && editing && (
          <form onSubmit={saveProfile} className="flex flex-col gap-5" noValidate>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-display text-lg font-semibold text-ink">Edit profile</h2>
              <div className="flex gap-2">
                <button type="button" className={BTN_GHOST} onClick={cancelEditing} disabled={busy}>Cancel changes</button>
                <button type="submit" className={BTN_PRIMARY} disabled={busy}>{busy ? "Saving…" : "Save changes"}</button>
              </div>
            </div>

            <section className="rounded-card border border-line bg-surface p-5">
              <h3 className="font-display text-base font-semibold text-ink">Personal information</h3>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                {PERSONAL.map((f) => (
                  <div key={f.key} className={f.kind === "textarea" ? "sm:col-span-2" : ""}>
                    <FieldInput field={f} value={draft[f.key] ?? ""} onChange={(v) => setDraft((d) => ({ ...d, [f.key]: v }))} />
                  </div>
                ))}
              </div>
            </section>

            <section className="rounded-card border border-line bg-surface p-5">
              <h3 className="font-display text-base font-semibold text-ink">Academic information</h3>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                {ACADEMIC.map((f) => (
                  <FieldInput key={f.key} field={f} value={draft[f.key] ?? ""} onChange={(v) => setDraft((d) => ({ ...d, [f.key]: v }))} />
                ))}
              </div>
            </section>

            <section className="rounded-card border border-line bg-surface p-5">
              <h3 className="font-display text-base font-semibold text-ink">Professional information (optional)</h3>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                {PROFESSIONAL.map((f) => (
                  <div key={f.key} className={f.kind === "textarea" ? "sm:col-span-2" : ""}>
                    <FieldInput field={f} value={draft[f.key] ?? ""} onChange={(v) => setDraft((d) => ({ ...d, [f.key]: v }))} />
                  </div>
                ))}
              </div>
            </section>
          </form>
        )}

        <section className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-line bg-surface p-5">
          <div>
            <p className="font-medium text-ink">Sign out</p>
            <p className="text-sm text-muted">Your session ends on this device.</p>
          </div>
          <button type="button" className={BTN_GHOST} onClick={signOut} disabled={busy}>Sign out</button>
        </section>
      </div>
    </main>
  );
}
