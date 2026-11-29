import { useEffect, useState } from "react"
import { getRun, type Run } from "../api"
import { SummaryTable } from "../components/SummaryTable"
import { categoryLabel, milliseconds, resultLabel, throughput, when } from "../format"

export function RunDetail({ id }: { id: string }) {
  const [run, setRun] = useState<Run | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    getRun(id).then(setRun).catch((reason: Error) => setError(reason.message))
  }, [id])

  if (error) return <p className="error">{error}</p>
  if (!run) return <p className="muted">Loading run…</p>

  return (
    <>
      <h1>Run {run.id}</h1>
      <p className="lede">{when(run.created_at)} · {run.status}</p>
      {run.error && <p className="warn">{run.error}</p>}
      <SummaryTable rows={run.summaries} />
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Category</th>
              <th>Model</th>
              <th>Question</th>
              <th>Expected</th>
              <th>Response</th>
              <th>Result</th>
              <th>Latency</th>
              <th>Tokens</th>
              <th>Throughput</th>
            </tr>
          </thead>
          <tbody>
            {(run.items ?? []).map((item) => (
              <tr key={item.id}>
                <td>{categoryLabel(item.category)}</td>
                <td>{item.label}</td>
                <td>{item.question}</td>
                <td>{item.expected}</td>
                <td>{item.response || "—"}</td>
                <td>{resultLabel(item.status, item.correct)}{item.error ? ` — ${item.error}` : ""}</td>
                <td>{milliseconds(item.latency_ms)}</td>
                <td>{item.total_tokens ?? "—"}</td>
                <td>{throughput(item.tokens_per_second)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
