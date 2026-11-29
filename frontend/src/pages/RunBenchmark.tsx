import { useEffect, useRef, useState } from "react"
import { cancelRun, createRun, getCategories, getModels, stepRun, type BenchItem, type ModelInfo, type Run } from "../api"
import { categoryLabel, milliseconds, resultLabel } from "../format"

const TOKEN_KEY = "modelscope-admin-token"
const TERMINAL = new Set(["completed", "partial", "cancelled", "failed"])

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

export function RunBenchmark() {
  const [models, setModels] = useState<ModelInfo[]>([])
  const [categories, setCategories] = useState<{ id: string; label: string }[]>([])
  const [selectedModels, setSelectedModels] = useState<string[]>([])
  const [selectedCategories, setSelectedCategories] = useState<string[]>([])
  const [questionCount, setQuestionCount] = useState(1)
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN_KEY) ?? "")
  const [note, setNote] = useState("")
  const [statusMessage, setStatusMessage] = useState("")
  const [run, setRun] = useState<Run | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const stopRef = useRef(false)

  useEffect(() => {
    Promise.all([getModels(), getCategories()])
      .then(([modelBody, categoryBody]) => {
        setModels(modelBody.models)
        setCategories(categoryBody.categories)
        setNote(modelBody.latency_note)
      })
      .catch((reason: Error) => setError(reason.message))
  }, [])

  function toggle(list: string[], value: string, setter: (next: string[]) => void) {
    setter(list.includes(value) ? list.filter((item) => item !== value) : [...list, value])
  }

  const requests = selectedModels.length * selectedCategories.length * questionCount

  async function start() {
    setError("")
    stopRef.current = false
    sessionStorage.setItem(TOKEN_KEY, token)
    setBusy(true)
    try {
      let current = await createRun(
        { models: selectedModels, categories: selectedCategories, question_count: questionCount },
        token,
      )
      setRun(current)
      while (!stopRef.current && !TERMINAL.has(current.status)) {
        const step = await stepRun(current.id, token)
        if (stopRef.current) break
        if (step.throttled) {
          setError("")
          setStatusMessage(`Waiting ${Math.ceil(step.retry_after_ms / 1000)}s so the run stays inside the Groq free-tier limit.`)
          await sleep(step.retry_after_ms)
          continue
        }
        current = step.run
        setStatusMessage("")
        setRun(current)
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Benchmark failed.")
    } finally {
      setBusy(false)
    }
  }

  async function stop() {
    stopRef.current = true
    if (!run) return
    try {
      setRun(await cancelRun(run.id, token))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Cancel failed.")
    }
  }

  return (
    <>
      <h1>Run benchmark</h1>
      <p className="lede">Each step sends one real Groq request. Results are saved before the next request starts.</p>
      <form
        className="form"
        onSubmit={(event) => {
          event.preventDefault()
          void start()
        }}
      >
        <label>
          Administrator token
          <input
            type="password"
            autoComplete="off"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            required
          />
        </label>
        <fieldset>
          <legend>Models</legend>
          {models.map((model) => (
            <label key={model.id} className="check">
              <input
                type="checkbox"
                checked={selectedModels.includes(model.id)}
                onChange={() => toggle(selectedModels, model.id, setSelectedModels)}
              />
              {model.label}
              <span>{model.rpm} req/min · {model.rpd} req/day · {model.tpm} tok/min</span>
            </label>
          ))}
        </fieldset>
        <fieldset>
          <legend>Categories</legend>
          {categories.map((category) => (
            <label key={category.id} className="check">
              <input
                type="checkbox"
                checked={selectedCategories.includes(category.id)}
                onChange={() => toggle(selectedCategories, category.id, setSelectedCategories)}
              />
              {category.label}
            </label>
          ))}
        </fieldset>
        <label>
          Questions per category
          <input
            type="number"
            min={1}
            max={10}
            value={questionCount}
            onChange={(event) => setQuestionCount(Number(event.target.value))}
          />
        </label>
        <p className="muted">{requests === 1 ? "This will send 1 live request." : `This will send ${requests} live requests.`}</p>
        {requests > 15 && <p className="warn">Large runs can use up the free daily quota. Start with one category.</p>}
        <div className="actions">
          <button type="submit" disabled={busy || requests === 0}>Start</button>
          <button type="button" className="secondary" disabled={!busy} onClick={() => void stop()}>Stop</button>
        </div>
      </form>
      {error && <p className="error">{error}</p>}
      {statusMessage && <p className="muted">{statusMessage}</p>}
      {note && <p className="note">{note}</p>}
      {run && (
        <section>
          <h2>Progress</h2>
          <p>
            {run.progress.finished} / {run.progress.total} finished · {run.progress.correct} correct · {run.progress.incorrect} incorrect · {run.progress.failed} API failures · {run.progress.skipped} skipped · status {run.status}
          </p>
          {run.error && <p className="warn">{run.error}</p>}
          <ResultTable items={run.items ?? []} />
        </section>
      )}
    </>
  )
}

function ResultTable({ items }: { items: BenchItem[] }) {
  const visible = items.filter((item) => item.status !== "pending")
  if (visible.length === 0) return <p className="empty">Waiting for the first response.</p>
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Model</th>
            <th>Category</th>
            <th>Question</th>
            <th>Expected</th>
            <th>Response</th>
            <th>Result</th>
            <th>Latency</th>
            <th>Tokens</th>
          </tr>
        </thead>
        <tbody>
          {visible.map((item) => (
            <tr key={item.id}>
              <td>{item.label}</td>
              <td>{categoryLabel(item.category)}</td>
              <td>{item.question}</td>
              <td>{item.expected}</td>
              <td>{item.response || item.error || "—"}</td>
              <td>{resultLabel(item.status, item.correct)}</td>
              <td>{milliseconds(item.latency_ms)}</td>
              <td>{item.total_tokens ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
