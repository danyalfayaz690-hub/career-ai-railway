import React, { useState } from "react";
import { loginStudent, registerStudent, resetPassword, type SignupInput, type Student } from "../studentApi";

export type AuthView = "welcome" | "login" | "signup" | "forgot";

const INPUT =
  "w-full rounded-xl border border-line bg-surface px-3.5 py-2.5 text-[15px] text-ink placeholder:text-faint " +
  "outline-none transition-colors focus:border-accent focus:ring-2 focus:ring-accent-soft";
const LABEL = "mb-1.5 block text-sm font-medium text-ink";
const PRIMARY =
  "inline-flex w-full items-center justify-center rounded-full bg-accent px-5 py-2.5 text-[15px] font-semibold " +
  "text-white transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-60";
const SECONDARY =
  "inline-flex w-full items-center justify-center rounded-full border border-line px-5 py-2.5 text-[15px] " +
  "font-semibold text-ink transition-colors hover:bg-surface-hover";

function Logo() {
  return (
    <div className="flex flex-col items-center gap-3 text-center">
      <span className="octagon flex h-28 w-28 items-center justify-center bg-white">
        <img
          src="/uot-logo.png"
          alt="University of Technology Nowshera crest"
          width={85}
          height={96}
          className="h-24 w-auto"
        />
      </span>
      <div>
        <p className="font-display text-lg font-semibold text-ink">UOT Career AI</p>
        <p className="text-sm text-muted">University of Technology Nowshera</p>
      </div>
    </div>
  );
}

function AuthShell({ children, title, subtitle }: { children: React.ReactNode; title: string; subtitle?: string }) {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-app px-4 py-10">
      <div className="w-full max-w-md">
        <Logo />
        <div className="mt-8 rounded-card border border-line bg-surface p-6 shadow-sm sm:p-8">
          <h1 className="font-display text-2xl font-semibold text-ink">{title}</h1>
          {subtitle && <p className="mt-1.5 text-sm leading-relaxed text-muted">{subtitle}</p>}
          <div className="mt-6">{children}</div>
        </div>
      </div>
    </div>
  );
}

function ErrorBox({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800">
      {message}
    </p>
  );
}

function PasswordField({
  id,
  label,
  value,
  onChange,
  autoComplete,
  required = true,
  hint,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
  required?: boolean;
  hint?: string;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div>
      <label htmlFor={id} className={LABEL}>
        {label}
        {required ? <span className="text-rose-600"> *</span> : <span className="font-normal text-muted"> (optional)</span>}
      </label>
      <div className="relative">
        <input
          id={id}
          type={visible ? "text" : "password"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          autoComplete={autoComplete}
          required={required}
          className={`${INPUT} pr-20`}
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full px-3 py-1 text-xs font-semibold text-accent hover:bg-accent-soft"
          aria-label={visible ? "Hide password" : "Show password"}
        >
          {visible ? "Hide" : "Show"}
        </button>
      </div>
      {hint && <p className="mt-1.5 text-xs text-muted">{hint}</p>}
    </div>
  );
}

// ---------- Welcome ----------

export function WelcomeScreen({ onNavigate }: { onNavigate: (view: AuthView) => void }) {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-app px-4 py-10">
      <div className="w-full max-w-md text-center">
        <Logo />
        <h1 className="marker mt-10 font-display text-3xl font-semibold leading-tight text-ink">
          Plan your career with the University of Technology Nowshera
        </h1>
        <p className="mt-4 text-[15px] leading-relaxed text-muted">
          An AI career counsellor for enrolled students. Ask about degrees, admissions, roadmaps and CV feedback,
          with answers drawn from official university information.
        </p>
        <div className="mt-8 flex flex-col gap-3">
          <button type="button" className={PRIMARY} onClick={() => onNavigate("login")}>
            Sign in
          </button>
          <button type="button" className={SECONDARY} onClick={() => onNavigate("signup")}>
            Create a student account
          </button>
        </div>
        <p className="mt-8 text-xs leading-relaxed text-muted">
          Only students listed by the university can create an account. Your conversations are saved to your
          account and are visible only to you. Messages are processed by a third-party AI provider.
        </p>
      </div>
    </div>
  );
}

