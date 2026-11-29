import { BarChart3, History, LayoutDashboard, Library, Play } from "lucide-react"
import type { ReactNode } from "react"

type LayoutProps = {
  path: string
  go: (path: string) => void
  children: ReactNode
}

const LINKS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/run", label: "Run benchmark", icon: Play },
  { href: "/compare", label: "Compare", icon: BarChart3 },
  { href: "/history", label: "History", icon: History },
  { href: "/rag", label: "RAG Benchmark", icon: Library },
]

export function Layout({ path, go, children }: LayoutProps) {
  return (
    <div className="app">
      <header className="topbar">
        <a className="brand" href="#/" onClick={(event) => { event.preventDefault(); go("/") }}>
          ModelScope
        </a>
        <nav>
          {LINKS.map((link) => {
            const Icon = link.icon
            const current = link.href === "/" ? path === "/" : path.startsWith(link.href)
            return (
              <a
                key={link.href}
                href={`#${link.href}`}
                aria-current={current ? "page" : undefined}
                onClick={(event) => { event.preventDefault(); go(link.href) }}
              >
                <Icon size={16} aria-hidden="true" />
                {link.label}
              </a>
            )
          })}
        </nav>
      </header>
      <main>{children}</main>
    </div>
  )
}
