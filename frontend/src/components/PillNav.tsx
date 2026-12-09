import { useEffect, useRef, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'

const TOOLS = [
  { to: '/evidence', label: 'Evidence' },
  { to: '/forecast', label: 'Forecast' },
  { to: '/shock', label: 'Shock Lab' },
]

export function PillNav() {
  const location = useLocation()
  const [open, setOpen] = useState(false)
  const wrapRef = useRef<HTMLDivElement>(null)
  const toolsActive = TOOLS.some((item) => location.pathname.startsWith(item.to))

  useEffect(() => {
    setOpen(false)
  }, [location.pathname])

  useEffect(() => {
    const onDoc = (event: MouseEvent) => {
      if (!wrapRef.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [])

  return (
    <nav className="pill-nav" aria-label="Primary">
      <NavLink to="/" end className={({ isActive }) => (isActive ? 'active' : undefined)}>
        Overview
      </NavLink>
      <NavLink to="/research" className={({ isActive }) => (isActive ? 'active' : undefined)}>
        Research
      </NavLink>
      <NavLink to="/market" className={({ isActive }) => (isActive ? 'active' : undefined)}>
        Market
      </NavLink>
      <NavLink to="/portfolio" className={({ isActive }) => (isActive ? 'active' : undefined)}>
        Portfolio
      </NavLink>
      <div className="tools-wrap" ref={wrapRef}>
        <button
          type="button"
          className={`tools-trigger${toolsActive ? ' active' : ''}`}
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
        >
          Tools
        </button>
        {open ? (
          <div className="tools-menu" role="menu">
            {TOOLS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                role="menuitem"
                className={({ isActive }) => (isActive ? 'active' : undefined)}
              >
                {item.label}
              </NavLink>
            ))}
          </div>
        ) : null}
      </div>
    </nav>
  )
}
