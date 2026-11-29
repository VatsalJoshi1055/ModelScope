import { useEffect, useState } from "react"
import { getRun, getRuns, type Run } from "../api"
import { MetricCharts } from "../components/MetricCharts"
import { SummaryTable } from "../components/SummaryTable"
import { when } from "../format"

export function Compare() {
  const [runs, setRuns] = useState<Run[]>([])
  const [selected, setSelected] = useState("")
  const [run, setRun] = useState<Run | null>(null)
  const [error, setError] = useState("")
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    getRuns({})
      .then((body) => {
        setRuns(body.runs)
        if (body.runs[0]) setSelected(body.runs[0].id)
      })
      .catch((reason: Error) => setError(reason.message))
      .finally(() => setLoaded(true))
  }, [])

  useEffect(() => {
    if (!selected) return
    getRun(selected).then(setRun).catch((reason: Error) => setError(reason.message))
  }, [selected])

  return (
    <>
      <h1>Compare models</h1>
      <p className="lede">Comparison uses one run, so every model answered the same questions.</p>
      {error && <p className="error">{error}</p>}
      {!loaded ? <p className="muted">Loading runs…</p> : runs.length === 0 ? (
        <p className="empty">Run a benchmark before comparing models.</p>
      ) : (
        <>
          <label>
            Benchmark run
            <select value={selected} onChange={(event) => setSelected(event.target.value)}>
              {runs.map((item) => (
                <option key={item.id} value={item.id}>{when(item.created_at)} · {item.status}</option>
              ))}
            </select>
          </label>
          {run && (
            <>
              <SummaryTable rows={run.summaries} />
              <MetricCharts rows={run.summaries} />
            </>
          )}
        </>
      )}
    </>
  )
}
