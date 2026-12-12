import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SpendRow } from "../types/api";
import { formatUsd, toChartNumber } from "../utils/currency";
import { EmptyState } from "./StatusStates";

interface ChartDatum {
  label: string;
  costNumber: number;
  rawCost: string;
}

function toChartData(rows: SpendRow[]): ChartDatum[] {
  return rows.map((row) => ({
    label: row.group,
    costNumber: toChartNumber(row.total_cost),
    rawCost: row.total_cost,
  }));
}

function CostTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ payload: ChartDatum }>;
  label?: string;
}) {
  if (!active || !payload || payload.length === 0) {
    return null;
  }
  const item = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <div className="chart-tooltip-label">{label}</div>
      <div className="chart-tooltip-value">{formatUsd(item.rawCost)}</div>
    </div>
  );
}

export function DailySpendChart({
  rows,
  periodLabel,
}: {
  rows: SpendRow[];
  periodLabel: string;
}) {
  const data = toChartData(rows);

  return (
    <section className="card">
      <div className="card-header-row">
        <div>
          <h3 className="card-title">Estimated Daily Spend (UTC)</h3>
          <p className="card-subtitle">{periodLabel}</p>
        </div>
      </div>

      {data.length === 0 ? (
        <EmptyState
          title="No daily usage recorded"
          description="No usage matched the selected filters for this period."
        />
      ) : (
        <div className="chart-container">
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={data} margin={{ top: 10, right: 16, left: 4, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#475569" }} />
              <YAxis
                tick={{ fontSize: 12, fill: "#475569" }}
                tickFormatter={(v: number) => `$${v}`}
                width={64}
              />
              <Tooltip content={<CostTooltip />} />
              <Line
                type="monotone"
                dataKey="costNumber"
                stroke="#2563eb"
                strokeWidth={2.5}
                dot={{ r: 3.5, fill: "#2563eb" }}
                activeDot={{ r: 5 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}

export function TeamSpendChart({
  rows,
  periodLabel,
}: {
  rows: SpendRow[];
  periodLabel: string;
}) {
  const data = toChartData(rows);

  return (
    <section className="card">
      <div className="card-header-row">
        <div>
          <h3 className="card-title">Estimated Team-Wise Spend</h3>
          <p className="card-subtitle">{periodLabel}</p>
        </div>
      </div>

      {data.length === 0 ? (
        <EmptyState
          title="No team spend found"
          description="Adjust the reporting period or filters to view team costs."
        />
      ) : (
        <div className="chart-container">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={data} margin={{ top: 10, right: 16, left: 4, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#475569" }} />
              <YAxis
                tick={{ fontSize: 12, fill: "#475569" }}
                tickFormatter={(v: number) => `$${v}`}
                width={64}
              />
              <Tooltip content={<CostTooltip />} />
              <Bar dataKey="costNumber" fill="#1d4ed8" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}

export function ModelSpendChart({
  rows,
  periodLabel,
}: {
  rows: SpendRow[];
  periodLabel: string;
}) {
  const data = toChartData(rows);

  return (
    <section className="card">
      <div className="card-header-row">
        <div>
          <h3 className="card-title">Estimated Model-Wise Spend</h3>
          <p className="card-subtitle">{periodLabel}</p>
        </div>
      </div>

      {data.length === 0 ? (
        <EmptyState
          title="No model spend found"
          description="Usage grouped by provider/model will appear here."
        />
      ) : (
        <div className="chart-container">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart
              data={data}
              layout="vertical"
              margin={{ top: 8, right: 20, left: 16, bottom: 8 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis
                type="number"
                tick={{ fontSize: 12, fill: "#475569" }}
                tickFormatter={(v: number) => `$${v}`}
              />
              <YAxis
                type="category"
                dataKey="label"
                width={150}
                tick={{ fontSize: 12, fill: "#334155" }}
              />
              <Tooltip content={<CostTooltip />} />
              <Bar dataKey="costNumber" fill="#0f766e" radius={[0, 6, 6, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
