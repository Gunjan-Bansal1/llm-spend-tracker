interface KpiCardProps {
  label: string;
  value: string;
  hint: string;
  tone?: "default" | "danger" | "success";
}

export function KpiCard({ label, value, hint, tone = "default" }: KpiCardProps) {
  return (
    <div className={`kpi-card kpi-card-${tone}`}>
      <span className="kpi-label">{label}</span>
      <strong className="kpi-value">{value}</strong>
      <span className="kpi-hint">{hint}</span>
    </div>
  );
}
