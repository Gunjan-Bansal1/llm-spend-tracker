import { useCallback, useEffect, useMemo, useState } from "react";
import {
  fetchBudgetStatus,
  fetchForecast,
  fetchSpend,
} from "./api/client";
import { BudgetStatusSection } from "./components/BudgetStatusSection";
import { FiltersBar } from "./components/FiltersBar";
import { ForecastSection } from "./components/ForecastSection";
import { KpiCard } from "./components/KpiCard";
import { PlaygroundPage } from "./components/PlaygroundPage";
import { PricingPage } from "./components/PricingPage";
import { ProjectSpendTable } from "./components/ProjectSpendTable";
import {
  DailySpendChart,
  ModelSpendChart,
  TeamSpendChart,
} from "./components/SpendCharts";
import { ErrorState, LoadingState } from "./components/StatusStates";
import { UsageHistoryPage } from "./components/UsageHistoryPage";
import type {
  ActiveSection,
  BudgetStatusRow,
  ForecastResponse,
  SpendFilters,
  SpendRow,
} from "./types/api";
import { addDecimalStrings, formatUsd } from "./utils/currency";
import {
  formatUtcMonthLabel,
  getCurrentUtcDateString,
  getCurrentUtcMonthStartDate,
} from "./utils/dates";

function buildInitialFilters(): SpendFilters {
  return {
    startDate: getCurrentUtcMonthStartDate(),
    endDate: getCurrentUtcDateString(),
    team: "",
    project: "",
    source: "",
  };
}

function describePeriod(filters: SpendFilters): string {
  const parts: string[] = [];
  if (filters.startDate && filters.endDate) {
    parts.push(`${filters.startDate} to ${filters.endDate} (UTC)`);
  } else if (filters.startDate) {
    parts.push(`From ${filters.startDate} (UTC)`);
  } else if (filters.endDate) {
    parts.push(`Through ${filters.endDate} (UTC)`);
  } else {
    parts.push("All recorded UTC dates");
  }
  if (filters.team) {
    parts.push(`Team: ${filters.team}`);
  }
  if (filters.project) {
    parts.push(`Project: ${filters.project}`);
  }
  if (filters.source) {
    parts.push(`Source: ${filters.source}`);
  }
  return parts.join(" · ");
}

const SECTION_TITLES: Record<ActiveSection, string> = {
  overview: "Spend Overview",
  analytics: "Spend Analytics",
  budgets: "Budgets & Run-Rate Forecast",
  playground: "Live LLM Playground",
  pricing: "Model Pricing Management",
  history: "Usage History",
};

