import { useEffect, useState } from "react"
import { getStats, type Stats } from "../api"
import { MetricCharts } from "../components/MetricCharts"
import { SummaryTable } from "../components/SummaryTable"
import { categoryLabel, milliseconds, percent, when } from "../format"

export function Dashboard({ go }: { go: (path: string) => void }) {
  const [stats, setStats] = useState<Stats | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    getStats().then(setStats).catch((reason: Error) => setError(reason.message))
  }, [])

  if (error) return <p className="error">{error}</p>
  if (!stats) return <p className="muted">Loading dashboard…</p>

  const ranked = stats.models.filter((model) => model.accuracy != null)
  const best = ranked[0]
  const tied = best ? ranked.filter((model) => model.accuracy === best.accuracy) : []
  const fastest = [...stats.models]
    .filter((model) => model.median_latency_ms != null)
    .sort((a, b) => (a.median_latency_ms ?? 0) - (b.median_latency_ms ?? 0))[0]

  return (
    <>
      <h1>Dashboard</h1>
      <p className="lede">Saved Groq benchmark results. Live runs are started from Run benchmark.</p>
      <section className="cards">
        <article>
          <p>Runs</p>
          <strong>{stats.run_count}</strong>
        </article>
        <article>
          <p>Scored answers</p>
          <strong>{stats.scored_count}</strong>
        </article>
        <article>
          <p>Best accuracy</p>
          <strong>{best ? percent(best.accuracy) : "—"}</strong>
          <span>{tied.length > 1 ? `${tied.length} models tied` : best ? best.label : "No completed results"}</span>
        </article>
        <article>
          <p>Fastest median latency</p>
          <strong>{fastest ? milliseconds(fastest.median_latency_ms) : "—"}</strong>
          <span>{fastest ? fastest.label : "No latency samples"}</span>
        </article>
      </section>
      <p className="note">{stats.latency_note}</p>
      <p className="muted">API failures: {stats.failed_count}. Skipped: {stats.skipped_count}. Failures are not counted as incorrect answers.</p>
      {stats.run_count === 0 ? (
        <div className="empty-block">
          <p>No benchmark runs yet.</p>
          <button type="button" onClick={() => go("/run")}>Run a benchmark</button>
        </div>
      ) : (
        <>
          <h2>Leaderboard</h2>
          <SummaryTable rows={stats.models} />
          <MetricCharts rows={stats.models} />
          <h2>Recent runs</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>When</th>
                  <th>Status</th>
                  <th>Models</th>
                  <th>Categories</th>
                  <th>Progress</th>
                </tr>
              </thead>
              <tbody>
                {stats.recent_runs.map((run) => (
                  <tr key={run.id}>
                    <td><a href={`#/history/${run.id}`} onClick={(event) => { event.preventDefault(); go(`/history/${run.id}`) }}>{when(run.created_at)}</a></td>
                    <td>{run.status}</td>
                    <td>{run.models.length}</td>
                    <td>{run.categories.map(categoryLabel).join(", ")}</td>
                    <td>{run.progress.finished}/{run.progress.total}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  )
}
