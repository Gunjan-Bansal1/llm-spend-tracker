import { type FormEvent, useCallback, useEffect, useState } from "react";
import { fetchUsageHistory } from "../api/client";
import type { UsageItem, UsageSource } from "../types/api";
import { formatUsd } from "../utils/currency";
import { EmptyState, ErrorState, LoadingState } from "./StatusStates";

interface UsageHistoryPageProps {
  knownTeams: string[];
  knownProjects: string[];
  refreshVersion: number;
}

const PAGE_SIZE = 15;

function getSourceBadge(source: UsageSource): {
  label: string;
  className: string;
} {
  switch (source) {
    case "playground":
      return { label: "Live Playground", className: "badge badge-playground" };
    case "manual":
      return { label: "Manual / API", className: "badge badge-success" };
    case "demo":
      return { label: "Demo Seed", className: "badge badge-warning" };
    default:
      return { label: "Historical (Unknown)", className: "badge badge-neutral" };
  }
}

export function UsageHistoryPage({
  knownTeams,
  knownProjects,
  refreshVersion,
}: UsageHistoryPageProps) {
  const [draftTeam, setDraftTeam] = useState("");
  const [draftProject, setDraftProject] = useState("");
  const [draftProvider, setDraftProvider] = useState("");
  const [draftSource, setDraftSource] = useState<UsageSource | "">("");

  const [appliedTeam, setAppliedTeam] = useState("");
  const [appliedProject, setAppliedProject] = useState("");
  const [appliedProvider, setAppliedProvider] = useState("");
  const [appliedSource, setAppliedSource] = useState<UsageSource | "">("");

  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<UsageItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadUsage = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetchUsageHistory({
        limit: PAGE_SIZE,
        offset,
        team: appliedTeam || undefined,
        project: appliedProject || undefined,
        provider: appliedProvider || undefined,
        source: appliedSource || undefined,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load usage history."
      );
    } finally {
      setLoading(false);
    }
  }, [
    offset,
    appliedTeam,
    appliedProject,
    appliedProvider,
    appliedSource,
    refreshVersion,
  ]);

  useEffect(() => {
    void loadUsage();
  }, [loadUsage]);

  const handleApply = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setOffset(0);
    setAppliedTeam(draftTeam);
    setAppliedProject(draftProject);
    setAppliedProvider(draftProvider);
    setAppliedSource(draftSource);
  };

  const handleReset = () => {
    setDraftTeam("");
    setDraftProject("");
    setDraftProvider("");
    setDraftSource("");
    setAppliedTeam("");
    setAppliedProject("");
    setAppliedProvider("");
    setAppliedSource("");
    setOffset(0);
  };

  const startIndex = total === 0 ? 0 : offset + 1;
  const endIndex = Math.min(offset + items.length, total);

  return (
    <div className="stack-vertical">
      <section className="card">
        <div className="card-header-row">
          <div>
            <h3 className="card-title">Usage History Filters</h3>
            <p className="card-subtitle">
              Newest records first. Filter by team, project, provider, or data
              source.
            </p>
          </div>
        </div>

        <form className="filters-grid filters-grid-5" onSubmit={handleApply}>
          <label className="field">
            <span className="field-label">Team</span>
            <select
              value={draftTeam}
              onChange={(e) => setDraftTeam(e.target.value)}
            >
              <option value="">All Teams</option>
              {knownTeams.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span className="field-label">Project</span>
            <select
              value={draftProject}
              onChange={(e) => setDraftProject(e.target.value)}
            >
              <option value="">All Projects</option>
              {knownProjects.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span className="field-label">Provider</span>
            <select
              value={draftProvider}
              onChange={(e) => setDraftProvider(e.target.value)}
            >
              <option value="">All Providers</option>
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="gemini">Google Gemini</option>
            </select>
          </label>

          <label className="field">
            <span className="field-label">Data Source</span>
            <select
              value={draftSource}
              onChange={(e) =>
                setDraftSource(e.target.value as UsageSource | "")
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
              Apply
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleReset}
            >
              Reset
            </button>
          </div>
        </form>
      </section>

      <section className="card">
        <div className="card-header-row">
          <div>
            <h3 className="card-title">Recorded Usage Ledger</h3>
            <p className="card-subtitle">
              Showing {startIndex}–{endIndex} of {total} record(s)
            </p>
          </div>
        </div>

        {loading ? (
          <LoadingState label="Loading usage history..." />
        ) : error ? (
          <ErrorState message={error} onRetry={() => void loadUsage()} />
        ) : items.length === 0 ? (
          <EmptyState
            title="No usage records found"
            description="No recorded usage matched the selected filters."
          />
        ) : (
          <>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Timestamp (UTC)</th>
                    <th>Provider</th>
                    <th>Model</th>
                    <th>Team</th>
                    <th>Project</th>
                    <th className="align-right">Input</th>
                    <th className="align-right">Output</th>
                    <th className="align-right">Total</th>
                    <th className="align-right">Estimated Cost (USD)</th>
                    <th>Source</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((row) => {
                    const badge = getSourceBadge(row.source);
                    return (
                      <tr key={row.id}>
                        <td className="mono">
                          {row.timestamp.replace("T", " ").replace("Z", "Z")}
                        </td>
                        <td>{row.provider}</td>
                        <td className="mono">{row.model}</td>
                        <td className="font-medium">{row.team}</td>
                        <td>{row.project}</td>
                        <td className="align-right mono">
                          {row.input_tokens.toLocaleString("en-US")}
                        </td>
                        <td className="align-right mono">
                          {row.output_tokens.toLocaleString("en-US")}
                        </td>
                        <td className="align-right mono">
                          {row.total_tokens.toLocaleString("en-US")}
                        </td>
                        <td className="align-right mono font-medium">
                          {formatUsd(row.cost)}
                        </td>
                        <td>
                          <span className={badge.className}>{badge.label}</span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="pagination-bar">
              <button
                type="button"
                className="btn btn-secondary"
                disabled={offset === 0}
                onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
              >
                Previous
              </button>
              <span className="page-indicator">
                Page {Math.floor(offset / PAGE_SIZE) + 1} of{" "}
                {Math.max(1, Math.ceil(total / PAGE_SIZE))}
              </span>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
              >
                Next
              </button>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
