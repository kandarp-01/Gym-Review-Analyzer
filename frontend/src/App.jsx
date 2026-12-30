import { useEffect, useState, useSyncExternalStore } from 'react'
import {
  Activity, ChevronDown, ClipboardList, Database, Dumbbell,
  FileText, LayoutDashboard, Menu, MessageSquareText, Moon, PanelLeftClose,
  PanelLeftOpen, Sun, X,
} from 'lucide-react'
import { LatestRunProvider, useLatestRun } from './hooks/useApi.js'
import Analytics from './pages/Analytics.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Dimensions from './pages/Dimensions.jsx'
import Preprocessing from './pages/Preprocessing.jsx'
import Report from './pages/Report.jsx'
import Reviews from './pages/Reviews.jsx'
import ChatWidget from './components/ChatWidget.jsx'

const GROUPS = [
  { label: 'Workspace', pages: [
    { key: 'dashboard', label: 'Overview', description: 'A focused view of customer sentiment.', Icon: LayoutDashboard },
    { key: 'analytics', label: 'Analytics', description: 'Patterns and distributions in available review data.', Icon: Activity },
  ] },
  { label: 'Insights', pages: [
    { key: 'dimensions', label: 'Dimensions', description: 'Themes and sentiment by experience area.', Icon: ClipboardList },
    { key: 'report', label: 'Overall report', description: 'Evidence-backed findings and recommendations.', Icon: FileText },
    { key: 'reviews', label: 'Review explorer', description: 'Search and inspect the source feedback.', Icon: MessageSquareText },
  ] },
  { label: 'Data', pages: [
    { key: 'preprocessing', label: 'Preprocessing', description: 'Dataset quality and preparation workflow.', Icon: Database },
  ] },
]

const PAGES = Object.fromEntries(GROUPS.flatMap(({ pages }) => pages.map((page) => [page.key, page])))
const subscribe = (callback) => {
  window.addEventListener('hashchange', callback)
  return () => window.removeEventListener('hashchange', callback)
}

export default function App() {
  return <LatestRunProvider><ApplicationShell /></LatestRunProvider>
}

