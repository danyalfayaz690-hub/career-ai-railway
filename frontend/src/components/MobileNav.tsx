import React from "react";
import { Icon, type IconName } from "./Icon";

export type MobileTab = "dashboard" | "career" | "opportunities" | "profile";

interface MobileNavProps {
  tab: MobileTab;
  onChange: (tab: MobileTab) => void;
  /** "bottom" for phones, "top" for the desktop web header. */
  variant?: "bottom" | "top";
}

const TABS: { id: MobileTab; label: string; icon: IconName }[] = [
  { id: "dashboard", label: "Dashboard", icon: "home" },
  { id: "career", label: "Career AI", icon: "sparkle" },
  { id: "opportunities", label: "Opportunities", icon: "briefcase" },
  { id: "profile", label: "Profile", icon: "user" },
];

/** Main navigation: a top bar on desktop web, a bottom tab bar on phones. Same tabs in both. */
export const MobileNav: React.FC<MobileNavProps> = ({ tab, onChange, variant = "bottom" }) => {
  if (variant === "top") {
    return (
      <nav aria-label="Main" className="flex items-center gap-1">
        {TABS.map((item) => {
          const active = item.id === tab;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onChange(item.id)}
              aria-current={active ? "page" : undefined}
              className={`inline-flex h-9 items-center gap-2 rounded-full px-3.5 text-sm font-semibold transition-colors ${
                active ? "bg-accent text-white" : "text-muted hover:bg-surface-hover hover:text-ink"
              }`}
            >
              <Icon name={item.icon} className="h-4 w-4" />
              {item.label}
            </button>
          );
        })}
      </nav>
    );
  }

  return (
    <nav
      aria-label="Main"
      className="shrink-0 border-t border-line bg-surface pb-[env(safe-area-inset-bottom,0px)] lg:hidden"
    >
      <ul className="mx-auto grid max-w-md grid-cols-4">
        {TABS.map((item) => {
          const active = item.id === tab;
          return (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => onChange(item.id)}
                aria-current={active ? "page" : undefined}
                className="flex min-h-16 w-full flex-col items-center justify-center gap-1 py-2 text-xs font-semibold transition-colors"
              >
                <span
                  className={`flex h-8 w-16 items-center justify-center rounded-full transition-colors ${
                    active ? "bg-accent text-white" : "text-muted hover:bg-surface-hover"
                  }`}
                >
                  <Icon name={item.icon} className="h-5 w-5" />
                </span>
                <span className={active ? "text-accent-text" : "text-muted"}>{item.label}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
};
