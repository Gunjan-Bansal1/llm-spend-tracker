import type { FormEvent } from "react";
import type { SpendFilters, UsageSource } from "../types/api";

interface FiltersBarProps {
  draftFilters: SpendFilters;
  teamOptions: string[];
  projectOptions: string[];
  validationError: string | null;
  onDraftChange: (next: SpendFilters) => void;
  onApply: () => void;
  onReset: () => void;
}

export function FiltersBar({
  draftFilters,
  teamOptions,
  projectOptions,
  validationError,
  onDraftChange,
  onApply,
  onReset,
}: FiltersBarProps) {
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onApply();
  };

  return (
    <section className="card filters-card" aria-label="Reporting filters">
      <div className="card-header-row">
        <div>
          <h2 className="section-title">Expenditure Filters</h2>
          <p className="section-subtitle">
            Applies to daily, team, model, and project spend reports (UTC dates).
          </p>
        </div>
      </div>

      <form className="filters-grid filters-grid-5" onSubmit={handleSubmit}>
        <label className="field">
          <span className="field-label">Start Date</span>
          <input
            type="date"
            value={draftFilters.startDate}
            onChange={(e) =>
              onDraftChange({ ...draftFilters, startDate: e.target.value })
            }
          />
        </label>

        <label className="field">
          <span className="field-label">End Date</span>
          <input
            type="date"
            value={draftFilters.endDate}
            onChange={(e) =>
              onDraftChange({ ...draftFilters, endDate: e.target.value })
            }
          />
        </label>

        <label className="field">
          <span className="field-label">Team</span>
          <select
            value={draftFilters.team}
            onChange={(e) =>
              onDraftChange({ ...draftFilters, team: e.target.value })
            }
          >
            <option value="">All Teams</option>
            {teamOptions.map((team) => (
              <option key={team} value={team}>
                {team}
              </option>
            ))}
          </select>
        </label>

        <label className="field">
          <span className="field-label">Project</span>
          <select
            value={draftFilters.project}
            onChange={(e) =>
              onDraftChange({ ...draftFilters, project: e.target.value })
            }
          >
            <option value="">All Projects</option>
            {projectOptions.map((project) => (
              <option key={project} value={project}>
                {project}
              </option>
            ))}
          </select>
        </label>

        <label className="field">
          <span className="field-label">Data Source</span>
          <select
            value={draftFilters.source}
            onChange={(e) =>
              onDraftChange({
                ...draftFilters,
                source: e.target.value as UsageSource | "",
              })
            }
          >
            <option value="">All Sources</option>
            <option value="playground">Live Playground</option>
            <option value="manual">Manual / API</option>
            <option value="demo">Demo Seed</option>
            <option value="unknown">Historical (Unknown)</option>
          </select>
        </label>

        <div className="filters-actions">
          <button type="submit" className="btn btn-primary">
            Apply Filters
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onReset}
          >
            Reset Filters
          </button>
        </div>
      </form>

      {validationError && (
        <p className="inline-error" role="alert">
          {validationError}
        </p>
      )}
    </section>
  );
}
