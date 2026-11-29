import type { Summary } from "../api"
import { count, milliseconds, percent, throughput } from "../format"

export function SummaryTable({ rows }: { rows: Summary[] }) {
  if (rows.length === 0) {
    return <p className="empty">No scored results yet.</p>
  }
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Model</th>
            <th>Accuracy</th>
            <th>Median latency</th>
            <th>Throughput</th>
            <th>Tokens</th>
            <th>Reliability</th>
            <th>Incorrect</th>
            <th>API failures</th>
            <th>Skipped</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.model}>
              <td>{row.label}</td>
              <td>{percent(row.accuracy)}</td>
              <td>{milliseconds(row.median_latency_ms)}</td>
              <td>{throughput(row.tokens_per_second)}</td>
              <td>{count(row.total_tokens)}</td>
              <td>{percent(row.reliability)}</td>
              <td>{row.incorrect}</td>
              <td>{row.failed}</td>
              <td>{row.skipped}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
