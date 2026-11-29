export type Summary = {
  model: string
  label: string
  completed: number
  correct: number
  incorrect: number
  failed: number
  skipped: number
  accuracy: number | null
  reliability: number | null
  median_latency_ms: number | null
  tokens_per_second: number | null
  total_tokens: number
}

export type Progress = {
  total: number
  finished: number
  correct: number
  incorrect: number
  failed: number
  skipped: number
}

export type BenchItem = {
  id: string
  question_id: string
  category: string
  model: string
  label: string
  question: string
  expected: string
  status: string
  correct: boolean | null
  response: string | null
  error: string | null
  latency_ms: number | null
  prompt_tokens: number | null
  completion_tokens: number | null
  total_tokens: number | null
  tokens_per_second: number | null
}

export type Run = {
  id: string
  created_at: string
  status: string
  models: string[]
  categories: string[]
  question_count: number
  error: string | null
  progress: Progress
  summaries: Summary[]
  items?: BenchItem[]
}

export type Stats = {
  run_count: number
  scored_count: number
  failed_count: number
  skipped_count: number
  models: Summary[]
  recent_runs: Run[]
  latency_note: string
}

export type ModelInfo = {
  id: string
  label: string
  rpm: number
  rpd: number
  tpm: number
  tpd: number
}

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers = new Headers(options.headers)
  if (options.body) headers.set("Content-Type", "application/json")
  if (token) headers.set("X-Admin-Token", token)
  const response = await fetch(path, { ...options, headers })
  if (!response.ok) {
    let message = response.statusText
    try {
      const body = await response.json()
      if (typeof body.detail === "string") message = body.detail
    } catch {
      message = response.statusText
    }
    throw new ApiError(response.status, message)
  }
  return response.json() as Promise<T>
}

export function getStats() {
  return request<Stats>("/api/stats")
}

export function getModels() {
  return request<{ models: ModelInfo[]; latency_note: string }>("/api/models")
}

export function getCategories() {
  return request<{ categories: { id: string; label: string; question_count: number }[] }>("/api/categories")
}

export function getRuns(filters: { status?: string; model?: string; category?: string }) {
  const params = new URLSearchParams()
  if (filters.status) params.set("status", filters.status)
  if (filters.model) params.set("model", filters.model)
  if (filters.category) params.set("category", filters.category)
  const query = params.toString()
  return request<{ runs: Run[] }>(`/api/benchmarks${query ? `?${query}` : ""}`)
}

export function getRun(id: string) {
  return request<Run>(`/api/benchmarks/${id}`)
}

export function createRun(body: { models: string[]; categories: string[]; question_count: number }, token: string) {
  return request<Run>("/api/benchmarks", { method: "POST", body: JSON.stringify(body) }, token)
}

export function stepRun(id: string, token: string) {
  return request<{ run: Run; throttled: boolean; retry_after_ms: number }>(
    `/api/benchmarks/${id}/step`,
    { method: "POST" },
    token,
  )
}

export function cancelRun(id: string, token: string) {
  return request<Run>(`/api/benchmarks/${id}/cancel`, { method: "POST" }, token)
}

export type RagDocument = {
  id: string
  title: string
  filename: string
  characters: number
  status: string
  chunk_count: number
  error: string | null
  up_to_date: boolean
}

export type RagChunk = {
  chunk_id?: string
  document_id?: string
  title?: string
  text?: string
  score?: number | null
}

export type RagModeSummary = {
  completed: number
  correct: number
  incorrect: number
  failed: number
  accuracy: number | null
  reliability: number | null
  median_latency_ms: number | null
  median_total_ms: number | null
  median_embedding_ms: number | null
  median_retrieval_ms: number | null
  total_tokens: number
  mean_relevance: number | null
  source_hits: number
}

export type RagComparison = {
  model: string
  label: string
  with_rag: RagModeSummary
  without_rag: RagModeSummary
  accuracy_delta: number | null
}

export type RagItem = {
  id: string
  question_id: string
  model: string
  label: string
  use_rag: boolean
  question: string
  expected: string
  source_document: string
  status: string
  correct: boolean | null
  response: string | null
  error: string | null
  latency_ms: number | null
  total_tokens: number | null
  embedding_ms: number | null
  retrieval_ms: number | null
  total_ms: number | null
  relevance: number | null
  source_hit: boolean | null
  context: RagChunk[]
}

export type RagRun = {
  id: string
  created_at: string
  status: string
  error: string | null
  progress: Progress
  comparison: RagComparison[]
  items?: RagItem[]
  contexts?: Record<string, { embedding_ms: number; retrieval_ms: number; chunks: RagChunk[] }>
}

export function getRagDocuments() {
  return request<{ documents: RagDocument[] }>("/api/rag/documents")
}

export function ingestRag(token: string) {
  return request<{ done: boolean; busy: boolean; document: { id: string; status: string; chunk_count: number; error: string | null } | null }>(
    "/api/rag/ingest",
    { method: "POST" },
    token,
  )
}

export function getRagRuns() {
  return request<{ runs: RagRun[] }>("/api/rag/benchmarks")
}

export function getRagRun(id: string) {
  return request<RagRun>(`/api/rag/benchmarks/${id}`)
}

export function createRagRun(token: string) {
  return request<RagRun>("/api/rag/benchmarks", { method: "POST", body: "{}" }, token)
}

export function stepRagRun(id: string, token: string) {
  return request<{ run: RagRun; throttled: boolean; retry_after_ms: number; phase: string }>(
    `/api/rag/benchmarks/${id}/step`,
    { method: "POST" },
    token,
  )
}

export function cancelRagRun(id: string, token: string) {
  return request<RagRun>(`/api/rag/benchmarks/${id}/cancel`, { method: "POST" }, token)
}
