import { useEffect, useState } from "react"
import { getCategories, getModels, getRuns, type Run } from "../api"
import { categoryLabel, when } from "../format"

export function History({ go }: { go: (path: string) => void }) {
  const [runs, setRuns] = useState<Run[]>([])
  const [models, setModels] = useState<{ id: string; label: string }[]>([])
  const [categories, setCategories] = useState<{ id: string; label: string }[]>([])
  const [status, setStatus] = useState("")
  const [model, setModel] = useState("")
  const [category, setCategory] = useState("")
  const [error, setError] = useState("")
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    Promise.all([getModels(), getCategories()])
      .then(([modelBody, categoryBody]) => {
        setModels(modelBody.models)
        setCategories(categoryBody.categories)
      })
      .catch((reason: Error) => setError(reason.message))
  }, [])

  useEffect(() => {
    setLoaded(false)
    getRuns({ status, model, category })
      .then((body) => setRuns(body.runs))
      .catch((reason: Error) => setError(reason.message))
      .finally(() => setLoaded(true))
  }, [status, model, category])

  return (
    <>
      <h1>History</h1>
      <div className="filters">
        <label>
          Status
          <select value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="">All</option>
            {["running", "completed", "partial", "cancelled", "failed"].map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </label>
        <label>
          Model
          <select value={model} onChange={(event) => setModel(event.target.value)}>
            <option value="">All</option>
            {models.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
          </select>
        </label>
        <label>
          Category
          <select value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="">All</option>
            {categories.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
          </select>
        </label>
      </div>
      {error && <p className="error">{error}</p>}
      {!loaded ? <p className="muted">Loading history…</p> : runs.length === 0 ? <p className="empty">No runs match these filters.</p> : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>When</th>
                <th>Status</th>
                <th>Categories</th>
                <th>Finished</th>
                <th>Correct</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <td>{when(run.created_at)}</td>
                  <td>{run.status}</td>
                  <td>{run.categories.map(categoryLabel).join(", ")}</td>
                  <td>{run.progress.finished}/{run.progress.total}</td>
                  <td>{run.progress.correct}</td>
                  <td><a href={`#/history/${run.id}`} onClick={(event) => { event.preventDefault(); go(`/history/${run.id}`) }}>Inspect</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
