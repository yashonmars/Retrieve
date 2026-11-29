export function DashboardCard({ label, value, tone }: { label: string; value: number | string; tone?: string }) {
  return <article className={`metric-card ${tone ?? ""}`}><span>{label}</span><strong>{value}</strong></article>;
}