function ApplicationShell() {
  const [theme, setTheme] = useState(() => localStorage.getItem('gym-review-theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('gym-review-theme', theme)
  }, [theme])

  const hash = useSyncExternalStore(subscribe, () => window.location.hash)
  const [path, query = ''] = hash.replace(/^#\/?/, '').split('?')
  const currentKey = path in PAGES ? path : 'dashboard'
  const { label: title, description } = PAGES[currentKey]
  const Page = {
    dashboard: Dashboard,
    analytics: Analytics,
    dimensions: Dimensions,
    report: Report,
    reviews: Reviews,
    preprocessing: Preprocessing,
  }[currentKey]
  const latest = useLatestRun()

  useEffect(() => { setMobileOpen(false) }, [hash])

  const analysisLabel = latest.data?.execution?.state === 'running'
    ? 'Analysis running'
    : latest.data?.has_successful_analysis
      ? 'Analysis available'
      : latest.data ? 'No completed analysis' : 'Connecting to local data'

  return (
    <div className="min-h-screen md:grid" style={{ gridTemplateColumns: collapsed ? '76px minmax(0, 1fr)' : '252px minmax(0, 1fr)' }}>
      {mobileOpen && <button type="button" aria-label="Close navigation" onClick={() => setMobileOpen(false)} className="fixed inset-0 z-30 bg-[#101915]/50 md:hidden" />}
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-[260px] flex-col bg-nav px-3 py-4 text-nav-text shadow-2xl transition-transform duration-200 md:sticky md:top-0 md:z-10 md:h-screen md:w-auto md:translate-x-0 md:shadow-none ${mobileOpen ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className={`mb-7 flex items-center ${collapsed ? 'justify-center' : 'justify-between'} px-1.5`}>
          <a href="#/dashboard" className={`flex min-w-0 items-center gap-3 ${collapsed ? 'md:justify-center' : ''}`} aria-label="Gym Review Intelligence home">
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-[#294337] text-nav-accent"><Dumbbell size={20} aria-hidden="true" /></span>
            <span className={`${collapsed ? 'md:hidden' : ''}`}>
              <span className="block text-[13px] font-semibold tracking-tight text-white">Gym Review</span>
              <span className="mt-0.5 block text-[10px] font-medium uppercase tracking-[.13em] text-nav-muted">Intelligence</span>
            </span>
          </a>
          <button type="button" className="grid size-8 place-items-center rounded-lg text-nav-muted hover:bg-nav-raised hover:text-white md:hidden" aria-label="Close navigation" onClick={() => setMobileOpen(false)}><X size={17} /></button>
        </div>

        <nav aria-label="Main navigation" className="flex-1 space-y-6 overflow-y-auto">
          {GROUPS.map(({ label, pages }) => (
            <section key={label}>
              <h2 className={`mb-2 px-2.5 text-[10px] font-semibold uppercase tracking-[.15em] text-nav-muted ${collapsed ? 'md:sr-only' : ''}`}>{label}</h2>
              <div className="space-y-1">
                {pages.map(({ key: pageKey, label: pageLabel, Icon: NavIcon }) => {
                  const active = pageKey === currentKey
                  return (
                    <a
                      key={pageKey}
                      href={`#/${pageKey}`}
                      aria-current={active ? 'page' : undefined}
                      title={collapsed ? pageLabel : undefined}
                      className={`group relative flex min-h-10 items-center gap-3 rounded-lg px-2.5 text-[13px] font-medium transition-colors ${collapsed ? 'md:justify-center md:px-0' : ''} ${active ? 'bg-nav-active text-white' : 'text-nav-text hover:bg-nav-raised hover:text-white'}`}
                    >
                      {active && <span aria-hidden="true" className="absolute bottom-2 left-0 top-2 w-[2px] rounded-r bg-nav-accent" />}
                      <NavIcon size={17} aria-hidden="true" className={`shrink-0 ${active ? 'text-nav-accent' : 'text-nav-muted group-hover:text-white'}`} />
                      <span className={collapsed ? 'md:hidden' : ''}>{pageLabel}</span>
                    </a>
                  )
                })}
              </div>
            </section>
          ))}
        </nav>

        <div className={`mt-5 border-t border-nav-line pt-4 ${collapsed ? 'md:flex md:justify-center' : ''}`}>
          <button type="button" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={() => setCollapsed((value) => !value)} className="hidden min-h-9 w-full items-center gap-3 rounded-lg px-2.5 text-xs font-medium text-nav-muted transition hover:bg-nav-raised hover:text-white md:flex">
            {collapsed ? <PanelLeftOpen size={16} /> : <><PanelLeftClose size={16} />Collapse sidebar</>}
          </button>
        </div>
      </aside>

      <div className="min-w-0">
        <header className="sticky top-0 z-20 border-b border-line bg-surface/90 backdrop-blur-md">
          <div className="mx-auto flex min-h-[68px] max-w-[1480px] items-center justify-between gap-3 px-4 sm:px-6 xl:px-10">
            <div className="flex min-w-0 items-center gap-3">
              <button type="button" aria-label="Open navigation" onClick={() => setMobileOpen(true)} className="grid size-9 shrink-0 place-items-center rounded-lg border border-line text-body hover:bg-subtle md:hidden"><Menu size={17} /></button>
              <div className="min-w-0">
                <p className="mb-0.5 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[.12em] text-muted"><span className="max-sm:hidden">Gym Review Intelligence</span><ChevronDown size={11} className="rotate-[-90deg] max-sm:hidden" /><span className="text-brand">{title}</span></p>
                <h1 className="truncate text-[14px] font-semibold tracking-tight text-ink sm:text-[15px]">{description}</h1>
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-2 sm:gap-4">
              <span className="hidden items-center gap-2 text-[11px] font-medium text-muted sm:inline-flex">
                <span aria-hidden="true" className={`size-1.5 rounded-full ${latest.data?.has_successful_analysis ? 'bg-ok' : latest.data?.execution?.state === 'running' ? 'animate-pulse bg-warn' : 'bg-muted/50'}`} />
                {analysisLabel}
              </span>
              <span className="hidden h-5 w-px bg-line sm:block" />
              <button type="button" aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`} aria-pressed={theme === 'dark'} onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} className="grid size-9 place-items-center rounded-lg border border-line text-body transition hover:border-brand/40 hover:bg-subtle hover:text-brand">
                {theme === 'dark' ? <Sun size={16} aria-hidden="true" /> : <Moon size={16} aria-hidden="true" />}
              </button>
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-[1480px] px-4 pb-8 pt-6 sm:px-6 sm:pt-8 xl:px-10 xl:pt-9">
          <Page key={hash} query={query} />
        </main>
      </div>
      <ChatWidget />
    </div>
  )
}
