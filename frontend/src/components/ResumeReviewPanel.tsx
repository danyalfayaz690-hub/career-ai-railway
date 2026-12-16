import React, { useRef, useState } from "react";
import { API_BASE } from "../config";
import { authorizationHeader } from "../studentApi";

interface ResumeReviewResult {
  filename: string;
  pages_detected: number;
  target_role: string;
  review: string;
}

interface ResumeReviewPanelProps {
  disabled?: boolean;
  onReviewComplete: (userSummary: string, aiReview: string, sourceLabel: string) => void;
  onClose: () => void;
}

const MAX_SIZE_BYTES = 5 * 1024 * 1024;

const fieldClass =
  "block w-full rounded-xl border border-line-strong bg-surface px-3 py-2.5 text-sm text-ink placeholder:text-faint focus:border-focus focus:outline-none focus:ring-2 focus:ring-focus/25 disabled:opacity-60";

export const ResumeReviewPanel: React.FC<ResumeReviewPanelProps> = ({
  disabled = false,
  onReviewComplete,
  onClose,
}) => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [targetRole, setTargetRole] = useState("");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    setError(null);
    const file = e.target.files?.[0] ?? null;
    if (!file) {
      setSelectedFile(null);
      return;
    }
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Please select a PDF file (.pdf).");
      setSelectedFile(null);
      return;
    }
    if (file.size > MAX_SIZE_BYTES) {
      setError("File exceeds the 5 MB limit. Please compress or trim the PDF.");
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedFile || uploading || disabled) return;

    setError(null);
    setUploading(true);

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);
      formData.append("target_role", targetRole.trim());

      const response = await fetch(`${API_BASE}/api/career/review-resume`, {
        method: "POST",
        headers: authorizationHeader(),
        body: formData,
      });

      if (!response.ok) {
        const errBody = await response.json().catch(() => ({}));
        const detail =
          typeof errBody?.detail === "string"
            ? errBody.detail
            : "Failed to analyze the PDF. Please check that the backend is running.";
        throw new Error(detail);
      }

      const data: ResumeReviewResult = await response.json();
      const roleNote = data.target_role ? ` for target role: ${data.target_role}` : "";
      const userPromptLabel = `Uploaded PDF for review: ${data.filename}${roleNote}`;

      onReviewComplete(
        userPromptLabel,
        data.review,
        `Uploaded PDF: ${data.filename} (${data.pages_detected} page${data.pages_detected === 1 ? "" : "s"}, analyzed in memory)`
      );
      setSelectedFile(null);
      setTargetRole("");
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not upload PDF. Please try again.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <label className="block">
        <span className="mb-1.5 block text-sm font-medium text-ink">PDF resume or academic document</span>
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,application/pdf"
          onChange={handleFileChange}
          disabled={uploading || disabled}
          className={`${fieldClass} cursor-pointer p-1.5 text-muted file:mr-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-accent file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-white hover:file:bg-accent-hover`}
        />
      </label>

      <label className="block">
        <span className="mb-1.5 block text-sm font-medium text-ink">
          Target role or internship <span className="font-normal text-faint">(optional)</span>
        </span>
        <input
          type="text"
          value={targetRole}
          maxLength={150}
          disabled={uploading || disabled}
          onChange={(e) => setTargetRole(e.target.value)}
          placeholder="e.g. Machine Learning Intern, Software Engineer"
          className={fieldClass}
        />
      </label>

      <p className="text-xs leading-relaxed text-muted" aria-live="polite">
        {selectedFile
          ? `Selected: ${selectedFile.name} (${(selectedFile.size / 1024).toFixed(0)} KB)`
          : "Text-based PDF, up to 5 MB. Analysed in memory only and never stored. Please avoid including CNIC or other ID numbers."}
      </p>

      {error && (
        <p
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800 dark:border-rose-900/70 dark:bg-rose-950/40 dark:text-rose-200"
        >
          {error}
        </p>
      )}

      <div className="flex justify-end gap-2 pt-1">
        <button
          type="button"
          onClick={onClose}
          className="rounded-xl px-4 py-2.5 text-sm font-medium text-muted transition-colors hover:bg-surface-hover hover:text-ink"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={!selectedFile || uploading || disabled}
          className="rounded-xl bg-accent px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-accent-hover disabled:bg-sunken disabled:text-faint"
        >
          {uploading ? "Analysing…" : "Analyse PDF"}
        </button>
      </div>
    </form>
  );
};
