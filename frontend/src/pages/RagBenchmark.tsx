import { useEffect, useState } from "react"
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import {
  cancelRagRun,
  createRagRun,
  getRagDocuments,
  getRagRun,
  getRagRuns,
  ingestRag,
  stepRagRun,
  type RagDocument,
  type RagRun,
} from "../api"
import { milliseconds, percent, resultLabel, when } from "../format"

const TOKEN_KEY = "modelscope-admin-token"
const TERMINAL = new Set(["completed", "partial", "cancelled", "failed"])

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

export function RagBenchmark() {
  const [documents, setDocuments] = useState<RagDocument[]>([])
  const [runs, setRuns] = useState<RagRun[]>([])
  const [run, setRun] = useState<RagRun | null>(null)
  const [questionId, setQuestionId] = useState("")
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN_KEY) ?? "")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [statusMessage, setStatusMessage] = useState("")

  async function refresh() {
    const [documentBody, runBody] = await Promise.all([getRagDocuments(), getRagRuns()])
    setDocuments(documentBody.documents)
    setRuns(runBody.runs)
    return runBody.runs
  }

  useEffect(() => {
    refresh().catch((reason: Error) => setError(reason.message))
  }, [])

  async function openRun(id: string) {
    const body = await getRagRun(id)
    setRun(body)
    const first = body.items?.[0]?.question_id ?? ""
    setQuestionId((current) => current || first)
  }

  async function ingest() {
    setError("")
    sessionStorage.setItem(TOKEN_KEY, token)
    setBusy(true)
    try {
      for (let step = 0; step < 12; step += 1) {
        const result = await ingestRag(token)
        if (result.busy) {
          await sleep(400)
          continue
        }
        if (result.done) break
        setStatusMessage(`Ingested ${result.document?.id ?? "document"} (${result.document?.status}).`)
      }
      await refresh()
      setStatusMessage("Knowledge base ingestion is up to date.")
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Ingestion failed.")
    } finally {
      setBusy(false)
    }
  }

  async function start() {
    setError("")
    sessionStorage.setItem(TOKEN_KEY, token)
    setBusy(true)
    try {
      let current = await createRagRun(token)
      setRun(current)
      for (let step = 0; step < 120 && !TERMINAL.has(current.status); step += 1) {
        const result = await stepRagRun(current.id, token)
        current = result.run
        setRun(current)
        setStatusMessage(`${result.phase} · ${current.progress.finished}/${current.progress.total}`)
        if (result.throttled) await sleep(result.retry_after_ms)
      }
      await refresh()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Benchmark failed.")
    } finally {
      setBusy(false)
    }
  }

  async function stop() {
    if (!run) return
    setRun(await cancelRagRun(run.id, token))
  }

  const chart = (run?.comparison ?? []).map((row) => ({
    label: row.label,
    withRag: row.with_rag.accuracy == null ? 0 : Math.round(row.with_rag.accuracy * 1000) / 10,
    withoutRag: row.without_rag.accuracy == null ? 0 : Math.round(row.without_rag.accuracy * 1000) / 10,
    withLatency: row.with_rag.median_total_ms ?? 0,
    withoutLatency: row.without_rag.median_latency_ms ?? 0,
  }))
  const questions = [...new Map((run?.items ?? []).map((item) => [item.question_id, item])).values()]
  const selectedItems = (run?.items ?? []).filter((item) => item.question_id === questionId)
  const context = run?.contexts?.[questionId]

  return (
    <>
      <h1>RAG Benchmark</h1>
      <p className="lede">Same questions, with and without retrieved Harborline archives context.</p>
      <section className="panel">
        <h2>Knowledge base</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Status</th>
                <th>Chunks</th>
                <th>Characters</th>
              </tr>
            </thead>
            <tbody>
              {documents.map((document) => (
                <tr key={document.id}>
                  <td>{document.title}</td>
                  <td>{document.up_to_date ? "indexed" : document.status}{document.error ? ` — ${document.error}` : ""}</td>
                  <td>{document.chunk_count}</td>
                  <td>{document.characters}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <form className="form" onSubmit={(event) => event.preventDefault()}>
        <label>
          Administrator token
          <input type="password" value={token} autoComplete="off" onChange={(event) => setToken(event.target.value)} required />
        </label>
        <div className="filters">
          <button type="button" disabled={busy || token.length === 0} onClick={ingest}>Ingest documents</button>
          <button type="button" disabled={busy || token.length === 0} onClick={start}>Run RAG benchmark</button>
          <button type="button" disabled={!run || TERMINAL.has(run.status)} onClick={stop}>Stop</button>
        </div>
        {statusMessage && <p className="muted">{statusMessage}</p>}
        {error && <p className="error">{error}</p>}
      </form>
      <label>
        Saved run
        <select
          value={run?.id ?? ""}
          onChange={(event) => {
            if (event.target.value) openRun(event.target.value).catch((reason: Error) => setError(reason.message))
          }}
        >
          <option value="">Select a run</option>
          {runs.map((item) => (
            <option key={item.id} value={item.id}>{when(item.created_at)} · {item.status}</option>
          ))}
        </select>
      </label>
      {run && (
        <>
          <h2>With and without RAG</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Model</th>
                  <th>Without RAG</th>
                  <th>With RAG</th>
                  <th>Accuracy change</th>
                  <th>End-to-end median</th>
                  <th>Embedding</th>
                  <th>Retrieval</th>
                  <th>LLM latency</th>
                  <th>Tokens</th>
                  <th>Source hits</th>
                  <th>API failures</th>
                </tr>
              </thead>
              <tbody>
                {run.comparison.map((row) => (
                  <tr key={row.model}>
                    <td>{row.label}</td>
                    <td>{percent(row.without_rag.accuracy)}</td>
                    <td>{percent(row.with_rag.accuracy)}</td>
                    <td>{row.accuracy_delta == null ? "—" : percent(row.accuracy_delta)}</td>
                    <td>{milliseconds(row.with_rag.median_total_ms)}</td>
                    <td>{milliseconds(row.with_rag.median_embedding_ms)}</td>
                    <td>{milliseconds(row.with_rag.median_retrieval_ms)}</td>
                    <td>{milliseconds(row.with_rag.median_latency_ms)}</td>
                    <td>{row.with_rag.total_tokens + row.without_rag.total_tokens}</td>
                    <td>{row.with_rag.source_hits}/{row.with_rag.completed}</td>
                    <td>{row.with_rag.failed + row.without_rag.failed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {chart.length > 0 && (
            <div className="chart-grid">
              <section className="panel">
                <h2>Accuracy</h2>
                <div className="chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chart}>
                      <CartesianGrid stroke="#e6e8ee" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                      <YAxis unit="%" domain={[0, 100]} tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Bar dataKey="withoutRag" name="Without RAG %" fill="#5c6b7a" />
                      <Bar dataKey="withRag" name="With RAG %" fill="#1d4e89" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>
              <section className="panel">
                <h2>Latency</h2>
                <div className="chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chart}>
                      <CartesianGrid stroke="#e6e8ee" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                      <YAxis unit=" ms" tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Bar dataKey="withoutLatency" name="LLM only (ms)" fill="#5c6b7a" />
                      <Bar dataKey="withLatency" name="End to end (ms)" fill="#1d4e89" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>
            </div>
          )}
          <h2>Question analysis</h2>
          <label>
            Question
            <select value={questionId} onChange={(event) => setQuestionId(event.target.value)}>
              {questions.map((item) => (
                <option key={item.question_id} value={item.question_id}>{item.question}</option>
              ))}
            </select>
          </label>
          {selectedItems[0] && <p className="muted">Expected: {selectedItems[0].expected}. Source: {selectedItems[0].source_document}.</p>}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Model</th>
                  <th>Mode</th>
                  <th>Answer</th>
                  <th>Result</th>
                  <th>Embedding</th>
                  <th>Retrieval</th>
                  <th>LLM</th>
                  <th>Total</th>
                </tr>
              </thead>
              <tbody>
                {selectedItems.map((item) => (
                  <tr key={item.id}>
                    <td>{item.label}</td>
                    <td>{item.use_rag ? "RAG" : "No RAG"}</td>
                    <td>{item.response ?? item.error ?? "—"}</td>
                    <td>{resultLabel(item.status, item.correct)}</td>
                    <td>{milliseconds(item.embedding_ms)}</td>
                    <td>{milliseconds(item.retrieval_ms)}</td>
                    <td>{milliseconds(item.latency_ms)}</td>
                    <td>{milliseconds(item.total_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h2>Retrieved chunks</h2>
          {(context?.chunks ?? []).length === 0 ? <p className="empty">No retrieved context for this question yet.</p> : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Document</th>
                    <th>Score</th>
                    <th>Text</th>
                  </tr>
                </thead>
                <tbody>
                  {context?.chunks.map((chunk, index) => (
                    <tr key={chunk.chunk_id ?? index}>
                      <td>{chunk.document_id}</td>
                      <td>{chunk.score == null ? "—" : chunk.score.toFixed(3)}</td>
                      <td>{chunk.text}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </>
  )
}
