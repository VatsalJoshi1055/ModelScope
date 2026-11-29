import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import type { Summary } from "../api"

export function MetricCharts({ rows }: { rows: Summary[] }) {
  const data = rows
    .filter((row) => row.completed > 0)
    .map((row) => ({
      label: row.label,
      accuracy: row.accuracy == null ? 0 : Math.round(row.accuracy * 1000) / 10,
      latency: row.median_latency_ms == null ? 0 : Math.round(row.median_latency_ms),
    }))
  if (data.length === 0) {
    return <p className="empty">Charts appear after at least one successful response.</p>
  }
  return (
    <div className="chart-grid">
      <section className="panel">
        <h2>Accuracy</h2>
        <div className="chart">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data}>
              <CartesianGrid stroke="#e6e8ee" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 12 }} />
              <YAxis unit="%" tick={{ fontSize: 12 }} domain={[0, 100]} />
              <Tooltip />
              <Bar dataKey="accuracy" name="Accuracy %" fill="#1d4e89" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
      <section className="panel">
        <h2>Median latency</h2>
        <div className="chart">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data}>
              <CartesianGrid stroke="#e6e8ee" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 12 }} />
              <YAxis unit=" ms" tick={{ fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="latency" name="Median latency (ms)" fill="#5c6b7a" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  )
}
