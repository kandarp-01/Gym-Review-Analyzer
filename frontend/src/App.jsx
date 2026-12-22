import { useEffect, useState, useSyncExternalStore } from 'react'
import { ClipboardList, Dumbbell, FileText, LayoutDashboard, MessageSquareText, Moon, Sun } from 'lucide-react'
import Dashboard from './pages/Dashboard.jsx'
import Dimensions from './pages/Dimensions.jsx'
import Report from './pages/Report.jsx'
import Reviews from './pages/Reviews.jsx'

const PAGES = {
  dashboard: { label: 'Dashboard', section: 'Overview', Icon: LayoutDashboard, Page: Dashboard },
  dimensions: { label: 'Dimension analysis', section: 'Analysis', Icon: ClipboardList, Page: Dimensions },
  reviews: { label: 'Review explorer', section: 'Data', Icon: MessageSquareText, Page: Reviews },
  report: { label: 'Overall report', Icon: FileText, Page: Report },
}

const subscribe = (callback) => {
  window.addEventListener('hashchange', callback)
  return () => window.removeEventListener('hashchange', callback)
}

export default function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem('gym-review-theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem('gym-review-theme', theme) }, [theme])
  const hash = useSyncExternalStore(subscribe, () => window.location.hash)
  const [path, query = ''] = hash.replace(/^#\/?/, '').split('?')
  const current = path in PAGES ? path : 'dashboard'
  const { Page, label: title } = PAGES[current]

  return (
    <div className="min-h-screen md:grid md:grid-cols-[252px_minmax(0,1fr)]">
      <aside className="flex flex-col bg-nav px-3.5 py-3 text-nav-text md:sticky md:top-0 md:h-screen md:overflow-y-auto md:py-5">
        <a href="#/dashboard" className="flex items-center gap-2.5 px-1.5 pb-3 text-[15px] font-semibold tracking-tight text-white md:pb-5">
          <span className="grid size-[34px] shrink-0 place-items-center rounded-[9px] bg-[#3a9c92]"><Dumbbell size={19} aria-hidden="true" /></span>
          <span>Gym Review <span className="font-medium text-[#a7c7c7]">Analyzer</span></span>
        </a>
        <nav aria-label="Main navigation" className="grid grid-cols-2 gap-1 md:flex md:flex-col">
          {Object.entries(PAGES).map(([key, { label, section, Icon }]) => (
            <div key={key} className="min-w-0">
              {section && <p className="hidden px-2.5 pb-1.5 pt-4 text-[11px] font-bold uppercase tracking-[.1em] text-nav-muted md:block">{section}</p>}
              <a href={`#/${key}`} aria-current={key === current ? 'page' : undefined}
                className={`flex min-h-9 items-center gap-2.5 rounded-[7px] px-2.5 text-[13px] md:text-sm transition-colors ${key === current ? 'bg-nav-active font-semibold text-white' : 'hover:bg-nav-raised hover:text-white'}`}>
                <Icon size={17} aria-hidden="true" className={key === current ? 'text-nav-accent' : undefined} />
                {label}
              </a>
            </div>
          ))}
        </nav>
        <p className="mt-auto hidden border-t border-nav-line px-2 pt-4 text-xs leading-5 text-nav-muted md:block">Insights grounded in customer feedback.</p>
      </aside>
      <div className="min-w-0">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-line bg-surface/85 px-4 backdrop-blur-md md:px-6 lg:px-9">
          <p className="flex min-w-0 items-center gap-2.5 text-[13px] text-muted"><span className="max-sm:hidden">Workspace</span><span aria-hidden="true" className="opacity-50 max-sm:hidden">/</span><strong className="truncate font-semibold text-ink">{title}</strong></p>
          <div className="flex shrink-0 items-center gap-4 text-xs text-muted">
            <span className="flex items-center gap-2 max-sm:hidden"><span aria-hidden="true" className="size-1.5 rounded-full bg-[#48bd8a]" />Local analysis</span>
            <button type="button" aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`} aria-pressed={theme === 'dark'} onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} className="flex min-h-9 items-center gap-1.5 rounded-[7px] border border-line bg-surface px-3 font-semibold text-brand hover:bg-subtle">
              {theme === 'dark' ? <><Sun size={14} aria-hidden="true" />Light</> : <><Moon size={14} aria-hidden="true" />Dark</>}
            </button>
          </div>
        </header>
        <main className="mx-auto max-w-[1320px] px-4 pb-16 pt-6 md:px-6 lg:px-9 lg:pt-8">
          <Page key={hash} query={query} />
        </main>
      </div>
    </div>
  )
}