export function App() {
  const currentMonthStart = useMemo(() => getCurrentUtcMonthStartDate(), []);
  const [activeSection, setActiveSection] = useState<ActiveSection>("overview");
  const [pricingVersion, setPricingVersion] = useState(0);
  const [usageRefreshVersion, setUsageRefreshVersion] = useState(0);

  const [draftFilters, setDraftFilters] = useState<SpendFilters>(buildInitialFilters);
  const [appliedFilters, setAppliedFilters] = useState<SpendFilters>(buildInitialFilters);
  const [filterError, setFilterError] = useState<string | null>(null);

  // Unfiltered option catalogs so selecting a filter never hides other options
  const [allSpendTeams, setAllSpendTeams] = useState<string[]>([]);
  const [allSpendProjects, setAllSpendProjects] = useState<string[]>([]);

  // Spend report state
  const [dailySpend, setDailySpend] = useState<SpendRow[]>([]);
  const [teamSpend, setTeamSpend] = useState<SpendRow[]>([]);
  const [modelSpend, setModelSpend] = useState<SpendRow[]>([]);
  const [projectSpend, setProjectSpend] = useState<SpendRow[]>([]);
  const [spendLoading, setSpendLoading] = useState(true);
  const [spendError, setSpendError] = useState<string | null>(null);

  // Current month budgets (for Overview KPI + Forecast budget comparison)
  const [currentMonthBudgets, setCurrentMonthBudgets] = useState<BudgetStatusRow[]>([]);
  const [currentBudgetsLoading, setCurrentBudgetsLoading] = useState(true);
  const [currentBudgetsError, setCurrentBudgetsError] = useState<string | null>(null);

  // Selected month budgets (for Budgets section month switcher)
  const [budgetMonth, setBudgetMonth] = useState<string>(currentMonthStart);
  const [selectedMonthBudgets, setSelectedMonthBudgets] = useState<BudgetStatusRow[]>([]);
  const [selectedBudgetsLoading, setSelectedBudgetsLoading] = useState(true);
  const [selectedBudgetsError, setSelectedBudgetsError] = useState<string | null>(null);

  // Forecast state (always current UTC month for selected team)
  const [forecastTeam, setForecastTeam] = useState<string>("");
  const [forecastData, setForecastData] = useState<ForecastResponse | null>(null);
  const [forecastLoading, setForecastLoading] = useState(false);
  const [forecastError, setForecastError] = useState<string | null>(null);

  const loadFilterOptions = useCallback(async () => {
    try {
      const [teamsRes, projectsRes] = await Promise.all([
        fetchSpend("team"),
        fetchSpend("project"),
      ]);
      setAllSpendTeams(teamsRes.map((r) => r.group));
      setAllSpendProjects(projectsRes.map((r) => r.group));
    } catch {
      // Option loading failures are surfaced by main spend/budget fetches.
    }
  }, []);

  const loadSpendReports = useCallback(async (filters: SpendFilters) => {
    setSpendLoading(true);
    setSpendError(null);
    try {
      const [dayRes, teamRes, modelRes, projectRes] = await Promise.all([
        fetchSpend("day", filters),
        fetchSpend("team", filters),
        fetchSpend("model", filters),
        fetchSpend("project", filters),
      ]);
      setDailySpend(dayRes);
      setTeamSpend(teamRes);
      setModelSpend(modelRes);
      setProjectSpend(projectRes);
    } catch (err) {
      setSpendError(
        err instanceof Error ? err.message : "Failed to load expenditure reports."
      );
    } finally {
      setSpendLoading(false);
    }
  }, []);

  const loadCurrentMonthBudgets = useCallback(async () => {
    setCurrentBudgetsLoading(true);
    setCurrentBudgetsError(null);
    try {
      const rows = await fetchBudgetStatus(currentMonthStart);
      setCurrentMonthBudgets(rows);
    } catch (err) {
      setCurrentBudgetsError(
        err instanceof Error ? err.message : "Failed to load current month budgets."
      );
    } finally {
      setCurrentBudgetsLoading(false);
    }
  }, [currentMonthStart]);

  const loadSelectedMonthBudgets = useCallback(async (month: string) => {
    setSelectedBudgetsLoading(true);
    setSelectedBudgetsError(null);
    try {
      const rows = await fetchBudgetStatus(month);
      setSelectedMonthBudgets(rows);
    } catch (err) {
      setSelectedBudgetsError(
        err instanceof Error ? err.message : "Failed to load budget status."
      );
    } finally {
      setSelectedBudgetsLoading(false);
    }
  }, []);

  const loadForecast = useCallback(async (team: string) => {
    if (!team) {
      setForecastData(null);
      setForecastError(null);
      return;
    }
    setForecastLoading(true);
    setForecastError(null);
    try {
      const data = await fetchForecast(team);
      setForecastData(data);
    } catch (err) {
      setForecastError(
        err instanceof Error ? err.message : "Failed to load forecast."
      );
    } finally {
      setForecastLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadFilterOptions();
    void loadCurrentMonthBudgets();
  }, [loadFilterOptions, loadCurrentMonthBudgets]);

  useEffect(() => {
    void loadSpendReports(appliedFilters);
  }, [appliedFilters, loadSpendReports]);

  useEffect(() => {
    void loadSelectedMonthBudgets(budgetMonth);
  }, [budgetMonth, loadSelectedMonthBudgets]);

  // Combine spend teams and budgeted teams so zero-spend teams are also selectable
  const knownTeams = useMemo(() => {
    const merged = new Set<string>([
      ...allSpendTeams,
      ...currentMonthBudgets.map((b) => b.team),
    ]);
    return Array.from(merged).sort((a, b) => a.localeCompare(b));
  }, [allSpendTeams, currentMonthBudgets]);

  useEffect(() => {
    if (knownTeams.length === 0) {
      setForecastTeam("");
      return;
    }
    if (appliedFilters.team && knownTeams.includes(appliedFilters.team)) {
      setForecastTeam(appliedFilters.team);
      return;
    }
    if (!forecastTeam || !knownTeams.includes(forecastTeam)) {
      setForecastTeam(knownTeams[0]);
    }
  }, [knownTeams, appliedFilters.team, forecastTeam]);

  useEffect(() => {
    void loadForecast(forecastTeam);
  }, [forecastTeam, loadForecast]);

  const handleApplyFilters = () => {
    if (
      draftFilters.startDate &&
      draftFilters.endDate &&
      draftFilters.startDate > draftFilters.endDate
    ) {
      setFilterError("Start date cannot be later than end date.");
      return;
    }
    setFilterError(null);
    setAppliedFilters({ ...draftFilters });
  };

  const handleResetFilters = () => {
    const defaults = buildInitialFilters();
    setFilterError(null);
    setDraftFilters(defaults);
    setAppliedFilters(defaults);
  };

  const handleRefreshAll = useCallback(() => {
    void loadFilterOptions();
    void loadSpendReports(appliedFilters);
    void loadCurrentMonthBudgets();
    void loadSelectedMonthBudgets(budgetMonth);
    if (forecastTeam) {
      void loadForecast(forecastTeam);
    }
    setUsageRefreshVersion((v) => v + 1);
  }, [
    loadFilterOptions,
    loadSpendReports,
    appliedFilters,
    loadCurrentMonthBudgets,
    loadSelectedMonthBudgets,
    budgetMonth,
    forecastTeam,
    loadForecast,
  ]);

  const totalPeriodSpend = useMemo(
    () => addDecimalStrings(teamSpend.map((row) => row.total_cost)),
    [teamSpend]
  );

  const overBudgetCount = useMemo(
    () => currentMonthBudgets.filter((row) => row.over_budget).length,
    [currentMonthBudgets]
  );

  const periodLabel = useMemo(
    () => describePeriod(appliedFilters),
    [appliedFilters]
  );

  const showFiltersBar =
    activeSection === "overview" || activeSection === "analytics";

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Main navigation">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            $
          </div>
          <div>
            <h1 className="brand-title">LLM Spend Tracker</h1>
            <p className="brand-subtitle">Usage & Cost Analytics</p>
          </div>
        </div>

        <nav className="nav-list">
          <button
            type="button"
            className={`nav-item ${activeSection === "overview" ? "active" : ""}`}
            onClick={() => setActiveSection("overview")}
          >
            Overview
          </button>
          <button
            type="button"
            className={`nav-item ${activeSection === "analytics" ? "active" : ""}`}
            onClick={() => setActiveSection("analytics")}
          >
            Analytics
          </button>
          <button
            type="button"
            className={`nav-item ${activeSection === "budgets" ? "active" : ""}`}
            onClick={() => setActiveSection("budgets")}
          >
            Budgets
          </button>
          <button
            type="button"
            className={`nav-item ${activeSection === "playground" ? "active" : ""}`}
            onClick={() => setActiveSection("playground")}
          >
            LLM Playground
          </button>
          <button
            type="button"
            className={`nav-item ${activeSection === "pricing" ? "active" : ""}`}
            onClick={() => setActiveSection("pricing")}
          >
            Model Pricing
          </button>
          <button
            type="button"
            className={`nav-item ${activeSection === "history" ? "active" : ""}`}
            onClick={() => setActiveSection("history")}
          >
            Usage History
          </button>
        </nav>

        <div className="sidebar-footer">
          <p>Currency: USD</p>
          <p>Timezone: UTC</p>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div>
            <h2 className="page-title">{SECTION_TITLES[activeSection]}</h2>
            <p className="page-subtitle">
              {showFiltersBar
                ? `Reporting period: ${periodLabel}`
                : activeSection === "playground"
                ? "Execute live OpenAI, Anthropic & Google Gemini prompts with estimated USD tracking"
                : activeSection === "pricing"
                ? "Configure per-million input and output token rates in PostgreSQL"
                : activeSection === "history"
                ? "Inspect recorded token usage, estimated costs, and data sources"
                : "Monthly whole-team budget utilization and current UTC run-rate forecasts"}
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleRefreshAll}
          >
            Refresh Data
          </button>
        </header>

        {showFiltersBar && (
          <FiltersBar
            draftFilters={draftFilters}
            teamOptions={knownTeams}
            projectOptions={allSpendProjects}
            validationError={filterError}
            onDraftChange={setDraftFilters}
            onApply={handleApplyFilters}
            onReset={handleResetFilters}
          />
        )}

        {activeSection === "overview" && (
          <>
            <section className="kpi-grid" aria-label="Key metrics">
              <KpiCard
                label="Estimated Period Spend"
                value={spendLoading ? "—" : formatUsd(totalPeriodSpend)}
                hint={`${periodLabel} · Based on configured rates`}
              />
              <KpiCard
                label="Active Teams"
                value={spendLoading ? "—" : String(teamSpend.length)}
                hint="Teams with spend in period"
              />
              <KpiCard
                label="Active Projects"
                value={spendLoading ? "—" : String(projectSpend.length)}
                hint="Projects with spend in period"
              />
              <KpiCard
                label="Over-Budget Teams"
                value={currentBudgetsLoading ? "—" : String(overBudgetCount)}
                hint={formatUtcMonthLabel(currentMonthStart)}
                tone={overBudgetCount > 0 ? "danger" : "success"}
              />
            </section>

            {spendLoading ? (
              <section className="card">
                <LoadingState label="Loading expenditure charts..." />
              </section>
            ) : spendError ? (
              <section className="card">
                <ErrorState
                  message={spendError}
                  onRetry={() => void loadSpendReports(appliedFilters)}
                />
              </section>
            ) : (
              <>
                <div className="charts-grid-2">
                  <DailySpendChart rows={dailySpend} periodLabel={periodLabel} />
                  <TeamSpendChart rows={teamSpend} periodLabel={periodLabel} />
                </div>
                <div className="charts-grid-2">
                  <ModelSpendChart rows={modelSpend} periodLabel={periodLabel} />
                  <ProjectSpendTable rows={projectSpend} periodLabel={periodLabel} />
                </div>
              </>
            )}

            <div className="charts-grid-2">
              <BudgetStatusSection
                rows={currentMonthBudgets}
                loading={currentBudgetsLoading}
                error={currentBudgetsError}
                selectedMonth={currentMonthStart}
                onRetry={() => void loadCurrentMonthBudgets()}
              />
              <ForecastSection
                teams={knownTeams}
                selectedTeam={forecastTeam}
                onTeamChange={setForecastTeam}
                forecast={forecastData}
                loading={forecastLoading}
                error={forecastError}
                onRetry={() => void loadForecast(forecastTeam)}
                currentMonthBudgets={currentMonthBudgets}
              />
            </div>
          </>
        )}

        {activeSection === "analytics" && (
          <>
            {spendLoading ? (
              <section className="card">
                <LoadingState label="Loading analytics..." />
              </section>
            ) : spendError ? (
              <section className="card">
                <ErrorState
                  message={spendError}
                  onRetry={() => void loadSpendReports(appliedFilters)}
                />
              </section>
            ) : (
              <>
                <div className="charts-grid-2">
                  <DailySpendChart rows={dailySpend} periodLabel={periodLabel} />
                  <TeamSpendChart rows={teamSpend} periodLabel={periodLabel} />
                </div>
                <div className="charts-grid-2">
                  <ModelSpendChart rows={modelSpend} periodLabel={periodLabel} />
                  <ProjectSpendTable rows={projectSpend} periodLabel={periodLabel} />
                </div>
              </>
            )}
          </>
        )}

        {activeSection === "budgets" && (
          <div className="stack-vertical">
            <BudgetStatusSection
              rows={selectedMonthBudgets}
              loading={selectedBudgetsLoading}
              error={selectedBudgetsError}
              selectedMonth={budgetMonth}
              onMonthChange={setBudgetMonth}
              onRetry={() => void loadSelectedMonthBudgets(budgetMonth)}
            />
            <ForecastSection
              teams={knownTeams}
              selectedTeam={forecastTeam}
              onTeamChange={setForecastTeam}
              forecast={forecastData}
              loading={forecastLoading}
              error={forecastError}
              onRetry={() => void loadForecast(forecastTeam)}
              currentMonthBudgets={currentMonthBudgets}
            />
          </div>
        )}

        {activeSection === "playground" && (
          <PlaygroundPage
            knownTeams={knownTeams}
            knownProjects={allSpendProjects}
            pricingVersion={pricingVersion}
            onUsageRecorded={handleRefreshAll}
            onNavigateToPricing={() => setActiveSection("pricing")}
          />
        )}

        {activeSection === "pricing" && (
          <PricingPage
            onPricingUpdated={() => setPricingVersion((v) => v + 1)}
          />
        )}

        {activeSection === "history" && (
          <UsageHistoryPage
            knownTeams={knownTeams}
            knownProjects={allSpendProjects}
            refreshVersion={usageRefreshVersion}
          />
        )}
      </main>
    </div>
  );
}

export default App;
