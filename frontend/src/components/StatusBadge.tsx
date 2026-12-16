import React from "react";

export type BackendStatus = "checking" | "ready" | "setup_needed" | "offline";

const STATUS: Record<BackendStatus, { label: string; dot: string }> = {
  checking: { label: "Connecting…", dot: "bg-steel-300 animate-pulse" },
  ready: { label: "AI online", dot: "bg-brand-500" },
  setup_needed: { label: "API key needed", dot: "bg-gold-400" },
  offline: { label: "Backend offline", dot: "bg-rose-500" },
};

export const StatusBadge: React.FC<{ status: BackendStatus }> = ({ status }) => (
  <span role="status" className="inline-flex items-center gap-2 text-xs text-muted" title="Backend connection status">
    <span className={`h-2 w-2 rounded-full ${STATUS[status].dot}`} aria-hidden="true" />
    {STATUS[status].label}
  </span>
);
