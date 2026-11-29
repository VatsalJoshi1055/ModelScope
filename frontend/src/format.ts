export function percent(value: number | null): string {
  if (value == null) return "—"
  return `${(value * 100).toFixed(1)}%`
}

export function milliseconds(value: number | null): string {
  if (value == null) return "—"
  return `${Math.round(value)} ms`
}

export function throughput(value: number | null): string {
  if (value == null) return "—"
  return `${Math.round(value)} tok/s`
}

export function count(value: number | null | undefined): string {
  if (value == null) return "—"
  return value.toLocaleString()
}

export function when(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString()
}

export function resultLabel(status: string, correct: boolean | null): string {
  if (status === "completed" && correct) return "Correct"
  if (status === "completed") return "Incorrect"
  if (status === "failed") return "API failure"
  if (status === "skipped") return "Skipped"
  if (status === "running") return "Running"
  return "Pending"
}

const CATEGORY_LABELS: Record<string, string> = {
  mathematics: "Mathematics",
  logical_reasoning: "Logical reasoning",
  coding_knowledge: "Coding knowledge",
  general_knowledge: "General knowledge",
  instruction_following: "Instruction following",
}

export function categoryLabel(id: string): string {
  return CATEGORY_LABELS[id] ?? id
}