// ---------- Login ----------

export function LoginScreen({
  onSignedIn,
  onNavigate,
  notice,
}: {
  onSignedIn: (token: string, student: Student, remember: boolean) => void;
  onNavigate: (view: AuthView) => void;
  notice?: string | null;
}) {
  const [regNo, setRegNo] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!regNo.trim() || !password) {
      setError("Enter your registration number and password.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const data = await loginStudent(regNo.trim(), password);
      onSignedIn(data.access_token, data.student, remember);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Sign in" subtitle="Use your university registration number and your password.">
      <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
        {notice && <p className="rounded-xl bg-accent-soft px-3.5 py-2.5 text-sm text-ink">{notice}</p>}
        <ErrorBox message={error} />
        <div>
          <label htmlFor="login-reg" className={LABEL}>
            Registration number <span className="text-rose-600">*</span>
          </label>
          <input
            id="login-reg"
            value={regNo}
            onChange={(e) => setRegNo(e.target.value)}
            autoComplete="username"
            className={INPUT}
          />
        </div>
        <PasswordField id="login-password" label="Password" value={password} onChange={setPassword} autoComplete="current-password" />
        <div className="flex items-center justify-between gap-3 text-sm">
          <label className="flex items-center gap-2 text-muted">
            <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} className="h-4 w-4 accent-accent" />
            Remember me on this device
          </label>
          <button type="button" onClick={() => onNavigate("forgot")} className="font-semibold text-accent hover:underline">
            Forgot password?
          </button>
        </div>
        <button type="submit" className={PRIMARY} disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <p className="text-center text-sm text-muted">
          New student?{" "}
          <button type="button" onClick={() => onNavigate("signup")} className="font-semibold text-accent hover:underline">
            Create an account
          </button>
        </p>
        <p className="text-center text-sm">
          <button type="button" onClick={() => onNavigate("welcome")} className="text-muted hover:text-ink">
            Back to start
          </button>
        </p>
      </form>
    </AuthShell>
  );
}

// ---------- Sign up ----------

