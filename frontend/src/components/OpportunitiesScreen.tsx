import React from "react";
import { Icon } from "./Icon";
import { OPPORTUNITY_AREAS } from "../content";
import { JobsPanel } from "./JobsPanel";

interface OpportunitiesScreenProps {
  onAsk: (text: string) => void;
}

export const OpportunitiesScreen: React.FC<OpportunitiesScreenProps> = ({ onAsk }) => (
  <div className="scroll-quiet min-h-0 flex-1 overflow-y-auto">
    <div className="mx-auto flex w-full max-w-md flex-col gap-5 px-4 pb-6 pt-5 lg:max-w-7xl lg:px-10 lg:pt-10">
      <JobsPanel />

      <section aria-labelledby="areas-heading">
        <h2 id="areas-heading" className="font-display text-xl font-semibold text-ink">
          Opportunities
        </h2>
        <p className="mt-1 text-sm leading-relaxed text-muted">
          Explore the areas the assistant can guide you through. Each card starts a
          conversation about that topic.
        </p>
      </section>

      <ul className="flex flex-col gap-2.5 lg:grid lg:grid-cols-2 lg:gap-4">
        {OPPORTUNITY_AREAS.map((area) => (
          <li key={area.id}>
            <button
              type="button"
              onClick={() => onAsk(area.prompt)}
              className="flex w-full items-start gap-3 rounded-card border border-line bg-surface p-4 text-left shadow-soft transition-[border-color,box-shadow] hover:border-line-strong hover:shadow-lift"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-accent-text">
                <Icon name={area.icon} className="h-5 w-5" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-semibold text-ink">{area.title}</span>
                <span className="mt-1 block text-xs leading-relaxed text-muted">{area.summary}</span>
              </span>
              <span className="mt-1 shrink-0 text-accent-text" aria-hidden="true">
                <Icon name="arrow" className="h-4 w-4" />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  </div>
);
