import React from "react";
import { Icon } from "./Icon";
import { OPPORTUNITY_AREAS } from "../content";
import { JobsPanel } from "./JobsPanel";

interface OpportunitiesScreenProps {
  onAsk: (text: string) => void;
}

export const OpportunitiesScreen: React.FC<OpportunitiesScreenProps> = ({ onAsk }) => (
  <main className="screen-in scroll-quiet min-h-0 flex-1 overflow-y-auto">
    <div className="mx-auto flex w-full max-w-md flex-col gap-5 px-4 pb-6 pt-5 lg:max-w-7xl lg:px-10 lg:pt-10">
      <JobsPanel />

      <section aria-labelledby="areas-heading">
        <h2 id="areas-heading" className="font-display text-xl font-semibold text-ink">
          Opportunities
        </h2>
        <p className="mt-1 text-sm leading-relaxed text-muted">
          Not sure where to start? Pick a topic and the assistant will take it from there.
        </p>
      </section>

      <ul className="stagger flex flex-col gap-2.5 lg:grid lg:grid-cols-2 lg:gap-4">
        {OPPORTUNITY_AREAS.map((area) => (
          <li key={area.id}>
            <button
              type="button"
              onClick={() => onAsk(area.prompt)}
              className="group flex w-full items-start gap-3 rounded-card border border-line bg-surface p-4 text-left shadow-soft transition-[border-color,box-shadow] hover:border-line-strong hover:shadow-lift"
            >
              <Icon name={area.icon} className="mt-0.5 h-[18px] w-[18px] shrink-0 text-accent-text" />
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-semibold text-ink">{area.title}</span>
                <span className="mt-1 block text-xs leading-relaxed text-muted">{area.summary}</span>
              </span>
              <span
                className="mt-1 shrink-0 text-faint transition-all group-hover:translate-x-0.5 group-hover:text-accent-text"
                aria-hidden="true"
              >
                <Icon name="arrow" className="h-4 w-4" />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  </main>
);