export function SignupScreen({
  onSignedIn,
  onNavigate,
}: {
  onSignedIn: (token: string, student: Student, remember: boolean) => void;
  onNavigate: (view: AuthView) => void;
}) {
  const [form, setForm] = useState({
    full_name: "",
    registration_number: "",
    password: "",
    confirm_password: "",
    email: "",
    department: "",
    degree_program: "",
    current_semester: "",
    admission_year: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function set(key: keyof typeof form) {
    return (value: string) => setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (form.password !== form.confirm_password) {
      setError("Passwords do not match.");
      return;
    }
    const input: SignupInput = {
      registration_number: form.registration_number.trim(),
      password: form.password,
      confirm_password: form.confirm_password,
    };
    if (form.full_name.trim()) input.full_name = form.full_name.trim();
    if (form.email.trim()) input.email = form.email.trim();
    if (form.department.trim()) input.department = form.department.trim();
    if (form.degree_program.trim()) input.degree_program = form.degree_program.trim();
    if (form.current_semester) input.current_semester = Number(form.current_semester);
    if (form.admission_year) input.admission_year = Number(form.admission_year);

    setBusy(true);
    setError(null);
    try {
      const data = await registerStudent(input);
      // New accounts start signed in on this device only.
      onSignedIn(data.access_token, data.student, false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Create your student account"
      subtitle="Only students on the university list can register. Use the registration number from your university record."
    >
      <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
        <ErrorBox message={error} />
        <p className="text-xs text-muted">
          Fields marked <span className="text-rose-600">*</span> are required. Other fields are optional.
        </p>

        <div>
          <label htmlFor="su-name" className={LABEL}>
            Full name <span className="font-normal text-muted">(required if your number is not on the university list)</span>
          </label>
          <input id="su-name" value={form.full_name} onChange={(e) => set("full_name")(e.target.value)} autoComplete="name" className={INPUT} />
        </div>
        <div>
          <label htmlFor="su-reg" className={LABEL}>
            University registration number <span className="text-rose-600">*</span>
          </label>
          <input id="su-reg" value={form.registration_number} onChange={(e) => set("registration_number")(e.target.value)} required className={INPUT} />
        </div>
        <div>
          <label htmlFor="su-email" className={LABEL}>
            University email <span className="font-normal text-muted">(optional)</span>
          </label>
          <input id="su-email" type="email" value={form.email} onChange={(e) => set("email")(e.target.value)} autoComplete="email" className={INPUT} />
        </div>
        <PasswordField
          id="su-password"
          label="Password"
          value={form.password}
          onChange={set("password")}
          autoComplete="new-password"
          hint="At least 10 characters, with at least one letter and one number."
        />
        <PasswordField id="su-confirm" label="Confirm password" value={form.confirm_password} onChange={set("confirm_password")} autoComplete="new-password" />

        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label htmlFor="su-dept" className={LABEL}>Department <span className="font-normal text-muted">(optional)</span></label>
            <input id="su-dept" value={form.department} onChange={(e) => set("department")(e.target.value)} className={INPUT} />
          </div>
          <div>
            <label htmlFor="su-program" className={LABEL}>Degree program <span className="font-normal text-muted">(optional)</span></label>
            <input id="su-program" value={form.degree_program} onChange={(e) => set("degree_program")(e.target.value)} className={INPUT} />
          </div>
          <div>
            <label htmlFor="su-semester" className={LABEL}>Current semester <span className="font-normal text-muted">(optional)</span></label>
            <input id="su-semester" type="number" min={1} max={12} value={form.current_semester} onChange={(e) => set("current_semester")(e.target.value)} className={INPUT} />
          </div>
          <div>
            <label htmlFor="su-admission" className={LABEL}>Admission year <span className="font-normal text-muted">(optional)</span></label>
            <input id="su-admission" type="number" min={1990} value={form.admission_year} onChange={(e) => set("admission_year")(e.target.value)} className={INPUT} />
          </div>
        </div>

        <button type="submit" className={PRIMARY} disabled={busy}>
          {busy ? "Creating account…" : "Create account"}
        </button>
        <p className="text-center text-sm text-muted">
          Already registered?{" "}
          <button type="button" onClick={() => onNavigate("login")} className="font-semibold text-accent hover:underline">
            Sign in
          </button>
        </p>
      </form>
    </AuthShell>
  );
}

// ---------- Forgot / reset password ----------

export function ForgotPasswordScreen({
  onNavigate,
}: {
  onNavigate: (view: AuthView, notice?: string) => void;
}) {
  const [regNo, setRegNo] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const data = await resetPassword({
        registration_number: regNo.trim(),
        reset_code: code.trim(),
        new_password: password,
        confirm_password: confirm,
      });
      onNavigate("login", data.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset your password. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Reset your password"
      subtitle="For your security, reset codes are issued by the university Student Affairs office after they check your identity. Codes expire after 30 minutes and can be used once."
    >
      <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
        <ErrorBox message={error} />
        <div>
          <label htmlFor="fp-reg" className={LABEL}>Registration number <span className="text-rose-600">*</span></label>
          <input id="fp-reg" value={regNo} onChange={(e) => setRegNo(e.target.value)} required className={INPUT} />
        </div>
        <div>
          <label htmlFor="fp-code" className={LABEL}>Reset code from Student Affairs <span className="text-rose-600">*</span></label>
          <input id="fp-code" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="one-time-code" required className={INPUT} />
        </div>
        <PasswordField id="fp-password" label="New password" value={password} onChange={setPassword} autoComplete="new-password" hint="At least 10 characters, with at least one letter and one number." />
        <PasswordField id="fp-confirm" label="Confirm new password" value={confirm} onChange={setConfirm} autoComplete="new-password" />
        <button type="submit" className={PRIMARY} disabled={busy}>
          {busy ? "Resetting…" : "Reset password"}
        </button>
        <p className="text-center text-sm">
          <button type="button" onClick={() => onNavigate("login")} className="font-semibold text-accent hover:underline">
            Back to sign in
          </button>
        </p>
      </form>
    </AuthShell>
  );
}
