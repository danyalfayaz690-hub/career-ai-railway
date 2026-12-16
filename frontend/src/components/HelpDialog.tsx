import React from "react";
import { Modal } from "./Modal";

const sections = [
  {
    title: "What this assistant does",
    body: "It helps students, graduates, and career changers explore careers, compare degrees, plan learning roadmaps, assess skills, and understand University of Technology Nowshera admissions, using the university’s reference documents where available.",
  },
  {
    title: "Privacy",
    body: "Only students on the university list can create an account and sign in. Your conversations are saved to your account and are visible only to you. Your messages are sent to a third-party AI provider to generate replies, so please do not enter passwords, ID numbers, or other sensitive details. Uploaded PDFs are analysed in memory and never stored.",
  },
  {
    title: "Accuracy",
    body: "AI can make mistakes. Always confirm official admission dates, fees, and scholarship deadlines directly with the university or institution concerned.",
  },
];

export const HelpDialog: React.FC<{ onClose: () => void }> = ({ onClose }) => (
  <Modal title="Help and information" onClose={onClose}>
    <div className="space-y-4">
      {sections.map((s) => (
        <section key={s.title}>
          <h3 className="text-sm font-semibold text-ink">{s.title}</h3>
          <p className="mt-1 text-sm leading-relaxed text-muted">{s.body}</p>
        </section>
      ))}
      <section>
        <h3 className="text-sm font-semibold text-ink">Shortcuts</h3>
        <p className="mt-1 text-sm leading-relaxed text-muted">
          <kbd className="rounded-md border border-line-strong bg-sunken px-1.5 py-0.5 font-sans text-xs text-ink">Enter</kbd>{" "}
          sends your message;{" "}
          <kbd className="rounded-md border border-line-strong bg-sunken px-1.5 py-0.5 font-sans text-xs text-ink">Shift</kbd>
          {" + "}
          <kbd className="rounded-md border border-line-strong bg-sunken px-1.5 py-0.5 font-sans text-xs text-ink">Enter</kbd>{" "}
          adds a new line.
        </p>
      </section>
    </div>
  </Modal>
);
