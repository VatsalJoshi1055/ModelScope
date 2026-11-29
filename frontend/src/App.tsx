import { useEffect, useState } from "react"
import { Layout } from "./components/Layout"
import { Compare } from "./pages/Compare"
import { Dashboard } from "./pages/Dashboard"
import { History } from "./pages/History"
import { RagBenchmark } from "./pages/RagBenchmark"
import { RunBenchmark } from "./pages/RunBenchmark"
import { RunDetail } from "./pages/RunDetail"

function readPath(): string {
  const raw = window.location.hash.replace(/^#/, "")
  if (!raw || raw === "/") return "/"
  return raw.startsWith("/") ? raw : `/${raw}`
}

export default function App() {
  const [path, setPath] = useState(readPath)

  useEffect(() => {
    const onChange = () => setPath(readPath())
    window.addEventListener("hashchange", onChange)
    return () => window.removeEventListener("hashchange", onChange)
  }, [])

  function go(next: string) {
    window.location.hash = next
    setPath(next)
  }

  const detail = path.match(/^\/history\/([^/]+)$/)
  let page = <Dashboard go={go} />
  if (path === "/run") page = <RunBenchmark />
  else if (path === "/rag") page = <RagBenchmark />
  else if (path === "/compare") page = <Compare />
  else if (path === "/history") page = <History go={go} />
  else if (detail) page = <RunDetail id={detail[1]} />

  return <Layout path={path} go={go}>{page}</Layout>
}
