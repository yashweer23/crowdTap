import { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router'
import { features } from '../pages/features'

export function AppLayout() {
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const main = useRef<HTMLElement>(null)
  const menuButton = useRef<HTMLButtonElement>(null)
  const previousPath = useRef(location.pathname)
  const title = location.pathname === '/' ? 'Overview'
    : location.pathname === '/similarity' ? 'Historical patterns'
    : features.find(feature => `/${feature.path}` === location.pathname)?.title ?? 'Page not found'

  useEffect(() => {
    document.title = `${title} · crowdTap`
    setOpen(false)
    if (previousPath.current !== location.pathname) main.current?.focus()
    previousPath.current = location.pathname
  }, [location.pathname, title])

  return (
    <div className="app-shell" onKeyDown={event => {
      if (event.key === 'Escape' && open) { setOpen(false); menuButton.current?.focus() }
    }}>
      <a href="#main-content" className="skip-link">Skip to content</a>
      <aside className="sidebar">
        <div className="flex items-center justify-between gap-4">
          <NavLink to="/" aria-label="crowdTap home" className="brand">
            <span className="brand-mark" aria-hidden="true">c<span>·</span></span>
            crowdTap
          </NavLink>
          <button ref={menuButton} className="button-secondary mobile-menu" aria-expanded={open} aria-controls="primary-navigation" onClick={() => setOpen(value => !value)}>
            {open ? 'Close' : 'Menu'}
          </button>
        </div>
        <nav id="primary-navigation" aria-label="Main navigation" className={`navigation ${open ? 'is-open' : ''}`}>
          <p className="eyebrow nav-label">Workspace</p>
          <NavLink end to="/" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>Overview</NavLink>
          {features.map(feature => (
            <NavLink key={feature.path} to={`/${feature.path}`} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              {feature.title}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer"><span className="phase-tag">Phase 18</span><p className="mt-3 text-xs leading-5 text-slate-500">Public interest &amp;<br />trend intelligence</p></div>
      </aside>
      <div className="min-w-0">
        <header className="topbar"><span>Workspace <span className="mx-2 text-slate-300" aria-hidden="true">/</span> <span className="text-slate-800">{title}</span></span><span className="text-xs text-slate-500">Trend Explorer</span></header>
        <main id="main-content" ref={main} tabIndex={-1} className="main-content">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
